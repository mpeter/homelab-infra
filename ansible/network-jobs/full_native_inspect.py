#!/usr/bin/env python3
"""Collect cancelled native-mode help and current switch facts; never apply a leaf."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

import exercise_observation as observation
import port_description as evidence
import port_exercise_ledger as storage
import port_writer
import trunk_link_admission
import trunk_plan

syntax = port_writer._syntax
Rejected = evidence.Rejected
PORTS = ("1/2/2", "1/3/1")
HELP_COMMANDS = ("dual-mode 1 ?", "no dual-mode 1 ?")
READ_COMMANDS = tuple(f"show interfaces ethernet {port}" for port in PORTS)
SOURCE_PATHS = {
    **observation.SOURCE_PATHS,
    "writer": Path(port_writer.__file__).resolve(),
    "syntax": Path(__file__).with_name("inspect-port-syntax.py").resolve(),
    "ledger": Path(storage.__file__).resolve(),
    "plan": Path(trunk_plan.__file__).resolve(),
    "links": Path(trunk_link_admission.__file__).resolve(),
    "native_inspector": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}


def unchanged_sources() -> None:
    observation.unchanged_sources()
    port_writer.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("native inspection source drift")


class Credentials:
    """Load stdin only when the first accepted pinned handshake requests it."""

    def __init__(self) -> None:
        self.payload: dict[str, str] | None = None

    def __getitem__(self, key: str) -> str:
        if key not in ("root_password", "audit_password"):
            raise Rejected("credential key")
        if self.payload is None:
            raw = sys.stdin.read(8193)
            try:
                value = json.loads(
                    raw, object_pairs_hook=syntax.bootstrap.credential_object
                )
            except (ValueError, UnicodeError, syntax.bootstrap.Rejected) as error:
                raise Rejected("credential shape") from error
            if (
                len(raw) > 8192
                or not isinstance(value, dict)
                or set(value) != {"root_password", "audit_password"}
                or not isinstance(value["audit_password"], str)
                or re.fullmatch(r"[A-Za-z0-9]{32,48}", value["audit_password"]) is None
                or not isinstance(value["root_password"], str)
                or not 0 < len(value["root_password"]) <= 256
                or any(
                    ord(char) < 32 or ord(char) > 126 for char in value["root_password"]
                )
            ):
                raise Rejected("credential shape")
            self.payload = value
        return self.payload[key]


def transition(console: Any, command: str, prompt: str) -> str:
    allowed = {
        ("configure terminal", syntax.CONFIG),
        ("exit", syntax.CONFIG),
        ("exit", syntax.EXEC),
    }
    allowed.update(
        (f"interface ethernet {port}", interface_pattern(port)) for port in PORTS
    )
    if (command, prompt) not in allowed:
        raise Rejected("mode command boundary")
    unchanged_sources()
    console.channel.sendall(command + "\r")
    response = syntax.read_mode(console, prompt)
    lines = response.strip().splitlines()
    if len(lines) != 2 or lines[0] != command or re.fullmatch(prompt, lines[1]) is None:
        raise Rejected("mode echo boundary")
    prompt_text: str = lines[1]
    return prompt_text


def interface_pattern(port: str) -> str:
    if port not in PORTS:
        raise Rejected("fixed primary/gateway port required")
    # Learn the actual numeric interface mode from the validated command reply.
    return r"(?:SSH@)?headwater\(config-if-e[1-9][0-9]{0,5}-" + re.escape(port) + r"\)#"


def help_query(console: Any, command: str, prompt: str) -> str:
    if command not in HELP_COMMANDS or not any(
        re.fullmatch(interface_pattern(port), prompt) for port in PORTS
    ):
        raise Rejected("help command or observed mode boundary")
    unchanged_sources()
    pattern = re.escape(prompt)
    console.channel.sendall(command)  # '?' is sent without CR; the leaf never executes.
    response = syntax.read_mode(console, pattern, retained=command[:-1].rstrip())
    lines = response.strip().splitlines()
    if (
        len(lines) < 3
        or lines[0] not in (command, command[:-1].rstrip())
        or any(syntax.bootstrap.ANY_PROMPT.search(line) for line in lines[1:-1])
        or not "\n".join(lines[1:-1]).strip()
    ):
        raise Rejected("help echo or body boundary")
    console.channel.sendall("\x03")
    cleared = syntax.read_mode(console, pattern, clearing=True)
    if re.fullmatch(r"(?:\^C)?\n" + pattern + r" *", cleared) is None:
        raise Rejected("fresh empty prompt required after cancellation")
    return "\n".join(lines[1:-1])


def read_command(console: Any, command: str) -> str:
    if command not in READ_COMMANDS:
        raise Rejected("read command boundary")
    unchanged_sources()
    console.channel.sendall(command + "\r")
    console.read(syntax.bootstrap.PROMPT)
    raw = (
        (console.runtime / f"capture-{console.sequence:02}.txt")
        .read_bytes()
        .decode("ascii")
    )
    if syntax.bootstrap.DENIED.search(raw) or syntax.bootstrap.ERROR.search(raw):
        raise Rejected("raw command error")
    consumed = observation.collector.capture.consumed_pagers(raw)
    if re.search(r"\r(?!\n)|[\x08\x7f]", consumed):
        raise Rejected("terminal overwrite or control")
    lines = syntax.bootstrap.cleaned(consumed).strip().splitlines()
    if (
        len(lines) < 3
        or lines[0] != command
        or re.fullmatch(syntax.EXEC + r" *", lines[-1]) is None
        or any(syntax.bootstrap.ANY_PROMPT.search(line) for line in lines[1:-1])
    ):
        raise Rejected("read command boundary")
    return "\n".join(lines[1:-1])


def inspect(
    pin: Path,
    runtime: Path,
    parent: Path,
    baseline: tuple[str, ...],
    credentials: Credentials,
) -> dict[str, Any]:
    unchanged_sources()
    trunk_plan.build_plan(baseline, baseline)
    with storage.locked_exercise(parent, runtime) as guarded:
        if os.path.lexists(guarded.pending):
            raise Rejected("pending operation blocks inspection")

        def audit(label: str) -> dict[str, Any]:
            unchanged_sources()
            guarded.guard()
            capture = Path(tempfile.mkdtemp(prefix=label + "-audit-", dir=runtime))
            payload = observation.observe(
                pin, capture, baseline, lambda: credentials["audit_password"]
            )
            if evidence.evidence_config(payload, "1/1/47") != (baseline, baseline):
                raise Rejected("complete running/startup baseline drift")
            brief = payload["responses"]["show interfaces brief"]
            trunk_link_admission.require_links(brief)
            rows = {
                words[0]: words
                for line in brief.splitlines()
                if (words := line.split())
                and words[0] in trunk_link_admission.EXPECTED_SPEEDS
            }
            if any(
                row[1:3] != ["Up", "Forward"] or row[6:8] != ["No", "1"]
                for row in rows.values()
            ):
                raise Rejected("baseline native forwarding/PVID drift")
            guarded.guard()
            return payload

        before = audit("before")
        bootstrap = observation._load(
            "full_native_inspection_bootstrap", observation.SOURCE_PATHS["bootstrap"]
        )
        consoles: list[Any] = []

        class Console(observation._Console):
            def __init__(self, channel: Any, password: str, capture_runtime: Path):
                super().__init__(channel, password, capture_runtime)
                consoles.append(self)

        bootstrap.Console = Console
        help_bodies: dict[str, dict[str, str]] = {}
        modes: dict[str, str] = {}
        interfaces: dict[str, str] = {}
        try:
            with bootstrap.session(pin, runtime, user="root", payload=credentials) as (
                console,
                _,
            ):
                root_runtime = Path(console.runtime)
                if root_runtime.parent != runtime or not root_runtime.name.startswith(
                    "root-"
                ):
                    raise Rejected("root capture runtime boundary")
                observation._private_path(root_runtime, directory=True)
                for command in READ_COMMANDS:
                    guarded.guard()
                    interfaces[command] = read_command(console, command)
                transition(console, "configure terminal", syntax.CONFIG)
                for port in PORTS:
                    guarded.guard()
                    modes[port] = transition(
                        console, f"interface ethernet {port}", interface_pattern(port)
                    )
                    help_bodies[port] = {}
                    for command in HELP_COMMANDS:
                        guarded.guard()
                        help_bodies[port][command] = help_query(
                            console, command, modes[port]
                        )
                    transition(console, "exit", syntax.CONFIG)
                transition(console, "exit", syntax.EXEC)
        finally:
            for console in consoles:
                console.wire.close_capture()
        for path in (
            *sorted(root_runtime.glob("capture-*.txt")),
            root_runtime / "received.raw",
        ):
            observation._sync(path)
        observation._sync(root_runtime)
        after = audit("after")
        unchanged_sources()
        guarded.guard()
        report = {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "scope": "primary_gateway_cancelled_native_help",
            "ports": PORTS,
            "observed_interface_prompts": modes,
            "help": help_bodies,
            "interfaces": interfaces,
            "baseline_sha256": trunk_plan.BASELINE_SHA256,
            "before_evidence_sha256": evidence.digest(before),
            "after_evidence_sha256": evidence.digest(after),
            "source_sha256": SOURCE_SHA256,
            "execution_environment_sha256": evidence.EE_DIGEST,
            "captures_directory": str(root_runtime),
            "raw_capture_sha256": {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(root_runtime.glob("capture-*.txt"))
            },
            "wire_capture_sha256": hashlib.sha256(
                (root_runtime / "received.raw").read_bytes()
            ).hexdigest(),
            "all_queries_cancelled": True,
            "complete_configuration_unchanged": True,
            "native_leaf_executed": False,
            "host_bond_verified": False,
            "serial_writer_verified": False,
            "execution_qualified": False,
        }
        storage.exclusive_write(
            runtime / "full-native-inspection.json", storage.canonical(report)
        )
    return {
        "inspection_passed": True,
        "native_leaf_executed": False,
        "execution_qualified": False,
        "private_runtime": str(runtime),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-evidence", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    runtime: Path | None = None
    try:
        pin, runtime = syntax.paths(os.environ)
        raw, _ = storage.read_file(args.baseline_evidence)
        anchor = json.loads(raw)
        baseline = evidence.configuration(anchor["responses"]["show configuration"])
        result = inspect(
            pin,
            runtime,
            Path(os.environ["BROCADE_RUNTIME_PRIVATE"]),
            baseline,
            Credentials(),
        )
    except Exception:
        print(
            f"Native inspection rejected; private runtime: {runtime}.", file=sys.stderr
        )
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
