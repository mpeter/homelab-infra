"""Offline real TLS tests for client-completed iDRAC chain verification."""

from datetime import UTC, datetime, timedelta
import gzip
from pathlib import Path
import socket
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import client_trust as c
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def certificate(name, issuer, key, issuer_key, *, ca, san=None):
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
            False,
        )
        .add_extension(
            x509.KeyUsage(True, False, not ca, False, False, ca, ca, None, None), True
        )
    )
    if san:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(san)]), False
        )
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False
        )
    return builder.sign(issuer_key, hashes.SHA256())


def pem(cert):
    return cert.public_bytes(serialization.Encoding.PEM)


class ClientTrustTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.root_name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "fixture root")]
        )
        self.ca_name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "fixture intermediate")]
        )
        self.root = certificate(
            self.root_name, self.root_name, self.root_key, self.root_key, ca=True
        )
        self.ca = certificate(
            self.ca_name, self.root_name, self.ca_key, self.root_key, ca=True
        )
        self.leaf = self.new_leaf()
        self.roots = self.directory / "roots.pem"
        self.roots.write_bytes(pem(self.root))
        self.key_path = self.directory / "key.pem"
        self.key_path.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.leaf_der, self.chain = c.issuance(
            pem(self.leaf),
            pem(self.ca),
            c.digest(c.certificate_der(self.leaf)),
            c.digest(pem(self.ca)),
        )

    def new_leaf(self, name=c.NAME):
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
        return certificate(
            subject, self.ca_name, self.key, self.ca_key, ca=False, san=name
        )

    def live_fixture(
        self, client, roots, *, server_leaf=None, login=False, status=200, trickle=None
    ):
        cert_path = self.directory / "server.pem"
        cert_path.write_bytes(pem(server_leaf or self.leaf))
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(cert_path, self.key_path)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        address = listener.getsockname()
        requests = []

        def serve():
            try:
                raw, _ = listener.accept()
                with raw:
                    with server.wrap_socket(raw, server_side=True) as peer:
                        peer.settimeout(5)
                        if login:
                            requests.append(peer.recv(4096))
                            body = gzip.compress(b"<html>fixture login</html>")
                            header = (
                                f"HTTP/1.1 {status} fixture\r\nContent-Encoding: gzip\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                            ).encode()
                            if trickle == "header":
                                for byte in header:
                                    peer.sendall(bytes([byte]))
                                    time.sleep(0.03)
                                peer.sendall(body)
                            elif trickle == "body":
                                peer.sendall(header)
                                for byte in body:
                                    peer.sendall(bytes([byte]))
                                    time.sleep(0.03)
                            else:
                                peer.sendall(header + body)
            except (ssl.SSLError, OSError):
                pass
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        original = socket.create_connection

        def connect(target, timeout):
            self.assertEqual(target, (c.NAME, 443))
            return original(address, timeout=timeout)

        client_peers = []
        original_wrap = client.wrap_socket

        def wrap(*args, **kwargs):
            peer = original_wrap(*args, **kwargs)
            client_peers.append(peer)
            return peer

        try:
            with (
                patch.object(c.socket, "create_connection", side_effect=connect),
                patch.object(client, "wrap_socket", side_effect=wrap),
            ):
                result = c.probe(
                    client, roots, self.leaf_der, self.chain, https_login=login
                )
                return result, requests
        finally:
            thread.join(6)
            self.assertFalse(thread.is_alive())
            if trickle is not None:
                self.assertEqual(len(client_peers), 1)
                self.assertEqual(client_peers[0].fileno(), -1)

    def test_leaf_only_server_normal_root_and_gzip_login(self):
        context, roots = c.client_context(self.roots, self.chain)
        result, requests = self.live_fixture(context, roots, login=True)
        self.assertFalse(result["server_sent_intermediates_complete_for_verified_path"])
        self.assertTrue(result["terminal_anchor_in_original_roots"])
        self.assertTrue(result["terminal_anchor_self_signed"])
        self.assertEqual(len(result["served_chain"]), 1)
        self.assertEqual(len(result["verified_chain"]), 3)
        self.assertTrue(all("not_after" in cert for cert in result["verified_chain"]))
        self.assertIn(b"Accept-Encoding: gzip", requests[0])
        self.assertEqual(result["http_response"]["decoded_bytes"], 26)
        self.assertFalse(result["ee_trust_store_qualified"])

    def test_wrong_name_rejected_by_real_tls(self):
        context, roots = c.client_context(self.roots, self.chain)
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.live_fixture(
                context, roots, server_leaf=self.new_leaf("wrong.example")
            )

    def test_changed_valid_leaf_rejected(self):
        context, roots = c.client_context(self.roots, self.chain)
        with self.assertRaisesRegex(ValueError, "live leaf"):
            self.live_fixture(context, roots, server_leaf=self.new_leaf())

    def test_missing_client_chain_rejected_by_real_tls(self):
        context = ssl.create_default_context(cafile=str(self.roots))
        context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.live_fixture(context, {c.certificate_der(self.root)})

    def test_wrong_supplied_chain_and_changed_bytes_rejected(self):
        wrong = certificate(
            self.ca_name, self.root_name, self.root_key, self.root_key, ca=True
        )
        with self.assertRaises((ValueError, TypeError)):
            c.issuance(
                pem(self.leaf),
                pem(wrong),
                c.digest(self.leaf_der),
                c.digest(pem(wrong)),
            )
        with self.assertRaisesRegex(ValueError, "chain bytes"):
            c.issuance(
                pem(self.leaf),
                pem(self.ca) + b"\n",
                c.digest(self.leaf_der),
                c.digest(pem(self.ca)),
            )

    def test_supplied_leaf_or_self_signed_root_rejected(self):
        for chain in (pem(self.leaf), pem(self.root)):
            with self.assertRaises(ValueError):
                c.issuance(
                    pem(self.leaf), chain, c.digest(self.leaf_der), c.digest(chain)
                )

    def test_partial_chain_and_disabled_name_rejected_before_connect(self):
        for field in ("partial", "name"):
            context, roots = c.client_context(self.roots, self.chain)
            if field == "partial":
                context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
            else:
                context.check_hostname = False
            with patch.object(c.socket, "create_connection") as connect:
                with self.assertRaises(ValueError):
                    c.probe(context, roots, self.leaf_der, self.chain)
                connect.assert_not_called()

    def test_supplied_or_nonoriginal_anchor_rejected(self):
        root = c.certificate_der(self.root)
        for supplied, original in ([root], {root}), (self.chain, set()):
            with self.assertRaises(ValueError):
                c.verified_path(
                    [self.leaf_der],
                    [self.leaf_der, root],
                    self.leaf_der,
                    supplied,
                    original,
                )

    def test_non_self_signed_original_anchor_rejected(self):
        ca = c.certificate_der(self.ca)
        with self.assertRaises(ValueError):
            c.verified_path(
                [self.leaf_der], [self.leaf_der, ca], self.leaf_der, [], {ca}
            )

    def test_http_failure_not_accepted(self):
        context, roots = c.client_context(self.roots, self.chain)
        with self.assertRaises(ValueError):
            self.live_fixture(context, roots, login=True, status=404)

    def test_slow_trickle_headers_and_body_have_overall_deadline(self):
        for trickle in ("header", "body"):
            with self.subTest(trickle=trickle):
                context, roots = c.client_context(self.roots, self.chain)
                started = time.monotonic()
                with patch.object(c, "DEADLINE_SECONDS", 0.25):
                    with self.assertRaisesRegex(TimeoutError, "overall HTTPS deadline"):
                        self.live_fixture(context, roots, login=True, trickle=trickle)
                # Each 30ms byte defeats a per-read socket timeout; the entire
                # response would take >1s without the overall watchdog.
                self.assertLess(time.monotonic() - started, 0.8)

    def test_missing_chain_runtime_capability_fails_before_connect(self):
        context, roots = c.client_context(self.roots, self.chain)
        with (
            patch.object(c.ssl, "SSLSocket", object),
            patch.object(c.socket, "create_connection") as connect,
        ):
            with self.assertRaises(RuntimeError):
                c.probe(context, roots, self.leaf_der, self.chain)
            connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
