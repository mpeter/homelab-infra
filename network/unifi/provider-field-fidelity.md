# UniFi field fidelity preflight — 2026-10-06

Current persistent adoption status and the remaining sequence are recorded in
[the patched-provider adoption plan](adoption-plan.md). The dated experiments
below retain their original scope and limitations.

The operator has selected the maintained patched community provider described
in [ADR 0016](../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md).
The dated results below do not establish persistent resource adoption.

Task 7.3's community 0.59.0 candidate can represent the fields below. This
comparison combines original read-only UI GETs made as `homelab_audit` with
pinned provider/SDK source inspection. It does not prove imported-resource
full adopted-resource no-change behavior or safe updates. No managed object was
persistently imported or changed.

Ten live field comparisons/presence checks passed: Default subnet, DHCP range,
lease, domain, guarding and conflict-check flags; WLAN attachment, SSID,
WPA2/CCMP, and required user-group presence. Allowlisted responses and hashes
are private under `inventory/local/unifi-api-2026-10-06/` as
`audit-network-fields.json`, `audit-wlan-fields.json`, and
`audit-field-comparison.json`. Headers, passwords, WLAN passphrases, and WAN
account fields were excluded.

| Observed API field | Provider resource field | Adoption consideration |
| --- | --- | --- |
| `ip_subnet` | network `subnet` | Preserve the gateway host address: observed `192.168.0.1/24`, while inventory's network is `192.168.0.0/24`. These describe the same subnet but are not interchangeable configuration values. |
| `dhcpd_enabled`, `dhcpd_start`, `dhcpd_stop` | network `dhcp_server.enabled/start/stop` | Enabled server with the observed range; import should populate the DHCP block. Verify the real plan. |
| `dhcpd_leasetime` | network `dhcp_server.leasetime` | API seconds map to a provider duration; observed 86400 seconds. Treat formatting separately from value changes. |
| `domain_name` | network `domain_name` | Existing value remains `localdomain`; target DNS is a later desired-state change. |
| `dhcpd_conflict_checking` | network `dhcp_server.conflict_checking` | Observed enabled. |
| `dhcpguard_enabled`, `dhcpd_ip_1..3` | network `dhcp_guarding.enabled/servers` | Observed enabled; first server slot contains the gateway address, while slots 2 and 3 are absent. Preserve the captured server; do not invent additional entries. Flattening filters blank slots and compacts the list. |
| `mdns_enabled`, `internet_access_enabled` | network `multicast_dns`, `internet_access` | Captured enabled flags; defaults and controller normalization require real plan review. |
| `firewall_zone_id` | network `firewall_zone_id` | Retain the current stable ID. Manage membership from the network or zone side, never both. |
| `networkconf_id` | WLAN `network_id` | Matches the existing Default network ID. |
| `security`, `wpa_mode`, `wpa_enc` | WLAN fields with the same names | Observed `wpapsk`, `wpa2`, `ccmp`; the provider maps all three, including explicit WPA mode. |
| `usergroup_id` | WLAN `user_group_id` | Required by the resource schema; current ID retained privately. |
| `ap_group_ids`, `wlan_bands` | WLAN fields with the same names | Current associations retained privately; set/list order is not object identity. |
| `mcastenhance_enabled` | WLAN `multicast_enhance` | Observed enabled. |
| `l2_isolation`, `hide_ssid`, `is_guest`, `pmf_mode` | WLAN fields with the same names | Captured existing flags; do not infer an effective traffic boundary from configuration alone. |

Network code includes preservation helpers for unmanaged DHCP blocks because
SDK empty-slot serialization can otherwise clear settings. WLAN source defaults
missing WPA mode/encryption to `wpa2`/`ccmp`; here those fields were present, so
no fallback is needed for the observed comparison. Reconcile every import plan
rather than hiding differences with ignored drift. WLAN secrets need protected
credential input and encrypted state/plan handling before adoption.

The provider distinguishes zone-based firewall resources from legacy rules:
`unifi_firewall_zone` and `unifi_firewall_policy` use v2 zone/policy endpoints;
legacy `unifi_firewall_rule`/groups use the older REST endpoints. The data-only
fixture successfully read Default plus Internal and External zones under the
audit identity with verified TLS, zero managed changes, and no persistent state.
Zone lookup lists all site zones and selects by name. This verifies the zone
read path, not policy field fidelity, packet behavior, or adopted no-change.

## Policy fields and controller ownership

A fresh scoped UI GET returned 64 enabled predefined policies and six zones.
The three External-to-Internal representatives matched the earlier Owner
capture exactly for the retained fields. Private evidence is
`audit-policy-fields.json`; no network write or packet-denial test occurred.

| Representative | Action | State mode | States |
| --- | --- | --- | --- |
| Block All Traffic | BLOCK | ALL | Empty |
| Allow Return Traffic | ALLOW | RESPOND_ONLY | RELATED, ESTABLISHED |
| Block Invalid Traffic | BLOCK | CUSTOM | INVALID |

All three use protocol `all`, IP version `BOTH`, and matching target `ANY` on
both sides. The provider maps action, protocol, version, state mode/list, and
source/destination zone IDs. Those traffic fields alone do not establish safe
resource adoption.

The SDK carries `predefined`, hidden, no-edit, and no-delete flags. The provider
does not map those ownership flags into its schema or preserve them on writes;
the SDK serializes `predefined` even when false. Update/Delete have no guard
against an imported predefined policy. Existing predefined rules therefore
remain observed controller-owned objects, outside proposed managed-resource
adoption. The retained capture does not prove server-side immutability, and no
write was attempted to discover it.

The fresh Internal-to-Internal capture also contains an enabled predefined
Allow All Traffic policy. Merely assigning multiple lab VLANs to Internal does
not establish the intended default-deny boundaries. Zone-pair baselines and
effective path tests are required before accepting that design.

The candidate exposes policy `index` as computed/read-only and has no supported
reorder operation. Its write conversion omits index; the source documents
append behavior on create/update. Rule ordering is a remaining implementation
gate for the intended VLAN boundaries, including exact zone-pair read-back and
allowed/denied packet tests. Do not substitute a syntactic no-change plan for
ordering or traffic acceptance, or silently move ordering ownership into manual
UI work.

Pinned source references:

- [Provider 0.59.0 network implementation](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/network_resource.go)
- [Provider 0.59.0 WLAN implementation](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/wlan_resource.go)
- [Firewall-zone data source](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/firewall_zone_data_source.go)
- [Provider firewall-policy implementation](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/firewall_policy_resource.go)
- [SDK policy metadata and serialization](https://github.com/ubiquiti-community/go-unifi/blob/c4ab115a9459151608ec85283b5e19c15223c410/unifi/firewall_policy.generated.go)
- [Pinned SDK zone GET](https://github.com/ubiquiti-community/go-unifi/blob/c4ab115a9459151608ec85283b5e19c15223c410/unifi/firewall_zone.generated.go)

At this initial fidelity checkpoint, provider selection, full resource fidelity,
persistent backend/key recovery, imports and no-change acceptance remained open.
Task 7.3 later passed for its selected scope; see the adoption plan above. See
[the acceptance gates](provider-compatibility.md#remaining-acceptance).

## Disposable Default import plan

At 14:18:52 EDT on 2026-10-06, the [import fixture](import-preflight/README.md)
passed isolated init/validation and a resource import/read plan under
`homelab_audit` with normal TLS validation. The plan proposed one import with
resource actions `no-op`, no changed fields, and no persistent state. Detailed
exit code 2 reflects the planned import; no import command or apply ran.

The first probe proposed an update only to `dhcp_server.leasetime` when supplied
as `86400s`. Reconciliation to the canonical Go representation `24h0m0s`
eliminated that difference without changing the observed 86400-second duration.
The source helper reads API seconds into a Go duration. No ignored-drift rule
was introduced. This evidence covers the existing Default network only.

Allowlisted results are private `default-import-plan-duration-diff.json` and
`default-import-plan.json` under `inventory/local/unifi-api-2026-10-06/`.
Fixture SHA-256 is
`fa0fefba98592bf39071d23bbcc01ab535aea13bdc0d314865dfb420e05f6d69`.
Full plan JSON was inspected in memory; the disposable encrypted plan and key
were removed. This does not satisfy real separate-state/key recovery, WLAN or
custom-policy adoption, or Group 7 acceptance.

## WLAN import/read: unresolved computed-field update

At 14:23:44 EDT on 2026-10-06, the [WLAN import fixture](wlan-import-preflight/README.md)
passed init/validation and read the existing WLAN under the audit identity with
normal TLS validation. Both unmanaged passphrase attributes remained null.
ImportState/Read use local identity parsing plus GET; no apply, persistent
import, state, or controller update occurred.

The plan proposed an import **and an update**. Known before/after field values
matched; the only unknown planned field was `bandsteering_mode`. Pinned source
declares this deprecated attribute Optional+Computed, without a state-preserving
plan modifier, while documenting that it is neither read nor written and always
reads null. Its unknown planned value remains an unresolved no-change gate.
Do not accept the update, configure a fictional value, or ignore drift to make
the plan pass. A provider fix or another verified compatible adoption path is
needed before WLAN acceptance. This observation does not prove safe WLAN writes
or credential ownership.

Private `wlan-import-plan.json` records resource actions, unknown field paths,
null-password assertion, and fixture SHA-256
`74a3d201c9d72b125b591cb9cce4e2994e95ae530faafb89c1d107824e6b6630`.
The full plan stayed in memory and temporary encrypted plan/key were removed.
The earlier `wlan-import-plan-first.json` lacks unknown-field diagnostics; it is
historical, not a no-change result.

## Isolated patch validation, separate from provider acceptance

The [prototype patch](provider-patches/README.md) adds only the standard
`UseStateForUnknown` modifier to the deprecated WLAN attribute. The regression
test uses the modifier attached to the real schema with a whole existing
resource state, null field/config, and unknown plan. It failed on the original
source and passed after the change; existing deprecated-field wire/flatten
tests also passed. The exact framework 1.19.0 source confirms null is a known
value copied by this modifier when resource state exists.

At 14:32:35 and 14:32:41 EDT, the isolated patched binary passed disposable WLAN
and Default import plans, each with one planned import and `no-op` actions.
WLAN unknown fields were empty and both password fields null. No apply,
persistent import/state, or shared provider override occurred. The patch applied
cleanly to the original pinned source and produced the reviewed source exactly.

This resolves the isolated experiment, not distribution acceptance: signed
registry 0.59.0 still exhibits the WLAN update. Provider ownership/release choice,
real state recovery, password management, and remaining object/traffic gates
stay open. Private allowlisted records are `wlan-patched-import-plan.json`,
`default-patched-import-plan.json`, and `wlan-provider-patch-rehearsal.json`.
