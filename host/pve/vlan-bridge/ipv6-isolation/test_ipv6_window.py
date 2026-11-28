"""Host-side checks for the PVE bridge IPv6 isolation window."""

import importlib.util
import json
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "check_ipv6_window", BASE / "check-ipv6-window.py"
)
assert SPEC and SPEC.loader
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)
BASELINE = (BASE / "interfaces.baseline").read_bytes()
CANDIDATE = (BASE / "interfaces").read_bytes()
ULA = "fd69:3d03:d12e:428e:20a:f7ff:fe14:8c90"


def guest_snapshot(_root):
    return {
        "directory_membership": {
            "nodes": ["pve"],
            "qemu-server": ["100.conf", "200.conf"],
            "lxc": [],
        },
        "vm_config_sha256": {"100.conf": "a" * 64, "200.conf": "b" * 64},
        "pci_mapping_sha256": check.bond.PCI_MAPPING_SHA256,
        "file_identities": {"100.conf": [1, 2]},
    }


@pytest.fixture
def host(tmp_path, monkeypatch):
    network = tmp_path / "etc/network"
    network.mkdir(parents=True)
    (network / "interfaces").write_bytes(BASELINE)
    (network / "interfaces.d").mkdir()
    proc = tmp_path / "proc/net/bonding"
    proc.mkdir(parents=True)
    (proc / "bond0").write_text(
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        "Currently Active Slave: nic5\nMII Status: up\n"
        "MII Polling Interval (ms): 100\nSlave Interface: nic0\n"
        "MII Status: down\nSlave Interface: nic5\nMII Status: up\n"
    )
    guest_dir = tmp_path / "etc/pve/nodes/pve/qemu-server"
    guest_dir.mkdir(parents=True)
    for vm, mac in (("100", "BC:24:11:F0:D6:4D"), ("200", "BC:24:11:87:F2:2B")):
        (guest_dir / f"{vm}.conf").write_text(
            f"net0: virtio={mac},bridge=vmbr0,firewall=0\n"
        )
    usb = tmp_path / "sys/devices/pci0000:00/usb1/1-1/1-1.4/1-1.4:1.0"
    usb.mkdir(parents=True)
    (usb.parent / "idVendor").write_text("0bda")
    (usb.parent / "idProduct").write_text("8153")
    driver = tmp_path / "sys/bus/usb/drivers/r8152"
    driver.mkdir(parents=True)
    (usb / "driver").symlink_to(driver)
    nic = tmp_path / "sys/class/net/nic1"
    nic.mkdir(parents=True)
    (nic / "device").symlink_to(usb)
    nic1_ipv6 = tmp_path / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    nic1_ipv6.parent.mkdir(parents=True)
    nic1_ipv6.write_text("1")
    vmbr_ipv6 = tmp_path / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6"
    vmbr_ipv6.parent.mkdir(parents=True)
    vmbr_ipv6.write_text("0")
    ports = [{"ifname": f"tap{vm}i0", "master": "vmbr0"} for vm in ("100", "200")]
    links = [
        {
            "ifname": name,
            "mtu": 1500,
            "flags": (["UP", "NO-CARRIER"] if name == "nic0" else ["UP", "LOWER_UP"]),
            **({"master": "bond0"} if name in ("nic0", "nic5") else {}),
            **({"master": "vmbr0"} if name == "bond0" else {}),
            **({"address": "3c:18:a0:44:1e:95"} if name == "nic1" else {}),
            **(
                {
                    "linkinfo": {
                        "info_kind": "bridge",
                        "info_data": {"vlan_filtering": 1, "vlan_default_pvid": 1},
                    }
                }
                if name == "vmbr0"
                else {}
            ),
        }
        for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
    ] + ports
    addresses = [
        {
            "ifname": name,
            "addr_info": (
                [{"family": "inet", "local": "10.72.10.10", "prefixlen": 24}]
                if name == "nic1"
                else [
                    {
                        "family": "inet6",
                        "local": ULA,
                        "prefixlen": 64,
                        "scope": "global",
                    },
                    {
                        "family": "inet6",
                        "local": "fe80::20a:f7ff:fe14:8c90",
                        "prefixlen": 64,
                        "scope": "link",
                    },
                ]
                if name == "vmbr0"
                else []
            ),
        }
        for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
    ] + [{"ifname": row["ifname"], "addr_info": []} for row in ports]
    outputs = {"links": links, "addresses": addresses}
    routes4 = [{"dst": "default", "gateway": "10.72.10.1", "dev": "nic1"}]
    routes6 = [{"dst": "fd69:3d03:d12e:428e::/64", "dev": "vmbr0"}]

    def command(argv, content=None):
        if argv[0] == "qm":
            return "status: running"
        if argv[0] == "ethtool":
            return "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n"
        if argv[0] == "dpkg-query":
            return check.bond.IFUPDOWN_VERSION
        if argv[0] == "ifquery":
            phase = "after" if content == CANDIDATE else "before"
            return json.dumps(check.parsed_expected(phase))
        if "address" in argv:
            return json.dumps(outputs["addresses"])
        if "route" in argv:
            if "-6" in argv and "default" in argv:
                return "[]"
            return json.dumps(routes6 if "-6" in argv else routes4)
        if "link" in argv:
            return json.dumps(outputs["links"])
        raise AssertionError(argv)

    monkeypatch.setattr(check, "command", command)
    monkeypatch.setattr(check.bond, "guest_snapshot", guest_snapshot)
    return tmp_path, outputs, routes6, vmbr_ipv6


def test_candidate_only_disables_host_ipv6_on_vmbr0():
    assert BASELINE == Path("host/pve/usb-management/interfaces.vlan10").read_bytes()
    assert (
        CANDIDATE.replace(
            b"iface vmbr0 inet manual\n\tdisable-ipv6 yes\n",
            b"iface vmbr0 inet manual\n",
            1,
        )
        == BASELINE
    )
    assert b"disable-ipv6 yes" in CANDIDATE
    assert b"address 10.72.10.10/24" in CANDIDATE
    assert b"bridge-vids 1 10 20 30 40 50" in CANDIDATE


def test_before_after_keeps_usb_management_and_guests(host):
    root, outputs, routes6, vmbr_ipv6 = host
    before = check.check(CANDIDATE, "before", root)
    (root / "etc/network/interfaces").write_bytes(CANDIDATE)
    vmbr_ipv6.write_text("1")
    next(row for row in outputs["addresses"] if row["ifname"] == "vmbr0")[
        "addr_info"
    ] = []
    routes6.clear()
    after = check.check(CANDIDATE, "after", root, before)
    assert before["kernel"]["management_ipv4"] == after["kernel"]["management_ipv4"]
    assert before["guest_snapshot"] == after["guest_snapshot"]
    assert after["kernel"]["vmbr0_ipv6_disabled"] is True


@pytest.mark.parametrize("drift", ["active", "mii", "carrier"])
def test_before_rejects_bond_state_drift(host, drift):
    root, outputs, _, _ = host
    bond = root / "proc/net/bonding/bond0"
    if drift == "active":
        bond.write_text(
            bond.read_text().replace(
                "Currently Active Slave: nic5", "Currently Active Slave: nic0"
            )
        )
    elif drift == "mii":
        bond.write_text(
            bond.read_text().replace(
                "Slave Interface: nic0\nMII Status: down",
                "Slave Interface: nic0\nMII Status: up",
            )
        )
    else:
        nic5 = next(row for row in outputs["links"] if row["ifname"] == "nic5")
        nic5["flags"] = ["UP", "NO-CARRIER"]

    with pytest.raises(check.Rejected):
        check.check(CANDIDATE, "before", root)


@pytest.mark.parametrize("drift", ["sysctl", "address", "route"])
def test_after_rejects_ipv6_path_left_on_vmbr0(host, drift):
    root, outputs, routes6, vmbr_ipv6 = host
    before = check.check(CANDIDATE, "before", root)
    (root / "etc/network/interfaces").write_bytes(CANDIDATE)
    vmbr_ipv6.write_text("1")
    next(row for row in outputs["addresses"] if row["ifname"] == "vmbr0")[
        "addr_info"
    ] = []
    routes6.clear()
    if drift == "sysctl":
        vmbr_ipv6.write_text("0")
    elif drift == "address":
        next(row for row in outputs["addresses"] if row["ifname"] == "vmbr0")[
            "addr_info"
        ] = [{"family": "inet6", "local": ULA, "prefixlen": 64, "scope": "global"}]
    else:
        routes6.append({"dst": "fd69:3d03:d12e:428e::/64", "dev": "vmbr0"})
    with pytest.raises(check.Rejected):
        check.check(CANDIDATE, "after", root, before)
