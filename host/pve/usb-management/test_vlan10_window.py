"""Read-only VLAN bridge checks against disposable files and command evidence."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "check_vlan_bridge", BASE / "check-vlan10-window.py"
)
assert SPEC and SPEC.loader
vlan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vlan)
CANDIDATE = (BASE / "interfaces.vlan10").read_bytes()
BASELINE = (BASE / "interfaces.vlan10.baseline").read_bytes()


def usb_identity(root):
    physical = root / "sys/devices/usb1/1-1/1-1.4"
    device = physical / "1-1.4:1.0"
    device.mkdir(parents=True)
    (physical / "idVendor").write_text("0bda")
    (physical / "idProduct").write_text("8153")
    driver = root / "sys/bus/usb/drivers/r8152"
    driver.mkdir(parents=True)
    (device / "driver").symlink_to(driver)
    interface = root / "sys/class/net/nic1"
    interface.mkdir(parents=True)
    (interface / "device").symlink_to(device)
    ipv6 = root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    ipv6.parent.mkdir(parents=True)
    ipv6.write_text("1")


def guest_config(root):
    directory = root / "etc/pve/nodes/pve/qemu-server"
    directory.mkdir(parents=True)
    for vm, mac in (("100", "BC:24:11:F0:D6:4D"), ("200", "BC:24:11:87:F2:2B")):
        (directory / f"{vm}.conf").write_text(
            f"net0: virtio={mac},bridge=vmbr0,firewall=0\n"
        )


def guest_links():
    return [{"ifname": f"tap{vm}i0", "master": "vmbr0"} for vm in ("100", "200")]


@pytest.fixture
def host(tmp_path, monkeypatch):
    network = tmp_path / "etc/network"
    network.mkdir(parents=True)
    (network / "interfaces").write_bytes(BASELINE)
    (network / "interfaces.d").mkdir()
    proc = tmp_path / "proc/net/bonding"
    proc.mkdir(parents=True)
    (proc / "bond0").write_text(
        "Bonding Mode: fault-tolerance (active-backup)\nPrimary Slave: nic0 (primary_reselect always)\nCurrently Active Slave: nic0\nMII Status: up\nMII Polling Interval (ms): 100\nSlave Interface: nic0\nMII Status: up\nSlave Interface: nic5\nMII Status: up\n"
    )
    snapshot = {
        "directory_membership": {
            "nodes": ["pve"],
            "qemu-server": ["100.conf", "200.conf"],
            "lxc": [],
        },
        "vm_config_sha256": {"100.conf": "a" * 64, "200.conf": "b" * 64},
        "pci_mapping_sha256": vlan.bond.PCI_MAPPING_SHA256,
        "file_identities": {"100.conf": [1, 2]},
    }
    monkeypatch.setattr(
        vlan.bond, "guest_snapshot", lambda root: copy.deepcopy(snapshot)
    )
    usb_identity(tmp_path)
    guest_config(tmp_path)
    outputs = {
        "link": [
            {
                "ifname": name,
                "mtu": 1500,
                "flags": ["UP", "LOWER_UP"],
                **(
                    {"master": "bond0"}
                    if name in ("nic0", "nic5")
                    else {"master": "vmbr0"}
                    if name == "bond0"
                    else {"address": "3c:18:a0:44:1e:95"}
                    if name == "nic1"
                    else {
                        "linkinfo": {
                            "info_kind": "bridge",
                            "info_data": {"vlan_filtering": 1, "vlan_default_pvid": 1},
                        }
                    }
                ),
            }
            for name in ("nic0", "nic5", "bond0", "vmbr0", "nic1")
        ],
        "address": [
            {
                "ifname": name,
                "addr_info": [
                    {"family": "inet", "local": "192.168.0.190", "prefixlen": 24}
                ]
                if name == "nic1"
                else [],
            }
            for name in ("nic0", "nic5", "bond0", "vmbr0", "nic1")
        ],
        "route": [{"dst": "default", "dev": "nic1", "gateway": "192.168.0.1"}],
        "version": vlan.bond.IFUPDOWN_VERSION,
        "parser": None,
    }
    outputs["link"].extend(guest_links())
    outputs["address"].extend(
        {"ifname": link["ifname"], "addr_info": []} for link in guest_links()
    )
    calls = []

    def command(argv, candidate=None):
        calls.append((argv, candidate))
        if argv[0] == "qm":
            return "status: running"
        if argv[0] == "ethtool":
            return "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n"
        if "-6" in argv:
            return "[]"
        if argv[0] == "dpkg-query":
            return outputs["version"]
        if argv[0] == "ifquery":
            return json.dumps(
                outputs["parser"] or vlan.parsed_expected(True, "after" if candidate == CANDIDATE else "before")
            )
        key = next(key for key in ("link", "address", "route") if key in argv)
        return json.dumps(outputs[key])

    monkeypatch.setattr(vlan, "command", command)
    return tmp_path, outputs, snapshot, calls


def after(root, data):
    (root / "etc/network/interfaces").write_bytes(CANDIDATE)
    data["link"][3]["linkinfo"]["info_data"]["vlan_filtering"] = 1



def transition(root, outputs):
    (root / "etc/network/interfaces").write_bytes(CANDIDATE)
    next(row for row in outputs["address"] if row["ifname"] == "nic1")["addr_info"][0]["local"] = "10.72.10.10"
    outputs["route"][0]["gateway"] = "10.72.10.1"


def test_exact_usb_delta_preserves_bridge():
    assert BASELINE.replace(b"address 192.168.0.190/24", b"address 10.72.10.10/24").replace(b"gateway 192.168.0.1", b"gateway 10.72.10.1") == CANDIDATE
    assert b"bridge-vlan-aware yes" in BASELINE
    assert b"disable-ipv6 yes" in CANDIDATE


def test_before_after_and_restored_baseline(host):
    root, outputs, _, _ = host
    before = vlan.check(CANDIDATE, "before", root)
    transition(root, outputs)
    assert vlan.check(CANDIDATE, "after", root, before)["host_readback_passed"]
    (root / "etc/network/interfaces").write_bytes(BASELINE)
    next(row for row in outputs["address"] if row["ifname"] == "nic1")["addr_info"][0]["local"] = "192.168.0.190"
    outputs["route"][0]["gateway"] = "192.168.0.1"
    assert vlan.check(CANDIDATE, "before", root)["kernel"]["management_interface"] == "nic1"


def test_expected_primary_down_standby_active(host):
    root, outputs, _, _ = host
    proc = root / "proc/net/bonding/bond0"
    proc.write_text(proc.read_text().replace("Currently Active Slave: nic0", "Currently Active Slave: nic5").replace("Slave Interface: nic0\nMII Status: up", "Slave Interface: nic0\nMII Status: down"))
    next(row for row in outputs["link"] if row["ifname"] == "nic0")["flags"] = ["UP"]
    before = vlan.check(CANDIDATE, "before", root)
    transition(root, outputs)
    assert vlan.check(CANDIDATE, "after", root, before)["kernel"]["active_slave"] == "nic5"


@pytest.mark.parametrize("drift", ["route", "address", "bridge", "candidate"])
def test_rejects_drift(host, drift):
    root, outputs, _, _ = host
    before = vlan.check(CANDIDATE, "before", root)
    transition(root, outputs)
    candidate = CANDIDATE
    if drift == "route":
        outputs["route"][0]["dev"] = "vmbr0"
    elif drift == "address":
        next(row for row in outputs["address"] if row["ifname"] == "nic1")["addr_info"].append({"family": "inet", "local": "192.168.0.190", "prefixlen": 24})
    elif drift == "bridge":
        next(row for row in outputs["link"] if row["ifname"] == "vmbr0")["linkinfo"]["info_data"]["vlan_filtering"] = 0
    else:
        candidate += b"# other writer\n"
    with pytest.raises(vlan.Rejected):
        vlan.check(candidate, "after", root, before)
