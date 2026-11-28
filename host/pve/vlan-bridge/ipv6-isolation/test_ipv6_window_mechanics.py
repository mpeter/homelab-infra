"""Maintenance mechanics against disposable files and fake host commands only."""

import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("ipv6_window", BASE / "ipv6-window.py")
assert SPEC and SPEC.loader
window = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(window)
REAL_WORKER_CONTEXT = window.worker_context
REAL_CHECKER = window.checker
BASELINE = (BASE / "interfaces.baseline").read_bytes()
CANDIDATE = (BASE / "interfaces").read_bytes()


@pytest.fixture
def host(tmp_path, monkeypatch):
    root = tmp_path / "root"
    network = root / "etc/network"
    network.mkdir(parents=True)
    source = network / "interfaces"
    source.write_bytes(BASELINE)
    source.chmod(0o640)
    (network / "interfaces.d").mkdir()
    boot = root / "proc/sys/kernel/random/boot_id"
    boot.parent.mkdir(parents=True)
    boot.write_text("fixture-boot\n")
    stage = root / "var/lib/r720-pve-ipv6-isolation"
    stage.parent.mkdir(parents=True)
    ipv6 = root / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6"
    ipv6.parent.mkdir(parents=True)
    ipv6.write_text("0")
    directory = tmp_path / "reviewed"
    directory.mkdir()
    for name in window.FILES:
        (directory / name).write_bytes(
            (BASE / name if name != "check-bond.py" else BASE / name).read_bytes()
        )
    monkeypatch.setattr(window, "ROOT", root)
    monkeypatch.setattr(window, "STAGE", stage)
    monkeypatch.setattr(window, "__file__", str(directory / "ipv6-window.py"))
    monkeypatch.setattr(window.os, "geteuid", lambda: 0)
    monkeypatch.setattr(window.socket, "gethostname", lambda: "pve")
    monkeypatch.setattr(window, "worker_context", lambda operation: None)
    # Fake root ownership while preserving real timestamps and file identities.
    real_regular = window.regular

    class RootInfo:
        st_uid = 0

        def __init__(self, info):
            self.info = info

        def __getattr__(self, name):
            return getattr(self.info, name)

    def regular(path):
        data, info = real_regular(path)
        return data, RootInfo(info)

    original_lstat = Path.lstat
    monkeypatch.setattr(Path, "lstat", lambda path: RootInfo(original_lstat(path)))
    monkeypatch.setattr(window.os, "fchown", lambda fd, uid, gid: None)
    monkeypatch.setattr(window, "regular", regular)
    snapshots = {"vm": "unchanged", "file_identities": {"100.conf": [1, 2]}}
    runtime = {"filtering": 1, "pvid": 1, "ipv6_disabled": False}
    checks = []

    def check(candidate, phase, root, before_receipt=None):
        checks.append(phase)
        window.require(candidate == CANDIDATE, "candidate drift")
        window.require(
            (root / "etc/network/interfaces").read_bytes()
            == (BASELINE if phase == "before" else CANDIDATE),
            "installed drift",
        )
        window.require(
            not list((root / "etc/network/interfaces.d").iterdir()), "includes"
        )
        window.require(not (root / "etc/network/interfaces.new").exists(), "pending")
        window.require(
            runtime["filtering"] == 1 and runtime["pvid"] == 1,
            "bridge VLAN filtering/PVID drift",
        )
        window.require(
            runtime["ipv6_disabled"] is (phase == "after"),
            "bridge IPv6 policy drift",
        )
        if phase == "after":
            window.require(
                before_receipt == {"phase": "before"}, "before receipt drift"
            )
        return {"phase": phase}

    fake_check = SimpleNamespace(
        BASELINE_SHA256=hashlib.sha256(BASELINE).hexdigest(),
        CANDIDATE_SHA256=hashlib.sha256(CANDIDATE).hexdigest(),
        check=check,
        bond=SimpleNamespace(
            guest_snapshot=lambda root: json.loads(json.dumps(snapshots))
        ),
    )
    monkeypatch.setattr(window, "checker", lambda directory, expected=None: fake_check)
    monkeypatch.setattr(window, "trusted_sources", lambda directory: None)
    calls = []

    timer_deadline = int((window.time.monotonic() + 300) * 1e6)

    def run(argv, timeout=15):
        nonlocal timer_deadline
        calls.append(argv)
        if argv[0] == "busctl":
            assert argv == [
                "busctl",
                "get-property",
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1/unit/r720_2dpve_2dipv6_2disolation_2drollback_2etimer",
                "org.freedesktop.systemd1.Timer",
                "NextElapseUSecMonotonic",
            ]
            return f"t {timer_deadline}\n"
        if argv[:2] == ["systemctl", "show"]:
            if "--value" in argv:
                return "inactive\n"
            if argv[2].endswith(".service"):
                assert argv[2] == "r720-pve-ipv6-isolation-rollback.service"
                return (
                    "LoadState=loaded\nType=oneshot\nUser=root\n"
                    "TimeoutStartUSec=5min 30s\nTimeoutStopUSec=5s\nKillMode=control-group\n"
                    "ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I "
                    + str(stage)
                    + "/ipv6-window.py _rollback ; }\n"
                )
            assert argv[2] == "r720-pve-ipv6-isolation-rollback.timer"
            return (
                "LoadState=loaded\nActiveState=active\nSubState=waiting\n"
                "Unit=r720-pve-ipv6-isolation-rollback.service\nTimersMonotonic={ OnActiveUSec=5min ; }\n"
                f"NextElapseUSecMonotonic={timer_deadline}\n"
            )
        if argv[0] == "systemd-run" and "--on-active=300s" in argv:
            timer_deadline = int((window.time.monotonic() + 300) * 1e6)
        return ""

    monkeypatch.setattr(window, "run", run)

    def reload_interfaces():
        runtime["ipv6_disabled"] = source.read_bytes() == CANDIDATE
        calls.append(["ifreload"])

    monkeypatch.setattr(window, "reload_interfaces", reload_interfaces)
    return SimpleNamespace(
        root=root,
        source=source,
        stage=stage,
        directory=directory,
        snapshots=snapshots,
        calls=calls,
        checks=checks,
        runtime=runtime,
    )


def staged(host):
    window.stage(host.directory)
    return window.load()


def armed(host):
    receipt = staged(host)
    window.operate("_rehearsal", receipt)
    window.arm(receipt)
    return receipt


def test_stages_exact_sources_and_original_metadata(host):
    receipt = staged(host)
    assert receipt["metadata"]["mode"] == 0o640
    assert receipt["sha256"]["interfaces"] == hashlib.sha256(CANDIDATE).hexdigest()
    assert stat.S_IMODE(host.stage.stat().st_mode) == 0o700
    assert all(
        stat.S_IMODE((host.stage / name).stat().st_mode) == 0o600
        for name in window.FILES
    )
    assert host.source.read_bytes() == BASELINE
    assert host.calls == []


@pytest.mark.parametrize(
    "drift", ["baseline", "pending", "include", "source-link", "include-link"]
)
def test_stage_refuses_drift_before_creating_private_stage(host, drift):
    if drift == "baseline":
        host.source.write_bytes(BASELINE + b"\n")
    elif drift == "pending":
        (host.source.parent / "interfaces.new").write_text("")
    elif drift == "include":
        (host.source.parent / "interfaces.d/extra").write_text("")
    elif drift == "include-link":
        path = host.source.parent / "interfaces.d"
        path.rmdir()
        path.symlink_to(host.directory)
    else:
        host.source.unlink()
        host.source.symlink_to(host.directory / "interfaces.baseline")
    with pytest.raises((window.Rejected, OSError)):
        window.stage(host.directory)
    assert not host.stage.exists()
    assert host.calls == []


def test_rehearsal_timer_and_worker_never_reload_or_replace(host):
    receipt = staged(host)
    before = host.source.stat()
    window.operate("rehearse", receipt)
    assert len(host.calls) == 1
    assert "--on-active=5s" in host.calls[0]
    assert host.calls[0][-1] == "_rehearsal"
    window.operate("_rehearsal", receipt)
    after = host.source.stat()
    assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)
    assert host.source.read_bytes() == BASELINE
    assert receipt["phase"] == "rehearsed"
    assert ["ifreload"] not in host.calls


def test_arm_requires_actual_rehearsal_and_uses_five_minutes(host):
    receipt = staged(host)
    with pytest.raises(window.Rejected, match="rehearsal"):
        window.arm(receipt)
    window.operate("_rehearsal", receipt)
    window.arm(receipt)
    timer = next(call for call in host.calls if call[0] == "systemd-run")
    assert "--on-active=300s" in timer
    assert timer[-1] == "_rollback"
    assert receipt["deadline"] > window.time.monotonic() + 295


@pytest.mark.parametrize("failure", ["absent", "elapsed", "service-failure"])
def test_arm_failure_is_recorded_and_apply_refused(host, monkeypatch, failure):
    receipt = staged(host)
    window.operate("_rehearsal", receipt)
    original = window.run

    def fail(argv, timeout=15):
        if failure == "service-failure" and argv[0] == "systemd-run":
            raise window.Rejected("timer failed")
        if failure == "elapsed" and argv[0] == "busctl":
            return "t 1\n"
        if argv[:2] == ["systemctl", "show"]:
            return (
                "ActiveState=inactive\nSubState=dead\n"
                if failure == "absent"
                else "ActiveState=active\nSubState=waiting\nNextElapseUSecMonotonic=1\n"
            )
        return original(argv, timeout)

    monkeypatch.setattr(window, "run", fail)
    with pytest.raises(window.Rejected):
        window.arm(receipt)
    assert (
        json.loads((host.stage / "receipt.json").read_text())["phase"] == "arm-failed"
    )
    with pytest.raises(window.Rejected):
        window.operate("apply", receipt)
    assert host.source.read_bytes() == BASELINE


@pytest.mark.parametrize(
    "failure", ["not-armed", "absent", "past", "source", "guest", "include", "pending"]
)
def test_apply_rejects_without_writes_or_reload(host, monkeypatch, failure):
    receipt = armed(host)
    if failure == "not-armed":
        receipt["phase"] = "staged"
    elif failure == "absent":
        monkeypatch.setattr(
            window,
            "run",
            lambda argv: (
                "t 1\n"
                if argv[0] == "busctl"
                else "ActiveState=inactive\nSubState=dead\n"
            ),
        )
    elif failure == "past":
        receipt["deadline"] = 1
    elif failure == "source":
        (host.stage / "check-bond.py").unlink()
        with pytest.raises(OSError):
            window.load()
        return
    elif failure == "guest":
        host.snapshots["vm"] = "new"
    elif failure == "include":
        (host.source.parent / "interfaces.d/extra").write_text("")
    else:
        (host.source.parent / "interfaces.new").write_text("")
    with pytest.raises(window.Rejected):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_apply_detaches_and_worker_preserves_metadata(host, monkeypatch):
    receipt = armed(host)
    window.operate("apply", receipt)
    assert host.calls[-1][-1] == "_apply"
    assert "--no-block" in host.calls[-1]
    assert "--property=RuntimeMaxSec=180s" in host.calls[-1]
    before = host.source.stat()
    monkeypatch.setattr(window, "verify_host", lambda receipt: None)
    window.apply_worker(receipt)
    after = host.source.stat()
    assert host.source.read_bytes() == CANDIDATE
    assert stat.S_IMODE(after.st_mode) == 0o640
    assert before.st_mtime_ns == after.st_mtime_ns
    assert before.st_uid == after.st_uid and before.st_gid == after.st_gid
    assert receipt["phase"] == "applied"
    assert ["ifreload"] in host.calls


def test_failed_reload_marks_uncertainty_then_exact_candidate_rolls_back(
    host, monkeypatch
):
    receipt = armed(host)

    def fail():
        raise window.Rejected("uncertain reload")

    monkeypatch.setattr(window, "reload_interfaces", fail)
    with pytest.raises(window.Rejected):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == CANDIDATE
    assert receipt["phase"] == "uncertain"
    monkeypatch.setattr(
        window, "reload_interfaces", lambda: host.calls.append(["ifreload"])
    )
    window.rollback(receipt)
    assert host.source.read_bytes() == BASELINE
    assert receipt["phase"] == "rolled-back"


@pytest.mark.parametrize(
    "state", ["unknown", "baseline-uncertain", "baseline-rollback-uncertain"]
)
def test_rollback_never_overwrites_unknown_or_retries_uncertain_baseline(host, state):
    receipt = armed(host)
    if state == "unknown":
        host.source.write_text("operator change\n")
    else:
        receipt["phase"] = (
            "uncertain" if state == "baseline-uncertain" else "rollback-uncertain"
        )
    before = host.source.read_bytes()
    with pytest.raises(window.Rejected):
        window.rollback(receipt)
    assert host.source.read_bytes() == before
    assert ["ifreload"] not in host.calls


def test_rollback_failure_keeps_uncertain_status_and_refuses_retry(host, monkeypatch):
    receipt = armed(host)
    host.source.write_bytes(CANDIDATE)

    def fail():
        raise window.Rejected("reload failed")

    monkeypatch.setattr(window, "reload_interfaces", fail)
    with pytest.raises(window.Rejected):
        window.rollback(receipt)
    assert receipt["phase"] == "rollback-uncertain"
    assert host.source.read_bytes() == BASELINE
    with pytest.raises(window.Rejected, match="reconciliation"):
        window.rollback(receipt)


def test_atomic_replacement_rechecks_drift_after_temp_fsync(host, monkeypatch):
    receipt = armed(host)
    original = window.guards
    count = 0

    def drift(receipt):
        nonlocal count
        count += 1
        if count == 2:
            host.source.write_text("operator change\n")
        return original(receipt)

    monkeypatch.setattr(window, "guards", drift)
    with pytest.raises(window.Rejected):
        window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    assert host.source.read_bytes() == b"operator change\n"
    assert not list(host.source.parent.glob(".vlan-bridge-*"))


def test_disarm_requires_fresh_host_check_and_live_timer(host, monkeypatch):
    receipt = armed(host)
    receipt["phase"] = "applied"
    calls = []
    monkeypatch.setattr(window, "verify_host", lambda receipt: calls.append("verified"))
    window.operate("disarm", receipt)
    assert calls == ["verified"]
    assert receipt["phase"] == "disarmed"
    assert ["systemctl", "stop", window.TIMER + ".timer"] in host.calls


def test_disarm_readback_failure_keeps_timer_armed(host, monkeypatch):
    receipt = armed(host)
    receipt["phase"] = "applied"

    def fail(receipt):
        raise window.Rejected("bond down")

    monkeypatch.setattr(window, "verify_host", fail)
    with pytest.raises(window.Rejected):
        window.operate("disarm", receipt)
    assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls


def test_ifreload_timeout_kills_process_group_and_is_not_success(monkeypatch):
    killed = []

    class Process:
        pid = 456
        returncode = -9

        def communicate(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired("ifreload", timeout)
            return b"", b""

    monkeypatch.setattr(window.subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(window.os, "killpg", lambda pid, sig: killed.append(pid))
    with pytest.raises(window.Rejected, match="uncertain"):
        window.reload_interfaces()
    assert killed == [456]


@pytest.mark.parametrize("drift", [None, "ipv6", "pvid", "receipt", "guest-identity"])
def test_postread_delegates_after_check_and_preserves_timer(host, drift):
    receipt = armed(host)
    host.source.write_bytes(CANDIDATE)
    host.runtime["ipv6_disabled"] = True
    if drift == "ipv6":
        host.runtime["ipv6_disabled"] = False
    elif drift == "pvid":
        host.runtime["pvid"] = 2
    elif drift == "receipt":
        receipt["before_check"] = {"phase": "after"}
    elif drift == "guest-identity":
        host.snapshots["file_identities"]["100.conf"] = [1, 3]
    receipt["phase"] = "applied"
    if drift:
        with pytest.raises(window.Rejected):
            window.operate("disarm", receipt)
        assert receipt["phase"] == "applied"
        assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls
    else:
        window.operate("verify", receipt)
        assert receipt["after_check"] == {"phase": "after"}
        assert receipt["phase"] == "verified"


def test_same_bytes_from_another_writer_are_not_own_interfaces(host):
    receipt = armed(host)
    replacement = host.source.parent / "other-writer"
    replacement.write_bytes(BASELINE)
    replacement.chmod(0o640)
    replacement.replace(host.source)
    with pytest.raises(window.Rejected, match="another writer"):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


@pytest.mark.parametrize(
    "drift", ["deadline", "unit", "schedule", "exec", "user", "timeout"]
)
def test_timer_and_linked_service_drift_blocks_apply(host, monkeypatch, drift):
    receipt = armed(host)
    original = window.run

    def tampered(argv, timeout=15):
        output = original(argv, timeout)
        if argv[0] == "busctl" and drift == "deadline":
            return f"t {receipt['timer_deadline_us'] + 60_000_000}\n"
        substitutions = {
            "unit": (
                "Unit=r720-pve-ipv6-isolation-rollback.service",
                "Unit=unrelated.service",
            ),
            "schedule": ("OnActiveUSec=5min ", "OnActiveUSec=1h "),
            "exec": ("ipv6-window.py _rollback", "ipv6-window.py status"),
            "user": ("User=root", "User=nobody"),
            "timeout": ("TimeoutStartUSec=5min 30s", "TimeoutStartUSec=infinity"),
        }
        if drift in substitutions:
            before, after = substitutions[drift]
            return output.replace(before, after)
        return output

    monkeypatch.setattr(window, "run", tampered)
    with pytest.raises(window.Rejected):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_untrusted_source_rejected_before_checker_execution(host, monkeypatch):
    invoked = []

    def reject(directory):
        raise window.Rejected("source ownership unsafe")

    monkeypatch.setattr(window, "trusted_sources", reject)
    monkeypatch.setattr(window, "checker", lambda *args: invoked.append("executed"))
    with pytest.raises(window.Rejected):
        window.stage(host.directory)
    assert invoked == []
    assert not host.stage.exists()


def test_internal_rehearsal_cannot_be_invoked_from_operator_shell(host, monkeypatch):
    receipt = staged(host)
    cgroup = host.root / "proc/self/cgroup"
    cgroup.parent.mkdir(parents=True)
    cgroup.write_text("0::/user.slice/operator.scope\n")
    monkeypatch.setattr(window, "worker_context", REAL_WORKER_CONTEXT)
    with pytest.raises(window.Rejected, match="fixed systemd service"):
        window.operate("_rehearsal", receipt)
    assert receipt["phase"] == "staged"
    cgroup.write_text("0::/system.slice/r720-pve-ipv6-isolation-rehearsal.service\n")
    window.operate("_rehearsal", receipt)
    assert receipt["phase"] == "rehearsed"


@pytest.mark.parametrize("name", ["check-bond.py", "check-ipv6-window.py"])
def test_checker_hash_drift_blocks_verified_byte_execution(host, monkeypatch, name):
    staged(host)
    monkeypatch.setattr(window, "checker", REAL_CHECKER)
    (host.stage / name).write_bytes(b"raise RuntimeError('must not execute')\n")
    with pytest.raises(window.Rejected, match="checker hash drift"):
        window.checker(host.stage)


def test_flat_loader_executes_verified_dependency_and_restores_cache(host, monkeypatch):
    import sys

    staged(host)
    stale = SimpleNamespace(BASELINE_SHA256="stale", guest_snapshot=None)
    monkeypatch.setitem(sys.modules, "vlan_bond_check", stale)
    monkeypatch.setattr(window, "checker", REAL_CHECKER)
    module = window.checker(host.stage)
    assert module.bond is not stale
    assert module.bond.__file__ == str(host.stage / "check-bond.py")
    assert module.__file__ == str(host.stage / "check-ipv6-window.py")
    assert module.bond.IFUPDOWN_VERSION == "3.3.0-1+pmx12"
    assert sys.modules["vlan_bond_check"] is stale
    assert module.BASELINE_SHA256 == hashlib.sha256(BASELINE).hexdigest()
    assert module.CANDIDATE_SHA256 == hashlib.sha256(CANDIDATE).hexdigest()


def test_loader_expected_bytes_bind_both_checkers(host, monkeypatch):
    expected = {
        name: (host.directory / name).read_bytes()
        for name in ("check-bond.py", "check-ipv6-window.py")
    }
    monkeypatch.setattr(window, "checker", REAL_CHECKER)
    (host.directory / "check-bond.py").write_bytes(
        b"raise RuntimeError('never execute')\n"
    )
    with pytest.raises(window.Rejected, match="checker source changed"):
        window.checker(host.directory, expected)


@pytest.mark.parametrize(
    "drift", ["old-receipt", "script", "bond-checker", "vlan-checker", "baseline"]
)
def test_load_rejects_old_bond_receipt_and_staged_hash_drift(host, drift):
    receipt = staged(host)
    if drift == "old-receipt":
        receipt["sha256"]["bond-window.py"] = receipt["sha256"].pop("ipv6-window.py")
        receipt["sha256"].pop("check-ipv6-window.py")
        window.save(receipt)
    else:
        name = {
            "script": "ipv6-window.py",
            "bond-checker": "check-bond.py",
            "vlan-checker": "check-ipv6-window.py",
            "baseline": "interfaces.baseline",
        }[drift]
        (host.stage / name).write_bytes((host.stage / name).read_bytes() + b"\n")
    with pytest.raises((window.Rejected, KeyError)):
        window.load()


@pytest.mark.parametrize("drift", ["old-service", "old-script"])
def test_old_bond_timer_bindings_never_admit_apply(host, monkeypatch, drift):
    receipt = armed(host)
    original = window.run

    def run(argv, timeout=15):
        output = original(argv, timeout)
        if drift == "old-service":
            return output.replace(
                "Unit=r720-pve-ipv6-isolation-rollback.service",
                "Unit=r720-bond-rollback.service",
            )
        return output.replace("/ipv6-window.py _rollback", "/bond-window.py _rollback")

    monkeypatch.setattr(window, "run", run)
    with pytest.raises(window.Rejected):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_rollback_refuses_baseline_with_ipv6_still_disabled(host):
    receipt = armed(host)
    host.runtime["ipv6_disabled"] = True
    with pytest.raises(window.Rejected, match="IPv6"):
        window.rollback(receipt)
    assert host.source.read_bytes() == BASELINE
    assert receipt["phase"] == "rollback-uncertain"
    with pytest.raises(window.Rejected, match="reconciliation"):
        window.rollback(receipt)


def test_baseline_is_exact_accepted_usb_candidate():
    assert (
        BASELINE
        == (BASE.parent.parent / "usb-management/interfaces.vlan10").read_bytes()
    )
    assert (
        hashlib.sha256(BASELINE).hexdigest()
        == "f2d3a8b2497e57c460251a6c46df9151e2f03a3247a4316109030209e9c6781f"
    )


@pytest.fixture
def real_host(host, monkeypatch):
    """Execute both exact checker sources; fake only disposable host evidence."""
    bonding = host.root / "proc/net/bonding/bond0"
    bonding.parent.mkdir(parents=True)
    bonding.write_text(
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        "Currently Active Slave: nic5\nMII Status: up\nMII Polling Interval (ms): 100\n"
        "Slave Interface: nic0\nMII Status: down\nSlave Interface: nic5\nMII Status: up\n"
    )
    helper_spec = importlib.util.spec_from_file_location(
        "vlan_bridge_test_helpers", BASE.parent / "test_check_vlan_bridge.py"
    )
    assert helper_spec and helper_spec.loader
    helpers = importlib.util.module_from_spec(helper_spec)
    helper_spec.loader.exec_module(helpers)
    guest_config, guest_links, usb_identity = (
        helpers.guest_config,
        helpers.guest_links,
        helpers.usb_identity,
    )

    usb_identity(host.root)
    guest_config(host.root)
    host.snapshots.clear()
    host.snapshots.update(
        directory_membership={"nodes": ["pve"], "qemu-server": ["100.conf"], "lxc": []},
        vm_config_sha256={"100.conf": "a" * 64},
        pci_mapping_sha256="b" * 64,
        file_identities={"100.conf": [1, 2]},
    )

    host.runtime["ipv6_disabled"] = False

    def checker(directory, expected=None):
        module = REAL_CHECKER(directory, expected)
        module.bond.guest_snapshot = lambda root: json.loads(json.dumps(host.snapshots))

        def command(argv, candidate=None):
            if argv[0] == "ethtool":
                return "driver: r8152\nbus-info: usb-0000:00:1a.0-1.4\n"
            installed_candidate = (
                host.root / "etc/network/interfaces"
            ).read_bytes() == CANDIDATE
            if "-6" in argv:
                if "default" in argv:
                    return "[]"
                return json.dumps(
                    []
                    if installed_candidate
                    else [{"dst": "fd69:3d03:d12e:428e::/64", "dev": "vmbr0"}]
                )
            if argv[0] == "dpkg-query":
                return module.bond.IFUPDOWN_VERSION
            if argv[0] == "ifquery":
                phase = "after" if candidate == CANDIDATE else "before"
                return json.dumps(module.parsed_expected(phase))
            if "link" in argv:
                return json.dumps(
                    [
                        {
                            "ifname": name,
                            "mtu": 1500,
                            "flags": (
                                ["UP", "NO-CARRIER"]
                                if name == "nic0"
                                else ["UP", "LOWER_UP"]
                            ),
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
                                        "info_data": {
                                            "vlan_filtering": host.runtime["filtering"],
                                            "vlan_default_pvid": host.runtime["pvid"],
                                        },
                                    }
                                }
                            ),
                        }
                        for name in ("nic0", "nic5", "bond0", "vmbr0", "nic1")
                    ]
                    + guest_links()
                )
            if "address" in argv:
                return json.dumps(
                    [
                        {
                            "ifname": name,
                            "addr_info": [
                                {
                                    "family": "inet",
                                    "local": "10.72.10.10",
                                    "prefixlen": 24,
                                }
                            ]
                            if name == "nic1"
                            else [
                                {
                                    "family": "inet6",
                                    "local": "fd69:3d03:d12e:428e:20a:f7ff:fe14:8c90",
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
                            if name == "vmbr0" and not installed_candidate
                            else [],
                        }
                        for name in ("nic0", "nic5", "bond0", "vmbr0", "nic1")
                    ]
                    + [
                        {"ifname": link["ifname"], "addr_info": []}
                        for link in guest_links()
                    ]
                )
            assert "route" in argv
            return json.dumps(
                [{"dst": "default", "gateway": "10.72.10.1", "dev": "nic1"}]
            )

        module.command = command
        return module

    monkeypatch.setattr(window, "checker", checker)
    return host


def test_real_checkers_capture_before_after_reports_and_full_identity(
    real_host, monkeypatch
):
    host = real_host
    receipt = armed(host)
    assert receipt["before_check"]["kernel"]["vlan_filtering"] == 1
    assert receipt["before_check"]["kernel"]["vmbr0_ipv6_disabled"] is False
    assert receipt["before_check"]["kernel"]["members_up"] == ["nic5"]
    assert receipt["guests"]["file_identities"] == {"100.conf": [1, 2]}
    assert "file_identities" in receipt["before_check"]["guest_snapshot"]

    def reload_interfaces():
        host.runtime["ipv6_disabled"] = host.source.read_bytes() == CANDIDATE
        (host.root / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6").write_text(
            "1" if host.runtime["ipv6_disabled"] else "0"
        )

    monkeypatch.setattr(window, "reload_interfaces", reload_interfaces)
    window.apply_worker(receipt)
    assert receipt["phase"] == "applied"
    assert receipt["after_check"]["kernel"]["vmbr0_ipv6_disabled"] is True
    window.operate("verify", receipt)
    assert receipt["phase"] == "verified"
    monkeypatch.setattr(window, "reload_interfaces", reload_interfaces)
    window.rollback(receipt)
    assert receipt["phase"] == "rolled-back"
    assert host.source.read_bytes() == BASELINE


@pytest.mark.parametrize(
    "drift", ["ipv6", "guest", "guest-identity", "before", "bond-active"]
)
def test_real_after_rejection_leaves_rollback_timer_armed(
    real_host, monkeypatch, drift
):
    host = real_host
    receipt = armed(host)

    def reload_interfaces():
        host.runtime["ipv6_disabled"] = host.source.read_bytes() == CANDIDATE
        (host.root / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6").write_text(
            "1" if host.runtime["ipv6_disabled"] else "0"
        )

    monkeypatch.setattr(window, "reload_interfaces", reload_interfaces)
    window.apply_worker(receipt)
    if drift == "ipv6":
        host.runtime["ipv6_disabled"] = False
        (host.root / "proc/sys/net/ipv6/conf/vmbr0/disable_ipv6").write_text("0")
    elif drift == "guest":
        host.snapshots["vm_config_sha256"]["100.conf"] = "c" * 64
    elif drift == "guest-identity":
        host.snapshots["file_identities"]["100.conf"] = [1, 3]
    elif drift == "bond-active":
        bond = host.root / "proc/net/bonding/bond0"
        bond.write_text(
            bond.read_text().replace(
                "Currently Active Slave: nic5", "Currently Active Slave: nic0"
            )
        )
    else:
        receipt["before_check"]["kernel"]["vmbr0_ipv6_disabled"] = True
    with pytest.raises(ValueError):
        window.operate("disarm", receipt)
    assert receipt["phase"] == "applied"
    assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls


@pytest.mark.parametrize(
    "operation,unit",
    [
        ("_apply", "r720-pve-ipv6-isolation-apply.service"),
        ("_rollback", "r720-pve-ipv6-isolation-rollback.service"),
        ("_rehearsal", "r720-pve-ipv6-isolation-rehearsal.service"),
    ],
)
def test_worker_requires_its_exact_vlan_service(host, operation, unit):
    cgroup = host.root / "proc/self/cgroup"
    cgroup.parent.mkdir(parents=True)
    for other in (
        "operator.scope",
        unit.replace("pve-ipv6-isolation", "bond"),
        "unrelated.service",
    ):
        cgroup.write_text("0::/system.slice/" + other + "\n")
        with pytest.raises(window.Rejected, match="fixed systemd service"):
            REAL_WORKER_CONTEXT(operation)
    cgroup.write_text("0::/system.slice/" + unit + "\n")
    REAL_WORKER_CONTEXT(operation)


def test_stale_pycache_cannot_override_verified_flat_checker_sources(host, monkeypatch):
    import importlib.util
    import py_compile

    staged(host)
    stale_source = host.directory / "stale-checker.py"
    stale_source.write_text("raise RuntimeError('stale bytecode executed')\n")
    for name in ("check-bond.py", "check-ipv6-window.py"):
        target = host.stage / name
        cache = Path(importlib.util.cache_from_source(str(target)))
        cache.parent.mkdir(exist_ok=True)
        py_compile.compile(str(stale_source), cfile=str(cache), doraise=True)
    monkeypatch.setattr(window, "checker", REAL_CHECKER)
    assert (
        window.checker(host.stage).CANDIDATE_SHA256
        == hashlib.sha256(CANDIDATE).hexdigest()
    )
