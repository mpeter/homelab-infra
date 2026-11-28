"""Offline tests for the real fixed writer class and pinned SSH session."""

from contextlib import ExitStack
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "port_writer", Path(__file__).with_name("port_writer.py")
)
assert SPEC is not None and SPEC.loader is not None
writer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(writer)
EXEC = "SSH@headwater#"
CONFIG = "SSH@headwater(config)#"
INTERFACE = "SSH@headwater(config-if-e1000-1/1/47)#"
SET = "port-name homelab-description-exercise"
CLEAR = "no port-name"


def fragmented(text):
    raw = text.encode("ascii")
    return [raw[index : index + 1] for index in range(len(raw))]


def response(command, prompt):
    return fragmented(command + "\r\n" + prompt)


class Channel:
    def __init__(self, replies=(), initial=()):
        self.replies = list(replies)
        self.chunks = list(initial)
        self.sent = []
        self.partial_at = None
        self.closed = False

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        data = self.chunks.pop(0)
        self.closed = not self.chunks
        return data

    def sendall(self, command):
        self.sent.append(command)
        if command == self.partial_at:
            raise OSError("partial delivery")
        self.chunks = list(self.replies.pop(0))
        self.closed = False

    def settimeout(self, value):
        self.timeout = value

    def get_pty(self, **kwargs):
        self.pty = kwargs

    def invoke_shell(self):
        pass

    def close(self):
        self.closed = True


def replies(leaf=SET):
    return [
        response("configure terminal", CONFIG),
        response("interface ethernet 1/1/47", INTERFACE),
        response(leaf, INTERFACE),
        response("exit", CONFIG),
        response("exit", EXEC),
    ]


class WriterTests(unittest.TestCase):
    def make_writer(self, responses):
        self.channel = Channel(responses)
        self.capture = io.BytesIO()
        console = writer._Console(writer._CaptureChannel(self.channel, self.capture))
        return writer.PortWriter(console)

    def test_both_exact_sequences_and_second_attempt_refused(self):
        for leaf, method in ((SET, "set_description"), (CLEAR, "clear_description")):
            with self.subTest(leaf=leaf):
                instance = self.make_writer(replies(leaf))
                callback = Mock(
                    side_effect=lambda: self.assertEqual(len(self.channel.sent), 2)
                )
                getattr(instance, method)(callback)
                callback.assert_called_once_with()
                self.assertEqual(
                    self.channel.sent,
                    [
                        "configure terminal\r",
                        "interface ethernet 1/1/47\r",
                        leaf + "\r",
                        "exit\r",
                        "exit\r",
                    ],
                )
                self.assertIn(leaf.encode(), self.capture.getvalue())
                with self.assertRaises(writer.Rejected):
                    instance.clear_description(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), 5)

    def test_each_mode_boundary_failure_stops_without_unwind(self):
        for index in range(5):
            for bad in (
                b"unexpected\r\nSSH@headwater#",
                b"exit\r\nSSH@headwater(config-if-e1000-1/1/47)#retained",
                b"% Error: denied\r\nSSH@headwater#",
                b"bad\rX\r\nSSH@headwater#",
                b"bad\x7f\r\nSSH@headwater#",
                b"x" * 65537,
                b"\xff",
                b"",
            ):
                with self.subTest(index=index, bad=bad[:30]):
                    responses = replies()
                    responses[index] = [bad]
                    instance = self.make_writer(responses)
                    with self.assertRaises(
                        (writer.Rejected, writer._syntax.Rejected, UnicodeError)
                    ):
                        instance.set_description(Mock(return_value=None))
                    self.assertEqual(len(self.channel.sent), index + 1)
                    self.assertEqual(
                        self.capture.getvalue()[-len(bad) :] if bad else b"", bad
                    )
                    with self.assertRaises(writer.Rejected):
                        instance.clear_description(Mock(return_value=None))

    def test_leaf_requires_exact_echo_and_no_extra_lines(self):
        for bad in (
            "other\r\n" + INTERFACE,
            SET + "\r\nextra\r\n" + INTERFACE,
            "\r\n" + SET + "\r\n" + INTERFACE,
            SET + "\r\n" + CONFIG,
            SET + "\r\n" + INTERFACE + "retained",
            SET + "\r\n--More--\r\n" + INTERFACE,
        ):
            with self.subTest(bad=bad):
                responses = replies()
                responses[2] = fragmented(bad)
                instance = self.make_writer(responses)
                with self.assertRaises((writer.Rejected, writer._syntax.Rejected)):
                    instance.set_description(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), 3)

    def test_callback_failure_drops_before_leaf(self):
        instance = self.make_writer(replies())
        with self.assertRaises(OSError):
            instance.set_description(Mock(side_effect=OSError("intent failed")))
        self.assertEqual(len(self.channel.sent), 2)
        with self.assertRaises(writer.Rejected):
            instance.set_description(Mock(return_value=None))

    def test_non_none_callback_results_stop_before_leaf(self):
        for value in (False, True, 0, "", "intent saved", object()):
            with self.subTest(value=value):
                instance = self.make_writer(replies())
                callback = Mock(return_value=value)
                with self.assertRaises(writer.Rejected):
                    instance.set_description(callback)
                callback.assert_called_once_with()
                self.assertEqual(len(self.channel.sent), 2)
                with self.assertRaises(writer.Rejected):
                    instance.clear_description(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), 2)

    def test_async_callback_and_coroutine_wrapper_are_not_executed(self):
        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                body = Mock()
                created = []

                async def intent():
                    body()

                def wrapper():
                    result = intent()
                    created.append(result)
                    return result

                instance = self.make_writer(replies())
                with self.assertRaises(writer.Rejected):
                    instance.set_description(wrapper if wrapped else intent)
                body.assert_not_called()
                if wrapped:
                    self.assertIsNone(created[0].cr_frame)
                self.assertEqual(len(self.channel.sent), 2)
                with self.assertRaises(writer.Rejected):
                    instance.clear_description(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), 2)

    def test_wrapper_returning_custom_awaitable_is_not_awaited(self):
        body = Mock()

        class IntentAwaitable:
            def __await__(self):
                body()
                yield

        instance = self.make_writer(replies())
        callback = Mock(return_value=IntentAwaitable())
        with self.assertRaises(writer.Rejected):
            instance.clear_description(callback)
        callback.assert_called_once_with()
        body.assert_not_called()
        self.assertEqual(len(self.channel.sent), 2)
        with self.assertRaises(writer.Rejected):
            instance.set_description(Mock(return_value=None))
        self.assertEqual(len(self.channel.sent), 2)

    def test_partial_delivery_never_retries(self):
        for index, command in enumerate(
            (
                "configure terminal\r",
                "interface ethernet 1/1/47\r",
                SET + "\r",
                "exit\r",
            )
        ):
            with self.subTest(command=command):
                instance = self.make_writer(replies())
                self.channel.partial_at = command
                with self.assertRaises(OSError):
                    instance.set_description(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), index + 1)
                with self.assertRaises(writer.Rejected):
                    instance.clear_description(Mock(return_value=None))

    def test_source_checks_at_every_send_and_after_callback(self):
        for failure in range(1, 7):
            with self.subTest(failure=failure):
                instance = self.make_writer(replies())
                calls = 0

                def check():
                    nonlocal calls
                    calls += 1
                    if calls == failure:
                        raise writer.Rejected("source drift")

                with patch.object(writer, "unchanged_sources", side_effect=check):
                    with self.assertRaises(writer.Rejected):
                        instance.set_description(Mock(return_value=None))
                self.assertEqual(
                    len(self.channel.sent), (0, 1, 2, 2, 3, 4)[failure - 1]
                )

    def test_source_hash_change_is_rejected(self):
        with patch.object(writer, "_SOURCES", {Path(__file__): "0" * 64}):
            with self.assertRaises(writer.Rejected):
                writer.unchanged_sources()

    def test_fixed_api_rejects_arguments_and_missing_callback(self):
        instance = self.make_writer(replies())
        with self.assertRaises(TypeError):
            instance.set_description(Mock(), "evil\rreload")
        with self.assertRaises(TypeError):
            instance.clear_description(Mock(), port="1/1/48")
        with self.assertRaises(writer.Rejected):
            instance.set_description("evil\rreload")
        self.assertEqual(self.channel.sent, [])


class BoundedChannelRequestTests(unittest.TestCase):
    def test_withheld_channel_reply_is_interrupted_at_deadline(self):
        released = threading.Event()
        channel = SimpleNamespace(close=released.set)
        transport = SimpleNamespace(sock=Mock())

        def withheld_reply():
            released.wait()

        started = time.monotonic()
        with self.assertRaisesRegex(TimeoutError, "SSH channel setup"):
            writer._bounded_channel_request(
                channel, transport, withheld_reply, started + 0.02
            )

        self.assertLess(time.monotonic() - started, 0.5)
        transport.sock.shutdown.assert_called_once_with(writer.socket.SHUT_RDWR)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runtime = Path(self.temp.name)
        self.pin = self.runtime / "known_hosts"
        self.pin.write_text(writer.HOST + " ssh-rsa fake\n")
        self.pin.chmod(0o600)
        self.key = Mock()
        self.key.get_name.return_value = "ssh-rsa"
        self.key.asbytes.return_value = b"fake-key"
        self.entry = SimpleNamespace(hostnames=[writer.HOST], key=self.key)
        self.channel = Channel(replies(), fragmented(EXEC))
        self.transport = Mock()
        self.transport.__enter__ = Mock(return_value=self.transport)
        self.transport.__exit__ = Mock(return_value=False)
        self.transport.get_remote_server_key.return_value = self.key
        self.transport.open_session.return_value = self.channel
        self.paramiko = SimpleNamespace(
            hostkeys=SimpleNamespace(
                HostKeyEntry=SimpleNamespace(from_line=Mock(return_value=self.entry))
            ),
            Transport=Mock(return_value=self.transport),
        )
        self.sock = Mock()
        self.sock.__enter__ = Mock(return_value=self.sock)
        self.sock.__exit__ = Mock(return_value=False)
        self.provider = Mock(return_value="writer-secret")
        stack = self.enterContext(ExitStack())
        stack.enter_context(
            patch.object(writer, "import_module", return_value=self.paramiko)
        )
        stack.enter_context(
            patch.object(writer.socket, "create_connection", return_value=self.sock)
        )
        stack.enter_context(
            patch.object(
                writer.base64, "b64encode", return_value=writer.FINGERPRINT[7:].encode()
            )
        )

    def session(self):
        return writer.writer_session(self.pin, self.runtime, self.provider)

    def test_fixed_identity_pty_and_capture_permissions(self):
        with self.session() as instance:
            self.transport.auth_password.assert_called_once_with(
                "homelab_writer", "writer-secret", fallback=False
            )
            self.assertEqual(
                self.channel.pty, {"term": "vt100", "width": 160, "height": 24}
            )
            instance.set_description(Mock(return_value=None))
        self.assertTrue(self.channel.closed)
        with self.assertRaises(writer.Rejected):
            instance.clear_description(Mock(return_value=None))
        capture = next(self.runtime.glob("homelab-writer-*/received.raw"))
        self.assertEqual(capture.stat().st_mode & 0o777, 0o600)
        self.assertEqual(capture.parent.stat().st_mode & 0o777, 0o700)
        self.assertIn(SET.encode(), capture.read_bytes())

    def test_host_mismatch_never_reads_credentials(self):
        self.transport.get_remote_server_key.return_value = object()
        with self.assertRaises(writer.Rejected), self.session():
            pass
        self.provider.assert_not_called()
        self.transport.auth_password.assert_not_called()

    def test_rejected_pin_shape_and_fingerprint_do_not_authenticate(self):
        for field, value in (
            ("hostnames", ["other"]),
            ("hostnames", [writer.HOST, "other"]),
            ("key", None),
        ):
            with (
                self.subTest(field=field, value=value),
                patch.object(self.entry, field, value),
            ):
                with self.assertRaises(writer.Rejected), self.session():
                    pass
        with patch.object(self.key, "get_name", return_value="ssh-ed25519"):
            with self.assertRaises(writer.Rejected), self.session():
                pass
        with patch.object(writer.base64, "b64encode", return_value=b"wrong"):
            with self.assertRaises(writer.Rejected), self.session():
                pass
        self.provider.assert_not_called()

    def test_credentials_reject_root_audit_mapping_and_injection(self):
        for value in (
            {"root_password": "secret"},
            {"writer_password": "secret"},
            {"audit_password": "secret"},
            None,
            "",
            "x" * 257,
            "pw\rreload",
            "pw\x7f",
            "pw\u00e9",
        ):
            with self.subTest(value=repr(value)[:50]):
                self.provider.return_value = value
                with self.assertRaises(writer.Rejected), self.session():
                    pass
        self.transport.auth_password.assert_not_called()

    def test_private_path_rejects_modes_symlink_and_checkout(self):
        self.runtime.chmod(0o755)
        with self.assertRaises(writer.Rejected), self.session():
            pass
        self.runtime.chmod(0o700)
        self.pin.chmod(0o644)
        with self.assertRaises(writer.Rejected), self.session():
            pass
        self.pin.chmod(0o600)
        link = self.runtime / "link"
        link.symlink_to(self.pin)
        with self.assertRaises(writer.Rejected):
            writer._private_path(link, directory=False)
        with patch.object(writer, "_BASE", self.runtime / "a/b"):
            with self.assertRaises(writer.Rejected):
                writer._private_path(self.runtime, directory=True)
        self.provider.assert_not_called()

    def test_enable_challenges_and_each_failed_boundary(self):
        stages = [
            fragmented("headwater>"),
            fragmented("enable\r\nUser Name:"),
            fragmented("homelab_writer\r\nPassword:"),
            fragmented("\r\nheadwater#"),
        ]
        self.channel = Channel(stages[1:], stages[0])
        self.transport.open_session.return_value = self.channel
        with self.session():
            pass
        self.assertEqual(
            self.channel.sent, ["enable\r", "homelab_writer\r", "writer-secret\r"]
        )
        for index in range(4):
            for bad in (
                b"headwater(config)#",
                b"User Name:bad",
                b"% denied\r\nheadwater#",
                b"x\x7f#",
                b"x\rY#",
                b"x" * 65537,
                b"",
                b"headwater#extra",
            ):
                with self.subTest(index=index, bad=bad[:20]):
                    altered = list(stages)
                    altered[index] = [bad]
                    self.channel = Channel(altered[1:], altered[0])
                    self.transport.open_session.return_value = self.channel
                    with (
                        self.assertRaises((writer.Rejected, writer._syntax.Rejected)),
                        self.session(),
                    ):
                        pass
                    self.assertEqual(len(self.channel.sent), index)
                    self.assertTrue(self.channel.closed)


if __name__ == "__main__":
    unittest.main()
