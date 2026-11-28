"""Offline observations use real reviewed console parsing and private captures."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, patch

import exercise_observation as observer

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
ANCHOR = tuple(CONFIG.splitlines())
WRITER = "username homelab_writer privilege 4 password opaque-writer-fixture"


class Channel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.chunks = [b"SSH@headwater>"]
        self.sent = []
        self.closed = False

    def sendall(self, text):
        self.sent.append(text)
        if text == "enable\r":
            self.chunks = [b"enable\r\nUser Name:"]
        elif text == "homelab_audit\r":
            self.chunks = [b"homelab_audit\r\nPassword:"]
        elif text == "A" * 32 + "\r":
            self.chunks = [b"\r\nSSH@headwater#"]
        elif text.strip():
            self.chunks = list(self.responses.pop(0))

    def recv_ready(self):
        return bool(self.chunks)

    def recv(self, size):
        return self.chunks.pop(0)


def response(command, body):
    return [(command + "\r\n" + body + "\r\nSSH@headwater#").encode("ascii")]


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.runtime = Path(self.folder.name)
        self.pin = self.runtime / "known_hosts"
        self.pin.write_text("fixture")
        self.pin.chmod(0o600)
        self.provider = MagicMock(return_value="A" * 32)
        self.modules = []

    def transport(self, running=CONFIG, startup=CONFIG, overrides=None):
        bodies = (
            VERSION,
            running,
            startup,
            "brief fixture",
            "mac fixture",
            "detail fixture",
        )
        wires = [
            response(command, body)
            for command, body in zip(observer.COMMANDS, bodies, strict=True)
        ]
        if overrides:
            for index, chunks in overrides.items():
                wires[index] = chunks
        channel = Channel(wires)
        original = observer._load

        def load(name, path):
            module = original(name, path)
            if name == "exercise_observation_session":
                self.modules.append(module)

                @contextmanager
                def session(pin, runtime, user, payload):
                    self.assertEqual(user, "homelab_audit")
                    password = payload["audit_password"]
                    capture_dir = runtime / "captures"
                    capture_dir.mkdir(mode=0o700)
                    console = module.Console(channel, password, capture_dir)
                    console.enable(username=user)
                    yield console, payload

                module.session = session
            return module

        return channel, patch.object(observer, "_load", side_effect=load)

    def observe(self, anchor=ANCHOR):
        return observer.observe(self.pin, self.runtime, anchor, self.provider)

    def test_stable_baseline_and_complete_private_capture_hashes(self):
        channel, transport = self.transport()
        with transport:
            evidence = self.observe()
        self.assertEqual(
            observer.engine.evidence_config(evidence, observer.PORT), (ANCHOR, ANCHOR)
        )
        self.assertEqual(
            channel.sent,
            [
                "enable\r",
                "homelab_audit\r",
                "A" * 32 + "\r",
                *[command + "\r" for command in observer.COMMANDS],
            ],
        )
        self.provider.assert_called_once_with()
        self.assertEqual(evidence["source_sha256"], observer.collector.SOURCE_SHA256)
        self.assertEqual(evidence["observation_source_sha256"], observer.SOURCE_SHA256)
        captures = self.runtime / "captures"
        self.assertEqual(len(evidence["raw_capture_sha256"]), 10)
        for name, digest in evidence["raw_capture_sha256"].items():
            self.assertEqual(
                hashlib.sha256((captures / name).read_bytes()).hexdigest(), digest
            )
        wire = captures / "received.raw"
        self.assertTrue(wire.read_bytes().startswith(b"SSH@headwater>"))
        self.assertEqual(
            hashlib.sha256(wire.read_bytes()).hexdigest(),
            evidence["wire_capture"]["sha256"],
        )
        for path in captures.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.runtime / "evidence.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            json.loads((self.runtime / "evidence.json").read_text()), evidence
        )
        for field in ("ready", "admitted", "apply_allowed", "task_7_4_complete"):
            self.assertIs(evidence[field], False)

    def test_unsaved_writer_and_description_accepted_without_saving(self):
        running = CONFIG.replace("vlan 1", WRITER + "\nvlan 1").replace(
            "end",
            "interface ethernet 1/1/47\n port-name homelab-description-exercise\nend",
        )
        channel, transport = self.transport(running)
        with transport:
            evidence = self.observe()
        observed_running, observed_startup = observer.engine.evidence_config(
            evidence, observer.PORT
        )
        self.assertEqual(observed_startup, ANCHOR)
        self.assertIn(WRITER, observed_running)
        self.assertNotIn("write memory\r", channel.sent)

    def test_changed_startup_rejected_after_three_reads(self):
        channel, transport = self.transport(startup=CONFIG.replace("vlan 1", "vlan 2"))
        with transport, self.assertRaisesRegex(observer.Rejected, "anchor changed"):
            self.observe()
        self.assertEqual(len(channel.sent), 6)
        self.assertFalse((self.runtime / "evidence.json").exists())

    def test_invalid_or_missing_audit_anchor_prevents_transport(self):
        for anchor in (
            list(ANCHOR),
            (),
            ANCHOR[:-1],
            (*ANCHOR, "end"),
            tuple(CONFIG.replace("privilege 5", "privilege 4").splitlines()),
            tuple(
                CONFIG.replace(
                    "username homelab_audit privilege 5 password opaque-audit-fixture\n",
                    "",
                ).splitlines()
            ),
            ("Current configuration:", *ANCHOR),
            (*ANCHOR[:3], "interface ethernet 1/1/47", "  port-name fixture", "end"),
        ):
            with (
                self.subTest(anchor=anchor),
                patch.object(observer, "_load") as load,
                self.assertRaises(Exception),
            ):
                self.observe(anchor)
            load.assert_not_called()
        self.provider.assert_not_called()

    def test_running_audit_identity_must_remain_persisted_privilege_five(self):
        _, transport = self.transport(
            running=CONFIG.replace("privilege 5", "privilege 4")
        )
        with transport, self.assertRaisesRegex(observer.Rejected, "audit account"):
            self.observe()

    def test_wire_retained_on_command_decode_failure(self):
        _, transport = self.transport(overrides={0: [b"show version\r\n\xff"]})
        with transport, self.assertRaises(UnicodeDecodeError):
            self.observe()
        self.assertEqual(
            (self.runtime / "captures/received.raw").read_bytes(),
            b"SSH@headwater>enable\r\nUser Name:homelab_audit\r\nPassword:\r\nSSH@headwater#show version\r\n\xff",
        )
        self.assertFalse((self.runtime / "evidence.json").exists())

    def test_wire_retained_on_initial_enable_decode_failure(self):
        channel, transport = self.transport()
        channel.chunks = [b"\xff"]
        with transport, self.assertRaises(UnicodeDecodeError):
            self.observe()
        self.assertEqual((self.runtime / "captures/received.raw").read_bytes(), b"\xff")

    def test_incomplete_boundary_and_error_retain_wire(self):
        for body in (
            "show version\r\n% Invalid input\r\nSSH@headwater#",
            "show version\r\nfixture\r\nSSH@headwater>",
            "show version\r\n--More--\r\nSSH@headwater#",
        ):
            with self.subTest(body=body):
                folder = self.runtime / str(len(list(self.runtime.iterdir())))
                folder.mkdir(mode=0o700)
                original = self.runtime
                self.runtime = folder
                _, transport = self.transport(overrides={0: [body.encode()]})
                try:
                    with transport, self.assertRaises(Exception):
                        self.observe()
                    self.assertIn(
                        body.encode(), (folder / "captures/received.raw").read_bytes()
                    )
                finally:
                    self.runtime = original

    def test_source_drift_prevents_transport(self):
        for name in ("observation", "collector", "bootstrap", "engine"):
            with (
                self.subTest(name=name),
                patch.dict(observer.SOURCE_SHA256, {name: "0" * 64}),
                patch.object(observer, "_load") as load,
                self.assertRaisesRegex(observer.Rejected, "source drift"),
            ):
                self.observe()
            load.assert_not_called()
        self.provider.assert_not_called()

    def test_source_drift_during_read_emits_no_evidence(self):
        channel, transport = self.transport()
        original = Path.read_bytes

        def read(path):
            if path == observer.SOURCE_PATHS["observation"] and len(channel.sent) >= 5:
                return b"source changed"
            return original(path)

        with (
            transport,
            patch.object(Path, "read_bytes", read),
            self.assertRaisesRegex(observer.Rejected, "source drift"),
        ):
            self.observe()
        self.assertEqual(len(channel.sent), 5)
        self.assertFalse((self.runtime / "evidence.json").exists())

    def test_private_paths_reject_symlinks_links_modes_and_checkout(self):
        for mode in (0o644, 0o400):
            self.pin.chmod(mode)
            with self.assertRaises(observer.Rejected):
                self.observe()
        self.pin.chmod(0o600)
        link = self.runtime / "linked"
        os.link(self.pin, link)
        with self.assertRaises(observer.Rejected):
            self.observe()
        link.unlink()
        link.symlink_to(self.pin)
        with self.assertRaises(observer.Rejected):
            observer.observe(link, self.runtime, ANCHOR, self.provider)
        self.runtime.chmod(0o755)
        with self.assertRaises(observer.Rejected):
            self.observe()
        self.runtime.chmod(0o700)
        with self.assertRaises(observer.Rejected):
            observer._private_path(observer._BASE, directory=True)
        self.provider.assert_not_called()

    def test_existing_evidence_never_overwritten(self):
        evidence = self.runtime / "evidence.json"
        evidence.write_text("keep")
        with (
            patch.object(observer, "_load") as load,
            self.assertRaises(observer.Rejected),
        ):
            self.observe()
        load.assert_not_called()
        self.assertEqual(evidence.read_text(), "keep")

    def test_key_mismatch_precedes_credential_provider(self):
        module = observer._load("key_mismatch_test", observer.SOURCE_PATHS["bootstrap"])
        key = MagicMock()
        key.get_name.return_value = "ssh-rsa"
        key.asbytes.return_value = b"key fixture"
        entry = types.SimpleNamespace(hostnames=[module.HOST], key=key)
        transport = MagicMock()
        transport.__enter__.return_value = transport
        transport.get_remote_server_key.return_value = object()
        paramiko = types.SimpleNamespace(
            hostkeys=types.SimpleNamespace(
                HostKeyEntry=types.SimpleNamespace(from_line=lambda line: entry)
            ),
            SSHClient=MagicMock(),
            RejectPolicy=MagicMock(),
            Transport=MagicMock(return_value=transport),
        )
        fingerprint = "SHA256:" + module.base64.b64encode(
            hashlib.sha256(key.asbytes()).digest()
        ).decode().rstrip("=")
        with (
            patch.dict("sys.modules", {"paramiko": paramiko}),
            patch.object(module, "FINGERPRINT", fingerprint),
            patch.object(module.socket, "create_connection", return_value=MagicMock()),
        ):
            with self.assertRaisesRegex(module.Rejected, "host key mismatch"):
                with module.session(
                    self.pin,
                    self.runtime,
                    user=module.USER,
                    payload=observer._AuditInput(self.provider),
                ):
                    self.fail("mismatched key entered session")
        self.provider.assert_not_called()
        transport.auth_password.assert_not_called()

    def test_initial_and_enable_raw_controls_or_denial_reject_before_next_secret(self):
        invalid = (
            b"% denied\r",
            b"\x7f",
            b"\x08",
            b"% denied\r\n",
            b"Permission denied\r\n",
        )
        for stage in ("initial", "enable"):
            for index, prefix in enumerate(invalid):
                runtime = self.runtime / f"raw-{stage}-{index}"
                runtime.mkdir(mode=0o700)
                channel, transport = self.transport()
                if stage == "initial":
                    injected = prefix + b"SSH@headwater>"
                    channel.chunks = [injected]
                else:
                    injected = b"enable\r\n" + prefix + b"User Name:"
                    send = channel.sendall

                    def sendall(text):
                        send(text)
                        if text == "enable\r":
                            channel.chunks = [injected]

                    channel.sendall = sendall
                with transport, self.assertRaises(Exception):
                    observer.observe(self.pin, runtime, ANCHOR, self.provider)
                self.assertNotIn("homelab_audit\r", channel.sent)
                self.assertNotIn("A" * 32 + "\r", channel.sent)
                self.assertFalse((runtime / "evidence.json").exists())
                self.assertTrue(
                    (runtime / "captures/received.raw").read_bytes().endswith(injected)
                )

    def test_exact_pager_erasure_and_fragmented_crlf_are_allowed(self):
        pager = observer.collector.capture.PAGER
        erased = pager + "\x08 \x08" * len(pager)
        version = VERSION.replace("\nUNIT", "\n" + erased + "UNIT")
        full = response(observer.COMMANDS[0], version)[0]
        split = full.index(b"\r\n") + 1
        channel, transport = self.transport(overrides={0: [full[:split], full[split:]]})
        original_send = channel.sendall

        def sendall(text):
            original_send(text)
            if text == "enable\r":
                channel.chunks = [b"enable\r", b"\nUser Name:"]

        channel.sendall = sendall
        channel.chunks = [b"\r", b"\nSSH@headwater>"]
        with transport:
            evidence = self.observe()
        self.assertEqual(evidence["responses"][observer.COMMANDS[0]], VERSION)
        self.assertIn(" ", channel.sent)
        self.assertIn(
            erased.encode(), (self.runtime / "captures/received.raw").read_bytes()
        )
        self.assertEqual(
            observer.engine.evidence_config(evidence, observer.PORT), (ANCHOR, ANCHOR)
        )

    def test_final_queued_denial_extra_prompt_or_partial_tail_rejected(self):
        tails = (
            b"\r\n% denied trailing response\r\nSSH@headwater#",
            b"\r\nSSH@headwater#",
            b"\r\nSSH@headwater",
        )
        for index, tail in enumerate(tails):
            with self.subTest(tail=tail):
                runtime = self.runtime / f"tail-{index}"
                runtime.mkdir(mode=0o700)
                full = response(observer.COMMANDS[-1], "detail fixture")[0]
                channel, transport = self.transport(overrides={5: [full, tail]})
                with transport, self.assertRaises(observer.Rejected):
                    observer.observe(self.pin, runtime, ANCHOR, self.provider)
                self.assertEqual(channel.chunks, [])
                wire = (runtime / "captures/received.raw").read_bytes()
                self.assertTrue(wire.endswith(full + tail))
                self.assertFalse((runtime / "evidence.json").exists())

    def test_delayed_pager_prompt_and_erasure_wait_for_exact_completion(self):
        pager = observer.collector.capture.PAGER
        erased = pager + "\x08 \x08" * len(pager)
        for index, split in enumerate((4, len(pager), len(pager) + 7)):
            runtime = self.runtime / f"pager-{index}"
            runtime.mkdir(mode=0o700)
            first = (observer.COMMANDS[2] + "\r\n" + erased[:split]).encode()
            rest = (erased[split:] + CONFIG + "\r\nSSH@headwater#").encode()
            channel, transport = self.transport(overrides={2: [first, rest]})
            original_recv = channel.recv
            received_at = None

            def recv(size):
                nonlocal received_at
                result = original_recv(size)
                if result == first:
                    received_at = time.monotonic()
                return result

            def ready():
                if received_at is not None and channel.chunks == [rest]:
                    return time.monotonic() - received_at >= 0.075
                return bool(channel.chunks)

            channel.recv = recv
            channel.recv_ready = ready
            with transport:
                evidence = observer.observe(self.pin, runtime, ANCHOR, self.provider)
            self.assertEqual(evidence["responses"][observer.COMMANDS[2]], CONFIG)
            self.assertEqual(channel.chunks, [])
            self.assertEqual(channel.sent.count(" "), 1)

    def test_pending_pager_cannot_hide_denial_or_overwrite(self):
        for index, prefix in enumerate(("% denied\r\n", "\x7f", "\x08")):
            runtime = self.runtime / f"bad-pager-{index}"
            runtime.mkdir(mode=0o700)
            raw = (
                observer.COMMANDS[2]
                + "\r\n"
                + prefix
                + observer.collector.capture.PAGER
            ).encode()
            channel, transport = self.transport(overrides={2: [raw]})
            with transport, self.assertRaises((observer.Rejected, ValueError)):
                observer.observe(self.pin, runtime, ANCHOR, self.provider)
            self.assertFalse((runtime / "evidence.json").exists())
            self.assertTrue(
                (runtime / "captures/received.raw").read_bytes().endswith(raw)
            )

    def test_pager_after_complete_terminal_rejects_without_continuation(self):
        pager = observer.collector.capture.PAGER
        erased = pager + "\x08 \x08" * len(pager)
        for index, suffix in enumerate((pager[:4], pager, erased)):
            runtime = self.runtime / f"terminal-pager-{index}"
            runtime.mkdir(mode=0o700)
            full = response(observer.COMMANDS[-1], "detail fixture")[0]
            raw = full + b"\r\n" + suffix.encode()
            channel, transport = self.transport(overrides={5: [raw]})
            with (
                transport,
                self.assertRaisesRegex(observer.Rejected, "terminal boundary"),
            ):
                observer.observe(self.pin, runtime, ANCHOR, self.provider)
            self.assertNotIn(" ", channel.sent)
            self.assertFalse((runtime / "evidence.json").exists())
            self.assertTrue(
                (runtime / "captures/received.raw").read_bytes().endswith(raw)
            )

    def test_pending_pager_timeout_retains_wire_without_evidence(self):
        raw = (
            observer.COMMANDS[2] + "\r\n" + observer.collector.capture.PAGER
        ).encode()
        channel, transport = self.transport(overrides={2: [raw]})
        original_recv = channel.recv
        pending = False
        clock = 0.0

        def recv(size):
            nonlocal pending
            result = original_recv(size)
            if result == raw:
                pending = True
            return result

        def monotonic():
            nonlocal clock
            clock += 1.0 if pending else 0.02
            return clock

        channel.recv = recv
        with (
            transport,
            patch.object(observer.time, "monotonic", side_effect=monotonic),
            self.assertRaisesRegex(observer.Rejected, "incomplete response"),
        ):
            self.observe()
        self.assertFalse((self.runtime / "evidence.json").exists())
        self.assertTrue(
            (self.runtime / "captures/received.raw").read_bytes().endswith(raw)
        )

    def test_fragmented_final_prompt_reassembled_before_success(self):
        full = response(observer.COMMANDS[-1], "detail fixture")[0]
        fragments = [full[:-1], full[-1:]]
        channel, transport = self.transport(overrides={5: fragments})
        with transport:
            evidence = self.observe()
        self.assertEqual(channel.chunks, [])
        self.assertEqual(evidence["responses"][observer.COMMANDS[-1]], "detail fixture")
        self.assertTrue(
            (self.runtime / "captures/received.raw").read_bytes().endswith(full)
        )

    def test_delayed_ordinary_body_and_crlf_wait_for_complete_prompt(self):
        full = response(observer.COMMANDS[4], "mac fixture")[0]
        split = full.index(b"\r\n") + 1
        channel, transport = self.transport(overrides={4: [full[:split], full[split:]]})
        original_recv = channel.recv
        received_at = None

        def recv(size):
            nonlocal received_at
            result = original_recv(size)
            if result == full[:split]:
                received_at = time.monotonic()
            return result

        def ready():
            if received_at is not None and channel.chunks == [full[split:]]:
                return time.monotonic() - received_at >= 0.075
            return bool(channel.chunks)

        with (
            transport,
            patch.object(channel, "recv", side_effect=recv),
            patch.object(channel, "recv_ready", side_effect=ready),
        ):
            evidence = self.observe()
        self.assertEqual(evidence["responses"][observer.COMMANDS[4]], "mac fixture")
        self.assertEqual(channel.chunks, [])
        self.assertIn(full, (self.runtime / "captures/received.raw").read_bytes())

    def test_delayed_body_without_boundary_waits_for_prompt(self):
        first = (observer.COMMANDS[4] + "\r\nmac fixture").encode()
        rest = b"\r\nSSH@headwater#"
        channel, transport = self.transport(overrides={4: [first, rest]})
        original_recv = channel.recv
        received_at = None

        def recv(size):
            nonlocal received_at
            result = original_recv(size)
            if result == first:
                received_at = time.monotonic()
            return result

        def ready():
            if received_at is not None and channel.chunks == [rest]:
                return time.monotonic() - received_at >= 0.075
            return bool(channel.chunks)

        with (
            transport,
            patch.object(channel, "recv", side_effect=recv),
            patch.object(channel, "recv_ready", side_effect=ready),
        ):
            evidence = self.observe()
        self.assertEqual(evidence["responses"][observer.COMMANDS[4]], "mac fixture")
        self.assertEqual(channel.chunks, [])

    def test_partial_body_times_out_without_evidence_and_retains_wire(self):
        partial = (observer.COMMANDS[4] + "\r\nmac partial fixture").encode()
        channel, transport = self.transport(overrides={4: [partial]})
        real_monotonic = time.monotonic
        original_recv = channel.recv
        partial_received = False
        clock_calls = 0

        def recv(size):
            nonlocal partial_received
            result = original_recv(size)
            if result == partial:
                partial_received = True
            return result

        def monotonic():
            nonlocal clock_calls
            if partial_received:
                clock_calls += 1
                return real_monotonic() + (21 if clock_calls > 1 else 0)
            return real_monotonic()

        with (
            transport,
            patch.object(channel, "recv", side_effect=recv),
            patch.object(observer.time, "monotonic", side_effect=monotonic),
            self.assertRaisesRegex(observer.Rejected, "incomplete response"),
        ):
            self.observe()
        self.assertFalse((self.runtime / "evidence.json").exists())
        self.assertTrue(
            (self.runtime / "captures/received.raw").read_bytes().endswith(partial)
        )
        self.assertEqual(len(channel.sent), 8)

    def test_delayed_tail_within_quiet_window_is_drained_and_rejected(self):
        full = response(observer.COMMANDS[-1], "detail fixture")[0]
        tail = b"\r\n% denied trailing response\r\nSSH@headwater#"
        channel, transport = self.transport(overrides={5: [full, tail]})
        original_recv = channel.recv
        received_at = None

        def recv(size):
            nonlocal received_at
            result = original_recv(size)
            if result == full:
                received_at = time.monotonic()
            return result

        def ready():
            if received_at is not None and channel.chunks == [tail]:
                return time.monotonic() - received_at >= 0.025
            return bool(channel.chunks)

        with (
            transport,
            patch.object(channel, "recv", side_effect=recv),
            patch.object(channel, "recv_ready", side_effect=ready),
            self.assertRaises(observer.Rejected),
        ):
            self.observe()
        self.assertEqual(channel.chunks, [])
        self.assertTrue(
            (self.runtime / "captures/received.raw").read_bytes().endswith(full + tail)
        )
        self.assertFalse((self.runtime / "evidence.json").exists())

    def test_initial_and_enable_challenge_queued_prompt_rejected(self):
        for index in range(2):
            runtime = self.runtime / f"enable-tail-{index}"
            runtime.mkdir(mode=0o700)
            channel, transport = self.transport()
            if index == 0:
                channel.chunks = [b"SSH@headwater>", b"\r\nSSH@headwater#"]
            else:
                send = channel.sendall

                def sendall(text):
                    send(text)
                    if text == "enable\r":
                        channel.chunks.append(b"\r\nSSH@headwater#")

                channel.sendall = sendall
            with transport, self.assertRaises(observer.Rejected):
                observer.observe(self.pin, runtime, ANCHOR, self.provider)
            self.assertEqual(channel.chunks, [])
            self.assertFalse((runtime / "evidence.json").exists())
            self.assertTrue(
                (runtime / "captures/received.raw")
                .read_bytes()
                .endswith(b"\r\nSSH@headwater#")
            )
            self.assertLessEqual(len(channel.sent), 1)

    def test_initial_privileged_prompt_preserves_all_captures_but_rejects_shape(self):
        channel, transport = self.transport()
        channel.chunks = [b"SSH@headwater#"]
        with (
            transport,
            self.assertRaisesRegex(observer.engine.Rejected, "raw capture bindings"),
        ):
            self.observe()
        self.assertEqual(
            len(list((self.runtime / "captures").glob("capture-*.txt"))), 7
        )
        self.assertTrue((self.runtime / "captures/received.raw").exists())
        self.assertFalse((self.runtime / "evidence.json").exists())

    def test_async_provider_rejected_and_coroutine_closed(self):
        async def password():
            return "A" * 32

        coroutine = password()
        with self.assertRaises(observer.Rejected):
            observer._AuditInput(lambda: coroutine)["audit_password"]
        self.assertIsNone(coroutine.cr_frame)

    def test_provider_source_drift_rejected_before_return_to_transport(self):
        original = dict(observer.SOURCE_SHA256)

        def provider():
            observer.SOURCE_SHA256["observation"] = "0" * 64
            return "A" * 32

        try:
            with self.assertRaisesRegex(observer.Rejected, "source drift"):
                observer._AuditInput(provider)["audit_password"]
        finally:
            observer.SOURCE_SHA256.clear()
            observer.SOURCE_SHA256.update(original)

    def test_lazy_provider_audit_only_validated_once(self):
        payload = observer._AuditInput(self.provider)
        with self.assertRaises(observer.Rejected):
            payload["root_password"]
        self.provider.assert_not_called()
        self.assertEqual(payload["audit_password"], "A" * 32)
        self.assertEqual(payload["audit_password"], "A" * 32)
        self.provider.assert_called_once_with()
        for value in (None, {"root_password": "A" * 32}, "short", "A" * 32 + "\n"):
            with self.assertRaises(observer.Rejected):
                observer._AuditInput(lambda: value)["audit_password"]


if __name__ == "__main__":
    unittest.main()
