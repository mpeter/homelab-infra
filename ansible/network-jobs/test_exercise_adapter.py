"""Offline concrete composition with real leaves, orchestrator and private ledger."""

from contextlib import contextmanager
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import exercise_adapter as adapter_module
import exercise_observation as observation
import port_description as engine
import port_exercise as exercise
from port_exercise_ledger import PHASES, locked_exercise
import port_writer
from test_exercise_admission import BRIEF, DETAIL, MACS
from test_port_exercise import BASELINE, BLOCK, WRITER, evidence
import writer_account

PASSWORD = "A" * 32


class ControlledTransport:
    """Controlled handshake/session boundary; actual production leaves are used."""

    def __init__(self):
        self.running = BASELINE
        self.startup = BASELINE
        self.events = []
        self.last_command = None
        self.fail_leaf = None
        self.pin_failure = False
        self.observations = []
        self.brief = BRIEF
        self.macs = MACS
        self.detail = DETAIL

    def sendall(self, command):
        self.last_command = command.rstrip("\r")
        self.events.append(self.last_command)
        if self.last_command.startswith("username homelab_writer"):
            self.running = (*self.running[:3], WRITER, *self.running[3:])
        elif self.last_command == "port-name " + exercise.DESCRIPTION:
            self.running = (*self.running[:-1], *BLOCK, "end")
        elif self.last_command == "no port-name":
            self.running = self.running[:-4] + ("end",)
        elif self.last_command == "no username homelab_writer":
            self.running = tuple(line for line in self.running if line != WRITER)
        if self.last_command == self.fail_leaf:
            raise engine.Rejected("partial transport failure")

    def transition(self, console, command, prompt):
        self.events.append(command)

    def read_mode(self, console, prompt):
        return self.last_command + "\n" + "SSH@headwater(config)#"

    @contextmanager
    def account_session(self, pin, runtime, credential_provider):
        self.events.append("root-pin")
        if self.pin_failure:
            raise engine.Rejected("pin failed")
        self.assert_root(credential_provider())
        account = writer_account.WriterAccount(SimpleNamespace(channel=self))
        try:
            yield account
        finally:
            account._closed = True

    def assert_root(self, password):
        if password != "root-fixture":
            raise AssertionError("root provider routing")
        self.events.append("root-auth")

    @contextmanager
    def writer_session(self, pin, runtime, credential_provider):
        self.events.append("writer-pin")
        if credential_provider() != PASSWORD:
            raise AssertionError("writer provider routing")
        self.events.append("writer-auth")
        writer = port_writer.PortWriter(SimpleNamespace(channel=self))
        try:
            yield writer
        finally:
            writer._closed = True

    def observe(self, pin, runtime, expected_startup, credential_provider):
        self.observations.append(runtime)
        self.events.append("audit-pin")
        if credential_provider() != "B" * 32:
            raise AssertionError("audit provider routing")
        self.events.append("audit-auth")
        if expected_startup != BASELINE:
            raise AssertionError("startup anchor routing")
        payload = evidence(self.running, self.startup)
        payload["responses"].update(
            {
                "show interfaces brief": self.brief,
                "show mac-address": self.macs,
                f"show interfaces ethernet {exercise.PORT}": self.detail.replace(
                    "No port name",
                    "Port name is " + exercise.DESCRIPTION,
                )
                if BLOCK[0] in self.running
                else self.detail,
            }
        )
        payload["observation_source_sha256"] = dict(observation.SOURCE_SHA256)
        return payload


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.parent = Path(self.folder.name)
        self.runtime = self.parent / "run"
        self.runtime.mkdir(mode=0o700)
        self.pin = self.parent / "pin"
        self.pin.write_text("controlled pin fixture\n")
        self.pin.chmod(0o600)
        self.transport = ControlledTransport()
        self.password = PASSWORD
        self.gate_failure = None
        self.fetches = []
        self.kwargs = dict(
            pin=self.pin,
            parent=self.parent,
            runtime=self.runtime,
            expected_startup=BASELINE,
            root_credential_provider=lambda: self.credential("root", "root-fixture"),
            audit_credential_provider=lambda: self.credential("audit", "B" * 32),
            writer_credential_provider=lambda: self.credential("writer", self.password),
            admit_new_change=lambda: self.gate("new"),
            admit_recovery=lambda: self.gate("recovery"),
            verify_access=lambda: self.gate("access"),
        )
        self.adapter = adapter_module.ExerciseAdapter(**self.kwargs)
        self.preview = engine.build_preview(
            evidence(BASELINE, BASELINE), exercise.PORT, exercise.DESCRIPTION
        )
        for target, attribute, replacement in (
            (writer_account, "account_session", self.transport.account_session),
            (port_writer, "writer_session", self.transport.writer_session),
            (observation, "observe", self.transport.observe),
            (writer_account._syntax, "transition", self.transport.transition),
            (port_writer._syntax, "transition", self.transport.transition),
            (writer_account._syntax, "read_mode", self.transport.read_mode),
            (port_writer._syntax, "read_mode", self.writer_read_mode),
        ):
            patcher = patch.object(target, attribute, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def writer_read_mode(self, console, prompt):
        return self.transport.last_command + "\nSSH@headwater(config-if-e1000-1/1/47)#"

    def credential(self, identity, password):
        self.fetches.append(identity)
        self.transport.events.append(identity + "-credential")
        return password

    def gate(self, name):
        self.transport.events.append(name + "-gate")
        if self.gate_failure == name:
            raise engine.Rejected("trusted operational gate failed")

    def execute(self, ledger):
        return exercise.run_exercise(self.preview, ledger, self.adapter, 4)

    def test_real_leaf_cycle_real_ledger_exact_original_startup(self):
        with locked_exercise(self.parent, self.runtime) as ledger:
            result = self.execute(ledger)
            self.assertEqual(tuple(p["phase"] for p in ledger.phases), PHASES)
            self.assertFalse(ledger.pending.exists())
            self.assertTrue(result["operation_cycle_passed"])
            self.assertFalse(result["live_admission"])
            self.assertFalse(result["task_complete"])
        self.assertEqual(self.transport.running, BASELINE)
        self.assertEqual(self.transport.startup, BASELINE)
        self.assertEqual(self.fetches.count("root"), 2)
        self.assertEqual(self.fetches.count("writer"), 3)
        events = self.transport.events
        self.assertLess(events.index("root-pin"), events.index("root-credential"))
        self.assertLess(events.index("root-auth"), events.index("writer-credential"))
        self.assertEqual(events.count("writer-pin"), 2)
        for command in (
            "username homelab_writer privilege 4 password " + PASSWORD,
            "port-name " + exercise.DESCRIPTION,
            "no port-name",
            "no username homelab_writer",
        ):
            self.assertEqual(events.count(command), 1)
        self.assertEqual(len(self.transport.observations), 18)
        self.assertEqual(len(set(self.transport.observations)), 18)
        for runtime in self.transport.observations:
            self.assertEqual(runtime.parent, self.runtime)
            self.assertEqual(stat.S_IMODE(runtime.stat().st_mode), 0o700)

    def test_active_port_with_unchanged_config_rejected_before_new_write(self):
        mutations = (
            ("brief", BRIEF.replace(f"{exercise.PORT} Down", f"{exercise.PORT} Up")),
            ("macs", MACS.replace("aaaa.bbbb.0001 1/1/1 ", "aaaa.bbbb.0001 1/1/47 ")),
            (
                "detail",
                DETAIL.replace(
                    "is down, line protocol is down", "is up, line protocol is up"
                ),
            ),
        )
        for field, value in mutations:
            with self.subTest(field=field), patch.object(self.transport, field, value):
                self.fetches.clear()
                self.transport.events.clear()
                with locked_exercise(self.parent, self.runtime) as ledger:
                    with self.assertRaises(engine.Rejected):
                        self.execute(ledger)
                    self.assertFalse(ledger.pending.exists())
                self.assertEqual(self.transport.running, BASELINE)
                self.assertEqual(self.transport.startup, BASELINE)
                self.assertEqual(self.fetches, ["audit", "audit"])
                self.assertNotIn("new-gate", self.transport.events)
                self.assertNotIn("root-pin", self.transport.events)
                self.assertNotIn("configure terminal", self.transport.events)

    def test_new_gate_reobserves_complete_unused_port_each_call(self):
        self.adapter.admit_new_change()
        self.assertEqual(self.transport.events[-1], "new-gate")
        self.transport.macs = MACS.replace(
            "aaaa.bbbb.0001 1/1/1 ", "aaaa.bbbb.0001 1/1/47 "
        )
        with self.assertRaisesRegex(engine.Rejected, "learned MAC"):
            self.adapter.admit_new_change()
        self.assertEqual(self.transport.events.count("new-gate"), 1)
        self.assertEqual(len(set(self.transport.observations)), 2)
        self.assertEqual(self.fetches, ["audit", "audit"])
        for runtime in self.transport.observations:
            self.assertTrue(runtime.is_dir())
            self.assertEqual(runtime.parent, self.runtime)
            self.assertEqual(stat.S_IMODE(runtime.stat().st_mode), 0o700)

    def test_port_becomes_active_after_bootstrap_retains_pending_without_description(
        self,
    ):
        sendall = self.transport.sendall

        def activate_after_bootstrap(command):
            sendall(command)
            if command.startswith("username homelab_writer"):
                self.transport.brief = BRIEF.replace(
                    f"{exercise.PORT} Down", f"{exercise.PORT} Up"
                )

        with (
            patch.object(self.transport, "sendall", activate_after_bootstrap),
            locked_exercise(self.parent, self.runtime) as ledger,
        ):
            with self.assertRaisesRegex(engine.Rejected, "active or ambiguous"):
                self.execute(ledger)
            self.assertTrue(ledger.pending.exists())
            self.assertEqual(ledger.phases[-1]["phase"], "bootstrap_observed")
        self.assertIn(WRITER, self.transport.running)
        self.assertNotIn(BLOCK[0], self.transport.running)
        self.assertEqual(self.transport.startup, BASELINE)
        self.assertNotIn("writer-pin", self.transport.events)
        self.assertNotIn("no username homelab_writer", self.transport.events)
        self.assertNotIn("no port-name", self.transport.events)
        for runtime in self.transport.observations:
            self.assertTrue(runtime.is_dir())
            self.assertEqual(stat.S_IMODE(runtime.stat().st_mode), 0o700)

    def test_incomplete_unused_observation_rejected_before_trusted_gate(self):
        for field, value in (
            (
                "brief",
                BRIEF.replace(
                    "1/1/48 Down None None None None No 1 0 aaaa.bbbb.cccc", ""
                ),
            ),
            ("macs", MACS.replace("Total active entries from all ports = 2", "")),
            ("detail", DETAIL.replace("7 0 0", "")),
            (
                "detail",
                DETAIL.replace("No port name", "Port name is " + exercise.DESCRIPTION),
            ),
        ):
            with self.subTest(field=field), patch.object(self.transport, field, value):
                with self.assertRaises(engine.Rejected):
                    self.adapter.admit_new_change()
        self.assertNotIn("new-gate", self.transport.events)

    def test_activation_during_writer_transition_rejected_at_before_send(self):
        transition = self.transport.transition

        def activate_at_interface(console, command, prompt):
            transition(console, command, prompt)
            if command == "interface ethernet " + exercise.PORT:
                self.transport.brief = BRIEF.replace(
                    f"{exercise.PORT} Down", f"{exercise.PORT} Up"
                )

        with (
            patch.object(port_writer._syntax, "transition", activate_at_interface),
            locked_exercise(self.parent, self.runtime) as ledger,
        ):
            with self.assertRaisesRegex(engine.Rejected, "active or ambiguous"):
                self.execute(ledger)
            self.assertTrue(ledger.pending.exists())
            self.assertEqual(ledger.phases[-1]["phase"], "description_intent")
        self.assertIn("writer-auth", self.transport.events)
        self.assertIn("interface ethernet " + exercise.PORT, self.transport.events)
        self.assertEqual(self.transport.events.count("new-gate"), 4)
        self.assertIn(WRITER, self.transport.running)
        self.assertNotIn(BLOCK[0], self.transport.running)
        self.assertNotIn("port-name " + exercise.DESCRIPTION, self.transport.events)
        self.assertNotIn("no port-name", self.transport.events)
        self.assertNotIn("no username homelab_writer", self.transport.events)
        self.assertEqual(self.transport.startup, BASELINE)
        for runtime in self.transport.observations:
            self.assertTrue(runtime.is_dir())
            self.assertEqual(stat.S_IMODE(runtime.stat().st_mode), 0o700)

    def test_recovery_gate_allows_existing_exercise_description(self):
        self.transport.running = (*BASELINE[:-1], *BLOCK, "end")
        payload = self.adapter.observe()
        self.assertIn(
            "Port name is " + exercise.DESCRIPTION,
            payload["responses"][f"show interfaces ethernet {exercise.PORT}"],
        )
        self.adapter.admit_recovery()
        self.assertEqual(self.transport.events[-1], "recovery-gate")
        self.assertEqual(len(self.transport.observations), 1)

    def test_partial_write_retains_pending_without_inverse_or_removal(self):
        self.transport.fail_leaf = "port-name " + exercise.DESCRIPTION
        with locked_exercise(self.parent, self.runtime) as ledger:
            with self.assertRaises(engine.Rejected):
                self.execute(ledger)
            self.assertTrue(ledger.pending.exists())
            self.assertEqual(ledger.phases[-1]["phase"], "description_intent")
        self.assertNotIn("no port-name", self.transport.events)
        self.assertNotIn("no username homelab_writer", self.transport.events)
        self.assertIn(BLOCK[0], self.transport.running)

    def test_pin_failure_fetches_no_root_or_writer_credential(self):
        self.transport.pin_failure = True
        with self.assertRaises(engine.Rejected):
            self.adapter.create_writer(lambda: None)
        self.assertFalse(self.fetches)
        self.assertNotIn("configure terminal", self.transport.events)

    def test_root_removal_never_fetches_writer_secret(self):
        self.adapter.remove_writer(lambda: None)
        self.assertEqual(self.fetches, ["root"])
        self.assertEqual(self.transport.events.count("no username homelab_writer"), 1)

    def test_changed_writer_secret_rejected_before_description(self):
        self.adapter.create_writer(lambda: None)
        self.password = "C" * 32
        with self.assertRaises(engine.Rejected):
            self.adapter.set_description(lambda: None)
        self.assertNotIn("port-name " + exercise.DESCRIPTION, self.transport.events)

    def test_callback_failures_unknown_and_coroutine_stop_before_leaf(self):
        async def asynchronous():
            return None

        def failed():
            raise engine.Rejected("durable callback failed")

        for callback in (asynchronous, failed, lambda: True):
            with self.subTest(callback=callback):
                self.adapter._writer_password = None
                self.transport.events.clear()
                with self.assertRaises(engine.Rejected):
                    self.adapter.create_writer(callback)
                self.assertFalse(
                    any(
                        event.startswith("username homelab_writer")
                        for event in self.transport.events
                    )
                )

    def test_required_operational_callbacks_are_synchronous_exact_none(self):
        async def asynchronous():
            return None

        for method, field in (
            ("admit_new_change", "_new_gate"),
            ("admit_recovery", "_recovery_gate"),
            ("verify_access", "_access_gate"),
        ):
            for callback in (asynchronous, lambda: "unknown"):
                with self.subTest(method=method, callback=callback):
                    with patch.object(self.adapter, field, callback):
                        with self.assertRaises(engine.Rejected):
                            getattr(self.adapter, method)()
        kwargs = {**self.kwargs, "verify_access": None}
        with self.assertRaises(engine.Rejected):
            adapter_module.ExerciseAdapter(**kwargs)

    def test_source_drift_inside_callback_prevents_leaf(self):
        def drift():
            adapter_module.SOURCE_SHA256["adapter"] = "0" * 64

        with patch.dict(adapter_module.SOURCE_SHA256):
            with self.assertRaises(engine.Rejected):
                self.adapter.create_writer(drift)
        self.assertFalse(
            any(
                event.startswith("username homelab_writer")
                for event in self.transport.events
            )
        )

    def test_observer_provenance_or_changed_original_startup_is_rejected(self):
        payload = evidence(BASELINE, BASELINE)
        with patch.object(observation, "observe", return_value=payload):
            with self.assertRaises(engine.Rejected):
                self.adapter.observe()
        self.transport.startup = (*BASELINE[:-1], "!", "end")
        with self.assertRaises(engine.Rejected):
            self.adapter.observe()

    def test_coroutine_observation_or_credentials_rejected_without_warning(self):
        async def asynchronous(*args):
            return None

        with patch.object(observation, "observe", asynchronous):
            with self.assertRaises(engine.Rejected):
                self.adapter.observe()
        with patch.object(self.adapter, "_writer_provider", asynchronous):
            with self.assertRaises(engine.Rejected):
                self.adapter.create_writer(lambda: None)
        self.assertNotIn("configure terminal", self.transport.events)

    def test_private_path_and_canonical_baseline_before_credentials(self):
        nested = self.runtime / "nested"
        nested.mkdir(mode=0o700)
        link = self.parent / "link"
        link.symlink_to(self.pin)
        for changes in (
            {"pin": link},
            {"runtime": nested},
            {"expected_startup": list(BASELINE)},
            {"expected_startup": BASELINE + ("",)},
            {
                "expected_startup": tuple(
                    line for line in BASELINE if not line.startswith("username root ")
                )
            },
            {"expected_startup": (*BASELINE[:3], WRITER, *BASELINE[3:])},
        ):
            with (
                self.subTest(changes=changes),
                self.assertRaises((engine.Rejected, port_writer.Rejected)),
            ):
                adapter_module.ExerciseAdapter(**{**self.kwargs, **changes})
        self.pin.chmod(0o644)
        with self.assertRaises(port_writer.Rejected):
            adapter_module.ExerciseAdapter(**self.kwargs)
        self.assertFalse(self.fetches)
        self.assertFalse(self.transport.events)

    def test_pin_change_after_construction_rejected_before_transport(self):
        self.pin.write_text("changed\n")
        with self.assertRaises(engine.Rejected):
            self.adapter.remove_writer(lambda: None)
        self.assertFalse(self.transport.events)


if __name__ == "__main__":
    unittest.main()
