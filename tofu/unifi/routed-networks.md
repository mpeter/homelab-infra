# Lab network candidate

[`routed-networks.tf`](routed-networks.tf) prepares the network portion of
[ADR 0015](../../docs/decisions/0015-segment-the-lab-with-10-72-vlans.md).
`enable_lab_segmentation` defaults to `false`, so this file adds no resource
instances to the existing root until explicitly enabled. Keep it false for
adoption, management DNS, and all existing no-change checks. Disabling it after
adoption would propose deletions, which `prevent_destroy` rejects; it is not a
runtime rollback switch.

`enable_lab_management_boundary` stages only the VLAN 10 network from this
same design, with the existing lab zones and policies enabled and full
segmentation disabled. Routed networks declare their `firewall_zone_id` on the
network resource; zone resources must not also own membership. This source
supports staging but does not admit a live apply: inspect and admit the saved
plan, correct the effective policy order, and preserve the existing rescue path.
PVE management remains on direct USB Ethernet under ADR 0018; its address and
UniFi port-profile transition are a separate bounded cutover.

The candidate has fixed addresses and VLAN IDs rather than configurable routing
inputs. These names identify new desired objects; no existing network identity
or import is assumed.

| Resource address | Network name | VLAN | UDM gateway | DHCP pool |
| --- | --- | --- | --- | --- |
| `unifi_network.lab_routed["management"]` | `lab-management` | 10 | `10.72.10.1/24` | `10.72.10.100–10.72.10.199` |
| `unifi_network.lab_routed["development"]` | `lab-development` | 20 | `10.72.20.1/24` | `10.72.20.100–10.72.20.199` |
| `unifi_network.lab_routed["openshift"]` | `lab-openshift` | 30 | `10.72.30.1/24` | `10.72.30.100–10.72.30.199` |
| `unifi_network.lab_routed["services"]` | `lab-services` | 40 | `10.72.40.1/24` | `10.72.40.100–10.72.40.199` |
| `unifi_network.lab_storage[0]` | `lab-storage` | 50 | None | Disabled |

The routed networks select site `default`, `purpose = "corporate"`,
`gateway_type = "default"`, `third_party_gateway = false`, and manual settings.
The pinned provider's `subnet` field carries the gateway host address and prefix;
its VLAN field is `vlan`. The accepted address allocation reserves `.2–.99` for
static devices/services, `.100–.199` for DHCP, and `.200–.254` for later growth.
No device reservation or guest address is created here. Routed network sources
explicitly disable IPv6, router advertisements, multicast DNS and automatic
subnet scaling. Other controller-computed fields must be checked against the
selected operation and its live read-back; they do not complete the final
DNS, egress or isolation acceptance.

VLAN 50 selects `purpose = "vlan-only"` and `third_party_gateway = true`, omits
`subnet` and gateway settings, and explicitly disables DHCP and internet access.
The provider's third-party flag is its L2-only representation; it does not
authorize a third-party router. `10.72.50.0/24` belongs to the planned static
PVE/NAS endpoints, not a controller-managed gateway subnet. The absence of a
gateway and DHCP must be confirmed on the installed controller and endpoints.

## Management staging read-back on October 11, 2026

The controller created the management network with the intended VLAN, subnet
and DHCP range, but ignored its requested zone on create. The existing network
was moved in place through `PUT
/proxy/network/v2/api/site/default/firewall/zone/<management-zone-id>` with
`{"_id":"<management-zone-id>","name":"lab-management","network_ids":["<existing-network-id>"]}`.
Read-back confirmed that only this network moved: Default stayed in Internal,
and zone metadata was preserved. This was a correction of the failed create;
zone `network_ids` remains outside HCL ownership.

Effective multicast DNS is controlled by the controller's site selection. The
saved UI selection preserves discovery on Default and excludes management.
Independent API read-back at 21:56 UTC confirmed management `mdns_enabled =
false`, Default `mdns_enabled = true`, and the original 166 policies unchanged;
the controller-derived management Allow mDNS policy disappeared.
At 22:00 UTC, independent policy read-back confirmed the saved Internal-to-
management order: PVE SSH, iDRAC HTTPS, iDRAC SSH, NAS HTTPS and PVE HTTPS
at indices 10000–10004, followed by the owned deny at 10005 and the unchanged
native Block All Traffic rule. Only four owned indices changed; matches,
actions and all native policies were preserved. The private receipt is
`ui-policy-order-independent-readback.json` in the same operation directory.
`GET /proxy/network/api/s/default/get/setting/mdns` returns
`mode = "all"` (all services), `enabled_for = "some"`, and only Default in
`enabled_for_network_ids`. The provider preserves configured
`multicast_dns = false` in state even when the controller reports it enabled;
verify the controller network and site settings directly.

The retained SDK supports `PUT
/proxy/network/api/s/default/set/setting/mdns` for service settings (`mode`,
`predefined_services`, and `custom_services`). On this controller, a write
preserving those fields while selecting `enabled_for = "some"` and only
Default in `enabled_for_network_ids` returned success but left selection
unchanged. The UI saved its selection using `PUT
/proxy/network/v2/api/site/default/global/config/network` and `POST
/proxy/network/api/s/default/set/setting/mdns`; do not repeat the ineffective
legacy PUT to change VLAN scope. The exact
prior setting is retained privately in
`management-boundary-r3-20261011/pre-mdns-setting-rollback.json`; operation
failed-operation results are in `mdns-state-reconciliation-receipt.json` beside
it, and successful independent read-back is in
`ui-mdns-independent-readback.json`. Native state reconciliation and PVE
attachment remain separate pending operations. The existing native untaint,
encrypted refresh-only apply and normal no-change plan path can be reused
after admitting the exact management network/zone read-back and the four
accepted policy-index changes; do not replay the obsolete controller writes.

## Schema evidence and verification boundary

The field names, types, and enum descriptions were checked against the verified
historical `0.59.0+homelab.1` distribution's `fixture/schema.json`, whose manifest pins
upstream commit `0b36e14d0f857571e53278a485d9714f71c12123`. The current `.2` distribution has the same schema hash; the root now pins
its exact `.2` requirement and checksum lock. See the
[package provenance](README.md#provider-package-and-lock-provenance) and
[provider patch contract](../../network/unifi/provider-patches/README.md).
Backend-disabled initialization and validation in a disposable copy establish
source/schema compatibility only; they do not establish controller create/read
fidelity, routing, or policy behavior.

## Remaining admission and acceptance gates

This candidate cannot be applied through the existing no-change or management
DNS gate. The existing policy-preparation gate does not admit network attachment.
Before enabling the candidate for an authorized execution:

- Recheck network names, VLAN IDs and subnet overlap on the actual controller;
  import existing matching objects before managing them, then prove no-change
  adoption. Preserve Default, WLAN, USB client, VLAN 1 and legacy VLAN 132.
- Resolve installed firewall zone identities and policy order. Assign zone
  membership from exactly one owner; the provider warns that network
  `firewall_zone_id` and zone `network_ids` compete. Admit the complete default
  deny and named administrator/service exception policy with the network change.
- Resolve provider/controller defaults for DNS, routed internet access, IPv6,
  and the remaining optional fields in the exact reviewed plan. They are not
  accepted access policy merely because the provider computes values. No DNS,
  IPv6, multicast or routed egress policy is declared by this candidate.
- Bind a new fail-closed plan gate to the exact candidate and complete baseline,
  with explicit expected creates/imports and no unexplained changes, deletes,
  replacements, outputs or unknown security-critical values. An enable flag is
  not an execution admission control.
- Meet current backup, independent state recovery, controller identity, tested
  rescue and [change-control](../../docs/r720-change-control.md) gates. Coordinate
  with the versioned switch trunks and VLAN-aware PVE bridge before attaching
  tagged endpoints.
- Read back gateways, DHCP ranges, L2-only storage and policy order, and test
  allowed/denied traffic from the actual named sources. Source validation does
  not complete OpenSpec task 7.6.
