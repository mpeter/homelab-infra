"""Reject migration drift using disposable sysfs and installed-parser responses."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

BASE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location("usb_preflight", BASE / "preflight.py")
assert SPEC and SPEC.loader
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)
checker = preflight.load_checker(BASE.parent / "bond/check-bond.py")


@pytest.fixture
def host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, Any], list[list[str]]]:
    network = tmp_path / "etc/network"
    network.mkdir(parents=True)
    (network / "interfaces").write_bytes((BASE / "interfaces.baseline").read_bytes())
    (network / "interfaces.d").mkdir()
    for name, value in (
        ("nic0/speed", "10000"),
        ("nic5/speed", "40000"),
        ("bond0/bonding/active_slave", "nic0"),
    ):
        path = tmp_path / "sys/class/net" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    usb = tmp_path / "sys/class/net/nic1"
    usb.mkdir()
    physical = tmp_path / "sys/devices/usb1/1-1/1-1.4"
    device = physical / "1-1.4:1.0"
    device.mkdir(parents=True)
    driver = tmp_path / "sys/bus/usb/drivers/r8152"
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver)
    (usb / "device").symlink_to(device)
    (physical / "idVendor").write_text("0bda")
    (physical / "idProduct").write_text("8153")
    ipv6 = tmp_path / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    ipv6.parent.mkdir(parents=True)
    ipv6.write_text("0\n")
    bond = tmp_path / "proc/net/bonding/bond0"
    bond.parent.mkdir(parents=True)
    bond.write_text(
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        "Currently Active Slave: nic0\nMII Status: up\nMII Polling Interval (ms): 100\n"
        "Slave Interface: nic0\nMII Status: up\nSlave Interface: nic5\nMII Status: up\n"
    )
    links: list[dict[str, Any]] = [
        {
            "ifname": name,
            "mtu": 1500,
            "flags": [] if name == "nic1" else ["UP", "LOWER_UP"],
            "operstate": "DOWN" if name == "nic1" else "UP",
        }
        for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
    ]
    for link in links:
        name = link["ifname"]
        if name in ("nic0", "nic5", "bond0"):
            link["master"] = "vmbr0" if name == "bond0" else "bond0"
        if name == "nic1":
            link["address"] = preflight.USB_MAC
    addresses = [
        {
            "ifname": link["ifname"],
            "addr_info": [{"family": "inet", "local": "192.168.0.188", "prefixlen": 24}]
            if link["ifname"] == "vmbr0"
            else [],
        }
        for link in links
    ]
    parsed = [
        {
            "name": "lo",
            "addr_method": "loopback",
            "addr_family": "inet",
            "auto": True,
            "config": {},
        },
        checker.BOND,
        {
            "name": "vmbr0",
            "addr_method": "manual",
            "addr_family": "inet",
            "auto": True,
            "config": {"bridge-ports": "bond0", "bridge-stp": "off", "bridge-fd": "0"},
        },
        {
            "name": "nic1",
            "addr_method": "static",
            "addr_family": "inet",
            "auto": True,
            "config": {
                "disable-ipv6": "yes",
                "address": "192.168.0.190/24",
                "gateway": "192.168.0.1",
            },
        },
    ]
    outputs: dict[str, Any] = {
        "links": links,
        "addresses": addresses,
        "parsed": parsed,
        "routes": [{"dst": "default", "gateway": "192.168.0.1", "dev": "vmbr0"}],
        "driver": "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n",
        "guests": {
            "vm_config_sha256": {"100.conf": "unchanged100", "200.conf": "unchanged200"}
        },
    }
    calls: list[list[str]] = []

    def command(argv: list[str], payload: bytes | None = None) -> str:
        calls.append(argv)
        if argv[0] == "dpkg-query":
            return str(checker.IFUPDOWN_VERSION)
        if argv[0] == "ethtool":
            return str(outputs["driver"])
        if argv[0] == "qm":
            return "status: running\n"
        if argv[0] == "ifquery":
            assert payload == (BASE / "interfaces").read_bytes()
            return json.dumps(outputs["parsed"])
        return json.dumps(
            outputs[
                "routes"
                if "route" in argv
                else "addresses"
                if "address" in argv
                else "links"
            ]
        )

    monkeypatch.setattr(preflight, "command", command)
    monkeypatch.setattr(
        checker,
        "guest_snapshot",
        lambda root: json.loads(json.dumps(outputs["guests"])),
    )
    return tmp_path, outputs, calls


def test_exact_delta_preserves_bond_and_unrelated_stanzas() -> None:
    baseline = (BASE / "interfaces.baseline").read_bytes()
    candidate = (BASE / "interfaces").read_bytes()
    assert preflight.migration(baseline) == candidate
    assert (
        candidate.count(b"address 192.168.0.190/24")
        == candidate.count(b"gateway 192.168.0.1")
        == 1
    )
    assert b"auto vmbr0\niface vmbr0 inet manual\n\tbridge-ports bond0" in candidate
    assert (
        b"bond-slaves nic0 nic5\n\tbond-mode active-backup\n\tbond-primary nic0"
        in candidate
    )


def test_preparation_never_accepts_live_path(host: Any) -> None:
    root, _, calls = host
    result = preflight.check((BASE / "interfaces").read_bytes(), checker, root)
    assert result["preparation_passed"]
    assert all(
        result[field] is False
        for field in (
            "live_path_accepted",
            "apply_admitted",
            "lease_ownership_verified",
            "final_routes_verified",
            "pve_trust_verified",
        )
    )
    assert result["usb_carrier"]["value"] is None and result["usb_carrier"]["error"]
    assert calls == [
        ["dpkg-query", "-W", "-f=${Version}", "ifupdown2"],
        ["ip", "-j", "link", "show"],
        ["ethtool", "-i", "nic1"],
        ["ip", "-j", "address", "show"],
        ["ip", "-j", "-4", "route", "show", "default"],
        ["ifquery", "-i", "/dev/stdin", "-a", "-o", "json"],
        ["qm", "status", "100"],
        ["qm", "status", "200"],
    ]


@pytest.mark.parametrize(
    "drift",
    (
        "candidate",
        "baseline",
        "pending",
        "include",
        "mac",
        "driver",
        "identity",
        "parser",
        "route",
        "duplicate",
        "bond",
        "usb-up",
    ),
)
def test_refuses_drift(host: Any, drift: str) -> None:
    root, outputs, _ = host
    candidate = (BASE / "interfaces").read_bytes()
    if drift == "candidate":
        candidate += b"# unrelated\n"
    elif drift == "baseline":
        (root / "etc/network/interfaces").write_bytes(b"drift")
    elif drift == "pending":
        (root / "etc/network/interfaces.new").symlink_to("absent")
    elif drift == "include":
        (root / "etc/network/interfaces.d/drift").write_text("drift")
    elif drift == "mac":
        outputs["links"][1]["address"] = "00:00:00:00:00:00"
    elif drift == "driver":
        outputs["driver"] = "driver: wrong\n"
    elif drift == "identity":
        (root / "sys/devices/usb1/1-1/1-1.4/idProduct").write_text("8152")
    elif drift == "parser":
        outputs["parsed"].pop()
    elif drift == "route":
        outputs["routes"].append(outputs["routes"][0])
    elif drift == "duplicate":
        outputs["links"].append(outputs["links"][0])
    elif drift == "bond":
        outputs["links"][0]["master"] = "nic1"
    elif drift == "usb-up":
        outputs["links"][1]["flags"] = ["UP"]
    with pytest.raises(preflight.Rejected):
        preflight.check(candidate, checker, root)


def test_guest_configuration_race_rejected(
    host: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _, _ = host
    calls = [0]

    def changing_snapshot(root: Path) -> dict[str, Any]:
        calls[0] += 1
        return {"vm_config_sha256": {"100.conf": str(calls[0])}}

    monkeypatch.setattr(checker, "guest_snapshot", changing_snapshot)
    with pytest.raises(preflight.Rejected, match="guest configuration changed"):
        preflight.check((BASE / "interfaces").read_bytes(), checker, root)


def test_interfaces_race_rejected(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    root, _, _ = host
    original = preflight.command

    def changing_command(argv: list[str], payload: bytes | None = None) -> str:
        result = str(original(argv, payload))
        if argv == ["qm", "status", "200"]:
            (root / "etc/network/interfaces").write_bytes(b"concurrent change")
        return result

    monkeypatch.setattr(preflight, "command", changing_command)
    with pytest.raises(preflight.Rejected, match="interfaces changed"):
        preflight.check((BASE / "interfaces").read_bytes(), checker, root)


def test_baseline_ipv6_policy_drift_rejects_preflight(host: Any) -> None:
    root, _, _ = host
    (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    with pytest.raises(preflight.Rejected, match="baseline USB IPv6 policy drift"):
        preflight.check((BASE / "interfaces").read_bytes(), checker, root)


def test_preflight_still_requires_management_188_on_baseline_bridge(host: Any) -> None:
    root, outputs, _ = host
    outputs["addresses"][4]["addr_info"][0]["local"] = "192.168.0.190"
    with pytest.raises(preflight.Rejected, match="current management address drift"):
        preflight.check((BASE / "interfaces").read_bytes(), checker, root)
