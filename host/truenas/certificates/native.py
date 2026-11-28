"""Fixed TrueNAS 25.10.7 native certificate preparation; no transport or writes."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Literal, Mapping
from urllib.parse import urlsplit

Phase = Literal["staging", "production"]
NAME = "nas01.lab.kcd.one"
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


DIRECTORIES = {
    "staging": "https://acme-staging-v02.api.letsencrypt.org/directory",
    "production": "https://acme-v02.api.letsencrypt.org/directory",
}
BASELINE_ID = 1
BASELINE_NAME = "truenas_default"


class Rejected(ValueError):
    """Observed state does not permit the fixed next operation."""


def positive_id(value: int) -> int:
    if type(value) is not int or value <= 0:
        raise Rejected("invalid native object or job ID")
    return value


def owned_name(phase: Phase, kind: Literal["csr", "cert", "dns"]) -> str:
    if phase not in DIRECTORIES or kind not in ("csr", "cert", "dns"):
        raise Rejected("unknown fixed phase or object kind")
    return f"kcd_nas_{phase}_{kind}_v1"


def csr_payload(phase: Phase) -> dict[str, object]:
    return {
        "name": owned_name(phase, "csr"),
        "create_type": "CERTIFICATE_CREATE_CSR",
        "key_type": "RSA",
        "key_length": 4096,
        "digest_algorithm": "SHA256",
        "common": NAME,
        "san": [NAME],
        "email": operator_email(),
    }


def exact_san(value: object) -> bool:
    """Installed query formats DNS SANs with a DNS: prefix."""
    return value == [NAME] or value == [f"DNS:{NAME}"]


def acme_payload(
    phase: Phase, csr: Mapping[str, object], authenticator_id: int
) -> dict[str, object]:
    if (
        csr.get("name") != owned_name(phase, "csr")
        or csr.get("cert_type_CSR") is not True
        or csr.get("common") != NAME
        or not exact_san(csr.get("san"))
    ):
        raise Rejected("CSR identity differs from the fixed phase")
    csr_id = csr.get("id")
    if type(csr_id) is not int:
        raise Rejected("missing CSR ID")
    return {
        "name": owned_name(phase, "cert"),
        "create_type": "CERTIFICATE_CREATE_ACME",
        "csr_id": positive_id(csr_id),
        "acme_directory_uri": DIRECTORIES[phase],
        "tos": True,
        "dns_mapping": {NAME: positive_id(authenticator_id)},
        "renew_days": 10,
    }


def job_state(
    recorded_id: int,
    job: Mapping[str, object],
    method: Literal["certificate.create", "certificate.delete"] = "certificate.create",
) -> Literal["wait", "done"]:
    """Resume only an already recorded job; never infer success or resubmit."""
    if (
        method not in ("certificate.create", "certificate.delete")
        or type(job.get("id")) is not int
        or job.get("id") != positive_id(recorded_id)
        or job.get("method") != method
    ):
        raise Rejected("foreign or missing certificate job")
    if job.get("state") in ("WAITING", "RUNNING"):
        return "wait"
    if job.get("state") == "SUCCESS":
        return "done"
    raise Rejected("failed, aborted, or unknown certificate job")


def acme_identity(phase: Phase, cert: Mapping[str, object]) -> bool:
    """Check projected registration directory separately from the ACME order URI."""
    registration = cert.get("acme")
    if not isinstance(registration, dict) or set(registration) != {"id", "directory"}:
        return False
    if type(registration["id"]) is not int or registration["id"] <= 0:
        return False
    if registration["directory"] not in (DIRECTORIES[phase], DIRECTORIES[phase] + "/"):
        return False
    uri = cert.get("acme_uri")
    if not isinstance(uri, str) or len(uri) > 2048 or any(c.isspace() for c in uri):
        return False
    parsed = urlsplit(uri)
    expected = urlsplit(DIRECTORIES[phase])
    return (
        parsed.scheme == "https"
        and parsed.netloc == expected.netloc
        and parsed.path.startswith("/acme/order/")
        and parsed.path != "/acme/order/"
        and not parsed.query
        and not parsed.fragment
        and ".." not in parsed.path.split("/")
    )


def selection_payload(
    phase: Phase,
    cert: Mapping[str, object],
    current_id: int,
    *,
    leaf_verified: bool,
) -> dict[str, int]:
    if (
        positive_id(current_id) != BASELINE_ID
        or cert.get("name") != owned_name(phase, "cert")
        or cert.get("common") != NAME
        or not exact_san(cert.get("san"))
        or not acme_identity(phase, cert)
        or cert.get("cert_type_CSR") is not False
        or leaf_verified is not True
    ):
        raise Rejected("selection requires the baseline and verified owned leaf")
    cert_id = cert.get("id")
    if type(cert_id) is not int or cert_id == BASELINE_ID:
        raise Rejected("invalid owned certificate ID")
    return {"ui_certificate": positive_id(cert_id), "ui_restart_delay": 3}


def rollback_payload(
    current_id: int, owned_id: int, prior: Mapping[str, object]
) -> dict[str, int]:
    if (
        positive_id(current_id) != positive_id(owned_id)
        or owned_id == BASELINE_ID
        or type(prior.get("id")) is not int
        or prior.get("id") != BASELINE_ID
        or prior.get("name") != BASELINE_NAME
    ):
        raise Rejected("rollback selection ownership differs")
    return {"ui_certificate": BASELINE_ID, "ui_restart_delay": 3}


def delete_certificate_args(
    phase: Phase,
    kind: Literal["csr", "cert"],
    cert: Mapping[str, object],
    selected_id: int,
    recorded_id: int,
) -> list[object]:
    if (
        kind not in ("csr", "cert")
        or type(cert.get("id")) is not int
        or cert.get("id") != positive_id(recorded_id)
        or cert.get("name") != owned_name(phase, kind)
        or recorded_id in (BASELINE_ID, positive_id(selected_id))
    ):
        raise Rejected("cleanup requires the unselected recorded owned object")
    return [recorded_id, False]


def configuration_download_args() -> list[object]:
    """Native recoverable device configuration only; download URL is sensitive."""
    return [
        "config.save",
        [{"secretseed": True, "pool_keys": True, "root_authorized_keys": True}],
        "truenas-native-certificate-config.tar",
        True,
    ]
