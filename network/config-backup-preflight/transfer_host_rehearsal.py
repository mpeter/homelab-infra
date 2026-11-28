"""Rehearse synthetic TFTP serving in a fresh, unnamed network namespace.

Only --rehearse is public. No LAN target, bind address, backup input or host
firewall operation is accepted. The root outer supervisor compares structured
host observations after the owned child and daemon are gone. SIGKILL and host
failure are not guaranteed-cleanup cases. Device restoration, switch reachability,
rescue-path independence and offline laptop recovery remain untested.

Protocol references:
https://datatracker.ietf.org/doc/html/rfc1350
https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html
"""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any, NoReturn

SERVER = "127.0.0.1"
ALLOWED = "127.0.0.2"
DENIED = "127.0.0.3"
NOBODY = 65534
TRANSFER_PORTS = range(51200, 51208)
TABLE = "homelab_transfer_rehearsal"
FILES = {
    "uneven.bin": bytes(range(256)) * 6 + b"synthetic-only",
    "exact.bin": bytes(range(256)) * 4,
}
SENTINEL = b"public synthetic traversal sentinel\n"
SOURCE = Path(__file__).resolve()
SOURCE_SHA256 = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
NORMALIZATION_EXCLUSIONS = (
    "address preferred_life_time and valid_life_time remaining values",
    "route expires remaining value",
    "nft counter packets and bytes and element expires remaining values",
    "listener receive/send queues",
)


KNOWN_REJECTIONS = frozenset(
    (
        "TFTP ERROR shape",
        "TFTP block limit",
        "TFTP block sequence",
        "TFTP datagram or source boundary",
        "TFTP deadline",
        "TFTP payload limit",
        "TFTP root gained an unexpected file",
        "TFTP transfer ID changed",
        "bounded command failed",
        "child is not a separate network namespace",
        "daemon did not drop user and group privileges",
        "daemon identity observation",
        "denial timeout without a firewall drop",
        "denied source received a response",
        "dnsmasq privilege or listener verification failed",
        "dnsmasq startup failed",
        "drop counter observation",
        "explicit isolated rehearsal mode required",
        "fixed deny port scope",
        "fixed rehearsal arguments required",
        "fresh namespace has inherited firewall state",
        "fresh namespace has inherited routes",
        "fresh namespace must contain only down loopback",
        "isolated child cleanup failed",
        "isolated child did not complete",
        "isolated rehearsal failed after cleanup",
        "listener observation shape",
        "multi-block synthetic transfer mismatch",
        "namespace changed before firewall cleanup",
        "network namespace identity unavailable",
        "nobody identity differs",
        "normalized host network observations changed",
        "outer rehearsal deadline",
        "owned private runtime identity",
        "owned runtime remains",
        "owned runtime was replaced",
        "owned supervisor group identity uncertain",
        "owned supervisor group remains",
        "rehearsal namespace still has processes",
        "rehearsal source drift",
        "required installed rehearsal tool missing",
        "root and exact copied source required",
        "root required for isolated rehearsal",
        "supervisor child output shape",
        "supervisor parent changed",
        "synthetic file ownership or mode",
        "synthetic request shape",
        "synthetic tree changed after rejected requests",
        "unexpected IPv6 daemon listener",
        "unexpected TFTP ERROR code",
        "isolated child failed",
        "TFTP ERROR response",
    )
)


class Rejected(RuntimeError):
    """A rehearsal invariant failed; no operational recovery is admitted."""

    diagnostics: dict[str, Any] | None = None


class TFTPError(Rejected):
    def __init__(self, code: int):
        super().__init__("TFTP ERROR response")
        self.code = code


def failure_receipt(
    error: BaseException,
    *,
    stage: str = "entry_preflight",
    cleanup: dict[str, str] | None = None,
    daemon_log: str = "",
    child_failure: dict[str, Any] | None = None,
) -> dict[str, Any]:
    causes = []
    current: BaseException | None = error
    for _ in range(4):
        if current is None:
            break
        if isinstance(current, Rejected):
            reason = str(current)
            causes.append(
                reason if reason in KNOWN_REJECTIONS else "unrecognized_rejection"
            )
        else:
            kind = type(current).__name__
            causes.append(
                kind
                if kind
                in {
                    "OSError",
                    "PermissionError",
                    "FileNotFoundError",
                    "TimeoutError",
                    "TimeoutExpired",
                    "InterruptedError",
                    "KeyboardInterrupt",
                    "ValueError",
                }
                else "Exception"
            )
        current = current.__cause__
    # Daemon input consists only of fixed options and public synthetic paths.
    # Escape controls before preserving a bounded excerpt; exceptions never
    # contribute arbitrary text to the receipt.
    excerpt = "".join(
        char if 32 <= ord(char) <= 126 or char == "\n" else "?"
        for char in daemon_log[:2048]
    )
    return {
        "schema": 1,
        "event": "failure",
        "source_sha256": SOURCE_SHA256,
        "stage": stage,
        "causes": causes,
        "cleanup": cleanup
        or {
            "process_group": "not_verified",
            "namespace": "not_verified",
            "runtime": "not_verified",
        },
        "daemon_log_excerpt": excerpt,
        "daemon_log_truncated": len(daemon_log) > 2048,
        "child_failure": child_failure,
        "rehearsal_passed": False,
    }


def child_failure_receipt(text: str) -> dict[str, Any] | None:
    """Retain only bounded, source-bound diagnostic output from the owned child."""
    if len(text) > 16384:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        return None
    if (
        not isinstance(value, dict)
        or value.get("event") != "failure"
        or value.get("source_sha256") != SOURCE_SHA256
        or value.get("rehearsal_passed") is not False
    ):
        return None
    # Re-rendering JSON escapes terminal controls even in a malformed child's
    # diagnostic. It is diagnostic input, never proof of cleanup or admission.
    return value


def command(argv: list[str], *, input_text: str | None = None) -> str:
    result = subprocess.run(
        argv, input=input_text, text=True, capture_output=True, timeout=5, check=False
    )
    if result.returncode != 0 or len(result.stdout) > 8 * 1024 * 1024:
        error = Rejected("bounded command failed")
        error.diagnostics = failure_receipt(
            error,
            stage="command_"
            + (argv[0] if argv[0] in {"ip", "ss", "nft"} else "unknown"),
        )
        raise error
    return result.stdout


def netns(path: str = "/proc/self/ns/net") -> str:
    value = os.readlink(path)
    if re.fullmatch(r"net:\[[0-9]+\]", value) is None:
        raise Rejected("network namespace identity unavailable")
    return value


def normalize(value: Any, *, context: str = "") -> Any:
    """Exclude identified runtime quantities; retain order and configuration."""
    if isinstance(value, dict):
        return {
            key: normalize(item, context=key)
            for key, item in value.items()
            if not (
                context == "addr_info"
                and key in ("preferred_life_time", "valid_life_time")
            )
            and not (context in ("route", "elem") and key == "expires")
            and not (context == "counter" and key in ("packets", "bytes"))
        }
    if isinstance(value, list):
        return [normalize(item, context=context) for item in value]
    return value


def listeners(text: str) -> list[list[str]]:
    result = []
    for line in text.splitlines():
        words = line.split()
        if len(words) < 6 or not words[2].isdigit() or not words[3].isdigit():
            raise Rejected("listener observation shape")
        result.append([*words[:2], *words[4:]])
    return sorted(result)


def host_snapshot() -> dict[str, Any]:
    return {
        "namespace": netns(),
        "links": normalize(json.loads(command(["ip", "-j", "-d", "link", "show"]))),
        "addresses": normalize(json.loads(command(["ip", "-j", "address", "show"]))),
        "routes4": normalize(
            json.loads(command(["ip", "-j", "-4", "route", "show", "table", "all"])),
            context="route",
        ),
        "routes6": normalize(
            json.loads(command(["ip", "-j", "-6", "route", "show", "table", "all"])),
            context="route",
        ),
        "listeners": listeners(command(["ss", "-H", "-lntup"])),
        "nftables": normalize(json.loads(command(["nft", "-j", "list", "ruleset"]))),
    }


def validate_isolation(
    current: str,
    origin: str,
    initial: str,
    links: Any,
    routes4: Any,
    routes6: Any,
    rules: Any,
) -> None:
    if current in (origin, initial):
        raise Rejected("child is not a separate network namespace")
    if (
        not isinstance(links, list)
        or len(links) != 1
        or not isinstance(links[0], dict)
        or not isinstance(links[0].get("flags"), list)
        or links[0].get("ifname") != "lo"
        or "UP" in links[0].get("flags", [])
    ):
        raise Rejected("fresh namespace must contain only down loopback")
    if routes4 != [] or routes6 != []:
        raise Rejected("fresh namespace has inherited routes")
    entries = rules.get("nftables") if isinstance(rules, dict) else None
    if not isinstance(entries, list) or any(
        not isinstance(entry, dict) or set(entry) != {"metainfo"} for entry in entries
    ):
        raise Rejected("fresh namespace has inherited firewall state")


def child_guard(origin_fd: int) -> str:
    current = netns()
    validate_isolation(
        current,
        netns(f"/proc/self/fd/{origin_fd}"),
        netns("/proc/1/ns/net"),
        json.loads(command(["ip", "-j", "link", "show"])),
        json.loads(command(["ip", "-j", "-4", "route", "show", "table", "all"])),
        json.loads(command(["ip", "-j", "-6", "route", "show", "table", "all"])),
        json.loads(command(["nft", "-j", "list", "ruleset"])),
    )
    return current


def parent_death_signal(expected_parent: int) -> None:
    # The parent check closes the race in which the parent died before prctl.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0 or os.getppid() != expected_parent:
        raise Rejected("supervisor parent changed")


def interrupted(signum: int, frame: Any) -> NoReturn:
    raise InterruptedError("rehearsal interrupted")


def install_handlers() -> None:
    for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, interrupted)


def dnsmasq_argv(root: Path) -> list[str]:
    return [
        "dnsmasq",
        "--keep-in-foreground",
        "--conf-file=/dev/null",
        "--no-hosts",
        "--no-resolv",
        "--port=0",
        "--bind-interfaces",
        "--listen-address=127.0.0.1",
        "--enable-tftp=lo",
        "--tftp-secure",
        f"--tftp-root={root}",
        "--tftp-port-range=51200,51207",
        "--user=nobody",
        "--group=nobody",
        "--log-facility=-",
        "--pid-file=",
    ]


def daemon_identity(text: str) -> dict[str, list[int]]:
    values = {}
    for field in ("Uid", "Gid", "Groups"):
        matches = re.findall(r"^" + field + r":[ \t]*([^\r\n]*)$", text, re.M)
        if len(matches) != 1:
            raise Rejected("daemon identity observation")
        numbers = matches[0].strip(" \t")
        if numbers and re.fullmatch(r"[0-9]+(?:[ \t]+[0-9]+)*", numbers) is None:
            raise Rejected("daemon identity observation")
        values[field] = [int(value) for value in numbers.split()]
    if (
        values["Uid"] != [NOBODY] * 4
        or values["Gid"] != [NOBODY] * 4
        or not set(values["Groups"]).issubset({NOBODY})
    ):
        raise Rejected("daemon did not drop user and group privileges")
    return values


def daemon_udp(pid: int) -> list[tuple[str, int]]:
    inodes = set()
    for path in Path(f"/proc/{pid}/fd").iterdir():
        target = os.readlink(path)
        match = re.fullmatch(r"socket:\[([0-9]+)\]", target)
        if match:
            inodes.add(match.group(1))
    endpoints = []
    for family in ("udp", "udp6"):
        for line in Path(f"/proc/{pid}/net/{family}").read_text().splitlines()[1:]:
            words = line.split()
            if len(words) < 10 or words[9] not in inodes:
                continue
            address, port = words[1].split(":")
            if family != "udp":
                raise Rejected("unexpected IPv6 daemon listener")
            endpoints.append(
                (
                    socket.inet_ntop(socket.AF_INET, bytes.fromhex(address)[::-1]),
                    int(port, 16),
                )
            )
    return sorted(endpoints)


def wait_daemon(process: subprocess.Popen[Any]) -> dict[str, list[int]]:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise Rejected("dnsmasq startup failed")
        try:
            identity = daemon_identity(Path(f"/proc/{process.pid}/status").read_text())
            if daemon_udp(process.pid) == [(SERVER, 69)]:
                return identity
        except (OSError, Rejected):
            pass
        time.sleep(0.01)
    raise Rejected("dnsmasq privilege or listener verification failed")


def request_packet(opcode: int, filename: str) -> bytes:
    if (
        opcode not in (1, 2)
        or not filename.isascii()
        or not filename
        or "\x00" in filename
        or len(filename) > 256
    ):
        raise Rejected("synthetic request shape")
    return struct.pack("!H", opcode) + filename.encode("ascii") + b"\x00octet\x00"


def receive(sock: Any, deadline: float) -> tuple[bytes, tuple[str, int]]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Rejected("TFTP deadline")
    sock.settimeout(remaining)
    data, address = sock.recvfrom(517)
    if (
        not 4 <= len(data) <= 516
        or address[0] != SERVER
        or address[1] not in (69, *TRANSFER_PORTS)
    ):
        raise Rejected("TFTP datagram or source boundary")
    return data, address


def error_code(data: bytes) -> int:
    opcode, code = struct.unpack("!HH", data[:4])
    message = data[4:]
    if (
        opcode != 5
        or code > 7
        or not message.endswith(b"\x00")
        or b"\x00" in message[:-1]
        or any(byte < 32 or byte > 126 for byte in message[:-1])
    ):
        raise Rejected("TFTP ERROR shape")
    return code


def rrq(filename: str) -> dict[str, Any]:
    """One octet RRQ, strict block/TID bounds, no request retries or disk writes."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((ALLOWED, 40000))
        sock.sendto(request_packet(1, filename), (SERVER, 69))
        deadline = time.monotonic() + 3
        payload = bytearray()
        tid = None
        for block in range(1, 17):
            data, address = receive(sock, deadline)
            if tid is not None and address != tid:
                sock.sendto(
                    struct.pack("!HH", 5, 5) + b"Unknown transfer ID\x00", address
                )
                raise Rejected("TFTP transfer ID changed")
            opcode, number = struct.unpack("!HH", data[:4])
            if opcode == 5:
                raise TFTPError(error_code(data))
            if opcode != 3 or number != block or address[1] not in TRANSFER_PORTS:
                raise Rejected("TFTP block sequence")
            tid = address
            payload.extend(data[4:])
            if len(payload) > 4096:
                raise Rejected("TFTP payload limit")
            sock.sendto(struct.pack("!HH", 4, block), address)
            if len(data[4:]) < 512:
                return {
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "size": len(payload),
                    "blocks": block,
                    "final_empty_block": len(data) == 4,
                    "server_port": address[1],
                }
        raise Rejected("TFTP block limit")


def expect_error(opcode: int, filename: str, accepted: set[int]) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((ALLOWED, 40000))
        sock.sendto(request_packet(opcode, filename), (SERVER, 69))
        data, _ = receive(sock, time.monotonic() + 2)
        code = error_code(data)
        if code not in accepted:
            raise Rejected("unexpected TFTP ERROR code")
        return code


def drop_count() -> int:
    data = json.loads(command(["nft", "-j", "list", "counter", "ip", TABLE, "denied"]))
    counters = [entry["counter"] for entry in data["nftables"] if "counter" in entry]
    if (
        len(counters) != 1
        or type(counters[0].get("packets")) is not int
        or counters[0]["packets"] < 0
    ):
        raise Rejected("drop counter observation")
    return counters[0]["packets"]


def denied_probe(port: int) -> None:
    if port not in (69, *TRANSFER_PORTS):
        raise Rejected("fixed deny port scope")
    before = drop_count()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((DENIED, 40001))
        sock.settimeout(0.2)
        sock.sendto(request_packet(1, "uneven.bin"), (SERVER, port))
        try:
            sock.recvfrom(517)
        except socket.timeout:
            pass
        else:
            raise Rejected("denied source received a response")
    if drop_count() <= before:
        raise Rejected("denial timeout without a firewall drop")


def write_public(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(fd)
        os.fchown(fd, NOBODY, NOBODY)
    finally:
        os.close(fd)


def public_tree(runtime: Path) -> dict[str, tuple[int, int, int, str]]:
    result = {}
    for name in ("sentinel.bin", "root/uneven.bin", "root/exact.bin"):
        path = runtime / name
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != NOBODY
            or info.st_gid != NOBODY
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise Rejected("synthetic file ownership or mode")
        result[name] = (
            info.st_uid,
            info.st_gid,
            stat.S_IMODE(info.st_mode),
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )
    if {path.name for path in (runtime / "root").iterdir()} != set(FILES):
        raise Rejected("TFTP root gained an unexpected file")
    return result


def stop_process(process: subprocess.Popen[Any]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
    else:
        process.wait(timeout=2)


def child(
    origin_fd: int, runtime_fd: int, expected_parent: int, expected_source: str
) -> dict[str, Any]:
    if os.geteuid() != 0 or SOURCE_SHA256 != expected_source:
        raise Rejected("root and exact copied source required")
    parent_death_signal(expected_parent)
    install_handlers()
    signal.pthread_sigmask(
        signal.SIG_UNBLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM}
    )
    namespace = child_guard(origin_fd)
    runtime = Path(os.readlink(f"/proc/self/fd/{runtime_fd}"))
    info = os.fstat(runtime_fd)
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != 0o700
        or runtime.parent != Path("/tmp")
        or not runtime.name.startswith("transfer-host-rehearsal-")
        or (runtime.stat().st_dev, runtime.stat().st_ino) != (info.st_dev, info.st_ino)
    ):
        raise Rejected("owned private runtime identity")
    account = pwd.getpwnam("nobody")
    if account.pw_uid != NOBODY or account.pw_gid != NOBODY:
        raise Rejected("nobody identity differs")
    print(json.dumps({"event": "isolated", "namespace": namespace}), flush=True)
    daemon = None
    firewall_created = False
    stage = "synthetic_setup"
    failure = None
    result = None
    cleanup = {"daemon": "not_started", "firewall": "not_started"}
    with tempfile.TemporaryFile() as daemon_log:
        try:
            root = runtime / "root"
            root.mkdir(mode=0o700)
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                for name, data in FILES.items():
                    write_public(root / name, data)
                write_public(runtime / "sentinel.bin", SENTINEL)
                os.fchown(root_fd, NOBODY, NOBODY)
            finally:
                os.close(root_fd)
            # The private root-owned parent protects all path setup until the
            # last ownership handoff; no privileged path chown follows it.
            os.fchown(runtime_fd, NOBODY, NOBODY)
            original_files = public_tree(runtime)
            stage = "loopback_setup"
            command(["ip", "address", "replace", "127.0.0.1/8", "dev", "lo"])
            command(["ip", "link", "set", "dev", "lo", "up"])
            stage = "firewall_setup"
            command(
                ["nft", "-f", "-"],
                input_text=f"table ip {TABLE} {{\n counter denied {{ }}\n chain input {{ type filter hook input priority 0; policy accept;\n ip saddr 127.0.0.2 udp dport {{ 69, 51200-51207 }} accept\n udp dport {{ 69, 51200-51207 }} counter name denied drop\n }}\n}}\n",
            )
            firewall_created = True
            stage = "daemon_start"
            daemon_parent = os.getpid()
            daemon = subprocess.Popen(
                dnsmasq_argv(root),
                stdin=subprocess.DEVNULL,
                stdout=daemon_log,
                stderr=daemon_log,
                preexec_fn=lambda: parent_death_signal(daemon_parent),
            )
            stage = "daemon_verification"
            identity = wait_daemon(daemon)
            stage = "transfers"
            transfers = {}
            for name, data in FILES.items():
                observed = rrq(name)
                if (
                    observed["sha256"] != hashlib.sha256(data).hexdigest()
                    or observed["size"] != len(data)
                    or observed["blocks"] != len(data) // 512 + 1
                    or observed["final_empty_block"] != (len(data) % 512 == 0)
                ):
                    raise Rejected("multi-block synthetic transfer mismatch")
                transfers[name] = observed
            stage = "deny_probes"
            for port in (69, *TRANSFER_PORTS):
                denied_probe(port)
            stage = "rejection_probes"
            failures = {
                "missing": expect_error(1, "missing.bin", {1, 2}),
                "traversal": expect_error(1, "../sentinel.bin", {1, 2}),
                "write_request": expect_error(2, "upload.bin", {2, 4}),
            }
            stage = "tree_verification"
            if public_tree(runtime) != original_files or (root / "upload.bin").exists():
                raise Rejected("synthetic tree changed after rejected requests")
            result = {
                "event": "result",
                "isolated_tests_passed": True,
                "namespace": namespace,
                "daemon_identity": identity,
                "transfers": transfers,
                "denied_ports_with_drop_counter": [69, *TRANSFER_PORTS],
                "error_codes": failures,
                "synthetic_tree_unchanged": True,
            }
        except (Exception, KeyboardInterrupt) as error:
            failure = error
        finally:
            for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
                signal.signal(signum, signal.SIG_IGN)
            cleanup_error = None
            if daemon is not None:
                try:
                    stop_process(daemon)
                    cleanup["daemon"] = "verified"
                except Exception as error:
                    cleanup["daemon"] = "failed"
                    cleanup_error = error
            if firewall_created:
                try:
                    if netns() != namespace:
                        raise Rejected("namespace changed before firewall cleanup")
                    command(["nft", "delete", "table", "ip", TABLE])
                    cleanup["firewall"] = "verified"
                except Exception as error:
                    cleanup["firewall"] = "failed"
                    cleanup_error = error
            if failure is not None or cleanup_error is not None:
                cause = failure if failure is not None else cleanup_error
                assert cause is not None
                daemon_log.seek(0)
                log = daemon_log.read(2049).decode("ascii", errors="replace")
                rejected = Rejected("isolated child failed")
                rejected.diagnostics = failure_receipt(
                    cause, stage=stage, cleanup=cleanup, daemon_log=log
                )
                if cleanup_error is not None and failure is not None:
                    rejected.diagnostics["causes"] = (
                        rejected.diagnostics["causes"]
                        + failure_receipt(cleanup_error)["causes"]
                    )[:4]
                raise rejected from cause
    assert result is not None
    return result


def group_members(group: int) -> list[int]:
    result = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) == group:
                result.append(int(entry.name))
        except (OSError, IndexError, ValueError):
            continue
    return result


def namespace_members(namespace: str) -> list[int]:
    result = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if netns(str(entry / "ns/net")) == namespace:
                result.append(int(entry.name))
        except OSError:
            continue
    return result


def stop_group(process: subprocess.Popen[Any], namespace: str | None) -> None:
    for signum, timeout in ((signal.SIGTERM, 2), (signal.SIGKILL, 2)):
        members = group_members(process.pid)
        if members:
            if process.poll() is not None:
                if namespace is None or any(
                    netns(f"/proc/{pid}/ns/net") != namespace for pid in members
                ):
                    raise Rejected("owned supervisor group identity uncertain")
            try:
                os.killpg(process.pid, signum)
            except ProcessLookupError:
                pass
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            continue
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and group_members(process.pid):
            time.sleep(0.01)
        if not group_members(process.pid):
            return
    raise Rejected("owned supervisor group remains")


def cleanup_files(runtime: Path, runtime_fd: int) -> None:
    expected = os.fstat(runtime_fd)
    actual = runtime.lstat()
    if (actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino):
        raise Rejected("owned runtime was replaced")
    try:
        root_fd = os.open(
            "root", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=runtime_fd
        )
    except FileNotFoundError:
        root_fd = None
    if root_fd is not None:
        try:
            for name in (*FILES, "upload.bin"):
                try:
                    os.unlink(name, dir_fd=root_fd)
                except FileNotFoundError:
                    pass
        finally:
            os.close(root_fd)
        os.rmdir("root", dir_fd=runtime_fd)
    for name in ("sentinel.bin", "rehearsal.py"):
        try:
            os.unlink(name, dir_fd=runtime_fd)
        except FileNotFoundError:
            pass
    os.rmdir(runtime)
    if runtime.exists():
        raise Rejected("owned runtime remains")


def isolation_receipt(stdout: str) -> str | None:
    """Retain the first completed guard receipt even if later output is partial."""
    lines = stdout.splitlines()
    if not lines:
        return None
    try:
        value = json.loads(lines[0])
    except ValueError:
        return None
    if (
        not isinstance(value, dict)
        or set(value) != {"event", "namespace"}
        or value["event"] != "isolated"
        or not isinstance(value["namespace"], str)
        or re.fullmatch(r"net:\[[0-9]+\]", value["namespace"]) is None
    ):
        return None
    return value["namespace"]


def events(stdout: str) -> tuple[str | None, dict[str, Any] | None]:
    namespace = None
    result = None
    for line in stdout.splitlines():
        value = json.loads(line)
        if (
            value.get("event") == "isolated"
            and namespace is None
            and re.fullmatch(r"net:\[[0-9]+\]", value.get("namespace", ""))
        ):
            namespace = value["namespace"]
        elif value.get("event") == "result" and result is None:
            result = value
        else:
            raise Rejected("supervisor child output shape")
    return namespace, result


def rehearse() -> dict[str, Any]:
    if os.geteuid() != 0:
        raise Rejected("root required for isolated rehearsal")
    for binary in ("ip", "nft", "ss", "unshare", "dnsmasq"):
        if shutil.which(binary) is None:
            error = Rejected("required installed rehearsal tool missing")
            error.diagnostics = failure_receipt(error, stage="required_tool_" + binary)
            raise error
    install_handlers()
    before = host_snapshot()
    origin_fd = None
    runtime = None
    runtime_fd = None
    process = None
    namespace = None
    result = None
    failure = None
    child_stderr = ""
    stage = "runtime_acquisition"
    cleanup = {
        "process_group": "not_started",
        "namespace": "not_verified",
        "runtime": "not_started",
    }
    try:
        # Defer termination delivery until each acquired handle is recorded.
        blocked = {signal.SIGHUP, signal.SIGINT, signal.SIGTERM}
        prior_mask = signal.pthread_sigmask(signal.SIG_BLOCK, blocked)
        try:
            origin_fd = os.open("/proc/self/ns/net", os.O_RDONLY)
            runtime = Path(
                tempfile.mkdtemp(prefix="transfer-host-rehearsal-", dir="/tmp")
            )
            runtime_fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, prior_mask)
        stage = "source_copy"
        source = SOURCE.read_bytes()
        if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
            raise Rejected("rehearsal source drift")
        fd = os.open(
            runtime / "rehearsal.py",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        with os.fdopen(fd, "wb") as output:
            output.write(source)
            output.flush()
            os.fsync(output.fileno())
        stage = "child_start"
        prior_mask = signal.pthread_sigmask(signal.SIG_BLOCK, blocked)
        try:
            process = subprocess.Popen(
                [
                    "unshare",
                    "--net",
                    sys.executable,
                    str(runtime / "rehearsal.py"),
                    "--_child",
                    "--_origin-fd",
                    str(origin_fd),
                    "--_runtime-fd",
                    str(runtime_fd),
                    "--_parent",
                    str(os.getpid()),
                    "--_source-sha256",
                    SOURCE_SHA256,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                pass_fds=(origin_fd, runtime_fd),
                start_new_session=True,
            )
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, prior_mask)
        stage = "child_wait"
        try:
            stdout, child_stderr = process.communicate(timeout=35)
        except subprocess.TimeoutExpired as error:
            stdout = (
                (error.output or b"").decode()
                if isinstance(error.output, bytes)
                else (error.output or "")
            )
            namespace = isolation_receipt(stdout)
            _, result = events(stdout)
            raise Rejected("outer rehearsal deadline") from error
        namespace = isolation_receipt(stdout)
        _, result = events(stdout)
        if (
            process.returncode != 0
            or namespace is None
            or result is None
            or result.get("namespace") != namespace
            or result.get("isolated_tests_passed") is not True
        ):
            raise Rejected("isolated child did not complete")
    except (Exception, KeyboardInterrupt) as error:
        failure = error
    finally:
        # Further termination signals cannot interrupt bounded cleanup; SIGKILL
        # and host failure remain explicitly outside this guarantee.
        for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, signal.SIG_IGN)
        try:
            if process is not None:
                if namespace is None:
                    # Interrupted communicate retains buffered output. Recover
                    # only the completed guard receipt under the cleanup signal
                    # guard; this cannot turn a failed run into a passing run.
                    try:
                        recovered, child_stderr = process.communicate(timeout=0.2)
                    except subprocess.TimeoutExpired as error:
                        recovered = error.output or ""
                    except Exception:
                        recovered = ""
                    if isinstance(recovered, bytes):
                        recovered = recovered.decode("utf-8", errors="replace")
                    namespace = isolation_receipt(recovered)
                try:
                    stop_group(process, namespace)
                    cleanup["process_group"] = "verified"
                except Exception as error:
                    cleanup["process_group"] = "failed"
                    failure = error
            if namespace is not None:
                try:
                    if namespace_members(namespace):
                        raise Rejected("rehearsal namespace still has processes")
                    cleanup["namespace"] = "verified"
                except Exception as error:
                    cleanup["namespace"] = "failed"
                    failure = error
            try:
                if runtime is not None:
                    if runtime_fd is None:
                        # Acquisition failed before any child or files existed.
                        # rmdir refuses anything other than the owned empty dir.
                        os.rmdir(runtime)
                    else:
                        cleanup_files(runtime, runtime_fd)
                    cleanup["runtime"] = "verified"
            except Exception as error:
                cleanup["runtime"] = "failed"
                failure = error
        finally:
            if process is not None:
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
            if runtime_fd is not None:
                os.close(runtime_fd)
            if origin_fd is not None:
                os.close(origin_fd)
    try:
        after = host_snapshot()
        comparison = {key: before[key] == after[key] for key in before}
        if not all(comparison.values()) or result is None:
            if failure is None:
                failure = Rejected("normalized host network observations changed")
                stage = "host_comparison"
    except Exception as error:
        failure = error
        stage = "host_comparison"
        comparison = {}
    if failure is not None:
        rejected = Rejected("isolated rehearsal failed after cleanup")
        rejected.diagnostics = failure_receipt(
            failure,
            stage=stage,
            cleanup=cleanup,
            child_failure=child_failure_receipt(child_stderr),
        )
        raise rejected from failure
    return {
        "schema": 1,
        "rehearsal_passed": True,
        "source_sha256": SOURCE_SHA256,
        "child": result,
        "owned_runtime_removed": True,
        "owned_process_group_remaining": 0,
        "namespace_processes_remaining": 0,
        "host_component_comparison": comparison,
        "normalization_exclusions": list(NORMALIZATION_EXCLUSIONS),
        "device_restore_verified": False,
        "switch_tftp_path_verified": False,
        "rescue_independence_verified": False,
        "laptop_offline_recovery_verified": False,
    }


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Rejected("fixed rehearsal arguments required")


def main() -> int:
    parser = Parser(description=__doc__)
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--_child", action="store_true", help=argparse.SUPPRESS)
    for name in ("origin-fd", "runtime-fd", "parent"):
        parser.add_argument("--_" + name, type=int, help=argparse.SUPPRESS)
    parser.add_argument("--_source-sha256", help=argparse.SUPPRESS)
    try:
        args = parser.parse_args()
        private = (args._origin_fd, args._runtime_fd, args._parent, args._source_sha256)
        if (
            args._child
            and not args.rehearse
            and all(value is not None for value in private)
        ):
            report = child(*private)
        elif (
            args.rehearse
            and not args._child
            and all(value is None for value in private)
        ):
            report = rehearse()
        else:
            raise Rejected("explicit isolated rehearsal mode required")
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        diagnostics = error.diagnostics if isinstance(error, Rejected) else None
        print(
            json.dumps(diagnostics or failure_receipt(error), sort_keys=True),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
