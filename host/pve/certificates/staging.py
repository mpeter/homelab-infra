"""Fixed native PVE DNS-01 staging command and concurrency guards.

The caller owns strict SSH transport, durable receipts and recovery admission.
No credentials are retrieved and no command is run merely by importing this file.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from typing import Callable, Mapping

NAME = "pve01.lab.kcd.one"
ACCOUNT = "kcd-pve-staging"
PLUGIN = "kcd-pve-staging"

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


DIRECTORY = "https://acme-staging-v02.api.letsencrypt.org/directory"
INTERFACES_SHA256 = "2e0adf7db47cdd766f5617423491408de0f0807f1f0d687deae1c092acdd90e9"
CLUSTER_CERT_SHA256 = "298391f7ce7d311143141041011e29a9704199084a755597342e5e43b75ccf56"
SOURCE_PINS = {
    "/usr/share/perl5/PVE/NodeConfig.pm": "d78ea90da3580284b4d87cfbdc54125641d51261b2fa241ef60cde8ea79611ec",
    "/usr/share/perl5/PVE/API2/ACMEAccount.pm": "dbecd782bf9980a3c7fe941fcf1aca43984cb57ad218ad4a8d8ad7d20f12bd12",
    "/usr/share/perl5/PVE/CLI/pvenode.pm": "5417f4f1ba2b26f7c88376096a2e16ea3107d1dd6d1bee01aabed6c5321827a7",
    "/usr/share/perl5/PVE/API2/NodeConfig.pm": "f543123f114ec68e6537e2e235696f48cf60db22dff767efc38d88dd2ec4822c",
    "/usr/share/proxmox-acme/dnsapi/dns_cf.sh": "9628ee8238cb3f9cfa1b1a985c0e9593436a3e4f8a9d65a6f775b981be9e76c8",
    "/usr/bin/pveupdate": "3256525468e1236bfcdbfd26097dabe4a4932f837e05454bbf92414bde0f8265",
}
DESIRED = {
    "acme": f"account={ACCOUNT}",
    "acmedomain0": f"domain={NAME},plugin={PLUGIN}",
}
Config = dict[str, str]
Runner = Callable[[tuple[str, ...]], None]


class Rejected(RuntimeError):
    """The fixed operation cannot safely proceed."""


def logical_config(config: Mapping[str, str]) -> Config:
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in config.items()):
        raise Rejected("node config must contain string fields")
    return {
        key: value
        for key, value in config.items()
        if key != "digest" and not (key == "description" and value == "")
    }


def config_guard(
    expected: Mapping[str, str], actual: Mapping[str, str]
) -> tuple[str, ...]:
    """Compare the entire public config, then supply only its real native digest."""
    logical_config(actual)
    if dict(expected) != dict(actual):
        raise Rejected("node config drift")
    digest = actual.get("digest")
    if digest is None:
        if actual:
            raise Rejected("nonempty config has no native digest")
        return ()
    if not re.fullmatch(r"[0-9a-f]{40}", digest):
        raise Rejected("invalid native config digest")
    return ("--digest", digest)


def configure_command(
    expected: Mapping[str, str], actual: Mapping[str, str]
) -> tuple[str, ...]:
    guard = config_guard(expected, actual)
    if logical_config(actual):
        raise Rejected("staging requires the reviewed empty node config")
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
    """Restore all original fields through the supported API, rejecting extra drift."""
    guard = config_guard(owned, actual)
    if logical_config(owned) != {**logical_config(before), **DESIRED}:
        raise Rejected("config does not belong to this staging task")
    if not guard:
        raise Rejected("rollback requires a native digest")
    original = logical_config(before)
    command = ["pvenode", "config", "set", *guard]
    for key, value in sorted(original.items()):
        if not re.fullmatch(r"[a-z][a-z0-9]*", key):
            raise Rejected("unsupported original config key")
        command.extend((f"--{key}", value))
    removed = sorted(set(logical_config(actual)) - set(original))
    if removed:
        command.extend(("--delete", ",".join(removed)))
    return tuple(command)


def token_file(path: Path) -> None:
    """Require a protected root-owned /run file containing only token-branch fields."""
    if os.geteuid() != 0:
        raise Rejected("token ingestion must run as host root")
    if not path.is_absolute() or ".." in path.parts or not path.is_relative_to("/run"):
        raise Rejected("token data must be staged under /run")
    # Reject directory symlinks as well as the final component.
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise Rejected("token path contains a symlink")
        if parent != path:
            metadata = parent.stat()
            if metadata.st_uid != 0 or stat.S_IMODE(metadata.st_mode) & 0o022:
                raise Rejected("token directory is not protected from other users")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(fd)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != 0
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_nlink != 1
            or metadata.st_size > 8192
        ):
            raise Rejected(
                "token file must be a single root-owned mode 0600 regular file"
            )
        data = os.read(fd, 8193)
    finally:
        os.close(fd)
    fields: dict[bytes, bytes] = {}
    for line in data.splitlines():
        key, separator, value = line.partition(b"=")
        if not separator or not value or key in fields or b"\x00" in value:
            raise Rejected("invalid token data structure")
        fields[key] = value
    if set(fields) != {b"CF_Token", b"CF_Account_ID", b"CF_Zone_ID"}:
        raise Rejected("only the dedicated Cloudflare token fields are permitted")
    for key in (b"CF_Account_ID", b"CF_Zone_ID"):
        if not re.fullmatch(rb"[a-f0-9]{32}", fields[key]):
            raise Rejected("invalid Cloudflare account or zone identifier")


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
        "renew-staging": ("pvenode", "acme", "cert", "renew", "--force", "1"),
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
            raise Rejected("protected token file required")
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
        raise Rejected("unknown staging step")
    return commands[step]


def public_baseline(
    *,
    config: Mapping[str, str],
    accounts: list[str],
    plugin_exists: bool,
    custom_cert_exists: bool,
    interfaces_sha256: str,
    cluster_cert_sha256: str,
    sources: Mapping[str, str],
) -> None:
    config_guard(config, config)
    if logical_config(config) or accounts or plugin_exists or custom_cert_exists:
        raise Rejected("staging baseline is not empty")
    if (
        interfaces_sha256 != INTERFACES_SHA256
        or cluster_cert_sha256 != CLUSTER_CERT_SHA256
    ):
        raise Rejected("accepted host baseline changed")
    if dict(sources) != SOURCE_PINS:
        raise Rejected("installed capability source changed")


def owned_delete(
    *,
    original_absent: bool,
    owned_leaf: str,
    current_leaf: str,
    cluster_cert_sha256: str,
) -> tuple[str, ...]:
    if (
        not original_absent
        or not re.fullmatch(r"[a-f0-9]{64}", owned_leaf)
        or current_leaf != owned_leaf
        or cluster_cert_sha256 != CLUSTER_CERT_SHA256
    ):
        raise Rejected("custom certificate ownership or cluster certificate drift")
    return native_command("delete-owned-cert")


def remove_objects(
    *,
    restored: Mapping[str, str],
    before: Mapping[str, str],
    encrypted_snapshot_verified: bool,
    owned_plugin_hash: str,
    current_plugin_hash: str,
    owned_account: str,
    current_accounts: list[str],
    custom_cert_exists: bool,
) -> tuple[tuple[str, ...], ...]:
    if (
        logical_config(restored) != logical_config(before)
        or custom_cert_exists
        or not encrypted_snapshot_verified
        or not re.fullmatch(r"[a-f0-9]{64}", owned_plugin_hash)
        or current_plugin_hash != owned_plugin_hash
        or owned_account != ACCOUNT
        or current_accounts != [ACCOUNT]
    ):
        raise Rejected("rollback snapshot, ownership or restored config gate failed")
    return (
        native_command("remove-owned-plugin"),
        native_command("deactivate-owned-account"),
    )


def guarded_config_apply(
    expected: Mapping[str, str],
    read: Callable[[], Config],
    send: Runner,
    *,
    original: Mapping[str, str] | None = None,
) -> Config:
    """Invoke under the caller's durable task lock; failed sends are never retried."""
    actual = read()
    command = (
        configure_command(expected, actual)
        if original is None
        else restore_command(original, expected, actual)
    )
    send(command)
    after = read()
    config_guard(after, after)
    wanted = DESIRED if original is None else logical_config(original)
    if logical_config(after) != wanted:
        raise Rejected("native config read-back mismatch; preserve pending intent")
    # Empty rollback may produce a zero-byte config and therefore no digest.
    return after


def run_native(command: tuple[str, ...], *, timeout: int = 600) -> None:
    """Host-side bounded execution for commands prepared by the guarded task caller."""
    if command[:6] == ("pvenode", "acme", "plugin", "add", "dns", PLUGIN):
        if (
            len(command) != 12
            or command[6:9] != ("--api", "cf", "--data")
            or command[10:] != ("--nodes", "pve")
        ):
            raise Rejected("unexpected plugin command")
        token_file(Path(command[9]))
    try:
        if command == native_command("register"):
            if not os.isatty(0) or not os.isatty(1):
                raise Rejected(
                    "native registration requires a real TTY for displayed CA terms"
                )
            result = subprocess.run(command, check=False, timeout=timeout)
        else:
            result = subprocess.run(
                command, capture_output=True, check=False, timeout=timeout
            )
    except (OSError, subprocess.TimeoutExpired):
        raise Rejected(
            "native execution failed or timed out; preserve pending intent"
        ) from None
    if result.returncode != 0:
        raise Rejected(
            "native command failed; retain pending intent and inspect privately"
        )


def read_config() -> Config:
    try:
        result = subprocess.run(
            ("pvesh", "get", "/nodes/pve/config", "--output-format", "json"),
            capture_output=True,
            check=True,
            timeout=30,
        )
        value = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise Rejected("supported node config read failed") from None
    if not isinstance(value, dict):
        raise Rejected("node config read did not return an object")
    logical_config(value)
    config_guard(value, value)
    return value


def check() -> dict[str, object]:
    """Read the exact initial host baseline without private keys or plugin data."""
    if os.geteuid() != 0:
        raise Rejected("host-side baseline check requires root")
    try:
        result = subprocess.run(
            ("pvenode", "acme", "account", "list"),
            capture_output=True,
            check=True,
            timeout=30,
        )
        if result.stdout.strip():
            raise Rejected("initial account list is not empty")
        sources = {
            path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for path in SOURCE_PINS
        }
        interfaces = hashlib.sha256(
            Path("/etc/network/interfaces").read_bytes()
        ).hexdigest()
        cluster = hashlib.sha256(
            Path("/etc/pve/local/pve-ssl.pem").read_bytes()
        ).hexdigest()
        config = read_config()
        public_baseline(
            config=config,
            accounts=[],
            plugin_exists=Path("/etc/pve/priv/acme/plugins.cfg").exists(),
            custom_cert_exists=(
                Path("/etc/pve/local/pveproxy-ssl.pem").exists()
                or Path("/etc/pve/local/pveproxy-ssl.key").exists()
            ),
            interfaces_sha256=interfaces,
            cluster_cert_sha256=cluster,
            sources=sources,
        )
    except (OSError, subprocess.SubprocessError):
        raise Rejected("initial host baseline read failed") from None
    return {
        "initial_baseline_accepted": True,
        "config": config,
        "interfaces_sha256": interfaces,
        "cluster_cert_sha256": cluster,
        "sources": sources,
        "rescue_backup_dns_admission": "caller must verify separately before any write",
    }


def preview() -> dict[str, object]:
    """Public command preview, not admission or execution."""
    return {
        "scope": "native PVE staging only",
        "name": NAME,
        "contact_assumption": operator_email(),
        "forward": [
            list(native_command("register")),
            list(
                native_command(
                    "add-plugin", data_file=Path("/run/pve-acme-staging/cf.data")
                )
            ),
            list(configure_command({}, {})),
            list(native_command("order")),
            list(native_command("renew-staging")),
        ],
        "rollback": [
            list(native_command("delete-owned-cert")),
            [
                "pvenode",
                "config",
                "set",
                "--digest",
                "<native-current-SHA1>",
                "--delete",
                "acme,acmedomain0",
            ],
            list(native_command("remove-owned-plugin")),
            list(native_command("deactivate-owned-account")),
        ],
        "first_config_digest": None,
        "initial_absence_atomic_CAS": False,
        "account_deactivation_retains_local_archive": True,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "preview"))
    args = parser.parse_args()
    try:
        print(json.dumps(check() if args.mode == "check" else preview(), indent=2))
    except Rejected as error:
        parser.exit(2, f"rejected: {error}\n")
