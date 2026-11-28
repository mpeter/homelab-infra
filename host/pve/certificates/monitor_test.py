import unittest
import ssl
import subprocess
import tempfile
from pathlib import Path
from typing import Mapping
from unittest.mock import patch

import monitor
import monitor_manage


class HealthTests(unittest.TestCase):
    def cert(self) -> dict[str, object]:
        return {
            "subjectAltName": (("DNS", monitor.NAME),),
            "notAfter": "Oct 31 00:00:00 2026 GMT",
        }

    def test_expiry_threshold_and_expired(self) -> None:
        cert = self.cert()
        expiry = ssl.cert_time_to_seconds(str(cert["notAfter"]))
        self.assertEqual(
            monitor.certificate_health(cert, expiry - 22 * 86400), "healthy"
        )
        self.assertEqual(
            monitor.certificate_health(cert, expiry - 21 * 86400), "expiry-warning"
        )
        self.assertEqual(monitor.certificate_health(cert, expiry), "expired")

    def test_wrong_extra_and_missing_san(self) -> None:
        for sans in (
            (),
            (("DNS", "wrong.example"),),
            (("DNS", monitor.NAME), ("DNS", "extra.example")),
        ):
            self.assertEqual(
                monitor.certificate_health({"subjectAltName": sans}, 0), "invalid-san"
            )

    def test_invalid_expiry(self) -> None:
        cert = self.cert()
        cert["notAfter"] = "invalid"
        self.assertEqual(monitor.certificate_health(cert, 0), "invalid-expiry")

    def test_invalid_tls_connection_is_unhealthy(self) -> None:
        with patch(
            "monitor.socket.create_connection",
            side_effect=ssl.SSLError("invalid chain"),
        ):
            self.assertEqual(monitor.served_health(0), "tls-unavailable-or-invalid")

    def test_failure_task_filter(self) -> None:
        tasks: list[Mapping[str, object]] = [
            {
                "type": "acmerenew",
                "starttime": 100,
                "status": status,
                "upid": status or "running",
            }
            for status in ("OK", "failed")
        ]
        tasks += [{"type": "backup", "starttime": 100, "status": "failed"}]
        self.assertEqual(monitor.failed_tasks(tasks, 100), ["failed"])
        self.assertEqual(monitor.failed_tasks(tasks, 101), [])

    def test_alert_recovery_and_dedup(self) -> None:
        sent: list[tuple[str, str]] = []

        def send(severity: str, message: str) -> None:
            sent.append((severity, message))

        state = monitor.transition({}, "expiry-warning", ["task1"], send)
        self.assertEqual(len(sent), 2)
        monitor.transition(state, "expiry-warning", ["task1"], send)
        self.assertEqual(len(sent), 2)
        monitor.transition(state, "healthy", [], send)
        self.assertEqual(sent[-1][0], "notice")

    def test_delivery_failure_propagates(self) -> None:
        def fail(severity: str, message: str) -> None:
            raise RuntimeError("dispatch failed")

        with self.assertRaisesRegex(RuntimeError, "dispatch failed"):
            monitor.transition({}, "expired", [], fail)


class RuntimeTests(unittest.TestCase):
    def test_actual_bus_error_log_prevents_state_acceptance(self) -> None:
        good = b"notified via target `mail-to-root`\nnotified via target `cloudflare-email`\n"
        for logs, passes in (
            (good, True),
            (good + b"could not notify via target `cloudflare-email`: failed", False),
            (b"", False),
        ):
            result = subprocess.CompletedProcess(
                [], 0, b"native-event-submitted\n", logs
            )
            with (
                patch("monitor.route_check"),
                patch("monitor.verify_capabilities"),
                patch("monitor.subprocess.run", return_value=result),
            ):
                if passes:
                    monitor.dispatch("error", "expiry-warning")
                else:
                    with self.assertRaises(ValueError):
                        monitor.dispatch("error", "expiry-warning")

    def test_task_read_rejects_truncation_and_malformed(self) -> None:
        import json

        with patch("monitor.Path.is_file", return_value=True):
            values: tuple[object, ...] = ([{}] * monitor.TASK_LIMIT, [None], {})
            for value in values:
                result = subprocess.CompletedProcess([], 0, json.dumps(value).encode())
                with (
                    patch("monitor.subprocess.run", return_value=result),
                    self.assertRaises(ValueError),
                ):
                    monitor.read_tasks(1000000)

    def test_delivery_failure_leaves_saved_state_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state_dir = Path(directory)
            state_path = state_dir / "state.json"
            state_path.write_text('{"health":"healthy","failed_tasks":[]}')
            original = state_path.read_bytes()
            with (
                patch("monitor.STATE_DIRECTORY", state_dir),
                patch("monitor.os.geteuid", return_value=0),
                patch("monitor.verify_capabilities"),
                patch("monitor.read_tasks", return_value=[]),
                patch("monitor.served_health", return_value="expired"),
                patch("monitor.dispatch", side_effect=ValueError("delivery failed")),
            ):
                with self.assertRaises(ValueError):
                    monitor.run()
            self.assertEqual(state_path.read_bytes(), original)

    def test_task_failure_still_dispatches_tls_without_advancing_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state_dir = Path(directory)
            state_path = state_dir / "state.json"
            state_path.write_text('{"health":"healthy","failed_tasks":["prior-task"]}')
            original = state_path.read_bytes()
            with (
                patch("monitor.STATE_DIRECTORY", state_dir),
                patch("monitor.os.geteuid", return_value=0),
                patch("monitor.verify_capabilities"),
                patch(
                    "monitor.read_tasks", side_effect=ValueError("archive unavailable")
                ),
                patch("monitor.served_health", return_value="expired") as tls,
                patch("monitor.dispatch") as dispatch,
            ):
                with self.assertRaisesRegex(ValueError, "archive unavailable"):
                    monitor.run()
                tls.assert_called_once()
                dispatch.assert_called_once_with(
                    "error", "Served management TLS: expired; previous: healthy"
                )
            self.assertEqual(state_path.read_bytes(), original)

    def test_owned_install_check_rollback_and_modified_file_guard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "etc/systemd/system").mkdir(parents=True)
            original_chmod = Path.chmod

            def pmxcfs_chmod(
                path: Path, mode: int, *, follow_symlinks: bool = True
            ) -> None:
                if "/etc/pve/" in str(path):
                    raise PermissionError("pmxcfs does not support chmod")
                original_chmod(path, mode, follow_symlinks=follow_symlinks)

            with (
                patch.object(Path, "chmod", pmxcfs_chmod),
                patch("monitor_manage.capabilities"),
                patch("monitor_manage.monitor.route_check"),
                patch("monitor_manage.monitor.served_health", return_value="healthy"),
                patch("monitor_manage.subprocess.run"),
            ):
                monitor_manage.manage("apply", root)
                monitor_manage.manage("check", root)
                installed = monitor_manage.rooted(
                    root, monitor_manage.LIBRARY / "monitor.py"
                )
                original = installed.read_bytes()
                installed.write_text("unrelated modified file")
                with self.assertRaises(ValueError):
                    monitor_manage.manage("rollback", root)
                self.assertEqual(installed.read_text(), "unrelated modified file")
                installed.write_bytes(original)
                monitor_manage.manage("rollback", root)
                self.assertFalse(installed.exists())

    def test_install_preserves_unowned_and_symlink_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            library = monitor_manage.rooted(root, monitor_manage.LIBRARY)
            library.mkdir(parents=True)
            with self.assertRaises(ValueError):
                monitor_manage.manage("apply", root)
            self.assertTrue(library.is_dir())


if __name__ == "__main__":
    unittest.main()
