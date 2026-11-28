"""Offline cancelled-help, dynamic prompt and complete-baseline boundaries."""

from contextlib import contextmanager
import copy
import io
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

import full_native_inspect as inspector
import exercise_observation as observation
import port_exercise_ledger as storage
import port_description as evidence
import trunk_plan
from test_standby_native_observation import brief


class Channel:
    def __init__(self, responses: list[list[bytes]]):
        self.responses = list(responses)
        self.chunks: list[bytes] = []
        self.sent: list[str] = []
        self.closed = False

    def sendall(self, value: str) -> None:
        self.sent.append(value)
        self.chunks = list(self.responses.pop(0))

    def recv_ready(self) -> bool:
        return bool(self.chunks)

    def recv(self, size: int) -> bytes:
        return self.chunks.pop(0)


def reply(command: str, prompt: str) -> list[bytes]:
    return [(command + "\r\n" + prompt).encode()]


PROMPTS = {
    "1/2/2": "SSH@headwater(config-if-e10000-1/2/2)#",
    "1/3/1": "SSH@headwater(config-if-e10000-1/3/1)#",
}
CONFIG = "SSH@headwater(config)#"
EXEC = "SSH@headwater#"


def replies() -> list[list[bytes]]:
    responses = [
        [(command + "\r\ncurrent physical interface facts\r\n" + EXEC).encode()]
        for command in inspector.READ_COMMANDS
    ]
    responses.append(reply("configure terminal", CONFIG))
    for port in inspector.PORTS:
        prompt = PROMPTS[port]
        responses.append(reply(f"interface ethernet {port}", prompt))
        for command in inspector.HELP_COMMANDS:
            responses.append(
                [(command + "\r\n  <cr>\r\n" + prompt + command[:-1].rstrip()).encode()]
            )
            responses.append([("\r\n" + prompt).encode()])
        responses.append(reply("exit", CONFIG))
    responses.append(reply("exit", EXEC))
    return responses


@pytest.fixture
def host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Any, Any, list[dict[str, Any]]]:
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    root_runtime = runtime / "root-fixture"
    root_runtime.mkdir(mode=0o700)
    console = observation._Console(Channel(replies()), "unused", root_runtime)

    class Guard:
        pending = tmp_path / "pending.json"

        def guard(self) -> None:
            if self.pending.exists():
                raise inspector.Rejected("pending drift")

    guard = Guard()

    @contextmanager
    def locked(*args: Any) -> Iterator[Any]:
        yield guard

    @contextmanager
    def session(*args: Any, **kwargs: Any) -> Iterator[Any]:
        assert kwargs["user"] == "root"
        assert isinstance(kwargs["payload"], inspector.Credentials)
        yield console, None

    payload = {"responses": {"show interfaces brief": brief()}}
    audits: list[dict[str, Any]] = []

    def observe(*args: Any) -> dict[str, Any]:
        audits.append(copy.deepcopy(payload))
        return copy.deepcopy(payload)

    monkeypatch.setattr(storage, "locked_exercise", locked)
    bootstrap = observation._load(
        "fixture_bootstrap", observation.SOURCE_PATHS["bootstrap"]
    )
    monkeypatch.setattr(bootstrap, "session", session)
    monkeypatch.setattr(observation, "_load", lambda *args: bootstrap)
    monkeypatch.setattr(observation, "observe", observe)
    monkeypatch.setattr(
        evidence,
        "evidence_config",
        lambda *args: (("baseline",), ("baseline",)),
    )
    monkeypatch.setattr(trunk_plan, "build_plan", lambda *args: None)
    return runtime, console, guard, audits


def run(host: tuple[Path, Any, Any, list[dict[str, Any]]]) -> dict[str, Any]:
    runtime, _, _, _ = host
    return inspector.inspect(
        Path("unused"), runtime, runtime.parent, ("baseline",), inspector.Credentials()
    )


def test_complete_queries_cancelled_without_leaf_or_save(
    host: tuple[Path, Any, Any, list[dict[str, Any]]],
) -> None:
    runtime, console, _, audits = host
    assert run(host)["inspection_passed"] is True
    assert len(audits) == 2
    report = json.loads((runtime / "full-native-inspection.json").read_bytes())
    assert report["observed_interface_prompts"] == PROMPTS
    assert report["all_queries_cancelled"] is True
    assert report["host_bond_verified"] is False
    assert report["native_leaf_executed"] is False
    assert report["captures_directory"] == str(console.runtime)
    assert console.runtime.parent == runtime
    assert not (runtime / "received.raw").exists()
    assert (
        report["wire_capture_sha256"]
        == hashlib.sha256((console.runtime / "received.raw").read_bytes()).hexdigest()
    )
    expected = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in console.runtime.glob("capture-*.txt")
    }
    assert expected and report["raw_capture_sha256"] == expected
    sent = console.channel.sent
    assert [command for command in sent if command.endswith("?")] == list(
        inspector.HELP_COMMANDS
    ) * 2
    assert sent.count("\x03") == 4
    assert not any(
        command in ("dual-mode 1\r", "no dual-mode 1\r", "write memory\r")
        for command in sent
    )
    console.wire.close_capture()


@pytest.mark.parametrize(
    "command",
    [
        "dual-mode 1",
        "no dual-mode 1",
        "dual-mode 2 ?",
        "write memory ?",
        "dual-mode 1 ?\r",
    ],
)
def test_help_allowlist_rejects_before_send(tmp_path: Path, command: str) -> None:
    console = observation._Console(Channel([]), "unused", tmp_path)
    with pytest.raises(inspector.Rejected):
        inspector.help_query(console, command, PROMPTS["1/3/1"])
    assert console.channel.sent == []
    console.wire.close_capture()


@pytest.mark.parametrize("port", ["1/2/6", "1/3/2", "1/3/1\rwrite memory", ""])
def test_selected_port_boundary(port: str) -> None:
    with pytest.raises(inspector.Rejected):
        inspector.interface_pattern(port)


@pytest.mark.parametrize(
    "prompt",
    [
        "SSH@headwater(config-if-e1000-1/1/47)#",
        "SSH@headwater(config-if-eunknown-1/3/1)#",
        "SSH@headwater(config-if-e10000-1/3/1)>",
    ],
)
def test_wrong_port_or_unknown_mode_rejects(tmp_path: Path, prompt: str) -> None:
    console = observation._Console(
        Channel([reply("interface ethernet 1/3/1", prompt)]), "unused", tmp_path
    )
    with pytest.raises(inspector.syntax.Rejected):
        inspector.transition(
            console, "interface ethernet 1/3/1", inspector.interface_pattern("1/3/1")
        )
    assert console.channel.sent == ["interface ethernet 1/3/1\r"]
    console.wire.close_capture()


@pytest.mark.parametrize(
    "cancel",
    [
        "SSH@headwater(config-if-e10000-1/3/1)#no dual-mode 1",
        "\nSSH@headwater(config)#",
        "SSH@headwater(config-if-e10000-1/3/1)#",
    ],
)
def test_retained_or_wrong_cancellation_rejects(tmp_path: Path, cancel: str) -> None:
    command = "no dual-mode 1 ?"
    prompt = PROMPTS["1/3/1"]
    responses = [
        [(command + "\r\n <cr>\r\n" + prompt + command[:-1].rstrip()).encode()],
        [cancel.replace("\n", "\r\n").encode()],
    ]
    console = observation._Console(Channel(responses), "unused", tmp_path)
    with pytest.raises((inspector.Rejected, inspector.syntax.Rejected)):
        inspector.help_query(console, command, prompt)
    assert console.channel.sent == [command, "\x03"]
    console.wire.close_capture()


def test_pending_prevents_connections(
    host: tuple[Path, Any, Any, list[dict[str, Any]]],
) -> None:
    runtime, console, guard, audits = host
    guard.pending.write_text("blocked")
    with pytest.raises(inspector.Rejected):
        run(host)
    assert audits == [] and console.channel.sent == []
    assert not (runtime / "full-native-inspection.json").exists()
    console.wire.close_capture()


@pytest.mark.parametrize("after", [False, True])
def test_baseline_drift_rejects(
    host: tuple[Path, Any, Any, list[dict[str, Any]]],
    monkeypatch: pytest.MonkeyPatch,
    after: bool,
) -> None:
    runtime, console, _, _ = host
    calls = 0

    def config(*args: Any) -> tuple[tuple[str, ...], tuple[str, ...]]:
        nonlocal calls
        calls += 1
        return (
            (("drift",), ("baseline",))
            if (calls == 2 if after else True)
            else (("baseline",), ("baseline",))
        )

    monkeypatch.setattr(evidence, "evidence_config", config)
    with pytest.raises(inspector.Rejected, match="baseline drift"):
        run(host)
    assert not (runtime / "full-native-inspection.json").exists()
    if not after:
        assert console.channel.sent == []
    console.wire.close_capture()


@pytest.mark.parametrize(
    "value",
    [
        {"root_password": "x"},
        {"root_password": "x\n", "audit_password": "a" * 32},
        {"root_password": "x", "audit_password": "a" * 31},
    ],
)
def test_credentials_are_lazy_and_strict(
    monkeypatch: pytest.MonkeyPatch, value: dict[str, str]
) -> None:
    stream = io.StringIO(json.dumps(value))
    monkeypatch.setattr(sys, "stdin", stream)
    credentials = inspector.Credentials()
    assert stream.tell() == 0
    with pytest.raises(inspector.Rejected):
        credentials["audit_password"]


@pytest.mark.parametrize(
    "command",
    [
        "write memory",
        "show interfaces ethernet 1/2/6",
        "show running-config interface ethernet 1/3/1",
        "show interfaces ethernet 1/3/1\rwrite memory",
    ],
)
def test_read_allowlist_rejects_before_send(tmp_path: Path, command: str) -> None:
    console = observation._Console(Channel([]), "unused", tmp_path)
    with pytest.raises(inspector.Rejected):
        inspector.read_command(console, command)
    assert console.channel.sent == []
    console.wire.close_capture()


def test_source_drift_stops_before_connection(
    host: tuple[Path, Any, Any, list[dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime, console, _, audits = host
    monkeypatch.setitem(inspector.SOURCE_SHA256, "native_inspector", "0" * 64)
    with pytest.raises(inspector.Rejected, match="source drift"):
        run(host)
    assert audits == [] and console.channel.sent == []
    assert not (runtime / "full-native-inspection.json").exists()
    console.wire.close_capture()


@pytest.mark.parametrize("state", ["Blocked", "Listen"])
def test_baseline_native_forwarding_is_required(
    host: tuple[Path, Any, Any, list[dict[str, Any]]],
    monkeypatch: pytest.MonkeyPatch,
    state: str,
) -> None:
    runtime, console, _, _ = host
    payload = {
        "responses": {
            "show interfaces brief": brief().replace(
                "1/3/1 Up Forward", f"1/3/1 Up {state}"
            )
        }
    }
    monkeypatch.setattr(observation, "observe", lambda *args: payload)
    with pytest.raises(evidence.Rejected):
        run(host)
    assert console.channel.sent == []
    assert not (runtime / "full-native-inspection.json").exists()
    console.wire.close_capture()


def test_duplicate_credentials_reject_without_echo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            '{"root_password":"private-a","root_password":"private-b","audit_password":"'
            + "a" * 32
            + '"}'
        ),
    )
    with pytest.raises(inspector.Rejected, match="credential shape") as caught:
        inspector.Credentials()["root_password"]
    assert "private-" not in str(caught.value)
