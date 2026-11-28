"""Fixed unsaved standby two-tag qualification contract; no live execution."""

from dataclasses import dataclass

import port_description as evidence
import standby_native_transport as native
import trunk_plan

OPERATION = "standby_native_multi_vlan10_vlan20_cycle"
EXECUTION_QUALIFIED = False
COMMANDS = (
    *native.COMMANDS[:8],
    "configure terminal",
    "vlan 20 name LAB-DEV by port",
    "tagged ethernet 1/2/6",
    "exit",
    "exit",
    "configure terminal",
    "vlan 20",
    "no tagged ethernet 1/2/6",
    "no vlan 20",
    *native.COMMANDS[9:],
)
# Zero-based commands after which the caller holds before fresh observations.
HOLD_SECONDS = {2: 3, 5: 35, 15: 3, 21: 3}
PHASES = tuple(
    phase
    for index in range(len(COMMANDS))
    for phase in (f"command_{index}_intent", f"command_{index}_observed")
) + ("final_observed",)


@dataclass(frozen=True)
class State:
    """Exact expected switch delta after a completed command count."""

    vlan10: bool = False
    tagged10: bool = False
    native: bool = False
    vlan20: bool = False
    tagged20: bool = False


def expected_state(completed: int) -> State:
    if type(completed) is not int or not 0 <= completed <= len(COMMANDS):
        raise evidence.Rejected("invalid completed standby multi command count")
    return State(
        vlan10=2 <= completed < 23,
        tagged10=3 <= completed < 22,
        native=6 <= completed < 19,
        vlan20=10 <= completed < 17,
        tagged20=11 <= completed < 16,
    )


def preview_digest(baseline: tuple[str, ...]) -> str:
    trunk_plan._build_plan(
        baseline,
        baseline,
        baseline_sha256=trunk_plan.BASELINE_SHA256,
        model=trunk_plan.MODEL,
        release=trunk_plan.RELEASE,
    )
    return evidence.digest(
        {
            "operation": OPERATION,
            "commands": COMMANDS,
            "baseline_sha256": evidence.configuration_hash(baseline),
            "hold_seconds": HOLD_SECONDS,
            "states": [vars(expected_state(i)) for i in range(len(COMMANDS) + 1)],
        }
    )
