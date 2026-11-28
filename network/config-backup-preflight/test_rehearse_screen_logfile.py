"""Offline owned SCREEN lifecycle boundaries and optional real synthetic fixture."""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "logfile_rehearsal", Path(__file__).with_name("rehearse-screen-logfile.py")
)
assert SPEC is not None and SPEC.loader is not None
rehearsal = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rehearsal)


class RehearsalTests(unittest.TestCase):
    def test_long_template_truncation_or_changed_getter_rejected(self):
        expected = "logfile is '" + "/owned/" * 20 + "nondefault-%n.log'"
        self.assertGreater(len(expected), 80)
        rehearsal.verify_getter(expected, expected)
        for actual in (
            expected[:80],
            "logfile is 'screenlog.%n'",
            "",
            expected + "unexpected",
        ):
            with self.subTest(actual=actual), self.assertRaises(rehearsal.Rejected):
                rehearsal.verify_getter(actual, expected)

    def test_exact_command_routing_through_owned_slave_no_terminal_bytes(self):
        env = {"SCREENDIR": "/owned/sockets"}
        for action, fixed in (
            ("getter", ("-X", "logfile")),
            ("lastmsg", ("-Q", "lastmsg")),
            ("detach", ("-X", "detach")),
        ):
            guard = Mock()
            with (
                patch.object(
                    rehearsal.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], 0, b"result\n", b""),
                ) as run,
                patch.object(rehearsal.os, "write") as write,
            ):
                self.assertEqual(
                    rehearsal.display_command(
                        Path("/owned/screen"), "123.fixture", env, 21, action, guard
                    ),
                    "result",
                )
            self.assertEqual(
                run.call_args.args[0], ["/owned/screen", "-S", "123.fixture", *fixed]
            )
            self.assertEqual(run.call_args.kwargs["stdin"], 21)
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertEqual(guard.call_count, 1 if action == "detach" else 2)
            write.assert_not_called()

    def test_unsupported_commands_or_failed_guard_never_dispatch(self):
        with patch.object(rehearsal.subprocess, "run") as run:
            for action in ("stuff", "logfile flush", "log on", "quit", "kill"):
                with self.subTest(action=action), self.assertRaises(rehearsal.Rejected):
                    rehearsal.display_command(
                        Path("/screen"), "123.fixture", {}, 21, action, Mock()
                    )
            with self.assertRaises(rehearsal.Rejected):
                rehearsal.display_command(
                    Path("/screen"),
                    "123.fixture",
                    {},
                    21,
                    "getter",
                    Mock(side_effect=rehearsal.Rejected("display gone")),
                )
            run.assert_not_called()

    def test_disappearing_display_after_command_fails_postcondition(self):
        guard = Mock(side_effect=[None, rehearsal.Rejected("display gone")])
        with (
            patch.object(
                rehearsal.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, b"", b""),
            ) as run,
            self.assertRaises(rehearsal.Rejected),
        ):
            rehearsal.display_command(
                Path("/screen"), "123.fixture", {}, 21, "getter", guard
            )
        run.assert_called_once()

    def test_display_guard_rejects_process_or_pty_reuse(self):
        expected = (100, "/screen", 1)
        for actual, tty, remote in (
            (expected, "/dev/pts/2", "/dev/pts/1"),
            ((101, "/screen", 1), "/dev/pts/1", "/dev/pts/1"),
            (expected, "/dev/pts/1", "/dev/pts/2"),
        ):
            with (
                self.subTest(actual=actual, tty=tty, remote=remote),
                patch.object(rehearsal, "process_identity", return_value=actual),
                patch.object(rehearsal.os, "ttyname", return_value=tty),
                patch.object(rehearsal.os, "readlink", return_value=remote),
                self.assertRaises(rehearsal.Rejected),
            ):
                rehearsal.display_guard(
                    types.SimpleNamespace(pid=123, poll=lambda: None),
                    expected,
                    21,
                    "/dev/pts/1",
                    Mock(),
                )

    def test_bounded_wait_and_private_receipt_reject_symlink(self):
        with (
            patch.object(rehearsal.time, "monotonic", side_effect=[0, 1, 6]),
            patch.object(rehearsal.time, "sleep"),
            self.assertRaises(rehearsal.Rejected),
        ):
            rehearsal.wait_for(lambda: False)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            receipt = root / "receipt.json"
            rehearsal.private_json(receipt, {"synthetic": True})
            self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
            link = root / "link.json"
            link.symlink_to(receipt)
            with self.assertRaises(OSError):
                rehearsal.private_json(link, {})
            self.assertEqual(json.loads(receipt.read_text()), {"synthetic": True})

    def test_wrong_screen_version_cannot_create_or_attach_fixture(self):
        with (
            patch.object(
                rehearsal.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    [], 0, b"Screen version 5.0.1\n", b""
                ),
            ),
            patch.object(rehearsal.tempfile, "mkdtemp") as mkdir,
            patch.object(rehearsal.subprocess, "Popen") as popen,
            self.assertRaises(rehearsal.Rejected),
        ):
            rehearsal.rehearse(Path(__file__))
        mkdir.assert_not_called()
        popen.assert_not_called()

    def test_cleanup_stream_error_preserves_failure_receipt(self):
        backend = Mock(pid=999999999)
        backend.poll.return_value = 1
        backend.stderr.close.side_effect = OSError("close failure")
        with tempfile.TemporaryDirectory() as folder:
            with (
                patch.object(Path, "home", return_value=Path(folder)),
                patch.object(
                    rehearsal.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(
                        [], 0, b"Screen version 5.0.2 (fixture)\n", b""
                    ),
                ),
                patch.object(rehearsal.subprocess, "Popen", return_value=backend),
                self.assertRaises(rehearsal.Rejected),
            ):
                rehearsal.rehearse(Path(__file__))
            receipts = list(Path(folder).glob(".cache/agent-scratch/*/evidence.json"))
            self.assertEqual(len(receipts), 1)
            evidence = json.loads(receipts[0].read_text())
            self.assertFalse(evidence["passed"])
            self.assertFalse(evidence["cleanup_complete"])
            self.assertIn("stderr:OSError", evidence["cleanup_errors"])
            self.assertTrue(evidence["backend_absent_after_cleanup"])

    def test_receipt_write_failure_reports_owned_runtime(self):
        backend = Mock(pid=999999999)
        backend.poll.return_value = 1

        def bounded_fixture_wait(predicate, timeout=5):
            value = predicate()
            if not value:
                raise rehearsal.Rejected("startup failure")
            return value

        with tempfile.TemporaryDirectory() as folder:
            with (
                patch.object(Path, "home", return_value=Path(folder)),
                patch.object(
                    rehearsal.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess(
                        [], 0, b"Screen version 5.0.2 (fixture)\n", b""
                    ),
                ),
                patch.object(rehearsal.subprocess, "Popen", return_value=backend),
                patch.object(rehearsal, "wait_for", side_effect=bounded_fixture_wait),
                patch.object(
                    rehearsal, "private_json", side_effect=OSError("receipt failed")
                ),
                self.assertRaisesRegex(
                    rehearsal.Rejected, "receipt_written=false; private runtime:"
                ) as error,
            ):
                rehearsal.rehearse(Path(__file__))
            runtime = str(error.exception).split("private runtime: ", 1)[1]
            self.assertTrue(Path(runtime).is_dir())
            self.assertTrue(Path(runtime).is_relative_to(Path(folder)))

    @unittest.skipUnless(
        os.environ.get("SCREEN_REHEARSAL_BINARY"),
        "exact built 5.0.2 supplied only for host offline integration",
    )
    def test_actual_owned_synthetic_lifecycle_and_failure_fd_cleanup_receipt(self):
        binary = Path(os.environ["SCREEN_REHEARSAL_BINARY"])
        result = rehearsal.rehearse(binary)
        runtime = Path(result["private_runtime"])
        evidence = json.loads((runtime / "evidence.json").read_text())
        self.assertTrue(evidence["getter_before_detach"])
        self.assertTrue(evidence["geometry_preserved"])
        self.assertTrue(evidence["nonserial_child_survived_normal_detach"])
        self.assertTrue(evidence["cleanup_complete"])
        self.assertTrue(evidence["runtime_retained"])
        self.assertIn("private artifacts retained", evidence["cleanup_scope"])
        self.assertEqual(evidence["logfile_before"], evidence["logfile_after"])
        for key in (
            "backend_absent_after_cleanup",
            "attachment_absent_after_cleanup",
            "child_absent_after_cleanup",
        ):
            self.assertTrue(evidence[key])
        for key in (
            "installed_pikvm_custom_build_equivalent",
            "physical_serial_control_verified",
            "restore_verified",
            "existing_session_attachment_admitted",
            "atomic_display_routing_proven",
        ):
            self.assertFalse(evidence[key])
        real_close = rehearsal.os.close

        def close_then_error(fd):
            real_close(fd)
            raise OSError("injected after closing owned fd")

        before = set(
            (Path.home() / ".cache/agent-scratch").glob(
                "screen-logfile-fixture-*/evidence.json"
            )
        )
        with (
            patch.object(
                rehearsal,
                "display_command",
                side_effect=rehearsal.Rejected("injected getter failure"),
            ),
            patch.object(rehearsal, "close_owned_fd", side_effect=close_then_error),
            self.assertRaises(rehearsal.Rejected),
        ):
            rehearsal.rehearse(binary)
        after = set(
            (Path.home() / ".cache/agent-scratch").glob(
                "screen-logfile-fixture-*/evidence.json"
            )
        )
        created = after - before
        self.assertEqual(len(created), 1)
        failure = json.loads(created.pop().read_text())
        self.assertFalse(failure["passed"])
        self.assertFalse(failure["cleanup_complete"])
        self.assertIn("fd:OSError", failure["cleanup_errors"])
        self.assertTrue(failure["backend_absent_after_cleanup"])
        self.assertTrue(failure["child_absent_after_cleanup"])


if __name__ == "__main__":
    unittest.main()
