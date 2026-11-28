"""Offline state-machine and command-boundary tests; no switch connections."""

from contextlib import contextmanager
from datetime import datetime
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

SPEC = spec_from_file_location(
    "persist", Path(__file__).with_name("persist-identity.py")
)
assert SPEC is not None and SPEC.loader is not None
persist = module_from_spec(SPEC)
SPEC.loader.exec_module(persist)
VERSION = "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE 48-port Management Module\nThe system : started=cold start\n"
B = (
    "ver 08.0.30uT7f3",
    "username root password encrypted-baseline",
    "aaa authentication login default local",
    "aaa authentication enable default local",
    "vlan 1",
    "end",
)
E = (
    *B[:-1],
    "username homelab_audit privilege 5 password encrypted 8 exact-reviewed",
    "end",
)
OTHER = (*B[:-1], "vlan 2", "end")
PAYLOAD = {"root_password": "root-private-fixture", "audit_password": "A" * 32}


def console(*states):
    result = MagicMock()
    result.command.side_effect = [
        value
        for running, startup in states
        for value in (VERSION, "\n".join(running), "\n".join(startup))
    ]

    def read(*args, **kwargs):
        command = result.channel.sendall.call_args.args[0].strip()
        prompt = (
            "headwater(config)#"
            if command in ("configure terminal", "no username homelab_audit")
            else "headwater#"
        )
        return command + "\n" + prompt

    result.read.side_effect = read
    return result


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="persist-test-")
        self.parent = Path(self.folder.name)
        self.runtime = self.parent / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.env = {
            "BROCADE_RUNTIME_PRIVATE": str(self.parent),
            "BROCADE_BOOTSTRAP_ADMITTED": "yes",
            "BROCADE_ROOT_RESCUE_VERIFIED": "yes",
            "BROCADE_BOOTSTRAP_BASELINE_SHA256": persist.canonical_hash(B),
            "BROCADE_BOOTSTRAP_BASELINE": str(self.parent / "before.json"),
            "BROCADE_PERSIST_EXPECTED": str(self.parent / "expected.json"),
            "BROCADE_PERSIST_AUDIT_CAPTURE": str(self.parent / "audit-capture.json"),
        }
        self.write(
            "before.json",
            {
                "host": persist.bootstrap.HOST,
                "version": VERSION,
                "running": B,
                "startup": B,
            },
        )
        self.write(
            "expected.json",
            {
                "host": persist.bootstrap.HOST,
                "version": VERSION,
                "running": E,
                "startup": B,
            },
        )
        self.write(
            "audit-capture.json",
            [
                {"command": command, "stdout": raw}
                for command, raw in zip(
                    persist.capture.COMMANDS,
                    (VERSION, "\n".join(E), "\n".join(B)),
                    strict=True,
                )
            ],
        )

    def tearDown(self):
        self.folder.cleanup()

    def write(self, name, value):
        path = self.parent / name
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)

    def sessions(self, consoles):
        queue = list(consoles)

        @contextmanager
        def session(*args, **kwargs):
            if not queue:
                raise ConnectionError("private transport unavailable")
            yield queue.pop(0), PAYLOAD

        return patch.object(persist.bootstrap, "session", side_effect=session)

    def run_persist(self):
        persist.persist(self.parent, self.runtime, self.env, PAYLOAD)

    def run_rollback(self):
        persist.rollback_persisted(
            self.parent,
            self.runtime,
            self.env,
            {"root_password": PAYLOAD["root_password"]},
        )

    def test_persistence_exact_state_fresh_sessions_single_save_and_bound_receipt(self):
        consoles = [
            console((E, B)),
            console((E, B)),
            console((E, B)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
        ]
        consoles[2].read.side_effect = ["write memory\ncompleted\nheadwater#"]
        with (
            self.sessions(consoles) as sessions,
            patch.object(persist, "admission") as admission,
        ):
            self.run_persist()
        self.assertEqual(sessions.call_count, 6)
        self.assertEqual(admission.call_count, 3)
        self.assertEqual(
            consoles[0].channel.sendall.call_args_list[0].args,
            ("configure terminal\r",),
        )
        self.assertEqual(
            consoles[2].channel.sendall.call_args_list[0].args, ("write memory\r",)
        )
        consoles[1].deny_configuration.assert_called_once_with(root_control=True)
        consoles[5].deny_configuration.assert_called_once_with(root_control=True)
        receipt = json.loads((self.runtime / "persistence.json").read_text())
        self.assertEqual(receipt["baseline_sha256"], persist.canonical_hash(B))
        self.assertEqual(receipt["expected_sha256"], persist.canonical_hash(E))
        self.assertEqual(
            receipt["audit_capture_sha256"],
            hashlib.sha256(
                (self.parent / "audit-capture.json").read_bytes()
            ).hexdigest(),
        )
        self.assertTrue((self.runtime / "save-attempt.json").exists())
        self.assertTrue(
            all(path.stat().st_mode & 0o777 == 0o600 for path in self.runtime.iterdir())
        )

    def test_drift_at_fresh_presave_guard_prevents_write(self):
        consoles = [console((E, B)), console((E, B)), console((OTHER, B))]
        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            self.assertRaises(persist.Rejected),
        ):
            self.run_persist()
        consoles[2].channel.sendall.assert_not_called()
        self.assertFalse((self.runtime / "save-attempt.json").exists())

    def test_audit_drift_and_failed_denial_prevent_save(self):
        for mismatch in (True, False):
            with self.subTest(mismatch=mismatch):
                root, audit = console((E, B)), console((OTHER if mismatch else E, B))
                audit.deny_configuration.side_effect = persist.bootstrap.Rejected(
                    "private denial failure"
                )
                with (
                    self.sessions([root, audit]),
                    patch.object(persist, "admission"),
                    self.assertRaises((persist.Rejected, persist.bootstrap.Rejected)),
                ):
                    self.run_persist()
                self.assertFalse((self.runtime / "save-attempt.json").exists())
                (self.runtime / "expected.json").unlink()

    def test_partial_malformed_wrong_target_and_account_evidence_rejected_before_transport(
        self,
    ):
        original = (self.parent / "expected.json").read_bytes()
        for case in (
            "partial",
            "duplicate",
            "target",
            "account",
            "mode",
            "oversize",
            "hash",
        ):
            with self.subTest(case=case):
                path = self.parent / "expected.json"
                path.write_bytes(original)
                path.chmod(0o600)
                env = dict(self.env)
                if case == "partial":
                    data = json.loads(original)
                    data["version"] = VERSION.removesuffix(
                        "The system : started=cold start\n"
                    )
                    self.write("expected.json", data)
                elif case == "duplicate":
                    path.write_bytes(
                        original.replace(b'"host":', b'"host":"duplicate", "host":')
                    )
                elif case == "target":
                    data = json.loads(original)
                    data["host"] = "192.0.2.1"
                    self.write("expected.json", data)
                elif case == "account":
                    data = json.loads(original)
                    data["running"] = list(OTHER)
                    self.write("expected.json", data)
                elif case == "mode":
                    path.chmod(0o644)
                elif case == "oversize":
                    path.write_bytes(b"x" * (persist.LIMIT + 1))
                elif case == "hash":
                    env["BROCADE_BOOTSTRAP_BASELINE_SHA256"] = "0" * 64
                with (
                    patch.object(persist.bootstrap, "session") as transport,
                    patch.object(persist, "admission"),
                    self.assertRaises(Exception),
                ):
                    persist.persist(self.parent, self.runtime, env, PAYLOAD)
                transport.assert_not_called()

    def test_actual_capture_account_must_equal_reviewed_line(self):
        data = json.loads((self.parent / "audit-capture.json").read_bytes())
        data[1]["stdout"] = data[1]["stdout"].replace(
            "exact-reviewed", "another-valid-account-hash"
        )
        self.write("audit-capture.json", data)
        with (
            patch.object(persist.bootstrap, "session") as transport,
            patch.object(persist, "admission"),
            self.assertRaises(persist.Rejected),
        ):
            self.run_persist()
        transport.assert_not_called()

    def test_interrupted_save_classifies_all_known_pairs_without_retry(self):
        for state, label in (
            ((B, B), "original/original"),
            ((E, B), "expected/original"),
            ((E, E), "expected/expected"),
            ((B, E), "original/expected"),
            ((OTHER, B), "unrelated"),
        ):
            with self.subTest(state=label):
                initial, audit, writer, readback = (
                    console((E, B)),
                    console((E, B)),
                    console((E, B)),
                    console(state),
                )
                writer.channel.sendall.side_effect = ConnectionError("secret-fixture")
                with (
                    self.sessions([initial, audit, writer, readback]),
                    patch.object(persist, "admission"),
                    self.assertRaises(persist.Uncertain),
                ):
                    self.run_persist()
                writer.channel.sendall.assert_called_once_with("write memory\r")
                readback.configure.assert_not_called()
                self.assertFalse((self.runtime / "persistence.json").exists())
                receipt = json.loads(
                    (self.runtime / "uncertain-readback.json").read_text()
                )
                self.assertEqual(receipt["observed_state"], label)
                for path in self.runtime.iterdir():
                    path.unlink()
                pending = self.parent / "brocade-persistence-ledger/pending.json"
                if pending.exists():
                    pending.unlink()

    def test_unreadable_uncertain_state_and_postsave_audit_failure_have_no_acceptance(
        self,
    ):
        initial, audit, writer = console((E, B)), console((E, B)), console((E, B))
        writer.read.side_effect = KeyboardInterrupt()
        with (
            self.sessions([initial, audit, writer]),
            patch.object(persist, "admission"),
            self.assertRaises(persist.Uncertain),
        ):
            self.run_persist()
        self.assertEqual(
            json.loads((self.runtime / "uncertain-readback.json").read_text())[
                "observed_state"
            ],
            "unreadable",
        )
        self.assertFalse((self.runtime / "persistence.json").exists())
        for path in self.runtime.iterdir():
            path.unlink()
        pending = self.parent / "brocade-persistence-ledger/pending.json"
        if pending.exists():
            pending.unlink()
        consoles = [
            console((E, B)),
            console((E, B)),
            console((E, B)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
        ]
        consoles[2].read.side_effect = ["write memory\ncompleted\nheadwater#"]
        consoles[5].deny_configuration.side_effect = persist.bootstrap.Rejected(
            "failed"
        )
        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            self.assertRaises(persist.Uncertain),
        ):
            self.run_persist()
        self.assertFalse((self.runtime / "persistence.json").exists())
        self.assertTrue(all(not c.configure.called for c in consoles))

    def test_all_exact_rollback_states_remove_only_audit_and_save_only_if_needed(self):
        for running, startup in ((B, B), (E, B), (B, E), (E, E)):
            with self.subTest(running=running == E, startup=startup == E):
                states = [(running, startup)]
                if running == E:
                    states += [(running, startup), (B, startup)]
                consoles = [
                    console(*states),
                    console((B, startup)),
                    console((B, B)),
                    console((B, B)),
                ]
                consoles[1].read.side_effect = ["write memory\ncompleted\nheadwater#"]
                with (
                    self.sessions(consoles),
                    patch.object(persist, "admission"),
                ):
                    self.run_rollback()
                if running == E:
                    consoles[0].channel.sendall.assert_any_call(
                        "no username homelab_audit\r"
                    )
                else:
                    consoles[0].channel.sendall.assert_not_called()
                if startup == E:
                    consoles[1].channel.sendall.assert_called_once_with(
                        "write memory\r"
                    )
                else:
                    consoles[1].channel.sendall.assert_not_called()
                receipt = json.loads(
                    (self.runtime / "persisted-rollback.json").read_text()
                )
                self.assertEqual(receipt["save_performed"], startup == E)
                for path in self.runtime.iterdir():
                    path.unlink()
                pending = self.parent / "brocade-persistence-ledger/pending.json"
                if pending.exists():
                    pending.unlink()

    def test_rollback_unrelated_predelete_and_presave_drift_block_mutations(self):
        cases = [
            ([console((OTHER, B))], False),
            ([console((E, B), (OTHER, B))], False),
            ([console((B, E)), console((OTHER, E))], False),
        ]
        for consoles, _ in cases:
            with (
                self.sessions(consoles),
                patch.object(persist, "admission"),
                self.assertRaises(persist.Rejected),
            ):
                self.run_rollback()
            for c in consoles:
                c.configure.assert_not_called()
                c.channel.sendall.assert_not_called()

    def test_save_and_positive_root_control_exact_boundaries(self):
        root = console()
        persist.root_control(root)
        self.assertEqual(
            [call.args[0] for call in root.channel.sendall.call_args_list],
            ["configure terminal\r", "exit\r"],
        )
        for raw in (
            "write memory\n% Access denied\nheadwater#",
            "other\nheadwater#",
            "write memory\nheadwater>",
            "write memory\nfailed\nheadwater#",
        ):
            c = console()
            c.read.side_effect = [raw]
            with self.assertRaises(persist.Rejected):
                persist.save(c)
            c.channel.sendall.assert_called_once_with("write memory\r")
        c = console()
        c.read.side_effect = [
            "configure terminal\nInvalid input -> configure terminal\nheadwater#"
        ]
        with self.assertRaises(persist.Rejected):
            persist.root_control(c)
        c.channel.sendall.assert_called_once_with("configure terminal\r")

    def test_cli_admission_and_credentials_rejection_never_reaches_transport(self):
        with (
            patch("sys.argv", ["persist-identity.py", "--persist"]),
            patch.object(
                persist,
                "admission",
                side_effect=persist.bootstrap.Rejected("private"),
            ),
            patch.object(persist.bootstrap, "paths") as paths,
            patch.object(persist.sys, "stderr", io.StringIO()),
        ):
            self.assertEqual(persist.main(), 2)
        paths.assert_not_called()
        for raw in (
            "{}",
            '{"root_password":"x","root_password":"y"}',
            '{"root_password":"x\\n"}',
            " " * 8193,
        ):
            with (
                patch.object(persist.sys, "stdin", io.StringIO(raw)),
                self.assertRaises(
                    (persist.Rejected, persist.bootstrap.Rejected, ValueError)
                ),
            ):
                persist.credentials(False)

    def test_cli_transport_and_diagnostics_never_expose_secrets(self):
        stderr = io.StringIO()
        with (
            patch("sys.argv", ["persist-identity.py", "--persist"]),
            patch.object(persist, "admission"),
            patch.object(persist, "credentials", return_value=PAYLOAD),
            patch.object(
                persist.bootstrap, "paths", return_value=(self.parent, self.runtime)
            ),
            patch.object(
                persist, "persist", side_effect=ConnectionError("root-private-fixture")
            ),
            patch.object(persist.sys, "stderr", stderr),
        ):
            self.assertEqual(persist.main(), 2)
        self.assertNotIn(PAYLOAD["root_password"], stderr.getvalue())
        failure = (self.runtime / "persistence-failure.json").read_text()
        self.assertNotIn(PAYLOAD["root_password"], failure)
        self.assertFalse(json.loads(failure)["outcome_uncertain"])

    def test_failed_uncertainty_diagnostic_cannot_downgrade_attempted_write(self):
        initial, audit, writer = console((E, B)), console((E, B)), console((E, B))
        writer.channel.sendall.side_effect = ConnectionError("root-private-fixture")
        stderr = io.StringIO()
        with (
            patch("sys.argv", ["persist-identity.py", "--persist"]),
            patch.object(persist, "admission"),
            patch.object(persist, "credentials", return_value=PAYLOAD),
            patch.object(
                persist.bootstrap, "paths", return_value=(self.parent, self.runtime)
            ),
            self.sessions([initial, audit, writer]),
            patch.object(
                persist,
                "uncertain_readback",
                side_effect=OSError("private storage failure"),
            ),
            patch.object(persist.sys, "stderr", stderr),
            patch.dict(persist.os.environ, self.env, clear=True),
        ):
            self.assertEqual(persist.main(), 2)
        self.assertIn("outcome uncertain", stderr.getvalue())
        self.assertNotIn("root-private-fixture", stderr.getvalue())
        self.assertTrue(
            json.loads((self.runtime / "persistence-failure.json").read_text())[
                "outcome_uncertain"
            ]
        )
        self.assertFalse((self.runtime / "persistence.json").exists())

    def test_closed_prewrite_window_and_missing_attempt_receipt_prevent_save(self):
        for gate in ("window", "receipt"):
            consoles = [console((E, B)), console((E, B)), console((E, B))]
            actual_json = persist.bootstrap.private_json

            def private_json(path, value):
                if gate == "receipt" and path.name == "save-attempt.json":
                    raise OSError("private storage failure")
                return actual_json(path, value)

            with (
                self.sessions(consoles),
                patch.object(
                    persist,
                    "admission",
                    side_effect=[None, None, persist.Rejected("closed")]
                    if gate == "window"
                    else None,
                ),
                patch.object(
                    persist.bootstrap, "private_json", side_effect=private_json
                ),
                self.assertRaises(
                    (persist.bootstrap.Rejected, persist.Rejected, OSError)
                ),
            ):
                self.run_persist()
            consoles[2].channel.sendall.assert_not_called()
            for path in self.runtime.iterdir():
                path.unlink()
            pending = self.parent / "brocade-persistence-ledger/pending.json"
            if pending.exists():
                pending.unlink()

    def create_pending(self):
        _, _, _, digests = persist.evidence(self.env, persistence=True)
        origin = self.parent / "origin-runtime"
        origin.mkdir(mode=0o700, exist_ok=True)
        self.write(
            "origin-runtime/save-attempt.json", {"command": "write memory", **digests}
        )
        with persist.locked_ledger(self.env, origin) as ledger:
            ledger.begin("persist", digests)
        return self.parent / "brocade-persistence-ledger/pending.json"

    def test_persistence_and_recovery_windows_are_rechecked_with_exact_deadlines(self):
        for hour, minute, ordinary, recovery in (
            (22, 59, False, False),
            (23, 0, True, True),
            (2, 59, True, True),
            (3, 0, False, True),
            (3, 59, False, True),
            (4, 0, False, False),
        ):
            now = datetime(
                2026, 10, 9, hour, minute, tzinfo=ZoneInfo("America/New_York")
            )
            for mode, allowed in ((False, ordinary), (True, recovery)):
                with self.subTest(hour=hour, minute=minute, recovery=mode):
                    if allowed:
                        persist.admission(self.env, recovery=mode, now=now)
                    else:
                        with self.assertRaises(persist.Rejected):
                            persist.admission(self.env, recovery=mode, now=now)
        for name in (
            "BROCADE_BOOTSTRAP_ADMITTED",
            "BROCADE_ROOT_RESCUE_VERIFIED",
            "BROCADE_BOOTSTRAP_BASELINE_SHA256",
        ):
            env = dict(self.env)
            del env[name]
            with self.assertRaises(persist.Rejected):
                persist.admission(
                    env,
                    now=datetime(2026, 10, 9, 23, tzinfo=ZoneInfo("America/New_York")),
                )

    def test_nonblocking_stable_lock_blocks_second_operation(self):
        with (
            persist.locked_ledger(self.env, self.runtime),
            patch.object(persist, "admission"),
            patch.object(persist.bootstrap, "session") as session,
            self.assertRaises(persist.Rejected),
        ):
            self.run_persist()
        session.assert_not_called()
        lock = self.parent / "brocade-persistence-ledger/lock"
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)
        self.assertEqual(lock.parent.stat().st_mode & 0o777, 0o700)

    def test_pending_persist_blocks_new_invocation_without_transport(self):
        pending = self.create_pending()
        original = pending.read_bytes()
        with (
            patch.object(persist, "admission"),
            patch.object(persist.bootstrap, "session") as session,
            self.assertRaises(persist.Uncertain),
        ):
            self.run_persist()
        session.assert_not_called()
        self.assertEqual(pending.read_bytes(), original)

    def test_pending_recovery_all_known_pairs_need_two_stable_fresh_reads(self):
        for running, startup in ((B, B), (E, B), (B, E), (E, E)):
            with self.subTest(running=running == E, startup=startup == E):
                pending = self.create_pending()
                data = json.loads(pending.read_bytes())
                data["source_sha256"]["persist-identity.py"] = "0" * 64
                pending.write_text(json.dumps(data), encoding="utf-8")
                states = [(running, startup)]
                if running == E:
                    states += [(running, startup), (B, startup)]
                consoles = [
                    console((running, startup)),
                    console((running, startup)),
                    console(*states),
                    console((B, startup)),
                    console((B, B)),
                    console((B, B)),
                ]
                consoles[3].read.side_effect = ["write memory\ncompleted\nheadwater#"]
                with self.sessions(consoles), patch.object(persist, "admission"):
                    self.run_rollback()
                self.assertFalse(pending.exists())
                self.assertTrue((self.runtime / "pending-reconciliation.json").exists())
                self.assertEqual(
                    json.loads(
                        (self.runtime / "pending-reconciliation.json").read_text()
                    )["pending"]["source_sha256"]["persist-identity.py"],
                    "0" * 64,
                )
                for path in self.runtime.iterdir():
                    path.unlink()

    def test_pending_reconciliation_unknown_different_unreadable_and_drift_have_zero_writes(
        self,
    ):
        for case in ("different", "unrelated", "unreadable", "post-reconcile-drift"):
            pending = self.create_pending()
            consoles = [
                console((E, E)),
                console(
                    (B, E)
                    if case == "different"
                    else (OTHER, E)
                    if case == "unrelated"
                    else (E, E)
                ),
            ]
            if case == "unreadable":
                consoles[1].command.side_effect = ConnectionError("private")
            if case == "post-reconcile-drift":
                consoles.append(console((B, E)))
            with (
                self.sessions(consoles),
                patch.object(persist, "admission"),
                self.assertRaises(persist.Uncertain),
            ):
                self.run_rollback()
            self.assertTrue(pending.exists())
            self.assertFalse((self.runtime / "persisted-rollback.json").exists())
            for c in consoles:
                c.configure.assert_not_called()
                c.channel.sendall.assert_not_called()
            pending.unlink()
            for path in self.runtime.iterdir():
                path.unlink()

    def test_malformed_pending_and_binding_changes_cannot_reach_transport(self):
        for case in (
            "malformed",
            "host",
            "fingerprint",
            "baseline_sha256",
            "expected_sha256",
            "mode",
            "symlink",
        ):
            pending = self.create_pending()
            data = json.loads(pending.read_bytes())
            if case == "malformed":
                pending.write_bytes(b"{")
            elif case == "mode":
                pending.chmod(0o644)
            elif case == "symlink":
                retained = pending.with_name("retained.json")
                pending.rename(retained)
                pending.symlink_to(retained)
            else:
                data[case] = "0" * 64
                pending.write_text(json.dumps(data), encoding="utf-8")
            with (
                patch.object(persist, "admission"),
                patch.object(persist.bootstrap, "session") as session,
                self.assertRaises(persist.Uncertain),
            ):
                self.run_rollback()
            session.assert_not_called()
            pending.unlink()

    def test_unsafe_ledger_directory_and_lock_rejected(self):
        path = self.parent / "brocade-persistence-ledger"
        path.symlink_to(self.runtime, target_is_directory=True)
        with self.assertRaises(persist.launcher.PrerequisiteError):
            with persist.locked_ledger(self.env, self.runtime):
                pass
        path.unlink()
        path.mkdir(mode=0o755)
        path.chmod(0o755)
        with self.assertRaises(persist.launcher.PrerequisiteError):
            with persist.locked_ledger(self.env, self.runtime):
                pass
        path.chmod(0o700)
        lock = path / "lock"
        lock.symlink_to(self.parent / "before.json")
        with self.assertRaises(OSError):
            with persist.locked_ledger(self.env, self.runtime):
                pass
        lock.unlink()
        lock.write_bytes(b"")
        lock.chmod(0o644)
        with self.assertRaises(persist.Rejected):
            with persist.locked_ledger(self.env, self.runtime):
                pass

    def test_pending_fsync_failure_before_mutation_leaves_blocking_record(self):
        with persist.locked_ledger(self.env, self.runtime):
            pass
        consoles = [console((E, B)), console((E, B)), console((E, B))]
        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            patch.object(persist.os, "fsync", side_effect=OSError("private storage")),
            self.assertRaises(OSError),
        ):
            self.run_persist()
        consoles[2].channel.sendall.assert_not_called()
        self.assertTrue(
            (self.parent / "brocade-persistence-ledger/pending.json").exists()
        )
        self.assertFalse((self.runtime / "persistence.json").exists())

    def test_cleanup_directory_fsync_failure_preserves_pending_and_receipt_no_repeat(
        self,
    ):
        consoles = [
            console((E, B)),
            console((E, B)),
            console((E, B)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
        ]
        consoles[2].read.side_effect = ["write memory\ncompleted\nheadwater#"]
        actual_sync = persist.sync_directory

        def sync(path):
            if (
                path.name == "brocade-persistence-ledger"
                and not (path / "pending.json").exists()
            ):
                raise OSError("cleanup sync failure")
            return actual_sync(path)

        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            patch.object(persist, "sync_directory", side_effect=sync),
            self.assertRaises(persist.Uncertain),
        ):
            self.run_persist()
        self.assertTrue((self.runtime / "persistence.json").exists())
        self.assertTrue(
            (self.parent / "brocade-persistence-ledger/pending.json").exists()
        )
        consoles[2].channel.sendall.assert_called_once_with("write memory\r")

    def test_rollback_remove_save_failure_and_postdelete_drift_never_retry(self):
        for case in ("remove", "save", "postdelete-drift"):
            states = [(E, E), (E, E), (OTHER if case == "postdelete-drift" else B, E)]
            initial = console(*states)
            if case == "remove":

                def fail_remove(command):
                    if command == "no username homelab_audit\r":
                        raise ConnectionError("private remove failure")

                initial.channel.sendall.side_effect = fail_remove
            writer = console((B, E))
            writer.read.side_effect = ConnectionError("private save failure")
            consoles = [initial] if case != "save" else [initial, writer]
            consoles.append(console((B, E)))
            with (
                self.sessions(consoles),
                patch.object(persist, "admission"),
                self.assertRaises(persist.Uncertain),
            ):
                self.run_rollback()
            self.assertTrue(
                (self.parent / "brocade-persistence-ledger/pending.json").exists()
            )
            self.assertFalse((self.runtime / "persisted-rollback.json").exists())
            sent = [call.args[0] for call in initial.channel.sendall.call_args_list]
            self.assertEqual(sent.count("no username homelab_audit\r"), 1)
            if case == "save":
                writer.channel.sendall.assert_called_once_with("write memory\r")
            else:
                writer.channel.sendall.assert_not_called()
            (self.parent / "brocade-persistence-ledger/pending.json").unlink()
            for path in self.runtime.iterdir():
                path.unlink()

    def test_pending_with_unavailable_recovery_evidence_stays_uncertain(self):
        pending = self.create_pending()
        (self.parent / "before.json").unlink()
        with (
            patch.object(persist, "admission"),
            patch.object(persist.bootstrap, "session") as session,
            self.assertRaises(persist.Uncertain),
        ):
            self.run_rollback()
        session.assert_not_called()
        self.assertTrue(pending.exists())

    def test_receipt_fsync_failure_cannot_clear_pending_or_repeat_write(self):
        consoles = [
            console((E, B)),
            console((E, B)),
            console((E, B)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
        ]
        consoles[2].read.side_effect = ["write memory\ncompleted\nheadwater#"]
        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            patch.object(
                persist, "durable_receipt", side_effect=OSError("receipt fsync failure")
            ),
            self.assertRaises(persist.Uncertain),
        ):
            self.run_persist()
        self.assertTrue(
            (self.parent / "brocade-persistence-ledger/pending.json").exists()
        )
        self.assertFalse((self.runtime / "persistence.json").exists())
        consoles[2].channel.sendall.assert_called_once_with("write memory\r")

    def test_runtime_entry_is_durable_before_pending_unlink(self):
        consoles = [
            console((E, B)),
            console((E, B)),
            console((E, B)),
            console((E, E)),
            console((E, E)),
            console((E, E)),
        ]
        consoles[2].read.side_effect = ["write memory\ncompleted\nheadwater#"]
        events = []
        actual_sync = persist.sync_directory
        actual_unlink = Path.unlink

        def sync(path):
            events.append(("sync", path))
            return actual_sync(path)

        def unlink(path, *args, **kwargs):
            events.append(("unlink", path))
            return actual_unlink(path, *args, **kwargs)

        with (
            self.sessions(consoles),
            patch.object(persist, "admission"),
            patch.object(persist, "sync_directory", side_effect=sync),
            patch.object(Path, "unlink", autospec=True, side_effect=unlink),
        ):
            self.run_persist()
        pending = self.parent / "brocade-persistence-ledger/pending.json"
        index = events.index(("unlink", pending))
        self.assertEqual(
            events[index - 2 : index], [("sync", self.runtime), ("sync", self.parent)]
        )

    def test_read_only_pending_acceptance_has_no_save_remove_or_new_pending(self):
        pending = self.create_pending()
        old = json.loads(pending.read_bytes())
        old["source_sha256"]["persist-identity.py"] = "0" * 64
        pending.write_text(json.dumps(old), encoding="utf-8")
        consoles = [console((E, E)) for _ in range(4)]
        with (
            self.sessions(consoles) as sessions,
            patch.object(persist, "admission") as admission,
            patch.object(persist, "save") as save,
            patch.object(persist, "remove_account") as remove,
            patch.object(persist.Ledger, "begin") as begin,
        ):
            persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
        save.assert_not_called()
        remove.assert_not_called()
        begin.assert_not_called()
        self.assertFalse(pending.exists())
        self.assertEqual(sessions.call_count, 4)
        self.assertEqual(
            sessions.call_args_list[2].kwargs["user"], persist.bootstrap.USER
        )
        self.assertTrue(
            all(call.kwargs["recovery"] for call in admission.call_args_list)
        )
        receipt = json.loads((self.runtime / "verified-persistence.json").read_text())
        self.assertTrue(receipt["read_only_acceptance"])
        self.assertTrue(receipt["state_based_acceptance"])
        self.assertFalse(receipt["save_command_reissued"])
        self.assertFalse(receipt["save_acknowledgement_checked"])
        offset = datetime.fromisoformat(receipt["state_verified_at"]).utcoffset()
        assert offset is not None
        self.assertEqual(offset.total_seconds(), 0)
        self.assertEqual(receipt["pending"], old)
        consoles[2].deny_configuration.assert_called_once_with(root_control=True)
        sent = [
            call.args[0] for c in consoles for call in c.channel.sendall.call_args_list
        ]
        self.assertEqual(sent, ["configure terminal\r", "exit\r"])
        self.assertTrue(
            all(
                call.kwargs["audit"] is False
                for c in consoles
                for call in c.command.call_args_list
            )
        )

    def test_read_only_verification_requires_pending_persist_and_original_capture(self):
        with (
            patch.object(persist, "admission"),
            patch.object(persist.bootstrap, "session") as session,
            self.assertRaises(persist.Rejected),
        ):
            persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
        session.assert_not_called()
        for case in ("wrong-mode", "wrong-capture", "wrong-binding"):
            pending = self.create_pending()
            data = json.loads(pending.read_bytes())
            if case == "wrong-mode":
                data["mode"] = "rollback-persisted"
                del data["audit_capture_sha256"]
            elif case == "wrong-capture":
                data["audit_capture_sha256"] = "0" * 64
            else:
                data["expected_sha256"] = "0" * 64
            pending.write_text(json.dumps(data), encoding="utf-8")
            original = pending.read_bytes()
            with (
                patch.object(persist, "admission"),
                patch.object(persist.bootstrap, "session") as session,
                self.assertRaises(persist.Uncertain),
            ):
                persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
            session.assert_not_called()
            self.assertEqual(pending.read_bytes(), original)
            self.assertFalse((self.runtime / "verified-persistence.json").exists())
            pending.unlink()

    def test_read_only_verification_drift_unreadable_and_audit_denial_preserve_pending(
        self,
    ):
        for case in (
            "first-root",
            "second-root",
            "audit-state",
            "renewed-root",
            "unreadable",
            "audit-denial",
        ):
            pending = self.create_pending()
            original = pending.read_bytes()
            consoles = [console((E, E)) for _ in range(4)]
            index = {
                "first-root": 0,
                "second-root": 1,
                "audit-state": 2,
                "renewed-root": 3,
            }.get(case)
            if index is not None:
                consoles[index] = console((E, B))
            if case == "unreadable":
                consoles[0].command.side_effect = ConnectionError("private-fixture")
            if case == "audit-denial":
                consoles[2].deny_configuration.side_effect = persist.bootstrap.Rejected(
                    "private-fixture"
                )
            with (
                self.sessions(consoles),
                patch.object(persist, "admission"),
                patch.object(persist, "save") as save,
                patch.object(persist, "remove_account") as remove,
                self.assertRaises(persist.Uncertain),
            ):
                persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
            save.assert_not_called()
            remove.assert_not_called()
            self.assertEqual(pending.read_bytes(), original)
            self.assertFalse((self.runtime / "verified-persistence.json").exists())
            pending.unlink()

    def test_read_only_verification_storage_failure_preserves_pending(self):
        for case in ("receipt", "cleanup", "closed-window"):
            pending = self.create_pending()
            original = pending.read_bytes()
            consoles = [console((E, E)) for _ in range(4)]
            with (
                self.sessions(consoles),
                patch.object(
                    persist,
                    "admission",
                    side_effect=[None, persist.Rejected("closed")]
                    if case == "closed-window"
                    else None,
                ),
                patch.object(
                    persist,
                    "durable_receipt",
                    side_effect=OSError("private storage")
                    if case == "receipt"
                    else persist.durable_receipt,
                ),
                patch.object(
                    persist.Ledger,
                    "finish",
                    side_effect=OSError("private cleanup")
                    if case == "cleanup"
                    else persist.Ledger.finish,
                    autospec=True,
                ),
                self.assertRaises(persist.Uncertain),
            ):
                persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
            self.assertEqual(pending.read_bytes(), original)
            if case != "cleanup":
                self.assertFalse((self.runtime / "verified-persistence.json").exists())
            pending.unlink()
            for path in self.runtime.iterdir():
                path.unlink()

    def test_pending_acceptance_origin_runtime_and_save_attempt_must_match(self):
        for case in (
            "outside",
            "missing-runtime",
            "runtime-mode",
            "runtime-symlink",
            "missing-attempt",
            "mismatched-attempt",
            "attempt-mode",
        ):
            pending = self.create_pending()
            data = json.loads(pending.read_bytes())
            origin = self.parent / "origin-runtime"
            attempt = origin / "save-attempt.json"
            if case == "outside":
                data["runtime"] = str(self.parent.parent / "outside-origin")
            elif case == "missing-runtime":
                data["runtime"] = str(self.parent / "missing-origin")
            elif case == "runtime-mode":
                origin.chmod(0o755)
            elif case == "runtime-symlink":
                link = self.parent / "origin-link"
                link.symlink_to(origin, target_is_directory=True)
                data["runtime"] = str(link)
            elif case == "missing-attempt":
                attempt.unlink()
            elif case == "mismatched-attempt":
                payload = json.loads(attempt.read_bytes())
                payload["audit_capture_sha256"] = "0" * 64
                attempt.write_text(json.dumps(payload), encoding="utf-8")
            elif case == "attempt-mode":
                attempt.chmod(0o644)
            pending.write_text(json.dumps(data), encoding="utf-8")
            original = pending.read_bytes()
            with (
                patch.object(persist, "admission"),
                patch.object(persist.bootstrap, "session") as session,
                self.assertRaises(persist.Uncertain),
            ):
                persist.verify_persisted(self.parent, self.runtime, self.env, PAYLOAD)
            session.assert_not_called()
            self.assertEqual(pending.read_bytes(), original)
            self.assertFalse((self.runtime / "verified-persistence.json").exists())
            pending.unlink()
            origin.chmod(0o700)

    def test_verify_persisted_cli_uses_two_credentials_and_recovery_gate(self):
        with (
            patch("sys.argv", ["persist-identity.py", "--verify-persisted"]),
            patch.object(persist, "admission") as admission,
            patch.object(persist, "credentials", return_value=PAYLOAD) as credentials,
            patch.object(
                persist.bootstrap, "paths", return_value=(self.parent, self.runtime)
            ),
            patch.object(persist, "verify_persisted") as verify,
            patch.object(persist.sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(persist.main(), 0)
        admission.assert_called_once_with(persist.os.environ, recovery=True)
        credentials.assert_called_once_with(True)
        verify.assert_called_once()

    def test_removal_configuration_entry_crossing_deadline_exits_without_removing(self):
        before = datetime(2026, 10, 9, 3, 59, 59, tzinfo=ZoneInfo("America/New_York"))
        deadline = datetime(2026, 10, 9, 4, 0, tzinfo=ZoneInfo("America/New_York"))
        clock = [before]
        c = console()

        def read(*args):
            command = c.channel.sendall.call_args.args[0].strip()
            if command == "configure terminal":
                clock[0] = deadline
                return "configure terminal\nheadwater(config)#"
            return "exit\nheadwater#"

        actual_admission = persist.admission
        c.read.side_effect = read
        actual_admission(self.env, recovery=True, now=clock[0])
        with (
            patch.object(
                persist,
                "admission",
                side_effect=lambda env, recovery=False: actual_admission(
                    env, recovery=recovery, now=clock[0]
                ),
            ),
            self.assertRaises(persist.Rejected),
        ):
            persist.remove_account(c, self.env)
        self.assertEqual(
            [call.args[0] for call in c.channel.sendall.call_args_list],
            ["configure terminal\r", "exit\r"],
        )


if __name__ == "__main__":
    unittest.main()
