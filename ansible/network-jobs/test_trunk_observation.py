"""Synthetic diagnostics cannot qualify the fixed switch baseline or execution."""

from typing import Any

import pytest

import port_description as evidence
import trunk_observation as engine
import trunk_plan

BASELINE = (
    f"ver {trunk_plan.RELEASE}",
    "!",
    "vlan 1 name DEFAULT-VLAN by port",
    " untagged ethe 1/2/2 1/2/6 1/3/1",
    "!",
    "vlan 132 name DEFAULT-DECKPIN by port",
    " tagged ethe 1/1/48",
    " spanning-tree",
    "!",
    "username homelab_audit privilege 5 password fixture",
    "interface ethernet 1/2/6",
    " port-name standby",
    " mtu 9000",
    "!",
    "ip route 0.0.0.0/0 192.168.0.1",
    "end",
)


def classify(
    running: tuple[str, ...] = BASELINE,
    startup: tuple[str, ...] = BASELINE,
    *,
    baseline: tuple[str, ...] = BASELINE,
) -> dict[str, Any]:
    return engine._classify_observation(
        baseline,
        running,
        startup,
        baseline_sha256=evidence.configuration_hash(baseline),
    )


def insert(*lines: str, index: int = 9) -> tuple[str, ...]:
    return (*BASELINE[:index], *lines, *BASELINE[index:])


def block(vlan_id: int, *, grouped: bool = False) -> tuple[str, ...]:
    name = dict(trunk_plan.TARGET_VLANS)[vlan_id]
    leaves = (
        (" tagged ethernet " + " ".join(reversed(trunk_plan.PORTS)),)
        if grouped
        else tuple(f" tagged ethernet {port}" for port in trunk_plan.PORTS)
    )
    return (f"vlan {vlan_id} name {name} by port", *leaves, "!")


def test_public_baseline_cannot_be_replaced_with_fixture() -> None:
    with pytest.raises(evidence.Rejected, match="fixed baseline drift"):
        engine.classify_observation(BASELINE, BASELINE, BASELINE)


def test_unchanged_and_hashes() -> None:
    result = classify()
    assert result["classification"] == "unchanged"
    for key in ("baseline_sha256", "running_sha256", "startup_sha256"):
        assert result[key] == evidence.configuration_hash(BASELINE)
    assert all(not vlan["present"] for vlan in result["vlans"].values())
    assert result["execution_qualified"] is False
    assert result["live_admission"] is False
    assert "inverse_commands" not in result


@pytest.mark.parametrize("grouped", [False, True])
def test_complete_candidate(grouped: bool) -> None:
    additions = tuple(
        line for vlan_id in (40, 20, 10, 30) for line in block(vlan_id, grouped=grouped)
    )
    result = classify(insert(*additions))
    assert result["classification"] == "complete_candidate"
    for vlan_id in (10, 20, 30, 40):
        target = result["vlans"][str(vlan_id)]
        assert target["observed_members"] == trunk_plan.PORTS
        assert target["configuration_sha256"] == evidence.configuration_hash(
            block(vlan_id, grouped=grouped)[:-1]
        )
    assert result["target_configuration_sha256"] == evidence.configuration_hash(
        tuple(line for line in additions if line != "!")
    )
    assert result["execution_qualified"] is False
    assert result["live_admission"] is False


@pytest.mark.parametrize(
    "leaves", [(), (" tagged ethernet 1/2/2",), (" tagged ethernet 1/3/1 1/2/6",)]
)
def test_partial_candidate_includes_empty_created_stanza(
    leaves: tuple[str, ...],
) -> None:
    result = classify(insert("vlan 10 name LAB-MGMT by port", *leaves, "!"))
    assert result["classification"] == "partial_candidate"
    assert result["vlans"]["10"]["present"] is True
    assert result["vlans"]["20"]["present"] is False


@pytest.mark.parametrize("index", [2, 4, 5, 8, 9, 14, 15])
@pytest.mark.parametrize("separator", [False, True])
def test_preserve_surrounding_separator(index: int, separator: bool) -> None:
    lines = block(10) if separator else block(10)[:-1]
    assert (
        classify(insert(*lines, index=index))["classification"] == "partial_candidate"
    )


@pytest.mark.parametrize(
    "old,new",
    [
        ("vlan 1 name DEFAULT-VLAN by port", "vlan 1 name CHANGED by port"),
        (" untagged ethe 1/2/2 1/2/6 1/3/1", " untagged ethe 1/2/2 1/3/1"),
        (" tagged ethe 1/1/48", " tagged ethe 1/1/47"),
        (" spanning-tree", " spanning-tree 802-1w"),
        (
            "username homelab_audit privilege 5 password fixture",
            "username other privilege 5 password fixture",
        ),
        (" port-name standby", " port-name changed"),
        (" mtu 9000", " mtu 1500"),
        ("ip route 0.0.0.0/0 192.168.0.1", "ip route 0.0.0.0/0 192.168.0.2"),
        ("interface ethernet 1/2/6", "interface ethernet 1/2/2"),
    ],
)
def test_any_unrelated_change_rejects(old: str, new: str) -> None:
    running = tuple(new if line == old else line for line in insert(*block(10)))
    with pytest.raises(evidence.Rejected):
        classify(running)


@pytest.mark.parametrize(
    "lines",
    [
        ("vlan 50 name STORAGE by port", "!"),
        ("vlan 10 name WRONG by port", "!"),
        ("vlan 010 name LAB-MGMT by port", "!"),
        (" vlan 10 name LAB-MGMT by port", "!"),
        ("vlan 10 name LAB-MGMT by port", " tagged ethernet 1/2/2 1/2/2", "!"),
        (
            "vlan 10 name LAB-MGMT by port",
            " tagged ethernet 1/2/2",
            " tagged ethernet 1/2/2",
            "!",
        ),
        ("vlan 10 name LAB-MGMT by port", " tagged ethernet 1/1/48", "!"),
        ("vlan 10 name LAB-MGMT by port", " tagged ethernet 1/2/2 to 1/2/6", "!"),
        ("vlan 10 name LAB-MGMT by port", " router-interface ve 10", "!"),
        ("vlan 10 name LAB-MGMT by port", " untagged ethernet 1/2/2", "!"),
        ("vlan 10 name LAB-MGMT by port", "  tagged ethernet 1/2/2", "!"),
        (
            "vlan 10 name LAB-MGMT by port",
            " tagged ethernet 1/2/2",
            " spanning-tree",
            "!",
        ),
        (*block(10), *block(10)),
    ],
)
def test_unrecognized_additions_reject(lines: tuple[str, ...]) -> None:
    with pytest.raises(evidence.Rejected):
        classify(insert(*lines))


def test_saved_candidate_rejects() -> None:
    changed = insert(*block(10))
    with pytest.raises(evidence.Rejected, match="startup must remain exact baseline"):
        classify(changed, changed)


@pytest.mark.parametrize("index", [0, 3, 6, 7, 11, 12])
def test_insertion_inside_existing_stanza_or_before_version_rejects(index: int) -> None:
    with pytest.raises(evidence.Rejected):
        classify(insert(*block(10)[:-1], index=index))


def test_ambiguous_separator_ownership_rejects() -> None:
    # Two added targets and two possible ways to retain the existing delimiter.
    running = (*BASELINE[:8], *block(10), *block(20), *BASELINE[9:])
    with pytest.raises(evidence.Rejected, match="ambiguous insertion"):
        classify(running)


@pytest.mark.parametrize(
    "value",
    [
        "invalid",
        ("end",),
        BASELINE[:-1],
        (*BASELINE, "end"),
        (*BASELINE[:-1], "", "end"),
        (*BASELINE[:-1], "end "),
        (*BASELINE[:-1], 1),
    ],
)
def test_malformed_input_rejects(value: Any) -> None:
    for position in range(3):
        inputs: list[Any] = [BASELINE, BASELINE, BASELINE]
        inputs[position] = value
        with pytest.raises(evidence.Rejected):
            engine._classify_observation(
                *inputs, baseline_sha256=evidence.configuration_hash(BASELINE)
            )


@pytest.mark.parametrize("vlan_id", [1, 132])
def test_private_baseline_still_requires_complete_planner_model(vlan_id: int) -> None:
    changed = tuple(
        line for line in BASELINE if not line.startswith(f"vlan {vlan_id} ")
    )
    with pytest.raises(evidence.Rejected, match="required VLAN"):
        classify(changed, changed, baseline=changed)


def test_observed_ethe_standby_member_preserves_raw_hash() -> None:
    lines = ("vlan 10 name LAB-MGMT by port", " tagged ethe 1/2/6", "!")
    running = insert(*lines)
    result = classify(running)
    assert result["vlans"]["10"]["observed_members"] == ("1/2/6",)
    assert result["vlans"]["10"]["configuration_sha256"] == evidence.configuration_hash(
        lines[:-1]
    )
    assert result["startup_sha256"] == evidence.configuration_hash(BASELINE)
    assert all(not result["vlans"][str(vlan)]["present"] for vlan in (20, 30, 40))


@pytest.mark.parametrize(
    "leaf",
    [
        " tagged eth 1/2/6",
        " tagged et 1/2/6",
        " tagged ethernet1/2/6",
        " tagged ethe 1/1/48",
        " tagged ethe 1/2/6 1/2/6",
    ],
)
def test_ethe_acceptance_does_not_expand_other_syntax_or_members(leaf: str) -> None:
    with pytest.raises(evidence.Rejected):
        classify(insert("vlan 10 name LAB-MGMT by port", leaf, "!"))


def test_duplicate_ports_across_ethe_and_ethernet_reject() -> None:
    with pytest.raises(evidence.Rejected, match="duplicate"):
        classify(
            insert(
                "vlan 10 name LAB-MGMT by port",
                " tagged ethe 1/2/6",
                " tagged ethernet 1/2/6",
                "!",
            )
        )


@pytest.mark.parametrize("drift", ["startup", "unrelated"])
def test_ethe_still_requires_unchanged_startup_and_remainder(drift: str) -> None:
    running = insert("vlan 10 name LAB-MGMT by port", " tagged ethe 1/2/6", "!")
    startup: tuple[str, ...] = BASELINE
    if drift == "startup":
        startup = running
    else:
        running = tuple(
            " port-name changed" if line == " port-name standby" else line
            for line in running
        )
    with pytest.raises(evidence.Rejected):
        classify(running, startup)


def test_captured_two_port_repeated_ethe_leaf() -> None:
    # Exact leaf captured after the second VLAN 10 tag addition on 2026-10-10 UTC.
    lines = (
        "vlan 10 name LAB-MGMT by port",
        " tagged ethe 1/2/2 ethe 1/2/6",
        "!",
    )
    result = classify(insert(*lines))
    assert result["classification"] == "partial_candidate"
    assert result["vlans"]["10"]["observed_members"] == ("1/2/2", "1/2/6")
    assert result["vlans"]["10"]["configuration_sha256"] == evidence.configuration_hash(
        lines[:-1]
    )
    assert result["startup_sha256"] == evidence.configuration_hash(BASELINE)
    assert result["execution_qualified"] is False
    assert result["live_admission"] is False


def test_synthetic_three_port_repeated_ethe_leaf() -> None:
    additions = tuple(
        line
        for vlan_id, name in trunk_plan.TARGET_VLANS
        for line in (
            f"vlan {vlan_id} name {name} by port",
            " tagged ethe 1/2/2 ethe 1/2/6 ethe 1/3/1",
            "!",
        )
    )
    result = classify(insert(*additions))
    assert result["classification"] == "complete_candidate"
    assert all(
        vlan["observed_members"] == trunk_plan.PORTS
        for vlan in result["vlans"].values()
    )
    assert result["execution_qualified"] is False


@pytest.mark.parametrize(
    "leaf",
    [
        " tagged ethe 1/2/2 ethernet 1/2/6",
        " tagged ethernet 1/2/2 ethe 1/2/6",
        " tagged ethe 1/2/2 ethe 1/2/6 1/3/1",
        " tagged ethe 1/2/2 1/2/6 ethe 1/3/1",
        " tagged ethe 1/2/2 ethe",
        " tagged ethe 1/2/2 ethe 1/2/6 trailing",
        " tagged ethe 1/2/2 ethe 1/2/6 to 1/3/1",
        " tagged ethe 1/2/2 ethe 1/1/48",
        " tagged ethe 1/2/2 ethe 1/2/2",
        " tagged ethe 1/2/2 ethe 01/2/6",
    ],
)
def test_repeated_ethe_rejects_malformed_mixed_duplicate_and_outside(leaf: str) -> None:
    with pytest.raises(evidence.Rejected):
        classify(insert("vlan 10 name LAB-MGMT by port", leaf, "!"))


def test_repeated_ethe_duplicate_across_leaves_rejects() -> None:
    with pytest.raises(evidence.Rejected, match="duplicate"):
        classify(
            insert(
                "vlan 10 name LAB-MGMT by port",
                " tagged ethe 1/2/2 ethe 1/2/6",
                " tagged ethernet 1/2/6",
                "!",
            )
        )


@pytest.mark.parametrize("drift", ["startup", "unrelated"])
def test_repeated_ethe_preserves_startup_and_unrelated_checks(drift: str) -> None:
    running = insert(
        "vlan 10 name LAB-MGMT by port", " tagged ethe 1/2/2 ethe 1/2/6", "!"
    )
    startup: tuple[str, ...] = BASELINE
    if drift == "startup":
        startup = running
    else:
        running = tuple(
            " port-name changed" if line == " port-name standby" else line
            for line in running
        )
    with pytest.raises(evidence.Rejected):
        classify(running, startup)
