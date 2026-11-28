"""Fixed standby VLAN journal under the existing persistence lock.

Admission and configuration acceptance belong to the caller. No resume, recovery,
retry, automatic inverse, transport, or pending-reset operation is provided.
"""

import os
from pathlib import Path
import re

import port_exercise_ledger as storage

Rejected = storage.Rejected
Uncertain = storage.Uncertain
PHASES = {
    "probe": (
        "bootstrap_intent",
        "bootstrap_observed",
        "help_observed",
        "removal_intent",
        "final_observed",
    ),
    "cycle": (
        "bootstrap_intent",
        "bootstrap_observed",
        "help_observed",
        "forward_intent",
        "forward_observed",
        "inverse_intent",
        "inverse_observed",
        "removal_intent",
        "final_observed",
    ),
    "apply": (
        "bootstrap_intent",
        "bootstrap_observed",
        "help_observed",
        "forward_intent",
        "forward_observed",
        "removal_intent",
        "applied_observed",
    ),
}
BINDING_KEYS = frozenset(
    (
        "baseline_running_sha256",
        "baseline_startup_sha256",
        "source_binding_sha256",
        "execution_environment_sha256",
        "preview_sha256",
        "native_recovery_proof_sha256",
    )
)
FIXED = {
    "schema": 3,
    "operation": "standby_vlan",
    "host": "192.168.0.251",
    "writer": "homelab_writer",
    "port": "1/2/6",
}


def _hash(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise Rejected("digest binding shape")


class BondVlanLedger:
    def __init__(self, guarded: storage.ExerciseLedger):
        self.guarded = guarded
        self._data: dict[str, object] | None = None
        self._records: list[Path] = []

    def _guard(self) -> None:
        self.guarded.guard()
        if self._data is None:
            raise Rejected("no active VLAN operation")
        if storage.canonical(self._data) != self.guarded.files[self.guarded.pending][0]:
            raise Uncertain("pending binding drift")
        expected = {path.name for path in self._records}
        names = {
            p.name
            for p in self.guarded.runtime.iterdir()
            if p.name.startswith("bond-vlan-")
        }
        if names != expected:
            raise Uncertain("unexpected VLAN journal records")

    def begin(self, mode: str, binding: dict[str, str]) -> None:
        self.guarded.guard()
        if os.path.lexists(self.guarded.pending) or self._data is not None:
            raise Uncertain("pending operation blocks VLAN operation")
        if mode not in PHASES or set(binding) != BINDING_KEYS:
            raise Rejected("fixed mode or binding shape")
        for value in binding.values():
            _hash(value)
        if binding["baseline_running_sha256"] != binding["baseline_startup_sha256"]:
            raise Rejected("baseline is not stable")
        if any(p.name.startswith("bond-vlan-") for p in self.guarded.runtime.iterdir()):
            raise Rejected("VLAN runtime already contains journal records")
        data: dict[str, object] = {
            **FIXED,
            "mode": mode,
            "binding": dict(binding),
            "runtime": str(self.guarded.runtime),
        }
        data["operation_id"] = storage.digest(storage.canonical(data))
        try:
            storage.exclusive_write(self.guarded.pending, storage.canonical(data))
            self._data = self.guarded.remember(self.guarded.pending)
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("VLAN begin durability uncertain") from error

    def append_phase(self, phase: str, evidence_sha256: str) -> None:
        self._guard()
        assert self._data is not None
        phases = PHASES[str(self._data["mode"])]
        if len(self._records) == len(phases) or phase != phases[len(self._records)]:
            raise Rejected("VLAN phase out of order")
        _hash(evidence_sha256)
        index = len(self._records) + 1
        previous = self._records[-1] if self._records else self.guarded.pending
        data = {
            "operation_id": self._data["operation_id"],
            "phase": phase,
            "index": index,
            "prev_digest": storage.digest(self.guarded.files[previous][0]),
            "evidence_sha256": evidence_sha256,
        }
        path = self.guarded.runtime / f"bond-vlan-phase-{index:02d}-{phase}.json"
        try:
            storage.exclusive_write(path, storage.canonical(data))
            self.guarded.remember(path)
            self._records.append(path)
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("VLAN phase durability uncertain") from error

    def finish(self) -> None:
        self._guard()
        assert self._data is not None
        mode = str(self._data["mode"])
        if mode == "apply" or len(self._records) != len(PHASES[mode]):
            raise Rejected("VLAN operation cannot finish")
        raw = self.guarded.files[self.guarded.pending][0]
        receipt = self.guarded.runtime / "bond-vlan-complete.json"
        data = {
            "operation_id": self._data["operation_id"],
            "status": "complete",
            "final_digest": storage.digest(self.guarded.files[self._records[-1]][0]),
        }
        try:
            storage.exclusive_write(receipt, storage.canonical(data))
            self.guarded.remember(receipt)
            self.guarded.guard()
            try:
                self.guarded.pending.unlink()
                storage.sync_directory(self.guarded.path)
            except (OSError, KeyboardInterrupt):
                if not os.path.lexists(self.guarded.pending):
                    storage.exclusive_write(self.guarded.pending, raw)
                raise
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("VLAN finish durability uncertain") from error
        self.guarded.files.pop(self.guarded.pending)
        self._data = None
