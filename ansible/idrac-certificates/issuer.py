"""Fixed workstation Certbot preparation for the iDRAC management certificate."""

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Literal

Phase = Literal["staging", "production"]
NAME = "idrac01.lab.kcd.one"

REPO_ROOT = Path(__file__).absolute().parents[2]
OPERATOR_FILE = "inventory/local/operator.json"


def operator_email(root: Path | None = None) -> str:
    """Operator contact from the private, git-ignored {"email": ...} file."""
    path = (REPO_ROOT if root is None else root) / OPERATOR_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(
            f"operator contact unavailable: create {path} containing "
            f'{{"email": "<address>"}} ({type(error).__name__})'
        ) from error
    email = data.get("email") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or set(data) != {"email"}
        or not isinstance(email, str)
        or not re.fullmatch(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+", email)
    ):
        raise ValueError(
            f'operator contact invalid: {path} must be exactly {{"email": "<address>"}}'
        )
    return email


STATE = Path("/home/mpeter/.local/state/homelab-certificates/idrac01")
IMAGE = "68cb639858c4bbc832a2dfa82647493402b038ac2df79addc3b0be146c5f36ad"
MANIFEST = "a7f42c66621ee8d3d42d4f1f3c12f5158fd1ebb3f77778b1b8c685c219b1caa5"
PLUGIN_SHA256 = "0da6cc0ccb0c2828caf43f63e7d6bc817b66fd34363c7022365a073fdf41f946"
DIRECTORIES = {
    "staging": "https://acme-staging-v02.api.letsencrypt.org/directory",
    "production": "https://acme-v02.api.letsencrypt.org/directory",
}


def private_path(path: Path, *, directory: bool) -> None:
    """Reject foreign or permissive input paths before exposing any credential."""
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("private path is relative, noncanonical or symlinked")
    if any(delimiter in str(path) for delimiter in (":", "\n", "\r")):
        raise ValueError("private path cannot form an exact container mount")
    info = path.lstat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != (
        0o700 if directory else 0o600
    ):
        raise ValueError("private path owner or mode mismatch")
    kind = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if not kind:
        raise ValueError("private path type mismatch")
    if not directory and info.st_nlink != 1:
        raise ValueError("shared credential inode rejected")


def credential_bytes(token: bytes) -> bytes:
    """Format one token for the official plugin; caller owns ephemeral custody."""
    if not re.fullmatch(rb"[A-Za-z0-9_-]{16,512}", token):
        raise ValueError("invalid DNS token delimiters or format")
    return b"dns_cloudflare_api_token = " + token + b"\n"


def issuance_command(phase: Phase, credentials: Path) -> list[str]:
    if phase not in DIRECTORIES:
        raise ValueError("unknown issuance phase")
    state = STATE / phase
    private_path(STATE, directory=True)
    private_path(state, directory=True)
    private_path(credentials.parent, directory=True)
    private_path(credentials, directory=False)
    if credentials.is_relative_to(STATE):
        raise ValueError("DNS credential must be outside durable certificate state")
    return [
        "podman",
        "run",
        "--rm",
        "--pull=never",
        "--timeout=240",
        "--read-only",
        "--image-volume=ignore",
        "--cap-drop=all",
        "--security-opt=no-new-privileges",
        "--userns=keep-id",
        "--user",
        "1000:1000",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=32m,mode=1777",
        "-v",
        str(state) + ":/state:rw,Z",
        "-v",
        str(credentials) + ":/run/credentials/cloudflare.ini:ro,Z",
        IMAGE,
        "certonly",
        "--non-interactive",
        "--agree-tos",
        "--email",
        operator_email(),
        "--authenticator",
        "dns-cloudflare",
        "--dns-cloudflare-credentials",
        "/run/credentials/cloudflare.ini",
        "--dns-cloudflare-propagation-seconds",
        "60",
        "--key-type",
        "rsa",
        "--rsa-key-size",
        "2048",
        "--cert-name",
        NAME,
        "-d",
        NAME,
        "--server",
        DIRECTORIES[phase],
        "--config-dir",
        "/state/config",
        "--work-dir",
        "/state/work",
        "--logs-dir",
        "/state/logs",
    ]


def verify_issuer_runtime(
    metadata: dict[str, str], image_id: str, plugin: bytes
) -> None:
    """Accept actual offline runtime observations before any ACME submission."""
    if image_id.removeprefix("sha256:") != IMAGE:
        raise ValueError("issuer image identity mismatch")
    if (
        metadata.get("certbot") != "5.8.0"
        or metadata.get("certbot_dns_cloudflare") != "5.8.0"
    ):
        raise ValueError("issuer package version mismatch")
    if hashlib.sha256(plugin).hexdigest() != PLUGIN_SHA256:
        raise ValueError("issuer plugin source mismatch")
