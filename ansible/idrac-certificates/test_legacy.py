"""Offline certificate parsing, custody and submission boundary tests."""

import hashlib
import json
import ssl
import stat
import subprocess
import tempfile
import socket
import threading
from contextlib import contextmanager
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import legacy
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def certificate(subject, issuer, public_key, signing_key, *, ca, san=None):
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    )
    if san is not None:
        builder = builder.add_extension(
            x509.SubjectAlternativeName(san), critical=False
        )
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False
        )
    return builder.sign(signing_key, hashes.SHA256())


class LegacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.root.chmod(0o700)
        self.journal = self.root / "journal"
        self.journal.mkdir(mode=0o700)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        root_name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "Offline test root")]
        )
        ca_name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "Offline intermediate")]
        )
        self.ca = certificate(ca_name, root_name, ca_key.public_key(), ca_key, ca=True)
        self.leaf = certificate(
            x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, legacy.DESIRED_NAME)]),
            ca_name,
            self.key.public_key(),
            ca_key,
            ca=False,
            san=[x509.DNSName(legacy.DESIRED_NAME)],
        )
        self.paths = legacy.ArtifactPaths(
            self.root / "key.pem", self.root / "leaf.pem", self.root / "fullchain.pem"
        )
        self.paths.private_key.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        self.save_leaf(self.leaf)
        self.paths.private_key.chmod(0o600)
        self.runtime = legacy.RuntimePaths(
            self.root / "client", self.root / "bootstrap.pem"
        )

    def save_leaf(self, cert):
        self.paths.leaf.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        self.paths.fullchain.write_bytes(
            self.paths.leaf.read_bytes()
            + self.ca.public_bytes(serialization.Encoding.PEM)
        )
        self.paths.leaf.chmod(0o600)
        self.paths.fullchain.chmod(0o600)
        self.pins = legacy.ArtifactPins(
            hashlib.sha256(self.paths.leaf.read_bytes()).hexdigest(),
            hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest(),
            hashlib.sha256(
                self.key.public_key().public_bytes(
                    serialization.Encoding.DER,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            ).hexdigest(),
            hashlib.sha256(self.paths.fullchain.read_bytes()).hexdigest(),
        )

    def execute(self):
        return legacy.execute_upload(
            legacy.Operation.KEY_UPLOAD,
            self.runtime,
            self.paths,
            self.pins,
            credential=b"synthetic-secret",
            journal=self.journal,
            authorized_operation=legacy.Operation.KEY_UPLOAD,
        )

    def test_real_certificate_parse_and_system_chain_rejection(self):
        # The synthetic issuer is not system-trusted; local parsing must not grant trust.
        with self.assertRaisesRegex(legacy.Rejected, "chain/hostname"):
            legacy.validate_artifacts(self.paths, self.pins)

    def test_valid_artifact_checks_and_exact_default_trust_command(self):
        with patch.object(
            legacy.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
        ) as run:
            legacy.validate_artifacts(self.paths, self.pins)
        argv = run.call_args.args[0]
        self.assertEqual(argv[:3], ["openssl", "verify", "-purpose"])
        self.assertIn("sslserver", argv)
        self.assertEqual(argv[argv.index("-verify_hostname") + 1], legacy.DESIRED_NAME)
        self.assertNotIn("-CAfile", argv)
        self.assertNotIn("-no_check_time", argv)

    def test_mismatched_key_receipt_san_and_permissions_stop_before_network(self):
        for bad in (
            replace(self.pins, key_spki_sha256="0" * 64),
            replace(self.pins, fullchain_pem_sha256="0" * 64),
        ):
            with (
                self.assertRaises(legacy.Rejected),
                patch.object(legacy.subprocess, "run") as run,
            ):
                legacy.validate_artifacts(self.paths, bad)
            run.assert_not_called()
        bad_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.paths.private_key.write_bytes(
            bad_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        with self.assertRaisesRegex(legacy.Rejected, "SPKI differ"):
            legacy.validate_artifacts(self.paths, self.pins)
        self.paths.private_key.chmod(0o644)
        with self.assertRaises(legacy.Rejected):
            legacy.validate_artifacts(self.paths, self.pins)

    def test_san_alias_and_root_in_fullchain_rejected(self):
        bad = certificate(
            self.leaf.subject,
            self.ca.subject,
            self.key.public_key(),
            self.key,
            ca=False,
            san=[x509.DNSName(legacy.DESIRED_NAME), x509.DNSName("alias.example")],
        )
        self.save_leaf(bad)
        with self.assertRaisesRegex(legacy.Rejected, "SAN"):
            legacy.validate_artifacts(self.paths, self.pins)
        self.paths.fullchain.write_bytes(self.paths.leaf.read_bytes())
        with self.assertRaisesRegex(legacy.Rejected, "fullchain"):
            legacy.validate_artifacts(self.paths, self.pins)

    def test_pkcs8_key_and_ecdsa_signed_rsa_leaf_rejected_before_submission(self):
        self.paths.private_key.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        with self.assertRaisesRegex(legacy.Rejected, "traditional RSA"):
            legacy.validate_artifacts(self.paths, self.pins)
        self.paths.private_key.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        ec_signer = ec.generate_private_key(ec.SECP256R1())
        signed = certificate(
            self.leaf.subject,
            self.ca.subject,
            self.key.public_key(),
            ec_signer,
            ca=False,
            san=[x509.DNSName(legacy.DESIRED_NAME)],
        )
        self.save_leaf(signed)
        with (
            patch.object(legacy.subprocess, "run") as run,
            self.assertRaisesRegex(legacy.Rejected, "RSA_WITH_SHA256"),
        ):
            legacy.validate_artifacts(self.paths, self.pins)
        run.assert_not_called()

    def test_private_output_sanitized_not_returned_and_oversize_is_ambiguous(self):
        a, b, c = self.submission_patches()
        with (
            a,
            b,
            c,
            patch.object(
                legacy.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    [], 0, b"uploaded\x1b[31m\x00\r\nreset required", b""
                ),
            ),
        ):
            public = self.execute()
        self.assertNotIn("stdout_sanitized", public)
        receipt = json.loads((self.journal / "sslkeyupload.result.json").read_text())
        self.assertIn("reset required", receipt["stdout_sanitized"])
        for control in ("\x1b", "\x00", "\r"):
            self.assertNotIn(control, receipt["stdout_sanitized"])
        self.journal = self.root / "oversize-journal"
        self.journal.mkdir(mode=0o700)
        a, b, c = self.submission_patches()
        with (
            a,
            b,
            c,
            patch.object(
                legacy.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, b"x" * 8193, b""),
            ) as run,
        ):
            with self.assertRaisesRegex(legacy.SubmissionUncertain, "truncated"):
                self.execute()
            with self.assertRaises(legacy.Rejected):
                self.execute()
            self.assertEqual(run.call_count, 1)
        receipt = json.loads((self.journal / "sslkeyupload.result.json").read_text())
        self.assertEqual(receipt["status"], "output_truncated_submission_unverified")
        self.assertTrue(receipt["output_truncated"])
        self.assertEqual(len(receipt["stdout_sanitized"]), 8192)

    def test_builder_mounts_exact_operation_and_strict_native_ca(self):
        for operation, source in (
            (legacy.Operation.KEY_UPLOAD, self.paths.private_key),
            (legacy.Operation.CERTIFICATE_UPLOAD, self.paths.fullchain),
        ):
            argv = legacy.build_upload_command(operation, self.runtime, self.paths)
            self.assertEqual(
                argv[-5:], [operation.value, "-t", "1", "-f", "/run/upload.pem"]
            )
            self.assertIn("-S", argv)
            self.assertIn(f"{source}:/run/upload.pem:ro,Z", argv)
            self.assertIn(
                f"{self.runtime.bootstrap_leaf}:/etc/pki/tls/cert.pem:ro,Z", argv
            )
            self.assertNotIn("synthetic-secret", " ".join(argv))
        with self.assertRaises(legacy.Rejected):
            legacy.build_upload_command("racreset", self.runtime, self.paths)

    def submission_patches(self):
        return (
            patch.object(legacy, "validate_artifacts"),
            patch.object(legacy, "validate_runtime"),
            patch.object(legacy, "strict_bootstrap_precheck"),
        )

    def test_intent_durable_before_stdin_submission_receipt_and_replay_block(self):
        def submit(argv, **kwargs):
            intent = self.journal / "sslkeyupload.intent.json"
            self.assertEqual(
                json.loads(intent.read_text())["status"], "submission_unknown"
            )
            self.assertEqual(stat.S_IMODE(intent.stat().st_mode), 0o600)
            self.assertEqual(kwargs["input"], b"root\nsynthetic-secret\n")
            return subprocess.CompletedProcess(argv, 0, b"native result", b"")

        a, b, c = self.submission_patches()
        with a, b, c, patch.object(legacy.subprocess, "run", side_effect=submit) as run:
            result = self.execute()
            self.assertFalse(result["final_management_name_https_accepted"])
            self.assertEqual(result["status"], "terminal_result_unverified")
            with self.assertRaisesRegex(legacy.Rejected, "replay"):
                self.execute()
            self.assertEqual(run.call_count, 1)
        self.assertNotIn(
            "synthetic-secret", (self.journal / "sslkeyupload.result.json").read_text()
        )

    def test_timeout_nonzero_and_secret_echo_never_retry(self):
        outcomes = (
            subprocess.TimeoutExpired("synthetic", 30),
            subprocess.CompletedProcess([], 1, b"failure", b""),
            subprocess.CompletedProcess([], 0, b"synthetic-secret", b""),
        )
        for index, outcome in enumerate(outcomes):
            self.journal = self.root / f"journal-{index}"
            self.journal.mkdir(mode=0o700)
            a, b, c = self.submission_patches()
            effects = (
                {"side_effect": outcome}
                if isinstance(outcome, Exception)
                else {"return_value": outcome}
            )
            with a, b, c, patch.object(legacy.subprocess, "run", **effects) as run:
                with self.assertRaises(legacy.SubmissionUncertain):
                    self.execute()
                with self.assertRaises(legacy.Rejected):
                    self.execute()
                self.assertEqual(run.call_count, 1)
            self.assertNotIn(
                "synthetic-secret",
                (self.journal / "sslkeyupload.result.json").read_text(),
            )

    def test_gate_and_certificate_sequence_fail_without_submission(self):
        with patch.object(legacy.subprocess, "run") as run:
            with self.assertRaises(legacy.Rejected):
                legacy.execute_upload(
                    legacy.Operation.KEY_UPLOAD,
                    self.runtime,
                    self.paths,
                    self.pins,
                    credential=b"secret",
                    journal=self.journal,
                )
            with self.assertRaises(FileNotFoundError):
                legacy.execute_upload(
                    legacy.Operation.CERTIFICATE_UPLOAD,
                    self.runtime,
                    self.paths,
                    self.pins,
                    credential=b"secret",
                    journal=self.journal,
                    authorized_operation=legacy.Operation.CERTIFICATE_UPLOAD,
                )
        run.assert_not_called()

    def test_unsafe_paths_and_changed_client_fail_before_external_boundary(self):
        alias = self.root / "alias.pem"
        alias.symlink_to(self.paths.private_key)
        hardlink = self.root / "shared.pem"
        hardlink.hardlink_to(self.paths.private_key)
        for path in (alias, hardlink):
            with self.subTest(path=path), self.assertRaises(legacy.Rejected):
                legacy._private_path(path)
        self.runtime.client_root.mkdir(mode=0o700)
        (self.runtime.client_root / "legacy-lib").mkdir(mode=0o700)
        first = self.runtime.client_root / "libargtable2.so.0"
        first.write_bytes(b"changed binary")
        first.chmod(0o600)
        with (
            patch.object(legacy.subprocess, "run") as run,
            self.assertRaisesRegex(legacy.Rejected, "Client source"),
        ):
            legacy.validate_runtime(self.runtime)
        run.assert_not_called()

    def test_intent_fsync_failure_never_submits_or_replays(self):
        a, b, c = self.submission_patches()
        with (
            a,
            b,
            c,
            patch.object(legacy.os, "fsync", side_effect=OSError("offline fault")),
            patch.object(legacy.subprocess, "run") as run,
        ):
            with self.assertRaises(OSError):
                self.execute()
            with self.assertRaisesRegex(legacy.Rejected, "replay"):
                self.execute()
            run.assert_not_called()
        self.assertTrue((self.journal / "sslkeyupload.intent.json").exists())

    def test_cert_upload_requires_exact_successful_key_artifact_binding(self):
        prior = {
            "operation": "sslkeyupload",
            "returncode": 0,
            "status": "terminal_result_unverified",
            "artifact_pins": {},
        }
        path = self.journal / "sslkeyupload.result.json"
        path.write_text(json.dumps(prior), encoding="utf-8")
        path.chmod(0o600)
        with (
            patch.object(legacy.subprocess, "run") as run,
            self.assertRaisesRegex(legacy.Rejected, "matching"),
        ):
            legacy.execute_upload(
                legacy.Operation.CERTIFICATE_UPLOAD,
                self.runtime,
                self.paths,
                self.pins,
                credential=b"secret",
                journal=self.journal,
                authorized_operation=legacy.Operation.CERTIFICATE_UPLOAD,
            )
        run.assert_not_called()

    def test_bootstrap_precheck_uses_normal_hostname_validation(self):
        context = ssl.create_default_context()
        with (
            patch.object(
                legacy.ssl, "create_default_context", return_value=context
            ) as factory,
            patch.object(
                legacy.socket, "create_connection", side_effect=OSError("offline")
            ),
            self.assertRaises(OSError),
        ):
            legacy.strict_bootstrap_precheck(self.runtime)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        factory.assert_called_once_with(cafile=str(self.runtime.bootstrap_leaf))


class IssuedTrustTests(unittest.TestCase):
    def setUp(self):
        from test_client_trust import ClientTrustTests, pem

        self.fixture = ClientTrustTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.directory = self.fixture.directory
        self.directory.chmod(0o700)
        self.current = self.directory / "current.pem"
        self.current.write_bytes(pem(self.fixture.leaf))
        self.chain = self.directory / "chain.pem"
        self.chain.write_bytes(pem(self.fixture.ca))
        self.native = self.directory / "native.pem"
        self.native.write_bytes(pem(self.fixture.root) + pem(self.fixture.ca))
        for path in (self.current, self.chain, self.native):
            path.chmod(0o600)
        self.trust = legacy.IssuedTrust(
            self.current,
            self.chain,
            self.native,
            legacy.client_trust.digest(self.fixture.leaf_der),
            legacy.client_trust.digest(self.chain.read_bytes()),
        )
        self.runtime = legacy.RuntimePaths(
            self.directory / "client",
            self.directory / "unused-bootstrap.pem",
            self.trust,
        )
        self.artifacts = legacy.ArtifactPaths(self.current, self.current, self.current)
        self.journal = self.directory / "journal"
        self.journal.mkdir(mode=0o700)
        self.pins = legacy.ArtifactPins("", "", "", "")

    @contextmanager
    def peer(self, leaf=None, roots=None):
        from test_client_trust import pem

        server_pem = self.directory / "server.pem"
        server_pem.write_bytes(pem(leaf or self.fixture.leaf))
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(server_pem, self.fixture.key_path)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        address = listener.getsockname()

        def serve():
            try:
                raw, _ = listener.accept()
                with raw, server.wrap_socket(raw, server_side=True):
                    pass
            except (ssl.SSLError, OSError):
                pass
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        original = socket.create_connection

        def connect(target, timeout):
            self.assertEqual(target, (legacy.TARGET_IP, 443))
            self.assertEqual(target, ("10.72.10.11", 443))
            return original(address, timeout=timeout)

        try:
            with (
                patch.object(
                    legacy.client_trust, "CA_BUNDLE", roots or self.fixture.roots
                ),
                patch.object(socket, "create_connection", side_effect=connect),
                patch.object(
                    ssl.SSLSocket, "getpeername", return_value=(legacy.TARGET_IP, 443)
                ),
            ):
                yield
        finally:
            thread.join(timeout=6)
            self.assertFalse(thread.is_alive())

    def execute(self, accept=True):
        return legacy.execute_upload(
            legacy.Operation.KEY_UPLOAD,
            self.runtime,
            self.artifacts,
            self.pins,
            credential=b"synthetic-secret",
            journal=self.journal,
            authorized_operation=legacy.Operation.KEY_UPLOAD,
            accept_native_identity_gap=accept,
        )

    def test_real_issued_precheck_and_fixed_ip_native_command(self):
        with self.peer():
            result = legacy.strict_issued_precheck(self.trust)
        self.assertTrue(result["terminal_anchor_in_original_roots"])
        self.assertTrue(result["partial_chain_disabled"])
        self.assertEqual(result["python_tls_server_name"], legacy.DESIRED_NAME)
        self.assertEqual(result["python_tls_server_name"], "idrac01.lab.kcd.one")
        self.assertEqual(result["fixed_controller_ip"], "10.72.10.11")
        argv = legacy.build_upload_command(
            legacy.Operation.KEY_UPLOAD, self.runtime, self.artifacts
        )
        self.assertEqual(argv[argv.index("-r") + 1], legacy.TARGET_IP)
        self.assertIn("-S", argv)
        self.assertIn(f"{self.native}:/etc/pki/tls/cert.pem:ro,Z", argv)
        self.assertNotIn(str(self.runtime.bootstrap_leaf), " ".join(argv))

    def test_both_issued_upload_commands_target_current_management_ip(self):
        for operation in (
            legacy.Operation.KEY_UPLOAD,
            legacy.Operation.CERTIFICATE_UPLOAD,
        ):
            with self.subTest(operation=operation):
                argv = legacy.build_upload_command(
                    operation, self.runtime, self.artifacts
                )
                self.assertEqual(argv[argv.index("-r") + 1], "10.72.10.11")
                self.assertEqual(
                    argv[argv.index("--add-host") + 1],
                    "idrac01.lab.kcd.one:10.72.10.11",
                )

    def test_issued_mode_requires_explicit_gap_acceptance_before_dispatch(self):
        with patch.object(legacy.subprocess, "run") as run:
            with self.assertRaisesRegex(legacy.Rejected, "explicit acceptance"):
                self.execute(accept=False)
        run.assert_not_called()
        self.assertFalse((self.journal / "sslkeyupload.intent.json").exists())

    def test_wrong_name_changed_leaf_and_untrusted_root_never_dispatch(self):
        from test_client_trust import pem

        unrelated_roots = self.directory / "unrelated.pem"
        unrelated_roots.write_bytes(pem(self.fixture.ca))
        for leaf, roots in (
            (self.fixture.new_leaf("wrong.example"), None),
            (self.fixture.new_leaf(), None),
            (None, unrelated_roots),
        ):
            with (
                self.subTest(leaf=leaf, roots=roots),
                self.peer(leaf, roots),
                patch.object(legacy, "validate_artifacts"),
                patch.object(legacy, "validate_runtime"),
                patch.object(legacy.subprocess, "run") as run,
                self.assertRaises((ValueError, ssl.SSLError)),
            ):
                self.execute()
            run.assert_not_called()
            self.assertFalse((self.journal / "sslkeyupload.intent.json").exists())

    def test_native_bundle_cannot_replace_verified_root_with_leaf(self):
        self.native.write_bytes(self.current.read_bytes() + self.chain.read_bytes())
        with (
            self.peer(),
            patch.object(legacy, "validate_artifacts"),
            patch.object(legacy, "validate_runtime"),
            patch.object(legacy.subprocess, "run") as run,
            self.assertRaisesRegex(legacy.Rejected, "verified ordinary root"),
        ):
            self.execute()
        run.assert_not_called()

    def test_issued_submission_records_identity_gap_and_real_precheck(self):
        with (
            self.peer(),
            patch.object(legacy, "validate_artifacts"),
            patch.object(legacy, "validate_runtime"),
            patch.object(
                legacy.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, b"uploaded", b""),
            ),
        ):
            result = self.execute()
        self.assertTrue(result["native_identity_gap_explicitly_accepted"])
        self.assertFalse(result["native_hostname_verification_proven"])
        self.assertFalse(result["native_current_leaf_verification_proven"])
        self.assertEqual(result["python_tls_server_name"], legacy.DESIRED_NAME)
        self.assertIsNone(result["bootstrap_trust_basis"])
        self.assertEqual(result["native_fixed_controller_ip"], legacy.TARGET_IP)


if __name__ == "__main__":
    unittest.main()
