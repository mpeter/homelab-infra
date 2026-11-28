"""Offline launcher and adapted-worker tests; no transport or live commands."""

import argparse
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import io
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

import bond_vlan_probe as probe
import bond_vlan_probe_cli as cli
import port_description as engine
import port_exercise_cli as helpers
import exercise_adapter as adapters
import exercise_observation as observation
import exercise_admission as admission
import writer_account
import bond_vlan_writer
import bond_vlan_account
import port_exercise_ledger as storage
from test_bond_vlan_probe import BASELINE, Device


@pytest.fixture
def inputs(tmp_path: Path) -> argparse.Namespace:
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    proof = tmp_path / "proof"
    proof.mkdir(mode=0o700)
    args = argparse.Namespace(runtime=runtime, recovery_proof=proof)
    for field in cli.FIELDS:
        if hasattr(args, field):
            continue
        path = tmp_path / field
        path.write_text("fixture")
        path.chmod(0o600)
        setattr(args, field, path)
    args.source_binding = engine.digest(cli.source_hashes())
    args.cli_sha256 = cli.sha(cli.SOURCE)
    return args


@contextmanager
def launch_mocks(args: argparse.Namespace) -> Iterator[MagicMock]:
    with ExitStack() as stack:
        stack.enter_context(patch.object(cli, "PARENT", args.runtime.parent))
        stack.enter_context(
            patch.object(helpers, "recovery", return_value={"native": "a" * 64})
        )
        stack.enter_context(
            patch.object(helpers, "serial_control", return_value={"receipt": "a" * 64})
        )
        stack.enter_context(
            patch.object(helpers, "CIPHER", cli.sha(args.backup_cipher))
        )
        run = stack.enter_context(
            patch.object(
                subprocess,
                "run",
                side_effect=[
                    subprocess.CompletedProcess(
                        [], 0, ("sha256:" + engine.EE_DIGEST).encode()
                    ),
                    subprocess.CompletedProcess([], 0),
                ],
            )
        )
        yield run


def test_launcher_exact_image_readonly_sources_cache_mounts_and_stdin(
    inputs: argparse.Namespace,
) -> None:
    with launch_mocks(inputs) as run:
        assert cli.launch(inputs) == 0
    command = run.call_args_list[1].args[0]
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--security-opt=no-new-privileges" in command
    assert "--tmpfs=/tmp:rw,nosuid,nodev,noexec" in command
    assert "--env=PYTHONPYCACHEPREFIX=/tmp/fresh-source-cache" in command
    assert "--env=PYTHONDONTWRITEBYTECODE=1" in command
    assert f"{cli.SOURCE.parents[2]}:{cli.SOURCE.parents[2]}:ro" in command
    assert f"{inputs.runtime.parent}:{inputs.runtime.parent}:rw" in command
    for field in ("pin", "pikvm_pin", "ssh_key", "backup_cipher", "backup_key"):
        path = getattr(inputs, field)
        assert f"{path}:{path}:ro" in command
    assert "sha256:" + engine.EE_DIGEST in command
    assert "--internal" in command
    assert "--probe" in command
    assert "--execute" not in command and "--mode" not in command
    assert run.call_args_list[1].kwargs["stdin"] is sys.stdin


def test_source_hashes_cover_existing_transitive_and_new_modules() -> None:
    hashes = cli.source_hashes()
    assert str(cli.SOURCE) in hashes
    assert str(Path(helpers.__file__)) in hashes
    assert {str(path) for path in adapters.SOURCE_PATHS.values()} <= set(hashes)
    for name in (
        "bond_vlan.py",
        "bond_vlan_account.py",
        "bond_vlan_ledger.py",
        "bond_vlan_membership.py",
        "bond_vlan_probe.py",
        "bond_vlan_writer.py",
    ):
        assert str(cli.SOURCE.with_name(name)) in hashes


def test_launcher_source_freeze_blocks_changed_inputs(
    inputs: argparse.Namespace,
) -> None:
    with (
        launch_mocks(inputs) as run,
        patch.object(
            cli,
            "source_hashes",
            side_effect=[{"source": "a" * 64}, {"source": "b" * 64}],
        ),
    ):
        with pytest.raises(cli.Rejected, match="source changed"):
            cli.launch(inputs)
        assert run.call_count == 1


def test_required_recovery_and_pending_rejected(inputs: argparse.Namespace) -> None:
    with launch_mocks(inputs) as run:
        inputs.backup_key = None
        with pytest.raises(cli.Rejected, match="required"):
            cli.launch(inputs)
        assert not run.called
    inputs.backup_key = inputs.runtime.parent / "backup_key"
    with storage.locked_exercise(inputs.runtime.parent, inputs.runtime) as guard:
        storage.exclusive_write(guard.pending, b"unknown")
    with launch_mocks(inputs) as run:
        with pytest.raises(cli.Rejected, match="pending"):
            cli.launch(inputs)
        assert not run.called


@contextmanager
def worker_mocks(
    args: argparse.Namespace,
    *,
    failure: str = "",
    source_ro: bool = True,
    container: bool = True,
) -> Iterator[dict[str, Any]]:
    original_is_file, original_read = Path.is_file, Path.read_text
    state: dict[str, Any] = {"events": []}

    def is_file(path: Path) -> bool:
        return (
            container if str(path) == "/run/.containerenv" else original_is_file(path)
        )

    def read_text(path: Path, *pos: Any, **kw: Any) -> str:
        if str(path) == "/proc/self/mountinfo":
            return f"1 2 3 / {cli.SOURCE.parents[2]} {'ro' if source_ro else 'rw'} - bind source rw"
        return original_read(path, *pos, **kw)

    @contextmanager
    def account(*pos: Any, **kw: Any) -> Iterator[None]:
        state["events"].append("root_login_config_only")
        yield

    @contextmanager
    def writer(*pos: Any, **kw: Any) -> Iterator[MagicMock]:
        assert len(pos[2]()) == 40
        state["events"].append("dedicated_writer_help")
        obj = MagicMock()
        if failure == "help_denial":
            obj.inspect_help.side_effect = cli.Rejected("credential-must-not-appear")
        else:
            obj.inspect_help.return_value = dict(probe.HELP)
        yield obj
        obj.change.assert_not_called()

    class Adapter(Device):
        def __init__(self, **kwargs: Any):
            super().__init__(state["guard"], writer_privilege=0)
            self._kwargs = kwargs
            state["adapter"] = self
            assert kwargs["expected_startup"] == BASELINE
            assert len(kwargs["writer_credential_provider"]()) == 40

        def admit_new_change(self) -> None:
            self._kwargs["admit_new_change"]()
            super().admit_new_change()

        def admit_recovery(self) -> None:
            self._kwargs["admit_recovery"]()
            super().admit_recovery()

        def verify_access(self) -> None:
            self._kwargs["verify_access"]()

    original_lock = storage.locked_exercise

    @contextmanager
    def lock(parent: Path, runtime: Path) -> Iterator[storage.ExerciseLedger]:
        with original_lock(parent, runtime) as guard:
            state["guard"] = guard
            yield guard

    with ExitStack() as stack:
        stack.enter_context(patch.object(cli, "PARENT", args.runtime.parent))
        stack.enter_context(patch.object(Path, "is_file", is_file))
        stack.enter_context(patch.object(Path, "read_text", read_text))
        stack.enter_context(patch.object(helpers, "decrypt_backup"))
        stack.enter_context(
            patch.object(helpers, "recovery", return_value={"native": "a" * 64})
        )
        stack.enter_context(
            patch.object(helpers, "serial_control", return_value={"receipt": "a" * 64})
        )
        state["serial"] = stack.enter_context(patch.object(helpers, "serial_check"))
        stack.enter_context(
            patch.object(
                helpers,
                "read_json",
                return_value={"responses": {"show configuration": "\n".join(BASELINE)}},
            )
        )
        stack.enter_context(
            patch.object(helpers, "BASELINE", engine.configuration_hash(BASELINE))
        )
        stack.enter_context(
            patch.object(
                observation,
                "observe",
                side_effect=lambda *pos: Device(state["guard"]).observe(),
            )
        )
        stack.enter_context(patch.object(admission, "unused_observations"))
        stack.enter_context(
            patch.object(bond_vlan_account, "StandbyVlanAdapter", Adapter)
        )
        stack.enter_context(patch.object(writer_account, "account_session", account))
        stack.enter_context(patch.object(bond_vlan_writer, "writer_session", writer))
        stack.enter_context(patch.object(storage, "locked_exercise", lock))
        yield state


def test_worker_adapted_probe_success_help_only_private_receipt(
    inputs: argparse.Namespace,
) -> None:
    with (
        worker_mocks(inputs) as state,
        patch.object(sys, "stdout", io.StringIO()) as output,
    ):
        assert cli.worker(inputs, MagicMock(), time.monotonic()) == 0
        assert state["serial"].call_count >= 6
        assert state["adapter"].running == BASELINE
        assert state["events"].count("dedicated_writer_help") == 1
        assert "credential" not in output.getvalue()
    path = inputs.runtime / "bond-vlan-probe-receipt.json"
    receipt = json.loads(path.read_bytes())
    assert path.stat().st_mode & 0o777 == 0o600
    assert receipt["status"] == "probe_passed"
    assert receipt["writer_privilege"] == 0
    assert receipt["result"]["writer_privilege"] == 0
    assert receipt["least_privilege_verified"] is False
    assert receipt["vlan_leaf_sent"] is False
    assert receipt["task_complete"] is False
    assert not (
        inputs.runtime.parent / "brocade-persistence-ledger" / "pending.json"
    ).exists()


def test_worker_help_denial_retains_pending_and_private_failure(
    inputs: argparse.Namespace,
) -> None:
    with (
        worker_mocks(inputs, failure="help_denial") as state,
        patch.object(sys, "stdout", io.StringIO()) as output,
    ):
        assert cli.worker(inputs, MagicMock(), time.monotonic()) == 2
        assert "credential-must-not-appear" not in output.getvalue()
        assert "removal_intent_send" not in state["adapter"].events
    report = json.loads((inputs.runtime / "bond-vlan-probe-failure.json").read_bytes())
    assert report["pending_retained"] is True
    assert report["automatic_cleanup_attempted"] is False
    assert (
        inputs.runtime.parent / "brocade-persistence-ledger" / "pending.json"
    ).exists()


@pytest.mark.parametrize("kind", ["container", "source_mount", "source_binding"])
def test_internal_worker_input_rejection_before_transport(
    inputs: argparse.Namespace, kind: str
) -> None:
    if kind == "source_binding":
        inputs.source_binding = "b" * 64
    with worker_mocks(
        inputs, source_ro=kind != "source_mount", container=kind != "container"
    ) as state:
        with pytest.raises(cli.Rejected):
            cli.worker(inputs, MagicMock(), time.monotonic())
        assert state["events"] == []
        assert not state["serial"].called


def test_new_gate_budget_excludes_recovery_gate(inputs: argparse.Namespace) -> None:
    with worker_mocks(inputs):
        with storage.locked_exercise(inputs.runtime.parent, inputs.runtime) as guard:
            gates = cli.Gates(
                guard,
                inputs,
                MagicMock(),
                time.monotonic() - 1201,
                cli.source_hashes(),
                {"native": "a" * 64},
            )
            with pytest.raises(cli.Rejected, match="budget"):
                gates.new()
            gates.recover()


def test_parser_exposes_no_leaf_direction_or_mode() -> None:
    with (
        patch.object(sys, "argv", [str(cli.SOURCE), "--mode", "apply"]),
        patch.object(sys, "stderr", io.StringIO()),
    ):
        with pytest.raises(SystemExit):
            cli.main()


def test_missing_native_recovery_prevents_launcher(inputs: argparse.Namespace) -> None:
    inputs.recovery_proof = inputs.runtime.parent / "missing-native-proof"
    with launch_mocks(inputs) as run:
        with pytest.raises((cli.Rejected, FileNotFoundError)):
            cli.launch(inputs)
        assert not run.called


def test_gate_rechecks_serial_identity_and_recovery_sources(
    inputs: argparse.Namespace,
) -> None:
    with worker_mocks(inputs):
        with storage.locked_exercise(inputs.runtime.parent, inputs.runtime) as guard:
            gates = cli.Gates(
                guard,
                inputs,
                MagicMock(),
                time.monotonic(),
                cli.source_hashes(),
                {"native": "a" * 64},
            )
            with patch.object(
                helpers, "serial_control", return_value={"receipt": "b" * 64}
            ):
                with pytest.raises(cli.Rejected, match="serial control proof changed"):
                    gates.new()
            with patch.object(helpers, "recovery", return_value={"native": "b" * 64}):
                with pytest.raises(cli.Rejected, match="recovery drift"):
                    gates.recover()
            with patch.object(cli, "source_hashes", return_value={}):
                with pytest.raises(cli.Rejected, match="source"):
                    gates.root_access()


def test_expired_unchanged_proof_blocks_new_but_allows_live_recovery(
    inputs: argparse.Namespace,
) -> None:
    with worker_mocks(inputs) as state:
        with storage.locked_exercise(inputs.runtime.parent, inputs.runtime) as guard:
            gates = cli.Gates(
                guard,
                inputs,
                MagicMock(),
                time.monotonic(),
                cli.source_hashes(),
                {"native": "a" * 64},
            )
            original_proof = dict(gates.serial_proof)
            checks: list[bool] = []

            def aged_control(path: Path, freshness: bool = True) -> dict[str, str]:
                assert path == inputs.serial_control_receipt
                checks.append(freshness)
                if freshness:
                    raise cli.Rejected("serial control identity or freshness")
                return original_proof

            with patch.object(helpers, "serial_control", side_effect=aged_control):
                with pytest.raises(cli.Rejected, match="freshness"):
                    gates.new()
                serial_before = state["serial"].call_count
                gates.recover()
                assert state["serial"].call_count == serial_before + 1
                gates.root_access()
                assert "root_login_config_only" in state["events"]
            assert checks == [False, True, False, False, False]


@pytest.mark.parametrize(
    "field,path",
    [
        ("recovery_proof", Path("/tmp/fresh-source-cache")),
        ("recovery_proof", Path("/tmp")),
        ("recovery_proof", Path("/tmp/fresh-source-cache/nested")),
        ("serial_control_receipt", Path("/tmp/fresh-source-cache/serial.json")),
        ("serial_control_receipt", Path("/tmp/serial.json")),
        ("serial_control_receipt", Path("/tmp/fresh-source-cache/nested/serial.json")),
        ("pin", Path("/tmp/fresh-source-cache/pin")),
        ("pikvm_pin", Path("/tmp/fresh-source-cache/pikvm")),
        ("ssh_key", Path("/tmp/fresh-source-cache/key")),
        ("backup_cipher", Path("/tmp/fresh-source-cache/cipher")),
        ("backup_key", Path("/tmp/fresh-source-cache/passphrase")),
    ],
)
def test_cache_overlap_inputs_rejected_before_podman(
    inputs: argparse.Namespace, field: str, path: Path
) -> None:
    with launch_mocks(inputs) as run:
        setattr(inputs, field, path)
        with pytest.raises(cli.Rejected, match="reserved Python source cache"):
            cli.launch(inputs)
        assert not run.called


@pytest.mark.parametrize(
    "path",
    [
        Path("/"),
        Path("/tmp"),
        Path("/tmp/fresh-source-cache"),
        Path("/tmp/fresh-source-cache/nested"),
    ],
)
def test_reserved_cache_mount_ancestor_and_descendant_overlap(path: Path) -> None:
    with pytest.raises(cli.Rejected, match="source cache"):
        cli.validate_cache_mount(path)


@pytest.mark.parametrize(
    "path",
    [
        Path("/tmp/pytest-of-mpeter/pytest-1"),
        Path("/tmp/fresh-source-cache-other"),
        Path("/home/mpeter/private"),
    ],
)
def test_unrelated_private_mount_paths_allowed(path: Path) -> None:
    cli.validate_cache_mount(path)


def test_source_and_parent_cache_mounts_rejected(inputs: argparse.Namespace) -> None:
    with (
        launch_mocks(inputs) as run,
        patch.object(
            cli,
            "SOURCE",
            Path("/tmp/fresh-source-cache/source/ansible/network-jobs/probe.py"),
        ),
    ):
        with pytest.raises(cli.Rejected, match="source cache"):
            cli.launch(inputs)
        assert not run.called
    with launch_mocks(inputs) as run, patch.object(cli, "PARENT", Path("/tmp")):
        with pytest.raises(cli.Rejected, match="source cache"):
            cli.launch(inputs)
        assert not run.called
