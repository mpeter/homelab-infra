"""Private offline export custody, coordinated only on the same host and root.

The caller accepts the preexisting private parent. This journal neither submits
nor polls, reconciles, clears or admits a controller operation.
"""

from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Iterator

from export_reference import (
    Rejected,
    remaining_seconds,
    utc_timestamp,
    validate_reference,
)

LIMIT = 16384
BINDING_KEYS = frozenset(
    ("contract_sha256", "image_sha256", "endpoint_identity_sha256")
)
_CHECKOUT = Path(__file__).resolve().parents[2]


class Uncertain(Rejected):
    """A custody failure requires inspection before further progress."""


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _directory(path: Path) -> tuple[int, int]:
    try:
        if not path.is_absolute() or path.resolve(strict=True) != path:
            raise Rejected("noncanonical journal directory")
        info = path.lstat()
    except (OSError, RuntimeError):
        raise Rejected("invalid journal directory") from None
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise Rejected("unsafe journal directory")
    return _identity(info)


def _file(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o600
        or info.st_nlink != 1
    ):
        raise Rejected("unsafe journal file")


def _canonical(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data: dict[str, object] = {}
    for key, value in pairs:
        if key in data:
            raise Rejected("duplicate journal key")
        data[key] = value
    return data


def _decode(raw: bytes) -> dict[str, object]:
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(data, dict) or _canonical(data) != raw:
            raise Rejected("noncanonical journal record")
        return data
    except (ValueError, UnicodeError, RecursionError):
        raise Rejected("invalid journal record") from None


def _binding(value: object) -> dict[str, str]:
    if (
        not isinstance(value, dict)
        or set(value) != BINDING_KEYS
        or not all(
            isinstance(item, str) and re.fullmatch(r"[0-9a-f]{64}", item)
            for item in value.values()
        )
    ):
        raise Rejected("invalid journal binding")
    return {key: _text(value, key) for key in BINDING_KEYS}


def _text(data: dict[str, object], key: str) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise Rejected("invalid journal text")
    return value


class ExportJournal:
    def __init__(
        self,
        parent: Path,
        path: Path,
        directory_fd: int,
        lock_fd: int,
        binding: dict[str, str],
        directories: dict[Path, tuple[int, int]],
    ):
        self._parent = parent
        self._path = path
        self._directory_fd = directory_fd
        self._lock_fd = lock_fd
        self._binding = binding
        self._directories = directories
        self._lock_identity = _identity(os.fstat(lock_fd))
        self._files: dict[str, tuple[bytes, tuple[int, int]]] = {}
        self._intent: dict[str, object] | None = None
        self._job: dict[str, object] | None = None
        self._failed = False
        self._closed = False

    def _read(self, name: str, *, sync: bool = False) -> tuple[bytes, tuple[int, int]]:
        fd = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self._directory_fd
        )
        try:
            info = os.fstat(fd)
            _file(info)
            if not 0 < info.st_size <= LIMIT:
                raise Rejected("invalid journal size")
            raw = os.read(fd, LIMIT + 1)
            current = os.stat(name, dir_fd=self._directory_fd, follow_symlinks=False)
            if len(raw) != info.st_size or _identity(current) != _identity(info):
                raise Rejected("journal changed while reading")
            if sync:
                os.fsync(fd)
            return raw, _identity(info)
        finally:
            os.close(fd)

    def _guard(self) -> None:
        if self._closed:
            raise Rejected("journal context closed")
        if self._failed:
            raise Uncertain("journal context uncertain")
        try:
            for path, expected in self._directories.items():
                if _directory(path) != expected:
                    raise Rejected("journal directory replaced")
            if _identity(os.fstat(self._directory_fd)) != self._directories[self._path]:
                raise Rejected("held journal directory replaced")
            held = os.fstat(self._lock_fd)
            located = os.stat("lock", dir_fd=self._directory_fd, follow_symlinks=False)
            _file(held)
            _file(located)
            if (
                _identity(held) != self._lock_identity
                or _identity(located) != self._lock_identity
            ):
                raise Rejected("journal lock replaced")
            if set(os.listdir(self._directory_fd)) != {"lock", *self._files}:
                raise Rejected("unexpected journal files")
            for name, expected_file in self._files.items():
                if self._read(name) != expected_file:
                    raise Rejected("journal record changed")
        except (OSError, Rejected):
            self._failed = True
            raise Uncertain("journal custody changed") from None

    def _load(self) -> None:
        entries = set(os.listdir(self._directory_fd))
        if not entries <= {"lock", "intent.json", "job.json"}:
            raise Rejected("unexpected journal files")
        for name in ("intent.json", "job.json"):
            if name in entries:
                self._files[name] = self._read(name, sync=True)
        if "job.json" in self._files and "intent.json" not in self._files:
            raise Rejected("job without intent")
        if "intent.json" in self._files:
            data = _decode(self._files["intent.json"][0])
            fields = {
                "schema",
                "state",
                "binding",
                "origin",
                "task_collection",
                "deadline_at",
                "started_at",
                "operation_id",
            }
            if (
                set(data) != fields
                or type(data["schema"]) is not int
                or data["schema"] != 1
            ):
                raise Rejected("invalid intent schema")
            if (
                data["state"] != "submission_unknown"
                or _binding(data["binding"]) != self._binding
            ):
                raise Rejected("intent binding mismatch")
            if not all(
                isinstance(data[key], str) for key in fields - {"schema", "binding"}
            ):
                raise Rejected("invalid intent values")
            collection = _text(data, "task_collection")
            validate_reference(
                collection + "validation", _text(data, "origin"), collection
            )
            started = utc_timestamp(_text(data, "started_at"))
            deadline = utc_timestamp(_text(data, "deadline_at"))
            if deadline <= started:
                raise Rejected("invalid intent chronology")
            initial = {
                key: value for key, value in data.items() if key != "operation_id"
            }
            if data["operation_id"] != hashlib.sha256(_canonical(initial)).hexdigest():
                raise Rejected("intent identity mismatch")
            self._intent = data
        if "job.json" in self._files:
            data = _decode(self._files["job.json"][0])
            if (
                set(data) != {"schema", "state", "operation_id", "reference"}
                or type(data["schema"]) is not int
                or data["schema"] != 1
                or data["state"] != "job_recorded"
                or self._intent is None
                or data["operation_id"] != self._intent["operation_id"]
                or not isinstance(data["reference"], str)
            ):
                raise Rejected("invalid job schema")
            normalized = validate_reference(
                _text(data, "reference"),
                _text(self._intent, "origin"),
                _text(self._intent, "task_collection"),
            )
            if normalized != data["reference"]:
                raise Rejected("noncanonical job reference")
            self._job = data
        os.fsync(self._directory_fd)
        self._guard()

    def _write(self, name: str, data: dict[str, object]) -> None:
        raw = _canonical(data)
        if len(raw) > LIMIT:
            raise Rejected("journal size limit")
        try:
            fd = os.open(
                name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=self._directory_fd,
            )
            try:
                info = os.fstat(fd)
                _file(info)
                created_identity = _identity(info)
                if os.write(fd, raw) != len(raw):
                    raise Uncertain("short journal write")
                os.fsync(fd)
            finally:
                os.close(fd)
            os.fsync(self._directory_fd)
            self._files[name] = self._read(name)
            if self._files[name] != (raw, created_identity):
                raise Uncertain("journal write changed")
            self._guard()
        except (OSError, Rejected, KeyboardInterrupt):
            self._failed = True
            raise Uncertain("journal durability uncertain") from None

    @property
    def state(self) -> str:
        self._guard()
        return (
            "job_recorded"
            if self._job is not None
            else ("submission_unknown" if self._intent is not None else "empty")
        )

    def begin(
        self, origin: str, task_collection: str, deadline_at: str, now: datetime
    ) -> str:
        self._guard()
        if self._intent is not None:
            raise Rejected("existing export intent")
        if not isinstance(task_collection, str):
            raise Rejected("invalid task collection")
        validate_reference(task_collection + "validation", origin, task_collection)
        remaining_seconds(deadline_at, now)
        data: dict[str, object] = {
            "schema": 1,
            "state": "submission_unknown",
            "binding": self._binding,
            "origin": origin,
            "task_collection": task_collection,
            "deadline_at": deadline_at,
            "started_at": now.isoformat(),
        }
        operation_id = hashlib.sha256(_canonical(data)).hexdigest()
        data["operation_id"] = operation_id
        self._write("intent.json", data)
        self._intent = data
        return operation_id

    def record_job(self, reference: str) -> None:
        self._guard()
        if self._intent is None or self._job is not None:
            raise Rejected("job record order")
        normalized = validate_reference(
            reference,
            _text(self._intent, "origin"),
            _text(self._intent, "task_collection"),
        )
        data: dict[str, object] = {
            "schema": 1,
            "state": "job_recorded",
            "operation_id": self._intent["operation_id"],
            "reference": normalized,
        }
        self._write("job.json", data)
        self._job = data

    def remaining(self, now: datetime) -> float:
        self._guard()
        if self._intent is None:
            raise Rejected("missing export intent")
        return remaining_seconds(_text(self._intent, "deadline_at"), now)


@contextmanager
def locked_journal(parent: Path, binding: dict[str, str]) -> Iterator[ExportJournal]:
    """Lock only the caller's accepted canonical root on this host."""
    checked = _binding(binding)
    if not isinstance(parent, Path) or parent.is_relative_to(_CHECKOUT):
        raise Rejected("invalid journal parent")
    directory_fd = lock_fd = parent_fd = -1
    journal = None
    try:
        parent_identity = _directory(parent)
        parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        if _identity(os.fstat(parent_fd)) != parent_identity:
            raise Rejected("journal parent replaced")
        try:
            os.mkdir("idrac-export-journal", 0o700, dir_fd=parent_fd)
        except FileExistsError:
            pass
        os.fsync(parent_fd)
        path = parent / "idrac-export-journal"
        directory_identity = _directory(path)
        directory_fd = os.open(
            "idrac-export-journal",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=parent_fd,
        )
        if _identity(os.fstat(directory_fd)) != directory_identity:
            raise Rejected("journal directory replaced")
        lock_fd = os.open(
            "lock",
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
            0o600,
            dir_fd=directory_fd,
        )
        _file(os.fstat(lock_fd))
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.fsync(lock_fd)
        os.fsync(directory_fd)
        journal = ExportJournal(
            parent,
            path,
            directory_fd,
            lock_fd,
            checked,
            {parent: parent_identity, path: directory_identity},
        )
        journal._load()
        yield journal
    except OSError:
        raise Uncertain("journal unavailable") from None
    finally:
        if journal is not None:
            journal._closed = True
        for fd in (lock_fd, directory_fd, parent_fd):
            if fd >= 0:
                os.close(fd)
