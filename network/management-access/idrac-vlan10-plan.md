# iDRAC VLAN 10 isolation

## Result and scope

This run sheet prepares task 7.6 for an operator or agent with the authenticated
UniFi Owner session. Move only iDRAC MAC `d4:be:d9:f0:c6:81` from Default to
`lab-management` VLAN 10 at `10.72.10.11/24`, gateway `10.72.10.1`.
Use device-side static IPv4, as required by the accepted networking plan. Keep
the dedicated NIC, disabled VLAN tagging and disabled IPv6. UniFi owns the
switch native network; iDRAC owns its address. Firmware, certificates and PVE
host networking are outside this cutover.

Acceptance requires authenticated administration from `192.168.0.183` and
denied TCP 22/443 from Fedora guest `192.168.0.114`, with a successful gateway
positive control from that guest. Task 7.6 remains open for its other criteria.
Preparation is not permission to claim a completed migration.

## Execution status — October 13, 2026

The address and VLAN changes have been applied. Local PVE IPMI and authenticated
RACADM independently read `10.72.10.11/24`, gateway `10.72.10.1`, dedicated
NIC, VLAN tagging disabled and IPv6 disabled. UniFi read-back shows the matching
MAC on port 1 native VLAN 10. Admin `.183` authenticated; Fedora `.114` timed
out on TCP 22/443 while its gateway TCP 443 control connected; PVE `.10` SSH
remains reachable. The current issuance chain passed named TLS verification
against the normal workstation root store and matched the served leaf. The
controller omits intermediates, so clients without that supplied chain do not
trust the leaf. The existing DNS record was updated with the exact saved
OpenTofu plan: only `idrac01.lab.kcd.one` changed from `192.168.0.80` to
`10.72.10.11`; apply reported one change, zero additions and zero deletions.
`dig` through `10.72.10.1` and workstation resolution both return `.11`. Named
Redfish HTTPS returns 200 with peer verification enabled and the current
issuance chain. The iDRAC isolation slice is accepted. See the dated inventory
and OpenSpec evidence receipts.

## Observed baseline — October 13, 2026

Strict-host-key SSH through `oneroof-idrac` returned these installed settings:

| Setting | Observed value |
| --- | --- |
| Active NIC and link | Dedicated; 1 Gb/s, full duplex, link detected |
| MAC | `d4:be:d9:f0:c6:81` |
| Current DHCP address | `192.168.0.80/24`, gateway `192.168.0.1` |
| VLAN and IPv6 | Both disabled |
| Dormant static IPv4 | `192.168.4.81/24`, gateway `192.168.4.1`; retain for rollback |
| UniFi client attachment | Matching MAC, US24P250 port 1, Default, `192.168.0.80` |
| Port 1 baseline | Switching enabled; native Default; tagged Allow All; PoE+; automatic link negotiation; advanced Auto; no per-port override |
| VLAN 10 live subnet | `10.72.10.1/24`; DHCP `.100`–`.199`; `.11` outside pool; no client fixed/last-IP claim found |
| Live admin policies | Enabled `.183/32` to `.11/32` TCP 443/22 at indices 10001/10002, with return policies 10003/10004; deny index 10005 follows both admin allows |
| Separate host management | PVE `nic1` UP at `10.72.10.10/24`; authenticated SSH passed |

Read each RACADM command separately: the iDRAC command interpreter rejected a
shell-style compound command. The two successful reads were:

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes oneroof-idrac 'racadm getniccfg'
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes oneroof-idrac 'racadm get iDRAC.NIC'
```

PVE SSH uses its previously trusted host identity `192.168.0.188` via
`HostKeyAlias`, with credentials from the existing desktop keyring. A direct
strict SSH attempt to `.10` without that alias failed host-key lookup; do not
disable verification to work around it.

## Independent observation and recovery path

Authenticated PVE SSH reached `/dev/ipmi0`. Debian's `ipmitool` 1.8.19 was
extracted with its `libfreeipmi17` dependency into the private PVE directory
`/root/.cache/agent-scratch/idrac-vlan10-20261013`. Nothing was installed into
the appliance package database and no service was started. A first staging
attempt under `/run` failed because that filesystem is mounted noexec; the
owned files were moved to this executable location.

`ipmitool -I open channel info 1` identified a LAN channel, and `lan print 1`
returned the exact iDRAC MAC, DHCP source, current address, mask, gateway and
VLAN-disabled state. This proves an observation path independent of iDRAC's
network NIC. It does not prove a configuration rollback has been exercised. Installed local
`lan set` usage also confirmed the `ipaddr`, `netmask`, `defgw ipaddr` and
`ipsrc dhcp` syntax. Invoking usage without arguments exited 1 as expected
and made no write.
Retain only allowlisted network fields from reads: full LAN output also contains
security settings. Remove the temporary directory after accepted completion.

## Before the first live write

1. Capture port 1's current native network, tagged-network mode/list, enabled
   state, speed and PoE settings. Refresh the matching MAC attachment. Capture
   the management DNS record and stop on an ambiguous attachment or `.11`
   address conflict. `.11` must be outside the live DHCP allocation range.
2. Verify the installed admin allow policies precede Internal-to-Management
   deny. Source endpoints already appear in
   [firewall-policies.tf](../../tofu/unifi/firewall-policies.tf); source alone
   is not installed-policy acceptance. Retain a current encrypted UniFi backup
   and recoverable state. Keep the Owner session usable from the workstation.
3. Confirm independent PVE USB SSH and the local IPMI read still work. The installed help
   supports the rollback setters below; their live writes remain unexercised. Do not use iDRAC SOL as independent recovery: it depends
   on the NIC being moved. The documented PiKVM serial path recovers Brocade.
4. Prepare the existing managed DNS resource's single-record delta after
   endpoint acceptance. Do not import or create a DHCP reservation for a
   device-side static address, and do not apply unrelated OpenTofu drift.

## Bounded execution

Start one five-minute acceptance window at the first address write. The
installed RACADM help supports this single native command:

```sh
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes oneroof-idrac \
  'racadm setniccfg -s 10.72.10.11 255.255.255.0 10.72.10.1'
```

The old network connection may drop. Read the actual address through local
IPMI before issuing another write; a dropped SSH session is not proof of
failure. Once the new static address is confirmed, change only US24P250 port 1's
native network to `lab-management`, preserving its other captured settings.
Do not change uplinks or PVE ports. No DHCP renewal or BMC reset is required
by this static-address procedure.

The address, MAC, source matrix and BMC read-back above are complete. The
remaining action is to update only the existing managed iDRAC DNS resource
through its encrypted OpenTofu owner, retaining `.80` as the reviewed preimage.
Then query gateway DNS for `.11` and repeat named HTTPS through the accepted
client trust path. Do not change PVE or NAS DNS in this slice.

| Source | Destination | Expected result |
| --- | --- | --- |
| Admin `.183` | `.11` TCP 22 | Authenticate and read iDRAC NIC settings |
| Admin `.183` | `.11` TCP 443 | Trusted named HTTPS and authenticated read succeed |
| Fedora `.114` | `.11` TCP 22 and 443 | Both denied, with a passing source positive control |
| Fedora `.114` | Its gateway TCP 443 | Connect; confirms the denied source is functioning |
| Admin `.183` | PVE `.10` SSH/HTTPS | Existing management remains usable |

Retain controller/NIC read-back, expected/actual matrix, timestamps and cleanup
result outside Git where private. Close this acceptance slice only; task 7.6
has other outstanding criteria.

## Rollback and stop conditions

If address acceptance, authenticated administration, required denial or source
controls fail within the window, restore port 1's exact original profile through
UniFi and restore BMC networking through independent PVE local IPMI. The
candidate rollback sequence preserves the original dormant static values and
then restores DHCP; installed setter syntax has been checked:

```sh
stage=/root/.cache/agent-scratch/idrac-vlan10-20261013
export LD_LIBRARY_PATH="$stage/root/usr/lib/x86_64-linux-gnu"
ipmi="$stage/root/usr/bin/ipmitool"
"$ipmi" -I open lan set 1 ipaddr 192.168.4.81
"$ipmi" -I open lan set 1 netmask 255.255.255.0
"$ipmi" -I open lan set 1 defgw ipaddr 192.168.4.1
"$ipmi" -I open lan set 1 ipsrc dhcp
```

Read back network fields through local IPMI, discover the actual DHCP address
by matching MAC, reconnect using the trusted host identity and confirm both
active DHCP and dormant static settings through RACADM. Restore the prior DNS
value only if it matches the recovered address. Confirm PVE administration
stayed intact. Do not declare rollback complete from a controller save alone.
If a write is ambiguous, observe the installed state before retrying.

Stop before changing the address if independent PVE/IPMI or the Owner session
is unavailable. No address, port, DNS or BMC setting was changed during this
preparation. Local IPMI reads passed; migration and configuration rollback have
not yet been exercised.
