"""Real-filesystem trunk ordering, ambiguity, recovery and lock contracts."""

import fcntl
import json
import os
from pathlib import Path
from unittest.mock import patch

import bond_vlan_ledger
import port_exercise_ledger as storage
import pytest
import trunk_ledger as engine
import trunk_plan as plan

BINDING = dict.fromkeys(engine.BINDING_KEYS, "a" * 64)
BINDING.update(
    baseline_running_sha256=plan.BASELINE_SHA256,
    baseline_startup_sha256=plan.BASELINE_SHA256,
)
EVIDENCE = dict.fromkeys(engine.EVIDENCE_KEYS, "b" * 64)


@pytest.fixture
def root(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    return tmp_path, runtime


def test_full_fixed_chain_retains_pending_and_reopens(root: tuple[Path, Path]) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        binding = dict(BINDING)
        ledger.begin(binding)
        binding["preview_sha256"] = "c" * 64
        pending = guarded.pending.read_bytes()
        assert json.loads(pending)["binding"] == BINDING
        previous = storage.digest(pending)
        for index, command in enumerate(plan.FORWARD_COMMANDS, 1):
            assert ledger.inspect().next_command == (index, command)
            ledger.intent(index)
            assert ledger.inspect().next_command is None
            assert ledger.inspect().unresolved_intent == (index, command)
            evidence = dict(EVIDENCE)
            ledger.observe(index, evidence)
            evidence["evidence_sha256"] = "c" * 64
            for phase in ("intent", "observed"):
                path = runtime / f"trunk-command-{index:02d}-{phase}.json"
                raw = path.read_bytes()
                record = json.loads(raw)
                assert record["command"] == command
                assert record["prev_digest"] == previous
                assert record["operation_id"] == json.loads(pending)["operation_id"]
                assert record["evidence"] == ({} if phase == "intent" else EVIDENCE)
                assert path.stat().st_mode & 0o777 == 0o600
                previous = storage.digest(raw)
        assert ledger.inspect() == engine.Inspection(22, None, None)
        assert guarded.pending.read_bytes() == pending
        assert not hasattr(ledger, "finish")
        with pytest.raises(engine.Rejected):
            ledger.intent(23)
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        assert ledger.load(BINDING) == engine.Inspection(22, None, None)
        assert guarded.pending.read_bytes() == pending
        with pytest.raises(engine.Uncertain):
            ledger.begin(BINDING)


def test_reopened_intent_forbids_resend_but_can_record_matching_evidence(
    root: tuple[Path, Path],
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        ledger.begin(BINDING)
        ledger.intent(1)
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        inspected = ledger.load(BINDING)
        assert inspected.next_command is None
        assert inspected.unresolved_intent == (1, "configure terminal")
        for index in (1, 2):
            with pytest.raises(engine.Rejected):
                ledger.intent(index)
        with pytest.raises(engine.Rejected):
            ledger.observe(2, EVIDENCE)
        ledger.observe(1, EVIDENCE)
        assert ledger.inspect().next_command == (2, plan.FORWARD_COMMANDS[1])


@pytest.mark.parametrize("index", [0, -1, 2, True, "1"])
def test_order_and_evidence_rejected_without_writes(
    root: tuple[Path, Path], index: object
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        ledger.begin(BINDING)
        with pytest.raises(engine.Rejected):
            ledger.intent(index)  # type: ignore[arg-type]
        with pytest.raises(engine.Rejected):
            ledger.observe(1, EVIDENCE)
        assert list(runtime.iterdir()) == []
        ledger.intent(1)
        with pytest.raises(engine.Rejected):
            ledger.observe(1, {**EVIDENCE, "evidence_sha256": "invalid"})
        assert ledger.inspect().unresolved_intent is not None


@pytest.mark.parametrize("stage", ["begin", "intent", "observe"])
@pytest.mark.parametrize("fault", ["short", "fsync", "directory", "interrupt"])
def test_interrupted_write_latches_failure_and_blocks_retries(
    root: tuple[Path, Path], stage: str, fault: str
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        if stage != "begin":
            ledger.begin(BINDING)
        if stage == "observe":
            ledger.intent(1)
        real_write = os.write
        if fault == "short":
            fault_patch = patch.object(
                os, "write", side_effect=lambda fd, raw: real_write(fd, raw[:1])
            )
        elif fault == "fsync":
            fault_patch = patch.object(os, "fsync", side_effect=OSError("fault"))
        elif fault == "directory":
            fault_patch = patch.object(
                storage, "sync_directory", side_effect=OSError("fault")
            )
        else:
            fault_patch = patch.object(os, "fsync", side_effect=KeyboardInterrupt)
        with fault_patch, pytest.raises(engine.Uncertain):
            if stage == "begin":
                ledger.begin(BINDING)
            elif stage == "intent":
                ledger.intent(1)
            else:
                ledger.observe(1, EVIDENCE)
        assert guarded.pending.exists()
        assert guarded.failed
        with pytest.raises(engine.Uncertain):
            ledger.intent(1)
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        if fault == "short":
            with pytest.raises(engine.Uncertain):
                ledger.load(BINDING)
        else:
            state = ledger.load(BINDING)
            assert state.observed_commands == (1 if stage == "observe" else 0)
            assert (state.unresolved_intent is not None) == (stage == "intent")


def test_recovery_fsyncs_records_before_inspection_and_failure_blocks_updates(
    root: tuple[Path, Path],
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        ledger.begin(BINDING)
        ledger.intent(1)
        expected = {guarded.pending.stat().st_ino}
        expected.update(path.stat().st_ino for path in runtime.iterdir())
    synced: set[int] = set()
    fsync = os.fsync

    def record_sync(fd: int) -> None:
        synced.add(os.fstat(fd).st_ino)
        fsync(fd)

    with storage.locked_exercise(parent, runtime) as guarded:
        with patch.object(os, "fsync", side_effect=record_sync):
            engine.TrunkLedger(guarded).load(BINDING)
        assert expected <= synced
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        with (
            patch.object(os, "fsync", side_effect=OSError("fault")),
            pytest.raises(engine.Uncertain),
        ):
            ledger.load(BINDING)
        with pytest.raises(engine.Uncertain):
            ledger.observe(1, EVIDENCE)
        assert guarded.pending.exists()


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate",
        "noncanonical",
        "index",
        "chain",
        "command",
        "extra",
        "missing",
        "mode",
        "hardlink",
        "partial",
    ],
)
def test_recovery_rejects_corrupt_or_discontinuous_chain(
    root: tuple[Path, Path], mutation: str
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        ledger.begin(BINDING)
        ledger.intent(1)
        ledger.observe(1, EVIDENCE)
    path = runtime / "trunk-command-01-intent.json"
    raw = path.read_bytes()
    if mutation == "duplicate":
        path.write_bytes(raw.replace(b'"index":1', b'"index":1,"index":1'))
    elif mutation == "noncanonical":
        path.write_bytes(b" " + raw)
    elif mutation == "index":
        path.write_bytes(raw.replace(b'"index":1', b'"index":true'))
    elif mutation in ("chain", "command"):
        data = json.loads(raw)
        data["prev_digest" if mutation == "chain" else "command"] = "wrong"
        path.write_bytes(storage.canonical(data))
    elif mutation == "extra":
        storage.exclusive_write(runtime / "trunk-command-23-intent.json", raw)
    elif mutation == "missing":
        path.unlink()
    elif mutation == "mode":
        path.chmod(0o644)
    elif mutation == "hardlink":
        os.link(path, runtime / "alias")
    else:
        path.write_bytes(b"{")
    with storage.locked_exercise(parent, runtime) as guarded:
        with pytest.raises(engine.Uncertain):
            engine.TrunkLedger(guarded).load(BINDING)
        assert guarded.pending.exists()


@pytest.mark.parametrize(
    "target",
    ["pending", "record", "directory", "lock", "content", "mode", "missing"],
)
def test_active_identity_drift_blocks_append(
    root: tuple[Path, Path], target: str
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        ledger.begin(BINDING)
        ledger.intent(1)
        record_path = runtime / "trunk-command-01-intent.json"
        if target == "content":
            record_path.write_bytes(b"{}")
        elif target == "mode":
            record_path.chmod(0o644)
        elif target == "missing":
            record_path.unlink()
        elif target == "directory":
            runtime.rename(parent / "old-runtime")
            runtime.mkdir(mode=0o700)
        else:
            path = (
                guarded.pending
                if target == "pending"
                else guarded.path / "lock"
                if target == "lock"
                else runtime / "trunk-command-01-intent.json"
            )
            replacement = parent / "replacement"
            storage.exclusive_write(replacement, path.read_bytes())
            os.replace(replacement, path)
        with pytest.raises(engine.Rejected):
            ledger.observe(1, EVIDENCE)
        assert guarded.pending.exists()


@pytest.mark.parametrize(
    "mutation", ["operation", "binding", "runtime", "schema", "digest"]
)
def test_pending_exact_identity_and_bindings(
    root: tuple[Path, Path], mutation: str
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        engine.TrunkLedger(guarded).begin(BINDING)
        path = guarded.pending
    data = json.loads(path.read_bytes())
    if mutation == "binding":
        data["binding"]["preview_sha256"] = "c" * 64
    else:
        key = "operation_id" if mutation == "digest" else mutation
        data[key] = 5 if mutation == "schema" else "wrong"
    path.write_bytes(storage.canonical(data))
    with (
        storage.locked_exercise(parent, runtime) as guarded,
        pytest.raises(engine.Uncertain),
    ):
        engine.TrunkLedger(guarded).load(BINDING)


def test_fixed_baseline_and_original_runtime(root: tuple[Path, Path]) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        ledger = engine.TrunkLedger(guarded)
        with pytest.raises(engine.Rejected):
            ledger.begin(dict.fromkeys(engine.BINDING_KEYS, "a" * 64))
        ledger.begin(BINDING)
    other = parent / "other"
    other.mkdir(mode=0o700)
    with (
        storage.locked_exercise(parent, other) as guarded,
        pytest.raises(engine.Uncertain),
    ):
        engine.TrunkLedger(guarded).load(BINDING)


def test_pending_and_real_lock_interoperate_with_existing_workflows(
    root: tuple[Path, Path],
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        engine.TrunkLedger(guarded).begin(BINDING)
        with pytest.raises(storage.Uncertain):
            guarded.begin(dict.fromkeys(storage.BINDING_KEYS, "a" * 64))
        with pytest.raises(storage.Uncertain):
            bond_vlan_ledger.BondVlanLedger(guarded).begin(
                "probe", dict.fromkeys(bond_vlan_ledger.BINDING_KEYS, "a" * 64)
            )
        fd = os.open(guarded.path / "lock", os.O_RDWR | os.O_NOFOLLOW)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (
                pytest.raises(storage.Rejected),
                storage.locked_exercise(parent, runtime),
            ):
                pytest.fail("second workflow acquired lock")
        finally:
            os.close(fd)
    with pytest.raises(storage.Rejected):
        engine.TrunkLedger(guarded).intent(1)


@pytest.mark.parametrize("workflow", ["exercise", "bond", "unknown"])
def test_other_pending_operations_block_begin_and_load(
    root: tuple[Path, Path], workflow: str
) -> None:
    parent, runtime = root
    with storage.locked_exercise(parent, runtime) as guarded:
        if workflow == "exercise":
            guarded.begin(dict.fromkeys(storage.BINDING_KEYS, "a" * 64))
        elif workflow == "bond":
            bond_vlan_ledger.BondVlanLedger(guarded).begin(
                "probe", dict.fromkeys(bond_vlan_ledger.BINDING_KEYS, "a" * 64)
            )
        else:
            storage.exclusive_write(guarded.pending, b"unknown")
        raw = guarded.pending.read_bytes()
        with pytest.raises(engine.Uncertain):
            engine.TrunkLedger(guarded).begin(BINDING)
        with pytest.raises(engine.Uncertain):
            engine.TrunkLedger(guarded).load(BINDING)
        assert guarded.pending.read_bytes() == raw
