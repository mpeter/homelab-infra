"""Fixed help-only probe with independently observed account-only changes.

The read-only 1/1/47 collector anchors full configuration evidence, independently
of VLAN target 1/2/6. This probe neither executes a VLAN leaf nor proves membership.
Admission, source binding and native recovery qualification belong to the caller.
"""

from collections.abc import Callable
from dataclasses import asdict
import re
from typing import Any, Literal

import bond_vlan
import bond_vlan_account
from bond_vlan_ledger import BondVlanLedger
import port_description as evidence
import port_exercise as exercise

HELP = {
    leaf: "  ethernet   Ethernet port\n  to         To an end range\n  <cr>"
    for leaf in ("no untagged ethernet 1/2/6", "untagged ethernet 1/2/6")
}


def run_probe(
    preview: bond_vlan.Preview,
    ledger: BondVlanLedger,
    adapter: exercise.Adapter,
    inspect_help: Callable[[], dict[str, str]],
    binding: dict[str, str],
    *,
    writer_privilege: Literal[0, 4] = 4,
) -> dict[str, object]:
    """Run one successful probe only; errors leave pending with no auto-cleanup."""
    binding = dict(binding)
    if type(writer_privilege) is not int or writer_privilege not in (0, 4):
        raise evidence.Rejected("fixed writer privilege required")
    baseline = preview.before_running
    bond_vlan.classify_configuration(preview, baseline, preview.before_startup)
    if (
        baseline != preview.before_startup
        or evidence.configuration("\n".join(baseline)) != baseline
        or any(
            re.match(r"username homelab_writer\b", line.lstrip()) for line in baseline
        )
        or binding.get("baseline_running_sha256")
        != evidence.configuration_hash(baseline)
        or binding.get("baseline_startup_sha256")
        != evidence.configuration_hash(baseline)
        or binding.get("preview_sha256") != evidence.digest(asdict(preview))
        or binding.get("execution_environment_sha256") != evidence.EE_DIGEST
    ):
        raise evidence.Rejected("fixed probe baseline or binding")
    audit = [
        line
        for line in baseline
        if re.match(r"username homelab_audit\b", line.lstrip())
    ]
    if len(audit) != 1 or not re.fullmatch(
        r"username homelab_audit privilege 5 password \S[^\r\n]*", audit[0]
    ):
        raise evidence.Rejected("persisted audit identity required")

    def observe() -> tuple[tuple[str, ...], tuple[str, ...], dict[str, Any]]:
        ledger.guarded.guard()
        payload = exercise.synchronous(adapter.observe())
        ledger.guarded.guard()
        running, startup = evidence.evidence_config(payload, exercise.PORT)
        return running, startup, payload

    def exact(expected: tuple[str, ...]) -> dict[str, Any]:
        running, startup, payload = observe()
        if running != expected or startup != baseline:
            raise evidence.Rejected("fresh account-only configuration differs")
        return payload

    exact(baseline)
    ledger.begin("probe", binding)

    def write(
        phase: str,
        method: Callable[[Callable[[], None]], None],
        expected: tuple[str, ...],
        gate: Callable[[], None],
    ) -> None:
        exact(expected)
        exercise.no_result(gate)
        calls = 0
        authorized = False
        active = True

        def before_send() -> None:
            nonlocal calls, authorized
            calls += 1
            if not active or calls != 1:
                authorized = False
                raise evidence.Rejected("synchronous single write callback required")
            payload = exact(expected)
            exercise.no_result(gate)
            ledger.guarded.guard()
            ledger.append_phase(phase, evidence.digest(payload))
            ledger.guarded.guard()
            authorized = True

        try:
            exercise.no_result(method, before_send)
        finally:
            active = False
        if calls != 1 or not authorized:
            raise evidence.Rejected("write callback not accepted")

    write("bootstrap_intent", adapter.create_writer, baseline, adapter.admit_new_change)
    account_only, startup, payload = observe()
    if writer_privilege == 0:
        bond_vlan_account.writer_state(baseline, account_only)
    else:
        exercise.writer_state(baseline, account_only)
    if startup != baseline:
        raise evidence.Rejected("writer bootstrap changed startup")
    ledger.append_phase("bootstrap_observed", evidence.digest(payload))

    exact(account_only)
    exercise.no_result(adapter.admit_new_change)
    ledger.guarded.guard()
    help_evidence = exercise.synchronous(inspect_help())
    ledger.guarded.guard()
    if help_evidence != HELP:
        raise evidence.Rejected("fixed help evidence differs")
    payload = exact(account_only)
    ledger.append_phase(
        "help_observed",
        evidence.digest({"help": help_evidence, "observation": payload}),
    )

    write("removal_intent", adapter.remove_writer, account_only, adapter.admit_recovery)
    final_payload = exact(baseline)
    exercise.no_result(adapter.verify_access)
    ledger.guarded.guard()
    ledger.append_phase("final_observed", evidence.digest(final_payload))
    ledger.finish()
    return {
        "scope": "help_only_configuration_probe",
        "probe_passed": True,
        "writer_privilege": writer_privilege,
        "collector_anchor": exercise.PORT,
        "vlan_target": bond_vlan.PORT,
        "final_running_sha256": evidence.configuration_hash(baseline),
        "final_startup_sha256": evidence.configuration_hash(baseline),
        "live_admission": False,
        "task_complete": False,
        "default_vlan_membership_verified": False,
        "observed_serialization_verified": False,
    }
