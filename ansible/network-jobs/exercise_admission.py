"""Credential-free inspection of saved fixed-port exercise evidence.

This check-only CLI opens private files, never a transport. Successful inspection
is a blocked draft report: device recovery, operator decisions and current live
access cannot be established by supplied booleans or these saved captures.
"""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any, NoReturn

_BASE = Path(__file__).resolve().parent
PORT = "1/1/47"
EE_DIGEST = "7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2"
OBSERVER_SHA256 = "ed2140104ada5b13d1e5b5d6876bb10f60b6c6dd768fb6e333194d2bde3d7c79"
_SOURCES = {
    _BASE / "exercise_observation.py": OBSERVER_SHA256,
    _BASE
    / "collect-port-evidence.py": "255e6c9244e82e9d9294b3c246db21a393b53af4e54166a29e7579904af1e8c1",
    _BASE
    / "port_description.py": "6ddbe2c29a1af384e3a0e25902ce2e35affdee81898f5761b29a82aa32441f84",
    _BASE.parent
    / "network-audit/bootstrap-identity.py": "9040bc7551266f7a55d1ba46cf080edeca31b1161ac6663e16db3a29d5ed13e2",
    _BASE.parent
    / "network-audit/capture.py": "f2534d3e46490894e7af821e70192469064b9ef71d58ba825a23f77ea0c26e51",
    _BASE.parent
    / "network-audit/run-audit.py": "1d23b99a219b7bc586b75f3676d663a62e2ecce6b338b7a8a86c2e7c840f0635",
    _BASE
    / "brocade-port-description.yaml": "dde07fd8133438613c5c3502e89a08fb56ff2b2ea20dad48a614d5dbf497eeca",
    Path(__file__).resolve(): hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
}
LIMIT = 8 * 1024 * 1024
PHYSICAL_PORTS = {
    *(f"1/1/{number}" for number in range(1, 49)),
    *(f"1/2/{number}" for number in range(1, 11)),
    *(f"1/3/{number}" for number in range(1, 9)),
}
MAC = r"[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}"
EXTERNAL_GATES = (
    "Task 7.2 recovery and actual device-restore acceptance",
    "Fresh encrypted pre-change backup and actual-destination recovery matching this baseline",
    "Responsive independent privileged serial rescue and fresh management/root access",
    "Effective writer privilege and account-only bootstrap/removal acceptance on this firmware",
    "Reserved-purpose acceptance for the selected port",
    "Approved window with recovery allowance and exclusion of concurrent switch writers",
    "Current firmware help and exact reviewed operational entrypoints",
    "Fresh exact baseline and unused-port recheck immediately before each write",
)


class Rejected(ValueError):
    """Saved evidence cannot be inspected; private input is never echoed."""


def unchanged_sources() -> None:
    for path, expected in _SOURCES.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise Rejected("admission inspection source drift")


unchanged_sources()
import exercise_observation as observation  # noqa: E402

engine = observation.engine
bootstrap = observation.bootstrap
COMMANDS = observation.COMMANDS


def _private(path: Path, *, directory: bool = False) -> None:
    if (
        not path.is_absolute()
        or path != path.resolve()
        or any(part.is_symlink() for part in (path, *path.parents))
    ):
        raise Rejected("private path must be absolute without symlinks")
    info = path.lstat()
    if (
        info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)
        or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
        or (not directory and info.st_nlink != 1)
    ):
        raise Rejected("private artifact ownership, mode or links")


def _read(path: Path) -> bytes:
    _private(path.parent, directory=True)
    _private(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= LIMIT:
            raise Rejected("private artifact size or type")
        raw = bytearray()
        while len(raw) <= LIMIT:
            chunk = os.read(fd, min(65536, LIMIT + 1 - len(raw)))
            if not chunk:
                break
            raw.extend(chunk)
        after = os.fstat(fd)
        if (
            len(raw) != before.st_size
            or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            or (before.st_dev, before.st_ino)
            != (path.lstat().st_dev, path.lstat().st_ino)
        ):
            raise Rejected("private artifact changed during read")
        _private(path)
        return bytes(raw)
    finally:
        os.close(fd)


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise Rejected("duplicate evidence key")
        value[key] = item
    return value


def _terminal(raw: bytes) -> str:
    try:
        decoded = raw.decode("ascii")
        chronology = re.sub(r"\x1b\[[0-9;]*m", "", decoded)
        terminal = re.search(
            r"(?:^|\r?\n)(?:(?:SSH@)?headwater(?:[>#]|\(config[^\r\n()]*\)#)|User Name:|Password:)",
            chronology,
        )
        if (
            terminal
            and observation.collector.capture.PAGER in chronology[terminal.end() :]
        ):
            raise Rejected("pager follows terminal boundary")
        consumed = observation.collector.capture.consumed_pagers(decoded)
        if re.search(r"\r(?!\n)|[\x08\x7f]", consumed):
            raise Rejected("raw terminal control")
        if bootstrap.ERROR.search(consumed) or bootstrap.DENIED.search(consumed):
            raise Rejected("raw terminal error")
        cleaned = bootstrap.cleaned(consumed)
        if bootstrap.ERROR.search(cleaned) or bootstrap.DENIED.search(cleaned):
            raise Rejected("rendered terminal error")
        return cleaned
    except (ValueError, bootstrap.Rejected) as error:
        raise Rejected("raw terminal boundary") from error


def _command(raw: bytes, command: str) -> str:
    lines = _terminal(raw).strip().splitlines()
    if (
        len(lines) < 3
        or lines[0] != command
        or re.fullmatch(r"(?:SSH@)?headwater#", lines[-1]) is None
        or any(
            bootstrap.ANY_PROMPT.fullmatch(line)
            or re.fullmatch(r"(?:User Name:|Password:)\s*", line)
            for line in lines[1:-1]
        )
    ):
        raise Rejected("command capture boundary")
    return "\n".join(lines[1:-1])


def _timestamps(payload: dict[str, Any]) -> tuple[str, str]:
    values = []
    for key in ("observed_at", "completed_at"):
        value = payload.get(key)
        if type(value) is not str:
            raise Rejected("observation timestamp")
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise Rejected("observation timestamp timezone")
        values.append(stamp)
    if values[1] < values[0]:
        raise Rejected("observation timestamp order")
    return payload["observed_at"], payload["completed_at"]


def unused_observations(responses: dict[str, str]) -> dict[str, Any]:
    """Parse only the complete table shapes observed on this fixed model."""
    header = "Port Link State Dupl Speed Trunk Tag Pvid Pri MAC Name"
    physical: dict[str, list[str]] = {}
    virtual: set[str] = set()
    headers = 0
    for line in responses["show interfaces brief"].splitlines():
        words = line.split()
        if not words:
            continue
        if " ".join(words) == header:
            headers += 1
            continue
        if headers == 0 or len(words) < 10 or re.fullmatch(MAC, words[9]) is None:
            raise Rejected("interface brief table shape")
        name = words[0]
        if name in PHYSICAL_PORTS:
            if name in physical:
                raise Rejected("duplicate physical port row")
            physical[name] = words
        elif name == "mgmt1" or re.fullmatch(r"ve[1-9][0-9]*", name):
            if name in virtual:
                raise Rejected("duplicate management interface row")
            virtual.add(name)
        else:
            raise Rejected("unknown interface brief row")
    if set(physical) != PHYSICAL_PORTS or "mgmt1" not in virtual:
        raise Rejected("incomplete interface brief table")
    selected = physical[PORT]
    if len(selected) != 10:
        raise Rejected("selected port has a contradictory interface name")
    if selected[1:6] != ["Down", "None", "None", "None", "None"]:
        raise Rejected("selected port is active or ambiguous")

    totals = []
    entries: set[tuple[str, ...]] = set()
    mac_headers = 0
    selected_macs = 0
    for line in responses["show mac-address"].splitlines():
        words = line.split()
        if not words:
            continue
        total = re.fullmatch(
            r"Total active entries from all ports = ([0-9]+)", line.strip()
        )
        if total:
            totals.append(int(total.group(1)))
            continue
        if words == ["MAC-Address", "Port", "Type", "Index", "VLAN"]:
            mac_headers += 1
            continue
        if (
            mac_headers == 0
            or len(words) != 5
            or re.fullmatch(MAC, words[0]) is None
            or words[1] not in PHYSICAL_PORTS
            or words[2] not in ("Dynamic", "Static")
            or not words[3].isdigit()
            or not words[4].isdigit()
            or not 1 <= int(words[4]) <= 4094
        ):
            raise Rejected("learned MAC table shape")
        entry = tuple(words)
        if entry in entries:
            raise Rejected("duplicate learned MAC row")
        entries.add(entry)
        selected_macs += words[1] == PORT
    if len(totals) != 1 or mac_headers == 0 or totals[0] != len(entries):
        raise Rejected("incomplete learned MAC table")
    if selected_macs:
        raise Rejected("selected port has learned MAC entries")

    detail = responses[f"show interfaces ethernet {PORT}"]
    lines = [line.strip() for line in detail.splitlines() if line.strip()]
    expected = f"GigabitEthernet{PORT} is down, line protocol is down"
    if (
        not lines
        or lines[0] != expected
        or sum(line.startswith("GigabitEthernet") for line in lines) != 1
    ):
        raise Rejected("selected port detail link state")
    for marker in (
        "Not member of any active trunks",
        "Not member of any configured trunks",
        "No port name",
    ):
        if lines.count(marker) != 1:
            raise Rejected("selected port detail marker")
    queue = [i for i, line in enumerate(lines) if line == "Egress queues:"]
    tail = lines[queue[0] + 1 :] if len(queue) == 1 else []
    if len(tail) != 9 or tail[0].split() != [
        "Queue",
        "counters",
        "Queued",
        "packets",
        "Dropped",
        "Packets",
    ]:
        raise Rejected("incomplete selected port detail")
    for number, line in enumerate(tail[1:]):
        words = line.split()
        if (
            len(words) != 3
            or words[0] != str(number)
            or not all(value.isdigit() for value in words[1:])
        ):
            raise Rejected("incomplete selected port queues")
    return {
        "physical_port_rows": len(physical),
        "learned_mac_rows": len(entries),
        "selected_port_link": "down",
        "selected_port_learned_mac_count": 0,
        "selected_port_description_absent": True,
    }


def check_evidence(evidence_path: Path, captures_directory: Path) -> dict[str, Any]:
    """Inspect an explicitly mapped capture directory without granting admission."""
    unchanged_sources()
    _private(captures_directory, directory=True)
    raw_evidence = _read(evidence_path)
    payload = json.loads(raw_evidence, object_pairs_hook=_object)
    running, startup = engine.evidence_config(payload, PORT)
    if running != startup:
        raise Rejected("stable saved startup baseline required")
    if PORT in engine.stanzas(startup) or any(
        re.match(r"username homelab_writer\b", line.lstrip()) for line in startup
    ):
        raise Rejected("writer and selected interface must be absent")
    observation._audit(startup)
    roots = [line for line in startup if re.match(r"username root\b", line.lstrip())]
    if (
        len(roots) != 1
        or re.fullmatch(r"username root password \S[^\r\n]*", roots[0]) is None
    ):
        raise Rejected("original root baseline required")
    observed_at, completed_at = _timestamps(payload)
    recorded = payload.get("captures_directory")
    if (
        type(recorded) is not str
        or not Path(recorded).is_absolute()
        or ".." in Path(recorded).parts
        or Path(recorded).name != captures_directory.name
    ):
        raise Rejected("recorded capture directory mapping")
    digests = payload["raw_capture_sha256"]
    if len(digests) != 10:
        raise Rejected("complete own-audit authentication captures required")
    normal = {path.name for path in captures_directory.glob("capture-*.txt")}
    if normal != set(digests):
        raise Rejected("missing or unexpected normal captures")
    captures = []
    for name in sorted(digests):
        raw = _read(captures_directory / name)
        if hashlib.sha256(raw).hexdigest() != digests[name]:
            raise Rejected("normal capture hash mismatch")
        captures.append(raw)
    auth = [_terminal(raw) for raw in captures[:4]]
    patterns = (
        r"\n?(?:SSH@)?headwater>\s*",
        r"enable\nUser Name:\s*",
        r"homelab_audit\nPassword:\s*",
        r"\n(?:SSH@)?headwater#\s*",
    )
    if any(
        re.fullmatch(pattern, text) is None
        for pattern, text in zip(patterns, auth, strict=True)
    ):
        raise Rejected("own audit authentication boundaries")
    for command, raw in zip(COMMANDS, captures[4:], strict=True):
        if _command(raw, command) != payload["responses"][command]:
            raise Rejected("response differs from actual command capture")
    provenance = "reviewed_collector"
    if "wire_capture" in payload and "observation_source_sha256" not in payload:
        raise Rejected("wire capture requires observer source provenance")
    if "observation_source_sha256" in payload:
        if payload["observation_source_sha256"] != observation.SOURCE_SHA256:
            raise Rejected("observation source provenance mismatch")
        wire = payload.get("wire_capture")
        if (
            type(wire) is not dict
            or set(wire) != {"path", "sha256"}
            or wire["path"] != str(Path(recorded) / "received.raw")
        ):
            raise Rejected("wire capture provenance")
        raw_wire = _read(captures_directory / "received.raw")
        if hashlib.sha256(raw_wire).hexdigest() != wire[
            "sha256"
        ] or raw_wire != b"".join(captures):
            raise Rejected("wire capture differs from complete normal captures")
        provenance = "reviewed_observation"
    facts = unused_observations(payload["responses"])
    preview = engine.build_preview(payload, PORT, "homelab-description-exercise")
    unchanged_sources()
    return {
        "schema": 1,
        "status": "draft_blocked",
        "read_only": True,
        "saved_evidence_inspection_passed": True,
        "admitted": False,
        "execute_available": False,
        "task_7_4_complete": False,
        "host": engine.HOST,
        "selected_port": PORT,
        "observed_at": observed_at,
        "completed_at": completed_at,
        "baseline_running_sha256": engine.configuration_hash(running),
        "baseline_startup_sha256": engine.configuration_hash(startup),
        "evidence_sha256": hashlib.sha256(raw_evidence).hexdigest(),
        "capture_provenance": provenance,
        "saved_capture_only": True,
        "provenance_limit": "Declared reviewed source hashes match local files; private digests do not authenticate original execution or current live state.",
        "recorded_captures_directory": recorded,
        "inspected_captures_directory": str(captures_directory),
        "capture_directory_relocated": recorded != str(captures_directory),
        "expected_execution_environment_sha256": EE_DIGEST,
        "actual_execution_environment_verified": False,
        "draft_preview_sha256": preview.preview_sha256,
        "saved_unused_port_observations": facts,
        "external_gates_not_verified_by_this_check": list(EXTERNAL_GATES),
        "recheck_required": "Fresh full baseline, unused port, management/root and independent serial rescue observations are required before writes; this saved inspection defines no freshness cutoff.",
        "serialization_and_inverse_acceptance": "Unverified; only a complete admitted exercise can establish these outcomes.",
    }


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Rejected("check-only arguments required")


def main() -> int:
    parser = _Parser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--captures", type=Path, required=True)
    try:
        args = parser.parse_args()
        report = check_evidence(args.evidence, args.captures)
    except (OSError, ValueError, TypeError, bootstrap.Rejected) as error:
        print(
            "Saved evidence inspection rejected; execution is unavailable.",
            file=sys.stderr,
        )
        del error
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
