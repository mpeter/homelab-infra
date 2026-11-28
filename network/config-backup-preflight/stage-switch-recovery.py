#!/usr/bin/env python3
"""Stage two fixed recovery startup payloads locally after authenticated verification."""

import builtins
import ctypes
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import os
import re
from pathlib import Path
import shutil
import signal
import stat
import sys
import tarfile
import tempfile
from types import ModuleType
from typing import BinaryIO
import zlib

CHECKOUT = Path(__file__).resolve().parents[2]
SELF = Path(__file__).resolve()
SELF_SHA256 = hashlib.sha256(SELF.read_bytes()).hexdigest()
HELPERS = CHECKOUT / "ansible/network-audit"
SOURCE_PINS = {
    "backup.py": "850ab52a42d6ec717455c507f89afbc50dd0eefa9d615e814f282f31f159a35c",
    "capture.py": "df1a689766ece8cec582f3e0f051818d00f94cf1fc34140b2b9586eac978e6e5",
    "bootstrap-identity.py": "9040bc7551266f7a55d1ba46cf080edeca31b1161ac6663e16db3a29d5ed13e2",
    "run-audit.py": "1d23b99a219b7bc586b75f3676d663a62e2ecce6b338b7a8a86c2e7c840f0635",
}
LIMIT = 10 * 1024 * 1024
HISTORICAL_CIPHER = (
    1247,
    "9a6a40adb9900384ff4d32cd3d7324342446f5adeb72332be21b0df71210d20f",
)
CURRENT_CIPHER = (
    20561,
    "a8342616e37278995d7790a49bd62fba63c757e6efb1c14c342e67977dc35bfe",
)
HISTORICAL_PLAINTEXT = (
    1178,
    "1e698fe0f8b8b73fae6a4e05a9578d2a045cddea2648d7d814370e31fd56a1f0",
)
HISTORICAL_SIZES = (1313, 1313, 992)
HISTORICAL_CONFIG = "bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101"
CURRENT_CONFIG = "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b"
HISTORICAL_MANIFEST = "8b91e86c980bbe18331bb800a1d5837ee5209bd29dea84895cd9d569428ed123"
HISTORICAL_MEMBERS = (
    "brocade-running-2026-10-06.cfg",
    "brocade-startup-2026-10-06.cfg",
    "manifest.json",
)
TRANSFER_MEMBERS = (HISTORICAL_MEMBERS[1], "brocade-rescue-startup.cfg")


class Rejected(Exception):
    """A local gate failed; plaintext and secrets must not appear in errors."""


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def unchanged_sources() -> None:
    if SELF.is_symlink() or digest(SELF.read_bytes()) != SELF_SHA256:
        raise Rejected("stager source drift")
    for name, expected in SOURCE_PINS.items():
        path = HELPERS / name
        if path.is_symlink() or digest(path.read_bytes()) != expected:
            raise Rejected("helper source drift")


class VerifiedSourceLoader:
    """Compile pinned source bytes, including nested helper imports; never read pyc."""

    def __init__(self, path: Path):
        self.path = path

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        unchanged_sources()
        raw = self.path.read_bytes()
        if digest(raw) != SOURCE_PINS[self.path.name]:
            raise Rejected("helper source drift")
        namespace = dict(vars(builtins))
        namespace["__import__"] = source_import
        module.__dict__["__builtins__"] = namespace
        exec(compile(raw, str(self.path), "exec"), module.__dict__)


def source_spec(name, location):
    path = Path(location)
    if path.parent != HELPERS or path.name not in SOURCE_PINS or path.is_symlink():
        raise Rejected("unbound helper import")
    return spec_from_file_location(name, path, loader=VerifiedSourceLoader(path))


def source_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name == "importlib.util" and level == 0:
        facade = ModuleType("importlib.util")
        facade.module_from_spec = module_from_spec
        facade.spec_from_file_location = source_spec
        return facade
    return builtins.__import__(name, globals, locals, fromlist, level)


# Bind executable code to source pins even when a matching stale pyc is present.
unchanged_sources()
spec = source_spec("offline_recovery_backup", HELPERS / "backup.py")
if spec is None or spec.loader is None:
    raise Rejected("backup helper unavailable")
backup = module_from_spec(spec)
spec.loader.exec_module(backup)
unchanged_sources()


def private_path(path: Path, *, directory: bool = False) -> None:
    backup.private_path(path, directory=directory)
    if not directory and path.stat().st_nlink != 1:
        raise Rejected("hard-linked private input")


def read_private(path: Path) -> bytes:
    private_path(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or not 0 < info.st_size <= LIMIT
        ):
            raise Rejected("private input custody")
        raw = stream.read(LIMIT + 1)
    if not raw or len(raw) > LIMIT:
        raise Rejected("input size")
    return raw


def credentials(stream: BinaryIO) -> dict[str, bytes]:
    raw = stream.read(8193)
    if len(raw) > 8192:
        raise Rejected("credential size")
    payload = backup.parse_json(raw)
    names = {"historical_passphrase", "current_passphrase"}
    if not isinstance(payload, dict) or set(payload) != names:
        raise Rejected("credential shape")
    result = {}
    for name in names:
        value = payload[name]
        if (
            not isinstance(value, str)
            or not 1 <= len(value) <= 256
            or any(ord(char) < 32 or ord(char) > 126 for char in value)
        ):
            raise Rejected("credential value")
        result[name] = value.encode("ascii") + b"\n"
    return result


def members(raw: bytes, names: tuple[str, ...]) -> dict[str, bytes]:
    if not raw or len(raw) > LIMIT or len(raw) % 512:
        raise Rejected("archive size")
    result = {}
    offset = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for item in archive:
            if (
                item.name not in names
                or item.name in result
                or item.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
                or item.linkname
                or item.pax_headers
                or item.offset != offset
                or item.offset_data != offset + 512
                or not 0 < item.size <= LIMIT
            ):
                raise Rejected("archive member")
            stream = archive.extractfile(item)
            if stream is None:
                raise Rejected("archive payload")
            with stream:
                data = stream.read(LIMIT + 1)
            if len(data) != item.size:
                raise Rejected("archive payload size")
            result[item.name] = data
            offset = item.offset_data + ((item.size + 511) // 512) * 512
    if set(result) != set(names) or len(raw) - offset < 1024 or any(raw[offset:]):
        raise Rejected("archive boundary")
    return result


def legacy_header(raw: bytes, offset: int) -> tarfile.TarInfo:
    block = raw[offset : offset + 512]
    if len(block) != 512 or block[257:265] != b"ustar\x0000":
        raise Rejected("historical header format")
    try:
        return tarfile.TarInfo.frombuf(block, "utf-8", "surrogateescape")
    except (tarfile.TarError, UnicodeDecodeError):
        raise Rejected("historical header rejected") from None


def historical_members(raw: bytes) -> dict[str, bytes]:
    """Accept only the observed local mtime extension followed by each fixed file."""
    if len(raw) != 10240:
        raise Rejected("historical tar size")
    files = {}
    offset = 0
    for name, size in zip(HISTORICAL_MEMBERS, HISTORICAL_SIZES, strict=True):
        extension = legacy_header(raw, offset)
        if (
            extension.type != tarfile.XHDTYPE
            or extension.linkname
            or not 1 <= extension.size <= 128
        ):
            raise Rejected("historical extension header")
        record = raw[offset + 512 : offset + 512 + extension.size]
        length, separator, value = record.partition(b" ")
        match = re.fullmatch(rb"mtime=([0-9]{1,10})(?:\.([0-9]{1,9}))?\n", value)
        if (
            not separator
            or not re.fullmatch(rb"[1-9][0-9]{0,2}", length)
            or int(length) != len(record)
            or match is None
            or int(match[1]) > 4102444800
        ):
            raise Rejected("historical mtime record")
        if any(raw[offset + 512 + extension.size : offset + 1024]):
            raise Rejected("historical extension padding")
        # The extension header's name is metadata only: never an extraction path.
        member = legacy_header(raw, offset + 1024)
        if (
            member.name != name
            or member.type != tarfile.REGTYPE
            or member.linkname
            or member.size != size
        ):
            raise Rejected("historical payload header")
        start = offset + 1536
        end = start + size
        next_offset = start + ((size + 511) // 512) * 512
        if end > len(raw) or any(raw[end:next_offset]):
            raise Rejected("historical payload boundary")
        files[name] = raw[start:end]
        offset = next_offset
    if len(raw) - offset < 1024 or any(raw[offset:]):
        raise Rejected("historical archive boundary")
    return files


def historical(raw: bytes) -> dict[str, bytes]:
    if (len(raw), digest(raw)) != HISTORICAL_PLAINTEXT:
        raise Rejected("historical plaintext drift")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    unpacked = decoder.decompress(raw, LIMIT + 1)
    if (
        len(unpacked) > LIMIT
        or not decoder.eof
        or decoder.unused_data
        or decoder.unconsumed_tail
    ):
        raise Rejected("gzip boundary")
    files = historical_members(unpacked)
    if digest(files["manifest.json"]) != HISTORICAL_MANIFEST:
        raise Rejected("historical manifest drift")
    metadata = backup.parse_json(files["manifest.json"])
    if not isinstance(metadata, dict):
        raise Rejected("historical manifest shape")
    if any(digest(files[name]) != HISTORICAL_CONFIG for name in HISTORICAL_MEMBERS[:2]):
        raise Rejected("historical configuration drift")
    return files


def sync_path(path: Path, *, directory: bool = False) -> None:
    fd = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | (os.O_DIRECTORY if directory else 0)
    )
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def cleanup(scratch: Path, homes: list[tuple[Path, Path]]) -> None:
    failed = False
    for home, runtime in homes:
        try:
            attempt = Path(tempfile.mkdtemp(prefix="agent-cleanup-", dir=runtime))
            backup.kill_agent(home, attempt)
        except BaseException:
            failed = True
    if failed:
        # Retain isolated socket routes for recovery when agent termination is unproven.
        for plaintext in scratch.glob("*/plaintext"):
            try:
                plaintext.unlink()
            except OSError:
                pass
        raise Rejected("transient cleanup failed")
    try:
        shutil.rmtree(scratch)
    except OSError:
        failed = True
    if failed or scratch.exists():
        raise Rejected("transient cleanup failed")


def stage(
    parent: Path,
    historical_envelope: Path,
    current_envelope: Path,
    secrets: dict[str, bytes],
) -> Path:
    unchanged_sources()
    private_path(parent, directory=True)
    runtime = Path(tempfile.mkdtemp(prefix="switch-recovery-", dir=parent))
    scratch = runtime / "transient"
    scratch.mkdir(mode=0o700)
    pending = runtime / "pending-transfer"
    pending.mkdir(mode=0o700)
    pending_info = pending.stat()
    owned_inode = (pending_info.st_dev, pending_info.st_ino)
    owned_receipt: tuple[int, int] | None = None
    homes: list[tuple[Path, Path]] = []
    last_phase = "inputs"
    try:
        inputs = []
        for path, expected in (
            (historical_envelope, HISTORICAL_CIPHER),
            (current_envelope, CURRENT_CIPHER),
        ):
            raw = read_private(path)
            if (len(raw), digest(raw)) != expected:
                raise Rejected("ciphertext drift")
            inputs.append(raw)
        verified = []
        for index, (raw, secret_name) in enumerate(
            zip(inputs, ("historical_passphrase", "current_passphrase"), strict=True)
        ):
            last_phase = ("decrypt_historical", "decrypt_current")[index]
            work = scratch / str(index)
            work.mkdir(mode=0o700)
            home = work / "gnupg"
            home.mkdir(mode=0o700)
            homes.append((home, work))
            envelope = work / "envelope.gpg"
            output = work / "plaintext"
            backup.write_private(envelope, raw)
            unchanged_sources()
            backup.gpg(home, work, secrets[secret_name], envelope, output, decrypt=True)
            verified.append(read_private(output))
        last_phase = "validate_historical"
        old = historical(verified[0])
        unchanged_sources()
        last_phase = "validate_current"
        metadata = backup.inspect_archive(verified[1])
        current = members(verified[1], backup.MEMBERS)
        if (
            metadata["snapshot_kind"] != "operational"
            or digest(current["brocade-startup.cfg"]) != CURRENT_CONFIG
        ):
            raise Rejected("current configuration drift")
        last_phase = "stage_payloads"
        payloads = (old[HISTORICAL_MEMBERS[1]], current["brocade-startup.cfg"])
        for name, payload in zip(TRANSFER_MEMBERS, payloads, strict=True):
            backup.write_private(pending / name, payload)
            sync_path(pending / name)
        # Keep manifest evidence separate from the files a transfer service can expose.
        backup.write_private(runtime / "historical-manifest.json", old["manifest.json"])
        backup.write_private(
            runtime / "current-manifest.json", current["manifest.json"]
        )
        sync_path(runtime / "historical-manifest.json")
        sync_path(runtime / "current-manifest.json")
        sync_path(pending, directory=True)
        last_phase = "cleanup"
        cleanup(scratch, homes)
        homes.clear()
        last_phase = "verify_staged_payloads"
        unchanged_sources()
        for name, payload in zip(TRANSFER_MEMBERS, payloads, strict=True):
            if read_private(pending / name) != payload:
                raise Rejected("staged payload drift")
        if {path.name for path in pending.iterdir()} != set(TRANSFER_MEMBERS):
            raise Rejected("transfer directory shape")
        receipt = {
            "schema": 1,
            "verification": "authenticated-local-decryption-and-fixed-content-staging",
            "source_sha256": {**SOURCE_PINS, "stage-switch-recovery.py": SELF_SHA256},
            "ciphertext_sha256": [digest(raw) for raw in inputs],
            "transfer_members": {
                name: {"sha256": digest(payload), "size": len(payload)}
                for name, payload in zip(TRANSFER_MEMBERS, payloads, strict=True)
            },
            "transient_cleanup_verified": True,
            "local_staging_verified": True,
            **{
                name: False
                for name in (
                    "disconnected_verified",
                    "offhost_verified",
                    "restore_verified",
                    "serving_verified",
                    "write_admitted",
                    "task_7_2_complete",
                )
            },
        }
        last_phase = "promote_transfer"
        sync_path(runtime, directory=True)
        sync_path(parent, directory=True)
        promote(pending, runtime / "transfer-root")
        sync_path(runtime, directory=True)
        last_phase = "publish_receipt"
        fd = os.open(
            runtime / "pending-receipt.json",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        with os.fdopen(fd, "wb") as receipt_output:
            info = os.fstat(receipt_output.fileno())
            owned_receipt = (info.st_dev, info.st_ino)
            receipt_output.write(backup.json_bytes(receipt))
            receipt_output.flush()
            os.fsync(receipt_output.fileno())
        promote(runtime / "pending-receipt.json", runtime / "receipt.json")
        sync_path(runtime, directory=True)
    except BaseException as error:
        cleanup_failed = (
            isinstance(error, Rejected) and str(error) == "transient cleanup failed"
        )
        if scratch.exists():
            try:
                cleanup(scratch, homes)
            except BaseException:
                cleanup_failed = True
        for path in (pending, runtime / "transfer-root"):
            if path.exists():
                info = path.lstat()
                if (info.st_dev, info.st_ino) != owned_inode:
                    continue
                try:
                    shutil.rmtree(path)
                except OSError:
                    cleanup_failed = True
        success_path = runtime / "receipt.json"
        if success_path.exists():
            info = success_path.lstat()
            if (info.st_dev, info.st_ino) == owned_receipt:
                try:
                    success_path.unlink()
                except OSError:
                    cleanup_failed = True
        receipt_path = runtime / "pending-receipt.json"
        if (
            receipt_path.exists()
            and (receipt_path.lstat().st_dev, receipt_path.lstat().st_ino)
            == owned_receipt
        ):
            try:
                receipt_path.unlink()
            except OSError:
                cleanup_failed = True
        backup.write_private(
            runtime / "failure.json",
            backup.json_bytes(
                {
                    "schema": 1,
                    "local_staging_verified": False,
                    "cleanup_failed": cleanup_failed,
                    "last_phase": last_phase,
                    "exception_type": type(error).__name__,
                }
            ),
        )
        raise Rejected("offline staging failed") from None
    return runtime


def promote(source: Path, destination: Path) -> None:
    """Linux atomic rename with a kernel-enforced no-replace destination."""
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = (
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    )
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        raise OSError(ctypes.get_errno(), "transfer promotion failed")


def terminate(signum, frame) -> None:
    raise Rejected("termination requested")


def main() -> int:
    parser = backup.PrivateParser(description=__doc__)
    parser.add_argument("--private-runtime", type=Path, required=True)
    parser.add_argument("--historical-envelope", type=Path, required=True)
    parser.add_argument("--current-envelope", type=Path, required=True)
    os.umask(0o077)
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        args = parser.parse_args()
        runtime = stage(
            args.private_runtime,
            args.historical_envelope,
            args.current_envelope,
            credentials(sys.stdin.buffer),
        )
    except Exception:
        print("Private offline recovery staging rejected.", file=sys.stderr)
        return 2
    finally:
        signal.signal(signal.SIGTERM, previous)
    print(f"Private local recovery files staged; runtime: {runtime}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
