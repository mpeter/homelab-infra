#!/usr/bin/env python3
"""Read-only host checks for the fixed active-backup candidate; never applies it."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

BASELINE_SHA256 = "f2693a086393766f52f6a088961f20d7c2b6fc686aa3f1ce02ae95456dddc78a"
CANDIDATE_SHA256 = "09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29"
IFUPDOWN_VERSION = "3.3.0-1+pmx12"
PCI_MAPPING_SHA256 = "5796881e1a433068690e7b97608fb5f5e1529edffffa9df4620783270d959caa"
VM200_HOSTPCI = "hostpci0: mapping=nas-hba,pcie=1,rombar=0,x-vga=0"
BOND = {
    "name": "bond0",
    "addr_method": "manual",
    "addr_family": "inet",
    "auto": True,
    "config": {
        "bond-slaves": "nic0 nic5",
        "bond-mode": "active-backup",
        "bond-primary": "nic0",
        "bond-miimon": "100",
    },
}
BRIDGE = {
    "name": "vmbr0",
    "addr_method": "static",
    "addr_family": "inet",
    "auto": True,
    "config": {
        "address": "192.168.0.188/24",
        "gateway": "192.168.0.1",
        "bridge-ports": "bond0",
        "bridge-stp": "off",
        "bridge-fd": "0",
    },
}


class Rejected(ValueError):
    """Observed host state differs or could not be completely checked."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Rejected(message)


def command(argv: list[str], candidate: bytes | None = None) -> str:
    result = subprocess.run(
        argv, input=candidate, capture_output=True, timeout=15, check=False
    )
    require(result.returncode == 0, "read-only command failed")
    require(not result.stderr.strip(), "read-only command reported a diagnostic")
    return result.stdout.decode("utf-8")


def private_bytes(path: Path) -> tuple[bytes, tuple[int, int]]:
    """Read a regular guest/mapping file without following a final symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode), "guest file unavailable")
        content = stream.read()
        current = path.lstat()
        require(
            stat.S_ISREG(current.st_mode)
            and (info.st_dev, info.st_ino) == (current.st_dev, current.st_ino),
            "guest file replaced during read",
        )
        return content, (info.st_dev, info.st_ino)


def guest_snapshot(root: Path) -> dict:
    """Validate only the reviewed single-node, two-VM PCI ownership baseline."""
    pve = root / "etc/pve"
    directories = {
        "nodes": pve / "nodes",
        "node": pve / "nodes/pve",
        "qemu-server": pve / "nodes/pve/qemu-server",
        "lxc": pve / "nodes/pve/lxc",
        "mapping": pve / "mapping",
    }
    identities = {}
    for name, path in directories.items():
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode), "guest directory unavailable")
        identities[name] = (info.st_dev, info.st_ino)
    members = {
        name: sorted(item.name for item in directories[name].iterdir())
        for name in ("nodes", "qemu-server", "lxc")
    }
    require(members["nodes"] == ["pve"], "single-node guest baseline drift")
    require(members["qemu-server"] == ["100.conf", "200.conf"], "VM membership drift")
    require(members["lxc"] == [], "container membership drift")
    for name in ("qemu-server", "lxc"):
        alias = pve / name
        require(
            alias.is_dir() and alias.resolve() == directories[name].resolve(),
            "local guest directory alias drift",
        )
        info = alias.lstat()
        identities[f"local-{name}"] = (info.st_dev, info.st_ino)
    digests = {}
    file_identities = {}
    for vm in ("100", "200"):
        content, identity = private_bytes(directories["qemu-server"] / f"{vm}.conf")
        file_identities[f"{vm}.conf"] = identity
        pci_fields = []
        in_section = False
        for line in content.decode("utf-8").splitlines():
            require(
                not line.lstrip().startswith("args"),
                "custom QEMU arguments are outside the reviewed guest baseline",
            )
            if line.strip().startswith("["):
                in_section = True
            if line.lstrip().startswith("hostpci"):
                require(not in_section, "pending or snapshot guest PCI assignment")
                pci_fields.append(line)
        require(
            pci_fields == ([] if vm == "100" else [VM200_HOSTPCI]),
            "guest PCI fields differ from the reviewed snapshot",
        )
        digests[f"{vm}.conf"] = hashlib.sha256(content).hexdigest()
    mapping, identity = private_bytes(pve / "mapping/pci.cfg")
    file_identities["pci.cfg"] = identity
    mapping_digest = hashlib.sha256(mapping).hexdigest()
    require(mapping_digest == PCI_MAPPING_SHA256, "PCI mapping baseline drift")
    return {
        "directory_identities": identities,
        "file_identities": file_identities,
        "directory_membership": members,
        "vm_config_sha256": digests,
        "pci_mapping_sha256": mapping_digest,
    }


def check(candidate: bytes, root: Path = Path("/")) -> dict:
    require(
        hashlib.sha256(candidate).hexdigest() == CANDIDATE_SHA256,
        "candidate differs from the versioned preview",
    )
    source = root / "etc/network/interfaces"
    before = source.read_bytes()
    require(
        hashlib.sha256(before).hexdigest() == BASELINE_SHA256,
        "host interfaces differ from the captured baseline",
    )
    pending = root / "etc/network/interfaces.new"
    require(
        not pending.exists() and not pending.is_symlink(), "pending host configuration"
    )
    included = root / "etc/network/interfaces.d"
    require(included.is_dir(), "included configuration directory unavailable")
    require(not list(included.iterdir()), "included configuration is no longer empty")
    guests_before = guest_snapshot(root)
    require(
        command(["dpkg-query", "-W", "-f=${Version}", "ifupdown2"]).strip()
        == IFUPDOWN_VERSION,
        "ifupdown2 differs from the verified parser",
    )
    links = json.loads(command(["ip", "-j", "link", "show"]))
    by_name = {item["ifname"]: item for item in links}
    require(len(by_name) == len(links), "duplicate link evidence")
    require("bond0" not in by_name, "bond0 already exists")
    for name in ("nic0", "nic5", "vmbr0"):
        require(name in by_name, "required interface missing")
        require(by_name[name]["mtu"] == 1500, "host MTU drift")
    require(by_name["nic0"].get("master") == "vmbr0", "primary bridge membership drift")
    require("master" not in by_name["nic5"], "standby interface is already owned")
    require(
        "UP" not in by_name["nic5"]["flags"],
        "standby is no longer administratively down",
    )
    require(
        {"UP", "LOWER_UP"}.issubset(by_name["nic0"]["flags"]),
        "primary link is not up",
    )
    require("UP" in by_name["vmbr0"]["flags"], "management bridge is not up")
    device = root / "sys/class/net/nic5/device"
    require(device.is_symlink(), "standby PCI device unavailable")
    require(device.resolve().name == "0000:48:00.0", "standby PCI identity drift")
    driver = device / "driver"
    require(
        driver.is_symlink() and driver.resolve().name == "mlx4_core",
        "standby driver drift",
    )
    addresses = json.loads(command(["ip", "-j", "address", "show"]))
    management = [item for item in addresses if item["ifname"] == "vmbr0"]
    require(len(management) == 1, "management address evidence incomplete")
    ipv4 = [item for item in management[0]["addr_info"] if item["family"] == "inet"]
    require(
        len(ipv4) == 1
        and ipv4[0]["local"] == "192.168.0.188"
        and ipv4[0]["prefixlen"] == 24,
        "management address drift",
    )
    standby = [item for item in addresses if item["ifname"] == "nic5"]
    require(len(standby) == 1 and not standby[0]["addr_info"], "standby address drift")
    routes = json.loads(command(["ip", "-j", "-4", "route", "show", "default"]))
    require(
        len(routes) == 1
        and routes[0].get("gateway") == "192.168.0.1"
        and routes[0].get("dev") == "vmbr0"
        and routes[0].get("dst") == "default",
        "management default route drift",
    )
    parsed = json.loads(
        command(["ifquery", "-i", "/dev/stdin", "-a", "-o", "json"], candidate)
    )
    require(
        parsed
        == [
            {
                "name": "lo",
                "addr_method": "loopback",
                "addr_family": "inet",
                "auto": True,
                "config": {},
            },
            BOND,
            BRIDGE,
        ],
        "candidate parser result differs from the verified preview",
    )
    require(source.read_bytes() == before, "host interfaces changed during check")
    require(
        not pending.exists() and not pending.is_symlink(),
        "pending configuration appeared",
    )
    require(
        not list(included.iterdir()), "included configuration appeared during check"
    )
    require(
        guest_snapshot(root) == guests_before, "guest snapshot changed during check"
    )
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "host_candidate_check": "passed",
        "baseline_sha256": BASELINE_SHA256,
        "candidate_sha256": CANDIDATE_SHA256,
        "ifupdown2_version": IFUPDOWN_VERSION,
        "guest_pci_snapshot": {
            "verified": True,
            "scope": "reviewed single node pve; VM 100 without hostpci; VM 200 nas-hba only; no custom QEMU args or containers",
            "directory_membership": guests_before["directory_membership"],
            "vm_config_sha256": guests_before["vm_config_sha256"],
            "pci_mapping_sha256": PCI_MAPPING_SHA256,
            "mapped_pci_device": "0000:02:00.0",
            "excluded_standby_pci_device": "0000:48:00.0",
        },
        "apply_admitted": False,
        "remaining_gates": [
            "Fresh switch identity, port/cable correlation, VLAN and MTU checks",
            "Actual configuration restore and independent privileged rescue acceptance",
            "Exact host backup, bounded apply/rollback and concurrent-change exclusion",
            "Live bond readback and each-member physical failover/traffic tests",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--candidate-hex",
        required=True,
        help="versioned interfaces file encoded as hex",
    )
    args = parser.parse_args()
    try:
        report = check(bytes.fromhex(args.candidate_hex))
    except Rejected as error:
        print(f"bond check failed: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print(
            "bond check failed: host state drift or incomplete evidence",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
