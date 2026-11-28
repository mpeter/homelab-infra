#!/usr/bin/python3
"""Observe native renewal history and served NAS TLS; never renew certificates."""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import hashlib
import math
import stat
import json
import os
from pathlib import Path
import selectors
import smtplib
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from typing import Callable

NAME = "nas01.lab.kcd.one"
DIRECTORY = Path("/mnt/tank/kcd_nas_cert_monitor_v1")
WARNING_SECONDS = 21 * 86400
CRITICAL_SECONDS = 7 * 86400
GAP_SECONDS = 30 * 60
TERMINAL = {"SUCCESS", "FAILED", "ABORTED"}
RENEWAL = "certificate.renew_certs"
PUBLIC_JOB_FIELDS = [
    "id",
    "method",
    "state",
    "transient",
    "time_started",
    "time_finished",
]


def check(value: object) -> None:
    if not value:
        raise ValueError("invalid NAS monitor observation")


def timestamp(value: object) -> float:
    if isinstance(value, dict):
        check(set(value) == {"$date"} and type(value["$date"]) is int)
        try:
            seconds = value["$date"] / 1000
        except OverflowError as error:
            raise ValueError("invalid NAS monitor observation") from error
        check(math.isfinite(seconds))
        return seconds
    check(isinstance(value, str))
    assert isinstance(value, str)
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    check(result.tzinfo is not None)
    return result.timestamp()


def identity(row: dict) -> list:
    return [row["id"], row["method"], row["time_started"]]


def jobs_checked(rows: object) -> list[dict]:
    check(isinstance(rows, list) and len(rows) <= 20000)
    assert isinstance(rows, list)
    seen = set()
    for row in rows:
        check(isinstance(row, dict) and set(row) == set(PUBLIC_JOB_FIELDS))
        check(type(row["id"]) is int and row["id"] > 0 and row["id"] not in seen)
        seen.add(row["id"])
        check(isinstance(row["method"], str) and type(row["transient"]) is bool)
        check(row["state"] in TERMINAL | {"WAITING", "RUNNING"})
        timestamp(row["time_started"])
        if row["state"] in TERMINAL:
            check(row["time_finished"] is not None)
            timestamp(row["time_finished"])
        else:
            check(row["time_finished"] is None)
    return rows


def history(previous: dict, rows: list[dict], now: float) -> tuple[dict, list[str]]:
    """A continuity gap is an alert, followed by an explicitly fresh baseline."""
    rows = jobs_checked(rows)
    by_id = {row["id"]: row for row in rows}
    maximum = max(by_id, default=0)
    reasons = []
    if previous:
        check(
            set(previous)
            == {
                "checked_at",
                "anchor",
                "highwater",
                "maxseen",
                "pending",
                "delivered",
                "gap_reasons",
            }
        )
        check(
            type(previous["highwater"]) is int
            and isinstance(previous["pending"], list)
            and isinstance(previous["delivered"], list)
        )
        elapsed = now - timestamp(previous["checked_at"])
        check(elapsed >= 0)
        if elapsed > GAP_SECONDS:
            reasons.append("monitor interval exceeded 30 minutes")
        for item in previous["pending"] + previous["delivered"]:
            check(
                isinstance(item, list)
                and len(item) == 3
                and type(item[0]) is int
                and item[0] > 0
                and item[1] == RENEWAL
            )
            timestamp(item[2])
        check(
            isinstance(previous["gap_reasons"], list)
            and all(isinstance(reason, str) for reason in previous["gap_reasons"])
        )
        anchor = previous["anchor"]
        if anchor is not None:
            check(isinstance(anchor, list) and len(anchor) == 3)
            row = by_id.get(anchor[0])
            if (
                row is None
                or identity(row) != anchor
                or row["transient"]
                or row["state"] not in TERMINAL
            ):
                reasons.append("completed nontransient anchor missing or reused")
        if maximum < previous["highwater"]:
            reasons.append("native job IDs regressed")
        for pending in previous["pending"]:
            check(isinstance(pending, list) and len(pending) == 3)
            row = by_id.get(pending[0])
            if row is None or identity(row) != pending:
                reasons.append("pending renewal disappeared or was reused")
    completed = [
        row for row in rows if not row["transient"] and row["state"] in TERMINAL
    ]
    if not completed:
        reasons.append("no completed nontransient anchor")
    reasons = sorted(set(reasons))
    delivered = previous.get("delivered", [])
    failed = [
        identity(row)
        for row in rows
        if row["method"] == RENEWAL and row["state"] in {"FAILED", "ABORTED"}
    ]
    events = (
        ["Native job history continuity gap: " + "; ".join(sorted(set(reasons)))]
        if reasons and reasons != previous.get("gap_reasons", [])
        else []
    )
    for item in failed:
        if item not in delivered:
            events.append(
                f"Global native certificate renewal job {item[0]} failed or aborted; GUI impact is checked independently"
            )
    completed = [
        row for row in rows if not row["transient"] and row["state"] in TERMINAL
    ]
    anchor = identity(max(completed, key=lambda row: row["id"])) if completed else None
    result = {
        "checked_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "anchor": anchor,
        "highwater": maximum,
        "maxseen": max(maximum, previous.get("maxseen", 0)),
        "pending": [
            identity(row)
            for row in rows
            if row["method"] == RENEWAL and row["state"] not in TERMINAL
        ],
        "delivered": failed,
        "gap_reasons": reasons,
    }
    return result, events


def certificate_health(
    cert: dict, served_der: bytes, selected_der: bytes, now: float
) -> str:
    if cert.get("subjectAltName") != (("DNS", NAME),):
        return "invalid-san"
    if served_der != selected_der:
        return "served-selected-mismatch"
    try:
        remaining = ssl.cert_time_to_seconds(cert["notAfter"]) - now
    except (KeyError, TypeError, ValueError):
        return "invalid-expiry"
    if remaining <= 0:
        return "expired"
    if remaining <= CRITICAL_SECONDS:
        return "expiry-critical"
    if remaining <= WARNING_SECONDS:
        return "expiry-warning"
    return "healthy"


def served_health(selected_pem: str, now: float) -> str:
    first, separator, _ = selected_pem.partition("-----END CERTIFICATE-----")
    check(separator and first.lstrip().startswith("-----BEGIN CERTIFICATE-----"))
    selected = ssl.PEM_cert_to_DER_cert(first + separator)
    try:
        context = ssl.create_default_context()
        with socket.create_connection((NAME, 443), timeout=15) as connection:
            with context.wrap_socket(connection, server_hostname=NAME) as tls:
                cert, der = tls.getpeercert(), tls.getpeercert(binary_form=True)
                assert isinstance(cert, dict) and isinstance(der, bytes)
                return certificate_health(cert, der, selected, now)
    except (OSError, ssl.SSLError):
        return "tls-unavailable-or-invalid"


def transition(
    previous: dict,
    rows: list[dict],
    health: str,
    now: float,
    send: Callable[[str], None],
) -> dict:
    check(not previous or set(previous) == {"health", "history"})
    allowed = {
        "healthy",
        "invalid-san",
        "served-selected-mismatch",
        "invalid-expiry",
        "expired",
        "expiry-critical",
        "expiry-warning",
        "tls-unavailable-or-invalid",
    }
    check(health in allowed and previous.get("health", "healthy") in allowed)
    state, events = history(previous.get("history", {}), rows, now)
    if health != previous.get("health", "healthy"):
        events.insert(
            0,
            f"Served NAS TLS: {health}; previous: {previous.get('health', 'healthy')}",
        )
    for message in events:
        send(message)
    return {"health": health, "history": state}


def native(method: str, params: list) -> object:
    """Bound local midclt output; arguments contain only public selectors."""
    process = subprocess.Popen(
        ["midclt", "call", method, *(json.dumps(value) for value in params)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    assert process.stdout is not None
    result = bytearray()
    deadline = time.monotonic() + 30
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    try:
        while selector.get_map():
            check(time.monotonic() < deadline)
            for key, _ in selector.select(min(1, deadline - time.monotonic())):
                block = os.read(process.stdout.fileno(), 65536)
                if not block:
                    selector.unregister(key.fileobj)
                else:
                    result.extend(block)
                    check(len(result) <= 4 * 1024 * 1024)
        check(process.wait(timeout=max(0.1, deadline - time.monotonic())) == 0)
        return json.loads(result)
    finally:
        selector.close()
        process.stdout.close()
        if process.poll() is None:
            os.killpg(process.pid, 9)
        process.wait(timeout=5)


def mail_config_checked(config: dict) -> str:
    expected = {
        "fromemail": "pve-alerts@alerts.kcd.one",
        "fromname": "TrueNAS nas01",
        "outgoingserver": "smtp.mx.cloudflare.net",
        "port": 465,
        "security": "SSL",
        "smtp": True,
        "user": "api_token",
    }
    check(all(config.get(key) == value for key, value in expected.items()))
    token = config.get("pass")
    oauth = config.get("oauth")
    check(
        isinstance(token, str)
        and 0 < len(token) <= 4096
        and not any(char in token for char in "\r\n\x00")
        and (oauth is None or (type(oauth) is dict and not oauth))
    )
    assert isinstance(token, str)
    return token


RECIPIENT: str | None = None


def recipient_checked(value: object) -> str:
    check(
        type(value) is str
        and 3 <= len(value) <= 254
        and value.count("@") == 1
        and not value.startswith("@")
        and not value.endswith("@")
        and value.isascii()
        and value.isprintable()
        and not any(char in value for char in ' <>,;"')
    )
    assert isinstance(value, str)
    return value


def smtp(config: dict, message: str) -> None:
    check(RECIPIENT is not None)
    token = mail_config_checked(config)
    from email.message import EmailMessage

    mail = EmailMessage()
    mail["From"] = "TrueNAS nas01 <pve-alerts@alerts.kcd.one>"
    mail["To"] = RECIPIENT
    mail["Subject"] = "[NAS certificate monitor] " + message[:160]
    mail.set_content(
        message
        + "\nNative TrueNAS owns renewal; this monitor never orders a certificate."
    )
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(
        "smtp.mx.cloudflare.net", 465, timeout=30, context=context
    ) as client:
        client.login("api_token", token)
        check(client.send_message(mail) == {})


def read_public(path: Path) -> dict:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        check(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and info.st_nlink == 1
            and info.st_mode & 0o777 == 0o600
        )
        check(0 < info.st_size <= 1024 * 1024)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            result = json.loads(stream.read(1024 * 1024 + 1))
        check(isinstance(result, dict))
        return result
    finally:
        os.close(fd)


def save_state(path: Path, state: dict) -> None:
    check(not path.is_symlink())
    with tempfile.NamedTemporaryFile(
        mode="w", dir=path.parent, prefix=".state-", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(state, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


def run(synthetic: str | None = None) -> None:
    check(synthetic in {None, "expiry-warning", "renewal-failure"})
    os.umask(0o077)
    check(
        DIRECTORY.is_dir()
        and not DIRECTORY.is_symlink()
        and DIRECTORY.stat().st_uid == 0
        and DIRECTORY.stat().st_mode & 0o777 == 0o700
    )
    marker = read_public(DIRECTORY / "ownership.json")
    check(
        set(marker) == {"version", "script_sha256", "cron_id", "recipient"}
        and marker["version"] == 1
        and type(marker["cron_id"]) is int
        and marker["cron_id"] > 0
    )
    global RECIPIENT
    RECIPIENT = recipient_checked(marker["recipient"])
    script = DIRECTORY / "monitor.py"
    script_fd = os.open(script, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(script_fd)
        check(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and info.st_nlink == 1
            and info.st_mode & 0o777 == 0o600
            and info.st_size <= 256 * 1024
        )
        check(
            hashlib.sha256(os.read(script_fd, 256 * 1024 + 1)).hexdigest()
            == marker["script_sha256"]
        )
    finally:
        os.close(script_fd)
    lock = os.open(DIRECTORY / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(lock)
        check(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == 0
            and info.st_nlink == 1
            and info.st_mode & 0o777 == 0o600
        )
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = DIRECTORY / "state.json"
        check(not path.is_symlink())
        previous = read_public(path) if path.exists() else {}
        config = native("mail.config", [])
        check(isinstance(config, dict))
        assert isinstance(config, dict)
        mail_config_checked(config)
        try:
            current = native("system.general.config", [])
            check(isinstance(current, dict))
            assert isinstance(current, dict)
            selected = current["ui_certificate"]
            check(
                selected["id"] == 5 and selected["name"] == "kcd_nas_production_cert_v1"
            )
            health = served_health(selected["certificate"], time.time())
            del current, selected
            rows = jobs_checked(
                native("core.get_jobs", [[], {"select": PUBLIC_JOB_FIELDS}])
            )
        except Exception as error:
            smtp(
                config,
                "Monitor observation unavailable: "
                + type(error).__name__
                + "; no history checkpoint advanced",
            )
            raise
        services = native(
            "alertservice.query",
            [
                [["name", "=", "kcd_nas_cert_email_v1"]],
                {"select": ["id", "name", "attributes", "level", "enabled"]},
            ],
        )
        check(
            services
            == [
                {
                    "id": 3,
                    "name": "kcd_nas_cert_email_v1",
                    "attributes": {"type": "Mail", "email": RECIPIENT},
                    "level": "NOTICE",
                    "enabled": True,
                }
            ]
        )
        if synthetic is not None:
            check(health == "healthy")
            stamp = datetime.now(timezone.utc).isoformat()
            fixture = {
                "id": 1,
                "method": RENEWAL
                if synthetic == "renewal-failure"
                else "synthetic.fixture",
                "state": "FAILED" if synthetic == "renewal-failure" else "SUCCESS",
                "transient": False,
                "time_started": stamp,
                "time_finished": stamp,
            }
            transition(
                {},
                [fixture],
                "expiry-warning" if synthetic == "expiry-warning" else "healthy",
                time.time(),
                lambda message: smtp(config, "SYNTHETIC " + synthetic + ": " + message),
            )
            print(
                json.dumps(
                    {
                        "synthetic": synthetic,
                        "recipient_accepted": True,
                        "live_state_advanced": False,
                    }
                )
            )
            return
        state = transition(
            previous,
            jobs_checked(rows),
            health,
            time.time(),
            lambda message: smtp(config, message),
        )
        save_state(path, state)
        print(
            json.dumps(
                {
                    "health": health,
                    "history_complete_since_last_check": bool(previous)
                    and not state["history"]["gap_reasons"],
                }
            )
        )
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        check(
            sys.argv[1:] in [[], ["--test-expiry-warning"], ["--test-renewal-failure"]]
        )
        run(sys.argv[1][7:] if len(sys.argv) == 2 else None)
    except Exception as error:
        print(json.dumps({"status": "failed", "error_class": type(error).__name__}))
        raise SystemExit(1) from None
