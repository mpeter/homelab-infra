"""Offline scope and credential gates for iDRAC-only issuance preparation."""

import importlib.util
import os
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "issuer", Path(__file__).with_name("issuer.py")
)
assert SPEC is not None and SPEC.loader is not None
issuer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(issuer)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    for phase in ("staging", "production"):
        (state / phase).mkdir(mode=0o700)
    custody = tmp_path / "custody"
    custody.mkdir(mode=0o700)
    credentials = custody / "cloudflare.ini"
    credentials.write_bytes(issuer.credential_bytes(b"test-only-token-not-real"))
    credentials.chmod(0o600)
    monkeypatch.setattr(issuer, "STATE", state)
    (tmp_path / "inventory/local").mkdir(parents=True)
    (tmp_path / "inventory/local/operator.json").write_text(
        '{"email": "operator@example.invalid"}'
    )
    monkeypatch.setattr(issuer, "REPO_ROOT", tmp_path)
    return state, credentials


def test_orders_remain_disjoint_and_one_exact_service(paths):
    state, credentials = paths
    staging = issuer.issuance_command("staging", credentials)
    production = issuer.issuance_command("production", credentials)
    assert str(state / "staging") + ":/state:rw,Z" in staging
    assert str(state / "production") + ":/state:rw,Z" in production
    for command in (staging, production):
        assert command[command.index("-d") + 1] == "idrac01.lab.kcd.one"
        assert command.count("-d") == 1
        assert command[command.index("--key-type") + 1] == "rsa"
        assert command[command.index("--rsa-key-size") + 1] == "2048"
        assert "certonly" in command
        assert "--force-renewal" not in command
        assert "--image-volume=ignore" in command
        assert "--pull=never" in command
        assert issuer.IMAGE in command
        assert str(credentials) + ":/run/credentials/cloudflare.ini:ro,Z" in command
        assert "test-only-token-not-real" not in " ".join(command)
        assert command[command.index("--email") + 1] == "operator@example.invalid"
    assert (
        staging[staging.index("--server") + 1]
        != production[production.index("--server") + 1]
    )


@pytest.mark.parametrize(
    "token",
    [b"bad\ntoken", b"bad\0token", b"bad\rtoken", b"contains space", b"", b"a" * 513],
)
def test_token_delimiters_or_invalid_length_rejected(token):
    with pytest.raises(ValueError):
        issuer.credential_bytes(token)


def test_permissive_credential_rejected_before_container(paths):
    _, credentials = paths
    credentials.chmod(0o644)
    with pytest.raises(ValueError, match="owner or mode"):
        issuer.issuance_command("production", credentials)


def test_permissive_parent_and_shared_inode_rejected(paths):
    _, credentials = paths
    credentials.parent.chmod(0o755)
    with pytest.raises(ValueError, match="owner or mode"):
        issuer.issuance_command("production", credentials)
    credentials.parent.chmod(0o700)
    os.link(credentials, credentials.with_name("shared"))
    with pytest.raises(ValueError, match="shared credential"):
        issuer.issuance_command("production", credentials)


def test_container_mount_delimiter_rejected(paths):
    _, credentials = paths
    malformed = credentials.with_name("credential:extra")
    malformed.write_bytes(b"test-only")
    malformed.chmod(0o600)
    with pytest.raises(ValueError, match="exact container mount"):
        issuer.issuance_command("production", malformed)


def test_symlink_and_state_custody_rejected(paths):
    state, credentials = paths
    link = credentials.with_name("symlink")
    link.symlink_to(credentials)
    with pytest.raises(ValueError, match="symlinked"):
        issuer.issuance_command("production", link)
    held = state / "credentials.ini"
    held.write_bytes(b"test-only")
    held.chmod(0o600)
    with pytest.raises(ValueError, match="outside durable"):
        issuer.issuance_command("production", held)


def test_unknown_phase_rejected(paths):
    _, credentials = paths
    with pytest.raises(ValueError, match="unknown issuance phase"):
        issuer.issuance_command("foreign", credentials)


def test_runtime_identity_and_package_drift_rejected():
    metadata = {"certbot": "5.8.0", "certbot_dns_cloudflare": "5.8.0"}
    with pytest.raises(ValueError, match="image identity"):
        issuer.verify_issuer_runtime(metadata, "foreign", b"unused")
    with pytest.raises(ValueError, match="package version"):
        issuer.verify_issuer_runtime({"certbot": "old"}, issuer.IMAGE, b"unused")
    with pytest.raises(ValueError, match="plugin source"):
        issuer.verify_issuer_runtime(metadata, issuer.IMAGE, b"tampered plugin")
