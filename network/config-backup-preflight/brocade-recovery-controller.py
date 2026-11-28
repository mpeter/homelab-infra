#!/usr/bin/env python3
"""Own the fixed current-pair recovery preflight under one canonical ledger lock.

Only --preflight is prepared. Qualification is a separate future LAN procedure;
restore is a future stateful switch exercise. Neither is admitted by a matching
snapshot, caller booleans, or this read-only owning-controller receipt.
"""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys

DIRECTORY = Path(__file__).resolve().parent
REPOSITORY = DIRECTORY.parents[1]
DEPENDENCIES = {
    "ansible/network-jobs/collect-port-evidence.py": "f785114c59b299b256b3cecc7dd6bc403bff4a368c46052a4630e4f1dc8d4f7e",
    "ansible/network-audit/bootstrap-identity.py": "9040bc7551266f7a55d1ba46cf080edeca31b1161ac6663e16db3a29d5ed13e2",
    "ansible/network-audit/capture.py": "df1a689766ece8cec582f3e0f051818d00f94cf1fc34140b2b9586eac978e6e5",
    "ansible/network-audit/run-audit.py": "1d23b99a219b7bc586b75f3676d663a62e2ecce6b338b7a8a86c2e7c840f0635",
    "ansible/network-jobs/inspect-port-syntax.py": "070e0beadf0651620cbf3e862dc6e269d3464692e825783588a968f1acd740fb",
    "network/config-backup-preflight/inspect-switch-restore-help.py": "ca512528ca952b2ef96deb4ce80a99f757abb05fb17040e1a2be9c3f4c06b967",
    "network/config-backup-preflight/verify-switch-recovery.py": "c9f61118ff09cda18c7fc1fe8bbc5e6d19ce207f763d4c221694248bc7da6150",
}
SOURCE = Path(__file__).resolve()
SOURCE_SHA256 = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
CURRENT_SHA256 = "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b"
MODE_SCOPE = {
    "preflight": "read-only current running/startup pair under the owning ledger lock",
    "qualify": "LAN qualification before any restore; owning actions and actual evidence gates unprepared",
    "restore": "stateful historical/rescue exercise; owning actions and actual recovery gates unprepared",
}


class Rejected(RuntimeError):
    """Owning workflow preparation or its reviewed source boundary failed."""


def dependency_guard():
    if any(
        hashlib.sha256((REPOSITORY / name).read_bytes()).hexdigest() != expected
        for name, expected in DEPENDENCIES.items()
    ):
        raise Rejected("reviewed recovery dependency changed")


dependency_guard()
SPEC = spec_from_file_location(
    "owning_recovery_verifier", DIRECTORY / "verify-switch-recovery.py"
)
if SPEC is None or SPEC.loader is None:
    raise Rejected("reviewed recovery verifier unavailable")
verifier = module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)
syntax = verifier.syntax
bootstrap = verifier.bootstrap
collector = verifier.collector
SOURCE_PATHS = {**verifier.SOURCE_PATHS, "recovery_controller": SOURCE}
SOURCE_HASHES = {**verifier.SOURCE_SHA256, "recovery_controller": SOURCE_SHA256}


def unchanged_sources():
    dependency_guard()
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise Rejected("owning recovery controller changed")
    verifier.unchanged_sources()


def mode_policy(mode):
    if mode not in MODE_SCOPE:
        raise Rejected("fixed recovery mode required")
    if mode != "preflight":
        raise Rejected(MODE_SCOPE[mode])
    return {
        "mode": mode,
        "identity": "homelab_audit",
        "snapshot_phase": "preflight",
        "expected_running_sha256": CURRENT_SHA256,
        "expected_startup_sha256": CURRENT_SHA256,
    }


def audit_scope(env):
    if env.get("BROCADE_AUDIT_USER", bootstrap.USER) != "homelab_audit":
        raise Rejected("fixed dedicated audit identity required")
    if bootstrap.USER != "homelab_audit" or bootstrap.HOST != "192.168.0.251":
        raise Rejected("reviewed audit transport scope changed")


def preflight(pin, runtime, env):
    """Use reviewed capture primitives inside the controller's one owning lock."""
    policy = mode_policy("preflight")
    unchanged_sources()
    audit_scope(env)
    started = datetime.now(timezone.utc).isoformat()
    receipt_path = runtime / "recovery-workflow-preflight.json"
    with syntax.locked_ledger(env, runtime):
        unchanged_sources()
        ledger = Path(env["BROCADE_RUNTIME_PRIVATE"]) / "brocade-persistence-ledger"
        lock = ledger / "lock"
        lock_info = lock.stat()
        payload = collector.AuditInput()
        with bootstrap.session(
            pin, runtime, user=policy["identity"], payload=payload
        ) as (console, _):
            snapshot = verifier.capture_compare(console, policy["snapshot_phase"])
            unchanged_sources()
        # The session must close successfully before success is recorded; the
        # owning lock remains held through complete private evidence creation.
        syntax.private_path(console.runtime, directory=True)
        captures = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(console.runtime.glob("capture-*.txt"))
        }
        if not captures:
            raise Rejected("complete private raw captures missing")
        unchanged_sources()
        evidence = {
            "schema": 1,
            "workflow": "brocade-recovery",
            "mode": "preflight",
            "observed_at": started,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "host": bootstrap.HOST,
            "model": "ICX6610-48P",
            "release": bootstrap.RELEASE,
            "accepted_host_key_fingerprint": bootstrap.FINGERPRINT,
            "commands": list(bootstrap.COMMANDS),
            "source_sha256": SOURCE_HASHES,
            "expected_execution_environment_sha256": collector.EE_DIGEST,
            "owning_ledger": str(ledger),
            "owning_lock_identity": [lock_info.st_dev, lock_info.st_ino],
            "owning_preflight_lock_integration_prepared": True,
            "qualification_status": "unprepared",
            "restore_status": "unprepared",
            "captures_directory": str(console.runtime),
            "raw_capture_sha256": captures,
            "server_started": False,
            **snapshot,
        }
        bootstrap.private_json(receipt_path, evidence)
        receipt_hash = hashlib.sha256(receipt_path.read_bytes()).hexdigest()
        unchanged_sources()
    return {
        "workflow": "brocade-recovery",
        "mode": "preflight",
        "identity": policy["identity"],
        "snapshot_pair_matches": snapshot["snapshot_pair_matches"],
        "running_sha256": snapshot["running_sha256"],
        "startup_sha256": snapshot["startup_sha256"],
        "source_sha256": SOURCE_SHA256,
        "private_runtime": str(runtime),
        "private_receipt": str(receipt_path),
        "receipt_sha256": receipt_hash,
        "owning_preflight_lock_integration_prepared": True,
        "qualification_status": "unprepared",
        "restore_status": "unprepared",
        "server_started": False,
        "write_admitted": False,
        "task_7_2_complete": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in MODE_SCOPE:
        modes.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    args = parser.parse_args(argv)
    runtime = None
    try:
        mode_policy(args.mode)
        unchanged_sources()
        audit_scope(os.environ)
        os.umask(0o077)
        pin, runtime = verifier.paths(os.environ)
        result = preflight(pin, runtime, os.environ)
    except Exception as error:
        if runtime is not None:
            bootstrap.private_json(
                runtime / "workflow-failure.json",
                {
                    "schema": 1,
                    "workflow": "brocade-recovery",
                    "mode": args.mode,
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "source_sha256": SOURCE_HASHES,
                    "failure_type": type(error).__name__,
                    "server_started": False,
                    "write_admitted": False,
                    "task_7_2_complete": False,
                },
            )
        print(
            json.dumps(
                {
                    "workflow": "brocade-recovery",
                    "mode": args.mode,
                    "failure_type": type(error).__name__,
                    "private_runtime": str(runtime) if runtime else None,
                    "server_started": False,
                    "write_admitted": False,
                    "task_7_2_complete": False,
                }
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
