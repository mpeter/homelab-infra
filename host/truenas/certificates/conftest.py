import json

import pytest

import native


@pytest.fixture(autouse=True)
def operator_contact(tmp_path, monkeypatch):
    """Point the loader at a fixture repo root so tests never read the real file."""
    (tmp_path / "inventory/local").mkdir(parents=True)
    (tmp_path / "inventory/local/operator.json").write_text(
        json.dumps({"email": "operator@example.invalid"})
    )
    monkeypatch.setattr(native, "REPO_ROOT", tmp_path)
