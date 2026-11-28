# Installed TrueNAS certificate capabilities

Task 7.7 preparation, observed October 10. An authenticated, read-only
`acme.dns.authenticator.authenticator_schemas` call to the installed VM200
API returned the Cloudflare schema. The existing served-leaf SHA-256 was
checked before sending the credential; it matches the earlier selected-public-
certificate evidence. This uses peer pinning, not normal CA/name trust.

The installed schema requires only `authenticator: cloudflare`. It permits
`api_token`, `api_key`, and `cloudflare_email` as optional string-or-null fields
and rejects additional attributes. The native schema therefore has a token
input path; it does not require a global Cloudflare key at schema level.
It does not prove that the challenge implementation successfully uses a token
or preserves existing TXT records. No authenticator was created or changed.

The public [25.10 API schema](https://api.truenas.com/v25.10.0/api_methods_acme.dns.authenticator.create.html)
also documents separate API token/key inputs. The installed schema above is
the authority for this appliance; public documentation is supporting context.
Its null defaults differ from some defaults in the public schema.

The dedicated `homelab-dns01-kcd-one` credential has verified active status and
zone read capability. Before native issuance, capture current service selection
and recoverable configuration, select the issuer/renewal owner, test staging
DNS-01 and exact challenge cleanup, and verify that the global key remains
unset. Install only a separately verified certificate for
`nas01.lab.kcd.one`, retaining supported selection rollback. Do not expose
private keys or authenticator values in read-back or job logs.

Challenge execution, issuance, automatic renewal, trusted served-name acceptance
and rollback remain unverified. This read does not establish current alerts
or VM attachment independently of the earlier evidence.

Provenance: `truenas_acme_authenticator_schema_2026_10_10` in
[inventory](../../inventory/network.yaml). Private read receipt SHA-256:
`2a95f2dc8dea98bbe11f5ac7a1b8754ac0c9459220f24eedbbe3e582c0a14591`.


At 2026-10-11 02:04 UTC, authenticated read-only installed metadata from
`core.get_methods("certificate", "WS")` confirmed that `certificate.create`
is a job and supports both `CERTIFICATE_CREATE_CSR` and
`CERTIFICATE_CREATE_ACME`. The ACME inputs include `csr_id`,
`acme_directory_uri`, `tos`, and a domain-to-integer-authenticator-ID
`dns_mapping`. Installed `renew_days` defaults to 10 and permits 1–30; its
metadata states failed renewal is retried daily. These are capability
observations, not proof of an actual renewal or delivered failure alert.
The query verified the same served-leaf pin before authentication; normal
CA/name trust remains unverified. No certificate or service selection changed.

Private `truenas-certificate-runtime-discovery-20261011/certificate-methods.json`
receipt SHA-256:
`63128436f3cd43ba60d382955b91614fe32f29cdbcc6ac78819595fcd4481d0f`.
The [official metadata API](https://api.truenas.com/v25.10.0/api_methods_core.get_methods.html)
documents the service filter used for this read. The next implementation step
is recoverable configuration capture, then native staging issuance with current
Cloudflare records captured before and compared after; retain `truenas_default`
as the selection rollback until production name/TLS verification passes.
