"""Captured tagged acknowledgement and synthetic transport boundary checks."""

from collections import deque
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trunk_writer as trunk  # noqa: E402


class Channel:
    closed = False

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.responses: deque[bytes] = deque()
        self.mode = ""
        self.response: str | None = None
        self.failure: Exception | None = None
        self.timeout = False

    def sendall(self, command: str) -> None:
        self.sent.append(command)
        if self.failure is not None:
            raise self.failure
        if self.timeout:
            self.closed = True
            return
        leaf = command.removesuffix("\r")
        if leaf == "configure terminal":
            self.mode = "(config)"
        elif leaf.startswith("vlan "):
            self.mode = "(config-vlan-" + leaf.split()[1] + ")"
        elif leaf == "exit":
            self.mode = "(config)" if self.mode.startswith("(config-vlan-") else ""
        response = self.response
        if response is None:
            response = leaf + "\r\n"
            if leaf.startswith("tagged ethernet "):
                port = leaf.removeprefix("tagged ethernet ")
                vlan = self.mode.removeprefix("(config-vlan-").removesuffix(")")
                response += f"Added tagged port(s) ethe {port} to port-vlan {vlan}.\r\n"
            response += "SSH@headwater" + self.mode + "#"
        self.responses.append(response.encode("ascii"))

    def recv_ready(self) -> bool:
        return bool(self.responses)

    def recv(self, size: int) -> bytes:
        return self.responses.popleft()


Session = tuple[trunk.TrunkWriter, Channel]


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.setattr(trunk.transport._syntax.time, "sleep", lambda seconds: None)
    channel = Channel()
    return trunk.TrunkWriter(
        SimpleNamespace(channel=channel, save=lambda raw: None)
    ), channel


def test_exact_sequence_and_same_callback_before_every_send(session: Session) -> None:
    writer, channel = session
    states: list[int] = []

    def before_send() -> None:
        states.append(len(channel.sent))

    assert not writer.complete and not writer.uncertain
    for index in range(1, 23):
        assert writer.next_index == index
        writer.send(index, before_send)
    assert states == list(range(22))
    assert channel.sent == [command + "\r" for command in trunk.COMMANDS]
    assert len(channel.sent) == 22
    assert channel.mode == ""
    assert writer.complete and not writer.uncertain
    assert not trunk.EXECUTION_QUALIFIED
    with pytest.raises(trunk.Rejected):
        writer.send(23, before_send)
    assert len(channel.sent) == 22


CAPTURED_TAGGED_RESPONSE = (
    "tagged ethernet 1/2/6\r\n"
    "Added tagged port(s) ethe 1/2/6 to port-vlan 10.\r\n"
    "SSH@headwater(config-vlan-10)#"
)
TAGGED_INDICES = [
    index
    for index, command in enumerate(trunk.COMMANDS, start=1)
    if command.startswith("tagged ethernet ")
]


def test_captured_firmware_acknowledgement_replay(session: Session) -> None:
    normalized = trunk.transport._syntax.normalized(CAPTURED_TAGGED_RESPONSE)
    trunk.validate_response(4, normalized)
    writer, channel = session
    for index in range(1, 4):
        writer.send(index, lambda: None)
    channel.response = CAPTURED_TAGGED_RESPONSE
    writer.send(4, lambda: None)
    assert writer.next_index == 5 and not writer.uncertain
    assert not trunk.EXECUTION_QUALIFIED


@pytest.mark.parametrize("index", TAGGED_INDICES)
def test_every_fixed_tagged_command_requires_matching_port_and_vlan(index: int) -> None:
    command = trunk.COMMANDS[index - 1]
    port = command.split()[-1]
    vlan = (index - 2) // 5 * 10 + 10
    body = f"{command}\nAdded tagged port(s) ethe {port} to port-vlan {vlan}.\n"
    prompt = f"SSH@headwater(config-vlan-{vlan})#"
    trunk.validate_response(index, body + prompt)
    for invalid in (
        command + "\n" + prompt,
        body.replace(f"ethe {port}", "ethe 1/2/99") + prompt,
        body.replace(f"port-vlan {vlan}.", "port-vlan 999.") + prompt,
    ):
        with pytest.raises(trunk.Rejected):
            trunk.validate_response(index, invalid)


@pytest.mark.parametrize(
    "response",
    [
        CAPTURED_TAGGED_RESPONSE.replace(
            "Added tagged port(s) ethe 1/2/6 to port-vlan 10.\r\n", ""
        ),
        CAPTURED_TAGGED_RESPONSE.replace("ethe 1/2/6", "ethe 1/2/2"),
        CAPTURED_TAGGED_RESPONSE.replace("port-vlan 10.", "port-vlan 20."),
        CAPTURED_TAGGED_RESPONSE.replace("ethernet 1/2/6", "ethernet 1/2/2"),
        CAPTURED_TAGGED_RESPONSE.replace(
            "SSH@", "Added tagged port(s) ethe 1/2/6 to port-vlan 10.\r\nSSH@"
        ),
        CAPTURED_TAGGED_RESPONSE.replace("SSH@", "unexpected output\r\nSSH@"),
        CAPTURED_TAGGED_RESPONSE.replace("SSH@", "Error: rejected\r\nSSH@"),
        CAPTURED_TAGGED_RESPONSE.replace("SSH@", "\r\nSSH@"),
        CAPTURED_TAGGED_RESPONSE + "write memory",
        CAPTURED_TAGGED_RESPONSE.replace("(config-vlan-10)", "(config-vlan-20)"),
        CAPTURED_TAGGED_RESPONSE.replace("(config-vlan-10)", "(config)"),
        CAPTURED_TAGGED_RESPONSE.replace("(config-vlan-10)", ""),
    ],
)
def test_tagged_acknowledgement_mismatch_latches_without_retry(
    session: Session, response: str
) -> None:
    writer, channel = session
    for index in range(1, 4):
        writer.send(index, lambda: None)
    channel.response = response
    channel.closed = True
    with pytest.raises(trunk.Rejected):
        writer.send(4, lambda: None)
    assert writer.next_index == 4 and writer.uncertain
    with pytest.raises(trunk.Rejected):
        writer.send(4, lambda: None)
    assert channel.sent == [command + "\r" for command in trunk.COMMANDS[:4]]


@pytest.mark.parametrize(
    "index", [0, -1, 2, 23, True, False, "1", "write memory", None]
)
def test_bad_index_latches_without_callback_or_send(
    session: Session, index: Any
) -> None:
    writer, channel = session
    calls: list[int] = []
    with pytest.raises(trunk.Rejected):
        writer.send(index, lambda: calls.append(1))
    assert calls == [] and channel.sent == []
    assert writer.uncertain
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert channel.sent == []


def test_repeated_index_cannot_resend(session: Session) -> None:
    writer, channel = session
    writer.send(1, lambda: None)
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert channel.sent == ["configure terminal\r"]
    assert writer.uncertain and writer.next_index == 2


def test_callback_failure_latches_without_send(session: Session) -> None:
    writer, channel = session

    def fail() -> None:
        raise OSError("intent unavailable")

    with pytest.raises(OSError):
        writer.send(1, fail)
    assert channel.sent == [] and writer.uncertain
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert channel.sent == []


@pytest.mark.parametrize("result", [True, "done", 0])
def test_non_none_callback_result(session: Session, result: object) -> None:
    writer, channel = session
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: result)
    assert channel.sent == [] and writer.uncertain


def test_coroutine_callback_rejected_without_invocation(session: Session) -> None:
    writer, channel = session
    calls: list[int] = []

    async def callback() -> None:
        calls.append(1)

    with pytest.raises(trunk.Rejected):
        writer.send(1, callback)
    assert calls == [] and channel.sent == [] and writer.uncertain


def test_returned_coroutine_closed(session: Session) -> None:
    writer, channel = session

    async def deferred() -> None:
        pass

    result = deferred()
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: result)
    assert getattr(result, "cr_frame") is None
    assert channel.sent == [] and writer.uncertain


def test_custom_awaitable_rejected(session: Session) -> None:
    writer, channel = session

    class Deferred:
        def __await__(self) -> Any:
            raise AssertionError("must not await")

    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: Deferred())
    assert channel.sent == [] and writer.uncertain


def test_non_callable_rejected(session: Session) -> None:
    writer, channel = session
    with pytest.raises(trunk.Rejected):
        writer.send(1, None)  # type: ignore[arg-type]
    assert channel.sent == [] and writer.uncertain


@pytest.mark.parametrize(
    "response",
    [
        "configure terminal\r\nAccess denied\r\nSSH@headwater(config)#",
        "configure terminal\r\nError: rejected\r\nSSH@headwater(config)#",
        "configure terminal\r\nInvalid input\r\nSSH@headwater(config)#",
        "configure terminals\r\nSSH@headwater(config)#",
        "configure terminal\r\nheadwater#",
        "configure terminal\r\nheadwater(config-vlan-10)#",
        "configure terminal\r\nunknown acknowledgement\r\nheadwater(config)#",
        "configure terminal\r\n--More--\r\nheadwater(config)#",
        "configure terminal\r\n\x1b[0mheadwater(config)#",
        "configure terminal\r\n\x08headwater(config)#",
        "configure terminal\rheadwater(config)#",
        "configure terminal\r\n\t headwater(config)#",
        "configure terminal\r\n\r\nheadwater(config)#",
        "configure terminal\r\nheadwater(config)#write memory",
    ],
)
def test_bad_response_latches_without_retry_or_exit(
    session: Session, response: str
) -> None:
    writer, channel = session
    channel.response = response
    channel.closed = True
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert writer.uncertain and writer.next_index == 1
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert channel.sent == ["configure terminal\r"]


@pytest.mark.parametrize("failure", [TimeoutError("timeout"), OSError("send failed")])
def test_send_failure_cannot_retry(session: Session, failure: Exception) -> None:
    writer, channel = session
    channel.failure = failure
    with pytest.raises(type(failure)):
        writer.send(1, lambda: None)
    assert writer.uncertain
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert len(channel.sent) == 1


def test_incomplete_response_cannot_retry(session: Session) -> None:
    writer, channel = session
    channel.timeout = True
    with pytest.raises(trunk.Rejected, match="incomplete mode response"):
        writer.send(1, lambda: None)
    assert writer.uncertain and channel.sent == ["configure terminal\r"]


@pytest.mark.parametrize("index", [2, 3, 4, 5, 7, 8, 12, 13, 17, 18, 21, 22])
def test_new_command_acknowledgements_unqualified_and_rejected(
    session: Session, index: int
) -> None:
    writer, channel = session
    for previous in range(1, index):
        writer.send(previous, lambda: None)
    prompt = trunk.PROMPTS[index - 1].replace("(?:SSH@)?", "SSH@").replace("\\", "")
    channel.response = trunk.COMMANDS[index - 1] + "\r\nAdded ports\r\n" + prompt
    with pytest.raises(trunk.Rejected):
        writer.send(index, lambda: None)
    assert writer.uncertain and writer.next_index == index
    with pytest.raises(trunk.Rejected):
        writer.send(index, lambda: None)
    assert len(channel.sent) == index


def test_source_drift_before_callback_blocks_send(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, channel = session
    monkeypatch.setitem(trunk.SOURCE_SHA256, "trunk_writer", "0" * 64)
    calls: list[int] = []
    with pytest.raises(trunk.Rejected, match="source drift"):
        writer.send(1, lambda: calls.append(1))
    assert calls == [] and channel.sent == [] and writer.uncertain


def test_source_drift_during_callback_blocks_send(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, channel = session

    def callback() -> None:
        monkeypatch.setitem(trunk.SOURCE_SHA256, "trunk_writer", "0" * 64)

    with pytest.raises(trunk.Rejected, match="source drift"):
        writer.send(1, callback)
    assert channel.sent == [] and writer.uncertain


def test_callback_reentry_latches_even_when_callback_catches_rejection(
    session: Session,
) -> None:
    writer, channel = session

    def callback() -> None:
        with pytest.raises(trunk.Rejected):
            writer.send(1, lambda: None)

    with pytest.raises(trunk.Rejected):
        writer.send(1, callback)
    assert channel.sent == [] and writer.uncertain


def test_read_failure_latches_without_resend(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, channel = session

    def fail(size: int) -> bytes:
        raise TimeoutError("receive timeout")

    monkeypatch.setattr(channel, "recv", fail)
    with pytest.raises(TimeoutError):
        writer.send(1, lambda: None)
    with pytest.raises(trunk.Rejected):
        writer.send(1, lambda: None)
    assert channel.sent == ["configure terminal\r"] and writer.uncertain


def test_split_crlf_and_prompt_accepted(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, channel = session

    def split(command: str) -> None:
        channel.sent.append(command)
        channel.responses.extend(
            [b"configure terminal\r", b"\nSSH@head", b"water(config)#"]
        )

    monkeypatch.setattr(channel, "sendall", split)
    writer.send(1, lambda: None)
    assert writer.next_index == 2 and not writer.uncertain
