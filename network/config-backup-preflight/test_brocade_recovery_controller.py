"""Offline owning-ledger integration with the real reviewed snapshot parser."""

from contextlib import contextmanager
import fcntl
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


def load(name, filename):
    spec = spec_from_file_location(name, Path(__file__).with_name(filename))
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


h = load("owning_recovery", "brocade-recovery-controller.py")
f = load("owning_recovery_fixtures", "test_verify_switch_recovery.py")
FIXTURE_POLICY = (f.CURRENT_HASH, f.CURRENT_HASH, "homelab_audit")


class OwningPreflightTests(unittest.TestCase):
    def setup(self, temporary, responses=None):
        runtime, ledger, lock, env = f.RecoveryTests().setup_private(Path(temporary))
        console = h.bootstrap.Console(
            f.Channel(responses or f.replies()), "unused", runtime
        )
        return runtime, ledger, lock, env, console

    def assert_locked(self, lock):
        with lock.open("r+") as stream:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    @contextmanager
    def fake_session(self, console, lock):
        def session(*args, **kwargs):
            self.assertEqual(kwargs["user"], "homelab_audit")
            self.assertIsInstance(kwargs["payload"], h.collector.AuditInput)
            self.assertIsNone(kwargs["payload"].payload)
            self.assert_locked(lock)
            return self.session_body(console, lock)

        with patch.object(h.bootstrap, "session", session):
            yield

    @contextmanager
    def session_body(self, console, lock):
        yield console, None
        self.assert_locked(lock)

    def test_one_real_lock_held_across_actual_capture_session_close_and_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime, ledger, lock, env, console = self.setup(temporary)
            original_read = h.collector.read_command
            original_private_json = h.bootstrap.private_json
            commands = []

            def read(*args):
                self.assert_locked(lock)
                commands.append(args[1])
                return original_read(*args)

            def private_json(*args):
                self.assert_locked(lock)
                original_private_json(*args)

            with (
                self.fake_session(console, lock),
                patch.dict(h.verifier.PHASES, {"preflight": FIXTURE_POLICY}),
                patch.object(h.collector, "read_command", side_effect=read),
                patch.object(h.bootstrap, "private_json", side_effect=private_json),
                patch.object(
                    h.verifier,
                    "verify",
                    side_effect=AssertionError("nested standalone lock forbidden"),
                ),
            ):
                result = h.preflight(Path("unused"), runtime, env)
            self.assertEqual(commands, list(h.bootstrap.COMMANDS))
            self.assertEqual(
                console.channel.sent,
                [command + "\r" for command in h.bootstrap.COMMANDS],
            )
            self.assertFalse((ledger / "pending.json").exists())
            with lock.open("r+") as stream:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            receipt = Path(result["private_receipt"])
            evidence = json.loads(receipt.read_text())
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                result["receipt_sha256"],
                hashlib.sha256(receipt.read_bytes()).hexdigest(),
            )
            self.assertEqual(evidence["source_sha256"], h.SOURCE_HASHES)
            self.assertEqual(
                evidence["owning_lock_identity"],
                [lock.stat().st_dev, lock.stat().st_ino],
            )
            self.assertEqual(
                evidence["expected_execution_environment_sha256"], h.collector.EE_DIGEST
            )
            self.assertEqual(evidence["running_sha256"], f.CURRENT_HASH)
            self.assertEqual(evidence["startup_sha256"], f.CURRENT_HASH)
            self.assertEqual(evidence["running"], f.CURRENT.splitlines())
            self.assertEqual(evidence["responses"]["show configuration"], f.CURRENT)
            self.assertEqual(len(evidence["raw_capture_sha256"]), 3)
            for name, expected in evidence["raw_capture_sha256"].items():
                self.assertEqual(
                    hashlib.sha256((runtime / name).read_bytes()).hexdigest(), expected
                )
                self.assertEqual((runtime / name).stat().st_mode & 0o777, 0o600)
            for private in ("responses", "running", "startup", "raw_capture_sha256"):
                self.assertNotIn(private, result)
            for false_claim in (
                "import_execution_verified",
                "boot_execution_verified",
                "transfer_verified",
                "restore_verified",
                "write_admitted",
                "task_7_2_complete",
                "server_started",
                "owned_pending_integration_prepared",
            ):
                self.assertFalse(evidence[false_claim])
            self.assertTrue(evidence["owning_preflight_lock_integration_prepared"])
            self.assertEqual(result["qualification_status"], "unprepared")
            self.assertEqual(result["restore_status"], "unprepared")

    def test_pending_or_busy_lock_reject_before_lazy_payload_or_session(self):
        for cause in ("pending", "busy"):
            with self.subTest(cause=cause), tempfile.TemporaryDirectory() as temporary:
                runtime, ledger, lock, env, console = self.setup(temporary)
                if cause == "pending":
                    (ledger / "pending.json").write_text("unresolved work")
                with (
                    lock.open("r+") as other,
                    patch.object(h.collector, "AuditInput") as payload,
                    patch.object(h.bootstrap, "session") as session,
                ):
                    if cause == "busy":
                        fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    with self.assertRaises(h.verifier.Rejected):
                        h.preflight(Path("unused"), runtime, env)
                    payload.assert_not_called()
                    session.assert_not_called()
                self.assertEqual(console.channel.sent, [])
                self.assertFalse(
                    (runtime / "recovery-workflow-preflight.json").exists()
                )
                if cause == "pending":
                    self.assertEqual(
                        (ledger / "pending.json").read_text(), "unresolved work"
                    )

    def test_fixed_audit_identity_rejects_before_lock_or_transport(self):
        with (
            patch.object(h.syntax, "locked_ledger") as lock,
            patch.object(h.bootstrap, "session") as session,
            self.assertRaises(h.Rejected),
        ):
            h.preflight(Path("unused"), Path("unused"), {"BROCADE_AUDIT_USER": "root"})
        lock.assert_not_called()
        session.assert_not_called()

    def test_each_source_dependency_and_controller_drift_rejects_before_lock(self):
        for name in (*h.DEPENDENCIES, "controller"):
            with (
                self.subTest(source=name),
                patch.object(h.syntax, "locked_ledger") as lock,
            ):
                if name == "controller":
                    context = patch.object(h, "SOURCE_SHA256", "0" * 64)
                else:
                    context = patch.dict(h.DEPENDENCIES, {name: "0" * 64})
                with context, self.assertRaises(h.Rejected):
                    h.preflight(Path("unused"), Path("unused"), {})
                lock.assert_not_called()

    def test_invalid_lazy_audit_credentials_stop_before_any_switch_read(self):
        invalid = (
            '{"root_password":"root"}',
            '{"audit_password":"bad"}',
            '{"audit_password":"' + "A" * 32 + '","audit_password":"' + "B" * 32 + '"}',
            "invalid",
        )
        for text in invalid:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as temporary:
                runtime, _, lock, env, console = self.setup(temporary)

                @contextmanager
                def session(*args, **kwargs):
                    self.assert_locked(lock)
                    kwargs["payload"]["audit_password"]
                    yield console, None

                with (
                    patch.object(h.bootstrap, "session", session),
                    patch.object(h.sys, "stdin", io.StringIO(text)),
                    patch.object(h.collector, "read_command") as read,
                    self.assertRaises(h.verifier.Rejected),
                ):
                    h.preflight(Path("unused"), runtime, env)
                read.assert_not_called()
                self.assertFalse(
                    (runtime / "recovery-workflow-preflight.json").exists()
                )

    def test_incomplete_version_or_mismatched_current_pair_never_success_receipt(self):
        cases = (
            f.replies(version=f.fixtures.VERSION.rsplit("\n", 1)[0]),
            f.replies(startup=f.HISTORICAL),
        )
        for replies in cases:
            with (
                self.subTest(replies=replies),
                tempfile.TemporaryDirectory() as temporary,
            ):
                runtime, _, lock, env, console = self.setup(temporary, replies)
                with (
                    self.fake_session(console, lock),
                    patch.dict(h.verifier.PHASES, {"preflight": FIXTURE_POLICY}),
                    self.assertRaises(h.verifier.Rejected),
                ):
                    h.preflight(Path("unused"), runtime, env)
                self.assertFalse(
                    (runtime / "recovery-workflow-preflight.json").exists()
                )

    def test_session_cleanup_failure_prevents_success_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            runtime, _, lock, env, console = self.setup(temporary)

            @contextmanager
            def session(*args, **kwargs):
                yield console, None
                raise RuntimeError("close failure")

            with (
                patch.object(h.bootstrap, "session", session),
                patch.dict(h.verifier.PHASES, {"preflight": FIXTURE_POLICY}),
                self.assertRaises(RuntimeError),
            ):
                h.preflight(Path("unused"), runtime, env)
            self.assertEqual(len(console.channel.sent), 3)
            self.assertFalse((runtime / "recovery-workflow-preflight.json").exists())

    def test_exact_production_policy_and_distinct_future_modes(self):
        policy = h.mode_policy("preflight")
        self.assertEqual(policy["identity"], "homelab_audit")
        self.assertEqual(
            policy["expected_running_sha256"],
            "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b",
        )
        self.assertEqual(
            policy["expected_startup_sha256"], policy["expected_running_sha256"]
        )
        self.assertIn("before any restore", h.MODE_SCOPE["qualify"])
        self.assertIn("stateful", h.MODE_SCOPE["restore"])
        self.assertEqual(
            h.verifier.phase_policy("preflight"),
            (
                policy["expected_running_sha256"],
                policy["expected_startup_sha256"],
                policy["identity"],
            ),
        )

    def test_future_modes_reject_before_paths_lock_credentials_or_transport(self):
        for mode in ("qualify", "restore"):
            with (
                self.subTest(mode=mode),
                patch.object(h.verifier, "paths") as paths,
                patch.object(h, "preflight") as preflight,
                patch.object(h.collector, "AuditInput") as credentials,
                patch.object(h.sys, "stderr", io.StringIO()),
            ):
                self.assertEqual(h.main(["--" + mode]), 2)
                paths.assert_not_called()
                preflight.assert_not_called()
                credentials.assert_not_called()

    def test_no_arbitrary_mode_command_target_or_admission_json(self):
        for args in (
            [],
            ["--pre"],
            ["--preflight", "--host", "other"],
            ["--preflight", "--admission", "facts.json"],
            ["--preflight", "--restore"],
        ):
            with (
                self.subTest(args=args),
                patch.object(h.verifier, "paths") as paths,
                patch.object(h.sys, "stderr", io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                h.main(args)
            paths.assert_not_called()


if __name__ == "__main__":
    unittest.main()
