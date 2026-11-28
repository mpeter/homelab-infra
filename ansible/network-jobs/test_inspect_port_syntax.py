"""Offline fixed-command syntax inspection and fail-closed boundaries."""

from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "inspector", Path(__file__).with_name("inspect-port-syntax.py")
)
assert SPEC is not None and SPEC.loader is not None
inspector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspector)
IF_PROMPT = "SSH@headwater(config-if-e1000-1/1/47)#"
CONFIG_PROMPT = "SSH@headwater(config)#"


class Channel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.chunks = []
        self.sent = []
        self.closed = False

    def sendall(self, value):
        self.sent.append(value)
        self.chunks = list(self.responses.pop(0))

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        chunk = self.chunks.pop(0)
        self.closed = not self.chunks
        return chunk


def reply(command, prompt):
    return [(command + "\r\n" + prompt).encode()]


def help_reply(command):
    return [
        (
            command
            + "\r\n  ASCII string or <cr>\r\n"
            + IF_PROMPT
            + command[:-1].rstrip()
        ).encode()
    ]


def replies():
    return [
        reply("configure terminal", CONFIG_PROMPT),
        reply("interface ethernet 1/1/47", IF_PROMPT),
        help_reply("port-name ?"),
        [("\r\n" + IF_PROMPT).encode()],
        help_reply("no port-name ?"),
        [("\r\n" + IF_PROMPT).encode()],
        reply("exit", CONFIG_PROMPT),
        reply("exit", "SSH@headwater#"),
    ]


class SyntaxTests(unittest.TestCase):
    def console(self, folder, responses):
        return inspector.bootstrap.Console(Channel(responses), "unused", Path(folder))

    def test_complete_fixed_sequence_with_private_help_and_no_setting(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            console = self.console(folder, replies())

            @contextmanager
            def session(*args, **kwargs):
                self.assertEqual(kwargs["user"], "root")
                self.assertIsInstance(kwargs["payload"], inspector.RootInput)
                yield console, None

            @contextmanager
            def lock(*args):
                yield

            with (
                patch.object(inspector.bootstrap, "session", session),
                patch.object(inspector, "locked_ledger", lock),
                patch.object(
                    inspector, "baseline", return_value=("fixed",)
                ) as baseline,
            ):
                result = inspector.inspect(Path("unused"), runtime, {})
            self.assertEqual(baseline.call_count, 2)
            self.assertTrue(result["configuration_mutation_absent"])
            self.assertFalse(result["serializer_proven"])
            self.assertEqual(
                console.channel.sent,
                [
                    "configure terminal\r",
                    "interface ethernet 1/1/47\r",
                    "port-name ?",
                    "\x03",
                    "no port-name ?",
                    "\x03",
                    "exit\r",
                    "exit\r",
                ],
            )
            evidence = json.loads((runtime / "syntax-evidence.json").read_text())
            self.assertEqual(set(evidence["help"]), set(inspector.HELP_COMMANDS))
            self.assertEqual(
                (runtime / "syntax-evidence.json").stat().st_mode & 0o777, 0o600
            )

    def test_fragmented_help_does_not_stop_at_first_echo_or_partial_retained_prompt(
        self,
    ):
        with tempfile.TemporaryDirectory() as folder:
            chunks = [
                b"port-name ?",
                b"\r\n  ASCII string\r\n",
                IF_PROMPT.encode(),
                b"port-",
                b"name ",
            ]
            console = self.console(folder, [chunks, [("\r\n" + IF_PROMPT).encode()]])
            self.assertEqual(
                inspector.help_query(console, "port-name ?"), "  ASCII string"
            )
            self.assertEqual(console.channel.sent, ["port-name ?", "\x03"])

    def test_observed_firmware_help_omits_question_marker(self):
        raw = "port-name \r\n  ASCII string   Port name\r\n" + IF_PROMPT + "port-name "
        for chunks in ([raw.encode()], [bytes([byte]) for byte in raw.encode()]):
            with (
                self.subTest(fragmented=len(chunks) > 1),
                tempfile.TemporaryDirectory() as folder,
            ):
                console = self.console(
                    folder, [chunks, [("\r\n" + IF_PROMPT).encode()]]
                )
                self.assertEqual(
                    inspector.help_query(console, "port-name ?"),
                    "  ASCII string   Port name",
                )
                self.assertEqual(console.channel.sent, ["port-name ?", "\x03"])

    def test_observed_literal_ctrl_c_cancellation_for_both_queries(self):
        for command in inspector.HELP_COMMANDS:
            help_raw = (
                command[:-1]
                + "\r\n  ASCII string   Port name\r\n"
                + IF_PROMPT
                + command[:-1]
            )
            clear_raw = "^C\r\n" + IF_PROMPT
            for fragmented in (False, True):
                with (
                    self.subTest(command=command, fragmented=fragmented),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    if fragmented:
                        help_chunks = [bytes([byte]) for byte in help_raw.encode()]
                        clear_chunks = [bytes([byte]) for byte in clear_raw.encode()]
                    else:
                        help_chunks = [help_raw.encode()]
                        clear_chunks = [clear_raw.encode()]
                    console = self.console(folder, [help_chunks, clear_chunks])
                    self.assertEqual(
                        inspector.help_query(console, command),
                        "  ASCII string   Port name",
                    )
                    self.assertEqual(console.channel.sent, [command, "\x03"])

    def test_clear_accepts_only_complete_known_erase_and_fresh_empty_prompt(self):
        for raw in (
            "\x08 \x08" * 9 + "\r\n" + IF_PROMPT,
            "\r\n" + IF_PROMPT,
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                console = self.console(
                    folder, [help_reply("port-name ?"), [raw.encode()]]
                )
                inspector.help_query(console, "port-name ?")
        for raw in (
            IF_PROMPT,
            "^C" + IF_PROMPT,
            "^C\r\n" + IF_PROMPT + "port-name",
            "^C\r\nSSH@headwater(config)#",
            "^C^C\r\n" + IF_PROMPT,
            "\r\n" + IF_PROMPT + "port-name",
            "\x08\r\n" + IF_PROMPT,
            "\x7f\r\n" + IF_PROMPT,
            "\r\nSSH@headwater(config)#",
            "\r" + IF_PROMPT,
            "error: bad" + "\x08 \x08" * 10 + "\r\n" + IF_PROMPT,
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                console = self.console(
                    folder, [help_reply("port-name ?"), [raw.encode()]]
                )
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, "port-name ?")
                self.assertEqual(console.channel.sent, ["port-name ?", "\x03"])

    def test_wrong_port_or_mode_or_error_never_unwinds(self):
        for body in (
            "SSH@headwater(config-if-e1000-1/1/46)#port-name",
            "SSH@headwater(config)#port-name",
            "SSH@headwater#",
            "Invalid input -> port-name",
            "Permission denied",
            "--More--",
        ):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, [[("port-name ?\r\n" + body).encode()]])
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, "port-name ?")
                self.assertEqual(console.channel.sent, ["port-name ?"])

    def test_arbitrary_commands_and_description_values_rejected_before_send(self):
        with tempfile.TemporaryDirectory() as folder:
            console = self.console(folder, [])
            for command in (
                "port-name example",
                "no port-name",
                "write memory",
                "reload",
                "port-name ?\r",
            ):
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, command)
            with self.assertRaises(inspector.Rejected):
                inspector.transition(
                    console, "interface ethernet 1/1/46", inspector.INTERFACE
                )
            self.assertEqual(console.channel.sent, [])

    def test_root_input_only_and_lazy(self):
        valid = '{"root_password":"fixture password"}'
        with patch.object(
            inspector, "credentials", return_value=json.loads(valid)
        ) as read:
            payload = inspector.RootInput()
            read.assert_not_called()
            with self.assertRaises(inspector.Rejected):
                payload["audit_password"]
            self.assertEqual(payload["root_password"], "fixture password")
            self.assertEqual(payload["root_password"], "fixture password")
            read.assert_called_once()
        for raw in (
            "",
            "{}",
            "[]",
            '{"root_password":false}',
            '{"root_password":""}',
            '{"root_password":"a","root_password":"b"}',
            '{"root_password":"a","audit_password":"b"}',
            json.dumps({"root_password": "a\n"}),
            " " * 8193,
        ):
            with (
                patch.object(inspector.sys, "stdin", io.StringIO(raw)),
                self.assertRaises(inspector.Rejected),
            ):
                inspector.credentials()

    def setup_private(self, parent):
        parent.chmod(0o700)
        runtime = parent / "runtime"
        runtime.mkdir(mode=0o700)
        ledger = parent / "brocade-persistence-ledger"
        ledger.mkdir(mode=0o700)
        lock = ledger / "lock"
        lock.touch(mode=0o600)
        return runtime, ledger, lock, {"BROCADE_RUNTIME_PRIVATE": str(parent)}

    def test_existing_lock_and_pending_guard_do_not_mutate_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, ledger, lock, env = self.setup_private(Path(folder))
            original = lock.stat().st_ino
            with inspector.locked_ledger(env, runtime):
                self.assertEqual(lock.stat().st_ino, original)
                with self.assertRaises(inspector.Rejected):
                    with inspector.locked_ledger(env, runtime):
                        self.fail("second lock admitted")
            pending = ledger / "pending.json"
            pending.write_text("private pending")
            with self.assertRaises(inspector.Rejected):
                with inspector.locked_ledger(env, runtime):
                    self.fail("pending admitted")
            self.assertEqual(pending.read_text(), "private pending")

    def test_missing_unsafe_or_hardlinked_lock_rejected_without_creation(self):
        for case in ("missing", "mode", "hardlink", "symlink", "directorymode"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                runtime, ledger, lock, env = self.setup_private(Path(folder))
                if case == "missing":
                    lock.unlink()
                elif case == "mode":
                    lock.chmod(0o644)
                elif case == "hardlink":
                    os.link(lock, ledger / "alias")
                elif case == "symlink":
                    lock.rename(ledger / "real")
                    lock.symlink_to(ledger / "real")
                else:
                    ledger.chmod(0o755)
                with self.assertRaises(inspector.Rejected):
                    with inspector.locked_ledger(env, runtime):
                        self.fail("unsafe lock admitted")
                if case == "missing":
                    self.assertFalse(lock.exists())

    def test_paths_reject_hardlinked_pin_and_checkout_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder)
            parent.chmod(0o700)
            pin = parent / "known_hosts"
            pin.touch(mode=0o600)
            env = {
                "BROCADE_KNOWN_HOSTS": str(pin),
                "BROCADE_RUNTIME_PRIVATE": str(parent),
            }
            _, runtime = inspector.paths(env)
            self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
            os.link(pin, parent / "linked-pin")
            with self.assertRaises(inspector.Rejected):
                inspector.paths(env)

    def test_fragmented_crlf_and_erase_triplets(self):
        with tempfile.TemporaryDirectory() as folder:
            raw = "port-name ?\r\n  ASCII string\r\n" + IF_PROMPT + "port-name"
            clear = "\x08 \x08" * 9 + "\r\n" + IF_PROMPT
            console = self.console(
                folder,
                [
                    [bytes([b]) for b in raw.encode()],
                    [bytes([b]) for b in clear.encode()],
                ],
            )
            self.assertEqual(
                inspector.help_query(console, "port-name ?"), "  ASCII string"
            )

    def test_full_before_and_after_exec_reads_are_ordered_and_hash_checked(self):
        version = "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE Management Module\nThe system : started=cold start"
        config = "ver 08.0.30uT7f3\nusername root password opaque\nusername homelab_audit privilege 5 password opaque\nend"
        responses = [
            [(command + "\r\n" + body + "\r\nSSH@headwater#").encode()]
            for command, body in zip(
                inspector.bootstrap.COMMANDS, (version, config, config)
            )
        ]
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            console = self.console(folder, responses + replies() + responses)
            digest = hashlib.sha256((config + "\n").encode()).hexdigest()

            @contextmanager
            def session(*args, **kwargs):
                yield console, None

            @contextmanager
            def lock(*args):
                yield

            with (
                patch.object(inspector, "BASELINE_SHA256", digest),
                patch.object(inspector.bootstrap, "session", session),
                patch.object(inspector, "locked_ledger", lock),
            ):
                inspector.inspect(Path("unused"), runtime, {})
            reads = [command + "\r" for command in inspector.bootstrap.COMMANDS]
            self.assertEqual(console.channel.sent[:3], reads)
            self.assertEqual(console.channel.sent[-3:], reads)
            self.assertEqual(len(inspector.BASELINE_SHA256), 64)

    def test_wrong_hash_stops_before_configuration_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            console = self.console(folder, [])

            @contextmanager
            def session(*args, **kwargs):
                yield console, None

            @contextmanager
            def lock(*args):
                yield

            with (
                patch.object(inspector.bootstrap, "session", session),
                patch.object(inspector, "locked_ledger", lock),
                patch.object(inspector.collector, "read_command", return_value="body"),
                patch.object(
                    inspector.collector, "baseline", return_value=("changed",)
                ),
            ):
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, {})
            self.assertEqual(console.channel.sent, [])

    def test_changed_canonical_baseline_rejected(self):
        with (
            patch.object(inspector.collector, "read_command", return_value="body"),
            patch.object(inspector.collector, "baseline", return_value=("changed",)),
        ):
            with self.assertRaises(inspector.Rejected):
                inspector.baseline(None)


if __name__ == "__main__":
    unittest.main()
