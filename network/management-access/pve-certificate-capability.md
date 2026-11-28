# Installed PVE certificate capabilities

Task 7.7 read-only preparation, observed 2026-10-09. The host reports
`pve-manager/9.2.2/b9984c6d90a4bd80`, running kernel `7.0.2-6-pve`.
`libproxmox-acme-perl` and `libproxmox-acme-plugins` are both 1.7.1.

These observations come from strict-host-key SSH using the existing keyring
credential through an anonymous file descriptor. Reads covered CLI help,
package versions, timer status and public installed package code. No credential
configuration, private key, ACME account or plugin configuration was read;
no command below was executed as a write.

## Supported entrypoints and handling

| Installed command | Preparation consequence |
| --- | --- |
| `pvenode acme account register` | Supports an explicit directory URL and contact; select issuer/account policy before registration |
| `pvenode acme plugin add dns` | Offers Cloudflare plugin `cf`; `--data` loads a key-value file and base64url-encodes it for plugin configuration |
| `pvenode config set` | Supports node ACME account and per-domain plugin/alias settings; supports a digest for concurrent-change protection |
| `pvenode acme cert order` / `renew` | Native issuance and renewal exist; force defaults false |
| `pvenode cert set` | Custom chain/key upload exists; CLI maps certificate/key parameters as file inputs; force and proxy restart default false |
| `pvenode cert delete` | Custom chain/key removal exists; restart defaults false; removal is not automatically an approved rollback |

Retain values in protected files or supported secret stores, never certificate
private-key or DNS-token contents in argv. File mapping is installed-source
capability evidence, not a tested secret-ingestion workflow. Base64url storage
is encoding, not encryption. Recovery custody and the versioned `host/pve/`
apply/read-back path must be prepared before writes. Do not alter generated
cluster CA/node certificates to install a management certificate.

## Cloudflare token compatibility

The installed public `dns_cf.sh` contains a token branch using `CF_Token`,
`CF_Account_ID` and optional `CF_Zone_ID`, separate from its global-key/email
branch. Thus PVE's installed native plugin has a token input path; a global
Cloudflare key is not necessary merely because this plugin is used.

No real token was tested. Actual provider permissions, zone identity, staging
challenge/cleanup, preservation of existing TXT values and issuance remain
open. A zone selector does not narrow the token's Cloudflare authority. Do not
reuse the email-sending token or interpret source support as credential success.
This observation does not resolve TrueNAS's separate native-plugin schema.

## Renewal scheduling and acceptance

`pve-daily-update.timer` is active/enabled. Its observed next activation was
2026-10-10 05:43:35 EDT; the previous daily service finished successfully at
2026-10-09 02:39:21 EDT. That service's success is not a certificate renewal test.

Installed `/usr/bin/pveupdate` checks configured ACME domains and an existing
custom certificate, then calls renewal when expiry is within 30 days. Source
inspection does not prove an account/domain/plugin is currently configured,
that a challenge works or that a renewed certificate is served.

The operator subsequently authorized weekend UniFi, Brocade and R720 changes
outside the earlier maintenance window. The observed timer is therefore not a
scheduling blocker for native renewal. Native renewal still needs configured
ownership and actual acceptance. Do not retime or disable the daily-update
timer merely to match the former window: it also performs non-ACME maintenance.
Leave current timer/configuration intact during preparation.

Acceptance still requires exact DNS-name/SAN and key match, trusted served
chain, supported bounded installation, actual renewal/served-leaf read-back,
expiry/failure notification and tested rollback. The earlier process-local
PVE CA/IP check does not provide final management-name/browser acceptance.

## Provenance

Private receipts and hashed manifest:
`inventory/local/pve-certificate-capability-2026-10-09/`.
The public dated inventory entry is
`pve_certificate_capability_readback_2026_10_09`.
Installed code hashes retained in the receipts:

- `/usr/share/perl5/PVE/CLI/pvenode.pm`: `5417f4f1ba2b26f7c88376096a2e16ea3107d1dd6d1bee01aabed6c5321827a7`
- `/usr/share/proxmox-acme/dnsapi/dns_cf.sh`: `9628ee8238cb3f9cfa1b1a985c0e9593436a3e4f8a9d65a6f775b981be9e76c8`
- `/usr/bin/pveupdate`: `3256525468e1236bfcdbfd26097dabe4a4932f837e05454bbf92414bde0f8265`

Refresh source/version/timer evidence before implementation if the host changes.

## Dedicated credential verified, October 10

The replacement `homelab-dns01-kcd-one` token is stored in GNOME Keyring with
matching secret read-back. Cloudflare's saved-token summary shows `Zone:Read`
and `DNS:Edit` for only `kcd.one`; normal-TLS API reads verified active status
and the zone identity. This is authority over the entire zone, not an
ACME-record-only credential. See `cloudflare_dns01_credential_2026_10_10` in
[inventory](../../inventory/network.yaml). The exposed predecessor was deleted
and is not the stored credential.

This verifies credential custody and read capability only. No DNS record was
written, no token installed on PVE or TrueNAS, and no challenge, certificate,
renewal or independent credential recovery was tested. The earlier installed
plugin source observations remain dated October 9 and need read-back before
implementation. All weekend UniFi, Brocade and R720 changes are authorized
outside the previously stated maintenance window; that window is no longer
a current scheduling prerequisite.
