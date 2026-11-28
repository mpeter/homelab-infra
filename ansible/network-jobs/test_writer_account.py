"""Offline account transport tests; no switch connections or live admission."""

import importlib.util
import io
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "writer_account", Path(__file__).with_name("writer_account.py")
)
assert SPEC is not None and SPEC.loader is not None
account = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(account)
FIXTURES = importlib.util.spec_from_file_location(
    "account_transport_fixtures", Path(__file__).with_name("test_port_writer.py")
)
assert FIXTURES is not None and FIXTURES.loader is not None
fixtures = importlib.util.module_from_spec(FIXTURES)
FIXTURES.loader.exec_module(fixtures)
Channel = fixtures.Channel
fragmented = fixtures.fragmented
response = fixtures.response
EXEC = "SSH@headwater#"
CONFIG = "SSH@headwater(config)#"
PASSWORD = "A1" * 16
CREATE = "username homelab_writer privilege 4 password " + PASSWORD
REMOVE = "no username homelab_writer"


def replies(leaf=CREATE):
    return [
        response("configure terminal", CONFIG),
        response(leaf, CONFIG),
        response("exit", EXEC),
    ]


class AccountTests(unittest.TestCase):
    def make_account(self, responses):
        self.channel = Channel(responses)
        self.capture = io.BytesIO()
        console = account._transport._Console(
            account._transport._CaptureChannel(self.channel, self.capture)
        )
        return account.WriterAccount(console)

    def invoke(self, instance, leaf, callback):
        if leaf == CREATE:
            instance.create_writer(PASSWORD, callback)
        else:
            instance.remove_writer(callback)

    def test_exact_create_remove_callback_and_one_attempt(self):
        for leaf in (CREATE, REMOVE):
            with self.subTest(operation=leaf.split()[0]):
                instance = self.make_account(replies(leaf))
                callback = Mock(
                    side_effect=lambda: self.assertEqual(
                        self.channel.sent, ["configure terminal\r"]
                    )
                )
                self.invoke(instance, leaf, callback)
                callback.assert_called_once_with()
                self.assertEqual(
                    self.channel.sent, ["configure terminal\r", leaf + "\r", "exit\r"]
                )
                with self.assertRaises(account.Rejected):
                    instance.remove_writer(Mock(return_value=None))
                self.assertEqual(len(self.channel.sent), 3)

    def test_password_shape_stops_before_any_command(self):
        for value in (
            None,
            {},
            "",
            "a" * 31,
            "a" * 49,
            "a" * 31 + "\r",
            "a" * 31 + "é",
            "a" * 31 + "_",
            "a" * 32 + "\n",
        ):
            with self.subTest(kind=type(value).__name__):
                instance = self.make_account(replies())
                with self.assertRaises(account.Rejected):
                    instance.create_writer(value, Mock(return_value=None))
                self.assertEqual(self.channel.sent, [])
        for size in (32, 48):
            instance = self.make_account(
                replies("username homelab_writer privilege 4 password " + "a" * size)
            )
            instance.create_writer("a" * size, Mock(return_value=None))
            self.assertEqual(len(self.channel.sent), 3)

    def test_closed_and_fixed_api(self):
        instance = self.make_account(replies())
        with self.assertRaises(TypeError):
            instance.remove_writer(Mock(), username="other")
        instance._closed = True
        for invoke in (
            lambda: instance.create_writer(PASSWORD, Mock()),
            lambda: instance.remove_writer(Mock()),
        ):
            with self.assertRaises(account.Rejected):
                invoke()
        self.assertEqual(self.channel.sent, [])

    def test_callback_failure_and_non_none_result_leave_no_leaf(self):
        for callback in (
            Mock(side_effect=OSError("intent failed")),
            *(Mock(return_value=value) for value in (False, 0, "", "saved", object())),
        ):
            instance = self.make_account(replies())
            with self.assertRaises((account.Rejected, OSError)):
                instance.create_writer(PASSWORD, callback)
            callback.assert_called_once_with()
            self.assertEqual(self.channel.sent, ["configure terminal\r"])
            with self.assertRaises(account.Rejected):
                instance.remove_writer(Mock())

    def test_async_and_awaitable_callbacks_never_run_body_or_leaf(self):
        body = Mock()
        created = []

        async def intent():
            body()

        def wrapper():
            result = intent()
            created.append(result)
            return result

        class Awaitable:
            def __await__(self):
                body()
                yield

        for callback, sent_count in (
            (intent, 0),
            (wrapper, 1),
            (Mock(return_value=Awaitable()), 1),
            ("not-callable", 0),
        ):
            instance = self.make_account(replies())
            with self.assertRaises(account.Rejected):
                instance.remove_writer(callback)
            self.assertEqual(len(self.channel.sent), sent_count)
            body.assert_not_called()
            with self.assertRaises(account.Rejected):
                instance.remove_writer(Mock())
        self.assertIsNone(created[0].cr_frame)

    def test_every_failed_boundary_captures_bytes_without_unwind(self):
        for index in range(3):
            for bad in (
                b"unexpected\r\nSSH@headwater#",
                b"% Error: denied\r\nSSH@headwater#",
                b"bad\rX\r\nSSH@headwater#",
                b"bad\x7f\r\nSSH@headwater#",
                b"x" * 65537,
                b"\xff",
                b"",
            ):
                with self.subTest(index=index, shape=len(bad)):
                    responses = replies()
                    responses[index] = [bad]
                    instance = self.make_account(responses)
                    with self.assertRaises(
                        (account.Rejected, account._syntax.Rejected, UnicodeError)
                    ):
                        instance.create_writer(PASSWORD, Mock(return_value=None))
                    self.assertEqual(len(self.channel.sent), index + 1)
                    if bad:
                        self.assertTrue(self.capture.getvalue().endswith(bad))
                    with self.assertRaises(account.Rejected):
                        instance.remove_writer(Mock())

    def test_uncertain_leaf_requires_exact_echo_and_config_prompt(self):
        for bad in (
            "other\r\n" + CONFIG,
            CREATE + "\r\nextra\r\n" + CONFIG,
            "\r\n" + CREATE + "\r\n" + CONFIG,
            CREATE + "\r\n" + EXEC,
            CREATE + "\r\n" + CONFIG + "retained",
            CREATE + "\r\n--More--\r\n" + CONFIG,
        ):
            responses = replies()
            responses[1] = fragmented(bad)
            instance = self.make_account(responses)
            with self.assertRaises((account.Rejected, account._syntax.Rejected)):
                instance.create_writer(PASSWORD, Mock(return_value=None))
            self.assertEqual(self.channel.sent, ["configure terminal\r", CREATE + "\r"])

    def test_partial_delivery_is_never_retried(self):
        for index, command in enumerate(
            ("configure terminal\r", CREATE + "\r", "exit\r")
        ):
            instance = self.make_account(replies())
            self.channel.partial_at = command
            with self.assertRaises(OSError):
                instance.create_writer(PASSWORD, Mock(return_value=None))
            self.assertEqual(len(self.channel.sent), index + 1)
            with self.assertRaises(account.Rejected):
                instance.remove_writer(Mock())

    def test_guards_before_each_send_and_after_callback(self):
        for failure, sent in ((1, 0), (2, 1), (3, 1), (4, 2)):
            instance = self.make_account(replies())
            calls = 0

            def guard(failure=failure):
                nonlocal calls
                calls += 1
                if calls == failure:
                    raise account.Rejected("source drift")

            with (
                patch.object(account, "unchanged_sources", side_effect=guard),
                self.assertRaises(account.Rejected),
            ):
                instance.remove_writer(Mock(return_value=None))
            self.assertEqual(len(self.channel.sent), sent)
        with (
            patch.object(account, "_SOURCES", {Path(__file__): "0" * 64}),
            self.assertRaises(account.Rejected),
        ):
            account.unchanged_sources()

    def test_pinned_dependency_and_self_source_bindings(self):
        self.assertEqual(
            account._SOURCES[account._WRITER_PATH],
            "892dab2b7ab444a69f3858ac2a166661c5695f126a07a55e126d159c568fa503",
        )
        bootstrap = account._BASE.parent / "network-audit/bootstrap-identity.py"
        self.assertEqual(
            account._SOURCES[bootstrap],
            "9040bc7551266f7a55d1ba46cf080edeca31b1161ac6663e16db3a29d5ed13e2",
        )
        self.assertIn(Path(account.__file__).resolve(), account._SOURCES)
        with (
            patch.object(account.hashlib, "sha256") as digest,
            self.assertRaises(RuntimeError),
        ):
            digest.return_value.hexdigest.return_value = "0" * 64
            SPEC.loader.exec_module(importlib.util.module_from_spec(SPEC))

    def test_root_enable_guards_each_send(self):
        for failure in range(1, 4):
            channel = Channel(
                [
                    fragmented("enable\r\nUser Name:"),
                    fragmented("root\r\nPassword:"),
                    fragmented("\r\n" + EXEC),
                ],
                fragmented("headwater>"),
            )
            console = account._transport._Console(
                account._transport._CaptureChannel(channel, io.BytesIO())
            )
            calls = 0

            def guard(failure=failure):
                nonlocal calls
                calls += 1
                if calls == failure:
                    raise account.Rejected("source drift")

            with (
                patch.object(account, "unchanged_sources", side_effect=guard),
                self.assertRaises(account.Rejected),
            ):
                account._enable_root(console, "root-fixture")
            self.assertEqual(len(channel.sent), failure - 1)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runtime = Path(self.temp.name)
        self.pin = self.runtime / "known_hosts"
        self.pin.write_text(account.HOST + " ssh-rsa fake\n")
        self.pin.chmod(0o600)
        self.key = Mock()
        self.key.get_name.return_value = "ssh-rsa"
        self.key.asbytes.return_value = b"fake-key"
        self.entry = SimpleNamespace(hostnames=[account.HOST], key=self.key)
        self.channel = Channel(
            [
                fragmented("enable\r\nUser Name:"),
                fragmented("root\r\nPassword:"),
                fragmented("\r\n" + EXEC),
                *replies(),
            ],
            fragmented("headwater>"),
        )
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
        self.provider = Mock(return_value="root-fixture")
        stack = self.enterContext(ExitStack())
        stack.enter_context(
            patch.object(
                account._transport, "import_module", return_value=self.paramiko
            )
        )
        stack.enter_context(
            patch.object(
                account._transport.socket, "create_connection", return_value=self.sock
            )
        )
        stack.enter_context(
            patch.object(
                account._transport.base64,
                "b64encode",
                return_value=account.FINGERPRINT[7:].encode(),
            )
        )

    def session(self):
        return account.account_session(self.pin, self.runtime, self.provider)

    def test_fixed_root_auth_enable_capture_and_closed_object(self):
        with self.session() as instance:
            self.transport.auth_password.assert_called_once_with(
                "root", "root-fixture", fallback=False
            )
            self.provider.assert_called_once_with()
            self.assertEqual(
                self.channel.sent, ["enable\r", "root\r", "root-fixture\r"]
            )
            instance.create_writer(PASSWORD, Mock(return_value=None))
        self.assertTrue(self.channel.closed)
        with self.assertRaises(account.Rejected):
            instance.remove_writer(Mock())
        capture = next(self.runtime.glob("homelab-writer-account-*/received.raw"))
        self.assertEqual(capture.stat().st_mode & 0o777, 0o600)
        self.assertEqual(capture.stat().st_nlink, 1)
        self.assertEqual(capture.parent.stat().st_mode & 0o777, 0o700)
        self.assertIn(CREATE.encode(), capture.read_bytes())
        self.assertEqual(
            self.channel.pty, {"term": "vt100", "width": 160, "height": 24}
        )

    def test_remote_mismatch_is_before_credentials(self):
        self.transport.get_remote_server_key.return_value = object()
        with self.assertRaises(account.Rejected), self.session():
            pass
        self.provider.assert_not_called()
        self.transport.auth_password.assert_not_called()

    def test_source_drift_after_provider_blocks_authentication(self):
        calls = 0

        def guard():
            nonlocal calls
            calls += 1
            if calls == 3:
                raise account.Rejected("source drift")

        with (
            patch.object(account, "unchanged_sources", side_effect=guard),
            self.assertRaises(account.Rejected),
            self.session(),
        ):
            pass
        self.provider.assert_called_once_with()
        self.transport.auth_password.assert_not_called()

    def test_pin_rejections_are_before_credentials_and_connection(self):
        for field, value in (
            ("hostnames", ["other"]),
            ("hostnames", [account.HOST, "other"]),
            ("key", None),
        ):
            with (
                patch.object(self.entry, field, value),
                self.assertRaises(account.Rejected),
                self.session(),
            ):
                pass
        with (
            patch.object(self.key, "get_name", return_value="ssh-ed25519"),
            self.assertRaises(account.Rejected),
            self.session(),
        ):
            pass
        with (
            patch.object(account._transport.base64, "b64encode", return_value=b"wrong"),
            self.assertRaises(account.Rejected),
            self.session(),
        ):
            pass
        self.pin.write_text("two\nlines\n")
        with self.assertRaises(account.Rejected), self.session():
            pass
        self.provider.assert_not_called()
        self.paramiko.Transport.assert_not_called()
        account._transport.socket.create_connection.assert_not_called()

    def test_credentials_reject_mappings_and_control_bytes(self):
        for value in (
            {"root_password": "fixture"},
            None,
            "",
            "x" * 257,
            "pw\rreload",
            "pw\x7f",
            "pwé",
        ):
            self.provider.return_value = value
            with self.assertRaises(account.Rejected), self.session():
                pass
        self.transport.auth_password.assert_not_called()

    def test_async_provider_is_closed_after_handshake_without_running(self):
        body = Mock()
        created = []

        async def provider():
            body()
            return "root-fixture"

        def wrapper():
            result = provider()
            created.append(result)
            return result

        self.provider.side_effect = wrapper
        with self.assertRaises(account.Rejected), self.session():
            pass
        self.transport.start_client.assert_called_once_with(timeout=10)
        self.transport.get_remote_server_key.assert_called_once_with()
        self.provider.assert_called_once_with()
        self.assertIsNone(created[0].cr_frame)
        body.assert_not_called()
        self.transport.auth_password.assert_not_called()

    def test_private_path_modes_symlinks_hardlinks_owner_and_checkout(self):
        for path, mode in ((self.runtime, 0o755), (self.pin, 0o644)):
            old = path.stat().st_mode & 0o777
            path.chmod(mode)
            with self.assertRaises(account.Rejected), self.session():
                pass
            path.chmod(old)
        link = self.runtime / "link"
        link.symlink_to(self.pin)
        with self.assertRaises(account.Rejected):
            account._transport._private_path(link, directory=False)
        hardlink = self.runtime / "hardlink"
        hardlink.hardlink_to(self.pin)
        with self.assertRaises(account.Rejected), self.session():
            pass
        hardlink.unlink()
        with (
            patch.object(account._transport, "_BASE", self.runtime / "a/b"),
            self.assertRaises(account.Rejected),
            self.session(),
        ):
            pass
        with (
            patch.object(
                account._transport.os, "getuid", return_value=self.pin.stat().st_uid + 1
            ),
            self.assertRaises(account.Rejected),
            self.session(),
        ):
            pass
        self.provider.assert_not_called()

    def test_root_enable_rejects_every_wrong_boundary_and_preserves_failed_read(self):
        stages = [
            fragmented("headwater>"),
            fragmented("enable\r\nUser Name:"),
            fragmented("root\r\nPassword:"),
            fragmented("\r\n" + EXEC),
        ]
        for index in range(4):
            for bad in (
                b"headwater#",
                b"homelab_writer\r\nPassword:",
                b"headwater(config)#",
                b"% denied\r\nheadwater#",
                b"x\x7f#",
                b"x\rY#",
                b"x" * 65537,
                b"\xff",
                b"",
            ):
                altered = list(stages)
                altered[index] = [bad]
                self.channel = Channel(altered[1:], altered[0])
                self.transport.open_session.return_value = self.channel
                before = set(self.runtime.glob("homelab-writer-account-*"))
                with (
                    self.assertRaises(
                        (account.Rejected, account._syntax.Rejected, UnicodeError)
                    ),
                    self.session(),
                ):
                    pass
                self.assertEqual(len(self.channel.sent), index)
                self.assertTrue(self.channel.closed)
                (directory,) = (
                    set(self.runtime.glob("homelab-writer-account-*")) - before
                )
                if bad:
                    self.assertTrue(
                        (directory / "received.raw").read_bytes().endswith(bad)
                    )


if __name__ == "__main__":
    unittest.main()
