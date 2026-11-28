"""Fixed native cron payloads and root-local rollback for the NAS monitor."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat

DESCRIPTION = "kcd_nas_cert_monitor_v1"
DIRECTORY = Path("/mnt/tank/kcd_nas_cert_monitor_v1")
COMMAND = "python3 -I /mnt/tank/kcd_nas_cert_monitor_v1/monitor.py"
MEMBERS = {"monitor.py", "ownership.json", "lock", "state.json"}


def require(value: object) -> None:
    if not value:
        raise ValueError("NAS monitor ownership mismatch")


def desired() -> dict:
    return {
        "description": DESCRIPTION,
        "command": COMMAND,
        "user": "root",
        "schedule": {
            "minute": "*/15",
            "hour": "*",
            "dom": "*",
            "month": "*",
            "dow": "*",
        },
        "enabled": False,
        "stdout": True,
        "stderr": False,
    }


def admission(path_exists: bool, cron_rows: list[dict]) -> dict:
    require(not path_exists)
    require(
        not any(
            row.get("description") == DESCRIPTION
            or DIRECTORY.as_posix() in row.get("command", "")
            for row in cron_rows
        )
    )
    return desired()


def owned_job(
    row: dict, cron_id: int, enabled: bool, synthetic: str | None = None
) -> None:
    require(
        synthetic in {None, "expiry-warning", "renewal-failure"}
        and (synthetic is None or not enabled)
    )
    command = COMMAND + (" --test-" + synthetic if synthetic is not None else "")
    require(type(cron_id) is int and cron_id > 0 and row.get("id") == cron_id)
    require(
        all(
            row.get(key) == value
            for key, value in (
                desired() | {"enabled": enabled, "command": command}
            ).items()
        )
    )


def public_manifest(directory: Path = DIRECTORY) -> dict[str, str]:
    info = directory.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and info.st_mode & 0o777 == 0o700
    )
    require({path.name for path in directory.iterdir()} <= MEMBERS)
    require(
        {"monitor.py", "ownership.json"} <= {path.name for path in directory.iterdir()}
    )
    result = {}
    for path in directory.iterdir():
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == 0
                and info.st_nlink == 1
                and info.st_mode & 0o777 == 0o600
                and info.st_size <= 1024 * 1024
            )
            result[path.name] = hashlib.sha256(os.read(fd, 1024 * 1024 + 1)).hexdigest()
        finally:
            os.close(fd)
    return result


def rollback_files(
    expected: dict[str, str],
    job: dict,
    cron_id: int,
    running: list[dict],
    directory: Path = DIRECTORY,
) -> None:
    """Caller disables the exact cron and proves no run before this root-local step.

    The caller retains the known hashes and deletes the recorded native cron only
    after this returns. No middleware filesystem-delete API is assumed.
    """
    require(os.geteuid() == 0)
    owned_job(job, cron_id, False)
    require(
        not any(
            row.get("method") == "cronjob.run"
            and row.get("arguments", [])[:1] == [cron_id]
            and row.get("state") in {"WAITING", "RUNNING"}
            for row in running
        )
    )
    require(expected == public_manifest(directory))
    lock_path = directory / "lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Compare after taking the same lock used by the runtime.
        actual = public_manifest(directory)
        require(
            actual == expected
            or (
                "lock" not in expected
                and {key: value for key, value in actual.items() if key != "lock"}
                == expected
                and actual["lock"] == hashlib.sha256(b"").hexdigest()
            )
        )
        for name in actual:
            (directory / name).unlink()
        directory.rmdir()
    finally:
        os.close(fd)
