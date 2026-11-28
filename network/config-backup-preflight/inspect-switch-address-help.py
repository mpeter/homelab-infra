#!/usr/bin/env python3
"""Inspect fixed VE 1 address help without executing address changes."""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import sys

RESTORE_PATH = Path(__file__).with_name("inspect-switch-restore-help.py").resolve()
SPEC = spec_from_file_location("address_help_restore", RESTORE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("restore help inspector unavailable")
restore = module_from_spec(SPEC)
SPEC.loader.exec_module(restore)
syntax = restore.syntax
bootstrap = restore.bootstrap
Rejected = restore.Rejected
SOURCE_PATHS = {
    **restore.SOURCE_PATHS,
    "address_help_inspector": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}
EXEC = syntax.EXEC
CONFIG = syntax.CONFIG
VE = r"(?:SSH@)?headwater\(config-vif-1\)#"
HELP_COMMANDS = (
    "ip address ?",
    "ip address 192.168.0.251 ?",
    "ip address 192.168.0.251 255.255.255.0 ?",
    "no ip address ?",
    "no ip address 192.168.0.251 ?",
    "no ip address 192.168.0.251 255.255.255.0 ?",
)
TRANSITIONS = (
    ("configure terminal", CONFIG),
    ("interface ve 1", VE),
    ("exit", CONFIG),
    ("exit", EXEC),
)


def unchanged_sources():
    restore.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("address help inspector source drift")


def paths(env):
    unchanged_sources()
    return restore.paths(env)


def transition(console, command, prompt):
    if (command, prompt) not in TRANSITIONS:
        raise Rejected("address help mode command boundary")
    unchanged_sources()
    console.channel.sendall(command + "\r")
    response = syntax.read_mode(console, prompt)
    lines = response.strip().splitlines()
    if len(lines) != 2 or lines[0] != command or re.fullmatch(prompt, lines[1]) is None:
        raise Rejected("address help mode echo boundary")


def help_query(console, command):
    if command not in HELP_COMMANDS:
        raise Rejected("address help command boundary")
    unchanged_sources()
    console.channel.sendall(command)
    response = syntax.read_mode(console, VE, retained=command[:-1].rstrip())
    lines = response.strip().splitlines()
    if (
        len(lines) < 3
        or lines[0] not in (command, command[:-1].rstrip())
        or any(
            re.search(r"(?:SSH@)?headwater(?:\([^\r\n]*\))?[>#]", line)
            for line in lines[1:-1]
        )
        or not "\n".join(lines[1:-1]).strip()
    ):
        raise Rejected("address help echo or body boundary")
    unchanged_sources()
    console.channel.sendall("\x03")
    restore.read_clear(console, command, prompt=VE)
    return "\n".join(lines[1:-1])


def inspect(pin, runtime, env):
    started = datetime.now(timezone.utc).isoformat()
    unchanged_sources()
    with syntax.locked_ledger(env, runtime):
        with bootstrap.session(
            pin, runtime, user="root", payload=syntax.RootInput()
        ) as (
            console,
            _,
        ):
            before = syntax.baseline(console)
            if "interface ve 1" not in before:
                raise Rejected("existing VE 1 required")
            transition(console, *TRANSITIONS[0])
            transition(console, *TRANSITIONS[1])
            help_text = {
                command: help_query(console, command) for command in HELP_COMMANDS
            }
            transition(console, *TRANSITIONS[2])
            transition(console, *TRANSITIONS[3])
            after = syntax.baseline(console)
            if after != before:
                raise Rejected("configuration changed")
            unchanged_sources()
            bootstrap.private_json(
                runtime / "address-help-evidence.json",
                {
                    "schema": 1,
                    "observed_at": started,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "host": bootstrap.HOST,
                    "model": "ICX6610-48P",
                    "release": bootstrap.RELEASE,
                    "identity": "root",
                    "accepted_host_key_fingerprint": bootstrap.FINGERPRINT,
                    "queries": list(HELP_COMMANDS),
                    "help": help_text,
                    "transitions": [command for command, _ in TRANSITIONS],
                    "canonical_baseline_sha256": syntax.BASELINE_SHA256,
                    "before_baseline_sha256": restore.baseline_digest(before),
                    "after_baseline_sha256": restore.baseline_digest(after),
                    "source_sha256": SOURCE_SHA256,
                    "expected_execution_environment_sha256": syntax.collector.EE_DIGEST,
                    "captures_directory": str(console.runtime),
                    "raw_capture_sha256": {
                        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sorted(console.runtime.glob("capture-*.txt"))
                    },
                    "configuration_mutation_absent": True,
                    "bootstrap_behavior_verified": False,
                    "inverse_behavior_verified": False,
                    "restore_verified": False,
                    "task_7_2_complete": False,
                },
            )
    return {
        "address_help_available": True,
        "configuration_mutation_absent": True,
        "bootstrap_behavior_verified": False,
        "inverse_behavior_verified": False,
        "restore_verified": False,
        "task_7_2_complete": False,
        "private_runtime": str(runtime),
    }


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    os.umask(0o077)
    runtime = None
    try:
        pin, runtime = paths(os.environ)
        result = inspect(pin, runtime, os.environ)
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
            f"Address help inspection rejected; private runtime: {runtime}.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
