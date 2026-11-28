# ADR 0016: Use the patched community UniFi provider with builtin exclusions

Date: 2026-10-06

## Status

Accepted by the operator on 2026-10-06 for provider selection and maintaining
the pinned local patch. Resource adoption and Task 7.3 acceptance remain
unverified.

## Context

Group 7 needs one versioned owner for supported UniFi resources on the observed
UDM SE, Network 10.6.106. Community 0.59.0 and BadgerOps Integration API 0.3.1
passed isolated schema checks on OpenTofu 1.13.0. Community's Default-network
and Internal/External-zone data reads also passed with verified TLS and the
scoped local audit identity. Existing network/WLAN fields have source mappings,
and disposable Default/WLAN import-only plans passed with zero updates using
the isolated patch. Persistent imports and adopted-resource no-change plans
have not been demonstrated.

Current firewall evidence includes 64 enabled predefined policies. Community
maps traffic-match fields, but not predefined/edit/delete ownership flags.
Policy order is computed-only; the candidate has no supported reorder operation.
These are adoption and effective-policy constraints, not permission to give
manual edits ownership of the intended boundaries.

## Decision

Use `registry.opentofu.org/ubiquiti-community/unifi` based on upstream 0.59.0,
commit `0b36e14d0f857571e53278a485d9714f71c12123`, with the versioned
[WLAN null-plan patch](../../network/unifi/provider-patches/README.md).
The operator chose to maintain this pinned patch rather than wait for an
upstream release. It adds the standard `UseStateForUnknown` modifier only to
deprecated `bandsteering_mode`; it changes no API conversion or wire behavior.
Use a project-scoped local provider distribution with source, patch, toolchain,
regression results, and binary/checksum provenance. Do not silently substitute
the signed unpatched registry artifact or install a global development override.

Use it for supported networks, WLANs, custom zones, and user-defined zone
policies. Keep one UniFi root/state separate from Proxmox and use the dedicated
audit identity for preparation reads. Provider selection does not complete
resource adoption/read or the no-change evidence required by Task 7.3.

Observe existing predefined policies as controller-owned baseline, excluding
them from managed-resource adoption. Preserve current WAN/VPN behavior and
household LAN while adopting supported objects. Document unsupported fields
and normalization rather than suppressing unexplained drift. Manage zone
membership from exactly one resource side.

Keep ordering and zone membership explicit in the implementation preflight.
The observed Internal-to-Internal baseline includes an enabled predefined
Allow All Traffic policy; assigning all routed lab VLANs to Internal cannot
establish ADR 0015's inter-VLAN default-deny requirement. Prepare distinct
policy boundaries, inspect each resulting zone-pair baseline, and verify named
allows and denied paths. Do not assume newly created zone pairs default to deny
or assume source comments prove live ordering behavior.

## Alternatives not selected at this checkpoint

- BadgerOps Integration API alone: schema installation passed, but no scoped
  key compatibility is proven. Audit UI access to Integrations is prohibited;
  that does not establish the permissions of an Owner-created key. Keep this
  candidate available if its scoped-key and field/order behavior are verified.
- Two UniFi providers: this adds credential/state and overlapping membership
  ownership without demonstrated additional coverage for the required objects.
  It does not resolve ordering by itself.
- Manage predefined policies as ordinary resources: the candidate does not
  preserve their ownership metadata on writes and has no predefined-policy
  Update/Delete guard. Server-side immutability has not been demonstrated.

## Implementation gates and revisit conditions

Before resource adoption, verify resource import/read fidelity and reviewed
no-change plans with protected state/plan handling. Real persistent UniFi state
also needs its distinct backend, persistent key custody, locking, and recovery
copy gates. The operator selected personal Google Drive for independent copies
and explicitly accepted storing the network-backup recovery key beside its
ciphertexts. UniFi state needs its own key and an actual state-recovery test;
network configuration recovery does not establish state recovery. Disposable
local encryption/recovery and lock tests are preparation evidence only.

Network writes require Task 7.2's configuration backups and rescue path, a
scoped write identity, and reviewed apply/verify/rollback. Revisit the provider
choice if desired zone-pair policy ordering cannot be represented and verified
without an unmanaged manual step, or if import plans expose unsupported drift.
Provider success never replaces Task 7.6's permitted/denied packet tests.

Revisit the patch when an upstream release resolves the imported-null plan.
Require the same regression, schema/field review, and disposable no-change
import plans before replacing the local distribution. Keep the current binary
and lock/checksum evidence until the replacement is verified.

## Evidence

- [Compatibility results](../../network/unifi/provider-compatibility.md)
- [Field fidelity and ownership limits](../../network/unifi/provider-field-fidelity.md)
- [Accepted VLAN boundaries](0015-segment-the-lab-with-10-72-vlans.md)
- [Separate control-plane ownership](0006-split-network-management-between-aap-and-opentofu.md)
