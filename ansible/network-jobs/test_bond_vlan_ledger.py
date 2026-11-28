"""Real filesystem coordination and conservative durability failure contracts."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

import bond_vlan_ledger as engine
import port_exercise_ledger as storage

BINDING = dict.fromkeys(engine.BINDING_KEYS, "a" * 64)


@pytest.fixture
def private_root(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    return tmp_path, runtime


def complete(ledger: engine.BondVlanLedger, mode: str) -> None:
    for phase in engine.PHASES[mode]:
        ledger.append_phase(phase, "b" * 64)


@pytest.mark.parametrize("mode", ["probe", "cycle"])
def test_success_chain_durability_and_exclusive_completion(
    private_root: tuple[Path, Path], mode: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin(mode, BINDING)
        pending = json.loads(guard.pending.read_bytes())
        assert pending["schema"] == 3
        assert pending["operation"] == "standby_vlan"
        assert pending["runtime"] == str(runtime)
        assert pending["binding"] == BINDING
        previous = storage.digest(guard.pending.read_bytes())
        complete(ledger, mode)
        for index, phase in enumerate(engine.PHASES[mode], 1):
            path = runtime / f"bond-vlan-phase-{index:02d}-{phase}.json"
            raw = path.read_bytes()
            data = json.loads(raw)
            assert data["prev_digest"] == previous
            assert data["operation_id"] == pending["operation_id"]
            assert data["evidence_sha256"] == "b" * 64
            assert path.stat().st_mode & 0o777 == 0o600
            previous = storage.digest(raw)
        ledger.finish()
        assert not guard.pending.exists()
        receipt = json.loads((runtime / "bond-vlan-complete.json").read_bytes())
        assert receipt["final_digest"] == previous
        with pytest.raises(engine.Rejected):
            ledger.finish()


@pytest.mark.parametrize("payload", [b'{"schema":1}', b'{"schema":3}', b"unknown"])
def test_pending_any_schema_blocks_all_modes(
    private_root: tuple[Path, Path], payload: bytes
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        storage.exclusive_write(guard.pending, payload)
        for mode in engine.PHASES:
            with pytest.raises(engine.Uncertain):
                engine.BondVlanLedger(guard).begin(mode, BINDING)
        assert guard.pending.read_bytes() == payload


def test_other_mutator_and_different_mode_blocked(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        with pytest.raises(storage.Uncertain):
            guard.begin(dict.fromkeys(storage.BINDING_KEYS, "a" * 64))
        with pytest.raises(storage.Uncertain):
            guard.load(dict.fromkeys(storage.BINDING_KEYS, "a" * 64))
        with pytest.raises(engine.Uncertain):
            engine.BondVlanLedger(guard).begin("cycle", BINDING)
    with storage.locked_exercise(parent, runtime) as guard:
        with pytest.raises(engine.Uncertain):
            engine.BondVlanLedger(guard).begin("apply", BINDING)


def test_modes_phases_hashes_and_incomplete_finish(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        for mode, binding in (
            ("other", BINDING),
            ("probe", {}),
            ("probe", {**BINDING, "preview_sha256": "bad"}),
            ("probe", {**BINDING, "baseline_startup_sha256": "c" * 64}),
        ):
            with pytest.raises(engine.Rejected):
                ledger.begin(mode, binding)
        binding = dict(BINDING)
        ledger.begin("probe", binding)
        binding["preview_sha256"] = "c" * 64
        assert json.loads(guard.pending.read_bytes())["binding"] == BINDING
        for phase in ("help_observed", "forward_intent", "unknown"):
            with pytest.raises(engine.Rejected):
                ledger.append_phase(phase, "a" * 64)
        with pytest.raises(engine.Rejected):
            ledger.append_phase("bootstrap_intent", "invalid")
        with pytest.raises(engine.Rejected):
            ledger.finish()
        ledger.append_phase("bootstrap_intent", "a" * 64)
        with pytest.raises(engine.Rejected):
            ledger.append_phase("bootstrap_intent", "a" * 64)


@pytest.mark.parametrize("target", ["pending", "phase"])
def test_file_identity_replacement_blocks_further_phases(
    private_root: tuple[Path, Path], target: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        ledger.append_phase("bootstrap_intent", "a" * 64)
        path = (
            guard.pending
            if target == "pending"
            else runtime / "bond-vlan-phase-01-bootstrap_intent.json"
        )
        replacement = runtime / "replacement"
        storage.exclusive_write(replacement, path.read_bytes())
        os.replace(replacement, path)
        with pytest.raises(engine.Uncertain):
            ledger.append_phase("bootstrap_observed", "b" * 64)
        assert guard.pending.exists()


def test_hash_drift_and_unexpected_records(private_root: tuple[Path, Path]) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        data = json.loads(guard.pending.read_bytes())
        data["binding"]["preview_sha256"] = "c" * 64
        guard.pending.write_bytes(storage.canonical(data))
        with pytest.raises(engine.Uncertain):
            ledger.append_phase("bootstrap_intent", "a" * 64)
    # A fresh root exercises untracked partial journal detection before begin.
    other = parent / "other"
    other.mkdir(mode=0o700)
    storage.exclusive_write(other / "bond-vlan-phase-01-unknown.json", b"partial")
    with storage.locked_exercise(parent, other) as guard:
        with pytest.raises(engine.Uncertain):
            engine.BondVlanLedger(guard).begin("probe", BINDING)


@pytest.mark.parametrize("stage", ["begin", "phase", "finish"])
def test_short_write_retains_pending_and_marks_failed(
    private_root: tuple[Path, Path], stage: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        if stage != "begin":
            ledger.begin("probe", BINDING)
        if stage == "finish":
            complete(ledger, "probe")
        original_write = os.write
        with patch.object(
            os, "write", side_effect=lambda fd, raw: original_write(fd, raw[:1])
        ):
            with pytest.raises(engine.Uncertain):
                if stage == "begin":
                    ledger.begin("probe", BINDING)
                elif stage == "phase":
                    ledger.append_phase("bootstrap_intent", "a" * 64)
                else:
                    ledger.finish()
        assert guard.pending.exists()
        assert guard.failed
        with pytest.raises(engine.Uncertain):
            ledger.append_phase("bootstrap_intent", "a" * 64)


def test_pending_directory_fsync_after_unlink_restores_exact_marker(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("cycle", BINDING)
        complete(ledger, "cycle")
        raw = guard.pending.read_bytes()
        original = storage.sync_directory

        def fail_unlinked(path: Path) -> None:
            if path == guard.path and not guard.pending.exists():
                raise OSError("injected directory durability failure")
            original(path)

        with patch.object(storage, "sync_directory", side_effect=fail_unlinked):
            with pytest.raises(engine.Uncertain):
                ledger.finish()
        assert guard.pending.read_bytes() == raw
        assert guard.failed
        assert (runtime / "bond-vlan-complete.json").exists()


@pytest.mark.parametrize("stage", ["begin", "phase", "finish"])
def test_fsync_failure_preserves_pending(
    private_root: tuple[Path, Path], stage: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        if stage != "begin":
            ledger.begin("probe", BINDING)
        if stage == "finish":
            complete(ledger, "probe")
        with patch.object(os, "fsync", side_effect=OSError("injected fsync failure")):
            with pytest.raises(engine.Uncertain):
                if stage == "begin":
                    ledger.begin("probe", BINDING)
                elif stage == "phase":
                    ledger.append_phase("bootstrap_intent", "a" * 64)
                else:
                    ledger.finish()
        assert guard.pending.exists()
        assert guard.failed


def test_apply_finish_forbidden_and_pending_survives_process(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("apply", BINDING)
        complete(ledger, "apply")
        raw = guard.pending.read_bytes()
        with pytest.raises(engine.Rejected):
            ledger.finish()
    assert (parent / "brocade-persistence-ledger" / "pending.json").read_bytes() == raw
    assert not (runtime / "bond-vlan-complete.json").exists()


def test_untracked_phase_and_exclusive_completion_collision(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        storage.exclusive_write(runtime / "bond-vlan-phase-02-unknown.json", b"partial")
        with pytest.raises(engine.Uncertain):
            ledger.append_phase("bootstrap_intent", "a" * 64)
        assert guard.pending.exists()


def test_closed_context_rejects_phase_writes(private_root: tuple[Path, Path]) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
    with pytest.raises(engine.Rejected):
        ledger.append_phase("bootstrap_intent", "a" * 64)


def test_existing_receipt_cannot_be_reused(private_root: tuple[Path, Path]) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        complete(ledger, "probe")
        path = runtime / "bond-vlan-complete.json"
        storage.exclusive_write(path, b"partial")
        with pytest.raises(engine.Uncertain):
            ledger.finish()
        assert guard.pending.exists()
        assert path.read_bytes() == b"partial"


def test_interrupt_after_pending_unlink_restores_blocker(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    unlink = Path.unlink
    with storage.locked_exercise(parent, runtime) as guard:
        ledger = engine.BondVlanLedger(guard)
        ledger.begin("probe", BINDING)
        complete(ledger, "probe")
        raw = guard.pending.read_bytes()

        def interrupted(path: Path, missing_ok: bool = False) -> None:
            unlink(path, missing_ok=missing_ok)
            raise KeyboardInterrupt

        with patch.object(Path, "unlink", interrupted):
            with pytest.raises(engine.Uncertain):
                ledger.finish()
        assert guard.failed
        assert guard.pending.read_bytes() == raw
    with storage.locked_exercise(parent, runtime) as fresh:
        with pytest.raises(engine.Uncertain):
            engine.BondVlanLedger(fresh).begin("probe", BINDING)
