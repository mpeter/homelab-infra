#!/usr/bin/env python3
"""Capture the fixed SCREEN display and scrollback without terminal input."""

import base64
from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import time

OWNER_PATH = Path(__file__).with_name("inspect-pikvm-serial.py").resolve()
OWNER_SHA256 = "6e1ffbd8acee89f5c9b53c325b3a0a6d7e5d98c69106c241d9ca18d09de9015d"
SESSION = "78187.m7-brocade-console"
SCREEN_DIRECTORY = Path("/tmp/screen-root")
SESSION_PATH = SCREEN_DIRECTORY / SESSION
WINDOW = "0"
MAX_BYTES = 1024 * 1024
WAIT_SECONDS = 5


class Rejected(Exception):
    """The fixed owner or hardcopy custody could not be verified."""


def owner_module():
    if hashlib.sha256(OWNER_PATH.read_bytes()).hexdigest() != OWNER_SHA256:
        raise Rejected("serial owner inspector source drift")
    spec = spec_from_file_location("screen_serial_owner", OWNER_PATH)
    if spec is None or spec.loader is None:
        raise Rejected("serial owner inspector unavailable")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def session_snapshot(owner):
    if (
        platform.machine() != owner.MACHINE
        or platform.release() != owner.KERNEL
        or os.getuid() != 0
    ):
        raise Rejected("unexpected root PiKVM context")
    snapshot = owner.snapshot()
    directory = SCREEN_DIRECTORY.lstat()
    socket = SESSION_PATH.lstat()
    if (
        not stat.S_ISDIR(directory.st_mode)
        or directory.st_uid != 0
        or stat.S_IMODE(directory.st_mode) != 0o700
    ):
        raise Rejected("unexpected SCREEN directory")
    if not stat.S_ISSOCK(socket.st_mode) or socket.st_uid != 0 or socket.st_nlink != 1:
        raise Rejected("unexpected SCREEN session socket")
    return (
        snapshot,
        (directory.st_dev, directory.st_ino),
        (socket.st_dev, socket.st_ino),
    )


def safe_file(path, directory_identity):
    directory = path.parent.lstat()
    if (
        (directory.st_dev, directory.st_ino) != directory_identity
        or not stat.S_ISDIR(directory.st_mode)
        or directory.st_uid != 0
        or stat.S_IMODE(directory.st_mode) != 0o700
    ):
        raise Rejected("hardcopy directory custody mismatch")
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_nlink != 1
        or info.st_size > MAX_BYTES
    ):
        raise Rejected("hardcopy file custody or size mismatch")
    return info


def read_hardcopy(path, directory_identity):
    deadline = time.monotonic() + WAIT_SECONDS
    previous = None
    while time.monotonic() < deadline:
        try:
            info = safe_file(path, directory_identity)
        except FileNotFoundError:
            time.sleep(0.05)
            continue
        current = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if info.st_size and current == previous:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                opened = os.fstat(fd)
                if (
                    (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns)
                    != current
                    or not stat.S_ISREG(opened.st_mode)
                    or opened.st_uid != 0
                    or opened.st_nlink != 1
                ):
                    raise Rejected("opened hardcopy identity mismatch")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    data = stream.read(MAX_BYTES + 1)
                after = safe_file(path, directory_identity)
                if (
                    len(data) != info.st_size
                    or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                    != current
                ):
                    raise Rejected("hardcopy changed during read")
                return data, current
            finally:
                os.close(fd)
        previous = current
        time.sleep(0.05)
    raise Rejected("hardcopy not available within bounded wait")


def inspect():
    owner = owner_module()
    before = session_snapshot(owner)
    directory = Path(tempfile.mkdtemp(prefix="pikvm-screen-hardcopy-", dir="/tmp"))
    directory.chmod(0o700)
    info = directory.lstat()
    directory_identity = (info.st_dev, info.st_ino)
    path = directory / "hardcopy.txt"
    try:
        # One fixed SCREEN control operation copies display history to an owned file.
        # It sends no bytes to the serial window.
        subprocess.run(
            [owner.EXE, "-S", SESSION, "-p", WINDOW, "-X", "hardcopy", "-h", str(path)],
            env={"SCREENDIR": str(SCREEN_DIRECTORY), "PATH": "/usr/bin:/bin"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=10,
            shell=False,
        )
        data, file_identity = read_hardcopy(path, directory_identity)
        after = session_snapshot(owner)
        if (
            after != before
            or hashlib.sha256(OWNER_PATH.read_bytes()).hexdigest() != OWNER_SHA256
        ):
            raise Rejected("SCREEN owner session or source changed")
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            text = None
        nonblank = (
            [line.rstrip(" ") for line in text.splitlines() if line.strip()]
            if text is not None
            else []
        )
        tail = nonblank[-1] if nonblank else None
        displayed_prompt = (
            tail if tail is not None and re.fullmatch(r"headwater[>#]", tail) else None
        )
        evidence = {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "session": SESSION,
            "window": WINDOW,
            "owner_starttime_before": before[0][0],
            "owner_starttime_after": after[0][0],
            "owner_source_sha256": OWNER_SHA256,
            "hardcopy_sha256": hashlib.sha256(data).hexdigest(),
            "hardcopy_bytes": len(data),
            "hardcopy_base64": base64.b64encode(data).decode("ascii"),
            "hardcopy_utf8": text,
            "displayed_last_prompt": displayed_prompt,
            "capture_scope": "current display plus retained scrollback; observed history capacity 100 lines",
            "fresh_prompt_verified": False,
            "liveness_verified": False,
            "clean_input_verified": False,
            "authentication_verified": False,
            "serial_control_verified": False,
            "complete_serial_stream_verified": False,
            "independent_rescue_verified": False,
            "restore_verified": False,
        }
        current = safe_file(path, directory_identity)
        if (
            current.st_dev,
            current.st_ino,
            current.st_size,
            current.st_mtime_ns,
        ) != file_identity:
            raise Rejected("hardcopy changed before owned cleanup")
        evidence["cleanup_complete"] = False
        evidence["retained_directory"] = str(directory)
        evidence["cleanup_warning"] = None
        try:
            path.unlink()
            directory.rmdir()
        except OSError as error:
            evidence["cleanup_warning"] = type(error).__name__
        else:
            evidence["cleanup_complete"] = True
            evidence["retained_directory"] = None
        return evidence
    except Exception as error:
        # Preserve failures and unexpected links rather than deleting uncertain custody.
        raise Rejected(
            f"hardcopy inspection failed; retained private directory: {directory}"
        ) from error


def main():
    if len(sys.argv) != 1:
        print("SCREEN hardcopy inspection rejects arguments.", file=sys.stderr)
        return 2
    try:
        result = inspect()
    except Exception as error:
        print(
            json.dumps(
                {
                    "hardcopy_observed": False,
                    "exception_type": type(error).__name__,
                    "private_failure": str(error)
                    if isinstance(error, Rejected)
                    else None,
                }
            )
        )
        return 2
    # The invoking controller must save stdout privately; it contains display data.
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
