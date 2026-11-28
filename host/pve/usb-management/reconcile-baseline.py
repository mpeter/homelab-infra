#!/usr/bin/env python3
"""Prove restored baseline and retire uncertainty without applying network state.

Invoke separately with reviewed hashes of the retained engine and receipt.
The retained stage stays in place; archival and a new stage are separate actions.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
from types import ModuleType
import time
from typing import Any

STAGE = Path("/var/lib/r720-usb-management-window")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def private_read(path: Path, mode: int) -> bytes:
    for parent in path.parents:
        info = parent.lstat()
        require(
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == 0
            and not stat.S_IMODE(info.st_mode) & 0o022,
            "unsafe retained ancestor: " + str(parent),
        )
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOATIME)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == mode,
            "unsafe retained file: " + str(path),
        )
        data = stream.read()
        require(
            (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
            == (
                path.stat().st_dev,
                path.stat().st_ino,
                path.stat().st_size,
                path.stat().st_mtime_ns,
            ),
            "retained file changed while reading",
        )
        return data


def retained(engine_hash: str, receipt_hash: str) -> Any:
    for value in (engine_hash, receipt_hash):
        require(
            len(value) == 64 and all(c in "0123456789abcdef" for c in value),
            "reviewed SHA256 required",
        )
    info = STAGE.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and stat.S_IMODE(info.st_mode) == 0o700,
        "private retained stage required",
    )
    source = private_read(STAGE / "usb-window.py", 0o600)
    require(digest(source) == engine_hash, "retained engine hash drift")
    receipt = private_read(STAGE / "receipt.json", 0o600)
    require(digest(receipt) == receipt_hash, "retained receipt hash drift")
    module = ModuleType("retained_usb_window")
    module.__file__ = str(STAGE / "usb-window.py")
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    require(module.STAGE == STAGE, "retained stage path drift")
    module.load()
    return module


def quiescent(module: Any) -> list[str]:
    failed = []
    for unit, operation in (
        (module.TIMER + ".timer", None),
        (module.REHEARSAL + ".timer", None),
        (module.TIMER + ".service", "_rollback"),
        (module.APPLY + ".service", "_apply"),
        (module.REHEARSAL + ".service", "_rehearsal"),
    ):
        output = module.run(
            [
                "systemctl",
                "show",
                unit,
                "--property=LoadState",
                "--property=ActiveState",
                "--property=MainPID",
                "--property=Job",
                "--property=User",
                "--property=ExecStart",
                "--property=Unit",
            ],
            timeout=5,
        )
        values = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
        require(
            values.get("LoadState") in ("loaded", "not-found"),
            "unit load state uncertain: " + unit,
        )
        require(
            values.get("ActiveState")
            in (("inactive", "failed") if operation else ("inactive",)),
            "owned unit is not quiescent: " + unit,
        )
        require(
            values.get("MainPID", "0") == "0" and values.get("Job") == "",
            "owned unit worker or job remains: " + unit,
        )
        if values["LoadState"] == "not-found":
            require(
                values["ActiveState"] == "inactive" and not values.get("ExecStart"),
                "missing unit provenance drift: " + unit,
            )
        elif operation:
            require(
                values.get("User") in ("", "root")
                and values.get("ExecStart", "").count("{ path=") == 1
                and "{ path=/usr/bin/python3 ;" in values["ExecStart"]
                and f"argv[]=/usr/bin/python3 -I {STAGE}/usb-window.py {operation} ;"
                in values["ExecStart"],
                "owned service command drift: " + unit,
            )
        else:
            require(
                values.get("Unit") == unit.removesuffix(".timer") + ".service",
                "owned timer target drift: " + unit,
            )
        if values["ActiveState"] == "failed":
            failed.append(unit)
    module.competing_units()
    return failed


def baseline(module: Any, receipt: dict[str, Any]) -> dict[str, Any]:
    require(module.load() == receipt, "retained receipt changed")
    require(
        module.guards(receipt) == module.regular(STAGE / "interfaces.baseline")[0],
        "baseline is not installed",
    )
    require(
        receipt["original_ipv6"] == "0" and module.ipv6_flag() == "0",
        "original USB IPv6 policy not restored",
    )
    report: dict[str, Any] = module.bounded_check("before")
    require(
        report.get("preparation_passed") is True
        and report.get("guest_snapshot") == receipt["guests"]
        and report.get("usb_device_path") == receipt["before_check"]["usb_device_path"],
        "complete retained baseline proof missing",
    )
    require(
        module.guards(receipt) == module.regular(STAGE / "interfaces.baseline")[0]
        and module.load() == receipt,
        "baseline changed during proof",
    )
    require(module.ipv6_flag() == "0", "USB IPv6 policy changed during proof")
    return report


def check(module: Any, receipt_hash: str) -> dict[str, Any]:
    # Do not acquire the retained lock: its O_CREAT path is not read-only.
    receipt = module.load()
    require(
        digest(private_read(STAGE / "receipt.json", 0o600)) == receipt_hash,
        "retained receipt hash drift",
    )
    require(
        receipt["phase"] in ("rollback-uncertain", "reconciled-baseline"),
        "only uncertain or reconciled baseline can be checked",
    )
    if receipt["phase"] == "reconciled-baseline":
        record = receipt["baseline_reconciliation"]
        previous_hash = record["previous_receipt_sha256"]
        require(
            record["previous_receipt_file"]
            == "receipt.before-baseline-reconciliation." + previous_hash + ".json",
            "previous receipt name drift",
        )
        previous = private_read(STAGE / record["previous_receipt_file"], 0o400)
        require(
            digest(previous) == previous_hash
            and record["retained_sha256"] == receipt["sha256"],
            "previous receipt evidence drift",
        )
        original = json.loads(previous)
        current = {
            key: value
            for key, value in receipt.items()
            if key != "baseline_reconciliation"
        }
        current["phase"] = "rollback-uncertain"
        require(
            original == current and record["previous_phase"] == "rollback-uncertain",
            "previous receipt contents drift",
        )
    failed = quiescent(module)
    first = baseline(module, receipt)
    require(quiescent(module) == failed, "owned units changed during check")
    second = baseline(module, receipt)
    require(
        quiescent(module) == failed
        and digest(private_read(STAGE / "receipt.json", 0o600)) == receipt_hash,
        "retained stage changed during check",
    )
    return {
        "phase": receipt["phase"],
        "read_only": True,
        "baseline_proved": True,
        "archival_admitted": receipt["phase"] == "reconciled-baseline" and failed == [],
        "failed_owned_units": failed,
        "first_proof": first,
        "second_proof": second,
    }


def preserve(data: bytes, path: Path) -> None:
    if path.exists() or path.is_symlink():
        require(private_read(path, 0o400) == data, "previous receipt archive drift")
        return
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    require(
        private_read(path, 0o400) == data,
        "previous receipt archive verification failed",
    )


def reconcile(module: Any, receipt_hash: str) -> dict[str, Any]:
    with module.locked():
        receipt: dict[str, Any] = module.load()
        raw = private_read(STAGE / "receipt.json", 0o600)
        require(digest(raw) == receipt_hash, "retained receipt hash drift")
        require(
            receipt["phase"] == "rollback-uncertain",
            "only rollback-uncertain baseline can reconcile",
        )
        failed = quiescent(module)
        first = baseline(module, receipt)
        archive = STAGE / (
            "receipt.before-baseline-reconciliation." + receipt_hash + ".json"
        )
        preserve(raw, archive)
        require(
            quiescent(module) == failed, "owned units changed before reconciliation"
        )
        # Reset only failed services whose command identity was verified above.
        for unit in failed:
            module.run(["systemctl", "reset-failed", unit], timeout=5)
        require(quiescent(module) == [], "failed owned services remain")
        second = baseline(module, receipt)
        require(quiescent(module) == [], "owned units changed after baseline proof")
        receipt["baseline_reconciliation"] = {
            "previous_phase": receipt["phase"],
            "previous_receipt_sha256": receipt_hash,
            "previous_receipt_file": archive.name,
            "retained_sha256": dict(receipt["sha256"]),
            "first_proof": first,
            "second_proof": second,
            "reset_failed_units": failed,
            "observed_at": time.time(),
        }
        receipt["phase"] = "reconciled-baseline"
        module.save(receipt)
        require(module.load() == receipt, "reconciliation receipt read-back failed")
        return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="read-only proof; no lock creation, archive, reset-failed, or receipt writes",
    )
    parser.add_argument("--retained-engine-sha256", required=True)
    parser.add_argument("--receipt-sha256", required=True)
    args = parser.parse_args()
    try:
        require(
            sys.flags.isolated == 1
            and os.geteuid() == 0
            and socket.gethostname() == "pve",
            "invoke python3 -I as root on pve",
        )
        module = retained(args.retained_engine_sha256, args.receipt_sha256)
        if args.check:
            print(json.dumps(check(module, args.receipt_sha256), indent=2))
            return 0
        receipt = reconcile(module, args.receipt_sha256)
        print(
            json.dumps(
                {
                    "phase": receipt["phase"],
                    "stage_retained": str(STAGE),
                    "baseline_reconciliation": receipt["baseline_reconciliation"],
                },
                indent=2,
            )
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        print("baseline reconciliation rejected: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
