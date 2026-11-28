# Native TrueNAS mail v1

Target: TrueNAS 25.10.7, `nas01.lab.kcd.one`. `mail.py` builds fixed native
`mail.update`, `alertservice.create/test`, and `mail.send` arguments and checks
public observations. Importing it performs no IO; token values stay in protected
credentials and native request memory, never versioned files or receipt output.

Desired SMTP uses `smtp.mx.cloudflare.net:465`, SSL, username `api_token`, sender
`pve-alerts@alerts.kcd.one`, and the existing Cloudflare Email Sending credential.
The separately owned `kcd_nas_cert_email_v1` Mail service targets
the address in `inventory/local/operator.json` at NOTICE, preserving existing services. NOTICE covers installed
CertificateIsExpiring, with WARNING for imminent expiry and CRITICAL for expired
certificates. Check full raw config before projection: absent pass/oauth keys do
not prove an empty baseline. Applying requires the exact known empty baseline;
rollback requires the exact desired public config and operation-owned token
identity in memory. Remove only the recorded owned Mail service before SMTP
rollback. Foreign state or uncertain results require read-only reconciliation.

On 2026-10-11, native SMTP configuration and owned service ID 3 were verified.
Native alert test and both labeled synthetic mail jobs succeeded. Independent
Gmail API readback verified all three received messages at the operator address (`inventory/local/operator.json`),
including the exact synthetic markers, with DKIM, SPF, and DMARC passing.
These messages prove the route rather than actual expiry or renewal-failure triggering. Native renewal
remains TrueNAS-owned, daily with renew_days 10; installed renewal failure changes
job status without a direct mail/alert, while daily expiry alerts provide a backstop.
A prompt renewal-failure monitor remains separate work; no real renewal was forced.

Installed native SMTP uses Python's default unverified stdlib TLS context.
An independent normal CA/name endpoint probe passed before setup; this does not
claim that the native client internally validates CA/name. The operator accepted
the supported native route with the existing revocable sending credential.
The post-mail native configuration was encrypted, independently downloaded from
personal Drive, and recovered with the separately recovered configuration key.
All archive members, including the native database and secret seed, matched the
local recovery receipt with zero exclusions. Future configuration changes require
fresh custody. Recovery receipts do not claim controller restore.

Focused checks: `python3 -m pytest -q host/truenas/mail/test_mail.py`,
`ruff check host/truenas/mail`, and
`mypy --check-untyped-defs host/truenas/mail/mail.py`.

The operator address is no longer in the source: `mail.py` reads it lazily from
the private, git-ignored `inventory/local/operator.json` (`{"email": "..."}`) and
fails closed with the file name if it is missing or malformed. No live action was
taken for this change.
