"""Offline candidate boundaries through the real fragmented receive parser."""

import hashlib
from pathlib import Path
from unittest.mock import Mock

import pytest

import empty_vlan_transport as base
import port_writer
import standby_native_transport as transport
from test_empty_vlan_transport import CONFIG, EXEC, VLAN, Console

INTERFACE = "SSH@headwater(config-if-e40000-1/2/6)#"
MODES = (
    EXEC,
    CONFIG,
    VLAN,
    VLAN,
    CONFIG,
    INTERFACE,
    INTERFACE,
    CONFIG,
    EXEC,
    CONFIG,
    INTERFACE,
    INTERFACE,
    CONFIG,
    VLAN,
    CONFIG,
    CONFIG,
    EXEC,
)


@pytest.fixture(autouse=True)
def fast_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base._syntax.time, "sleep", lambda seconds: None)


def replies() -> list[str]:
    return [
        response
        for index, command in enumerate(transport.COMMANDS)
        for response in (
            "\r\n" + MODES[index],
            command + "\r\n" + MODES[index + 1],
        )
    ]


def test_candidate_matches_reviewed_forward_and_inverse() -> None:
    plan = (
        Path(transport.__file__).resolve().parents[2]
        / "network/brocade/standby-native-qualification.yaml"
    )
    lines = plan.read_text().splitlines()
    commands: list[str] = []
    collecting = False
    for line in lines:
        if line in ("candidate_forward_commands:", "candidate_inverse_commands:"):
            collecting = True
        elif not line.startswith(" "):
            collecting = False
        elif collecting and line.startswith("  - "):
            commands.append(line.removeprefix("  - "))
    assert tuple(commands) == transport.COMMANDS
    assert len(commands) == 16


def test_no_tagged_returns_parent_config_before_vlan_removal() -> None:
    responses = replies()
    bad = "no tagged ethernet 1/2/6\r\n" + VLAN
    responses[27] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for index in range(13):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    with pytest.raises(base._syntax.Rejected):
        instance.send(13, transport.COMMANDS[13], lambda: None)
    assert "no vlan 10\r" not in console.channel.sent
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(14, transport.COMMANDS[14], lambda: None)
    assert console.channel.sent == sent


def test_complete_candidate_retains_raw_and_never_saves_or_retries() -> None:
    responses = replies()
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for index, command in enumerate(transport.COMMANDS):
        callback = Mock(return_value=None)
        result = instance.send(index, command, callback)
        callback.assert_called_once_with()
        raw = responses[2 * index + 1]
        assert result == {
            "response_body": raw,
            "response_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        }
    assert console.channel.sent == [
        value for command in transport.COMMANDS for value in ("\r", command + "\r")
    ]
    wire = console.runtime / "standby-native-received.raw"
    assert wire.read_bytes() == "".join(responses).encode()
    assert wire.stat().st_mode & 0o777 == 0o600
    assert instance._console.capture.closed
    assert not transport.EXECUTION_QUALIFIED
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(0, transport.COMMANDS[0], lambda: None)
    assert console.channel.sent == sent


@pytest.mark.parametrize("index", range(16))
@pytest.mark.parametrize("phase", (0, 1))
def test_wrong_mode_latches_before_any_next_command(index: int, phase: int) -> None:
    responses = replies()
    bad = "\r\nSSH@headwater(config-if-e1000-1/2/6)#"
    responses[2 * index + phase] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for prior in range(index):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    callback = Mock(return_value=None)
    with pytest.raises(base._syntax.Rejected):
        instance.send(index, transport.COMMANDS[index], callback)
    assert callback.call_count == phase
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    assert console.channel.sent == sent
    assert instance._console.capture.closed


@pytest.mark.parametrize("index", range(16))
@pytest.mark.parametrize("kind", ("missing_echo", "wrong_echo", "acknowledgement"))
def test_unknown_body_stops_with_raw_before_next(index: int, kind: str) -> None:
    responses = replies()
    body = {
        "missing_echo": "",
        "wrong_echo": "other command\r\n",
        "acknowledgement": transport.COMMANDS[index] + "\r\nUnexpected ack\r\n",
    }[kind]
    bad = body + MODES[index + 1]
    responses[2 * index + 1] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for prior in range(index):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(index + 1, "exit", lambda: None)
    assert console.channel.sent == sent


@pytest.mark.parametrize("index", (2, 5, 10, 13, 14))
def test_failed_intent_never_sends_leaf(index: int) -> None:
    console = Console(replies())
    instance = transport.StandbyNativeTransport(console)
    for prior in range(index):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    sent = console.channel.sent.copy()
    with pytest.raises(OSError, match="durable intent failure"):
        instance.send(
            index,
            transport.COMMANDS[index],
            Mock(side_effect=OSError("durable intent failure")),
        )
    assert console.channel.sent == [*sent, "\r"]
    with pytest.raises(transport.Rejected):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    assert console.channel.sent == [*sent, "\r"]


@pytest.mark.parametrize(
    "command", ("write memory", "reload", "dual-mode 20", "dual-mode 1\rreload")
)
def test_arbitrary_command_never_sends(command: str) -> None:
    console = Console([])
    instance = transport.StandbyNativeTransport(console)
    with pytest.raises(transport.Rejected):
        instance.send(0, command, lambda: None)
    assert console.channel.sent == []


@pytest.mark.parametrize("failure", (1, 2, 3, 4))
def test_source_checks_surround_intent_and_response(
    monkeypatch: pytest.MonkeyPatch, failure: int
) -> None:
    checks = Mock(side_effect=[None] * (failure - 1) + [transport.Rejected("drift")])
    console = Console(replies())
    instance = transport.StandbyNativeTransport(console)
    callback = Mock(return_value=None)
    monkeypatch.setattr(transport, "unchanged_sources", checks)
    with pytest.raises(transport.Rejected):
        instance.send(0, transport.COMMANDS[0], callback)
    assert callback.call_count == (0 if failure < 3 else 1)
    assert console.channel.sent == (
        []
        if failure == 1
        else ["\r"]
        if failure < 4
        else ["\r", "configure terminal\r"]
    )


def test_own_and_base_source_binding_and_base_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert Path(transport.__file__).resolve() in transport.SOURCE_PATHS.values()
    assert (
        Path(transport.__file__).resolve().with_name("empty_vlan_transport.py")
        in transport.SOURCE_PATHS.values()
    )
    assert set(port_writer._SOURCES).issubset(transport.SOURCE_PATHS.values())
    guard = Mock()
    monkeypatch.setattr(port_writer, "unchanged_sources", guard)
    transport.unchanged_sources()
    guard.assert_called_once_with()
    changed = tmp_path / "source.py"
    changed.write_text("changed")
    monkeypatch.setattr(transport, "SOURCE_PATHS", {"changed": changed})
    monkeypatch.setattr(
        transport, "SOURCE_SHA256", {"changed": hashlib.sha256(b"original").hexdigest()}
    )
    console = Console([])
    instance = transport.StandbyNativeTransport(console)
    with pytest.raises(transport.Rejected, match="source drift"):
        instance.send(0, transport.COMMANDS[0], lambda: None)
    assert console.channel.sent == []


TAG_ACKNOWLEDGEMENT = "Added tagged port(s) ethe 1/2/6 to port-vlan 10."


def test_recorded_forward_tag_ack_retains_actual_raw_and_response_hash() -> None:
    # 2026-10-10 standby-native-fresh-pcjr_1ug/root-d9yta7pr capture.
    responses = replies()[:6]
    responses[5] = "tagged ethernet 1/2/6\r\n" + TAG_ACKNOWLEDGEMENT + "\r\n" + VLAN
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    result: dict[str, str] = {}
    for index in range(3):
        result = instance.send(index, transport.COMMANDS[index], lambda: None)
    assert result == {
        "response_body": responses[5],
        "response_sha256": hashlib.sha256(responses[5].encode()).hexdigest(),
    }
    raw = (console.runtime / "standby-native-received.raw").read_bytes()
    assert raw == "".join(responses).encode()
    assert hashlib.sha256(raw).hexdigest() == (
        "ab60ad9333ac347d67fc10db0b047448a4201d084e50efdd8da51aecd66cf95b"
    )
    assert console.channel.sent[-1] == "tagged ethernet 1/2/6\r"
    assert not transport.EXECUTION_QUALIFIED


@pytest.mark.parametrize(
    "ack",
    [
        TAG_ACKNOWLEDGEMENT.replace("1/2/6", "1/2/7"),
        TAG_ACKNOWLEDGEMENT.replace("vlan 10", "vlan 11"),
        TAG_ACKNOWLEDGEMENT.replace("Added", "Removed"),
        TAG_ACKNOWLEDGEMENT.replace("ethe", "ethernet"),
        TAG_ACKNOWLEDGEMENT.removesuffix("."),
        TAG_ACKNOWLEDGEMENT + " ",
        TAG_ACKNOWLEDGEMENT + "\r\nUnknown ack",
        TAG_ACKNOWLEDGEMENT + "\r\n" + TAG_ACKNOWLEDGEMENT,
    ],
)
def test_forward_tag_ack_mutations_stop_with_raw_retained(ack: str) -> None:
    responses = replies()
    bad = transport.COMMANDS[2] + "\r\n" + ack + "\r\n" + VLAN
    responses[5] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for index in range(2):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(2, transport.COMMANDS[2], lambda: None)
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(3, transport.COMMANDS[3], lambda: None)
    assert console.channel.sent == sent


@pytest.mark.parametrize("index", [index for index in range(16) if index != 2])
def test_recorded_tag_ack_is_rejected_at_every_other_command(index: int) -> None:
    responses = replies()
    bad = (
        transport.COMMANDS[index]
        + "\r\n"
        + TAG_ACKNOWLEDGEMENT
        + "\r\n"
        + MODES[index + 1]
    )
    responses[2 * index + 1] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for prior in range(index):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(index + 1, "exit", lambda: None)
    assert console.channel.sent == sent


INVERSE_ACKNOWLEDGEMENT = "Deleted tagged port(s) to port-vlan 10."


def test_recorded_inverse_tag_ack_keeps_actual_response_hash() -> None:
    # 2026-10-10 standby-tagged-qualified-tr9gf8bq/root-ohaenggf/capture-12.txt.
    raw = "no tagged ethernet 1/2/6\r\n" + INVERSE_ACKNOWLEDGEMENT + "\r\n" + CONFIG
    assert hashlib.sha256(raw.encode()).hexdigest() == (
        "d2ea6bca2902ef078aa60e76f053b9942386a114b8282cb2870205e85e68b712"
    )
    responses = replies()
    responses[27] = raw
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for index in range(13):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    result = instance.send(13, transport.COMMANDS[13], lambda: None)
    assert result == {
        "response_body": raw,
        "response_sha256": hashlib.sha256(raw.encode()).hexdigest(),
    }
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(raw.encode())
    )
    assert console.channel.sent[-1] == "no tagged ethernet 1/2/6\r"
    assert not transport.EXECUTION_QUALIFIED


@pytest.mark.parametrize("index", [index for index in range(16) if index != 13])
def test_recorded_inverse_ack_rejected_at_every_other_index(index: int) -> None:
    responses = replies()
    bad = (
        transport.COMMANDS[index]
        + "\r\n"
        + INVERSE_ACKNOWLEDGEMENT
        + "\r\n"
        + MODES[index + 1]
    )
    responses[2 * index + 1] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for prior in range(index):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(index, transport.COMMANDS[index], lambda: None)
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )


@pytest.mark.parametrize(
    "ack",
    [
        INVERSE_ACKNOWLEDGEMENT.replace("vlan 10", "vlan 11"),
        INVERSE_ACKNOWLEDGEMENT.replace("Deleted", "Added"),
        INVERSE_ACKNOWLEDGEMENT + "\r\nUnknown ack",
        INVERSE_ACKNOWLEDGEMENT + " ",
        INVERSE_ACKNOWLEDGEMENT + "\r\n" + INVERSE_ACKNOWLEDGEMENT,
    ],
)
def test_inverse_ack_mutations_stop_and_latch(ack: str) -> None:
    responses = replies()
    bad = transport.COMMANDS[13] + "\r\n" + ack + "\r\n" + CONFIG
    responses[27] = bad
    console = Console(responses)
    instance = transport.StandbyNativeTransport(console)
    for prior in range(13):
        instance.send(prior, transport.COMMANDS[prior], lambda: None)
    with pytest.raises(transport.Rejected):
        instance.send(13, transport.COMMANDS[13], lambda: None)
    assert (
        (console.runtime / "standby-native-received.raw")
        .read_bytes()
        .endswith(bad.encode())
    )
    sent = console.channel.sent.copy()
    with pytest.raises(transport.Rejected):
        instance.send(14, transport.COMMANDS[14], lambda: None)
    assert console.channel.sent == sent
