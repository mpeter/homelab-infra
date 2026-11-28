"""Fixed help-only standby VLAN probe in the pinned read-only execution image."""

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import secrets
import string
import subprocess
import sys
import tempfile
import time
from typing import Any

import bond_vlan
import bond_vlan_account
import bond_vlan_ledger
import bond_vlan_probe
import bond_vlan_writer
import exercise_adapter as adapters
import exercise_admission as admission
import exercise_observation as observation
import port_description as engine
import port_exercise as exercise
import port_exercise_cli as helpers
import port_exercise_ledger as storage
import writer_account

PARENT = helpers.PARENT
SOURCE = Path(__file__).resolve()
FIELDS = (
    "runtime",
    "pin",
    "pikvm_pin",
    "ssh_key",
    "recovery_proof",
    "backup_cipher",
    "backup_key",
    "serial_control_receipt",
)
Rejected = engine.Rejected


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes() -> dict[str, str]:
    paths = {*adapters.SOURCE_PATHS.values(), Path(helpers.__file__), SOURCE}
    paths.update(
        SOURCE.with_name(name)
        for name in (
            "bond_vlan.py",
            "bond_vlan_account.py",
            "bond_vlan_ledger.py",
            "bond_vlan_membership.py",
            "bond_vlan_probe.py",
            "bond_vlan_writer.py",
        )
    )
    return {str(path): sha(path) for path in paths}


def validate_cache_mount(path: Path) -> None:
    reserved = Path("/tmp/fresh-source-cache")
    if (
        path == reserved
        or path.is_relative_to(reserved)
        or reserved.is_relative_to(path)
    ):
        raise Rejected("mount overlaps reserved Python source cache")


def private_inputs(args: argparse.Namespace) -> None:
    validate_cache_mount(SOURCE.parents[2])
    validate_cache_mount(PARENT)
    helpers.private(PARENT, True)
    helpers.private(args.runtime, True)
    if args.runtime.parent != PARENT:
        raise Rejected("canonical runtime parent")
    for name in FIELDS[1:]:
        path = getattr(args, name)
        if not isinstance(path, Path):
            raise Rejected("required private probe input")
        validate_cache_mount(path)
        if name == "serial_control_receipt":
            validate_cache_mount(path.parent)
        helpers.private(path, name == "recovery_proof")
    if os.path.lexists(PARENT / "brocade-persistence-ledger" / "pending.json"):
        raise Rejected("pending operation blocks probe")


class Gates:
    def __init__(
        self,
        guard: Any,
        args: argparse.Namespace,
        credentials: Any,
        started: float,
        sources: dict[str, str],
        proofs: dict[str, str],
    ):
        self.guard, self.args, self.credentials = guard, args, credentials
        self.started, self.sources, self.proofs = started, sources, proofs
        self.password = "".join(
            secrets.choice(string.ascii_letters + string.digits) for _ in range(40)
        )
        self.serial_proof = helpers.serial_control(args.serial_control_receipt)

    def common(self) -> None:
        self.guard.guard()
        adapters.unchanged_sources()
        bond_vlan_writer.unchanged_sources()
        if (
            source_hashes() != self.sources
            or helpers.recovery(self.args.recovery_proof) != self.proofs
        ):
            raise Rejected("operational source or recovery drift")
        if (
            helpers.serial_control(self.args.serial_control_receipt, freshness=False)
            != self.serial_proof
        ):
            raise Rejected("held serial control proof changed")
        helpers.serial_check(self.args.pikvm_pin, self.args.ssh_key)
        self.guard.guard()

    def new(self) -> None:
        self.common()
        if (
            helpers.serial_control(self.args.serial_control_receipt)
            != self.serial_proof
        ):
            raise Rejected("held serial control proof changed")
        if time.monotonic() - self.started >= 1200:
            raise Rejected("probe forward budget exhausted")

    def recover(self) -> None:
        self.common()

    def root_access(self) -> None:
        self.common()
        with writer_account.account_session(
            self.args.pin, self.args.runtime, lambda: self.credentials.get("root")
        ):
            pass
        self.common()


def worker(args: argparse.Namespace, credentials: Any, started: float) -> int:
    private_inputs(args)
    if not Path("/run/.containerenv").is_file():
        raise Rejected("pinned container launcher required")
    mounts = Path("/proc/self/mountinfo").read_text().splitlines()
    if not any(
        line.split()[4] == str(SOURCE.parents[2]) and "ro" in line.split()[5].split(",")
        for line in mounts
    ):
        raise Rejected("read only source mount required")
    sources = source_hashes()
    if engine.digest(sources) != args.source_binding or sha(SOURCE) != args.cli_sha256:
        raise Rejected("launcher source binding")
    adapters.unchanged_sources()
    bond_vlan_writer.unchanged_sources()
    helpers.decrypt_backup(args.backup_cipher, args.backup_key)
    proofs = helpers.recovery(args.recovery_proof)
    with storage.locked_exercise(PARENT, args.runtime) as guard:
        if os.path.lexists(guard.pending):
            raise Rejected("pending operation blocks probe")
        gates = Gates(guard, args, credentials, started, sources, proofs)
        gates.new()
        anchor = helpers.read_json(args.recovery_proof / "post-native-auth.json")
        expected = engine.configuration(anchor["responses"]["show configuration"])
        if engine.configuration_hash(expected) != helpers.BASELINE:
            raise Rejected("recovery baseline anchor differs")
        capture = Path(tempfile.mkdtemp(prefix="vlan-probe-audit-", dir=args.runtime))
        payload = observation.observe(
            args.pin, capture, expected, lambda: credentials.get("audit")
        )
        baseline, startup = engine.evidence_config(payload, exercise.PORT)
        if (
            baseline != startup
            or engine.configuration_hash(baseline) != helpers.BASELINE
        ):
            raise Rejected("fixed saved baseline differs")
        admission.unused_observations(payload["responses"])
        if exercise.PORT in engine.stanzas(baseline):
            raise Rejected("read-only collector anchor must be unused")
        preview = bond_vlan.build_preview(baseline, startup)
        gates.root_access()
        adapter = bond_vlan_account.StandbyVlanAdapter(
            pin=args.pin,
            parent=PARENT,
            runtime=args.runtime,
            expected_startup=baseline,
            root_credential_provider=lambda: credentials.get("root"),
            audit_credential_provider=lambda: credentials.get("audit"),
            writer_credential_provider=lambda: gates.password,
            admit_new_change=gates.new,
            admit_recovery=gates.recover,
            verify_access=gates.root_access,
        )
        binding = {
            "baseline_running_sha256": engine.configuration_hash(baseline),
            "baseline_startup_sha256": engine.configuration_hash(startup),
            "source_binding_sha256": engine.digest(sources),
            "execution_environment_sha256": engine.EE_DIGEST,
            "preview_sha256": engine.digest(asdict(preview)),
            "native_recovery_proof_sha256": engine.digest(proofs),
        }

        def inspect_help() -> dict[str, str]:
            gates.new()
            with bond_vlan_writer.writer_session(
                args.pin, args.runtime, lambda: gates.password
            ) as writer:
                result: dict[str, str] = writer.inspect_help()
            gates.common()
            return result

        try:
            result = bond_vlan_probe.run_probe(
                preview,
                bond_vlan_ledger.BondVlanLedger(guard),
                adapter,
                inspect_help,
                binding,
                writer_privilege=0,
            )
        except (Exception, KeyboardInterrupt) as error:
            report: dict[str, object] = {
                "status": "failed",
                "exception_type": type(error).__name__,
                "pending_retained": os.path.lexists(guard.pending),
                "automatic_cleanup_attempted": False,
                "vlan_leaf_sent": False,
                "task_complete": False,
            }
            try:
                snap = adapter.observe()
                running, saved = engine.evidence_config(snap, exercise.PORT)
                report.update(
                    running_sha256=engine.configuration_hash(running),
                    startup_sha256=engine.configuration_hash(saved),
                )
            except (Exception, KeyboardInterrupt):
                report["read_only_snapshot_available"] = False
            storage.exclusive_write(
                args.runtime / "bond-vlan-probe-failure.json", storage.canonical(report)
            )
            print(json.dumps(report, sort_keys=True))
            return 2
        receipt = {
            "schema": 1,
            "status": "probe_passed",
            "writer_privilege": 0,
            "least_privilege_verified": False,
            "result": result,
            "source_sha256": sources,
            "execution_environment_sha256": engine.EE_DIGEST,
            "backup_ciphertext_sha256": helpers.CIPHER,
            "decrypted_native_sha256": helpers.NATIVE,
            "native_recovery_receipt_sha256": proofs,
            "operator_held_serial_control_proof": gates.serial_proof,
            "serial_screen_present": True,
            "vlan_leaf_sent": False,
            "task_complete": False,
        }
        path = args.runtime / "bond-vlan-probe-receipt.json"
        storage.exclusive_write(path, storage.canonical(receipt))
        print(
            json.dumps(
                {
                    "status": "probe_passed",
                    "receipt_sha256": sha(path),
                    "task_complete": False,
                },
                sort_keys=True,
            )
        )
        return 0


def launch(args: argparse.Namespace) -> int:
    private_inputs(args)
    sources = source_hashes()
    adapters.unchanged_sources()
    bond_vlan_writer.unchanged_sources()
    helpers.recovery(args.recovery_proof)
    helpers.serial_control(args.serial_control_receipt)
    if sha(args.backup_cipher) != helpers.CIPHER:
        raise Rejected("ciphertext mismatch")
    image = subprocess.run(
        [
            "podman",
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            "sha256:" + engine.EE_DIGEST,
        ],
        capture_output=True,
        check=True,
    )
    if image.stdout.decode().strip().removeprefix("sha256:") != engine.EE_DIGEST:
        raise Rejected("execution image mismatch")
    command = [
        "podman",
        "run",
        "--rm",
        "-i",
        "--network=host",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--security-opt=label=disable",
        "--entrypoint=python3",
        "--userns=keep-id",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec",
        "--env=PYTHONDONTWRITEBYTECODE=1",
        "--env=PYTHONPYCACHEPREFIX=/tmp/fresh-source-cache",
    ]
    mounts = [(SOURCE.parents[2], True), (PARENT, False)]
    mounts.extend(
        (getattr(args, field), True)
        for field in ("pin", "pikvm_pin", "ssh_key", "backup_cipher", "backup_key")
    )
    for path in (args.recovery_proof, args.serial_control_receipt.parent):
        if not path.is_relative_to(PARENT):
            mounts.append((path, True))
    for path, readonly in mounts:
        validate_cache_mount(path)
        if path != SOURCE.parents[2]:
            helpers.private(path, path.is_dir())
        if "," in str(path) or ":" in str(path):
            raise Rejected("mount path")
        command += ["--volume", f"{path}:{path}:" + ("ro" if readonly else "rw")]
    command += [
        "sha256:" + engine.EE_DIGEST,
        str(SOURCE),
        "--probe",
        "--internal",
        "--cli-sha256",
        sha(SOURCE),
        "--source-binding",
        engine.digest(sources),
    ]
    for field in FIELDS:
        command += ["--" + field.replace("_", "-"), str(getattr(args, field))]
    if source_hashes() != sources:
        raise Rejected("source changed before launcher")
    return subprocess.run(command, stdin=sys.stdin, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", required=True)
    for field in FIELDS:
        parser.add_argument("--" + field.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--internal", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--cli-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--source-binding", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.internal:
            return worker(args, helpers.Credentials(sys.stdin), time.monotonic())
        return launch(args)
    except (Exception, KeyboardInterrupt) as error:
        print(
            json.dumps(
                {"status": "rejected", "exception_type": type(error).__name__},
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
