"""Offline collector gates and exact read-only wire commands."""

from contextlib import contextmanager
import importlib.util
import hashlib
import io
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

SPEC = importlib.util.spec_from_file_location(
    "collector", Path(__file__).with_name("collect-port-evidence.py")
)
assert SPEC is not None and SPEC.loader is not None
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)
VERSION = (
    "SW: Version 08.0.30uT7f3\n"
    "UNIT 1: SL 1: ICX6610-48P POE Management Module\n"
    "The system : started=cold start"
)
CONFIG = (
    "ver 08.0.30uT7f3\n"
    "username root password opaque-root-fixture\n"
    "username homelab_audit privilege 5 password opaque-audit-fixture\n"
    "vlan 1\n tagged ethe 1/1/48\nend"
)


class Channel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.chunks = []
        self.sent = []
        self.closed = False

    def sendall(self, text):
        self.sent.append(text)
        if text != " ":
            self.chunks = list(self.responses.pop(0))

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        result = self.chunks.pop(0)
        self.closed = not self.chunks
        return result


def response(command, body):
    return [(command + "\r\n" + body + "\r\nSSH@headwater#").encode("ascii")]


class CollectorTests(unittest.TestCase):
    def test_selected_port_cannot_inject_or_select_reserved_namespace(self):
        for value in (
            "1/1/0",
            "1/1/48",
            "1/1/49",
            "1/2/1",
            "1/1/01",
            "1/1/1\nwrite memory",
            "1/1/1; reload",
            "1/1/1 ",
            "1/1/1\r",
            "",
            1,
        ):
            with self.subTest(value=value), self.assertRaises(collector.Rejected):
                collector.port(value)
        for number in range(1, 48):
            self.assertEqual(collector.port(f"1/1/{number}"), f"1/1/{number}")

    def test_audit_only_stdin_and_no_environment_password(self):
        for value in (
            "",
            "{}",
            '{"root_password":"fixture"}',
            '{"audit_password":"A"}',
            json.dumps({"audit_password": "A" * 32, "root_password": "fixture"}),
            '{"audit_password":"' + "A" * 32 + '","audit_password":"' + "B" * 32 + '"}',
            json.dumps({"audit_password": "A" * 31 + "\n"}),
            "[]",
        ):
            with (
                patch.object(collector.sys, "stdin", io.StringIO(value)),
                self.assertRaises(collector.Rejected),
            ):
                collector.credentials()
        with patch.object(
            collector.sys,
            "stdin",
            io.StringIO(json.dumps({"audit_password": "A" * 32})),
        ):
            self.assertEqual(collector.credentials(), {"audit_password": "A" * 32})
        with (
            patch.object(collector.sys, "stdin") as stdin,
            self.assertRaises(collector.Rejected),
        ):
            collector.AuditInput()["root_password"]
        stdin.read.assert_not_called()

    def test_oversize_stdin_rejected_before_json_parse(self):
        valid = json.dumps({"audit_password": "A" * 32})
        padded = valid + " " * (8193 - len(valid)) + "unread suffix"
        with (
            patch.object(collector.sys, "stdin", io.StringIO(padded)),
            patch.object(collector.json, "loads") as parse,
            self.assertRaises(collector.Rejected),
        ):
            collector.credentials()
        parse.assert_not_called()
        allowed = valid + " " * (8192 - len(valid))
        with patch.object(collector.sys, "stdin", io.StringIO(allowed)):
            self.assertEqual(collector.credentials(), {"audit_password": "A" * 32})

    def test_source_drift_prevents_transport_and_validation_reload(self):
        with (
            patch.object(Path, "read_bytes", return_value=b"different source"),
            patch.object(collector.bootstrap, "session") as session,
            self.assertRaisesRegex(collector.Rejected, "source drift"),
        ):
            collector.collect(Path("unused"), Path("unused"), "1/1/7")
        session.assert_not_called()
        with (
            patch.object(Path, "read_bytes", return_value=b"different source"),
            patch.object(collector.capture, "validate") as validate,
            self.assertRaisesRegex(collector.Rejected, "source drift"),
        ):
            collector.baseline(VERSION, CONFIG, CONFIG)
        validate.assert_not_called()

    def test_source_drift_during_collection_cannot_emit_receipt(self):
        original = Path.read_bytes
        source = collector.SOURCE_PATHS["bootstrap"]
        for drift_after in (3, 6):
            calls = []
            commands = (*collector.COMMANDS, "show interfaces ethernet 1/1/7")
            bodies = (
                VERSION,
                CONFIG,
                CONFIG,
                "brief fixture",
                "mac fixture",
                "detail fixture",
            )
            with (
                self.subTest(drift_after=drift_after),
                tempfile.TemporaryDirectory() as folder,
            ):
                runtime = Path(folder)
                captures = runtime / "captures"
                captures.mkdir(mode=0o700)
                channel = Channel(
                    [response(command, body) for command, body in zip(commands, bodies)]
                )
                console = collector.bootstrap.Console(channel, "unused", captures)

                @contextmanager
                def session(*args, **kwargs):
                    yield console, collector.AuditInput()

                def read(path):
                    if path == source and console.sequence >= drift_after:
                        calls.append(path)
                        return b"source changed during collection"
                    return original(path)

                with (
                    patch.object(collector.bootstrap, "session", session),
                    patch.object(Path, "read_bytes", read),
                    self.assertRaisesRegex(collector.Rejected, "source drift"),
                ):
                    collector.collect(runtime / "pin", runtime, "1/1/7")
                self.assertTrue(calls)
                self.assertFalse((runtime / "evidence.json").exists())
                self.assertEqual(console.sequence, drift_after)

    def test_runtime_and_pin_private_guards(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder)
            pin = parent / "known_hosts"
            pin.write_text("fixture")
            pin.chmod(0o600)
            env = {
                "BROCADE_KNOWN_HOSTS": str(pin),
                "BROCADE_RUNTIME_PRIVATE": str(parent),
            }
            _, runtime = collector.paths(env)
            self.assertTrue(runtime.name.startswith("brocade-port-evidence-"))
            self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
            for user in ("root", "ROOT", "another_audit"):
                with self.assertRaises(collector.Rejected):
                    collector.paths({**env, "BROCADE_AUDIT_USER": user})
            pin.chmod(0o644)
            with self.assertRaises(Exception):
                collector.paths(env)
            pin.chmod(0o600)
            linked = parent / "link"
            linked.symlink_to(pin)
            with self.assertRaises(Exception):
                collector.paths({**env, "BROCADE_KNOWN_HOSTS": str(linked)})
            parent.chmod(0o755)
            with self.assertRaises(Exception):
                collector.paths(env)
            parent.chmod(0o700)
            with self.assertRaises(Exception):
                collector.paths({})
            checkout = Path(collector.__file__).resolve().parents[2]
            with patch.object(collector.tempfile, "mkdtemp") as mkdir:
                with self.assertRaises(Exception):
                    collector.paths({**env, "BROCADE_RUNTIME_PRIVATE": str(checkout)})
                mkdir.assert_not_called()

    def test_preserved_persisted_baseline_and_version_completeness(self):
        self.assertEqual(
            collector.baseline(VERSION, CONFIG, CONFIG), tuple(CONFIG.splitlines())
        )
        for version, running, startup in (
            (VERSION.replace("ICX6610-48P", "ICX6450-48P"), CONFIG, CONFIG),
            (VERSION.replace("08.0.30uT7f3", "08.0.31"), CONFIG, CONFIG),
            (VERSION.removesuffix("The system : started=cold start"), CONFIG, CONFIG),
            (VERSION + "\nother", CONFIG, CONFIG),
            (VERSION, CONFIG.removesuffix("end"), CONFIG),
            (VERSION, CONFIG, CONFIG.replace(" tagged", "tagged")),
            (VERSION, CONFIG, CONFIG.replace("vlan 1", "vlan 2")),
            (
                VERSION,
                CONFIG.replace("privilege 5", "privilege 0"),
                CONFIG.replace("privilege 5", "privilege 0"),
            ),
        ):
            with (
                self.subTest(version=version),
                self.assertRaises((collector.Rejected, ValueError)),
            ):
                collector.baseline(version, running, startup)

    def test_wire_allowlist_boundary_errors_and_no_writes(self):
        for body in (
            "show interfaces brief\n% Invalid input\nheadwater#",
            "show interfaces brief\nPermission denied\nheadwater#",
            "show interfaces brief\nPermission denied\rfixture output padding\nheadwater#",
            "show interfaces brief\nfixture\rreplacement\nheadwater#",
            "show interfaces brief\nfixture\x7f\nheadwater#",
            "other command\nfixture\nheadwater#",
            "show interfaces brief\nfixture\nheadwater>",
            "show interfaces brief\nfixture",
            "show interfaces brief\nheadwater#\nfixture\nheadwater#",
            "show interfaces brief\n\x1b[2Kfixture\nheadwater#",
            "show interfaces brief\n--More--\nfixture\nheadwater#",
            "show interfaces brief\n\nheadwater#",
        ):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as folder:
                channel = Channel([[body.encode()]])
                console = collector.bootstrap.Console(channel, "unused", Path(folder))
                with self.assertRaises((collector.Rejected, ValueError)):
                    collector.read_command(console, "show interfaces brief", "1/1/7")
                self.assertTrue(
                    all(
                        value in ("show interfaces brief\r", " ")
                        for value in channel.sent
                    )
                )
        with tempfile.TemporaryDirectory() as folder:
            channel = Channel([])
            console = collector.bootstrap.Console(channel, "unused", Path(folder))
            for command in (
                "configure terminal",
                "?",
                "write memory",
                "show interfaces ethernet 1/1/48",
                "show interfaces ethernet 1/1/6",
            ):
                with self.assertRaises(collector.Rejected):
                    collector.read_command(console, command, "1/1/7")
            self.assertEqual(channel.sent, [])
        self.assertEqual(
            collector.bootstrap.COMMANDS,
            ("show version", "show running-config", "show configuration"),
        )

    def test_complete_erased_split_pager_only(self):
        pager = collector.capture.PAGER
        erased = pager + "\x08 \x08" * len(pager)
        full = (
            "show interfaces brief\r\nfixture\r\n"
            + erased
            + "\r\nfixture2\r\nheadwater#"
        )
        split = full.index("--More--") + 4
        with tempfile.TemporaryDirectory() as folder:
            channel = Channel([[full[:split].encode(), full[split:].encode()]])
            console = collector.bootstrap.Console(channel, "unused", Path(folder))
            result = collector.read_command(console, "show interfaces brief", "1/1/7")
            self.assertIn("fixture2", result)
            self.assertEqual(channel.sent, ["show interfaces brief\r", " "])

    def test_collect_complete_private_captures_no_unused_claim(self):
        commands = (*collector.COMMANDS, "show interfaces ethernet 1/1/7")
        bodies = (
            VERSION,
            CONFIG,
            CONFIG,
            "port table fixture",
            "MAC table fixture",
            "Ethernet1/1/7 fixture",
        )
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            captures = runtime / "captures"
            captures.mkdir(mode=0o700)
            channel = Channel(
                [response(command, body) for command, body in zip(commands, bodies)]
            )
            console = collector.bootstrap.Console(channel, "unused", captures)

            @contextmanager
            def session(pin, destination, *, user, payload):
                self.assertEqual(user, "homelab_audit")
                self.assertIsInstance(payload, collector.AuditInput)
                yield console, payload

            with patch.object(collector.bootstrap, "session", session):
                summary = collector.collect(runtime / "pin", runtime, "1/1/7")
            self.assertEqual(channel.sent, [command + "\r" for command in commands])
            evidence = json.loads((runtime / "evidence.json").read_text())
            self.assertEqual(evidence["responses"]["show running-config"], CONFIG)
            self.assertEqual(evidence["commands"], list(commands))
            self.assertEqual(evidence["source_sha256"], collector.SOURCE_SHA256)
            self.assertEqual(
                evidence["accepted_host_key_fingerprint"],
                collector.bootstrap.FINGERPRINT,
            )
            self.assertEqual(len(evidence["raw_capture_sha256"]), 6)
            import hashlib

            for name, digest in evidence["raw_capture_sha256"].items():
                self.assertEqual(
                    digest, hashlib.sha256((captures / name).read_bytes()).hexdigest()
                )
            self.assertEqual(len(list(captures.glob("capture-*.txt"))), 6)
            for path in [runtime / "evidence.json", *captures.glob("capture-*.txt")]:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(summary["unused_port_verified"])
            self.assertFalse(summary["reserved_use_reviewed"])
            self.assertFalse(summary["operational_parsing_complete"])
            public = json.dumps(summary)
            self.assertNotIn("opaque-", public)
            self.assertNotIn("sha256", public)
            with self.assertRaises(FileExistsError):
                collector.bootstrap.private_json(runtime / "evidence.json", {})

    def test_collect_r8_vlan_tables_as_separate_source_bound_captures(self):
        commands = (
            *collector.COMMANDS,
            "show interfaces ethernet 1/1/7",
            *collector.R8_VLAN_COMMANDS,
        )
        bodies = (
            VERSION,
            CONFIG,
            CONFIG,
            "port table fixture",
            "MAC table fixture",
            "Ethernet1/1/7 fixture",
            *(
                f"PORT-VLAN {vlan}, Name fixture\nTagged Ports: (U1/M2) 6"
                for vlan in collector.R8_VLAN_IDS
            ),
        )
        for initial_sequence in (0, 1, 4):
            with (
                self.subTest(initial_sequence=initial_sequence),
                tempfile.TemporaryDirectory() as folder,
            ):
                runtime = Path(folder)
                captures = runtime / "captures"
                captures.mkdir(mode=0o700)
                for index in range(1, initial_sequence + 1):
                    (captures / f"capture-{index:02}.txt").write_text("enable fixture")
                channel = Channel(
                    [response(command, body) for command, body in zip(commands, bodies)]
                )
                console = collector.bootstrap.Console(channel, "unused", captures)
                console.sequence = initial_sequence

                @contextmanager
                def session(pin, destination, *, user, payload):
                    self.assertEqual(user, "homelab_audit")
                    yield console, payload

                with patch.object(collector.bootstrap, "session", session):
                    collector.collect(
                        runtime / "pin",
                        runtime,
                        "1/1/7",
                        include_r8_vlan_tables=True,
                    )
                evidence = json.loads((runtime / "evidence.json").read_text())
                self.assertEqual(
                    evidence["r8_vlan_commands"], list(collector.R8_VLAN_COMMANDS)
                )
                self.assertEqual(
                    set(evidence["r8_vlan_tables"]),
                    {str(v) for v in collector.R8_VLAN_IDS},
                )
                self.assertEqual(
                    set(evidence["r8_vlan_capture_sha256"]),
                    set(collector.R8_VLAN_COMMANDS),
                )
                for index, command in enumerate(collector.R8_VLAN_COMMANDS, 7):
                    path = captures / f"capture-{initial_sequence + index:02}.txt"
                    self.assertEqual(
                        evidence["r8_vlan_capture_sha256"][command],
                        hashlib.sha256(path.read_bytes()).hexdigest(),
                    )
                self.assertEqual(channel.sent, [command + "\r" for command in commands])

    def test_unaccepted_pin_does_not_read_stdin_or_connect(self):
        key = MagicMock()
        key.get_name.return_value = "ssh-rsa"
        key.asbytes.return_value = b"unaccepted-key-fixture"
        entry = types.SimpleNamespace(hostnames=[collector.bootstrap.HOST], key=key)
        paramiko = types.SimpleNamespace(
            hostkeys=types.SimpleNamespace(
                HostKeyEntry=types.SimpleNamespace(from_line=lambda line: entry)
            )
        )
        with tempfile.TemporaryDirectory() as folder:
            pin = Path(folder) / "known_hosts"
            pin.write_text("fixture pin\n")
            with (
                patch.dict("sys.modules", {"paramiko": paramiko}),
                patch.object(collector.sys, "stdin") as stdin,
                patch.object(
                    collector.bootstrap.socket, "create_connection"
                ) as connect,
            ):
                with self.assertRaisesRegex(collector.Rejected, "unaccepted pin"):
                    with collector.bootstrap.session(
                        pin,
                        Path(folder),
                        user=collector.bootstrap.USER,
                        payload=collector.AuditInput(),
                    ):
                        self.fail("unaccepted pin entered session")
                stdin.read.assert_not_called()
                connect.assert_not_called()

    def test_rejection_never_echoes_exception_credentials(self):
        stderr = io.StringIO()
        with (
            patch.object(collector.sys, "argv", ["collector", "--port", "1/1/7"]),
            patch.object(
                collector, "paths", side_effect=RuntimeError("private-secret-fixture")
            ),
            patch.object(collector.sys, "stderr", stderr),
        ):
            self.assertEqual(collector.main(), 2)
        self.assertNotIn("private-secret-fixture", stderr.getvalue())

    def test_cli_exposes_r8_vlan_capture_mode(self):
        summary = {"capture_complete": True}
        with (
            patch.object(
                collector.sys,
                "argv",
                ["collector", "--port", "1/1/7", "--r8-vlan-tables"],
            ),
            patch.object(collector, "paths", return_value=(Path("/pin"), Path("/run"))),
            patch.object(collector, "collect", return_value=summary) as collect,
            patch.object(collector.sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(collector.main(), 0)
        collect.assert_called_once_with(
            Path("/pin"), Path("/run"), "1/1/7", include_r8_vlan_tables=True
        )


if __name__ == "__main__":
    unittest.main()
