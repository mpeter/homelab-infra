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
SPEC = importlib.util.spec_from_file_location("bond_window", BASE / "bond-window.py")
assert SPEC and SPEC.loader
window = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(window)
REAL_WORKER_CONTEXT = window.worker_context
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
    stage = root / "var/lib/r720-bond-window"
    stage.parent.mkdir(parents=True)
    directory = tmp_path / "reviewed"
    directory.mkdir()
    for name in window.FILES:
        (directory / name).write_bytes((BASE / name).read_bytes())
    monkeypatch.setattr(window, "ROOT", root)
    monkeypatch.setattr(window, "STAGE", stage)
    monkeypatch.setattr(window, "__file__", str(directory / "bond-window.py"))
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
    snapshots = {"vm": "unchanged"}
    checks = []

    def check(candidate, root):
        checks.append(candidate)
        window.require(candidate == CANDIDATE, "candidate drift")
        window.require(
            (root / "etc/network/interfaces").read_bytes() == BASELINE, "baseline drift"
        )
        window.require(
            not list((root / "etc/network/interfaces.d").iterdir()), "includes"
        )
        window.require(not (root / "etc/network/interfaces.new").exists(), "pending")
        return {}

    fake_check = SimpleNamespace(
        BASELINE_SHA256=hashlib.sha256(BASELINE).hexdigest(),
        CANDIDATE_SHA256=hashlib.sha256(CANDIDATE).hexdigest(),
        check=check,
        guest_snapshot=lambda root: snapshots.copy(),
    )
    monkeypatch.setattr(window, "checker", lambda directory, expected=None: fake_check)
    monkeypatch.setattr(window, "trusted_sources", lambda directory: None)
    calls = []

    timer_deadline = int((window.time.monotonic() + 300) * 1e6)

    def run(argv, timeout=15):
        nonlocal timer_deadline
        calls.append(argv)
        if argv[0] == "busctl":
            return f"t {timer_deadline}\n"
        if argv[:2] == ["systemctl", "show"]:
            if "--value" in argv:
                return "inactive\n"
            if argv[2].endswith(".service"):
                return (
                    "LoadState=loaded\nType=oneshot\nUser=root\n"
                    "TimeoutStartUSec=5min 30s\nTimeoutStopUSec=5s\nKillMode=control-group\n"
                    "ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I "
                    + str(stage)
                    + "/bond-window.py _rollback ; }\n"
                )
            return (
                "LoadState=loaded\nActiveState=active\nSubState=waiting\n"
                "Unit=r720-bond-rollback.service\nTimersMonotonic={ OnActiveUSec=5min ; }\n"
                f"NextElapseUSecMonotonic={timer_deadline}\n"
            )
        if argv[0] == "systemd-run" and "--on-active=300s" in argv:
            timer_deadline = int((window.time.monotonic() + 300) * 1e6)
        return ""

    monkeypatch.setattr(window, "run", run)
    monkeypatch.setattr(window, "reload_interfaces", lambda: calls.append(["ifreload"]))
    return SimpleNamespace(
        root=root,
        source=source,
        stage=stage,
        directory=directory,
        snapshots=snapshots,
        calls=calls,
        checks=checks,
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
    assert not list(host.source.parent.glob(".bond-*"))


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


@pytest.mark.parametrize(
    "drift", [None, "primary", "slave", "bridge", "mtu", "address", "route"]
)
def test_postread_checks_actual_fixed_bond_state(host, monkeypatch, drift):
    receipt = armed(host)
    host.source.write_bytes(CANDIDATE)
    bonding = host.root / "proc/net/bonding/bond0"
    bonding.parent.mkdir(parents=True)
    text = (
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        "Currently Active Slave: nic0\nMII Status: up\nMII Polling Interval (ms): 100\n"
        "Slave Interface: nic0\nMII Status: up\n"
        "Slave Interface: nic5\nMII Status: up\n"
    )
    if drift == "primary":
        text = text.replace("Primary Slave: nic0", "Primary Slave: nic5")
    elif drift == "slave":
        text = text.replace("nic5\nMII Status: up", "nic5\nMII Status: down")
    bonding.write_text(text)
    links = [
        {"ifname": name, "mtu": 1500, "flags": ["UP"], "master": master}
        for name, master in [
            ("nic0", "bond0"),
            ("nic5", "bond0"),
            ("bond0", "vmbr0"),
            ("vmbr0", None),
        ]
    ]
    if drift == "bridge":
        links[2]["master"] = "other"
    elif drift == "mtu":
        links[1]["mtu"] = 9000
    addresses = [
        {"ifname": name, "addr_info": []} for name in ("nic0", "nic5", "bond0")
    ]
    addresses.append(
        {
            "ifname": "vmbr0",
            "addr_info": [
                {"family": "inet", "local": "192.168.0.188", "prefixlen": 24}
            ],
        }
    )
    if drift == "address":
        addresses[-1]["addr_info"][0]["local"] = "192.168.0.189"
    routes = [{"dst": "default", "gateway": "192.168.0.1", "dev": "vmbr0"}]
    if drift == "route":
        routes[0]["dev"] = "other"

    def run(argv, timeout=15):
        return json.dumps(
            links if "link" in argv else addresses if "address" in argv else routes
        )

    monkeypatch.setattr(window, "run", run)
    if drift:
        with pytest.raises(window.Rejected):
            window.verify_host(receipt)
    else:
        window.verify_host(receipt)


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
            "unit": ("Unit=r720-bond-rollback.service", "Unit=unrelated.service"),
            "schedule": ("OnActiveUSec=5min ", "OnActiveUSec=1h "),
            "exec": ("bond-window.py _rollback", "bond-window.py status"),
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
    cgroup.write_text("0::/system.slice/r720-bond-rehearsal.service\n")
    window.operate("_rehearsal", receipt)
    assert receipt["phase"] == "rehearsed"
