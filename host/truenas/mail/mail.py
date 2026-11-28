"""Fixed native NAS mail preparation; importing this module performs no IO."""

import json
from pathlib import Path
import re

REPO_ROOT = Path(__file__).absolute().parents[3]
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


BASELINE = {
    "fromemail": "",
    "fromname": "",
    "outgoingserver": "",
    "port": 25,
    "security": "PLAIN",
    "smtp": False,
    "user": None,
    "password_present": False,
    "oauth_present": False,
}
DESIRED = {
    "fromemail": "pve-alerts@alerts.kcd.one",
    "fromname": "TrueNAS nas01",
    "outgoingserver": "smtp.mx.cloudflare.net",
    "port": 465,
    "security": "SSL",
    "smtp": True,
    "user": "api_token",
    "password_present": True,
    "oauth_present": False,
}


def public_config(config):
    if (
        not isinstance(config, dict)
        or not {
            "pass",
            "oauth",
            *BASELINE.keys() - {"password_present", "oauth_present"},
        }
        <= config.keys()
    ):
        raise ValueError("incomplete native mail config; secret presence is unknown")
    return {
        **{
            key: config[key]
            for key in BASELINE
            if key not in ("password_present", "oauth_present")
        },
        "password_present": bool(config.get("pass")),
        "oauth_present": bool(config.get("oauth")),
    }


def update_payload(current, token):
    if public_config(current) != BASELINE:
        raise ValueError("mail baseline changed; reconcile before update")
    if (
        not isinstance(token, str)
        or not 0 < len(token) <= 4096
        or any(char in token for char in "\r\n\x00")
    ):
        raise ValueError("invalid protected SMTP input")
    return {
        **{
            key: value
            for key, value in DESIRED.items()
            if key not in ("password_present", "oauth_present")
        },
        "pass": token,
        "oauth": None,
    }


def rollback_payload(current, owned_token):
    if (
        public_config(current) != DESIRED
        or not isinstance(owned_token, str)
        or not owned_token
        or current["pass"] != owned_token
    ):
        raise ValueError("mail desired state changed; reconcile before rollback")
    return {
        **{
            key: value
            for key, value in BASELINE.items()
            if key not in ("password_present", "oauth_present")
        },
        "pass": None,
        "oauth": None,
    }


def alert_service_payload():
    return {
        "name": "kcd_nas_cert_email_v1",
        "attributes": {"type": "Mail", "email": operator_email()},
        "level": "NOTICE",
        "enabled": True,
    }


def test_message(kind, marker):
    if kind not in ("expiry-warning", "renewal-failure"):
        raise ValueError("unknown synthetic certificate test")
    if (
        not isinstance(marker, str)
        or not 1 <= len(marker) <= 80
        or not all(char.isalnum() or char in "_-" for char in marker)
    ):
        raise ValueError("invalid delivery correlation marker")
    return {
        "subject": f"[SYNTHETIC] nas01 certificate {kind} {marker}",
        "text": "Delivery-path exercise only; no certificate expiry or renewal "
        "failure was induced. Native TrueNAS owns renewal. " + marker,
        "to": [operator_email()],
        "queue": False,
        "timeout": 30,
        "attachments": False,
    }
