"""Bounded lifecycle checks for the source-owned R8 guest traffic process."""

import json
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
from typing import Any, Sequence

import pytest

import r8_guest_generator as generator


class Process:
    pid = 424242

    def __init__(self, output: Path) -> None:
        self.output = output
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = 0
        (self.output / "result.json").write_text(
            json.dumps({"status": "passed", "terminal": {"stdout_base64": ""}})
        )
        os.chmod(self.output / "result.json", 0o600)
        return self.returncode


def test_start_uses_pinned_runner_and_owned_private_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[tuple[Sequence[str], dict[str, Any], Process]] = []

    def launch(argv: Sequence[str], **kwargs: Any) -> Process:
        output = Path(argv[-1])
        output.mkdir(mode=0o700)
        created.append((argv, kwargs, Process(output)))
        return created[-1][2]

    monkeypatch.setattr(subprocess, "Popen", launch)
    instance = generator.FiniteGuestGenerator()
    instance.start(time.monotonic() + 5)

    argv, kwargs, process = created[0]
    assert argv[:3] == [sys.executable, "-I", str(generator.RUNNER)]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert instance._directory is not None and instance._output is not None
    directory, output = instance._directory, instance._output
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert instance.active(time.monotonic() + 1) is True

    readiness = output / "readiness.json"
    readiness.write_text('{"status":"traffic_started","pid":1}')
    os.chmod(readiness, 0o600)
    assert instance.readiness(time.monotonic() + 1)["pid"] == 1

    assert instance.finish(time.monotonic() + 1)["status"] == "passed"
    instance.stop(2)
    assert process.poll() == 0
    assert not directory.exists()


def test_readiness_refuses_symlink(tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    target.write_text('{"status":"traffic_started"}')
    output = tmp_path / "output"
    output.mkdir(mode=0o700)
    (output / "readiness.json").symlink_to(target)

    with pytest.raises(OSError):
        generator._private_json(output / "readiness.json")


def test_runner_has_no_selector_or_interface_mutation() -> None:
    guest = (generator.ROOT / "guest.py").read_text()
    assert "ip link set" not in guest
    assert "nmcli" not in guest
    assert '"nic0"' not in guest and '"nic5"' not in guest
    generator.unchanged_sources()


def test_runner_embedded_host_key_pin_matches_shipped_pin() -> None:
    source = generator.RUNNER.read_text()
    actual = hashlib.sha256(
        (generator.ROOT / "required-host-known_hosts").read_bytes()
    ).hexdigest()

    assert f'KNOWN_HOSTS_SHA256 = "{actual}"' in source


def test_network_collector_runs_bounded_fixed_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = json.dumps({"fedora": {"result": {}}, "dns": {"result": {}}})
    calls: list[tuple[Sequence[str], dict[str, Any]]] = []

    class Process:
        pid = 42
        returncode = 0

        def __init__(self, argv: Sequence[str], **kwargs: Any) -> None:
            calls.append((argv, kwargs))

        def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
            self.timeout = timeout
            return payload.encode(), b""

    monkeypatch.setattr(subprocess, "Popen", Process)

    fedora, dns = generator.collect_network(time.monotonic() + 10)

    argv, kwargs = calls[0]
    assert argv == [sys.executable, "-I", str(generator.RUNNER), "--probe"]
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["start_new_session"] is True
    assert fedora == {"result": {}}
    assert dns == {"result": {}}


def test_network_collector_kills_owned_process_group_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    killed: list[tuple[int, int]] = []

    class Process:
        pid = 42

        def __init__(self, *_: Any, **__: Any) -> None:
            self.calls = 0

        def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
            self.calls += 1
            if self.calls == 1:
                raise subprocess.TimeoutExpired("probe", timeout)
            return b"", b""

    monkeypatch.setattr(subprocess, "Popen", Process)
    monkeypatch.setattr(
        generator.os, "killpg", lambda pid, sig: killed.append((pid, sig))
    )

    with pytest.raises(TimeoutError, match="deadline expired"):
        generator.collect_network(time.monotonic() + 10)

    assert killed == [(42, generator.signal.SIGKILL)]


def test_network_collector_rejects_failed_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Process:
        pid = 42
        returncode = 1

        def __init__(self, *_: Any, **__: Any) -> None:
            pass

        def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
            return b"{}", b"failed"

    monkeypatch.setattr(subprocess, "Popen", Process)

    with pytest.raises(generator.Rejected, match="bounded contract"):
        generator.collect_network(time.monotonic() + 10)
