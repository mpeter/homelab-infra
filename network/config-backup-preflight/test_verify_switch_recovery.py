"""Offline snapshot phase comparison, fixed read-only transport and evidence."""

from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


def load(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(filename)
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verifier = load("recovery_verifier", "verify-switch-recovery.py")
fixtures = load("recovery_fixtures", "test_inspect_switch_restore_help.py")
CURRENT = fixtures.CONFIG
HISTORICAL = "ver 08.0.30uT7f3\nusername root password earlier\nend"
CURRENT_HASH = verifier.restore.baseline_digest(CURRENT.splitlines())
HISTORICAL_HASH = verifier.restore.baseline_digest(HISTORICAL.splitlines())
CASES = {
    "preflight": (CURRENT, CURRENT, "homelab_audit"),
    "historical-staged": (CURRENT, HISTORICAL, "homelab_audit"),
    "historical-booted": (HISTORICAL, HISTORICAL, "root"),
    "rescue-staged": (HISTORICAL, CURRENT, "root"),
    "rescue-booted": (CURRENT, CURRENT, "homelab_audit"),
}
FIXTURE_POLICIES = {
    phase: (
        verifier.restore.baseline_digest(running.splitlines()),
        verifier.restore.baseline_digest(startup.splitlines()),
        identity,
    )
    for phase, (running, startup, identity) in CASES.items()
}


def replies(running=CURRENT, startup=CURRENT, version=fixtures.VERSION):
    return [
        [(command + "\r\n" + body + "\r\nSSH@headwater#").encode()]
        for command, body in zip(
            verifier.bootstrap.COMMANDS, (version, running, startup), strict=True
        )
    ]


class Channel:
    def __init__(self, responses):
        self.fixture = fixtures.Channel(responses)
        self.sent = self.fixture.sent

    @property
    def closed(self):
        return self.fixture.closed

    def recv_ready(self):
        return self.fixture.recv_ready()

    def recv(self, size):
        return self.fixture.recv(size)

    def sendall(self, value):
        if value and set(value) == {" "}:
            self.sent.append(value)
        else:
            self.fixture.sendall(value)


class RecoveryTests(unittest.TestCase):
    def console(self, folder, responses):
        return verifier.bootstrap.Console(Channel(responses), "unused", Path(folder))

    def setup_private(self, parent):
        return fixtures.RestoreHelpTests().setup_private(parent)

    def test_exact_production_phase_policy_and_hashes(self):
        current = "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b"
        historical = "bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101"
        self.assertEqual(
            verifier.PHASES,
            {
                "preflight": (current, current, "homelab_audit"),
                "historical-staged": (current, historical, "homelab_audit"),
                "historical-booted": (historical, historical, "root"),
                "rescue-staged": (historical, current, "root"),
                "rescue-booted": (current, current, "homelab_audit"),
            },
        )
        self.assertEqual(
            verifier.bootstrap.COMMANDS,
            ("show version", "show running-config", "show configuration"),
        )

    def test_all_five_pairs_identity_private_evidence_and_no_operation_claims(self):
        for phase, (running, startup, identity) in CASES.items():
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as folder:
                runtime, _, _, env = self.setup_private(Path(folder))
                console = self.console(runtime, replies(running, startup))

                @contextmanager
                def session(*args, **kwargs):
                    self.assertEqual(kwargs["user"], identity)
                    expected = (
                        verifier.syntax.RootInput
                        if identity == "root"
                        else verifier.collector.AuditInput
                    )
                    self.assertIsInstance(kwargs["payload"], expected)
                    self.assertIsNone(kwargs["payload"].payload)
                    yield console, None

                with (
                    patch.dict(verifier.PHASES, FIXTURE_POLICIES, clear=True),
                    patch.object(verifier.bootstrap, "session", session),
                    patch.object(
                        verifier.syntax,
                        "baseline",
                        side_effect=AssertionError("audit baseline must not be called"),
                    ),
                ):
                    result = verifier.verify(Path("unused"), runtime, env, phase)
                self.assertEqual(
                    console.channel.sent,
                    [c + "\r" for c in verifier.bootstrap.COMMANDS],
                )
                self.assertTrue(result["snapshot_pair_matches"])
                self.assertEqual(result["requested_phase"], phase)
                for key in (
                    "import_execution_verified",
                    "boot_execution_verified",
                    "transfer_verified",
                    "restore_verified",
                    "write_admitted",
                    "owned_pending_integration_prepared",
                    "task_7_2_complete",
                ):
                    self.assertFalse(result[key])
                for private in ("responses", "running", "startup"):
                    self.assertNotIn(private, result)
                evidence_path = runtime / "recovery-snapshot-evidence.json"
                evidence = json.loads(evidence_path.read_text())
                self.assertEqual(evidence_path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(evidence["responses"]["show running-config"], running)
                self.assertEqual(evidence["responses"]["show configuration"], startup)
                self.assertEqual(evidence["source_sha256"], verifier.SOURCE_SHA256)
                self.assertEqual(
                    evidence["expected_execution_environment_sha256"],
                    verifier.collector.EE_DIGEST,
                )
                self.assertEqual(len(evidence["raw_capture_sha256"]), 3)
                for name, digest in evidence["raw_capture_sha256"].items():
                    path = runtime / name
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(
                        hashlib.sha256(path.read_bytes()).hexdigest(), digest
                    )

    def test_wrong_running_or_startup_pair_rejected_for_each_phase(self):
        for phase, (running, startup, _) in CASES.items():
            for side in ("running", "startup"):
                with (
                    self.subTest(phase=phase, side=side),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    bad = (
                        CURRENT
                        if (running if side == "running" else startup) == HISTORICAL
                        else HISTORICAL
                    )
                    console = self.console(
                        folder,
                        replies(
                            bad if side == "running" else running,
                            bad if side == "startup" else startup,
                        ),
                    )
                    with (
                        patch.dict(verifier.PHASES, FIXTURE_POLICIES, clear=True),
                        self.assertRaises(verifier.Rejected),
                    ):
                        verifier.capture_compare(console, phase)
                    self.assertEqual(len(console.channel.sent), 3)
                    self.assertEqual(len(list(Path(folder).glob("capture-*.txt"))), 3)

    def test_wrong_model_release_or_incomplete_version_stops_before_next_read(self):
        for version in (
            fixtures.VERSION.replace("ICX6610-48P", "ICX6450-48P"),
            fixtures.VERSION.replace("08.0.30uT7f3", "09.0.10"),
            fixtures.VERSION.rsplit("\n", 1)[0],
        ):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, replies(version=version))
                with self.assertRaises(verifier.Rejected):
                    verifier.capture_compare(console, "preflight")
                self.assertEqual(console.channel.sent, ["show version\r"])
                self.assertEqual(console.sequence, 1)

    def test_incomplete_config_error_controls_or_residual_pager_stop_next_read(self):
        invalid = (
            CURRENT.removesuffix("\nend"),
            "Permission denied",
            "error: bad",
            CURRENT.replace("opaque", "opa\x7fque", 1),
            CURRENT.replace("opaque", "opa\x08que", 1),
            CURRENT.replace("opaque", "opa\rque", 1),
            CURRENT.replace("opaque", "opa\x00que", 1),
            "--More--\r\n" + CURRENT,
        )
        for running in invalid:
            with self.subTest(running=running), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, replies(running=running))
                with self.assertRaises(verifier.Rejected):
                    verifier.capture_compare(console, "preflight")
                self.assertEqual(
                    [command for command in console.channel.sent if command != " "],
                    ["show version\r", "show running-config\r"],
                )
                self.assertIn(
                    running.encode(), (Path(folder) / "capture-02.txt").read_bytes()
                )

    def test_complete_observed_pager_is_consumed_using_existing_reader(self):
        pager = verifier.collector.capture.PAGER
        raw = (
            "show running-config\r\n"
            + CURRENT.replace("\nend", "\n" + pager + "\x08 \x08" * len(pager) + "end")
            + "\r\nSSH@headwater#"
        )
        with tempfile.TemporaryDirectory() as folder:
            responses = replies()
            responses[1] = [raw.encode()]
            console = self.console(folder, responses)
            with patch.dict(verifier.PHASES, FIXTURE_POLICIES, clear=True):
                snapshot = verifier.capture_compare(console, "preflight")
            self.assertTrue(snapshot["snapshot_pair_matches"])
            self.assertEqual(
                console.channel.sent,
                [
                    "show version\r",
                    "show running-config\r",
                    " ",
                    "show configuration\r",
                ],
            )

    def test_unsupported_phase_rejected_without_sources_session_or_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            console = self.console(folder, [])
            for phase in (
                "",
                "restore",
                "preflight\r",
                None,
                [],
                "preflight --hash=anything",
            ):
                with (
                    self.subTest(phase=phase),
                    patch.object(verifier.bootstrap, "session") as session,
                ):
                    with self.assertRaises(verifier.Rejected):
                        verifier.capture_compare(console, phase)
                    with self.assertRaises(verifier.Rejected):
                        verifier.verify(Path("unused"), Path(folder), {}, phase)
                    session.assert_not_called()
            self.assertEqual(console.channel.sent, [])

    def test_missing_or_unsupported_cli_phase_and_extra_args_reject_before_paths(self):
        for args in (
            [],
            ["--phase", "restore"],
            ["--phase", "preflight", "--hash", CURRENT_HASH],
            ["--phase", "preflight", "--password", "value"],
        ):
            with (
                self.subTest(args=args),
                patch.object(
                    verifier.sys, "argv", ["verify-switch-recovery.py", *args]
                ),
                patch.object(verifier, "paths") as paths,
                patch.object(verifier.sys, "stderr", io.StringIO()),
            ):
                with self.assertRaises(SystemExit):
                    verifier.main()
                paths.assert_not_called()

    def test_pending_and_busy_lock_reject_before_payload_or_session(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, ledger, lock, env = self.setup_private(Path(folder))
            inode = lock.stat().st_ino
            with (
                verifier.syntax.locked_ledger(env, runtime),
                patch.object(verifier.collector, "AuditInput") as payload,
                patch.object(verifier.bootstrap, "session") as session,
            ):
                with self.assertRaises(verifier.Rejected):
                    verifier.verify(Path("unused"), runtime, env, "preflight")
                payload.assert_not_called()
                session.assert_not_called()
            pending = ledger / "pending.json"
            pending.write_text("pending")
            with (
                patch.object(verifier.syntax, "RootInput") as payload,
                patch.object(verifier.bootstrap, "session") as session,
            ):
                with self.assertRaises(verifier.Rejected):
                    verifier.verify(Path("unused"), runtime, env, "historical-booted")
                payload.assert_not_called()
                session.assert_not_called()
            self.assertEqual(pending.read_text(), "pending")
            self.assertEqual(lock.stat().st_ino, inode)

    def test_source_drift_blocks_paths_session_and_fixed_reads(self):
        for name in (
            "recovery_verifier",
            "restore_help_inspector",
            "inspector",
            "collector",
            "bootstrap",
            "capture",
            "launcher",
        ):
            with self.subTest(source=name), tempfile.TemporaryDirectory() as folder:
                drift = Path(folder) / "drift"
                drift.write_text("drift")
                console = self.console(folder, [])
                with (
                    patch.dict(verifier.SOURCE_PATHS, {name: drift}),
                    patch.object(verifier.bootstrap, "session") as session,
                ):
                    for action in (
                        lambda: verifier.paths({}),
                        lambda: verifier.verify(
                            Path("unused"), Path(folder), {}, "preflight"
                        ),
                        lambda: verifier.capture_compare(console, "preflight"),
                    ):
                        with self.assertRaises(verifier.Rejected):
                            action()
                    session.assert_not_called()
                self.assertEqual(console.channel.sent, [])

    def test_mismatch_standalone_never_writes_success_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            console = self.console(runtime, replies())

            @contextmanager
            def session(*args, **kwargs):
                yield console, None

            with (
                patch.object(verifier.bootstrap, "session", session),
                self.assertRaises(verifier.Rejected),
            ):
                verifier.verify(Path("unused"), runtime, env, "preflight")
            self.assertFalse((runtime / "recovery-snapshot-evidence.json").exists())
            self.assertEqual(console.sequence, 3)


if __name__ == "__main__":
    unittest.main()
