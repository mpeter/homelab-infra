"""Exact two-tag switch observations; traffic and host admission are caller-owned."""

from collections.abc import Callable, Mapping
import hashlib
from pathlib import Path
import re
import tempfile
from dataclasses import replace
from typing import Any

import bond_vlan_membership as membership
import exercise_observation as audit
import port_exercise
import port_description as evidence
import standby_native_membership as native_membership
import standby_native_multi_plan as plan
import standby_native_observation as native
import trunk_observation
import trunk_plan

Rejected = evidence.Rejected
NAMES = {1: "DEFAULT-VLAN", 10: "LAB-MGMT", 20: "LAB-DEV", 132: "DEFAULT-DECKPIN"}


def _classify_observation(
    baseline: tuple[str, ...],
    running: tuple[str, ...],
    startup: tuple[str, ...],
    *,
    baseline_sha256: str,
) -> dict[str, Any]:
    trunk_plan._build_plan(
        baseline,
        baseline,
        baseline_sha256=baseline_sha256,
        model=trunk_plan.MODEL,
        release=trunk_plan.RELEASE,
    )
    before = trunk_plan._configuration(baseline)
    current = trunk_plan._configuration(running)
    if trunk_plan._configuration(startup) != before:
        raise Rejected("startup must remain exact baseline")
    interfaces = native._interface_blocks(current)
    baseline_interfaces = native._interface_blocks(before)
    if baseline_interfaces:
        start, end = baseline_interfaces[0]
        if any(line.lstrip().startswith("dual-mode") for line in before[start:end]):
            raise Rejected("baseline standby native mode already configured")
    remainder = current
    native_mode = False
    inserted: tuple[int, int] | None = None
    if interfaces:
        start, end = interfaces[0]
        leaves = current[start + 1 : end]
        native_mode = native.NATIVE_LEAF in leaves
        if leaves.count(native.NATIVE_LEAF) > 1:
            raise Rejected("duplicate standby native leaf")
        if baseline_interfaces and native_mode:
            remainder = (
                *current[: start + 1],
                *(line for line in leaves if line != native.NATIVE_LEAF),
                *current[end:],
            )
        elif not baseline_interfaces:
            if leaves != (native.NATIVE_LEAF,):
                raise Rejected(
                    "inserted standby interface requires only implicit dual-mode"
                )
            inserted = (start, end)
    stanzas = trunk_observation._target_stanzas(remainder)
    facts: dict[int, tuple[bool, bool]] = {10: (False, False), 20: (False, False)}
    for _, block, ports in stanzas.values():
        vlan = int(block[0].split()[1])
        if vlan not in facts or ports not in ((), (native.STANDBY_PORT,)):
            raise Rejected("only VLAN10 and VLAN20 standby tagged membership allowed")
        facts[vlan] = (True, bool(ports))
    if inserted:
        start, end = inserted
        stanzas[start] = (end, current[start:end], ())
    trunk_observation._require_exact_remainder(before, remainder, stanzas)
    state = plan.State(*facts[10], native_mode, *facts[20])
    return {
        "state": state,
        "baseline_sha256": evidence.configuration_hash(before),
        "running_sha256": evidence.configuration_hash(current),
        "startup_sha256": evidence.configuration_hash(startup),
        "execution_qualified": False,
    }


def classify_observation(
    baseline: tuple[str, ...], running: tuple[str, ...], startup: tuple[str, ...]
) -> dict[str, Any]:
    return _classify_observation(
        baseline, running, startup, baseline_sha256=trunk_plan.BASELINE_SHA256
    )


def require_state(observation: Mapping[str, Any], *, completed: int) -> None:
    if observation.get("state") != plan.expected_state(completed):
        raise Rejected("standby multi per-command configuration state drift")


def parse_vlan(text: str, vlan: int, *, total: int) -> membership.VlanMembership:
    if (
        type(vlan) is not int
        or vlan not in NAMES
        or type(total) is not int
        or total not in (2, 3, 4)
    ):
        raise Rejected("invalid standby multi VLAN identity or count")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    stp = "Off" if vlan in (10, 20) else "On"
    header = (
        f"PORT-VLAN {vlan}, Name {NAMES[vlan]}, Priority level0, Spanning tree {stp}"
    )
    if (
        len(lines) < 4
        or lines[0] != f"Total PORT-VLAN entries: {total}"
        or lines[3] != header
    ):
        raise Rejected("standby multi VLAN identity or count drift")
    canonical = text.replace(
        f"Total PORT-VLAN entries: {total}", "Total PORT-VLAN entries: 2", 1
    ).replace(
        header, "PORT-VLAN 1, Name DEFAULT-VLAN, Priority level0, Spanning tree On", 1
    )
    try:
        facts = membership.parse_vlan(canonical, 1)
    except membership.Rejected as error:
        raise Rejected(str(error)) from error
    return replace(facts, vlan=vlan, name=NAMES[vlan], spanning_tree=stp)


def require_membership(
    responses: Mapping[int, str],
    *,
    baseline_vlan1: str,
    baseline_vlan132: str,
    completed: int,
) -> None:
    state = plan.expected_state(completed)
    # The established checker validates the entire canonical baseline inventory.
    try:
        native_membership.check_membership(
            {1: baseline_vlan1, 132: baseline_vlan132},
            baseline_vlan1=baseline_vlan1,
            baseline_vlan132=baseline_vlan132,
            phase="baseline",
        )
    except native_membership.Rejected as error:
        raise Rejected(str(error)) from error
    if any(type(vlan) is not int for vlan in responses) or set(responses) != {
        1,
        10,
        20,
        132,
    }:
        raise Rejected("require complete VLAN1/10/20/132 observations")
    total = 2 + int(state.tagged10) + int(state.tagged20)
    expected1 = parse_vlan(baseline_vlan1, 1, total=2)
    if state.tagged10:
        expected1 = replace(
            expected1,
            untagged=tuple(
                port for port in expected1.untagged if port != native_membership.STANDBY
            ),
        )
    if state.native:
        expected1 = replace(expected1, dual_mode=(native_membership.STANDBY,))
    if parse_vlan(responses[1], 1, total=total) != expected1 or parse_vlan(
        responses[132], 132, total=total
    ) != parse_vlan(baseline_vlan132, 132, total=2):
        raise Rejected("complete native or VLAN132 membership drift")
    for vlan, present, tagged in (
        (10, state.vlan10, state.tagged10),
        (20, state.vlan20, state.tagged20),
    ):
        if not tagged:
            marker = (
                f"Port-vlan {vlan} does not have any members."
                if present
                else f"Error - port-vlan {vlan} does not exist."
            )
            if responses[vlan] != marker:
                raise Rejected("unexpected absent or empty VLAN marker")
        else:
            expected = membership.VlanMembership(
                vlan,
                NAMES[vlan],
                (),
                (native_membership.STANDBY,),
                (),
                (),
                (),
                spanning_tree="Off",
            )
            if parse_vlan(responses[vlan], vlan, total=total) != expected:
                raise Rejected("complete standby tagged membership drift")


def require_operational_state(brief: str, *, completed: int) -> None:
    state = plan.expected_state(completed)
    native.require_operational_state(
        brief,
        phase="native" if state.native else "standby" if state.tagged10 else "baseline",
    )


READ_COMMANDS = ("show vlan 1", "show vlan 10", "show vlan 20", "show vlan 132")
READ_SOURCE = Path(__file__).resolve()
READ_SOURCE_SHA256 = hashlib.sha256(READ_SOURCE.read_bytes()).hexdigest()


def _unchanged_read_sources() -> None:
    audit.unchanged_sources()
    if hashlib.sha256(READ_SOURCE.read_bytes()).hexdigest() != READ_SOURCE_SHA256:
        raise audit.Rejected("standby multi membership read source drift")


def observe_membership(
    pin: Path,
    runtime: Path,
    credential_provider: Callable[[], str],
    guard: Callable[[], None],
) -> dict[str, object]:
    """Capture fixed bodies; the separate membership parser owns acceptance."""
    _unchanged_read_sources()
    audit._private_path(pin, directory=False)
    audit._private_path(runtime, directory=True)
    port_exercise.no_result(guard)
    fresh = Path(tempfile.mkdtemp(prefix="vlan-membership-", dir=runtime))
    consoles: list[Any] = []

    class Console(audit._Console):
        def __init__(self, channel: Any, password: str, capture_runtime: Path):
            consoles.append(self)
            super().__init__(channel, password, capture_runtime)

        def read(self, boundary: Any, allow_errors: bool = False) -> str:
            port_exercise.no_result(guard)
            _unchanged_read_sources()
            try:
                return super().read(boundary, allow_errors=allow_errors)
            finally:
                port_exercise.no_result(guard)
                _unchanged_read_sources()

    boot = audit._load(
        "standby_multi_vlan_audit_bootstrap", audit.SOURCE_PATHS["bootstrap"]
    )
    boot.Console = Console
    _unchanged_read_sources()
    try:
        with boot.session(
            pin,
            fresh,
            user=boot.USER,
            payload=audit._AuditInput(credential_provider),
        ) as (console, _):
            outputs: dict[str, str] = {}
            for command in READ_COMMANDS:
                port_exercise.no_result(guard)
                _unchanged_read_sources()
                console.channel.sendall(command + "\r")
                text = console.read(boot.PROMPT)
                lines = text.strip().splitlines()
                if (
                    len(lines) < 3
                    or lines[0] != command
                    or re.fullmatch(r"(?:SSH@)?headwater# *", lines[-1]) is None
                    or any(
                        re.fullmatch(r"(?:SSH@)?headwater[>#] *", line)
                        for line in lines[1:-1]
                    )
                ):
                    raise Rejected("fixed VLAN command echo or prompt boundary")
                outputs[command] = "\n".join(lines[1:-1])
            paths = (
                *sorted(console.runtime.glob("capture-*.txt")),
                console.runtime / "received.raw",
            )
            captures = {}
            for path in paths:
                audit._private_path(path, directory=False)
                audit._sync(path)
                captures[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            audit._sync(console.runtime)
            port_exercise.no_result(guard)
            _unchanged_read_sources()
            return {
                "schema": 1,
                "commands": READ_COMMANDS,
                "responses": outputs,
                "response_sha256": {
                    key: hashlib.sha256(value.encode("ascii")).hexdigest()
                    for key, value in outputs.items()
                },
                "captures_directory": str(console.runtime),
                "raw_capture_sha256": captures,
                "observation_source_sha256": dict(audit.SOURCE_SHA256),
                "vlan_observation_source_sha256": READ_SOURCE_SHA256,
                "identity": boot.USER,
                "host": boot.HOST,
                "accepted_host_key_fingerprint": boot.FINGERPRINT,
                "scope": "read_only_vlan_bodies",
                "live_admission": False,
                "task_complete": False,
            }
    finally:
        failure: BaseException | None = None
        for console in consoles:
            if hasattr(console, "wire"):
                try:
                    console.wire.close_capture()
                except (Exception, KeyboardInterrupt) as error:
                    failure = error
        if failure is not None:
            raise failure
