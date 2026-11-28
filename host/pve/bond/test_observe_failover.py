"""Physical-stage snapshots retain expected carrier loss without accepting drift."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

BASE = Path(__file__).parent
SPEC = importlib.util.spec_from_file_location(
    "observe_failover", BASE / "observe-failover.py"
)
assert SPEC and SPEC.loader
observer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(observer)


def file_record(text: str) -> dict[str, Any]:
    return {
        "text": text,
        "error": None,
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
    }


def command_record(value: Any) -> dict[str, Any]:
    return {"exit": 0, "stdout": json.dumps(value), "stderr": "", "error": None}


def snapshot(phase: str = "baseline") -> dict[str, Any]:
    down = {"primary-disconnected": "nic0", "standby-disconnected": "nic5"}.get(phase)
    active = "nic5" if down == "nic0" else "nic0"
    bond = (
        "Bonding Mode: fault-tolerance (active-backup)\n"
        "Primary Slave: nic0 (primary_reselect always)\n"
        f"Currently Active Slave: {active}\nMII Status: up\nMII Polling Interval (ms): 100\n"
    )
    links = []
    counters = {}
    for name in ("nic0", "nic5", "bond0", "vmbr0"):
        is_down = name == down
        links.append(
            {
                "ifname": name,
                "mtu": 1500,
                "flags": ["UP"] if is_down else ["UP", "LOWER_UP"],
                "operstate": "DOWN" if is_down else "UP",
                "master": {"nic0": "bond0", "nic5": "bond0", "bond0": "vmbr0"}.get(
                    name
                ),
            }
        )
        if name in ("nic0", "nic5"):
            bond += (
                f"Slave Interface: {name}\nMII Status: {'down' if is_down else 'up'}\n"
            )
            counters[name] = {
                field: file_record(str(value))
                for field, value in {
                    "carrier": 0 if is_down else 1,
                    "carrier_changes": 24,
                    "carrier_up_count": 12,
                    "carrier_down_count": 12,
                    "speed": -1 if is_down else (10000 if name == "nic0" else 40000),
                }.items()
            }
    addresses = [
        {
            "ifname": name,
            "addr_info": [{"family": "inet", "local": "192.168.0.188", "prefixlen": 24}]
            if name == "vmbr0"
            else [],
        }
        for name in ("nic0", "nic5", "bond0", "vmbr0")
    ]
    return {
        "hostname": "pve",
        "interfaces": file_record((BASE / "interfaces").read_text()),
        "interfaces_after": file_record((BASE / "interfaces").read_text()),
        "bond": file_record(bond),
        "active_slave": file_record(active),
        "counters": counters,
        "commands": {
            "links": command_record(links),
            "addresses": command_record(addresses),
            "routes": command_record(
                [{"dst": "default", "gateway": "192.168.0.1", "dev": "vmbr0"}]
            ),
        },
        "pings": {
            target: {"exit": 0, "error": None, "stdout": "", "stderr": ""}
            for target in observer.TARGETS
        },
        "guests": {
            vm: {"exit": 0, "error": None, "stdout": "status: running\n", "stderr": ""}
            for vm in ("100", "200")
        },
    }


@pytest.mark.parametrize("phase", observer.PHASES)
def test_each_physical_stage(phase: str) -> None:
    result = observer.validate(snapshot(phase), phase)
    assert result["active_slave"] == (
        "nic5" if phase == "primary-disconnected" else "nic0"
    )
    assert (
        result["task_complete"]
        is result["physical_action_verified"]
        is result["no_packet_loss_proven"]
        is False
    )


def test_down_speed_read_error_retained() -> None:
    data = snapshot("primary-disconnected")
    data["counters"]["nic0"]["speed"] = {"text": None, "error": "Invalid argument"}
    assert observer.validate(data, "primary-disconnected")["speed_mbps"]["nic0"] is None
    assert data["counters"]["nic0"]["speed"]["error"] == "Invalid argument"
    with pytest.raises(observer.Rejected):
        observer.validate(data, "baseline")


@pytest.mark.parametrize(
    "change",
    (
        "interfaces",
        "active",
        "duplicate-link",
        "missing-address",
        "member-address",
        "extra-route",
        "primary",
        "ping",
        "guest",
        "carrier",
        "speed",
        "bridge",
    ),
)
def test_drift_rejected(change: str) -> None:
    data = snapshot()
    if change == "interfaces":
        data["interfaces"]["text"] += "# drift\n"
    elif change == "active":
        data["active_slave"]["text"] = "nic5"
    elif change == "primary":
        data["bond"]["text"] = data["bond"]["text"].replace(
            "primary_reselect always", "primary_reselect failure"
        )
    elif change in ("ping", "guest"):
        records = data["pings"] if change == "ping" else data["guests"]
        next(iter(records.values()))["exit"] = 1
    elif change in ("carrier", "speed"):
        data["counters"]["nic5"][change]["text"] = "0"
    else:
        name = (
            "links"
            if change in ("duplicate-link", "bridge")
            else "routes"
            if change == "extra-route"
            else "addresses"
        )
        values = json.loads(data["commands"][name]["stdout"])
        if change == "missing-address":
            values.pop()
        elif change == "member-address":
            values[0]["addr_info"] = [
                {"family": "inet", "local": "192.168.0.188", "prefixlen": 24}
            ]
        elif change == "bridge":
            values[0]["master"] = "vmbr0"
        else:
            values.append(copy.deepcopy(values[0]))
        data["commands"][name]["stdout"] = json.dumps(values)
    with pytest.raises(observer.Rejected):
        observer.validate(data, "baseline")


def test_capture_runs_only_fixed_reads_and_finishes_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake_command(argv: list[str], timeout: int = 10) -> dict[str, Any]:
        calls.append(argv)
        return {
            "argv": argv,
            "exit": 1,
            "stdout": "retained",
            "stderr": "failure",
            "error": None,
        }

    monkeypatch.setattr(observer, "command", fake_command)
    data = observer.capture(tmp_path)
    assert len(calls) == 9
    assert calls[:3] == [
        ["ip", "-j", "link", "show"],
        ["ip", "-j", "address", "show"],
        ["ip", "-j", "-4", "route", "show", "default"],
    ]
    assert calls[3:7] == [
        ["ping", "-I", "vmbr0", "-c", "2", "-W", "2", target]
        for target in observer.TARGETS
    ]
    assert calls[7:] == [["qm", "status", "100"], ["qm", "status", "200"]]
    assert data["commands"]["links"]["stdout"] == "retained"
    assert data["interfaces"]["error"] and data["bond"]["error"]


def test_command_timeout_retains_partial_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(
            args[0], 10, output=b"partial stdout", stderr=b"partial stderr"
        )

    monkeypatch.setattr(observer.subprocess, "run", timeout)
    result = observer.command(["qm", "status", "100"])
    assert result["exit"] is None and result["error"]
    assert result["stdout"] == "partial stdout"
    assert result["stderr"] == "partial stderr"


@pytest.mark.parametrize(
    "phase,device,speed",
    [
        ("primary-disconnected", "nic0", "10000"),
        ("standby-disconnected", "nic5", "40000"),
    ],
)
def test_down_speed_can_retain_nominal_value(
    phase: str, device: str, speed: str
) -> None:
    data = snapshot(phase)
    data["counters"][device]["speed"] = file_record(speed)
    assert observer.validate(data, phase)["speed_mbps"][device] == int(speed)


def test_interfaces_binding_uses_exact_bytes(tmp_path: Path) -> None:
    path = tmp_path / "interfaces"
    path.write_bytes((BASE / "interfaces").read_bytes().replace(b"\n", b"\r\n"))
    data = snapshot()
    data["interfaces"] = observer.read(path)
    data["interfaces_after"] = observer.read(path)
    with pytest.raises(observer.Rejected, match="interfaces drift"):
        observer.validate(data, "baseline")


def test_invalid_utf8_retained_without_aborting_read(tmp_path: Path) -> None:
    path = tmp_path / "bad"
    path.write_bytes(b"bad\xff")
    result = observer.read(path)
    assert result["raw_hex"] == b"bad\xff".hex()
    assert result["sha256"] == hashlib.sha256(b"bad\xff").hexdigest()


def test_completion_timestamp_follows_every_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    def clock() -> float:
        events.append("clock")
        return float(len(events))

    def read_file(path: Path) -> dict[str, Any]:
        events.append(str(path))
        return file_record("captured")

    monkeypatch.setattr(observer.time, "monotonic", clock)
    monkeypatch.setattr(observer, "read", read_file)
    monkeypatch.setattr(
        observer, "command", lambda argv, timeout=10: command_record([])
    )
    result = observer.capture()
    assert events[-1] == "clock"
    assert result["completed_monotonic"] > result["started_monotonic"]
    assert events[-2].endswith("bond0/bonding/active_slave")
