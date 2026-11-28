"""Abstract fixed trunk sequence; observations retain the pending operation.

Callers own transport and admission. This runner provides no connection, retry,
inverse, save, traffic acceptance or execution qualification.
"""

from collections.abc import Callable
from dataclasses import asdict
import hashlib
from pathlib import Path
from typing import Any, Protocol

import port_description as evidence
import port_exercise as exercise
import port_exercise_ledger as storage
from trunk_ledger import BINDING_KEYS, TrunkLedger
import trunk_plan
import trunk_step

SOURCE_PATHS = {
    **exercise.SOURCE_PATHS,
    "storage": Path(storage.__file__).resolve(),
    "trunk_plan": Path(trunk_plan.__file__).resolve(),
    "trunk_step": Path(trunk_step.__file__).resolve(),
    "trunk_observation": Path(__file__).with_name("trunk_observation.py"),
    "trunk_ledger": Path(__file__).with_name("trunk_ledger.py"),
    "trunk_writer": Path(__file__).with_name("trunk_writer.py"),
    "trunk_apply": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}


class Writer(Protocol):
    def send(self, index: int, before_send: Callable[[], None]) -> None: ...


def unchanged_sources() -> None:
    exercise.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise evidence.Rejected("trunk sequence source drift")


def source_binding_sha256() -> str:
    """Bind the unchanged runner and its dependencies to their source manifest."""
    unchanged_sources()
    return evidence.digest(SOURCE_SHA256)


def run_sequence(
    baseline: tuple[str, ...],
    preview: trunk_plan.Plan,
    ledger: TrunkLedger,
    writer: Writer,
    observe: Callable[[], dict[str, Any]],
    admit_new_change: Callable[[], None],
    binding: dict[str, str],
) -> dict[str, object]:
    """Begin once and observe all 22 commands; every failure stops the sequence."""
    unchanged_sources()
    binding = dict(storage.hashes(binding, BINDING_KEYS))
    fixed = trunk_plan.build_plan(baseline, baseline)
    if (
        preview != fixed
        or binding["baseline_running_sha256"] != fixed.baseline_sha256
        or binding["baseline_startup_sha256"] != fixed.baseline_sha256
        or binding["source_binding_sha256"] != source_binding_sha256()
        or binding["preview_sha256"] != evidence.digest(asdict(fixed))
        or binding["execution_environment_sha256"] != evidence.EE_DIGEST
    ):
        raise evidence.Rejected("fixed trunk sequence baseline or binding")

    def guard() -> None:
        unchanged_sources()
        ledger.guarded.guard()

    def exact(position: int) -> tuple[dict[str, Any], dict[str, Any]]:
        guard()
        payload = exercise.synchronous(observe())
        guard()
        running, startup = evidence.evidence_config(payload, exercise.PORT)
        diagnostic = exercise.synchronous(
            trunk_step.check_step(baseline, running, startup, position)
        )
        guard()
        return payload, diagnostic

    exact(0)
    guard()
    ledger.begin(binding)
    final: dict[str, Any] = {}

    def send_one(index: int) -> dict[str, Any]:
        calls = 0
        authorized = False
        active = True

        def before_send() -> None:
            nonlocal calls, authorized
            calls += 1
            if not active or calls != 1:
                authorized = False
                raise evidence.Rejected("synchronous single write callback required")
            exact(index - 1)
            exercise.no_result(admit_new_change)
            guard()
            ledger.intent(index)
            guard()
            authorized = True

        guard()
        try:
            exercise.no_result(writer.send, index, before_send)
        finally:
            active = False
        if calls != 1 or not authorized:
            raise evidence.Rejected("write callback not accepted")
        payload, final = exact(index)
        guard()
        ledger.observe(
            index,
            {
                "running_sha256": final["running_sha256"],
                "startup_sha256": final["startup_sha256"],
                "evidence_sha256": evidence.digest(payload),
            },
        )
        guard()
        return final

    for index in range(1, len(trunk_plan.FORWARD_COMMANDS) + 1):
        final = send_one(index)
    return {
        "scope": "fixed_trunk_configuration_sequence_diagnostic",
        "sequence_observed": True,
        "pending_retained": True,
        "source_configuration_diagnostic": final,
        "execution_qualified": False,
        "live_admission": False,
        "task_complete": False,
    }
