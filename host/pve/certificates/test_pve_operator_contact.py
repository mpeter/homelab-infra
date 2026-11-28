import pytest

import staging as module


def test_loads_fixture_address():
    assert module.operator_email() == "operator@example.invalid"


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
    (tmp_path / "inventory/local").mkdir(parents=True, exist_ok=True)
    (tmp_path / "inventory/local/operator.json").write_text(content)
    with pytest.raises(ValueError, match="operator.json"):
        module.operator_email(tmp_path)
