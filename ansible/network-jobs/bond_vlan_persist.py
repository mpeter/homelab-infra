"""Accept and persist one fully observed unsaved standby VLAN apply.

The caller owns the canonical root, pinned transport, source qualification,
recovery and host acceptance. This continuation never starts or retries a change.
"""

from collections.abc import Callable
from dataclasses import asdict
import os
from typing import Any

import bond_vlan
import bond_vlan_ledger as journal
import bond_vlan_membership
import port_description as evidence
import port_exercise as exercise
import port_exercise_ledger as storage

INTENT = "bond-vlan-persist-intent.json"
RECEIPT = "bond-vlan-persist-accepted.json"


def run_persist(
    preview: bond_vlan.Preview,
    guard: storage.ExerciseLedger,
    observe_configuration: Callable[[], dict[str, Any]],
    observe_membership: Callable[[], dict[str, object]],
    accept_host: Callable[[], dict[str, object]],
    write_memory: Callable[[Callable[[], None]], None],
    binding: dict[str, str],
    current_source_binding_sha256: Callable[[], str],
) -> dict[str, object]:
    """Persist once after fresh acceptance; any ambiguity retains the blocker.

    Open the existing lock with the pending operation's original runtime. The
    write adapter must call before_send synchronously once immediately before
    its sole write-memory send. Host acceptance returns accepted=True with the
    caller's evidence. Physical failover acceptance remains a separate task.
    """
    checked = dict(storage.hashes(binding, journal.BINDING_KEYS))
    if (
        checked["baseline_running_sha256"]
        != evidence.configuration_hash(preview.before_running)
        or checked["baseline_startup_sha256"]
        != evidence.configuration_hash(preview.before_startup)
        or preview.before_running != preview.before_startup
        or checked["preview_sha256"] != evidence.digest(asdict(preview))
        or checked["execution_environment_sha256"] != evidence.EE_DIGEST
    ):
        raise storage.Rejected("fixed persistence preview binding")
    bond_vlan.classify_configuration(
        preview, preview.expected_running, preview.before_startup
    )
    guard.guard()
    data = guard.remember(guard.pending)
    initial = {key: value for key, value in data.items() if key != "operation_id"}
    if (
        set(data) != set(journal.FIXED) | {"mode", "binding", "runtime", "operation_id"}
        or type(data["schema"]) is not int
        or any(data[key] != value for key, value in journal.FIXED.items())
        or data["mode"] != "apply"
        or storage.hashes(data["binding"], journal.BINDING_KEYS) != checked
        or data["runtime"] != str(guard.runtime)
        or data["operation_id"] != storage.digest(storage.canonical(initial))
    ):
        raise storage.Rejected("pending fixed apply binding")
    records = [
        guard.runtime / f"bond-vlan-phase-{index:02d}-{phase}.json"
        for index, phase in enumerate(journal.PHASES["apply"], 1)
    ]
    names = {path.name for path in records}
    previous = storage.digest(guard.files[guard.pending][0])
    for index, (path, phase) in enumerate(
        zip(records, journal.PHASES["apply"], strict=True), 1
    ):
        record = guard.remember(path)
        if (
            set(record)
            != {"operation_id", "phase", "index", "prev_digest", "evidence_sha256"}
            or type(record["index"]) is not int
            or record["index"] != index
            or record["phase"] != phase
            or record["operation_id"] != data["operation_id"]
            or record["prev_digest"] != previous
        ):
            raise storage.Rejected("pending fixed apply chain")
        storage.hashes(
            {"evidence_sha256": record["evidence_sha256"]},
            frozenset(("evidence_sha256",)),
        )
        previous = storage.digest(guard.files[path][0])

    def qualified() -> None:
        guard.guard()
        if {
            p.name for p in guard.runtime.iterdir() if p.name.startswith("bond-vlan-")
        } != names:
            raise storage.Uncertain("unexpected VLAN continuation records")
        source = exercise.synchronous(current_source_binding_sha256())
        guard.guard()
        if source != checked["source_binding_sha256"]:
            raise storage.Rejected("current source binding differs")

    def exact(startup_expected: tuple[str, ...]) -> dict[str, object]:
        def configuration() -> dict[str, Any]:
            qualified()
            payload: dict[str, Any] = exercise.synchronous(observe_configuration())
            qualified()
            running, startup = evidence.evidence_config(payload, exercise.PORT)
            if running != preview.expected_running or startup != startup_expected:
                raise storage.Rejected("fresh persistence configuration differs")
            return payload

        before = configuration()
        qualified()
        membership = exercise.synchronous(observe_membership())
        qualified()
        if not isinstance(membership, dict) or not isinstance(
            membership.get("responses"), dict
        ):
            raise storage.Rejected("fixed membership evidence required")
        bodies = membership["responses"]
        if set(bodies) != {"show vlan 1", "show vlan 132"} or any(
            not isinstance(body, str) for body in bodies.values()
        ):
            raise storage.Rejected("fixed membership response shape")
        result = bond_vlan_membership.check_membership(
            bodies["show vlan 1"], bodies["show vlan 132"], phase="after"
        )
        if result["accepted"] is not True:
            raise storage.Rejected("fresh persistence membership differs")
        after = configuration()
        return {
            "configuration_before": before,
            "membership": membership,
            "configuration_after": after,
        }

    def host() -> dict[str, object]:
        qualified()
        accepted = exercise.synchronous(accept_host())
        qualified()
        if not isinstance(accepted, dict) or accepted.get("accepted") is not True:
            raise storage.Rejected("host acceptance required")
        return accepted

    def durable(name: str, payload: dict[str, object]) -> None:
        qualified()
        path = guard.runtime / name
        try:
            storage.exclusive_write(path, storage.canonical(payload))
            guard.remember(path)
            names.add(name)
            qualified()
        except (OSError, storage.Rejected, KeyboardInterrupt) as error:
            guard.failed = True
            raise storage.Uncertain("VLAN persistence durability uncertain") from error

    qualified()
    exact(preview.before_startup)
    host()
    calls = 0
    authorized = False
    active = True

    def before_send() -> None:
        nonlocal calls, authorized
        calls += 1
        if not active or calls != 1:
            authorized = False
            raise storage.Rejected("synchronous single persistence callback required")
        accepted = host()
        observed = exact(preview.before_startup)
        durable(
            INTENT,
            {
                "operation_id": data["operation_id"],
                "phase": "persist_intent",
                "prev_digest": previous,
                "evidence_sha256": evidence.digest(observed),
                "host_acceptance_sha256": evidence.digest(accepted),
            },
        )
        authorized = True

    try:
        exercise.no_result(write_memory, before_send)
    finally:
        active = False
    if calls != 1 or not authorized:
        raise storage.Rejected("persistence callback not accepted")
    final = exact(preview.expected_running)
    accepted = host()
    # The host callback also operates inside the observation boundary.
    final = exact(preview.expected_running)
    result: dict[str, object] = {
        "operation_id": data["operation_id"],
        "status": "persistence_accepted",
        "persistence_verified": True,
        "host_activation_verified": True,
        "task_complete": False,
        "final_running_sha256": evidence.configuration_hash(preview.expected_running),
        "final_startup_sha256": evidence.configuration_hash(preview.expected_running),
        "final_evidence_sha256": evidence.digest(final),
        "host_acceptance_sha256": evidence.digest(accepted),
        "prev_digest": storage.digest(guard.files[guard.runtime / INTENT][0]),
    }
    durable(RECEIPT, result)
    raw = guard.files[guard.pending][0]
    qualified()
    try:
        try:
            guard.pending.unlink()
            storage.sync_directory(guard.path)
        except (OSError, KeyboardInterrupt):
            if not os.path.lexists(guard.pending):
                storage.exclusive_write(guard.pending, raw)
            raise
    except (OSError, storage.Rejected, KeyboardInterrupt) as error:
        guard.failed = True
        raise storage.Uncertain("VLAN persistence completion uncertain") from error
    guard.files.pop(guard.pending)
    return {**result, "pending_retained": False}
