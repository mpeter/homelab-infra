#!/usr/bin/env python3
"""Offline regression tests; any real SCREEN session belongs to this fixture."""

import base64
import copy
import ctypes
import hashlib
import json
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

PATH = Path(__file__).with_name("pikvm-screen-capture.py")
SPEC = spec_from_file_location("capture", PATH)
assert SPEC is not None and SPEC.loader is not None
capture = module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


def baseline():
    targets = {
        "0": "/dev/null",
        "1": "/dev/null",
        "2": "/dev/null",
        "3": f"socket:[{capture.EXPECTED_SOCKET_KERNEL_INODE}]",
        "4": "/dev/ttyUSB0",
    }
    kinds = {
        "0": stat.S_IFCHR,
        "1": stat.S_IFCHR,
        "2": stat.S_IFCHR,
        "3": stat.S_IFSOCK,
        "4": stat.S_IFCHR,
    }
    return {
        "owner": (5441045, 48128, 6, 707),
        "settings": {"baud": 9600},
        "directory": (1, 43),
        "socket": (1, 44),
        "logging": False,
        "fds": {
            key: (value, 1, int(key) + 10, kinds[key]) for key, value in targets.items()
        },
    }


class Backend:
    def __init__(self):
        self.current = baseline()
        self.queries = []
        self.path = None
        self.fail_on = None
        self.fail_off = False
        self.other_file = False
        self.payload = b"headwater#\r\n"
        self.drift = False

    def state(self):
        result = copy.deepcopy(self.current)
        if self.drift and self.path is not None:
            result["owner"] = (999, 188, 1, 2)
        return result

    def command(self, operation, path=None):
        self.queries.append(operation)
        if operation == "template":
            self.path = path
        elif operation == "on":
            if self.fail_on == "before":
                raise capture.Rejected("dispatch failed")
            assert self.path is not None
            self.path.path.write_bytes(self.payload)
            info = self.path.path.stat()
            self.current["fds"]["5"] = (
                str(self.path.path) if not self.other_file else "/unowned.log",
                info.st_dev,
                info.st_ino if not self.other_file else info.st_ino + 1,
                stat.S_IFREG,
            )
            self.current["logging"] = True
            if self.fail_on == "after":
                raise capture.Rejected("dispatch uncertain")
        elif operation == "probe":
            if self.fail_on == "probe":
                raise capture.Rejected("probe dispatch uncertain")
        elif operation == "off":
            if self.fail_off:
                raise capture.Rejected("off failed")
            self.current["logging"] = False
            self.current["fds"].pop("5", None)
        else:
            raise AssertionError(operation)


VERSION_BYTES = (
    b"show version\r\nSW: Version 08.0.30uT7f3\r\n"
    b"UNIT 1: SL 1: ICX6610-48P POE 48-port Management Module\r\n"
    b"The system : started=cold start\r\nheadwater#"
)


class VersionBackend(Backend):
    def __init__(self, fault=None, paged=False):
        super().__init__()
        self.payload = b""
        self.fault = fault
        self.paged = paged
        self.on_count = 0

    def append(self, data):
        assert self.path is not None
        with self.path.path.open("ab") as file:
            file.write(data)
        self.payload = self.path.path.read_bytes()

    def command(self, operation, path=None):
        super().command(operation, path) if operation not in (
            "version",
            "page",
        ) else self.queries.append(operation)
        if operation == "on":
            self.on_count += 1
            if self.fault == "reopen":
                self.current["fds"]["5"] = ("/unowned", 1, 2, stat.S_IFREG)
        elif (
            operation == "off"
            and self.fault == "late"
            and self.queries.count("off") == 1
        ):
            self.append(b"Access denied\nheadwater#")
        elif operation == "probe":
            self.append(
                b"^C\r\n\rheadwater#" if self.fault != "cancel" else b"Username:"
            )
        elif operation == "version":
            if self.fault == "send":
                raise capture.Rejected("uncertain fixed command")
            self.append(
                VERSION_BYTES if not self.paged else VERSION_BYTES[:-10] + capture.PAGER
            )
        elif operation == "page":
            if self.fault == "page":
                raise capture.Rejected("uncertain pager dispatch")
            self.append(b"\x08 \x08" * len(capture.PAGER) + b"headwater#")


CONFIG_LINES = (
    "ver 08.0.30uT7f3",
    "hostname headwater",
    "interface ve 1",
    " ip address 192.168.0.251 255.255.255.0",
    "end",
)


class ConfigurationBackend(VersionBackend):
    def __init__(self, fault=None, pages=2):
        super().__init__(fault=fault)
        self.pages = pages
        self.remaining = []

    def command(self, operation, path=None):
        if operation in ("running", "startup"):
            self.queries.append(operation)
            if self.fault == operation:
                raise capture.Rejected("uncertain configuration dispatch")
            command = {
                "running": b"show running-config",
                "startup": b"show configuration",
            }[operation]
            body = (
                command
                + b"\r\nCurrent configuration:\r\n"
                + "\r\n".join(CONFIG_LINES[:-1]).encode()
                + b"\r\n"
            )
            if self.fault == "missing-end":
                self.append(body + b"headwater#")
                return
            self.remaining = [b"!\r\n" + capture.PAGER] * (self.pages - 1) + [
                b"end\r\nheadwater#"
            ]
            self.append(
                body + capture.PAGER if self.pages else body + b"end\r\nheadwater#"
            )
        elif operation == "page":
            self.queries.append(operation)
            if self.fault == "page":
                raise capture.Rejected("uncertain config page")
            self.append(b"\x08 \x08" * len(capture.PAGER) + self.remaining.pop(0))
        else:
            super().command(operation, path)


class IncomingBackend(Backend):
    """Incoming chunks advance on state sampling, including when logging is OFF."""

    def __init__(self):
        super().__init__()
        self.payload = b""
        self.incoming = []
        self.dropped = b""

    def state(self):
        if self.incoming:
            chunk = self.incoming.pop(0)
            if self.current["logging"]:
                assert self.path is not None
                with self.path.path.open("ab") as file:
                    file.write(chunk)
                self.payload += chunk
            else:
                self.dropped += chunk
        return super().state()

    def command(self, operation, path=None):
        if operation == "version":
            self.queries.append(operation)
            self.incoming = [
                VERSION_BYTES[index : index + 11]
                for index in range(0, len(VERSION_BYTES), 11)
            ]
        else:
            super().command(operation, path)
            if operation == "probe":
                self.incoming = [b"^C\r\n", b"\rhead", b"water#"]


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.runtime = Path(self.temp.name)
        self.runtime.chmod(0o700)

    def tearDown(self):
        self.temp.cleanup()

    def run_capture(self, backend, interrupted=lambda: False):
        return capture.lifecycle(backend, self.runtime, interrupted, duration=0)

    def test_continuous_incoming_chunks_are_never_lost_to_off_intervals(self):
        backend = IncomingBackend()
        result = capture.lifecycle(backend, self.runtime, duration=2, show_version=True)
        self.assertTrue(result["show_version_complete"], result)
        self.assertTrue(result["capture_succeeded"], result)
        self.assertEqual(backend.dropped, b"")
        self.assertEqual(
            base64.b64decode(result["log_base64"]),
            b"^C\r\n\rheadwater#" + VERSION_BYTES,
        )
        self.assertTrue(result["empty_privileged_prompt_observed"])
        self.assertTrue(result["cancellation_verified"])
        self.assertTrue(result["prompt_freshness_verified"])
        self.assertEqual(backend.queries.count("on"), 1)
        self.assertEqual(backend.queries.count("off"), 1)
        self.assertTrue(
            all(
                item["logging_verified_on"]
                for item in result["append_prefix_observations"]
            )
        )

    def test_unflushed_prefix_deadline_does_not_force_off_or_submit_command(self):
        backend = Backend()
        backend.payload = b""
        result = capture.lifecycle(
            backend, self.runtime, duration=0.15, show_version=True
        )
        self.assertEqual(backend.queries.count("probe"), 1)
        self.assertNotIn("version", backend.queries)
        self.assertEqual(backend.queries.count("on"), 1)
        self.assertEqual(backend.queries.count("off"), 1)
        self.assertTrue(result["cleanup_complete"])
        self.assertFalse(result["show_version_complete"])
        self.assertFalse(result["capture_succeeded"])
        self.assertTrue(
            all(item["bytes"] == 0 for item in result["append_prefix_observations"])
        )

    def test_append_prefix_accepts_growth_during_snapshot_but_rejects_rewrite(self):
        owned = capture.OwnedFile(self.runtime)
        owned.path.write_bytes(b"first")
        original = os.pread
        once = [False]

        def pread(fd, count, offset):
            if not once[0]:
                once[0] = True
                with owned.path.open("ab") as file:
                    file.write(b"second")
            return original(fd, count, offset)

        with patch.object(capture.os, "pread", pread):
            self.assertEqual(owned.read_prefix(), b"first")
        self.assertEqual(owned.read_prefix(), b"firstsecond")
        owned.path.write_bytes(b"wrongsecond")
        with self.assertRaises(capture.Rejected):
            owned.read_prefix()

    def test_append_prefix_diagnostics_identify_clause_without_contents(self):
        for fault, clause in (
            ("mtime", "same-size-mtime-change"),
            ("reread", "prefix-reread-mismatch"),
            ("prefix", "accepted-prefix-mismatch"),
        ):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                owned = capture.OwnedFile(Path(temp))
                secret = b"private-test-content"
                owned.path.write_bytes(secret)
                if fault == "prefix":
                    self.assertEqual(owned.read_prefix(), secret)
                    owned.path.write_bytes(b"x" * len(secret))
                original = os.pread
                calls = [0]

                def pread(fd, count, offset):
                    calls[0] += 1
                    data = original(fd, count, offset)
                    if fault == "mtime" and calls[0] == 1:
                        info = os.fstat(fd)
                        os.utime(
                            owned.path,
                            ns=(info.st_atime_ns, info.st_mtime_ns + 1000000),
                        )
                    if fault == "reread" and calls[0] == 2:
                        return b"x" * len(data)
                    return data

                with patch.object(capture.os, "pread", pread):
                    with self.assertRaises(capture.Rejected) as raised:
                        owned.read_prefix()
                text = str(raised.exception)
                diagnostic = json.loads(text.split(": ", 1)[1])
                self.assertEqual(diagnostic["clause"], clause)
                self.assertEqual(diagnostic["read_bytes"], len(secret))
                self.assertEqual(diagnostic["opened"]["inode"], owned.identity[1])
                self.assertNotIn(secret.decode(), text)
                self.assertNotIn("data", diagnostic)

    def test_append_prefix_refuses_shrink_replacement_link_and_cap(self):
        for fault in ("shrink", "replace", "link", "cap"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                owned = capture.OwnedFile(Path(temp))
                owned.path.write_bytes(b"original")
                self.assertEqual(owned.read_prefix(), b"original")
                if fault == "shrink":
                    owned.path.write_bytes(b"short")
                elif fault == "replace":
                    owned.path.unlink()
                    owned.path.write_bytes(b"original")
                    owned.path.chmod(0o600)
                elif fault == "link":
                    os.link(owned.path, Path(temp) / "link")
                else:
                    with owned.path.open("ab") as file:
                        file.truncate(capture.MAX_BYTES + 1)
                with self.assertRaises(capture.Rejected):
                    owned.read_prefix()

    def test_fixed_version_checkpoint_command_and_pager_chronology(self):
        for paged in (False, True):
            with self.subTest(paged=paged), tempfile.TemporaryDirectory() as temp:
                backend = VersionBackend(paged=paged)
                result = capture.lifecycle(
                    backend, Path(temp), duration=1, show_version=True
                )
                self.assertTrue(result["capture_succeeded"], result)
                self.assertTrue(result["show_version_complete"])
                inputs = [
                    op for op in backend.queries if op in ("probe", "version", "page")
                ]
                self.assertEqual(
                    inputs, ["probe", "version"] + (["page"] if paged else [])
                )
                self.assertEqual(backend.queries.count("on"), 1)
                self.assertEqual(backend.queries.count("off"), 1)
                self.assertGreater(
                    backend.queries.index("off"), backend.queries.index("version")
                )
                self.assertTrue(result["continuous_logging_required"])
                self.assertFalse(result["atomic_state_ownership_verified"])
                self.assertFalse(result["configuration_write_admitted"])

    def test_version_unknown_cancel_reopen_and_uncertain_send_stop(self):
        for fault in ("cancel", "reopen", "send", "late"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                backend = VersionBackend(fault=fault)
                result = capture.lifecycle(
                    backend,
                    Path(temp),
                    duration=0.4 if fault == "late" else 0.15,
                    show_version=True,
                )
                self.assertFalse(result["capture_succeeded"])
                self.assertFalse(result["show_version_complete"])
                self.assertEqual(
                    backend.queries.count("probe"), 0 if fault == "reopen" else 1
                )
                self.assertEqual(
                    backend.queries.count("version"),
                    1 if fault in ("send", "late") else 0,
                )
                self.assertNotIn("page", backend.queries)

    def test_uncertain_page_dispatch_is_never_retried(self):
        backend = VersionBackend(fault="page", paged=True)
        result = capture.lifecycle(backend, self.runtime, duration=1, show_version=True)
        self.assertEqual(backend.queries.count("page"), 1)
        self.assertTrue(result["cleanup_complete"])
        self.assertFalse(result["show_version_complete"])
        self.assertFalse(result["capture_succeeded"])
        self.assertEqual(result["serial_input_attempts"][-1]["operation"], "page")
        self.assertNotIn("dispatch_returned_at", result["serial_input_attempts"][-1])

    def test_two_configurations_preserve_indentation_hashes_and_fixed_chronology(self):
        backend = ConfigurationBackend()
        result = capture.lifecycle(
            backend, self.runtime, duration=2, configurations=True
        )
        self.assertTrue(result["capture_succeeded"], result)
        self.assertTrue(result["configurations_complete"])
        records = result["configuration_responses"]
        self.assertEqual(
            [item["operation"] for item in records], ["running", "startup"]
        )
        self.assertEqual([item["pager_space_attempts"] for item in records], [2, 2])
        for item in records:
            self.assertIn(
                " ip address 192.168.0.251 255.255.255.0", item["canonical_lines"]
            )
            self.assertEqual(
                item["canonical_sha256"],
                capture.canonical_hash(item["canonical_lines"]),
            )
            self.assertFalse(item["matches_current_baseline"])
        self.assertEqual(backend.queries.count("running"), 1)
        self.assertEqual(backend.queries.count("startup"), 1)
        self.assertEqual(backend.queries.count("on"), 1)
        self.assertEqual(backend.queries.count("off"), 1)
        self.assertFalse(result["restore_verified"])

    def test_configuration_failure_never_retries_or_sends_next_command(self):
        for fault in ("running", "startup", "page", "missing-end", "late"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                backend = ConfigurationBackend(fault=fault)
                result = capture.lifecycle(
                    backend, Path(temp), duration=1.5, configurations=True
                )
                self.assertFalse(result["capture_succeeded"])
                self.assertFalse(result["configurations_complete"])
                self.assertEqual(backend.queries.count("running"), 1)
                self.assertEqual(
                    backend.queries.count("startup"),
                    1 if fault in ("startup", "late") else 0,
                )
                self.assertLessEqual(backend.queries.count("page"), 4)
                self.assertTrue(result["cleanup_complete"])

    def test_configuration_boundaries_controls_and_complete_noise(self):
        raw = (
            b"show running-config\r\nCurrent configuration:\r\n"
            + "\r\n".join(CONFIG_LINES).encode()
            + b"\r\nheadwater#"
        )
        outcome, canonical = capture.configuration_progress(raw, "running", 0)
        self.assertEqual(outcome, "complete")
        self.assertEqual(canonical, CONFIG_LINES)
        noisy = raw.replace(b"hostname", capture.POE_ROWS[0].encode() + b"\n\rhostname")
        self.assertEqual(
            capture.configuration_progress(noisy, "running", 0),
            ("complete", CONFIG_LINES),
        )
        for changed in (
            raw.replace(b"Current configuration:", b"Unknown header"),
            raw.replace(b"ver 08.0.30uT7f3", b"ver 08.0.30uT7f3\nver 08.0.30uT7f3"),
            raw.replace(b"hostname", b"end\nhostname"),
            raw.replace(b"end\r\n", b"\r\n"),
            raw.replace(b"hostname", b"Access denied\nhostname"),
            raw.replace(b"hostname", b"headwater>\nhostname"),
            raw.replace(b"hostname", b"PoE Info: mutated\nhostname"),
            raw + b"\x1b",
        ):
            with self.subTest(changed=changed), self.assertRaises(capture.Rejected):
                capture.configuration_progress(changed, "running", 0)
        for denial in (
            b"not authorized",
            b"permission denied",
            b"insufficient privilege",
            b"not allowed",
            b"command authorization failed",
            b" % error",
        ):
            with self.assertRaises(capture.Rejected):
                capture.configuration_progress(
                    raw.replace(b"hostname", denial + b"\nhostname"), "running", 0
                )
        self.assertEqual(
            capture.configuration_progress(raw[:-10], "running", 0)[0], "wait"
        )
        erased = capture.PAGER + b"\x08 \x08" * len(capture.PAGER)
        with self.assertRaises(capture.Rejected):
            capture.configuration_progress(
                b"show running-config\n" + erased * 33, "running", 33
            )

    def test_configuration_partial_known_noise_after_exec_waits(self):
        for operation, command, header in (
            ("running", b"show running-config", b"Current configuration:"),
            ("startup", b"show configuration", b"Startup configuration:"),
        ):
            raw = command + b"\r\n" + header + b"\r\n"
            raw += "\r\n".join(CONFIG_LINES).encode() + b"\r\nheadwater#"
            for row in capture.POE_ROWS:
                encoded = row.encode()
                for end in range(1, len(encoded) + 1):
                    with self.subTest(operation=operation, row=row, end=end):
                        self.assertEqual(
                            capture.configuration_progress(
                                raw + encoded[:end], operation, 0
                            ),
                            ("wait", ()),
                        )
                self.assertEqual(
                    capture.configuration_progress(
                        raw + encoded + b"\n\r", operation, 0
                    ),
                    ("complete", CONFIG_LINES),
                )
            actual_tail = (
                b"PoE Info: Resetting module in slot 1....completed.\n\r"
                b"PoE Error: Device 0 failed to start on PoE module.\n\rPoE Er"
            )
            self.assertEqual(
                capture.configuration_progress(raw + actual_tail, operation, 0),
                ("wait", ()),
            )
            for tail in (
                b"PoE Error: foreign",
                b"Error:",
                b"Access denied",
                b"Password:",
            ):
                with self.subTest(tail=tail), self.assertRaises(capture.Rejected):
                    capture.configuration_progress(raw + tail, operation, 0)
            with self.assertRaises(capture.Rejected):
                capture.configuration_progress(
                    raw.replace(b"hostname", b"Access denied\nhostname")
                    + b"PoE Error:",
                    operation,
                    0,
                )

    def test_serial_footer_leading_horizontal_space_only(self):
        for leading in (b" ", b"\t", b" \t "):
            self.assertEqual(
                capture.version_progress(
                    VERSION_BYTES.replace(b"The system", leading + b"The system"), 0
                ),
                "complete",
            )
        for leading in (b"unknown ", b"\x1b", b"\x0b", b"\x08"):
            raw = VERSION_BYTES.replace(b"The system", leading + b"The system")
            try:
                outcome = capture.version_progress(raw, 0)
            except capture.Rejected:
                continue
            self.assertNotEqual(outcome, "complete")

    def test_exact_noise_and_version_boundary_parser(self):
        noise = b"^C\r\n\rheadwater#" + "\n\r".join(capture.POE_ROWS).encode() + b"\n\r"
        self.assertTrue(capture.cancellation_prompt(noise))
        for raw in (noise + b"unexpected", b"headwater#", b"^C\rheadwater#retained"):
            self.assertFalse(capture.cancellation_prompt(raw))
        self.assertEqual(capture.version_progress(VERSION_BYTES, 0), "complete")
        self.assertEqual(
            capture.version_progress(
                VERSION_BYTES.replace(b"SW: Version", b"SW:\tVersion").replace(
                    b"start\r\nheadwater", b"start\t \r\nheadwater"
                ),
                0,
            ),
            "complete",
        )
        for raw in (
            VERSION_BYTES.replace(b"08.0.30uT7f3", b"09.0"),
            VERSION_BYTES.replace(b"ICX6610", b"ICX6450"),
            VERSION_BYTES.replace(b"show version", b"unknown echo"),
            VERSION_BYTES + b"\x1b",
            b"Access denied\nheadwater#",
        ):
            with self.assertRaises(capture.Rejected):
                capture.version_progress(raw, 0)
        warm_reload_footer = VERSION_BYTES.replace(
            b"started=cold start",
            b'started=warm start\t reloaded=by "reload"',
        )
        self.assertEqual(capture.version_progress(warm_reload_footer, 0), "complete")
        observed_prompt_suffix = (
            b"PoE Info: Resetting module in slot 1....completed.\n\r"
            b"PoE Error: Device 0 failed to start on PoE module.\n\rPoE Er"
        )
        self.assertEqual(
            capture.version_progress(warm_reload_footer + observed_prompt_suffix, 0),
            "complete",
        )
        prompt_noise = "\n\r".join(capture.POE_ROWS).encode() + b"\n\r"
        for length in range(len(prompt_noise) + 1):
            self.assertEqual(
                capture.version_progress(VERSION_BYTES + prompt_noise[:length], 0),
                "complete",
            )
        self.assertEqual(
            capture.version_progress(
                VERSION_BYTES + b"\n\rPoE Error: Device 0 failed", 0
            ),
            "complete",
        )
        for suffix in (
            b"\n\rPoE Error: Device 9 failed on PoE module.\n",
            b"\n\rUnknown asynchronous warning\n",
        ):
            with self.subTest(suffix=suffix), self.assertRaises(capture.Rejected):
                capture.version_progress(VERSION_BYTES + suffix, 0)
        retained_prefix = b"^C\r\n\rheadwater#"
        self.assertEqual(len(retained_prefix), 15)
        self.assertEqual(
            capture.version_progress((retained_prefix + warm_reload_footer)[15:], 0),
            "complete",
        )
        for raw in (
            warm_reload_footer.replace(
                b'reloaded=by "reload"', b'reloaded=by "reload" extra'
            ),
            VERSION_BYTES.replace(
                b"The system",
                capture.POE_ROWS[0].encode() + b"\nshow version\nThe system",
            ),
        ):
            with self.assertRaises(capture.Rejected):
                capture.version_progress(raw, 0)
        with self.assertRaises(capture.Rejected):
            capture.version_progress(b"show version\nshow version\n" + capture.PAGER, 0)
        for prefix in (
            b"Password:\n",
            b"Invalid input\n",
            b"wrong echo\n",
            b"show version\n\x1b",
        ):
            with self.assertRaises(capture.Rejected):
                capture.version_progress(prefix + capture.PAGER, 0)
        for diagnostic in (
            b"PoE Info: mutated",
            b"PoE Error: partial",
            b"Resetting module mutated",
            b"headwater>",
            b"headwater(config)#",
        ):
            raw = VERSION_BYTES.replace(b"The system", diagnostic + b"\nThe system")
            with self.assertRaises(capture.Rejected):
                capture.version_progress(raw, 0)
        erased = capture.PAGER + b"\x08 \x08" * len(capture.PAGER)
        with self.assertRaises(capture.Rejected):
            capture.version_progress(b"show version\n" + erased * 5, 5)
        for row in capture.POE_ROWS:
            raw = VERSION_BYTES[:-10] + capture.PAGER + row.encode() + b"\n\r"
            self.assertEqual(capture.version_progress(raw, 0), "page")
            for separator in (b"\r\n", b"\n\r", b"\n", b"\r"):
                separated = (
                    VERSION_BYTES[:-10]
                    + capture.PAGER
                    + separator
                    + row.encode()
                    + b"\n\r"
                )
                self.assertEqual(capture.version_progress(separated, 0), "page")
            self.assertEqual(capture.version_progress(raw[:-2], 0), "wait")
        self.assertEqual(
            capture.version_progress(
                VERSION_BYTES[:-10] + capture.PAGER + b"PoE Info: mutated\n\r", 0
            ),
            "wait",
        )
        erasure = b"\x08 \x08" * len(capture.PAGER)
        for length in range(1, len(erasure)):
            self.assertEqual(
                capture.version_progress(
                    VERSION_BYTES[:-10] + capture.PAGER + erasure[:length], 1
                ),
                "wait",
            )
        for length in range(1, len(capture.PAGER)):
            self.assertEqual(
                capture.version_progress(
                    VERSION_BYTES[:-10] + capture.PAGER[:length], 0
                ),
                "wait",
            )
        self.assertEqual(
            capture.version_progress(VERSION_BYTES[:-10] + capture.PAGER, 0), "page"
        )
        self.assertEqual(
            capture.version_progress(VERSION_BYTES[:-10] + capture.PAGER, 1), "wait"
        )

    def test_probe_once_after_owned_logging_and_no_retry_on_failure(self):
        for failure in (None, "probe", "before"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                backend = Backend()
                backend.fail_on = failure
                result = capture.lifecycle(
                    backend, Path(temp), duration=0.01, probe=True
                )
                self.assertEqual(
                    backend.queries.count("probe"), 0 if failure == "before" else 1
                )
                if failure != "before":
                    self.assertEqual(backend.queries[:3], ["template", "on", "probe"])
                self.assertFalse(result["cancellation_verified"])
                self.assertFalse(result["prompt_freshness_verified"])
                self.assertFalse(result["serial_control_verified"])
                if failure:
                    self.assertFalse(result["capture_succeeded"])

    def test_probe_deadline_interruption_and_unowned_logger_send_no_input(self):
        for fault in ("deadline", "interrupted", "other-file", "drift"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                backend = Backend()
                backend.other_file = fault == "other-file"
                backend.drift = fault == "drift"
                result = capture.lifecycle(
                    backend,
                    Path(temp),
                    lambda: fault == "interrupted",
                    duration=0 if fault == "deadline" else 0.01,
                    probe=True,
                )
                self.assertNotIn("probe", backend.queries)
                self.assertFalse(result["capture_succeeded"])

    def test_last_preinput_guard_refuses_lost_logger_and_interruption(self):
        for fault in ("logger", "interrupted"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temp:
                backend = Backend()
                original = backend.state
                calls = [0]

                def state():
                    calls[0] += 1
                    if calls[0] == 5 and fault == "logger":
                        backend.current["logging"] = False
                        backend.current["fds"].pop("5", None)
                    return original()

                backend.state = state
                result = capture.lifecycle(
                    backend,
                    Path(temp),
                    lambda: fault == "interrupted" and calls[0] >= 5,
                    duration=0.01,
                    probe=True,
                )
                self.assertNotIn("probe", backend.queries)
                self.assertFalse(result["capture_succeeded"])

    def test_prompt_suffix_is_only_observation(self):
        cases = {
            b"headwater#": "privileged-prompt",
            b"headwater>": "unprivileged-prompt",
            b"Username:": "login-prompt",
            b"Password:": "password-prompt",
            b"headwater#partial": "unknown",
            b"headwater#\r": "unknown",
            b"headwater#\n": "unknown",
            b"\xff": "unknown",
        }
        for raw, expected in cases.items():
            self.assertEqual(capture.classify_prompt(raw), expected)

    def test_controller_probe_payload_exact_single_control_byte(self):
        controller = object.__new__(capture.Controller)
        controller.owner = types.SimpleNamespace(EXE="/usr/bin/screen-5.0.2")
        controller.queries = []
        with patch.object(
            capture.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, b"", b""),
        ) as run:
            controller.command("probe")
        self.assertEqual(run.call_args.args[0][-3:], ["-X", "stuff", "\x03"])
        for op, payload in (
            ("version", "show version\r"),
            ("page", " "),
            ("running", "show running-config\r"),
            ("startup", "show configuration\r"),
        ):
            with patch.object(
                capture.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, b"", b""),
            ) as run:
                controller.command(op)
            self.assertEqual(run.call_args.args[0][-3:], ["-X", "stuff", payload])

    def test_complete_info_parser_rejects_wrong_title_flags_and_controls(self):
        raw = f"(1,24)/(80,24)+100 +flow {{RTS (!CTS) DTR !DSR (!CD)}} 0({capture.TITLE})\n".encode()
        self.assertFalse(capture.parse_info(raw))
        self.assertTrue(capture.parse_info(raw.replace(b"+flow ", b"+flow log ")))
        self.assertFalse(capture.parse_info(raw.replace(b"+flow", b"+(+)flow")))
        self.assertTrue(capture.parse_info(raw.replace(b"+flow ", b"+(+)flow log ")))
        for bad in (
            raw[:-5],
            raw + b"error",
            raw.replace(b"+flow", b"-flow"),
            raw.replace(b"0(", b"1("),
            raw.replace(b"(1,24)", b"(82,24)"),
            raw.replace(b"(1,24)", b"(81,25)"),
            raw.replace(capture.TITLE.encode(), capture.TITLE.encode() + b" log"),
            raw + b"\x00",
            raw * 30,
        ):
            with self.subTest(raw=bad), self.assertRaises(capture.Rejected):
                capture.parse_info(bad)

    def test_info_delayed_wrap_width_plus_one_preserves_logging_state(self):
        raw = f"(81,24)/(80,24)+100 +flow log {{RTS (!CTS) DTR !DSR (!CD)}} 0({capture.TITLE})".encode()
        self.assertTrue(capture.parse_info(raw))
        self.assertFalse(capture.parse_info(raw.replace(b"+flow log ", b"+flow ")))
        for bad in (
            raw.replace(b"(81,24)", b"(82,24)"),
            raw.replace(b"/(80,24)", b"/(81,24)"),
            raw.replace(b"(81,24)", b"(81,25)"),
        ):
            with self.subTest(raw=bad), self.assertRaises(capture.Rejected):
                capture.parse_info(bad)

    def test_success_private_full_bytes_and_false_claims(self):
        backend = Backend()
        evidence = self.run_capture(backend)
        self.assertEqual(backend.queries, ["template", "on", "off"])
        self.assertTrue(evidence["capture_succeeded"])
        self.assertTrue(evidence["cleanup_complete"])
        self.assertEqual(base64.b64decode(evidence["log_base64"]), backend.payload)
        self.assertEqual(
            evidence["log_sha256"], hashlib.sha256(backend.payload).hexdigest()
        )
        for key in (
            "prior_template_restored",
            "prior_template_observed",
            "raw_uart_byte_fidelity_verified",
            "command_stream_complete",
            "serial_control_verified",
            "restore_verified",
            "task_complete",
            "atomic_state_ownership_verified",
        ):
            self.assertFalse(evidence[key], key)
        self.assertEqual(
            stat.S_IMODE((self.runtime / "evidence.json").stat().st_mode), 0o600
        )
        self.assertTrue((self.runtime / "window-output.log").exists())

    def test_initial_logging_or_extra_fd_blocks_all_mutations(self):
        for changed in ("logging", "extra", "kind", "target"):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as temp:
                runtime = Path(temp)
                runtime.chmod(0o700)
                backend = Backend()
                if changed == "logging":
                    backend.current["logging"] = True
                elif changed == "extra":
                    backend.current["fds"]["9"] = ("/other", 1, 4, stat.S_IFREG)
                elif changed == "kind":
                    backend.current["fds"]["5"] = ("/run/utmp", 1, 15, stat.S_IFIFO)
                else:
                    backend.current["fds"]["6"] = ("/dev/ttyUSB1", 1, 16, stat.S_IFCHR)
                result = capture.lifecycle(backend, runtime, duration=0)
                self.assertFalse(result["capture_succeeded"])
                self.assertEqual(backend.queries, [])

    def test_uncertain_log_on_is_stopped_only_for_owned_fd(self):
        for failure in ("before", "after", "other"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                runtime = Path(temp)
                runtime.chmod(0o700)
                backend = Backend()
                backend.fail_on = "before" if failure == "before" else "after"
                backend.other_file = failure == "other"
                result = capture.lifecycle(backend, runtime, duration=0)
                self.assertFalse(result["capture_succeeded"])
                self.assertEqual("off" in backend.queries, failure == "after")
                self.assertEqual(result["cleanup_complete"], failure != "other")
                self.assertTrue((runtime / "evidence.json").exists())

    def test_interruption_and_off_failure_receipts(self):
        backend = Backend()
        result = self.run_capture(backend, lambda: "on" in backend.queries)
        self.assertFalse(result["capture_succeeded"])
        self.assertTrue(result["cleanup_complete"])
        self.assertIn("off", backend.queries)
        (self.runtime / "evidence.json").unlink()
        (self.runtime / "window-output.log").unlink()
        backend = Backend()
        backend.fail_off = True
        result = self.run_capture(backend)
        self.assertFalse(result["capture_succeeded"])
        self.assertFalse(result["cleanup_complete"])
        self.assertTrue(backend.current["logging"])
        self.assertIn("cleanup_failure", result)

    def test_cap_and_owner_drift_fail_closed(self):
        for drift in (False, True):
            with self.subTest(drift=drift), tempfile.TemporaryDirectory() as temp:
                runtime = Path(temp)
                runtime.chmod(0o700)
                backend = Backend()
                backend.payload = b"x" * (capture.MAX_BYTES + 1)
                backend.drift = drift
                result = capture.lifecycle(backend, runtime, duration=0)
                self.assertFalse(result["capture_succeeded"])
                self.assertNotIn("log_base64", result)
                self.assertEqual("off" in backend.queries, not drift)

    def test_owned_path_links_and_replacement_rejected(self):
        path = self.runtime / "window-output.log"
        path.symlink_to("/dev/null")
        with self.assertRaises(FileExistsError):
            capture.OwnedFile(self.runtime)
        path.unlink()
        owned = capture.OwnedFile(self.runtime)
        os.link(path, self.runtime / "extra-link")
        with self.assertRaises(capture.Rejected):
            owned.verify()
        (self.runtime / "extra-link").unlink()
        path.rename(self.runtime / "original")
        path.write_bytes(b"replacement")
        path.chmod(0o600)
        with self.assertRaises(capture.Rejected):
            owned.read()

    def test_fixed_shell_free_wire_and_source_rejection(self):
        controller = object.__new__(capture.Controller)
        controller.owner = type("Owner", (), {"EXE": "/fixed/screen"})()
        controller.queries = []
        owned = capture.OwnedFile(self.runtime)
        with patch.object(
            capture.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0, b"", b""),
        ) as run:
            for op, path in (
                ("info", None),
                ("template", owned),
                ("on", None),
                ("off", None),
            ):
                controller.command(op, path)
            self.assertEqual(
                [call.args[0] for call in run.call_args_list],
                [
                    ["/fixed/screen", "-S", capture.SESSION, "-p", "0", "-Q", "info"],
                    [
                        "/fixed/screen",
                        "-S",
                        capture.SESSION,
                        "-p",
                        "0",
                        "-X",
                        "logfile",
                        str(owned.path),
                    ],
                    [
                        "/fixed/screen",
                        "-S",
                        capture.SESSION,
                        "-p",
                        "0",
                        "-X",
                        "log",
                        "on",
                    ],
                    [
                        "/fixed/screen",
                        "-S",
                        capture.SESSION,
                        "-p",
                        "0",
                        "-X",
                        "log",
                        "off",
                    ],
                ],
            )
            for call in run.call_args_list:
                self.assertFalse(call.kwargs["shell"])
                self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            for op in ("stuff", "attach", "detach", "log", "on\n", "reload"):
                with self.assertRaises(capture.Rejected):
                    controller.command(op)
            self.assertEqual(run.call_count, 4)
        with (
            patch.object(capture, "digest", return_value="bad"),
            patch.object(capture.subprocess, "run") as run,
        ):
            with self.assertRaises(capture.Rejected):
                capture.owner_module()
            run.assert_not_called()

    def test_timeout_attempt_preserves_private_partial_output(self):
        controller = object.__new__(capture.Controller)
        controller.owner = type("Owner", (), {"EXE": "/fixed/screen"})()
        controller.queries = []
        error = subprocess.TimeoutExpired(
            ["screen"], 2, output=b"partial", stderr=b"denied"
        )
        with patch.object(capture.subprocess, "run", side_effect=error):
            with self.assertRaises(subprocess.TimeoutExpired):
                controller.command("on")
        self.assertEqual(controller.queries[0]["outcome"], "TimeoutExpired")
        self.assertEqual(controller.queries[0]["operation"], "on")
        self.assertEqual(
            base64.b64decode(controller.queries[0]["stdout_base64"]), b"partial"
        )
        self.assertEqual(
            base64.b64decode(controller.queries[0]["stderr_base64"]), b"denied"
        )
        self.assertEqual(controller.queries[0]["argv"][-3:], ["-X", "log", "on"])

    def test_pending_and_lock_reject_before_controller(self):
        pending = self.runtime / "pending.json"
        lock = self.runtime / "capture.lock"
        pending.write_text("unresolved")
        pending.chmod(0o600)
        with (
            patch.object(capture, "PENDING_PATH", pending),
            patch.object(capture, "LOCK_PATH", lock),
            patch.object(capture, "Controller") as controller,
        ):
            with self.assertRaises(capture.Rejected):
                capture.launch_capture()
            controller.assert_not_called()
        # The production lock rejects non-root files on this offline user; exercise
        # pending rejection independently under a stat facade with preserved inode.
        info = lock.stat()
        replacement = type(
            "Info",
            (),
            {
                "st_mode": info.st_mode,
                "st_uid": 0,
                "st_nlink": 1,
                "st_dev": info.st_dev,
                "st_ino": info.st_ino,
            },
        )()
        with (
            patch.object(capture, "PENDING_PATH", pending),
            patch.object(capture, "LOCK_PATH", lock),
            patch.object(capture.os, "fstat", return_value=replacement),
        ):
            with self.assertRaisesRegex(capture.Rejected, "pending SCREEN capture"):
                capture.capture_lock()
        pending.unlink()
        fd = os.open(lock, os.O_RDWR)
        try:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (
                patch.object(capture, "PENDING_PATH", pending),
                patch.object(capture, "LOCK_PATH", lock),
                patch.object(capture.os, "fstat", return_value=replacement),
            ):
                with self.assertRaises(BlockingIOError):
                    capture.capture_lock()
        finally:
            os.close(fd)

    def test_early_interruption_sends_no_mutations(self):
        backend = Backend()
        result = self.run_capture(backend, lambda: True)
        self.assertFalse(result["capture_succeeded"])
        self.assertTrue(result["cleanup_complete"])
        self.assertFalse(result["logfile_adoption_verified"])
        self.assertEqual(backend.queries, [])

    def test_cli_reports_pending_runner_failure_as_failure(self):
        result = {
            "operation_complete": False,
            "capture_succeeded": True,
            "cleanup_complete": True,
            "pending_retained": True,
        }
        with (
            patch.object(sys, "argv", [str(PATH), "--capture"]),
            patch.object(capture, "launch_capture", return_value=result),
            patch("builtins.print"),
        ):
            self.assertEqual(capture.main(), 2)

    def test_log_open_failure_without_fd_is_not_capture_success(self):
        backend = Backend()
        original = backend.command

        def command(operation, path=None):
            if operation == "on":
                backend.queries.append(operation)
            else:
                original(operation, path)

        with patch.object(backend, "command", side_effect=command):
            result = self.run_capture(backend)
        self.assertFalse(result["capture_succeeded"])
        self.assertTrue(result["cleanup_complete"])
        self.assertEqual(backend.queries, ["template", "on"])

    def test_failed_receipt_has_private_runtime(self):
        with patch.object(capture, "private_json", side_effect=OSError("disk")):
            with self.assertRaisesRegex(
                capture.Rejected, "receipt_written=false.*private runtime"
            ):
                self.run_capture(Backend())

    def test_cli_rejects_arbitrary_arguments_before_calls(self):
        for args in (
            [],
            ["--capture", "--session", "other"],
            ["--check", "--capture"],
            ["--duration", "30"],
        ):
            with (
                self.subTest(args=args),
                patch.object(sys, "argv", [str(PATH), *args]),
                patch.object(capture, "Controller") as controller,
            ):
                with self.assertRaises(SystemExit) as error:
                    capture.main()
                self.assertEqual(error.exception.code, 2)
                controller.assert_not_called()

    def test_launcher_timeout_returns_one_receipt_with_retained_handle(self):
        def fixture_lock():
            return os.open(
                self.runtime / "fixture.lock",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )

        pending = self.runtime / "pending.json"
        with (
            patch.object(capture, "capture_lock", fixture_lock),
            patch.object(capture.tempfile, "mkdtemp", return_value=str(self.runtime)),
            patch.object(capture, "PENDING_PATH", pending),
            patch.object(capture.os, "fork", return_value=8888),
            patch.object(capture.time, "monotonic", side_effect=[0, 26]),
            patch.object(capture, "Controller") as controller,
        ):
            result = capture.launch_capture()
            controller.assert_not_called()
        self.assertFalse(result["operation_complete"])
        self.assertFalse(result["runner_terminal"])
        self.assertTrue(result["pending_retained"])
        self.assertEqual(result["runner_pid"], 8888)
        self.assertEqual(result["private_runtime"], str(self.runtime))
        with (
            patch.object(sys, "argv", [str(PATH), "--capture"]),
            patch.object(capture, "launch_capture", return_value=result),
            patch("builtins.print") as printer,
        ):
            self.assertEqual(capture.main(), 2)
            printer.assert_called_once()
            import json

            self.assertEqual(json.loads(printer.call_args.args[0]), result)

    def test_pending_clear_failure_is_not_overall_success(self):
        def fixture_lock():
            return os.open(
                self.runtime / "fixture.lock",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )

        pending = self.runtime / "pending.json"
        with (
            patch.object(capture, "capture_lock", fixture_lock),
            patch.object(capture.tempfile, "mkdtemp", return_value=str(self.runtime)),
            patch.object(capture, "Controller", Backend),
            patch.object(capture, "DURATION", 0),
            patch.object(capture, "PENDING_PATH", pending),
            patch.object(
                capture, "clear_pending", side_effect=capture.Rejected("changed marker")
            ),
        ):
            result = capture.launch_capture()
        self.assertTrue(result["capture_succeeded"])
        self.assertTrue(result["cleanup_complete"])
        self.assertFalse(result["operation_complete"])
        self.assertTrue(result["pending_retained"])
        self.assertNotEqual(result["runner_exit_status"], 0)
        self.assertTrue(pending.exists())
        self.assertTrue((self.runtime / "runner-failure.json").exists())

    def test_detached_local_deadline_survives_launcher_loss(self):
        lock_path = self.runtime / "fixture.lock"

        def fixture_lock():
            return os.open(lock_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)

        # Linux prctl.h PR_{SET,GET}_CHILD_SUBREAPER: adopt only this
        # deliberately orphaned fixture runner, including under container PID1.
        libc = ctypes.CDLL(None, use_errno=True)
        previous = ctypes.c_int()
        self.assertEqual(
            libc.prctl(ctypes.c_int(37), ctypes.byref(previous), 0, 0, 0), 0
        )
        self.assertEqual(libc.prctl(ctypes.c_int(36), ctypes.c_ulong(1), 0, 0, 0), 0)
        runner_pid = None
        launcher = os.fork()
        if launcher == 0:
            with (
                patch.object(capture, "capture_lock", fixture_lock),
                patch.object(
                    capture.tempfile, "mkdtemp", return_value=str(self.runtime)
                ),
                patch.object(capture, "Controller", Backend),
                patch.object(capture, "DURATION", 0.2),
                patch.object(capture, "PENDING_PATH", self.runtime / "pending.json"),
                patch.object(
                    capture,
                    "clear_pending",
                    lambda identity: (self.runtime / "pending.json").unlink(),
                ),
            ):
                capture.launch_capture()
            os._exit(0)
        try:
            deadline = time.monotonic() + 3
            runner_path = self.runtime / "runner.json"
            while not runner_path.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(runner_path.exists())
            os.kill(launcher, signal.SIGTERM)
            os.waitpid(launcher, 0)
            launcher = None
            receipt = self.runtime / "evidence.json"
            while not receipt.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(receipt.exists())
            import json

            runner = json.loads(runner_path.read_text())
            runner_pid = runner["pid"]
            self.assertEqual(capture.process_starttime(runner_pid), runner["starttime"])
            waited = 0
            while not waited and time.monotonic() < deadline:
                waited, status = os.waitpid(runner_pid, os.WNOHANG)
                if not waited:
                    time.sleep(0.01)
            self.assertEqual(waited, runner_pid)
            self.assertEqual(status, 0)
            runner_pid = None
            # Child exit proves the exclusive receipt write and fsync completed.
            result = json.loads(receipt.read_text())
            self.assertTrue(result["capture_succeeded"])
            self.assertTrue(result["cleanup_complete"])
            self.assertEqual(result["queries"], ["template", "on", "off"])
            self.assertFalse(Path(f"/proc/{runner['pid']}").exists())
        finally:
            if launcher is not None:
                os.kill(launcher, signal.SIGTERM)
                os.waitpid(launcher, 0)
            if runner_pid is not None:
                os.waitpid(runner_pid, 0)
            self.assertEqual(
                libc.prctl(ctypes.c_int(36), ctypes.c_ulong(previous.value), 0, 0, 0), 0
            )


class RealFixtureTests(unittest.TestCase):
    def test_owned_screen_logs_all_bytes_without_attachment(self):
        archive = (
            PATH.parents[2]
            / "inventory/local/screen-logfile-rehearsal-2026-10-09/screen-5.0.2.bin"
        )
        if not archive.exists():
            self.skipTest("private offline upstream binary is unavailable")
        expected = "d558e331e0a2f65097c0e282ae7e472b7162f80d5c4bf6ab46b8e7836ca67b3d"
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), expected)
        with tempfile.TemporaryDirectory(prefix="screen-capture-fixture-") as temp:
            runtime = Path(temp)
            runtime.chmod(0o700)
            binary = runtime / "screen"
            shutil.copyfile(archive, binary)
            binary.chmod(0o700)
            sessions = runtime / "sockets"
            sessions.mkdir(mode=0o700)
            config = runtime / "screenrc"
            config.write_text("autodetach off\nlogtstamp off\ndefscrollback 100\n")
            config.chmod(0o600)
            try:
                version = subprocess.run(
                    [str(binary), "--version"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=2,
                    check=False,
                )
            except OSError:
                self.skipTest(
                    "archived offline binary cannot execute in this environment"
                )
            self.assertEqual(version.returncode, 0)
            self.assertIn(b"5.0.2", version.stdout)
            trigger = runtime / "trigger"
            childpid = runtime / "child-pid"
            child = (
                "import os,time,tty,pathlib; tty.setraw(0); "
                f"pathlib.Path({str(childpid)!r}).write_text(str(os.getpid())); "
                f"p=pathlib.Path({str(trigger)!r}); "
                "exec('while not p.exists(): time.sleep(.01)'); "
                "os.write(1,bytes(range(256))); time.sleep(30)"
            )
            env = {"SCREENDIR": str(sessions), "TERM": "xterm", "PATH": "/usr/bin:/bin"}
            backend = subprocess.Popen(
                [
                    str(binary),
                    "-D",
                    "-m",
                    "-S",
                    "fixture",
                    "-c",
                    str(config),
                    sys.executable,
                    "-c",
                    child,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            child_identity = None
            try:
                deadline = time.monotonic() + 5
                while not childpid.exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(childpid.exists())
                pid = int(childpid.read_text())
                child_identity = (pid, capture.process_starttime(pid))
                candidates = list(sessions.iterdir())
                self.assertEqual(len(candidates), 1)
                session = candidates[0].name
                self.assertEqual(stat.S_IMODE(candidates[0].stat().st_mode), 0o600)

                class FixtureBackend(Backend):
                    def state(inner):
                        result = baseline()
                        response = inner.query(["-Q", "info"])
                        self.assertRegex(
                            response.decode(),
                            r"^\(\d+,\d+\)/\(80,24\)\+100 .* 0\(.*\)\n?$",
                        )
                        flags = response.decode().split(" 0(", 1)[0]
                        result["logging"] = bool(re.search(r"(?:^| )log(?: |$)", flags))
                        if inner.path is not None:
                            for entry in Path(f"/proc/{backend.pid}/fd").iterdir():
                                info = entry.stat()
                                if (info.st_dev, info.st_ino) == inner.path.identity:
                                    result["fds"]["5"] = (
                                        str(inner.path.path),
                                        info.st_dev,
                                        info.st_ino,
                                        stat.S_IFREG,
                                    )
                        return result

                    def query(inner, args):
                        proc = subprocess.run(
                            [str(binary), "-S", session, "-p", "0", *args],
                            env=env,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            check=True,
                            timeout=2,
                            shell=False,
                        )
                        self.assertEqual(proc.stderr, b"")
                        return proc.stdout

                    def command(inner, operation, path=None):
                        inner.queries.append(operation)
                        if operation == "template":
                            inner.path = path
                            inner.query(["-X", "logfile", str(path.path)])
                        elif operation in ("on", "off"):
                            inner.query(["-X", "log", operation])
                            if operation == "on":
                                trigger.touch()
                        else:
                            raise AssertionError(operation)

                controller = FixtureBackend()
                result = capture.lifecycle(controller, runtime, duration=0.3)
                self.assertTrue(result["capture_succeeded"], result)
                self.assertTrue(result["cleanup_complete"])
                self.assertEqual(
                    base64.b64decode(result["log_base64"]), bytes(range(256))
                )
                self.assertEqual(capture.process_starttime(pid), child_identity[1])
                self.assertIsNone(backend.poll())
                self.assertEqual(stat.S_IMODE(candidates[0].stat().st_mode), 0o600)
            finally:
                backend.terminate()
                backend.wait(timeout=3)
                if backend.stderr is not None:
                    backend.stderr.close()
                if child_identity is not None:
                    pid, started = child_identity
                    try:
                        if capture.process_starttime(pid) == started:
                            os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    except FileNotFoundError:
                        pass


if __name__ == "__main__":
    unittest.main()
