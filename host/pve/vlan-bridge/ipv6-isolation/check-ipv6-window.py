#!/usr/bin/env python3
"""Read-only checks for PVE bridge IPv6 isolation; never applies it."""

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
from types import ModuleType

BASE = Path(__file__).resolve().parent


def load_bond() -> ModuleType:
    cached = sys.modules.get("vlan_bond_check")
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(
        "vlan_bond_check", BASE / "check-bond.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bond = load_bond()
Rejected = bond.Rejected
require = bond.require
command = bond.command
BASELINE_SHA256 = "f2d3a8b2497e57c460251a6c46df9151e2f03a3247a4316109030209e9c6781f"
CANDIDATE_SHA256 = "b1f388009711d016900a60f01f5d94e68b2be3c7e61e9e4347d8b02d2cfea579"
VLAN_CONFIG = {
    "bridge-vlan-aware": "yes",
    "bridge-pvid": "1",
    "bridge-vids": "1 10 20 30 40 50",
}


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def expected_kernel(phase: str, active: str, usb_device_path: str) -> dict:
    return {
        "bond_mode": "active-backup",
        "primary": "nic0",
        "active_slave": active,
        "miimon_ms": 100,
        "members_up": ["nic5"],
        "mtu": 1500,
        "management_ipv4": "10.72.10.10/24",
        "gateway": "10.72.10.1",
        "management_interface": "nic1",
        "usb_mac": "3c:18:a0:44:1e:95",
        "usb_bus": "usb-0000:00:1a.0-1.4",
        "usb_device_path": usb_device_path,
        "usb_ipv6_disabled": True,
        "vlan_filtering": 1,
        "default_pvid": 1,
        "vmbr0_ipv6_disabled": phase == "after",
    }


def parsed_expected(phase: str) -> list:
    bridge = copy.deepcopy(bond.BRIDGE)
    bridge.update(
        addr_method="manual",
        config={"bridge-ports": "bond0", "bridge-stp": "off", "bridge-fd": "0"},
    )
    bridge["config"].update(VLAN_CONFIG)
    if phase == "after":
        bridge["config"]["disable-ipv6"] = "yes"
    return [
        {
            "name": "lo",
            "addr_method": "loopback",
            "addr_family": "inet",
            "auto": True,
            "config": {},
        },
        bond.BOND,
        bridge,
        {
            "name": "nic1",
            "addr_method": "static",
            "addr_family": "inet",
            "auto": True,
            "config": {
                "disable-ipv6": "yes",
                "address": "10.72.10.10/24",
                "gateway": "10.72.10.1",
            },
        },
    ]


def guests(snapshot: dict) -> dict:
    return json.loads(json.dumps(snapshot))


def config_guard(root: Path) -> bytes:
    pending = root / "etc/network/interfaces.new"
    require(
        not pending.exists() and not pending.is_symlink(), "pending host configuration"
    )
    included = root / "etc/network/interfaces.d"
    require(
        included.is_dir() and not list(included.iterdir()),
        "included configuration unavailable or nonempty",
    )
    return bond.private_bytes(root / "etc/network/interfaces")[0]


def guest_ports(root: Path) -> set[str]:
    """Bind the fixed native guest ports to their active, reviewed NIC fields."""
    ports = set()
    for vm, mac in (("100", "BC:24:11:F0:D6:4D"), ("200", "BC:24:11:87:F2:2B")):
        content = bond.private_bytes(root / f"etc/pve/nodes/pve/qemu-server/{vm}.conf")[
            0
        ]
        active = content.decode("utf-8").split("[", 1)[0]
        network = [
            line for line in active.splitlines() if re.match(r"\s*net\d+\s*:", line)
        ]
        require(
            len(network) == 1 and network[0].startswith("net0:"),
            "reviewed guest NIC membership drift",
        )
        fields = network[0].split(":", 1)[1].strip().split(",")
        options = dict(field.split("=", 1) for field in fields)
        require(
            len(options) == len(fields)
            and options.get("virtio") == mac
            and options.get("bridge") == "vmbr0"
            and options.get("firewall") == "0",
            "reviewed guest NIC identity/bridge/firewall drift",
        )
        ports.add(f"tap{vm}i0")
    return ports


def runtime(root: Path, phase: str) -> dict:
    sections = (root / "proc/net/bonding/bond0").read_text().split("Slave Interface: ")
    require(len(sections) == 3, "bond slave count drift")
    header = sections[0]
    require(
        all(
            field in header.splitlines()
            for field in (
                "Bonding Mode: fault-tolerance (active-backup)",
                "MII Status: up",
                "MII Polling Interval (ms): 100",
            )
        ),
        "bond mode/MII drift",
    )
    require(
        any(line.startswith("Primary Slave: nic0 ") for line in header.splitlines()),
        "bond primary drift",
    )
    active = [
        line.removeprefix("Currently Active Slave: ")
        for line in header.splitlines()
        if line.startswith("Currently Active Slave: ")
    ]
    require(len(active) == 1 and active[0] == "nic5", "bond active member drift")
    slaves = {section.splitlines()[0]: section.splitlines() for section in sections[1:]}
    require(
        set(slaves) == {"nic0", "nic5"}
        and "MII Status: down" in slaves["nic0"]
        and "MII Status: up" in slaves["nic5"],
        "bond member MII drift",
    )
    links = json.loads(command(["ip", "-d", "-j", "link", "show"]))
    by_name = {item["ifname"]: item for item in links}
    require(len(by_name) == len(links), "duplicate links")
    for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0"):
        require(
            name in by_name
            and by_name[name]["mtu"] == 1500
            and "UP" in by_name[name]["flags"],
            "link/MTU drift: " + name,
        )
    require(
        "LOWER_UP" not in by_name["nic0"]["flags"]
        and "NO-CARRIER" in by_name["nic0"]["flags"]
        and "LOWER_UP" in by_name["nic5"]["flags"],
        "bond member carrier drift",
    )
    require(
        by_name["nic0"].get("master") == "bond0"
        and by_name["nic5"].get("master") == "bond0"
        and by_name["bond0"].get("master") == "vmbr0",
        "bond/bridge membership drift",
    )
    ports = guest_ports(root)
    require(
        {name for name, item in by_name.items() if item.get("master") == "bond0"}
        == {"nic0", "nic5"}
        and {name for name, item in by_name.items() if item.get("master") == "vmbr0"}
        == {"bond0"} | ports
        and all(by_name[name].get("master") == "vmbr0" for name in ports)
        and {
            name for name in by_name if name.startswith(("tap", "fwpr", "fwln", "fwbr"))
        }
        == ports
        and by_name["nic1"].get("master") is None
        and by_name["vmbr0"].get("master") is None,
        "unexpected interface membership",
    )
    require(
        by_name["nic1"].get("address") == "3c:18:a0:44:1e:95"
        and "LOWER_UP" in by_name["nic1"]["flags"],
        "USB MAC/carrier drift",
    )
    device = root / "sys/class/net/nic1/device"
    require(
        device.is_symlink() and device.resolve().is_relative_to(root / "sys/devices"),
        "USB device path drift",
    )
    require(
        (device / "driver").is_symlink()
        and (device / "driver").resolve().name == "r8152",
        "USB driver drift",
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
    require(
        (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").read_text().strip() == "1",
        "USB IPv6 policy drift",
    )
    info = by_name["vmbr0"]["linkinfo"]
    require(info["info_kind"] == "bridge", "bridge kind drift")
    filtering = info["info_data"]["vlan_filtering"]
    pvid = info["info_data"]["vlan_default_pvid"]
    require(filtering == 1 and pvid == 1, "bridge VLAN filtering/PVID drift")
    vmbr0_ipv6_disabled = (
        (root / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6").read_text().strip()
    )
    require(
        vmbr0_ipv6_disabled == ("1" if phase == "after" else "0"),
        "vmbr0 IPv6 policy drift",
    )
    addresses = json.loads(command(["ip", "-j", "address", "show"]))
    by_address = {item["ifname"]: item["addr_info"] for item in addresses}
    require(
        len(by_address) == len(addresses) and set(by_address) == set(by_name),
        "incomplete or duplicate address evidence",
    )
    require(
        all(
            name in by_address and not by_address[name]
            for name in ("nic0", "nic5", "bond0")
        ),
        "member address drift or missing evidence",
    )
    require(
        not any(entry["family"] == "inet6" for entry in by_address["nic1"]),
        "USB IPv6 address drift",
    )
    vmbr0_v6 = [entry for entry in by_address["vmbr0"] if entry["family"] == "inet6"]
    require(
        not vmbr0_v6
        if phase == "after"
        else any(
            entry.get("scope") == "global" and entry.get("prefixlen") == 64
            for entry in vmbr0_v6
        ),
        "vmbr0 IPv6 address policy drift",
    )
    ipv4 = [
        (name, entry)
        for name, entries in by_address.items()
        for entry in entries
        if entry["family"] == "inet"
        and not (
            name == "lo" and entry["local"] == "127.0.0.1" and entry["prefixlen"] == 8
        )
    ]
    require(
        len(ipv4) == 1
        and ipv4[0][0] == "nic1"
        and ipv4[0][1]["local"] == "10.72.10.10"
        and ipv4[0][1]["prefixlen"] == 24,
        "management address drift",
    )
    routes = json.loads(command(["ip", "-j", "-4", "route", "show", "default"]))
    require(
        len(routes) == 1
        and routes[0].get("dst") == "default"
        and routes[0].get("gateway") == "10.72.10.1"
        and routes[0].get("dev") == "nic1",
        "management route drift",
    )
    require(
        json.loads(command(["ip", "-j", "-6", "route", "show", "default"])) == [],
        "unexpected IPv6 default route",
    )
    bridge_routes = json.loads(
        command(["ip", "-j", "-6", "route", "show", "dev", "vmbr0"])
    )
    require(
        not bridge_routes
        if phase == "after"
        else any(row.get("dst") == "fd69:3d03:d12e:428e::/64" for row in bridge_routes),
        "vmbr0 IPv6 route policy drift",
    )
    return expected_kernel(phase, active[0], str(device.resolve()))


def check(
    candidate: bytes,
    phase: str,
    root: Path = Path("/"),
    before_receipt: dict | None = None,
) -> dict:
    require(phase in ("before", "after"), "unknown phase")
    baseline = candidate.replace(
        b"iface vmbr0 inet manual\n\tdisable-ipv6 yes\n",
        b"iface vmbr0 inet manual\n",
        1,
    )
    require(
        digest(baseline) == BASELINE_SHA256 and digest(candidate) == CANDIDATE_SHA256,
        "versioned configuration drift",
    )
    installed = config_guard(root)
    require(
        installed == (baseline if phase == "before" else candidate),
        "installed interfaces drift",
    )
    snapshot = bond.guest_snapshot(root)
    guest_hashes = guests(snapshot)
    if phase == "after":
        if not isinstance(before_receipt, dict):
            raise Rejected("after requires a before receipt")
        before_kernel = before_receipt.get("kernel")
        require(
            isinstance(before_kernel, dict)
            and isinstance(before_kernel.get("usb_device_path"), str)
            and before_kernel.get("active_slave") in ("nic0", "nic5")
            and before_kernel
            == expected_kernel(
                "before",
                before_kernel["active_slave"],
                before_kernel["usb_device_path"],
            ),
            "before receipt kernel evidence missing or contradictory",
        )
        require(
            all(
                before_receipt.get(key) == value
                for key, value in {
                    "phase": "before",
                    "ipv6_window_check": "passed",
                    "baseline_sha256": BASELINE_SHA256,
                    "candidate_sha256": CANDIDATE_SHA256,
                    "installed_sha256": BASELINE_SHA256,
                    "ifupdown2_version": bond.IFUPDOWN_VERSION,
                    "guest_snapshot": guest_hashes,
                    "parsed_configuration_verified": True,
                }.items()
            ),
            "before receipt or cross-phase guest drift",
        )
    require(
        command(["dpkg-query", "-W", "-f=${Version}", "ifupdown2"]).strip()
        == bond.IFUPDOWN_VERSION,
        "ifupdown2 version drift",
    )
    for content, state in ((baseline, "before"), (candidate, "after")):
        parsed = json.loads(
            command(["ifquery", "-i", "/dev/stdin", "-a", "-o", "json"], content)
        )
        require(
            parsed == parsed_expected(state),
            "parsed configuration differs from fixed preview",
        )
    kernel = runtime(root, phase)
    if phase == "after":
        require(
            before_receipt is not None
            and kernel["usb_device_path"] == before_receipt["kernel"]["usb_device_path"]
            and kernel["active_slave"] == before_receipt["kernel"]["active_slave"]
            and kernel["members_up"] == before_receipt["kernel"]["members_up"],
            "management or bond path changed across phases",
        )
    require(runtime(root, phase) == kernel, "runtime changed during check")
    require(
        config_guard(root) == installed, "installed interfaces changed during check"
    )
    require(
        bond.guest_snapshot(root) == snapshot, "guest snapshot changed during check"
    )
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "phase": phase,
        "ipv6_window_check": "passed",
        "baseline_sha256": BASELINE_SHA256,
        "candidate_sha256": CANDIDATE_SHA256,
        "installed_sha256": digest(installed),
        "ifupdown2_version": bond.IFUPDOWN_VERSION,
        "parsed_configuration_verified": True,
        "guest_snapshot": guest_hashes,
        "kernel": kernel,
        "apply_admitted": False,
        "limitations": [
            "Read-only observations do not exclude concurrent writers after the check.",
            "No tagged guest forwarding, switch transport, firewall, management migration or recovery acceptance tested.",
            "Before receipt is operator-supplied evidence, not a signed attestation.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=("before", "after"))
    parser.add_argument(
        "--candidate-hex",
        help="versioned candidate encoded as hex; default is adjacent interfaces",
    )
    parser.add_argument(
        "--before-receipt",
        type=Path,
        help="JSON output of a passed before check; required after",
    )
    args = parser.parse_args()
    try:
        candidate = (
            bytes.fromhex(args.candidate_hex)
            if args.candidate_hex
            else (BASE / "interfaces").read_bytes()
        )
        receipt = (
            json.loads(args.before_receipt.read_text()) if args.before_receipt else None
        )
        report = check(candidate, args.phase, before_receipt=receipt)
    except Rejected as error:
        print(f"PVE IPv6 isolation check failed: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print(
            "PVE IPv6 isolation check failed: incomplete evidence or host state drift",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
