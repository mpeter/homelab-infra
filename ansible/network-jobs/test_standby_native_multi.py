"""Offline exact switch-state, inverse and receive-boundary regressions."""

from typing import Any

import pytest

import empty_vlan_transport as base
import port_description as evidence
import standby_native_multi_observation as observer
import standby_native_multi_plan as plan
import standby_native_multi_transport as transport
import standby_native_transport as established
from test_empty_vlan_transport import Console
from test_bond_vlan_membership import AFTER1, AFTER132
from test_standby_native_membership import SYNTHETIC10
from test_bond_vlan_observation import transport as audit_fixture
from pathlib import Path
import hashlib
import exercise_observation as audit
from test_standby_native_observation import BASELINE, EXISTING, brief, insert

# Independent phase boundaries, including mode-only commands and the exact inverse.
STATES = (
    *((plan.State(),) * 2),
    plan.State(True),
    *((plan.State(True, True),) * 3),
    *((plan.State(True, True, True),) * 4),
    plan.State(True, True, True, True),
    *((plan.State(True, True, True, True, True),) * 5),
    plan.State(True, True, True, True),
    *((plan.State(True, True, True),) * 2),
    *((plan.State(True, True),) * 3),
    plan.State(True),
    *((plan.State(),) * 2),
)
FixtureConsole: Any = Console


def running(state: plan.State, baseline: tuple[str, ...]) -> tuple[str, ...]:
    leaves: list[str] = []
    for vlan, present, tagged, name in (
        (10, state.vlan10, state.tagged10, "LAB-MGMT"),
        (20, state.vlan20, state.tagged20, "LAB-DEV"),
    ):
        if present:
            leaves.append(f"vlan {vlan} name {name} by port")
            if tagged:
                leaves.append(" tagged ethe 1/2/6")
            leaves.append("!")
    config = insert(baseline, *leaves)
    if state.native:
        if baseline == EXISTING:
            offset = config.index("interface ethernet 1/2/6") + 1
            config = (*config[:offset], " dual-mode", *config[offset:])
        else:
            config = insert(config, "interface ethernet 1/2/6", " dual-mode", "!")
    return config


def tables(state: plan.State) -> dict[int, str]:
    count = 2 + int(state.tagged10) + int(state.tagged20)
    result = {
        vlan: text.replace(
            "Total PORT-VLAN entries: 2", f"Total PORT-VLAN entries: {count}"
        )
        for vlan, text in ((1, AFTER1), (132, AFTER132))
    }
    if state.tagged10:
        result[1] = result[1].replace(
            "(U1/M2)   1   2   3   4   5   6   7", "(U1/M2)   1   2   3   4   5   7"
        )
    if state.native:
        result[1] = result[1].replace(
            "DualMode Ports: None", "DualMode Ports: (U1/M2) 6"
        )
    for vlan, present, tagged, name in (
        (10, state.vlan10, state.tagged10, "LAB-MGMT"),
        (20, state.vlan20, state.tagged20, "LAB-DEV"),
    ):
        result[vlan] = (
            SYNTHETIC10.replace(
                "Total PORT-VLAN entries: 3", f"Total PORT-VLAN entries: {count}"
            )
            .replace("PORT-VLAN 10, Name LAB-MGMT", f"PORT-VLAN {vlan}, Name {name}")
            .replace("Tagged Ports: None", "Tagged Ports: (U1/M2) 6")
            if tagged
            else f"Port-vlan {vlan} does not have any members."
            if present
            else f"Error - port-vlan {vlan} does not exist."
        )
    return result


def classify(
    config: tuple[str, ...],
    baseline: tuple[str, ...] = BASELINE,
    startup: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    return observer._classify_observation(
        baseline,
        config,
        baseline if startup is None else startup,
        baseline_sha256=evidence.configuration_hash(baseline),
    )


@pytest.mark.parametrize("completed", range(25))
@pytest.mark.parametrize("baseline", [BASELINE, EXISTING])
def test_whole_state_at_each_command(completed: int, baseline: tuple[str, ...]) -> None:
    state = STATES[completed]
    assert plan.expected_state(completed) == state
    result = classify(running(state, baseline), baseline)
    observer.require_state(result, completed=completed)
    observer.require_membership(
        tables(state),
        baseline_vlan1=AFTER1,
        baseline_vlan132=AFTER132,
        completed=completed,
    )
    observer.require_operational_state(
        brief(tag="Yes" if state.tagged10 else "No", pvid="1"), completed=completed
    )
    assert result["execution_qualified"] is False
    if completed in (0, 24):
        assert result["running_sha256"] == evidence.configuration_hash(baseline)


@pytest.mark.parametrize("completed", range(25))
def test_stale_or_out_of_order_state_rejected(completed: int) -> None:
    state = STATES[completed]
    wrong = plan.State(
        not state.vlan10, state.tagged10, state.native, state.vlan20, state.tagged20
    )
    with pytest.raises(evidence.Rejected):
        observer.require_state({"state": wrong}, completed=completed)


@pytest.mark.parametrize(
    "delta", [" mtu 9000", " dual-mode 20", " tagged ethe 1/2/2", " tagged ethe 1/3/1"]
)
def test_unrelated_config_delta_rejected(delta: str) -> None:
    config = running(STATES[11], BASELINE)
    with pytest.raises(evidence.Rejected):
        classify(insert(config, "interface ethernet 1/3/1", delta, "!"))


def test_startup_drift_and_unreviewed_baseline_rejected() -> None:
    with pytest.raises(evidence.Rejected):
        classify(BASELINE, startup=(*BASELINE[:-1], "hostname changed", "end"))
    with pytest.raises(evidence.Rejected):
        observer.classify_observation(BASELINE, BASELINE, BASELINE)


@pytest.mark.parametrize(
    "vlan,old,new",
    [
        (1, "DualMode Ports: (U1/M2) 6", "DualMode Ports: None"),
        (1, "DualMode Ports: (U1/M2) 6", "DualMode Ports: (U1/M2) 2 6"),
        (20, "Tagged Ports: (U1/M2) 6", "Tagged Ports: (U1/M2) 2 6"),
        (20, "LAB-DEV", "LAB-OTHER"),
        (20, "Total PORT-VLAN entries: 4", "Total PORT-VLAN entries: 3"),
        (132, "Tagged Ports: (U1/M1)  48", "Tagged Ports: None"),
    ],
)
def test_complete_membership_drift(vlan: int, old: str, new: str) -> None:
    responses = tables(STATES[11])
    assert old in responses[vlan]
    responses[vlan] = responses[vlan].replace(old, new)
    with pytest.raises(evidence.Rejected):
        observer.require_membership(
            responses, baseline_vlan1=AFTER1, baseline_vlan132=AFTER132, completed=11
        )


@pytest.mark.parametrize("pvid", ["20", "N/A"])
def test_second_tag_requires_native_numeric_pvid(pvid: str) -> None:
    with pytest.raises(evidence.Rejected):
        observer.require_operational_state(brief(tag="Yes", pvid=pvid), completed=11)


@pytest.fixture(autouse=True)
def fast_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base._syntax.time, "sleep", lambda seconds: None)


def modes() -> tuple[str, ...]:
    return tuple(
        mode.replace(r"(?:SSH@)?", "SSH@").replace(r"\(", "(").replace(r"\)", ")")
        for mode in transport.MODES
    )


def replies() -> list[str]:
    prompts = modes()
    return [
        response
        for index, command in enumerate(plan.COMMANDS)
        for response in ("\r\n" + prompts[index], command + "\r\n" + prompts[index + 1])
    ]


def test_fixed_forward_inverse_and_holds() -> None:
    assert plan.COMMANDS[:8] == established.COMMANDS[:8]
    assert plan.COMMANDS[17:] == established.COMMANDS[9:]
    assert plan.COMMANDS[15:17] == ("no tagged ethernet 1/2/6", "no vlan 20")
    assert plan.HOLD_SECONDS[5] == 35
    assert all(
        "write" not in command and "1/2/2" not in command and "1/3/1" not in command
        for command in plan.COMMANDS
    )


def test_candidate_all_commands_and_actual_child_capture() -> None:
    console = FixtureConsole(replies())
    instance = transport.StandbyNativeMultiTransport(console)
    for index, command in enumerate(plan.COMMANDS):
        instance.send(index, command, lambda: None)
    assert (
        console.runtime / "standby-native-multi-received.raw"
    ).read_bytes() == "".join(replies()).encode()
    assert not transport.EXECUTION_QUALIFIED


@pytest.mark.parametrize(
    "index,ack",
    [
        (10, "Added tagged port(s) ethe 1/2/6 to port-vlan 20."),
        (15, "Deleted tagged port(s) to port-vlan 20."),
    ],
)
@pytest.mark.parametrize("mutation", ["", "wrong_vlan", "wrong_port", "extra"])
def test_candidate_second_tag_acknowledgements(
    index: int, ack: str, mutation: str
) -> None:
    if mutation == "wrong_vlan":
        ack = ack.replace("vlan 20", "vlan 10")
    if mutation == "wrong_port":
        ack = ack.replace("1/2/6", "1/2/7") if "1/2/6" in ack else ack + " 1/2/7"
    if mutation == "extra":
        ack += "\r\nunknown body"
    responses = replies()
    bad = plan.COMMANDS[index] + "\r\n" + ack + "\r\n" + modes()[index + 1]
    responses[2 * index + 1] = bad
    console = FixtureConsole(responses)
    instance = transport.StandbyNativeMultiTransport(console)
    for prior in range(index):
        instance.send(prior, plan.COMMANDS[prior], lambda: None)
    if not mutation:
        assert (
            instance.send(index, plan.COMMANDS[index], lambda: None)["response_body"]
            == bad
        )
    else:
        with pytest.raises(transport.Rejected):
            instance.send(index, plan.COMMANDS[index], lambda: None)
        sent = console.channel.sent.copy()
        with pytest.raises(transport.Rejected):
            instance.send(index + 1, plan.COMMANDS[index + 1], lambda: None)
        assert console.channel.sent == sent
    assert (
        (console.runtime / "standby-native-multi-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )


@pytest.mark.parametrize("index", range(24))
def test_unknown_body_at_every_command_latches(index: int) -> None:
    responses = replies()
    responses[2 * index + 1] = (
        plan.COMMANDS[index] + "\r\nUNKNOWN\r\n" + modes()[index + 1]
    )
    console = FixtureConsole(responses)
    instance = transport.StandbyNativeMultiTransport(console)
    for prior in range(index):
        instance.send(prior, plan.COMMANDS[prior], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(index, plan.COMMANDS[index], lambda: None)
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(index, plan.COMMANDS[index], lambda: None)
    assert console.channel.sent == sent


def test_read_only_preflight_collects_all_four_raw_bodies(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    pin = tmp_path / "pin"
    pin.write_text("fixture")
    pin.chmod(0o600)
    with audit_fixture() as state:
        result = observer.observe_membership(
            pin, tmp_path, lambda: "A" * 32, lambda: None
        )
        assert state["channels"][0].sent == [
            command + "\r" for command in observer.READ_COMMANDS
        ]
        assert state["events"].count("closed") == 1
    capture = Path(str(result["captures_directory"]))
    assert capture.name == "audit"
    assert capture.parent.parent == tmp_path
    hashes = result["raw_capture_sha256"]
    assert isinstance(hashes, dict)
    assert len(hashes) == 5
    for name, digest in hashes.items():
        assert hashlib.sha256((capture / name).read_bytes()).hexdigest() == digest
    assert result["live_admission"] is False


@pytest.mark.parametrize(
    "failure",
    ["echo", "prompt", "partial", "extra_prompt", "read", "login", "construct"],
)
def test_read_preflight_boundary_failure_retains_capture(
    tmp_path: Path, failure: str
) -> None:
    tmp_path.chmod(0o700)
    pin = tmp_path / "pin"
    pin.write_text("fixture")
    pin.chmod(0o600)
    with audit_fixture(failure) as state:
        with pytest.raises((audit.Rejected, evidence.Rejected, OSError)):
            observer.observe_membership(pin, tmp_path, lambda: "A" * 32, lambda: None)
        assert state["events"].count("closed") == 1
        assert len(state["channels"][0].sent) <= 1
    assert list(tmp_path.rglob("received.raw"))


@pytest.mark.parametrize(
    "vlan,digest",
    [
        (10, "ce7dba0fa594af68ea01cd4f4aa7232587737d03163424285f2474ffe5bb160c"),
        (20, "8a51986d286910d826b9b4a17658a76387c9b50a6241b1c73e090c5d00808bd3"),
    ],
)
def test_actual_absent_baseline_body_hash(vlan: int, digest: str) -> None:
    body = tables(STATES[0])[vlan]
    assert hashlib.sha256(body.encode("ascii")).hexdigest() == digest
    observer.require_membership(
        tables(STATES[0]), baseline_vlan1=AFTER1, baseline_vlan132=AFTER132, completed=0
    )


@pytest.mark.parametrize("vlan", [10, 20])
@pytest.mark.parametrize(
    "body",
    [
        "Error - port-vlan 30 does not exist.",
        "Error - permission denied.",
        "Error - port-vlan {vlan} does not exist.\nunknown body",
        "Error - port-vlan {vlan} does not exist. ",
        "Port-vlan {vlan} does not have any members.",
    ],
)
def test_unknown_or_empty_error_cannot_substitute_absence(vlan: int, body: str) -> None:
    responses = tables(STATES[0])
    responses[vlan] = body.format(vlan=vlan)
    with pytest.raises(evidence.Rejected):
        observer.require_membership(
            responses, baseline_vlan1=AFTER1, baseline_vlan132=AFTER132, completed=0
        )


@pytest.mark.parametrize("vlan,completed", [(10, 2), (20, 10), (20, 16), (10, 22)])
def test_absent_marker_cannot_substitute_configured_empty(
    vlan: int, completed: int
) -> None:
    responses = tables(STATES[completed])
    responses[vlan] = f"Error - port-vlan {vlan} does not exist."
    with pytest.raises(evidence.Rejected):
        observer.require_membership(
            responses,
            baseline_vlan1=AFTER1,
            baseline_vlan132=AFTER132,
            completed=completed,
        )
