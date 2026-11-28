"""Concrete fixed exercise transport, with caller-owned operational admission.

The caller holds the adopted parent's canonical ExerciseLedger guard throughout
all operations. This adapter creates no alternate lock. Trusted gate callbacks
own current admission, recovery, timing and live privilege facts; returning None
is a synchronous contract, not evidence of live validation by this library.
Credentials remain in memory or private transport captures only. No CLI, live
admission policy, retries, saves, error cleanup or automatic inverse is supplied.
"""

from collections.abc import Callable
import hashlib
from pathlib import Path
import re
import tempfile
from typing import Any

import exercise_admission as admission
import exercise_observation as observation
import port_description as engine
import port_exercise as exercise
import port_exercise_ledger as coordination
import port_writer
import writer_account

SOURCE_PATHS = {
    **exercise.SOURCE_PATHS,
    **observation.SOURCE_PATHS,
    **{str(path): path for path in admission._SOURCES},
    **{str(path): path for path in writer_account._SOURCES},
    "adapter": Path(__file__).resolve(),
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}
Rejected = engine.Rejected


def unchanged_sources() -> None:
    exercise.unchanged_sources()
    observation.unchanged_sources()
    admission.unchanged_sources()
    writer_account.unchanged_sources()
    port_writer.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("adapter source drift")


class ExerciseAdapter:
    """Compose pinned root/writer writes and separate privilege-5 observations.

    The private runtime must be a direct child of the caller's adopted parent.
    The caller must retain its outer ledger context and guard; construction does
    not acquire or establish that lock. Every observation has a new private child
    capture directory. Writer credentials must agree with the creation credential
    for this adapter's lifetime; removal uses root without fetching that secret.
    """

    def __init__(
        self,
        *,
        pin: Path,
        parent: Path,
        runtime: Path,
        expected_startup: tuple[str, ...],
        root_credential_provider: Callable[[], str],
        audit_credential_provider: Callable[[], str],
        writer_credential_provider: Callable[[], str],
        admit_new_change: Callable[[], None],
        admit_recovery: Callable[[], None],
        verify_access: Callable[[], None],
    ):
        unchanged_sources()
        for path in (parent, runtime):
            port_writer._private_path(path, directory=True)
        port_writer._private_path(pin, directory=False)
        if runtime.parent != parent:
            raise Rejected("runtime must be direct child of adopted parent")
        if (
            type(expected_startup) is not tuple
            or not all(type(line) is str for line in expected_startup)
            or engine.configuration("\n".join(expected_startup)) != expected_startup
        ):
            raise Rejected("canonical original startup required")
        accounts = [
            line for line in expected_startup if re.match(r"username\b", line.lstrip())
        ]
        roots = [line for line in accounts if re.match(r"username root\b", line)]
        audits = [
            line for line in accounts if re.match(r"username homelab_audit\b", line)
        ]
        if (
            len(roots) != 1
            or re.fullmatch(r"username root password \S[^\r\n]*", roots[0]) is None
            or len(audits) != 1
            or re.fullmatch(
                r"username homelab_audit privilege 5 password \S[^\r\n]*", audits[0]
            )
            is None
            or any(
                re.match(r"username homelab_writer\b", line.lstrip())
                for line in accounts
            )
            or exercise.PORT in engine.stanzas(expected_startup)
        ):
            raise Rejected("original root and persisted audit baseline required")
        callbacks = (
            root_credential_provider,
            audit_credential_provider,
            writer_credential_provider,
            admit_new_change,
            admit_recovery,
            verify_access,
        )
        if not all(callable(callback) for callback in callbacks):
            raise Rejected(
                "credential providers and trusted operational gates required"
            )
        self._pin, self._parent, self._runtime = pin, parent, runtime
        self._directories = {
            path: coordination.private_directory(path) for path in (parent, runtime)
        }
        self._pin_identity = coordination.identity(pin.stat())
        self._pin_digest = hashlib.sha256(pin.read_bytes()).hexdigest()
        self._startup = expected_startup
        self._root_provider = root_credential_provider
        self._audit_provider = audit_credential_provider
        self._writer_provider = writer_credential_provider
        self._new_gate = admit_new_change
        self._recovery_gate = admit_recovery
        self._access_gate = verify_access
        self._writer_password: str | None = None
        self._guard()

    def _guard(self) -> None:
        unchanged_sources()
        for path, identity in self._directories.items():
            if coordination.private_directory(path) != identity:
                raise Rejected("adapter private directory replaced")
        port_writer._private_path(self._pin, directory=False)
        if (
            coordination.identity(self._pin.stat()) != self._pin_identity
            or hashlib.sha256(self._pin.read_bytes()).hexdigest() != self._pin_digest
        ):
            raise Rejected("adapter pin changed")

    def _gate(self, callback: Callable[[], None]) -> None:
        self._guard()
        exercise.no_result(callback)
        self._guard()

    def admit_new_change(self) -> None:
        evidence = self.observe()
        try:
            admission.unused_observations(evidence["responses"])
        except admission.Rejected as error:
            raise Rejected(str(error)) from None
        self._gate(self._new_gate)

    def admit_recovery(self) -> None:
        self._gate(self._recovery_gate)

    def verify_access(self) -> None:
        self._gate(self._access_gate)

    def _before_send(self, callback: Callable[[], None]) -> Callable[[], None]:
        if not callable(callback):
            raise Rejected("synchronous durable intent callback required")

        def guarded() -> None:
            self._gate(callback)

        return guarded

    def _credential(self, provider: Callable[[], str]) -> str:
        self._guard()
        password = exercise.synchronous(provider())
        self._guard()
        if type(password) is not str:
            raise Rejected("credential string required")
        return password

    def _writer_credential(self) -> str:
        password = self._credential(self._writer_provider)
        if re.fullmatch(r"[A-Za-z0-9]{32,48}", password) is None:
            raise Rejected("writer credential shape")
        if self._writer_password is not None and password != self._writer_password:
            raise Rejected("writer credential differs from creation")
        if self._writer_password is None:
            raise Rejected("writer creation credential unavailable")
        return password

    def observe(self) -> dict[str, Any]:
        self._guard()
        runtime = Path(tempfile.mkdtemp(prefix="exercise-audit-", dir=self._runtime))
        result = exercise.synchronous(
            observation.observe(
                self._pin,
                runtime,
                self._startup,
                lambda: self._credential(self._audit_provider),
            )
        )
        self._guard()
        if type(result) is not dict:
            raise Rejected("independent evidence dictionary required")
        if result.get("observation_source_sha256") != observation.SOURCE_SHA256:
            raise Rejected("independent observation provenance required")
        _, startup = engine.evidence_config(result, exercise.PORT)
        if startup != self._startup:
            raise Rejected("original startup anchor changed")
        return result

    def create_writer(self, before_send: Callable[[], None]) -> None:
        self._guard()
        callback = self._before_send(before_send)
        with writer_account.account_session(
            self._pin, self._runtime, lambda: self._credential(self._root_provider)
        ) as account:
            password = self._credential(self._writer_provider)
            if re.fullmatch(r"[A-Za-z0-9]{32,48}", password) is None:
                raise Rejected("writer credential shape")
            if self._writer_password is not None:
                raise Rejected("writer creation already attempted")
            self._writer_password = password
            exercise.no_result(account.create_writer, password, callback)
        self._guard()

    def _description(self, operation: str, before_send: Callable[[], None]) -> None:
        self._guard()
        callback = self._before_send(before_send)
        with port_writer.writer_session(
            self._pin, self._runtime, self._writer_credential
        ) as writer:
            exercise.no_result(getattr(writer, operation), callback)
        self._guard()

    def set_description(self, before_send: Callable[[], None]) -> None:
        self._description("set_description", before_send)

    def clear_description(self, before_send: Callable[[], None]) -> None:
        self._description("clear_description", before_send)

    def remove_writer(self, before_send: Callable[[], None]) -> None:
        self._guard()
        callback = self._before_send(before_send)
        with writer_account.account_session(
            self._pin, self._runtime, lambda: self._credential(self._root_provider)
        ) as account:
            exercise.no_result(account.remove_writer, callback)
        self._guard()
