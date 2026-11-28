"""Pure standby carrier-counter checks; the caller owns acknowledgement evidence."""

from dataclasses import dataclass

ACKNOWLEDGED_LEAVES = (2, 13)
COUNTER_FIELDS = ("carrier_changes", "carrier_up_count", "carrier_down_count")
LINK_FIELDS = frozenset((*COUNTER_FIELDS, "carrier", "speed"))


class Rejected(ValueError):
    """Reject unsupported samples or counter changes without claiming their cause."""


@dataclass(frozen=True)
class Link:
    carrier_changes: int
    carrier_up_count: int
    carrier_down_count: int
    carrier: int
    speed: int


@dataclass(frozen=True)
class Sample:
    primary: Link
    standby: Link


@dataclass(frozen=True)
class State:
    baseline: Sample
    previous: Sample
    pair_used: bool = False
    pair_leaf_index: int | None = None
    paired_leaf_indices: tuple[int, ...] = ()


@dataclass(frozen=True)
class Observation:
    state: State
    transition: dict[str, object]


def _link(raw: object, *, speed: int) -> Link:
    if type(raw) is not dict or set(raw) != LINK_FIELDS:
        raise Rejected("exact carrier link schema required")
    if any(type(value) is not int or value < 0 for value in raw.values()):
        raise Rejected("carrier link fields require nonnegative integers")
    if raw["carrier"] != 1 or raw["speed"] != speed:
        raise Rejected("both accepted carriers and speeds required")
    return Link(
        raw["carrier_changes"],
        raw["carrier_up_count"],
        raw["carrier_down_count"],
        raw["carrier"],
        raw["speed"],
    )


def _sample(raw: object) -> Sample:
    if type(raw) is not dict or set(raw) != {"active_slave", "links"}:
        raise Rejected("exact carrier sample schema required")
    if raw["active_slave"] != "nic0":
        raise Rejected("primary must remain active")
    links = raw["links"]
    if type(links) is not dict or set(links) != {"nic0", "nic5"}:
        raise Rejected("exact primary and standby links required")
    return Sample(_link(links["nic0"], speed=10000), _link(links["nic5"], speed=40000))


def initial(sample: object) -> State:
    """Accept healthy normalized integers; historical absolute sums are unverified."""
    observed = _sample(sample)
    return State(observed, observed)


def following(
    state: State,
    sample: object,
    *,
    acknowledged_leaf_index: int | None,
    first_post: bool,
) -> Observation:
    """Allow one standby down/up pair per allowed leaf at its first post-ack boundary.

    Stable counters may recur at any boundary. The caller must bind leaf index and
    first-post status to its actual successful transport acknowledgement; this
    pure check cannot establish causation, acknowledgement, or physical failover.
    """
    if (
        type(first_post) is not bool
        or (
            acknowledged_leaf_index is not None
            and (
                type(acknowledged_leaf_index) is not int
                or not 0 <= acknowledged_leaf_index < 16
            )
        )
        or (first_post and acknowledged_leaf_index is None)
    ):
        raise Rejected("valid caller-owned observation boundary required")
    current = _sample(sample)
    if current.primary != state.baseline.primary:
        raise Rejected("primary carrier counters changed")
    previous = state.previous.standby
    standby = current.standby
    deltas = (
        standby.carrier_changes - previous.carrier_changes,
        standby.carrier_up_count - previous.carrier_up_count,
        standby.carrier_down_count - previous.carrier_down_count,
    )
    paired = deltas == (2, 1, 1)
    if deltas != (0, 0, 0) and not (
        paired
        and acknowledged_leaf_index not in state.paired_leaf_indices
        and first_post
        and acknowledged_leaf_index in ACKNOWLEDGED_LEAVES
    ):
        raise Rejected("unexpected standby carrier counter transition")
    next_state = State(
        state.baseline,
        current,
        state.pair_used or paired,
        acknowledged_leaf_index if paired else state.pair_leaf_index,
        (
            (*state.paired_leaf_indices, acknowledged_leaf_index)
            if paired and acknowledged_leaf_index is not None
            else state.paired_leaf_indices
        ),
    )
    return Observation(
        next_state,
        {
            "kind": "standby_counter_pair" if paired else "stable",
            "acknowledged_leaf_index": acknowledged_leaf_index,
            "first_post": first_post,
            "standby_counter_deltas": dict(zip(COUNTER_FIELDS, deltas, strict=True)),
            "pair_used": next_state.pair_used,
            "pair_leaf_index": next_state.pair_leaf_index,
            "paired_leaf_indices": list(next_state.paired_leaf_indices),
            "pair_count": len(next_state.paired_leaf_indices),
            "cause_verified": False,
            "physical_failover_verified": False,
            "live_admission": False,
        },
    )
