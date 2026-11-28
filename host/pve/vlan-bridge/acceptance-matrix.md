# Task 7.6 path acceptance

These tests derive from ADR 0015 and the networking plan. They are prospective;
no row has passed. Capture actual source address/interface, route, destination,
port/protocol, timestamp and result for each attempted connection. Use real
clients on the listed networks; a workstation route override or a spoofed source
does not establish source-network acceptance. Pair each denied test with a
permitted control to the same listening service so a stopped service is not
counted as a firewall denial.

| Actual source | Destination/path | Expected | Readiness |
| --- | --- | --- | --- |
| Verified reserved administrator laptop on VLAN 1 | PVE VLAN 10 management TCP 8006 and established SSH path | Permit | Bind current lease/MAC and migrated endpoint before execution |
| Named authorized WireGuard peer | VLAN 10 management endpoints | Permit | Peer identity and actual VPN-client access still needed |
| Another household client on VLAN 1 | Same listening VLAN 10 management service | Deny | Real non-admin client needed |
| Teleport client | Same VLAN 10 management service | Deny | Real Teleport client needed |
| Development client on VLAN 20 | VLAN 10 management service | Deny | VLAN/client not deployed |
| Lab client on VLAN 30 | VLAN 10 management service and household service | Deny | VLAN/client not deployed; choose live controls |
| Household client on VLAN 1 | `files01` VLAN 40 TCP 445 | Permit | NAS client-share interface/service not migrated |
| Household client on VLAN 1 | Other listening `files01` service | Deny unless separately authorized | Identify a real listening control; do not invent an open port |
| PVE storage endpoint `10.72.50.10` | NAS storage endpoint `10.72.50.11`, selected NFS export | Permit | Exact export/port and storage interfaces not configured |
| Either VLAN 50 endpoint | Internet or another routed VLAN | No routed path | Verify no gateway/DHCP/UDM routed network and endpoint routes |
| VLAN 20/30 client | Named required DNS/NTP/IdM/registry/application dependency | Permit exact selected service only | Service addresses/ports selected when those services exist; IdM remains recovery-gated |
| Named development client | OpenShift API/ingress | Permit exact selected service only | OpenShift is not deployed; release/topology/clients remain future inputs |
| Unapproved client/source | Same listening shared-service control | Deny | Verify effective rule order and actual denied source |

PVE management remains standalone on USB `nic1` at `192.168.0.190/24`
with gateway `192.168.0.1` and scoped IPv6 disabled. Verify that endpoint and
USB identity before and after each bridge/trunk layer change. Test native
VLAN 1 continuity after bridge/trunk changes, then management migration and
both-member guest continuity on the final topology. Record per-layer rollback results
against the correct pre-change baseline. DNS/certificate trust, VPN setup and
external WAN denial acceptance also belong to Task 7.7; reference their actual
results instead of substituting LAN-only probes.

Future services have no executable acceptance today. Preserve their named
requirements and add concrete controls when they are provisioned; do not claim
those boundaries are verified from a static rule list or an empty subnet.
