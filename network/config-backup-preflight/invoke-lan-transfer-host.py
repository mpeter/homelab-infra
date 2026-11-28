#!/usr/bin/env python3
"""Collect fixed read-only PiKVM LAN preflight into private local evidence."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
from types import ModuleType
import json
import os
from pathlib import Path
import shlex
import stat
import tempfile

DIRECTORY = Path(__file__).resolve().parent
HELPER = DIRECTORY / "lan-transfer-host.py"
HELPER_SHA256 = "efd53907c672569bf283c850f0684d7965c5102ca58a547f2fe2c66d4b9bda5c"
TRANSPORT = DIRECTORY / "invoke-pikvm-screen-capture.py"
TRANSPORT_SHA256 = "fc9d9830ba9449751d95afa1c91d92ead532b02a10257929c092201503cca785"
ARTIFACTS = DIRECTORY.parents[1] / "inventory/local/pikvm-lan-check-invocations"

# No user-supplied remote command, target, path or mode is accepted.
REMOTE = r"""
import base64, hashlib, json, os, pathlib, stat, subprocess, sys, tempfile
stage = None
record = {"schema": 1, "mode": "check", "stage_removed": False}
def verify_helper(path, expected_identity):
    before = path.lstat()
    key = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns,
        value.st_mode, value.st_uid, value.st_nlink)
    if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_nlink != 1
        or stat.S_IMODE(before.st_mode) != 0o600
        or (before.st_dev, before.st_ino) != expected_identity):
        raise RuntimeError("helper custody")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        opened = os.fstat(fd)
        if key(opened) != key(before): raise RuntimeError("helper replaced")
        with os.fdopen(fd, "rb", closefd=False) as stream: data = stream.read(1024 * 1024 + 1)
        if key(path.lstat()) != key(before) or hashlib.sha256(data).hexdigest() != EXPECTED:
            raise RuntimeError("helper changed")
    finally: os.close(fd)
try:
    if os.geteuid() != 0: raise RuntimeError("root required")
    request = json.loads(sys.stdin.buffer.read(1024 * 1024 + 1))
    source = base64.b64decode(request["source"], validate=True)
    if hashlib.sha256(source).hexdigest() != EXPECTED: raise RuntimeError("source hash")
    stage = pathlib.Path(tempfile.mkdtemp(prefix="pikvm-lan-check-", dir="/tmp"))
    stage.chmod(0o700)
    record["stage"] = str(stage)
    identity = (stage.stat().st_dev, stage.stat().st_ino)
    record["stage_identity"] = identity
    helper = stage / "lan-transfer-host.py"
    fd = os.open(helper, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    info = os.fstat(fd)
    helper_identity = (info.st_dev, info.st_ino)
    with os.fdopen(fd, "wb") as stream:
        stream.write(source); stream.flush(); os.fsync(stream.fileno())
    verify_helper(helper, helper_identity)
    result = subprocess.run([sys.executable, str(helper), "--check", "--phase", PHASE],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=90,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "PYTHONDONTWRITEBYTECODE": "1"})
    record.update(returncode=result.returncode,
        stdout=base64.b64encode(result.stdout).decode(),
        stderr=base64.b64encode(result.stderr).decode(),
        source_sha256=EXPECTED, stage=str(stage))
except subprocess.TimeoutExpired as error:
    record.update(failure="TimeoutExpired",
        stdout=base64.b64encode(error.stdout or b"").decode(),
        stderr=base64.b64encode(error.stderr or b"").decode())
except Exception as error:
    record["failure"] = type(error).__name__
finally:
    if stage is not None:
        try:
            if stage.is_symlink() or (stage.stat().st_dev, stage.stat().st_ino) != identity:
                raise RuntimeError("stage replaced")
            if sorted(p.name for p in stage.iterdir()) != ["lan-transfer-host.py"]:
                raise RuntimeError("stage members")
            verify_helper(helper, helper_identity)
            helper.unlink()
            stage.rmdir()
            record["stage_removed"] = not stage.exists()
        except Exception as error:
            record["cleanup_failure"] = type(error).__name__
print(json.dumps(record), flush=True)
"""


class Rejected(RuntimeError):
    """Private protocol or custody validation failed."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def source_module(name, path, expected):
    source = path.read_bytes()
    if digest(source) != expected:
        raise Rejected("module source drift")
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(source, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def transport_module():
    return source_module("lan_check_transport", TRANSPORT, TRANSPORT_SHA256)


def private_directory(path):
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise Rejected("private directory custody mismatch")
    return info.st_dev, info.st_ino


def fixed_profile(phase):
    if phase not in ("qualification", "historical", "rescue"):
        raise Rejected("explicit fixed phase required")
    module = source_module("lan_check_profile", HELPER, HELPER_SHA256)
    if module.SOURCE_SHA256 != HELPER_SHA256:
        raise Rejected("helper import source binding drift")
    module.unchanged_source()
    return module.phase_record(module.PROFILES[phase])


def validate(record, phase):
    profile = fixed_profile(phase)
    if (
        record.get("schema") != 1
        or record.get("mode") != "check"
        or record.get("returncode") != 0
        or record.get("source_sha256") != HELPER_SHA256
        or record.get("stage_removed") is not True
        or "failure" in record
        or "cleanup_failure" in record
        or base64.b64decode(record.get("stderr", ""), validate=True)
    ):
        raise Rejected("remote read-only check or cleanup failed")
    summary = json.loads(base64.b64decode(record["stdout"], validate=True))
    if (
        summary.get("phase_profile") != profile
        or summary.get("host_observation", {}).get("phase_profile") != profile
        or summary.get("source_sha256") != HELPER_SHA256
        or summary.get("mode") != "check"
        or summary.get("read_only_preflight_passed") is not True
        or any(
            summary.get(key) is not False
            for key in (
                "serving_admitted",
                "controller_integrated",
                "actual_LAN_acceptance",
                "task_7_2_complete",
            )
        )
        or digest(canonical(summary.get("host_observation")))
        != summary.get("host_observation_sha256")
    ):
        raise Rejected("private host observation binding failed")
    return summary


def invoke(phase):
    fixed_profile(phase)
    if digest(HELPER.read_bytes()) != HELPER_SHA256:
        raise Rejected("helper source not frozen or changed")
    transport = transport_module()
    source = transport.bound_read(HELPER, HELPER_SHA256)
    transport.bound_read(transport.PIN, transport.PIN_SHA256, private=True)
    private_directory(ARTIFACTS.parent)
    ARTIFACTS.mkdir(mode=0o700, exist_ok=True)
    parent_identity = private_directory(ARTIFACTS)
    transport.bound_read(TRANSPORT, TRANSPORT_SHA256)
    runtime = Path(tempfile.mkdtemp(prefix="check-", dir=ARTIFACTS))
    private_directory(runtime)
    payload = json.dumps({"source": base64.b64encode(source).decode()}).encode()
    argv = transport.ssh_argv()
    argv[-1] = "python3 -c " + shlex.quote(
        "EXPECTED = " + repr(HELPER_SHA256) + "\nPHASE = " + repr(phase) + "\n" + REMOTE
    )
    transport.private_write(runtime / "invocation.json", canonical(argv))
    if private_directory(ARTIFACTS) != parent_identity:
        raise Rejected("private evidence parent changed")
    transport.bound_read(HELPER, HELPER_SHA256)
    transport.bound_read(TRANSPORT, TRANSPORT_SHA256)
    code, stdout, stderr, failure = transport.transport(argv, payload)
    transport.private_write(runtime / "stdout.json", stdout)
    transport.private_write(runtime / "stderr.log", stderr)
    transport.private_write(
        runtime / "transport.json",
        canonical(
            {
                "returncode": code,
                "failure": failure,
                "observed_at": datetime.now(timezone.utc).isoformat(),
            }
        ),
    )
    if code != 0 or stderr or failure:
        raise Rejected("transport failed; inspect retained private evidence")
    summary = validate(json.loads(stdout), phase)
    transport.private_write(runtime / "verified.json", canonical(summary))
    return {
        "read_only_preflight_passed": True,
        "host_observation_sha256": summary["host_observation_sha256"],
        "private_runtime": str(runtime),
        "stage_removed": True,
        "serving_admitted": False,
        "actual_LAN_acceptance": False,
        "task_7_2_complete": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument(
        "--phase", choices=("qualification", "historical", "rescue"), required=True
    )
    args = parser.parse_args(argv)
    try:
        print(json.dumps(invoke(args.phase), sort_keys=True))
        return 0
    except Exception as error:
        print(json.dumps({"failure": type(error).__name__, "serving_admitted": False}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
