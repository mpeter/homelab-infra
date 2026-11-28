# Management DNS capability assessment

Task 7.7 preparation, 2026-10-09. No DNS change is admitted or task acceptance
claimed. ADR 0017 was accepted on October 9 and supersedes ADR 0014 for management-name authority only. Installed behavior remains unverified.

## Evidence and limits

| Layer | Verified evidence | Remaining acceptance |
| --- | --- | --- |
| Controller read access | View-only account reads both DNS endpoints with normal TLS/hostname verification, HTTP 200 | Does not establish write permission or provider import fidelity |
| Static records | `/proxy/network/v2/api/site/default/static-dns` returns zero entries | No management record exists to import or exercise |
| Device-derived records | Separate `/static-dns/devices` returns one entry; policy table displays the household A record | Preserve this record and its owning client configuration |
| Actual gateway lookup | Workstation query to `192.168.0.1` returns the household A answer; three management names have no A answers | Planned management answers, VPN clients and denied paths remain untested |
| Documented forwarding | Ubiquiti documents Forward Domain in the DNS policy creation flow | Installed 10.6.106 form, wire schema and runtime precedence are not verified |
| Pinned provider | Clean source at `0b36e14d0f857571e53278a485d9714f71c12123` validates `record_type` against A, AAAA, CNAME, MX, TXT, SRV, PTR and NS | No Forward Domain type or separate forwarding resource is exposed |

Private receipts are in `inventory/local/unifi-dns-readback-2026-10-09/`;
public observations are dated in `inventory/network.yaml`. The controller
settings search did not identify conditional forwarding. That negative search
is inconclusive: the vendor locates the type inside DNS policy creation, and
creation was disabled for the audit account. Two record-detail interactions were
rejected by the stale-reference guard; it was not disabled or bypassed.

The pinned source's enum is a concrete limitation, stronger than a search for a
field named `forward_domain`. Do not encode an undocumented record type in a
provider configuration, remove its validator, or guess the controller wire
value. The existing WLAN patch does not add DNS support. Static-record and
client-derived hostname ownership must remain distinct.

## Next capability and implementation steps

1. Use accepted ADR 0017: UDM management DNS now, IdM service DNS later; verify installed controller fidelity before applying.
2. Inspect the installed controller's DNS policy type/form without saving,
   using an already authorized identity that can view that form. Capture only
   domain/type/target fields; do not export account/session material. The
   View-only identity remains the automation audit account.
3. Ground any forwarding API representation in installed schema or a real,
   authorized request/read-back. A vendor UI guide alone does not establish a
   supported public automation API or exact payload.
4. If forwarding is needed, add support through the UniFi OpenTofu owner and
   pinned provider process. Require serialization/import/read coverage and an
   adopted-resource no-change plan before live mutation. Do not substitute
   untracked gateway files, a boot script or a separate writable state owner.
5. Prepare exact management records using verified current addresses only after
   authority selection. Preserve the household record, DHCP suffix, unrelated
   public/mail DNS and network settings. Refresh recovery and baseline evidence
   before any admitted apply.
6. Prove actual internal A/AAAA behavior, normal certificate hostname/chain
   trust, LAN/VPN sources and denied paths. Existing household lookup success
   is not management acceptance. Provider validation is not runtime proof.
7. When IdM service DNS is eligible under Group 8's recovery gate, test forwarding
   reachability, loops and exact management-record precedence with IdM both up
   and unavailable before clients depend on it. Do not provision or rely on IdM
   just to perform this preparation; no second-site receiver exists.

Future forwarding acceptance does not establish current local-record fidelity.
This assessment does not close Group 7, reorder tasks or waive the independent
recovery gate. The management implementation plan and accepted scope still own
milestone acceptance.

## Fresh static-record preparation — October 10 UTC

Normal-TLS CLI/API readback at 00:09 UTC again returned zero static records and
one client-derived record. None of the client-derived names matches the three
management names. Six gateway queries returned `NOERROR` with empty A/AAAA
answers; this is not NXDOMAIN or a claim that the whole name is absent.
See `unifi_management_dns_preparation_2026_10_10` in inventory.

The [management record candidate](management-dns-preparation.md) now uses the
existing UniFi OpenTofu owner with an empty default map and an explicit example
for current addresses. The whole root passed isolated backend-disabled
validation against the retained patched provider, and existing plan-gate tests
pass. At 2026-10-10T00:19:57Z, a normal-TLS read-only plan using homelab_audit
and an isolated copy of the real encrypted state passed the exact DNS-create
gate: three A-record creates, existing network/WLAN no-ops, no imports or other
changes. Canonical and copied state remained byte-identical to their starting
contents after planning. No controller apply ran. See
`unifi_management_dns_plan_2026_10_10` in inventory. Actual created-record
read fidelity, gateway answers, certificates and source-specific acceptance
remain open; conditional forwarding is separate and unqualified.

## Sources

- [Ubiquiti: DNS records and local hostnames](https://help.ui.com/hc/en-us/articles/15179064940439-UniFi-DNS-Records-and-Local-Hostnames): lists Forward Domain and locates DNS policy creation in Network 9.3/9.4. The installed version is 10.6.106; inspect its actual form before claiming version-specific support.
- [Ubiquiti: content and domain filtering](https://help.ui.com/hc/en-us/articles/12568927589143-Content-and-Domain-Filtering-in-UniFi): documents forwarding a base domain, including subdomains, and warns that filtering can redirect local DNS traffic. Exact local-record precedence is not specified by this guide.
- [Pinned DNS provider resource](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/dns_record_resource.go): `Schema` constrains `record_type` with `stringvalidator.OneOf` to the eight types listed above. Clean pinned source was inspected locally on October 9.

## October 10 form-inspection attempt

A focused personal-Chrome attempt reached the direct UniFi OS sign-in form.
The installed DNS creation form was not inspected. Chrome-use requested an
explicit Bitwarden-login choice; no vault login or controller configuration
change was performed. Authenticated form access remains needed before making
new claims about installed forwarding fields or wire representation. Existing
read-only A-record planning evidence remains dated separately above.

The certificate implementation plan now reflects the October 9 scheduling
authorization: the UniFi window and 03:00 persistence cutoff apply to UniFi
writes; Brocade and R720 appliance work may run at any hour. This removes the
incorrect PVE-renewal scheduling blocker without claiming configured ACME,
issuance, renewal, endpoint trust or device recovery acceptance.
