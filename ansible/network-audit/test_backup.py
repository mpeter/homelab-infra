"""Network-disabled tests with real GPG and complete synthetic ICX captures."""

import argparse
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("backup", HERE / "backup.py")
if spec is None or spec.loader is None:
    raise RuntimeError("backup module unavailable")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)
VERSION = (
    "SW: Version 08.0.30uT7f3\n"
    "UNIT 1: SL 1: ICX6610-48P POE 48-port Management Module\n"
    " The system : started=cold start\t \n"
)
CONFIG = "ver 08.0.30uT7f3\n!\nhostname synthetic\nusername root password synthetic-hash\nend\n"
KEY = b"synthetic-network-backup-test-key\n"
TIME = "2026-10-09T12:00:00-04:00"


def raw_capture(running: str = CONFIG, startup: str = CONFIG) -> bytes:
    return (
        json.dumps(
            [
                {"command": command, "stdout": response}
                for command, response in zip(
                    backup.capture.COMMANDS, (VERSION, running, startup), strict=True
                )
            ]
        ).encode()
        + b"\n"
    )


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="backup-test-")
        self.parent = Path(self.directory.name)
        self.parent.chmod(0o700)
        self.capture = self.parent / "audit-capture.json"
        backup.write_private(self.capture, raw_capture())

    def tearDown(self):
        self.directory.cleanup()

    def args(self, mode: str = "pack", **extra):
        return argparse.Namespace(
            mode=mode,
            capture=self.capture,
            envelope=None,
            observed_at=TIME,
            snapshot_kind="operational",
            private_runtime=self.parent,
            **extra,
        )

    def verify(self, envelope: Path, key: bytes = KEY):
        args = self.args("verify")
        args.envelope = envelope
        return backup.execute(args, key)

    def assert_no_plaintext(self):
        for path in self.parent.glob("brocade-backup-*"):
            self.assertFalse((path / "plaintext").exists())
            self.assertFalse((path / "gnupg").exists())
            for child in path.iterdir():
                self.assertEqual(child.stat().st_mode & 0o777, 0o600)
                self.assertNotIn(b"synthetic-hash", child.read_bytes())

    def pack(self):
        return backup.execute(self.args(), KEY)

    def encrypted_archive(self, raw: bytes) -> Path:
        runtime = Path(tempfile.mkdtemp(prefix="fixture-", dir=self.parent))
        home = runtime / "gnupg"
        home.mkdir(mode=0o700)
        source = runtime / "payload.tar"
        backup.write_private(source, raw)
        envelope = runtime / "envelope.gpg"
        try:
            backup.gpg(home, runtime, KEY, source, envelope, decrypt=False)
        finally:
            backup.kill_agent(home, runtime)
            shutil.rmtree(home)
            source.unlink()
        return envelope

    def valid_files(self):
        files = backup.contents(raw_capture())
        return {
            "manifest.json": backup.json_bytes(
                backup.manifest(files, TIME, "operational")
            ),
            **files,
        }

    def test_pack_then_independent_verify_without_original_capture(self):
        runtime = self.pack()
        envelope = runtime / "envelope.gpg"
        raw = envelope.read_bytes()
        self.capture.unlink()
        independent = self.verify(envelope)
        receipt = json.loads((independent / "receipt.json").read_bytes())
        self.assertEqual(receipt["mode"], "verify")
        self.assertEqual(
            receipt["ciphertext_sha256"], backup.hashlib.sha256(raw).hexdigest()
        )
        self.assertEqual(receipt["ciphertext_size"], len(raw))
        self.assertEqual(receipt["manifest"]["snapshot_kind"], "operational")
        self.assertIs(receipt["manifest"]["running_startup_equal"], True)
        self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
        self.assert_no_plaintext()

    def test_unsaved_temporary_account_operational_rejected_exercise_permitted(self):
        temporary = CONFIG.replace(
            "end\n",
            "username homelab_audit privilege 5 password synthetic-temporary\nend\n",
        )
        self.capture.write_bytes(raw_capture(temporary))
        with patch.object(backup, "gpg") as process, self.assertRaises(backup.Rejected):
            self.pack()
        process.assert_not_called()
        args = self.args()
        args.snapshot_kind = "exercise"
        runtime = backup.execute(args, KEY)
        independent = self.verify(runtime / "envelope.gpg")
        receipt = json.loads((independent / "receipt.json").read_bytes())
        self.assertEqual(receipt["manifest"]["snapshot_kind"], "exercise")
        self.assertIs(receipt["manifest"]["running_startup_equal"], False)
        self.assert_no_plaintext()

    def test_wrong_key_and_truncated_ciphertext_leave_no_plaintext(self):
        runtime = self.pack()
        envelope = runtime / "envelope.gpg"
        original = envelope.read_bytes()
        with self.assertRaises(backup.Rejected):
            self.verify(envelope, b"wrong-test-key\n")
        self.assert_no_plaintext()
        damaged = self.parent / "truncated.gpg"
        backup.write_private(damaged, original[:-20])
        with self.assertRaises(backup.Rejected):
            self.verify(damaged)
        self.assert_no_plaintext()
        self.assertEqual(envelope.read_bytes(), original)
        self.assertTrue(self.capture.exists())

    def test_wrong_manifest_and_rehashed_wrong_content_rejected_after_decryption(self):
        for wrong_content in (False, True):
            with self.subTest(wrong_content=wrong_content):
                files = self.valid_files()
                metadata = json.loads(files["manifest.json"])
                if wrong_content:
                    files["brocade-running.cfg"] = CONFIG.replace(
                        "synthetic", "substituted"
                    ).encode()
                    metadata["members"]["brocade-running.cfg"] = {
                        "sha256": backup.hashlib.sha256(
                            files["brocade-running.cfg"]
                        ).hexdigest(),
                        "size": len(files["brocade-running.cfg"]),
                    }
                else:
                    metadata["source_capture_sha256"] = "0" * 64
                files["manifest.json"] = backup.json_bytes(metadata)
                envelope = self.encrypted_archive(backup.archive(files))
                with self.assertRaises(backup.Rejected):
                    self.verify(envelope)
                self.assert_no_plaintext()

    def test_archive_extra_duplicate_link_traversal_and_trailing_data_rejected(self):
        files = self.valid_files()
        for bad in ("extra", "duplicate", "link", "traversal", "trailing"):
            with self.subTest(bad=bad):
                buffer = io.BytesIO()
                with tarfile.open(
                    fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT
                ) as tar:
                    for name, data in files.items():
                        info = tarfile.TarInfo(name)
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
                    if bad != "trailing":
                        name = {
                            "extra": "extra",
                            "duplicate": "manifest.json",
                            "link": "extra",
                            "traversal": "../escape",
                        }[bad]
                        info = tarfile.TarInfo(name)
                        if bad == "link":
                            info.type = tarfile.SYMTYPE
                            info.linkname = "../escape"
                            tar.addfile(info)
                        else:
                            info.size = 1
                            tar.addfile(info, io.BytesIO(b"x"))
                raw = buffer.getvalue()
                if bad == "trailing":
                    raw += b"x" * 512
                envelope = self.encrypted_archive(raw)
                with self.assertRaises(backup.Rejected):
                    self.verify(envelope)
                self.assertFalse((self.parent / "escape").exists())
                self.assert_no_plaintext()

    def test_actual_cli_bad_credentials_fail_before_gpg(self):
        invalid = (
            b"",
            b"{",
            b"[]",
            b"{}",
            b'{"network_backup_passphrase":"x","network_backup_passphrase":"y"}',
            b'{"network_backup_passphrase":""}',
            b'{"network_backup_passphrase":"x\\n"}',
            b'{"network_backup_passphrase":"x\\u007f"}',
            b'{"network_backup_passphrase":4}',
            json.dumps({"network_backup_passphrase": "x" * 257}).encode(),
            b" " * 8193,
        )
        for raw in invalid:
            with self.subTest(input_length=len(raw)):
                result = subprocess.run(
                    [
                        sys.executable,
                        str(HERE / "backup.py"),
                        "pack",
                        "--capture",
                        str(self.capture),
                        "--observed-at",
                        TIME,
                        "--private-runtime",
                        str(self.parent),
                    ],
                    input=raw,
                    capture_output=True,
                    check=False,
                    env={"PATH": "/nonexistent"},
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(
                    result.stderr, b"Private configuration artifact rejected.\n"
                )
                self.assertEqual(list(self.parent.glob("brocade-backup-*")), [])

    def test_actual_cli_success_and_private_errors(self):
        result = subprocess.run(
            [
                sys.executable,
                str(HERE / "backup.py"),
                "pack",
                "--capture",
                str(self.capture),
                "--observed-at",
                TIME,
                "--private-runtime",
                str(self.parent),
            ],
            input=json.dumps(
                {"network_backup_passphrase": KEY.decode().strip()}
            ).encode(),
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(KEY.strip(), result.stdout + result.stderr)
        envelope = next(self.parent.glob("brocade-backup-*/envelope.gpg"))
        result = subprocess.run(
            [
                sys.executable,
                str(HERE / "backup.py"),
                "verify",
                "--envelope",
                str(envelope),
                "--private-runtime",
                str(self.parent),
            ],
            input=b'{"network_backup_passphrase":"wrong-private-key"}',
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, b"Private configuration artifact rejected.\n")
        self.assertEqual(result.stdout, b"")
        self.assert_no_plaintext()

    def test_paths_timestamp_bad_capture_and_size_fail_before_gpg(self):
        cases = (
            "mode",
            "symlink",
            "runtime-mode",
            "relative",
            "time",
            "capture",
            "size",
        )
        for case in cases:
            with self.subTest(case=case), patch.object(backup, "gpg") as process:
                args = self.args()
                self.capture.chmod(0o600)
                self.parent.chmod(0o700)
                self.capture.write_bytes(raw_capture())
                if case == "mode":
                    self.capture.chmod(0o644)
                elif case == "symlink":
                    link = self.parent / "capture-link"
                    link.symlink_to(self.capture)
                    args.capture = link
                elif case == "runtime-mode":
                    self.parent.chmod(0o755)
                elif case == "relative":
                    args.capture = Path("audit-capture.json")
                elif case == "time":
                    args.observed_at = "2026-10-09T12:00:00"
                elif case == "capture":
                    self.capture.write_bytes(raw_capture(CONFIG.replace("end\n", "")))
                elif case == "size":
                    self.capture.write_bytes(b"x" * (backup.LIMIT + 1))
                with self.assertRaises(
                    (backup.Rejected, backup.launcher.PrerequisiteError, ValueError)
                ):
                    backup.execute(args, KEY)
                process.assert_not_called()
                self.assertEqual(list(self.parent.glob("brocade-backup-*")), [])

    def test_partial_plaintext_removed_on_process_exception(self):
        def failed(home, runtime, secret, source, output, *, decrypt):
            backup.write_private(output, b"partial private synthetic-hash")
            raise subprocess.TimeoutExpired("gpg", 60)

        envelope = self.parent / "synthetic.gpg"
        backup.write_private(envelope, b"ciphertext")
        with (
            patch.object(backup, "gpg", side_effect=failed),
            self.assertRaises(subprocess.TimeoutExpired),
        ):
            self.verify(envelope)
        self.assert_no_plaintext()

    def test_cleanup_failure_cannot_leave_success_receipt(self):
        actual_kill = backup.kill_agent

        def failed_cleanup(home, runtime):
            actual_kill(home, runtime)
            raise backup.Rejected("synthetic cleanup failure")

        with (
            patch.object(backup, "kill_agent", side_effect=failed_cleanup),
            self.assertRaises(backup.Rejected),
        ):
            self.pack()
        self.assertEqual(list(self.parent.glob("brocade-backup-*/receipt.json")), [])
        self.assert_no_plaintext()

    def test_manifest_types_duplicate_fields_and_missing_members_rejected(self):
        for case in (
            "schema-bool",
            "schema-float",
            "equality-int",
            "duplicate",
            "missing",
        ):
            with self.subTest(case=case):
                files = self.valid_files()
                metadata = json.loads(files["manifest.json"])
                if case == "schema-bool":
                    metadata["schema"] = True
                elif case == "schema-float":
                    metadata["schema"] = 1.0
                elif case == "equality-int":
                    metadata["running_startup_equal"] = 1
                files["manifest.json"] = backup.json_bytes(metadata)
                if case == "duplicate":
                    files["manifest.json"] = files["manifest.json"].replace(
                        b'"schema": 1,', b'"schema": 1, "schema": 1,'
                    )
                if case == "missing":
                    buffer = io.BytesIO()
                    with tarfile.open(fileobj=buffer, mode="w") as tar:
                        for name, data in files.items():
                            if name == "brocade-startup.cfg":
                                continue
                            info = tarfile.TarInfo(name)
                            info.size = len(data)
                            tar.addfile(info, io.BytesIO(data))
                    raw = buffer.getvalue()
                else:
                    raw = backup.archive(files)
                with self.assertRaises(backup.Rejected):
                    backup.inspect_archive(raw)

    def test_decrypted_archive_and_declared_member_size_bounds(self):
        with self.assertRaises(backup.Rejected):
            backup.inspect_archive(b"x" * (backup.LIMIT + 1))
        info = tarfile.TarInfo("manifest.json")
        info.size = backup.LIMIT + 1
        raw = info.tobuf(format=tarfile.USTAR_FORMAT) + b"\0" * 1024
        with self.assertRaises(backup.Rejected):
            backup.inspect_archive(raw)

    def test_passphrase_is_only_subprocess_stdin_and_agent_scope_is_private(self):
        actual_run = backup.subprocess.run
        with patch.object(backup.subprocess, "run", wraps=actual_run) as run:
            runtime = self.pack()
        for invocation in run.call_args_list:
            command = invocation.args[0]
            self.assertNotIn(KEY.decode().strip(), str(command))
            self.assertNotIn(KEY.decode().strip(), str(invocation.kwargs["env"]))
            self.assertEqual(
                invocation.kwargs["env"]["GNUPGHOME"], str(runtime / "gnupg")
            )
            if command[0].endswith("/gpg"):
                self.assertEqual(invocation.kwargs["input"], KEY)
                self.assertIn("--no-options", command)
                self.assertIn("--no-symkey-cache", command)
            else:
                self.assertEqual(command[-2:], ["--kill", "gpg-agent"])

    def test_canonicalization_preserves_raw_pager_capture(self):
        pager = backup.capture.PAGER + "\x08 \x08" * len(backup.capture.PAGER)
        running = CONFIG.replace("hostname", pager + "hostname")
        raw = raw_capture(running)
        files = backup.contents(raw)
        self.assertEqual(files["audit-capture.json"], raw)
        self.assertEqual(files["brocade-running.cfg"], CONFIG.encode())
        self.assertEqual(
            backup.inspect_archive(
                backup.archive(
                    {
                        "manifest.json": backup.json_bytes(
                            backup.manifest(files, TIME, "operational")
                        ),
                        **files,
                    }
                )
            )["schema"],
            1,
        )


if __name__ == "__main__":
    unittest.main()
