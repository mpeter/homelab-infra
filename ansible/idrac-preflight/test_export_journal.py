"""Offline export custody survives interruption without authorizing a replay."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import export_journal as module
from export_journal import BINDING_KEYS, Rejected, Uncertain, locked_journal

ORIGIN = "https://controller.example"
COLLECTION = "/redfish/v1/SyntheticTaskCollection/"
NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)
DEADLINE = "2026-10-09T12:00:30Z"


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name).resolve()
        self.parent.chmod(0o700)
        self.path = self.parent / "idrac-export-journal"
        self.binding = dict.fromkeys(BINDING_KEYS, "a" * 64)

    def begin(self, journal):
        return journal.begin(ORIGIN, COLLECTION, DEADLINE, NOW)

    def write(self, name, raw):
        path = self.path / name
        path.write_bytes(raw)
        path.chmod(0o600)
        return path

    def empty(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.assertEqual(journal.state, "empty")

    def test_intent_durable_before_return_and_resume_blocks_begin(self):
        with locked_journal(self.parent, self.binding) as journal:
            operation = self.begin(journal)
            self.assertEqual(journal.state, "submission_unknown")
            intent = json.loads((self.path / "intent.json").read_bytes())
            self.assertEqual(intent["operation_id"], operation)
            self.assertEqual(len(operation), 64)
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "submission_unknown")
            with self.assertRaises(Rejected):
                resumed.begin(ORIGIN, COLLECTION, "2099-01-01T00:00:00Z", NOW)
            self.assertEqual(resumed.remaining(NOW + timedelta(seconds=20)), 10)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o700)
        for name in ("lock", "intent.json"):
            self.assertEqual(stat.S_IMODE((self.path / name).stat().st_mode), 0o600)

    def test_job_normalization_resume_binding_and_duplicate_rejection(self):
        with locked_journal(self.parent, self.binding) as journal:
            with self.assertRaises(Rejected):
                journal.record_job(COLLECTION + "job1")
            operation = self.begin(journal)
            with self.assertRaises(Rejected):
                journal.record_job("https://foreign.example" + COLLECTION + "job1")
            journal.record_job(ORIGIN + ":443" + COLLECTION + "job1")
            self.assertEqual(journal.state, "job_recorded")
            for reference in (COLLECTION + "job1", COLLECTION + "job2"):
                with self.assertRaises(Rejected):
                    journal.record_job(reference)
        record = json.loads((self.path / "job.json").read_bytes())
        self.assertEqual(record["reference"], COLLECTION + "job1")
        self.assertEqual(record["operation_id"], operation)
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "job_recorded")
        for key in BINDING_KEYS:
            with self.subTest(key=key), self.assertRaises(Rejected):
                with locked_journal(self.parent, {**self.binding, key: "b" * 64}):
                    self.fail("stale binding admitted")

    def test_deadline_expired_intent_and_late_reference_retained(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.begin(journal)
        with locked_journal(self.parent, self.binding) as resumed:
            with self.assertRaisesRegex(Rejected, "expired"):
                resumed.remaining(NOW + timedelta(seconds=31))
            resumed.record_job(COLLECTION + "late")
            with self.assertRaisesRegex(Rejected, "expired"):
                resumed.remaining(NOW + timedelta(seconds=31))
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "job_recorded")
            with self.assertRaises(Rejected):
                self.begin(resumed)

    def test_invalid_begin_does_not_write_intent(self):
        with locked_journal(self.parent, self.binding) as journal:
            for origin, collection, deadline, now in (
                ("http://controller.example", COLLECTION, DEADLINE, NOW),
                (ORIGIN, "/redfish/v1/Tasks/*/", DEADLINE, NOW),
                (ORIGIN, COLLECTION, DEADLINE, NOW.replace(tzinfo=None)),
                (ORIGIN, COLLECTION, DEADLINE, NOW + timedelta(seconds=30)),
            ):
                with (
                    self.subTest(origin=origin, deadline=deadline),
                    self.assertRaises(Rejected),
                ):
                    journal.begin(origin, collection, deadline, now)
            self.assertEqual(journal.state, "empty")

    def test_parent_is_explicit_preexisting_private_canonical_outside_checkout(self):
        alias = self.parent / "alias"
        alias.symlink_to(self.parent, target_is_directory=True)
        for parent in (
            Path("relative"),
            self.parent / "absent",
            alias,
            module._CHECKOUT,
            self.parent / ".." / self.parent.name,
        ):
            with self.subTest(parent=parent), self.assertRaises(Rejected):
                with locked_journal(parent, self.binding):
                    self.fail("unsafe parent admitted")
        self.parent.chmod(0o755)
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("public parent admitted")

    def test_binding_exact_sha256_keys(self):
        for binding in (
            {},
            {**self.binding, "secret": "private"},
            {**self.binding, "image_sha256": "A" * 64},
            {**self.binding, "image_sha256": "a" * 63},
        ):
            with self.subTest(binding=binding), self.assertRaises(Rejected):
                with locked_journal(self.parent, binding):
                    self.fail("invalid binding admitted")

    def test_malformed_partial_duplicate_noncanonical_and_oversize_records(self):
        self.empty()
        for raw in (
            b"",
            b"{",
            b"broken",
            b'{"schema":1,"schema":1}\n',
            b'{ "schema": 1 }\n',
            b"[]\n",
            b"x" * (module.LIMIT + 1),
        ):
            with self.subTest(raw=raw[:30]):
                path = self.write("intent.json", raw)
                with self.assertRaises(Rejected):
                    with locked_journal(self.parent, self.binding):
                        self.fail("invalid record admitted")
                self.assertEqual(path.read_bytes(), raw)
                path.unlink()

    def test_exact_intent_schema_state_identity_and_job_schema(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.begin(journal)
            journal.record_job(COLLECTION + "job1")
        intent = json.loads((self.path / "intent.json").read_bytes())
        job = json.loads((self.path / "job.json").read_bytes())
        for name, original, changes in (
            (
                "intent.json",
                intent,
                (
                    {"schema": True},
                    {"state": "empty"},
                    {"extra": "private"},
                    {"operation_id": "b" * 64},
                ),
            ),
            (
                "job.json",
                job,
                (
                    {"schema": 2},
                    {"state": "complete"},
                    {"operation_id": "b" * 64},
                    {"reference": ORIGIN + COLLECTION + "job1"},
                ),
            ),
        ):
            for change in changes:
                with self.subTest(name=name, change=change):
                    self.write(name, module._canonical({**original, **change}))
                    with self.assertRaises(Rejected):
                        with locked_journal(self.parent, self.binding):
                            self.fail("changed schema admitted")
                    self.write(name, module._canonical(original))

    def test_orphan_job_and_unexpected_files_block(self):
        self.empty()
        for name in ("job.json", "unknown.json"):
            path = self.write(name, b"{}\n")
            with self.subTest(name=name), self.assertRaises(Rejected):
                with locked_journal(self.parent, self.binding):
                    self.fail("orphan admitted")
            path.unlink()

    def test_valid_hash_cannot_hide_invalid_deadline_chronology(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.begin(journal)
        data = json.loads((self.path / "intent.json").read_bytes())
        data["deadline_at"] = data["started_at"]
        initial = {key: value for key, value in data.items() if key != "operation_id"}
        data["operation_id"] = hashlib.sha256(module._canonical(initial)).hexdigest()
        self.write("intent.json", module._canonical(data))
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("invalid chronology admitted")

    def test_earliest_utc_start_reloads_with_original_deadline(self):
        earliest = datetime.min.replace(tzinfo=timezone.utc)
        deadline = "0001-01-01T00:00:01Z"
        with locked_journal(self.parent, self.binding) as journal:
            operation = journal.begin(ORIGIN, COLLECTION, deadline, earliest)
            self.assertEqual(journal.remaining(earliest), 1)
        raw = (self.path / "intent.json").read_bytes()
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "submission_unknown")
            self.assertEqual(resumed.remaining(earliest), 1)
            with self.assertRaises(Rejected):
                resumed.begin(ORIGIN, COLLECTION, DEADLINE, NOW)
        self.assertEqual((self.path / "intent.json").read_bytes(), raw)
        self.assertEqual(json.loads(raw)["operation_id"], operation)
        self.assertEqual(json.loads(raw)["deadline_at"], deadline)

    def test_parent_fsync_failure_resyncs_existing_child_before_begin(self):
        with patch.object(module.os, "fsync", side_effect=OSError("fault")):
            with self.assertRaises(Uncertain):
                with locked_journal(self.parent, self.binding):
                    self.fail("unsynced child admitted")
        self.assertTrue(self.path.is_dir())
        events = []
        real_sync = os.fsync

        def sync(fd):
            events.append(os.fstat(fd).st_ino)
            real_sync(fd)

        with patch.object(module.os, "fsync", side_effect=sync):
            with locked_journal(self.parent, self.binding) as journal:
                self.assertEqual(events[0], self.parent.stat().st_ino)
                self.begin(journal)

    def test_symlink_loop_and_unsafe_child_and_lock_block(self):
        loop = self.parent / "loop"
        loop.symlink_to(loop)
        with self.assertRaises(Rejected):
            with locked_journal(loop, self.binding):
                self.fail("symlink loop admitted")
        self.empty()
        self.path.chmod(0o755)
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("public child admitted")
        self.path.chmod(0o700)
        lock = self.path / "lock"
        lock.chmod(0o644)
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("public lock admitted")
        lock.chmod(0o600)
        alias = self.parent / "lock-alias"
        os.link(lock, alias)
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("hardlinked lock admitted")
        alias.unlink()
        lock.unlink()
        lock.symlink_to(self.parent / "missing-lock")
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("symlink lock admitted")

    def test_active_directory_replacement_blocks_progress(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.path.rename(self.parent / "old-journal")
            self.path.mkdir(mode=0o700)
            with self.assertRaises(Uncertain):
                self.begin(journal)

    def test_held_lock_descriptor_replacement_blocks_progress(self):
        with locked_journal(self.parent, self.binding) as journal:
            replacement = self.parent / "replacement-lock"
            fd = os.open(replacement, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.dup2(fd, journal._lock_fd)
            finally:
                os.close(fd)
            with self.assertRaises(Uncertain):
                self.begin(journal)

    def test_symlink_hardlink_mode_and_nonregular_records_block(self):
        self.empty()
        target = self.parent / "target"
        target.write_bytes(b"{}\n")
        target.chmod(0o600)
        intent = self.path / "intent.json"
        for kind in ("symlink", "hardlink", "mode", "fifo", "directory"):
            if kind == "symlink":
                intent.symlink_to(target)
            elif kind == "hardlink":
                os.link(target, intent)
            elif kind == "mode":
                self.write("intent.json", b"{}\n").chmod(0o644)
            elif kind == "fifo":
                os.mkfifo(intent, 0o600)
            else:
                intent.mkdir(mode=0o700)
            with self.subTest(kind=kind), self.assertRaises(Rejected):
                with locked_journal(self.parent, self.binding):
                    self.fail("unsafe file admitted")
            intent.rmdir() if kind == "directory" else intent.unlink()

    def test_real_process_lock_contention(self):
        code = """from pathlib import Path
import sys
from export_journal import locked_journal, Rejected, BINDING_KEYS
try:
    with locked_journal(Path(sys.argv[1]), dict.fromkeys(BINDING_KEYS, 'a'*64)):
        sys.exit(2)
except Rejected:
    sys.exit(0)
"""
        with locked_journal(self.parent, self.binding):
            result = subprocess.run(
                [sys.executable, "-c", code, str(self.parent)],
                cwd=Path(module.__file__).parent,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_active_lock_and_record_inode_replacement_and_closed_context(self):
        with locked_journal(self.parent, self.binding) as journal:
            self.begin(journal)
            intent = self.path / "intent.json"
            raw = intent.read_bytes()
            intent.rename(self.path / "removed")
            self.write("intent.json", raw)
            (self.path / "removed").unlink()
            with self.assertRaises(Uncertain):
                journal.record_job(COLLECTION + "job1")
        with self.assertRaises(Rejected):
            journal.remaining(NOW)
        with locked_journal(self.parent, self.binding) as journal:
            lock = self.path / "lock"
            lock.rename(self.path / "old-lock")
            self.write("lock", b"")
            (self.path / "old-lock").unlink()
            with self.assertRaises(Uncertain):
                journal.remaining(NOW)

    def test_failed_short_write_retains_partial_and_poisons_context(self):
        real_write = os.write
        with locked_journal(self.parent, self.binding) as journal:
            with patch.object(
                module.os, "write", side_effect=lambda fd, raw: real_write(fd, raw[:7])
            ):
                with self.assertRaises(Uncertain):
                    self.begin(journal)
            self.assertEqual((self.path / "intent.json").stat().st_size, 7)
            with self.assertRaises(Uncertain):
                self.begin(journal)
        with self.assertRaises(Rejected):
            with locked_journal(self.parent, self.binding):
                self.fail("partial intent replayed")

    def test_failed_fsync_retains_intent_and_reopen_never_replays(self):
        with locked_journal(self.parent, self.binding) as journal:
            with patch.object(module.os, "fsync", side_effect=OSError("private fault")):
                with self.assertRaises(Uncertain) as caught:
                    self.begin(journal)
            self.assertEqual(str(caught.exception), "journal durability uncertain")
            self.assertTrue((self.path / "intent.json").exists())
            with self.assertRaises(Uncertain):
                journal.record_job(COLLECTION + "job1")
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "submission_unknown")
            with self.assertRaises(Rejected):
                self.begin(resumed)

    def test_job_directory_fsync_failure_poisons_context_and_retains_reference(self):
        real_sync = os.fsync

        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("fault")
            real_sync(fd)

        with locked_journal(self.parent, self.binding) as journal:
            self.begin(journal)
            with patch.object(module.os, "fsync", side_effect=fail_directory):
                with self.assertRaises(Uncertain):
                    journal.record_job(COLLECTION + "job1")
            with self.assertRaises(Uncertain):
                journal.remaining(NOW)
        with locked_journal(self.parent, self.binding) as resumed:
            self.assertEqual(resumed.state, "job_recorded")
            with self.assertRaises(Rejected):
                resumed.record_job(COLLECTION + "job1")

    def test_fsync_order_file_before_directory_for_each_record(self):
        real_sync = os.fsync
        events = []

        def sync(fd):
            info = os.fstat(fd)
            events.append((stat.S_ISDIR(info.st_mode), info.st_ino))
            real_sync(fd)

        with locked_journal(self.parent, self.binding) as journal:
            with patch.object(module.os, "fsync", side_effect=sync):
                self.begin(journal)
                journal.record_job(COLLECTION + "job1")
        self.assertEqual([event[0] for event in events], [False, True, False, True])
        self.assertEqual(events[0][1], (self.path / "intent.json").stat().st_ino)
        self.assertEqual(events[2][1], (self.path / "job.json").stat().st_ino)
