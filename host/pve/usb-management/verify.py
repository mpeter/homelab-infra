#!/usr/bin/env python3
"""Read-only host read-back; external cutover acceptance remains unverified.

Requires the separately retained, successful preflight JSON receipt. No ping,
network mutation, service restart, or configuration apply is performed.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location(
    "usb_readback_preflight", Path(__file__).resolve().with_name("preflight.py")
)
assert SPEC and SPEC.loader
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)

GATEWAY_MAC = "60:22:32:81:25:ae"


def check(
    expected_receipt: dict[str, Any], checker: Any, root: Path = Path("/")
) -> dict[str, Any]:
    require = preflight.require
    require(
        expected_receipt.get("preparation_passed") is True
        and expected_receipt.get("baseline_sha256") == preflight.BASELINE_SHA256
        and expected_receipt.get("candidate_sha256") == preflight.CANDIDATE_SHA256,
        "successful exact-candidate preflight receipt required",
    )
    expected = expected_receipt.get("guest_snapshot")
    require(
        isinstance(expected, dict)
        and set(expected)
        == {
            "directory_identities",
            "file_identities",
            "directory_membership",
            "vm_config_sha256",
            "pci_mapping_sha256",
        }
        and isinstance(expected["vm_config_sha256"], dict)
        and set(expected["vm_config_sha256"]) == {"100.conf", "200.conf"},
        "complete preflight guest snapshot required",
    )
    assert isinstance(expected, dict)
    for field, names in (
        (
            "directory_identities",
            {
                "nodes",
                "node",
                "qemu-server",
                "lxc",
                "mapping",
                "local-qemu-server",
                "local-lxc",
            },
        ),
        ("file_identities", {"100.conf", "200.conf", "pci.cfg"}),
    ):
        require(
            isinstance(expected[field], dict)
            and set(expected[field]) == names
            and all(
                isinstance(identity, list)
                and len(identity) == 2
                and all(type(value) is int and value >= 0 for value in identity)
                for identity in expected[field].values()
            ),
            "complete preflight file/directory identities required",
        )
    require(
        expected["directory_membership"]
        == {"nodes": ["pve"], "qemu-server": ["100.conf", "200.conf"], "lxc": []}
        and expected["pci_mapping_sha256"] == checker.PCI_MAPPING_SHA256
        and all(
            isinstance(digest, str)
            and len(digest) == 64
            and all(character in "0123456789abcdef" for character in digest)
            for digest in expected["vm_config_sha256"].values()
        ),
        "complete reviewed preflight guest hashes/membership required",
    )
    source = root / "etc/network/interfaces"
    before = source.read_bytes()
    require(
        hashlib.sha256(before).hexdigest() == preflight.CANDIDATE_SHA256,
        "installed interfaces are not the exact cutover candidate",
    )
    preflight.clean(root)
    # JSON normalizes the tuples in the existing snapshot to receipt arrays.
    guests = json.loads(json.dumps(checker.guest_snapshot(root)))
    require(guests == expected, "guest snapshot differs from retained preflight")
    require(
        preflight.command(["dpkg-query", "-W", "-f=${Version}", "ifupdown2"]).strip()
        == checker.IFUPDOWN_VERSION,
        "installed parser version drift",
    )
    bridge = dict(checker.BRIDGE)
    bridge.update(
        addr_method="manual",
        config={"bridge-ports": "bond0", "bridge-stp": "off", "bridge-fd": "0"},
    )
    require(
        json.loads(preflight.command(["ifquery", "-a", "-o", "json"]))
        == [
            {
                "name": "lo",
                "addr_method": "loopback",
                "addr_family": "inet",
                "auto": True,
                "config": {},
            },
            checker.BOND,
            bridge,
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
        ],
        "complete installed parser result drift",
    )
    links = preflight.indexed(
        json.loads(preflight.command(["ip", "-j", "link", "show"]))
    )
    masters = {"nic0": "bond0", "nic5": "bond0", "bond0": "vmbr0"}
    for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0"):
        link = links[name]
        require(
            link["mtu"] == 1500
            and {"UP", "LOWER_UP"} <= set(link["flags"])
            and link["operstate"] == "UP"
            and link.get("master") == masters.get(name),
            "link health or bond/bridge ownership drift",
        )
    require(links["nic1"]["address"] == preflight.USB_MAC, "USB MAC drift")
    device = root / "sys/class/net/nic1/device"
    require(
        device.is_symlink() and device.resolve().is_relative_to(root / "sys/devices"),
        "USB device path drift",
    )
    driver = device / "driver"
    require(
        driver.is_symlink() and driver.resolve().name == "r8152", "USB driver drift"
    )
    physical = device.resolve().parent
    require(
        (physical / "idVendor").read_text(encoding="utf-8").strip() == "0bda"
        and (physical / "idProduct").read_text(encoding="utf-8").strip() == "8153",
        "USB hardware identity drift",
    )
    driver_info = preflight.command(["ethtool", "-i", "nic1"])
    require(
        "driver: r8152\n" in driver_info
        and "bus-info: usb-0000:00:1a.0-1.4\n" in driver_info,
        "USB controller path drift",
    )
    bond = (root / "proc/net/bonding/bond0").read_text(encoding="utf-8")
    sections = bond.split("Slave Interface: ")
    require(
        len(sections) == 3
        and "Bonding Mode: fault-tolerance (active-backup)\n" in sections[0]
        and "Primary Slave: nic0 (primary_reselect always)\n" in sections[0]
        and "Currently Active Slave: nic0\n" in sections[0]
        and "MII Polling Interval (ms): 100\n" in sections[0]
        and {part.splitlines()[0] for part in sections[1:]} == {"nic0", "nic5"}
        and all("MII Status: up\n" in part for part in sections),
        "bond policy or carrier drift",
    )
    for name, speed in (("nic0", "10000"), ("nic5", "40000")):
        require(
            (root / "sys/class/net" / name / "speed")
            .read_text(encoding="utf-8")
            .strip()
            == speed,
            "bond member speed drift",
        )
    require(
        (root / "sys/class/net/bond0/bonding/active_slave")
        .read_text(encoding="utf-8")
        .strip()
        == "nic0",
        "active member drift",
    )
    require(
        (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").read_text().strip() == "1",
        "candidate USB IPv6 policy drift",
    )
    addresses = preflight.indexed(
        json.loads(preflight.command(["ip", "-j", "address", "show"]))
    )
    require(set(addresses) == set(links), "incomplete address inventory")
    require(
        not any(entry["family"] == "inet6" for entry in addresses["nic1"]["addr_info"]),
        "unexpected USB IPv6 address",
    )
    ipv4 = [
        (name, entry)
        for name, interface in addresses.items()
        for entry in interface["addr_info"]
        if entry["family"] == "inet"
        and not (
            name == "lo" and entry["local"] == "127.0.0.1" and entry["prefixlen"] == 8
        )
    ]
    require(
        len(ipv4) == 1
        and ipv4[0][0] == "nic1"
        and ipv4[0][1]["local"] == "192.168.0.190"
        and ipv4[0][1]["prefixlen"] == 24,
        "host IPv4 address ownership drift",
    )
    routes = json.loads(
        preflight.command(
            ["ip", "-j", "-4", "route", "show", "table", "main", "default"]
        )
    )
    require(
        isinstance(routes, list)
        and len(routes) == 1
        and routes[0].get("dst") == "default"
        and routes[0].get("gateway") == "192.168.0.1"
        and routes[0].get("dev") == "nic1"
        and routes[0].get("type", "unicast") == "unicast",
        "main IPv4 default route drift",
    )
    require(
        json.loads(
            preflight.command(
                ["ip", "-j", "-6", "route", "show", "table", "main", "default"]
            )
        )
        == [],
        "unexpected main IPv6 default route",
    )
    neighbors = json.loads(
        preflight.command(["ip", "-j", "neigh", "show", "to", "192.168.0.1"])
    )
    require(
        isinstance(neighbors, list) and all(isinstance(row, dict) for row in neighbors),
        "complete gateway neighbor inventory required",
    )
    neighbors = [row for row in neighbors if row.get("dev") == "nic1"]
    require(
        len(neighbors) == 1
        and neighbors[0].get("dst") == "192.168.0.1"
        and neighbors[0].get("dev") == "nic1"
        and neighbors[0].get("lladdr") == GATEWAY_MAC
        and isinstance(neighbors[0].get("state"), list)
        and len(neighbors[0]["state"]) == 1
        and neighbors[0]["state"][0]
        in {"REACHABLE", "STALE", "DELAY", "PROBE", "PERMANENT"},
        "gateway neighbor identity or usable state drift",
    )
    for vm in ("100", "200"):
        require(
            preflight.command(["qm", "status", vm]).strip() == "status: running",
            "guest not running",
        )
    require(source.read_bytes() == before, "interfaces changed during read-back")
    preflight.clean(root)
    require(
        json.loads(json.dumps(checker.guest_snapshot(root))) == guests,
        "guest snapshot changed during read-back",
    )
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "candidate_sha256": preflight.CANDIDATE_SHA256,
        "guest_snapshot": guests,
        "host_readback_passed": True,
        "management_cutover_accepted": False,
        "configuration_changed": False,
        "external_workstation_access_verified": False,
        "guest_forwarding_verified": False,
        "rescue_verified": False,
        "lease_ownership_verified": False,
        "boot_persistence_verified": False,
        "remaining_gates": [
            "External workstation management access and trusted PVE identity",
            "Guest forwarding through the preserved bridge/bond",
            "Independent rescue and address reservation/lease ownership",
            "Boot persistence and physical failover",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-preflight", type=Path, required=True)
    args = parser.parse_args()
    try:
        preflight.require(
            os.geteuid() == 0 and socket.gethostname() == "pve",
            "read-only PVE root execution required",
        )
        checker = preflight.load_checker(
            Path(__file__).resolve().parent.parent / "bond/check-bond.py"
        )
        receipt = json.loads(args.expected_preflight.read_text(encoding="utf-8"))
        preflight.require(
            isinstance(receipt, dict), "preflight receipt object required"
        )
        result = check(receipt, checker)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        subprocess.SubprocessError,
    ) as error:
        print(f"USB host read-back failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
