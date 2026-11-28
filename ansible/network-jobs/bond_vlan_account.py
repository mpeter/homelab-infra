"""One fixed privilege-0 standby VLAN account; no least-privilege claim."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
import re

import exercise_adapter
import port_exercise
import writer_account

Rejected = writer_account.Rejected
USER = "homelab_writer"


def _password(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9]{32,48}", value) is None:
        raise Rejected("writer password shape")


class StandbyAccount:
    def __init__(self, account: writer_account.WriterAccount):
        self._account = account

    def create_writer(self, password: str, before_send: Callable[[], object]) -> None:
        _password(password)
        self._account._attempt(
            f"username homelab_writer privilege 0 password {password}", before_send
        )

    def remove_writer(self, before_send: Callable[[], object]) -> None:
        self._account.remove_writer(before_send)


@contextmanager
def account_session(
    pin: Path, runtime: Path, credential_provider: Callable[[], str]
) -> Iterator[StandbyAccount]:
    with writer_account.account_session(pin, runtime, credential_provider) as account:
        yield StandbyAccount(account)


def writer_state(before: tuple[str, ...], after: tuple[str, ...]) -> None:
    """Require exactly one fixed account insertion and every other ordered line."""
    if any(re.match(r"username homelab_writer\b", line.lstrip()) for line in before):
        raise Rejected("writer must be absent from baseline")
    accounts = [
        (index, line)
        for index, line in enumerate(after)
        if re.match(r"username homelab_writer\b", line.lstrip())
    ]
    if len(accounts) != 1:
        raise Rejected("account-only writer observation required")
    index, line = accounts[0]
    if (
        re.fullmatch(
            r"username homelab_writer(?: privilege 0)? password \S[^\r\n]*", line
        )
        is None
        or line != line.rstrip()
        or not line.isascii()
        or re.search(r"[^\x20-\x7e]", line)
        or index == 0
        or index >= len(after) - 1
        or index >= len(before)
        or before[index].startswith(" ")
        or after[:index] + after[index + 1 :] != before
    ):
        raise Rejected("unexpected standby writer delta")


class StandbyVlanAdapter(exercise_adapter.ExerciseAdapter):
    def create_writer(self, before_send: Callable[[], None]) -> None:
        self._guard()
        callback = self._before_send(before_send)
        with account_session(
            self._pin, self._runtime, lambda: self._credential(self._root_provider)
        ) as account:
            password = self._credential(self._writer_provider)
            _password(password)
            if self._writer_password is not None:
                raise Rejected("writer creation already attempted")
            self._writer_password = password
            port_exercise.no_result(account.create_writer, password, callback)
        self._guard()
