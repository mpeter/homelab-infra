"""Filesystem and failure contract for the port exercise coordination journal."""

import fcntl
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import port_exercise_ledger as ledger_module
from port_exercise_ledger import (
    BINDING_KEYS,
    PHASES,
    Rejected,
    Uncertain,
    locked_exercise,
)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        self.parent.chmod(0o700)
        self.runtime = self.parent / "origin"
        self.runtime.mkdir(mode=0o700)
        self.binding = dict.fromkeys(BINDING_KEYS, "a" * 64)
        self.observed = {
            key: "a" * 64
            for key in ("running_sha256", "startup_sha256", "evidence_sha256")
        }

    def complete(self, ledger):
        for phase in PHASES:
            ledger.append_phase(
                phase, {} if phase.endswith("_intent") else self.observed
            )

    def test_order_resume_and_finish_keeps_origin(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            ledger.append_phase(PHASES[0], {})
            initial = dict(ledger.data)
        other = self.parent / "resume"
        other.mkdir(mode=0o700)
        with locked_exercise(self.parent, other) as ledger:
            ledger.load(self.binding)
            self.assertEqual(initial, ledger.data)
            for phase in PHASES[1:]:
                ledger.append_phase(
                    phase, {} if phase.endswith("_intent") else self.observed
                )
            ledger.finish()
            self.assertFalse(ledger.pending.exists())
        self.assertTrue((self.runtime / "exercise-complete.json").exists())
        self.assertEqual([], list(other.iterdir()))

    def test_any_pending_blocks_begin(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            for content in (b'{"schema":1}', b"broken"):
                ledger.pending.write_bytes(content)
                ledger.pending.chmod(0o600)
                with self.assertRaises(Uncertain):
                    ledger.begin(self.binding)
                ledger.pending.unlink()
            ledger.pending.symlink_to(self.parent / "absent")
            with self.assertRaises(Uncertain):
                ledger.begin(self.binding)

    def test_large_guest_proof_record_remains_bounded_and_readable(self):
        path = self.runtime / "large-proof.json"
        payload = ledger_module.canonical({"proof": "x" * (128 * 1024)})
        ledger_module.exclusive_write(path, payload)

        self.assertEqual(payload, ledger_module.read_file(path)[0])

    def test_binding_and_phase_validation(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            unstable = {**self.binding, "baseline_startup_sha256": "b" * 64}
            with self.assertRaises(Rejected):
                ledger.begin(unstable)
            ledger.begin(self.binding)
            with self.assertRaises(Rejected):
                ledger.append_phase(PHASES[1], self.observed)
            with self.assertRaises(Rejected):
                ledger.append_phase(PHASES[0], {"secret": "hidden"})
            with self.assertRaises(Rejected):
                ledger.finish()
            self.complete(ledger)
            self.assertEqual(8, len(ledger.phases))

    def test_real_flock_matches_existing_persistence_path(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            # persist-identity.py opens precisely this path with flock EX|NB.
            fd = os.open(ledger.path / "lock", os.O_RDWR | os.O_NOFOLLOW)
            self.addCleanup(os.close, fd)
            with self.assertRaises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(Rejected):
                with locked_exercise(self.parent, self.runtime):
                    self.fail("second lock admitted")

    def test_closed_object_rejects_descriptor_reuse_under_contender_lock(self):
        with locked_exercise(self.parent, self.runtime) as original:
            original.begin(self.binding)
            old_fd = original.lock_fd
        with locked_exercise(self.parent, self.runtime) as contender:
            self.assertEqual(old_fd, contender.lock_fd)
            with self.assertRaises(Rejected):
                original.append_phase(PHASES[0], {})
            with self.assertRaises(Rejected):
                original.finish()
            self.assertEqual([], list(self.runtime.iterdir()))

    def test_recovery_syncs_complete_bytes_after_failed_begin(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            with patch.object(ledger_module.os, "fsync", side_effect=OSError("fault")):
                with self.assertRaises(Uncertain):
                    ledger.begin(self.binding)
            expected = ledger.pending.stat().st_ino
        synced = []
        real_fsync = os.fsync

        def record_sync(fd):
            synced.append(os.fstat(fd).st_ino)
            real_fsync(fd)

        with patch.object(ledger_module.os, "fsync", side_effect=record_sync):
            with locked_exercise(self.parent, self.runtime) as recovered:
                recovered.load(self.binding)
        self.assertIn(expected, synced)

    def test_active_object_rejects_held_descriptor_inode_drift(self):
        with locked_exercise(self.parent, self.runtime) as original:
            original.begin(self.binding)
            replacement = self.parent / "replacement-fd"
            fd = os.open(replacement, os.O_CREAT | os.O_RDWR | os.O_EXCL, 0o600)
            try:
                os.dup2(fd, original.lock_fd)
            finally:
                os.close(fd)
            with locked_exercise(self.parent, self.runtime):
                with self.assertRaises(Uncertain):
                    original.append_phase(PHASES[0], {})

    def test_failed_final_append_recovery_syncs_all_records_before_finish(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            for phase in PHASES[:-1]:
                ledger.append_phase(
                    phase, {} if phase.endswith("_intent") else self.observed
                )
            with patch.object(ledger_module.os, "fsync", side_effect=OSError("fault")):
                with self.assertRaises(Uncertain):
                    ledger.append_phase(PHASES[-1], self.observed)
            expected = {ledger.pending.stat().st_ino}
            expected.update(path.stat().st_ino for path in self.runtime.iterdir())
        synced = set()
        real_fsync = os.fsync

        def record_sync(fd):
            synced.add(os.fstat(fd).st_ino)
            real_fsync(fd)

        with patch.object(ledger_module.os, "fsync", side_effect=record_sync):
            with locked_exercise(self.parent, self.runtime) as recovered:
                recovered.load(self.binding)
                self.assertTrue(expected.issubset(synced))
                recovered.finish()
                self.assertFalse(recovered.pending.exists())

    def test_recovery_resync_failure_keeps_pending_and_disallows_updates(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            ledger.append_phase(PHASES[0], {})
            raw = ledger.pending.read_bytes()
        with locked_exercise(self.parent, self.runtime) as recovered:
            with patch.object(ledger_module.os, "fsync", side_effect=OSError("fault")):
                with self.assertRaises(Uncertain):
                    recovered.load(self.binding)
            self.assertEqual(raw, recovered.pending.read_bytes())
            with self.assertRaises(Uncertain):
                recovered.append_phase(PHASES[1], self.observed)

    def test_recovery_directory_sync_failure_keeps_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            raw = ledger.pending.read_bytes()
        with locked_exercise(self.parent, self.runtime) as recovered:
            with patch.object(
                ledger_module, "sync_directory", side_effect=OSError("fault")
            ):
                with self.assertRaises(Uncertain):
                    recovered.load(self.binding)
            self.assertEqual(raw, recovered.pending.read_bytes())

    def test_lock_replacement_blocks_updates(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            lock = ledger.path / "lock"
            lock.rename(ledger.path / "old-lock")
            lock.write_bytes(b"")
            lock.chmod(0o600)
            with self.assertRaises(Uncertain):
                ledger.append_phase(PHASES[0], {})
            self.assertTrue(ledger.pending.exists())

    def test_pending_replacement_and_hardlink_rejected(self):
        for mutation in ("replace", "hardlink", "mode", "bytes"):
            with self.subTest(mutation=mutation):
                with locked_exercise(self.parent, self.runtime) as ledger:
                    ledger.begin(self.binding)
                    if mutation == "replace":
                        raw = ledger.pending.read_bytes()
                        ledger.pending.rename(ledger.path / "old-pending")
                        ledger.pending.write_bytes(raw)
                        ledger.pending.chmod(0o600)
                    elif mutation == "hardlink":
                        os.link(ledger.pending, ledger.path / "alias")
                    elif mutation == "mode":
                        ledger.pending.chmod(0o644)
                    else:
                        ledger.pending.write_bytes(b"{}")
                    with self.assertRaises(Rejected):
                        ledger.append_phase(PHASES[0], {})
                for path in (self.parent / "brocade-persistence-ledger").iterdir():
                    if path.name != "lock":
                        path.unlink()

    def test_append_failure_retains_pending_and_disallows_retry(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            with patch.object(ledger_module.os, "write", return_value=1):
                with self.assertRaises(Uncertain):
                    ledger.append_phase(PHASES[0], {})
            self.assertTrue(ledger.pending.exists())
            with self.assertRaises(Uncertain):
                ledger.append_phase(PHASES[0], {})
        with locked_exercise(self.parent, self.runtime) as ledger:
            with self.assertRaises(Uncertain):
                ledger.load(self.binding)

    def test_append_fsync_failure_retains_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            with patch.object(ledger_module.os, "fsync", side_effect=OSError("fault")):
                with self.assertRaises(Uncertain):
                    ledger.append_phase(PHASES[0], {})
            self.assertTrue(ledger.pending.exists())

    def test_interrupted_finish_restores_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            self.complete(ledger)
            raw = ledger.pending.read_bytes()
            original_sync = ledger_module.sync_directory

            def interrupt(path):
                if path == ledger.path:
                    raise KeyboardInterrupt()
                original_sync(path)

            with patch.object(ledger_module, "sync_directory", side_effect=interrupt):
                with self.assertRaises(Uncertain):
                    ledger.finish()
            self.assertEqual(raw, ledger.pending.read_bytes())

    def test_begin_fsync_failure_retains_blocking_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            with patch.object(ledger_module.os, "fsync", side_effect=OSError("fault")):
                with self.assertRaises(Uncertain):
                    ledger.begin(self.binding)
            self.assertTrue(ledger.pending.exists())

    def test_phase_replacement_and_origin_drift_block_updates(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            ledger.append_phase(PHASES[0], {})
            phase = ledger.phase_path(1, PHASES[0])
            raw = phase.read_bytes()
            phase.rename(self.runtime / "old-phase")
            phase.write_bytes(raw)
            phase.chmod(0o600)
            with self.assertRaises(Uncertain):
                ledger.append_phase(PHASES[1], self.observed)
            self.runtime.rename(self.parent / "moved-origin")
            self.runtime.mkdir(mode=0o700)
            with self.assertRaises(Uncertain):
                ledger.finish()

    def test_finish_directory_fsync_failure_restores_exact_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            self.complete(ledger)
            raw = ledger.pending.read_bytes()
            original_sync = ledger_module.sync_directory

            def fault(path):
                if path == ledger.path:
                    raise OSError("fault")
                original_sync(path)

            with patch.object(ledger_module, "sync_directory", side_effect=fault):
                with self.assertRaises(Uncertain):
                    ledger.finish()
            self.assertEqual(raw, ledger.pending.read_bytes())
            with self.assertRaises(Uncertain):
                ledger.finish()

    def test_chain_tamper_duplicate_unknown_and_hardlink(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            ledger.append_phase(PHASES[0], {})
            phase = ledger.phase_path(1, PHASES[0])
        raw = phase.read_bytes()
        mutations = (
            b'{"index":1,"index":1}',
            raw.replace(b'"index":1', b'"index":true'),
            raw.replace(b'"metadata":{}', b'"metadata":{"token":"hidden"}'),
            b" " * (ledger_module.LIMIT + 1),
        )
        for data in mutations:
            phase.write_bytes(data)
            with locked_exercise(self.parent, self.runtime) as ledger:
                with self.assertRaises(Uncertain):
                    ledger.load(self.binding)
        phase.write_bytes(raw)
        os.link(phase, self.runtime / "phase-alias")
        with locked_exercise(self.parent, self.runtime) as ledger:
            with self.assertRaises(Uncertain):
                ledger.load(self.binding)
        (self.runtime / "phase-alias").unlink()
        (self.runtime / "exercise-phase-99-unknown.json").write_text("{}")
        with locked_exercise(self.parent, self.runtime) as ledger:
            with self.assertRaises(Uncertain):
                ledger.load(self.binding)

    def test_baseline_finish_mismatch_keeps_pending(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            for phase in PHASES:
                metadata = {} if phase.endswith("_intent") else self.observed
                if phase == "final_observed":
                    metadata = {**self.observed, "running_sha256": "b" * 64}
                ledger.append_phase(phase, metadata)
            with self.assertRaises(Rejected):
                ledger.finish()
            self.assertTrue(ledger.pending.exists())

    def test_symlink_origin_and_wrong_binding_fail_load(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
        with locked_exercise(self.parent, self.runtime) as ledger:
            with self.assertRaises(Uncertain):
                ledger.load({**self.binding, "preview_sha256": "b" * 64})
        self.runtime.rename(self.parent / "moved")
        self.runtime.symlink_to(self.parent / "moved", target_is_directory=True)
        other = self.parent / "other"
        other.mkdir(mode=0o700)
        with locked_exercise(self.parent, other) as ledger:
            with self.assertRaises(Uncertain):
                ledger.load(self.binding)

    def test_unknown_schema_and_control_character_runtime(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            ledger.begin(self.binding)
            pending = ledger.pending
        for change in ({"schema": 1}, {"runtime": str(self.runtime) + "\n"}):
            data = json.loads(pending.read_bytes())
            data.update(change)
            pending.write_bytes(ledger_module.canonical(data))
            with locked_exercise(self.parent, self.runtime) as ledger:
                with self.assertRaises(Uncertain):
                    ledger.load(self.binding)


if __name__ == "__main__":
    unittest.main()
