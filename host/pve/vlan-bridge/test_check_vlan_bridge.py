"""Read-only VLAN bridge checks against disposable files and command evidence."""

import copy
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "check_vlan_bridge", BASE / "check-vlan-bridge.py"
)
assert SPEC and SPEC.loader
vlan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vlan)
CANDIDATE = (BASE / "interfaces").read_bytes()
BASELINE = (BASE.parent / "usb-management/interfaces").read_bytes()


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
                            "info_data": {"vlan_filtering": 0, "vlan_default_pvid": 1},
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
        if argv[0] == "ethtool":
            return "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n"
        if "-6" in argv:
            return "[]"
        if argv[0] == "dpkg-query":
            return outputs["version"]
        if argv[0] == "ifquery":
            return json.dumps(
                outputs["parser"] or vlan.parsed_expected(candidate == CANDIDATE)
            )
        key = next(key for key in ("link", "address", "route") if key in argv)
        return json.dumps(outputs[key])

    monkeypatch.setattr(vlan, "command", command)
    return tmp_path, outputs, snapshot, calls


def after(root, data):
    (root / "etc/network/interfaces").write_bytes(CANDIDATE)
    data["link"][3]["linkinfo"]["info_data"]["vlan_filtering"] = 1


def test_before_and_after_receipts_and_only_read_commands(host):
    root, data, _, calls = host
    receipt = vlan.check(CANDIDATE, "before", root)
    assert receipt["installed_sha256"] == vlan.BASELINE_SHA256
    assert receipt["kernel"]["vlan_filtering"] == 0
    after(root, data)
    report = vlan.check(CANDIDATE, "after", root, receipt)
    assert report["guest_snapshot"] == receipt["guest_snapshot"]
    assert report["kernel"]["vlan_filtering"] == 1
    assert report["apply_admitted"] is False
    assert (root / "etc/network/interfaces").read_bytes() == CANDIDATE
    assert all(
        argv[0] in ("dpkg-query", "ifquery", "ip", "ethtool") for argv, _ in calls
    )
    assert [content for argv, content in calls if argv[0] == "ifquery"] == [
        BASELINE,
        CANDIDATE,
    ] * 2


@pytest.mark.parametrize(
    "drift", ["candidate", "installed", "pending", "dangling-pending", "include"]
)
def test_rejects_config_drift_before_commands(host, drift):
    root, _, _, calls = host
    candidate = CANDIDATE
    if drift == "candidate":
        candidate += b"\n"
    elif drift == "installed":
        (root / "etc/network/interfaces").write_bytes(BASELINE + b"\n")
    elif drift == "dangling-pending":
        (root / "etc/network/interfaces.new").symlink_to(root / "missing")
    else:
        (
            root
            / "etc/network"
            / ("interfaces.new" if drift == "pending" else "interfaces.d/extra")
        ).write_text("")
    with pytest.raises(vlan.Rejected):
        vlan.check(candidate, "before", root)
    assert not calls


@pytest.mark.parametrize(
    "drift",
    [
        "version",
        "parser",
        "mtu",
        "master",
        "carrier",
        "address",
        "missing-address",
        "route",
        "filtering",
        "pvid",
        "bond-mode",
        "member-down",
        "missing-vlan-evidence",
    ],
)
def test_rejects_runtime_and_missing_evidence(host, drift):
    root, data, _, _ = host
    if drift == "version":
        data["version"] = "other"
    elif drift == "parser":
        data["parser"] = vlan.parsed_expected(False)
        data["parser"][1] = copy.deepcopy(data["parser"][1])
        data["parser"][1]["config"]["bond-mode"] = "802.3ad"
    elif drift in ("mtu", "master", "carrier"):
        data["link"][0][
            {"mtu": "mtu", "master": "master", "carrier": "flags"}[drift]
        ] = {"mtu": 9000, "master": "vmbr0", "carrier": ["UP"]}[drift]
    elif drift == "address":
        data["address"][4]["addr_info"][0]["local"] = "192.168.0.189"
    elif drift == "missing-address":
        data["address"].pop(0)
    elif drift == "route":
        data["route"] = []
    elif drift in ("filtering", "pvid", "missing-vlan-evidence"):
        info = data["link"][3]["linkinfo"]["info_data"]
        if drift == "missing-vlan-evidence":
            del info["vlan_filtering"]
        else:
            info["vlan_default_pvid" if drift == "pvid" else "vlan_filtering"] = 2
    else:
        path = root / "proc/net/bonding/bond0"
        path.write_text(
            path.read_text().replace("active-backup", "802.3ad")
            if drift == "bond-mode"
            else path.read_text().replace("MII Status: up", "MII Status: down")
        )
    with pytest.raises((vlan.Rejected, OSError, KeyError)):
        vlan.check(CANDIDATE, "before", root)


@pytest.mark.parametrize(
    "drift", ["missing", "phase", "candidate", "baseline", "version", "guest", "parsed"]
)
def test_after_requires_bound_before_receipt(host, drift):
    root, data, snapshot, _ = host
    receipt = vlan.check(CANDIDATE, "before", root)
    after(root, data)
    if drift == "missing":
        receipt = None
    elif drift == "guest":
        snapshot["vm_config_sha256"]["100.conf"] = "c" * 64
    else:
        key = {
            "phase": "phase",
            "candidate": "candidate_sha256",
            "baseline": "baseline_sha256",
            "version": "ifupdown2_version",
            "parsed": "parsed_configuration_verified",
        }[drift]
        receipt[key] = "tampered"
    with pytest.raises(vlan.Rejected):
        vlan.check(CANDIDATE, "after", root, receipt)


@pytest.mark.parametrize(
    "field",
    [
        "kernel",
        "bond_mode",
        "primary",
        "active_slave",
        "miimon_ms",
        "members_up",
        "mtu",
        "management_ipv4",
        "gateway",
        "vlan_filtering",
        "default_pvid",
        "management_interface",
        "usb_mac",
        "usb_bus",
        "usb_ipv6_disabled",
    ],
)
@pytest.mark.parametrize("change", ["missing", "contradictory"])
def test_after_rejects_incomplete_or_contradictory_before_kernel(host, field, change):
    root, data, _, _ = host
    receipt = vlan.check(CANDIDATE, "before", root)
    after(root, data)
    target = receipt if field == "kernel" else receipt["kernel"]
    if change == "missing":
        del target[field]
    else:
        target[field] = "contradictory"
    with pytest.raises(vlan.Rejected, match="kernel evidence"):
        vlan.check(CANDIDATE, "after", root, receipt)


@pytest.mark.parametrize("drift", ["active", "filtering", "route"])
def test_rejects_runtime_drift_between_readings(host, monkeypatch, drift):
    root, data, _, _ = host
    original = vlan.runtime
    readings = []

    def runtime(root, phase):
        result = original(root, phase)
        readings.append(result)
        if len(readings) == 1:
            if drift == "active":
                path = root / "proc/net/bonding/bond0"
                path.write_text(
                    path.read_text().replace(
                        "Currently Active Slave: nic0", "Currently Active Slave: nic5"
                    )
                )
            elif drift == "filtering":
                data["link"][3]["linkinfo"]["info_data"]["vlan_filtering"] = 1
            else:
                data["route"][0]["gateway"] = "192.168.0.2"
        return result

    monkeypatch.setattr(vlan, "runtime", runtime)
    with pytest.raises(vlan.Rejected):
        vlan.check(CANDIDATE, "before", root)


def test_receipt_hashes_use_captured_guest_snapshot(host, monkeypatch):
    root, _, snapshot, _ = host
    changed = copy.deepcopy(snapshot)
    changed["vm_config_sha256"]["100.conf"] = "c" * 64
    readings = iter([copy.deepcopy(snapshot), changed, copy.deepcopy(snapshot)])
    monkeypatch.setattr(vlan.bond, "guest_snapshot", lambda root: next(readings))
    with pytest.raises(vlan.Rejected, match="guest snapshot changed"):
        vlan.check(CANDIDATE, "before", root)


@pytest.mark.parametrize(
    "drift", ["installed", "guest", "identity", "pending", "include"]
)
def test_detects_drift_during_commands(host, monkeypatch, drift):
    root, _, snapshot, _ = host
    original = vlan.command

    def command(argv, candidate=None):
        output = original(argv, candidate)
        if argv[0] == "ifquery":
            if drift == "installed":
                (root / "etc/network/interfaces").write_bytes(BASELINE + b"\n")
            elif drift == "guest":
                snapshot["vm_config_sha256"]["100.conf"] = "c" * 64
            elif drift == "identity":
                snapshot["file_identities"]["100.conf"] = [1, 3]
            else:
                (
                    root
                    / "etc/network"
                    / ("interfaces.new" if drift == "pending" else "interfaces.d/extra")
                ).write_text("")
        return output

    monkeypatch.setattr(vlan, "command", command)
    with pytest.raises(vlan.Rejected):
        vlan.check(CANDIDATE, "before", root)


def test_main_missing_evidence_fails_without_private_output(host, monkeypatch, capsys):
    root, data, _, _ = host
    original = vlan.check
    monkeypatch.setattr(
        vlan,
        "check",
        lambda candidate, phase, before_receipt: original(
            candidate, phase, root, before_receipt
        ),
    )
    monkeypatch.setattr(vlan.sys, "argv", ["check-vlan-bridge.py", "--phase", "before"])
    del data["link"][3]["linkinfo"]["info_data"]["vlan_default_pvid"]
    assert vlan.main() == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "incomplete evidence" in captured.err


def test_command_failure_is_closed(host, monkeypatch):
    root, _, _, _ = host

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("ip", 15)

    monkeypatch.setattr(vlan, "command", fail)
    with pytest.raises(subprocess.TimeoutExpired):
        vlan.check(CANDIDATE, "before", root)


@pytest.mark.parametrize(
    "drift",
    [
        "usb-mac",
        "usb-master",
        "usb-ipv6",
        "usb-driver",
        "usb-product",
        "usb-bus",
        "unknown-ipv4",
        "unknown-member",
        "bridge-address",
        "ipv6-default",
        "usb-path",
    ],
)
def test_rejects_usb_and_unknown_runtime_drift(host, monkeypatch, drift):
    root, data, _, _ = host
    if drift == "usb-mac":
        data["link"][4]["address"] = "00:00:00:00:00:00"
    elif drift == "usb-master":
        data["link"][4]["master"] = "vmbr0"
    elif drift == "usb-ipv6":
        (root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("0")
    elif drift == "usb-driver":
        (root / "sys/devices/usb1/1-1/1-1.4/1-1.4:1.0/driver").unlink()
    elif drift == "usb-product":
        (root / "sys/devices/usb1/1-1/1-1.4/idProduct").write_text("8152")
    elif drift == "usb-path":
        (root / "sys/class/net/nic1/device").unlink()
        (root / "sys/class/net/nic1/device").symlink_to(root / "unknown")
    elif drift in ("usb-bus", "ipv6-default"):
        original = vlan.command

        def command(argv, candidate=None):
            if drift == "usb-bus" and argv[0] == "ethtool":
                return "driver: r8152\nbus-info: unknown\n"
            if drift == "ipv6-default" and "-6" in argv:
                return '[{"dst": "default", "dev": "nic1"}]'
            return original(argv, candidate)

        monkeypatch.setattr(vlan, "command", command)
    elif drift == "bridge-address":
        data["address"][3]["addr_info"] = [
            {"family": "inet", "local": "192.168.0.188", "prefixlen": 24}
        ]
    else:
        data["link"].append(
            {
                "ifname": "extra",
                "master": "bond0" if drift == "unknown-member" else None,
            }
        )
        data["address"].append(
            {
                "ifname": "extra",
                "addr_info": []
                if drift == "unknown-member"
                else [{"family": "inet", "local": "192.168.0.188", "prefixlen": 24}],
            }
        )
    with pytest.raises(vlan.Rejected):
        vlan.check(CANDIDATE, "before", root)


def test_after_rejects_guest_identity_drift(host):
    root, data, snapshot, _ = host
    receipt = vlan.check(CANDIDATE, "before", root)
    after(root, data)
    snapshot["file_identities"]["100.conf"] = [1, 3]
    with pytest.raises(vlan.Rejected, match="cross-phase guest drift"):
        vlan.check(CANDIDATE, "after", root, receipt)


def test_manual_bridge_preserves_link_local_ipv6(host):
    root, data, _, _ = host
    data["address"][3]["addr_info"] = [
        {"family": "inet6", "local": "fe80::1", "prefixlen": 64}
    ]
    receipt = vlan.check(CANDIDATE, "before", root)
    after(root, data)
    assert (
        vlan.check(CANDIDATE, "after", root, receipt)["vlan_bridge_check"] == "passed"
    )


def test_after_rejects_changed_usb_device_path(host):
    root, data, _, _ = host
    receipt = vlan.check(CANDIDATE, "before", root)
    receipt["kernel"]["usb_device_path"] += "/different"
    after(root, data)
    with pytest.raises(vlan.Rejected, match="USB device path changed"):
        vlan.check(CANDIDATE, "after", root, receipt)


def test_candidate_adds_only_three_vlan_lines():
    vlan_lines = (
        b"\tbridge-vlan-aware yes\n\tbridge-pvid 1\n\tbridge-vids 1 10 20 30 40 50\n"
    )
    assert CANDIDATE.count(vlan_lines) == 1
    assert CANDIDATE.replace(vlan_lines, b"", 1) == BASELINE
    assert BASELINE == (BASE / "interfaces.baseline").read_bytes()


@pytest.mark.parametrize(
    "name", ["tap999i0", "fwpr999p0", "taprogue", "tap100i1", "fwpr100p0", "nic7"]
)
@pytest.mark.parametrize("phase", ["before", "after"])
def test_rejects_unconfigured_guest_and_prefix_ports(host, name, phase):
    root, data, _, _ = host
    receipt = vlan.check(CANDIDATE, "before", root)
    if phase == "after":
        after(root, data)
    data["link"].append({"ifname": name, "master": "vmbr0"})
    data["address"].append({"ifname": name, "addr_info": []})
    with pytest.raises(vlan.Rejected, match="unexpected interface membership"):
        vlan.check(CANDIDATE, phase, root, receipt if phase == "after" else None)


@pytest.mark.parametrize(
    "drift",
    [
        "firewall",
        "bridge",
        "mac",
        "extra-net",
        "missing-port",
        "master",
        "lookalike-unmastered",
    ],
)
def test_rejects_changed_guest_topology(host, drift):
    root, data, _, _ = host
    path = root / "etc/pve/nodes/pve/qemu-server/100.conf"
    if drift in ("firewall", "bridge", "mac"):
        old, new = {
            "firewall": ("firewall=0", "firewall=1"),
            "bridge": ("bridge=vmbr0", "bridge=vmbr1"),
            "mac": ("BC:24:11:F0:D6:4D", "BC:24:11:00:00:00"),
        }[drift]
        path.write_text(path.read_text().replace(old, new))
    elif drift == "extra-net":
        path.write_text(
            path.read_text()
            + "net1: virtio=BC:24:11:00:00:00,bridge=vmbr0,firewall=0\n"
        )
    elif drift == "missing-port":
        data["link"].pop()
        data["address"].pop()
    elif drift == "master":
        data["link"][-1]["master"] = "fwbr200i0"
    else:
        data["link"].append({"ifname": "taprogue"})
        data["address"].append({"ifname": "taprogue", "addr_info": []})
    with pytest.raises(vlan.Rejected):
        vlan.check(CANDIDATE, "before", root)
