"""Offline task-reference and persisted-deadline checks; grants no admission."""

from datetime import datetime, timedelta
from ipaddress import IPv6Address
import re
from urllib.parse import SplitResult, urlsplit


class Rejected(ValueError):
    """An untrusted reference or deadline failed its boundary check."""


def _literal(value: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 2048
        or any(ord(char) < 33 or ord(char) > 126 for char in value)
        or any(char in value for char in "%\\?#")
    ):
        raise Rejected("invalid reference input")


def _https(value: str) -> tuple[SplitResult, tuple[str, int]]:
    _literal(value)
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
        if (
            not value.startswith("https://")
            or parsed.scheme != "https"
            or not hostname
            or "@" in parsed.netloc
            or parsed.netloc.endswith(":")
            or (port is not None and not 1 <= port <= 65535)
        ):
            raise ValueError
        if parsed.netloc.startswith("["):
            IPv6Address(hostname)
            if re.fullmatch(r"\[[0-9A-Fa-f:.]+\](?::[0-9]+)?", parsed.netloc) is None:
                raise ValueError
        elif (
            re.fullmatch(
                r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::[0-9]+)?",
                parsed.netloc,
            )
            is None
        ):
            raise ValueError
    except ValueError:
        raise Rejected("invalid HTTPS authority") from None
    return parsed, (hostname.lower(), port if port is not None else 443)


def _identifier(value: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9_.-]+", value) is not None and bool(
        value.strip(".")
    )


def validate_reference(reference: str, origin: str, task_collection: str) -> str:
    """Return one literal task path under the caller's explicit collection."""
    endpoint, identity = _https(origin)
    if endpoint.path not in ("", "/"):
        raise Rejected("invalid origin path")
    _literal(task_collection)
    if (
        not task_collection.startswith("/redfish/v1/")
        or not task_collection.endswith("/")
        or not all(_identifier(part) for part in task_collection[1:-1].split("/"))
        or task_collection == "/redfish/v1/"
    ):
        raise Rejected("invalid task collection")
    _literal(reference)
    if reference.startswith("/") and not reference.startswith("//"):
        path = reference
    else:
        parsed, reference_identity = _https(reference)
        if reference_identity != identity:
            raise Rejected("task reference origin mismatch")
        path = parsed.path
    if not path.startswith(task_collection) or not _identifier(
        path[len(task_collection) :]
    ):
        raise Rejected("invalid task reference path")
    return path


def utc_timestamp(deadline_at: str) -> datetime:
    """Parse the strict persisted UTC timestamp syntax without checking expiry."""
    if (
        not isinstance(deadline_at, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-9]{2}:[0-9]{2}"
            r"(?:\.[0-9]+)?(?:Z|\+00:00)",
            deadline_at,
        )
        is None
    ):
        raise Rejected("invalid UTC deadline input")
    try:
        return datetime.fromisoformat(deadline_at.replace("Z", "+00:00"))
    except ValueError:
        raise Rejected("invalid UTC deadline input") from None


def remaining_seconds(deadline_at: str, now: datetime) -> float:
    """Check an existing absolute UTC deadline without creating or extending it."""
    deadline = utc_timestamp(deadline_at)
    if not isinstance(now, datetime) or now.utcoffset() != timedelta(0):
        raise Rejected("invalid UTC deadline input")
    remaining = (deadline - now).total_seconds()
    if remaining <= 0:
        raise Rejected("export deadline expired")
    return remaining
