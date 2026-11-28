"""Durable native-trunk custody and persistence adapter, not a live apply executor.

Callers supply fresh qualified evidence, a verified resident Runner, an already
open guarded save console, and the holder artifact transport. This module opens
no SSH sessions and has no command-line entry point. Coordination covers adopted
workstation clients; AAP and manual writers are outside its filesystem lock.
"""

import fcntl
import hashlib
import os
from pathlib import Path
import re
import sys
import time
import types

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ansible/network-jobs"))

RESIDENT_SHA256 = "26555267fe10a5bfb654fe8901c4e0432bcfae6beb5871ec0ffde3928614a465"
LEDGER_SHA256 = "6c1fc195a542d09adbcc55166094a6a997b738628df8a8f821e25fac82f610f0"
_ledger_path = ROOT / "ansible/network-jobs/port_exercise_ledger.py"
_ledger_raw = _ledger_path.read_bytes()
if hashlib.sha256(_ledger_raw).hexdigest() != LEDGER_SHA256:
    raise RuntimeError("ledger source drift")
storage = types.ModuleType("native_persistence_storage")
storage.__file__ = str(_ledger_path)
sys.modules[storage.__name__] = storage
exec(compile(_ledger_raw, str(_ledger_path), "exec"), storage.__dict__)
HOLD_SECONDS = 300
HOLD_LOG_CAP = 3 * 1024 * 1024 // 4
PHASES = (
    "remote_bound",
    "apply_accepted",
    "save_intent",
    "accepted",
    "clear_intent",
    "terminal",
)
BINDINGS = frozenset(
    (
        "source_sha256",
        "qualification_sha256",
        "restoration_sha256",
        "baseline_sha256",
        "expected_sha256",
        "environment_sha256",
        "recovery_sha256",
    )
)


def require(condition, message):
    if not condition:
        raise storage.Rejected(message)


def verified_resident():
    """Compile the pinned resident bytes; never call its unconditional cycle."""
    raw = (
        ROOT / "network/config-backup-preflight/native-trunk-resident.py"
    ).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == RESIDENT_SHA256, "resident source drift")
    require(
        hashlib.sha256(Path(storage.__file__).read_bytes()).hexdigest()
        == LEDGER_SHA256,
        "ledger source drift",
    )
    module = types.ModuleType("native_persistence_verified_resident")
    module.__file__ = str(
        ROOT / "network/config-backup-preflight/native-trunk-resident.py"
    )
    sys.modules[module.__name__] = module
    exec(compile(raw, module.__file__, "exec"), module.__dict__)
    module.verify_sources()
    return module


class Journal:
    """Use only a live canonical locked_exercise context, never its schema API."""

    def __init__(self, ledger):
        self.ledger = ledger
        require(
            ledger.pending == ledger.parent / "brocade-persistence-ledger/pending.json",
            "canonical pending required",
        )
        require(
            not os.get_inheritable(ledger.lock_fd), "ROOT lock must be non-inheritable"
        )
        ledger.guard()
        self.data = None
        self.records = []
        self.previous = None

    def begin(self, binding, admit):
        """Read-only admission precedes exclusive durable local custody."""
        checked = storage.hashes(binding, BINDINGS)
        admit()
        self.ledger.guard()
        require(not os.path.lexists(self.ledger.pending), "pending blocks operation")
        require(
            not list(self.ledger.runtime.glob("native-persistence-*.json")),
            "runtime already used",
        )
        initial = {
            "schema": 1,
            "operation": "native_trunk_persistence",
            "runtime": str(self.ledger.runtime),
            "binding": checked,
        }
        self.data = {
            **initial,
            "operation_id": storage.digest(storage.canonical(initial)),
        }
        self._write(self.ledger.pending, self.data)
        self.previous = storage.digest(self.ledger.files[self.ledger.pending][0])
        return self.data

    def load(self, binding):
        self.ledger.guard()
        data = self.ledger.remember(self.ledger.pending)
        require(
            set(data) == {"schema", "operation", "runtime", "binding", "operation_id"},
            "pending schema",
        )
        require(
            data["schema"] == 1
            and data["operation"] == "native_trunk_persistence"
            and data["runtime"] == str(self.ledger.runtime),
            "pending identity",
        )
        require(
            storage.hashes(data["binding"], BINDINGS)
            == storage.hashes(binding, BINDINGS),
            "pending binding",
        )
        initial = {k: v for k, v in data.items() if k != "operation_id"}
        require(
            data["operation_id"] == storage.digest(storage.canonical(initial)),
            "operation digest",
        )
        self.data = data
        self.previous = storage.digest(self.ledger.files[self.ledger.pending][0])
        paths = sorted(self.ledger.runtime.glob("native-persistence-*.json"))
        for index, path in enumerate(paths):
            require(
                index < len(PHASES) and path == self.path(PHASES[index]),
                "unexpected continuation record",
            )
            record = self.ledger.remember(path)
            require(
                set(record) == {"operation_id", "phase", "previous_sha256", "payload"},
                "record shape",
            )
            require(
                record["operation_id"] == data["operation_id"]
                and record["phase"] == PHASES[index]
                and record["previous_sha256"] == self.previous,
                "record chain",
            )
            self.records.append(record)
            self.previous = storage.digest(self.ledger.files[path][0])
        self.guard()
        return data

    def path(self, phase):
        return (
            self.ledger.runtime
            / f"native-persistence-{PHASES.index(phase):02d}-{phase}.json"
        )

    def guard(self):
        self.ledger.guard()
        require(self.data is not None, "no native custody")
        require(
            set(self.ledger.runtime.glob("native-persistence-*.json"))
            == {self.path(r["phase"]) for r in self.records},
            "extra or missing records",
        )

    def _write(self, path, data):
        try:
            storage.exclusive_write(path, storage.canonical(data))
            self.ledger.remember(path)
        except (OSError, storage.Rejected, KeyboardInterrupt) as error:
            self.ledger.failed = True
            raise storage.Uncertain("native journal durability uncertain") from error

    def append(self, phase, payload):
        self.guard()
        require(
            len(self.records) < len(PHASES) and PHASES[len(self.records)] == phase,
            "phase order forbids retry",
        )
        record = {
            "operation_id": self.data["operation_id"],
            "phase": phase,
            "previous_sha256": self.previous,
            "payload": payload,
        }
        self._write(self.path(phase), record)
        self.records.append(record)
        self.previous = storage.digest(self.ledger.files[self.path(phase)][0])
        return self.previous

    def payload(self, phase):
        return next((r["payload"] for r in self.records if r["phase"] == phase), None)

    def bind_remote(self, create_marker):
        self.guard()
        require(not self.records, "remote already bound")
        marker = create_marker(self.data["operation_id"], self.previous)
        validate_owner(marker)
        require(
            marker["operation_id"] == self.data["operation_id"]
            and marker["pending_sha256"] == self.previous,
            "remote circular binding",
        )
        self.append("remote_bound", marker)
        return marker

    def dispatch_guard(self, check_holder):
        self.guard()
        require(
            self.payload("remote_bound") is not None
            and self.payload("save_intent") is None,
            "dispatch custody phase",
        )
        check_holder(self.payload("remote_bound"))

    def abort_before_dispatch(self, prove_absence):
        """Only operation-specific remote absence plus no launched holder permits abort."""
        self.guard()
        require(not self.records, "bound operation cannot abort")
        proof = prove_absence(self.data["operation_id"])
        require(
            proof
            == {
                "operation_id": self.data["operation_id"],
                "marker_absent": True,
                "holder_never_launched": True,
                "configuration_dispatches": 0,
            },
            "pre-dispatch absence unproven",
        )
        self._clear()

    def _clear(self):
        self.guard()
        raw = self.ledger.files[self.ledger.pending][0]
        self.ledger.pending.unlink()
        try:
            storage.sync_directory(self.ledger.path)
        except (OSError, KeyboardInterrupt) as error:
            if not os.path.lexists(self.ledger.pending):
                storage.exclusive_write(self.ledger.pending, raw)
            self.ledger.failed = True
            raise storage.Uncertain("local clear durability uncertain") from error
        self.ledger.files.pop(self.ledger.pending)
        self.data = None

    def clear_last(self):
        require(
            self.payload("terminal") is not None
            and self.payload("clear_intent") is not None,
            "terminal cleanup required",
        )
        self._clear()


def validate_owner(owner):
    require(
        set(owner)
        == {
            "operation_id",
            "pending_sha256",
            "boot_id",
            "pid",
            "starttime",
            "marker_identity",
            "marker_sha256",
            "lock_identity",
        },
        "holder identity shape",
    )
    storage.hashes(
        {k: owner[k] for k in ("operation_id", "pending_sha256", "marker_sha256")},
        frozenset(("operation_id", "pending_sha256", "marker_sha256")),
    )
    require(
        type(owner["pid"]) is int
        and owner["pid"] > 0
        and type(owner["starttime"]) is int
        and owner["starttime"] > 0,
        "holder process identity",
    )
    require(
        type(owner["boot_id"]) is str and len(owner["boot_id"]) == 36,
        "holder boot identity",
    )
    for key in ("marker_identity", "lock_identity"):
        require(
            isinstance(owner[key], (tuple, list))
            and len(owner[key]) == 2
            and all(type(v) is int and v >= 0 for v in owner[key]),
            "holder inode identity",
        )


def holder_guard(owner, marker, lock, proc=Path("/proc")):
    """Run on the holder host immediately before intent and artifact actions."""
    validate_owner(owner)
    require(
        (proc / "sys/kernel/random/boot_id").read_text().strip() == owner["boot_id"],
        "holder reboot",
    )
    raw = (proc / str(owner["pid"]) / "stat").read_text()
    require(
        int(raw[raw.rfind(")") + 2 :].split()[19]) == owner["starttime"],
        "holder pid reuse",
    )
    body, identity = storage.read_file(marker)
    require(
        list(identity) == list(owner["marker_identity"])
        and storage.digest(body) == owner["marker_sha256"],
        "marker replaced",
    )
    info = lock.lstat()
    storage.private_file(info)
    require(
        list(storage.identity(info)) == list(owner["lock_identity"]), "lock replaced"
    )
    wanted = f"{os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}:{info.st_ino}"
    require(
        any(
            len(fields := row.split()) >= 8
            and fields[1:4] == ["FLOCK", "ADVISORY", "WRITE"]
            and fields[4] == str(owner["pid"])
            and fields[5] == wanted
            for row in (proc / "locks").read_text().splitlines()
        ),
        "holder lock unproven",
    )


def reattach(journal, remote_marker_present, try_lock, check_holder):
    """Fresh lock attempt decides live artifact protocol versus terminal adoption."""
    journal.guard()
    if not remote_marker_present:
        require(
            journal.payload("clear_intent") is not None,
            "volatile marker absence is uncertain",
        )
        return "cleanup-only"
    owner = journal.payload("remote_bound")
    require(owner is not None, "remote custody missing")
    if try_lock():
        return "terminal-adoption"
    check_holder(owner)
    return "live-artifacts"


def fresh_lock(lock):
    """Return an acquired non-inheritable FD, or None for a live holder."""
    fd = os.open(lock, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        storage.private_file(os.fstat(fd))
        require(
            storage.identity(lock.lstat()) == storage.identity(os.fstat(fd)),
            "lock path changed",
        )
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
        return fd
    except BaseException:
        os.close(fd)
        raise


def state_action(journal, running_sha256, startup_sha256):
    binding = journal.data["binding"]
    if (
        running_sha256 == binding["expected_sha256"]
        and startup_sha256 == binding["expected_sha256"]
    ):
        return (
            "fresh-acceptance"
            if journal.payload("save_intent") is not None
            else "external-writer-hold"
        )
    if (
        running_sha256 == binding["expected_sha256"]
        and startup_sha256 == binding["baseline_sha256"]
    ):
        return (
            "manual-targeted-recovery"
            if journal.payload("save_intent") is not None
            else "save-eligible"
        )
    return "manual-targeted-recovery"


def wait_save_completion(checkpoint, offset, deadline, qualified_lines):
    """Wait for FastIron's final flash completion on the guarded owned log.

    The caller captures offset before dispatch and keeps its unknown flag set
    until this returns. Checkpoint must enforce custody and the absolute deadline.
    This helper sends no input and never retries a save.
    """
    while True:
        require(time.monotonic() < deadline, "save completion deadline expired")
        raw = checkpoint(deadline)[offset:]
        # FastIron can print its early EXEC prompt directly before the flash row.
        raw = raw.replace(
            b"headwater#Flash Memory Write", b"headwater#\nFlash Memory Write"
        )
        lines = qualified_lines(raw)
        if lines and lines[-1] == "headwater#" and "Copy Done." in lines:
            require(
                len(lines) in (5, 6)
                and lines[:2] == ["write memory", "Write startup-config done."]
                and (len(lines) == 5 or lines[2] == "headwater#")
                and re.fullmatch(
                    r"Flash Memory Write \(8192 bytes per dot\) \.+", lines[-3]
                )
                is not None
                and lines[-2:] == ["Copy Done.", "headwater#"],
                "malformed save completion",
            )
            return
        time.sleep(0.1)


def save_once(journal, console, guard_same_console, save):
    """Fsync intent, then call save; callback must block through final flash EXEC.

    A dispatch acknowledgement or the early startup-config EXEC is insufficient.
    The callback keeps its serial outcome unknown on timeout or malformed output;
    no read-back or repeat write is allowed until completion is established.
    """
    journal.guard()
    require(
        journal.payload("apply_accepted") is not None
        and journal.payload("save_intent") is None,
        "save forbidden after intent",
    )
    evidence = guard_same_console(console, journal.payload("remote_bound"))
    journal.guard()
    require(
        evidence["running_sha256"] == journal.data["binding"]["expected_sha256"]
        and evidence["startup_sha256"] == journal.data["binding"]["baseline_sha256"],
        "fresh pre-save configuration",
    )
    require(
        evidence["source_sha256"] == journal.data["binding"]["source_sha256"],
        "current source drift",
    )
    require(
        evidence["holder_guarded"] is True
        and evidence["acceptance_complete"] is True
        and evidence["log_bytes"] < HOLD_LOG_CAP,
        "same console holder and acceptance guards",
    )
    journal.append("save_intent", evidence)
    save(console)


def accept_and_request_finalize(journal, fresh_acceptance):
    journal.guard()
    require(
        journal.payload("save_intent") is not None,
        "no intent cannot accept external save",
    )
    if journal.payload("accepted") is None:
        for _ in range(2):
            evidence = fresh_acceptance()
            journal.guard()
            require(
                state_action(
                    journal, evidence["running_sha256"], evidence["startup_sha256"]
                )
                == "fresh-acceptance"
                and evidence["acceptance_complete"] is True,
                "fresh full saved acceptance",
            )
        journal.append("accepted", evidence)
    accepted = storage.digest(journal.ledger.files[journal.path("accepted")][0])
    if journal.payload("clear_intent") is None:
        journal.append("clear_intent", {"accepted_sha256": accepted})
    require(
        journal.payload("clear_intent") == {"accepted_sha256": accepted},
        "clear intent acceptance binding",
    )
    clear = storage.digest(journal.ledger.files[journal.path("clear_intent")][0])
    return {
        "operation_id": journal.data["operation_id"],
        "previous_sha256": journal.payload("remote_bound")["pending_sha256"],
        "accepted_sha256": accepted,
        "clear_intent_sha256": clear,
    }


def holder_finalize(
    request,
    owner,
    previous_sha256,
    marker,
    lock,
    guard,
    logger_off,
    closure,
    write_terminal,
):
    """One holder artifact: close logger, guarded unlink, directory sync, terminal."""
    require(
        set(request)
        == {
            "operation_id",
            "previous_sha256",
            "accepted_sha256",
            "clear_intent_sha256",
        },
        "finalize artifact shape",
    )
    require(
        request["operation_id"] == owner["operation_id"]
        and request["previous_sha256"] == previous_sha256,
        "stale finalize artifact",
    )
    storage.hashes(
        {k: request[k] for k in ("accepted_sha256", "clear_intent_sha256")},
        frozenset(("accepted_sha256", "clear_intent_sha256")),
    )
    guard(owner, marker, lock)
    logger_off()
    require(closure() is True, "owned logger closure failed")
    guard(owner, marker, lock)
    marker.unlink()
    storage.sync_directory(marker.parent)
    terminal = {
        **request,
        "logger_closed": True,
        "marker_removed": True,
        "status": "finalized",
    }
    write_terminal(terminal)
    return terminal


def accept_terminal(journal, request, terminal):
    require(
        terminal
        == {
            **request,
            "logger_closed": True,
            "marker_removed": True,
            "status": "finalized",
        },
        "terminal finalize proof differs",
    )
    require(
        request["operation_id"] == journal.data["operation_id"]
        and request["accepted_sha256"]
        == storage.digest(journal.ledger.files[journal.path("accepted")][0])
        and request["clear_intent_sha256"]
        == storage.digest(journal.ledger.files[journal.path("clear_intent")][0]),
        "terminal local binding",
    )
    if journal.payload("terminal") is None:
        journal.append("terminal", terminal)
    else:
        require(journal.payload("terminal") == terminal, "durable terminal differs")
    journal.clear_last()


def enter_hold(runner, now):
    """Call only after qualified forward completion; never extend forward timing."""
    runner.hold_deadline = now + HOLD_SECONDS
    return runner.hold_deadline


def hold_tick(
    deadline,
    now,
    log_bytes,
    interrupted,
    logger_off,
    write_terminal,
    operation_id,
    previous_sha256,
):
    if interrupted or now >= deadline or log_bytes >= HOLD_LOG_CAP:
        logger_off()
        write_terminal(
            {
                "operation_id": operation_id,
                "previous_sha256": previous_sha256,
                "status": "expired",
                "pending_retained": True,
                "automatic_inverse": False,
            }
        )
        return False
    return True


def cleanup_after_remote_absence(journal, prove_absence):
    """After durable clear intent, remote absence permits cleanup only."""
    journal.guard()
    require(journal.payload("clear_intent") is not None, "no local clear intent")
    proof = prove_absence()
    clear = storage.digest(journal.ledger.files[journal.path("clear_intent")][0])
    require(
        proof
        == {
            "operation_id": journal.data["operation_id"],
            "clear_intent_sha256": clear,
            "marker_absent": True,
            "logger_closed": True,
        },
        "bound remote absence closure unproven",
    )
    if journal.payload("terminal") is None:
        journal.append("terminal", {**proof, "status": "cleanup-only"})
    journal.clear_last()
