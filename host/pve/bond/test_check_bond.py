"""Exercise drift rejection against disposable host files and command responses."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("check_bond", BASE / "check-bond.py")
assert SPEC and SPEC.loader
bond = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bond)
CANDIDATE = (BASE / "interfaces").read_bytes()
BASELINE = CANDIDATE.replace(
    b"auto bond0\niface bond0 inet manual\n\tbond-slaves nic0 nic5\n\tbond-mode active-backup\n\tbond-primary nic0\n\tbond-miimon 100\n\n",
    b"",
).replace(b"bridge-ports bond0", b"bridge-ports nic0")
MAPPING = b"nas-hba\n\tmap node=pve,path=0000:02:00.0\n"


@pytest.fixture
def host(tmp_path, monkeypatch):
    pve = tmp_path / "etc/pve"
    guests = pve / "nodes/pve/qemu-server"
    guests.mkdir(parents=True)
    (guests / "100.conf").write_text("name: fixture-100\n")
    (guests / "200.conf").write_text(f"name: fixture-200\n{bond.VM200_HOSTPCI}\n")
    (pve / "nodes/pve/lxc").mkdir()
    (pve / "qemu-server").symlink_to("nodes/pve/qemu-server")
    (pve / "lxc").symlink_to("nodes/pve/lxc")
    (pve / "mapping").mkdir()
    (pve / "mapping/pci.cfg").write_bytes(MAPPING)
    monkeypatch.setattr(bond, "PCI_MAPPING_SHA256", hashlib.sha256(MAPPING).hexdigest())
    network = tmp_path / "etc/network"
    network.mkdir(parents=True)
    (network / "interfaces").write_bytes(BASELINE)
    (network / "interfaces.d").mkdir()
    net = tmp_path / "sys/class/net/nic5"
    net.mkdir(parents=True)
    device = tmp_path / "sys/devices/0000:48:00.0"
    device.mkdir(parents=True)
    driver = tmp_path / "sys/bus/pci/drivers/mlx4_core"
    driver.mkdir(parents=True)
    (net / "device").symlink_to(device)
    (device / "driver").symlink_to(driver)
    outputs = {
        "dpkg-query": bond.IFUPDOWN_VERSION,
        "link": [
            {
                "ifname": "nic0",
                "mtu": 1500,
                "master": "vmbr0",
                "flags": ["UP", "LOWER_UP"],
            },
            {"ifname": "nic5", "mtu": 1500, "flags": []},
            {"ifname": "vmbr0", "mtu": 1500, "flags": ["UP"]},
        ],
        "address": [
            {
                "ifname": "vmbr0",
                "addr_info": [
                    {"family": "inet", "local": "192.168.0.188", "prefixlen": 24}
                ],
            },
            {"ifname": "nic5", "addr_info": []},
        ],
        "route": [{"dst": "default", "gateway": "192.168.0.1", "dev": "vmbr0"}],
        "ifquery": [
            {
                "name": "lo",
                "addr_method": "loopback",
                "addr_family": "inet",
                "auto": True,
                "config": {},
            },
            copy.deepcopy(bond.BOND),
            copy.deepcopy(bond.BRIDGE),
        ],
    }
    calls = []

    def run(argv, *, input, capture_output, timeout, check):
        calls.append((argv, input))
        if argv[0] in ("dpkg-query", "ifquery"):
            key = argv[0]
        else:
            key = "route" if "route" in argv else argv[2]
        value = outputs[key]
        stdout = value if isinstance(value, str) else json.dumps(value)
        return subprocess.CompletedProcess(argv, 0, stdout.encode(), b"")

    monkeypatch.setattr(bond.subprocess, "run", run)
    return tmp_path, outputs, calls


def test_accepts_fixed_candidate_without_admitting_apply(host):
    root, _, calls = host
    report = bond.check(CANDIDATE, root)
    assert report["host_candidate_check"] == "passed"
    assert report["apply_admitted"] is False
    assert len(report["remaining_gates"]) == 4
    snapshot = report["guest_pci_snapshot"]
    assert snapshot["verified"] is True
    assert snapshot["directory_membership"] == {
        "nodes": ["pve"],
        "qemu-server": ["100.conf", "200.conf"],
        "lxc": [],
    }
    assert snapshot["pci_mapping_sha256"] == hashlib.sha256(MAPPING).hexdigest()
    for vm, digest in snapshot["vm_config_sha256"].items():
        assert (
            digest
            == hashlib.sha256(
                (root / "etc/pve/qemu-server" / vm).read_bytes()
            ).hexdigest()
        )
    assert (root / "etc/network/interfaces").read_bytes() == BASELINE
    assert calls[-1][1] == CANDIDATE
    assert all(argv[0] in ("ip", "ifquery", "dpkg-query") for argv, _ in calls)


@pytest.mark.parametrize("file", ["interfaces.new", "interfaces.d/extra"])
def test_rejects_pending_and_included_files(host, file):
    root, _, calls = host
    (root / "etc/network" / file).write_text("")
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE, root)
    assert calls == []


def test_rejects_dangling_pending_link(host):
    root, _, _ = host
    (root / "etc/network/interfaces.new").symlink_to(root / "missing")
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE, root)


@pytest.mark.parametrize("change", ["candidate", "baseline"])
def test_rejects_configuration_drift_before_commands(host, change):
    root, _, calls = host
    if change == "baseline":
        (root / "etc/network/interfaces").write_bytes(BASELINE + b"\n")
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE + (b"\n" if change == "candidate" else b""), root)
    assert calls == []


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "mtu",
        "primary-master",
        "primary-down",
        "standby-master",
        "standby-up",
        "existing-bond",
        "duplicate-link",
        "address",
        "standby-address",
        "route",
        "parser",
    ],
)
def test_rejects_runtime_drift(host, change):
    root, data, _ = host
    if change == "version":
        data["dpkg-query"] = "different"
    elif change == "mtu":
        data["link"][1]["mtu"] = 9000
    elif change == "primary-master":
        data["link"][0]["master"] = "other"
    elif change == "primary-down":
        data["link"][0]["flags"] = []
    elif change == "standby-master":
        data["link"][1]["master"] = "other"
    elif change == "standby-up":
        data["link"][1]["flags"] = ["UP"]
    elif change == "existing-bond":
        data["link"].append({"ifname": "bond0"})
    elif change == "duplicate-link":
        data["link"].append(data["link"][0])
    elif change == "address":
        data["address"][0]["addr_info"][0]["local"] = "192.168.0.187"
    elif change == "standby-address":
        data["address"][1]["addr_info"] = [{"family": "inet6"}]
    elif change == "route":
        data["route"][0]["gateway"] = "192.168.0.2"
    else:
        data["ifquery"][1]["config"]["bond-mode"] = "802.3ad"
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE, root)


def test_detects_file_changed_during_parser(host, monkeypatch):
    root, _, _ = host
    original = bond.command

    def change(argv, candidate=None):
        value = original(argv, candidate)
        if argv[0] == "ifquery":
            (root / "etc/network/interfaces").write_bytes(BASELINE + b"\n")
        return value

    monkeypatch.setattr(bond, "command", change)
    with pytest.raises(bond.Rejected, match="during check"):
        bond.check(CANDIDATE, root)


@pytest.mark.parametrize("failure", ["exit", "stderr", "timeout"])
def test_command_failures_are_not_accepted(monkeypatch, failure):
    def run(*args, **kwargs):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(args[0], 15)
        return subprocess.CompletedProcess(
            args[0],
            1 if failure == "exit" else 0,
            b"[]",
            b"warning" if failure == "stderr" else b"",
        )

    monkeypatch.setattr(bond.subprocess, "run", run)
    with pytest.raises((bond.Rejected, subprocess.TimeoutExpired)):
        bond.command(["ip", "-j", "link", "show"])


@pytest.mark.parametrize(
    "vm,fields",
    [
        ("100", "hostpci0: 0000:48:00.0"),
        ("200", "hostpci0: 0000:48:00.0,pcie=1"),
        ("200", bond.VM200_HOSTPCI + "\nhostpci1: 0000:48:00.0"),
        ("200", bond.VM200_HOSTPCI + "\n[PENDING]\n" + bond.VM200_HOSTPCI),
        ("200", "[snapshot]\n" + bond.VM200_HOSTPCI),
        ("200", "hostpci0: mapping=unknown,pcie=1,rombar=0,x-vga=0"),
        ("200", bond.VM200_HOSTPCI.replace("rombar=0", "rombar=1")),
        ("200", ""),
    ],
)
def test_rejects_unreviewed_guest_pci_fields(host, vm, fields):
    root, _, calls = host
    (root / f"etc/pve/qemu-server/{vm}.conf").write_text(fields + "\n")
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE, root)
    assert calls == []


@pytest.mark.parametrize("vm", ["100", "200"])
@pytest.mark.parametrize("section", ["", "[PENDING]\n", "[snapshot]\n"])
def test_rejects_custom_qemu_arguments(host, vm, section):
    root, _, calls = host
    with (root / f"etc/pve/qemu-server/{vm}.conf").open("a") as stream:
        stream.write(section + "args: -device vfio-pci,host=0000:48:00.0\n")
    with pytest.raises(bond.Rejected, match="custom QEMU"):
        bond.check(CANDIDATE, root)
    assert calls == []


@pytest.mark.parametrize(
    "change",
    [
        "mapping",
        "vm",
        "node",
        "container",
        "alias",
        "file-link",
        "mapping-link",
        "dir-link",
        "missing",
    ],
)
def test_rejects_guest_snapshot_drift_before_commands(host, change):
    root, _, calls = host
    pve = root / "etc/pve"
    if change == "mapping":
        (pve / "mapping/pci.cfg").write_bytes(MAPPING.replace(b"02:00.0", b"48:00.0"))
    elif change == "vm":
        (pve / "qemu-server/300.conf").write_text("")
    elif change == "node":
        (pve / "nodes/other").mkdir()
    elif change == "container":
        (pve / "lxc/300.conf").write_text("")
    elif change == "alias":
        (pve / "qemu-server").unlink()
        (pve / "qemu-server").symlink_to("nodes/pve/lxc")
    elif change in ("file-link", "mapping-link"):
        target = pve / (
            "qemu-server/100.conf" if change == "file-link" else "mapping/pci.cfg"
        )
        other = root / "private-copy"
        target.rename(other)
        target.symlink_to(other)
    elif change == "dir-link":
        target = pve / "nodes/pve/lxc"
        target.rmdir()
        target.symlink_to(root)
    else:
        (pve / "qemu-server/100.conf").unlink()
    with pytest.raises((bond.Rejected, OSError)):
        bond.check(CANDIDATE, root)
    assert calls == []


@pytest.mark.parametrize(
    "failure", ["file-symlink", "missing-directory", "directory-symlink"]
)
def test_main_fails_closed_without_printing_guest_files(
    host, monkeypatch, capsys, failure
):
    root, _, _ = host
    pve = root / "etc/pve"
    if failure == "file-symlink":
        target = pve / "qemu-server/100.conf"
        private = root / "private"
        target.rename(private)
        target.symlink_to(private)
    else:
        target = pve / "nodes/pve/lxc"
        target.rmdir()
        if failure == "directory-symlink":
            target.symlink_to(root)
    original = bond.check
    monkeypatch.setattr(bond, "check", lambda candidate: original(candidate, root))
    monkeypatch.setattr(
        bond.sys, "argv", ["check-bond.py", "--candidate-hex", CANDIDATE.hex()]
    )
    assert bond.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "bond check failed:" in captured.err
    assert "fixture" not in captured.err


@pytest.mark.parametrize(
    "change",
    [
        "mapping",
        "file",
        "file-replace",
        "mapping-replace",
        "vm",
        "node",
        "container",
        "directory",
    ],
)
@pytest.mark.parametrize("trigger", ["dpkg-query", "ifquery"])
def test_rejects_guest_snapshot_drift_during_commands(
    host, monkeypatch, change, trigger
):
    root, _, _ = host
    original = bond.command

    def mutate(argv, candidate=None):
        value = original(argv, candidate)
        if argv[0] == trigger:
            pve = root / "etc/pve"
            if change == "mapping":
                (pve / "mapping/pci.cfg").write_bytes(MAPPING + b"\n")
            elif change == "file":
                with (pve / "qemu-server/100.conf").open("a") as stream:
                    stream.write("memory: 2048\n")
            elif change in ("file-replace", "mapping-replace"):
                target = pve / (
                    "qemu-server/100.conf"
                    if change == "file-replace"
                    else "mapping/pci.cfg"
                )
                replacement = root / "replacement"
                replacement.write_bytes(target.read_bytes())
                replacement.replace(target)
            elif change == "vm":
                (pve / "qemu-server/300.conf").write_text("")
            elif change == "node":
                (pve / "nodes/other").mkdir()
            elif change == "container":
                (pve / "lxc/300.conf").write_text("")
            else:
                target = pve / "nodes/pve/lxc"
                target.rename(root / "old-lxc")
                target.mkdir()
        return value

    monkeypatch.setattr(bond, "command", mutate)
    with pytest.raises(bond.Rejected):
        bond.check(CANDIDATE, root)
