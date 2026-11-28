"""Synthetic whole-config observations with a real private durable journal."""

from collections.abc import Callable, Iterator
from dataclasses import asdict, replace
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

import port_description as evidence
import port_exercise_ledger as storage
import trunk_apply as engine
import trunk_ledger as journal
import trunk_plan
import trunk_step
from test_trunk_step import BASELINE, state


def payload_for(running: tuple[str, ...], startup: tuple[str, ...]) -> dict[str, Any]:
    commands = (*evidence.COMMANDS, "show interfaces ethernet 1/1/47")
    return {
        "schema": 1,
        "host": evidence.HOST,
        "model": evidence.MODEL,
        "release": evidence.RELEASE,
        "identity": "homelab_audit",
        "accepted_host_key_fingerprint": evidence.FINGERPRINT,
        "selected_port": "1/1/47",
        "commands": list(commands),
        "expected_execution_environment_sha256": evidence.EE_DIGEST,
        "source_sha256": {
            k: v for k, v in evidence.SOURCE_SHA256.items() if k != "engine"
        },
        "raw_capture_sha256": {f"capture-{i:02d}.txt": "a" * 64 for i in range(1, 7)},
        "terminal_boundaries_complete": True,
        "responses": dict(
            zip(
                commands,
                (
                    "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE Management Module\nThe system : started=cold start",
                    "\n".join(running),
                    "\n".join(startup),
                    "brief",
                    "mac",
                    "detail",
                ),
                strict=True,
            )
        ),
    }


class Device:
    def __init__(self, ledger: journal.TrunkLedger):
        self.ledger = ledger
        self.running: tuple[str, ...] = BASELINE
        self.startup: tuple[str, ...] = BASELINE
        self.sent: list[int] = []
        self.events: list[str] = []
        self.callback = "once"
        self.failure = ""
        self.observations = 0
        self.retained: list[Callable[[], None]] = []

    def observe(self) -> dict[str, Any]:
        self.events.append("audit")
        self.observations += 1
        if self.failure == "pre_drift" and self.observations == 2:
            self.running = state(2)
        return payload_for(self.running, self.startup)

    def admit(self) -> None:
        self.events.append("gate")
        if self.failure == "gate":
            raise evidence.Rejected("gate denial")

    def send(self, index: int, before_send: Callable[[], None]) -> Any:
        self.retained.append(before_send)
        if self.callback == "never":
            return None
        if self.callback == "async":

            async def later() -> None:
                before_send()

            return later()
        before_send()
        if self.callback == "twice":
            with pytest.raises(evidence.Rejected):
                before_send()
        assert self.ledger.inspect().unresolved_intent == (
            index,
            trunk_plan.FORWARD_COMMANDS[index - 1],
        )
        self.events.append("send")
        self.sent.append(index)
        self.running = state(index)
        if self.failure == "timeout":
            raise TimeoutError("unknown send outcome")
        if self.failure == "post_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")
        if self.failure == "early_vlan":
            self.running = state(2)
        if self.failure == "wrong_members" and index == 3:
            self.running = tuple(
                line.replace(" tagged ethernet 1/2/2", " tagged ethernet 1/2/6")
                for line in self.running
            )
        if self.failure == "saved":
            self.startup = state(2)
        if self.callback == "result":
            return True
        return None


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[tuple[Device, dict[str, str]]]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    digest = evidence.configuration_hash(BASELINE)
    original_build = trunk_plan._build_plan
    original_step = trunk_step._check_step
    with (
        patch.object(
            trunk_plan,
            "build_plan",
            side_effect=lambda a, b: original_build(
                a,
                b,
                baseline_sha256=digest,
                model=trunk_plan.MODEL,
                release=trunk_plan.RELEASE,
            ),
        ),
        patch.object(
            trunk_step,
            "check_step",
            side_effect=lambda a, b, c, d: original_step(
                a, b, c, d, baseline_sha256=digest
            ),
        ),
        patch.object(
            journal,
            "_binding",
            side_effect=lambda value: storage.hashes(value, journal.BINDING_KEYS),
        ),
        storage.locked_exercise(tmp_path, runtime) as guard,
    ):
        preview = trunk_plan.build_plan(BASELINE, BASELINE)
        binding = dict.fromkeys(journal.BINDING_KEYS, "a" * 64)
        binding.update(
            baseline_running_sha256=digest,
            baseline_startup_sha256=digest,
            preview_sha256=evidence.digest(asdict(preview)),
            execution_environment_sha256=evidence.EE_DIGEST,
            source_binding_sha256=engine.source_binding_sha256(),
        )
        yield Device(journal.TrunkLedger(guard)), binding


def run(device: Device, binding: dict[str, str]) -> dict[str, object]:
    return engine.run_sequence(
        BASELINE,
        trunk_plan.build_plan(BASELINE, BASELINE),
        device.ledger,
        device,
        device.observe,
        device.admit,
        binding,
    )


def test_complete_order_retains_pending_and_false_qualification(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    result = run(device, binding)
    assert device.sent == list(range(1, 23))
    assert device.events == ["audit"] + ["audit", "gate", "send", "audit"] * 22
    assert device.ledger.inspect() == journal.Inspection(22, None, None)
    assert device.ledger.guarded.pending.exists()
    assert len(list(device.ledger.guarded.runtime.iterdir())) == 44
    for index in range(1, 23):
        record = json.loads(
            (
                device.ledger.guarded.runtime
                / f"trunk-command-{index:02d}-observed.json"
            ).read_bytes()
        )
        assert record["evidence"] == {
            "running_sha256": evidence.configuration_hash(state(index)),
            "startup_sha256": evidence.configuration_hash(BASELINE),
            "evidence_sha256": evidence.digest(payload_for(state(index), BASELINE)),
        }
    assert result["sequence_observed"] is True
    assert result["pending_retained"] is True
    for flag in ("execution_qualified", "live_admission", "task_complete"):
        assert result[flag] is False
    for callback in device.retained:
        with pytest.raises(evidence.Rejected):
            callback()
    with pytest.raises((storage.Uncertain, evidence.Rejected)):
        run(device, binding)
    assert device.sent == list(range(1, 23))


@pytest.mark.parametrize("callback", ["never", "twice", "async", "result"])
def test_callback_contract_stops_without_remaining_sends(
    fixture: tuple[Device, dict[str, str]],
    callback: str,
) -> None:
    device, binding = fixture
    device.callback = callback
    with pytest.raises(evidence.Rejected):
        run(device, binding)
    assert device.sent in ([], [1])
    assert device.ledger.guarded.pending.exists()
    assert not list(device.ledger.guarded.runtime.glob("*observed*"))


@pytest.mark.parametrize(
    "failure",
    [
        "gate",
        "pre_drift",
        "post_drift",
        "early_vlan",
        "wrong_members",
        "timeout",
        "saved",
    ],
)
def test_failure_retains_intent_without_retry_or_remaining_commands(
    fixture: tuple[Device, dict[str, str]],
    failure: str,
) -> None:
    device, binding = fixture
    device.failure = failure
    with pytest.raises((evidence.Rejected, TimeoutError)):
        run(device, binding)
    assert device.sent == (
        []
        if failure in {"gate", "pre_drift"}
        else [1, 2, 3]
        if failure == "wrong_members"
        else [1]
    )
    assert device.ledger.guarded.pending.exists()
    if device.sent:
        assert device.ledger.inspect().unresolved_intent is not None
    sent = list(device.sent)
    with pytest.raises((evidence.Rejected, storage.Uncertain)):
        run(device, binding)
    assert device.sent == sent


@pytest.mark.parametrize("stage", ["intent", "observed"])
def test_journal_failure_stops_all_remaining_commands(
    fixture: tuple[Device, dict[str, str]],
    stage: str,
) -> None:
    device, binding = fixture
    original = storage.exclusive_write

    def fail(path: Path, raw: bytes) -> None:
        if path.name.endswith(f"-{stage}.json"):
            raise OSError("journal failure")
        original(path, raw)

    with patch.object(storage, "exclusive_write", side_effect=fail):
        with pytest.raises(storage.Uncertain):
            run(device, binding)
    assert device.sent == ([] if stage == "intent" else [1])
    assert device.ledger.guarded.pending.exists()
    assert device.ledger.guarded.failed


@pytest.mark.parametrize("key", list(journal.BINDING_KEYS))
def test_invalid_binding_precedes_any_callback(
    fixture: tuple[Device, dict[str, str]],
    key: str,
) -> None:
    device, binding = fixture
    binding[key] = "invalid"
    with pytest.raises((evidence.Rejected, storage.Rejected)):
        run(device, binding)
    assert device.events == []
    assert not device.ledger.guarded.pending.exists()


def test_preview_cannot_claim_qualification(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    preview = replace(
        trunk_plan.build_plan(BASELINE, BASELINE), execution_qualified=True
    )
    with pytest.raises(evidence.Rejected):
        engine.run_sequence(
            BASELINE,
            preview,
            device.ledger,
            device,
            device.observe,
            device.admit,
            binding,
        )
    assert device.events == []


def test_caller_binding_mutation_preserves_snapshot(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    original = dict(binding)
    observe = device.observe

    def mutate() -> dict[str, Any]:
        binding["native_recovery_proof_sha256"] = "b" * 64
        return observe()

    with patch.object(device, "observe", side_effect=mutate):
        run(device, binding)
    assert json.loads(device.ledger.guarded.pending.read_bytes())["binding"] == original


def test_source_guard_blocks_callback_and_send(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    observe = device.observe

    def drift() -> dict[str, Any]:
        engine.SOURCE_SHA256["trunk_step"] = "b" * 64
        return observe()

    with (
        patch.dict(engine.SOURCE_SHA256),
        patch.object(device, "observe", side_effect=drift),
    ):
        with pytest.raises(evidence.Rejected, match="source drift"):
            run(device, binding)
    assert not device.ledger.guarded.pending.exists()
    assert device.sent == []


def test_public_synthetic_baseline_rejected_before_callbacks(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    with storage.locked_exercise(tmp_path, runtime) as guard:
        device = Device(journal.TrunkLedger(guard))
        with pytest.raises(evidence.Rejected, match="fixed baseline drift"):
            engine.run_sequence(
                BASELINE,
                trunk_plan.Plan(trunk_plan.BASELINE_SHA256),
                device.ledger,
                device,
                device.observe,
                device.admit,
                dict.fromkeys(journal.BINDING_KEYS, "a" * 64),
            )
        assert device.events == []


def test_previous_callback_stays_closed_during_next_send(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    send = device.send

    def reuse(index: int, before_send: Callable[[], None]) -> None:
        if index == 2:
            device.retained[0]()
        send(index, before_send)

    with patch.object(device, "send", side_effect=reuse):
        with pytest.raises(evidence.Rejected, match="single write callback"):
            run(device, binding)
    assert device.sent == [1]
    assert device.ledger.inspect() == journal.Inspection(
        1, (2, trunk_plan.FORWARD_COMMANDS[1]), None
    )
    assert not (device.ledger.guarded.runtime / "trunk-command-02-intent.json").exists()


@pytest.mark.parametrize("method", ["observe", "admit"])
def test_awaitable_audit_or_gate_never_sends(
    fixture: tuple[Device, dict[str, str]],
    method: str,
) -> None:
    device, binding = fixture

    async def later() -> None:
        raise AssertionError("must never await callback")

    with patch.object(device, method, side_effect=later):
        with pytest.raises(evidence.Rejected, match="synchronous adapter"):
            run(device, binding)
    assert device.sent == []
    assert not list(device.ledger.guarded.runtime.iterdir())


def test_pending_mutation_during_gate_blocks_intent_and_send(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture

    def drift() -> None:
        path = device.ledger.guarded.pending
        path.write_bytes(path.read_bytes() + b" ")

    with patch.object(device, "admit", side_effect=drift):
        with pytest.raises(storage.Rejected):
            run(device, binding)
    assert device.sent == []
    assert device.ledger.guarded.pending.exists()
    assert not list(device.ledger.guarded.runtime.iterdir())


def test_wrong_source_manifest_digest_precedes_callbacks(
    fixture: tuple[Device, dict[str, str]],
) -> None:
    device, binding = fixture
    binding["source_binding_sha256"] = "a" * 64
    with pytest.raises(evidence.Rejected, match="baseline or binding"):
        run(device, binding)
    assert device.events == []
    assert not device.ledger.guarded.pending.exists()
    assert not list(device.ledger.guarded.runtime.iterdir())


def test_source_manifest_includes_journal_storage() -> None:
    assert engine.SOURCE_PATHS["storage"] == Path(storage.__file__).resolve()
    assert engine.source_binding_sha256() == evidence.digest(engine.SOURCE_SHA256)
