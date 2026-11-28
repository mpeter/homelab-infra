#!/usr/bin/env python3
"""Offline controller and real private-file custody regressions; no SSH calls."""

import base64
import contextlib
import copy
from datetime import datetime, timedelta, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

PATH = Path(__file__).with_name("invoke-pikvm-screen-capture.py")
SPEC = spec_from_file_location("invoke_capture", PATH)
assert SPEC is not None and SPEC.loader is not None
controller = module_from_spec(SPEC)
SPEC.loader.exec_module(controller)


class RemoteFixture:
    def __init__(self, mode="check", fault=None):
        self.mode = mode
        self.fault = fault
        self.paths = []
        self.calls = []
        self.remote = types.ModuleType("offline_remote")
        exec(controller.REMOTE_SOURCE, self.remote.__dict__)
        self.remote.UID = os.getuid()
        self.temp = tempfile.TemporaryDirectory()
        self.remote.PENDING = Path(self.temp.name) / "pending.json"
        self.original_mkdir = tempfile.mkdtemp

    def mkdir(self, *args, **kwargs):
        path = self.original_mkdir(*args, **kwargs)
        self.paths.append(Path(path))
        return path

    def source_record(self, path, value):
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def run(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        mode = argv[-1][2:]
        helper = Path(argv[1])
        if self.fault == "pending-timeout" and mode == "capture":
            runtime = Path(self.mkdir(prefix="pikvm-screen-capture-", dir="/tmp"))
            runtime.chmod(0o700)
            self.source_record(
                runtime / "runner.json",
                {
                    "pid": 99999999,
                    "starttime": 77,
                    "source_sha256": controller.HELPER_SHA256,
                },
            )
            self.source_record(self.remote.PENDING, {"private_runtime": str(runtime)})
            raise subprocess.TimeoutExpired(
                argv, 35, output=b"partial-helper", stderr=b"partial-error"
            )
        if self.fault == "timeout" and mode == "capture":
            raise subprocess.TimeoutExpired(
                argv, 35, output=b"partial-helper", stderr=b"partial-error"
            )
        runtime = Path(
            self.mkdir(
                prefix="pikvm-screen-"
                + ("check" if mode == "check" else "capture")
                + "-",
                dir="/tmp",
            )
        )
        runtime.chmod(0o700)
        if mode == "check":
            evidence = {
                "source_sha256": controller.HELPER_SHA256,
                "fixed_owner_checked": True,
                "capture_admitted": False,
                "state": {"owner": [5441045]},
            }
            summary = {
                "private_runtime": str(runtime),
                "fixed_owner_checked": True,
                "capture_admitted": False,
                "restore_verified": False,
            }
            if self.fault != "empty":
                self.source_record(runtime / "evidence.json", evidence)
            if self.fault == "extra":
                (helper.parent / "extra.txt").write_text("owned test extra")
            if self.fault == "source-drift":
                helper.write_bytes(helper.read_bytes() + b"\n")
            return subprocess.CompletedProcess(
                argv, 0, json.dumps(summary).encode(), b""
            )
        payload = b"private fixture terminal bytes\x00\xff"
        now = datetime.now(timezone.utc)
        evidence = {
            "source_sha256": controller.HELPER_SHA256,
            "mode": mode,
            "probe_attempted": mode
            in ("probe-prompt", "show-version", "configurations"),
            "probe_input_hex": "03"
            if mode in ("probe-prompt", "show-version", "configurations")
            else None,
            "probe_dispatch_returned_at": now.isoformat()
            if mode in ("probe-prompt", "show-version", "configurations")
            else None,
            "cancellation_verified": mode in ("show-version", "configurations"),
            "prompt_freshness_verified": mode in ("show-version", "configurations"),
            "owner_source_sha256": controller.SERIAL_SHA256,
            "expected_installed_binary_sha256": "37ddde69ebad045aa1b71bb902c9a33ad1de6a26ae8a65e1b146d9d808af15c9",
            "capture_succeeded": True,
            "cleanup_complete": True,
            "before": {"owner": [5441045]},
            "after": {"owner": [5441045]},
            "started_at": now.isoformat(),
            "completed_at": now.isoformat(),
            "log_base64": base64.b64encode(payload).decode(),
            "log_bytes": len(payload),
            "log_sha256": hashlib.sha256(payload).hexdigest(),
        }
        if mode == "configurations":
            prefix = b"^C\r\n\rheadwater#"
            lines = [
                "ver 08.0.30uT7f3",
                "hostname headwater",
                "interface ve 1",
                " ip address 192.168.0.251 255.255.255.0",
                "end",
            ]
            payload = prefix
            records = []
            for operation, command in (
                ("running", "show running-config"),
                ("startup", "show configuration"),
            ):
                raw = (
                    command.encode()
                    + b"\r\n"
                    + "\r\n".join(lines).encode()
                    + b"\r\nheadwater#"
                )
                digest = hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
                records.append(
                    {
                        "operation": operation,
                        "command": command,
                        "offset": len(payload),
                        "bytes": len(raw),
                        "raw_sha256": hashlib.sha256(raw).hexdigest(),
                        "canonical_lines": lines,
                        "canonical_sha256": digest,
                        "pager_space_attempts": 0,
                        "expected_current_sha256": "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b",
                        "matches_current_baseline": False,
                    }
                )
                payload += raw
            evidence.update(
                {
                    "log_base64": base64.b64encode(payload).decode(),
                    "log_bytes": len(payload),
                    "log_sha256": hashlib.sha256(payload).hexdigest(),
                    "configurations_complete": True,
                    "configuration_responses": records,
                    "continuous_logging_required": True,
                    "configuration_write_admitted": False,
                    "external_concurrent_input_absent_verified": False,
                    "empty_privileged_prompt_observed": True,
                    "qualified_cancel_bytes": len(prefix),
                    "qualified_cancel_sha256": hashlib.sha256(prefix).hexdigest(),
                    "canonicalization_authority": "source-bound frozen helper configuration_progress",
                    "controller_independent_canonicalization_verified": False,
                    "serial_input_attempts": [
                        {
                            "operation": op,
                            "input_hex": value,
                            "attempted_at": now.isoformat(),
                            "dispatch_returned_at": now.isoformat(),
                        }
                        for op, value in (
                            ("probe", "03"),
                            ("running", b"show running-config\r".hex()),
                            ("startup", b"show configuration\r".hex()),
                        )
                    ],
                    "queries": [
                        {"operation": op}
                        for op in (
                            "template",
                            "on",
                            "probe",
                            "running",
                            "startup",
                            "off",
                        )
                    ],
                    "append_prefix_observations": [
                        {
                            "bytes": len(payload),
                            "sha256": hashlib.sha256(payload).hexdigest(),
                            "logging_verified_on": True,
                        }
                    ],
                }
            )
        if mode == "show-version":
            offset = 4
            evidence.update(
                {
                    "serial_input_attempts": [
                        {
                            "operation": op,
                            "input_hex": value,
                            "attempted_at": now.isoformat(),
                            "dispatch_returned_at": now.isoformat(),
                        }
                        for op, value in (
                            ("probe", "03"),
                            ("version", "73686f772076657273696f6e0d"),
                        )
                    ],
                    "empty_privileged_prompt_observed": True,
                    "continuous_logging_required": True,
                    "queries": [
                        {"operation": op}
                        for op in ("template", "on", "probe", "version", "off")
                    ],
                    "append_prefix_observations": [
                        {
                            "bytes": len(payload),
                            "sha256": hashlib.sha256(payload).hexdigest(),
                            "logging_verified_on": True,
                        }
                    ],
                    "show_version_complete": True,
                    "version_response_complete": True,
                    "external_concurrent_input_absent_verified": False,
                    "configuration_write_admitted": False,
                    "version_response_offset": offset,
                    "qualified_cancel_bytes": offset,
                    "qualified_cancel_sha256": hashlib.sha256(
                        payload[:offset]
                    ).hexdigest(),
                    "version_response_bytes": len(payload) - offset,
                    "version_response_sha256": hashlib.sha256(
                        payload[offset:]
                    ).hexdigest(),
                }
            )
        summary = {
            "private_runtime": str(runtime),
            "runner_pid": 99999999,
            "runner_terminal": True,
            "runner_exit_status": 0,
            "pending_retained": False,
            "operation_complete": True,
            "cleanup_complete": True,
        }
        runner = {
            "pid": 99999999,
            "starttime": 77,
            "source_sha256": controller.HELPER_SHA256,
        }
        if self.fault == "stale":
            evidence["started_at"] = (now - timedelta(days=1)).isoformat()
        if self.fault == "source":
            evidence["source_sha256"] = "wrong"
        if self.fault == "runner":
            runner["pid"] = 99999998
        if self.fault == "uncertain":
            summary["operation_complete"] = False
            summary["cleanup_complete"] = False
            summary["pending_retained"] = True
        self.source_record(runtime / "evidence.json", evidence)
        if self.fault != "missing-runner":
            self.source_record(runtime / "runner.json", runner)
        log = runtime / "window-output.log"
        log.write_bytes(payload if self.fault != "log" else payload + b"changed")
        log.chmod(0o600)
        info = log.stat()
        directory = runtime.stat()
        state = {
            "owner": [5441045],
            "settings": {"baud": 9600},
            "directory": [1, 2],
            "socket": [1, 3],
            "fds": {
                "3": ["socket:[493094]", 1, 13, 49152],
                "4": ["/dev/ttyUSB0", 1, 14, 8192],
            },
            "logging": False,
        }
        evidence.update(
            {
                "before": state,
                "after": copy.deepcopy(state),
                "owned_capture_identity": [info.st_dev, info.st_ino],
                "owned_directory_identity": [directory.st_dev, directory.st_ino],
                "runtime": str(runtime),
                "attempted_logfile_template": str(log),
                "logfile_adoption_verified": True,
            }
        )
        for key in (
            "prior_template_restored",
            "prior_template_observed",
            "raw_uart_byte_fidelity_verified",
            "command_stream_complete",
            "serial_control_verified",
            "independent_rescue_verified",
            "restore_verified",
            "task_complete",
        ):
            evidence[key] = False
        if self.fault == "after":
            evidence["after"]["settings"] = {"baud": 115200}
        if self.fault == "inode":
            evidence["owned_capture_identity"][1] += 1
        if self.fault == "claim":
            evidence["restore_verified"] = True
        self.source_record(runtime / "evidence.json", evidence)
        if self.fault == "symlink":
            log.unlink()
            log.symlink_to("/dev/null")
        return subprocess.CompletedProcess(
            argv,
            2 if self.fault == "uncertain" else 0,
            json.dumps(summary).encode(),
            b"",
        )

    def execute(self):
        payload = json.dumps(
            {
                "mode": self.mode,
                "helper_base64": base64.b64encode(
                    PATH.with_name("pikvm-screen-capture.py").read_bytes()
                ).decode(),
                "serial_base64": base64.b64encode(
                    PATH.with_name("inspect-pikvm-serial.py").read_bytes()
                ).decode(),
            }
        ).encode()
        output = io.StringIO()
        stdin = types.SimpleNamespace(buffer=io.BytesIO(payload))
        with (
            patch.object(self.remote.sys, "stdin", stdin),
            patch.object(self.remote.subprocess, "run", side_effect=self.run),
            patch.object(self.remote.tempfile, "mkdtemp", side_effect=self.mkdir),
            contextlib.redirect_stdout(output),
        ):
            code = self.remote.main()
        return code, [json.loads(line) for line in output.getvalue().splitlines()]

    def cleanup(self):
        for path in self.paths:
            if path.exists():
                shutil.rmtree(path)
        self.temp.cleanup()


class ControllerTests(unittest.TestCase):
    def remote(self, mode="check", fault=None):
        fixture = RemoteFixture(mode, fault)
        self.addCleanup(fixture.cleanup)
        code, events = fixture.execute()
        return fixture, code, events

    def test_remote_check_and_capture_only_remove_verified_sources(self):
        for mode in (
            "check",
            "capture",
            "probe-prompt",
            "show-version",
            "configurations",
        ):
            with self.subTest(mode=mode):
                fixture, code, events = self.remote(mode)
                self.assertEqual(code, 0)
                controller.validate_events(events, mode)
                stage = Path(events[0]["source_stage"])
                self.assertFalse(stage.exists())
                runtimes = [
                    event["runtime"]["path"]
                    for event in events
                    if event["event"] == "runtime-collected"
                ]
                self.assertTrue(all(Path(path).is_dir() for path in runtimes))
                self.assertEqual(
                    [call[0][-1] for call in fixture.calls],
                    ["--check"] + (["--" + mode] if mode != "check" else []),
                )
                for argv, kwargs in fixture.calls:
                    self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
                    self.assertEqual(
                        kwargs["env"],
                        {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                    )
                    self.assertGreaterEqual(kwargs["timeout"], 15)

    def test_missing_stale_mismatched_or_uncertain_receipts_retain_sources(self):
        for fault in (
            "empty",
            "extra",
            "source-drift",
            "missing-runner",
            "stale",
            "source",
            "runner",
            "log",
            "symlink",
            "uncertain",
            "after",
            "inode",
            "claim",
            "timeout",
        ):
            with self.subTest(fault=fault):
                fixture, code, events = self.remote("capture", fault)
                self.assertEqual(code, 2)
                stage = Path(events[0]["source_stage"])
                self.assertTrue((stage / "pikvm-screen-capture.py").exists())
                self.assertTrue((stage / "inspect-pikvm-serial.py").exists())
                self.assertFalse(events[-1]["operation_complete"])
                self.assertFalse(events[-1]["source_stage_removed"])
                if fault == "source-drift":
                    self.assertEqual(len(fixture.calls), 1)
                if fault == "timeout":
                    event = next(
                        item for item in events if item["event"] == "helper-timeout"
                    )
                    self.assertEqual(
                        base64.b64decode(event["stdout_base64"]), b"partial-helper"
                    )

    def test_configuration_receipts_reject_offsets_hashes_order_and_claims(self):
        _, _, events = self.remote("configurations")
        for field in (
            "offset",
            "raw_sha256",
            "canonical_sha256",
            "matches_current_baseline",
            "order",
            "complete",
            "independence",
        ):
            with self.subTest(field=field):
                broken = copy.deepcopy(events)
                record = next(
                    item
                    for item in broken[9]["runtime"]["files"]
                    if item["path"].endswith("/evidence.json")
                )
                evidence = json.loads(base64.b64decode(record["base64"]))
                item = evidence["configuration_responses"][0]
                if field == "offset":
                    item["offset"] += 1
                elif field in ("raw_sha256", "canonical_sha256"):
                    item[field] = "wrong"
                elif field == "matches_current_baseline":
                    item[field] = True
                elif field == "order":
                    evidence["configuration_responses"].reverse()
                elif field == "complete":
                    evidence["configurations_complete"] = False
                else:
                    evidence["controller_independent_canonicalization_verified"] = True
                raw = json.dumps(evidence).encode()
                record.update(
                    base64=base64.b64encode(raw).decode(),
                    bytes=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest(),
                )
                with self.assertRaises(controller.Rejected):
                    controller.validate_events(broken, "configurations")

    def test_version_receipts_reject_input_acceptance_and_byte_mismatches(self):
        _, _, events = self.remote("show-version")
        for key, value in (
            ("show_version_complete", False),
            ("version_response_offset", 1),
            ("qualified_cancel_sha256", "wrong"),
            ("configuration_write_admitted", True),
            ("cancellation_verified", False),
            ("prompt_freshness_verified", False),
            ("serial_input_attempts", []),
            ("continuous_logging_required", False),
            ("append_prefix_observations", []),
            (
                "queries",
                [
                    {"operation": op}
                    for op in ("template", "on", "probe", "off", "on", "version", "off")
                ],
            ),
        ):
            with self.subTest(key=key):
                broken = copy.deepcopy(events)
                record = next(
                    item
                    for item in broken[9]["runtime"]["files"]
                    if item["path"].endswith("/evidence.json")
                )
                evidence = json.loads(base64.b64decode(record["base64"]))
                evidence[key] = value
                raw = json.dumps(evidence).encode()
                record.update(
                    base64=base64.b64encode(raw).decode(),
                    bytes=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest(),
                )
                with self.assertRaises(controller.Rejected):
                    controller.validate_events(broken, "show-version")

    def test_probe_receipts_reject_wrong_input_and_cancellation_claims(self):
        _, _, events = self.remote("probe-prompt")
        for key, value in (
            ("probe_input_hex", "030d"),
            ("probe_attempted", False),
            ("cancellation_verified", True),
            ("prompt_freshness_verified", True),
        ):
            with self.subTest(key=key):
                broken = copy.deepcopy(events)
                record = next(
                    item
                    for item in broken[9]["runtime"]["files"]
                    if item["path"].endswith("/evidence.json")
                )
                evidence = json.loads(base64.b64decode(record["base64"]))
                evidence[key] = value
                raw = json.dumps(evidence).encode()
                record.update(
                    base64=base64.b64encode(raw).decode(),
                    bytes=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest(),
                )
                with self.assertRaises(controller.Rejected):
                    controller.validate_events(broken, "probe-prompt")

    def test_transport_events_reject_unknown_duplicate_and_wrong_bindings(self):
        _, _, events = self.remote("capture")
        for changed in (
            "unknown",
            "duplicate",
            "mode",
            "source",
            "runtime",
            "runner",
            "log",
        ):
            with self.subTest(changed=changed):
                broken = copy.deepcopy(events)
                if changed == "unknown":
                    broken[2]["event"] = "unknown"
                elif changed == "duplicate":
                    broken.append(broken[-1])
                elif changed == "mode":
                    broken[2]["mode"] = "capture"
                elif changed == "source":
                    broken[1]["sources"]["pikvm-screen-capture.py"]["sha256"] = "wrong"
                elif changed == "runtime":
                    broken[5]["runtime"]["path"] += "-different"
                elif changed == "runner":
                    broken[-2]["runner_starttime"] += 1
                else:
                    broken[9]["runtime"]["files"][-1]["bytes"] += 1
                with self.assertRaises((controller.Rejected, ValueError, KeyError)):
                    controller.validate_events(broken, "capture")

    def test_remote_file_reader_rejects_links_sizes_and_wrong_mode(self):
        fixture = RemoteFixture()
        self.addCleanup(fixture.cleanup)
        path = Path(fixture.temp.name) / "file"
        path.write_bytes(b"data")
        path.chmod(0o600)
        self.assertEqual(base64.b64decode(fixture.remote.read(path)["base64"]), b"data")
        os.link(path, path.with_name("link"))
        with self.assertRaises(fixture.remote.Rejected):
            fixture.remote.read(path)
        path.with_name("link").unlink()
        with self.assertRaises(fixture.remote.Rejected):
            fixture.remote.read(path, 3)
        path.chmod(0o644)
        with self.assertRaises(fixture.remote.Rejected):
            fixture.remote.read(path)
        path.unlink()
        path.symlink_to("/dev/null")
        with self.assertRaises(fixture.remote.Rejected):
            fixture.remote.read(path)

    def test_fixed_ssh_and_sources_before_transport(self):
        argv = controller.ssh_argv()
        self.assertIn("root@192.168.0.250", argv)
        for setting in (
            "BatchMode=yes",
            "StrictHostKeyChecking=yes",
            "ConnectTimeout=8",
            "ControlMaster=no",
            "ControlPath=none",
        ):
            self.assertIn(setting, argv)
        self.assertIn("-T", argv)
        self.assertEqual(
            argv[-1], "python3 -c " + controller.shlex.quote(controller.REMOTE_SOURCE)
        )
        with (
            patch.object(
                controller, "bound_read", side_effect=controller.Rejected("drift")
            ),
            patch.object(controller, "transport") as transport,
        ):
            with self.assertRaises(controller.Rejected):
                controller.invoke("check")
            transport.assert_not_called()
            with self.assertRaises(controller.Rejected):
                controller.invoke("other")

    def test_local_source_and_pin_modes_and_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pin"
            path.write_bytes(b"known")
            path.chmod(0o600)
            digest = hashlib.sha256(b"known").hexdigest()
            self.assertEqual(controller.bound_read(path, digest, True), b"known")
            path.chmod(0o644)
            with self.assertRaises(controller.Rejected):
                controller.bound_read(path, digest, True)
            path.chmod(0o600)
            with self.assertRaises(controller.Rejected):
                controller.bound_read(path, "wrong", True)
            path.unlink()
            path.symlink_to("/dev/null")
            with self.assertRaises(controller.Rejected):
                controller.bound_read(path, digest)

    def test_nonblocking_input_timeout_keeps_partial_outputs(self):
        # Own non-network child deliberately never reads stdin, exceeding pipe capacity.
        with patch.object(controller, "SSH_DEADLINE", 0.15):
            code, stdout, stderr, failure = controller.transport(
                [
                    sys.executable,
                    "-c",
                    "import os,time; os.write(1,b'progress-handle\\n'); os.write(2,b'private-error'); time.sleep(3)",
                ],
                b"x" * (1024 * 1024),
            )
        self.assertNotEqual(code, 0)
        self.assertEqual(stdout, b"progress-handle\n")
        self.assertEqual(stderr, b"private-error")
        self.assertIn("deadline", failure)

    def test_owned_ssh_cleanup_error_preserves_partial_bytes(self):
        original_popen = subprocess.Popen
        processes = []

        def popen(*args, **kwargs):
            process = original_popen(*args, **kwargs)
            processes.append(process)
            original_kill = process.kill

            def failed_kill():
                original_kill()
                raise OSError("injected after owned child termination")

            process.kill = failed_kill
            return process

        with (
            patch.object(controller.subprocess, "Popen", side_effect=popen),
            patch.object(controller, "SSH_DEADLINE", 0.15),
        ):
            code, stdout, stderr, failure = controller.transport(
                [
                    sys.executable,
                    "-c",
                    "import os,time; os.write(1,b'owned-stage'); time.sleep(3)",
                ],
                b"request",
            )
        self.assertEqual(stdout, b"owned-stage")
        self.assertIn("cleanup: OSError", failure)
        self.assertNotEqual(code, 0)
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].poll())

    def test_output_cap_keeps_bounded_partial_bytes(self):
        with patch.object(controller, "MAX_OUTPUT", 32):
            code, stdout, stderr, failure = controller.transport(
                [
                    sys.executable,
                    "-c",
                    "import os; os.read(0,100); os.write(1,b'x'*1000)",
                ],
                b"data",
            )
        self.assertLessEqual(len(stdout) + len(stderr), 32)
        self.assertIn("size limit", failure)

    def test_archive_failure_keeps_received_handles_and_single_safe_summary(self):
        _, _, events = self.remote("check")
        raw = b"\n".join(json.dumps(item).encode() for item in events) + b"\n"
        original = controller.private_write
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp) / "artifacts"

            def failing(path, data):
                if path.name in ("ssh.stdout", "receipt.json"):
                    raise OSError("injected private persistence failure")
                return original(path, data)

            with (
                patch.object(controller, "ARTIFACT_PARENT", parent),
                patch.object(controller, "transport", return_value=(0, raw, b"", None)),
                patch.object(controller, "private_write", side_effect=failing),
            ):
                result = controller.invoke("check")
            self.assertFalse(result["operation_complete"])
            self.assertFalse(result["receipt_written"])
            self.assertEqual(result["remote_source_stage"], events[0]["source_stage"])
            self.assertIn("private_runtime", result)
            with (
                patch.object(sys, "argv", [str(PATH), "--check"]),
                patch.object(controller, "invoke", return_value=result),
                patch("builtins.print") as printer,
            ):
                self.assertEqual(controller.main(), 2)
                printer.assert_called_once()
                public = json.loads(printer.call_args.args[0])
                self.assertEqual(
                    public["remote_source_stage"], result["remote_source_stage"]
                )
                self.assertNotIn("private fixture", printer.call_args.args[0])

    def test_timeout_pending_handles_survive_private_transport_archive(self):
        fixture, code, events = self.remote("capture", "pending-timeout")
        self.assertEqual(code, 2)
        self.assertEqual(len(fixture.calls), 2)
        raw = b"\n".join(json.dumps(event).encode() for event in events)
        with tempfile.TemporaryDirectory() as temp:
            with (
                patch.object(controller, "ARTIFACT_PARENT", Path(temp) / "artifacts"),
                patch.object(controller, "transport", return_value=(2, raw, b"", None)),
            ):
                result = controller.invoke("capture")
            self.assertFalse(result["operation_complete"])
            self.assertEqual(result["pending_runner_pid"], 99999999)
            self.assertEqual(result["pending_runner_starttime"], 77)
            self.assertTrue(
                result["pending_private_runtime"].startswith(
                    "/tmp/pikvm-screen-capture-"
                )
            )
            self.assertTrue(result["receipt_written"])
            self.assertTrue(Path(result["private_artifact"], "ssh.stdout").exists())

    def test_malformed_final_field_cannot_escape_safe_summary(self):
        _, _, events = self.remote("check")
        events[-1]["operation_complete"] = False
        events[-1]["source_stage_removed"] = {
            "private": "terminal data must remain private"
        }
        raw = b"\n".join(json.dumps(event).encode() for event in events)
        with tempfile.TemporaryDirectory() as temp:
            with (
                patch.object(controller, "ARTIFACT_PARENT", Path(temp) / "artifacts"),
                patch.object(controller, "transport", return_value=(2, raw, b"", None)),
            ):
                result = controller.invoke("check")
            self.assertFalse(result["operation_complete"])
            self.assertIs(result["source_stage_removed"], False)
            with (
                patch.object(sys, "argv", [str(PATH), "--check"]),
                patch.object(controller, "invoke", return_value=result),
                patch("builtins.print") as printer,
            ):
                self.assertEqual(controller.main(), 2)
                printer.assert_called_once()
                self.assertNotIn("terminal data", printer.call_args.args[0])

    def test_nonobject_event_is_not_silently_discarded(self):
        _, _, events = self.remote("check")
        raw = b"[]\n" + b"\n".join(json.dumps(item).encode() for item in events)
        with tempfile.TemporaryDirectory() as temp:
            with (
                patch.object(controller, "ARTIFACT_PARENT", Path(temp) / "artifacts"),
                patch.object(controller, "transport", return_value=(0, raw, b"", None)),
            ):
                result = controller.invoke("check")
            self.assertFalse(result["operation_complete"])
            self.assertTrue(result["incomplete_transport_record"])

    def test_cli_rejects_arbitrary_host_path_or_combined_modes(self):
        for argv in (
            [],
            ["--host", "other"],
            ["--check", "--capture"],
            ["--capture", "--path", "/other"],
        ):
            with (
                self.subTest(argv=argv),
                patch.object(sys, "argv", [str(PATH), *argv]),
                patch.object(controller, "invoke") as invoke,
            ):
                with self.assertRaises(SystemExit):
                    controller.main()
                invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
