"""One fixed, unsaved Brocade description cycle, or a pre-leaf dry run.

Credentials are read from stdin after transport verification. Failure preserves
pending intent and never initiates an inverse, removal, retry or save.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import string
import subprocess
import sys
import tarfile
import tempfile
import time

import exercise_adapter as adapters
import exercise_admission as admission
import exercise_observation as observation
import port_description as engine
import port_exercise as exercise
import port_exercise_ledger as coordination
import port_writer
import writer_account

PARENT = Path("/home/mpeter/.cache/agent-scratch/brocade-bootstrap-2026-10-08")
BASELINE = "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b"
NATIVE = "3f0d86d929c95cdc6ff0b1b079cba4f3e8b0c124103f7da9027904da55c29ef0"
CIPHER = "411f32b92d8f627227c0a50cb099788d32f3b359a0dfe93b69fecbedd34409eb"
SCREEN = "1651583.pts-0.pikvm"
SOURCE = Path(__file__).resolve()
Rejected = engine.Rejected


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private(path, directory=False):
    port_writer._private_path(path, directory=directory)


def read_json(path):
    private(path)
    raw = path.read_bytes()
    if len(raw) > 131072:
        raise Rejected("receipt size")
    return json.loads(raw, object_pairs_hook=coordination.unique_object)


def recovery(proof):
    private(proof, True)
    intent = read_json(proof / "native-operation-intent.json")
    auth = read_json(proof / "post-native-auth.json")
    cleanup = read_json(proof / "remote-cleanup.json")
    lease = read_json(proof / "lease-released.json")
    checks = (
        intent.get("phase") == "native_restore_verified_cleanup_complete",
        intent.get("native_sha256") == NATIVE,
        intent.get("baseline_running_startup_sha256") == BASELINE,
        intent.get("boot_secondary_image") == "FCXR08030u.bin",
        intent.get("credential_repair_performed") is False,
        intent.get("original_screen_preserved_detached") is True,
        auth.get("running_startup_sha256") == BASELINE,
        auth.get("root_original_login_enable_verified") is True,
        auth.get("audit_original_login_config_denial_verified") is True,
        cleanup.get("owned_service_stopped") is True,
        cleanup.get("owned_firewall_removed_baseline_unchanged") is True,
        cleanup.get("owned_mount_and_plaintext_removed") is True,
        lease.get("released") is True,
    )
    for name in ("post-native-auth", "remote-cleanup"):
        for suffix, expected in (("exit", b"0"), ("stderr", b"")):
            path = proof / f"{name}.{suffix}"
            private(path)
            checks += (path.read_bytes().strip() == expected,)
    private(proof / "screen-detached.txt")
    if not all(checks):
        raise Rejected("native recovery proof")
    return {
        name: sha(proof / name)
        for name in (
            "native-operation-intent.json",
            "post-native-auth.json",
            "remote-cleanup.json",
            "lease-released.json",
            "screen-detached.txt",
            "post-native-auth.exit",
            "post-native-auth.stderr",
            "remote-cleanup.exit",
            "remote-cleanup.stderr",
        )
    }


def decrypt_backup(cipher, key):
    """Use the independent key afresh; retain no plaintext filesystem artifact."""
    private(cipher)
    private(key)
    if sha(cipher) != CIPHER:
        raise Rejected("ciphertext mismatch")
    with tempfile.TemporaryDirectory(prefix="brocade-decrypt-") as folder:
        with key.open("rb") as passphrase:
            result = subprocess.run(
                [
                    "gpg",
                    "--homedir",
                    folder,
                    "--batch",
                    "--no-tty",
                    "--pinentry-mode",
                    "loopback",
                    "--passphrase-fd",
                    str(passphrase.fileno()),
                    "--decrypt",
                    str(cipher),
                ],
                pass_fds=(passphrase.fileno(),),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                check=False,
            )
    if result.returncode or len(result.stdout) > 1048576:
        raise Rejected("independent backup decrypt")
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:*") as archive:
        members = [m for m in archive.getmembers() if m.name == "brocade-native.cfg"]
        if len(members) != 1 or not members[0].isreg() or members[0].size != 1427:
            raise Rejected("native member shape")
        stream = archive.extractfile(members[0])
        if stream is None or hashlib.sha256(stream.read(1428)).hexdigest() != NATIVE:
            raise Rejected("native member digest")
    if sha(cipher) != CIPHER:
        raise Rejected("ciphertext changed")


class Credentials:
    def __init__(self, stream):
        self.stream, self.data = stream, None

    def get(self, name):
        if self.data is None:
            raw = self.stream.read(4097)
            if len(raw) > 4096:
                raise Rejected("credential input size")
            data = json.loads(raw, object_pairs_hook=coordination.unique_object)
            if type(data) is not dict or set(data) != {
                "root_password",
                "audit_password",
            }:
                raise Rejected("credential input shape")
            if any(
                type(v) is not str
                or not v
                or len(v) > 256
                or any(ord(c) < 32 or ord(c) > 126 for c in v)
                for v in data.values()
            ):
                raise Rejected("credential input shape")
            self.data = data
        return self.data[name + "_password"]


def serial_check(pin, key):
    private(pin)
    private(key)
    paramiko = port_writer.import_module("paramiko")
    with paramiko.SSHClient() as client:
        client.load_host_keys(str(pin))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        client.connect(
            "192.168.0.250",
            username="root",
            key_filename=str(key),
            allow_agent=False,
            look_for_keys=False,
            timeout=10,
            auth_timeout=10,
            banner_timeout=10,
        )
        _, out, err = client.exec_command(
            "env SCREENDIR=/tmp/screen-root /usr/bin/screen -ls", timeout=10
        )
        raw, errors = out.read(16385), err.read(16385)
        if out.channel.recv_exit_status() or errors or len(raw) > 16384:
            raise Rejected("serial route check")
        if (
            re.search(
                rb"(?m)^\s*"
                + re.escape(SCREEN.encode())
                + rb"\s+.*\((?:Detached|Attached)\)\s*$",
                raw,
            )
            is None
        ):
            raise Rejected("original serial screen unavailable")


def serial_control(path, freshness=True):
    if path is None:
        raise Rejected("held serial control proof required")
    private(path.parent, True)
    data = read_json(path)
    stamp = datetime.fromisoformat(data["checked_at"])
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    if (
        stamp.utcoffset() != timezone.utc.utcoffset(stamp)
        or (freshness and not 0 <= age < 600)
        or data.get("screen") != SCREEN
        or data.get("phase") != "privileged_serial_control_verified"
    ):
        raise Rejected("serial control identity or freshness")
    raw_path = Path(data["raw_capture_path"])
    if raw_path.parent != path.parent:
        raise Rejected("serial capture must share receipt directory")
    private(raw_path.parent, True)
    private(raw_path)
    raw = raw_path.read_bytes()
    offset, length = data["byte_offset"], data["byte_length"]
    if (
        type(offset) is not int
        or type(length) is not int
        or offset < 0
        or not 0 < length <= 65536
        or offset + length > len(raw)
        or hashlib.sha256(raw).hexdigest() != data["raw_capture_sha256"]
    ):
        raise Rejected("serial capture binding")
    selected = raw[offset : offset + length].decode("ascii")
    if (
        re.search(r"(?:^|\n)headwater# *show version(?:\x1b\[24;1H)?\r?\n", selected)
        is None
        or "ICX6610-48P" not in selected
        or "08.0.30uT7f3" not in selected
        or re.search(r"(?:^|\n)headwater# *$", selected.rstrip()) is None
    ):
        raise Rejected("privileged serial version boundary")
    return {
        "receipt_sha256": sha(path),
        "raw_capture_sha256": sha(raw_path),
        "receipt_inode": list(coordination.identity(path.stat())),
        "capture_inode": list(coordination.identity(raw_path.stat())),
        "provenance": "trusted_operator_held_serial_raw_proof",
    }


def writer_probe(pin, runtime, password):
    syntax = port_writer._syntax
    with port_writer.writer_session(pin, runtime, password) as writer:
        writer._transition("configure terminal", syntax.CONFIG)
        writer._transition("interface ethernet " + exercise.PORT, syntax.INTERFACE)
        bodies = [
            syntax.help_query(writer._console, command)
            for command in ("port-name ?", "no port-name ?")
        ]
        if [body.split() for body in bodies] != [
            ["ASCII", "string", "Port", "name"],
            ["ASCII", "string", "Port", "name", "<cr>"],
        ]:
            raise Rejected("fixed writer command access")
        writer._transition("exit", syntax.CONFIG)
        writer._transition("exit", syntax.EXEC)


class DryRunStop(Exception):
    """The root path reached the boundary immediately before the account leaf."""


def exact(adapter, baseline):
    payload = adapter.observe()
    running, startup = engine.evidence_config(payload, exercise.PORT)
    if running != baseline or startup != baseline:
        raise Rejected("fresh baseline changed")
    return payload


def dry_run(adapter, baseline):
    def stop():
        exact(adapter, baseline)
        exact(adapter, baseline)
        raise DryRunStop()

    try:
        adapter.create_writer(stop)
    except DryRunStop:
        pass
    else:
        raise Rejected("dry run suppression boundary missing")
    exact(adapter, baseline)
    return {
        "dry_run_passed": True,
        "account_leaf_sent": False,
        "writer_command_access_verified": False,
        "task_complete": False,
    }


class Gates:
    def __init__(self, ledger, args, started, source_hashes, proofs):
        self.ledger, self.args, self.started = ledger, args, started
        self.sources, self.proofs = source_hashes, proofs
        self.password = "".join(
            secrets.choice(string.ascii_letters + string.digits) for _ in range(40)
        )
        self.probed = False
        self.serial_proof = (
            None if args.dry_run else serial_control(args.serial_control_receipt)
        )

    def common(self):
        self.ledger.guard()
        adapters.unchanged_sources()
        if (
            source_hashes() != self.sources
            or recovery(self.args.recovery_proof) != self.proofs
        ):
            raise Rejected("operational input drift")
        if (
            self.serial_proof is not None
            and serial_control(self.args.serial_control_receipt, freshness=False)
            != self.serial_proof
        ):
            raise Rejected("serial control proof changed")
        serial_check(self.args.pikvm_pin, self.args.ssh_key)

    def new(self):
        self.common()
        if time.monotonic() - self.started >= 1200:
            raise Rejected("forward budget exhausted")
        if len(self.ledger.phases) == 2 and not self.probed:
            writer_probe(self.args.pin, self.args.runtime, lambda: self.password)
            self.probed = True

    def recover(self):
        self.common()


def source_hashes():
    return {str(path): sha(path) for path in {*adapters.SOURCE_PATHS.values(), SOURCE}}


def worker(args, credentials, started):
    for path in (PARENT, args.runtime):
        private(path, True)
    if args.runtime.parent != PARENT:
        raise Rejected("canonical runtime parent")
    for path in (args.pin, args.pikvm_pin, args.ssh_key):
        private(path)
    sources = source_hashes()
    if engine.digest(sources) != args.source_binding or sha(SOURCE) != args.cli_sha256:
        raise Rejected("launcher source binding")
    if not Path("/run/.containerenv").is_file():
        raise Rejected("pinned container launcher required")
    decrypt_backup(args.backup_cipher, args.backup_key)
    mounts = Path("/proc/self/mountinfo").read_text().splitlines()
    if not any(
        line.split()[4] == str(SOURCE.parents[2]) and "ro" in line.split()[5].split(",")
        for line in mounts
    ):
        raise Rejected("read only source mount required")
    proofs = recovery(args.recovery_proof)
    with coordination.locked_exercise(PARENT, args.runtime) as ledger:
        if os.path.lexists(ledger.pending):
            raise Rejected("pending operation blocks exercise")
        gates = Gates(ledger, args, started, sources, proofs)
        gates.new()
        anchor = read_json(args.recovery_proof / "post-native-auth.json")
        expected = engine.configuration(anchor["responses"]["show configuration"])
        if engine.configuration_hash(expected) != BASELINE:
            raise Rejected("recovery anchor mismatch")
        capture = Path(tempfile.mkdtemp(prefix="preflight-audit-", dir=args.runtime))
        payload = observation.observe(
            args.pin, capture, expected, lambda: credentials.get("audit")
        )
        baseline, startup = engine.evidence_config(payload, exercise.PORT)
        if baseline != startup or engine.configuration_hash(baseline) != BASELINE:
            raise Rejected("fixed saved baseline")
        admission.unused_observations(payload["responses"])
        preview = engine.build_preview(payload, exercise.PORT, exercise.DESCRIPTION)
        exercise.validate_preview(preview, 4)

        def access():
            gates.common()
            with writer_account.account_session(
                args.pin, args.runtime, lambda: credentials.get("root")
            ):
                pass

        access()
        adapter = adapters.ExerciseAdapter(
            pin=args.pin,
            parent=PARENT,
            runtime=args.runtime,
            expected_startup=baseline,
            root_credential_provider=lambda: credentials.get("root"),
            audit_credential_provider=lambda: credentials.get("audit"),
            writer_credential_provider=lambda: gates.password,
            admit_new_change=gates.new,
            admit_recovery=gates.recover,
            verify_access=access,
        )
        try:
            result = (
                dry_run(adapter, baseline)
                if args.dry_run
                else exercise.run_exercise(preview, ledger, adapter, 4)
            )
        except (Exception, KeyboardInterrupt) as error:
            report = {
                "status": "failed",
                "exception_type": type(error).__name__,
                "phase": ledger.phases[-1]["phase"] if ledger.phases else "preflight",
                "pending_retained": ledger.pending.exists(),
                "automatic_cleanup_attempted": False,
            }
            try:
                snap = adapter.observe()
                running, startup = engine.evidence_config(snap, exercise.PORT)
                report.update(
                    running_sha256=engine.configuration_hash(running),
                    startup_sha256=engine.configuration_hash(startup),
                )
            except (Exception, KeyboardInterrupt):
                report["read_only_snapshot_available"] = False
            coordination.exclusive_write(
                args.runtime / "cli-failure.json", coordination.canonical(report)
            )
            print(json.dumps(report, sort_keys=True))
            return 2
        receipt = {
            "schema": 1,
            "status": "dry_run_passed" if args.dry_run else "cycle_passed",
            "result": result,
            "source_sha256": sources,
            "execution_environment_sha256": engine.EE_DIGEST,
            "backup_ciphertext_sha256": CIPHER,
            "decrypted_native_sha256": NATIVE,
            "native_recovery_receipt_sha256": proofs,
            "writer_fixed_command_access_verified": gates.probed,
            "writer_least_privilege_verified": False,
            "serial_screen_present": True,
            "serial_guest_privilege_verified": False,
            "operator_held_serial_control_proof": gates.serial_proof,
            "task_complete": False,
        }
        path = args.runtime / "cli-receipt.json"
        coordination.exclusive_write(path, coordination.canonical(receipt))
        print(
            json.dumps(
                {
                    "status": receipt["status"],
                    "receipt_sha256": sha(path),
                    "task_complete": False,
                },
                sort_keys=True,
            )
        )
        return 0


def launch(args):
    private(PARENT, True)
    private(args.runtime, True)
    if args.runtime.parent != PARENT:
        raise Rejected("canonical runtime parent")
    sources = source_hashes()
    adapters.unchanged_sources()
    recovery(args.recovery_proof)
    for path in (args.backup_cipher, args.backup_key):
        private(path)
    if sha(args.backup_cipher) != CIPHER:
        raise Rejected("ciphertext mismatch")
    if args.execute:
        serial_control(args.serial_control_receipt)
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
    mounts = [
        (SOURCE.parents[2], True),
        (PARENT, False),
        (args.pin, True),
        (args.pikvm_pin, True),
        (args.ssh_key, True),
        (args.backup_cipher, True),
        (args.backup_key, True),
    ]
    if args.execute and not args.serial_control_receipt.parent.is_relative_to(PARENT):
        mounts.append((args.serial_control_receipt.parent, True))
    if not args.recovery_proof.is_relative_to(PARENT):
        mounts.append((args.recovery_proof, True))
    for path, readonly in mounts:
        if path != SOURCE.parents[2]:
            private(path, path.is_dir())
        if "," in str(path) or ":" in str(path):
            raise Rejected("mount path")
        command += ["--volume", f"{path}:{path}:" + ("ro" if readonly else "rw")]
    command += [
        "sha256:" + engine.EE_DIGEST,
        str(SOURCE),
        "--internal",
        "--cli-sha256",
        sha(SOURCE),
        "--source-binding",
        engine.digest(sources),
    ]
    for field in (
        "runtime",
        "pin",
        "pikvm_pin",
        "ssh_key",
        "recovery_proof",
        "backup_cipher",
        "backup_key",
    ):
        command += ["--" + field.replace("_", "-"), str(getattr(args, field))]
    if args.execute:
        command += ["--serial-control-receipt", str(args.serial_control_receipt)]
    command += ["--dry-run" if args.dry_run else "--execute"]
    if source_hashes() != sources:
        raise Rejected("source changed before launcher")
    return subprocess.run(command, stdin=sys.stdin, check=False).returncode


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    for name in ("runtime", "pin", "pikvm-pin", "ssh-key", "recovery-proof"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--serial-control-receipt", type=Path)
    parser.add_argument("--backup-cipher", type=Path)
    parser.add_argument("--backup-key", type=Path)
    parser.add_argument("--internal", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--cli-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--source-binding", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.internal:
            return worker(args, Credentials(sys.stdin), started)
        if args.backup_cipher is None or args.backup_key is None:
            raise Rejected("independent encrypted backup inputs required")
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
