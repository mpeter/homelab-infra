"""Persistence continuation with real apply chains and independently saved state."""

from collections.abc import Callable
import json
from pathlib import Path
from unittest.mock import patch

import pytest

import bond_vlan_persist as persist
import port_exercise_ledger as storage
from test_bond_vlan_apply import ApplyDevice, run as apply
from test_bond_vlan_probe import preview_and_binding


class PersistDevice(ApplyDevice):
    def __init__(self, guard: storage.ExerciseLedger):
        super().__init__(guard)
        self.persist_failure = ""
        self.host_calls = 0
        self.saved_callback: Callable[[], None] | None = None

    def host(self) -> dict[str, object]:
        self.host_calls += 1
        if self.persist_failure == "host_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")
        return {"accepted": self.persist_failure != "host", "receipt": "host-fixture"}

    def save(self, before_send: Callable[[], None]) -> None:
        self.saved_callback = before_send
        if self.persist_failure == "never":
            return
        before_send()
        intent = json.loads((self.guard.runtime / persist.INTENT).read_bytes())
        assert intent["phase"] == "persist_intent"
        assert self.guard.pending.exists()
        self.events.append("save")
        if self.persist_failure == "twice":
            with pytest.raises(storage.Rejected):
                before_send()
        if self.persist_failure == "unknown":
            raise OSError("unknown save outcome")
        if self.persist_failure != "unsaved":
            self.startup = self.running
        if self.persist_failure == "after_drift":
            self.running = (*self.running[:-1], "hostname drift", "end")


def run(device: PersistDevice) -> dict[str, object]:
    preview, binding = preview_and_binding()
    return persist.run_persist(
        preview,
        device.guard,
        device.observe,
        device.membership,
        device.host,
        device.save,
        binding,
        lambda: (
            "b" * 64
            if device.persist_failure == "source"
            else binding["source_binding_sha256"]
        ),
    )


@pytest.fixture
def prepared(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    with storage.locked_exercise(tmp_path, runtime) as guard:
        apply(ApplyDevice(guard))
    return tmp_path, runtime


def device_for(guard: storage.ExerciseLedger) -> PersistDevice:
    device = PersistDevice(guard)
    device.running = preview_and_binding()[0].expected_running
    return device


def test_reopened_canonical_operation_saves_once_then_receipts_before_clear(
    prepared: tuple[Path, Path],
) -> None:
    parent, runtime = prepared
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        original_pending = json.loads(guard.pending.read_bytes())
        original_unlink = Path.unlink

        def unlink(path: Path, missing_ok: bool = False) -> None:
            receipt = json.loads((runtime / persist.RECEIPT).read_bytes())
            assert receipt["operation_id"] == original_pending["operation_id"]
            assert receipt["persistence_verified"] is True
            assert device.startup == device.running
            original_unlink(path, missing_ok=missing_ok)

        with patch.object(Path, "unlink", unlink):
            result = run(device)
        assert device.events.count("save") == 1
        assert result["task_complete"] is False
        assert result["pending_retained"] is False
        assert not guard.pending.exists()
        assert device.saved_callback is not None
        with pytest.raises(storage.Rejected):
            device.saved_callback()


@pytest.mark.parametrize(
    "failure",
    [
        "source",
        "host",
        "host_drift",
        "unknown",
        "unsaved",
        "after_drift",
        "never",
        "twice",
    ],
)
def test_failures_preserve_pending_without_receipt_or_retry(
    prepared: tuple[Path, Path], failure: str
) -> None:
    parent, runtime = prepared
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        device.persist_failure = failure
        with pytest.raises((storage.Rejected, OSError)):
            run(device)
        assert guard.pending.exists()
        assert not (runtime / persist.RECEIPT).exists()
        assert device.events.count("save") <= 1
        if failure in {"source", "host", "host_drift", "never"}:
            assert "save" not in device.events
        device.persist_failure = ""
        if (runtime / persist.INTENT).exists():
            with pytest.raises(storage.Rejected):
                run(device)
            assert device.events.count("save") <= 1


@pytest.mark.parametrize(
    "drift", ["startup", "running", "membership", "binding", "mode", "extra", "chain"]
)
def test_stale_or_different_operation_cannot_send(
    prepared: tuple[Path, Path], drift: str
) -> None:
    parent, runtime = prepared
    pending = parent / "brocade-persistence-ledger" / "pending.json"
    if drift in {"binding", "mode"}:
        data = storage.decode(pending.read_bytes())
        if drift == "binding":
            assert isinstance(data["binding"], dict)
            data["binding"]["source_binding_sha256"] = "c" * 64
        else:
            data["mode"] = "cycle"
        pending.write_bytes(storage.canonical(data))
    elif drift == "extra":
        storage.exclusive_write(runtime / persist.INTENT, b"partial")
    elif drift == "chain":
        path = runtime / "bond-vlan-phase-07-applied_observed.json"
        data = storage.decode(path.read_bytes())
        data["prev_digest"] = "c" * 64
        path.write_bytes(storage.canonical(data))
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        if drift == "startup":
            device.startup = device.running
        elif drift == "running":
            device.running = (*device.running[:-1], "hostname drift", "end")
        elif drift == "membership":
            device.failure = "forward_membership"
        with pytest.raises(storage.Rejected):
            run(device)
        assert "save" not in device.events
        assert guard.pending.exists()


@pytest.mark.parametrize("stage", ["intent", "receipt", "unlink"])
def test_durability_uncertainty_retains_exact_pending(
    prepared: tuple[Path, Path], stage: str
) -> None:
    parent, runtime = prepared
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        raw = guard.pending.read_bytes()
        original_write = storage.exclusive_write
        original_sync = storage.sync_directory

        def write(path: Path, payload: bytes) -> None:
            if (
                path.name == (persist.INTENT if stage == "intent" else persist.RECEIPT)
                and stage != "unlink"
            ):
                raise OSError("injected durability failure")
            original_write(path, payload)

        def sync(path: Path) -> None:
            if stage == "unlink" and path == guard.path and not guard.pending.exists():
                raise OSError("injected directory durability failure")
            original_sync(path)

        with (
            patch.object(storage, "exclusive_write", write),
            patch.object(storage, "sync_directory", sync),
        ):
            with pytest.raises(storage.Uncertain):
                run(device)
        assert guard.pending.read_bytes() == raw
        assert guard.failed
        assert device.events.count("save") == (0 if stage == "intent" else 1)


def test_membership_window_drift_prevents_save(prepared: tuple[Path, Path]) -> None:
    parent, runtime = prepared
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        original = device.membership

        def drift() -> dict[str, object]:
            result = original()
            device.running = (*device.running[:-1], "hostname drift", "end")
            return result

        with patch.object(device, "membership", drift):
            with pytest.raises(storage.Rejected):
                run(device)
        assert "save" not in device.events
        assert guard.pending.exists()
        assert not (runtime / persist.INTENT).exists()


def test_source_drift_immediately_before_send_blocks_intent(
    prepared: tuple[Path, Path],
) -> None:
    parent, runtime = prepared
    with storage.locked_exercise(parent, runtime) as guard:
        device = device_for(guard)
        original = device.save

        def drift(callback: Callable[[], None]) -> None:
            device.persist_failure = "source"
            original(callback)

        with patch.object(device, "save", drift):
            with pytest.raises(storage.Rejected):
                run(device)
        assert "save" not in device.events
        assert guard.pending.exists()
        assert not (runtime / persist.INTENT).exists()
