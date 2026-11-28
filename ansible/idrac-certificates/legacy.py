"""Scoped, single-attempt iDRAC7 key/certificate upload transport.

Dependencies: cryptography and OpenSSL. No credentials, issuance, DNS, reset,
trust-store installation, or acceptance verification are owned by this module.
"""

import hashlib
import json
import os
import socket
import ssl
import stat
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

import client_trust

from cryptography import __version__ as cryptography_version
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, SignatureAlgorithmOID

IMAGE = "611b428033f099ccd2c7929975f4ec21fed45e3718da3e02ef7939c3760df6ab"
BOOTSTRAP_NAME = "idrac-9QYZF42"
TARGET_IP = "10.72.10.11"
DESIRED_NAME = "idrac01.lab.kcd.one"
CLIENT_PINS = {
    "libargtable2.so.0": "68eaadcd96c4c38664341f7cbe924b4112b0e4da173ef01c9471dc3c1a2024fe",
    "idracadm7-9.5": "ac3bf5357ba5bd07a23fa265d7705b56de5b522eb3629bcd4df937c9751d4497",
    "legacy-lib/libssl.so": "389c74e70d77ce96fa83cd25efd9ef2ec66a8e0bbf8ddbc54720bf48df5be55d",
    "legacy-lib/libcrypto.so.1.1": "88202a380a04ce2af9a1e0d6fe710a8abbc9f273dd77ed34636d9f0b9878f17c",
}
BOOTSTRAP_PEM_SHA256 = (
    "40e911517fe9f9e2dfb4d51b3fce20a8e33c08c03e5c046275b6e1779682b345"
)
BOOTSTRAP_DER_SHA256 = (
    "8d019f59a31206d317f6419559d422bbdad24cbdc7afab59089b752580710a30"
)


class Rejected(RuntimeError):
    """A local precondition failed before submission."""


class SubmissionUncertain(RuntimeError):
    """Retain intent and inspect controller state; never replay automatically."""


class Operation(Enum):
    KEY_UPLOAD = "sslkeyupload"
    CERTIFICATE_UPLOAD = "sslcertupload"


@dataclass(frozen=True)
class IssuedTrust:
    current_leaf: Path
    issuance_chain: Path
    native_ca_bundle: Path
    leaf_der_sha256: str
    chain_sha256: str


@dataclass(frozen=True)
class RuntimePaths:
    client_root: Path
    bootstrap_leaf: Path
    issued_trust: IssuedTrust | None = None


@dataclass(frozen=True)
class ArtifactPaths:
    private_key: Path
    leaf: Path
    fullchain: Path


@dataclass(frozen=True)
class ArtifactPins:
    leaf_pem_sha256: str
    leaf_der_sha256: str
    key_spki_sha256: str
    fullchain_pem_sha256: str


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _private_path(
    path: Path, *, directory: bool = False, executable: bool = False
) -> None:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise Rejected("Paths must be absolute, canonical, and present")
    info = path.lstat()
    expected = 0o700 if directory or executable else 0o600
    kind = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if not kind or stat.S_IMODE(info.st_mode) != expected or info.st_uid != os.getuid():
        raise Rejected("Runtime and artifact paths must be owned and private")
    if not directory and info.st_nlink != 1:
        raise Rejected("Shared file inode rejected")
    if ":" in str(path) or "\n" in str(path) or "\r" in str(path):
        raise Rejected("Path cannot be represented as an exact container mount")


def validate_artifacts(paths: ArtifactPaths, pins: ArtifactPins) -> None:
    """Validate actual local artifacts against independent public receipts."""
    for path in (paths.private_key, paths.leaf, paths.fullchain):
        _private_path(path.parent, directory=True)
        _private_path(path)
    pem = paths.leaf.read_bytes()
    if pem.count(b"-----BEGIN CERTIFICATE-----") != 1:
        raise Rejected("Upload requires a single public leaf PEM")
    cert = x509.load_pem_x509_certificate(pem)
    if pem.strip() != cert.public_bytes(serialization.Encoding.PEM).strip():
        raise Rejected("Leaf PEM contains unsupported data")
    fullchain = paths.fullchain.read_bytes()
    chain = x509.load_pem_x509_certificates(fullchain)
    if len(chain) < 2 or chain[0] != cert:
        raise Rejected("Upload requires a leaf-first fullchain with intermediates")
    for intermediate in chain[1:]:
        if (
            intermediate.subject == intermediate.issuer
            or not intermediate.extensions.get_extension_for_class(
                x509.BasicConstraints
            ).value.ca
        ):
            raise Rejected(
                "Fullchain must contain only leaf and intermediate certificates"
            )
    if (
        fullchain.strip()
        != b"".join(
            item.public_bytes(serialization.Encoding.PEM) for item in chain
        ).strip()
    ):
        raise Rejected("Fullchain contains unsupported data")
    key_pem = paths.private_key.read_bytes()
    if not key_pem.startswith(b"-----BEGIN RSA PRIVATE KEY-----\n"):
        raise Rejected("Legacy upload requires traditional RSA PRIVATE KEY PEM")
    key = serialization.load_pem_private_key(key_pem, password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size != 2048:
        raise Rejected("A fresh unencrypted RSA2048 private key is required")
    if key_pem != key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ):
        raise Rejected("Legacy private key PEM contains unsupported data")
    public = cert.public_key()
    if not isinstance(public, rsa.RSAPublicKey) or public.key_size != 2048:
        raise Rejected("Leaf key must be RSA2048")
    key_spki = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    if key_spki != public.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    ):
        raise Rejected("Leaf and key SPKI differ")
    actual = ArtifactPins(
        _digest(pem),
        _digest(cert.public_bytes(serialization.Encoding.DER)),
        _digest(key_spki),
        _digest(fullchain),
    )
    if actual != pins:
        raise Rejected("Artifact receipt mismatch")
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if list(san) != [x509.DNSName(DESIRED_NAME)]:
        raise Rejected("Leaf SAN must contain only the exact management DNS name")
    if (
        not isinstance(cert.signature_hash_algorithm, hashes.SHA256)
        or cert.signature_algorithm_oid != SignatureAlgorithmOID.RSA_WITH_SHA256
    ):
        raise Rejected("Leaf signature must use RSA_WITH_SHA256")
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    if ExtendedKeyUsageOID.SERVER_AUTH not in eku:
        raise Rejected("Leaf requires serverAuth")
    if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
        raise Rejected("Upload leaf cannot be a CA")
    now = datetime.now(UTC)
    if not cert.not_valid_before_utc <= now < cert.not_valid_after_utc:
        raise Rejected("Leaf is outside its validity window")
    command = [
        "openssl",
        "verify",
        "-purpose",
        "sslserver",
        "-verify_hostname",
        DESIRED_NAME,
        "-untrusted",
        str(paths.fullchain),
    ]
    trust_environment = {
        name: value
        for name, value in os.environ.items()
        if name not in {"SSL_CERT_FILE", "SSL_CERT_DIR", "OPENSSL_CONF"}
    }
    result = subprocess.run(
        command + [str(paths.leaf)],
        capture_output=True,
        check=False,
        timeout=10,
        env=trust_environment,
    )
    if result.returncode != 0:
        raise Rejected("Normal certificate chain/hostname verification failed")


def validate_runtime(paths: RuntimePaths) -> None:
    _private_path(paths.client_root, directory=True)
    _private_path(paths.client_root / "legacy-lib", directory=True)
    for name, digest in CLIENT_PINS.items():
        path = paths.client_root / name
        _private_path(path, executable=name == "idracadm7-9.5")
        if _digest(path.read_bytes()) != digest:
            raise Rejected("Client source digest mismatch")
    if paths.issued_trust is None:
        _private_path(paths.bootstrap_leaf.parent, directory=True)
        _private_path(paths.bootstrap_leaf)
        pem = paths.bootstrap_leaf.read_text(encoding="utf-8")
        if (
            _digest(pem.encode()) != BOOTSTRAP_PEM_SHA256
            or _digest(ssl.PEM_cert_to_DER_cert(pem)) != BOOTSTRAP_DER_SHA256
        ):
            raise Rejected("Bootstrap leaf digest mismatch")
    else:
        for path in (
            paths.issued_trust.current_leaf,
            paths.issued_trust.issuance_chain,
            paths.issued_trust.native_ca_bundle,
        ):
            _private_path(path.parent, directory=True)
            _private_path(path)
    result = subprocess.run(
        ["podman", "image", "inspect", "--format", "{{.Id}}", IMAGE],
        capture_output=True,
        check=False,
        timeout=10,
    )
    if (
        result.returncode != 0
        or result.stdout.decode().strip().removeprefix("sha256:") != IMAGE
    ):
        raise Rejected("Client image identity mismatch")


def strict_bootstrap_precheck(paths: RuntimePaths) -> None:
    """Normal Python TLS hostname validation plus exact original DER pin."""
    context = ssl.create_default_context(cafile=str(paths.bootstrap_leaf))
    with (
        socket.create_connection((TARGET_IP, 443), timeout=10) as raw,
        context.wrap_socket(raw, server_hostname=BOOTSTRAP_NAME) as peer,
    ):
        der = peer.getpeercert(binary_form=True)
        if der is None or _digest(der) != BOOTSTRAP_DER_SHA256:
            raise Rejected("Served bootstrap certificate mismatch")


def strict_issued_precheck(trust: IssuedTrust) -> dict[str, object]:
    """Verify the fixed peer, current issuance and ordinary-root path, without auth."""
    if not all(
        hasattr(ssl.SSLSocket, name)
        for name in ("get_verified_chain", "get_unverified_chain")
    ):
        raise Rejected("Python3.13 or newer SSL chain APIs required")
    leaf, chain = client_trust.issuance(
        client_trust.public_file(trust.current_leaf),
        client_trust.public_file(trust.issuance_chain),
        trust.leaf_der_sha256,
        trust.chain_sha256,
    )
    roots_raw = client_trust.CA_BUNDLE.read_bytes()
    context, roots = client_trust.client_context(client_trust.CA_BUNDLE, chain)
    with socket.create_connection((TARGET_IP, 443), timeout=10) as raw:
        with context.wrap_socket(raw, server_hostname=DESIRED_NAME) as peer:
            if peer.getpeername()[0] != TARGET_IP:
                raise Rejected("TLS peer differs from fixed controller IP")
            served = peer.get_unverified_chain()
            verified = peer.get_verified_chain()
            result = client_trust.verified_path(served, verified, leaf, chain, roots)
    client_trust.require_context(context)
    if client_trust.CA_BUNDLE.read_bytes() != roots_raw:
        raise Rejected("Ordinary root store changed during verification")
    native_raw = client_trust.public_file(trust.native_ca_bundle)
    native_certs = x509.load_pem_x509_certificates(native_raw)
    if (
        native_raw.strip()
        != b"".join(
            cert.public_bytes(serialization.Encoding.PEM) for cert in native_certs
        ).strip()
    ):
        raise Rejected("Native CA bundle contains unsupported data")
    if [client_trust.certificate_der(cert) for cert in native_certs] != [
        verified[-1],
        *chain,
    ]:
        raise Rejected(
            "Native CA bundle must contain verified ordinary root then issuance chain"
        )
    result.update(
        ordinary_ca_bundle_sha256=_digest(roots_raw),
        native_ca_pem_sha256=_digest(native_raw),
        python_tls_server_name=DESIRED_NAME,
        python_tls_peer_der_sha256=trust.leaf_der_sha256,
        fixed_controller_ip=TARGET_IP,
        partial_chain_disabled=True,
    )
    return result


def build_upload_command(
    operation: Operation,
    runtime: RuntimePaths,
    artifacts: ArtifactPaths,
) -> list[str]:
    """Build only the two supported legacy type-1 commands; no shell."""
    if not isinstance(operation, Operation):
        raise Rejected("Unsupported upload operation")
    source = (
        artifacts.private_key
        if operation is Operation.KEY_UPLOAD
        else artifacts.fullchain
    )
    peer_name = DESIRED_NAME if runtime.issued_trust is not None else BOOTSTRAP_NAME
    ca_file = (
        runtime.issued_trust.native_ca_bundle
        if runtime.issued_trust is not None
        else runtime.bootstrap_leaf
    )
    return [
        "podman",
        "run",
        "--rm",
        "-i",
        "--pull=never",
        "--timeout=25",
        "--read-only",
        "--cap-drop=all",
        "--security-opt=no-new-privileges",
        "--userns=keep-id",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--add-host",
        f"{peer_name}:{TARGET_IP}",
        "--env",
        "LD_LIBRARY_PATH=/run/client/legacy-lib:/run/client",
        "-v",
        f"{runtime.client_root}:/run/client:ro,Z",
        "-v",
        f"{ca_file}:/etc/pki/tls/cert.pem:ro,Z",
        "-v",
        f"{source}:/run/upload.pem:ro,Z",
        "--entrypoint",
        "/run/client/idracadm7-9.5",
        IMAGE,
        "-r",
        TARGET_IP if runtime.issued_trust is not None else BOOTSTRAP_NAME,
        "-i",
        "-S",
        operation.value,
        "-t",
        "1",
        "-f",
        "/run/upload.pem",
    ]


def _record(path: Path, record: dict[str, object]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write((json.dumps(record, indent=2) + "\n").encode())
            stream.flush()
            os.fsync(fd)
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        os.close(fd)


def _sanitize_output(raw: bytes) -> str:
    return "".join(
        char if char.isprintable() or char in "\n\t" else f"\\u{ord(char):04x}"
        for char in raw.decode("utf-8", errors="replace")
    )


def execute_upload(
    operation: Operation,
    runtime: RuntimePaths,
    artifacts: ArtifactPaths,
    pins: ArtifactPins,
    *,
    credential: bytes,
    journal: Path,
    authorized_operation: Operation | None = None,
    accept_native_identity_gap: bool = False,
) -> dict[str, object]:
    """Explicitly authorized single submission. rc0 is never HTTPS acceptance.

    The private journal belongs to one import attempt. Existing intent blocks
    replay, including after interruption. Matching key submission gates the
    certificate upload; the caller owns controller-state reconciliation. Neither
    failure nor timeout retries.
    """
    if not isinstance(operation, Operation) or authorized_operation is not operation:
        raise Rejected("Explicit authorization for this exact upload is required")
    if runtime.issued_trust is not None and accept_native_identity_gap is not True:
        raise Rejected(
            "Issued mode requires explicit acceptance of native hostname identity gap"
        )
    if not 1 <= len(credential) <= 4096 or any(
        c in credential for c in (b"\r", b"\n", b"\0")
    ):
        raise Rejected("Credential has invalid length or delimiters")
    _private_path(journal, directory=True)
    intent_path = journal / f"{operation.value}.intent.json"
    if intent_path.exists():
        raise Rejected(
            "Existing upload intent blocks replay; reconcile controller state"
        )
    if operation is Operation.CERTIFICATE_UPLOAD:
        key_result = journal / f"{Operation.KEY_UPLOAD.value}.result.json"
        _private_path(key_result)
        prior = json.loads(key_result.read_text(encoding="utf-8"))
        if (
            prior.get("operation") != Operation.KEY_UPLOAD.value
            or prior.get("returncode") != 0
            or prior.get("status") != "terminal_result_unverified"
            or prior.get("artifact_pins") != asdict(pins)
        ):
            raise Rejected(
                "Certificate upload requires matching completed key submission"
            )
    validate_artifacts(artifacts, pins)
    validate_runtime(runtime)
    issued_precheck = None
    if runtime.issued_trust is None:
        strict_bootstrap_precheck(runtime)
    else:
        issued_precheck = strict_issued_precheck(runtime.issued_trust)
    command = build_upload_command(operation, runtime, artifacts)
    record: dict[str, object] = {
        "operation": operation.value,
        "observed_at": datetime.now(UTC).isoformat(),
        "artifact_pins": asdict(pins),
        "client_image_id": IMAGE,
        "client_source_sha256": CLIENT_PINS,
        "cryptography_version": cryptography_version,
        "python_tls_server_name": BOOTSTRAP_NAME,
        "python_tls_peer_der_sha256": BOOTSTRAP_DER_SHA256,
        "native_ca_file": "/etc/pki/tls/cert.pem",
        "native_ca_pem_sha256": BOOTSTRAP_PEM_SHA256,
        "bootstrap_trust_basis": "sole original self-signed leaf admitted as scoped TOFU",
        "initial_leaf_independently_authenticated": False,
        "native_hostname_verification_proven": False,
        "strict_python_tls_precheck_completed": True,
        "native_strict_certificate_error_rejection_requested": True,
        "final_management_name_https_accepted": False,
        "status": "submission_unknown",
        "automatic_retry_permitted": False,
    }
    if issued_precheck is not None and runtime.issued_trust is not None:
        record.update(
            issued_trust_precheck=issued_precheck,
            python_tls_server_name=DESIRED_NAME,
            python_tls_peer_der_sha256=runtime.issued_trust.leaf_der_sha256,
            native_ca_pem_sha256=issued_precheck["native_ca_pem_sha256"],
            bootstrap_trust_basis=None,
            transport_trust_basis="verified ordinary root plus current issuance intermediates",
            native_identity_gap_explicitly_accepted=True,
            native_hostname_verification_proven=False,
            native_current_leaf_verification_proven=False,
            native_fixed_controller_ip=TARGET_IP,
        )
    _record(intent_path, record)
    try:
        result = subprocess.run(
            command,
            input=b"root\n" + credential + b"\n",
            capture_output=True,
            check=False,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError):
        record["status"] = "submission_unknown"
        _record(journal / f"{operation.value}.result.json", record)
        raise SubmissionUncertain(
            "Submission outcome unknown; retain intent and never retry"
        ) from None
    record["returncode"] = result.returncode
    # Native response text is retained only in the private receipt, never returned.
    if credential in result.stdout or credential in result.stderr:
        record["status"] = "output_discarded_submission_unverified"
        _record(journal / f"{operation.value}.result.json", record)
        raise SubmissionUncertain("Credential echoed; output discarded, never retry")
    record["stdout_sha256"] = _digest(result.stdout)
    record["stderr_sha256"] = _digest(result.stderr)
    stdout = _sanitize_output(result.stdout[:8192])
    stderr = _sanitize_output(result.stderr[:8192])
    truncated = (
        len(result.stdout) + len(result.stderr) > 8192
        or len(stdout) + len(stderr) > 8192
    )
    record["stdout_sanitized"] = stdout[:8192]
    record["stderr_sanitized"] = stderr[: max(0, 8192 - len(stdout))]
    record["output_truncated"] = truncated
    record["status"] = (
        "output_truncated_submission_unverified"
        if truncated
        else "terminal_result_unverified"
        if result.returncode == 0
        else "failed_no_retry"
    )
    _record(journal / f"{operation.value}.result.json", record)
    if truncated:
        raise SubmissionUncertain(
            "Native output truncated; retain intent and never retry"
        )
    if result.returncode != 0:
        raise SubmissionUncertain(
            "Upload returned nonzero; retain intent and never retry"
        )
    return {
        name: value
        for name, value in record.items()
        if name not in {"stdout_sanitized", "stderr_sanitized"}
    }
