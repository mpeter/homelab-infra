# ADR 0014: Use `lab.kcd.one` for internal DNS

Date: 2026-10-05

## Status

Management-name authority superseded on 2026-10-09 by [ADR 0017](0017-propose-independent-management-dns.md). Its original zone/name rationale remains below.

Accepted

## Context

The operator selected `kcd.one` for the lab. The UDM currently supplies the
`localdomain` DHCP suffix, and the lab needs stable internal names for
management, IdM, AAP, NAS services, and OpenShift. The public zone also carries
unrelated household and mail records that must remain intact.

## Decision

Use `lab.kcd.one` as an internal split-DNS zone and `LAB.KCD.ONE` as the
planned IdM realm. IdM will be authoritative for that internal zone and forward
external queries. Keep the public zone free of lab host A/AAAA records; any
future certificate validation uses a narrowly scoped DNS-01 path under the
lab zone. Leave the current VLAN 1 `localdomain` DHCP suffix unchanged until
the managed network is applied and tested.

## Alternatives considered

- Keep `localdomain`: it matches current DHCP but does not provide the
  operator-selected domain or a usable public-CA certificate identity.
- Use `home.arpa`: it is purpose-built for home networks but cannot satisfy
  the requested `kcd.one` naming or public-CA DNS validation.
- Use `kcd.one` itself as the internal zone: this would shadow unrelated
  public records for clients using the internal resolver.

## Consequences

- Internal hostnames and certificates can use one stable lab subdomain.
- IdM becomes a dependency for lab DNS; a single IdM instance remains a
  single-host availability risk until redundancy is deliberately designed.
- No public DNS or mail changes are part of this decision. DNS automation and
  certificate issuance remain gated under task 7.7.

## Related decisions

- [ADR 0006](0006-split-network-management-between-aap-and-opentofu.md) assigns
  DNS/network ownership to UniFi and guest identity/DNS service ownership to
  the platform layer.
- [ADR 0015](0015-segment-the-lab-with-10-72-vlans.md) records the target VLAN
  and addressing plan.
