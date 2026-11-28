"""Offline gates for the transient standby selection helper."""

from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import socket
import struct
import subprocess
import shutil
import sys
import textwrap
from typing import Any

import pytest

SCRIPT = Path(__file__).with_name("select-standby.py")
SPEC = importlib.util.spec_from_file_location("select_standby", SCRIPT)
assert SPEC and SPEC.loader
standby = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(standby)


@pytest.fixture
def snapshot_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, dict[str, Any]]:
    network = tmp_path / "etc/network"
    network.mkdir(parents=True)
    (network / "interfaces.d").mkdir()
    (network / "interfaces").write_bytes(
        (SCRIPT.parent.parent / "usb-management/interfaces").read_bytes()
    )
    bond = tmp_path / "proc/net/bonding"
    bond.mkdir(parents=True)
    (bond / "bond0").write_text(
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        "Currently Active Slave: nic0\n"
        "MII Status: up\nMII Polling Interval (ms): 100\n"
        "Slave Interface: nic0\nMII Status: up\n"
        "Slave Interface: nic5\nMII Status: up\n"
    )
    for name, speed in (("nic0", 10000), ("nic5", 40000)):
        device = tmp_path / f"sys/class/net/{name}"
        (device / "statistics").mkdir(parents=True)
        (device / "carrier").write_text("1\n")
        (device / "speed").write_text(f"{speed}\n")
        for counter in standby.COUNTERS:
            (device / f"statistics/{counter}").write_text("0\n")
    active = tmp_path / "sys/class/net/bond0/bonding"
    active.mkdir(parents=True)
    (active / "active_slave").write_text("nic0\n")
    usb = tmp_path / "sys/devices/usb/1-1/1-1:1.0"
    usb.mkdir(parents=True)
    (usb.parent / "idVendor").write_text("0bda\n")
    (usb.parent / "idProduct").write_text("8153\n")
    driver = tmp_path / "sys/bus/usb/drivers/r8152"
    driver.mkdir(parents=True)
    (usb / "driver").symlink_to(driver)
    nic1 = tmp_path / "sys/class/net/nic1"
    nic1.mkdir(parents=True)
    (nic1 / "device").symlink_to(usb)
    outputs: dict[str, Any] = {
        "link": [
            {
                "ifname": name,
                "master": master,
                "mtu": 1500,
                "flags": ["UP", "LOWER_UP"],
                "operstate": "UP",
                "address": standby.USB_MAC if name == "nic1" else "00:00:00:00:00:01",
            }
            for name, master in (
                ("nic0", "bond0"),
                ("nic5", "bond0"),
                ("bond0", "vmbr0"),
                ("vmbr0", None),
                ("nic1", None),
            )
        ],
        "address": [
            {"ifname": name, "addr_info": []}
            for name in ("nic0", "nic5", "bond0", "vmbr0", "nic1")
        ],
        "route": [{"dst": "default", "gateway": standby.GATEWAY_IP, "dev": "nic1"}],
    }
    outputs["address"][-1]["addr_info"] = [
        {"family": "inet", "local": "192.168.0.190", "prefixlen": 24}
    ]

    def command(argv: list[str], timeout: int = 10) -> str:
        if argv[0] == "qm":
            return "status: running\n"
        if argv[0] == "ethtool":
            return "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n"
        return json.dumps(outputs[argv[3] if "-4" in argv else argv[2]])

    host = standby.SystemHost(tmp_path)
    monkeypatch.setattr(host, "command", command)
    return host, outputs


@pytest.mark.parametrize("name", ["nic0", "nic5", "bond0", "vmbr0"])
def test_snapshot_accepts_ipv6_only_guest_links(
    snapshot_host: tuple[Any, dict[str, Any]], name: str
) -> None:
    host, outputs = snapshot_host
    ipv6 = [
        {
            "family": "inet6",
            "local": "fd12:3456:789a::1",
            "prefixlen": 64,
            "scope": "global",
        },
        {"family": "inet6", "local": "fe80::1", "prefixlen": 64, "scope": "link"},
    ]
    for record in outputs["address"]:
        if record["ifname"] in {name, "vmbr0"}:
            record["addr_info"] = ipv6
    result = standby.snapshot(host, host.root, lambda _root: {})
    assert result["addresses"][name] == ipv6
    assert result["active"] == "nic0"


@pytest.mark.parametrize("name", ["nic0", "nic5", "bond0", "vmbr0"])
def test_snapshot_rejects_ipv4_on_guest_links(
    snapshot_host: tuple[Any, dict[str, Any]], name: str
) -> None:
    host, outputs = snapshot_host
    for record in outputs["address"]:
        if record["ifname"] == name:
            record["addr_info"] = [
                {"family": "inet6", "local": "fe80::1", "prefixlen": 64},
                {"family": "inet", "local": "192.168.0.188", "prefixlen": 24},
            ]
    with pytest.raises(standby.Rejected, match="management address ownership drift"):
        standby.snapshot(host, host.root, lambda _root: {})


@pytest.mark.parametrize("drift", ["usb_address", "usb_prefix", "route_device"])
def test_snapshot_keeps_usb_management_guards(
    snapshot_host: tuple[Any, dict[str, Any]], drift: str
) -> None:
    host, outputs = snapshot_host
    if drift == "route_device":
        outputs["route"][0]["dev"] = "vmbr0"
        message = "USB management route drift"
    else:
        address = outputs["address"][-1]["addr_info"][0]
        address["local" if drift == "usb_address" else "prefixlen"] = (
            "192.168.0.188" if drift == "usb_address" else 32
        )
        message = "USB management address drift"
    with pytest.raises(standby.Rejected, match=message):
        standby.snapshot(host, host.root, lambda _root: {})


@pytest.fixture
def window() -> tuple[datetime, datetime]:
    start = datetime(2026, 10, 10, 17, 13, tzinfo=timezone.utc)
    return start, start + timedelta(seconds=45)


@pytest.fixture
def evidence(
    window: tuple[datetime, datetime],
) -> dict[str, dict[str, str | bool | int]]:
    start, end = window
    stamp = (start + (end - start) / 2).isoformat()
    return {
        "fedora": {
            "observed_at": stamp,
            "source_interface": "eth0",
            "source_address": "192.168.0.114",
            "source_mac": "BC:24:11:F0:D6:4D",
            "traffic_receipt_sha256": "a" * 64,
            "dns_receipt_sha256": "b" * 64,
            "gateway_tcp_443": True,
            "dns_server": "192.168.0.1",
            "dns_cache_disabled": True,
            "dns_query_name": "example.com.",
            "dns_network_answer": True,
            "https_url": "https://example.com/",
            "https_status": 200,
            "https_tls_verified": True,
            "https_peer_address": "104.20.23.154",
        },
        "switch": {
            "observed_at": stamp,
            "mac": "bc:24:11:f0:d6:4d",
            "mac_table_receipt_sha256": "c" * 64,
            "port": "1/2/6",
            "vlan": 1,
            "forwarding": True,
        },
    }


def test_fedora_and_switch_evidence_pass_inside_capture_window(
    evidence: dict[str, dict[str, str | bool | int]],
    window: tuple[datetime, datetime],
) -> None:
    assert standby.validate_evidence(evidence, *window) == {
        "fedora_at": "2026-10-10T17:13:22.500000+00:00",
        "traffic_receipt_sha256": "a" * 64,
        "dns_receipt_sha256": "b" * 64,
        "switch_at": "2026-10-10T17:13:22.500000+00:00",
        "mac_table_receipt_sha256": "c" * 64,
    }


@pytest.mark.parametrize(
    ("section", "field", "value", "message"),
    [
        ("fedora", "gateway_tcp_443", False, "Fedora gateway"),
        ("fedora", "dns_network_answer", False, "Fedora gateway"),
        ("fedora", "dns_cache_disabled", False, "Fedora gateway"),
        ("fedora", "https_tls_verified", False, "Fedora gateway"),
        ("fedora", "https_status", 500, "Fedora gateway"),
        ("fedora", "source_mac", "00:00:00:00:00:00", "Fedora gateway"),
        ("switch", "port", "1/2/2", "standby switch port"),
        ("switch", "vlan", 132, "standby switch port"),
        ("switch", "forwarding", False, "standby switch port"),
    ],
)
def test_evidence_rejects_missing_acceptance(
    evidence: dict[str, dict[str, str | bool | int]],
    window: tuple[datetime, datetime],
    section: str,
    field: str,
    value: str | bool | int,
    message: str,
) -> None:
    evidence[section][field] = value
    with pytest.raises(standby.Rejected, match=message):
        standby.validate_evidence(evidence, *window)


def test_evidence_rejects_stale_observations(
    evidence: dict[str, dict[str, str | bool | int]],
    window: tuple[datetime, datetime],
) -> None:
    evidence["switch"]["observed_at"] = "2026-10-10T17:10:00Z"
    with pytest.raises(standby.Rejected, match="outside the active capture window"):
        standby.validate_evidence(evidence, *window)


def test_evidence_rejects_non_public_wan_address(
    evidence: dict[str, dict[str, str | bool | int]],
    window: tuple[datetime, datetime],
) -> None:
    evidence["fedora"]["https_peer_address"] = "192.168.0.50"
    with pytest.raises(standby.Rejected, match="public IPv4"):
        standby.validate_evidence(evidence, *window)


def test_packet_capture_must_correlate_fedora_source_and_three_paths_from_tcpdump(
    tmp_path: Path,
    window: tuple[datetime, datetime],
) -> None:
    if shutil.which("tcpdump") is None:
        pytest.skip("tcpdump is needed to verify its real Ethernet decode grammar")
    start, end = window
    middle = start + (end - start) / 2
    pcap_path = tmp_path / "packets.pcap"
    frames = [
        ethernet_ipv4_frame("192.168.0.1", 443, tcp=True),
        ethernet_ipv4_frame("192.168.0.1", 443, tcp=True),
        ethernet_ipv4_frame("192.168.0.1", 53, tcp=False),
        ethernet_ipv4_frame("104.20.23.154", 443, tcp=True),
        ethernet_ipv4_frame("192.168.0.1", 443, tcp=True),
    ]
    write_pcap(
        pcap_path,
        [
            start - timedelta(seconds=1),
            middle,
            middle,
            middle,
            end + timedelta(seconds=1),
        ],
        frames,
    )
    decoded = subprocess.run(
        ["tcpdump", "-e", "-nn", "-tt", "-r", str(pcap_path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "ethertype IPv4 (0x0800), length 54: 192.168.0.114." in decoded
    assert standby.packet_counts(decoded, "104.20.23.154", start, end) == {
        "gateway_tcp_443": 1,
        "dns": 1,
        "wan_https": 1,
    }


def test_packet_capture_rejects_destination_only_fedora_mac(
    window: tuple[datetime, datetime],
) -> None:
    start, end = window
    stamp = (start + (end - start) / 2).timestamp()
    capture = f"{stamp} 52:54:00:00:00:01 > bc:24:11:f0:d6:4d, ethertype IPv4 (0x0800), length 54: 192.168.0.114.51000 > 192.168.0.1.443: Flags [S]"
    with pytest.raises(standby.Rejected, match="source MAC"):
        standby.packet_counts(capture, "104.20.23.154", start, end)


def test_packet_capture_rejects_stale_fedora_packet(
    window: tuple[datetime, datetime],
) -> None:
    start, end = window
    stale = (start - timedelta(seconds=1)).timestamp()
    capture = f"{stale} bc:24:11:f0:d6:4d > 52:54:00:00:00:01, ethertype IPv4 (0x0800), length 54: 192.168.0.114.51000 > 192.168.0.1.443: Flags [S]"
    with pytest.raises(standby.Rejected, match="lacks Fedora gateway/DNS/WAN"):
        standby.packet_counts(capture, "104.20.23.154", start, end)


def ethernet_ipv4_frame(destination: str, port: int, tcp: bool) -> bytes:
    destination_mac = bytes.fromhex("525400000001")
    source_mac = bytes.fromhex("bc2411f0d64d")
    ethernet = destination_mac + source_mac + struct.pack("!H", 0x0800)
    protocol = 6 if tcp else 17
    if tcp:
        transport = struct.pack("!HHIIHHHH", 51000, port, 0, 0, 0x5002, 65535, 0, 0)
    else:
        transport = struct.pack("!HHHH", 51000, port, 8, 0)
    ip = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,
        0,
        20 + len(transport),
        1,
        0,
        64,
        protocol,
        0,
        socket.inet_aton("192.168.0.114"),
        socket.inet_aton(destination),
    )
    return ethernet + ip + transport


def write_pcap(path: Path, timestamps: list[datetime], frames: list[bytes]) -> None:
    assert len(timestamps) == len(frames)
    with path.open("wb") as stream:
        stream.write(struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for timestamp, frame in zip(timestamps, frames, strict=True):
            seconds = int(timestamp.timestamp())
            micros = timestamp.microsecond
            stream.write(struct.pack("<IIII", seconds, micros, len(frame), len(frame)))
            stream.write(frame)


def test_capture_decode_accepts_only_the_expected_tcpdump_banner() -> None:
    path = Path("/run/nic5-probe-test.pcap")
    banner = (
        f"reading from file {path}, link-type EN10MB (Ethernet), snapshot length 64\n"
    ).encode()
    assert standby.validate_capture_decode(path, 0, b"decoded packet\n", banner) == (
        "decoded packet\n"
    )


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "message"),
    [
        (1, b"", b"", "decode failed"),
        (0, b"", b"tcpdump: warning\n", "unexpected diagnostics"),
        (
            0,
            b"",
            b"reading from file /wrong, link-type EN10MB (Ethernet), snapshot length 64\n",
            "unexpected diagnostics",
        ),
    ],
)
def test_capture_decode_rejects_failure_or_unexpected_stderr(
    returncode: int, stdout: bytes, stderr: bytes, message: str
) -> None:
    with pytest.raises(standby.Rejected, match=message):
        standby.validate_capture_decode(
            Path("/run/nic5-probe-test.pcap"), returncode, stdout, stderr
        )


def test_stability_gate_allows_only_active_member_change() -> None:
    before: dict[str, Any] = {
        "interfaces_sha256": "accepted",
        "links": {"nic5": "up"},
        "addresses": {},
        "routes": [{"dev": "nic1"}],
        "carriers": {"nic5": 1},
        "speeds": {"nic5": 40000},
        "guests": {"100.conf": "same"},
        "guest_status": {"100": "status: running"},
        "bond_header": {
            "Bonding Mode": "active-backup",
            "Currently Active Slave": "nic0",
        },
        "bond_slaves": {"nic0": {}, "nic5": {}},
        "active": "nic0",
    }
    selected = {
        **before,
        "active": "nic5",
        "bond_header": {**before["bond_header"], "Currently Active Slave": "nic5"},
    }
    standby.stable(before, selected, "nic5")
    selected["routes"] = [{"dev": "vmbr0"}]
    with pytest.raises(standby.Rejected, match="routes changed"):
        standby.stable(before, selected, "nic5")


class FakeHost:
    def __init__(self, fail_selection: bool = False) -> None:
        self.writes: list[str] = []
        self.fail_selection = fail_selection

    def set_active(self, member: str) -> None:
        self.writes.append(member)
        if member == "nic5" and self.fail_selection:
            raise OSError("simulated sysfs write failure")

    def active_member(self) -> str:
        return self.writes[-1]


def test_selection_restores_nic0_when_the_probe_fails() -> None:
    host = FakeHost()

    def failed_probe(_deadline: float) -> None:
        raise standby.Rejected("probe did not pass")

    with pytest.raises(standby.Rejected, match="probe did not pass"):
        standby.with_nic5_selected(host, failed_probe, 2)
    assert host.writes == ["nic5", "nic0"]


def test_selection_attempt_restores_nic0_even_if_select_write_errors() -> None:
    host = FakeHost(fail_selection=True)
    with pytest.raises(OSError, match="simulated sysfs write failure"):
        standby.with_nic5_selected(host, lambda _deadline: None, 2)
    assert host.writes == ["nic5", "nic0"]


def test_selection_watchdog_restores_nic0_when_the_action_exceeds_deadline() -> None:
    host = FakeHost()

    def slow_action(_deadline: float) -> None:
        import time

        time.sleep(0.08)

    with pytest.raises(standby.Rejected, match="hard deadline"):
        standby.with_nic5_selected(host, slow_action, 0.03)
    assert host.writes[-1] == "nic0"


def test_repeated_sigterm_during_delayed_restore_is_deferred_until_readback() -> None:
    script = textwrap.dedent(
        """
        import importlib.util
        import os
        from pathlib import Path
        import signal
        import sys
        import threading
        import time

        spec = importlib.util.spec_from_file_location("standby", sys.argv[1])
        standby = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(standby)

        class SlowHost:
            def __init__(self):
                self.active = "nic0"
                self.restoring = threading.Event()
            def set_active(self, member):
                if member == "nic0" and self.active == "nic5":
                    self.restoring.set()
                    time.sleep(0.25)
                self.active = member
            def active_member(self):
                return self.active

        host = SlowHost()
        standby.install_termination_handlers()
        def terminate_repeatedly():
            if not host.restoring.wait(1):
                return
            for _ in range(3):
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(0.02)
        sender = threading.Thread(target=terminate_repeatedly)
        sender.start()
        try:
            standby.with_nic5_selected(host, lambda _deadline: None, 2)
        except standby.Rejected as error:
            if "SIGTERM" not in str(error) or host.active_member() != "nic0":
                raise SystemExit("termination was not deferred through safe restoration")
        else:
            raise SystemExit("termination request was not reported")
        sender.join(timeout=1)
        if sender.is_alive() or host.active_member() != "nic0":
            raise SystemExit("restore thread did not finish with nic0 active")
        print("nic0 restored and read back after repeated SIGTERM")
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", script, str(SCRIPT)],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "nic0 restored and read back" in result.stdout
