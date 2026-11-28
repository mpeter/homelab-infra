"""Actual prompt parser against a disposable fixed switch channel."""

import asyncio
from collections import deque
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bond_vlan_writer as vlan  # noqa: E402


class Channel:
    closed = False

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.responses: deque[bytes] = deque()
        self.mode = ""
        self.bad_leaf = False
        self.bad_help = False
        self.acknowledgement = ""

    def sendall(self, command: str) -> None:
        self.sent.append(command)
        if command == "configure terminal\r":
            self.mode = "(config)"
        elif command == "vlan 132\r":
            self.mode = "(config-vlan-132)"
        elif command == "exit\r":
            self.mode = "(config)" if self.mode == "(config-vlan-132)" else ""
        prompt = "SSH@headwater" + self.mode + "#"
        if command.endswith(" ?"):
            leaf = command[:-2]
            body = (
                "  ethernet   Ethernet port\r\n  to         To an end range\r\n  <cr>"
            )
            if self.bad_help:
                body += "\r\n  unexpected token"
            response = leaf + " \r\n" + body + "\r\n" + prompt + leaf + " "
        elif command == "\x03":
            response = "^C\r\n" + prompt
        elif command.rstrip("\r") in vlan.LEAVES.values() and self.bad_leaf:
            response = command.rstrip("\r") + "\r\nError: rejected\r\n" + prompt
        elif command.rstrip("\r") in vlan.LEAVES.values() and self.acknowledgement:
            response = (
                command.rstrip("\r") + "\r\n" + self.acknowledgement + "\r\n" + prompt
            )
        else:
            response = command.rstrip("\r") + "\r\n" + prompt
        self.responses.append(response.encode())

    def recv_ready(self) -> bool:
        return bool(self.responses)

    def recv(self, size: int) -> bytes:
        return self.responses.popleft()


Session = tuple[vlan.StandbyVlanWriter, Channel]


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.setattr(vlan.transport._syntax.time, "sleep", lambda seconds: None)
    channel = Channel()
    console = SimpleNamespace(channel=channel, save=lambda raw: None)
    return vlan.StandbyVlanWriter(console), channel


@pytest.mark.parametrize("direction", ["forward", "inverse"])
def test_fixed_leaf_follows_synchronous_intent(
    session: Session, direction: str
) -> None:
    writer, channel = session
    states: list[list[str]] = []

    def intent() -> None:
        states.append(list(channel.sent))

    writer.change(direction, intent)
    assert states == [["configure terminal\r", "vlan 132\r"]]
    assert channel.sent == [
        "configure terminal\r",
        "vlan 132\r",
        vlan.LEAVES[direction] + "\r",
        "exit\r",
        "exit\r",
    ]
    with pytest.raises(vlan.Rejected):
        writer.change(direction, intent)


def test_help_uses_no_carriage_return_and_cancels_both_buffers(
    session: Session,
) -> None:
    writer, channel = session
    bodies = writer.inspect_help()
    assert set(bodies) == set(vlan.LEAVES.values())
    assert channel.sent == [
        "configure terminal\r",
        "vlan 132\r",
        "no untagged ethernet 1/2/6 ?",
        "\x03",
        "untagged ethernet 1/2/6 ?",
        "\x03",
        "exit\r",
        "exit\r",
    ]


@pytest.mark.parametrize(
    "direction", ["save", "forward\rwrite memory", "inverse; exit", ""]
)
def test_arbitrary_direction_rejected_before_scope(
    session: Session, direction: str
) -> None:
    writer, channel = session
    with pytest.raises(vlan.Rejected):
        writer.change(direction, lambda: None)
    assert channel.sent == []


def test_intent_failure_sends_no_leaf_and_prevents_retry(session: Session) -> None:
    writer, channel = session

    def intent() -> None:
        raise OSError("journal unavailable")

    with pytest.raises(OSError):
        writer.change("forward", intent)
    assert channel.sent == ["configure terminal\r", "vlan 132\r"]
    with pytest.raises(vlan.Rejected):
        writer.change("forward", lambda: None)


@pytest.mark.parametrize("result", [True, "done"])
def test_non_none_intent_rejected_without_leaf(
    session: Session, result: object
) -> None:
    writer, channel = session
    with pytest.raises(vlan.Rejected):
        writer.change("forward", lambda: result)
    assert len(channel.sent) == 2


def test_async_intent_rejected_before_scope(session: Session) -> None:
    writer, channel = session

    async def intent() -> None:
        await asyncio.sleep(0)

    with pytest.raises(vlan.Rejected):
        writer.change("forward", intent)
    assert channel.sent == []


def test_leaf_diagnostic_stops_without_exit_or_inverse(session: Session) -> None:
    writer, channel = session
    channel.bad_leaf = True
    with pytest.raises(vlan.transport._syntax.Rejected):
        writer.change("forward", lambda: None)
    assert channel.sent[-1] == "no untagged ethernet 1/2/6\r"
    assert "untagged ethernet 1/2/6\r" not in channel.sent


def test_help_drift_stops_without_sending_leaf(session: Session) -> None:
    writer, channel = session
    channel.bad_help = True
    with pytest.raises(vlan.Rejected):
        writer.inspect_help()
    assert channel.sent[-1] == "no untagged ethernet 1/2/6 ?"


def test_dependency_drift_rejected_before_send(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer, channel = session
    monkeypatch.setattr(vlan, "TRANSPORT_SHA256", "0" * 64)
    with pytest.raises(vlan.Rejected):
        writer.change("forward", lambda: None)
    assert channel.sent == []


def test_closed_writer_cannot_read_or_write(session: Session) -> None:
    writer, channel = session
    writer._closed = True
    with pytest.raises(vlan.Rejected):
        writer.inspect_help()
    with pytest.raises(vlan.Rejected):
        writer.change("inverse", lambda: None)
    assert channel.sent == []


def test_transport_does_not_accept_foreign_preloaded_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    foreign = ModuleType("port_writer")
    monkeypatch.setitem(sys.modules, "port_writer", foreign)
    path = Path(vlan.__file__)
    spec = importlib.util.spec_from_file_location("fresh_standby_writer", path)
    assert spec is not None and spec.loader is not None
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert getattr(fresh, "transport") is not foreign
    assert Path(getattr(fresh, "transport").__file__) == path.with_name(
        "port_writer.py"
    )
    getattr(fresh, "unchanged_sources")()


def test_real_observed_inverse_acknowledgement_is_accepted(session: Session) -> None:
    writer, channel = session
    channel.acknowledgement = "Added untagged port(s) ethe 1/2/6 to port-vlan 132."
    writer.change("inverse", lambda: None)
    assert channel.sent == [
        "configure terminal\r",
        "vlan 132\r",
        "untagged ethernet 1/2/6\r",
        "exit\r",
        "exit\r",
    ]


@pytest.mark.parametrize(
    "direction,acknowledgement",
    [
        ("forward", "Added untagged port(s) ethe 1/2/6 to port-vlan 132."),
        ("inverse", "Added untagged port(s) ethe 1/2/7 to port-vlan 132."),
        ("inverse", "Added untagged port(s) ethe 1/2/6 to port-vlan 1."),
        ("inverse", "Added untagged port(s) ethe 1/2/6 1/2/7 to port-vlan 132."),
        (
            "inverse",
            "Added untagged port(s) ethe 1/2/6 to port-vlan 132.\r\nUnexpected diagnostic",
        ),
        ("inverse", "Unexpected diagnostic"),
        ("inverse", "Added untagged port(s) ethe 1/2/6 to port-vlan 132.."),
    ],
)
def test_other_acknowledgements_rejected_without_exit_or_retry(
    session: Session, direction: str, acknowledgement: str
) -> None:
    writer, channel = session
    channel.acknowledgement = acknowledgement
    with pytest.raises(vlan.Rejected):
        writer.change(direction, lambda: None)
    assert channel.sent == [
        "configure terminal\r",
        "vlan 132\r",
        vlan.LEAVES[direction] + "\r",
    ]
    with pytest.raises(vlan.Rejected):
        writer.change(direction, lambda: None)
