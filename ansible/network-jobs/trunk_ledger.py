"""Offline per-command trunk journal under the adopted persistence lock.

An INTENT must be durable before a caller could send its command. An unresolved
INTENT is ambiguous and cannot authorize a resend. Observation hashes identify
caller-owned evidence; they establish neither switch success nor configuration
acceptance. Even all 22 observations leave the operation pending. No transport,
retry, inverse, persistence, acceptance, or pending-clear operation exists here.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import port_exercise_ledger as storage
import trunk_plan as plan

Rejected = storage.Rejected
Uncertain = storage.Uncertain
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
EVIDENCE_KEYS = frozenset(("running_sha256", "startup_sha256", "evidence_sha256"))
FIXED = {
    "schema": 4,
    "operation": "fixed_vlan_trunk",
    "host": "192.168.0.251",
    "model": plan.MODEL,
    "release": plan.RELEASE,
    "vlans": [list(vlan) for vlan in plan.TARGET_VLANS],
    "ports": list(plan.PORTS),
    "commands": list(plan.FORWARD_COMMANDS),
}


@dataclass(frozen=True)
class Inspection:
    """Sequence position only; never admission or runtime acceptance."""

    observed_commands: int
    next_command: tuple[int, str] | None
    unresolved_intent: tuple[int, str] | None


def _binding(binding: dict[str, str]) -> dict[str, str]:
    checked = storage.hashes(binding, BINDING_KEYS)
    if any(
        checked[key] != plan.BASELINE_SHA256
        for key in ("baseline_running_sha256", "baseline_startup_sha256")
    ):
        raise Rejected("fixed trunk baseline drift")
    return dict(checked)


class TrunkLedger:
    def __init__(self, guarded: storage.ExerciseLedger):
        self.guarded = guarded
        self._data: dict[str, object] | None = None
        self._records: list[Path] = []

    def _names(self) -> set[str]:
        return {
            path.name
            for path in self.guarded.runtime.iterdir()
            if path.name.startswith("trunk-")
        }

    def _guard(self) -> None:
        try:
            self.guarded.guard()
            if self._data is None:
                raise Rejected("no active trunk operation")
            if storage.canonical(self._data) != self.guarded.files[
                self.guarded.pending
            ][0] or self._names() != {path.name for path in self._records}:
                self.guarded.failed = True
                raise Uncertain("trunk journal drift")
        except OSError as error:
            self.guarded.failed = True
            raise Uncertain("trunk filesystem drift") from error

    def begin(self, binding: dict[str, str]) -> None:
        self.guarded.guard()
        if os.path.lexists(self.guarded.pending) or self._data is not None:
            raise Uncertain("pending operation blocks trunk operation")
        checked = _binding(binding)
        if self._names():
            raise Rejected("trunk runtime already contains journal records")
        data: dict[str, object] = {
            **FIXED,
            "binding": checked,
            "runtime": str(self.guarded.runtime),
        }
        data["operation_id"] = storage.digest(storage.canonical(data))
        try:
            storage.exclusive_write(self.guarded.pending, storage.canonical(data))
            self._data = self.guarded.remember(self.guarded.pending)
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("trunk begin durability uncertain") from error

    def _path(self, sequence: int) -> Path:
        index = (sequence + 1) // 2
        phase = "intent" if sequence % 2 else "observed"
        return self.guarded.runtime / f"trunk-command-{index:02d}-{phase}.json"

    def _read_chain(self) -> None:
        assert self._data is not None
        names = self._names()
        records: list[Path] = []
        previous = storage.digest(self.guarded.files[self.guarded.pending][0])
        for sequence in range(1, 2 * len(plan.FORWARD_COMMANDS) + 1):
            path = self._path(sequence)
            if path.name not in names:
                break
            record = self.guarded.remember(path)
            index = (sequence + 1) // 2
            phase = "intent" if sequence % 2 else "observed"
            expected = {
                "operation_id": self._data["operation_id"],
                "sequence": sequence,
                "index": index,
                "phase": phase,
                "command": plan.FORWARD_COMMANDS[index - 1],
                "prev_digest": previous,
                "evidence": record.get("evidence"),
            }
            if (
                record != expected
                or type(record.get("index")) is not int
                or type(record.get("sequence")) is not int
            ):
                raise Rejected("trunk command chain binding")
            if phase == "intent":
                if record["evidence"] != {}:
                    raise Rejected("trunk intent evidence")
            else:
                storage.hashes(record["evidence"], EVIDENCE_KEYS)
            records.append(path)
            previous = storage.digest(self.guarded.files[path][0])
        if names != {path.name for path in records}:
            raise Rejected("trunk chain order or unexpected record")
        self._records = records

    def _sync_recovered(self) -> None:
        for path in (self.guarded.pending, *self._records):
            self._guard()
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                info = os.fstat(fd)
                storage.private_file(info)
                if storage.identity(info) != self.guarded.files[path][1]:
                    raise Uncertain("recovered trunk inode changed")
                os.fsync(fd)
            finally:
                os.close(fd)
            self._guard()
        for path in (self.guarded.runtime, self.guarded.path, self.guarded.parent):
            self._guard()
            storage.sync_directory(path)
            self._guard()

    def load(self, binding: dict[str, str]) -> Inspection:
        """Inspect the original runtime; ambiguous INTENT never becomes sendable."""
        self.guarded.guard()
        if self._data is not None:
            raise Rejected("trunk operation already loaded")
        checked = _binding(binding)
        try:
            data = self.guarded.remember(self.guarded.pending)
            required = set(FIXED) | {"binding", "runtime", "operation_id"}
            if (
                set(data) != required
                or type(data["schema"]) is not int
                or storage.canonical({key: data[key] for key in FIXED})
                != storage.canonical(FIXED)
                or data["runtime"] != str(self.guarded.runtime)
                or storage.hashes(data["binding"], BINDING_KEYS) != checked
            ):
                raise Rejected("pending trunk identity or binding")
            initial = {
                key: value for key, value in data.items() if key != "operation_id"
            }
            if data["operation_id"] != storage.digest(storage.canonical(initial)):
                raise Rejected("pending trunk digest")
            self._data = data
            self._read_chain()
            self._sync_recovered()
            return self.inspect()
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("pending trunk requires recovery") from error

    def inspect(self) -> Inspection:
        self._guard()
        observed = len(self._records) // 2
        command = (
            (observed + 1, plan.FORWARD_COMMANDS[observed])
            if observed < len(plan.FORWARD_COMMANDS)
            else None
        )
        ambiguous = len(self._records) % 2 == 1
        return Inspection(
            observed, None if ambiguous else command, command if ambiguous else None
        )

    def _append(self, index: int, phase: str, evidence: dict[str, str]) -> None:
        self._guard()
        sequence = len(self._records) + 1
        if (
            type(index) is not int
            or index != (sequence + 1) // 2
            or index > len(plan.FORWARD_COMMANDS)
            or phase != ("intent" if sequence % 2 else "observed")
        ):
            raise Rejected("trunk command out of order or unresolved intent")
        assert self._data is not None
        previous = self._records[-1] if self._records else self.guarded.pending
        record = {
            "operation_id": self._data["operation_id"],
            "sequence": sequence,
            "index": index,
            "phase": phase,
            "command": plan.FORWARD_COMMANDS[index - 1],
            "prev_digest": storage.digest(self.guarded.files[previous][0]),
            "evidence": dict(evidence),
        }
        path = self._path(sequence)
        try:
            storage.exclusive_write(path, storage.canonical(record))
            self.guarded.remember(path)
            self._records.append(path)
        except (OSError, Rejected, KeyboardInterrupt) as error:
            self.guarded.failed = True
            raise Uncertain("trunk command durability uncertain") from error

    def intent(self, index: int) -> None:
        self._append(index, "intent", {})

    def observe(self, index: int, evidence: dict[str, str]) -> None:
        self._append(index, "observed", storage.hashes(evidence, EVIDENCE_KEYS))
