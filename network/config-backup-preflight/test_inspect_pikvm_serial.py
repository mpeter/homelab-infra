"""Offline descriptor identity, cleanup and read-only termios inspection."""

import ctypes
import importlib.util
import io
from pathlib import Path
import stat
import types
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "pikvm_serial", Path(__file__).with_name("inspect-pikvm-serial.py")
)
assert SPEC is not None and SPEC.loader is not None
serial = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(serial)
OWNER = (5441045, 188 * 256, 6, 707)


def metadata(mode=stat.S_IFCHR, identity=OWNER[1:]):
    return types.SimpleNamespace(
        st_mode=mode, st_rdev=identity[0], st_dev=identity[1], st_ino=identity[2]
    )


def attrs(cflag=None, iflag=0):
    return [
        iflag,
        0,
        serial.termios.CS8 | serial.termios.CLOCAL if cflag is None else cflag,
        0,
        serial.termios.B115200,
        serial.termios.B115200,
        [],
    ]


class SerialTests(unittest.TestCase):
    def test_metadata_exact_owner_and_adapter(self):
        raw = (
            str(serial.PID) + " (screen) " + " ".join(["S"] + ["0"] * 18 + ["5441045"])
        )

        def read_text(path):
            return "screen\n" if path.name == "comm" else raw

        def readlink(path):
            return serial.EXE if Path(path).name == "exe" else serial.DEVICE

        with (
            patch.object(Path, "read_text", read_text),
            patch.object(serial.os, "readlink", side_effect=readlink),
            patch.object(serial.os.path, "realpath", return_value=serial.DEVICE),
            patch.object(serial.os, "stat", return_value=metadata()),
        ):
            self.assertEqual(serial.snapshot(), OWNER)

    def test_wrong_owner_executable_adapter_fd_and_noncharacter_reject(self):
        raw = (
            str(serial.PID) + " (screen) " + " ".join(["S"] + ["0"] * 18 + ["5441045"])
        )
        for case in (
            "comm",
            "exe",
            "stat PID",
            "stat name",
            "stat start",
            "adapter",
            "fd",
            "regular",
            "rdev",
            "inode",
        ):
            with self.subTest(case=case):

                def read_text(path):
                    if path.name == "comm":
                        return "other\n" if case == "comm" else "screen\n"
                    return (
                        raw.replace(str(serial.PID), "2", 1)
                        if case == "stat PID"
                        else raw.replace("screen", "other")
                        if case == "stat name"
                        else raw.rsplit(" ", 1)[0] + " oops"
                        if case == "stat start"
                        else raw
                    )

                def readlink(path):
                    if Path(path).name == "exe":
                        return "/usr/bin/other" if case == "exe" else serial.EXE
                    return "/dev/ttyUSB1" if case == "fd" else serial.DEVICE

                infos = [metadata(), metadata(), metadata()]
                if case == "regular":
                    infos[2] = metadata(stat.S_IFREG)
                elif case == "rdev":
                    infos[2] = metadata(identity=(OWNER[1] + 1, OWNER[2], OWNER[3]))
                elif case == "inode":
                    infos[2] = metadata(identity=(OWNER[1], OWNER[2], OWNER[3] + 1))
                with (
                    patch.object(Path, "read_text", read_text),
                    patch.object(serial.os, "readlink", side_effect=readlink),
                    patch.object(
                        serial.os.path,
                        "realpath",
                        return_value="/dev/ttyUSB1"
                        if case == "adapter"
                        else serial.DEVICE,
                    ),
                    patch.object(serial.os, "stat", side_effect=infos),
                ):
                    with self.assertRaises(serial.Rejected):
                        serial.snapshot()

    def test_preexisting_reused_pid_starttime_stops_before_descriptor_access(self):
        raw = (
            str(serial.PID)
            + " (screen) "
            + " ".join(["S"] + ["0"] * 18 + ["116310462"])
        )

        def read_text(path):
            return "screen\n" if path.name == "comm" else raw

        with (
            patch.object(serial.platform, "machine", return_value=serial.MACHINE),
            patch.object(serial.platform, "release", return_value=serial.KERNEL),
            patch.object(Path, "read_text", read_text),
            patch.object(serial.os, "readlink", return_value=serial.EXE),
            patch.object(serial.os, "pidfd_open") as pidfd,
            patch.object(serial, "get_existing_fd") as getfd,
            patch.object(serial.termios, "tcgetattr") as getattrs,
            patch.object(serial.os, "stat") as device_stat,
        ):
            with self.assertRaisesRegex(
                serial.Rejected, "unexpected process start time"
            ):
                serial.inspect()
            pidfd.assert_not_called()
            getfd.assert_not_called()
            getattrs.assert_not_called()
            device_stat.assert_not_called()

    def test_settings_decode(self):
        flags = (
            serial.termios.CS7
            | serial.termios.PARENB
            | serial.termios.PARODD
            | serial.termios.CSTOPB
            | serial.termios.CRTSCTS
            | serial.termios.HUPCL
        )
        decoded = serial.decode(
            attrs(flags, serial.termios.IXON | serial.termios.IXOFF)
        )
        self.assertEqual(
            decoded,
            {
                "input_baud": 115200,
                "output_baud": 115200,
                "data_bits": 7,
                "parity": "odd",
                "stop_bits": 2,
                "CRTSCTS": True,
                "IXON": True,
                "IXOFF": True,
                "CLOCAL": False,
                "HUPCL": True,
            },
        )
        self.assertEqual(serial.decode(attrs())["parity"], "none")
        self.assertEqual(
            serial.decode(attrs(serial.termios.CS8 | serial.termios.PARENB))["parity"],
            "even",
        )
        with self.assertRaises(serial.Rejected):
            serial.decode([0])
        with self.assertRaises(serial.Rejected):
            serial.baud(-99)
        if hasattr(serial.termios, "CMSPAR"):
            with self.assertRaises(serial.Rejected):
                serial.decode(attrs(flags | serial.termios.CMSPAR))

    def test_fixed_aarch64_syscall_arguments_and_unsupported_libc_or_permission(self):
        syscall = Mock(return_value=21)
        with patch.object(
            serial.ctypes, "CDLL", return_value=types.SimpleNamespace(syscall=syscall)
        ):
            self.assertEqual(serial.get_existing_fd(20), 21)
        values = [arg.value for arg in syscall.call_args.args]
        self.assertEqual(values, [438, 20, 4, 0])
        self.assertEqual(syscall.restype, ctypes.c_long)
        self.assertEqual(
            syscall.argtypes, [ctypes.c_long, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        )
        for libc in (
            types.SimpleNamespace(),
            types.SimpleNamespace(syscall=Mock(return_value=-1)),
        ):
            with (
                patch.object(serial.ctypes, "CDLL", return_value=libc),
                self.assertRaises(serial.Rejected),
            ):
                serial.get_existing_fd(20)

    def test_inspection_reads_only_existing_duplicate_and_closes_only_owned_fds(self):
        with (
            patch.object(serial.platform, "machine", return_value=serial.MACHINE),
            patch.object(serial.platform, "release", return_value=serial.KERNEL),
            patch.object(serial, "snapshot", return_value=OWNER) as snapshot,
            patch.object(serial.os, "pidfd_open", return_value=20) as pidfd,
            patch.object(serial, "get_existing_fd", return_value=21) as duplicate,
            patch.object(serial.os, "fstat", return_value=metadata()),
            patch.object(serial.termios, "tcgetattr", return_value=attrs()) as getattrs,
            patch.object(serial.os, "close") as close,
            patch.object(serial.os, "open") as open_tty,
            patch.object(serial.os, "read") as read,
            patch.object(serial.os, "write") as write,
            patch.object(serial.termios, "tcsetattr") as setattrs,
            patch.object(serial.termios, "tcflush") as flush,
        ):
            result = serial.inspect()
            pidfd.assert_called_once_with(serial.PID, 0)
            duplicate.assert_called_once_with(20)
            getattrs.assert_called_once_with(21)
            self.assertEqual(snapshot.call_count, 3)
            self.assertEqual(
                [call.args for call in close.call_args_list], [(21,), (20,)]
            )
            for forbidden in (open_tty, read, write, setattrs, flush):
                forbidden.assert_not_called()
        self.assertTrue(result["settings_observed"])
        self.assertEqual(
            result["owner_starttime_before"], result["owner_starttime_after"]
        )
        for key in (
            "serial_control_verified",
            "independent_rescue_verified",
            "restore_verified",
        ):
            self.assertFalse(result[key])

    def test_owner_reuse_fd_drift_dup_failure_and_termios_error_cleanup(self):
        for case in (
            "PID reuse before",
            "PID reuse after",
            "FD reuse after",
            "wrong duplicate",
            "dup fail",
            "termios fail",
            "pidfd fail",
        ):
            with self.subTest(case=case):
                snapshots = [OWNER, OWNER, OWNER]
                if case == "PID reuse before":
                    snapshots[1] = (OWNER[0] + 1, *OWNER[1:])
                elif case == "PID reuse after":
                    snapshots[2] = (OWNER[0] + 1, *OWNER[1:])
                elif case == "FD reuse after":
                    snapshots[2] = (*OWNER[:3], OWNER[3] + 1)
                duplicate_info = (
                    metadata(stat.S_IFREG) if case == "wrong duplicate" else metadata()
                )
                with (
                    patch.object(
                        serial.platform, "machine", return_value=serial.MACHINE
                    ),
                    patch.object(
                        serial.platform, "release", return_value=serial.KERNEL
                    ),
                    patch.object(serial, "snapshot", side_effect=snapshots),
                    patch.object(
                        serial.os,
                        "pidfd_open",
                        side_effect=PermissionError() if case == "pidfd fail" else None,
                        return_value=20,
                    ),
                    patch.object(
                        serial,
                        "get_existing_fd",
                        side_effect=serial.Rejected("denied")
                        if case == "dup fail"
                        else None,
                        return_value=21,
                    ) as duplicate,
                    patch.object(serial.os, "fstat", return_value=duplicate_info),
                    patch.object(
                        serial.termios,
                        "tcgetattr",
                        side_effect=serial.termios.error("failed")
                        if case == "termios fail"
                        else None,
                        return_value=attrs(),
                    ),
                    patch.object(serial.os, "close") as close,
                ):
                    with self.assertRaises(
                        (serial.Rejected, OSError, serial.termios.error)
                    ):
                        serial.inspect()
                    expected = (
                        []
                        if case == "pidfd fail"
                        else [(20,)]
                        if case in ("PID reuse before", "dup fail")
                        else [(21,), (20,)]
                    )
                    self.assertEqual(
                        [call.args for call in close.call_args_list], expected
                    )
                    if case == "PID reuse before":
                        duplicate.assert_not_called()

    def test_wrong_kernel_or_architecture_stops_before_metadata_and_pidfd(self):
        for machine, kernel, size in (
            ("x86_64", serial.KERNEL, 8),
            (serial.MACHINE, "other", 8),
            (serial.MACHINE, serial.KERNEL, 4),
        ):
            with (
                self.subTest(machine=machine, kernel=kernel, size=size),
                patch.object(serial.platform, "machine", return_value=machine),
                patch.object(serial.platform, "release", return_value=kernel),
                patch.object(serial.ctypes, "sizeof", return_value=size),
                patch.object(serial, "snapshot") as snapshot,
                patch.object(serial.os, "pidfd_open") as pidfd,
            ):
                with self.assertRaises(serial.Rejected):
                    serial.inspect()
                snapshot.assert_not_called()
                pidfd.assert_not_called()

    def test_no_caller_arguments_or_fallback_on_error(self):
        with (
            patch.object(serial.sys, "argv", ["inspect.py", "--pid", "1"]),
            patch.object(serial, "inspect") as inspect,
            patch.object(serial.sys, "stderr", io.StringIO()),
        ):
            self.assertEqual(serial.main(), 2)
            inspect.assert_not_called()
        with (
            patch.object(serial.sys, "argv", ["-"]),
            patch.object(serial, "inspect", side_effect=PermissionError()) as inspect,
            patch.object(serial.sys, "stdout", io.StringIO()) as stdout,
            patch.object(serial.sys, "stderr", io.StringIO()),
        ):
            self.assertEqual(serial.main(), 2)
            self.assertEqual(stdout.getvalue(), "")
            inspect.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
