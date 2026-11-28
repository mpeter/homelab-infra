"""Fixed native PVE production ACME preparation; import performs no operation."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Mapping

import staging as s

NAME = s.NAME
ACCOUNT = "kcd-pve-production"
PLUGIN = "kcd-pve-production"
operator_email = s.operator_email
DIRECTORY = "https://acme-v02.api.letsencrypt.org/directory"
SOURCE_PINS = {
    **s.SOURCE_PINS,
    "/usr/share/perl5/PVE/API2/ACMEPlugin.pm": "4312f6ce8d8d113162a52aadea5976de40c5acbb725bf0c4d2d2669e05b19da2",
    "/usr/share/perl5/PVE/ACME.pm": "9076cea68f14232ecea3757940f38a3cd1c4ac21fe98f5e3d46fc3a0d4fa7980",
    "/usr/share/perl5/PVE/JSONSchema.pm": "eec04bd16d72ba448ddd62139afa4131c0035995366635f37d2c1c178fa64e12",
}
DESIRED = {
    "acme": f"account={ACCOUNT}",
    "acmedomain0": f"domain={NAME},plugin={PLUGIN}",
}
STAGING_ARCHIVES = {
    "_deactivated_kcd-pve-staging_0": "1356d4290cbe1b9c1c8e4fb5c6fa99a3994b724b8ea2122e35b52d429b4f7db9",
}
STANDALONE = {"standalone": {"api": None, "nodes": None, "type": "standalone"}}


def cleaned_baseline(
    *,
    config: Mapping[str, str],
    accounts: list[str],
    plugins: Mapping[str, Mapping[str, str | None]],
    custom_cert_exists: bool,
    custom_key_exists: bool,
    archives: Mapping[str, str],
    interfaces_sha256: str,
    cluster_cert_sha256: str,
    sources: Mapping[str, str],
) -> None:
    """Reject live objects or any change to the exact historical archive."""
    s.config_guard(config, config)
    if s.logical_config(config) or accounts or dict(plugins) != STANDALONE:
        raise s.Rejected("production requires the cleaned public baseline")
    if custom_cert_exists or custom_key_exists:
        raise s.Rejected("custom certificate or key already exists")
    if not STAGING_ARCHIVES or dict(archives) != STAGING_ARCHIVES:
        raise s.Rejected("historical staging account archive differs")
    if (
        interfaces_sha256 != s.INTERFACES_SHA256
        or cluster_cert_sha256 != s.CLUSTER_CERT_SHA256
        or dict(sources) != SOURCE_PINS
    ):
        raise s.Rejected("accepted host or installed capability source drift")


def configure_command(
    expected: Mapping[str, str], actual: Mapping[str, str]
) -> tuple[str, ...]:
    guard = s.config_guard(expected, actual)
    if s.logical_config(actual):
        raise s.Rejected("production requires the cleaned empty node config")
    return (
        "pvenode",
        "config",
        "set",
        "--acme",
        DESIRED["acme"],
        "--acmedomain0",
        DESIRED["acmedomain0"],
        *guard,
    )


def restore_command(
    before: Mapping[str, str], owned: Mapping[str, str], actual: Mapping[str, str]
) -> tuple[str, ...]:
    guard = s.config_guard(owned, actual)
    original = s.logical_config(before)
    if s.logical_config(owned) != {**original, **DESIRED} or not guard:
        raise s.Rejected("config is not this production task's owned state")
    command = ["pvenode", "config", "set", *guard]
    for key, value in sorted(original.items()):
        if not re.fullmatch(r"[a-z][a-z0-9]*", key):
            raise s.Rejected("unsupported original config key")
        command.extend((f"--{key}", value))
    removed = sorted(set(s.logical_config(actual)) - set(original))
    if removed:
        command.extend(("--delete", ",".join(removed)))
    return tuple(command)


def native_command(step: str, *, data_file: Path | None = None) -> tuple[str, ...]:
    commands = {
        "register": (
            "pvenode",
            "acme",
            "account",
            "register",
            ACCOUNT,
            operator_email(),
            "--directory",
            DIRECTORY,
        ),
        "order": ("pvenode", "acme", "cert", "order"),
        "renew": ("pvenode", "acme", "cert", "renew"),
        "delete-owned-cert": ("pvenode", "cert", "delete", "1"),
        "remove-owned-plugin": ("pvenode", "acme", "plugin", "remove", PLUGIN),
        "deactivate-owned-account": (
            "pvenode",
            "acme",
            "account",
            "deactivate",
            ACCOUNT,
        ),
    }
    if step == "add-plugin":
        if data_file is None:
            raise s.Rejected("protected token file required")
        return (
            "pvenode",
            "acme",
            "plugin",
            "add",
            "dns",
            PLUGIN,
            "--api",
            "cf",
            "--data",
            str(data_file),
            "--nodes",
            "pve",
        )
    if step not in commands:
        raise s.Rejected("unknown production operation")
    return commands[step]


def check() -> dict[str, object]:
    """Host-side read-only cleaned-baseline check; no credential retrieval."""
    if os.geteuid() != 0:
        raise s.Rejected("production host check requires root")

    def read(argv: tuple[str, ...]) -> object:
        try:
            result = subprocess.run(argv, capture_output=True, check=True, timeout=30)
            value: object = json.loads(result.stdout)
            return value
        except (OSError, subprocess.SubprocessError, ValueError):
            raise s.Rejected("production baseline read failed") from None

    accounts = read(
        ("pvesh", "get", "/cluster/acme/account", "--output-format", "json")
    )
    plugins = read(("pvenode", "acme", "plugin", "list", "--output-format", "json"))
    if (
        accounts != []
        or not isinstance(plugins, list)
        or len(plugins) != 1
        or not isinstance(plugins[0], dict)
        or {key: plugins[0].get(key) for key in ("plugin", "type", "api", "nodes")}
        != {"plugin": "standalone", "type": "standalone", "api": None, "nodes": None}
    ):
        raise s.Rejected("cleaned account or plugin index differs")
    sources = {
        path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path in SOURCE_PINS
    }
    archives = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(Path("/etc/pve/priv/acme").glob("_deactivated_*"))
    }
    config = s.read_config()
    interfaces = hashlib.sha256(
        Path("/etc/network/interfaces").read_bytes()
    ).hexdigest()
    cluster = hashlib.sha256(
        Path("/etc/pve/local/pve-ssl.pem").read_bytes()
    ).hexdigest()
    cleaned_baseline(
        config=config,
        accounts=[],
        plugins=STANDALONE,
        custom_cert_exists=Path("/etc/pve/local/pveproxy-ssl.pem").exists(),
        custom_key_exists=Path("/etc/pve/local/pveproxy-ssl.key").exists(),
        archives=archives,
        interfaces_sha256=interfaces,
        cluster_cert_sha256=cluster,
        sources=sources,
    )
    return {
        "cleaned_baseline_accepted": True,
        "config": config,
        "archives": archives,
        "sources": sources,
        "interfaces_sha256": interfaces,
        "cluster_cert_sha256": cluster,
        "rescue_backup_dns_admission": "caller must verify before any write",
    }


def tls_acceptance(
    *,
    normal_dns_tls_verified: bool,
    exact_sans: tuple[str, ...],
    key_match: bool,
    installed_der_sha256: str,
    served_der_sha256: str,
    issuer: str,
) -> None:
    """Consume actual normal-TLS and local key proof; never infer trust from pins."""
    if (
        normal_dns_tls_verified is not True
        or exact_sans != (NAME,)
        or key_match is not True
        or not re.fullmatch(r"[a-f0-9]{64}", installed_der_sha256)
        or installed_der_sha256 != served_der_sha256
        or not issuer
        or "STAGING" in issuer.upper()
    ):
        raise s.Rejected("actual production TLS acceptance unavailable")


def renewal_acceptance(
    *,
    daily_timer_active: bool,
    pinned_native_renewal_path_verified: bool,
    expiry_monitor_active: bool,
    renewal_failure_notification_delivered: bool,
    expiry_notification_delivered: bool,
) -> None:
    if not all(
        value is True
        for value in (
            daily_timer_active,
            pinned_native_renewal_path_verified,
            expiry_monitor_active,
            renewal_failure_notification_delivered,
            expiry_notification_delivered,
        )
    ):
        raise s.Rejected("renewal and delivered expiry/failure evidence incomplete")
