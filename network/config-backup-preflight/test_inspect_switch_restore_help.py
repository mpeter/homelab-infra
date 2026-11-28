"""Offline restore-help boundaries using the existing pinned transport helpers."""

from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "restore_help", Path(__file__).with_name("inspect-switch-restore-help.py")
)
assert SPEC is not None and SPEC.loader is not None
inspector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspector)
PROMPT = "SSH@headwater#"
VERSION = "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE Management Module\nThe system : started=cold start"
CONFIG = "ver 08.0.30uT7f3\nusername root password opaque\nusername homelab_audit privilege 5 password opaque\nend"


class Channel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.chunks = []
        self.sent = []
        self.closed = False

    def sendall(self, value):
        self.sent.append(value)
        self.chunks = list(self.responses.pop(0))
        self.closed = False

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        chunk = self.chunks.pop(0)
        self.closed = not self.chunks
        return chunk


def help_response(command, body="  IP address or hostname", prompt=PROMPT):
    return command[:-1] + "\r\n" + body + "\r\n" + prompt + command[:-1]


def help_replies(commands=inspector.HELP_COMMANDS):
    result = []
    for command in commands:
        result.extend(
            [[help_response(command).encode()], [("^C\r\n" + PROMPT).encode()]]
        )
    return result


def baseline_replies(config=CONFIG):
    return [
        [(command + "\r\n" + body + "\r\n" + PROMPT).encode()]
        for command, body in zip(
            inspector.bootstrap.COMMANDS, (VERSION, config, config)
        )
    ]


class RestoreHelpTests(unittest.TestCase):
    def console(self, folder, responses):
        return inspector.bootstrap.Console(Channel(responses), "unused", Path(folder))

    def setup_private(self, parent):
        parent.chmod(0o700)
        runtime = parent / "runtime"
        runtime.mkdir(mode=0o700)
        ledger = parent / "brocade-persistence-ledger"
        ledger.mkdir(mode=0o700)
        lock = ledger / "lock"
        lock.touch(mode=0o600)
        return runtime, ledger, lock, {"BROCADE_RUNTIME_PRIVATE": str(parent)}

    def run_inspection(
        self, runtime, console, env, baseline_hash=None, *, export_help=False
    ):
        @contextmanager
        def session(*args, **kwargs):
            self.assertEqual(kwargs["user"], "root")
            self.assertIsInstance(kwargs["payload"], inspector.syntax.RootInput)
            yield console, None

        digest = baseline_hash or inspector.baseline_digest(CONFIG.splitlines())
        with (
            patch.object(inspector.bootstrap, "session", session),
            patch.object(inspector.syntax, "BASELINE_SHA256", digest),
        ):
            return inspector.inspect(
                Path("unused"), runtime, env, export_help=export_help
            )

    def test_real_baseline_reads_fixed_help_no_cr_and_private_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            console = self.console(
                runtime, baseline_replies() + help_replies() + baseline_replies()
            )
            result = self.run_inspection(runtime, console, env)
            self.assertEqual(
                inspector.HELP_COMMANDS,
                (
                    "copy ?",
                    "copy tftp ?",
                    "copy tftp startup-config ?",
                    "copy tftp startup-config 192.168.0.250 ?",
                ),
            )
            reads = [command + "\r" for command in inspector.bootstrap.COMMANDS]
            help_sends = [
                v for command in inspector.HELP_COMMANDS for v in (command, "\x03")
            ]
            self.assertEqual(console.channel.sent, reads + help_sends + reads)
            for command in console.channel.sent[3:-3]:
                self.assertNotIn("\r", command)
                self.assertNotIn("\n", command)
            self.assertTrue(result["restore_help_available"])
            for key in (
                "transfer_verified",
                "rescue_verified",
                "restore_verified",
                "task_7_2_complete",
            ):
                self.assertFalse(result[key])
            self.assertNotIn("help", result)
            evidence_path = runtime / "restore-help-evidence.json"
            evidence = json.loads(evidence_path.read_text())
            self.assertEqual(evidence_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)
            self.assertEqual(evidence["queries"], list(inspector.HELP_COMMANDS))
            self.assertEqual(
                evidence["before_baseline_sha256"], evidence["after_baseline_sha256"]
            )
            self.assertEqual(evidence["source_sha256"], inspector.SOURCE_SHA256)
            self.assertEqual(
                evidence["expected_execution_environment_sha256"],
                inspector.syntax.collector.EE_DIGEST,
            )
            self.assertEqual(len(evidence["raw_capture_sha256"]), 14)
            for name, digest in evidence["raw_capture_sha256"].items():
                path = runtime / name
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(digest, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_export_mode_fixed_queries_baselines_and_private_receipt(self):
        commands = (
            "copy startup-config ?",
            "copy startup-config tftp ?",
            "copy startup-config tftp 192.168.0.250 ?",
        )
        self.assertEqual(inspector.EXPORT_HELP_COMMANDS, commands)
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            console = self.console(
                runtime,
                baseline_replies() + help_replies(commands) + baseline_replies(),
            )
            result = self.run_inspection(runtime, console, env, export_help=True)
            expected = [c + "\r" for c in inspector.bootstrap.COMMANDS]
            self.assertEqual(
                console.channel.sent,
                expected + [x for c in commands for x in (c, "\x03")] + expected,
            )
            self.assertTrue(result["export_help_available"])
            self.assertFalse(result["restore_help_available"])
            self.assertEqual(result["mode"], "export-help")
            self.assertNotIn("help", result)
            for flag in (
                "transfer_verified",
                "restore_verified",
                "rescue_verified",
                "task_7_2_complete",
            ):
                self.assertFalse(result[flag])
            evidence_path = runtime / "export-help-evidence.json"
            evidence = json.loads(evidence_path.read_text())
            self.assertFalse((runtime / "restore-help-evidence.json").exists())
            self.assertEqual(evidence_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(evidence["mode"], "export-help")
            self.assertTrue(evidence["export_help_available"])
            self.assertEqual(evidence["queries"], list(commands))
            self.assertEqual(evidence["source_sha256"], inspector.SOURCE_SHA256)
            self.assertEqual(
                evidence["before_baseline_sha256"], evidence["after_baseline_sha256"]
            )
            self.assertEqual(len(evidence["raw_capture_sha256"]), 12)
            for name, digest in evidence["raw_capture_sha256"].items():
                self.assertEqual(
                    digest, hashlib.sha256((runtime / name).read_bytes()).hexdigest()
                )

    def test_export_baseline_drift_pending_and_source_guard_stop_before_credentials(
        self,
    ):
        for before_drift in (True, False):
            with (
                self.subTest(before=before_drift),
                tempfile.TemporaryDirectory() as folder,
            ):
                runtime, _, _, env = self.setup_private(Path(folder))
                changed = CONFIG.replace("opaque", "changed", 1)
                responses = (
                    baseline_replies(changed)
                    if before_drift
                    else (
                        baseline_replies()
                        + help_replies(inspector.EXPORT_HELP_COMMANDS)
                        + baseline_replies(changed)
                    )
                )
                console = self.console(runtime, responses)
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env, export_help=True)
                self.assertFalse((runtime / "export-help-evidence.json").exists())
                if before_drift:
                    self.assertEqual(
                        console.channel.sent,
                        [c + "\r" for c in inspector.bootstrap.COMMANDS],
                    )
        with tempfile.TemporaryDirectory() as folder:
            runtime, ledger, _, env = self.setup_private(Path(folder))
            (ledger / "pending.json").write_text("pending")
            with patch.object(inspector.bootstrap, "session") as session:
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env, export_help=True)
                session.assert_not_called()
            drift = Path(folder) / "drift.py"
            drift.write_text("different source")
            with (
                patch.dict(inspector.SOURCE_PATHS, {"restore_help_inspector": drift}),
                patch.object(inspector.bootstrap, "session") as session,
            ):
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env, export_help=True)
                session.assert_not_called()

    def test_export_queries_reject_cross_mode_peers_filenames_and_terminators(self):
        with tempfile.TemporaryDirectory() as folder:
            console = self.console(folder, [])
            invalid = (
                list(inspector.HELP_COMMANDS)
                + [
                    "copy startup-config tftp 192.168.0.251 ?",
                    "copy startup-config tftp 192.0.2.1 ?",
                    "copy startup-config tftp 192.168.0.250 filename ?",
                    "copy startup-config tftp 192.168.0.250 filename",
                    "copy running-config ?",
                ]
                + [
                    c + suffix
                    for c in inspector.EXPORT_HELP_COMMANDS
                    for suffix in ("\r", "\n")
                ]
            )
            for command in invalid:
                with (
                    self.subTest(command=command),
                    self.assertRaises(inspector.Rejected),
                ):
                    inspector.help_query(console, command, export_help=True)
            for command in inspector.EXPORT_HELP_COMMANDS:
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, command)
            self.assertEqual(console.channel.sent, [])

    def test_export_fragmented_clear_bounds_and_failed_query_stops(self):
        command = inspector.EXPORT_HELP_COMMANDS[-1]
        for count, accepted in (
            (len(command[:-1]), True),
            (len(command[:-1]) + 1, False),
        ):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as folder:
                clear = "\x08 \x08" * count + "\r\n" + PROMPT
                console = self.console(
                    folder,
                    [
                        [help_response(command).encode()],
                        [bytes([b]) for b in clear.encode()],
                    ],
                )
                if accepted:
                    inspector.help_query(console, command, export_help=True)
                else:
                    with self.assertRaises(inspector.Rejected):
                        inspector.help_query(console, command, export_help=True)
                self.assertEqual(console.channel.sent, [command, "\x03"])
        for raw, clear in (
            (help_response(command, body="Permission denied"), None),
            (help_response(command, prompt="headwater>"), None),
            (help_response(command), "^C\r\n" + PROMPT + "copy"),
        ):
            with (
                self.subTest(raw=raw, clear=clear),
                tempfile.TemporaryDirectory() as folder,
            ):
                runtime, _, _, env = self.setup_private(Path(folder))
                first = inspector.EXPORT_HELP_COMMANDS[0]
                raw = raw.replace(command[:-1], first[:-1])
                replies = [[raw.encode()]] + ([[clear.encode()]] if clear else [])
                console = self.console(runtime, baseline_replies() + replies)
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env, export_help=True)
                self.assertEqual(
                    console.channel.sent[3:], [first] + (["\x03"] if clear else [])
                )
                self.assertFalse((runtime / "export-help-evidence.json").exists())

    def test_unsupported_queries_and_line_terminators_rejected_before_send(self):
        with tempfile.TemporaryDirectory() as folder:
            console = self.console(folder, [])
            for command in (
                "reload ?",
                "reload",
                "copy tftp startup-config",
                "copy tftp startup-config 192.0.2.1",
                "copy tftp startup-config 192.0.2.1 ?",
                "copy tftp startup-config 192.168.0.251 ?",
                "copy tftp startup-config 192.168.0.250",
                "copy tftp startup-config 192.168.0.250 filename ?",
                "copy tftp startup-config 192.168.0.250 ?\r",
                "copy tftp startup-config 192.168.0.250 ?\n",
                "copy ?\r",
                "copy ?\n",
                "configure terminal",
                "write memory",
            ):
                with (
                    self.subTest(command=command),
                    self.assertRaises(inspector.Rejected),
                ):
                    inspector.help_query(console, command)
            self.assertEqual(console.channel.sent, [])

    def test_fragmented_help_and_fresh_ctrl_c_for_every_query(self):
        for command in inspector.HELP_COMMANDS:
            for fragmented in (True, False):
                with (
                    self.subTest(command=command, fragmented=fragmented),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    raw = help_response(command)
                    clear = "^C\r\n" + PROMPT

                    def chunks(text):
                        return (
                            [bytes([b]) for b in text.encode()]
                            if fragmented
                            else [text.encode()]
                        )

                    console = self.console(folder, [chunks(raw), chunks(clear)])
                    self.assertEqual(
                        inspector.help_query(console, command),
                        "  IP address or hostname",
                    )
                    self.assertEqual(console.channel.sent, [command, "\x03"])

    def test_long_query_fragmented_erase_is_bounded_by_fixed_retained_input(self):
        for command in inspector.HELP_COMMANDS[-2:]:
            limit = len(command[:-1])
            self.assertGreater(limit, 13)
            for count, accepted in (
                (limit - 1, True),
                (limit, True),
                (limit + 1, False),
            ):
                with (
                    self.subTest(command=command, count=count),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    raw = "\x08 \x08" * count + "\r\n" + PROMPT
                    console = self.console(
                        folder,
                        [
                            [help_response(command).encode()],
                            [bytes([b]) for b in raw.encode()],
                        ],
                    )
                    if accepted:
                        inspector.help_query(console, command)
                    else:
                        with self.assertRaises(inspector.Rejected):
                            inspector.help_query(console, command)
                    self.assertEqual(console.channel.sent, [command, "\x03"])

    def test_clear_reader_rejects_errors_controls_size_and_delayed_error_with_raw_capture(
        self,
    ):
        fresh = "^C\r\n" + PROMPT
        cases = {
            "denial": ["Permission denied\r\n" + PROMPT],
            "error": ["error: failed\r\n" + PROMPT],
            "pager": ["--More--\r\n" + PROMPT],
            "DEL": ["\x7f\r\n" + PROMPT],
            "embedded BS": ["^C\x08 \x08\r\n" + PROMPT],
            "oversize": ["a" * 65537],
            "queued error": [fresh, "\r\nerror: failed"],
            "delayed error": [fresh],
        }
        for name, chunks in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, [[chunk.encode() for chunk in chunks]])
                console.channel.sendall("\x03")
                delayed = "\r\nPermission denied"

                def arrive_during_quiet_period(delay):
                    self.assertEqual(delay, 0.05)
                    console.channel.chunks.append(delayed.encode())
                    console.channel.closed = False

                if name == "delayed error":
                    with patch.object(
                        inspector.time, "sleep", side_effect=arrive_during_quiet_period
                    ) as quiet:
                        with self.assertRaises(inspector.Rejected):
                            inspector.read_clear(console, inspector.HELP_COMMANDS[-1])
                        quiet.assert_called_once_with(0.05)
                    expected = "".join(chunks) + delayed
                else:
                    with self.assertRaises(inspector.Rejected):
                        inspector.read_clear(console, inspector.HELP_COMMANDS[-1])
                    expected = "".join(chunks)
                capture = Path(folder) / "capture-01.txt"
                self.assertEqual(capture.read_bytes(), expected.encode())
                self.assertEqual(capture.stat().st_mode & 0o777, 0o600)
                self.assertEqual(console.channel.sent, ["\x03"])

    def test_retained_or_stale_or_wrong_prompt_cancellation_rejected(self):
        for clear in (
            PROMPT,
            "^C" + PROMPT,
            "\r\n" + PROMPT + "copy",
            "^C\r\n" + PROMPT + "copy tftp",
            "\r\nSSH@headwater(config)#",
            "\r\nheadwater>",
            "^C^C\r\n" + PROMPT,
            "\r" + PROMPT,
            "\x08\r\n" + PROMPT,
        ):
            with self.subTest(clear=clear), tempfile.TemporaryDirectory() as folder:
                command = inspector.HELP_COMMANDS[0]
                console = self.console(
                    folder, [[help_response(command).encode()], [clear.encode()]]
                )
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, command)
                self.assertEqual(console.channel.sent, [command, "\x03"])

    def test_bad_help_prompt_echo_denial_error_and_pager_rejected(self):
        command = inspector.HELP_COMMANDS[0]
        invalid = [
            help_response(command, prompt="SSH@headwater(config)#"),
            help_response(command, prompt="headwater>"),
            help_response(command).replace("copy \r\n", "wrong \r\n", 1),
            help_response(command, body="  "),
            help_response(command, body="SSH@headwater#"),
        ] + [
            help_response(command, body=body)
            for body in (
                "Permission denied",
                "Invalid input -> copy",
                "% Error",
                "error: failed",
                "--More--",
                "bad\x7f",
            )
        ]
        for raw in invalid:
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, [[raw.encode()]])
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, command)
                self.assertEqual(console.channel.sent, [command])

    def test_before_drift_stops_help_and_after_drift_cannot_report_success(self):
        for before_drift in (True, False):
            with (
                self.subTest(before=before_drift),
                tempfile.TemporaryDirectory() as folder,
            ):
                runtime, _, _, env = self.setup_private(Path(folder))
                changed = CONFIG.replace("opaque", "different", 1)
                responses = (
                    baseline_replies(changed)
                    if before_drift
                    else baseline_replies() + help_replies() + baseline_replies(changed)
                )
                console = self.console(runtime, responses)
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env)
                self.assertFalse((runtime / "restore-help-evidence.json").exists())
                if before_drift:
                    self.assertEqual(
                        console.channel.sent,
                        [c + "\r" for c in inspector.bootstrap.COMMANDS],
                    )

    def test_pending_and_busy_lock_block_session_without_mutation(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, ledger, lock, env = self.setup_private(Path(folder))
            inode = lock.stat().st_ino
            with (
                inspector.syntax.locked_ledger(env, runtime),
                patch.object(inspector.bootstrap, "session") as session,
            ):
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env)
                session.assert_not_called()
            pending = ledger / "pending.json"
            pending.write_text("pending")
            with patch.object(inspector.bootstrap, "session") as session:
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env)
                session.assert_not_called()
            self.assertEqual(pending.read_text(), "pending")
            self.assertEqual(lock.stat().st_ino, inode)

    def test_source_drift_blocks_paths_session_and_help(self):
        for name in ("inspector", "restore_help_inspector"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                drift = Path(folder) / "drift.py"
                drift.write_text("changed")
                console = self.console(folder, [])
                with (
                    patch.dict(inspector.SOURCE_PATHS, {name: drift}),
                    patch.object(inspector.bootstrap, "session") as session,
                ):
                    for action in (
                        lambda: inspector.paths({}),
                        lambda: inspector.inspect(Path("unused"), Path(folder), {}),
                        lambda: inspector.help_query(console, "copy ?"),
                    ):
                        with self.assertRaises(inspector.Rejected):
                            action()
                    session.assert_not_called()
                self.assertEqual(console.channel.sent, [])

    def test_shared_root_input_is_lazy_stdin_only(self):
        with patch.object(
            inspector.syntax, "credentials", return_value={"root_password": "fixture"}
        ) as credentials:
            payload = inspector.RootInput()
            credentials.assert_not_called()
            with self.assertRaises(inspector.Rejected):
                payload["audit_password"]
            self.assertEqual(payload["root_password"], "fixture")
            credentials.assert_called_once()
        with patch.object(
            inspector.syntax.sys,
            "stdin",
            io.StringIO('{"root_password":"x","extra":"x"}'),
        ):
            with self.assertRaises(inspector.Rejected):
                inspector.RootInput()["root_password"]

    def test_before_after_different_even_if_baseline_stub_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            console = self.console(runtime, help_replies())
            with patch.object(
                inspector.syntax, "baseline", side_effect=[("before",), ("after",)]
            ):
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env)
            self.assertFalse((runtime / "restore-help-evidence.json").exists())


if __name__ == "__main__":
    unittest.main()
