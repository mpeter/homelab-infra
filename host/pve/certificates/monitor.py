#!/usr/bin/python3
"""Read served PVE TLS health and classify native ACME renewal task results."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import hashlib
import fcntl
import os
from pathlib import Path
import socket
import tempfile
import subprocess
import sys
import ssl
from typing import Callable, Mapping

NAME = "pve01.lab.kcd.one"
WARNING_SECONDS = 21 * 86400


def certificate_health(cert: Mapping[str, object], now: float) -> str:
    """The caller must obtain this certificate using normal verified TLS."""
    if cert.get("subjectAltName") != (("DNS", NAME),):
        return "invalid-san"
    expiry = cert.get("notAfter")
    if not isinstance(expiry, str):
        return "invalid-expiry"
    try:
        remaining = ssl.cert_time_to_seconds(expiry) - now
    except ValueError:
        return "invalid-expiry"
    if remaining <= 0:
        return "expired"
    if remaining <= WARNING_SECONDS:
        return "expiry-warning"
    return "healthy"


def served_health(now: float) -> str:
    """Use host DNS, normal CA store, chain and hostname verification."""
    try:
        context = ssl.create_default_context()
        with socket.create_connection((NAME, 8006), timeout=15) as connection:
            with context.wrap_socket(connection, server_hostname=NAME) as tls:
                cert = tls.getpeercert()
                if cert is None:
                    return "invalid-leaf"
                return certificate_health(cert, now)
    except (OSError, ssl.SSLError):
        return "tls-unavailable-or-invalid"


def failed_tasks(tasks: list[Mapping[str, object]], since: int) -> list[str]:
    """Select completed failed native renewal tasks; never initiate renewal."""
    failures = []
    for task in tasks:
        if task.get("type") != "acmerenew":
            continue
        start = task.get("starttime")
        status = task.get("status")
        upid = task.get("upid")
        if (
            not isinstance(start, int)
            or not isinstance(upid, str)
            or not isinstance(status, str)
        ):
            raise ValueError("malformed native renewal task")
        if start >= since and isinstance(status, str) and status != "OK":
            failures.append(upid)
    return sorted(set(failures))


def transition(
    previous: Mapping[str, object],
    health: str,
    failures: list[str],
    send: Callable[[str, str], None],
) -> dict[str, object]:
    """Persist only after all dispatches succeed; failed delivery remains retryable."""
    old_health = previous.get("health", "healthy")
    if old_health not in (
        "healthy",
        "expired",
        "expiry-warning",
        "invalid-san",
        "invalid-expiry",
        "invalid-leaf",
        "tls-unavailable-or-invalid",
    ) or (previous and set(previous) != {"health", "failed_tasks"}):
        raise ValueError("invalid saved health state")
    old_failures = previous.get("failed_tasks", [])
    if (
        not isinstance(old_failures, list)
        or len(old_failures) > TASK_LIMIT
        or any(not isinstance(task, str) for task in old_failures)
    ):
        raise ValueError("invalid saved renewal state")
    if health != old_health:
        severity = (
            "notice"
            if health == "healthy"
            else "warning"
            if health == "expiry-warning"
            else "error"
        )
        send(severity, f"Served management TLS: {health}; previous: {old_health}")
    for upid in failures:
        if upid not in old_failures:
            send("error", f"Native ACME renewal task failed: {upid}")
    return {"health": health, "failed_tasks": sorted(set(failures))}


def save_state(path: Path, state: Mapping[str, object]) -> None:
    """Atomic state replacement; state directory is owned by the installer."""
    if path.is_symlink():
        raise ValueError("state path is a symlink")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".state-", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(state, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def utc_timestamp() -> float:
    return datetime.now(timezone.utc).timestamp()


STATE_DIRECTORY = Path("/var/lib/pve-certificate-monitor")
TASK_WINDOW = 7 * 86400
TASK_LIMIT = 100


def read_tasks(now: int) -> list[Mapping[str, object]]:
    if not Path("/var/log/pve/tasks/index").is_file():
        raise ValueError("native task archive unavailable")
    result = subprocess.run(
        (
            "pvesh",
            "get",
            "/nodes/pve/tasks",
            "--source",
            "archive",
            "--typefilter",
            "acmerenew",
            "--since",
            str(now - TASK_WINDOW),
            "--limit",
            str(TASK_LIMIT),
            "--output-format",
            "json",
        ),
        capture_output=True,
        check=True,
        timeout=30,
    )
    value = json.loads(result.stdout)
    if not isinstance(value, list) or len(value) >= TASK_LIMIT:
        raise ValueError("native task results invalid or potentially truncated")
    tasks: list[Mapping[str, object]] = []
    for task in value:
        if not isinstance(task, dict):
            raise ValueError("invalid native task result")
        tasks.append(task)
    return tasks


def verify_capabilities() -> None:
    pins = json.loads(Path(__file__).with_name("monitor_pins.json").read_text())
    for path, expected in pins.items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected:
            raise ValueError("native notification capability drift")


def route_check() -> None:
    def read(path: str) -> object:
        result = subprocess.run(
            ("pvesh", "get", path, "--output-format", "json"),
            capture_output=True,
            check=True,
            timeout=15,
        )
        return json.loads(result.stdout)

    matcher = read("/cluster/notifications/matchers/default-matcher")
    target = read("/cluster/notifications/endpoints/smtp/cloudflare-email")
    if (
        not isinstance(matcher, dict)
        or matcher.get("mode") != "all"
        or sorted(matcher.get("target", [])) != ["cloudflare-email", "mail-to-root"]
        or any(
            matcher.get(key)
            for key in (
                "match-field",
                "match-severity",
                "match-calendar",
                "invert-match",
                "disable",
            )
        )
        or not isinstance(target, dict)
        or target.get("disable", 0) != 0
    ):
        raise ValueError("accepted native notification route differs")


def dispatch(severity: str, message: str) -> None:
    verify_capabilities()
    route_check()
    environment = dict(os.environ)
    environment["PVE_LOG"] = "info"
    result = subprocess.run(
        ("/usr/bin/perl", str(Path(__file__).with_name("monitor_notify.pl"))),
        input=json.dumps({"severity": severity, "message": message}).encode(),
        capture_output=True,
        check=True,
        timeout=30,
        env=environment,
    )
    # The native bus logs endpoint errors instead of returning them. Require
    # the SMTP target's success message and no error diagnostics. Local sendmail
    # may return success even when its child exits nonzero.
    logs = result.stderr.decode(errors="replace")
    if (
        result.stdout != b"native-event-submitted\n"
        or "could not" in logs.lower()
        or "error" in logs.lower()
        or "notified via target `cloudflare-email`" not in logs
    ):
        raise ValueError("native notification submission unconfirmed")


def run() -> None:
    if os.geteuid() != 0 or STATE_DIRECTORY.is_symlink():
        raise ValueError("root and owned state directory required")
    verify_capabilities()
    lock_path = STATE_DIRECTORY / "lock"
    if lock_path.is_symlink():
        raise ValueError("lock is a symlink")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state_path = STATE_DIRECTORY / "state.json"
        if state_path.is_symlink():
            raise ValueError("state is a symlink")
        previous = json.loads(state_path.read_text()) if state_path.exists() else {}
        if not isinstance(previous, dict):
            raise ValueError("invalid saved state")
        now = int(utc_timestamp())
        health = served_health(now)
        try:
            tasks = read_tasks(now)
            failures = failed_tasks(tasks, now - TASK_WINDOW)
        except (OSError, ValueError, subprocess.SubprocessError):
            # Preserve the combined state but still deliver a TLS transition.
            transition(previous, health, [], dispatch)
            raise
        state = transition(previous, health, failures, dispatch)
        save_state(state_path, state)
        print(json.dumps({"health": health, "recent_failed_tasks": len(failures)}))


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"certificate monitor failed: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
