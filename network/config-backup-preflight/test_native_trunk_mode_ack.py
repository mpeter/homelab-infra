"""Mode-specific command boundaries preserve complete asynchronous diagnostics."""

import json
import re
import time

import pytest

from test_native_trunk_resident import Controller, resident


MODES = sorted({step.before for step in resident.plan.FORWARD + resident.plan.INVERSE})
STEPS = [
    (steps, index)
    for steps in (resident.plan.FORWARD, resident.plan.INVERSE)
    for index in range(len(steps))
]


def prompt(pattern):
    return re.sub(r"\\(.)", r"\1", pattern.replace("(?:SSH@)?", "")).encode("ascii")


@pytest.fixture
def runner(tmp_path):
    tmp_path.chmod(0o700)
    controller = Controller(tmp_path)
    before = controller.state()
    owned = resident.capture.OwnedFile(tmp_path)
    controller.owned, controller.logging = owned, True
    return resident.Runner(
        controller, tmp_path, before, owned, lambda: False, time.monotonic() + 1800
    )


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("row", resident.capture.POE_ROWS)
def test_mode_offset_preserves_every_known_row_split(mode, row):
    prefix = b"historical\r\n" + prompt(mode)
    data = row.encode("ascii")
    for split in range(1, len(data) + 1):
        raw = prefix + data[:split]
        assert resident.read_offset(raw, mode) == len(prefix)
        foreign = prefix + b"unknown" + data[:split]
        assert resident.read_offset(foreign, mode) == len(foreign)


@pytest.mark.parametrize("steps,index", STEPS)
def test_actual_send_checkpoint_keeps_every_row_split(
    runner, monkeypatch, steps, index
):
    step = steps[index]
    runner.sequence, runner.next_index = steps, index

    def append(raw):
        with runner.owned.path.open("ab") as stream:
            stream.write(raw)

    for row in resident.capture.POE_ROWS:
        data = row.encode("ascii")
        for split in range(1, len(data) + 1):
            append(b"\r\n" + prompt(step.before) + data[:split])
            runner.next_index = index

            def dispatch(actual, steps=None, read=False):
                assert actual == index and not read
                append(
                    data[split:]
                    + b"\r\n"
                    + step.command.encode()
                    + b"\r\n"
                    + prompt(step.after)
                )

            monkeypatch.setattr(runner.controller, "dispatch", dispatch)
            runner.send(steps, index, runner.deadline)
            assert runner.next_index == index + 1 and not runner.unknown
            events = sorted(runner.runtime.glob("event-*-intent.json"))
            intent = json.loads(events[-1].read_bytes())
            assert runner.owned.path.read_bytes()[intent["offset"] :].startswith(data)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "bad", [b"\x01", b"\x08", b"\x1b", b"\x7f", b"foreign#\n", b"unknown row\n"]
)
def test_fresh_bad_ack_after_known_split_cannot_be_hidden(
    runner, monkeypatch, mode, bad
):
    steps, index = next(
        (steps, index) for steps, index in STEPS if steps[index].before == mode
    )
    step = steps[index]
    data = resident.capture.POE_ROWS[0].encode("ascii")
    split = len(data) // 2
    runner.sequence, runner.next_index = steps, index
    runner.owned.path.write_bytes(prompt(mode) + data[:split])

    def dispatch(*args, **kwargs):
        with runner.owned.path.open("ab") as stream:
            stream.write(
                data[split:]
                + b"\n"
                + step.command.encode()
                + b"\n"
                + bad
                + prompt(step.after)
            )

    monkeypatch.setattr(runner.controller, "dispatch", dispatch)
    with pytest.raises(resident.Rejected):
        runner.send(steps, index, runner.deadline)
    assert runner.unknown and runner.next_index == index
    assert not list(runner.runtime.glob("event-*-ack.json"))


@pytest.mark.parametrize(
    "raw",
    [
        b"foreignheadwater(config-vlan-10)#PoE ",
        b"headwater(config)#PoE ",
        b"headwater(config-vlan-10)#\x08PoE ",
    ],
)
def test_wrong_mode_foreign_prompt_and_control_do_not_rewind(raw):
    assert resident.read_offset(raw, r"(?:SSH@)?headwater\(config-vlan-10\)#") == len(
        raw
    )


# Captured command10 intent cut31 bytes into the row following the VLAN10 prompt.
FAILED_COMMAND10_PREFIX = b"vlan 10\r\n\rheadwater(config-vlan-10)#"
FAILED_COMMAND10_ROW = b"PoE Info: Resetting module in slot 1....completed."
FAILED_COMMAND10_RESPONSE = (
    FAILED_COMMAND10_ROW
    + b"\n\rPoE Error: Device 0 failed to start on PoE module."
    + b"\n\rPoE Error: Device 1 failed to start on PoE module."
    + b"\n\rtagged ethernet 1/2/2\r\n\r"
    + b"Added tagged port(s) ethe 1/2/2 to port-vlan 10."
    + b"\n\rheadwater(config-vlan-10)#"
)


def test_actual_command10_capture_keeps_row_before_acknowledgement():
    step = resident.plan.FORWARD[10]
    prefix = FAILED_COMMAND10_PREFIX + FAILED_COMMAND10_ROW[:31]
    offset = resident.read_offset(prefix, step.before)
    assert offset == len(FAILED_COMMAND10_PREFIX)
    assert resident.read_offset(prefix) == len(prefix)
    completed = FAILED_COMMAND10_PREFIX + FAILED_COMMAND10_RESPONSE
    assert resident.acknowledgement_lines(
        completed[offset:], step.after, command=step.command
    ) == [
        "tagged ethernet 1/2/2",
        "Added tagged port(s) ethe 1/2/2 to port-vlan 10.",
        "headwater(config-vlan-10)#",
    ]
