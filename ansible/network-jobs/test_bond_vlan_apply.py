"""Unsaved alignment with real durable journals and independent state fixtures."""

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

import bond_vlan
import bond_vlan_account
import bond_vlan_apply as apply
import bond_vlan_ledger as journal
import port_description as evidence
import port_exercise_ledger as storage
from test_bond_vlan_cycle import CycleDevice
from test_bond_vlan_probe import BASELINE, preview_and_binding


class ApplyDevice(CycleDevice):
    def remove_writer(self, before_send: Callable[[], None]) -> None:
        assert bond_vlan.STANZA[2] not in self.running
        assert self.startup == BASELINE
        self._before(before_send, "removal_intent")
        if self.callback == "never":
            return
        self.running = tuple(
            line
            for line in self.running
            if not line.startswith("username homelab_writer ")
        )
        if self.failure == "removal_restores_vlan":
            self.running = BASELINE
        if self.failure == "final_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")
        if self.failure == "removal_unknown":
            raise OSError("unknown removal outcome")


@pytest.fixture
def private_root(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    return tmp_path, runtime


def run(device: ApplyDevice) -> dict[str, object]:
    preview, binding = preview_and_binding()
    return apply.run_apply(
        preview,
        journal.BondVlanLedger(device.guard),
        device,
        device.help,
        device.forward,
        device.membership,
        binding,
    )


def test_success_preserves_forward_state_and_canonical_pending(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        with patch.object(journal.BondVlanLedger, "finish", side_effect=AssertionError):
            result = run(device)
        preview, _ = preview_and_binding()
        assert device.running == preview.expected_running
        assert device.startup == BASELINE
        assert not any("homelab_writer" in line for line in device.running)
        pending = json.loads(guard.pending.read_bytes())
        assert pending["schema"] == 3
        assert pending["mode"] == "apply"
        assert [
            json.loads(path.read_bytes())["phase"]
            for path in sorted(runtime.glob("bond-vlan-phase-*.json"))
        ] == list(journal.PHASES["apply"])
        assert not (runtime / "bond-vlan-complete.json").exists()
        assert [event for event in device.events if event.endswith("_send")] == [
            "bootstrap_intent_send",
            "forward_intent_send",
            "removal_intent_send",
        ]
        assert result["switch_alignment_verified"] is True
        assert result["pending_retained"] is True
        assert result["writer_privilege"] == 0
        for flag in ("live_admission", "task_complete", "host_activation_verified"):
            assert result[flag] is False
        assert result["final_running_sha256"] == evidence.configuration_hash(
            preview.expected_running
        )
        assert result["final_startup_sha256"] == evidence.configuration_hash(BASELINE)
        assert device.latest is not None
        with pytest.raises(evidence.Rejected):
            device.latest()
        assert device.retained is not None
        with pytest.raises(evidence.Rejected):
            device.retained()
    with storage.locked_exercise(parent, runtime) as guard:
        _, binding = preview_and_binding()
        with pytest.raises(storage.Rejected):
            journal.BondVlanLedger(guard).begin("probe", binding)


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
def test_unknown_forward_never_removes_writer(
    private_root: tuple[Path, Path],
    failure: str,
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        device.failure = failure
        with pytest.raises((evidence.Rejected, OSError)):
            run(device)
        assert guard.pending.exists()
        assert "removal_intent_send" not in device.events
        assert not any("inverse" in event for event in device.events)
        assert not list(runtime.glob("*applied_observed*"))


@pytest.mark.parametrize(
    "failure",
    [
        "help_denial",
        "help_unknown",
        "forward_gate",
        "new_gate",
        "recovery_gate",
        "access",
        "missing_membership",
        "startup",
        "writer_collision",
        "removal_restores_vlan",
        "final_drift",
        "removal_unknown",
    ],
)
def test_denials_and_removal_drift_retain_pending_without_retry(
    private_root: tuple[Path, Path],
    failure: str,
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        device.failure = failure
        with pytest.raises((evidence.Rejected, bond_vlan_account.Rejected, OSError)):
            run(device)
        assert guard.pending.exists()
        assert device.events.count("forward_intent_send") <= 1
        assert device.events.count("removal_intent_send") <= 1
        assert not list(runtime.glob("*applied_observed*"))


@pytest.mark.parametrize("callback", ["never", "twice"])
def test_forward_callback_is_synchronous_and_single_use(
    private_root: tuple[Path, Path],
    callback: str,
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        device.leaf_callback = callback
        with pytest.raises(evidence.Rejected):
            run(device)
        assert guard.pending.exists()
        assert "removal_intent_send" not in device.events


def test_binding_snapshot_survives_mutating_observer(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        device.failure = "new_gate"
        preview, binding = preview_and_binding()
        original = dict(binding)
        observe = device.observe

        def mutation() -> dict[str, Any]:
            binding["source_binding_sha256"] = "b" * 64
            return observe()

        with patch.object(device, "observe", side_effect=mutation):
            with pytest.raises(evidence.Rejected):
                apply.run_apply(
                    preview,
                    journal.BondVlanLedger(guard),
                    device,
                    device.help,
                    device.forward,
                    device.membership,
                    binding,
                )
        assert json.loads(guard.pending.read_bytes())["binding"] == original


def test_invalid_binding_sends_no_leaf_or_pending(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        preview, binding = preview_and_binding()
        binding["preview_sha256"] = "b" * 64
        with pytest.raises(evidence.Rejected):
            apply.run_apply(
                preview,
                journal.BondVlanLedger(guard),
                device,
                device.help,
                device.forward,
                device.membership,
                binding,
            )
        assert not guard.pending.exists()
        assert not device.events


@pytest.mark.parametrize("callback", ["never", "twice"])
def test_removal_callback_cannot_bypass_durable_single_use(
    private_root: tuple[Path, Path],
    callback: str,
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        removal = device.remove_writer

        def invalid_removal(before_send: Callable[[], None]) -> None:
            device.callback = callback
            removal(before_send)

        with patch.object(device, "remove_writer", side_effect=invalid_removal):
            with pytest.raises(evidence.Rejected):
                run(device)
        assert "forward_intent_send" in device.events
        assert guard.pending.exists()
        assert not list(runtime.glob("*applied_observed*"))


def test_pending_drift_during_forward_prevents_cleanup(
    private_root: tuple[Path, Path],
) -> None:
    parent, runtime = private_root
    with storage.locked_exercise(parent, runtime) as guard:
        device = ApplyDevice(guard)
        forward = device.forward

        def drift(before_send: Callable[[], None]) -> None:
            forward(before_send)
            guard.pending.write_bytes(guard.pending.read_bytes() + b" ")

        with patch.object(device, "forward", side_effect=drift):
            with pytest.raises(storage.Rejected):
                run(device)
        assert guard.pending.exists()
        assert "removal_intent_send" not in device.events
