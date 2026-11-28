"""Saved evidence inspection fails closed without transport or admission."""

import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import exercise_admission as inspection

VERSION = (
    "SW: Version 08.0.30uT7f3\n"
    "UNIT 1: SL 1: ICX6610-48P POE Management Module\n"
    "The system : started=cold start"
)
CONFIG = (
    "ver 08.0.30uT7f3\n"
    "username root password opaque-root-fixture\n"
    "username homelab_audit privilege 5 password opaque-audit-fixture\n"
    "vlan 1\n tagged ethe 1/1/48\nend"
)
BRIEF = (
    "Port Link State Dupl Speed Trunk Tag Pvid Pri MAC Name\n"
    + "\n".join(
        f"{name} Down None None None None No 1 0 aaaa.bbbb.cccc"
        for name in sorted(inspection.PHYSICAL_PORTS)
    )
    + "\nmgmt1 Down None None None None No None 0 aaaa.bbbb.cccc"
)
MACS = (
    "Total active entries from all ports = 2\n"
    "MAC-Address Port Type Index VLAN\n"
    "aaaa.bbbb.0001 1/1/1 Dynamic 1 1\n"
    "aaaa.bbbb.0002 1/2/1 Dynamic 2 1"
)
DETAIL = (
    "GigabitEthernet1/1/47 is down, line protocol is down\n"
    "Not member of any active trunks\nNot member of any configured trunks\n"
    "No port name\nEgress queues:\n"
    "Queue counters    Queued packets    Dropped Packets\n"
    + "\n".join(f"{number} 0 0" for number in range(8))
)


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.runtime = Path(self.folder.name)
        self.captures = self.runtime / "audit-captures"
        self.captures.mkdir(mode=0o700)
        self.evidence = self.runtime / "evidence.json"
        self.responses = dict(
            zip(
                inspection.COMMANDS,
                (VERSION, CONFIG, CONFIG, BRIEF, MACS, DETAIL),
                strict=True,
            )
        )
        self.payload = {
            "schema": 1,
            "host": inspection.engine.HOST,
            "model": inspection.engine.MODEL,
            "release": inspection.engine.RELEASE,
            "identity": "homelab_audit",
            "accepted_host_key_fingerprint": inspection.engine.FINGERPRINT,
            "selected_port": inspection.PORT,
            "commands": list(inspection.COMMANDS),
            "expected_execution_environment_sha256": inspection.EE_DIGEST,
            "source_sha256": dict(inspection.observation.collector.SOURCE_SHA256),
            "captures_directory": "/container/audit-captures",
            "responses": self.responses,
            "terminal_boundaries_complete": True,
            "observed_at": "2026-10-09T01:00:00+00:00",
            "completed_at": "2026-10-09T01:01:00+00:00",
        }
        self.write_captures()

    def write_captures(self):
        raw = [
            b"SSH@headwater>",
            b"enable\r\nUser Name:",
            b"homelab_audit\r\nPassword:",
            b"\r\nSSH@headwater#",
        ]
        raw.extend(
            (command + "\r\n" + self.responses[command] + "\r\nSSH@headwater#").encode()
            for command in inspection.COMMANDS
        )
        hashes = {}
        for index, data in enumerate(raw, 1):
            name = f"capture-{index:02}.txt"
            path = self.captures / name
            path.write_bytes(data)
            path.chmod(0o600)
            hashes[name] = hashlib.sha256(data).hexdigest()
        self.payload["raw_capture_sha256"] = hashes
        self.write_payload()
        return b"".join(raw)

    def write_payload(self):
        self.evidence.write_text(json.dumps(self.payload))
        self.evidence.chmod(0o600)

    def check(self):
        return inspection.check_evidence(self.evidence, self.captures)

    def test_complete_collector_snapshot_reports_facts_but_stays_blocked(self):
        report = self.check()
        self.assertIs(report["saved_evidence_inspection_passed"], True)
        self.assertEqual(report["status"], "draft_blocked")
        self.assertFalse(report["admitted"])
        self.assertFalse(report["execute_available"])
        self.assertFalse(report["actual_execution_environment_verified"])
        self.assertEqual(
            report["saved_unused_port_observations"]["physical_port_rows"], 66
        )
        self.assertEqual(
            report["saved_unused_port_observations"]["learned_mac_rows"], 2
        )
        self.assertEqual(
            report["baseline_running_sha256"], report["baseline_startup_sha256"]
        )
        self.assertTrue(report["capture_directory_relocated"])
        self.assertEqual(
            report["external_gates_not_verified_by_this_check"],
            list(inspection.EXTERNAL_GATES),
        )
        self.assertNotIn("opaque-root", json.dumps(report))
        self.assertNotIn("aaaa.bbbb", json.dumps(report))

    def test_observer_source_and_wire_must_bind_complete_actual_captures(self):
        raw = self.write_captures()
        wire = self.captures / "received.raw"
        wire.write_bytes(raw)
        wire.chmod(0o600)
        self.payload["observation_source_sha256"] = dict(
            inspection.observation.SOURCE_SHA256
        )
        self.payload["wire_capture"] = {
            "path": "/container/audit-captures/received.raw",
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        self.write_payload()
        self.assertEqual(self.check()["capture_provenance"], "reviewed_observation")
        wire.write_bytes(raw + b"unbound extra wire")
        self.payload["wire_capture"]["sha256"] = hashlib.sha256(
            wire.read_bytes()
        ).hexdigest()
        self.write_payload()
        with self.assertRaisesRegex(inspection.Rejected, "wire capture differs"):
            self.check()

    def test_old_capture_source_cannot_be_relabelled_as_current(self):
        self.payload["source_sha256"]["capture"] = (
            "df1a689766ece8cec582f3e0f051818d00f94cf1fc34140b2b9586eac978e6e5"
        )
        self.write_payload()
        with (
            patch.object(inspection, "unused_observations") as parse,
            self.assertRaisesRegex(inspection.engine.Rejected, "evidence source drift"),
        ):
            self.check()
        parse.assert_not_called()

    def test_old_observer_dependencies_cannot_claim_current_provenance(self):
        old = {
            "capture": "df1a689766ece8cec582f3e0f051818d00f94cf1fc34140b2b9586eac978e6e5",
            "engine": "f380b06dacfa9de161299cbaace29c371dec15358655c1660e164afc746af6a1",
            "observation": "29e19869d7b5cb54c199b343e6c4e486f12e57b07da686cab9d78790fc084201",
        }
        for name, digest in old.items():
            with self.subTest(source=name):
                self.payload["observation_source_sha256"] = dict(
                    inspection.observation.SOURCE_SHA256
                )
                self.payload["observation_source_sha256"][name] = digest
                self.write_payload()
                with self.assertRaisesRegex(
                    inspection.Rejected, "observation source provenance mismatch"
                ):
                    self.check()
        self.payload["observation_source_sha256"] = dict(
            inspection.observation.SOURCE_SHA256
        )
        self.payload["source_sha256"]["capture"] = old["capture"]
        self.write_payload()
        with self.assertRaisesRegex(
            inspection.engine.Rejected, "evidence source drift"
        ):
            self.check()

    def test_unbound_provenance_image_identity_and_port_rejected(self):
        mutations = (
            ("identity", "root"),
            ("selected_port", "1/1/48"),
            ("expected_execution_environment_sha256", "0" * 64),
            ("source_sha256", {}),
            ("observation_source_sha256", {}),
            ("terminal_boundaries_complete", False),
        )
        for key, value in mutations:
            old = self.payload.get(key)
            self.payload[key] = value
            self.write_payload()
            with self.subTest(key=key), self.assertRaises(Exception):
                self.check()
            if old is None:
                self.payload.pop(key)
            else:
                self.payload[key] = old

    def test_boolean_external_gate_claims_never_admit(self):
        self.payload.update(
            reserved_use_reviewed=True,
            unused_port_verified=True,
            task_7_4_complete=True,
            restore_verified=True,
            admitted=True,
        )
        self.write_payload()
        report = self.check()
        self.assertEqual(
            report["external_gates_not_verified_by_this_check"],
            list(inspection.EXTERNAL_GATES),
        )
        self.assertFalse(report["admitted"])
        self.assertFalse(report["task_7_4_complete"])

    def test_canonical_saved_baseline_required(self):
        for running, startup in (
            (CONFIG.replace("vlan 1", "vlan 2"), CONFIG),
            (
                CONFIG.replace("privilege 5", "privilege 4"),
                CONFIG.replace("privilege 5", "privilege 4"),
            ),
            (
                CONFIG.replace(
                    "end", "username homelab_writer privilege 4 password fixture\nend"
                ),
                CONFIG.replace(
                    "end", "username homelab_writer privilege 4 password fixture\nend"
                ),
            ),
            (
                CONFIG.replace("end", "interface ethernet 1/1/47\nend"),
                CONFIG.replace("end", "interface ethernet 1/1/47\nend"),
            ),
            (CONFIG.replace("end", "bad-tail"), CONFIG),
        ):
            self.responses["show running-config"] = running
            self.responses["show configuration"] = startup
            self.write_captures()
            with self.assertRaises(Exception):
                self.check()

    def test_hash_tamper_missing_and_unexpected_capture_rejected(self):
        path = self.captures / "capture-10.txt"
        original = path.read_bytes()
        path.write_bytes(original + b"tamper")
        with self.assertRaisesRegex(inspection.Rejected, "hash mismatch"):
            self.check()
        path.unlink()
        with self.assertRaisesRegex(inspection.Rejected, "missing"):
            self.check()
        path.write_bytes(original)
        path.chmod(0o600)
        extra = self.captures / "capture-11.txt"
        extra.write_bytes(b"extra")
        extra.chmod(0o600)
        with self.assertRaisesRegex(inspection.Rejected, "unexpected"):
            self.check()

    def test_payload_response_cannot_disagree_with_raw_capture(self):
        self.responses["show mac-address"] = MACS.replace(" = 2", " = 0")
        self.write_payload()
        with self.assertRaisesRegex(inspection.Rejected, "response differs"):
            self.check()

    def test_raw_controls_errors_and_extra_prompts_rejected_even_rehashed(self):
        path = self.captures / "capture-10.txt"
        for raw in (
            b"show interfaces ethernet 1/1/47\r\n% denied\rfixture\r\nSSH@headwater#",
            b"show interfaces ethernet 1/1/47\r\n\x7ffixture\r\nSSH@headwater#",
            b"show interfaces ethernet 1/1/47\r\nfixture\r\nSSH@headwater#\r\nSSH@headwater#",
        ):
            path.write_bytes(raw)
            self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(
                raw
            ).hexdigest()
            self.write_payload()
            with self.assertRaises(inspection.Rejected):
                self.check()

    def test_complete_erased_pager_after_terminal_rejected_even_rehashed(self):
        path = self.captures / "capture-10.txt"
        pager = inspection.observation.collector.capture.PAGER
        raw = path.read_bytes() + (pager + "\x08 \x08" * len(pager)).encode()
        path.write_bytes(raw)
        self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(raw).hexdigest()
        self.write_payload()
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_sgr_prefixed_terminal_cannot_hide_trailing_erased_pager(self):
        path = self.captures / "capture-10.txt"
        pager = inspection.observation.collector.capture.PAGER
        raw = path.read_bytes().replace(b"SSH@headwater#", b"\x1b[0mSSH@headwater#")
        raw += (pager + "\x08 \x08" * len(pager)).encode()
        path.write_bytes(raw)
        self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(raw).hexdigest()
        self.write_payload()
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_sgr_split_denial_cannot_pass_even_with_matching_payload_and_hash(self):
        self.responses[inspection.COMMANDS[-1]] = DETAIL.replace(
            "Egress queues:", "Permission denied\nEgress queues:"
        )
        self.write_captures()
        path = self.captures / "capture-10.txt"
        raw = path.read_bytes().replace(
            b"Permission denied", b"Permission \x1b[0mdenied"
        )
        path.write_bytes(raw)
        self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(raw).hexdigest()
        self.write_payload()
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_shared_terminal_validator_rejects_sgr_split_error_at_each_stage(self):
        for prefix, terminal in (
            (b"", b"SSH@headwater>"),
            (b"enable\r\n", b"User Name:"),
            (b"show version\r\n", b"SSH@headwater#"),
        ):
            raw = prefix + b"Permission \x1b[0mdenied\r\n" + terminal
            with (
                self.subTest(terminal=terminal),
                self.assertRaises(inspection.Rejected),
            ):
                inspection._terminal(raw)

    def test_selected_brief_name_contradicting_config_and_detail_rejected(self):
        self.responses["show interfaces brief"] = BRIEF.replace(
            "1/1/47 Down None None None None No 1 0 aaaa.bbbb.cccc",
            "1/1/47 Down None None None None No 1 0 aaaa.bbbb.cccc reserved-purpose",
        )
        self.write_captures()
        with self.assertRaisesRegex(
            inspection.Rejected, "contradictory interface name"
        ):
            self.check()

    def test_complete_erased_pager_before_terminal_allowed(self):
        path = self.captures / "capture-10.txt"
        pager = inspection.observation.collector.capture.PAGER
        erased = (pager + "\x08 \x08" * len(pager)).encode()
        raw = path.read_bytes().replace(b"Egress queues:", erased + b"Egress queues:")
        path.write_bytes(raw)
        self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(raw).hexdigest()
        self.write_payload()
        self.assertFalse(self.check()["admitted"])

    def test_wrong_auth_identity_rejected_even_rehashed(self):
        path = self.captures / "capture-03.txt"
        raw = b"root\r\nPassword:"
        path.write_bytes(raw)
        self.payload["raw_capture_sha256"][path.name] = hashlib.sha256(raw).hexdigest()
        self.write_payload()
        with self.assertRaisesRegex(inspection.Rejected, "own audit authentication"):
            self.check()

    def test_private_paths_symlinks_hardlinks_and_modes_rejected(self):
        self.evidence.chmod(0o644)
        with self.assertRaises(inspection.Rejected):
            self.check()
        self.evidence.chmod(0o600)
        link = self.runtime / "evidence-link"
        link.symlink_to(self.evidence)
        with self.assertRaises(inspection.Rejected):
            inspection.check_evidence(link, self.captures)
        link.unlink()
        os.link(self.evidence, link)
        with self.assertRaises(inspection.Rejected):
            self.check()
        link.unlink()
        self.captures.chmod(0o755)
        with self.assertRaises(inspection.Rejected):
            self.check()
        self.captures.chmod(0o700)
        path = self.captures / "capture-10.txt"
        raw = path.read_bytes()
        path.unlink()
        target = self.runtime / "capture-target"
        target.write_bytes(raw)
        target.chmod(0o600)
        path.symlink_to(target)
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_interface_active_duplicate_and_incomplete_tables_rejected(self):
        for text in (
            BRIEF.replace("1/1/47 Down", "1/1/47 Up"),
            BRIEF.replace(
                "1/1/47 Down None None None None No 1 0 aaaa.bbbb.cccc\n", ""
            ),
            BRIEF + "\n1/1/47 Down None None None None No 1 0 aaaa.bbbb.cccc",
            BRIEF.replace("Port Link State", "unknown header"),
        ):
            self.responses["show interfaces brief"] = text
            self.write_captures()
            with self.assertRaises(inspection.Rejected):
                self.check()

    def test_mac_active_truncated_duplicate_and_unknown_rows_rejected(self):
        for text in (
            MACS.replace("1/1/1 Dynamic", "1/1/47 Dynamic"),
            MACS.replace(" = 2", " = 3"),
            MACS + "\naaaa.bbbb.0001 1/1/1 Dynamic 1 1",
            MACS + "\nunknown row",
        ):
            self.responses["show mac-address"] = text
            self.write_captures()
            with self.assertRaises(inspection.Rejected):
                self.check()

    def test_complete_detail_required_with_nonzero_historical_counters_allowed(self):
        self.responses[inspection.COMMANDS[-1]] = DETAIL.replace("7 0 0", "7 100 20")
        self.write_captures()
        self.assertFalse(self.check()["admitted"])
        for text in (
            DETAIL.replace(
                "is down, line protocol is down", "is up, line protocol is up"
            ),
            DETAIL.rsplit("\n", 1)[0],
            DETAIL.replace("No port name\n", ""),
        ):
            self.responses[inspection.COMMANDS[-1]] = text
            self.write_captures()
            with self.assertRaises(inspection.Rejected):
                self.check()

    def test_timestamps_are_visible_without_invented_expiration(self):
        self.payload["observed_at"] = "2000-01-01T01:00:00+00:00"
        self.payload["completed_at"] = "2000-01-01T01:01:00+00:00"
        self.write_payload()
        report = self.check()
        self.assertEqual(report["observed_at"], self.payload["observed_at"])
        self.assertFalse(report["admitted"])
        self.payload["completed_at"] = "1999-01-01T01:01:00+00:00"
        self.write_payload()
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_duplicate_json_and_recorded_path_traversal_rejected(self):
        self.evidence.write_text('{"schema":1,"schema":1}')
        with self.assertRaises(inspection.Rejected):
            self.check()
        self.payload["captures_directory"] = "/container/../audit-captures"
        self.write_payload()
        with self.assertRaises(inspection.Rejected):
            self.check()

    def test_cli_reports_blocked_draft_and_never_offers_execute(self):
        stdout = io.StringIO()
        with (
            patch.object(
                inspection.sys,
                "argv",
                [
                    "inspection",
                    "--check",
                    "--evidence",
                    str(self.evidence),
                    "--captures",
                    str(self.captures),
                ],
            ),
            patch.object(inspection.sys, "stdout", stdout),
        ):
            self.assertEqual(inspection.main(), 0)
        self.assertFalse(json.loads(stdout.getvalue())["execute_available"])
        stderr = io.StringIO()
        with (
            patch.object(
                inspection.sys,
                "argv",
                ["inspection", "--execute", "private-secret-fixture"],
            ),
            patch.object(inspection.sys, "stderr", stderr),
        ):
            self.assertEqual(inspection.main(), 2)
        self.assertNotIn("private-secret-fixture", stderr.getvalue())

    def test_wire_artifact_requires_own_observer_provenance(self):
        self.payload["wire_capture"] = {
            "path": "/container/audit-captures/received.raw",
            "sha256": "0" * 64,
        }
        self.write_payload()
        with self.assertRaisesRegex(inspection.Rejected, "requires observer"):
            self.check()

    def test_six_command_only_captures_do_not_prove_own_audit_enable(self):
        self.payload["raw_capture_sha256"] = {
            f"capture-{number:02}.txt": "0" * 64 for number in range(1, 7)
        }
        self.write_payload()
        with self.assertRaisesRegex(inspection.Rejected, "authentication captures"):
            self.check()

    def test_source_drift_during_inspection_cannot_emit_report(self):
        source = inspection._BASE / "exercise_observation.py"
        original_hash = inspection._SOURCES[source]
        original_parser = inspection.unused_observations

        def parse(responses):
            result = original_parser(responses)
            inspection._SOURCES[source] = "0" * 64
            return result

        try:
            with (
                patch.object(inspection, "unused_observations", side_effect=parse),
                self.assertRaisesRegex(inspection.Rejected, "source drift"),
            ):
                self.check()
        finally:
            inspection._SOURCES[source] = original_hash

    def test_source_drift_prevents_input_read(self):
        with (
            patch.dict(
                inspection._SOURCES,
                {inspection._BASE / "exercise_observation.py": "0" * 64},
            ),
            patch.object(inspection, "_read") as read,
            self.assertRaisesRegex(inspection.Rejected, "source drift"),
        ):
            self.check()
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
