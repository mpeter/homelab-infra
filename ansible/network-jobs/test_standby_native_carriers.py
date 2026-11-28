"""Counter deltas expose missed snapshot transitions without establishing cause."""

from copy import deepcopy

import pytest

import standby_native_carriers as engine


def sample() -> dict[str, object]:
    # Historical absolute counts need not have a verified additive invariant.
    return {
        "active_slave": "nic0",
        "links": {
            "nic0": {
                "carrier": 1,
                "speed": 10000,
                "carrier_changes": 40,
                "carrier_up_count": 21,
                "carrier_down_count": 17,
            },
            "nic5": {
                "carrier": 1,
                "speed": 40000,
                "carrier_changes": 60,
                "carrier_up_count": 33,
                "carrier_down_count": 25,
            },
        },
    }


def changed(device: str, **deltas: int) -> dict[str, object]:
    raw = sample()
    links = raw["links"]
    assert isinstance(links, dict)
    for field, delta in deltas.items():
        links[device][field] += delta
    return raw


def pair() -> dict[str, object]:
    return changed("nic5", carrier_changes=2, carrier_up_count=1, carrier_down_count=1)


@pytest.mark.parametrize("leaf", [2, 13])
def test_one_missed_standby_pair_at_exact_first_post_boundary(leaf: int) -> None:
    initial = engine.initial(sample())
    result = engine.following(
        initial, pair(), acknowledged_leaf_index=leaf, first_post=True
    )
    assert initial.pair_used is False
    assert result.state.pair_used is True
    assert result.state.pair_leaf_index == leaf
    assert result.transition["kind"] == "standby_counter_pair"
    assert result.transition["standby_counter_deltas"] == {
        "carrier_changes": 2,
        "carrier_up_count": 1,
        "carrier_down_count": 1,
    }
    for flag in ("cause_verified", "physical_failover_verified", "live_admission"):
        assert result.transition[flag] is False
    for index in (None, 0, leaf, 15):
        result = engine.following(
            result.state, pair(), acknowledged_leaf_index=index, first_post=False
        )
        assert result.transition["kind"] == "stable"
        assert result.state.pair_leaf_index == leaf


@pytest.mark.parametrize("leaf", range(16))
def test_stable_counts_allowed_at_all_post_boundaries(leaf: int) -> None:
    result = engine.following(
        engine.initial(sample()),
        sample(),
        acknowledged_leaf_index=leaf,
        first_post=True,
    )
    assert result.transition["kind"] == "stable"
    assert result.state.pair_used is False


@pytest.mark.parametrize("leaf", [leaf for leaf in range(16) if leaf not in (2, 13)])
def test_unrelated_post_ack_pair_rejected(leaf: int) -> None:
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()),
            pair(),
            acknowledged_leaf_index=leaf,
            first_post=True,
        )


@pytest.mark.parametrize("leaf", [None, 2, 5, 10, 13])
def test_pre_leaf_or_subsequent_observation_pair_rejected(leaf: int | None) -> None:
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()),
            pair(),
            acknowledged_leaf_index=leaf,
            first_post=False,
        )


@pytest.mark.parametrize("leaf", [2, 13])
def test_second_pair_rejected_at_same_allowed_leaf(leaf: int) -> None:
    first = engine.following(
        engine.initial(sample()), pair(), acknowledged_leaf_index=leaf, first_post=True
    )
    twice = changed("nic5", carrier_changes=4, carrier_up_count=2, carrier_down_count=2)
    with pytest.raises(engine.Rejected):
        engine.following(
            first.state, twice, acknowledged_leaf_index=leaf, first_post=True
        )


@pytest.mark.parametrize("device", ["nic0", "nic5"])
@pytest.mark.parametrize(
    "deltas",
    [
        {"carrier_changes": -1},
        {"carrier_up_count": -1},
        {"carrier_down_count": -1},
        {"carrier_changes": 1, "carrier_up_count": 1},
        {"carrier_changes": 1, "carrier_down_count": 1},
        {"carrier_changes": 2, "carrier_up_count": 2},
        {"carrier_changes": 2, "carrier_up_count": 1},
        {"carrier_up_count": 1, "carrier_down_count": 1},
        {"carrier_changes": 4, "carrier_up_count": 2, "carrier_down_count": 2},
    ],
)
def test_decrements_one_sided_mismatched_and_multiple_pairs_rejected(
    device: str, deltas: dict[str, int]
) -> None:
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()),
            changed(device, **deltas),
            acknowledged_leaf_index=2,
            first_post=True,
        )


def test_primary_matching_pair_is_never_allowed() -> None:
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()),
            changed(
                "nic0", carrier_changes=2, carrier_up_count=1, carrier_down_count=1
            ),
            acknowledged_leaf_index=2,
            first_post=True,
        )


def malformed_samples() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for device in ("nic0", "nic5"):
        for field in (
            "carrier",
            "speed",
            "carrier_changes",
            "carrier_up_count",
            "carrier_down_count",
        ):
            for value in (True, False, -1, "1", 1.0, None):
                raw = sample()
                links = raw["links"]
                assert isinstance(links, dict)
                links[device][field] = value
                cases.append(raw)
            raw = sample()
            links = raw["links"]
            assert isinstance(links, dict)
            del links[device][field]
            cases.append(raw)
        for field, value in (
            ("carrier", 0),
            ("carrier", 2),
            ("speed", 1000),
            ("extra", 0),
        ):
            raw = sample()
            links = raw["links"]
            assert isinstance(links, dict)
            links[device][field] = value
            cases.append(raw)
    for field in ("active_slave", "links"):
        raw = sample()
        del raw[field]
        cases.append(raw)
    for value in ("nic5", None, 1):
        raw = sample()
        raw["active_slave"] = value
        cases.append(raw)
    raw = sample()
    raw["extra"] = 0
    cases.append(raw)
    for links in ({}, {"nic0": {}}, {"nic0": {}, "nic5": {}, "nic1": {}}, []):
        raw = sample()
        raw["links"] = links
        cases.append(raw)
    return cases


@pytest.mark.parametrize("raw", malformed_samples())
def test_exact_healthy_integer_schema_at_initial_and_following(
    raw: dict[str, object],
) -> None:
    with pytest.raises(engine.Rejected):
        engine.initial(raw)
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()), raw, acknowledged_leaf_index=2, first_post=True
        )


@pytest.mark.parametrize(
    "leaf,first_post", [(None, True), (True, True), (-1, True), (16, True), (2, 1)]
)
def test_invalid_boundary_rejected(leaf: int | None, first_post: bool) -> None:
    with pytest.raises(engine.Rejected):
        engine.following(
            engine.initial(sample()),
            sample(),
            acknowledged_leaf_index=leaf,
            first_post=first_post,
        )


def test_state_keeps_immutable_snapshot_after_input_mutation() -> None:
    raw = sample()
    before = deepcopy(raw)
    state = engine.initial(raw)
    links = raw["links"]
    assert isinstance(links, dict)
    links["nic5"]["carrier_changes"] += 100
    result = engine.following(
        state, before, acknowledged_leaf_index=None, first_post=False
    )
    assert result.transition["kind"] == "stable"
    assert state.baseline.standby.carrier_changes == 60


def test_actual_idle_soak_counter_values_supported_without_admission() -> None:
    raw = sample()
    links = raw["links"]
    assert isinstance(links, dict)
    links["nic0"].update(carrier_changes=24, carrier_up_count=12, carrier_down_count=12)
    links["nic5"].update(carrier_changes=37, carrier_up_count=19, carrier_down_count=18)
    result = engine.following(
        engine.initial(raw), raw, acknowledged_leaf_index=None, first_post=False
    )
    assert result.transition["kind"] == "stable"
    assert result.state.baseline.primary.carrier_changes == 24
    assert result.state.baseline.standby.carrier_changes == 37
    assert result.transition["live_admission"] is False


def test_recorded_tag_and_inverse_tag_pairs_at_distinct_contexts() -> None:
    # Kernel read-back recorded completed nic5 pairs after tag and inverse tag.
    state = engine.initial(sample())
    tagged = engine.following(state, pair(), acknowledged_leaf_index=2, first_post=True)
    assert tagged.state.paired_leaf_indices == (2,)
    stable = engine.following(
        tagged.state, pair(), acknowledged_leaf_index=13, first_post=False
    )
    inverse_sample = changed(
        "nic5", carrier_changes=4, carrier_up_count=2, carrier_down_count=2
    )
    inverse = engine.following(
        stable.state, inverse_sample, acknowledged_leaf_index=13, first_post=True
    )
    assert inverse.state.paired_leaf_indices == (2, 13)
    assert inverse.transition["pair_count"] == 2
    assert inverse.transition["cause_verified"] is False
    assert inverse.transition["physical_failover_verified"] is False


def test_at_most_two_pairs_one_per_observed_acknowledged_leaf() -> None:
    state = engine.initial(sample())
    for count, leaf in enumerate((2, 13), start=1):
        raw = changed(
            "nic5",
            carrier_changes=2 * count,
            carrier_up_count=count,
            carrier_down_count=count,
        )
        observed = engine.following(
            state, raw, acknowledged_leaf_index=leaf, first_post=True
        )
        state = observed.state
        assert observed.transition["pair_count"] == count
    assert state.paired_leaf_indices == (2, 13)
    third = changed("nic5", carrier_changes=6, carrier_up_count=3, carrier_down_count=3)
    for leaf in (2, 13):
        with pytest.raises(engine.Rejected):
            engine.following(
                state, third, acknowledged_leaf_index=leaf, first_post=True
            )
