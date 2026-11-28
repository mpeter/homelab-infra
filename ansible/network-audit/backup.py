#!/usr/bin/env python3
"""Pack and independently verify private, local Brocade configuration artifacts."""

import argparse
from datetime import datetime
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
import os
from pathlib import Path
import resource
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from typing import NoReturn

LIMIT = 10 * 1024 * 1024
MEMBERS = (
    "manifest.json",
    "audit-capture.json",
    "brocade-running.cfg",
    "brocade-startup.cfg",
    "brocade-version.txt",
)
METHOD = "ansible-network-cli-fixed-three-command-capture"


class Rejected(Exception):
    """A private artifact gate failed; exception details must not be printed."""


def load(name: str):
    spec = spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise Rejected("validator unavailable")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


capture = load("capture")
identity = load("bootstrap-identity")
launcher = load("run-audit")


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejected("duplicate JSON field")
        result[key] = value
    return result


def parse_json(raw: bytes) -> object:
    return json.loads(raw, object_pairs_hook=unique_object)


def credentials(stream) -> bytes:
    raw = stream.read(8193)
    if len(raw) > 8192:
        raise Rejected("credential size")
    payload = parse_json(raw)
    if not isinstance(payload, dict) or set(payload) != {"network_backup_passphrase"}:
        raise Rejected("credential shape")
    secret = payload["network_backup_passphrase"]
    if (
        not isinstance(secret, str)
        or not secret
        or len(secret) > 256
        or any(ord(char) < 32 or ord(char) > 126 for char in secret)
    ):
        raise Rejected("credential value")
    return secret.encode("ascii") + b"\n"


def private_path(path: Path, directory: bool = False) -> None:
    launcher.private_path(path, directory=directory)
    source = Path(__file__).resolve()
    checkout = next(
        (parent.parent for parent in source.parents if parent.name == "ansible"),
        source.parent,
    )
    if path.is_relative_to(checkout):
        raise Rejected("private input inside checkout")


def read_private(path: Path) -> bytes:
    private_path(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
        info = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > LIMIT
        ):
            raise Rejected("private input changed or oversized")
        raw = source.read(LIMIT + 1)
    if not raw or len(raw) > LIMIT:
        raise Rejected("input size")
    return raw


def write_private(path: Path, raw: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(raw)


def json_bytes(payload: object) -> bytes:
    return (
        json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()


def observed_at(value: str) -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise Rejected("observation time")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise Rejected("observation timezone")
    return value


def contents(raw: bytes) -> dict[str, bytes]:
    payload = parse_json(raw)
    if not isinstance(payload, list) or len(payload) != 3:
        raise Rejected("capture shape")
    responses = []
    for item, command in zip(payload, capture.COMMANDS, strict=True):
        if (
            not isinstance(item, dict)
            or set(item) != {"command", "stdout"}
            or item["command"] != command
            or not isinstance(item["stdout"], str)
            or not item["stdout"].strip()
        ):
            raise Rejected("capture command")
        responses.append(item["stdout"])
    capture.validate(responses)
    normalized = [identity.cleaned(capture.consumed_pagers(text)) for text in responses]
    return {
        "audit-capture.json": raw,
        "brocade-running.cfg": (
            "\n".join(identity.configuration(normalized[1])) + "\n"
        ).encode(),
        "brocade-startup.cfg": (
            "\n".join(identity.configuration(normalized[2])) + "\n"
        ).encode(),
        "brocade-version.txt": (normalized[0].strip() + "\n").encode(),
    }


def manifest(files: dict[str, bytes], timestamp: str, kind: str) -> dict:
    if kind not in {"operational", "exercise"}:
        raise Rejected("snapshot kind")
    equal = files["brocade-running.cfg"] == files["brocade-startup.cfg"]
    if kind == "operational" and not equal:
        raise Rejected("unsaved operational configuration")
    return {
        "schema": 1,
        "target": identity.HOST,
        "model": "ICX6610-48P",
        "release": identity.RELEASE,
        "observed_at": observed_at(timestamp),
        "snapshot_kind": kind,
        "method": METHOD,
        "source_capture_sha256": hashlib.sha256(
            files["audit-capture.json"]
        ).hexdigest(),
        "running_startup_equal": equal,
        "members": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in files.items()
        },
    }


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as output:
        for name in MEMBERS:
            info = tarfile.TarInfo(name)
            info.size = len(files[name])
            info.mode = 0o600
            output.addfile(info, io.BytesIO(files[name]))
    raw = buffer.getvalue()
    if len(raw) > LIMIT:
        raise Rejected("archive size")
    return raw


def inspect_archive(raw: bytes) -> dict:
    if not raw or len(raw) > LIMIT or len(raw) % 512:
        raise Rejected("archive size")
    files = {}
    offset = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as source:
        for member in source:
            if (
                member.name not in MEMBERS
                or member.name in files
                or member.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
                or member.linkname
                or member.pax_headers
                or member.offset != offset
                or member.offset_data != offset + 512
                or not 0 < member.size <= LIMIT
            ):
                raise Rejected("archive member")
            stream = source.extractfile(member)
            if stream is None:
                raise Rejected("archive payload")
            with stream:
                data = stream.read(LIMIT + 1)
            if len(data) != member.size:
                raise Rejected("archive payload size")
            files[member.name] = data
            offset = member.offset_data + ((member.size + 511) // 512) * 512
    if set(files) != set(MEMBERS) or len(raw) - offset < 1024 or any(raw[offset:]):
        raise Rejected("archive boundary")
    supplied = parse_json(files.pop("manifest.json"))
    if not isinstance(supplied, dict):
        raise Rejected("manifest shape")
    expected_files = contents(files["audit-capture.json"])
    if files != expected_files:
        raise Rejected("capture content mismatch")
    timestamp = supplied.get("observed_at")
    kind = supplied.get("snapshot_kind")
    if not isinstance(timestamp, str) or not isinstance(kind, str):
        raise Rejected("manifest metadata")
    expected = manifest(expected_files, timestamp, kind)
    # Canonical JSON comparison distinguishes booleans, integers and floats.
    if json_bytes(supplied) != json_bytes(expected):
        raise Rejected("manifest mismatch")
    return expected


def output_limit() -> None:
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))


def gpg(
    home: Path,
    runtime: Path,
    secret: bytes,
    source: Path,
    output: Path,
    *,
    decrypt: bool,
) -> None:
    label = "decrypt" if decrypt else "encrypt"
    write_private(output, b"")
    diagnostics = runtime / f"{label}-diagnostics.txt"
    status = runtime / f"{label}-status.txt"
    write_private(diagnostics, b"")
    write_private(status, b"")
    env = {
        "HOME": str(home),
        "GNUPGHOME": str(home),
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LC_ALL": "C",
    }
    command = [
        "/usr/bin/gpg",
        "--no-options",
        "--homedir",
        str(home),
        "--batch",
        "--yes",
        "--no-tty",
        "--pinentry-mode",
        "loopback",
        "--no-symkey-cache",
        "--passphrase-fd",
        "0",
        "--status-fd",
        "1",
        "--output",
        str(output),
    ]
    if decrypt:
        command += ["--decrypt"]
    else:
        command += [
            "--rfc4880",
            "--cipher-algo",
            "AES256",
            "--s2k-mode",
            "3",
            "--s2k-digest-algo",
            "SHA256",
            "--compress-algo",
            "none",
            "--symmetric",
        ]
    with status.open("wb") as stdout, diagnostics.open("wb") as stderr:
        result = subprocess.run(
            command + [str(source)],
            input=secret,
            stdout=stdout,
            stderr=stderr,
            env=env,
            check=False,
            timeout=60,
            preexec_fn=output_limit,
        )
    if result.returncode != 0:
        raise Rejected("encryption process failed")
    if decrypt:
        statuses = status.read_text(encoding="ascii").splitlines()
        if not all(
            item in statuses
            for item in (
                "[GNUPG:] DECRYPTION_OKAY",
                "[GNUPG:] GOODMDC",
                "[GNUPG:] DECRYPTION_INFO 2 9 0",
            )
        ):
            raise Rejected("authenticated AES256 decryption unproven")


def kill_agent(home: Path, runtime: Path) -> None:
    log = runtime / "agent-cleanup.txt"
    write_private(log, b"")
    with log.open("wb") as output:
        result = subprocess.run(
            ["/usr/bin/gpgconf", "--homedir", str(home), "--kill", "gpg-agent"],
            stdout=output,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=10,
            env={
                "HOME": str(home),
                "GNUPGHOME": str(home),
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "LC_ALL": "C",
            },
        )
    if result.returncode != 0:
        raise Rejected("isolated agent cleanup failed")


def execute(args, secret: bytes) -> Path:
    parent = args.private_runtime
    private_path(parent, directory=True)
    source = args.capture if args.mode == "pack" else args.envelope
    raw = read_private(source)
    if args.mode == "pack":
        files = contents(raw)
        metadata = manifest(files, args.observed_at, args.snapshot_kind)
        packed = archive({"manifest.json": json_bytes(metadata), **files})
    runtime = Path(tempfile.mkdtemp(prefix="brocade-backup-", dir=parent))
    scratch = runtime / "plaintext"
    scratch.mkdir(mode=0o700)
    home = runtime / "gnupg"
    home.mkdir(mode=0o700)
    try:
        if args.mode == "pack":
            tar = scratch / "source.tar"
            write_private(tar, packed)
            envelope = runtime / "envelope.gpg"
            gpg(home, runtime, secret, tar, envelope, decrypt=False)
            ciphertext = read_private(envelope)
        else:
            ciphertext = raw
            envelope = runtime / "verified-input.gpg"
            write_private(envelope, ciphertext)
        verified = scratch / "verified.tar"
        gpg(home, runtime, secret, envelope, verified, decrypt=True)
        metadata = inspect_archive(read_private(verified))
        receipt = {
            "schema": 1,
            "mode": args.mode,
            "verification": "authenticated-local-decrypt-and-content-check",
            "ciphertext_sha256": hashlib.sha256(ciphertext).hexdigest(),
            "ciphertext_size": len(ciphertext),
            "ciphertext_file_mode": "0600",
            "manifest": metadata,
        }
    finally:
        try:
            shutil.rmtree(scratch)
        finally:
            try:
                kill_agent(home, runtime)
            finally:
                shutil.rmtree(home)
    write_private(runtime / "receipt.json", json_bytes(receipt))
    return runtime


class PrivateParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Rejected("CLI arguments")


def main() -> int:
    parser = PrivateParser(description=__doc__)
    modes = parser.add_subparsers(
        dest="mode", required=True, parser_class=PrivateParser
    )
    pack = modes.add_parser("pack")
    pack.add_argument("--capture", type=Path, required=True)
    pack.add_argument("--observed-at", required=True)
    pack.add_argument(
        "--snapshot-kind", choices=("operational", "exercise"), default="operational"
    )
    verify = modes.add_parser("verify")
    verify.add_argument("--envelope", type=Path, required=True)
    for mode in (pack, verify):
        mode.add_argument("--private-runtime", type=Path, required=True)
    try:
        args = parser.parse_args()
        secret = credentials(sys.stdin.buffer)
        runtime = execute(args, secret)
    except (
        Rejected,
        launcher.PrerequisiteError,
        identity.Rejected,
        OSError,
        ValueError,
        TypeError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ):
        print("Private configuration artifact rejected.", file=sys.stderr)
        return 2
    print(f"Private local configuration artifact verified; runtime: {runtime}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
