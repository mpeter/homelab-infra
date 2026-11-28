"""Offline protocol and custody checks; no SSH or host resources acquired."""

import base64
import contextlib
import hashlib
import io
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
import subprocess
import sys
import types
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = spec_from_file_location(
    "lan_invocation", Path(__file__).with_name("invoke-lan-transfer-host.py")
)
assert SPEC is not None and SPEC.loader is not None
h = module_from_spec(SPEC)
SPEC.loader.exec_module(h)


PHASE = "qualification"


def record():
    observation = {
        "namespace": "net:[123]",
        "addresses": [],
        "phase_profile": h.fixed_profile(PHASE),
    }
    summary = {
        "source_sha256": h.HELPER_SHA256,
        "mode": "check",
        "phase_profile": h.fixed_profile(PHASE),
        "read_only_preflight_passed": True,
        "serving_admitted": False,
        "controller_integrated": False,
        "actual_LAN_acceptance": False,
        "task_7_2_complete": False,
        "host_observation": observation,
        "host_observation_sha256": h.digest(h.canonical(observation)),
    }
    return {
        "schema": 1,
        "mode": "check",
        "returncode": 0,
        "source_sha256": h.HELPER_SHA256,
        "stage_removed": True,
        "stdout": base64.b64encode(json.dumps(summary).encode()).decode(),
        "stderr": "",
    }


class Protocol(unittest.TestCase):
    def test_profile_import_executes_only_retained_verified_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "module.py"
            source = b"VALUE = 'verified'\n"
            path.write_bytes(b"raise RuntimeError('poisoned path')\n")
            with patch.object(Path, "read_bytes", return_value=source) as read:
                module = h.source_module("fixed_fixture", path, h.digest(source))
            read.assert_called_once()
            self.assertEqual(module.VALUE, "verified")
            with (
                patch.object(h, "source_module") as load,
                self.assertRaises(h.Rejected),
            ):
                h.fixed_profile("unknown")
            load.assert_not_called()
            with (
                patch.object(
                    Path, "read_bytes", return_value=b"raise AssertionError('executed')"
                ),
                self.assertRaises(h.Rejected),
            ):
                h.source_module("fixed_fixture", path, h.digest(source))

    def test_helper_path_drift_during_retained_import_rejected(self):
        source = h.HELPER.read_bytes()
        with (
            patch.object(Path, "read_bytes", side_effect=[source, b"drift"]),
            self.assertRaises(h.Rejected),
        ):
            h.fixed_profile(PHASE)

    def test_valid_private_observation(self):
        self.assertFalse(h.validate(record(), PHASE)["actual_LAN_acceptance"])

    def test_failed_transport_or_cleanup_is_not_acceptance(self):
        for key, value in (
            ("returncode", 2),
            ("stage_removed", False),
            ("source_sha256", "wrong"),
            ("mode", "serve"),
            ("failure", "TimeoutExpired"),
            ("cleanup_failure", "changed"),
            ("stderr", base64.b64encode(b"warning").decode()),
        ):
            with self.subTest(key=key):
                candidate = record()
                candidate[key] = value
                with self.assertRaises(h.Rejected):
                    h.validate(candidate, PHASE)

    def test_raw_tamper_or_claim_promotion_rejected(self):
        for key, value in (
            ("host_observation", {"addresses": ["changed"]}),
            ("phase_profile", h.fixed_profile("historical")),
            ("source_sha256", "other"),
            ("serving_admitted", True),
            ("controller_integrated", True),
            ("actual_LAN_acceptance", True),
            ("task_7_2_complete", True),
        ):
            with self.subTest(key=key):
                candidate = record()
                summary = json.loads(base64.b64decode(candidate["stdout"]))
                summary[key] = value
                candidate["stdout"] = base64.b64encode(
                    json.dumps(summary).encode()
                ).decode()
                with self.assertRaises(h.Rejected):
                    h.validate(candidate, PHASE)

    def test_missing_private_observation_rejected(self):
        candidate = record()
        summary = json.loads(base64.b64decode(candidate["stdout"]))
        del summary["host_observation"]
        candidate["stdout"] = base64.b64encode(json.dumps(summary).encode()).decode()
        with self.assertRaises(h.Rejected):
            h.validate(candidate, PHASE)

    def test_unfrozen_source_rejected_before_transport(self):
        with (
            patch.object(h, "HELPER_SHA256", "not-frozen"),
            patch.object(h, "transport_module") as transport,
        ):
            with self.assertRaises(h.Rejected):
                h.invoke(PHASE)
            transport.assert_not_called()

    def test_private_directory_rejects_symlink_and_broad_mode(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            self.assertEqual(
                h.private_directory(path), (path.stat().st_dev, path.stat().st_ino)
            )
            link = path / "link"
            link.symlink_to(path, target_is_directory=True)
            with self.assertRaises(h.Rejected):
                h.private_directory(link)
            os.chmod(path, 0o755)
            with self.assertRaises(h.Rejected):
                h.private_directory(path)

    def test_no_serve_mode_or_arbitrary_target(self):
        for args in (
            ["--serve"],
            ["--check"],
            ["--check", "--phase", "unknown"],
            ["--check", "--host", "other"],
            ["--chec"],
        ):
            with self.subTest(args=args), patch.object(h, "invoke") as invoke:
                with self.assertRaises(SystemExit):
                    h.main(args)
                invoke.assert_not_called()

    def test_remote_code_compiles(self):
        compile("EXPECTED = 'test'\n" + h.REMOTE, "fixed-remote", "exec")


class RemoteExecution(unittest.TestCase):
    def execute_remote(
        self,
        *,
        input_mismatch=False,
        substitution=None,
        after_exec=False,
        timeout=False,
    ):
        source = b"fixed synthetic helper source\n"
        expected = hashlib.sha256(source).hexdigest()
        request = {
            "source": base64.b64encode(
                source if not input_mismatch else b"wrong"
            ).decode()
        }
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.ExitStack() as stack,
        ):
            parent = Path(temporary)
            original_mkdtemp = tempfile.mkdtemp
            original_lstat = Path.lstat
            original_fstat = os.fstat
            original_fsync = os.fsync
            created = []
            executed = []

            def root_stat(info):
                values = list(info)
                values[4] = values[5] = 0
                return os.stat_result(values)

            def create(**kwargs):
                self.assertEqual(kwargs, {"prefix": "pikvm-lan-check-", "dir": "/tmp"})
                path = Path(original_mkdtemp(prefix="owned-stage-", dir=parent))
                created.append(path)
                return str(path)

            def replace_helper():
                helper = created[0] / "lan-transfer-host.py"
                if substitution == "symlink":
                    helper.unlink()
                    sentinel = parent / "outside"
                    sentinel.write_bytes(source)
                    helper.symlink_to(sentinel)
                elif substitution == "inode":
                    helper.rename(parent / "original")
                    helper.write_bytes(source)
                    helper.chmod(0o600)
                elif substitution == "hash":
                    helper.write_bytes(b"different bytes")
                else:
                    raise AssertionError("unexpected substitution")

            def sync(fd):
                original_fsync(fd)
                if substitution and not after_exec:
                    replace_helper()

            def run(argv, **kwargs):
                executed.append(argv)
                self.assertEqual(argv[2:], ["--check", "--phase", PHASE])
                self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
                self.assertEqual(kwargs["timeout"], 90)
                self.assertTrue(kwargs["capture_output"])
                if substitution and after_exec:
                    replace_helper()
                if timeout:
                    raise subprocess.TimeoutExpired(
                        argv, 90, output=b"partial stdout", stderr=b"partial stderr"
                    )
                return subprocess.CompletedProcess(
                    argv, 0, stdout=b"private observation", stderr=b""
                )

            stack.enter_context(patch.object(h.os, "geteuid", return_value=0))
            stack.enter_context(
                patch.object(
                    h.os, "fstat", side_effect=lambda fd: root_stat(original_fstat(fd))
                )
            )
            # Use a descriptor method to keep bound Path calls meaningful.
            stack.enter_context(
                patch.object(
                    h.Path, "lstat", lambda path: root_stat(original_lstat(path))
                )
            )
            stack.enter_context(patch.object(h.os, "fsync", side_effect=sync))
            stack.enter_context(patch.object(h.tempfile, "mkdtemp", side_effect=create))
            stack.enter_context(patch.object(subprocess, "run", side_effect=run))
            stack.enter_context(
                patch.object(
                    sys,
                    "stdin",
                    types.SimpleNamespace(
                        buffer=io.BytesIO(json.dumps(request).encode())
                    ),
                )
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exec(
                    compile(
                        "EXPECTED = "
                        + repr(expected)
                        + "\nPHASE = "
                        + repr(PHASE)
                        + "\n"
                        + h.REMOTE,
                        "fixed-remote",
                        "exec",
                    ),
                    {},
                )
            record = json.loads(output.getvalue())
            remaining = bool(created and created[0].exists())
            if created:
                self.assertEqual(record["stage"], str(created[0]))
                self.assertEqual(len(record["stage_identity"]), 2)
                if remaining:
                    self.assertEqual(
                        record["stage_identity"],
                        [created[0].stat().st_dev, created[0].stat().st_ino],
                    )
            replacement = (
                (created[0] / "lan-transfer-host.py").is_symlink()
                if remaining
                else False
            )
            return record, executed, remaining, replacement

    def test_actual_remote_body_normal_private_stage_cleanup(self):
        record, executed, remains, _ = self.execute_remote()
        self.assertEqual(len(executed), 1)
        self.assertEqual(record["returncode"], 0)
        self.assertTrue(record["stage_removed"])
        self.assertFalse(remains)
        self.assertEqual(base64.b64decode(record["stdout"]), b"private observation")

    def test_source_mismatch_precedes_stage_or_execution(self):
        record, executed, remains, _ = self.execute_remote(input_mismatch=True)
        self.assertEqual(record["failure"], "RuntimeError")
        self.assertFalse(executed)
        self.assertFalse(remains)
        self.assertFalse(record["stage_removed"])

    def test_substituted_helper_before_execution_is_neither_run_nor_unlinked(self):
        for kind in ("symlink", "inode", "hash"):
            with self.subTest(kind=kind):
                record, executed, remains, symlink = self.execute_remote(
                    substitution=kind
                )
                self.assertEqual(record["failure"], "RuntimeError")
                self.assertEqual(record["cleanup_failure"], "RuntimeError")
                self.assertFalse(executed)
                self.assertTrue(remains)
                self.assertEqual(symlink, kind == "symlink")

    def test_substituted_helper_after_execution_refuses_cleanup(self):
        for kind in ("symlink", "inode", "hash"):
            with self.subTest(kind=kind):
                record, executed, remains, _ = self.execute_remote(
                    substitution=kind, after_exec=True
                )
                self.assertEqual(len(executed), 1)
                self.assertEqual(record["cleanup_failure"], "RuntimeError")
                self.assertFalse(record["stage_removed"])
                self.assertTrue(remains)

    def test_timeout_retains_partial_stdout_stderr_and_cleans_exact_stage(self):
        for substitution in (None, "hash"):
            with self.subTest(substitution=substitution):
                record, executed, remains, _ = self.execute_remote(
                    timeout=True, substitution=substitution, after_exec=True
                )
                self.assertEqual(len(executed), 1)
                self.assertEqual(record["failure"], "TimeoutExpired")
                self.assertEqual(base64.b64decode(record["stdout"]), b"partial stdout")
                self.assertEqual(base64.b64decode(record["stderr"]), b"partial stderr")
                self.assertEqual(record["stage_removed"], substitution is None)
                self.assertEqual(remains, substitution is not None)
                if substitution:
                    self.assertEqual(record["cleanup_failure"], "RuntimeError")


if __name__ == "__main__":
    unittest.main()
