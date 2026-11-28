#!/usr/bin/env python3
"""Read-only preparation for the exact USB management address migration."""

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

BASELINE_SHA256 = "09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29"
CANDIDATE_SHA256 = "f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c"
USB_MAC = "3c:18:a0:44:1e:95"


class Rejected(ValueError):
    """Preparation failed; no host or controller change is admitted."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Rejected(message)


def migration(baseline: bytes) -> bytes:
    require(
        hashlib.sha256(baseline).hexdigest() == BASELINE_SHA256, "baseline bytes drift"
    )
    return baseline.replace(
        b"iface vmbr0 inet static\n\taddress 192.168.0.188/24\n\tgateway 192.168.0.1\n",
        b"iface vmbr0 inet manual\n",
    ).replace(
        b"iface nic1 inet manual\n",
        b"auto nic1\niface nic1 inet static\n\tdisable-ipv6 yes\n\taddress 192.168.0.190/24\n\tgateway 192.168.0.1\n",
    )


def command(argv: list[str], payload: bytes | None = None) -> str:
    result = subprocess.run(
        argv, input=payload, capture_output=True, timeout=15, check=False
    )
    require(
        result.returncode == 0 and not result.stderr.strip(), "read-only command failed"
    )
    return result.stdout.decode("utf-8")


def load_checker(path: Path) -> Any:
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("usb_management_guest_checker", path)
    require(spec is not None and spec.loader is not None, "guest checker unavailable")
    assert spec and spec.loader
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker


def indexed(value: Any) -> dict[str, Any]:
    require(isinstance(value, list), "complete interface list required")
    result: dict[str, Any] = {}
    for entry in value:
        require(
            isinstance(entry, dict) and isinstance(entry.get("ifname"), str),
            "interface identity missing",
        )
        require(entry["ifname"] not in result, "duplicate interface")
        result[entry["ifname"]] = entry
    require(
        {"nic0", "nic1", "nic5", "bond0", "vmbr0"} <= result.keys(),
        "required interface missing",
    )
    return result


def clean(root: Path) -> None:
    pending = root / "etc/network/interfaces.new"
    require(not pending.exists() and not pending.is_symlink(), "pending configuration")
    includes = root / "etc/network/interfaces.d"
    require(
        includes.is_dir() and not list(includes.iterdir()),
        "included configuration drift",
    )


def check(candidate: bytes, checker: Any, root: Path = Path("/")) -> dict[str, Any]:
    source = root / "etc/network/interfaces"
    before = source.read_bytes()
    require(
        candidate == migration(before)
        and hashlib.sha256(candidate).hexdigest() == CANDIDATE_SHA256,
        "candidate is not the exact management-only migration",
    )
    clean(root)
    guests = checker.guest_snapshot(root)
    require(
        command(["dpkg-query", "-W", "-f=${Version}", "ifupdown2"]).strip()
        == checker.IFUPDOWN_VERSION,
        "installed parser version drift",
    )
    links = indexed(json.loads(command(["ip", "-j", "link", "show"])))
    for name in ("nic0", "nic5", "bond0", "vmbr0"):
        require(
            links[name]["mtu"] == 1500
            and {"UP", "LOWER_UP"} <= set(links[name]["flags"])
            and links[name]["operstate"] == "UP",
            "current bond health drift",
        )
        require(
            links[name].get("master")
            == {"nic0": "bond0", "nic5": "bond0", "bond0": "vmbr0"}.get(name),
            "bond/bridge membership drift",
        )
    bond = (root / "proc/net/bonding/bond0").read_text()
    sections = bond.split("Slave Interface: ")
    require(
        len(sections) == 3
        and "Bonding Mode: fault-tolerance (active-backup)\n" in sections[0]
        and "Primary Slave: nic0 (primary_reselect always)\n" in sections[0]
        and "Currently Active Slave: nic0\n" in sections[0]
        and "MII Polling Interval (ms): 100\n" in sections[0],
        "bond policy drift",
    )
    require(
        {part.splitlines()[0] for part in sections[1:]} == {"nic0", "nic5"}
        and all("MII Status: up\n" in part for part in sections),
        "bond member/carrier drift",
    )
    for name, speed in (("nic0", "10000"), ("nic5", "40000")):
        require(
            (root / "sys/class/net" / name / "speed").read_text().strip() == speed,
            "member speed drift",
        )
    require(
        (root / "sys/class/net/bond0/bonding/active_slave").read_text().strip()
        == "nic0",
        "active member drift",
    )
    require(
        (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").read_text().strip() == "0",
        "baseline USB IPv6 policy drift",
    )
    usb = links["nic1"]
    require(
        usb["address"] == USB_MAC
        and usb["mtu"] == 1500
        and "UP" not in usb["flags"]
        and "master" not in usb,
        "USB interface identity or ownership drift",
    )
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
        (physical / "idVendor").read_text().strip() == "0bda"
        and (physical / "idProduct").read_text().strip() == "8153",
        "USB hardware identity drift",
    )
    driver_info = command(["ethtool", "-i", "nic1"])
    require(
        "driver: r8152\n" in driver_info
        and "bus-info: usb-0000:00:1a.0-1.4\n" in driver_info,
        "USB controller path drift",
    )
    carrier_path = root / "sys/class/net/nic1/carrier"
    try:
        carrier: dict[str, Any] = {
            "value": carrier_path.read_text().strip(),
            "error": None,
        }
    except OSError as error:
        carrier = {"value": None, "error": str(error)}
    addresses = indexed(json.loads(command(["ip", "-j", "address", "show"])))
    require(
        all(
            not addresses[name]["addr_info"]
            for name in ("nic0", "nic1", "nic5", "bond0")
        ),
        "member/USB address drift",
    )
    ipv4 = [
        entry for entry in addresses["vmbr0"]["addr_info"] if entry["family"] == "inet"
    ]
    require(
        len(ipv4) == 1
        and ipv4[0]["local"] == "192.168.0.188"
        and ipv4[0]["prefixlen"] == 24,
        "current management address drift",
    )
    routes = json.loads(command(["ip", "-j", "-4", "route", "show", "default"]))
    require(
        len(routes) == 1
        and routes[0].get("dst") == "default"
        and routes[0].get("gateway") == "192.168.0.1"
        and routes[0].get("dev") == "vmbr0",
        "current default route drift",
    )
    bridge = dict(checker.BRIDGE)
    bridge.update(
        addr_method="manual",
        config={"bridge-ports": "bond0", "bridge-stp": "off", "bridge-fd": "0"},
    )
    expected = [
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
    ]
    require(
        json.loads(
            command(["ifquery", "-i", "/dev/stdin", "-a", "-o", "json"], candidate)
        )
        == expected,
        "complete candidate parser result drift",
    )
    for vm in ("100", "200"):
        require(
            command(["qm", "status", vm]).strip() == "status: running",
            "guest not running",
        )
    require(source.read_bytes() == before, "interfaces changed during check")
    clean(root)
    require(
        checker.guest_snapshot(root) == guests,
        "guest configuration changed during check",
    )
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "uid": os.geteuid(),
        "preparation_passed": True,
        "baseline_sha256": BASELINE_SHA256,
        "candidate_sha256": CANDIDATE_SHA256,
        "guest_snapshot": guests,
        "usb_device_path": str(device.resolve()),
        "usb_driver_info": driver_info,
        "usb_carrier": carrier,
        "usb_administratively_down": True,
        "live_path_accepted": False,
        "apply_admitted": False,
        "lease_ownership_verified": False,
        "final_routes_verified": False,
        "pve_trust_verified": False,
        "configuration_changed": False,
        "remaining_gates": [
            "USB Ethernet termination and actual live path",
            "Address reservation/lease ownership",
            "Reviewed bounded apply/rollback with independent rescue",
            "Live routes and trusted PVE access",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument(
        "--checker",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "bond/check-bond.py",
    )
    args = parser.parse_args()
    require(
        os.geteuid() == 0 and socket.gethostname() == "pve",
        "read-only PVE root execution required",
    )
    print(
        json.dumps(
            check(args.candidate.read_bytes(), load_checker(args.checker)),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
