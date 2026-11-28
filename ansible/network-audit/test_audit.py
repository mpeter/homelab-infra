"""Offline prerequisite and private-capture checks with synthetic inputs."""

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("test module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load("run-audit")
capture = load("capture")
VERSION = (
    "SW: Version 08.0.30uT7f3\n"
    "  HW: Stackable ICX6610-48-HPOE\n"
    "UNIT 1: SL 1: ICX6610-48P POE 48-port Management Module\n"
    "UNIT 1: SL 2: ICX6610-QSFP 10-port 160G Module\n"
    "UNIT 1: SL 3: ICX6610-8-port Dual Mode(SFP/SFP+) Module\n"
    " The system : started=cold start\t \n"
)
CONFIGURATION = "ver 08.0.30uT7f3\n!\nhostname synthetic\nend\n"


def responses():
    return [
        {"item": command, "stdout": stdout}
        for command, stdout in zip(
            capture.COMMANDS, [VERSION, CONFIGURATION, CONFIGURATION], strict=True
        )
    ]


class AuditTests(unittest.TestCase):
    def test_missing_identity_stops_before_process(self):
        for env in [
            {},
            {"BROCADE_AUDIT_USER": "root", "BROCADE_AUDIT_PASSWORD": "synthetic"},
        ]:
            with (
                self.subTest(env=list(env)),
                patch.dict(os.environ, env, clear=True),
                patch.object(runner.subprocess, "run") as process,
            ):
                self.assertEqual(runner.main(), 2)
                process.assert_not_called()

    def test_missing_verification_and_key_stop_before_process(self):
        base = {"BROCADE_AUDIT_USER": "audit", "BROCADE_AUDIT_PASSWORD": "synthetic"}
        for addition in [
            {},
            {"BROCADE_AUDIT_IDENTITY_VERIFIED": "yes"},
            {
                "BROCADE_AUDIT_IDENTITY_VERIFIED": "yes",
                "BROCADE_SERVER_KEY_VERIFIED": "yes",
                "BROCADE_KNOWN_HOSTS": "/missing/known_hosts",
            },
        ]:
            with (
                self.subTest(fields=list(addition)),
                patch.dict(os.environ, base | addition, clear=True),
                patch.object(runner.subprocess, "run") as process,
            ):
                self.assertEqual(runner.main(), 2)
                process.assert_not_called()

    def test_private_transport_preparation(self):
        from paramiko import RSAKey

        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            parent.chmod(0o700)
            key = RSAKey.generate(1024)
            pin = parent / "known_hosts"
            pin.write_text(f"{runner.HOST} ssh-rsa {key.get_base64()}\n")
            pin.chmod(0o600)
            env = {
                "BROCADE_AUDIT_USER": "audit",
                "BROCADE_AUDIT_PASSWORD": "synthetic",
                "BROCADE_AUDIT_IDENTITY_VERIFIED": "yes",
                "BROCADE_SERVER_KEY_VERIFIED": "yes",
                "BROCADE_KNOWN_HOSTS": str(pin),
                "BROCADE_RUNTIME_PRIVATE": str(parent),
                "SSH_AUTH_SOCK": "/synthetic/agent",
                "PATH": "/malicious/executables",
                "ANSIBLE_HOST_KEY_CHECKING": "False",
            }
            runtime, child = runner.prepare(env)
            self.assertNotIn("SSH_AUTH_SOCK", child)
            self.assertEqual(child["PATH"], "/usr/local/bin:/usr/bin:/bin")
            self.assertEqual(child["ANSIBLE_HOST_KEY_CHECKING"], "True")
            self.assertEqual(child["ANSIBLE_HOST_KEY_AUTO_ADD"], "False")
            self.assertEqual(
                (runtime / ".ssh/known_hosts").read_text(), pin.read_text()
            )
            self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
            self.assertIn("ssh_type = paramiko", (runtime / "ansible.cfg").read_text())
            config = (runtime / "ansible.cfg").read_text()
            self.assertIn(f"cliconf_plugins = {HERE / 'cliconf_plugins'}", config)
            self.assertIn(f"terminal_plugins = {HERE / 'terminal_plugins'}", config)
            self.assertEqual(child["BROCADE_AUDIT_USER"], "audit")
            self.assertEqual(child["BROCADE_AUDIT_PASSWORD"], "synthetic")
            self.assertEqual(child["ANSIBLE_REMOTE_TEMP"], str(runtime / "remote-tmp"))
            pin.write_text("192.0.2.1 ssh-rsa " + key.get_base64() + "\n")
            with self.assertRaises(runner.PrerequisiteError):
                runner.prepare(env)
            pin.write_text(f"{runner.HOST} ssh-rsa invalid\n")
            with self.assertRaises(runner.PrerequisiteError):
                runner.prepare(env)

    def test_parent_traversal_stops_before_process(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            parent.chmod(0o700)
            (parent / "child").mkdir(mode=0o700)
            pin = parent / "known_hosts"
            pin.write_text("synthetic invalid key, never parsed")
            pin.chmod(0o600)
            env = {
                "BROCADE_AUDIT_USER": "audit",
                "BROCADE_AUDIT_PASSWORD": "synthetic",
                "BROCADE_AUDIT_IDENTITY_VERIFIED": "yes",
                "BROCADE_SERVER_KEY_VERIFIED": "yes",
                "BROCADE_KNOWN_HOSTS": str(pin),
                "BROCADE_RUNTIME_PRIVATE": str(parent / "child/.."),
            }
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(runner.subprocess, "run") as process,
            ):
                self.assertEqual(runner.main(), 2)
                process.assert_not_called()
            results = responses()
            with self.assertRaises(ValueError):
                capture.store(results, parent / "child/../audit-capture.json")
            self.assertFalse((parent / "audit-capture.json").exists())

    def test_failed_process_keeps_diagnostics_private(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            runtime.chmod(0o700)
            terminal = io.StringIO()
            result = subprocess.CompletedProcess(
                [], 2, stdout=b"sensitive-fixture", stderr=b"private-error-fixture"
            )
            with (
                patch.object(runner, "prepare", return_value=(runtime, {})),
                patch.object(runner.subprocess, "run", return_value=result),
                patch.object(runner.sys, "stdout", terminal),
            ):
                self.assertEqual(runner.main(), 2)
            self.assertNotIn("sensitive-fixture", terminal.getvalue())
            self.assertNotIn("private-error-fixture", terminal.getvalue())
            path = runtime / "audit-process-output.json"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                json.loads(path.read_text())["stdout"], "sensitive-fixture"
            )

    def test_real_launcher_negative_execution(self):
        result = subprocess.run(
            ["/usr/bin/python3", str(HERE / "run-audit.py")],
            env={"PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("before transport", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_exclusive_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            parent.chmod(0o700)
            path = parent / "audit-capture.json"
            results = responses()
            capture.store(results, path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(len(json.loads(path.read_text())), 3)
            self.assertEqual(
                json.loads(path.read_text()),
                [
                    {"command": result["item"], "stdout": result["stdout"]}
                    for result in results
                ],
            )
            with self.assertRaises(FileExistsError):
                capture.store(results, path)

    def test_capture_rejects_bad_results(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            for results in [
                [],
                [{"item": "configure terminal", "stdout": "synthetic"}] * 3,
                [{"item": command, "stdout": ""} for command in capture.COMMANDS],
                [
                    {"item": command, "stdout": "synthetic", "failed": True}
                    for command in capture.COMMANDS
                ],
            ]:
                with self.subTest(results=len(results)), self.assertRaises(ValueError):
                    capture.store(results, path)
                self.assertFalse(path.exists())

    def test_capture_accepts_complete_start_footers(self):
        for footer in [
            "The system : started=cold start",
            "The system : started=warm start",
            'The system : started=warm start  reloaded=by "reload"',
            'The system : started=warm start\t reloaded=by "reload"',
            'The system : started=warm start         reloaded=by "reload"',
        ]:
            with (
                self.subTest(footer=footer),
                tempfile.TemporaryDirectory() as directory,
            ):
                path = Path(directory) / "audit-capture.json"
                results = responses()
                version = VERSION.rsplit("\n", 2)[0] + "\n" + footer + "\n"
                results[0]["stdout"] = version
                capture.store(results, path)
                self.assertEqual(json.loads(path.read_text())[0]["stdout"], version)

    def test_capture_rejects_unknown_or_truncated_start_footers(self):
        suffix = '  reloaded=by "reload"'
        footers = [
            "The system : started=cold start" + suffix,
            'The system : started=warm start  reloaded=by "unknown"',
            "The system : started=warm start unexpected",
            'The system : started=warm start  reloaded=by "reload" unexpected',
            "The system : started=warm star",
            'The system : started=warm startreloaded=by "reload"',
            'The system : started=warm start\nreloaded=by "reload"',
            *[
                "The system : started=warm start" + suffix[:length]
                for length in range(3, len(suffix))
            ],
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            for footer in footers:
                results = responses()
                results[0]["stdout"] = VERSION.rsplit("\n", 2)[0] + "\n" + footer + "\n"
                with (
                    self.subTest(footer=footer),
                    self.assertRaisesRegex(ValueError, "incomplete version response"),
                ):
                    capture.store(results, path)
                self.assertFalse(path.exists())

    def test_capture_rejects_incomplete_or_mismatched_responses(self):
        cases = [
            (0, "SW: Version 08.0.30uT7f3\n"),
            (0, VERSION.replace(" The system : started=cold start\t \n", "")),
            (0, VERSION.replace("08.0.30uT7f3", "08.0.30uT7f2")),
            (0, VERSION.replace("ICX6610-48P", "ICX6610-24P")),
            (0, VERSION + "unexpected trailing output\n"),
            (1, CONFIGURATION.replace("end\n", "")),
            (2, CONFIGURATION.replace("ver 08.0.30uT7f3\n", "")),
            (2, CONFIGURATION.replace("08.0.30uT7f3", "08.0.30uT7f2")),
            (1, CONFIGURATION + "hostname after-end\n"),
            (1, CONFIGURATION.replace("!", "end")),
            (1, "unknown header\n" + CONFIGURATION),
            (2, CONFIGURATION + CONFIGURATION),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            for index, stdout in cases:
                results = responses()
                results[index]["stdout"] = stdout
                with (
                    self.subTest(command=index, stdout=stdout),
                    self.assertRaises(ValueError),
                ):
                    capture.store(results, path)
                self.assertFalse(path.exists())

    def test_capture_rejects_errors_and_pager_residue_in_every_command(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            for index in range(3):
                for residue in (
                    "% Invalid input\n",
                    "Permission denied\n",
                    "--More--\n",
                    "-- More --\n",
                    "\x00",
                ):
                    results = responses()
                    results[index]["stdout"] = residue + results[index]["stdout"]
                    with (
                        self.subTest(command=index, residue=residue),
                        self.assertRaises(ValueError),
                    ):
                        capture.store(results, path)
                    self.assertFalse(path.exists())

    def test_capture_preserves_raw_indentation_and_allows_unsaved_account(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            results = responses()
            results[0]["stdout"] = VERSION.replace(" : ", "\t: ").replace("\n", "\r\n")
            results[1]["stdout"] = (
                "Current configuration:\r\n!\r\nver 08.0.30uT7f3\r\n"
                "username homelab_audit privilege 5 password synthetic\r\n"
                "interface ethernet 1/1/1\r\n\tport-name synthetic\r\nend\r\n"
            )
            results[2]["stdout"] = (
                "Startup-config data location is flash memory\n"
                "Startup configuration:\n" + CONFIGURATION
            )
            capture.store(results, path)
            stored = json.loads(path.read_text())
            self.assertEqual(stored[1]["stdout"], results[1]["stdout"])
            self.assertNotEqual(stored[1]["stdout"], stored[2]["stdout"])

    def test_complete_erased_pagers_are_retained_in_private_raw_capture(self):
        erased = capture.PAGER + "\x08 \x08" * len(capture.PAGER)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            results = responses()
            for result in results:
                result["stdout"] = erased + result["stdout"]
            capture.store(results, path)
            stored = json.loads(path.read_text())
            for expected, actual in zip(results, stored, strict=True):
                self.assertEqual(expected["stdout"], actual["stdout"])

    def test_partial_unknown_and_over_limit_pagers_are_rejected(self):
        erased = capture.PAGER + "\x08 \x08" * len(capture.PAGER)
        for invalid in (
            capture.PAGER,
            erased[:-1],
            capture.PAGER + "\x08 \x08" * (len(capture.PAGER) - 1),
            erased + "\x08 \x08",
            "\x08",
            capture.PAGER.replace("Space", "space") + "\x08 \x08" * len(capture.PAGER),
            erased * (capture.PAGER_LIMIT + 1),
        ):
            with self.subTest(pager=invalid), self.assertRaises(ValueError):
                capture.validate([VERSION, invalid + CONFIGURATION, CONFIGURATION])

    def test_playbook_pager_contract_matches_capture(self):
        play = yaml.safe_load((HERE / "audit.yml").read_text())[0]
        self.assertEqual(play["vars"]["audit_pager"], capture.PAGER)
        self.assertEqual(play["vars"]["audit_pager_limit"], capture.PAGER_LIMIT)
        reads = play["tasks"][0]["block"][1]["ansible.netcommon.cli_command"]
        self.assertIs(reads["newline"], False)
        self.assertIs(reads["check_all"], True)
        self.assertIn("\\Z", reads["prompt"])

    def test_capture_rejects_reordered_command_results(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "audit-capture.json"
            results = responses()
            results[1], results[2] = results[2], results[1]
            with self.assertRaises(ValueError):
                capture.store(results, path)
            self.assertFalse(path.exists())

    def test_capture_rejects_unsafe_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            results = responses()
            parent.chmod(0o755)
            with self.assertRaises(ValueError):
                capture.store(results, parent / "audit-capture.json")
            parent.chmod(0o700)
            (parent / "link").symlink_to(parent, target_is_directory=True)
            with self.assertRaises(ValueError):
                capture.store(results, parent / "link/audit-capture.json")


if __name__ == "__main__":
    unittest.main()
