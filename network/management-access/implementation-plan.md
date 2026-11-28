# Management DNS and certificate implementation plan

Status: preparation under accepted UDM management-DNS authority; live acceptance remains open.
Task: Group 7, task 7.7. Acceptance remains DNS, trusted certificates, VPN,
WAN isolation, and actual permitted/denied access tests.

## Identities and current endpoints

These names combine the accepted naming plan with ADR 0014's zone. They are
certificate targets, not observed DNS records. Target addresses must not be
assigned before the reviewed VLAN transition.

| Service | DNS/certificate target | Current endpoint | Target management address |
| --- | --- | --- | --- |
| PVE | `pve01.lab.kcd.one` | `192.168.0.190:8006` | `10.72.10.10` |
| iDRAC | `idrac01.lab.kcd.one` | `192.168.0.80:443` | `10.72.10.11` |
| TrueNAS admin | `nas01.lab.kcd.one` | `192.168.0.186:443` | `10.72.10.12` |

`files.lab.kcd.one` is the SMB service identity; storage-interface names on
VLAN 50 are separate. Do not include them in an admin certificate by accident.
Keep VLAN 1's subnet and `localdomain` DHCP suffix during transition. Publish no
lab host A/AAAA records to public DNS; public DNS-01 challenge records serve
validation only. Preserve unrelated household and mail records.

## Dependency sequence requiring resolution

ADR 0014 originally assigned `idm01.lab.kcd.one`, provisioned in task 8.1.
The earlier IdM-only sequence could not prove final authoritative DNS before that dependency existed.
Task 8.3 also requires OpenManage inventory and Server Configuration Profile
export before iDRAC writes, including certificate replacement. The earlier sequence consequently placed Group 7 prerequisites inside Group 8;
accepted ADR 0017 resolves management authority while iDRAC export remains a prerequisite.

This is a forward dependency, not a proven graph cycle. Pulling IdM forward
would still violate Group 8's independent-recovery gate: those guests must not
become dependencies for operations before the deferred recovery path passes.
IdM on the R720 also cannot be the sole resolver needed to recover that host.

Accepted resolution: [ADR 0017](../../docs/decisions/0017-propose-independent-management-dns.md)
keeps management-name answers on UniFi, with IdM service DNS introduced later.
Verify exact local-record precedence and domain forwarding on the installed
controller before adopting that design. No replacement names or fallback
resolver are silently selected if the controller cannot meet it. The operator accepted ADR 0017 on October 9; it supersedes ADR 0014 for
management-name authority only. Installed behavior still needs verification.
A read-only OpenManage inventory/export can precede iDRAC certificate writes
without provisioning AAP; its independent recovery and actual firmware behavior
still need acceptance. Leave the remaining AAP/disposable workflow work in 8.3
unchecked. Do not close 7.7 on workstation hosts entries or scoped
`curl --resolve` checks.

The selected provider's [pinned DNS-record implementation](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/dns_record_resource.go)
represents local records, but exposes no domain-forwarding field or resource.
The existing read-preflight covers only the Default network and two firewall
zones. Neither source proves actual controller DNS precedence or forwarding.
The October 9 read-back returned zero static records but one device-derived
record; the policy table and a gateway DNS query corroborate the existing
household A record. The three management names returned no A answers from the
gateway. See `unifi_management_dns_capability_readback_2026_10_09` in inventory.
Settings searches did not identify a conditional-forwarding control; this does
not prove that the installed controller lacks it. The next capability check must
identify a supported conditional-forwarding interface and desired-state owner,
then test exact-record precedence under the admitted change/recovery gates.
If forwarding needs an unsupported provider path, resolve that ownership before
implementation; do not replace it with an untracked controller change.
The [DNS capability assessment](dns-capability.md) now identifies Ubiquiti's
documented Forward Domain policy and the pinned provider's explicit eight-type
validator gap. Vendor support is not installed-controller or precedence proof;
inspect the actual form/schema before extending its automation owner.

## Proposed ownership and credential boundaries

- Under accepted ADR 0017, OpenTofu owns UniFi local management-name records
  and forwarding; IdM guest configuration later owns service DNS. Publish
  internal management records only after
  current addresses are explicitly bound and read back. Advance them to target
  VLAN addresses only after tasks 7.5/7.6 have accepted management paths.
- `host/pve/` owns the workstation-invoked PVE certificate maintenance path;
  use PVE's supported certificate operations. PVE remains an appliance.
- Guest configuration owns TrueNAS certificate objects and GUI selection;
  later AAP orchestration uses the supported API with filtered public read-back.
- Ansible/OpenManage owns iDRAC inventory/export and certificate replacement.
  Preserve a management path independent of an iDRAC reset before replacement.
- October 10 implementation selection: use supported native ACME on PVE and
  TrueNAS, with separate per-service keys and exact-name SANs. Their appliances
  own renewal; the workstation retains recovery custody and invokes the
  versioned configuration paths. Start with Let's Encrypt staging on PVE;
  use the operator contact from ignored `inventory/local/operator.json`. This contact is an implementation
  assumption under the operator's domain/email setup authorization. iDRAC
  remains a separate custom-certificate/OpenManage path. Keep credential values
  and private keys out of Git, argv, logs and planning.

Use a dedicated DNS credential, not the existing email-sending credential or a
Cloudflare global account key. Verify actual provider scope and the chosen
client's supported token fields. Limit the issuer's mutations to the reviewed
`_acme-challenge` names under the lab zone, preserving pre-existing TXT values
and removing only its own challenge values. A client allow-list is not a
provider-enforced credential boundary; record the credential's actual authority.
Do not silently widen it when a native client rejects a scoped token.

## Device implementation and acceptance

1. Capture current selected certificate, public leaf, service settings and
   independent management access. Retain encrypted configuration/key recovery
   material using the existing network recovery custody process. The current
   PVE scoped CA check is useful bootstrap evidence, not final lab-name/client
   trust acceptance; TrueNAS/iDRAC identity remains untrusted.
2. Verify the internal DNS path and exact management-name answers from the
   admin laptop and authorized VPN client. Test the resolver before making
   clients depend on it. Verify public recursive queries still expose no lab
   host A/AAAA answers; this does not prove WAN service isolation.
3. Verify a dedicated DNS-01 credential, actual client schema and renewal owner.
   Exercise challenge creation/cleanup in staging, with before/after zone
   comparison and no unrelated record change. Register only the selected issuer
   account; record terms/account contact and actual recovery method.
4. Issue per-service certificates for the exact management names. Check SANs,
   validity, public chain and private-key match before installation; capture
   no private values. Retain the previous configuration for rollback.
5. Apply one service at a time after previewing the exact delta and refreshing
   accepted recovery evidence and the live baseline. Under the October 9
   operator authorization, Brocade and R720 appliance work may run at any hour.
   The operator subsequently lifted the UniFi scheduling restriction for this
   weekend as well. Current device recovery and read-back gates still apply.
6. For PVE, use supported custom/ACME certificate operations and verify
   `pveproxy` health afterward. Never overwrite the generated cluster CA or
   node `pve-ssl` files. For TrueNAS, import/select through supported appliance
   operations and verify GUI reconnect, pool health and the alert panel. For
   iDRAC, first accept OpenManage export and independent rescue, then verify
   firmware-specific format/apply behavior; expect management interruption.
7. Verify actual browser and API trust by DNS name using normal chain and
   hostname validation. Compare the served leaf with the selected object and
   exact issued certificate. Verify automatic renewal and expiry notification
   through the chosen supported owner; successful issuance alone is insufficient.
8. Test named authorized LAN/VPN sources and denied sources, effective firewall
   order and external denied access. The operator's admin-source plan stays
   authoritative. Do not report VPN or WAN acceptance from LAN-only probes.

A failed or ambiguous install stops that service's sequence; retain evidence and
use its reviewed rollback through independent access. Do not enable guest SSH,
open public management ports or discard a warning to obtain acceptance.

## Verified preparation and remaining uncertainties

October 10 17:10 UTC read-back again verifies PVE's served leaf against the
SSH-retrieved cluster CA with normal IP-name validation, and the UI root returns
HTTP 200. The public node certificate `/etc/pve/local/pve-ssl.pem` matches the
served leaf; the custom proxy public certificate is absent. See
`pve_management_tls_identity_2026_10_10` in inventory for receipt hashes. No
private key, HTTPS credential, configuration or global trust change was involved.
This establishes a scoped HTTPS check for the USB cutover, while planned
management-name DNS/certificate, browser trust and renewal acceptance remain open.

October 9 inventory records `management_tls_readback_2026_10_09`,
`management_identity_readback_2026_10_09` and
`truenas_management_webui_readback_2026_10_09` distinguish served leaves, PVE
scoped CA/IP trust and authenticated TrueNAS selected-object metadata. TrueNAS
still selects `truenas_default`. The October 10 06:25 UTC authenticated,
public-only JSON-RPC read now verifies object ID 1's DER SHA-256 exactly matches
the served leaf (`4118afd3…0e17b30`). See
`truenas_public_certificate_identity_2026_10_10` in inventory. The peer pin was
checked before credentials were read or sent; only `id`, `name` and public
`certificate` fields were requested. No private key or download was retrieved.
The selected-object association is verified for this read; normal chain/name
trust, current VM attachment and earlier differing fingerprints remain open.
The authenticated alert drawer shows a deprecated-REST warning; no alert was
dismissed. The public-only request follows the documented
[certificate query projection](https://api.truenas.com/v25.10.0/api_methods_certificate.query.html)
and [authentication method](https://api.truenas.com/v25.10.0/api_methods_auth.login.html);
its successful live response verifies this limited contract on the installed
25.10.7 endpoint, without claiming compatibility for other methods.

Public recursive DNS observations are separately recorded with resolver,
query type and timestamp in inventory. They are not an authenticated Cloudflare
zone export, an internal IdM read-back or proof of external denied access.
No issuer account, credential, challenge record, certificate, resolver or VPN
was created by this preparation.

The [installed PVE capability read-back](pve-certificate-capability.md) confirms
native DNS-01/Cloudflare-token support and an active daily-update renewal path
on PVE 9.2.2. The observed timer activation falls outside the UniFi window,
but that window does not restrict R720 appliance work under the October 9
operator authorization. Native renewal ownership and actual acceptance still
need implementation; do not retime unrelated daily maintenance. No token,
issuance, configured renewal or certificate replacement was tested.

The October 9 installed TrueNAS 25.10.7 Cloudflare authenticator form exposes
separate API Token, API Key and Cloudflare Email inputs. The blank form was
closed without saving; no credential was entered. This resolves the visible
UI-field uncertainty only. Token-only backend validation, actual credential
scope, challenge cleanup, issuance and renewal remain untested. See
`truenas_acme_authenticator_capability_readback_2026_10_09` in inventory.
Earlier certificate fingerprint uncertainty and endpoint trust remain open.

The [installed iDRAC capability read](idrac-certificate-capability.md) confirms
strict-host-key direct SSH, firmware 2.65.65.65 and server certificate metadata
matching the earlier passive leaf's serial/validity. No fingerprint was returned;
this is corroboration only. Installed export help is retained, but OpenManage
SCP export, license/transfer behavior and independent rescue remain unverified.
No export, reset or certificate write was run.




## Vendor references and version limits

[Proxmox certificate management source](https://raw.githubusercontent.com/proxmox/pve-docs/master/certificate-management.adoc)
describes DNS-01, supported certificate operations, generated-file protections
and native ACME renewal. This is current upstream documentation; verify actual
installed PVE command help before building its maintenance entrypoint.

[TrueNAS 25.10 ACME authenticators](https://www.truenas.com/docs/scale/25.10/scaletutorials/credentials/certificates/addacmescale/)
describes native ACME/CSR setup, but its Cloudflare guidance refers both to a
global key and an API token. The installed 25.10.7 UI now confirms a separate API Token input; backend
validation and real token behavior still need verification rather than inferring
narrow credential compatibility from either the guide or the blank form.
[Certificate management](https://www.truenas.com/docs/scale/25.10/scaletutorials/credentials/certificates/certificatesscale/)
is the supported appliance import reference.

[Dell iDRAC7 certificate upload guidance](https://www.dell.com/support/manuals/en-ie/integrated-dell-remote-access-cntrllr-7-v1.50.50/idrac7ug1.50.50-v1/uploading-server-certificate?guid=guid-f6a3d86d-c451-4adb-974a-bfec20e31490&lang=en-us)
states that certificate upload resets iDRAC and documents Base64 X509/SHA-2.
That guide covers older firmware, so verify applicability to the installed
2.65.65.65 before preparing executable writes. No upload was attempted.

## October 10 management DNS acceptance

The current management A records are live: PVE `.190`, iDRAC `.80` and NAS
`.186`, each with TTL 300. Canonical saved-plan apply, exact API/state read-back,
direct gateway queries from the workstation and a strict no-change plan passed.
See `unifi_management_dns_apply_2026_10_10` in inventory. Certificate trust and
VPN/denied-source acceptance remain separate requirements.

On October 10 the installed TrueNAS Cloudflare schema was read directly through
the authenticated, peer-pinned API. It accepts an optional `api_token` and does
not require a global key or email at schema level. See
[installed TrueNAS capability](truenas-certificate-capability.md). This resolves
input-schema uncertainty only; native token challenges, TXT preservation,
issuance and renewal still need execution evidence.

The October 10 read-only Claude consult recommended native ownership because
renewal should not depend on an awake laptop and service keys can stay on their
appliances. Its claim that native keys need not travel is a design benefit,
not proof of actual key generation, custody or recovery. The installed
TrueNAS schema was subsequently verified directly. Neither recommendation nor
schema acceptance proves token challenge behavior.

PVE's current source hashes still match October 9. Supported `pvenode config
get` and account-list reads returned empty output, no custom proxy certificate
or plugins file was present, and the accepted interfaces hash is unchanged.
An initial `--output-format json` read was rejected; the supported plain read
succeeded. No appliance configuration changed. Staging order installs and
restarts the proxy, so prepare the exact prior-certificate rollback and adapt
bootstrap endpoint checks before executing it. Preserve the generated cluster
certificate and private key.

## iDRAC management boundary

The [VLAN 10 cutover sheet](idrac-vlan10-plan.md) records the October 13
live attachment, static-address design and independent PVE local-IPMI path.
Execute and accept that boundary before claiming Fedora denial or moving the
managed DNS record to `.11`. Local IPMI reads and installed setter help passed;
the cutover and configuration rollback remain unexercised.
