from datetime import datetime, timezone
import ssl
from unittest.mock import MagicMock, Mock, patch

import pytest

import monitor as m
import deployment as d

NOW = datetime(2026, 10, 11, tzinfo=timezone.utc).timestamp()
STAMP = datetime.fromtimestamp(NOW, timezone.utc).isoformat()


@pytest.fixture(autouse=True)
def recipient(monkeypatch):
    monkeypatch.setattr(m, "RECIPIENT", "operator@example.invalid")


@pytest.mark.parametrize(
    "value", [None, "", "a", "a@b@c", "@b", "a@", "a b@c", "a@b>", "a@b\n", 5]
)
def test_recipient_rejects_malformed(value):
    with pytest.raises(ValueError):
        m.recipient_checked(value)


def test_smtp_without_recipient_fails_closed(monkeypatch):
    monkeypatch.setattr(m, "RECIPIENT", None)
    with patch.object(m.smtplib, "SMTP_SSL") as factory:
        with pytest.raises(ValueError):
            m.smtp(config(), "test")
    factory.assert_not_called()


def job(number=1, state="SUCCESS", method="other", transient=False, started=STAMP):
    return dict(
        id=number,
        method=method,
        state=state,
        transient=transient,
        time_started=started,
        time_finished=STAMP if state in m.TERMINAL else None,
    )


def test_actual_native_job_dates_preserve_history_identity():
    started = {"$date": 1791698269000}
    finished = {"$date": 1791698270000}
    rows = [job(started=started) | {"time_finished": finished}]
    assert m.timestamp(started) == 1791698269
    assert m.jobs_checked(rows) == rows
    state = m.transition({}, rows, "healthy", 1791698271, lambda _: None)
    assert state["history"]["anchor"] == [1, "other", started]
    sent = []
    m.transition(state, rows, "healthy", 1791699171, sent.append)
    assert sent == []


def test_native_date_pending_completion_and_failure_deduplicate():
    started = {"$date": int(NOW * 1000)}
    rows = [job(started=started), job(2, "RUNNING", m.RENEWAL, started=started)]
    state = m.transition({}, rows, "healthy", NOW, lambda _: None)
    rows[1] = rows[1] | {"state": "FAILED", "time_finished": started}
    sent = []
    state = m.transition(state, rows, "healthy", NOW + 900, sent.append)
    m.transition(state, rows, "healthy", NOW + 1800, sent.append)
    assert len(sent) == 1 and "failed" in sent[0]


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"$date": True},
        {"$date": None},
        {"$date": "1791698269000"},
        {"$date": 1.0},
        {"$date": float("inf")},
        {"$date": float("nan")},
        {"$date": 10**400},
        {"$date": 0, "extra": 1},
        False,
        1,
        float("nan"),
    ],
)
def test_native_date_rejects_malformed_values(value):
    with pytest.raises(ValueError):
        m.timestamp(value)


def test_failure_is_global_and_deduplicated():
    sent = []
    rows = [job(), job(2, "FAILED", m.RENEWAL)]
    state = m.transition({}, rows, "healthy", NOW, sent.append)
    assert len(sent) == 1 and "Global" in sent[0] and "GUI impact" in sent[0]
    assert m.transition(state, rows, "healthy", NOW + 900, sent.append)
    assert len(sent) == 1


def test_pending_completion_delivers():
    state = m.transition(
        {}, [job(), job(2, "RUNNING", m.RENEWAL)], "healthy", NOW, lambda _: None
    )
    sent = []
    m.transition(
        state, [job(), job(2, "ABORTED", m.RENEWAL)], "healthy", NOW + 900, sent.append
    )
    assert len(sent) == 1 and "aborted" in sent[0]


@pytest.mark.parametrize(
    "rows,elapsed",
    [
        ([job(2)], 900),
        ([job(started="2026-10-10T00:00:00+00:00")], 900),
        ([job()], 1801),
        ([], 900),
    ],
)
def test_continuity_loss_alerts_and_rebaselines(rows, elapsed):
    state = m.transition({}, [job()], "healthy", NOW, lambda _: None)
    sent = []
    result = m.transition(state, rows, "healthy", NOW + elapsed, sent.append)
    assert any("continuity gap" in message for message in sent)
    assert result["history"]["gap_reasons"]


def test_missing_pending_is_gap():
    state = m.transition(
        {}, [job(), job(2, "RUNNING", m.RENEWAL)], "healthy", NOW, lambda _: None
    )
    sent = []
    m.transition(state, [job()], "healthy", NOW + 900, sent.append)
    assert any("pending renewal disappeared" in message for message in sent)


def test_active_queue_over_1000_is_allowed():
    rows = [job()] + [job(number, "RUNNING") for number in range(2, 1202)]
    state = m.transition({}, rows, "healthy", NOW, lambda _: None)
    assert state["history"]["anchor"][0] == 1
    assert state["history"]["highwater"] == 1201


def test_transient_anchor_cannot_prove_continuity_and_gap_deduplicates():
    sent = []
    state = m.transition({}, [job(transient=True)], "healthy", NOW, sent.append)
    m.transition(state, [job(transient=True)], "healthy", NOW + 900, sent.append)
    assert len(sent) == 1


def test_delivery_failure_does_not_advance_previous_state():
    state = m.transition({}, [job()], "healthy", NOW, lambda _: None)
    old = repr(state)

    def fail(_):
        raise OSError("delivery rejected")

    with pytest.raises(OSError):
        m.transition(
            state, [job(), job(2, "FAILED", m.RENEWAL)], "expired", NOW + 900, fail
        )
    assert repr(state) == old


@pytest.mark.parametrize(
    "days,expected",
    [(40, "healthy"), (21, "expiry-warning"), (7, "expiry-critical"), (0, "expired")],
)
def test_expiry_thresholds(days, expected):
    expiry = datetime.fromtimestamp(NOW + days * 86400, timezone.utc).strftime(
        "%b %d %H:%M:%S %Y GMT"
    )
    assert (
        m.certificate_health(
            {"subjectAltName": (("DNS", m.NAME),), "notAfter": expiry},
            b"leaf",
            b"leaf",
            NOW,
        )
        == expected
    )


def test_success_job_does_not_hide_served_mismatch():
    assert (
        m.certificate_health(
            {"subjectAltName": (("DNS", m.NAME),)}, b"old", b"new", NOW
        )
        == "served-selected-mismatch"
    )


def test_wrong_san_rejected():
    assert (
        m.certificate_health({"subjectAltName": (("DNS", "foreign"),)}, b"a", b"a", NOW)
        == "invalid-san"
    )


def config():
    return dict(
        fromemail="pve-alerts@alerts.kcd.one",
        fromname="TrueNAS nas01",
        outgoingserver="smtp.mx.cloudflare.net",
        port=465,
        security="SSL",
        smtp=True,
        user="api_token",
        **{"pass": "test-only", "oauth": None},
    )


@pytest.mark.parametrize("oauth", [None, {}])
def test_native_empty_oauth_accepts_existing_smtp_token(oauth):
    assert m.mail_config_checked(config() | {"oauth": oauth}) == "test-only"


class EmptyOAuthSubclass(dict):
    pass


@pytest.mark.parametrize("oauth", [[], "", False, 0, EmptyOAuthSubclass()])
def test_other_falsy_oauth_rejected_before_tls(oauth):
    with patch.object(m.smtplib, "SMTP_SSL") as factory:
        with pytest.raises(ValueError):
            m.smtp(config() | {"oauth": oauth}, "test")
        factory.assert_not_called()


def test_smtp_tls_rejection_precedes_login():
    factory = Mock(side_effect=ssl.SSLCertVerificationError("rejected"))
    with patch.object(m.smtplib, "SMTP_SSL", factory):
        with pytest.raises(ssl.SSLCertVerificationError):
            m.smtp(config(), "synthetic test")
    context = factory.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED


def test_smtp_recipient_rejection_fails():
    client = Mock()
    client.send_message.return_value = {"operator@example.invalid": (550, b"rejected")}
    factory = MagicMock()
    factory.return_value.__enter__.return_value = client
    with patch.object(m.smtplib, "SMTP_SSL", factory):
        with pytest.raises(ValueError):
            m.smtp(config(), "test")
    client.login.assert_called_once_with("api_token", "test-only")


@pytest.mark.parametrize(
    "key,value",
    [("pass", ""), ("outgoingserver", "foreign"), ("oauth", {"provider": "foreign"})],
)
def test_missing_or_foreign_mail_rejected_before_tls(key, value):
    current = config() | {key: value}
    with patch.object(m.smtplib, "SMTP_SSL") as factory:
        with pytest.raises(ValueError):
            m.smtp(current, "test")
        factory.assert_not_called()


@pytest.mark.parametrize(
    "exists,rows",
    [
        (True, []),
        (False, [{"description": d.DESCRIPTION}]),
        (False, [{"command": d.COMMAND}]),
    ],
)
def test_deploy_collisions(exists, rows):
    with pytest.raises(ValueError):
        d.admission(exists, rows)


def test_exact_disabled_cron():
    row = d.admission(False, [])
    assert row["enabled"] is False and row["schedule"]["minute"] == "*/15"
    d.owned_job(row | {"id": 12}, 12, False)
    with pytest.raises(ValueError):
        d.owned_job(row | {"id": 12, "command": "foreign"}, 12, False)


def test_rollback_foreign_job_and_active_run_stop_before_files(tmp_path):
    with pytest.raises(ValueError):
        d.rollback_files({}, d.desired() | {"id": 12}, 13, [], tmp_path)
    with pytest.raises(ValueError):
        d.rollback_files(
            {},
            d.desired() | {"id": 12},
            12,
            [{"method": "cronjob.run", "arguments": [12], "state": "RUNNING"}],
            tmp_path,
        )


def test_failed_identity_survives_gap_without_duplicate_delivery():
    rows = [job(), job(2, "FAILED", m.RENEWAL)]
    state = m.transition({}, rows, "healthy", NOW, lambda _: None)
    sent = []
    result = m.transition(state, rows, "healthy", NOW + 1801, sent.append)
    assert len(sent) == 1 and "continuity gap" in sent[0]
    assert result["history"]["maxseen"] == 2


def test_regression_resets_anchor_but_retains_maxseen():
    state = m.transition({}, [job(100)], "healthy", NOW, lambda _: None)
    sent = []
    result = m.transition(state, [job()], "healthy", NOW + 900, sent.append)
    assert result["history"]["highwater"] == 1
    assert result["history"]["maxseen"] == 100
    assert any("regressed" in message for message in sent)
    sent.clear()
    m.transition(result, [job()], "healthy", NOW + 1800, sent.append)
    assert sent == []


def test_rollback_modified_state_is_preserved(tmp_path):
    for name in ["monitor.py", "ownership.json", "lock", "state.json"]:
        (tmp_path / name).write_text("actual")
    with (
        patch.object(d.os, "geteuid", return_value=0),
        patch.object(d, "public_manifest", return_value={"state.json": "changed"}),
    ):
        with pytest.raises(ValueError):
            d.rollback_files(
                {"state.json": "approved"}, d.desired() | {"id": 12}, 12, [], tmp_path
            )
    assert (tmp_path / "state.json").read_text() == "actual"


def test_rollback_exact_known_files_only(tmp_path):
    expected = {
        name: "approved"
        for name in ["monitor.py", "ownership.json", "lock", "state.json"]
    }
    for name in expected:
        (tmp_path / name).write_text("test public")
    with (
        patch.object(d.os, "geteuid", return_value=0),
        patch.object(d, "public_manifest", return_value=expected),
    ):
        d.rollback_files(expected, d.desired() | {"id": 12}, 12, [], tmp_path)
    assert not tmp_path.exists()


def test_unknown_file_preserved(tmp_path):
    (tmp_path / "foreign").write_text("preserve")
    with pytest.raises(ValueError):
        d.public_manifest(tmp_path)
    assert (tmp_path / "foreign").exists()


def test_synthetic_command_is_exact_and_disabled_only():
    row = d.desired() | {"id": 12, "command": d.COMMAND + " --test-expiry-warning"}
    d.owned_job(row, 12, False, "expiry-warning")
    with pytest.raises(ValueError):
        d.owned_job(row | {"enabled": True}, 12, True, "expiry-warning")
    with pytest.raises(ValueError):
        d.owned_job(row, 12, False, "arbitrary")
