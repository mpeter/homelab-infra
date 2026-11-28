"""Offline envelope preparation tests; no SSH or qualification actions run."""

import base64
import contextlib
from dataclasses import FrozenInstanceError
import hashlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "qualification_envelope",
    Path(__file__).with_name("qualification-client-envelope.py"),
)
assert SPEC is not None and SPEC.loader is not None
adapter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adapter)
SOURCE = Path(__file__).with_name("lan-qualification-client.py").read_bytes()


def envelope(action="denied", source=SOURCE):
    return json.dumps(
        {
            "version": 1,
            "source_b64": base64.b64encode(source).decode("ascii"),
            "action": action,
        }
    ).encode()


class EnvelopeTests(unittest.TestCase):
    def test_pinned_source_loads_without_file_or_module_registration(self):
        self.assertEqual(
            hashlib.sha256(SOURCE).hexdigest(), adapter.OWNER_SOURCE_SHA256
        )
        with patch.object(socket, "socket") as factory:
            for action in adapter.ACTIONS:
                prepared = adapter.prepare(envelope(action))
                self.assertEqual(prepared.action, action)
                self.assertEqual(prepared.source_sha256, adapter.OWNER_SOURCE_SHA256)
                self.assertEqual(
                    prepared.client.SOURCE_SHA256, adapter.OWNER_SOURCE_SHA256
                )
                self.assertTrue(prepared.client.source_unchanged())
                self.assertNotIn("__file__", prepared.client.__dict__)
                self.assertFalse(prepared.client.__spec__.has_location)
                self.assertEqual(prepared.client.__name__, adapter.MODULE_NAME)
                self.assertNotIn(adapter.MODULE_NAME, sys.modules)
            factory.assert_not_called()

    def test_rejected_source_never_compiles_or_opens_socket(self):
        candidates = [
            envelope(source=SOURCE + b"\n"),
            envelope(source=b"raise RuntimeError('must never execute')"),
            envelope(source=SOURCE.replace(b"192.168.0.250", b"192.168.0.249")),
            envelope(source=b"x" * (adapter.MAX_SOURCE_BYTES + 1)),
            b"x" * (adapter.MAX_ENVELOPE_BYTES + 1),
        ]
        with (
            patch("builtins.compile") as compiler,
            patch.object(socket, "socket") as factory,
        ):
            for raw in candidates:
                with (
                    self.subTest(size=len(raw)),
                    self.assertRaises(adapter.EnvelopeError),
                ):
                    adapter.prepare(raw)
            compiler.assert_not_called()
            factory.assert_not_called()

    def test_schema_constants_duplicates_and_json_bounds(self):
        base = json.loads(envelope())
        candidates = [
            b"",
            b"\xff",
            b"[]",
            b"null",
            b"{}",
            b'{"version":NaN}',
            b'{"version":Infinity}',
            b'{"version":1,"version":1}',
            b"[" * 2000 + b"]" * 2000,
            b'{"version":' + b"9" * 5000 + b"}",
        ]
        for changes in (
            {"version": True},
            {"version": 1.0},
            {"version": 2},
            {"action": "read-any"},
            {"action": []},
            {"source_b64": None},
            {"extra": "192.168.0.1"},
        ):
            candidates.append(json.dumps(base | changes).encode())
        removed = dict(base)
        del removed["action"]
        candidates.append(json.dumps(removed).encode())
        with patch("builtins.compile") as compiler:
            for raw in candidates:
                with (
                    self.subTest(raw=raw[:60]),
                    self.assertRaises(adapter.EnvelopeError),
                ):
                    adapter.prepare(raw)
            compiler.assert_not_called()

    def test_strict_and_canonical_base64(self):
        base = json.loads(envelope())
        bad = [
            "!",
            "é",
            base["source_b64"] + "\n",
            base["source_b64"] + "=",
            "Zh==",
            "Zg===",
        ]
        with patch("builtins.compile") as compiler:
            for encoded in bad:
                with (
                    self.subTest(encoded=encoded[:12]),
                    self.assertRaises(adapter.EnvelopeError),
                ):
                    adapter.prepare(json.dumps(base | {"source_b64": encoded}).encode())
            compiler.assert_not_called()

    def test_immutable_retained_bytes_and_repeated_digest_guard(self):
        prepared = adapter.prepare(envelope())
        loader = prepared.client.__spec__.loader
        with self.assertRaises(FrozenInstanceError):
            loader.source = SOURCE + b"\n"
        # Deliberately bypass Python's frozen-object protection to test the independent hash guard.
        object.__setattr__(loader, "source", SOURCE + b"\n")
        self.assertFalse(prepared.client.source_unchanged())
        with patch.object(socket, "socket") as factory:
            self.assertEqual(
                prepared.client.probe("read_513")["stage"], "source_changed"
            )
            self.assertTrue(
                all(
                    row["stage"] == "source_changed"
                    for row in prepared.client.probe_denied()
                )
            )
            factory.assert_not_called()
        object.__setattr__(loader, "source", bytearray(SOURCE))
        self.assertFalse(prepared.client.source_unchanged())

    def test_bound_reader_survives_spec_or_method_reassignment(self):
        prepared = adapter.prepare(envelope())
        loader = prepared.client.__spec__.loader
        prepared.client.__spec__.loader = None
        with patch.object(type(loader), "get_data", return_value=b"changed"):
            self.assertTrue(prepared.client.source_unchanged())
        object.__setattr__(loader, "source", SOURCE + b"\n")
        self.assertFalse(prepared.client.source_unchanged())

    def test_malformed_retained_mode_has_no_file_fallback(self):
        for location, filename in ((True, False), (False, True)):
            loader = adapter._RetainedSourceLoader(SOURCE)
            spec = importlib.machinery.ModuleSpec(
                adapter.MODULE_NAME, loader, origin=adapter.RETAINED_SOURCE_ORIGIN
            )
            spec.has_location = location
            client = importlib.util.module_from_spec(spec)
            if filename:
                client.__file__ = "forbidden"
            with patch("pathlib.Path.read_bytes") as reader:
                with self.assertRaises(ValueError):
                    loader.exec_module(client)
                reader.assert_not_called()

    def test_closed_cli_and_nonabbreviated_describe(self):
        with patch.object(socket, "socket") as factory:
            for args in ([], ["--desc"], ["--action", "denied"]):
                with (
                    patch.object(sys, "argv", ["envelope", *args]),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    with self.assertRaises(SystemExit) as stopped:
                        adapter.main()
                    self.assertEqual(stopped.exception.code, 2)
            output = io.StringIO()
            with (
                patch.object(sys, "argv", ["envelope", "--describe"]),
                contextlib.redirect_stdout(output),
            ):
                self.assertEqual(adapter.main(), 0)
            self.assertEqual(
                json.loads(output.getvalue())["network_admission"], "closed"
            )
            factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
