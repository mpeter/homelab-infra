from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import r8_root_session
import writer_account


def test_root_console_session_exposes_transport_contract_and_closes_owner(tmp_path):
    channel = object()
    calls = []
    raw_console = SimpleNamespace(channel=channel, save=calls.append)
    account = SimpleNamespace(_console=raw_console)

    @contextmanager
    def session(pin, runtime, credential_provider):
        assert pin == Path("/private/pin")
        assert runtime == tmp_path
        assert credential_provider() == "secret"
        try:
            yield account
        finally:
            calls.append("closed")

    with patch.object(writer_account, "account_session", session):
        with r8_root_session.root_console_session(
            Path("/private/pin"), tmp_path, lambda: "secret"
        ) as console:
            assert console.channel is channel
            assert console.runtime == tmp_path
            console.save("raw response")

    assert calls == ["raw response", "closed"]


def test_root_console_session_forwards_absolute_deadline(tmp_path):
    deadlines = []

    @contextmanager
    def session(pin, runtime, credential_provider, *, deadline):
        deadlines.append(deadline)
        yield SimpleNamespace(
            _console=SimpleNamespace(channel=object(), save=lambda _: None)
        )

    with patch.object(writer_account, "account_session", session):
        with r8_root_session.root_console_session(
            Path("/private/pin"), tmp_path, lambda: "secret", deadline=123.0
        ):
            pass

    assert deadlines == [123.0]


def test_root_console_session_closes_owner_when_consumer_fails(tmp_path):
    closed = []

    @contextmanager
    def session(*args):
        try:
            yield SimpleNamespace(
                _console=SimpleNamespace(channel=object(), save=lambda _: None)
            )
        finally:
            closed.append(True)

    with patch.object(writer_account, "account_session", session):
        with pytest.raises(RuntimeError, match="consumer failed"):
            with r8_root_session.root_console_session(
                Path("/private/pin"), tmp_path, lambda: "secret"
            ):
                raise RuntimeError("consumer failed")

    assert closed == [True]


def test_root_console_session_rejects_missing_console(tmp_path):
    @contextmanager
    def session(*args):
        yield SimpleNamespace()

    with patch.object(writer_account, "account_session", session):
        with pytest.raises(
            writer_account.Rejected, match="pinned root console unavailable"
        ):
            with r8_root_session.root_console_session(
                Path("/private/pin"), tmp_path, lambda: "secret"
            ):
                pytest.fail("unusable root console was yielded")


def test_full_trunk_candidate_uses_a_fresh_recovery_session(tmp_path):
    opened = []
    closed = []

    @contextmanager
    def session(pin, runtime, credential_provider):
        console = r8_root_session.RootConsole(
            SimpleNamespace(channel=object(), save=lambda _: None), runtime
        )
        opened.append(console)
        try:
            yield console
        finally:
            closed.append(console)

    def runner(*args):
        recovery_observe, recovery_console, close_recovery = args[-2]()
        assert recovery_console is not args[3]
        assert recovery_observe() == {"fresh": True}
        close_recovery()
        return {"cycle": "complete"}

    with (
        patch.object(r8_root_session, "root_console_session", session),
        patch.object(
            r8_root_session.r8_probe_runner, "run_and_admit_full_trunk", runner
        ),
    ):
        result = r8_root_session.run_full_trunk_candidate(
            guarded=object(),
            baseline=(),
            observe=lambda: {},
            admit=lambda: None,
            binding={},
            held_guest_proof=lambda _held, _binding: {},
            guest_policy={},
            recovery_observe=lambda _: lambda: {"fresh": True},
            pin=Path("/private/pin"),
            runtime=tmp_path,
            credential_provider=lambda: "secret",
        )

    assert result == {"cycle": "complete"}
    assert len(opened) == 2
    assert {id(console) for console in closed} == {id(console) for console in opened}
