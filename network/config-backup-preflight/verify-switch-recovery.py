#!/usr/bin/env python3
"""Capture a fixed read-only switch snapshot and compare its requested phase pair."""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys

RESTORE_PATH = Path(__file__).with_name("inspect-switch-restore-help.py").resolve()
SPEC = spec_from_file_location("recovery_verify_restore", RESTORE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("restore inspector unavailable")
restore = module_from_spec(SPEC)
SPEC.loader.exec_module(restore)
syntax = restore.syntax
collector = syntax.collector
bootstrap = restore.bootstrap
Rejected = restore.Rejected
SOURCE_PATHS = {
    **restore.SOURCE_PATHS,
    "recovery_verifier": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}
CURRENT_SHA256 = "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b"
HISTORICAL_SHA256 = "bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101"
PHASES = {
    "preflight": (CURRENT_SHA256, CURRENT_SHA256, bootstrap.USER),
    "historical-staged": (CURRENT_SHA256, HISTORICAL_SHA256, bootstrap.USER),
    "historical-booted": (HISTORICAL_SHA256, HISTORICAL_SHA256, "root"),
    "rescue-staged": (HISTORICAL_SHA256, CURRENT_SHA256, "root"),
    "rescue-booted": (CURRENT_SHA256, CURRENT_SHA256, bootstrap.USER),
}


def unchanged_sources():
    restore.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("recovery verifier source drift")


def phase_policy(phase):
    if not isinstance(phase, str) or phase not in PHASES:
        raise Rejected("unsupported recovery phase")
    return PHASES[phase]


def paths(env):
    unchanged_sources()
    return restore.paths(env)


def capture_compare(console, phase):
    """Read only three fixed commands; matching hashes do not prove an operation."""
    running_expected, startup_expected, identity = phase_policy(phase)
    unchanged_sources()
    responses = []
    for command in bootstrap.COMMANDS:
        unchanged_sources()
        responses.append(collector.read_command(console, command, syntax.PORT))
        # Reject each invalid response before sending the next fixed command.
        try:
            collector.capture.validate(responses)
        except ValueError as error:
            raise Rejected("recovery snapshot response boundary") from error
    running = bootstrap.configuration(responses[1])
    startup = bootstrap.configuration(responses[2])
    running_hash = restore.baseline_digest(running)
    startup_hash = restore.baseline_digest(startup)
    if (running_hash, startup_hash) != (running_expected, startup_expected):
        raise Rejected("requested phase snapshot pair mismatch")
    unchanged_sources()
    return {
        "requested_phase": phase,
        "identity": identity,
        "expected_running_sha256": running_expected,
        "expected_startup_sha256": startup_expected,
        "running_sha256": running_hash,
        "startup_sha256": startup_hash,
        "responses": dict(zip(bootstrap.COMMANDS, responses, strict=True)),
        "running": running,
        "startup": startup,
        "snapshot_pair_matches": True,
        "import_execution_verified": False,
        "boot_execution_verified": False,
        "transfer_verified": False,
        "restore_verified": False,
        "write_admitted": False,
        "owned_pending_integration_prepared": False,
        "task_7_2_complete": False,
    }


def verify(pin, runtime, env, phase):
    _, _, identity = phase_policy(phase)
    started = datetime.now(timezone.utc).isoformat()
    unchanged_sources()
    with syntax.locked_ledger(env, runtime):
        payload = syntax.RootInput() if identity == "root" else collector.AuditInput()
        with bootstrap.session(pin, runtime, user=identity, payload=payload) as (
            console,
            _,
        ):
            snapshot = capture_compare(console, phase)
            unchanged_sources()
            bootstrap.private_json(
                runtime / "recovery-snapshot-evidence.json",
                {
                    "schema": 1,
                    "observed_at": started,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "host": bootstrap.HOST,
                    "model": "ICX6610-48P",
                    "release": bootstrap.RELEASE,
                    "accepted_host_key_fingerprint": bootstrap.FINGERPRINT,
                    "commands": list(bootstrap.COMMANDS),
                    "source_sha256": SOURCE_SHA256,
                    "expected_execution_environment_sha256": collector.EE_DIGEST,
                    "captures_directory": str(console.runtime),
                    "raw_capture_sha256": {
                        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sorted(console.runtime.glob("capture-*.txt"))
                    },
                    **snapshot,
                },
            )
    return {
        key: value
        for key, value in snapshot.items()
        if key not in {"responses", "running", "startup"}
    } | {"private_runtime": str(runtime)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", required=True, choices=tuple(PHASES))
    args = parser.parse_args()
    os.umask(0o077)
    runtime = None
    try:
        pin, runtime = paths(os.environ)
        result = verify(pin, runtime, os.environ, args.phase)
    except Exception as error:
        if runtime is not None:
            try:
                bootstrap.private_json(
                    runtime / "failure.json",
                    {
                        "exception_type": type(error).__name__,
                        "gate": str(error) if isinstance(error, Rejected) else None,
                    },
                )
            except OSError:
                pass
        print(
            f"Recovery snapshot rejected; private runtime: {runtime}.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
