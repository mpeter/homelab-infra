"""Fixed standby VLAN preview and exact configuration-only acceptance."""

from dataclasses import dataclass
import hashlib
import re

MODEL = "ICX6610-48P"
RELEASE = "08.0.30uT7f3"
PORT = "1/2/6"
STANZA = (
    "vlan 132 name DEFAULT-DECKPIN by port",
    " tagged ethe 1/1/48",
    " untagged ethe 1/2/6",
    " spanning-tree",
    "!",
)
FORWARD_COMMANDS = (
    "configure terminal",
    "vlan 132",
    "no untagged ethernet 1/2/6",
    "exit",
    "exit",
)
INVERSE_COMMANDS = (
    "configure terminal",
    "vlan 132",
    "untagged ethernet 1/2/6",
    "exit",
    "exit",
)
LIMITATIONS = (
    "pure classification does not establish baseline authorization",
    "real serialization and default VLAN membership remain unverified",
    "configuration acceptance does not establish live admission or task completion",
)


class Rejected(ValueError):
    """Reject ambiguous inputs without echoing configuration or credentials."""


def _lines(value: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)) or any(
        not isinstance(line, str)
        or not line
        or not line.isascii()
        or re.search(r"[^\x20-\x7e]", line)
        or line != line.rstrip()
        for line in value
    ):
        raise Rejected("canonical ordered configuration lines required")
    lines = tuple(value)
    if (
        not lines
        or lines[0] not in (f"ver {RELEASE}", f"version {RELEASE}")
        or lines[-1] != "end"
        or any(re.match(r"(?:ver|version|end)\b", line) for line in lines[1:-1])
    ):
        raise Rejected("configuration boundaries or release")
    return lines


def configuration_hash(lines: tuple[str, ...]) -> str:
    return hashlib.sha256(("\n".join(lines) + "\n").encode("ascii")).hexdigest()


def _target_index(lines: tuple[str, ...], *, original: bool) -> int:
    starts = [
        index
        for index, line in enumerate(lines)
        if re.match(r"vlan\s+0*132\b", line.lstrip())
    ]
    if len(starts) != 1:
        raise Rejected("ambiguous VLAN 132 stanza")
    start = starts[0]
    expected = STANZA if original else STANZA[:2] + STANZA[3:]
    if lines[start : start + len(expected)] != expected:
        raise Rejected("unexpected VLAN 132 stanza")
    # Parse only membership syntax needed to exclude this fixed port, including ranges.
    for index, line in enumerate(lines):
        if not re.match(r"(?:un)?tagged\b", line.lstrip()):
            continue
        match = re.fullmatch(r" (?:un)?tagged (?:ethe|ethernet) (.+)", line)
        if match is None:
            raise Rejected("ambiguous VLAN membership")
        tokens = match.group(1).split(" ")
        cursor = 0
        contains_target = False
        while cursor < len(tokens):
            token = tokens[cursor]
            if not re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*/[1-9][0-9]*", token):
                raise Rejected("ambiguous VLAN membership")
            contains_target |= token == PORT
            if cursor + 1 < len(tokens) and tokens[cursor + 1] == "to":
                if cursor + 2 >= len(tokens):
                    raise Rejected("ambiguous VLAN membership range")
                upper = tokens[cursor + 2]
                if not re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*/[1-9][0-9]*", upper):
                    raise Rejected("ambiguous VLAN membership range")
                low_parts = tuple(map(int, token.split("/")))
                high_parts = tuple(map(int, upper.split("/")))
                if low_parts[:2] != high_parts[:2] or low_parts > high_parts:
                    raise Rejected("ambiguous VLAN membership range")
                contains_target |= low_parts <= (1, 2, 6) <= high_parts
                cursor += 3
            else:
                cursor += 1
            if contains_target and not (original and index == start + 2):
                raise Rejected("other standby port membership or tagging")
    return start + 2


@dataclass(frozen=True)
class Preview:
    before_running: tuple[str, ...]
    before_startup: tuple[str, ...]
    expected_running: tuple[str, ...]
    removal_index: int
    model: str = MODEL
    release: str = RELEASE
    forward_commands: tuple[str, ...] = FORWARD_COMMANDS
    inverse_commands: tuple[str, ...] = INVERSE_COMMANDS
    status: str = "diagnostic_unverified"
    live_admission: bool = False
    apply_enabled: bool = False
    task_complete: bool = False
    observed_serialization_verified: bool = False
    default_vlan_membership_verified: bool = False
    limitations: tuple[str, ...] = LIMITATIONS


def build_preview(
    before_running: tuple[str, ...] | list[str],
    before_startup: tuple[str, ...] | list[str],
    *,
    model: str = MODEL,
    release: str = RELEASE,
) -> Preview:
    """Predict only removal of the fixed untagged leaf; authorize no execution."""
    if model != MODEL or release != RELEASE:
        raise Rejected("unsupported fixed target")
    before, startup = _lines(before_running), _lines(before_startup)
    index = _target_index(before, original=True)
    _target_index(startup, original=True)
    return Preview(before, startup, before[:index] + before[index + 1 :], index)


def _validate_preview(preview: Preview) -> None:
    expected = build_preview(
        preview.before_running,
        preview.before_startup,
        model=preview.model,
        release=preview.release,
    )
    if preview != expected:
        raise Rejected("preview drift")


def classify_configuration(
    preview: Preview,
    after_running: tuple[str, ...] | list[str],
    after_startup: tuple[str, ...] | list[str],
) -> dict[str, object]:
    """Accept only the exact unsaved removal, preserving every other ordered line."""
    _validate_preview(preview)
    after, startup = _lines(after_running), _lines(after_startup)
    exact = after == preview.expected_running and startup == preview.before_startup
    unchanged = after == preview.before_running and startup == preview.before_startup
    return {
        "scope": "configuration_only",
        "classification": "exact_removal"
        if exact
        else "unchanged"
        if unchanged
        else "uncertain",
        "exact_removal_configuration_only": exact,
        "predicted_match": after == preview.expected_running,
        "removed_line": STANZA[2] if exact else None,
        "removal_index": preview.removal_index if exact else None,
        "original_running_sha256": configuration_hash(preview.before_running),
        "original_startup_sha256": configuration_hash(preview.before_startup),
        "after_running_sha256": configuration_hash(after),
        "after_startup_sha256": configuration_hash(startup),
        "live_admission": False,
        "apply_enabled": False,
        "task_complete": False,
        "observed_serialization_verified": False,
        "default_vlan_membership_verified": False,
        "limitations": LIMITATIONS,
    }


def accept_inverse(
    preview: Preview,
    restored_running: tuple[str, ...] | list[str],
    restored_startup: tuple[str, ...] | list[str],
) -> bool:
    """Require the entire original account-only running and startup anchors."""
    _validate_preview(preview)
    return (
        _lines(restored_running) == preview.before_running
        and _lines(restored_startup) == preview.before_startup
    )
