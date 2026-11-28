# Architecture Decision Records

ADRs record decisions with lasting coupling or recovery consequences. Accepted
records are historical: when a decision changes, add a new ADR and mark the old
record as superseded rather than rewriting its original reasoning.

## Recent decisions

- [0013: Select a second-site ZFS receiver](0013-select-a-second-site-zfs-backup-receiver.md)
- [0014: Use `lab.kcd.one` for internal DNS](0014-use-lab-kcd-one-for-internal-dns.md)
- [0015: Segment the lab with `10.72` VLANs](0015-segment-the-lab-with-10-72-vlans.md)
- [0016: Use the patched community UniFi provider with builtin exclusions](0016-propose-community-unifi-provider-with-builtin-exclusions.md)
- [0017: Keep management DNS independent of the R720](0017-propose-independent-management-dns.md)
- [0018: Separate PVE management over direct UniFi USB Ethernet](0018-separate-pve-management-over-usb-ethernet.md)
- [0019: Complete iDRAC certificate chains in managed clients](0019-complete-idrac-certificate-chains-in-managed-clients.md)
- [0020: VPN-compatible lab addressing](0020-propose-vpn-compatible-lab-addressing.md)
  (not adopted; the migration was cancelled on 2026-10-23 and ADR 0015 stands)
