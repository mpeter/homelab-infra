# Native PVE production ACME preparation

This is a separate production change for `pve01.lab.kcd.one` on node `pve`.
The fixed account and DNS plugin are `kcd-pve-production`, contact is
the address in `inventory/local/operator.json`, and directory is
`https://acme-v02.api.letsencrypt.org/directory`. The existing staging helper,
README, historical configure intent and continuation lineage remain frozen.
`production.py` reuses the staging helper's pure config guards and protected
token-file validator without changing its constants. Bind both files in the
production execution source closure. Importing either file performs no action.

The completed staging cleanup receipt SHA256 is
`dddec51425eb14676bca9a1d8c028330502f7791ef2795e4fb5e4fda18066bc4`.
It observed empty node config, no active accounts, standalone plugin only,
no custom certificate/key, and exactly `_deactivated_kcd-pve-staging_0`
with SHA256 `1356d4290cbe1b9c1c8e4fb5c6fa99a3994b724b8ea2122e35b52d429b4f7db9`.
The native archive has staging directory and deactivated status. The production
guard pins that exact filename and content; it does not admit other archives by
prefix. This historical receipt is not a fresh production baseline.

The execution caller must read a fresh full native snapshot through strict SSH,
retain unchanged VM100/VM200 config/status, accepted VLAN-aware interfaces and
generated cluster certificate/key, and invoke `production.check()` on the host.
That function reads only account/plugin indexes, public node config, archive
hashes and pinned host/source hashes. It does not print token/account-key values
or accept rescue, DNS or configuration custody on behalf of the caller. Reuse
the existing scoped keyring anonymous-FD transport and current reachable
management address; the current address `.190` is disposable, while SSH host-key
alias `.188` identifies the verified key. Validate fresh management DNS mapping
for the exact name and normal client reachability before ordering.

The minimal fixed execution path is:

1. Freeze a new production baseline/source closure and admission. Retain actual
   independently recovered encrypted staging archive and current configuration
   custody, fresh strict SSH and held iDRAC root-console proofs, and a complete
   Cloudflare zone-before export. Refresh rescue proofs within60seconds of each
   dispatch. Persist exclusive durable intent before each native command; stop
   on pending/ambiguous results and never automatically retry an order.
2. Register `kcd-pve-production` with the literal production directory using a
   real TTY. Display actual CA terms and obtain real acceptance through the
   installed native prompt. There is no invented unattended terms option.
3. Stage the already scoped Cloudflare token in a root-owned single-link0600
   file under protected `/run/pve-acme-production`, containing only `CF_Token`,
   `CF_Account_ID`, `CF_Zone_ID`. Call `staging.token_file()` immediately before
   executing `production.native_command('add-plugin', data_file=...)`. Keep the
   token out of argv/environment/logs; remove only the owned input after verified
   ingestion. Record public plugin identity and private-file hash for ownership.
4. Use `production.configure_command(expected, actual)` with the exact fresh
   node config. The cleaned `{}` baseline has no invented digest. A later native
   digest is used verbatim; only native empty description is normalized. Read
   back exactly the two production account/domain fields, preserving all other
   full-snapshot invariants. Use the existing native lock and caller serialization.
5. Run the literal native production order once. Require native task success,
   active proxy, local private-key/public-leaf match, exact single DNS SAN,
   current validity and installed/served DER equality. Establish normal verified
   TLS to `https://pve01.lab.kcd.one:8006` using the client's normal CA store,
   hostname verification and actual management DNS. A passive leaf pin, disabled
   certificate validation or cluster-CA `pve.localdomain` proof does not satisfy
   production trust. `tls_acceptance()` consumes these actual proofs.
6. Export all Cloudflare records again with zero exclusions and compare complete
   objects to zone-before. Capture encrypted production configuration including
   account/plugin/custom leaf/key/node config, then independently download from
   the verified personal Drive destination, decrypt with the separately
   recovered key and compare every member hash before any rollback cleanup.

Production owns its account/plugin and exact latest installed leaf. Preserve the
historical staging archive and generated cluster certificate/key. If rollback is
authorized, first require the actual encrypted production snapshot and complete
zone restoration; verify current leaf and unchanged generated certificate before
native certificate deletion, verify restored cluster-CA DNS TLS, then use
`production.restore_command(original, owned, actual)` with the real current
digest. Remove only the hash-owned production plugin and deactivate only its
owned account after exact full read-back. Record any native deactivated archive
as new evidence; do not delete archives or borrow staging ownership identities.

Renewal and alerts are separate acceptance facts. Inspect the unchanged active
`pve-daily-update.timer` and pinned `/usr/bin/pveupdate` renewal path. The native
unforced `production.native_command('renew')` respects due-window behavior; a
successful early no-op is not proof of a renewed leaf. The staging exercise
already tested issuance/forced-renewal mechanics; do not force repeated production
orders merely to make a receipt. Keep installed production expiry and monitor
state observable, and require actual delivery of renewal-failure and expiry
notifications. Reuse the existing PVE notification owner/route described by
`host/pve/manage-notifications.sh`; inspect it first and preserve `mail-to-root`.
That script's legacy secret environment interface is not the credential transport
for this production execution. No endpoint/SMTP credential or expiry monitor is
created by these preparation files. Until a real active monitor and actual
delivered alert receipts exist, `renewal_acceptance()` rejects completion.

Focused preparation checks:

```bash
python3 -m unittest discover -s host/pve/certificates -p test_production.py
ruff check host/pve/certificates/production.py host/pve/certificates/test_production.py
ruff format --check host/pve/certificates/production.py host/pve/certificates/test_production.py
mypy --strict host/pve/certificates/production.py
```

No production native execution or trust/renewal/alert acceptance is claimed here.
The next step is mandatory source review, fresh host-side `production.check()`
and full snapshot/admission, then a separately reviewed fixed execution caller.
