# ADR 0015: Segment the lab with `10.72` VLANs

Date: 2026-10-05

## Status

Accepted

## Context

The UDM currently serves one household network at `192.168.0.0/24`; the
existing WireGuard and Teleport pools are `192.168.4.0/24` and
`192.168.1.0/24`. The ICX snapshot shows VLAN 1 and legacy VLAN 132, while the
PVE switch-port identity and UDM uplink path still need live verification.
The current workstation routes do not use `10.72.0.0/16`; Podman uses
`10.88.0.0/16` and `10.89.0.0/24`.

## Decision

Keep VLAN 1 and its current DHCP behavior intact. Add routed VLANs 10, 20, 30,
and 40 using `10.72.<VLAN>.0/24`, with the UDM as the sole `.1` gateway. Use
VLAN 10 for management, 20 for development, 30 for OpenShift/disposable labs,
and 40 for shared services and household NAS shares. Use VLAN 50 at
`10.72.50.0/24` as a static, L2-only PVE-to-NAS storage path with no gateway,
DHCP, or internet route. Preserve legacy VLAN 132 without using it for the
R720. Deny inter-VLAN traffic by default and permit only the named service and
administrator paths in the network plan.

Keep device-side static management addresses in `.2–.99`, DHCP clients in
`.100–.199`, and `.200–.254` available for later growth. Reserve the current
operator workstation lease `192.168.0.183` on VLAN 1 after matching the lease
to the workstation; retain its MAC only in the private inventory. The initial
planned reservations are `sw-core01` `.2`, `pve01` `.10`, `idrac01` `.11`,
`nas01` `.12`, `idm01` `.40.2`, `aap01` `.40.3`, `files01` `.40.10`, `ocp01`
`.30.10`, `pve-storage01` `.50.10`, and `nas-storage01` `.50.11`.

## Alternatives considered

- Keep all lab services on VLAN 1: this avoids a transition but provides no
  boundary between household clients, management, workloads, and storage.
- Reuse adjacent `192.168` networks: the live VPN pools and household LAN
  already occupy `192.168.0.0/24`, `.1.0/24`, and `.4.0/24`, increasing overlap
  risk for routed clients.
- Route the new VLANs on the ICX: it has L3 capability installed, but current
  L3 forwarding has not been observed and ADR 0006 assigns network policy to
  UniFi. Splitting gateway/firewall ownership would add an untested policy
  boundary.

## Consequences

- The `10.72` block is distinct from the current home/VPN networks and the
  workstation's observed container routes; recheck all routes before applying
  and again before OpenShift provisioning.
- The NAS will need separate admin, client-share, and storage interfaces, with
  services bound to the intended interfaces.
- Adding the VLANs and moving management are separate changes. Preserve the
  current VLAN 1 path until the exact UDM and PVE uplinks, backups, and rescue
  path are verified.
- These are accepted target decisions only. No network settings, DNS records,
  or addresses changed as part of this ADR.

## Related decisions

- [ADR 0006](0006-split-network-management-between-aap-and-opentofu.md) keeps
  UniFi and Brocade under separate management owners.
- [ADR 0014](0014-use-lab-kcd-one-for-internal-dns.md) selects the internal
  domain and realm.
