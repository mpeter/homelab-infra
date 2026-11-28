# ADR 0018: Separate PVE management over direct UniFi USB Ethernet

Date: 2026-10-10

## Status

Accepted by the operator; implementation pending live acceptance.

## Context

PVE currently places `192.168.0.188/24` and its default gateway on `vmbr0`,
which carries guest traffic through a 10G/40G active-backup bond to Brocade.
Controlled each-member disconnect/reconnect acceptance passed in Task 7.5,
but switch/VLAN work still affects that management path. An existing Realtek
RTL8153 USB Ethernet adapter is detected as `nic1`, MAC `3c:18:a0:44:1e:95`,
with the `r8152` driver. The operator confirms its Ethernet connection goes
directly to UniFi, bypassing Brocade. Link and management acceptance remain
unverified. Its observed USB connection is 480 Mb/s; do not promise line-rate
Gigabit Ethernet throughput.

## Decision

Move PVE administration to the existing USB Ethernet adapter, keeping the
10G/40G bond and `vmbr0` for guest, NAS and later lab VLAN traffic. Keep iDRAC
as a separate console recovery path. Do not bridge USB into `vmbr0`: that
would reconnect the management path to the guest bridge and introduce an
additional physical path through the household network.

The initial candidate retains `.188/24` and gateway `.1`, moving both from
`vmbr0` to `nic1`. This preserves current client URLs but is not permission to
ignore DHCP ownership: `.188` lies inside the recorded Default DHCP pool.
Refresh configured reservation/lease evidence and resolve its MAC binding
before admitting persistent use. Do not invent a free test address, run two
copies of `.188`, or add a second main-table default route.

Use source-controlled host preflight, exact desired state, bounded reload and
independent rollback. Verify USB driver/cable/native network/L2 access first;
hold authenticated iDRAC host serial during cutover. Accept only after fresh
workstation access uses the USB MAC, host routes use `nic1`, and the bond and
guests retain their intended state. Reboot/USB enumeration and long-term
reliability require separate evidence; live access does not prove boot recovery.

The accepted VLAN 10 management target from ADR 0015 remains unchanged. Its
future USB port profile/address transition is a separate UniFi-window change.
OpenTofu still owns supported UniFi resources; `host/pve/` owns PVE networking.
Existing accepted bond evidence stays historical. Any staged VLAN-bridge helper
or checker assuming management on `vmbr0` must be rebased and revalidated after
migration; do not replay its old stage against a changed baseline.

## Alternatives considered

- Retain administration on the tested high-speed bond: it preserves current
  access but keeps host management in the switch/VLAN maintenance path.
- Add a second USB adapter immediately: it adds another path and address/route
  decision before the existing adapter is accepted; no purchase is needed to
  establish the requested independent path.
- Introduce a temporary same-subnet static/DHCP management address with policy
  routing: it requires additional address ownership and ARP/route cleanup.
  Prefer the bounded exact-address cutover after the independent rescue and
  ownership gates pass.

## Consequences

- Administration can survive Brocade maintenance independently of guest data
  forwarding; this still depends on the R720, USB hardware and household UniFi.
- Host-to-guest traffic may traverse UniFi/Brocade after the host address leaves
  the guest bridge. Verify the required host/guest paths, not just the WebUI.
- USB enumeration, disconnects and driver/power behavior become management
  dependencies. Retain tested iDRAC rescue and record boot testing honestly.
- No UniFi mutation occurs outside its 23:00–04:00 Eastern window, and no new
  persistence starts after 03:00. R720 preparation can proceed any hour.

## Related records

- [ADR 0015](0015-segment-the-lab-with-10-72-vlans.md) retains segmentation and
  addressing authority; this decision specifies PVE management transport.
- [USB management preparation](../../host/pve/usb-management/plan.md).


## Implementation observation — October 10, 2026

The operator subsequently released the proposed requirement to retain `.188`.
USB management was accepted at `192.168.0.190/24` after a verified reservation,
versioned cutover and guest/management read-back; `.188` remains the historical
rollback baseline. The direct-UniFi transport decision is unchanged. Current
evidence is recorded under `pve_usb_management_accepted_2026_10_10` in inventory.
Boot persistence and later management-VLAN/DNS acceptance remain separate gates.
