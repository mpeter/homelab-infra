"""Offline identity-preflight safety gates; no transport or credentials used."""

import importlib.util
import hashlib
import fcntl
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
import io
import os
from pathlib import Path
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "bootstrap", Path(__file__).with_name("bootstrap-identity.py")
)
assert SPEC is not None and SPEC.loader is not None
bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bootstrap)
CONFIG = "\n".join(
    (
        "ver 08.0.30uT7f3",
        "username root password encrypted-baseline",
        "aaa authentication login default local",
        "aaa authentication enable default local",
        "vlan 1",
        "end",
    )
)
VERSION = "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE"


class Channel:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = []
        self.closed = False

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        value = self.chunks.pop(0)
        if not self.chunks:
            self.closed = True
        return value

    def sendall(self, value):
        self.sent.append(value)


class BoundedChannelRequestTests(unittest.TestCase):
    def test_withheld_channel_reply_is_interrupted_at_deadline(self):
        released = threading.Event()
        channel = types.SimpleNamespace(close=released.set)
        transport = types.SimpleNamespace(sock=Mock())

        def withheld_reply():
            released.wait()

        started = time.monotonic()
        with self.assertRaisesRegex(TimeoutError, "SSH channel setup"):
            bootstrap._bounded_channel_request(
                channel, transport, withheld_reply, started + 0.02
            )

        self.assertLess(time.monotonic() - started, 0.5)
        transport.sock.shutdown.assert_called_once_with(bootstrap.socket.SHUT_RDWR)


class PreflightTests(unittest.TestCase):
    def test_failed_diagnostic_write_preserves_sanitized_exit(self):
        with tempfile.TemporaryDirectory() as folder:
            stderr = io.StringIO()
            with (
                patch("sys.argv", ["bootstrap-identity.py"]),
                patch.object(
                    bootstrap, "paths", return_value=(Path(folder), Path(folder))
                ),
                patch.object(
                    bootstrap, "preflight", side_effect=RuntimeError("secret-fixture")
                ),
                patch.object(
                    bootstrap.os, "open", side_effect=OSError("storage-fixture")
                ),
                patch.object(bootstrap.sys, "stderr", stderr),
            ):
                self.assertEqual(bootstrap.main(), 2)
            self.assertNotIn("secret-fixture", stderr.getvalue())
            self.assertNotIn("storage-fixture", stderr.getvalue())
            self.assertIn("Rejected at read-only-preflight", stderr.getvalue())

    def test_complete_agreed_baseline(self):
        self.assertEqual(bootstrap.baseline(VERSION, CONFIG, CONFIG)[-1], "end")
        startup = (
            "!\nStartup-config data location is flash memory\n!\nStartup configuration:\n!\n"
            + CONFIG
        )
        self.assertEqual(bootstrap.baseline(VERSION, CONFIG, startup)[-1], "end")

    def test_indentation_and_model_are_not_normalized_away(self):
        indented = CONFIG.replace("vlan 1", "vlan 1\n tagged ethe 1/1/48")
        changed = indented.replace(" tagged", "tagged")
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline(VERSION, indented, changed)
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline(
                VERSION.replace("ICX6610-48P", "ICX6450"), CONFIG, CONFIG
            )

    def test_terminal_erasure_preserves_configuration_indentation(self):
        raw = " tagged ethe 1/1/48\r\n--More--" + "\x08" * 8 + " " * 8
        self.assertEqual(bootstrap.cleaned(raw), " tagged ethe 1/1/48\n")
        self.assertEqual(bootstrap.cleaned("bad\rver"), "ver")
        self.assertEqual(
            bootstrap.cleaned(" \tLicense: model"), "        License: model"
        )
        for control in ("\x1b[D", "\x1b[2K"):
            with self.assertRaises(bootstrap.Rejected):
                bootstrap.cleaned("vlan 12" + control + "3")
        self.assertEqual(bootstrap.cleaned("\x1b[31mvlan 1\x1b[0m"), "vlan 1")

    def test_incomplete_or_wrong_release(self):
        for content in (
            CONFIG.removesuffix("end"),
            CONFIG.replace("08.0.30uT7f3", "08.0.31"),
            CONFIG + "\nother",
        ):
            with self.subTest(content=content), self.assertRaises(bootstrap.Rejected):
                bootstrap.baseline(VERSION, content, content)
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline("Version unrelated", CONFIG, CONFIG)
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline(
                VERSION.replace("uT7f3", "uT7f3-wrong-build"), CONFIG, CONFIG
            )

    def test_conflict_overrides_and_unsaved(self):
        for extra in (
            "username homelab_audit privilege 5 password existing",
            "privilege configure level 5",
            "aaa authorization commands 5 default local",
        ):
            content = CONFIG.replace("vlan 1", extra + "\nvlan 1")
            with self.subTest(extra=extra), self.assertRaises(bootstrap.Rejected):
                bootstrap.baseline(VERSION, content, content)
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline(VERSION, CONFIG, CONFIG.replace("vlan 1", "vlan 2"))
        content = CONFIG.replace(
            "aaa authentication enable default local",
            "aaa authentication enable default radius",
        )
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.baseline(VERSION, content, content)

    def test_exact_account_delta_and_unrelated_change(self):
        before = bootstrap.configuration(CONFIG)
        account = "username homelab_audit privilege 5 password private-representation"
        after = (*before[:-1], account, "end")
        bootstrap.account_delta(before, after)
        for bad in (
            (*after[:-1], "vlan 2", "end"),
            tuple(reversed(after)),
            (*before[:-1], account.replace("privilege 5", "privilege 0"), "end"),
            (*before[:-1], account, account, "end"),
        ):
            with self.subTest(bad=bad), self.assertRaises(bootstrap.Rejected):
                bootstrap.account_delta(before, bad)

    def test_pager_split_and_private_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            channel = Channel(
                [
                    b"show running-config\r\nver 08.0.30uT7f3\r\n--Mo",
                    b"re--" + b"\x08" * 8 + b"        \r\nend\r\nheadwater#",
                ]
            )
            console = bootstrap.Console(channel, "unused", runtime)
            result = console.command("show running-config")
            self.assertIn("end", result)
            self.assertEqual(channel.sent, ["show running-config\r", " "])
            capture = runtime / "capture-01.txt"
            self.assertEqual(capture.stat().st_mode & 0o777, 0o600)
            self.assertIn("--More--", capture.read_text())

    def test_error_incomplete_echo_and_unexpected_prompt(self):
        for text in (
            "show version\n% Invalid input\nheadwater#",
            "show version\nSW: Version 08.0.30uT7f3",
            "show unrelated\nSW: Version 08.0.30uT7f3\nheadwater#",
            "show version\nSW: Version 08.0.30uT7f3\nheadwater>",
        ):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as folder:
                console = bootstrap.Console(
                    Channel([text.encode()]), "unused", Path(folder)
                )
                with self.assertRaises(bootstrap.Rejected):
                    console.command("show version")

    def test_enable_requires_separate_username_and_password(self):
        class Interactive(Channel):
            def recv(self, size):
                return self.chunks.pop(0)

        with tempfile.TemporaryDirectory() as folder:
            channel = Interactive(
                [
                    b"SSH@headwater>",
                    b"enable\nUser Name:",
                    b"root\nPassword:",
                    b"\nSSH@headwater#",
                ]
            )
            bootstrap.Console(channel, "fixture-only", Path(folder)).enable()
            self.assertEqual(channel.sent, ["enable\r", "root\r", "fixture-only\r"])

    def test_audit_enable_uses_only_audit_identity_and_credential(self):
        class Interactive(Channel):
            def recv(self, size):
                return self.chunks.pop(0)

        with tempfile.TemporaryDirectory() as folder:
            channel: Channel = Interactive(
                [
                    b"SSH@headwater>",
                    b"enable\nUser Name:",
                    b"homelab_audit\nPassword:",
                    b"\nSSH@headwater#",
                ]
            )
            bootstrap.Console(channel, "audit-fixture", Path(folder)).enable(
                username=bootstrap.USER
            )
            self.assertEqual(
                channel.sent, ["enable\r", "homelab_audit\r", "audit-fixture\r"]
            )
        with tempfile.TemporaryDirectory() as folder:
            channel = Channel([b"SSH@headwater#"])
            bootstrap.Console(channel, "unused", Path(folder)).enable(
                username=bootstrap.USER
            )
            self.assertEqual(channel.sent, [])

    def test_host_mismatch_rejected_before_credentials(self):
        key = MagicMock()
        key.get_name.return_value = "ssh-rsa"
        key.asbytes.return_value = b"fixture-key"
        entry = types.SimpleNamespace(hostnames=[bootstrap.HOST], key=key)
        transport = MagicMock()
        transport.__enter__.return_value = transport
        transport.get_remote_server_key.return_value = object()
        paramiko = types.SimpleNamespace(
            SSHClient=MagicMock(),
            RejectPolicy=MagicMock(),
            hostkeys=types.SimpleNamespace(
                HostKeyEntry=types.SimpleNamespace(from_line=lambda line: entry)
            ),
            Transport=MagicMock(return_value=transport),
        )
        import base64
        import hashlib

        fingerprint = "SHA256:" + base64.b64encode(
            hashlib.sha256(b"fixture-key").digest()
        ).decode().rstrip("=")
        with tempfile.TemporaryDirectory() as folder:
            pin = Path(folder) / "known_hosts"
            pin.write_text("fixture pin\n")
            with (
                patch.dict("sys.modules", {"paramiko": paramiko}),
                patch.object(bootstrap, "FINGERPRINT", fingerprint),
                patch.object(
                    bootstrap.socket, "create_connection", return_value=MagicMock()
                ),
                patch.object(bootstrap.sys, "stdin") as stdin,
            ):
                with self.assertRaises(bootstrap.Rejected):
                    bootstrap.preflight(pin, Path(folder))
                stdin.read.assert_not_called()
                transport.auth_password.assert_not_called()
                paramiko.SSHClient.return_value.set_missing_host_key_policy.assert_called_once()

    def test_unadmitted_write_modes_never_reach_preflight(self):
        for flag in ("--apply", "--rollback"):
            with (
                patch("sys.argv", ["bootstrap-identity.py", flag]),
                patch.object(bootstrap, "paths") as paths,
                patch.object(bootstrap, "preflight") as preflight,
            ):
                self.assertEqual(bootstrap.main(), 2)
                paths.assert_not_called()
                preflight.assert_not_called()


class CliMutationGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.parent = Path(self.temporary.name)
        self.runtime = self.parent / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.ledger = self.parent / "brocade-persistence-ledger"
        self.ledger.mkdir(mode=0o700)
        self.lock = self.ledger / "lock"
        self.lock.touch(mode=0o600)
        self.env = {"BROCADE_RUNTIME_PRIVATE": str(self.parent)}

    def invoke(self, flag, *, expected=2, action=None):
        with (
            patch("sys.argv", ["bootstrap-identity.py", *([flag] if flag else [])]),
            patch.dict(bootstrap.os.environ, self.env, clear=True),
            patch.object(bootstrap, "admission"),
            patch.object(bootstrap, "paths", return_value=(self.parent, self.runtime)),
            patch.object(bootstrap, "apply", side_effect=action) as apply,
            patch.object(
                bootstrap, "explicit_rollback", side_effect=action
            ) as rollback,
            patch.object(bootstrap, "preflight") as preflight,
            patch.object(bootstrap, "session") as session,
            patch.object(bootstrap.sys, "stdin") as credentials,
            patch.object(bootstrap.socket, "create_connection") as transport,
            patch.object(bootstrap.sys, "stderr", io.StringIO()),
            patch.object(bootstrap.sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(bootstrap.main(), expected)
            session.assert_not_called()
            credentials.read.assert_not_called()
            transport.assert_not_called()
            if expected == 2:
                apply.assert_not_called()
                rollback.assert_not_called()
                preflight.assert_not_called()
            elif flag == "--apply":
                apply.assert_called_once()
            elif flag == "--rollback":
                rollback.assert_called_once()
            else:
                preflight.assert_called_once()

    def test_pending_any_entry_blocks_both_mutating_routes(self):
        pending = self.ledger / "pending.json"
        for kind in ("regular", "malformed", "dangling-symlink", "directory"):
            with self.subTest(kind=kind):
                if kind == "dangling-symlink":
                    pending.symlink_to(self.parent / "missing")
                elif kind == "directory":
                    pending.mkdir()
                else:
                    pending.write_text("{}" if kind == "regular" else "{")
                for flag in ("--apply", "--rollback"):
                    self.invoke(flag)
                if kind == "directory":
                    pending.rmdir()
                else:
                    pending.unlink()

    def test_competing_lock_blocks_both_routes(self):
        with self.lock.open("r+") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for flag in ("--apply", "--rollback"):
                self.invoke(flag)

    def test_lock_is_held_through_entire_mutating_call_and_released(self):
        def assert_held(*args):
            with self.lock.open("r+") as contender:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)

        for flag in ("--apply", "--rollback"):
            self.invoke(flag, expected=0, action=assert_held)
            with self.lock.open("r+") as contender:
                fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_read_only_preflight_ignores_pending_and_competing_lock(self):
        (self.ledger / "pending.json").write_text("{")
        with self.lock.open("r+") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.invoke(None, expected=0)

    def test_unsafe_modes_are_rejected(self):
        for path in (self.parent, self.runtime, self.ledger, self.lock):
            with self.subTest(path=path):
                original = path.stat().st_mode & 0o777
                path.chmod(0o755 if path.is_dir() else 0o644)
                for flag in ("--apply", "--rollback"):
                    self.invoke(flag)
                path.chmod(original)

    def test_lock_symlink_hardlink_and_fifo_are_rejected(self):
        retained = self.ledger / "retained"
        self.lock.rename(retained)
        for kind in ("symlink", "hardlink", "fifo"):
            with self.subTest(kind=kind):
                if kind == "symlink":
                    self.lock.symlink_to(retained)
                elif kind == "hardlink":
                    os.link(retained, self.lock)
                else:
                    os.mkfifo(self.lock, mode=0o600)
                for flag in ("--apply", "--rollback"):
                    self.invoke(flag)
                self.lock.unlink()

    def test_symlinked_parent_and_runtime_outside_parent_are_rejected(self):
        alias = self.parent / "alias"
        alias.symlink_to(self.parent, target_is_directory=True)
        self.env["BROCADE_RUNTIME_PRIVATE"] = str(alias)
        self.invoke("--apply")
        self.env["BROCADE_RUNTIME_PRIVATE"] = str(self.runtime)
        self.invoke("--rollback")

    def test_new_ledger_and_lock_are_durable_before_mutation(self):
        self.lock.unlink()
        self.ledger.rmdir()
        with patch.object(
            bootstrap, "sync_directory", wraps=bootstrap.sync_directory
        ) as sync:

            def assert_durable(*args):
                self.assertEqual(
                    [call.args[0] for call in sync.call_args_list],
                    [self.parent, self.ledger],
                )
                self.assertEqual(self.ledger.stat().st_mode & 0o777, 0o700)
                self.assertEqual(self.lock.stat().st_mode & 0o777, 0o600)

            self.invoke("--apply", expected=0, action=assert_durable)


class GuardedWriteTests(unittest.TestCase):
    env = {
        "BROCADE_BOOTSTRAP_ADMITTED": "yes",
        "BROCADE_ROOT_RESCUE_VERIFIED": "yes",
        "BROCADE_BOOTSTRAP_BASELINE_SHA256": hashlib.sha256(
            (CONFIG + "\n").encode()
        ).hexdigest(),
    }
    before = bootstrap.configuration(CONFIG)
    account = "username homelab_audit privilege 5 password encrypted 8 opaque-value"
    after = CONFIG.replace("vlan 1", account + "\nvlan 1")
    payload = {"root_password": "root-fixture", "audit_password": "A" * 32}

    def test_recovered_hash_mismatch_prevents_creation(self):
        console = MagicMock()
        console.command.side_effect = [VERSION, CONFIG, CONFIG]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session([console], *a, **k),
            ),
            self.assertRaisesRegex(bootstrap.Rejected, "baseline hash mismatch"),
        ):
            bootstrap.apply(
                Path(folder),
                Path(folder),
                {**self.env, "BROCADE_BOOTSTRAP_BASELINE_SHA256": "0" * 64},
            )
        console.configure.assert_not_called()

    def test_admission_window_and_rescue(self):
        for hour, minute, allowed in (
            (22, 59, False),
            (23, 0, True),
            (0, 0, True),
            (2, 59, True),
            (3, 0, False),
            (4, 0, False),
        ):
            now = datetime(
                2026, 10, 8, hour, minute, tzinfo=ZoneInfo("America/New_York")
            )
            with self.subTest(hour=hour, minute=minute):
                if allowed:
                    bootstrap.admission(self.env, now)
                else:
                    with self.assertRaises(bootstrap.Rejected):
                        bootstrap.admission(self.env, now)
        for missing in self.env:
            with self.assertRaises(bootstrap.Rejected):
                bootstrap.admission(
                    {key: value for key, value in self.env.items() if key != missing},
                    now,
                )

    def test_secret_shape_rejected(self):
        import json

        for password in ("A" * 31, "A" * 49, "a" * 31 + ";", "a" * 31 + "é", 123):
            with (
                patch.object(
                    bootstrap.sys,
                    "stdin",
                    io.StringIO(
                        json.dumps({**self.payload, "audit_password": password})
                    ),
                ),
                self.assertRaises(bootstrap.Rejected),
            ):
                bootstrap.credentials("apply")
        for data in ({"root_password": "fixture"}, {**self.payload, "extra": "value"}):
            with (
                patch.object(bootstrap.sys, "stdin", io.StringIO(json.dumps(data))),
                self.assertRaises(bootstrap.Rejected),
            ):
                bootstrap.credentials("apply")

    def test_duplicate_credential_field_rejected(self):
        payload = (
            '{"root_password":"first","root_password":"second","audit_password":"'
            + "A" * 32
            + '"}'
        )
        with (
            patch.object(bootstrap.sys, "stdin", io.StringIO(payload)),
            self.assertRaisesRegex(bootstrap.Rejected, "duplicate"),
        ):
            bootstrap.credentials("apply")

    def test_fixed_configuration_command_and_exit(self):
        class Interactive(Channel):
            def recv(self, size):
                return self.chunks.pop(0)

        command = "username homelab_audit privilege 5 password " + "A" * 32
        with tempfile.TemporaryDirectory() as folder:
            channel: Channel = Interactive(
                [
                    b"configure terminal\nheadwater(config)#",
                    (command + "\nheadwater(config)#").encode(),
                    b"exit\nheadwater#",
                ]
            )
            bootstrap.Console(channel, "unused", Path(folder)).configure(command)
            self.assertEqual(
                channel.sent, ["configure terminal\r", command + "\r", "exit\r"]
            )
            self.assertEqual(len(list(Path(folder).glob("capture-*.txt"))), 3)
        with tempfile.TemporaryDirectory() as folder:
            channel = Channel([])
            with self.assertRaises(bootstrap.Rejected):
                bootstrap.Console(channel, "unused", Path(folder)).configure(
                    "write memory"
                )
            self.assertEqual(channel.sent, [])
        with tempfile.TemporaryDirectory() as folder:
            channel = Interactive(
                [
                    b"configure terminal\nheadwater(config)#",
                    b"bad command\n% Invalid input\nheadwater(config)#",
                    b"exit\nheadwater#",
                ]
            )
            with self.assertRaises(bootstrap.Rejected):
                bootstrap.Console(channel, "unused", Path(folder)).configure(command)
            self.assertEqual(channel.sent[-1], "exit\r")

    def test_exact_privileged_unavailability_requires_root_control(self):
        observed = (
            b"configure terminal\r\nInvalid input -> configure terminal\r\n"
            b"Type ? for a list\r\nSSH@headwater#"
        )
        with tempfile.TemporaryDirectory() as folder:
            channel = Channel([observed])
            bootstrap.Console(channel, "unused", Path(folder)).deny_configuration(
                root_control=True
            )
            self.assertEqual(channel.sent, ["configure terminal\r"])
        variants = (
            observed,
            observed.replace(b"terminal\r\nType", b"other\r\nType"),
            observed.replace(b"headwater#", b"headwater>"),
            observed.replace(b"Invalid", b"invalid"),
            observed.replace(b"Type ? for a list\r\n", b""),
            b"banner\r\n" + observed,
            observed.replace(b"configure terminal\r\nInvalid", b"conf t\r\nInvalid"),
            observed.replace(b"Type ? for a list", b"Type ? for a list\r\nextra"),
        )
        for index, response in enumerate(variants):
            with (
                self.subTest(index=index),
                tempfile.TemporaryDirectory() as folder,
                self.assertRaises(bootstrap.Rejected),
            ):
                bootstrap.Console(
                    Channel([response]), "unused", Path(folder)
                ).deny_configuration(root_control=index != 0)

    def test_audit_denial_and_unexpected_entry(self):
        class Interactive(Channel):
            def recv(self, size):
                return self.chunks.pop(0)

        for prompt in ("#",):
            for denial in ("% Access denied", "Command authorization failed"):
                with tempfile.TemporaryDirectory() as folder:
                    channel = Channel(
                        [f"configure terminal\n{denial}\nheadwater{prompt}".encode()]
                    )
                    bootstrap.Console(
                        channel, "unused", Path(folder)
                    ).deny_configuration(root_control=True)
                    self.assertEqual(channel.sent, ["configure terminal\r"])
        with tempfile.TemporaryDirectory() as folder:
            channel = Interactive(
                [b"configure terminal\nheadwater(config)#", b"exit\nheadwater#"]
            )
            with self.assertRaisesRegex(bootstrap.Rejected, "audit entered"):
                bootstrap.Console(channel, "unused", Path(folder)).deny_configuration(
                    root_control=True
                )
            self.assertEqual(channel.sent, ["configure terminal\r", "exit\r"])
        for response in (
            b"configure terminal\nheadwater#",
            b"configure terminal\n% Invalid input\nheadwater#",
        ):
            with (
                tempfile.TemporaryDirectory() as folder,
                self.assertRaises(bootstrap.Rejected),
            ):
                bootstrap.Console(
                    Channel([response]), "unused", Path(folder)
                ).deny_configuration(root_control=True)

    def test_opaque_password_and_preserved_indentation(self):
        bootstrap.account_delta(self.before, bootstrap.configuration(self.after))
        indented = CONFIG.replace("vlan 1", "vlan 1\n tagged ethe 1/1/48")
        after = indented.replace("vlan 1", self.account + "\nvlan 1")
        bootstrap.account_delta(
            bootstrap.configuration(indented), bootstrap.configuration(after)
        )
        with self.assertRaises(bootstrap.Rejected):
            bootstrap.account_delta(
                bootstrap.configuration(indented),
                bootstrap.configuration(after.replace(" tagged", "tagged")),
            )

    @contextmanager
    def mocked_session(self, consoles, *args, **kwargs):
        yield consoles.pop(0), self.payload

    def test_acceptance_uses_fresh_sessions_and_never_persists(self):
        consoles = [MagicMock() for _ in range(3)]
        consoles[0].command.side_effect = [
            VERSION,
            CONFIG,
            CONFIG,
            VERSION,
            self.after,
            CONFIG,
        ]
        consoles[1].command.side_effect = [VERSION, self.after, CONFIG]
        consoles[2].command.side_effect = [VERSION, self.after, CONFIG]
        saved = consoles.copy()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(bootstrap, "admission"),
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session(consoles, *a, **k),
            ) as sessions,
        ):
            bootstrap.apply(Path(folder), Path(folder), self.env)
            self.assertEqual(sessions.call_count, 3)
            self.assertEqual(sessions.call_args_list[1].kwargs["user"], bootstrap.USER)
            saved[1].deny_configuration.assert_called_once_with(root_control=True)
            saved[0].configure.assert_called_once_with(
                f"username {bootstrap.USER} privilege 5 password {'A' * 32}"
            )
            self.assertTrue((Path(folder) / "acceptance.json").exists())
            self.assertEqual(
                (Path(folder) / "before.json").stat().st_mode & 0o777, 0o600
            )

    def test_failed_apply_automatically_verifies_rollback(self):
        initial, recovery, fresh = MagicMock(), MagicMock(), MagicMock()
        initial.command.side_effect = [VERSION, CONFIG, CONFIG]
        initial.configure.side_effect = ConnectionError("secret-fixture")
        recovery.command.side_effect = [
            VERSION,
            self.after,
            CONFIG,
            VERSION,
            CONFIG,
            CONFIG,
        ]
        fresh.command.side_effect = [VERSION, CONFIG, CONFIG]
        consoles = [initial, recovery, fresh]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(bootstrap, "admission"),
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session(consoles, *a, **k),
            ),
        ):
            with self.assertRaisesRegex(
                bootstrap.Rejected, "automatic rollback verified"
            ):
                bootstrap.apply(Path(folder), Path(folder), self.env)
            recovery.configure.assert_called_once_with("no username homelab_audit")
            self.assertTrue((Path(folder) / "rollback.json").exists())
            self.assertFalse((Path(folder) / "acceptance.json").exists())

    def test_failed_audit_probe_rolls_back_without_acceptance(self):
        initial, audit, recovery, fresh = [MagicMock() for _ in range(4)]
        initial.command.side_effect = [
            VERSION,
            CONFIG,
            CONFIG,
            VERSION,
            self.after,
            CONFIG,
        ]
        audit.command.side_effect = [VERSION, self.after, CONFIG]
        audit.deny_configuration.side_effect = bootstrap.Rejected("unproven")
        recovery.command.side_effect = [
            VERSION,
            self.after,
            CONFIG,
            VERSION,
            CONFIG,
            CONFIG,
        ]
        fresh.command.side_effect = [VERSION, CONFIG, CONFIG]
        consoles = [initial, audit, recovery, fresh]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(bootstrap, "admission"),
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session(consoles, *a, **k),
            ),
        ):
            with self.assertRaisesRegex(
                bootstrap.Rejected, "automatic rollback verified"
            ):
                bootstrap.apply(Path(folder), Path(folder), self.env)
            audit.deny_configuration.assert_called_once_with(root_control=True)
            recovery.configure.assert_called_once_with("no username homelab_audit")
            self.assertTrue((Path(folder) / "rollback.json").exists())
            self.assertFalse((Path(folder) / "acceptance.json").exists())

    def test_failed_rollback_propagates_uncertainty(self):
        initial = MagicMock()
        initial.command.side_effect = [VERSION, CONFIG, CONFIG]
        initial.configure.side_effect = ConnectionError("secret-fixture")
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(bootstrap, "admission"),
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session([initial], *a, **k),
            ),
            patch.object(
                bootstrap, "rollback", side_effect=ConnectionError("private-failure")
            ),
        ):
            with self.assertRaisesRegex(
                bootstrap.Rejected, "automatic rollback failed; recovery uncertain"
            ):
                bootstrap.apply(Path(folder), Path(folder), self.env)

    def test_rollback_refuses_unrelated_change_and_is_repeatable(self):
        for running in (
            self.after.replace("vlan 1", "vlan 2"),
            self.after + "\nunknown",
        ):
            console = MagicMock()
            console.command.side_effect = [VERSION, running, CONFIG]
            with (
                tempfile.TemporaryDirectory() as folder,
                patch.object(
                    bootstrap,
                    "session",
                    side_effect=lambda *a, **k: self.mocked_session([console], *a, **k),
                ),
            ):
                with self.assertRaises(bootstrap.Rejected):
                    bootstrap.rollback(
                        Path(folder), Path(folder), self.payload, self.before
                    )
                console.configure.assert_not_called()
        first, fresh = MagicMock(), MagicMock()
        first.command.side_effect = [VERSION, CONFIG, CONFIG, VERSION, CONFIG, CONFIG]
        fresh.command.side_effect = [VERSION, CONFIG, CONFIG]
        consoles = [first, fresh]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(
                bootstrap,
                "session",
                side_effect=lambda *a, **k: self.mocked_session(consoles, *a, **k),
            ),
        ):
            bootstrap.rollback(Path(folder), Path(folder), self.payload, self.before)
            first.configure.assert_not_called()

    def test_baseline_file_rejects_unsafe_mode_and_noncanonical_content(self):
        import json

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "before.json"
            data = {
                "host": bootstrap.HOST,
                "version": VERSION,
                "running": list(self.before),
                "startup": list(self.before),
            }
            path.write_text(json.dumps(data))
            path.chmod(0o600)
            self.assertEqual(
                bootstrap.baseline_file({"BROCADE_BOOTSTRAP_BASELINE": str(path)}),
                self.before,
            )
            path.chmod(0o644)
            with self.assertRaises(Exception):
                bootstrap.baseline_file({"BROCADE_BOOTSTRAP_BASELINE": str(path)})
            path.chmod(0o600)
            data["running"].insert(1, "")
            path.write_text(json.dumps(data))
            with self.assertRaises(bootstrap.Rejected):
                bootstrap.baseline_file({"BROCADE_BOOTSTRAP_BASELINE": str(path)})


if __name__ == "__main__":
    unittest.main()
