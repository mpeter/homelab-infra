"""Maintenance mechanics against disposable files and fake host commands only."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace

import pytest

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "usb_window_window", BASE / "usb-window.py"
)
assert SPEC and SPEC.loader
window = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(window)
REAL_WORKER_CONTEXT = window.worker_context
REAL_CHECKER = window.checker
REAL_BOUNDED_CHECK = window.bounded_check
REAL_TEARDOWN = window.teardown_usb
REAL_USB_RUNTIME_ADMISSION = window.usb_runtime_admission
REAL_ANNOUNCE = window.announce
REAL_ARPING_CAPABILITY = window.arping_capability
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
    stage = root / "var/lib/r720-usb-management-window"
    stage.parent.mkdir(parents=True)
    directory = tmp_path / "reviewed"
    directory.mkdir()
    for name in window.FILES:
        (directory / name).write_bytes(
            (
                BASE / name if name != "check-bond.py" else BASE.parent / "bond" / name
            ).read_bytes()
        )
    monkeypatch.setattr(window, "ROOT", root)
    monkeypatch.setattr(window, "STAGE", stage)
    monkeypatch.setattr(window, "__file__", str(directory / "usb-window.py"))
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
    runtime = {"filtering": 0, "pvid": 1}
    checks = []
    ipv6 = root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    ipv6.parent.mkdir(parents=True)
    ipv6.write_text("0\n")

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
            runtime["filtering"] == (0 if phase == "before" else 1)
            and runtime["pvid"] == 1,
            "bridge VLAN filtering/PVID drift",
        )
        if phase == "after":
            window.require(
                before_receipt["phase"] == "before"
                and before_receipt["guest_snapshot"] == snapshots,
                "before receipt drift",
            )
        return {
            "phase": phase,
            "guest_snapshot": json.loads(json.dumps(snapshots)),
            "host_readback_passed": phase == "after",
            "usb_device_path": str(root / "sys/devices/fixture"),
        }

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
    monkeypatch.setattr(
        window,
        "bounded_check",
        lambda phase, before=None: check(CANDIDATE, phase, root, before),
    )
    monkeypatch.setattr(window, "teardown_usb", lambda receipt: None)
    monkeypatch.setattr(window, "usb_runtime_admission", lambda receipt: False)
    monkeypatch.setattr(
        window,
        "announce",
        lambda receipt, interface: calls.append(["announce", interface]),
    )
    monkeypatch.setattr(window, "arping_capability", lambda: None)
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
                "/org/freedesktop/systemd1/unit/r720_2dusb_2dmanagement_2drollback_2etimer",
                "org.freedesktop.systemd1.Timer",
                "NextElapseUSecMonotonic",
            ]
            return f"t {timer_deadline}\n"
        if argv == ["systemctl", "stop", window.TIMER + ".timer"]:
            return ""
        if "--property=MainPID" in argv:
            operation = {
                window.REHEARSAL + ".service": "_rehearsal",
                window.APPLY + ".service": "_apply",
                window.TIMER + ".service": "_rollback",
            }[argv[2]]
            return f"MainPID={os.getpid()}\nUser=root\nExecStart={{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I {stage}/usb-window.py {operation} ; }}\n"
        if argv[:2] == ["systemctl", "show"]:
            if "--value" in argv:
                return "inactive\n"
            if argv[2].endswith(".service"):
                assert argv[2] == "r720-usb-management-rollback.service"
                return (
                    "LoadState=loaded\nType=oneshot\nUser=root\n"
                    "TimeoutStartUSec=5min 30s\nTimeoutStopUSec=5s\nKillMode=control-group\n"
                    "ExecStart={ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I "
                    + str(stage)
                    + "/usb-window.py _rollback ; }\n"
                )
            assert argv[2] == "r720-usb-management-rollback.timer"
            return (
                "LoadState=loaded\nActiveState=active\nSubState=waiting\n"
                "Unit=r720-usb-management-rollback.service\nTimersMonotonic={ OnActiveUSec=5min ; }\n"
                f"NextElapseUSecMonotonic={timer_deadline}\n"
            )
        if argv[0] == "systemd-run" and "--on-active=300s" in argv:
            timer_deadline = int((window.time.monotonic() + 300) * 1e6)
        if argv[0] == "ping":
            assert argv == ["ping", "-I", "nic1", "-c", "1", "-W", "3", "192.168.0.1"]
            return ""
        assert argv[0] == "systemd-run", argv
        return ""

    monkeypatch.setattr(window, "run", run)

    def reload():
        calls.append(["ifreload"])
        ipv6.write_text("1\n" if source.read_bytes() == CANDIDATE else "0\n")

    monkeypatch.setattr(window, "reload_interfaces", reload)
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
    assert all(call[:2] == ["systemctl", "show"] for call in host.calls)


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
    assert all(call[:2] == ["systemctl", "show"] for call in host.calls)


def test_rehearsal_timer_and_worker_never_reload_or_replace(host):
    receipt = staged(host)
    before = host.source.stat()
    window.operate("rehearse", receipt)
    assert len([call for call in host.calls if call[0] == "systemd-run"]) == 1
    assert (
        "--on-active=5s" in [call for call in host.calls if call[0] == "systemd-run"][0]
    )
    assert [call for call in host.calls if call[0] == "systemd-run"][0][
        -1
    ] == "_rehearsal"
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
        if argv[:3] == ["systemctl", "show", window.TIMER + ".timer"]:
            return "ActiveState=inactive\nSubState=dead\n"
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
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)

    def fail():
        raise window.Rejected("reload failed")

    monkeypatch.setattr(window, "reload_interfaces", fail)
    receipt["phase"] = "applied"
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
    assert not list(host.source.parent.glob(".usb-management-*"))


def test_disarm_requires_fresh_host_check_and_live_timer(host, monkeypatch):
    receipt = armed(host)
    receipt["phase"] = "applied"
    calls = []
    monkeypatch.setattr(window, "verify_host", lambda receipt: calls.append("verified"))
    window.operate("disarm", receipt, accept_external=True)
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
        window.operate("disarm", receipt, accept_external=True)
    assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls


def test_ifreload_timeout_kills_process_group_and_is_not_success(monkeypatch):
    killed = []

    class Process:
        pid = 456
        returncode = -9

        def communicate(self, timeout=None):
            if timeout == 45:
                raise subprocess.TimeoutExpired("ifreload", timeout)
            return b"", b""

    monkeypatch.setattr(window.subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(window.os, "killpg", lambda pid, sig: killed.append(pid))
    with pytest.raises(window.Rejected, match="uncertain"):
        window.reload_interfaces()
    assert killed == [456]


@pytest.mark.parametrize(
    "drift", [None, "filtering", "pvid", "receipt", "guest-identity"]
)
def test_postread_delegates_after_check_and_preserves_timer(host, drift):
    receipt = armed(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    host.runtime["filtering"] = 1
    if drift == "filtering":
        host.runtime["filtering"] = 0
    elif drift == "pvid":
        host.runtime["pvid"] = 2
    elif drift == "receipt":
        receipt["before_check"] = {"phase": "after"}
    elif drift == "guest-identity":
        host.snapshots["file_identities"]["100.conf"] = [1, 3]
    receipt["phase"] = "applied"
    if drift:
        with pytest.raises(window.Rejected):
            window.operate("disarm", receipt, accept_external=True)
        assert receipt["phase"] == "applied"
        assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls
    else:
        window.operate("verify", receipt)
        assert receipt["after_check"]["phase"] == "after"
        assert receipt["after_check"]["host_readback_passed"] is True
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
                "Unit=r720-usb-management-rollback.service",
                "Unit=unrelated.service",
            ),
            "schedule": ("OnActiveUSec=5min ", "OnActiveUSec=1h "),
            "exec": ("usb-window.py _rollback", "usb-window.py status"),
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
    cgroup.write_text("0::/system.slice/r720-usb-management-rehearsal.service\n")
    window.operate("_rehearsal", receipt)
    assert receipt["phase"] == "rehearsed"


@pytest.mark.parametrize(
    "drift",
    [
        "boot",
        "backup-bytes",
        "backup-mode",
        "backup-time",
        "backup-link",
        "source-hash",
        "source-mode",
    ],
)
def test_retained_provenance_drift_blocks_worker(host, drift):
    receipt = armed(host)
    if drift == "boot":
        (host.root / "proc/sys/kernel/random/boot_id").write_text("new-boot")
    elif drift == "backup-bytes":
        (host.stage / "baseline.backup").write_bytes(b"unknown")
    elif drift == "backup-mode":
        (host.stage / "baseline.backup").chmod(0o600)
    elif drift == "backup-time":
        os.utime(host.stage / "baseline.backup", ns=(1, 2))
    elif drift == "backup-link":
        (host.stage / "baseline.backup").unlink()
        (host.stage / "baseline.backup").symlink_to(host.source)
    elif drift == "source-hash":
        (host.stage / "preflight.py").write_bytes(b"changed")
    else:
        (host.stage / "preflight.py").chmod(0o644)
    with pytest.raises(window.Rejected):
        if drift.startswith("source"):
            window.load()
        else:
            window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_service_query_latency_rechecks_deadline_before_any_write(host, monkeypatch):
    receipt = armed(host)
    now = [receipt["deadline"] - 200]
    monkeypatch.setattr(window.time, "monotonic", lambda: now[0])
    original = window.run

    def slow(argv, timeout=15):
        result = original(argv, timeout)
        if argv[:3] == ["systemctl", "show", window.TIMER + ".service"]:
            now[0] = receipt["deadline"] - 150
        return result

    monkeypatch.setattr(window, "run", slow)
    with pytest.raises(window.Rejected, match="deadline"):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_tempfile_guard_latency_cannot_cross_final_write_reserve(host, monkeypatch):
    receipt = armed(host)
    now = [receipt["deadline"] - 200]
    monkeypatch.setattr(window.time, "monotonic", lambda: now[0])
    original = window.guards
    calls = [0]

    def slow(receipt):
        result = original(receipt)
        calls[0] += 1
        if receipt["phase"] == "applying" and calls[0] >= 3:
            now[0] = receipt["deadline"] - 99
        return result

    monkeypatch.setattr(window, "guards", slow)
    with pytest.raises(window.Rejected, match="deadline"):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls
    assert receipt["phase"] == "uncertain"


def test_low_reserve_entry_rejects_without_preflight_or_write(host, monkeypatch):
    receipt = armed(host)
    checks = list(host.checks)
    monkeypatch.setattr(window.time, "monotonic", lambda: receipt["deadline"] - 179)
    with pytest.raises(window.Rejected, match="deadline"):
        window.apply_worker(receipt)
    assert host.checks == checks
    assert host.source.read_bytes() == BASELINE


def test_gateway_probe_failure_retains_rollback_and_uncertainty(host, monkeypatch):
    receipt = armed(host)
    original = window.run

    def fail(argv, timeout=15):
        if argv[0] == "ping":
            raise window.Rejected("gateway unreachable")
        return original(argv, timeout)

    monkeypatch.setattr(window, "run", fail)
    with pytest.raises(window.Rejected, match="gateway"):
        window.apply_worker(receipt)
    assert receipt["phase"] == "uncertain"
    assert host.source.read_bytes() == CANDIDATE
    assert "after" not in host.checks
    assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls


def test_disarm_requires_explicit_external_acceptance_and_queued_rollback_abstains(
    host, monkeypatch
):
    receipt = armed(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = "applied"
    host.runtime["filtering"] = 1
    with pytest.raises(window.Rejected, match="accept-external"):
        window.operate("disarm", receipt)
    assert ["systemctl", "stop", window.TIMER + ".timer"] not in host.calls
    window.operate("disarm", receipt, accept_external=True)
    calls = list(host.calls)
    monkeypatch.setattr(
        window, "worker_context", lambda op: pytest.fail("queued rollback must abstain")
    )
    window.operate("_rollback", receipt)
    assert host.calls == calls
    assert host.source.read_bytes() == CANDIDATE
    assert "management_accepted" not in receipt


@pytest.mark.parametrize(
    "unit", ["r720-bond-rollback.timer", "r720-vlan-bridge-apply.service"]
)
def test_competing_maintenance_units_block_before_candidate_write(
    host, monkeypatch, unit
):
    receipt = armed(host)
    original = window.run

    def active(argv, timeout=15):
        if argv[:3] == ["systemctl", "show", unit]:
            return "active\n"
        return original(argv, timeout)

    monkeypatch.setattr(window, "run", active)
    with pytest.raises(window.Rejected, match="competing"):
        window.apply_worker(receipt)
    assert host.source.read_bytes() == BASELINE
    assert ["ifreload"] not in host.calls


def test_fresh_preflight_is_bound_to_postchecker(host, monkeypatch):
    receipt = armed(host)
    original = window.bounded_check

    def check(phase, before=None):
        result = original(phase, before)
        if phase == "before":
            result["new_observation"] = "fresh-worker-entry"
        else:
            assert before["new_observation"] == "fresh-worker-entry"
        return result

    monkeypatch.setattr(window, "bounded_check", check)
    monkeypatch.setattr(
        window,
        "reload_interfaces",
        lambda: (
            host.runtime.update(filtering=1),
            (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n"),
        ),
    )
    window.apply_worker(receipt)
    assert receipt["before_check"]["new_observation"] == "fresh-worker-entry"
    assert receipt["phase"] == "applied"


def test_checker_entire_budget_and_process_group_kill(host, monkeypatch):
    invoked = []
    killed = []

    class Process:
        pid = 991
        returncode = -9

        def communicate(self, payload=None, timeout=None):
            invoked.append((payload, timeout))
            if timeout == 30:
                raise subprocess.TimeoutExpired("checker", timeout)
            assert timeout == 5
            return b"", b""

    def popen(argv, **kwargs):
        assert argv == [
            "/usr/bin/python3",
            "-I",
            str(host.stage / "usb-window.py"),
            "_check",
            "after",
        ]
        assert kwargs["start_new_session"] is True
        return Process()

    monkeypatch.setattr(window.subprocess, "Popen", popen)
    monkeypatch.setattr(window.os, "killpg", lambda pid, sig: killed.append((pid, sig)))
    with pytest.raises(window.Rejected, match="aggregate"):
        REAL_BOUNDED_CHECK("after", {"proof": "before"})
    assert json.loads(invoked[0][0]) == {"proof": "before"}
    assert killed == [(991, window.signal.SIGKILL)]


def usb_runtime(host, monkeypatch, addresses):
    preflight = importlib.util.spec_from_file_location(
        "fixture_usb_preflight", BASE / "preflight.py"
    )
    assert preflight and preflight.loader
    module = importlib.util.module_from_spec(preflight)
    preflight.loader.exec_module(module)
    hardware = host.root / "sys/devices/fixture"
    hardware.mkdir(parents=True)
    (hardware.parent / "idVendor").write_text("0bda\n")
    (hardware.parent / "idProduct").write_text("8153\n")
    driver = host.root / "sys/bus/usb/drivers/r8152"
    driver.mkdir(parents=True)
    (hardware / "driver").symlink_to(driver)
    device = host.root / "sys/class/net/nic1/device"
    device.parent.mkdir(parents=True)
    device.symlink_to(hardware)
    original = window.checker
    monkeypatch.setattr(
        window,
        "checker",
        lambda directory, expected=None: SimpleNamespace(
            bond=original(directory).bond, preflight=module
        ),
    )
    calls = []
    links = [
        {
            "ifname": name,
            "mtu": 1500,
            "flags": ["UP", "LOWER_UP"],
            "address": module.USB_MAC,
        }
        for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
    ]

    def run(argv, timeout=15):
        calls.append(argv)
        if argv == ["ip", "-j", "link", "show"]:
            return json.dumps(links)
        if argv == ["ip", "-j", "address", "show"]:
            return json.dumps(
                [
                    {"ifname": name, "addr_info": addresses if name == "nic1" else []}
                    for name in ("nic0", "nic1", "nic5", "bond0", "vmbr0")
                ]
            )
        assert argv in (
            ["ip", "address", "del", "192.168.0.190/24", "dev", "nic1"],
            ["ip", "link", "set", "dev", "nic1", "down"],
        ), argv
        return ""

    monkeypatch.setattr(window, "run", run)
    monkeypatch.setattr(window, "usb_runtime_admission", REAL_USB_RUNTIME_ADMISSION)
    return calls, links


@pytest.mark.parametrize(
    "addresses",
    [
        [],
        [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}],
        [{"family": "inet6", "local": "fe80::44", "scope": "link", "prefixlen": 64}],
    ],
)
def test_residual_usb_cleanup_only_removes_owned_address_and_clears_link_local(
    host, monkeypatch, addresses
):
    receipt = staged(host)
    calls, _ = usb_runtime(host, monkeypatch, addresses)
    REAL_TEARDOWN(receipt)
    assert ["ip", "link", "set", "dev", "nic1", "down"] in calls
    removed = [call for call in calls if call[:3] == ["ip", "address", "del"]]
    assert len(removed) == (1 if addresses and addresses[0]["family"] == "inet" else 0)
    assert window.ipv6_flag() == "0"
    assert not any("flush" in call for call in calls)


@pytest.mark.parametrize(
    "address",
    [
        {"family": "inet", "local": "192.168.0.199", "prefixlen": 24},
        {"family": "inet", "local": "192.168.0.188", "prefixlen": 24},
        {"family": "inet6", "local": "2001:db8::1", "scope": "global", "prefixlen": 64},
    ],
)
def test_residual_usb_unknown_address_refuses_all_teardown_mutation(
    host, monkeypatch, address
):
    receipt = staged(host)
    calls, _ = usb_runtime(host, monkeypatch, [address])
    with pytest.raises(window.Rejected, match="unknown USB address"):
        REAL_TEARDOWN(receipt)
    assert all(call[:2] == ["ip", "-j"] for call in calls)
    assert window.ipv6_flag() == "0"


def test_frozen_adapter_uses_exact_constants_and_flat_stage_without_external_traversal(
    host, monkeypatch
):
    receipt = staged(host)
    monkeypatch.setattr(window, "trusted_sources", lambda directory: None)
    module = REAL_CHECKER(host.stage)
    assert (
        module.BASELINE_SHA256
        == "09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29"
    )
    assert (
        module.CANDIDATE_SHA256
        == "f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c"
    )
    assert module.preflight.__file__ == str(host.stage / "preflight.py")
    assert module.bond.__file__ == str(host.stage / "check-bond.py")
    (host.stage / "verify.py").write_bytes(b"raise AssertionError('must not execute')")
    with pytest.raises(window.Rejected, match="hash drift"):
        REAL_CHECKER(host.stage)
    assert receipt["before_check"]["guest_snapshot"] == host.snapshots


def test_isolated_cli_help_has_external_acceptance_switch():
    result = subprocess.run(
        ["/usr/bin/python3", "-I", str(BASE / "usb-window.py"), "--help"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 0
    assert "--accept-external" in result.stdout
    assert "External gates are NOT verified" in result.stdout


@pytest.mark.parametrize(
    "output",
    [
        "valid",
        "missing-count",
        "wrong-interface",
        "wrong-address",
        "zero-probes",
        "old-counter",
        "missing-summary",
        "duplicate-summary",
    ],
)
@pytest.mark.parametrize("interface", ["nic1", "vmbr0"])
def test_gratuitous_arp_requires_header_and_actual_complete_send_count(
    host, monkeypatch, output, interface
):
    receipt = staged(host)
    if interface == "nic1":
        window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    calls, links = usb_runtime(host, monkeypatch, [])
    links[4].update(flags=["UP", "LOWER_UP"])
    original = window.run
    address = "192.168.0.190" if interface == "nic1" else "192.168.0.188"

    def run(argv, timeout=15):
        if argv[0] == "/usr/bin/busybox":
            assert argv == [
                "/usr/bin/busybox",
                "arping",
                "-U",
                "-b",
                "-I",
                interface,
                "-s",
                address,
                "-c",
                "3",
                "-w",
                "5",
                address,
            ]
            assert timeout == 7
            calls.append(argv)
            announced = (
                ("192.168.0.188" if interface == "nic1" else "192.168.0.190")
                if output == "wrong-address"
                else address
            )
            header = f"ARPING {announced} from {announced} " + (
                ("vmbr0" if interface == "nic1" else "nic1")
                if output == "wrong-interface"
                else interface
            )
            count = (
                "Sent 0 probe(s) (0 broadcast(s))"
                if output == "zero-probes"
                else "Sent 3 probe(s) (3 broadcast(s))"
                if output == "old-counter"
                else "Sent 3 probe(s) (0 broadcast(s))"
            )
            summary = "Received 0 response(s) (0 request(s), 0 broadcast(s))\n"
            return (
                header
                + "\n"
                + ("" if output == "missing-count" else count + "\n")
                + ("" if output == "missing-summary" else summary)
                + (summary if output == "duplicate-summary" else "")
            )
        return original(argv, timeout)

    monkeypatch.setattr(window, "run", run)
    if output == "valid":
        REAL_ANNOUNCE(receipt, interface)
        assert receipt["announcements"][0]["stdout"].endswith(
            "Received 0 response(s) (0 request(s), 0 broadcast(s))\n"
        )
        assert window.load()["announcements"] == receipt["announcements"]
    else:
        with pytest.raises(window.Rejected, match="transmission evidence"):
            REAL_ANNOUNCE(receipt, interface)
    assert len([call for call in calls if call[0] == "/usr/bin/busybox"]) == 1


def test_arping_pinned_capability_reads_help_without_emitting_arp(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        assert kwargs["timeout"] == 5
        return SimpleNamespace(
            returncode=0,
            stdout="",
            stderr="BusyBox v1.37.0 (Debian 1:1.37.0-6+b8) multi-call binary.\nUnsolicited ARP mode, update your neighbors\n-I IFACE -s SRC_IP -c N -w TIMEOUT -b\n",
        )

    monkeypatch.setattr(window.subprocess, "run", run)
    REAL_ARPING_CAPABILITY()
    assert calls == [["/usr/bin/busybox", "arping", "--help"]]


def test_arping_capability_rejects_version_drift(monkeypatch):
    monkeypatch.setattr(
        window.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0, stdout="BusyBox v1.36.0\n", stderr=""
        ),
    )
    with pytest.raises(window.Rejected, match="capability drift"):
        REAL_ARPING_CAPABILITY()


def test_adjacent_bytecode_cache_cannot_override_frozen_preflight(host):
    staged(host)
    (host.stage / "__pycache__").mkdir()
    (host.stage / "__pycache__/preflight.cpython-313.pyc").write_bytes(
        b"untrusted-cache"
    )
    with pytest.raises(window.Rejected, match="bytecode cache forbidden"):
        REAL_CHECKER(host.stage)


@pytest.mark.parametrize(
    "drift",
    [
        "unknown-ipv4",
        "global-ipv6",
        "duplicate-owned",
        "mac",
        "master",
        "device",
        "driver",
        "vendor",
        "current-ipv6",
        "original-ipv6",
    ],
)
def test_rollback_runtime_drift_blocks_file_restore_reload_and_all_usb_mutations(
    host, monkeypatch, drift
):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = "applied"
    (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    addresses = [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}]
    calls, links = usb_runtime(host, monkeypatch, addresses)
    device = host.root / "sys/class/net/nic1/device"
    if drift == "unknown-ipv4":
        addresses.append({"family": "inet", "local": "192.168.0.199", "prefixlen": 24})
    elif drift == "global-ipv6":
        addresses.append(
            {
                "family": "inet6",
                "local": "fd69:3d03:d12e:428e:3e18:a0ff:fe44:1e95",
                "scope": "global",
                "prefixlen": 64,
            }
        )
    elif drift == "duplicate-owned":
        addresses.append(dict(addresses[0]))
    elif drift == "mac":
        links[1]["address"] = "00:11:22:33:44:55"
    elif drift == "master":
        links[1]["master"] = "vmbr0"
    elif drift == "device":
        device.unlink()
        device.symlink_to(host.root / "sys/devices/unknown")
    elif drift == "driver":
        driver = device / "driver"
        driver.unlink()
        driver.symlink_to(host.root / "sys/bus/usb/drivers/unknown")
    elif drift == "vendor":
        (device.resolve().parent / "idVendor").write_text("unknown\n")
    elif drift == "current-ipv6":
        (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("0\n")
    else:
        receipt["original_ipv6"] = "1"
    source_before = host.source.stat()
    flag_before = window.ipv6_flag()
    replacements = []
    reloads = []
    monkeypatch.setattr(
        window, "replace_interfaces", lambda *args: replacements.append(args)
    )
    monkeypatch.setattr(window, "reload_interfaces", lambda: reloads.append("reload"))
    with pytest.raises(window.Rejected):
        window.rollback(receipt)
    assert receipt["phase"] == "rollback-uncertain"
    assert window.load()["phase"] == "rollback-uncertain"
    assert replacements == []
    assert reloads == []
    assert host.source.read_bytes() == CANDIDATE
    assert (host.source.stat().st_ino, host.source.stat().st_mtime_ns) == (
        source_before.st_ino,
        source_before.st_mtime_ns,
    )
    assert all(call[:2] == ["ip", "-j"] for call in calls)
    assert window.ipv6_flag() == flag_before
    previous_calls = list(calls)
    with pytest.raises(window.Rejected, match="candidate phase provenance unknown"):
        window.rollback(receipt)
    assert calls == previous_calls
    assert replacements == []
    assert reloads == []


def test_rollback_admits_owned_runtime_before_restore_and_rechecks_after_reload(
    host, monkeypatch
):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = "applied"
    (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    addresses = [
        {"family": "inet", "local": "192.168.0.190", "prefixlen": 24},
        {"family": "inet6", "local": "fe80::44", "scope": "link", "prefixlen": 64},
    ]
    calls, _ = usb_runtime(host, monkeypatch, addresses)
    admission_configs = []

    def admit(receipt):
        admission_configs.append(host.source.read_bytes())
        return REAL_USB_RUNTIME_ADMISSION(receipt)

    monkeypatch.setattr(window, "usb_runtime_admission", admit)
    monkeypatch.setattr(window, "teardown_usb", REAL_TEARDOWN)
    window.rollback(receipt)
    assert admission_configs == [CANDIDATE, BASELINE]
    assert receipt["phase"] == "rolled-back"
    assert host.source.read_bytes() == BASELINE
    assert ["ip", "address", "del", "192.168.0.190/24", "dev", "nic1"] in calls
    assert ["ip", "link", "set", "dev", "nic1", "down"] in calls


def test_rollback_rechecks_runtime_after_reload_and_refuses_unknown_residual(
    host, monkeypatch
):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = "applied"
    (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    addresses = [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}]
    calls, _ = usb_runtime(host, monkeypatch, addresses)
    reloads = []

    def reload():
        reloads.append("reload")
        addresses.append({"family": "inet", "local": "192.168.0.199", "prefixlen": 24})

    monkeypatch.setattr(window, "reload_interfaces", reload)
    monkeypatch.setattr(window, "teardown_usb", REAL_TEARDOWN)
    with pytest.raises(window.Rejected, match="unknown USB address"):
        window.rollback(receipt)
    assert reloads == ["reload"]
    assert host.source.read_bytes() == BASELINE
    assert receipt["phase"] == "rollback-uncertain"
    assert all(call[:2] == ["ip", "-j"] for call in calls)
    assert window.ipv6_flag() == "1"
    with pytest.raises(window.Rejected, match="no blind retry"):
        window.rollback(receipt)
    assert reloads == ["reload"]


@pytest.mark.parametrize("phase", ["applying", "uncertain"])
@pytest.mark.parametrize("flag", ["0", "1"])
def test_partial_reload_restores_baseline_with_original_or_candidate_ipv6_policy(
    host, monkeypatch, phase, flag
):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = phase
    (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text(flag + "\n")
    calls, _ = usb_runtime(
        host,
        monkeypatch,
        [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}],
    )
    monkeypatch.setattr(window, "teardown_usb", REAL_TEARDOWN)
    window.rollback(receipt)
    assert host.source.read_bytes() == BASELINE
    assert window.ipv6_flag() == "0"
    assert receipt["phase"] == "rolled-back"
    assert ["ip", "link", "set", "dev", "nic1", "down"] in calls


@pytest.mark.parametrize("phase", ["applying", "uncertain"])
def test_partial_reload_unknown_ula_blocks_rollback(host, monkeypatch, phase):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = phase
    calls, _ = usb_runtime(
        host,
        monkeypatch,
        [
            {
                "family": "inet6",
                "local": "fd69:3d03:d12e:428e:3e18:a0ff:fe44:1e95",
                "scope": "global",
                "prefixlen": 64,
            }
        ],
    )
    with pytest.raises(window.Rejected, match="unknown USB address"):
        window.rollback(receipt)
    assert host.source.read_bytes() == CANDIDATE
    assert receipt["phase"] == "rollback-uncertain"
    assert all(call[:2] == ["ip", "-j"] for call in calls)


def test_rollback_rejects_original_188_on_usb_before_baseline_restore(
    host, monkeypatch
):
    receipt = staged(host)
    window.replace_interfaces(BASELINE, CANDIDATE, receipt)
    receipt["phase"] = "applied"
    (host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1\n")
    calls, _ = usb_runtime(
        host,
        monkeypatch,
        [{"family": "inet", "local": "192.168.0.188", "prefixlen": 24}],
    )
    with pytest.raises(window.Rejected, match="unknown USB address"):
        window.rollback(receipt)
    assert host.source.read_bytes() == CANDIDATE
    assert receipt["phase"] == "rollback-uncertain"
    assert all(call[:2] == ["ip", "-j"] for call in calls)


@pytest.mark.parametrize("residual", [False, True])
def test_usb_to_usb_rollback_restores_exact_baseline_without_down(host, monkeypatch, residual):
    baseline = (BASE / "interfaces.vlan10.baseline").read_bytes()
    candidate = (BASE / "interfaces.vlan10").read_bytes()
    monkeypatch.setitem(globals(), "BASELINE", baseline)
    monkeypatch.setitem(globals(), "CANDIDATE", candidate)
    host.source.write_bytes(baseline)
    (host.directory / "interfaces.baseline").write_bytes(baseline)
    (host.directory / "interfaces").write_bytes(candidate)
    checker = window.checker(host.directory)
    checker.USB_TO_USB = True
    checker.BASELINE_SHA256 = hashlib.sha256(baseline).hexdigest()
    checker.CANDIDATE_SHA256 = hashlib.sha256(candidate).hexdigest()
    flag = host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    flag.write_text("1\n")
    receipt = staged(host)
    assert receipt["original_ipv6"] == "1"
    window.replace_interfaces(baseline, candidate, receipt)
    receipt["phase"] = "applied"
    addresses = [{"family": "inet", "local": "10.72.10.10", "prefixlen": 24}]
    calls, links = usb_runtime(host, monkeypatch, addresses)
    original_checker = window.checker
    def profile(directory, expected=None):
        result = original_checker(directory, expected)
        result.USB_TO_USB = True
        return result
    monkeypatch.setattr(window, "checker", profile)
    original_run = window.run
    def run(argv, timeout=15):
        if argv == ["ip", "address", "del", "10.72.10.10/24", "dev", "nic1"]:
            calls.append(argv)
            addresses[:] = [row for row in addresses if row["local"] != "10.72.10.10"]
            return ""
        return original_run(argv, timeout)
    monkeypatch.setattr(window, "run", run)
    def reload():
        assert host.source.read_bytes() == baseline
        addresses[:] = [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}] + (addresses if residual else [])
        flag.write_text("1\n")
    monkeypatch.setattr(window, "reload_interfaces", reload)
    monkeypatch.setattr(window, "teardown_usb", REAL_TEARDOWN)
    announcements = []
    monkeypatch.setattr(window, "announce", lambda receipt, interface, baseline=False: announcements.append((interface, baseline)))
    window.rollback(receipt)
    assert receipt["phase"] == "rolled-back"
    assert host.source.read_bytes() == baseline
    assert addresses == [{"family": "inet", "local": "192.168.0.190", "prefixlen": 24}]
    assert flag.read_text() == "1\n"
    assert "UP" in links[1]["flags"]
    assert not any(call[:3] == ["ip", "link", "set"] for call in calls)
    assert not any("192.168.0.190/24" in call for call in calls)
    assert announcements == [("nic1", True)]
