"""Offline fixtures cannot establish live switch serialization or admission."""

from dataclasses import replace

import pytest

import bond_vlan as engine

BASELINE = (
    f"ver {engine.RELEASE}",
    "username root password fixture-root",
    "username homelab_audit privilege 5 password fixture-audit",
    "!",
    "vlan 1 name DEFAULT-VLAN by port",
    "!",
    *engine.STANZA,
    "interface ethernet 1/2/6",
    " port-name standby",
    "!",
    "end",
)
WRITER = "username temporary_writer privilege 0 password fixture-writer"
RUNNING = (*BASELINE[:3], WRITER, *BASELINE[3:])


def test_exact_removal_and_fixed_help_verified_forms() -> None:
    preview = engine.build_preview(list(RUNNING), list(BASELINE))
    index = RUNNING.index(engine.STANZA[2])
    assert preview.expected_running == RUNNING[:index] + RUNNING[index + 1 :]
    assert preview.removal_index == index
    assert preview.forward_commands == (
        "configure terminal",
        "vlan 132",
        "no untagged ethernet 1/2/6",
        "exit",
        "exit",
    )
    assert preview.inverse_commands == (
        "configure terminal",
        "vlan 132",
        "untagged ethernet 1/2/6",
        "exit",
        "exit",
    )
    result = engine.classify_configuration(preview, preview.expected_running, BASELINE)
    assert result["classification"] == "exact_removal"
    assert result["removed_line"] == " untagged ethe 1/2/6"
    assert result["original_running_sha256"] == engine.configuration_hash(RUNNING)
    assert result["original_startup_sha256"] == engine.configuration_hash(BASELINE)
    assert result["after_running_sha256"] == engine.configuration_hash(
        preview.expected_running
    )
    for flag in (
        "live_admission",
        "apply_enabled",
        "task_complete",
        "observed_serialization_verified",
        "default_vlan_membership_verified",
    ):
        assert result[flag] is False
        assert getattr(preview, flag) is False
    assert preview.status == "diagnostic_unverified"


def test_original_and_startup_drift_are_not_removal() -> None:
    preview = engine.build_preview(RUNNING, BASELINE)
    assert (
        engine.classify_configuration(preview, RUNNING, BASELINE)["classification"]
        == "unchanged"
    )
    for startup in (RUNNING, preview.expected_running):
        result = engine.classify_configuration(
            preview, preview.expected_running, startup
        )
        assert result["classification"] == "uncertain"
        assert result["exact_removal_configuration_only"] is False


@pytest.mark.parametrize(
    "old,new",
    [
        ("vlan 132 name DEFAULT-DECKPIN by port", "vlan 132 name Changed by port"),
        (" tagged ethe 1/1/48", " tagged ethe 1/1/47"),
        (" spanning-tree", " spanning-tree 802-1w"),
        (" port-name standby", " port-name changed"),
        (WRITER, "username temporary_writer privilege 5 password fixture-writer"),
        ("vlan 1 name DEFAULT-VLAN by port", "vlan 1 name Changed by port"),
    ],
)
def test_every_other_line_must_be_preserved(old: str, new: str) -> None:
    preview = engine.build_preview(RUNNING, BASELINE)
    changed = tuple(new if line == old else line for line in preview.expected_running)
    assert (
        engine.classify_configuration(preview, changed, BASELINE)["classification"]
        == "uncertain"
    )
    assert (
        engine.accept_inverse(
            preview, tuple(new if line == old else line for line in RUNNING), BASELINE
        )
        is False
    )


def test_no_hidden_line_order_separator_or_membership_normalization() -> None:
    preview = engine.build_preview(RUNNING, BASELINE)
    expected = preview.expected_running
    index = expected.index(engine.STANZA[0])
    changed_cases = (
        (*expected[:1], expected[2], expected[1], *expected[3:]),
        (*expected[: index + 2], *expected[index + 3 :]),
        (*expected[:-1], "!", "end"),
        tuple(
            " tagged ethernet 1/1/48" if line == engine.STANZA[1] else line
            for line in expected
        ),
        (*expected[:-1], "vlan 1", " untagged ethe 1/2/6", "!", "end"),
    )
    for changed in changed_cases:
        result = engine.classify_configuration(preview, changed, BASELINE)
        assert result["classification"] == "uncertain"
        assert result["exact_removal_configuration_only"] is False
    with pytest.raises(engine.Rejected):
        engine.classify_configuration(
            preview, [line + " " for line in expected], list(BASELINE)
        )


def test_inverse_requires_entire_account_only_baseline() -> None:
    preview = engine.build_preview(RUNNING, BASELINE)
    assert engine.accept_inverse(preview, list(RUNNING), list(BASELINE))
    assert not engine.accept_inverse(preview, BASELINE, BASELINE)
    assert not engine.accept_inverse(preview, RUNNING, RUNNING)
    assert not engine.accept_inverse(preview, preview.expected_running, BASELINE)
    assert not engine.accept_inverse(preview, RUNNING, (*BASELINE[:-1], "!", "end"))


@pytest.mark.parametrize(
    "extra",
    [
        engine.STANZA,
        ("vlan 132 name Other by port", "!"),
        (" vlan 132 name DEFAULT-DECKPIN by port", "!"),
        ("vlan 133 name Other by port", " tagged ethe 1/2/6", "!"),
        ("vlan 133 name Other by port", " untagged ethe 1/2/6 1/2/7", "!"),
        ("vlan 133 name Other by port", " tagged ethe 1/2/1 to 1/2/10", "!"),
        ("vlan 133 name Other by port", " tagged ethe all", "!"),
    ],
)
def test_ambiguous_stanzas_and_other_memberships_rejected(
    extra: tuple[str, ...],
) -> None:
    changed = (*BASELINE[:-1], *extra, "end")
    with pytest.raises(engine.Rejected):
        engine.build_preview(changed, BASELINE)
    with pytest.raises(engine.Rejected):
        engine.build_preview(BASELINE, changed)


@pytest.mark.parametrize(
    "leaf",
    [
        " untagged ethe 1/2/6 1/2/7",
        " untagged ethernet 1/2/6",
        "  untagged ethe 1/2/6",
        " tagged ethe 1/2/6",
    ],
)
def test_fixed_target_stanza_requires_exact_leaf(leaf: str) -> None:
    changed = tuple(leaf if line == engine.STANZA[2] else line for line in BASELINE)
    with pytest.raises(engine.Rejected):
        engine.build_preview(changed, BASELINE)


def test_unrelated_explicit_and_range_memberships_preserved() -> None:
    baseline = (
        *BASELINE[:-1],
        "vlan 133 name Other by port",
        " tagged ethe 1/1/1 to 1/1/47 1/2/7",
        "!",
        "end",
    )
    preview = engine.build_preview(baseline, baseline)
    assert (
        engine.classify_configuration(preview, preview.expected_running, baseline)[
            "exact_removal_configuration_only"
        ]
        is True
    )


def test_fixed_identity_boundaries_and_preview_drift() -> None:
    for kwargs in ({"model": "ICX6450"}, {"release": "other"}):
        with pytest.raises(engine.Rejected):
            engine.build_preview(BASELINE, BASELINE, **kwargs)
    for changed in (
        BASELINE[1:],
        BASELINE[:-1],
        (*BASELINE[:-1], "end", "end"),
        ("ver other", *BASELINE[1:]),
    ):
        with pytest.raises(engine.Rejected):
            engine.build_preview(changed, BASELINE)
    preview = engine.build_preview(BASELINE, BASELINE)
    for drift in (
        replace(preview, expected_running=BASELINE),
        replace(preview, live_admission=True),
        replace(preview, inverse_commands=("write memory",)),
    ):
        with pytest.raises(engine.Rejected):
            engine.classify_configuration(drift, BASELINE, BASELINE)
        with pytest.raises(engine.Rejected):
            engine.accept_inverse(drift, BASELINE, BASELINE)
