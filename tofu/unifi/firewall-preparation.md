# Routed lab firewall preparation

The accepted [network plan](../../docs/networking-plan.md#access-boundaries)
requires default-deny between VLANs and narrowly named administrator and service
exceptions. The [network candidate](routed-networks.md) remains disabled until
that policy is ready. Creating routed networks alone does not establish it.

## Installed provider contract

The current verified `0.59.0+homelab.2` distribution schema supports
`unifi_firewall_zone` and `unifi_firewall_policy`. Its schema SHA-256 is
`82a96a15b69bea72c65a337b10a5812dacf44551b2f03459ca6fbc2081d0392b`.
The schema hash is unchanged from the historical `.1` verification. This is
source/schema evidence; policy-order and permitted/denied traffic tests remain
separate acceptance gates.

Policy endpoints require a zone ID and matching target. They support explicit
network IDs, IPs and destination ports. Policy action supports `ALLOW`, `BLOCK`
and `REJECT`; IP version and connection-state matching must be explicit in the
reviewed policy. `create_allow_respond` creates a separate return policy and is
unsupported for ICMP/ICMPv6, so its effects must be included in the plan and
read-back rather than treated as an invisible implementation detail.

The policy `index` is computed. The pinned provider documents that policies
append within the zone pair, and its supported API has no reorder operation.
Do not write an index into desired state or assume Terraform dependency order
proves effective firewall precedence. Before execution, inspect the actual
built-in and user policy order and establish how the controller places new
policies. If UI reordering is required, record that separate controller action
and verify the final order before attaching routed endpoints.

Choose one owner for zone membership: network `firewall_zone_id` or zone
`network_ids`. Do not configure both. Preserve household/default zone membership
and existing built-in policies. Dedicated lab zone design must be checked
against the installed controller's actual generated policies before adoption.

## Observed controller baseline

The read-only collection captured on 2026-10-10 at 23:25:39 UTC contained
six zones and 64 policies. All 64 policies were enabled and predefined; no
user policy was present. `Internal` contained the existing Default network.
Its Internal-to-Internal, Internal-to-External and Internal-to-Gateway pairs
included `Allow All Traffic` at index 2147483647. The External pair also had
`Block Invalid Traffic` at 30000; the Gateway pair had `Allow mDNS` at 30000.
This collection is preparation evidence, not a fresh apply admission or proof
of packet behavior. Lab networks attached to Internal would inherit these
broad permits unless explicit policy and effective ordering change that result.

The private receipt is `unifi-current-readback-20261010-2328/receipt.json`.
The complete policy collection SHA-256 is
`3aa64bd5ece5ab68ba512478e5526c4c7b4923fadb7cb2237cc035ca59ffb3d0`;
the zone collection SHA-256 is
`d2aefc04c25abea10e9201b57036de48b27cf275eeb7cb8d3ceaf19eb912a930`.
Before live application, refresh both collections and compare complete objects,
including generated policies and zone membership. Collection index alone does
not prove effective enforcement.

At 07:12 UTC on October 11, one saved-plan apply created the four empty lab
zones. Full read-only reconciliation subsequently verified ten zones and
140 policies: all 64 original policies were unchanged, and the 76 additions
matched the controller's native templates for the new zones. No network joined
a lab zone. Some generated policies permit all traffic, so the empty-zone step
does not establish segmentation. Current dated provenance is in
`inventory/network.yaml`; refresh the collections before a policy apply.

## Staged desired state

`firewall-zones.tf` declares four empty lab zones, disabled by default through
`enable_lab_firewall_zones=false`. It does not attach networks, create policies,
or change Default's Internal membership. Network-side `firewall_zone_id` will
own membership when policy acceptance permits attachment; zone `network_ids`
remains controller-observed rather than a second desired-state owner.

Create and read back empty zones first so the subsequent policy plan can use
known zone IDs. Inspect the generated policies and their effective order before
attaching routed networks. A combined zone/policy/network create plan leaves
security-critical references unknown and cannot prove enforcement.
`check-empty-zone-plan.sh` admits only four empty zone creates alongside the
six unchanged adopted resources, with segmentation disabled and no membership
expression. The saved plan and native apply passed this gate on October 11.
The apply wrapper's initial deep read-back rejected the API's null zone key
versus the provider's empty string; subsequent full reconciliation verified the
result without replaying the apply. Pipe a decoded saved plan to the appropriate
gate with the current expected
management-DNS input before any live application. The existing baseline and
DNS gates continue to reject zone creation.

For explicit return policies, use `create_allow_respond=false` and named reverse
policies matching `ESTABLISHED` and `RELATED`; account for each planned resource.
The provider's computed `index` and `matching_target_type` require narrow
computed-field handling and actual read-back. Action, protocol, state, zone,
address, port, and inversion values must be known and exact. Include the adopted
management DNS resources in the unchanged baseline. Gateway and VPN paths need
their own zone checks; the whole VPN pool is not an authorized-peer exception.

## Concrete next preparation

1. Read the current controller network, zone and policy collections, including
   complete built-in objects and effective ordering. Bind that baseline to the
   saved plan; import matching existing managed objects before changing them.
2. Prepare lab zone membership and explicit default-deny policy. Start with the
   accepted reserved admin workstation as a `/32` source; retain current VLAN 1
   management during transition. Do not interpret the whole WireGuard pool as
   named authorized peers.
3. Define administrator endpoint/port exceptions and household SMB access to
   `files01`. Add development/OpenShift service exceptions only for named,
   implemented destinations and required ports. Future IdM, AAP and OpenShift
   dependencies do not authorize broad access today. VLAN 50 stays L2-only;
   its PVE/NAS NFS boundary requires endpoint enforcement and tests.
4. Extend the saved-plan gate to the exact network/zone/policy changes, generated
   response-policy behavior and security-critical known values. Existing no-op
   and management-DNS gates cannot admit these resources.
5. Apply only after trunk qualification, current controller configuration/state
   custody and tested rescue. Read back policy order and test allowed and denied
   paths from real source clients before moving management to VLAN 10.

Named WireGuard peers, development clients and future service dependencies
remain inputs to discover when those paths are implemented. No VPN exception,
firewall boundary or segmentation acceptance is claimed by this document.
