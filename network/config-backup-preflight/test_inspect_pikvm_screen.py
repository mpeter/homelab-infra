"""Offline fixed SCREEN hardcopy custody and no-input boundaries."""

import base64
import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "screen_inspector", Path(__file__).with_name("inspect-pikvm-screen.py")
)
assert SPEC is not None and SPEC.loader is not None
screen = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(screen)
ORIGINAL_LSTAT = Path.lstat
ORIGINAL_FSTAT = os.fstat
OWNER = ((5441045, 188 * 256, 6, 707), (10, 20), (10, 30))


def root_info(info):
    return types.SimpleNamespace(
        **{
            name: getattr(info, name)
            for name in (
                "st_mode",
                "st_dev",
                "st_ino",
                "st_nlink",
                "st_size",
                "st_mtime_ns",
            )
        },
        st_uid=0,
    )


def root_lstat(path):
    return root_info(ORIGINAL_LSTAT(path))


def root_fstat(fd):
    return root_info(ORIGINAL_FSTAT(fd))


class ScreenTests(unittest.TestCase):
    def test_fixed_shellfree_hardcopy_full_bytes_owned_cleanup_false_flags(self):
        owner = screen.owner_module()
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "owned"
            private.mkdir(mode=0o700)
            data = b"old serial text\nheadwater#\n\n"

            def run(argv, **kwargs):
                self.assertEqual(
                    argv,
                    [
                        owner.EXE,
                        "-S",
                        "78187.m7-brocade-console",
                        "-p",
                        "0",
                        "-X",
                        "hardcopy",
                        "-h",
                        str(private / "hardcopy.txt"),
                    ],
                )
                self.assertFalse(kwargs["shell"])
                self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
                self.assertEqual(
                    kwargs["env"],
                    {"SCREENDIR": "/tmp/screen-root", "PATH": "/usr/bin:/bin"},
                )
                self.assertTrue(kwargs["check"])
                self.assertEqual(private.stat().st_mode & 0o777, 0o700)
                (private / "hardcopy.txt").write_bytes(data)
                return subprocess.CompletedProcess(argv, 0, b"", b"")

            with (
                patch.object(
                    screen, "session_snapshot", return_value=OWNER
                ) as snapshot,
                patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                patch.object(screen.subprocess, "run", side_effect=run) as run_mock,
                patch.object(Path, "lstat", root_lstat),
                patch.object(screen.os, "fstat", root_fstat),
                patch.object(screen.os, "write") as write,
            ):
                evidence = screen.inspect()
                run_mock.assert_called_once()
                self.assertEqual(snapshot.call_count, 2)
                write.assert_not_called()
            self.assertEqual(base64.b64decode(evidence["hardcopy_base64"]), data)
            self.assertEqual(evidence["hardcopy_utf8"], data.decode())
            self.assertEqual(evidence["displayed_last_prompt"], "headwater#")
            for key in (
                "fresh_prompt_verified",
                "liveness_verified",
                "clean_input_verified",
                "authentication_verified",
                "serial_control_verified",
                "complete_serial_stream_verified",
                "independent_rescue_verified",
                "restore_verified",
            ):
                self.assertFalse(evidence[key])
            self.assertFalse(private.exists())
            self.assertTrue(evidence["cleanup_complete"])
            self.assertIsNone(evidence["retained_directory"])
            self.assertIsNone(evidence["cleanup_warning"])

    def test_rmdir_failure_returns_capture_even_after_owned_file_unlinked(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "owned"
            private.mkdir(mode=0o700)
            data = b"retained evidence\nheadwater>\n"

            def run(*args, **kwargs):
                (private / "hardcopy.txt").write_bytes(data)

            with (
                patch.object(screen, "session_snapshot", return_value=OWNER),
                patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                patch.object(screen.subprocess, "run", side_effect=run),
                patch.object(Path, "lstat", root_lstat),
                patch.object(screen.os, "fstat", root_fstat),
                patch.object(Path, "rmdir", side_effect=OSError("cleanup failed")),
            ):
                evidence = screen.inspect()
            self.assertEqual(base64.b64decode(evidence["hardcopy_base64"]), data)
            self.assertEqual(evidence["hardcopy_utf8"], data.decode())
            self.assertFalse(evidence["cleanup_complete"])
            self.assertEqual(evidence["retained_directory"], str(private))
            self.assertEqual(evidence["cleanup_warning"], "OSError")
            self.assertTrue(private.exists())
            self.assertFalse((private / "hardcopy.txt").exists())
            self.assertFalse(evidence["complete_serial_stream_verified"])

    def test_wrong_owner_or_source_blocks_hardcopy_and_temp_creation(self):
        for gate in ("owner", "source"):
            with (
                self.subTest(gate=gate),
                patch.object(
                    screen, "session_snapshot", side_effect=screen.Rejected("owner")
                ),
                patch.object(screen.tempfile, "mkdtemp") as temp,
                patch.object(screen.subprocess, "run") as run,
            ):
                if gate == "source":
                    with (
                        patch.object(screen, "OWNER_SHA256", "0" * 64),
                        self.assertRaises(screen.Rejected),
                    ):
                        screen.inspect()
                else:
                    with self.assertRaises(screen.Rejected):
                        screen.inspect()
                run.assert_not_called()
                temp.assert_not_called()

    def test_session_requires_fixed_root_socket_and_kernel(self):
        owner = types.SimpleNamespace(
            MACHINE="aarch64",
            KERNEL="6.12.105-1-rpi",
            snapshot=Mock(return_value=OWNER[0]),
        )
        directory = types.SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o700, st_uid=0, st_dev=10, st_ino=20
        )
        socket = types.SimpleNamespace(
            st_mode=stat.S_IFSOCK | 0o600, st_uid=0, st_nlink=1, st_dev=10, st_ino=30
        )
        with (
            patch.object(screen.platform, "machine", return_value=owner.MACHINE),
            patch.object(screen.platform, "release", return_value=owner.KERNEL),
            patch.object(screen.os, "getuid", return_value=0),
            patch.object(Path, "lstat", side_effect=[directory, socket]),
        ):
            self.assertEqual(screen.session_snapshot(owner), OWNER)
        for changed in (
            types.SimpleNamespace(**{**vars(socket), "st_mode": stat.S_IFLNK}),
            types.SimpleNamespace(**{**vars(socket), "st_uid": 1000}),
            types.SimpleNamespace(**{**vars(socket), "st_nlink": 2}),
        ):
            with (
                patch.object(screen.platform, "machine", return_value=owner.MACHINE),
                patch.object(screen.platform, "release", return_value=owner.KERNEL),
                patch.object(screen.os, "getuid", return_value=0),
                patch.object(Path, "lstat", side_effect=[directory, changed]),
                self.assertRaises(screen.Rejected),
            ):
                screen.session_snapshot(owner)

    def test_symlink_hardlink_oversize_or_nonregular_retained_not_deleted(self):
        for case in ("symlink", "hardlink", "oversize", "directory"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                private = Path(folder) / "owned"
                private.mkdir(mode=0o700)
                target = Path(folder) / "target"
                target.write_bytes(b"do not delete")
                path = private / "hardcopy.txt"

                def run(*args, **kwargs):
                    if case == "symlink":
                        path.symlink_to(target)
                    elif case == "hardlink":
                        os.link(target, path)
                    elif case == "oversize":
                        path.write_bytes(b"x" * (screen.MAX_BYTES + 1))
                    else:
                        path.mkdir()

                with (
                    patch.object(screen, "session_snapshot", return_value=OWNER),
                    patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                    patch.object(screen.subprocess, "run", side_effect=run) as run_mock,
                    patch.object(Path, "lstat", root_lstat),
                    self.assertRaises(screen.Rejected),
                ):
                    screen.inspect()
                self.assertEqual(run_mock.call_count, 1)
                self.assertTrue(private.exists())
                self.assertTrue(path.exists())
                self.assertEqual(target.read_bytes(), b"do not delete")

    def test_missing_file_bounded_wait_without_second_command(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "owned"
            private.mkdir(mode=0o700)
            with (
                patch.object(screen, "session_snapshot", return_value=OWNER),
                patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                patch.object(screen.subprocess, "run") as run,
                patch.object(screen.time, "monotonic", side_effect=[0, 1, 6]),
                patch.object(screen.time, "sleep"),
                self.assertRaises(screen.Rejected),
            ):
                screen.inspect()
            run.assert_called_once()
            self.assertTrue(private.exists())

    def test_async_file_creation_read_and_partial_prompt_unproven(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "owned"
            private.mkdir(mode=0o700)
            path = private / "hardcopy.txt"
            polls = []

            def arrive(delay):
                polls.append(delay)
                if len(polls) == 1:
                    path.write_bytes(b"headwater#show running-\n")

            with (
                patch.object(screen, "session_snapshot", return_value=OWNER),
                patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                patch.object(screen.subprocess, "run") as run,
                patch.object(screen.time, "sleep", side_effect=arrive),
                patch.object(Path, "lstat", root_lstat),
                patch.object(screen.os, "fstat", root_fstat),
            ):
                evidence = screen.inspect()
            self.assertIsNone(evidence["displayed_last_prompt"])
            self.assertFalse(evidence["clean_input_verified"])
            self.assertGreaterEqual(len(polls), 2)
            run.assert_called_once()
            self.assertFalse(private.exists())

    def test_failed_command_or_changed_session_keeps_custody(self):
        for case in ("command", "session"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                private = Path(folder) / "owned"
                private.mkdir(mode=0o700)

                def run(*args, **kwargs):
                    if case == "command":
                        raise subprocess.CalledProcessError(1, args[0])
                    (private / "hardcopy.txt").write_bytes(b"headwater>\n")

                after = (OWNER[0], OWNER[1], (10, 31))
                with (
                    patch.object(
                        screen, "session_snapshot", side_effect=[OWNER, after]
                    ),
                    patch.object(screen.tempfile, "mkdtemp", return_value=str(private)),
                    patch.object(screen.subprocess, "run", side_effect=run) as run_mock,
                    patch.object(Path, "lstat", root_lstat),
                    patch.object(screen.os, "fstat", root_fstat),
                    self.assertRaises(screen.Rejected),
                ):
                    screen.inspect()
                run_mock.assert_called_once()
                self.assertTrue(private.exists())

    def test_wrong_file_owner_or_directory_custody_rejected(self):
        directory = types.SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o700, st_uid=0, st_dev=10, st_ino=20
        )
        file = types.SimpleNamespace(
            st_mode=stat.S_IFREG | 0o600, st_uid=1000, st_nlink=1, st_size=1
        )
        with (
            patch.object(Path, "lstat", side_effect=[directory, file]),
            self.assertRaises(screen.Rejected),
        ):
            screen.safe_file(Path("/owned/hardcopy.txt"), (10, 20))
        with (
            patch.object(Path, "lstat", return_value=directory),
            self.assertRaises(screen.Rejected),
        ):
            screen.safe_file(Path("/owned/hardcopy.txt"), (10, 21))


if __name__ == "__main__":
    unittest.main()
