"""Retained baseline reconciliation against disposable host evidence only."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_usb_window as maintenance

BASE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "baseline_reconciliation", BASE / "reconcile-baseline.py"
)
assert SPEC and SPEC.loader
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)
window = maintenance.window
host = maintenance.host


@pytest.fixture
def retained_host(host, monkeypatch):
    receipt = maintenance.staged(host)
    receipt.update(
        phase="rollback-uncertain",
        failure="unsolicited ARP transmission evidence missing",
        retained_failure_stdout="Sent 3 probe(s) (0 broadcast(s))",
    )
    window.save(receipt)
    monkeypatch.setattr(helper, "STAGE", host.stage)

    def private_read(path, mode):
        data, info = window.regular(path)
        helper.require(
            info.st_uid == 0 and info.st_mode & 0o777 == mode, "unsafe retained file"
        )
        return data

    monkeypatch.setattr(helper, "private_read", private_read)
    states = {}
    for name, operation in (
        (window.APPLY + ".service", "_apply"),
        (window.TIMER + ".service", "_rollback"),
        (window.REHEARSAL + ".service", "_rehearsal"),
    ):
        states[name] = dict(
            LoadState="loaded",
            ActiveState="failed" if operation == "_apply" else "inactive",
            MainPID="0",
            Job="",
            User="",
            ExecStart=f"{{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I {host.stage}/usb-window.py {operation} ; }}",
        )
    for name in (window.TIMER + ".timer", window.REHEARSAL + ".timer"):
        states[name] = dict(
            LoadState="not-found", ActiveState="inactive", Job="", ExecStart=""
        )
    calls = []

    def run(argv, timeout=15):
        calls.append(argv)
        if argv[:2] == ["systemctl", "show"]:
            return "\n".join(
                key + "=" + value for key, value in states[argv[2]].items()
            )
        assert argv[:2] == ["systemctl", "reset-failed"], argv
        states[argv[2]]["ActiveState"] = "inactive"
        return ""

    monkeypatch.setattr(window, "run", run)
    monkeypatch.setattr(window, "competing_units", lambda: None)
    original = window.bounded_check

    def proof(phase):
        report = original(phase)
        report["preparation_passed"] = True
        return report

    monkeypatch.setattr(window, "bounded_check", proof)
    raw = (host.stage / "receipt.json").read_bytes()
    return SimpleNamespace(
        host=host,
        receipt=receipt,
        raw=raw,
        receipt_hash=helper.digest(raw),
        states=states,
        calls=calls,
    )


def test_reconcile_preserves_exact_old_receipt_failures_hashes_and_proves_twice(
    retained_host,
):
    state = retained_host
    result = helper.reconcile(window, state.receipt_hash)
    assert result["phase"] == "reconciled-baseline"
    record = result["baseline_reconciliation"]
    archive = state.host.stage / record["previous_receipt_file"]
    assert archive.read_bytes() == state.raw
    assert archive.stat().st_mode & 0o777 == 0o400
    assert result["failure"] == state.receipt["failure"]
    assert record["retained_sha256"] == state.receipt["sha256"]
    assert state.host.checks[-2:] == ["before", "before"]
    assert [call for call in state.calls if call[1] == "reset-failed"] == [
        ["systemctl", "reset-failed", window.APPLY + ".service"]
    ]
    assert state.host.source.read_bytes() == maintenance.BASELINE
    assert window.ipv6_flag() == "0"


def test_read_only_check_does_not_lock_archive_reset_or_save(
    retained_host, monkeypatch
):
    state = retained_host
    monkeypatch.setattr(
        window, "locked", lambda: pytest.fail("lock must not be touched")
    )
    monkeypatch.setattr(
        window, "save", lambda receipt: pytest.fail("receipt must not be written")
    )
    monkeypatch.setattr(
        helper, "preserve", lambda *args: pytest.fail("archive must not be written")
    )
    result = helper.check(window, state.receipt_hash)
    assert result["read_only"] and result["baseline_proved"]
    assert not result["archival_admitted"]
    assert (state.host.stage / "receipt.json").read_bytes() == state.raw
    assert not any(call[1] == "reset-failed" for call in state.calls)


def test_reconciled_check_admits_archival_only_with_original_evidence(retained_host):
    state = retained_host
    result = helper.reconcile(window, state.receipt_hash)
    current_hash = helper.digest((state.host.stage / "receipt.json").read_bytes())
    assert helper.check(window, current_hash)["archival_admitted"]
    archive = (
        state.host.stage / result["baseline_reconciliation"]["previous_receipt_file"]
    )
    archive.chmod(0o600)
    archive.write_bytes(b"changed")
    archive.chmod(0o400)
    with pytest.raises(ValueError, match="previous receipt evidence drift"):
        helper.check(window, current_hash)


@pytest.mark.parametrize(
    "drift",
    [
        "phase",
        "receipt-hash",
        "metadata",
        "boot",
        "guest",
        "ipv6",
        "candidate",
        "backup",
        "hardware-path",
        "incomplete-proof",
        "stage-hash",
    ],
)
def test_baseline_drift_never_resets_units_or_transitions_receipt(
    retained_host, monkeypatch, drift
):
    state = retained_host
    receipt_hash = state.receipt_hash
    if drift == "phase":
        state.receipt["phase"] = "applied"
        window.save(state.receipt)
        receipt_hash = helper.digest((state.host.stage / "receipt.json").read_bytes())
    elif drift == "receipt-hash":
        receipt_hash = "0" * 64
    elif drift == "metadata":
        state.host.source.chmod(0o600)
    elif drift == "boot":
        (state.host.root / "proc/sys/kernel/random/boot_id").write_text("changed")
    elif drift == "guest":
        state.host.snapshots["vm"] = "changed"
    elif drift == "ipv6":
        (state.host.root / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").write_text("1")
    elif drift == "candidate":
        window.replace_interfaces(
            maintenance.BASELINE, maintenance.CANDIDATE, state.receipt
        )
    elif drift == "stage-hash":
        (state.host.stage / "preflight.py").write_bytes(b"changed")
    elif drift == "backup":
        (state.host.stage / "baseline.backup").write_bytes(b"changed")
    else:
        original = window.bounded_check

        def proof(phase):
            report = original(phase)
            report[
                "usb_device_path" if drift == "hardware-path" else "preparation_passed"
            ] = "changed" if drift == "hardware-path" else False
            return report

        monkeypatch.setattr(window, "bounded_check", proof)
    before = (state.host.stage / "receipt.json").read_bytes()
    with pytest.raises(ValueError):
        helper.reconcile(window, receipt_hash)
    assert (state.host.stage / "receipt.json").read_bytes() == before
    assert not any(call[1] == "reset-failed" for call in state.calls)


@pytest.mark.parametrize(
    "field,value",
    [
        ("ActiveState", "active"),
        ("MainPID", "99"),
        ("Job", "9/start"),
        ("User", "other"),
        ("LoadState", "error"),
        (
            "ExecStart",
            "{ path=/bin/sh ; argv[]=/usr/bin/python3 -I STAGE/usb-window.py _apply ; }",
        ),
    ],
)
def test_foreign_or_running_unit_blocks_reconciliation(retained_host, field, value):
    state = retained_host
    state.states[window.APPLY + ".service"][field] = value.replace(
        "STAGE", str(state.host.stage)
    )
    with pytest.raises(ValueError):
        helper.reconcile(window, state.receipt_hash)
    assert (state.host.stage / "receipt.json").read_bytes() == state.raw
    assert not any(call[1] == "reset-failed" for call in state.calls)


def test_second_baseline_failure_retains_original_receipt_and_archive(
    retained_host, monkeypatch
):
    state = retained_host
    original = window.bounded_check
    attempts = []

    def proof(phase):
        attempts.append(phase)
        if len(attempts) == 2:
            raise ValueError("second proof failed")
        return original(phase)

    monkeypatch.setattr(window, "bounded_check", proof)
    with pytest.raises(ValueError, match="second proof failed"):
        helper.reconcile(window, state.receipt_hash)
    assert (state.host.stage / "receipt.json").read_bytes() == state.raw
    archives = list(
        state.host.stage.glob("receipt.before-baseline-reconciliation.*.json")
    )
    assert len(archives) == 1 and archives[0].read_bytes() == state.raw


def test_retained_loader_requires_exact_reviewed_engine_and_receipt_hashes(
    retained_host, monkeypatch
):
    state = retained_host
    engine = (state.host.stage / "usb-window.py").read_bytes()
    with pytest.raises(ValueError, match="engine hash drift"):
        helper.retained("0" * 64, state.receipt_hash)
    with pytest.raises(ValueError, match="receipt hash drift"):
        helper.retained(helper.digest(engine), "0" * 64)
    monkeypatch.setattr(helper, "STAGE", state.host.stage)
    # Loading a staged script with its fixed production path cannot be silently
    # redirected into this disposable tree.
    with pytest.raises(ValueError, match="retained stage path drift"):
        helper.retained(helper.digest(engine), state.receipt_hash)


def test_retained_loader_accepts_only_exact_trusted_source(retained_host):
    state = retained_host
    source = (
        "from pathlib import Path\nSTAGE = Path("
        + repr(str(state.host.stage))
        + ")\ndef load():\n    return {'validated': True}\n"
    ).encode()
    (state.host.stage / "usb-window.py").write_bytes(source)
    module = helper.retained(helper.digest(source), state.receipt_hash)
    assert module.load() == {"validated": True}
    (state.host.stage / "usb-window.py").chmod(0o666)
    with pytest.raises(ValueError, match="unsafe retained file"):
        helper.retained(helper.digest(source), state.receipt_hash)


def test_active_owned_timer_never_resets_or_writes(retained_host):
    state = retained_host
    state.states[window.TIMER + ".timer"].update(
        LoadState="loaded", ActiveState="active", Unit=window.TIMER + ".service"
    )
    with pytest.raises(ValueError, match="not quiescent"):
        helper.reconcile(window, state.receipt_hash)
    assert (state.host.stage / "receipt.json").read_bytes() == state.raw
    assert not any(call[1] == "reset-failed" for call in state.calls)
