"""One fixed unsaved VLAN cycle; unknown state never triggers an automatic inverse.

The caller owns transport, source/recovery qualification and admission. The
read-only 1/1/47 collector supplies whole configuration evidence independently of
the VLAN 1/132 membership observer. No host activation or save is provided.
"""

from collections.abc import Callable
from dataclasses import asdict
import re
from typing import Any

import bond_vlan
import bond_vlan_account
from bond_vlan_ledger import BondVlanLedger
import bond_vlan_membership
from bond_vlan_probe import HELP
import port_description as evidence
import port_exercise as exercise


def run_cycle(
    preview: bond_vlan.Preview,
    ledger: BondVlanLedger,
    adapter: exercise.Adapter,
    inspect_help: Callable[[], dict[str, str]],
    forward: Callable[[Callable[[], None]], None],
    inverse: Callable[[Callable[[], None]], None],
    observe_membership: Callable[[], dict[str, object]],
    binding: dict[str, str],
) -> dict[str, object]:
    """Run the fixed successful path only; errors preserve the pending operation."""
    binding = dict(binding)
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
        raise evidence.Rejected("fixed cycle baseline or binding")
    audit = [
        line
        for line in baseline
        if re.match(r"username homelab_audit\b", line.lstrip())
    ]
    if len(audit) != 1 or not re.fullmatch(
        r"username homelab_audit privilege 5 password \S[^\r\n]*", audit[0]
    ):
        raise evidence.Rejected("persisted audit identity required")

    def observe() -> tuple[tuple[str, ...], dict[str, Any]]:
        ledger.guarded.guard()
        payload = exercise.synchronous(adapter.observe())
        ledger.guarded.guard()
        running, startup = evidence.evidence_config(payload, exercise.PORT)
        if startup != baseline:
            raise evidence.Rejected("original startup anchor changed")
        return running, payload

    def exact(expected: tuple[str, ...], phase: str) -> dict[str, object]:
        running, before = observe()
        if running != expected:
            raise evidence.Rejected("fresh whole configuration differs")
        ledger.guarded.guard()
        membership = exercise.synchronous(observe_membership())
        ledger.guarded.guard()
        if not isinstance(membership, dict) or not isinstance(
            membership.get("responses"), dict
        ):
            raise evidence.Rejected("fixed membership evidence required")
        bodies = membership["responses"]
        if set(bodies) != {"show vlan 1", "show vlan 132"} or any(
            not isinstance(body, str) for body in bodies.values()
        ):
            raise evidence.Rejected("fixed membership response shape")
        result = bond_vlan_membership.check_membership(
            bodies["show vlan 1"], bodies["show vlan 132"], phase=phase
        )
        if result["accepted"] is not True:
            raise evidence.Rejected("fresh whole membership differs")
        running, after = observe()
        if running != expected:
            raise evidence.Rejected(
                "configuration changed during membership observation"
            )
        return {
            "configuration_before": before,
            "membership": membership,
            "configuration_after": after,
        }

    exact(baseline, "before")
    ledger.begin("cycle", binding)

    def write(
        phase: str,
        method: Callable[[Callable[[], None]], None],
        expected: tuple[str, ...],
        membership_phase: str,
        gate: Callable[[], None],
    ) -> None:
        exact(expected, membership_phase)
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
            payload = exact(expected, membership_phase)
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

    write(
        "bootstrap_intent",
        adapter.create_writer,
        baseline,
        "before",
        adapter.admit_new_change,
    )
    account_only, _ = observe()
    bond_vlan_account.writer_state(baseline, account_only)
    payload = exact(account_only, "before")
    ledger.append_phase("bootstrap_observed", evidence.digest(payload))
    account_preview = bond_vlan.build_preview(account_only, baseline)
    expected_forward = account_preview.expected_running

    exact(account_only, "before")
    exercise.no_result(adapter.admit_new_change)
    ledger.guarded.guard()
    help_evidence = exercise.synchronous(inspect_help())
    ledger.guarded.guard()
    if help_evidence != HELP:
        raise evidence.Rejected("fixed help evidence differs")
    payload = exact(account_only, "before")
    ledger.append_phase(
        "help_observed",
        evidence.digest({"help": help_evidence, "observation": payload}),
    )

    write("forward_intent", forward, account_only, "before", adapter.admit_new_change)
    applied = exact(expected_forward, "after")
    ledger.append_phase("forward_observed", evidence.digest(applied))

    write("inverse_intent", inverse, expected_forward, "after", adapter.admit_recovery)
    restored = exact(account_only, "before")
    ledger.append_phase("inverse_observed", evidence.digest(restored))

    write(
        "removal_intent",
        adapter.remove_writer,
        account_only,
        "before",
        adapter.admit_recovery,
    )
    exact(baseline, "before")
    exercise.no_result(adapter.verify_access)
    final = exact(baseline, "before")
    ledger.append_phase("final_observed", evidence.digest(final))
    ledger.finish()
    return {
        "scope": "unsaved_vlan_configuration_membership_cycle",
        "cycle_passed": True,
        "writer_privilege": 0,
        "collector_anchor": exercise.PORT,
        "vlan_target": bond_vlan.PORT,
        "forward_running_sha256": evidence.configuration_hash(expected_forward),
        "final_running_sha256": evidence.configuration_hash(baseline),
        "final_startup_sha256": evidence.configuration_hash(baseline),
        "forward_evidence_sha256": evidence.digest(applied),
        "final_evidence_sha256": evidence.digest(final),
        "live_admission": False,
        "task_complete": False,
        "host_activation_verified": False,
    }
