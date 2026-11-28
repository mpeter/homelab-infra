"""Exercise the pinned network_cli receive loop without SSH or switch access."""

from collections import deque
import hashlib
from importlib import import_module
from pathlib import Path
import re
import socket
import unittest
from unittest.mock import Mock, patch

import yaml

from ansible.plugins.loader import init_plugin_loader, terminal_loader

init_plugin_loader()
network_cli = import_module(
    "ansible_collections.ansible.netcommon.plugins.connection.network_cli"
)
HERE = Path(__file__).resolve().parent
NETWORK_CLI_SHA256 = "4808724373316cf41930cfccf0280960e80e3eea4b2e15c8cd286d8449100d16"
MARKER = b"--More--, next page: Space, next line: Return key, quit: Control-c"
ERASE = b"\x08 \x08" * 66
PROMPT = re.escape(MARKER) + rb"\Z"
PAGER_BOUND = 128


class SyntheticChannel:
    """Release the next synthetic page only after its space-only reply."""

    def __init__(self, pages, chunk_size=256):
        self.pages = deque(pages)
        self.chunks: deque[bytes] = deque()
        self.chunk_size = chunk_size
        self.waiting = False
        self.sent: list[bytes] = []
        self.timeout = None

    def settimeout(self, timeout):
        self.timeout = timeout

    def recv(self, size):
        if not self.chunks:
            if self.waiting:
                raise socket.timeout("synthetic pager awaits answer")
            if not self.pages:
                raise AssertionError("receive should stop at the real CLI prompt")
            page = self.pages.popleft()
            limit = min(size, self.chunk_size)
            self.chunks.extend(
                page[index : index + limit] for index in range(0, len(page), limit)
            )
            self.waiting = MARKER in page
        return self.chunks.popleft()

    def sendall(self, answer):
        if answer != b" " or not self.waiting or self.chunks:
            raise AssertionError("unexpected or premature synthetic pager reply")
        self.sent.append(answer)
        self.waiting = False


def connection(channel):
    terminal_loader.add_directory(str(HERE / "terminal_plugins"))
    terminal = terminal_loader.get("homelab_icx", class_only=True)
    conn = object.__new__(network_cli.Connection)
    conn._ssh_shell = channel
    conn._terminal = terminal
    conn._terminal_stdout_re = terminal.terminal_stdout_re
    conn._terminal_stderr_re = terminal.terminal_stderr_re
    conn._window_count = 0
    conn._matched_pattern = b""
    conn._buffer_read_timeout = 0.0
    conn._log_messages = Mock()
    conn.get_option = Mock(return_value=30)
    return conn


def pages(marker_count):
    result = []
    for index in range(marker_count):
        prefix = ERASE if index else b"show configuration\r\n"
        result.append(prefix + f"line {index}\r\n".encode() + MARKER)
    prefix = ERASE if marker_count else b"show configuration\r\n"
    result.append(prefix + b"end\r\naudit-switch#")
    return result


class PaginationTests(unittest.TestCase):
    def test_playbook_uses_the_tested_marker_and_bound(self):
        play = yaml.safe_load((HERE / "audit.yml").read_text())[0]
        self.assertEqual(play["vars"]["audit_pager"].encode(), MARKER)
        self.assertEqual(play["vars"]["audit_pager_limit"], PAGER_BOUND)

    def test_pinned_receive_source(self):
        assert network_cli.__file__ is not None
        self.assertEqual(
            hashlib.sha256(Path(network_cli.__file__).read_bytes()).hexdigest(),
            NETWORK_CLI_SHA256,
        )

    def receive(self, channel):
        prompts = [PROMPT] * PAGER_BOUND
        answers = [b" "] * PAGER_BOUND
        result = connection(channel).receive_paramiko(
            command=b"show configuration",
            prompts=prompts,
            answer=answers,
            newline=False,
            check_all=True,
        )
        return result, prompts, answers

    def test_repeated_pagers_use_space_only_and_preserve_raw_erasure(self):
        channel = SyntheticChannel(pages(PAGER_BOUND))
        result, prompts, answers = self.receive(channel)
        self.assertEqual(channel.sent, [b" "] * PAGER_BOUND)
        self.assertEqual(prompts, [])
        self.assertEqual(answers, [])
        self.assertEqual(result.count(MARKER + ERASE), PAGER_BOUND)
        self.assertTrue(result.startswith(b"line 0\n"))
        self.assertTrue(result.endswith(b"end"))
        self.assertNotIn(b"audit-switch#", result)

    def test_fragmented_pagers_cross_receive_windows(self):
        for chunk_size in (1, 17, 64, 256):
            with self.subTest(chunk_size=chunk_size):
                fixture = pages(3)
                # Put the first marker across the vendor's 256-byte receive boundary.
                fixture[0] = b"show configuration\r\n" + b"x" * 220 + b"\r\n" + MARKER
                channel = SyntheticChannel(fixture, chunk_size=chunk_size)
                result, prompts, answers = self.receive(channel)
                self.assertEqual(channel.sent, [b" "] * 3)
                self.assertEqual(len(prompts), PAGER_BOUND - 3)
                self.assertEqual(len(answers), PAGER_BOUND - 3)
                self.assertEqual(result.count(MARKER + ERASE), 3)
                self.assertTrue(result.endswith(b"end"))

    def test_real_cli_prompt_ends_before_all_pager_prompts_used(self):
        for marker_count in (0, 1, 4):
            with self.subTest(marker_count=marker_count):
                channel = SyntheticChannel(pages(marker_count))
                result, prompts, answers = self.receive(channel)
                self.assertEqual(len(prompts), PAGER_BOUND - marker_count)
                self.assertEqual(len(answers), PAGER_BOUND - marker_count)
                self.assertEqual(channel.sent, [b" "] * marker_count)
                self.assertTrue(result.endswith(b"end"))

    def test_marker_must_end_at_exact_receive_boundary(self):
        for suffix in (b" ", b"\r\n", b" trailing text"):
            with self.subTest(suffix=suffix):
                channel = SyntheticChannel([b"line\r\n" + MARKER + suffix])
                with self.assertRaisesRegex(socket.timeout, "pager awaits answer"):
                    self.receive(channel)
                self.assertEqual(channel.sent, [])

    def test_eof_without_real_prompt_returns_no_complete_response(self):
        class EOFChannel(SyntheticChannel):
            def recv(self, size):
                if not self.chunks and not self.pages:
                    return b""
                return super().recv(size)

        for truncated in (b"incomplete configuration\r\n", b"line\r\n" + MARKER):
            with self.subTest(truncated=truncated):
                result, _, _ = self.receive(EOFChannel([truncated]))
                self.assertIsNone(result)

    def test_native_error_pattern_rejects_drained_response(self):
        channel = SyntheticChannel([b"% Error: synthetic denial\r\naudit-switch#"])
        with self.assertRaises(network_cli.AnsibleConnectionFailure):
            self.receive(channel)
        self.assertEqual(channel.sent, [])

    def test_real_prompt_uses_vendor_buffer_timeout_completion(self):
        class BufferedChannel(SyntheticChannel):
            def recv(self, size):
                if not self.chunks and not self.pages:
                    raise network_cli.AnsibleCmdRespRecv()
                return super().recv(size)

        channel = BufferedChannel(pages(1))
        conn = connection(channel)
        conn._buffer_read_timeout = 0.1
        conn._command_timeout = 30
        with (
            patch.object(network_cli.signal, "signal"),
            patch.object(network_cli.signal, "setitimer") as timer,
            patch.object(network_cli.signal, "alarm"),
        ):
            result = conn.receive_paramiko(
                command=b"show configuration",
                prompts=[PROMPT] * PAGER_BOUND,
                answer=[b" "] * PAGER_BOUND,
                newline=False,
                check_all=True,
            )
        timer.assert_called_once_with(network_cli.signal.ITIMER_REAL, 0.1)
        self.assertEqual(channel.sent, [b" "])
        self.assertTrue(result.endswith(b"end"))

    def test_marker_bound_overflow_cannot_return_success(self):
        channel = SyntheticChannel(pages(PAGER_BOUND + 1))
        with self.assertRaisesRegex(socket.timeout, "pager awaits answer"):
            self.receive(channel)
        self.assertEqual(channel.sent, [b" "] * PAGER_BOUND)
        self.assertTrue(channel.waiting)


if __name__ == "__main__":
    unittest.main()
