# ADR 0017: Keep management DNS independent of the R720

Date: 2026-10-09

## Status

Accepted by the operator on 2026-10-09. Supersedes ADR 0014's authority
assignment for management names only: UDM management DNS now, IdM service DNS
later. Revisit if the installed UniFi controller cannot satisfy local-record
and forwarding acceptance. Acceptance does not establish deployed DNS,
certificate trust, renewal or VPN access.

## Context

ADR 0014 makes IdM authoritative for `lab.kcd.one`, but IdM is provisioned in
task 8.1. Group 7 requires working DNS and trusted management certificates in
7.7 before its milestone can close. Group 8 explicitly forbids dependent
operations until deferred independent recovery is implemented and tested; no
second-site receiver exists. Moving IdM provisioning earlier does not remove
that gate. Management recovery also cannot require a guest on the failed R720.

The existing UDM and operator laptop/PiKVM management paths bypass the Brocade.
That observed topology does not establish tested outage independence. UniFi
network/DNS ownership already belongs to its separate OpenTofu root. Its
selected provider exposes a DNS-record resource, but installed controller
record precedence and forwarding behavior still require verification.

## Decision

Keep the accepted zone and management names. Serve exact local management-name
records from the UDM using the separate UniFi OpenTofu state: `udm01`,
`sw-core01`, `pve01`, `idrac01`, `nas01` and `ups01` under `lab.kcd.one`.
Use verified current addresses during transition; change to the accepted VLAN
10 addresses only after management migration acceptance. Keep current VLAN 1
DHCP suffix and household/public DNS intact. No public lab host A/AAAA records.

Introduce IdM service DNS later under its recovery gate. Before enabling any
forwarder, prove that exact management records keep resolving from UniFi when
IdM is unavailable, and that service-name forwarding has no loop or ambiguous
owner. Do not duplicate management records as independently writable IdM
records. If installed UniFi cannot prove this precedence, stop and revisit the
zone/forwarding design instead of inventing another subdomain or owner.

This decision does not by itself authorize DNS changes or relax certificate, backup,
rescue, VPN or allowed/denied access acceptance. Read-only OpenManage inventory
and configuration export may be prepared before the later AAP integration;
iDRAC writes still require that export and a tested independent rescue path.

## Alternatives considered

- Move IdM bootstrap into Group 7: matches ADR 0014's end state but still
  violates the dependent-operation recovery gate and ties host recovery to a
  guest on that host. Provisioning earlier does not satisfy recovery.
- Defer DNS acceptance until Group 8: leaves Group 7's stated DNS/certificate
  acceptance incomplete and still depends on the unavailable recovery path.
  It cannot be used to declare this milestone complete.
- Use workstation hosts entries: useful for a bounded diagnostic but not the
  required shared internal DNS or authorized VPN-client acceptance.

## Consequences

Management DNS can operate without an R720 guest. UniFi remains an availability
dependency and requires its own accepted backup, rescue and outage tests; this
is not a high-availability claim. IdM retains the intended service-DNS role
with explicit forwarding and ownership acceptance when it is introduced.
No extra hardware or paid service is selected. Certificate issuance and renewal
ownership remain separate implementation choices, not settled by this ADR.

## Related evidence

- [ADR 0014](0014-use-lab-kcd-one-for-internal-dns.md)
- [Networking plan](../networking-plan.md)
- [Implementation proposal](../../network/management-access/implementation-plan.md)
- [Group 8 recovery gate](../../openspec/changes/build-r720-homelab/tasks.md)
- [Platform dependency requirement](../../openspec/changes/build-r720-homelab/specs/red-hat-platform/spec.md)
