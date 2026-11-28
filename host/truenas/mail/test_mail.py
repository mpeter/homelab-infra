import pytest
import mail


def baseline():
    return {
        **{
            k: v
            for k, v in mail.BASELINE.items()
            if k not in ("password_present", "oauth_present")
        },
        "pass": None,
        "oauth": None,
    }


def test_exact_native_smtp_and_no_secret_projection():
    payload = mail.update_payload(baseline(), "private-token")
    assert payload["port"] == 465 and payload["security"] == "SSL"
    assert payload["user"] == "api_token" and payload["smtp"] is True
    assert mail.public_config(payload) == mail.DESIRED
    assert "private-token" not in repr(mail.public_config(payload))
    assert mail.rollback_payload(payload, "private-token") == baseline()


@pytest.mark.parametrize(
    "change",
    [
        {"outgoingserver": "foreign.example"},
        {"pass": "existing-secret"},
        {"oauth": {"provider": "gmail"}},
    ],
)
def test_baseline_drift_rejected(change):
    with pytest.raises(ValueError):
        mail.update_payload({**baseline(), **change}, "private-token")


@pytest.mark.parametrize("token", ["", "bad\nvalue", "bad\x00value", "x" * 4097])
def test_invalid_token_rejected(token):
    with pytest.raises(ValueError):
        mail.update_payload(baseline(), token)


def test_rollback_rejects_unrelated_change():
    payload = mail.update_payload(baseline(), "private-token")
    with pytest.raises(ValueError):
        mail.rollback_payload(
            {**payload, "fromemail": "foreign@example.com"}, "private-token"
        )


def test_alert_destination_explicit_and_synthetic_tests_do_not_queue():
    assert mail.alert_service_payload()["attributes"]["email"] == "operator@example.invalid"
    assert mail.alert_service_payload()["level"] == "NOTICE"
    for kind in ["expiry-warning", "renewal-failure"]:
        message = mail.test_message(kind, "nas_delivery_1")
        assert "SYNTHETIC" in message["subject"]
        assert message["queue"] is False and message["to"] == ["operator@example.invalid"]


@pytest.mark.parametrize(
    "kind, marker", [("actual-renewal", "ok"), ("expiry-warning", "bad\nsubject")]
)
def test_unknown_test_or_header_injection_rejected(kind, marker):
    with pytest.raises(ValueError):
        mail.test_message(kind, marker)


def test_foreign_replacement_token_is_not_cleared():
    payload = mail.update_payload(baseline(), "private-token")
    with pytest.raises(ValueError):
        mail.rollback_payload({**payload, "pass": "foreign-token"}, "private-token")


@pytest.mark.parametrize("missing", ["pass", "oauth"])
def test_missing_secret_fields_do_not_prove_empty_baseline(missing):
    current = baseline()
    del current[missing]
    with pytest.raises(ValueError):
        mail.update_payload(current, "private-token")
