"""Two fixed read-only VLAN commands through the qualified audit transport."""

from collections.abc import Callable
import hashlib
from pathlib import Path
import re
import tempfile
from typing import Any

import exercise_observation as observation
import port_exercise

COMMANDS = ("show vlan 1", "show vlan 132")
SOURCE = Path(__file__).resolve()
SOURCE_SHA256 = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
Rejected = observation.Rejected


def unchanged_sources() -> None:
    observation.unchanged_sources()
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise Rejected("VLAN observation source drift")


def observe(
    pin: Path,
    runtime: Path,
    credential_provider: Callable[[], str],
    guard: Callable[[], None],
) -> dict[str, object]:
    """Capture fixed bodies; the separate membership parser owns acceptance."""
    unchanged_sources()
    observation._private_path(pin, directory=False)
    observation._private_path(runtime, directory=True)
    port_exercise.no_result(guard)
    fresh = Path(tempfile.mkdtemp(prefix="vlan-membership-", dir=runtime))
    consoles: list[Any] = []

    class Console(observation._Console):
        def __init__(self, channel: Any, password: str, capture_runtime: Path):
            consoles.append(self)
            super().__init__(channel, password, capture_runtime)

        def read(self, boundary: Any, allow_errors: bool = False) -> str:
            port_exercise.no_result(guard)
            unchanged_sources()
            try:
                return super().read(boundary, allow_errors=allow_errors)
            finally:
                port_exercise.no_result(guard)
                unchanged_sources()

    boot = observation._load(
        "standby_vlan_audit_bootstrap", observation.SOURCE_PATHS["bootstrap"]
    )
    boot.Console = Console
    unchanged_sources()
    try:
        with boot.session(
            pin,
            fresh,
            user=boot.USER,
            payload=observation._AuditInput(credential_provider),
        ) as (console, _):
            outputs: dict[str, str] = {}
            for command in COMMANDS:
                port_exercise.no_result(guard)
                unchanged_sources()
                console.channel.sendall(command + "\r")
                text = console.read(boot.PROMPT)
                lines = text.strip().splitlines()
                if (
                    len(lines) < 3
                    or lines[0] != command
                    or re.fullmatch(r"(?:SSH@)?headwater# *", lines[-1]) is None
                    or any(
                        re.fullmatch(r"(?:SSH@)?headwater[>#] *", line)
                        for line in lines[1:-1]
                    )
                ):
                    raise Rejected("fixed VLAN command echo or prompt boundary")
                outputs[command] = "\n".join(lines[1:-1])
            paths = (
                *sorted(console.runtime.glob("capture-*.txt")),
                console.runtime / "received.raw",
            )
            captures = {}
            for path in paths:
                observation._private_path(path, directory=False)
                observation._sync(path)
                captures[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            observation._sync(console.runtime)
            port_exercise.no_result(guard)
            unchanged_sources()
            return {
                "schema": 1,
                "commands": COMMANDS,
                "responses": outputs,
                "response_sha256": {
                    key: hashlib.sha256(value.encode("ascii")).hexdigest()
                    for key, value in outputs.items()
                },
                "captures_directory": str(console.runtime),
                "raw_capture_sha256": captures,
                "observation_source_sha256": dict(observation.SOURCE_SHA256),
                "vlan_observation_source_sha256": SOURCE_SHA256,
                "identity": boot.USER,
                "host": boot.HOST,
                "accepted_host_key_fingerprint": boot.FINGERPRINT,
                "scope": "read_only_vlan_bodies",
                "live_admission": False,
                "task_complete": False,
            }
    finally:
        failure: BaseException | None = None
        for console in consoles:
            if hasattr(console, "wire"):
                try:
                    console.wire.close_capture()
                except (Exception, KeyboardInterrupt) as error:
                    failure = error
        if failure is not None:
            raise failure
