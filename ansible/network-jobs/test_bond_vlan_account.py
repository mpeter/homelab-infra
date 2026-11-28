"""Fixed privilege-0 account and credential contract without live transports."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

import bond_vlan_account as account
import writer_account as underlying
import port_description as evidence
from test_bond_vlan_probe import BASELINE

PASSWORD = "A1" * 20
CREATE = "username homelab_writer privilege 0 password " + PASSWORD
ACCOUNT = "username homelab_writer privilege 0 password opaque-fixture"


class Channel:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def sendall(self, command: str) -> None:
        self.sent.append(command)


def test_literal_account_command_callback_before_leaf_and_one_attempt() -> None:
    channel = Channel()
    raw = underlying.WriterAccount(SimpleNamespace(channel=channel))
    fixed = account.StandbyAccount(raw)

    def intent() -> None:
        assert channel.sent == ["configure terminal\r"]

    callback = MagicMock(side_effect=intent)
    with (
        patch.object(
            underlying._syntax,
            "transition",
            side_effect=lambda console, command, prompt: channel.sendall(
                command + "\r"
            ),
        ),
        patch.object(
            underlying._syntax,
            "read_mode",
            return_value=CREATE + "\nSSH@headwater(config)#",
        ),
    ):
        fixed.create_writer(PASSWORD, callback)
        assert channel.sent == ["configure terminal\r", CREATE + "\r", "exit\r"]
        assert callback.call_count == 1
        with pytest.raises(account.Rejected):
            fixed.remove_writer(lambda: None)


@pytest.mark.parametrize(
    "password",
    [
        "",
        "a" * 31,
        "a" * 49,
        "a" * 32 + "\r",
        "a" * 32 + ";",
        "a" * 32 + "é",
        "a" * 32 + " ",
    ],
)
def test_no_escaped_or_nonfixed_password_can_reach_transport(password: str) -> None:
    raw = MagicMock(spec=underlying.WriterAccount)
    with pytest.raises(account.Rejected):
        account.StandbyAccount(raw).create_writer(password, lambda: None)
    raw._attempt.assert_not_called()


@pytest.mark.parametrize("size", [32, 48])
def test_fixed_create_and_fixed_underlying_remove(size: int) -> None:
    raw = MagicMock(spec=underlying.WriterAccount)
    fixed = account.StandbyAccount(raw)

    def callback() -> None:
        pass

    fixed.create_writer("a" * size, callback)
    raw._attempt.assert_called_once_with(
        "username homelab_writer privilege 0 password " + "a" * size, callback
    )
    fixed.remove_writer(callback)
    raw.remove_writer.assert_called_once_with(callback)


def test_api_has_no_account_target_or_privilege_parameters() -> None:
    fixed = account.StandbyAccount(MagicMock(spec=underlying.WriterAccount))
    with pytest.raises(TypeError):
        getattr(fixed, "create_writer")(PASSWORD, lambda: None, privilege=4)
    with pytest.raises(TypeError):
        getattr(fixed, "remove_writer")(lambda: None, username="other")


def test_callback_denial_and_unknown_return_stop_before_leaf() -> None:
    for callback in (
        MagicMock(side_effect=OSError("intent failure")),
        MagicMock(return_value="unknown"),
    ):
        channel = Channel()
        raw = underlying.WriterAccount(SimpleNamespace(channel=channel))
        with patch.object(
            underlying._syntax,
            "transition",
            side_effect=lambda console, command, prompt: channel.sendall(
                command + "\r"
            ),
        ):
            with pytest.raises((account.Rejected, OSError)):
                account.StandbyAccount(raw).create_writer(PASSWORD, callback)
        assert channel.sent == ["configure terminal\r"]
        assert raw._attempted


@pytest.mark.parametrize("serialized", [ACCOUNT, ACCOUNT.replace(" privilege 0", "")])
def test_exact_account_only_and_collision_rejection(serialized: str) -> None:
    after = (*BASELINE[:3], serialized, *BASELINE[3:])
    account.writer_state(BASELINE, after)
    for changed in (
        BASELINE,
        (*after[:3], ACCOUNT, *after[3:]),
        (*BASELINE[:3], ACCOUNT.replace("privilege 0", "privilege 4"), *BASELINE[3:]),
        tuple(line.replace("opaque-fixture", "opaque-fixture ") for line in after),
        (*after[:-1], "hostname changed", "end"),
        (after[1], after[0], *after[2:]),
        (ACCOUNT, *BASELINE),
        (*BASELINE, ACCOUNT),
    ):
        with pytest.raises(account.Rejected):
            account.writer_state(BASELINE, changed)
    with pytest.raises(account.Rejected):
        account.writer_state(after, after)
    with pytest.raises(account.Rejected):
        account.writer_state(
            BASELINE,
            (*BASELINE[:-1], "hostname extra", "hostname another", ACCOUNT, "end"),
        )


@pytest.fixture
def adapter_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    pin = tmp_path / "pin"
    pin.write_text("fixture-pin")
    pin.chmod(0o600)
    return tmp_path, runtime, pin


def make_adapter(
    inputs: tuple[Path, Path, Path], writer: Callable[[], str]
) -> account.StandbyVlanAdapter:
    parent, runtime, pin = inputs
    return account.StandbyVlanAdapter(
        pin=pin,
        parent=parent,
        runtime=runtime,
        expected_startup=BASELINE,
        root_credential_provider=lambda: "root-fixture",
        audit_credential_provider=lambda: "audit-fixture",
        writer_credential_provider=writer,
        admit_new_change=lambda: None,
        admit_recovery=lambda: None,
        verify_access=lambda: None,
    )


def test_adapter_remembers_creation_password_and_uses_fixed_session(
    adapter_inputs: tuple[Path, Path, Path],
) -> None:
    adapter = make_adapter(adapter_inputs, lambda: PASSWORD)
    observed: list[str] = []
    raw = MagicMock(spec=underlying.WriterAccount)

    def attempt(command: str, callback: Callable[[], None]) -> None:
        observed.append(command)
        callback()

    raw._attempt.side_effect = attempt

    @contextmanager
    def session(pin: Path, runtime: Path, provider: Callable[[], str]) -> Iterator[Any]:
        assert provider() == "root-fixture"
        yield raw

    with patch.object(underlying, "account_session", session):
        adapter.create_writer(lambda: observed.append("intent"))
        assert observed == [CREATE, "intent"]
        assert adapter._writer_credential() == PASSWORD
        with pytest.raises(account.Rejected):
            adapter.create_writer(lambda: None)
        assert raw._attempt.call_count == 1
    adapter._writer_provider = lambda: "B" * 40
    with pytest.raises(evidence.Rejected, match="differs"):
        adapter._writer_credential()


def test_adapter_failure_retains_credential_and_forbids_retry(
    adapter_inputs: tuple[Path, Path, Path],
) -> None:
    adapter = make_adapter(adapter_inputs, lambda: PASSWORD)
    raw = MagicMock(spec=underlying.WriterAccount)
    raw._attempt.side_effect = OSError("uncertain account write")

    @contextmanager
    def session(*args: Any) -> Iterator[Any]:
        yield raw

    with patch.object(underlying, "account_session", session):
        with pytest.raises(OSError):
            adapter.create_writer(lambda: None)
        assert adapter._writer_credential() == PASSWORD
        with pytest.raises(account.Rejected):
            adapter.create_writer(lambda: None)
        assert raw._attempt.call_count == 1


def test_adapter_missing_and_bad_writer_credential_bindings(
    adapter_inputs: tuple[Path, Path, Path],
) -> None:
    adapter = make_adapter(adapter_inputs, lambda: PASSWORD)
    with pytest.raises(evidence.Rejected, match="unavailable"):
        adapter._writer_credential()
    raw = MagicMock(spec=underlying.WriterAccount)

    @contextmanager
    def session(*args: Any) -> Iterator[Any]:
        yield raw

    adapter._writer_provider = lambda: "bad"
    with patch.object(underlying, "account_session", session):
        with pytest.raises(account.Rejected, match="password shape"):
            adapter.create_writer(lambda: None)
    assert adapter._writer_password is None
    raw._attempt.assert_not_called()
