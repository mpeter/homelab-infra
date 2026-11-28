"""Offline fixed CLI admission, suppression and failure retention checks."""

from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import port_exercise_cli as cli
import port_description as engine
import port_exercise_ledger as coordination
import port_writer
from test_exercise_adapter import AdapterTests, PASSWORD
from test_port_exercise import BASELINE


class CliTests(AdapterTests):
    def test_dry_run_real_account_leaf_suppressed_without_intent(self):
        with coordination.locked_exercise(self.parent, self.runtime) as ledger:
            report = cli.dry_run(self.adapter, BASELINE)
            self.assertFalse(ledger.pending.exists())
            self.assertEqual(ledger.phases, [])
        self.assertTrue(report["dry_run_passed"])
        self.assertFalse(report["writer_command_access_verified"])
        self.assertFalse(
            any(
                event.startswith("username homelab_writer")
                for event in self.transport.events
            )
        )
        self.assertEqual(self.transport.running, BASELINE)
        self.assertEqual(len(self.transport.observations), 3)
        self.assertIn("configure terminal", self.transport.events)

    def test_dry_run_rejects_state_drift_before_account_leaf(self):
        self.transport.running = (*BASELINE[:-1], "!", "end")
        with self.assertRaises(engine.Rejected):
            cli.dry_run(self.adapter, BASELINE)
        self.assertFalse(
            any(
                event.startswith("username homelab_writer")
                for event in self.transport.events
            )
        )

    def gate_args(self):
        return SimpleNamespace(
            dry_run=True,
            pin=self.pin,
            runtime=self.runtime,
            recovery_proof=self.parent,
            pikvm_pin=self.pin,
            ssh_key=self.pin,
            serial_control_receipt=None,
        )

    def test_phase_two_probe_precedes_description_intent_once(self):
        with coordination.locked_exercise(self.parent, self.runtime) as ledger:
            with (
                patch.object(cli, "recovery", return_value={}),
                patch.object(cli, "serial_check"),
                patch.object(cli, "writer_probe") as probe,
            ):
                gates = cli.Gates(
                    ledger,
                    self.gate_args(),
                    cli.time.monotonic(),
                    cli.source_hashes(),
                    {},
                )
                self.adapter._new_gate = gates.new
                self.adapter._recovery_gate = gates.recover
                self.adapter._access_gate = gates.recover
                probe.side_effect = lambda *args: self.assertEqual(
                    [p["phase"] for p in ledger.phases],
                    ["bootstrap_intent", "bootstrap_observed"],
                )
                self.execute(ledger)
                probe.assert_called_once()
                self.assertTrue(gates.probed)
                self.assertFalse(ledger.pending.exists())

    def test_deadline_stops_forward_but_does_not_block_recovery(self):
        with coordination.locked_exercise(self.parent, self.runtime) as ledger:
            with (
                patch.object(cli, "recovery", return_value={}),
                patch.object(cli, "serial_check") as serial,
            ):
                gates = cli.Gates(
                    ledger,
                    self.gate_args(),
                    cli.time.monotonic() - 1201,
                    cli.source_hashes(),
                    {},
                )
                with self.assertRaisesRegex(engine.Rejected, "budget"):
                    gates.new()
                gates.recover()
                self.assertEqual(serial.call_count, 2)
                with patch.object(cli, "source_hashes", return_value={}):
                    with self.assertRaisesRegex(engine.Rejected, "drift"):
                        gates.recover()

    def test_failed_probe_preserves_account_and_pending_without_inverse(self):
        with coordination.locked_exercise(self.parent, self.runtime) as ledger:
            with (
                patch.object(cli, "recovery", return_value={}),
                patch.object(cli, "serial_check"),
                patch.object(
                    cli, "writer_probe", side_effect=engine.Rejected("secret")
                ),
            ):
                gates = cli.Gates(
                    ledger,
                    self.gate_args(),
                    cli.time.monotonic(),
                    cli.source_hashes(),
                    {},
                )
                self.adapter._new_gate = gates.new
                with self.assertRaises(engine.Rejected):
                    self.execute(ledger)
                self.assertTrue(ledger.pending.exists())
                self.assertEqual(ledger.phases[-1]["phase"], "bootstrap_observed")
        self.assertNotIn("no username homelab_writer", self.transport.events)
        self.assertNotIn("no port-name", self.transport.events)

    def test_source_rejection_before_credentials_and_network(self):
        args = self.gate_args()
        args.source_binding = "0" * 64
        args.cli_sha256 = cli.sha(cli.SOURCE)
        credentials = cli.Credentials(io.StringIO("should never be read"))
        with (
            patch.object(cli, "PARENT", self.parent),
            patch.object(cli, "serial_check") as serial,
        ):
            with self.assertRaisesRegex(engine.Rejected, "source binding"):
                cli.worker(args, credentials, cli.time.monotonic())
        self.assertIsNone(credentials.data)
        serial.assert_not_called()

    def test_worker_backup_and_recovery_rejection_precedes_credentials(self):
        for boundary in ("decrypt_backup", "recovery"):
            with self.subTest(boundary=boundary):
                args = self.gate_args()
                args.source_binding = engine.digest(cli.source_hashes())
                args.cli_sha256 = cli.sha(cli.SOURCE)
                args.backup_cipher, args.backup_key = self.pin, self.pin
                stream = io.StringIO("secret must remain unread")
                credentials = cli.Credentials(stream)
                with (
                    patch.object(cli, "PARENT", self.parent),
                    patch.object(Path, "is_file", return_value=True),
                    patch.object(
                        Path,
                        "read_text",
                        return_value="1 0 0:1 / "
                        + str(cli.SOURCE.parents[2])
                        + " ro - bind / ro",
                    ),
                    patch.object(
                        cli,
                        "decrypt_backup",
                        side_effect=engine.Rejected("decrypt")
                        if boundary == "decrypt_backup"
                        else None,
                    ),
                    patch.object(cli, "recovery", side_effect=engine.Rejected("proof")),
                    patch.object(cli, "serial_check") as serial,
                ):
                    with self.assertRaises(engine.Rejected):
                        cli.worker(args, credentials, cli.time.monotonic())
                self.assertEqual(stream.tell(), 0)
                serial.assert_not_called()

    def test_cipher_rejection_before_decrypt_or_credentials(self):
        with patch.object(cli.subprocess, "run") as run:
            with self.assertRaisesRegex(engine.Rejected, "ciphertext"):
                cli.decrypt_backup(self.pin, self.pin)
        run.assert_not_called()

    def test_decryption_extracts_only_exact_native_member_in_memory(self):
        data = b"native fixture"
        archive_data = io.BytesIO()
        with tarfile.open(fileobj=archive_data, mode="w") as archive:
            member = tarfile.TarInfo("brocade-native.cfg")
            member.size = 1427
            native = data + b"x" * (1427 - len(data))
            archive.addfile(member, io.BytesIO(native))
            malicious = tarfile.TarInfo("../../never-extracted")
            malicious.size = 3
            archive.addfile(malicious, io.BytesIO(b"bad"))
        completed = SimpleNamespace(returncode=0, stdout=archive_data.getvalue())
        with (
            patch.object(cli, "CIPHER", cli.sha(self.pin)),
            patch.object(cli, "NATIVE", hashlib.sha256(native).hexdigest()),
            patch.object(cli.subprocess, "run", return_value=completed) as run,
        ):
            cli.decrypt_backup(self.pin, self.pin)
        args, kwargs = run.call_args
        self.assertIn("--passphrase-fd", args[0])
        self.assertEqual(len(kwargs["pass_fds"]), 1)
        self.assertNotIn(PASSWORD, str(args))
        self.assertEqual(set(p.name for p in self.parent.iterdir()), {"run", "pin"})

    def test_serial_control_capture_requires_privileged_version_boundary(self):
        raw = self.parent / "serial.raw"
        raw.write_bytes(
            b"headwater#show version\x1b[24;1H\r\nICX6610-48P 08.0.30uT7f3\r\nheadwater#"
        )
        raw.chmod(0o600)
        proof = self.parent / "serial.json"
        data = dict(
            checked_at=datetime.now(timezone.utc).isoformat(),
            screen=cli.SCREEN,
            phase="privileged_serial_control_verified",
            raw_capture_path=str(raw),
            raw_capture_sha256=cli.sha(raw),
            byte_offset=0,
            byte_length=len(raw.read_bytes()),
        )
        proof.write_text(json.dumps(data))
        proof.chmod(0o600)
        self.assertEqual(
            cli.serial_control(proof)["provenance"],
            "trusted_operator_held_serial_raw_proof",
        )
        data["checked_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=11)
        ).isoformat()
        proof.write_text(json.dumps(data))
        with self.assertRaisesRegex(engine.Rejected, "freshness"):
            cli.serial_control(proof)
        cli.serial_control(proof, freshness=False)
        accepted_raw = raw.read_bytes()
        raw.write_bytes(accepted_raw.replace(b"\x1b[24;1H", b"\x1b[2J"))
        data["raw_capture_sha256"] = cli.sha(raw)
        data["byte_length"] = len(raw.read_bytes())
        proof.write_text(json.dumps(data))
        with self.assertRaisesRegex(engine.Rejected, "boundary"):
            cli.serial_control(proof, freshness=False)
        raw.write_bytes(accepted_raw)
        data["raw_capture_sha256"] = cli.sha(raw)
        data["byte_length"] = len(raw.read_bytes())
        proof.write_text(json.dumps(data))
        other_dir = self.parent / "other-serial-directory"
        other_dir.mkdir(mode=0o700)
        other_raw = other_dir / "serial.raw"
        other_raw.write_bytes(raw.read_bytes())
        other_raw.chmod(0o600)
        data["raw_capture_path"] = str(other_raw)
        proof.write_text(json.dumps(data))
        with self.assertRaisesRegex(engine.Rejected, "share receipt directory"):
            cli.serial_control(proof, freshness=False)
        data["raw_capture_path"] = str(raw)
        raw.write_bytes(raw.read_bytes().replace(b"headwater#", b"headwater>"))
        data["raw_capture_sha256"] = cli.sha(raw)
        proof.write_text(json.dumps(data))
        with self.assertRaisesRegex(engine.Rejected, "boundary"):
            cli.serial_control(proof, freshness=False)

    def test_writer_probe_uses_help_only_and_cancellation_helper(self):
        self.adapter.create_writer(lambda: None)
        bodies = ["  ASCII string   Port name", "  ASCII string   Port name\n  <cr>"]
        with patch.object(
            port_writer._syntax, "help_query", side_effect=bodies
        ) as help_query:
            cli.writer_probe(self.pin, self.runtime, lambda: PASSWORD)
        self.assertEqual(
            [c.args[1] for c in help_query.call_args_list],
            ["port-name ?", "no port-name ?"],
        )
        self.assertNotIn("port-name " + cli.exercise.DESCRIPTION, self.transport.events)
        self.assertNotIn("no port-name", self.transport.events)

    def test_writer_probe_rejects_help_text_not_observed_on_device(self):
        with patch.object(
            port_writer._syntax,
            "help_query",
            side_effect=[
                "  ASCII string - Port name",
                "  ASCII string   Port name\n  <cr>",
            ],
        ):
            with self.assertRaisesRegex(engine.Rejected, "fixed writer command access"):
                cli.writer_probe(self.pin, self.runtime, lambda: PASSWORD)
        self.assertNotIn("port-name " + cli.exercise.DESCRIPTION, self.transport.events)
        self.assertNotIn("no port-name", self.transport.events)

    def test_launcher_overrides_image_entrypoint_without_relabeling_mounts(self):
        args = self.gate_args()
        args.execute = False
        args.backup_cipher, args.backup_key = self.pin, self.pin
        completed = SimpleNamespace(
            stdout=("sha256:" + engine.EE_DIGEST + "\n").encode(), returncode=0
        )
        with (
            patch.object(cli, "PARENT", self.parent),
            patch.object(cli, "CIPHER", cli.sha(self.pin)),
            patch.object(cli, "recovery", return_value={}),
            patch.object(cli.subprocess, "run", return_value=completed) as run,
        ):
            self.assertEqual(cli.launch(args), 0)
        command = run.call_args_list[-1].args[0]
        self.assertIn("--env=PYTHONPYCACHEPREFIX=/tmp/fresh-source-cache", command)
        self.assertIn("--env=PYTHONDONTWRITEBYTECODE=1", command)
        self.assertIn("--entrypoint=python3", command)
        self.assertIn("--security-opt=label=disable", command)
        self.assertIn("--security-opt=no-new-privileges", command)
        self.assertIn("--cap-drop=ALL", command)
        image_index = command.index("sha256:" + engine.EE_DIGEST)
        self.assertEqual(command[image_index + 1], str(cli.SOURCE))
        self.assertNotIn("python3", command[image_index + 1 :])
        volumes = [command[i + 1] for i, arg in enumerate(command) if arg == "--volume"]
        self.assertTrue(all(not mount.endswith((":z", ":Z")) for mount in volumes))
        self.assertIn(
            str(cli.SOURCE.parents[2]) + ":" + str(cli.SOURCE.parents[2]) + ":ro",
            volumes,
        )

    def test_recovery_rejection_does_not_fetch_credentials(self):
        proof = self.parent / "bad-proof"
        proof.mkdir(mode=0o700)
        with self.assertRaises(OSError):
            cli.recovery(proof)
        self.assertFalse(self.fetches)

    def test_worker_dry_run_receipt_contains_no_credentials_or_raw_responses(self):
        args = self.gate_args()
        args.source_binding = engine.digest(cli.source_hashes())
        args.cli_sha256 = cli.sha(cli.SOURCE)
        args.backup_cipher = self.pin
        args.backup_key = self.pin
        credentials = cli.Credentials(
            io.StringIO(
                json.dumps(
                    {"root_password": "root-fixture", "audit_password": "B" * 32}
                )
            )
        )
        original_read = Path.read_text
        original_is_file = Path.is_file

        def read_text(path, *values, **kwargs):
            if str(path) == "/proc/self/mountinfo":
                return "1 0 0:1 / " + str(cli.SOURCE.parents[2]) + " ro - bind / ro"
            return original_read(path, *values, **kwargs)

        def is_file(path):
            return True if str(path) == "/run/.containerenv" else original_is_file(path)

        with (
            patch.object(cli, "PARENT", self.parent),
            patch.object(cli, "BASELINE", engine.configuration_hash(BASELINE)),
            patch.object(cli, "recovery", return_value={}),
            patch.object(cli, "decrypt_backup"),
            patch.object(cli, "serial_check"),
            patch.object(
                cli,
                "read_json",
                return_value={"responses": {"show configuration": "\n".join(BASELINE)}},
            ),
            patch.object(Path, "read_text", read_text),
            patch.object(Path, "is_file", is_file),
            patch("sys.stdout", new_callable=io.StringIO) as output,
        ):
            self.assertEqual(cli.worker(args, credentials, cli.time.monotonic()), 0)
        receipt = (self.runtime / "cli-receipt.json").read_text()
        self.assertNotIn("root-fixture", receipt + output.getvalue())
        self.assertNotIn("B" * 32, receipt + output.getvalue())
        self.assertNotIn("show running-config", receipt)
        self.assertNotIn("responses", receipt)
        self.assertFalse(
            (self.parent / "brocade-persistence-ledger" / "pending.json").exists()
        )
        self.assertEqual(json.loads(receipt)["status"], "dry_run_passed")

    def test_credentials_are_lazy_and_single_identity(self):
        stream = io.StringIO(
            json.dumps(
                {"root_password": "root-secret", "audit_password": "audit-secret"}
            )
        )
        credentials = cli.Credentials(stream)
        self.assertEqual(stream.tell(), 0)
        self.assertEqual(credentials.get("audit"), "audit-secret")
        self.assertEqual(credentials.get("root"), "root-secret")
        with self.assertRaises(KeyError):
            credentials.get("writer")


if __name__ == "__main__":
    unittest.main()
