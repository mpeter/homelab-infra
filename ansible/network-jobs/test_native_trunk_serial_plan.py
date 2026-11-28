"""Explicit serial navigation and fixed recovery boundaries."""

import pytest

import empty_vlan_transport as base
import native_trunk_plan as native
import native_trunk_serial_plan as plan
import native_trunk_transport as transport


def test_every_extra_navigation_is_explicit_and_observation_at_exec() -> None:
    for steps, commands in (
        (plan.FORWARD, native.FORWARD_COMMANDS),
        (plan.INVERSE, native.INVERSE_COMMANDS),
    ):
        assert len(steps) == len(commands) + 6
        previous = base._syntax.EXEC
        completed = 0
        originals = []
        for step in steps:
            assert step.before == previous
            previous = step.after
            if step.completed > completed:
                originals.append(step.command)
                completed = step.completed
            else:
                assert step.command in ("exit", "configure terminal")
            if step.observe:
                assert step.after == base._syntax.EXEC
        assert tuple(originals) == commands
        assert previous == base._syntax.EXEC


def test_standby_boundary_precedes_primary() -> None:
    assert plan.FORWARD[plan.STANDBY_END - 1].completed == 7
    assert plan.FORWARD[plan.STANDBY_END - 1].observe
    assert all(
        "1/2/2" not in s.command and "1/3/1" not in s.command
        for s in plan.FORWARD[: plan.STANDBY_END]
    )
    assert not plan.LIVE_ADMISSION and not plan.EXECUTION_QUALIFIED


def test_only_exact_fixed_boundaries_offer_inverse() -> None:
    assert plan.inverse_for(35) == plan.INVERSE
    standby = plan.inverse_for(7)
    assert standby[-1].observe
    assert "no vlan 20" not in tuple(s.command for s in standby)
    for completed in (0, 6, 12, 18, 34):
        with pytest.raises(transport.Rejected):
            plan.inverse_for(completed)


@pytest.mark.parametrize("completed", (7, 13, 19, 35))
def test_every_acknowledged_native_boundary_has_exact_inverse(completed):
    steps = plan.inverse_for(completed)
    commands = native.inverse_commands(native.expected_state(completed))
    assert steps[0].before == base._syntax.EXEC
    assert steps[-1].after == base._syntax.EXEC and steps[-1].observe
    modes = transport._modes(commands, native.expected_state(completed))
    for index, command in enumerate(commands):
        if command.startswith("no tagged ethernet "):
            state = native._states(commands, native.expected_state(completed))[
                index + 1
            ]
            assert ("config-vlan-10" in modes[index + 1]) == bool(state.tagged(10))
    assert (
        native._states(commands, native.expected_state(completed))[-1] == native.State()
    )
