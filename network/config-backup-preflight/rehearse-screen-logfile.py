#!/usr/bin/env python3
"""Rehearse a logfile getter on an owned synthetic SCREEN 5.0.2 session only."""

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import time

SOURCE_SHA256 = "ca9a2c7e240919bc7ac12124593ae4529bb4eb5f7349d8857829b7e3f0b3b332"
CHILD = "import os,signal,sys; from pathlib import Path; Path(sys.argv[1]).write_text(str(os.getpid())); print('synthetic nonserial fixture',flush=True); signal.pause()"
DISPLAY_COMMANDS = {
    "getter": ("-X", "logfile"),
    "lastmsg": ("-Q", "lastmsg"),
    "detach": ("-X", "detach"),
}


class Rejected(Exception):
    """An owned synthetic fixture boundary failed."""


def process_identity(pid):
    root = Path(f"/proc/{pid}")
    raw = (root / "stat").read_text()
    split = raw.rfind(")")
    fields = raw[split + 1 :].split()
    if split < 0 or len(fields) < 20 or raw.split("(", 1)[0].strip() != str(pid):
        raise Rejected("process identity boundary")
    return int(fields[19]), os.readlink(root / "exe"), int(fields[1])


def wait_for(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise Rejected("bounded fixture wait expired")


def session_identity(path, backend, expected_process):
    if backend.poll() is not None or process_identity(backend.pid) != expected_process:
        raise Rejected("owned SCREEN backend changed")
    info = path.lstat()
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or not path.name.startswith(str(backend.pid) + ".")
    ):
        raise Rejected("owned SCREEN socket boundary")
    return info.st_dev, info.st_ino


def display_guard(attachment, expected, slave, slave_name, backend_guard):
    backend_guard()
    if attachment.poll() is not None or process_identity(attachment.pid) != expected:
        raise Rejected("owned virtual display disappeared")
    if (
        os.ttyname(slave) != slave_name
        or os.readlink(f"/proc/{attachment.pid}/fd/0") != slave_name
    ):
        raise Rejected("owned PTY routing changed")


def display_command(screen, session, env, slave, action, guard):
    if action not in DISPLAY_COMMANDS:
        raise Rejected("unsupported synthetic display command")
    guard()
    result = subprocess.run(
        [str(screen), "-S", session, *DISPLAY_COMMANDS[action]],
        env=env,
        stdin=slave,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
        timeout=5,
        check=True,
    )
    # Detach intentionally ends the owned display; the caller verifies backend survival.
    if action != "detach":
        guard()
    return result.stdout.decode("utf-8", errors="strict").strip()


def verify_getter(returned, expected):
    if returned != expected:
        raise Rejected("nondefault logfile getter mismatch")


def drain(master):
    raw = bytearray()
    deadline = time.monotonic() + 0.3
    while time.monotonic() < deadline:
        if select.select([master], [], [], 0.02)[0]:
            try:
                chunk = os.read(master, 8192)
            except OSError:
                break
            if not chunk:
                break
            raw.extend(chunk)
            if len(raw) > 65536:
                raise Rejected("synthetic display capture limit")
    return bytes(raw)


def close_owned_fd(fd):
    os.close(fd)


def controlling_pty():
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def private_json(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def rehearse(screen):
    screen = screen.resolve(strict=True)
    version = (
        subprocess.run(
            [str(screen), "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            shell=False,
            check=True,
            timeout=5,
        )
        .stdout.decode()
        .strip()
    )
    if not version.startswith("Screen version 5.0.2 "):
        raise Rejected("exact upstream version 5.0.2 required")
    parent = Path.home() / ".cache/agent-scratch"
    parent.mkdir(parents=True, exist_ok=True)
    runtime = Path(tempfile.mkdtemp(prefix="screen-logfile-fixture-", dir=parent))
    runtime.chmod(0o700)
    sockets = runtime / "sockets"
    sockets.mkdir(mode=0o700)
    logfile = "nondefault-retained-%n.log"
    config = runtime / "screenrc"
    config.write_text(
        f"startup_message off\nautodetach off\nlogfile {logfile}\nvbell off\n"
    )
    config.chmod(0o600)
    child_file = runtime / "child.pid"
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(runtime),
        "TERM": "xterm",
        "SCREENDIR": str(sockets),
    }
    evidence = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "rehearsal_source_sha256": hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest(),
        "screen_version": version,
        "binary_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
        "expected_upstream_source_archive_sha256": SOURCE_SHA256,
        "fixture_only": True,
        "existing_session_attachment_admitted": False,
        "atomic_display_routing_proven": False,
        "installed_pikvm_custom_build_equivalent": False,
        "physical_serial_control_verified": False,
        "restore_verified": False,
        "passed": False,
        "cleanup_complete": False,
        "runtime_retained": True,
        "cleanup_scope": "owned synthetic processes and PTY descriptors; private artifacts retained",
    }
    backend = None
    attachment = None
    backend_identity = None
    child = None
    child_identity = None
    child_owned = False
    attachment_identity = None
    master = None
    slave = None
    failure = None
    try:
        backend = subprocess.Popen(
            [
                str(screen),
                "-D",
                "-m",
                "-S",
                "logfile-fixture",
                "-c",
                str(config),
                sys.executable,
                "-c",
                CHILD,
                str(child_file),
            ],
            env=env,
            cwd=runtime,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        wait_for(child_file.exists)
        child = int(child_file.read_text())
        child_identity = process_identity(child)
        backend_identity = process_identity(backend.pid)
        if (
            backend_identity[1] != str(screen)
            or child_identity[2] != backend.pid
            or child_identity[1] != str(Path(sys.executable).resolve())
        ):
            raise Rejected("synthetic backend child ownership mismatch")
        child_owned = True
        paths = list(sockets.iterdir())
        if len(paths) != 1:
            raise Rejected("sole owned SCREEN session required")
        session_path = paths[0]
        socket_identity = session_identity(session_path, backend, backend_identity)
        session = session_path.name

        def backend_guard():
            if session_identity(
                session_path, backend, backend_identity
            ) != socket_identity or list(sockets.iterdir()) != [session_path]:
                raise Rejected("synthetic socket ownership changed")

        def info():
            backend_guard()
            response = (
                subprocess.run(
                    [str(screen), "-S", session, "-p", "0", "-Q", "info"],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    check=True,
                    timeout=5,
                )
                .stdout.decode()
                .strip()
            )
            backend_guard()
            return response

        before_info = info()
        geometry = re.search(r"/\((\d+),(\d+)\)", before_info)
        if geometry is None or geometry.groups() != ("80", "24"):
            raise Rejected("synthetic initial geometry is not 80x24")
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        slave_name = os.ttyname(slave)
        attachment = subprocess.Popen(
            [str(screen), "-p", "-", "-r", session],
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            preexec_fn=controlling_pty,
        )
        wait_for(
            lambda: (
                attachment.poll() is None
                and os.path.exists(f"/proc/{attachment.pid}/fd/0")
                and os.readlink(f"/proc/{attachment.pid}/fd/0") == slave_name
            )
        )
        attachment_identity = process_identity(attachment.pid)
        if attachment_identity[1] != str(screen):
            raise Rejected("synthetic display executable mismatch")
        initial_display = drain(master)
        (runtime / "display-before.bin").write_bytes(initial_display)
        (runtime / "display-before.bin").chmod(0o600)

        def guard():
            display_guard(
                attachment, attachment_identity, slave, slave_name, backend_guard
            )

        display_command(screen, session, env, slave, "getter", guard)
        returned = display_command(screen, session, env, slave, "lastmsg", guard)
        evidence["getter_returned_before_detach"] = returned
        expected = "logfile is '" + logfile + "'"
        verify_getter(returned, expected)
        getter_display = drain(master)
        (runtime / "display-getter.bin").write_bytes(getter_display)
        (runtime / "display-getter.bin").chmod(0o600)
        if expected.encode() not in getter_display:
            raise Rejected("getter absent from owned virtual display")
        display_command(screen, session, env, slave, "detach", guard)
        wait_for(lambda: attachment.poll() is not None)
        backend_guard()
        if process_identity(child) != child_identity:
            raise Rejected("synthetic child did not survive normal detach")
        after_info = info()
        after_geometry = re.search(r"/\((\d+),(\d+)\)", after_info)
        if after_geometry is None or after_geometry.groups() != geometry.groups():
            raise Rejected("synthetic geometry changed")
        # The detached getter cannot report through lastmsg. Reattach only this
        # owned fixture to confirm the getter left the prior template intact.
        attachment = subprocess.Popen(
            [str(screen), "-p", "-", "-r", session],
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            preexec_fn=controlling_pty,
        )
        drain(master)
        attachment_identity = process_identity(attachment.pid)
        display_command(screen, session, env, slave, "getter", guard)
        restored = display_command(screen, session, env, slave, "lastmsg", guard)
        evidence["getter_returned_after_detach"] = restored
        verify_getter(restored, expected)
        display_command(screen, session, env, slave, "detach", guard)
        wait_for(lambda: attachment.poll() is not None)
        backend_guard()
        if process_identity(child) != child_identity:
            raise Rejected("synthetic child changed after second normal detach")
        (runtime / "display-before.bin").write_bytes(initial_display)
        (runtime / "display-getter.bin").write_bytes(getter_display)
        for path in runtime.glob("display-*.bin"):
            path.chmod(0o600)
        evidence.update(
            {
                "session": session,
                "backend_starttime": backend_identity[0],
                "child_pid": child,
                "child_starttime": child_identity[0],
                "pty": slave_name,
                "logfile_before": returned,
                "logfile_after": restored,
                "info_before": before_info,
                "info_after": after_info,
                "geometry_preserved": True,
                "nonserial_child_survived_normal_detach": True,
                "autodetach_off_fixture": True,
                "getter_before_detach": True,
                "passed": True,
            }
        )
    except Exception as error:
        failure = error
        evidence.update(
            {
                "failure_type": type(error).__name__,
                "failure_gate": str(error) if isinstance(error, Rejected) else None,
            }
        )
    finally:
        cleanup_errors = []
        # Closing a display with autodetach off may destroy the owned backend.
        # Cleanup is authorized only for this freshly created synthetic fixture.
        if backend is not None and backend.poll() is None:
            try:
                if (
                    backend_identity is None
                    or process_identity(backend.pid) == backend_identity
                ):
                    backend.terminate()
                    backend.wait(timeout=3)
                else:
                    raise Rejected("cleanup backend identity changed")
            except Exception as error:
                cleanup_errors.append(type(error).__name__)
        if attachment is not None:
            try:
                attachment.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:
                    if (
                        attachment_identity is not None
                        and process_identity(attachment.pid) != attachment_identity
                    ):
                        raise Rejected("cleanup display identity changed")
                    attachment.terminate()
                    attachment.wait(timeout=3)
                except Exception as error:
                    cleanup_errors.append("attachment:" + type(error).__name__)
            except Exception as error:
                cleanup_errors.append("attachment:" + type(error).__name__)
        if backend is not None and backend.stderr is not None:
            try:
                backend.stderr.close()
            except Exception as error:
                cleanup_errors.append("stderr:" + type(error).__name__)
        for fd in (slave, master):
            if fd is not None:
                try:
                    close_owned_fd(fd)
                except Exception as error:
                    cleanup_errors.append("fd:" + type(error).__name__)
        if child_owned and child is not None and child_identity is not None:
            try:
                current = process_identity(child)
                if current[:2] == child_identity[:2]:
                    os.kill(child, signal.SIGTERM)
                else:
                    raise Rejected("cleanup child identity changed")
            except (FileNotFoundError, ProcessLookupError):
                pass
            except Exception as error:
                cleanup_errors.append("child:" + type(error).__name__)
        elif child is not None:
            cleanup_errors.append("child:ownership_unproven")
        for label, process_pid in (
            ("backend", backend.pid if backend is not None else None),
            ("attachment", attachment.pid if attachment is not None else None),
            ("child", child if child_owned else None),
        ):
            if process_pid is not None:
                try:
                    wait_for(
                        lambda: not Path(f"/proc/{process_pid}").exists(), timeout=3
                    )
                    evidence[label + "_absent_after_cleanup"] = True
                except Exception as error:
                    evidence[label + "_absent_after_cleanup"] = False
                    cleanup_errors.append(label + ":" + type(error).__name__)
        evidence["cleanup_complete"] = not cleanup_errors
        evidence["cleanup_errors"] = cleanup_errors
        evidence["completed_at"] = datetime.now(timezone.utc).isoformat()
        try:
            private_json(runtime / "evidence.json", evidence)
        except Exception as error:
            raise Rejected(
                f"synthetic receipt_written=false; private runtime: {runtime}"
            ) from error
    if failure is not None:
        raise Rejected(
            f"synthetic rehearsal failed; private runtime: {runtime}"
        ) from failure
    if not evidence["cleanup_complete"]:
        raise Rejected(f"synthetic cleanup incomplete; private runtime: {runtime}")
    return {
        "synthetic_rehearsal_passed": True,
        "installed_pikvm_custom_build_equivalent": False,
        "physical_serial_control_verified": False,
        "restore_verified": False,
        "private_runtime": str(runtime),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screen", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        result = rehearse(args.screen)
    except Exception as error:
        print(
            str(error)
            if isinstance(error, Rejected)
            else "Synthetic rehearsal failed.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
