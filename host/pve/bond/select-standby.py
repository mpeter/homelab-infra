#!/usr/bin/env python3
"""Select nic5 briefly and require correlated guest and switch evidence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Protocol

INTERFACES_SHA256 = "f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c"
USB_MAC = "3c:18:a0:44:1e:95"
FEDORA_IP = "192.168.0.114"
FEDORA_MAC = "bc:24:11:f0:d6:4d"
GATEWAY_IP = "192.168.0.1"
DNS_NAME = "example.com"
SWITCH_PORT = "1/2/6"
MAX_HOLD_SECONDS = 90
MAX_CAPTURE_PACKETS = 4096
MAX_CAPTURE_BYTES = 1_048_576
MAX_EVIDENCE_BYTES = 16_384
MAX_DECODE_OUTPUT_BYTES = 1_048_576
COUNTERS = ("rx_packets", "tx_packets", "rx_bytes", "tx_bytes")
TERMINATION_SIGNALS = (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
_RESTORATION_IN_PROGRESS = False
_RESTORATION_FINISHED = False
_DEFERRED_SIGNALS: list[int] = []


class Rejected(ValueError):
    """The requested transient selection is unsafe or lacks evidence."""


def handle_termination(signum: int, _frame: Any) -> None:
    if _RESTORATION_IN_PROGRESS or _RESTORATION_FINISHED:
        _DEFERRED_SIGNALS.append(signum)
        return
    raise Rejected(f"received {signal.Signals(signum).name}; restoring nic0")


def install_termination_handlers() -> None:
    for signum in TERMINATION_SIGNALS:
        signal.signal(signum, handle_termination)


class Host(Protocol):
    def read(self, path: Path) -> bytes: ...

    def command(self, argv: list[str], timeout: int = 10) -> str: ...

    def set_active(self, member: str) -> None: ...


class BondControl(Protocol):
    def set_active(self, member: str) -> None: ...

    def active_member(self) -> str: ...


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Rejected(message)


def command(argv: list[str], timeout: int = 10) -> str:
    result = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
    require(result.returncode == 0, "read-only command failed")
    require(not result.stderr.strip(), "read-only command reported a diagnostic")
    return result.stdout.decode("utf-8", errors="strict")


def read(root: Path, path: str) -> bytes:
    return (root / path.lstrip("/")).read_bytes()


class SystemHost:
    def __init__(self, root: Path = Path("/")) -> None:
        self.root = root

    def read(self, path: Path) -> bytes:
        return path.read_bytes()

    def command(self, argv: list[str], timeout: int = 10) -> str:
        return command(argv, timeout)

    def set_active(self, member: str) -> None:
        require(member in {"nic0", "nic5"}, "invalid active member")
        path = self.root / "sys/class/net/bond0/bonding/active_slave"
        path.write_text(f"{member}\n", encoding="ascii")

    def active_member(self) -> str:
        path = self.root / "sys/class/net/bond0/bonding/active_slave"
        return path.read_text(encoding="ascii").strip()


def decode(value: bytes, message: str) -> str:
    try:
        return value.decode("utf-8").strip()
    except UnicodeDecodeError as error:
        raise Rejected(message) from error


def parse_bond(raw: str) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    sections = raw.split("Slave Interface: ")
    require(len(sections) == 3, "bond member count drift")
    header = fields(sections[0])
    slaves: dict[str, dict[str, str]] = {}
    for section in sections[1:]:
        lines = section.splitlines()
        require(bool(lines) and lines[0] not in slaves, "duplicate bond member")
        slaves[lines[0]] = fields("\n".join(lines[1:]))
    require(set(slaves) == {"nic0", "nic5"}, "bond membership drift")
    return header, slaves


def fields(raw: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for line in raw.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            require(key not in parsed, "duplicate bond field")
            parsed[key] = value
    return parsed


def parse_json(text: str, message: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise Rejected(message) from error


def index_interfaces(records: Any) -> dict[str, dict[str, Any]]:
    require(isinstance(records, list), "complete interface evidence required")
    indexed: dict[str, dict[str, Any]] = {}
    for record in records:
        require(
            isinstance(record, dict) and isinstance(record.get("ifname"), str),
            "interface identity missing",
        )
        name = record["ifname"]
        require(name not in indexed, "duplicate interface")
        indexed[name] = record
    required = {"nic0", "nic1", "nic5", "bond0", "vmbr0"}
    require(required <= indexed.keys(), "required interface missing")
    return indexed


def read_counters(host: Host, root: Path) -> dict[str, dict[str, int]]:
    values: dict[str, dict[str, int]] = {}
    for device in ("nic0", "nic5"):
        values[device] = {}
        for counter in COUNTERS:
            raw = decode(
                host.read(root / f"sys/class/net/{device}/statistics/{counter}"),
                "NIC counter unavailable",
            )
            require(raw.isascii() and raw.isdecimal(), "noncanonical NIC counter")
            values[device][counter] = int(raw)
    return values


def usb_identity(host: Host, root: Path) -> None:
    device = root / "sys/class/net/nic1/device"
    require(device.is_symlink(), "USB management device unavailable")
    resolved = device.resolve()
    require(resolved.is_relative_to(root / "sys/devices"), "USB device path drift")
    driver = device / "driver"
    require(
        driver.is_symlink() and driver.resolve().name == "r8152", "USB driver drift"
    )
    physical = resolved.parent
    require(
        (physical / "idVendor").read_text(encoding="ascii").strip() == "0bda"
        and (physical / "idProduct").read_text(encoding="ascii").strip() == "8153",
        "USB hardware identity drift",
    )
    info = host.command(["ethtool", "-i", "nic1"])
    require(
        "driver: r8152\n" in info and "bus-info: usb-0000:00:1a.0-1.4\n" in info,
        "USB controller path drift",
    )


def with_nic5_selected(
    host: BondControl, action: Callable[[float], Any], hold_seconds: int
) -> Any:
    global _RESTORATION_FINISHED, _RESTORATION_IN_PROGRESS
    _RESTORATION_FINISHED = False
    _RESTORATION_IN_PROGRESS = False
    _DEFERRED_SIGNALS.clear()
    deadline = time.monotonic() + hold_seconds
    restore_errors: list[Exception] = []

    def watchdog_restore() -> None:
        try:
            host.set_active("nic0")
        except Exception as error:
            restore_errors.append(error)

    watchdog = threading.Timer(hold_seconds, watchdog_restore)
    watchdog.daemon = True
    try:
        watchdog.start()
        host.set_active("nic5")
        result = action(deadline)
        require(
            time.monotonic() < deadline, "standby interval exceeded its hard deadline"
        )
        return result
    finally:
        _RESTORATION_IN_PROGRESS = True
        blocked = signal.pthread_sigmask(signal.SIG_BLOCK, set(TERMINATION_SIGNALS))
        restore_error: Exception | None = None
        try:
            host.set_active("nic0")
            require(host.active_member() == "nic0", "nic0 restoration read-back failed")
        except Exception as error:
            restore_error = error
        if restore_error is None:
            watchdog.cancel()
        if watchdog.is_alive():
            watchdog.join()
        try:
            require(host.active_member() == "nic0", "nic0 restoration read-back failed")
        except Exception as error:
            if restore_error is None:
                restore_error = error
        _RESTORATION_FINISHED = True
        _RESTORATION_IN_PROGRESS = False
        signal.pthread_sigmask(signal.SIG_SETMASK, blocked)
        if restore_error is not None:
            raise Rejected(
                f"nic0 restoration write/read-back failed: {restore_error}"
            ) from restore_error
        if restore_errors:
            raise Rejected(f"nic0 watchdog restoration failed: {restore_errors[0]}")
        if _DEFERRED_SIGNALS:
            names = ", ".join(signal.Signals(item).name for item in _DEFERRED_SIGNALS)
            raise Rejected(f"received {names}; nic0 restored and read back")


def snapshot(host: Host, root: Path, guest_snapshotter: Any) -> dict[str, Any]:
    interfaces = host.read(root / "etc/network/interfaces")
    require(
        hashlib.sha256(interfaces).hexdigest() == INTERFACES_SHA256,
        "accepted USB-management interfaces hash drift",
    )
    pending = root / "etc/network/interfaces.new"
    includes = root / "etc/network/interfaces.d"
    require(
        not pending.exists() and not pending.is_symlink(), "pending interfaces file"
    )
    require(
        includes.is_dir() and not list(includes.iterdir()),
        "included interfaces drift",
    )
    links = index_interfaces(
        parse_json(host.command(["ip", "-j", "link", "show"]), "link evidence invalid")
    )
    addresses = index_interfaces(
        parse_json(
            host.command(["ip", "-j", "address", "show"]), "address evidence invalid"
        )
    )
    routes = parse_json(
        host.command(["ip", "-j", "-4", "route", "show", "default"]),
        "route evidence invalid",
    )
    bond_raw = decode(
        host.read(root / "proc/net/bonding/bond0"), "bond state unavailable"
    )
    header, slaves = parse_bond(bond_raw)
    active = decode(
        host.read(root / "sys/class/net/bond0/bonding/active_slave"),
        "active member unavailable",
    )
    speeds: dict[str, int] = {}
    carriers: dict[str, int] = {}
    for device, speed in (("nic0", 10000), ("nic5", 40000)):
        carrier = decode(
            host.read(root / f"sys/class/net/{device}/carrier"), "carrier unavailable"
        )
        current_speed = decode(
            host.read(root / f"sys/class/net/{device}/speed"), "speed unavailable"
        )
        require(
            carrier == "1" and current_speed == str(speed),
            "bond member link health drift",
        )
        require(slaves[device].get("MII Status") == "up", "bond member carrier drift")
        carriers[device] = int(carrier)
        speeds[device] = int(current_speed)
    require(
        header.get("Bonding Mode") == "fault-tolerance (active-backup)"
        and header.get("Primary Slave") == "nic0 (primary_reselect always)"
        and header.get("MII Status") == "up"
        and header.get("MII Polling Interval (ms)") == "100"
        and header.get("Currently Active Slave") == active,
        "bond policy/active-slave disagreement",
    )
    for name, master in (
        ("nic0", "bond0"),
        ("nic5", "bond0"),
        ("bond0", "vmbr0"),
        ("vmbr0", None),
        ("nic1", None),
    ):
        link = links[name]
        require(
            link.get("master") == master
            and link.get("mtu") == 1500
            and {"UP", "LOWER_UP"} <= set(link.get("flags", [])),
            "link ownership, MTU or state drift",
        )
    require(
        links["nic1"].get("address", "").lower() == USB_MAC, "USB NIC identity drift"
    )
    require(links["nic1"].get("operstate") == "UP", "USB management link down")
    usb_identity(host, root)
    ipv4 = [
        item
        for item in addresses["nic1"].get("addr_info", [])
        if item.get("family") == "inet"
    ]
    require(
        len(ipv4) == 1
        and ipv4[0].get("local") == "192.168.0.190"
        and ipv4[0].get("prefixlen") == 24,
        "USB management address drift",
    )
    require(
        all(
            item.get("family") != "inet"
            for name in ("nic0", "nic5", "bond0", "vmbr0")
            for item in addresses[name].get("addr_info", [])
        ),
        "management address ownership drift",
    )
    require(
        isinstance(routes, list)
        and len(routes) == 1
        and routes[0].get("dst") == "default"
        and routes[0].get("gateway") == GATEWAY_IP
        and routes[0].get("dev") == "nic1",
        "USB management route drift",
    )
    guests = guest_snapshotter(root)
    statuses = {vm: host.command(["qm", "status", vm]).strip() for vm in ("100", "200")}
    require(
        all(status == "status: running" for status in statuses.values()),
        "guest status drift",
    )
    return {
        "interfaces_sha256": hashlib.sha256(interfaces).hexdigest(),
        "links": {
            name: {
                "address": links[name].get("address"),
                "master": links[name].get("master"),
                "mtu": links[name].get("mtu"),
                "operstate": links[name].get("operstate"),
                "flags": sorted(links[name].get("flags", [])),
            }
            for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
        },
        "addresses": {
            name: addresses[name].get("addr_info", [])
            for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
        },
        "routes": routes,
        "bond_header": header,
        "bond_slaves": slaves,
        "active": active,
        "carriers": carriers,
        "speeds": speeds,
        "counters": read_counters(host, root),
        "guests": guests,
        "guest_status": statuses,
    }


def stable(before: dict[str, Any], current: dict[str, Any], active: str) -> None:
    for key in (
        "interfaces_sha256",
        "links",
        "addresses",
        "routes",
        "carriers",
        "speeds",
        "guests",
        "guest_status",
    ):
        require(current[key] == before[key], f"{key.replace('_', ' ')} changed")
    before_header = dict(before["bond_header"])
    current_header = dict(current["bond_header"])
    before_active = before_header.pop("Currently Active Slave", None)
    current_active = current_header.pop("Currently Active Slave", None)
    require(before_header == current_header, "bond policy changed")
    require(
        before_active == before["active"] and current_active == active,
        "bond active member drift",
    )
    require(current["active"] == active, "active member read-back mismatch")
    require(current["bond_slaves"] == before["bond_slaves"], "bond slave data changed")


def parse_timestamp(value: Any) -> datetime:
    require(isinstance(value, str), "evidence timestamp missing")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Rejected("evidence timestamp invalid") from error
    require(stamp.tzinfo is not None, "evidence timestamp must include timezone")
    return stamp.astimezone(timezone.utc)


def validate_evidence(evidence: Any, start: datetime, end: datetime) -> dict[str, Any]:
    require(
        isinstance(evidence, dict) and set(evidence) == {"fedora", "switch"},
        "complete traffic and switch evidence required",
    )
    guest = evidence["fedora"]
    switch = evidence["switch"]
    require(
        isinstance(guest, dict) and isinstance(switch, dict),
        "evidence objects required",
    )
    guest_fields = {
        "observed_at",
        "source_interface",
        "source_address",
        "source_mac",
        "traffic_receipt_sha256",
        "dns_receipt_sha256",
        "gateway_tcp_443",
        "dns_server",
        "dns_cache_disabled",
        "dns_query_name",
        "dns_network_answer",
        "https_url",
        "https_status",
        "https_tls_verified",
        "https_peer_address",
    }
    switch_fields = {
        "observed_at",
        "mac",
        "mac_table_receipt_sha256",
        "port",
        "vlan",
        "forwarding",
    }
    require(
        set(guest) == guest_fields and set(switch) == switch_fields,
        "unexpected evidence fields",
    )
    require(
        isinstance(guest["source_interface"], str)
        and isinstance(guest["source_address"], str)
        and isinstance(guest["source_mac"], str)
        and isinstance(guest["traffic_receipt_sha256"], str)
        and isinstance(guest["dns_receipt_sha256"], str)
        and isinstance(guest["dns_server"], str)
        and isinstance(guest["dns_query_name"], str)
        and isinstance(guest["https_url"], str)
        and isinstance(guest["https_peer_address"], str)
        and type(guest["gateway_tcp_443"]) is bool
        and type(guest["dns_cache_disabled"]) is bool
        and type(guest["dns_network_answer"]) is bool
        and type(guest["https_status"]) is int
        and type(guest["https_tls_verified"]) is bool
        and isinstance(switch["mac"], str)
        and isinstance(switch["mac_table_receipt_sha256"], str)
        and isinstance(switch["port"], str)
        and type(switch["vlan"]) is int
        and type(switch["forwarding"]) is bool,
        "evidence field types invalid",
    )
    for digest in (
        guest["traffic_receipt_sha256"],
        guest["dns_receipt_sha256"],
        switch["mac_table_receipt_sha256"],
    ):
        require(
            len(digest) == 64
            and all(character in "0123456789abcdef" for character in digest),
            "evidence receipt SHA-256 invalid",
        )
    guest_time = parse_timestamp(guest["observed_at"])
    switch_time = parse_timestamp(switch["observed_at"])
    require(
        start <= guest_time <= end and start <= switch_time <= end,
        "evidence is outside the active capture window",
    )
    peer = guest["https_peer_address"]
    require(isinstance(peer, str), "HTTPS peer address invalid")
    try:
        address = ipaddress.ip_address(peer)
    except ValueError as error:
        raise Rejected("HTTPS peer address invalid") from error
    require(
        address.version == 4 and address.is_global,
        "HTTPS peer must be a public IPv4 address",
    )
    require(
        guest["source_address"] == FEDORA_IP
        and guest["source_interface"] == "eth0"
        and str(guest["source_mac"]).lower() == FEDORA_MAC
        and guest["gateway_tcp_443"] is True
        and guest["dns_server"] == GATEWAY_IP
        and guest["dns_cache_disabled"] is True
        and guest["dns_query_name"].rstrip(".").lower() == DNS_NAME
        and guest["dns_network_answer"] is True
        and guest["https_url"] == f"https://{DNS_NAME}/"
        and guest["https_status"] == 200
        and guest["https_tls_verified"] is True,
        "Fedora gateway, network DNS or verified WAN probe failed",
    )
    require(
        str(switch["mac"]).lower() == FEDORA_MAC
        and switch["port"] == SWITCH_PORT
        and switch["vlan"] == 1
        and switch["forwarding"] is True,
        "Fedora MAC was not learned forwarding on the standby switch port",
    )
    return {
        "fedora_at": guest_time.isoformat(),
        "traffic_receipt_sha256": guest["traffic_receipt_sha256"],
        "dns_receipt_sha256": guest["dns_receipt_sha256"],
        "switch_at": switch_time.isoformat(),
        "mac_table_receipt_sha256": switch["mac_table_receipt_sha256"],
    }


def packet_counts(
    text: str, wan_ip: str, start: datetime, end: datetime
) -> dict[str, int]:
    gateway = 0
    dns = 0
    wan = 0
    packet_pattern = re.compile(
        r"^\s*(\d+(?:\.\d+)?)\s+([0-9a-f:]{17})\s+>\s+"
        r"[0-9a-f:]{17},\s+ethertype IPv4(?: \(0x0800\))?,\s+length \d+:\s+"
        r"([0-9.]+)\.(\d+)\s+>\s+([0-9.]+)\.(\d+):",
        re.IGNORECASE,
    )
    for line in text.splitlines():
        match = packet_pattern.search(line)
        if match is None:
            continue
        packet_timestamp = float(match.group(1))
        require(math.isfinite(packet_timestamp), "captured packet timestamp is invalid")
        try:
            packet_time = datetime.fromtimestamp(packet_timestamp, timezone.utc)
        except (OSError, OverflowError, ValueError) as error:
            raise Rejected("captured packet timestamp is invalid") from error
        source_mac, source_ip, _, destination_ip, destination_port = match.groups()[1:]
        if source_ip != FEDORA_IP:
            continue
        if not start <= packet_time <= end:
            continue
        require(
            source_mac.lower() == FEDORA_MAC,
            "captured nic5 frame source MAC differs from Fedora",
        )
        if destination_ip == GATEWAY_IP and destination_port == "443":
            gateway += 1
        if destination_ip == GATEWAY_IP and destination_port == "53":
            dns += 1
        if destination_ip == wan_ip and destination_port == "443":
            wan += 1
    require(
        gateway > 0 and dns > 0 and wan > 0,
        "nic5 capture lacks Fedora gateway/DNS/WAN packets",
    )
    return {"gateway_tcp_443": gateway, "dns": dns, "wan_https": wan}


def validate_capture_decode(
    capture_path: Path, returncode: int, stdout: bytes, stderr: bytes
) -> str:
    require(returncode == 0, "packet capture decode failed")
    require(
        len(stdout) <= MAX_DECODE_OUTPUT_BYTES,
        "packet capture decode output exceeded its byte limit",
    )
    expected = (
        f"reading from file {capture_path}, link-type EN10MB (Ethernet), "
        "snapshot length 64"
    )
    try:
        diagnostics = stderr.decode("utf-8", errors="strict").splitlines()
        output = stdout.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise Rejected("packet capture decode output is not UTF-8") from error
    require(
        diagnostics == [expected],
        "packet capture decode reported unexpected diagnostics",
    )
    return output


def decode_capture(path: Path) -> str:
    info = path.stat()
    require(
        stat.S_ISREG(info.st_mode)
        and info.st_uid == 0
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_size <= MAX_CAPTURE_BYTES,
        "private packet capture is missing or exceeded its byte limit",
    )
    try:
        result = subprocess.run(
            [
                "tcpdump",
                "-c",
                str(MAX_CAPTURE_PACKETS),
                "-e",
                "-nn",
                "-tt",
                "-r",
                str(path),
            ],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise Rejected("packet capture decode exceeded its time limit") from error
    return validate_capture_decode(
        path, result.returncode, result.stdout, result.stderr
    )


def evidence_from_file(path: Path, timeout: int) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            info = path.lstat()
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == 0
                and stat.S_IMODE(info.st_mode) == 0o600,
                "evidence file must be a root-owned 0600 regular file",
            )
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                opened = os.fstat(stream.fileno())
                require(
                    (opened.st_dev, opened.st_ino) == (info.st_dev, info.st_ino),
                    "evidence file changed during open",
                )
                raw = stream.read(MAX_EVIDENCE_BYTES + 1)
            current = path.lstat()
            require(
                (current.st_dev, current.st_ino) == (info.st_dev, info.st_ino),
                "evidence file replaced during read",
            )
            require(
                len(raw) <= MAX_EVIDENCE_BYTES, "evidence JSON exceeded its byte limit"
            )
            if raw.endswith(b"\n"):
                return parse_json(raw.decode("utf-8"), "evidence JSON invalid")
        except FileNotFoundError:
            pass
        time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    raise Rejected("timed out waiting for Fedora and switch evidence file")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hold-seconds", type=int, default=60)
    parser.add_argument("--root", type=Path, default=Path("/"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    require(
        1 <= args.hold_seconds <= MAX_HOLD_SECONDS,
        "hold must be between 1 and 90 seconds",
    )
    require(os.geteuid() == 0, "run as root on the PVE host")
    require(socket.gethostname() == "pve", "expected PVE host")
    require(args.root == Path("/"), "alternate roots are test-only")
    require(
        shutil.which("tcpdump") is not None,
        "tcpdump is required; no package installation is attempted",
    )
    checker = load_guest_checker(Path(__file__).resolve().with_name("check-bond.py"))
    host = SystemHost(args.root)
    before = snapshot(host, args.root, checker.guest_snapshot)
    require(before["active"] == "nic0", "nic0 must be active before selection")
    capture_fd, capture_name = tempfile.mkstemp(
        prefix="nic5-probe-", suffix=".pcap", dir="/run"
    )
    os.fchmod(capture_fd, stat.S_IRUSR | stat.S_IWUSR)
    os.close(capture_fd)
    capture_path = Path(capture_name)
    evidence_fd, evidence_name = tempfile.mkstemp(
        prefix="nic5-evidence-", suffix=".json", dir="/run"
    )
    os.fchmod(evidence_fd, stat.S_IRUSR | stat.S_IWUSR)
    os.close(evidence_fd)
    evidence_path = Path(evidence_name)
    try:
        capture = subprocess.Popen(
            [
                "tcpdump",
                "-U",
                "-c",
                str(MAX_CAPTURE_PACKETS),
                "-n",
                "-e",
                "-i",
                "nic5",
                "-s",
                "64",
                "-w",
                str(capture_path),
                f"src host {FEDORA_IP} and ((host {GATEWAY_IP} and (tcp port 443 or port 53)) or (tcp dst port 443 and not dst host {GATEWAY_IP}))",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError:
        capture_path.unlink(missing_ok=True)
        evidence_path.unlink(missing_ok=True)
        raise
    apply_error: Exception | None = None
    result: dict[str, Any] = {}

    def collect_selected_evidence(deadline: float) -> dict[str, Any]:
        def check_deadline() -> None:
            require(
                time.monotonic() < deadline,
                "standby interval exceeded its hard deadline",
            )

        time.sleep(0.5)
        check_deadline()
        require(capture.poll() is None, "nic5 packet capture failed to start")
        selected_snapshot = snapshot(host, args.root, checker.guest_snapshot)
        stable(before, selected_snapshot, "nic5")
        selected_counters = selected_snapshot["counters"]
        start = datetime.now(timezone.utc)
        print(
            json.dumps(
                {
                    "status": "nic5_selected",
                    "hold_seconds": args.hold_seconds,
                    "fedora_ip": FEDORA_IP,
                    "fedora_mac": FEDORA_MAC,
                    "brocade_standby_port": SWITCH_PORT,
                    "evidence_file": str(evidence_path),
                    "instructions": "During this window, collect current Fedora gateway/DNS/HTTPS proof and Brocade MAC-learning read-back; atomically write the exact evidence JSON described in select-standby-evidence.md.",
                }
            ),
            flush=True,
        )
        evidence = evidence_from_file(
            evidence_path, max(0, int(deadline - time.monotonic()))
        )
        check_deadline()
        end = datetime.now(timezone.utc)
        observed = snapshot(host, args.root, checker.guest_snapshot)
        check_deadline()
        stable(before, observed, "nic5")
        require(
            any(
                observed["counters"]["nic5"][key] > selected_counters["nic5"][key]
                for key in ("tx_packets", "tx_bytes")
            ),
            "nic5 transmit counters did not increase",
        )
        require(
            observed["counters"]["nic5"]["rx_packets"]
            >= selected_counters["nic5"]["rx_packets"]
            and observed["counters"]["nic5"]["rx_bytes"]
            >= selected_counters["nic5"]["rx_bytes"],
            "nic5 receive counters regressed",
        )
        parsed = validate_evidence(evidence, start, end)
        stop_capture(capture)
        check_deadline()
        packet_output = decode_capture(capture_path)
        check_deadline()
        packets = packet_counts(
            packet_output, evidence["fedora"]["https_peer_address"], start, end
        )
        return {
            "guest_probe": parsed,
            "switch_learning": "Fedora MAC learned on Brocade 1/2/6, VLAN 1 forwarding",
            "nic5_counter_deltas": {
                device: {
                    key: observed["counters"][device][key]
                    - selected_counters[device][key]
                    for key in COUNTERS
                }
                for device in ("nic0", "nic5")
            },
            "nic5_captured_packets": packets,
        }

    install_termination_handlers()
    try:
        result = with_nic5_selected(host, collect_selected_evidence, args.hold_seconds)
    except Exception as error:
        apply_error = error
    finally:
        try:
            stop_capture(capture)
        except Exception as error:
            if apply_error is None:
                apply_error = error
        try:
            capture_path.unlink(missing_ok=True)
        except OSError:
            if apply_error is None:
                apply_error = Rejected("temporary packet capture could not be removed")
        try:
            evidence_path.unlink(missing_ok=True)
        except OSError:
            if apply_error is None:
                apply_error = Rejected("temporary evidence file could not be removed")
    try:
        restored = snapshot(host, args.root, checker.guest_snapshot)
        require(
            restored["active"] == "nic0",
            "restoration uncertainty: nic0 was not read back active",
        )
        stable(before, restored, "nic0")
        require(
            restored["counters"] == before["counters"]
            or all(
                restored["counters"][device][key] >= before["counters"][device][key]
                for device in ("nic0", "nic5")
                for key in COUNTERS
            ),
            "restoration uncertainty: counters regressed",
        )
    except Exception as error:
        raise Rejected(f"restoration uncertainty: {error}") from error
    if apply_error is not None:
        raise Rejected(
            f"selection acceptance failed; nic0 restored and read back: {apply_error}"
        ) from apply_error
    print(
        json.dumps(
            {"status": "passed", "restored_active": "nic0", **result}, sort_keys=True
        )
    )
    return 0


def stop_capture(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            _, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise Rejected("packet capture did not stop cleanly")
    else:
        _, stderr = process.communicate()
    require(process.returncode in (0, 130), "packet capture failed")
    require(
        not stderr.strip() or "packets captured" in stderr,
        "packet capture reported an error",
    )


def load_guest_checker(path: Path) -> Any:
    import importlib.util

    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("bond_guest_checker", path)
    if spec is None or spec.loader is None:
        raise Rejected("guest ownership checker unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, Rejected, subprocess.SubprocessError) as error:
        print(f"REJECTED: {error}", file=sys.stderr)
        raise SystemExit(1)
