"""Fixed cycle with real phase journals and independently controlled observations."""

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

import bond_vlan
import bond_vlan_account
import bond_vlan_cycle as cycle
import bond_vlan_ledger as journal
import port_description as evidence
import port_exercise_ledger as storage
from test_bond_vlan_membership import BEFORE1, BEFORE132, AFTER1, AFTER132
from test_bond_vlan_probe import BASELINE, Device, preview_and_binding


class CycleDevice(Device):
    def __init__(self, guard: storage.ExerciseLedger):
        super().__init__(guard, writer_privilege=0)
        self.membership_calls = 0
        self.leaf_callback = "once"
        self.latest: Callable[[], None] | None = None

    def phase(self) -> str:
        files = sorted(self.guard.runtime.glob("bond-vlan-phase-*.json"))
        return str(json.loads(files[-1].read_bytes())["phase"]) if files else "none"

    def create_writer(self, before_send: Callable[[], None]) -> None:
        super().create_writer(before_send)
        self.running = tuple(line.replace(" privilege 0", "") for line in self.running)

    def observe(self) -> dict[str, Any]:
        if (
            self.failure == "before_inverse_config"
            and self.phase() == "forward_observed"
        ):
            self.running = (*self.running[:-1], "hostname drift", "end")
        return super().observe()

    def admit_new_change(self) -> None:
        if self.failure == "forward_gate" and self.phase() == "help_observed":
            raise evidence.Rejected("forward gate denied")
        super().admit_new_change()

    def admit_recovery(self) -> None:
        if self.failure == "inverse_gate" and self.phase() == "forward_observed":
            raise evidence.Rejected("inverse gate denied")
        super().admit_recovery()

    def leaf(self, before_send: Callable[[], None], phase: str) -> bool:
        self.latest = before_send
        if self.leaf_callback == "never":
            return False
        before_send()
        assert self.phase() == phase
        assert self.guard.pending.exists()
        self.events.append(phase + "_send")
        if self.leaf_callback == "twice":
            try:
                before_send()
            except evidence.Rejected:
                pass
        return True

    def forward(self, before_send: Callable[[], None]) -> None:
        if not self.leaf(before_send, "forward_intent"):
            return
        self.running = tuple(
            line for line in self.running if line != bond_vlan.STANZA[2]
        )
        if self.failure == "forward_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")
        if self.failure == "forward_saved":
            self.startup = self.running
        if self.failure == "forward_unknown":
            raise OSError("unknown forward outcome")

    def inverse(self, before_send: Callable[[], None]) -> None:
        if not self.leaf(before_send, "inverse_intent"):
            return
        lines = list(self.running)
        index = lines.index(bond_vlan.STANZA[3])
        lines.insert(index, bond_vlan.STANZA[2])
        self.running = tuple(lines)
        if self.failure == "inverse_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")

    def membership(self) -> dict[str, object]:
        self.membership_calls += 1
        self.events.append("membership")
        applied = bond_vlan.STANZA[2] not in self.running
        first, second = (AFTER1, AFTER132) if applied else (BEFORE1, BEFORE132)
        if self.failure == "forward_membership" and applied:
            first, second = BEFORE1, BEFORE132
        if (
            self.failure == "before_inverse_membership"
            and self.phase() == "forward_observed"
        ):
            second = AFTER132.replace("Tagged Ports: (U1/M1)  48", "Tagged Ports: None")
        if self.failure == "inverse_membership" and self.phase() == "inverse_intent":
            first, second = AFTER1, AFTER132
        if self.failure == "during_membership" and self.phase() == "forward_intent":
            self.running = (*self.running[:-1], "hostname drift", "end")
        if self.failure == "missing_membership" and self.phase() == "help_observed":
            return {"responses": {"show vlan 1": first}}
        return {
            "responses": {"show vlan 1": first, "show vlan 132": second},
            "fixture": "independent-membership",
        }


@pytest.fixture
def private_root(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    return tmp_path, runtime


def run(device: CycleDevice) -> dict[str, object]:
    preview, binding = preview_and_binding()
    return cycle.run_cycle(
        preview,
        journal.BondVlanLedger(device.guard),
        device,
        device.help,
        device.forward,
        device.inverse,
        device.membership,
        binding,
    )


def test_exact_default0_serializer_cycle_has_all_durable_phases(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        result = run(device)
        assert result["cycle_passed"] is True
        assert result["writer_privilege"] == 0
        assert device.running == device.startup == BASELINE
        assert not guard.pending.exists()
        assert [
            json.loads(path.read_bytes())["phase"]
            for path in sorted(runtime.glob("bond-vlan-phase-*.json"))
        ] == list(journal.PHASES["cycle"])
        sends = [event for event in device.events if event.endswith("_send")]
        assert sends == [
            "bootstrap_intent_send",
            "forward_intent_send",
            "inverse_intent_send",
            "removal_intent_send",
        ]
        assert device.membership_calls >= 10
        assert device.latest is not None
        with pytest.raises(evidence.Rejected):
            device.latest()
        for flag in ("live_admission", "task_complete", "host_activation_verified"):
            assert result[flag] is False
        # The forward digest binds the exact observed omitted-default account line.
        account_only = (
            *BASELINE[:3],
            "username homelab_writer password fixture-writer",
            *BASELINE[3:],
        )
        expected = tuple(line for line in account_only if line != bond_vlan.STANZA[2])
        assert result["forward_running_sha256"] == evidence.configuration_hash(expected)


@pytest.mark.parametrize(
    "failure",
    [
        "forward_drift",
        "forward_saved",
        "forward_unknown",
        "forward_membership",
        "before_inverse_config",
        "before_inverse_membership",
        "during_membership",
    ],
)
def test_forward_uncertainty_never_attempts_inverse_or_cleanup(
    private_root: tuple[Path, Path], failure: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        device.failure = failure
        with pytest.raises((evidence.Rejected, OSError)):
            run(device)
        assert guard.pending.exists()
        assert "inverse_intent_send" not in device.events
        assert "removal_intent_send" not in device.events
        assert not (runtime / "bond-vlan-complete.json").exists()


@pytest.mark.parametrize("failure", ["inverse_drift", "inverse_membership"])
def test_inverse_uncertainty_never_attempts_account_removal(
    private_root: tuple[Path, Path], failure: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        device.failure = failure
        with pytest.raises(evidence.Rejected):
            run(device)
        assert "inverse_intent_send" in device.events
        assert "removal_intent_send" not in device.events
        assert guard.pending.exists()


@pytest.mark.parametrize(
    "failure",
    [
        "help_denial",
        "help_unknown",
        "forward_gate",
        "inverse_gate",
        "new_gate",
        "recovery_gate",
        "access",
        "missing_membership",
        "startup",
        "writer_collision",
    ],
)
def test_other_denials_and_partial_inputs_leave_pending_without_retry(
    private_root: tuple[Path, Path], failure: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        device.failure = failure
        with pytest.raises((evidence.Rejected, bond_vlan_account.Rejected)):
            run(device)
        assert guard.pending.exists()
        assert device.events.count("forward_intent_send") <= 1
        assert device.events.count("inverse_intent_send") <= 1
        assert device.events.count("removal_intent_send") <= 1
        assert not (runtime / "bond-vlan-complete.json").exists()


@pytest.mark.parametrize("callback", ["never", "twice"])
def test_leaf_callback_must_be_synchronous_single_use(
    private_root: tuple[Path, Path], callback: str
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        device.leaf_callback = callback
        with pytest.raises(evidence.Rejected):
            run(device)
        assert guard.pending.exists()
        assert "inverse_intent_send" not in device.events
        assert "removal_intent_send" not in device.events


def test_binding_snapshot_is_immutable_during_adapter_observation(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        device.failure = "new_gate"
        preview, binding = preview_and_binding()
        original = dict(binding)
        observe = device.observe

        def mutate_binding() -> dict[str, Any]:
            binding["source_binding_sha256"] = "b" * 64
            return observe()

        with patch.object(device, "observe", side_effect=mutate_binding):
            with pytest.raises(evidence.Rejected):
                cycle.run_cycle(
                    preview,
                    journal.BondVlanLedger(guard),
                    device,
                    device.help,
                    device.forward,
                    device.inverse,
                    device.membership,
                    binding,
                )
        assert json.loads(guard.pending.read_bytes())["binding"] == original


def test_initial_membership_or_binding_failure_sends_no_account_leaf(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = CycleDevice(guard)
        preview, binding = preview_and_binding()
        with patch.object(
            device,
            "membership",
            return_value={
                "responses": {"show vlan 1": AFTER1, "show vlan 132": AFTER132}
            },
        ):
            with pytest.raises(evidence.Rejected):
                cycle.run_cycle(
                    preview,
                    journal.BondVlanLedger(guard),
                    device,
                    device.help,
                    device.forward,
                    device.inverse,
                    device.membership,
                    binding,
                )
        assert not guard.pending.exists()
        assert not any(event.endswith("_send") for event in device.events)
        binding["preview_sha256"] = "b" * 64
        with pytest.raises(evidence.Rejected):
            cycle.run_cycle(
                preview,
                journal.BondVlanLedger(guard),
                device,
                device.help,
                device.forward,
                device.inverse,
                device.membership,
                binding,
            )
        assert not guard.pending.exists()
