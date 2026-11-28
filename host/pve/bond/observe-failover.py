#!/usr/bin/env python3
"""Capture read-only PVE bond snapshots; operator corroboration remains separate."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from typing import Any

INTERFACES_SHA256 = "09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29"
PHASES = ("baseline", "primary-disconnected", "recovered", "standby-disconnected")
TARGETS = ("192.168.0.1", "192.168.0.250", "192.168.0.251", "192.168.0.186")
FIELDS = (
    "carrier",
    "carrier_changes",
    "carrier_up_count",
    "carrier_down_count",
    "speed",
)


class Rejected(ValueError):
    """The captured snapshot does not meet the requested physical stage."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Rejected(message)


def read(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        return {
            "text": raw.decode("utf-8", errors="replace"),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "raw_hex": raw.hex(),
            "error": None,
        }
    except OSError as error:
        return {"text": None, "error": str(error)}


def command(argv: list[str], timeout: int = 10) -> dict[str, Any]:
    try:
        result = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
        return {
            "argv": argv,
            "exit": result.returncode,
            "stdout": result.stdout.decode("utf-8", errors="replace"),
            "stderr": result.stderr.decode("utf-8", errors="replace"),
            "error": None,
        }
    except subprocess.TimeoutExpired as error:
        return {
            "argv": argv,
            "exit": None,
            "stdout": (error.stdout or b"").decode("utf-8", errors="replace"),
            "stderr": (error.stderr or b"").decode("utf-8", errors="replace"),
            "error": str(error),
        }
    except OSError as error:
        return {
            "argv": argv,
            "exit": None,
            "stdout": "",
            "stderr": "",
            "error": str(error),
        }


def capture(root: Path = Path("/")) -> dict[str, Any]:
    """Finish all independent reads before any phase validation."""
    started = time.monotonic()
    stamp = datetime.now(timezone.utc).isoformat()
    interfaces = read(root / "etc/network/interfaces")
    commands = {
        "links": command(["ip", "-j", "link", "show"]),
        "addresses": command(["ip", "-j", "address", "show"]),
        "routes": command(["ip", "-j", "-4", "route", "show", "default"]),
    }
    counters = {
        device: {
            field: read(root / "sys/class/net" / device / field) for field in FIELDS
        }
        for device in ("nic0", "nic5")
    }
    pings = {
        target: command(["ping", "-I", "vmbr0", "-c", "2", "-W", "2", target], 8)
        for target in TARGETS
    }
    guests = {vm: command(["qm", "status", vm]) for vm in ("100", "200")}
    interfaces_after = read(root / "etc/network/interfaces")
    bond = read(root / "proc/net/bonding/bond0")
    active_slave = read(root / "sys/class/net/bond0/bonding/active_slave")
    return {
        "started_at": stamp,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "started_monotonic": started,
        "completed_monotonic": time.monotonic(),
        "hostname": socket.gethostname(),
        "interfaces": interfaces,
        "interfaces_after": interfaces_after,
        "bond": bond,
        "active_slave": active_slave,
        "commands": commands,
        "counters": counters,
        "pings": pings,
        "guests": guests,
    }


def text(record: dict[str, Any]) -> str:
    require(
        record["error"] is None and isinstance(record["text"], str), "file read failed"
    )
    return str(record["text"])


def output(record: dict[str, Any]) -> str:
    require(
        record["exit"] == 0 and record["error"] is None and not record["stderr"],
        "read-only command failed",
    )
    return str(record["stdout"])


def indexed(records: Any) -> dict[str, Any]:
    require(isinstance(records, list), "complete interface list required")
    result: dict[str, Any] = {}
    for record in records:
        require(
            isinstance(record, dict) and isinstance(record.get("ifname"), str),
            "interface identity required",
        )
        require(record["ifname"] not in result, "duplicate interface")
        result[record["ifname"]] = record
    require(
        {"nic0", "nic5", "bond0", "vmbr0"} <= result.keys(),
        "required interface missing",
    )
    return result


def bond_fields(section: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in section.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            require(key not in result, "duplicate bond field")
            result[key] = value
    return result


def validate(snapshot: dict[str, Any], phase: str) -> dict[str, Any]:
    require(phase in PHASES, "unknown physical stage")
    require(snapshot["hostname"] == "pve", "host identity drift")
    interfaces = text(snapshot["interfaces"])
    require(
        snapshot["interfaces"]["sha256"] == INTERFACES_SHA256
        and snapshot["interfaces_after"]["sha256"] == INTERFACES_SHA256
        and text(snapshot["interfaces_after"]) == interfaces,
        "interfaces drift",
    )
    active = "nic5" if phase == "primary-disconnected" else "nic0"
    down = {"primary-disconnected": "nic0", "standby-disconnected": "nic5"}.get(phase)
    sections = text(snapshot["bond"]).split("Slave Interface: ")
    require(len(sections) == 3, "bond member count drift")
    header = bond_fields(sections[0])
    require(
        header.get("Bonding Mode") == "fault-tolerance (active-backup)"
        and header.get("Primary Slave") == "nic0 (primary_reselect always)"
        and header.get("MII Status") == "up"
        and header.get("MII Polling Interval (ms)") == "100"
        and header.get("Currently Active Slave") == active,
        "bond policy or active member drift",
    )
    require(
        text(snapshot["active_slave"]).strip() == active, "active member disagreement"
    )
    slaves: dict[str, dict[str, str]] = {}
    for section in sections[1:]:
        name = section.splitlines()[0]
        require(name not in slaves, "duplicate bond member")
        slaves[name] = bond_fields(section)
    require(set(slaves) == {"nic0", "nic5"}, "bond membership drift")
    links = indexed(json.loads(output(snapshot["commands"]["links"])))
    addresses = indexed(json.loads(output(snapshot["commands"]["addresses"])))
    speeds: dict[str, int | None] = {}
    counters: dict[str, dict[str, int | None]] = {}
    for name in ("nic0", "nic5", "bond0", "vmbr0"):
        link = links[name]
        require(link["mtu"] == 1500 and "UP" in link["flags"], "link or MTU drift")
        require(
            link.get("master")
            == ({"nic0": "bond0", "nic5": "bond0", "bond0": "vmbr0"}.get(name)),
            "bridge membership drift",
        )
        if name not in ("nic0", "nic5"):
            require(
                link["operstate"] == "UP" and "LOWER_UP" in link["flags"],
                "management link down",
            )
            continue
        is_down = name == down
        require(
            slaves[name].get("MII Status") == ("down" if is_down else "up"),
            "bond carrier drift",
        )
        require(
            link["operstate"] == ("DOWN" if is_down else "UP")
            and (
                ("LOWER_UP" not in link["flags"])
                if is_down
                else ("LOWER_UP" in link["flags"])
            ),
            "member carrier disagrees with stage",
        )
        values: dict[str, int | None] = {}
        for field in FIELDS:
            record = snapshot["counters"][name][field]
            if field == "speed" and is_down and record["error"] is not None:
                values[field] = None
            else:
                raw = text(record).strip()
                require(
                    raw.isascii()
                    and (raw.isdecimal() or (field == "speed" and raw == "-1")),
                    "noncanonical sysfs counter",
                )
                values[field] = int(raw)
        require(
            values["carrier"] == (0 if is_down else 1), "sysfs carrier disagreement"
        )
        require(
            (values["speed"] is None or isinstance(values["speed"], int))
            if is_down
            else values["speed"] == (10000 if name == "nic0" else 40000),
            "member speed drift",
        )
        counters[name] = values
        speeds[name] = values["speed"]
    require(
        all(not addresses[name]["addr_info"] for name in ("nic0", "nic5", "bond0")),
        "member address drift",
    )
    ipv4 = [
        entry for entry in addresses["vmbr0"]["addr_info"] if entry["family"] == "inet"
    ]
    require(
        len(ipv4) == 1
        and ipv4[0]["local"] == "192.168.0.188"
        and ipv4[0]["prefixlen"] == 24,
        "management address drift",
    )
    routes = json.loads(output(snapshot["commands"]["routes"]))
    require(
        isinstance(routes, list)
        and len(routes) == 1
        and routes[0].get("dst") == "default"
        and routes[0].get("gateway") == "192.168.0.1"
        and routes[0].get("dev") == "vmbr0",
        "default route drift",
    )
    require(set(snapshot["pings"]) == set(TARGETS), "source ping membership drift")
    for record in snapshot["pings"].values():
        output(record)
    require(set(snapshot["guests"]) == {"100", "200"}, "guest status membership drift")
    for record in snapshot["guests"].values():
        require(output(record).strip() == "status: running", "guest not running")
    return {
        "phase": phase,
        "active_slave": active,
        "speed_mbps": speeds,
        "counters": counters,
        "task_complete": False,
        "physical_action_verified": False,
        "no_packet_loss_proven": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=PHASES, nargs="?", default="baseline")
    args = parser.parse_args()
    require(
        os.geteuid() == 0 and socket.gethostname() == "pve",
        "read-only PVE root execution required",
    )
    snapshot = capture()
    report: dict[str, Any] = {
        "snapshot": snapshot,
        "accepted": False,
        "task_complete": False,
        "physical_action_verified": False,
        "no_packet_loss_proven": False,
    }
    try:
        report["validation"] = validate(snapshot, args.phase)
        report["accepted"] = True
    except (Rejected, KeyError, TypeError, ValueError) as error:
        report["validation_error"] = str(error)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
