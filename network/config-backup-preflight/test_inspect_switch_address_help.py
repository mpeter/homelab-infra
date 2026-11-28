"""Offline fixed VE address-help sequence and fail-closed boundaries."""

from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


def load(name, filename):
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name(filename)
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inspector = load("address_help", "inspect-switch-address-help.py")
fixtures = load("restore_help_fixtures", "test_inspect_switch_restore_help.py")
EXEC = "SSH@headwater#"
CONFIG = "SSH@headwater(config)#"
VE = "SSH@headwater(config-vif-1)#"
CONFIGURATION = fixtures.CONFIG.replace(
    "\nend", "\ninterface ve 1\n ip address 192.168.0.251 255.255.255.0\nend"
)


def mode_reply(command, prompt):
    return [(command + "\r\n" + prompt).encode()]


def help_response(command, prompt=VE):
    return command[:-1] + "\r\n  <cr> or IP prefix\r\n" + prompt + command[:-1]


def help_replies():
    result = []
    for command in inspector.HELP_COMMANDS:
        result.extend([[help_response(command).encode()], [("^C\r\n" + VE).encode()]])
    return result


def mode_replies():
    return (
        [mode_reply("configure terminal", CONFIG), mode_reply("interface ve 1", VE)]
        + help_replies()
        + [mode_reply("exit", CONFIG), mode_reply("exit", EXEC)]
    )


class AddressHelpTests(unittest.TestCase):
    def console(self, runtime, responses):
        return inspector.bootstrap.Console(
            fixtures.Channel(responses), "unused", Path(runtime)
        )

    def setup_private(self, parent):
        return fixtures.RestoreHelpTests().setup_private(parent)

    def run_inspection(self, runtime, console, env, config=CONFIGURATION):
        @contextmanager
        def session(*args, **kwargs):
            self.assertEqual(kwargs["user"], "root")
            self.assertIsInstance(kwargs["payload"], inspector.syntax.RootInput)
            yield console, None

        with (
            patch.object(inspector.bootstrap, "session", session),
            patch.object(
                inspector.syntax,
                "BASELINE_SHA256",
                inspector.restore.baseline_digest(config.splitlines()),
            ),
        ):
            return inspector.inspect(Path("unused"), runtime, env)

    def test_full_baselines_fixed_transitions_and_no_leaf_cr_with_private_evidence(
        self,
    ):
        self.assertEqual(
            inspector.HELP_COMMANDS,
            (
                "ip address ?",
                "ip address 192.168.0.251 ?",
                "ip address 192.168.0.251 255.255.255.0 ?",
                "no ip address ?",
                "no ip address 192.168.0.251 ?",
                "no ip address 192.168.0.251 255.255.255.0 ?",
            ),
        )
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            baseline = fixtures.baseline_replies(CONFIGURATION)
            console = self.console(runtime, baseline + mode_replies() + baseline)
            result = self.run_inspection(runtime, console, env)
            reads = [c + "\r" for c in inspector.bootstrap.COMMANDS]
            queries = [v for c in inspector.HELP_COMMANDS for v in (c, "\x03")]
            self.assertEqual(
                console.channel.sent,
                reads
                + ["configure terminal\r", "interface ve 1\r"]
                + queries
                + ["exit\r", "exit\r"]
                + reads,
            )
            for query in console.channel.sent[5:-5]:
                self.assertNotIn("\r", query)
                self.assertNotIn("\n", query)
            self.assertTrue(result["address_help_available"])
            for key in (
                "bootstrap_behavior_verified",
                "inverse_behavior_verified",
                "restore_verified",
                "task_7_2_complete",
            ):
                self.assertFalse(result[key])
            evidence_path = runtime / "address-help-evidence.json"
            evidence = json.loads(evidence_path.read_text())
            self.assertEqual(evidence_path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(
                evidence["before_baseline_sha256"], evidence["after_baseline_sha256"]
            )
            self.assertEqual(len(evidence["raw_capture_sha256"]), 22)
            self.assertEqual(evidence["source_sha256"], inspector.SOURCE_SHA256)
            for name, digest in evidence["raw_capture_sha256"].items():
                path = runtime / name
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_unsupported_leaf_and_transition_rejected_before_send(self):
        with tempfile.TemporaryDirectory() as folder:
            console = self.console(folder, [])
            for query in (
                "ip address 192.168.0.250 ?",
                "no ip address",
                "ip address 192.168.0.251 255.255.255.0",
                "reload ?",
                "copy ?",
                "write memory",
                *[
                    c + ending
                    for c in inspector.HELP_COMMANDS
                    for ending in ("\r", "\n")
                ],
            ):
                with self.subTest(query=query), self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, query)
            for command, prompt in (
                ("interface ve 2", inspector.VE),
                ("exit", inspector.VE),
                ("configure terminal", inspector.EXEC),
                ("ip address ?", inspector.VE),
            ):
                with (
                    self.subTest(command=command),
                    self.assertRaises(inspector.Rejected),
                ):
                    inspector.transition(console, command, prompt)
            self.assertEqual(console.channel.sent, [])

    def test_wrong_mode_or_bad_echo_denial_error_never_blindly_exits(self):
        for raw in (
            "configure terminal\r\n" + EXEC,
            "wrong\r\n" + CONFIG,
            "configure terminal\r\nPermission denied\r\n" + CONFIG,
            "configure terminal\r\nerror: failed\r\n" + CONFIG,
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                runtime, _, _, env = self.setup_private(Path(folder))
                console = self.console(
                    runtime, fixtures.baseline_replies(CONFIGURATION) + [[raw.encode()]]
                )
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env)
                self.assertEqual(console.channel.sent[-1], "configure terminal\r")
                self.assertFalse((runtime / "address-help-evidence.json").exists())

    def test_failed_cancellation_never_sends_next_query_or_exit(self):
        for clear in (
            VE,
            "^C\r\n" + VE + "ip address",
            "^C\r\n" + CONFIG,
            "^C\r\n" + EXEC,
            "Permission denied\r\n" + VE,
            "\x7f\r\n" + VE,
        ):
            with self.subTest(clear=clear), tempfile.TemporaryDirectory() as folder:
                runtime, _, _, env = self.setup_private(Path(folder))
                replies = (
                    fixtures.baseline_replies(CONFIGURATION)
                    + mode_replies()[:2]
                    + [
                        [help_response(inspector.HELP_COMMANDS[0]).encode()],
                        [clear.encode()],
                    ]
                )
                console = self.console(runtime, replies)
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env)
                self.assertEqual(
                    console.channel.sent[-2:], [inspector.HELP_COMMANDS[0], "\x03"]
                )
                self.assertFalse((runtime / "address-help-evidence.json").exists())

    def test_fragmented_long_erasure_and_overbound(self):
        for command in inspector.HELP_COMMANDS:
            limit = len(command[:-1])
            for count, accepted in (
                (limit - 1, True),
                (limit, True),
                (limit + 1, False),
            ):
                with (
                    self.subTest(command=command, count=count),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    raw = help_response(command)
                    clear = "\x08 \x08" * count + "\r\n" + VE
                    console = self.console(
                        folder,
                        [
                            [bytes([b]) for b in raw.encode()],
                            [bytes([b]) for b in clear.encode()],
                        ],
                    )
                    if accepted:
                        inspector.help_query(console, command)
                    else:
                        with self.assertRaises(inspector.Rejected):
                            inspector.help_query(console, command)
                    self.assertEqual(console.channel.sent, [command, "\x03"])

    def test_help_wrong_mode_and_error_rejected(self):
        for raw in (
            help_response(inspector.HELP_COMMANDS[0], CONFIG),
            help_response(inspector.HELP_COMMANDS[0], "SSH@headwater(config-vif-2)#"),
            help_response(inspector.HELP_COMMANDS[0]).replace(
                "<cr> or IP prefix", "--More--"
            ),
            help_response(inspector.HELP_COMMANDS[0]).replace(
                "<cr> or IP prefix", "Invalid input"
            ),
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                console = self.console(folder, [[raw.encode()]])
                with self.assertRaises(inspector.Rejected):
                    inspector.help_query(console, inspector.HELP_COMMANDS[0])
                self.assertEqual(console.channel.sent, [inspector.HELP_COMMANDS[0]])

    def test_unsupported_masked_inverse_stops_without_next_command_or_exits(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, _, _, env = self.setup_private(Path(folder))
            command = inspector.HELP_COMMANDS[-1]
            raw = command[:-1] + "\r\nInvalid input -> mask\r\n" + VE + command[:-1]
            responses = (
                fixtures.baseline_replies(CONFIGURATION)
                + mode_replies()[:2]
                + help_replies()[:-2]
                + [[raw.encode()]]
            )
            console = self.console(runtime, responses)
            with self.assertRaises(inspector.Rejected):
                self.run_inspection(runtime, console, env)
            self.assertEqual(console.channel.sent[-1], command)
            self.assertNotIn("exit\r", console.channel.sent)
            self.assertEqual(len(console.channel.sent), 16)
            self.assertFalse((runtime / "address-help-evidence.json").exists())
            capture = runtime / f"capture-{console.sequence:02}.txt"
            self.assertEqual(capture.read_bytes(), raw.encode())

    def test_pending_busy_lock_and_source_drift_prevent_session(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime, ledger, _, env = self.setup_private(Path(folder))
            with (
                inspector.syntax.locked_ledger(env, runtime),
                patch.object(inspector.bootstrap, "session") as session,
            ):
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env)
                session.assert_not_called()
            (ledger / "pending.json").write_text("pending")
            with patch.object(inspector.bootstrap, "session") as session:
                with self.assertRaises(inspector.Rejected):
                    inspector.inspect(Path("unused"), runtime, env)
                session.assert_not_called()
            for name in (
                "address_help_inspector",
                "restore_help_inspector",
                "inspector",
            ):
                drift = Path(folder) / "drift"
                drift.write_text("drift")
                console = self.console(runtime, [])
                with (
                    patch.dict(inspector.SOURCE_PATHS, {name: drift}),
                    patch.object(inspector.bootstrap, "session") as session,
                ):
                    for action in (
                        lambda: inspector.paths({}),
                        lambda: inspector.inspect(Path("unused"), runtime, env),
                        lambda: inspector.help_query(
                            console, inspector.HELP_COMMANDS[0]
                        ),
                    ):
                        with self.assertRaises(inspector.Rejected):
                            action()
                    session.assert_not_called()
                self.assertEqual(console.channel.sent, [])

    def test_before_after_drift_and_missing_existing_ve_reject(self):
        for case in ("before", "after", "missing VE"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                runtime, _, _, env = self.setup_private(Path(folder))
                changed = CONFIGURATION.replace("opaque", "different", 1)
                config = fixtures.CONFIG if case == "missing VE" else CONFIGURATION
                if case == "before":
                    responses = fixtures.baseline_replies(changed)
                elif case == "after":
                    responses = (
                        fixtures.baseline_replies(CONFIGURATION)
                        + mode_replies()
                        + fixtures.baseline_replies(changed)
                    )
                else:
                    responses = fixtures.baseline_replies(config)
                console = self.console(runtime, responses)
                with self.assertRaises(inspector.Rejected):
                    self.run_inspection(runtime, console, env, config=config)
                self.assertFalse((runtime / "address-help-evidence.json").exists())
                if case != "after":
                    self.assertEqual(
                        console.channel.sent,
                        [c + "\r" for c in inspector.bootstrap.COMMANDS],
                    )


if __name__ == "__main__":
    unittest.main()
