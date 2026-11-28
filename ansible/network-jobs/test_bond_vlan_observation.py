"""Injected sessions preserve actual private raw captures and fixed read boundaries."""

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

import bond_vlan_observation as vlan
import exercise_observation as observation
from test_bond_vlan_membership import BEFORE1, BEFORE132


class Channel:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.response = b""

    def sendall(self, command: str) -> None:
        self.sent.append(command)

    def recv(self, size: int) -> bytes:
        return self.response[:size]


@pytest.fixture
def inputs(tmp_path: Path) -> tuple[Path, Path]:
    tmp_path.chmod(0o700)
    pin = tmp_path / "pin"
    pin.write_text("fixture")
    pin.chmod(0o600)
    return pin, tmp_path


@contextmanager
def transport(failure: str = "") -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {"events": [], "consoles": [], "channels": []}
    boot = SimpleNamespace(
        USER="homelab_audit",
        HOST="192.168.0.251",
        FINGERPRINT="fixture",
        PROMPT=object(),
    )

    class Wire(observation._WireChannel):
        def close_capture(self) -> None:
            super().close_capture()
            state["events"].append("closed")
            if failure == "close" and state["consoles"][0].wire is self:
                raise OSError("capture close uncertain")

    class Console:
        def __init__(self, channel: Channel, password: str, runtime: Path):
            assert password == "A" * 32
            self.runtime = runtime
            self.sequence = 0
            self.wire = Wire(channel, runtime)
            self.channel = self.wire
            state["consoles"].append(self)
            if failure == "construct":
                raise OSError("console construction uncertain")

        def read(self, boundary: object, allow_errors: bool = False) -> str:
            assert boundary is boot.PROMPT
            self.sequence += 1
            command: str = self.channel.channel.sent[-1].removesuffix("\r")
            body: str = BEFORE1 if command == "show vlan 1" else BEFORE132
            text = command + "\n" + body + "SSH@headwater#"
            if failure == "echo":
                text = text.replace(command, "show vlan 2", 1)
            if failure == "prompt":
                text = text.removesuffix("SSH@headwater#") + "SSH@headwater>"
            if failure == "partial":
                text = command + "\n"
            if failure == "extra_prompt":
                text = command + "\nSSH@headwater#\n" + body + "SSH@headwater#"
            self.channel.channel.response = text.encode("ascii")
            raw = self.channel.recv(65536)
            path = self.runtime / f"capture-{self.sequence:02}.txt"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as output:
                output.write(raw)
            if failure == "read":
                raise OSError("read uncertain")
            return text

    @contextmanager
    def session(
        pin: Path, runtime: Path, *, user: str, payload: Any
    ) -> Iterator[tuple[Any, Any]]:
        state["events"].append("pin_checked")
        assert user == "homelab_audit"
        if failure == "pin":
            raise observation.Rejected("pin denied")
        password = payload["audit_password"]
        directory = runtime / "audit"
        directory.mkdir(mode=0o700)
        channel = Channel()
        state["channels"].append(channel)
        console = boot.Console(channel, password, directory)
        if failure == "close":
            other = runtime / "audit-second"
            other.mkdir(mode=0o700)
            boot.Console(Channel(), password, other)
        if failure == "login":
            raise observation.Rejected("login uncertain")
        yield console, payload

    boot.session = session
    with (
        patch.object(observation, "_Console", Console),
        patch.object(observation, "_load", return_value=boot) as load,
    ):
        state["load"] = load
        yield state


def test_fixed_reads_real_private_captures_hashes_lazy_credentials(
    inputs: tuple[Path, Path],
) -> None:
    pin, runtime = inputs
    with transport() as state:

        def credential() -> str:
            assert state["events"] == ["pin_checked"]
            state["events"].append("credential")
            return "A" * 32

        guard = MagicMock(return_value=None)
        result = vlan.observe(pin, runtime, credential, guard)
        assert state["channels"][0].sent == ["show vlan 1\r", "show vlan 132\r"]
        assert state["events"] == ["pin_checked", "credential", "closed"]
        assert guard.call_count == 8
        assert result["responses"] == {
            "show vlan 1": BEFORE1.rstrip("\n"),
            "show vlan 132": BEFORE132.rstrip("\n"),
        }
        assert result["live_admission"] is False and result["task_complete"] is False
        capture = Path(str(result["captures_directory"]))
        assert capture.is_relative_to(runtime)
        assert capture.parent.name.startswith("vlan-membership-")
        captures = result["raw_capture_sha256"]
        assert isinstance(captures, dict)
        for name, digest in captures.items():
            path = capture / name
            assert path.stat().st_mode & 0o777 == 0o600
            assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        responses, response_hashes = result["responses"], result["response_sha256"]
        assert isinstance(responses, dict) and isinstance(response_hashes, dict)
        for command, body in responses.items():
            assert (
                response_hashes[command]
                == hashlib.sha256(body.encode("ascii")).hexdigest()
            )
        assert result["vlan_observation_source_sha256"] == vlan.SOURCE_SHA256
        assert result["observation_source_sha256"] == observation.SOURCE_SHA256


@pytest.mark.parametrize(
    "failure",
    ["echo", "prompt", "partial", "extra_prompt", "read", "login", "construct"],
)
def test_boundaries_and_failures_close_capture_without_retry(
    inputs: tuple[Path, Path], failure: str
) -> None:
    pin, runtime = inputs
    with transport(failure) as state:
        with pytest.raises((observation.Rejected, OSError)):
            vlan.observe(pin, runtime, lambda: "A" * 32, lambda: None)
        assert state["events"].count("closed") == 1
        assert len(state["channels"][0].sent) <= 1
        assert list(runtime.rglob("received.raw"))


@pytest.mark.parametrize("fail_at", [1, 2, 3, 4, 5, 6, 7, 8])
def test_guard_failures_surround_every_read(
    inputs: tuple[Path, Path], fail_at: int
) -> None:
    pin, runtime = inputs
    count = 0

    def guard() -> None:
        nonlocal count
        count += 1
        if count == fail_at:
            raise OSError("guard uncertain")

    with transport() as state:
        provider = MagicMock(return_value="A" * 32)
        with pytest.raises(OSError):
            vlan.observe(pin, runtime, provider, guard)
        if fail_at == 1:
            provider.assert_not_called()
            state["load"].assert_not_called()
        else:
            assert state["events"].count("closed") == 1
            sent = state["channels"][0].sent
            assert sent == [] if fail_at == 2 else sent[:1] == ["show vlan 1\r"]


def test_pin_failure_does_not_consume_credentials(inputs: tuple[Path, Path]) -> None:
    pin, runtime = inputs
    provider = MagicMock(return_value="A" * 32)
    with transport("pin"):
        with pytest.raises(observation.Rejected):
            vlan.observe(pin, runtime, provider, lambda: None)
    provider.assert_not_called()


def test_close_failure_still_closes_every_console_and_propagates(
    inputs: tuple[Path, Path],
) -> None:
    pin, runtime = inputs
    with transport("close") as state:
        with pytest.raises(OSError, match="close uncertain"):
            vlan.observe(pin, runtime, lambda: "A" * 32, lambda: None)
        assert state["events"].count("closed") == 2


def test_source_immutability_before_transport(inputs: tuple[Path, Path]) -> None:
    pin, runtime = inputs
    changed = runtime / "changed-source.py"
    changed.write_text("changed")
    with transport() as state, patch.object(vlan, "SOURCE", changed):
        with pytest.raises(observation.Rejected, match="source drift"):
            vlan.observe(pin, runtime, lambda: "A" * 32, lambda: None)
        state["load"].assert_not_called()


def test_independent_invocations_have_fresh_capture_roots(
    inputs: tuple[Path, Path],
) -> None:
    pin, runtime = inputs
    with transport():
        first = vlan.observe(pin, runtime, lambda: "A" * 32, lambda: None)
        second = vlan.observe(pin, runtime, lambda: "A" * 32, lambda: None)
    assert first["captures_directory"] != second["captures_directory"]
