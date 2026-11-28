"""Offline probe behavior with real journals and independent fake read-back."""

from collections.abc import Callable
from dataclasses import asdict
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

import bond_vlan
import bond_vlan_account
import bond_vlan_ledger as journal
import bond_vlan_probe as probe
import port_description as evidence
import port_exercise as exercise
import port_exercise_ledger as storage

BASELINE: tuple[str, ...] = (
    f"ver {bond_vlan.RELEASE}",
    "username root password fixture-root",
    "username homelab_audit privilege 5 password fixture-audit",
    "!",
    *bond_vlan.STANZA,
    "end",
)
WRITER = "username homelab_writer privilege 4 password fixture-writer"


class Device:
    def __init__(self, guard: storage.ExerciseLedger, writer_privilege: int = 4):
        self.guard = guard
        self.writer_privilege = writer_privilege
        self.running: tuple[str, ...] = BASELINE
        self.startup: tuple[str, ...] = BASELINE
        self.events: list[str] = []
        self.failure = ""
        self.callback = "once"
        self.retained: Callable[[], None] | None = None

    def observe(self) -> dict[str, Any]:
        self.events.append("observe")
        commands = (*evidence.COMMANDS, "show interfaces ethernet 1/1/7")
        payload: dict[str, Any] = {
            "schema": 1,
            "host": evidence.HOST,
            "model": evidence.MODEL,
            "release": evidence.RELEASE,
            "identity": "homelab_audit",
            "accepted_host_key_fingerprint": evidence.FINGERPRINT,
            "selected_port": "1/1/7",
            "commands": list(commands),
            "expected_execution_environment_sha256": evidence.EE_DIGEST,
            "source_sha256": {
                k: v for k, v in evidence.SOURCE_SHA256.items() if k != "engine"
            },
            "raw_capture_sha256": {f"capture-0{i}.txt": "a" * 64 for i in range(1, 7)},
            "terminal_boundaries_complete": True,
            "responses": dict(
                zip(
                    commands,
                    (
                        "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE Management Module\nThe system : started=cold start",
                        "\n".join(self.running),
                        "\n".join(self.startup),
                        "brief",
                        "mac",
                        "detail",
                    ),
                    strict=True,
                )
            ),
        }
        old, new = (
            "show interfaces ethernet 1/1/7",
            f"show interfaces ethernet {exercise.PORT}",
        )
        payload["selected_port"] = exercise.PORT
        payload["commands"][-1] = new
        payload["responses"][new] = payload["responses"].pop(old)
        if self.failure == "wrong_anchor":
            payload["selected_port"] = "1/2/6"
        return payload

    def admit_new_change(self) -> None:
        self.events.append("new_gate")
        if self.failure == "new_gate" or (
            self.failure == "help_gate" and WRITER in self.running
        ):
            raise evidence.Rejected("gate denied")

    def admit_recovery(self) -> None:
        self.events.append("recovery_gate")
        if self.failure == "recovery_gate":
            raise evidence.Rejected("cleanup denied")

    def _before(self, callback: Callable[[], None], phase: str) -> None:
        self.retained = callback
        if self.callback == "never":
            return
        callback()
        records = sorted(self.guard.runtime.glob("bond-vlan-phase-*.json"))
        assert json.loads(records[-1].read_bytes())["phase"] == phase
        assert self.guard.pending.exists()
        self.guard.guard()
        self.events.append(phase + "_send")
        if self.callback == "twice":
            try:
                callback()
            except evidence.Rejected:
                pass

    def create_writer(self, before_send: Callable[[], None]) -> None:
        self._before(before_send, "bootstrap_intent")
        if self.callback == "never":
            return
        self.running = (
            *BASELINE[:3],
            WRITER.replace("privilege 4", f"privilege {self.writer_privilege}"),
            *BASELINE[3:],
        )
        if self.failure == "writer_collision":
            self.running = (*self.running[:3], self.running[3], *self.running[3:])
        if self.failure == "writer_delta":
            self.running = (*self.running[:-1], "hostname changed", "end")
        if self.failure == "writer_privilege":
            self.running = tuple(
                line.replace(f"privilege {self.writer_privilege}", "privilege 5")
                for line in self.running
            )
        if self.failure == "startup":
            self.startup = self.running

    def remove_writer(self, before_send: Callable[[], None]) -> None:
        self._before(before_send, "removal_intent")
        self.running = BASELINE
        if self.failure == "final_drift":
            self.running = (*BASELINE[:-1], "hostname changed", "end")

    def set_description(self, before_send: Callable[[], None]) -> None:
        raise AssertionError("probe cannot set description")

    def clear_description(self, before_send: Callable[[], None]) -> None:
        raise AssertionError("probe cannot clear description")

    def verify_access(self) -> None:
        self.events.append("verify_access")
        if self.failure == "access":
            raise evidence.Rejected("access uncertain")

    def help(self) -> dict[str, str]:
        self.events.append("help")
        assert self.events[-2] == "new_gate"
        assert self.guard.pending.exists()
        if self.failure == "help_denial":
            raise evidence.Rejected("help denied")
        if self.failure == "help_unknown":
            return {"unknown": "denied"}
        if self.failure == "help_drift":
            self.running = (*self.running[:-1], "hostname changed", "end")
        return dict(probe.HELP)


@pytest.fixture
def private_root(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    return tmp_path, runtime


def preview_and_binding() -> tuple[bond_vlan.Preview, dict[str, str]]:
    preview = bond_vlan.build_preview(BASELINE, BASELINE)
    binding = dict.fromkeys(journal.BINDING_KEYS, "a" * 64)
    binding.update(
        baseline_running_sha256=evidence.configuration_hash(BASELINE),
        baseline_startup_sha256=evidence.configuration_hash(BASELINE),
        preview_sha256=evidence.digest(asdict(preview)),
        execution_environment_sha256=evidence.EE_DIGEST,
    )
    return preview, binding


def test_success_is_help_only_durable_and_exactly_restored(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        preview, binding = preview_and_binding()
        result = probe.run_probe(
            preview, journal.BondVlanLedger(guard), device, device.help, binding
        )
        assert result["probe_passed"] is True
        assert result["collector_anchor"] == "1/1/47"
        assert result["vlan_target"] == "1/2/6"
        assert device.running == device.startup == BASELINE
        assert not guard.pending.exists()
        for flag in (
            "live_admission",
            "task_complete",
            "default_vlan_membership_verified",
            "observed_serialization_verified",
        ):
            assert result[flag] is False
        assert [
            json.loads(path.read_bytes())["phase"]
            for path in sorted(runtime.glob("bond-vlan-phase-*.json"))
        ] == list(journal.PHASES["probe"])
        assert (
            device.events.index("bootstrap_intent_send")
            < device.events.index("help")
            < device.events.index("removal_intent_send")
        )
        assert device.retained is not None
        with pytest.raises(evidence.Rejected):
            device.retained()


@pytest.mark.parametrize(
    "failure",
    [
        "startup",
        "writer_delta",
        "writer_privilege",
        "help_denial",
        "help_unknown",
        "help_drift",
        "new_gate",
        "help_gate",
        "recovery_gate",
        "final_drift",
        "access",
    ],
)
def test_uncertainty_retains_pending_without_automatic_cleanup(
    private_root: tuple[Path, Path], failure: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        device.failure = failure
        preview, binding = preview_and_binding()
        with pytest.raises(evidence.Rejected):
            probe.run_probe(
                preview, journal.BondVlanLedger(guard), device, device.help, binding
            )
        assert guard.pending.exists()
        assert not (runtime / "bond-vlan-complete.json").exists()
        if failure not in ("final_drift", "access"):
            assert "removal_intent_send" not in device.events
        assert device.events.count("bootstrap_intent_send") <= 1
        assert device.events.count("removal_intent_send") <= 1


@pytest.mark.parametrize("callback", ["never", "twice"])
def test_synchronous_callback_must_run_exactly_once(
    private_root: tuple[Path, Path], callback: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        device.callback = callback
        preview, binding = preview_and_binding()
        with pytest.raises(evidence.Rejected):
            probe.run_probe(
                preview, journal.BondVlanLedger(guard), device, device.help, binding
            )
        assert guard.pending.exists()
        assert "help" not in device.events
        assert "removal_intent_send" not in device.events


def test_wrong_collector_anchor_rejected_before_pending(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        device.failure = "wrong_anchor"
        preview, binding = preview_and_binding()
        with pytest.raises(evidence.Rejected):
            probe.run_probe(
                preview, journal.BondVlanLedger(guard), device, device.help, binding
            )
        assert not guard.pending.exists()
        assert "bootstrap_intent_send" not in device.events


def test_binding_drift_rejected_before_writes(private_root: tuple[Path, Path]) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        preview, binding = preview_and_binding()
        binding["preview_sha256"] = "b" * 64
        with pytest.raises(evidence.Rejected):
            probe.run_probe(
                preview, journal.BondVlanLedger(guard), device, device.help, binding
            )
        assert device.events == []
        assert not guard.pending.exists()


def test_observation_cannot_mutate_validated_caller_binding(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        # Halt after begin so the original durable pending remains inspectable.
        device.failure = "new_gate"
        preview, binding = preview_and_binding()
        original_binding = dict(binding)
        original_observe = device.observe

        def mutate_binding() -> dict[str, Any]:
            binding["source_binding_sha256"] = "b" * 64
            binding["native_recovery_proof_sha256"] = "c" * 64
            binding["preview_sha256"] = "d" * 64
            return original_observe()

        with patch.object(device, "observe", side_effect=mutate_binding):
            with pytest.raises(evidence.Rejected, match="gate denied"):
                probe.run_probe(
                    preview, journal.BondVlanLedger(guard), device, device.help, binding
                )
        assert binding != original_binding
        assert json.loads(guard.pending.read_bytes())["binding"] == original_binding
        assert "bootstrap_intent_send" not in device.events


def test_fixed_privilege0_probe_success(private_root: tuple[Path, Path]) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard, writer_privilege=0)
        preview, binding = preview_and_binding()
        result = probe.run_probe(
            preview,
            journal.BondVlanLedger(guard),
            device,
            device.help,
            binding,
            writer_privilege=0,
        )
        assert result["probe_passed"] is True
        assert result["writer_privilege"] == 0
        assert device.running == device.startup == BASELINE
        assert not guard.pending.exists()


@pytest.mark.parametrize(
    "failure,actual_privilege",
    [("writer_collision", 0), ("writer_privilege", 0), ("", 4)],
)
def test_privilege0_requires_exact_single_privilege0_account(
    private_root: tuple[Path, Path], failure: str, actual_privilege: int
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard, writer_privilege=actual_privilege)
        device.failure = failure
        preview, binding = preview_and_binding()
        with pytest.raises(bond_vlan_account.Rejected):
            probe.run_probe(
                preview,
                journal.BondVlanLedger(guard),
                device,
                device.help,
                binding,
                writer_privilege=0,
            )
        assert guard.pending.exists()
        assert "help" not in device.events
        assert "removal_intent_send" not in device.events


@pytest.mark.parametrize("privilege", [True, False, 1, 5, "0", None])
def test_unknown_or_boolean_privilege_rejected_before_pending(
    private_root: tuple[Path, Path], privilege: Any
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = Device(guard)
        preview, binding = preview_and_binding()
        with pytest.raises(evidence.Rejected, match="fixed writer privilege"):
            probe.run_probe(
                preview,
                journal.BondVlanLedger(guard),
                device,
                device.help,
                binding,
                writer_privilege=privilege,
            )
        assert device.events == []
        assert not guard.pending.exists()
