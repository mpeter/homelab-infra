#!/usr/bin/env python3
"""Inspect fixed ICX transfer-help queries without executing a transfer."""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import sys
import time

HELPER_PATH = (
    Path(__file__).resolve().parents[2] / "ansible/network-jobs/inspect-port-syntax.py"
)
SPEC = spec_from_file_location("restore_help_syntax", HELPER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("syntax inspector unavailable")
syntax = module_from_spec(SPEC)
SPEC.loader.exec_module(syntax)
bootstrap = syntax.bootstrap
Rejected = syntax.Rejected
SOURCE_PATHS = {
    **syntax.SOURCE_PATHS,
    "restore_help_inspector": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}
HELP_COMMANDS = (
    "copy ?",
    "copy tftp ?",
    "copy tftp startup-config ?",
    "copy tftp startup-config 192.168.0.250 ?",
)
EXPORT_HELP_COMMANDS = (
    "copy startup-config ?",
    "copy startup-config tftp ?",
    "copy startup-config tftp 192.168.0.250 ?",
)
EXEC = syntax.EXEC
BASELINE_SHA256 = syntax.BASELINE_SHA256
RootInput = syntax.RootInput


def unchanged_sources():
    syntax.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("restore help inspector source drift")


def paths(env):
    unchanged_sources()
    return syntax.paths(env)


def help_query(console, command, *, export_help=False):
    commands = EXPORT_HELP_COMMANDS if export_help else HELP_COMMANDS
    if command not in commands:
        raise Rejected("restore help command boundary")
    unchanged_sources()
    # '?' requests contextual help; no line terminator executes the buffer.
    console.channel.sendall(command)
    response = syntax.read_mode(console, EXEC, retained=command[:-1].rstrip())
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
        raise Rejected("restore help echo or body boundary")
    unchanged_sources()
    console.channel.sendall("\x03")
    cleared = read_clear(console, command)
    if not re.fullmatch(r"(?:\^C)?\n" + EXEC + r" *", cleared):
        raise Rejected("empty fresh EXEC prompt required")
    return "\n".join(lines[1:-1])


def read_clear(console, command, *, prompt=EXEC):
    """Accept only bounded complete buffer erasure and a fresh empty expected prompt."""
    limit = len(command[:-1])
    deadline = time.monotonic() + 20
    raw = ""
    try:
        while time.monotonic() < deadline:
            if console.channel.recv_ready():
                chunk = console.channel.recv(65536)
                if not chunk:
                    break
                raw += chunk.decode("ascii", errors="strict")
                if len(raw) > 65536:
                    raise Rejected("clear capture limit")
                # Check errors before stripping anything, preserving the raw evidence.
                if bootstrap.DENIED.search(raw) or bootstrap.ERROR.search(raw):
                    raise Rejected("raw clear response error")
                erased = re.match(r"(?:\x08 \x08)*", raw).group()
                if len(erased) > limit * 3:
                    raise Rejected("clear erase limit")
                remaining = raw[len(erased) :]
                if remaining in ("\x08", "\x08 ") or remaining.endswith("\r"):
                    if console.channel.closed and not console.channel.recv_ready():
                        raise Rejected("incomplete clear control")
                    continue
                text = syntax.normalized(remaining)
                if re.fullmatch(r"(?:\^C)?\n" + prompt + r" *", text):
                    if console.channel.recv_ready():
                        continue
                    time.sleep(0.05)
                    if console.channel.recv_ready():
                        continue
                    return text
                if re.search(
                    r"(?:^|\n)(?:SSH@)?headwater(?:\([^\r\n]*\))?[>#][^\r\n]*$",
                    text,
                ):
                    raise Rejected("empty fresh EXEC prompt required")
            elif console.channel.closed:
                break
            else:
                time.sleep(0.01)
        raise Rejected("incomplete clear response")
    finally:
        console.save(raw)


def baseline_digest(configuration):
    return hashlib.sha256(("\n".join(configuration) + "\n").encode()).hexdigest()


def inspect(pin, runtime, env, *, export_help=False):
    commands = EXPORT_HELP_COMMANDS if export_help else HELP_COMMANDS
    mode = "export-help" if export_help else "restore-help"
    started = datetime.now(timezone.utc).isoformat()
    unchanged_sources()
    with syntax.locked_ledger(env, runtime):
        with bootstrap.session(pin, runtime, user="root", payload=RootInput()) as (
            console,
            _,
        ):
            before = syntax.baseline(console)
            help_text = {
                command: help_query(console, command, export_help=export_help)
                for command in commands
            }
            after = syntax.baseline(console)
            if after != before:
                raise Rejected("configuration changed")
            unchanged_sources()
            bootstrap.private_json(
                runtime / f"{mode}-evidence.json",
                {
                    "schema": 1,
                    "mode": mode,
                    "export_help_available": export_help,
                    "restore_help_available": not export_help,
                    "observed_at": started,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "host": bootstrap.HOST,
                    "model": "ICX6610-48P",
                    "release": bootstrap.RELEASE,
                    "identity": "root",
                    "accepted_host_key_fingerprint": bootstrap.FINGERPRINT,
                    "queries": list(commands),
                    "help": help_text,
                    "baseline_commands": list(bootstrap.COMMANDS),
                    "canonical_baseline_sha256": BASELINE_SHA256,
                    "before_baseline_sha256": baseline_digest(before),
                    "after_baseline_sha256": baseline_digest(after),
                    "source_sha256": SOURCE_SHA256,
                    "expected_execution_environment_sha256": syntax.collector.EE_DIGEST,
                    "captures_directory": str(console.runtime),
                    "raw_capture_sha256": {
                        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sorted(console.runtime.glob("capture-*.txt"))
                    },
                    "configuration_mutation_absent": True,
                    "transfer_verified": False,
                    "rescue_verified": False,
                    "restore_verified": False,
                    "task_7_2_complete": False,
                },
            )
    return {
        "mode": mode,
        "restore_help_available": not export_help,
        "export_help_available": export_help,
        "configuration_mutation_absent": True,
        "transfer_verified": False,
        "rescue_verified": False,
        "restore_verified": False,
        "task_7_2_complete": False,
        "private_runtime": str(runtime),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-help", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    runtime = None
    try:
        pin, runtime = paths(os.environ)
        result = inspect(pin, runtime, os.environ, export_help=args.export_help)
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
            f"Restore help inspection rejected; private runtime: {runtime}.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
