"""Read-only iDRAC client-completed chain verification against ordinary roots."""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
import hashlib
import http.client
import json
from pathlib import Path
import re
import socket
import ssl
import sys
import threading
import time
import zlib

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

NAME = "idrac01.lab.kcd.one"
CA_BUNDLE = Path("/etc/pki/tls/certs/ca-bundle.crt")
LIMIT = 128 * 1024
DEADLINE_SECONDS = 30


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def certificate_der(cert: x509.Certificate) -> bytes:
    return cert.public_bytes(serialization.Encoding.DER)


def certificate_record(raw: bytes) -> dict[str, str]:
    cert = x509.load_der_x509_certificate(raw)
    return {
        "der_sha256": digest(raw),
        "subject": cert.subject.rfc4514_string(),
        "issuer": cert.issuer.rfc4514_string(),
        "not_after": cert.not_valid_after_utc.isoformat(),
    }


def public_file(path: Path) -> bytes:
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("public certificate input missing or oversized")
    raw = path.read_bytes()
    if not raw or len(raw) > LIMIT or b"PRIVATE KEY" in raw:
        raise ValueError("input is not bounded public certificate material")
    return raw


def issuance(
    leaf_pem: bytes, chain_pem: bytes, leaf_der_sha256: str, chain_sha256: str
) -> tuple[bytes, list[bytes]]:
    if not all(
        re.fullmatch(r"[0-9a-f]{64}", pin) for pin in (leaf_der_sha256, chain_sha256)
    ):
        raise ValueError("issuance hashes must be SHA256 hex")
    if digest(chain_pem) != chain_sha256:
        raise ValueError("issuance chain bytes changed")
    leaves = x509.load_pem_x509_certificates(leaf_pem)
    chain = x509.load_pem_x509_certificates(chain_pem)
    if len(leaves) != 1 or not chain or len(chain) > 8:
        raise ValueError("one issuance leaf and bounded CA chain required")
    leaf = leaves[0]
    leaf_der = certificate_der(leaf)
    if digest(leaf_der) != leaf_der_sha256:
        raise ValueError("issuance leaf changed")
    if leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        raise ValueError("issuance leaf cannot be a CA")
    san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if list(san) != [x509.DNSName(NAME)]:
        raise ValueError("issuance SAN must be the exact management name")
    intermediates = []
    now = datetime.now(UTC)
    for cert in [leaf, *chain]:
        if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
            raise ValueError("issuance certificate outside validity window")
    for cert in chain:
        raw = certificate_der(cert)
        if (
            raw == leaf_der
            or cert.subject == cert.issuer
            or not cert.extensions.get_extension_for_class(
                x509.BasicConstraints
            ).value.ca
            or raw in intermediates
        ):
            raise ValueError(
                "supplied chain must contain distinct non-self-issued CAs only"
            )
        intermediates.append(raw)
    for child, issuer in zip([leaf, *chain[:-1]], chain, strict=True):
        try:
            child.verify_directly_issued_by(issuer)
        except InvalidSignature:
            raise ValueError("supplied issuance chain signature differs") from None
    return leaf_der, intermediates


def require_context(context: ssl.SSLContext) -> None:
    if (
        not context.check_hostname
        or context.verify_mode != ssl.CERT_REQUIRED
        or context.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN
    ):
        raise ValueError("normal name/root validation and PARTIAL_CHAIN off required")


def client_context(
    roots: Path, intermediates: list[bytes]
) -> tuple[ssl.SSLContext, set[bytes]]:
    context = ssl.create_default_context(cafile=str(roots))
    context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    ordinary_roots = set(context.get_ca_certs(binary_form=True))
    if not ordinary_roots:
        raise ValueError("ordinary root store is empty")
    for raw in intermediates:
        if raw in ordinary_roots:
            raise ValueError("supplied intermediate overlaps ordinary roots")
    # These certificates aid path construction; the terminal anchor must remain
    # an original self-signed root, independently checked after the handshake.
    context.load_verify_locations(
        cadata="\n".join(ssl.DER_cert_to_PEM_cert(raw) for raw in intermediates)
    )
    require_context(context)
    return context, ordinary_roots


def verified_path(
    served: list[bytes],
    verified: list[bytes],
    leaf: bytes,
    intermediates: list[bytes],
    ordinary_roots: set[bytes],
) -> dict[str, object]:
    if not served or served[0] != leaf or not verified or verified[0] != leaf:
        raise ValueError("live leaf differs from current issuance")
    terminal = verified[-1]
    if terminal not in ordinary_roots or terminal in intermediates or terminal == leaf:
        raise ValueError("terminal anchor is not an original ordinary root")
    root = x509.load_der_x509_certificate(terminal)
    if (
        root.subject != root.issuer
        or not root.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    ):
        raise ValueError("terminal anchor is not a self-issued CA")
    try:
        root.verify_directly_issued_by(root)
    except InvalidSignature:
        raise ValueError("ordinary terminal root self-signature invalid") from None
    server_complete = all(raw in served[1:] for raw in verified[1:-1])
    return {
        "served_chain": [certificate_record(raw) for raw in served],
        "verified_chain": [certificate_record(raw) for raw in verified],
        "supplied_issuance_chain": [certificate_record(raw) for raw in intermediates],
        "terminal_anchor_in_original_roots": True,
        "terminal_anchor_self_signed": True,
        "server_sent_intermediates_complete_for_verified_path": server_complete,
        "client_supplied_issuance_intermediates": True,
    }


@contextmanager
def response_deadline(peer: ssl.SSLSocket, deadline: float) -> Iterator[None]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("overall HTTPS deadline expired")

    def expire() -> None:
        # Shutdown interrupts blocking makefile reads even when bytes trickle.
        try:
            peer.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        finally:
            peer.close()

    watchdog = threading.Timer(remaining, expire)
    watchdog.daemon = True
    watchdog.start()
    try:
        yield
        if time.monotonic() >= deadline:
            raise TimeoutError("overall HTTPS deadline expired")
    except Exception:
        if time.monotonic() >= deadline:
            raise TimeoutError("overall HTTPS deadline expired") from None
        raise
    finally:
        watchdog.cancel()
        watchdog.join()


def login_response(peer: ssl.SSLSocket, deadline: float) -> dict[str, object]:
    with response_deadline(peer, deadline):
        peer.sendall(
            (
                "GET /login.html HTTP/1.1\r\nHost: "
                + NAME
                + "\r\nAccept-Encoding: gzip\r\nConnection: close\r\n\r\n"
            ).encode()
        )
        response = http.client.HTTPResponse(peer)
        try:
            response.begin()
            if response.status != 200:
                raise ValueError("login response is not HTTP200")
            body = response.read(LIMIT + 1)
            if not body or len(body) > LIMIT:
                raise ValueError("login response body empty or oversized")
            encoding = response.getheader("Content-Encoding", "identity").lower()
            decoded = body
            if encoding == "gzip":
                inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)
                decoded = inflater.decompress(body, LIMIT + 1)
                if len(decoded) > LIMIT or not inflater.eof or inflater.unused_data:
                    raise ValueError("gzip body oversized, incomplete or concatenated")
            elif encoding != "identity":
                raise ValueError("unexpected login content encoding")
            if not decoded:
                raise ValueError("decoded login body is empty")
            return {
                "path": "/login.html",
                "status": response.status,
                "request_accept_encoding": "gzip",
                "content_encoding": encoding,
                "body_bytes": len(body),
                "decoded_bytes": len(decoded),
                "decoded_sha256": digest(decoded),
            }
        finally:
            response.close()


def probe(
    context: ssl.SSLContext,
    ordinary_roots: set[bytes],
    leaf: bytes,
    intermediates: list[bytes],
    *,
    https_login: bool = False,
) -> dict[str, object]:
    if not all(
        hasattr(ssl.SSLSocket, name)
        for name in ("get_verified_chain", "get_unverified_chain")
    ):
        raise RuntimeError("Python SSL chain APIs required (Python3.13 or newer)")
    require_context(context)
    deadline = time.monotonic() + DEADLINE_SECONDS
    with socket.create_connection((NAME, 443), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=NAME) as peer:
            peer.settimeout(min(5, max(0.01, deadline - time.monotonic())))
            result = verified_path(
                peer.get_unverified_chain(),
                peer.get_verified_chain(),
                leaf,
                intermediates,
                ordinary_roots,
            )
            require_context(context)
            result.update(
                observed_at=datetime.now(UTC).isoformat(),
                normal_CA_name_verified=True,
                hostname=NAME,
                connected_address=peer.getpeername()[0],
                partial_chain_disabled=True,
                tls_version=peer.version(),
                http_requested=https_login,
                credentials_used=False,
                server_configuration_changed=False,
                browser_trust_verified=False,
                ee_trust_store_qualified=False,
            )
            if https_login:
                result["http_response"] = login_response(peer, deadline)
            return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issuance-leaf", type=Path, required=True)
    parser.add_argument("--issuance-chain", type=Path, required=True)
    parser.add_argument("--leaf-der-sha256", required=True)
    parser.add_argument("--chain-sha256", required=True)
    parser.add_argument("--https-login", action="store_true")
    args = parser.parse_args()
    leaf, chain = issuance(
        public_file(args.issuance_leaf),
        public_file(args.issuance_chain),
        args.leaf_der_sha256,
        args.chain_sha256,
    )
    ca_raw = CA_BUNDLE.read_bytes()
    context, roots = client_context(CA_BUNDLE, chain)
    if CA_BUNDLE.read_bytes() != ca_raw:
        raise ValueError("ordinary root bundle changed during context construction")
    result = probe(context, roots, leaf, chain, https_login=args.https_login)
    if CA_BUNDLE.read_bytes() != ca_raw:
        raise ValueError("ordinary root bundle changed during verification")
    result.update(
        issuance_leaf_der_sha256=args.leaf_der_sha256,
        issuance_chain_sha256=args.chain_sha256,
        ordinary_ca_bundle_sha256=digest(ca_raw),
        runtime_python=sys.version.split()[0],
        runtime_openssl=ssl.OPENSSL_VERSION,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        RuntimeError,
        OSError,
        ssl.SSLError,
        http.client.HTTPException,
        zlib.error,
    ):
        print(
            "iDRAC client trust verification failed; no credentials used",
            file=sys.stderr,
        )
        sys.exit(1)
