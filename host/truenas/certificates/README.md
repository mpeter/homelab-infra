# Native TrueNAS certificate preparation v1

Target: installed TrueNAS 25.10.7, `nas01.lab.kcd.one`. TrueNAS owns ACME keys,
accounts, issuance, and renewal. This helper builds fixed native arguments and
checks public observations; importing it performs no operation. It provides no
transport, admission seal, or live executor.

Installed discovery confirmed `certificate.create` is a job with CSR and ACME
creation modes; `certificate.delete` is a job with a non-force option.
`system.general.update` accepts `ui_certificate` and `ui_restart_delay`.
`config.save` is a downloadable job; `core.download` supports buffered output.
Runtime acceptance on 2026-10-11 verified GUI certificate ID 5,
`kcd_nas_production_cert_v1`, with normal CA/name trust for `nas01.lab.kcd.one`.
Installed and served leaf DER match SHA256
`450d80068423e23d45dcaab1d1c694d4fbbd32dfab7b73c83bc731c65155306b`.
The staging selection/rollback and owned-object cleanup completed; the original
ID 1 `truenas_default` remains available for rollback. Production native
configuration was encrypted, downloaded independently from personal Drive, and
all archive members recovered with the separately recovered key. This proves
configuration custody, not controller restore. Subsequent native SMTP setup
requires a fresh configuration archive. Query SANs use `DNS:` prefixes, which
the helper accepts only for the exact intended name.

## Fixed execution sequence used for preparation and review

1. Refresh public certificate/service/UI configuration, exact Cloudflare zone
   objects, scoped-token status, DNS resolution, and independent rescue access.
   Save the complete prior public default certificate, its DER hash, selected ID,
   and unchanged service/UI settings. Reject collisions with the fixed owned
   names. Authenticator observations must select only ID/name, never attributes.
2. Invoke `core.download` with `configuration_download_args()` only after the
   capture caller is reviewed. Persist the returned job ID before following the
   same-origin download reference. The URL contains a temporary credential and
   belongs only in private memory/evidence, never logs. Encrypt the configuration
   stream immediately using the existing configuration-envelope key through an
   anonymous FD. Include secret seed, pool keys, and root authorized keys: these
   are device recovery configuration, not workload backups. Inspect the actual
   exported format and record every member hash; do not invent member names.
   Independently download from the owner-verified personal Drive folder and
   decrypt with the separately recovered key; verify all members before writes.
3. Create owned staging DNS authenticator `kcd_nas_staging_dns_v1` using native
   `acme.dns.authenticator.create`, attributes `authenticator=cloudflare` and
   `api_token` from the protected scoped keyring. Leave global API key/email
   unset. Persist ID and ownership without recording token or returned attrs.
4. Submit `certificate.create` with `csr_payload("staging")`, persisting intent
   before dispatch and the returned job ID before polling. Poll only that job
   using `core.get_jobs` with public ID/method/state projection. Any missing ID,
   failed/aborted/unknown state stops reconciliation; never resubmit automatically.
   Query the owned CSR's public ID/name/type/common/SAN after success. The version-tagged CSR validator requires key type, RSA length/digest, and a
   nonempty SAN; subject location and organization are optional. Tagged source
   corroborates installed public schema, without claiming installed source-byte
   equality or native CSR execution. Stop on unexpected validation rejection.
5. Submit `acme_payload("staging", csr, authenticator_id)` the same way. Native
   `tos=True` accepts the staging CA terms under the operator's certificate setup
   authorization. Verify actual issued PEM, exact SAN, key association, staging
   issuer, validity, and recorded ownership; a successful job alone is insufficient.
   `selection_payload` requires verified leaf evidence and unchanged default
   selection. Safely project registration `acme` to ID/directory only, excluding
   account body/key. The actual `acme_uri` is the order URI (despite its installed
   schema description); verify its HTTPS authority separately from the exact
   registration directory. Bind both to actual installed public readback. After selection, independently verify served DER and UI access.
6. Roll back using `rollback_payload` only while the owned staging certificate
   remains selected and the original default ID/name/DER remain unchanged.
   Verify served default certificate and service/UI settings. Delete the recorded
   unselected staging certificate and CSR via `delete_certificate_args` (force
   false), wait for each recorded deletion job, then delete its recorded DNS
   authenticator only after proving no remaining certificate references it.
   ACME account cleanup has no discovered dedicated API; inspect actual remaining
   public ownership and supported deletion semantics rather than claiming cleanup.
   Compare all original Cloudflare objects with zero exclusions and confirm no
   owned staging objects remain before production.
7. Repeat with distinct production CSR/authenticator/certificate names and the
   production directory, preserving rollback to the original default. Verify
   normal CA/name HTTPS trust, served/installed DER equality, exact SAN, key
   association, expiry and unchanged services. Capture encrypted current native
   configuration and independently recover its complete members from Drive.

The installed `renew_days` schema defaults to 10, allows 1–30, and documents daily
retry after failed renewal. Installed runtime source confirms the daily renewal
job and daily expiry alerts. Native staging and production CSR/order/selection,
staging rollback/cleanup, and configuration export/recovery have completed.
The staging registration is retained without an attached staging certificate or
authenticator; no unsupported account deletion was invented. Actual forced
renewal and controller restore were not performed. Prompt renewal-failure
notification remains separate acceptance work; native mail route and synthetic
delivery are described in `../mail/README.md`.

Focused checks: `python3 -m pytest -q host/truenas/certificates/test_native.py`,
`ruff check host/truenas/certificates`, and
`mypy --strict host/truenas/certificates/native.py`.
