#!/usr/bin/env python3
"""Guard one reviewed audit-account save or restore the recorded original state."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import NoReturn
from zoneinfo import ZoneInfo

LIMIT = 10 * 1024 * 1024


def load(name: str):
    spec = spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise RuntimeError("required validator unavailable")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bootstrap = load("bootstrap-identity")
capture = load("capture")
launcher = load("run-audit")


class Rejected(Exception):
    """A gate failed without exposing transport responses or credentials."""


class Uncertain(Rejected):
    """A write was attempted and its outcome requires independent readback."""


def read_bytes(path: Path) -> bytes:
    launcher.private_path(path)
    script_source = Path(__file__).resolve()
    checkout = next(
        (parent.parent for parent in script_source.parents if parent.name == "ansible"),
        script_source.parent,
    )
    if path.is_relative_to(checkout):
        raise Rejected("evidence inside checkout")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as source:
        info = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or not 0 < info.st_size <= LIMIT
        ):
            raise Rejected("evidence file")
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise Rejected("evidence size")
    return raw


def read_json(path: Path) -> object:
    return json.loads(read_bytes(path), object_pairs_hook=bootstrap.credential_object)


def canonical_hash(lines: tuple[str, ...]) -> str:
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def admission(env, recovery: bool = False, now=None) -> None:
    if (
        env.get("BROCADE_BOOTSTRAP_ADMITTED") != "yes"
        or env.get("BROCADE_ROOT_RESCUE_VERIFIED") != "yes"
        or re.fullmatch(
            r"[0-9a-f]{64}", env.get("BROCADE_BOOTSTRAP_BASELINE_SHA256", "")
        )
        is None
    ):
        raise Rejected("write admission prerequisites")
    local = (now or datetime.now(ZoneInfo("America/New_York"))).astimezone(
        ZoneInfo("America/New_York")
    )
    if not (local.hour >= 23 or local.hour < (4 if recovery else 3)):
        raise Rejected("outside write admission window")


def source_hashes() -> dict[str, str]:
    return {
        name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
        for name in (
            "persist-identity.py",
            "bootstrap-identity.py",
            "capture.py",
            "run-audit.py",
        )
    }


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_receipt(path: Path, payload) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write((json.dumps(payload, sort_keys=True) + "\n").encode())
        output.flush()
        os.fsync(output.fileno())
    sync_directory(path.parent)
    sync_directory(path.parent.parent)


class Ledger:
    def __init__(self, path: Path, runtime: Path):
        self.path = path
        self.runtime = runtime
        self.pending = path / "pending.json"
        self.data: dict | None = None
        self.identity: tuple[int, int] | None = None

    def exists(self) -> bool:
        return self.pending.exists() or self.pending.is_symlink()

    def validate(self, digests) -> dict:
        data = read_json(self.pending)
        required = {
            "schema",
            "host",
            "fingerprint",
            "baseline_sha256",
            "expected_sha256",
            "source_sha256",
            "runtime",
            "mode",
            "created_at",
        }
        if isinstance(data, dict) and data.get("mode") == "persist":
            required.add("audit_capture_sha256")
        if (
            not isinstance(data, dict)
            or set(data) != required
            or type(data["schema"]) is not int
            or data["schema"] != 1
        ):
            raise Rejected("pending ledger shape")
        if (
            data["host"] != bootstrap.HOST
            or data["fingerprint"] != bootstrap.FINGERPRINT
            or data["baseline_sha256"] != digests["baseline_sha256"]
            or data["expected_sha256"] != digests["expected_sha256"]
            or data["mode"] not in ("persist", "rollback-persisted")
        ):
            raise Rejected("pending ledger binding")
        sources = data["source_sha256"]
        if (
            not isinstance(sources, dict)
            or set(sources) != set(source_hashes())
            or not all(
                isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
                for value in sources.values()
            )
        ):
            raise Rejected("pending source provenance")
        if data["mode"] == "persist" and (
            not isinstance(data["audit_capture_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", data["audit_capture_sha256"]) is None
        ):
            raise Rejected("pending capture provenance")
        runtime = data["runtime"]
        if (
            not isinstance(runtime, str)
            or not Path(runtime).is_absolute()
            or ".." in Path(runtime).parts
            or any(ord(char) < 32 for char in runtime)
        ):
            raise Rejected("pending runtime provenance")
        if not isinstance(data["created_at"], str):
            raise Rejected("pending timestamp")
        stamp = datetime.fromisoformat(data["created_at"])
        if stamp.tzinfo is None or stamp.utcoffset() != timezone.utc.utcoffset(stamp):
            raise Rejected("pending timestamp timezone")
        if self.pending.stat().st_nlink != 1:
            raise Rejected("pending ledger hardlink")
        return data

    def load(self, digests) -> None:
        try:
            self.data = self.validate(digests)
            info = self.pending.stat()
            self.identity = (info.st_dev, info.st_ino)
        except (Exception, KeyboardInterrupt) as error:
            raise Uncertain("pending ledger requires operator recovery") from error

    def begin(self, mode: str, digests) -> None:
        if self.data is not None:
            if self.validate(digests) != self.data:
                raise Uncertain("pending ledger changed")
            info = self.pending.stat()
            if (info.st_dev, info.st_ino) != self.identity:
                raise Uncertain("pending ledger inode changed")
            return
        data = {
            "schema": 1,
            "host": bootstrap.HOST,
            "fingerprint": bootstrap.FINGERPRINT,
            "source_sha256": source_hashes(),
            "runtime": str(self.runtime),
            "mode": mode,
            "created_at": datetime.now(timezone.utc).isoformat(),
            **digests,
        }
        fd = os.open(
            self.pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(fd, "wb") as output:
            output.write((json.dumps(data, sort_keys=True) + "\n").encode())
            output.flush()
            os.fsync(output.fileno())
            info = os.fstat(output.fileno())
            self.identity = (info.st_dev, info.st_ino)
        sync_directory(self.path)
        self.data = data

    def finish(self, digests) -> None:
        if self.data is None:
            return
        if self.validate(digests) != self.data:
            raise Uncertain("pending ledger changed before cleanup")
        info = self.pending.stat()
        if (info.st_dev, info.st_ino) != self.identity:
            raise Uncertain("pending ledger inode changed")
        self.pending.unlink()
        try:
            sync_directory(self.path)
        except OSError:
            # Preserve a blocking record if deletion durability cannot be established.
            fd = os.open(
                self.pending,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
            )
            with os.fdopen(fd, "wb") as output:
                output.write((json.dumps(self.data, sort_keys=True) + "\n").encode())
                output.flush()
                os.fsync(output.fileno())
            raise


@contextmanager
def locked_ledger(env, runtime: Path):
    parent = Path(env.get("BROCADE_RUNTIME_PRIVATE", ""))
    launcher.private_path(parent, directory=True)
    launcher.private_path(runtime, directory=True)
    source = Path(__file__).resolve()
    checkout = next(
        (p.parent for p in source.parents if p.name == "ansible"), source.parent
    )
    if parent.is_relative_to(checkout):
        raise Rejected("stable private parent inside checkout")
    if runtime.parent != parent:
        raise Rejected("runtime outside stable private parent")
    path = parent / "brocade-persistence-ledger"
    if not path.exists() and not path.is_symlink():
        path.mkdir(mode=0o700)
        sync_directory(parent)
    launcher.private_path(path, directory=True)
    lock = path / "lock"
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
        ):
            raise Rejected("unsafe ledger lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Rejected("another persistence workflow holds the lock") from error
        yield Ledger(path, runtime)
    finally:
        os.close(fd)


def persist(pin, runtime, env, payload) -> None:
    admission(env)
    with locked_ledger(env, runtime) as ledger:
        if ledger.exists():
            raise Uncertain("pending ledger blocks new persistence")
        persist_locked(pin, runtime, env, payload, ledger)


def rollback_persisted(pin, runtime, env, payload) -> None:
    admission(env, recovery=True)
    with locked_ledger(env, runtime) as ledger:
        rollback_locked(pin, runtime, env, payload, ledger)


def verify_persisted(pin, runtime, env, payload) -> None:
    """Accept an existing pending save through fresh reads without another write."""
    admission(env, recovery=True)
    with locked_ledger(env, runtime) as ledger:
        if not ledger.exists():
            raise Rejected("no pending persistence to verify")
        try:
            _, before, expected, digests = evidence(env, persistence=True)
            ledger.load(digests)
            if ledger.data is None or ledger.data["mode"] != "persist":
                raise Uncertain("pending operation is not persistence")
            if ledger.data["audit_capture_sha256"] != digests["audit_capture_sha256"]:
                raise Uncertain("pending capture provenance mismatch")
            origin = Path(ledger.data["runtime"])
            if origin.parent != Path(env.get("BROCADE_RUNTIME_PRIVATE", "")):
                raise Uncertain("pending origin is outside the stable private parent")
            launcher.private_path(origin, directory=True)
            attempt = read_json(origin / "save-attempt.json")
            if attempt != {"command": "write memory", **digests}:
                raise Uncertain("pending origin save attempt mismatch")
            with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                exact(console, expected, expected)
            with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                exact(console, expected, expected)
                root_control(console)
            with bootstrap.session(
                pin, runtime, user=bootstrap.USER, payload=payload
            ) as (console, _):
                exact(console, expected, expected, audit=True)
                console.deny_configuration(root_control=True)
            with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                exact(console, expected, expected)
            admission(env, recovery=True)
            durable_receipt(
                runtime / "verified-persistence.json",
                {
                    "verified": True,
                    "persisted": True,
                    "read_only_acceptance": True,
                    "state_based_acceptance": True,
                    "save_command_reissued": False,
                    "save_acknowledgement_checked": False,
                    "state_verified_at": datetime.now(timezone.utc).isoformat(),
                    "pending": ledger.data,
                    "source_sha256": source_hashes(),
                    **digests,
                },
            )
            ledger.finish(digests)
        except BaseException as error:
            raise Uncertain("pending persistence verification failed") from error


def state_file(path: Path) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    data = read_json(path)
    if (
        not isinstance(data, dict)
        or set(data) != {"host", "version", "running", "startup"}
        or data["host"] != bootstrap.HOST
        or not isinstance(data["version"], str)
    ):
        raise Rejected("state evidence shape")
    states = []
    for key in ("running", "startup"):
        lines = data[key]
        if not isinstance(lines, list) or not all(
            isinstance(line, str) and "\n" not in line and "\r" not in line
            for line in lines
        ):
            raise Rejected("state evidence configuration")
        canonical = bootstrap.configuration("\n".join(lines))
        if list(canonical) != lines:
            raise Rejected("noncanonical state evidence")
        states.append(canonical)
    capture.validate([data["version"], *("\n".join(lines) for lines in states)])
    return data["version"], states[0], states[1]


def evidence(env: dict[str, str], *, persistence: bool):
    version, before, startup = state_file(
        Path(env.get("BROCADE_BOOTSTRAP_BASELINE", ""))
    )
    bootstrap.baseline(version, "\n".join(before), "\n".join(startup))
    bootstrap.recovered_baseline(before, env)
    _, expected, original_startup = state_file(
        Path(env.get("BROCADE_PERSIST_EXPECTED", ""))
    )
    if original_startup != before:
        raise Rejected("expected startup differs from original")
    bootstrap.account_delta(before, expected)
    digests = {
        "baseline_sha256": canonical_hash(before),
        "expected_sha256": canonical_hash(expected),
    }
    if persistence:
        raw = read_bytes(Path(env.get("BROCADE_PERSIST_AUDIT_CAPTURE", "")))
        data = json.loads(raw, object_pairs_hook=bootstrap.credential_object)
        digests["audit_capture_sha256"] = hashlib.sha256(raw).hexdigest()
        if not isinstance(data, list) or len(data) != len(capture.COMMANDS):
            raise Rejected("audit evidence shape")
        responses = []
        for item, command in zip(data, capture.COMMANDS, strict=True):
            if (
                not isinstance(item, dict)
                or set(item) != {"command", "stdout"}
                or item["command"] != command
                or not isinstance(item["stdout"], str)
            ):
                raise Rejected("audit evidence command")
            responses.append(item["stdout"])
        capture.validate(responses)
        normalized = [
            bootstrap.cleaned(capture.consumed_pagers(raw)) for raw in responses
        ]
        if (
            bootstrap.configuration(normalized[1]) != expected
            or bootstrap.configuration(normalized[2]) != before
        ):
            raise Rejected("audit evidence state mismatch")
    return version, before, expected, digests


def credentials(persistence: bool) -> dict[str, str]:
    raw = sys.stdin.read(8193)
    if len(raw) > 8192:
        raise Rejected("credential size")
    payload = json.loads(raw, object_pairs_hook=bootstrap.credential_object)
    required = {"root_password", "audit_password"} if persistence else {"root_password"}
    if not isinstance(payload, dict) or set(payload) != required:
        raise Rejected("credential shape")
    root = payload["root_password"]
    if (
        not isinstance(root, str)
        or not root
        or len(root) > 256
        or any(ord(char) < 32 or ord(char) > 126 for char in root)
    ):
        raise Rejected("root credential")
    if persistence and (
        not isinstance(payload["audit_password"], str)
        or not re.fullmatch(r"[A-Za-z0-9]{32,48}", payload["audit_password"])
    ):
        raise Rejected("audit credential")
    return payload


def inspect(console, *, audit: bool = False):
    # Persistence requires enable mode for every response, including audit reads.
    responses = bootstrap.inspect(console, audit=False)
    capture.validate(responses)
    return bootstrap.configuration(responses[1]), bootstrap.configuration(responses[2])


def exact(console, running, startup, *, audit: bool = False) -> None:
    if inspect(console, audit=audit) != (running, startup):
        raise Rejected("fresh configuration mismatch")


def root_control(console) -> None:
    """Prove this root session can enter configuration without changing settings."""
    console.channel.sendall(bootstrap.CONFIGURE + "\r")
    response = console.read(bootstrap.ANY_PROMPT)
    lines = response.strip().splitlines()
    if not lines or bootstrap.CONFIG_PROMPT.fullmatch(lines[-1]) is None:
        raise Rejected("root configuration control unproven")
    try:
        if lines[0] != bootstrap.CONFIGURE or bootstrap.ERROR.search(response):
            raise Rejected("root configuration boundary")
    finally:
        console.channel.sendall("exit\r")
        exited = console.read(bootstrap.PROMPT)
        lines = exited.strip().splitlines()
        prompt = bootstrap.PROMPT.fullmatch(lines[-1]) if lines else None
        if not lines or lines[0] != "exit" or prompt is None or prompt.group(1) != "#":
            raise Rejected("root configuration exit unproven")


def save(console) -> None:
    """Send the sole save command once and require its echo and root boundary."""
    console.channel.sendall("write memory\r")
    response = console.read(bootstrap.PROMPT)
    lines = response.strip().splitlines()
    prompt = bootstrap.PROMPT.fullmatch(lines[-1]) if lines else None
    if (
        not lines
        or lines[0] != "write memory"
        or prompt is None
        or prompt.group(1) != "#"
        or bootstrap.ERROR.search(response)
        or bootstrap.DENIED.search(response)
        or re.search(r"\b(?:failed|failure|unable|unsuccessful)\b", response, re.I)
    ):
        raise Rejected("save command boundary")


def remove_account(console, env) -> None:
    command = f"no username {bootstrap.USER}"
    console.channel.sendall(bootstrap.CONFIGURE + "\r")
    entered = console.read(bootstrap.ANY_PROMPT)
    lines = entered.strip().splitlines()
    if not lines or bootstrap.CONFIG_PROMPT.fullmatch(lines[-1]) is None:
        raise Rejected("removal configuration entry unproven")
    try:
        if lines[0] != bootstrap.CONFIGURE or bootstrap.ERROR.search(entered):
            raise Rejected("removal configuration boundary")
        admission(env, recovery=True)
        console.channel.sendall(command + "\r")
        response = console.read(bootstrap.ANY_PROMPT)
        lines = response.strip().splitlines()
        if (
            not lines
            or lines[0] != command
            or bootstrap.CONFIG_PROMPT.fullmatch(lines[-1]) is None
            or bootstrap.ERROR.search(response)
            or bootstrap.DENIED.search(response)
        ):
            raise Rejected("removal command boundary")
    finally:
        console.channel.sendall("exit\r")
        response = console.read(bootstrap.PROMPT)
        lines = response.strip().splitlines()
        prompt = bootstrap.PROMPT.fullmatch(lines[-1]) if lines else None
        if not lines or lines[0] != "exit" or prompt is None or prompt.group(1) != "#":
            raise Rejected("removal configuration exit unproven")


def uncertain_readback(pin, runtime, payload, before, expected, digests) -> None:
    state = "unreadable"
    try:
        with bootstrap.session(pin, runtime, payload=payload) as (console, _):
            running, startup = inspect(console)
        if running in (before, expected) and startup in (before, expected):
            state = "/".join(
                "original" if value == before else "expected"
                for value in (running, startup)
            )
        else:
            state = "unrelated"
    except (Exception, KeyboardInterrupt):
        state = "unreadable"
    try:
        bootstrap.private_json(
            runtime / "uncertain-readback.json",
            {
                "verified": False,
                "outcome_uncertain": True,
                "observed_state": state,
                **digests,
            },
        )
    except (OSError, ValueError, TypeError) as error:
        raise Uncertain("uncertain outcome receipt unavailable") from error


def persist_locked(
    pin: Path, runtime: Path, env: dict[str, str], payload: dict[str, str], ledger
) -> None:
    admission(env)
    version, before, expected, digests = evidence(env, persistence=True)
    bootstrap.private_json(
        runtime / "expected.json",
        {
            "host": bootstrap.HOST,
            "version": version,
            "running": expected,
            "startup": before,
        },
    )
    with bootstrap.session(pin, runtime, payload=payload) as (console, _):
        exact(console, expected, before)
        root_control(console)
    with bootstrap.session(pin, runtime, user=bootstrap.USER, payload=payload) as (
        console,
        _,
    ):
        exact(console, expected, before, audit=True)
        console.deny_configuration(root_control=True)
    attempted = False
    try:
        with bootstrap.session(pin, runtime, payload=payload) as (console, _):
            exact(console, expected, before)
            bootstrap.private_json(
                runtime / "save-attempt.json", {"command": "write memory", **digests}
            )
            ledger.begin("persist", digests)
            admission(env)
            attempted = True
            save(console)
        for _ in range(2):
            with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                exact(console, expected, expected)
        with bootstrap.session(pin, runtime, user=bootstrap.USER, payload=payload) as (
            console,
            _,
        ):
            exact(console, expected, expected, audit=True)
            console.deny_configuration(root_control=True)
        durable_receipt(
            runtime / "persistence.json",
            {
                "verified": True,
                "persisted": True,
                "pending": ledger.data,
                "source_sha256": source_hashes(),
                **digests,
            },
        )
        ledger.finish(digests)
    except BaseException as error:
        if attempted:
            try:
                uncertain_readback(pin, runtime, payload, before, expected, digests)
            except (Exception, KeyboardInterrupt):
                pass
            raise Uncertain("persistence outcome requires guarded readback") from error
        raise


def rollback_locked(
    pin: Path, runtime: Path, env: dict[str, str], payload: dict[str, str], ledger
) -> None:
    admission(env, recovery=True)
    try:
        _, before, expected, digests = evidence(env, persistence=False)
    except (Exception, KeyboardInterrupt) as error:
        if ledger.exists():
            raise Uncertain("pending recovery evidence unavailable") from error
        raise
    reconciled = None
    if ledger.exists():
        ledger.load(digests)
        try:
            observations = []
            for _ in range(2):
                with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                    pair = inspect(console)
                if any(state not in (before, expected) for state in pair):
                    raise Uncertain("pending recovery observed unrelated state")
                observations.append(pair)
            if observations[0] != observations[1]:
                raise Uncertain("pending recovery state is not stable")
            reconciled = observations[0]
            bootstrap.private_json(
                runtime / "pending-reconciliation.json",
                {
                    "stable": True,
                    "pending": ledger.data,
                    "observed_sha256": [canonical_hash(state) for state in reconciled],
                    "current_source_sha256": source_hashes(),
                    **digests,
                },
            )
        except (Exception, KeyboardInterrupt) as error:
            raise Uncertain("pending recovery reconciliation failed") from error
    attempted = False
    saved = False
    try:
        with bootstrap.session(pin, runtime, payload=payload) as (console, _):
            running, startup = inspect(console)
            if reconciled is not None and (running, startup) != reconciled:
                raise Uncertain("reconciled recovery state changed")
            if running not in (before, expected) or startup not in (before, expected):
                raise Rejected("rollback unrelated configuration")
            if running == expected:
                exact(console, running, startup)
                bootstrap.private_json(
                    runtime / "remove-attempt.json",
                    {"command": f"no username {bootstrap.USER}", **digests},
                )
                ledger.begin("rollback-persisted", digests)
                admission(env, recovery=True)
                attempted = True
                remove_account(console, env)
                exact(console, before, startup)
        with bootstrap.session(pin, runtime, payload=payload) as (console, _):
            exact(console, before, startup)
            if startup != before:
                bootstrap.private_json(
                    runtime / "save-attempt.json",
                    {"command": "write memory", **digests},
                )
                ledger.begin("rollback-persisted", digests)
                admission(env, recovery=True)
                attempted = True
                save(console)
                saved = True
        for _ in range(2):
            with bootstrap.session(pin, runtime, payload=payload) as (console, _):
                exact(console, before, before)
        durable_receipt(
            runtime / "persisted-rollback.json",
            {
                "verified": True,
                "original_restored": True,
                "save_performed": saved,
                "pending": ledger.data,
                "source_sha256": source_hashes(),
                **digests,
            },
        )
        ledger.finish(digests)
    except BaseException as error:
        if attempted or ledger.data is not None:
            try:
                uncertain_readback(pin, runtime, payload, before, expected, digests)
            except (Exception, KeyboardInterrupt):
                pass
            raise Uncertain("rollback outcome requires guarded readback") from error
        raise


class PrivateParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Rejected("CLI arguments")


def main() -> int:
    parser = PrivateParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--persist", action="store_true")
    modes.add_argument("--rollback-persisted", action="store_true")
    modes.add_argument("--verify-persisted", action="store_true")
    runtime = None
    try:
        args = parser.parse_args()
        admission(os.environ, recovery=not args.persist)
        payload = credentials(args.persist or args.verify_persisted)
        pin, runtime = bootstrap.paths(os.environ)
        action = (
            persist
            if args.persist
            else verify_persisted
            if args.verify_persisted
            else rollback_persisted
        )
        action(pin, runtime, dict(os.environ), payload)
    except (Exception, KeyboardInterrupt) as error:
        uncertain = isinstance(error, Uncertain)
        if runtime is not None:
            try:
                bootstrap.private_json(
                    runtime / "persistence-failure.json",
                    {
                        "verified": False,
                        "outcome_uncertain": uncertain,
                        "exception_type": type(error).__name__,
                    },
                )
            except (OSError, ValueError, TypeError):
                pass
        status = (
            "outcome uncertain; guarded readback required" if uncertain else "rejected"
        )
        print(
            f"Account persistence workflow {status}; private runtime: {runtime}.",
            file=sys.stderr,
        )
        return 2
    print(f"Account persistence workflow verified; private runtime: {runtime}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
