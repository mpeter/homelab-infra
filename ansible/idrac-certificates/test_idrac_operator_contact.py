import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "issuer_contact", Path(__file__).with_name("issuer.py")
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def test_loads_address(tmp_path):
    (tmp_path / "inventory/local").mkdir(parents=True)
    (tmp_path / "inventory/local/operator.json").write_text(
        '{"email": "operator@example.invalid"}'
    )
    assert module.operator_email(tmp_path) == "operator@example.invalid"


def test_missing_file_names_path_and_key(tmp_path):
    with pytest.raises(ValueError, match=r"inventory/local/operator.json.*email"):
        module.operator_email(tmp_path / "absent")


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        "{}",
        '{"email": 5}',
        '{"email": "nobody"}',
        '{"email": "a@b", "extra": 1}',
        '{"email": "a b@c"}',
    ],
)
def test_invalid_shape_rejected(tmp_path, content):
    (tmp_path / "inventory/local").mkdir(parents=True)
    (tmp_path / "inventory/local/operator.json").write_text(content)
    with pytest.raises(ValueError, match="operator.json"):
        module.operator_email(tmp_path)
