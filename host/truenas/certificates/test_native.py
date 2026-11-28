"""Pure preparation regressions; no controller, credential, or DNS calls."""

import pytest

import native as n


def csr(phase="staging"):
    return {
        "id": 2,
        "name": n.owned_name(phase, "csr"),
        "cert_type_CSR": True,
        "common": n.NAME,
        "san": [n.NAME],
    }


def cert(phase="staging"):
    return {
        "id": 3,
        "name": n.owned_name(phase, "cert"),
        "cert_type_CSR": False,
        "common": n.NAME,
        "san": [n.NAME],
        "acme_uri": n.DIRECTORIES[phase].replace("/directory", "/acme/order/7/8"),
        "acme": {"id": 7, "directory": n.DIRECTORIES[phase] + "/"},
    }


@pytest.mark.parametrize("phase", ["staging", "production"])
def test_native_payloads_keep_separate_keys_and_exact_dns_mapping(phase):
    p = n.csr_payload(phase)
    assert p["san"] == [n.NAME] and p["key_length"] == 4096
    a = n.acme_payload(phase, csr(phase), 4)
    assert a["dns_mapping"] == {n.NAME: 4}
    assert a["acme_directory_uri"] == n.DIRECTORIES[phase]
    assert a["tos"] is True and a["renew_days"] == 10
    assert not {"privatekey", "api_key", "api_token"} & a.keys()


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "foreign"),
        ("common", "foreign"),
        ("san", [n.NAME, "other"]),
        ("cert_type_CSR", False),
    ],
)
def test_csr_mismatch_rejected(field, value):
    c = csr()
    c[field] = value
    with pytest.raises(n.Rejected):
        n.acme_payload("staging", c, 4)


@pytest.mark.parametrize("value", [True, 0, -1, "4", None])
def test_invalid_ids(value):
    with pytest.raises(n.Rejected):
        n.positive_id(value)


@pytest.mark.parametrize(
    "state,expected", [("WAITING", "wait"), ("RUNNING", "wait"), ("SUCCESS", "done")]
)
def test_recorded_job_resume(state, expected):
    assert (
        n.job_state(8, {"id": 8, "method": "certificate.create", "state": state})
        == expected
    )


@pytest.mark.parametrize(
    "job",
    [
        {"id": 9, "method": "certificate.create", "state": "SUCCESS"},
        {"id": 8, "method": "foreign", "state": "SUCCESS"},
        {"id": 8, "method": "certificate.create", "state": "FAILED"},
        {"id": 8, "method": "certificate.create", "state": "UNKNOWN"},
    ],
)
def test_ambiguous_jobs_never_authorize_second_submission(job):
    with pytest.raises(n.Rejected):
        n.job_state(8, job)


def test_selection_then_owned_rollback():
    assert n.selection_payload("staging", cert(), 1, leaf_verified=True) == {
        "ui_certificate": 3,
        "ui_restart_delay": 3,
    }
    assert (
        n.rollback_payload(3, 3, {"id": 1, "name": "truenas_default"})["ui_certificate"]
        == 1
    )


@pytest.mark.parametrize("current,verified", [(3, True), (1, False)])
def test_selection_rejects_drift_or_unverified_leaf(current, verified):
    with pytest.raises(n.Rejected):
        n.selection_payload("staging", cert(), current, leaf_verified=verified)


def test_staging_cannot_be_selected_as_production():
    with pytest.raises(n.Rejected):
        n.selection_payload("production", cert(), 1, leaf_verified=True)


def test_cleanup_is_unselected_recorded_and_nonforce():
    assert n.delete_certificate_args("staging", "cert", cert(), 1, 3) == [3, False]
    for selected, recorded in [(3, 3), (1, 7), (1, 1)]:
        with pytest.raises(n.Rejected):
            n.delete_certificate_args("staging", "cert", cert(), selected, recorded)


def test_rollback_rejects_foreign_selection_and_prior():
    with pytest.raises(n.Rejected):
        n.rollback_payload(7, 3, {"id": 1, "name": "truenas_default"})
    with pytest.raises(n.Rejected):
        n.rollback_payload(3, 3, {"id": 1, "name": "foreign"})


def test_configuration_includes_recovery_secrets_for_encrypted_custody():
    args = n.configuration_download_args()
    assert args[:2] == [
        "config.save",
        [{"secretseed": True, "pool_keys": True, "root_authorized_keys": True}],
    ]
    assert args[3] is True


def test_native_dns_san_prefix_is_accepted_without_broadening_identity():
    c = csr()
    c["san"] = [f"DNS:{n.NAME}"]
    assert n.acme_payload("staging", c, 4)["csr_id"] == 2
    assert not n.exact_san([f"IP:{n.NAME}"])
    assert not n.exact_san([f"DNS:{n.NAME}", "DNS:foreign"])


def test_cleanup_job_uses_fixed_delete_method():
    job = {"id": 8, "method": "certificate.delete", "state": "SUCCESS"}
    assert n.job_state(8, job, "certificate.delete") == "done"
    with pytest.raises(n.Rejected):
        n.job_state(8, job)


@pytest.mark.parametrize("bad_id", [True, 1.0])
def test_malformed_observed_ids_are_rejected(bad_id):
    with pytest.raises(n.Rejected):
        n.job_state(
            1, {"id": bad_id, "method": "certificate.create", "state": "SUCCESS"}
        )
    with pytest.raises(n.Rejected):
        n.rollback_payload(3, 3, {"id": bad_id, "name": n.BASELINE_NAME})
    c = cert()
    c["id"] = 3.0
    with pytest.raises(n.Rejected):
        n.delete_certificate_args("staging", "cert", c, 1, 3)


@pytest.mark.parametrize(
    "uri",
    [
        n.DIRECTORIES["staging"],
        "http://acme-staging-v02.api.letsencrypt.org/acme/order/7/8",
        "https://foreign/acme/order/7/8",
        "https://acme-staging-v02.api.letsencrypt.org@foreign/acme/order/7/8",
        "https://acme-staging-v02.api.letsencrypt.org/acme/order/7/8?extra=yes",
    ],
)
def test_order_uri_is_not_the_directory_or_a_foreign_authority(uri):
    c = cert()
    c["acme_uri"] = uri
    with pytest.raises(n.Rejected):
        n.selection_payload("staging", c, 1, leaf_verified=True)


def test_directory_identity_is_safe_projected_and_exact():
    c = cert()
    c["acme"]["directory"] = n.DIRECTORIES["production"]
    assert not n.acme_identity("staging", c)
    c = cert()
    c["acme"]["body"] = {"key": "must-not-persist"}
    assert not n.acme_identity("staging", c)
