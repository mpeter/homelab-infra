"""Offline fixtures exercise rejection; they cannot qualify switch execution."""

from dataclasses import asdict
from pathlib import Path
import re

import pytest

import port_description as evidence
import trunk_plan as engine

BASELINE = (
    f"ver {engine.RELEASE}",
    "!",
    "vlan 1 name DEFAULT-VLAN by port",
    "!",
    "vlan 132 name DEFAULT-DECKPIN by port",
    " tagged ethe 1/1/48",
    " spanning-tree",
    "!",
    "interface ethernet 1/2/6",
    " port-name standby",
    "!",
    "end",
)


def fixture_plan(
    running: tuple[str, ...] = BASELINE,
    startup: tuple[str, ...] = BASELINE,
    *,
    baseline: tuple[str, ...] = BASELINE,
) -> engine.Plan:
    return engine._build_plan(
        running,
        startup,
        baseline_sha256=evidence.configuration_hash(baseline),
        model=engine.MODEL,
        release=engine.RELEASE,
    )


def test_commands_match_reviewed_forward_block_and_are_diagnostic() -> None:
    plan = fixture_plan()
    preview_path = (
        Path(__file__).resolve().parents[2] / "network/brocade/vlan-trunk-commands.md"
    )
    blocks = re.findall(
        r"```text\n(.*?)\n```", preview_path.read_text(encoding="utf-8"), re.S
    )
    assert plan.forward_commands == tuple(blocks[0].splitlines())
    assert len(plan.forward_commands) == 22
    assert not any(
        "write" in command or "vlan 50" in command for command in plan.forward_commands
    )
    assert not any("interface" in command for command in plan.forward_commands)
    assert asdict(plan)["live_admission"] is False
    assert asdict(plan)["execution_qualified"] is False
    assert plan.status == "diagnostic_unverified"
    assert not hasattr(plan, "expected_running")
    assert not hasattr(plan, "inverse_commands")


def test_public_api_cannot_replace_actual_baseline_with_fixture() -> None:
    assert (
        engine.BASELINE_SHA256
        == "8ba673bd4d2c842085b4fba39ff278192352c69926ab0c1c6b1c362edcfac2cd"
    )
    with pytest.raises(evidence.Rejected, match="baseline drift"):
        engine.build_plan(BASELINE, BASELINE)


def test_unrelated_configuration_drift_is_rejected() -> None:
    changed = tuple(
        " port-name changed" if line == " port-name standby" else line
        for line in BASELINE
    )
    with pytest.raises(evidence.Rejected, match="baseline drift"):
        fixture_plan(changed, changed)


def test_running_startup_mismatch_is_rejected() -> None:
    changed = (*BASELINE[:-1], "!", "end")
    with pytest.raises(evidence.Rejected, match="running and startup differ"):
        fixture_plan(BASELINE, changed)


@pytest.mark.parametrize("vlan_id", [1, 132])
def test_required_vlan_absence_is_rejected_even_with_matching_hash(
    vlan_id: int,
) -> None:
    changed = tuple(
        line for line in BASELINE if not line.startswith(f"vlan {vlan_id} ")
    )
    with pytest.raises(evidence.Rejected, match="required VLAN"):
        fixture_plan(changed, changed, baseline=changed)


@pytest.mark.parametrize("vlan_id", [10, 20, 30, 40])
def test_existing_target_vlan_is_rejected_even_with_matching_hash(vlan_id: int) -> None:
    changed = (*BASELINE[:-1], f"vlan {vlan_id} name EXISTING by port", "!", "end")
    with pytest.raises(evidence.Rejected, match="target VLAN already exists"):
        fixture_plan(changed, changed, baseline=changed)


@pytest.mark.parametrize(
    "model,release", [("ICX6450", engine.RELEASE), (engine.MODEL, "08.0.30t")]
)
def test_target_identity_mismatch_is_rejected(model: str, release: str) -> None:
    with pytest.raises(evidence.Rejected, match="unsupported fixed target"):
        engine.build_plan(BASELINE, BASELINE, model=model, release=release)


def test_wrong_configuration_release_and_incomplete_captures_are_rejected() -> None:
    for changed in (("ver 08.0.30t", *BASELINE[1:]), BASELINE[:-1], (*BASELINE, "end")):
        with pytest.raises(evidence.Rejected):
            fixture_plan(changed, changed, baseline=changed)


@pytest.mark.parametrize(
    "heading",
    [
        " vlan 10 name EXISTING by port",
        "vlan 010 name EXISTING by port",
        "vlan 10",
        "vlan 132 name DUPLICATE by port",
    ],
)
def test_ambiguous_or_duplicate_vlan_stanzas_rejected(heading: str) -> None:
    changed = (*BASELINE[:-1], heading, "!", "end")
    with pytest.raises(evidence.Rejected, match="VLAN stanza"):
        fixture_plan(changed, changed, baseline=changed)


def test_noncanonical_input_is_not_silently_normalized() -> None:
    for changed in (
        (*BASELINE[:2], "", *BASELINE[2:]),
        tuple(line + " " for line in BASELINE),
    ):
        with pytest.raises(evidence.Rejected, match="canonical"):
            fixture_plan(changed, changed, baseline=changed)
