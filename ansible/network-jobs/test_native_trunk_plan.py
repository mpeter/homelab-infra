"""Fixed ordering and task-owned partial inverse regressions; no live proof."""

import pytest

import native_trunk_plan as plan
import port_description as evidence
from test_standby_native_observation import BASELINE


def test_native_pairs_precede_extra_tags_and_no_save() -> None:
    assert len(plan.FORWARD_COMMANDS) == 35
    assert len(plan.INVERSE_COMMANDS) == 23
    assert plan.FORWARD_COMMANDS[:7] == (
        "configure terminal",
        "vlan 10 name LAB-MGMT by port",
        "tagged ethernet 1/2/6",
        "exit",
        "interface ethernet 1/2/6",
        "dual-mode 1",
        "exit",
    )
    assert plan.FORWARD_COMMANDS[7:13] == (
        "vlan 10",
        "tagged ethernet 1/2/2",
        "exit",
        "interface ethernet 1/2/2",
        "dual-mode 1",
        "exit",
    )
    assert plan.FORWARD_COMMANDS[13:19] == (
        "vlan 10",
        "tagged ethernet 1/3/1",
        "exit",
        "interface ethernet 1/3/1",
        "dual-mode 1",
        "exit",
    )
    assert plan.FORWARD_COMMANDS[19] == "vlan 20 name LAB-DEV by port"
    assert plan.INVERSE_COMMANDS[:4] == (
        "configure terminal",
        "no vlan 40",
        "no vlan 30",
        "no vlan 20",
    )
    assert [
        command for command in plan.INVERSE_COMMANDS if command.startswith("interface")
    ] == [
        "interface ethernet 1/3/1",
        "interface ethernet 1/2/2",
        "interface ethernet 1/2/6",
    ]
    assert not any(
        "132" in c or "save" in c or "write" in c or "reload" in c
        for c in (*plan.FORWARD_COMMANDS, *plan.INVERSE_COMMANDS)
    )


def test_distinct_tag_only_and_native_states() -> None:
    assert plan.expected_state(3) == plan.State(((10, ("1/2/6",)),))
    assert plan.expected_state(7) == plan.State(((10, ("1/2/6",)),), ("1/2/6",))
    assert plan.expected_state(9).native == ("1/2/6",)
    assert plan.expected_state(13).native == ("1/2/2", "1/2/6")
    assert plan.expected_state(19).native == ("1/2/2", "1/2/6", "1/3/1")
    assert plan.expected_state(35) == plan.FINAL_STATE
    assert plan.expected_state(23, inverse=True) == plan.State()


@pytest.mark.parametrize("completed", range(36))
def test_partial_inverse_deletes_only_declared_task_vlans(completed: int) -> None:
    state = plan.expected_state(completed)
    commands = plan.inverse_commands(state)
    declared = {vlan for vlan, _ in state.vlans}
    assert {int(c.split()[2]) for c in commands if c.startswith("no vlan")} == declared
    assert plan._states(commands, state)[-1] == plan.State()


@pytest.mark.parametrize(
    "state",
    [
        plan.State(((132, ()),)),
        plan.State(((10, ("1/1/1",)),)),
        plan.State(((20, ()),)),
        plan.State((), ("1/2/6",)),
    ],
)
def test_foreign_or_unreachable_state_has_no_inverse(state: plan.State) -> None:
    with pytest.raises(evidence.Rejected, match="no VLAN deletion"):
        plan.inverse_commands(state)


@pytest.mark.parametrize("completed", [-1, 36, True, 1.2])
def test_invalid_completed_count(completed: int) -> None:
    with pytest.raises(evidence.Rejected):
        plan.expected_state(completed)


def test_public_plan_rejects_synthetic_baseline() -> None:
    with pytest.raises(evidence.Rejected, match="fixed baseline drift"):
        plan.build_plan(BASELINE, BASELINE)


def test_untag_exits_vlan_only_when_last_member_removed() -> None:
    assert plan.INVERSE_COMMANDS == (
        "configure terminal",
        "no vlan 40",
        "no vlan 30",
        "no vlan 20",
        "interface ethernet 1/3/1",
        "no dual-mode 1",
        "exit",
        "vlan 10",
        "no tagged ethernet 1/3/1",
        "exit",
        "interface ethernet 1/2/2",
        "no dual-mode 1",
        "exit",
        "vlan 10",
        "no tagged ethernet 1/2/2",
        "exit",
        "interface ethernet 1/2/6",
        "no dual-mode 1",
        "exit",
        "vlan 10",
        "no tagged ethernet 1/2/6",
        "no vlan 10",
        "exit",
    )
    for state in plan.FORWARD_STATES:
        commands = plan.inverse_commands(state)
        states = plan._states(commands, state)
        for index, command in enumerate(commands):
            if command.startswith("no tagged ethernet"):
                assert (commands[index + 1] == "exit") == bool(
                    states[index + 1].tagged(10)
                )


def test_qualification_contract_is_immutable_and_distinct() -> None:
    from dataclasses import FrozenInstanceError

    all_up = plan.Qualification(plan.QualificationMode.ALL_UP)
    degraded = plan.Qualification(plan.QualificationMode.PRIMARY_DOWN)
    assert all_up.forwarding_ports == plan.PORTS
    assert degraded.forwarding_ports == ("1/2/6", "1/3/1")
    assert all_up.accepted_outcome == "all-up-native-trunk-qualified"
    assert degraded.accepted_outcome == "primary-down-active40g-native-trunk-qualified"
    with pytest.raises(FrozenInstanceError):
        setattr(degraded, "mode", plan.QualificationMode.ALL_UP)
    with pytest.raises(evidence.Rejected):
        plan.Qualification("primary-down")  # type: ignore[arg-type]


def test_r8_probe_plan_is_a_reversible_single_port_delta() -> None:
    baseline_sha256 = evidence.configuration_hash(BASELINE)
    probe = plan._build_r8_probe_plan(
        BASELINE,
        BASELINE,
        baseline_sha256=baseline_sha256,
        model="ICX6610-48P",
        release="08.0.30uT7f3",
    )

    assert probe.baseline_sha256 == baseline_sha256
    assert probe.forward_commands == (
        "configure terminal",
        "vlan 60 name M7-QUALIFY by port",
        "tagged ethernet 1/2/2",
        "exit",
        "exit",
    )
    assert probe.inverse_commands == (
        "configure terminal",
        "vlan 60",
        "no tagged ethernet 1/2/2",
        "no vlan 60",
        "exit",
    )
    assert probe.execution_qualified is False
    assert probe.live_admission is False


def test_r8_probe_rejects_wrong_baseline_and_vlan_collisions() -> None:
    with pytest.raises(evidence.Rejected, match="baseline drift"):
        plan.build_r8_probe_plan(BASELINE, BASELINE)

    existing = (*BASELINE[:-1], "vlan 60 name M7-QUALIFY by port", "end")
    existing_sha256 = evidence.configuration_hash(existing)
    with pytest.raises(evidence.Rejected, match="already exists"):
        plan._build_r8_probe_plan(
            existing,
            existing,
            baseline_sha256=existing_sha256,
            model="ICX6610-48P",
            release="08.0.30uT7f3",
        )


def test_r8_probe_partial_inverse_restores_each_reachable_state() -> None:
    assert len(plan.R8_PROBE_FORWARD) == 5
    assert len(plan.R8_PROBE_INVERSE_STATES) == len(plan.R8_PROBE_INVERSE) + 1
    for state in plan.R8_PROBE_FORWARD_STATES:
        inverse = plan.r8_probe_inverse_commands(state)
        assert plan._states(inverse, state)[-1] == plan.State()
        assert not any(
            "write" in command or "reload" in command
            for command in (*plan.R8_PROBE_FORWARD, *inverse)
        )


def test_r8_probe_inverse_rejects_foreign_vlan_state() -> None:
    with pytest.raises(evidence.Rejected, match="unrecognized R8 probe state"):
        plan.r8_probe_inverse_commands(plan.State(((20, ("1/2/2",)),)))


def r8_trunk_fixture() -> tuple[str, ...]:
    vlans = tuple(
        line
        for vlan, name in plan.VLANS
        for line in (
            f"vlan {vlan} name {name} by port",
            " tagged ethe 1/2/6 1/2/2 1/3/1",
            "!",
        )
    )
    interfaces = (
        "interface ethernet 1/2/6",
        " dual-mode",
        "!",
        "interface ethernet 1/3/1",
        " dual-mode",
        "!",
    )
    existing = list(BASELINE)
    primary = existing.index("interface ethernet 1/2/2")
    existing.insert(primary + 2, " dual-mode")
    route = existing.index("ip route 0.0.0.0/0 192.168.0.1")
    return (*existing[:9], *vlans, *existing[9:route], *interfaces, *existing[route:])


def test_r8_full_trunk_plan_preserves_native_and_reverses_primary_tags() -> None:
    baseline = r8_trunk_fixture()
    initial = plan._r8_full_initial_state(baseline)
    assert initial == plan.State(
        tuple((vlan, tuple(sorted(plan.PORTS))) for vlan, _ in plan.VLANS),
        tuple(sorted(plan.PORTS)),
    )

    forward = plan._states(plan.R8_FULL_FORWARD, initial)
    inverse = plan._states(plan.R8_FULL_INVERSE, forward[-1])
    expected_forward = plan.State(
        tuple(
            (vlan, tuple(sorted(port for port in plan.PORTS if port != "1/2/2")))
            for vlan, _ in plan.VLANS
        ),
        tuple(sorted(set(plan.PORTS) - {plan.R8_PRIMARY_PORT})),
    )
    assert forward[-1] == expected_forward
    assert inverse[-1] == initial
    assert len(plan.R8_FULL_INVERSE) == 17
    assert plan.R8_FULL_FORWARD.count("no dual-mode 1") == 1
    assert plan.R8_FULL_FORWARD.count("dual-mode 1") == 0
    disabled = plan.R8_FULL_FORWARD.index("no dual-mode 1")
    removals = [
        index
        for index, command in enumerate(plan.R8_FULL_FORWARD)
        if command == f"no tagged ethernet {plan.R8_PRIMARY_PORT}"
    ]
    assert len(removals) == len(plan.VLANS)
    assert disabled < min(removals)
    assert plan.R8_FULL_INVERSE == plan.r8_full_inverse_commands(forward[-1])
    assert not any(
        command in ("no vlan 10", "no vlan 20", "no vlan 30", "no vlan 40")
        or "save" in command
        or "reload" in command
        for command in (*plan.R8_FULL_FORWARD, *plan.R8_FULL_INVERSE)
    )


def test_r8_full_inverse_restores_only_tags_missing_at_observed_boundary() -> None:
    baseline = r8_trunk_fixture()
    initial = plan._r8_full_initial_state(baseline)
    states = plan._states(plan.R8_FULL_FORWARD, initial)

    for state in states[1:]:
        missing = sum(plan.R8_PRIMARY_PORT not in ports for _, ports in state.vlans)
        native_missing = plan.R8_PRIMARY_PORT not in state.native
        if not missing and not native_missing:
            continue
        commands = plan.r8_full_inverse_commands(state)
        restored = plan._states(commands, state)[-1]
        assert restored == initial
        restored_vlans = [
            command
            for command in commands
            if command.startswith("vlan ") and command != "vlan 1"
        ]
        assert len(restored_vlans) == missing
        assert restored.native == initial.native

    with pytest.raises(evidence.Rejected, match="inverse boundary"):
        plan.r8_full_inverse_commands(plan.State())


def test_r8_full_reducer_enforces_fastiron_dual_mode_preconditions() -> None:
    initial = plan.State(((10, ()),), ())
    with pytest.raises(evidence.Rejected, match="dual-mode requires a tagged VLAN"):
        plan._states(
            (
                "configure terminal",
                f"interface ethernet {plan.R8_PRIMARY_PORT}",
                "dual-mode 1",
            ),
            initial,
        )

    dual = plan.State(((10, (plan.R8_PRIMARY_PORT,)),), (plan.R8_PRIMARY_PORT,))
    with pytest.raises(evidence.Rejected, match="last tag from a dual-mode port"):
        plan._states(
            (
                "configure terminal",
                "vlan 10",
                f"no tagged ethernet {plan.R8_PRIMARY_PORT}",
            ),
            dual,
        )


def test_r8_full_trunk_plan_rejects_old_or_incomplete_baselines() -> None:
    with pytest.raises(evidence.Rejected, match="baseline drift"):
        plan.build_r8_full_trunk_plan(BASELINE, BASELINE)
    with pytest.raises(evidence.Rejected, match="full trunk target membership"):
        plan._r8_full_initial_state(BASELINE)
