"""Hypothetical cutover evidence; tests perform no live host commands."""

import copy
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import test_preflight as preparation
import verify

BASE = Path(__file__).parent
prepared_host = preparation.host
checker = preparation.checker
preflight = preparation.preflight


@pytest.fixture
def host(
    prepared_host: Any, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, Any], list[list[str]], dict[str, Any]]:
    root, outputs, calls = prepared_host
    monkeypatch.setattr(verify, "preflight", preflight)
    (root / "etc/network/interfaces").write_bytes((BASE / "interfaces").read_bytes())
    (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    outputs["links"][1].update(flags=["UP", "LOWER_UP"], operstate="UP")
    outputs["addresses"][1]["addr_info"] = outputs["addresses"][4]["addr_info"]
    outputs["addresses"][1]["addr_info"][0]["local"] = "192.168.0.190"
    outputs["addresses"][4]["addr_info"] = []
    outputs["links"].append(
        {
            "ifname": "lo",
            "mtu": 65536,
            "flags": ["UP", "LOWER_UP"],
            "operstate": "UNKNOWN",
        }
    )
    outputs["addresses"].append(
        {
            "ifname": "lo",
            "addr_info": [
                {"family": "inet", "local": "127.0.0.1", "prefixlen": 8},
                {"family": "inet6", "local": "::1", "prefixlen": 128},
            ],
        }
    )
    outputs["routes"][0]["dev"] = "nic1"
    outputs["routes6"] = []
    outputs["neighbors"] = [
        {
            "dst": "192.168.0.1",
            "dev": "nic1",
            "lladdr": verify.GATEWAY_MAC,
            "state": ["REACHABLE"],
        }
    ]
    outputs["guests"] = {
        "directory_identities": {
            name: (1, index)
            for index, name in enumerate(
                (
                    "nodes",
                    "node",
                    "qemu-server",
                    "lxc",
                    "mapping",
                    "local-qemu-server",
                    "local-lxc",
                ),
                start=2,
            )
        },
        "file_identities": {"100.conf": (1, 3), "200.conf": (1, 4), "pci.cfg": (1, 5)},
        "directory_membership": {
            "nodes": ["pve"],
            "qemu-server": ["100.conf", "200.conf"],
            "lxc": [],
        },
        "vm_config_sha256": {"100.conf": "a" * 64, "200.conf": "b" * 64},
        "pci_mapping_sha256": checker.PCI_MAPPING_SHA256,
    }
    receipt = json.loads(
        json.dumps(
            {
                "preparation_passed": True,
                "baseline_sha256": preflight.BASELINE_SHA256,
                "candidate_sha256": preflight.CANDIDATE_SHA256,
                "guest_snapshot": outputs["guests"],
            }
        )
    )
    original = preflight.command

    def command(argv: list[str], payload: bytes | None = None) -> str:
        if argv[0] == "ifquery":
            calls.append(argv)
            return json.dumps(outputs["parsed"])
        if "-6" in argv or "neigh" in argv:
            calls.append(argv)
            return json.dumps(outputs["routes6" if "-6" in argv else "neighbors"])
        return str(original(argv, payload))

    monkeypatch.setattr(preflight, "command", command)
    return root, outputs, calls, receipt


def test_host_pass_does_not_accept_cutover(host: Any) -> None:
    root, _, calls, receipt = host
    result = verify.check(receipt, checker, root)
    assert result["host_readback_passed"] is True
    for field in (
        "management_cutover_accepted",
        "configuration_changed",
        "external_workstation_access_verified",
        "guest_forwarding_verified",
        "rescue_verified",
        "lease_ownership_verified",
        "boot_persistence_verified",
    ):
        assert result[field] is False
    assert all(
        call[0] in {"ip", "ifquery", "dpkg-query", "ethtool", "qm"} for call in calls
    )
    assert ["ip", "-j", "neigh", "show", "to", "192.168.0.1"] in calls
    assert ["ifquery", "-a", "-o", "json"] in calls
    assert ["ip", "-j", "-6", "route", "show", "table", "main", "default"] in calls


@pytest.mark.parametrize(
    "drift",
    (
        "old-config",
        "pending",
        "include",
        "mac",
        "driver",
        "bus",
        "product",
        "usb-master",
        "usb-down",
        "mtu",
        "duplicate188",
        "other-ipv4",
        "vmbr-ipv4",
        "duplicate-default",
        "wrong-gateway",
        "ipv6-default",
        "empty-parser",
        "missing-parser",
        "empty-links",
        "missing-address-interface",
        "bond-master",
        "bond-policy",
        "bond-carrier",
        "bond-speed",
        "active-member",
        "guest-config",
        "pci-mapping",
        "guest-inode",
        "missing-snapshot",
        "empty-snapshot-identities",
        "failed-preflight",
        "candidate-receipt",
        "neighbor-missing-dev",
        "neighbor-wrong-dev",
        "neighbor-mac",
        "neighbor-failed",
        "empty-neighbor",
        "duplicate-neighbor",
    ),
)
def test_rejects_incomplete_or_drifted_evidence(host: Any, drift: str) -> None:
    root, outputs, _, receipt = host
    if drift == "old-config":
        (root / "etc/network/interfaces").write_bytes(
            (BASE / "interfaces.baseline").read_bytes()
        )
    elif drift == "pending":
        (root / "etc/network/interfaces.new").symlink_to("absent")
    elif drift == "include":
        (root / "etc/network/interfaces.d/other").write_text("drift", encoding="utf-8")
    elif drift == "mac":
        outputs["links"][1]["address"] = "00:00:00:00:00:00"
    elif drift in {"driver", "bus"}:
        outputs["driver"] = outputs["driver"].replace(
            "r8152" if drift == "driver" else "1.4", "wrong"
        )
    elif drift == "product":
        (root / "sys/devices/usb1/1-1/1-1.4/idProduct").write_text(
            "8152", encoding="utf-8"
        )
    elif drift == "usb-master":
        outputs["links"][1]["master"] = "vmbr0"
    elif drift == "usb-down":
        outputs["links"][1]["flags"] = ["UP"]
    elif drift == "mtu":
        outputs["links"][1]["mtu"] = 9000
    elif drift in {"duplicate188", "other-ipv4", "vmbr-ipv4"}:
        address = copy.deepcopy(outputs["addresses"][1]["addr_info"][0])
        if drift == "other-ipv4":
            address["local"] = "192.168.0.99"
        outputs["addresses"][4 if drift == "vmbr-ipv4" else 0]["addr_info"] = [address]
    elif drift == "duplicate-default":
        outputs["routes"].append(copy.deepcopy(outputs["routes"][0]))
    elif drift == "wrong-gateway":
        outputs["routes"][0]["gateway"] = "192.168.0.2"
    elif drift == "ipv6-default":
        outputs["routes6"] = [{"dst": "default", "dev": "vmbr0"}]
    elif drift == "empty-parser":
        outputs["parsed"] = []
    elif drift == "missing-parser":
        outputs["parsed"].pop()
    elif drift == "empty-links":
        outputs["links"] = []
    elif drift == "missing-address-interface":
        outputs["addresses"].pop()
    elif drift == "bond-master":
        outputs["links"][0]["master"] = "nic1"
    elif drift in {"bond-policy", "bond-carrier"}:
        path = root / "proc/net/bonding/bond0"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "active-backup" if drift == "bond-policy" else "MII Status: up", "wrong"
            ),
            encoding="utf-8",
        )
    elif drift == "bond-speed":
        (root / "sys/class/net/nic5/speed").write_text("10000", encoding="utf-8")
    elif drift == "active-member":
        (root / "sys/class/net/bond0/bonding/active_slave").write_text(
            "nic5", encoding="utf-8"
        )
    elif drift == "guest-config":
        outputs["guests"]["vm_config_sha256"]["100.conf"] = "c" * 64
    elif drift == "pci-mapping":
        outputs["guests"]["pci_mapping_sha256"] = "d" * 64
    elif drift == "guest-inode":
        outputs["guests"]["file_identities"]["100.conf"] = (1, 99)
    elif drift == "missing-snapshot":
        del receipt["guest_snapshot"]["file_identities"]
    elif drift == "empty-snapshot-identities":
        receipt["guest_snapshot"]["directory_identities"] = {}
    elif drift == "failed-preflight":
        receipt["preparation_passed"] = False
    elif drift == "candidate-receipt":
        receipt["candidate_sha256"] = preflight.BASELINE_SHA256
    elif drift == "neighbor-missing-dev":
        del outputs["neighbors"][0]["dev"]
    elif drift == "neighbor-wrong-dev":
        outputs["neighbors"][0]["dev"] = "vmbr0"
    elif drift == "neighbor-mac":
        outputs["neighbors"][0]["lladdr"] = preflight.USB_MAC
    elif drift == "neighbor-failed":
        outputs["neighbors"][0]["state"] = ["FAILED"]
    elif drift == "empty-neighbor":
        outputs["neighbors"] = []
    elif drift == "duplicate-neighbor":
        outputs["neighbors"].append(copy.deepcopy(outputs["neighbors"][0]))
    with pytest.raises(preflight.Rejected):
        verify.check(receipt, checker, root)


def test_guest_snapshot_race(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    root, outputs, _, receipt = host
    count = 0

    def snapshot(root: Path) -> dict[str, Any]:
        nonlocal count
        count += 1
        result: dict[str, Any] = copy.deepcopy(outputs["guests"])
        if count > 1:
            result["vm_config_sha256"]["200.conf"] = "e" * 64
        return result

    monkeypatch.setattr(checker, "guest_snapshot", snapshot)
    with pytest.raises(preflight.Rejected, match="changed during read-back"):
        verify.check(receipt, checker, root)


@pytest.mark.parametrize("uid,hostname", [(1000, "pve"), (0, "other")])
def test_main_requires_pve_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uid: int, hostname: str
) -> None:
    monkeypatch.setattr(os, "geteuid", lambda: uid)
    monkeypatch.setattr(socket, "gethostname", lambda: hostname)
    monkeypatch.setattr(
        sys,
        "argv",
        ["verify.py", "--expected-preflight", str(tmp_path / "absent")],
    )
    assert verify.main() == 1


def test_isolated_cli_loads_sibling_helpers() -> None:
    result = subprocess.run(
        [sys.executable, "-I", str(BASE / "verify.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--expected-preflight" in result.stdout


def test_stale_bridge_neighbor_does_not_mask_usb_neighbor(host: Any) -> None:
    root, outputs, _, receipt = host
    bridge = copy.deepcopy(outputs["neighbors"][0])
    bridge.update(dev="vmbr0", state=["STALE"])
    outputs["neighbors"].insert(0, bridge)
    assert verify.check(receipt, checker, root)["host_readback_passed"] is True


@pytest.mark.parametrize("malformed", [["100.conf", "200.conf"], None, "100.conf"])
def test_rejects_malformed_guest_hash_mapping(host: Any, malformed: Any) -> None:
    root, _, calls, receipt = host
    receipt["guest_snapshot"]["vm_config_sha256"] = malformed
    with pytest.raises(preflight.Rejected, match="complete preflight guest snapshot"):
        verify.check(receipt, checker, root)
    assert calls == []


@pytest.mark.parametrize("drift", ["policy", "ra-ula", "link-local"])
def test_usb_ipv6_cannot_acquire_ra_addresses(host: Any, drift: str) -> None:
    root, outputs, _, receipt = host
    if drift == "policy":
        (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("0\n")
    else:
        outputs["addresses"][1]["addr_info"].append(
            {
                "family": "inet6",
                "local": "fd69:3d03:d12e:428e:3e18:a0ff:fe44:1e95"
                if drift == "ra-ula"
                else "fe80::1",
                "scope": "global" if drift == "ra-ula" else "link",
                "prefixlen": 64,
            }
        )
    with pytest.raises(preflight.Rejected, match="USB IPv6"):
        verify.check(receipt, checker, root)


def test_candidate_readback_rejects_original_188_on_usb(host: Any) -> None:
    root, outputs, _, receipt = host
    outputs["addresses"][1]["addr_info"][0]["local"] = "192.168.0.188"
    with pytest.raises(preflight.Rejected, match="host IPv4 address ownership drift"):
        verify.check(receipt, checker, root)
