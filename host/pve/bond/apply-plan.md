# Fixed bond apply and rollback — Task 7.5

The target is the existing R720 only: `nic0` preferred, `nic5` standby,
active-backup `bond0`, and existing `vmbr0` management address and gateway.
`interfaces` is desired state; `interfaces.baseline` is the exact rollback
source. Their hashes are enforced by `check-bond.py`. No other host or UniFi
network setting belongs to this change.

## Accepted recovery evidence

October 9 strict pinned iDRAC SSH reached the host's serial console, authenticated
root on `/dev/ttyS0`, and read the exact interfaces baseline. Installed controller
settings report a dedicated NIC with no failover. Root logout and native detach
completed with exit zero. Reestablish and hold that console before live apply.
PiKVM USB HID is currently offline; this plan uses the verified iDRAC route.

## Implemented host mechanics and remaining apply gates

[`bond-window.py`](bond-window.py) implements fixed host staging, read-only timer
rehearsal, arm, detached apply, verify, rollback, disarm and status. The script
requires isolated Python (`python3 -I`) as root on `pve`. It reuses the candidate
check and refuses stale boot, guest, file identity, source or timer state.
The following requirements describe its mechanics and external apply gates.

1. Reuse the existing candidate/guest exclusion check and installed parser.
   Refuse source, include, pending-file, guest, address, route or device drift.
   Refresh both switch ports, cable identity, VLAN membership and effective MTU.
2. Preserve exact baseline and candidate bytes in a private host maintenance
   directory and outside the host. Validate owner, modes and hashes. Retain
   only task-owned staging files and operation metadata; do not touch workload
   backup, OpenTofu state or unrelated recovery material.
3. Provide an independent on-host transient rollback timer with a five-minute
   deadline. Rehearse timer firing with a read-only baseline check, without
   replacing files or calling `ifreload`. This tests timer mechanics only.
4. Before apply, require the current source hash, staged hashes, held privileged
   console and armed rollback timer. Launch the bounded apply independently of
   the SSH connection. Serialize this task's apply/rollback paths, reject
   unrelated file drift, and preserve installed file metadata during atomic
   replacement. Do not assume the task lock excludes Proxmox or manual writers.
5. Rollback restores only the exact known candidate to the original file,
   reloads with installed tooling under a bounded deadline, and records actual
   status. Unknown file state must stop for console reconciliation rather than
   overwrite another change. A timeout is an uncertain result, not a retry.
6. Add post-apply checks for `/proc/net/bonding/bond0`, active-backup mode,
   preferred primary, slave/MII state, bridge membership, address, gateway and
   MTU. Verify fresh workstation management and representative guest traffic
   before disarming the timer. A timer is protection, not evidence of recovery.

Stage the four reviewed files (`bond-window.py`, `check-bond.py`, `interfaces`,
`interfaces.baseline`) in a new root-owned private directory under `/root`.
Source ancestors must also be root-owned and not group/other writable. Run:

```bash
python3 -I /root/<reviewed>/bond-window.py stage
python3 -I /var/lib/r720-bond-window/bond-window.py rehearse
# After the five-second timer fires:
python3 -I /var/lib/r720-bond-window/bond-window.py status
systemctl show r720-bond-rehearsal.service -p LoadState -p Result -p ExecMainStatus
journalctl --no-pager -u r720-bond-rehearsal.service -o json
```

Rehearsal must report `rehearsal_passed: true` with a successful actual service;
inspect its journal and unchanged host interfaces hash. A completed transient
unit can unload: `LoadState=not-found` makes its default result/status properties
insufficient evidence. Bind the journal worker and successful job completion to
the same invocation. Do not arm or apply as
part of this preparation. Retain stage receipts on uncertainty; staging refuses
an existing directory. Only internal workers in their matching systemd service
can record rehearsal or perform detached apply/rollback.

The five-minute rollback timer is checked against its actual monotonic deadline
and fixed service command and timeouts. Reload is limited to 45 seconds; the
detached apply service is limited to 180 seconds. This task's file lock does not
exclude Proxmox or manual writers: operational exclusion remains required.
File identity checks detect unrelated replacements but cannot close the final
check-to-rename race. Reboot discards transient timers; hold serial recovery.

## Ordered live change and acceptance

First move only Brocade `1/2/6` from VLAN 132 to VLAN 1 while host `nic5`
remains down. Preserve VLAN 132, its name, tagged `1/1/48` and every other
setting. Qualify exact firmware command forms, fresh configuration read-back
and inverse before applying that versioned switch delta; use the reviewed
Ansible ownership and a dedicated configuration identity. Do not use root
rescue as a routine description or VLAN writer.

The fixed [standby VLAN delta](../../../network/brocade/bond-standby-vlan.yaml)
now records actual October 9 firmware help for the forward and inverse forms.
Both help buffers were cancelled and the complete baseline stayed unchanged.
This does not verify default-VLAN membership, live serialization or inverse
execution; those remain admission and read-back checks for the switch step.

Then refresh host preflight, hold host serial recovery, arm rollback, apply the
candidate, and read back the resulting host and traffic. If host rollback is
needed, restore it before reverting the switch member to VLAN 132.

Finally test each physical member disconnection separately, standby first,
verify management and guest continuity, restore cables, and verify recovery.
A software link-down test must not be reported as physical disconnection
acceptance. Task 7.5 remains open until the complete live acceptance passes.


A fresh dedicated-audit read at 22:37 UTC on October 9 verified the complete
current VLAN membership tables: `1/2/6` remains the sole untagged VLAN 132
member, with tagged `1/1/48`, and is absent from VLAN 1. Primary `1/2/2` is
in VLAN 1. Before/after full configurations remained unchanged. See
`brocade_bond_vlan_membership_readback_2026_10_09` in inventory. After the
admitted switch change, compare both complete tables and prove only `1/2/6`
moved; unchanged non-target configuration alone is insufficient membership proof.

At 23:22 UTC on October 9, the actual standby-port change and restoration were verified through complete configuration and both VLAN tables. The inverse returned an additional normal acknowledgement, which stopped the automatic cycle's echo-only parser; separate fixed inspection and account cleanup then verified the original state. The transport now accepts that exact acknowledgement for inverse only. See `brocade_bond_vlan_actual_change_restore_2026_10_09` and the retained failed-cycle record in inventory. The standby is back in VLAN 132; a fresh admitted alignment is still required before host activation.


At 23:36 UTC on October 9, the fresh unsaved standby alignment and actual host
activation passed. `bond0` is active-backup with preferred/active `nic0` at 10G
and standby `nic5` up at 40G, MII polling 100ms. `vmbr0` retains MTU 1500,
`192.168.0.188/24` and gateway `192.168.0.1`. Both VMs remained running;
workstation PVE management and TrueNAS TCP/HTTP checks passed. The versioned
host window reached `disarmed`, and no rollback timer remains listed. See
`brocade_bond_vlan_alignment_2026_10_09` and `pve_bond_activation_2026_10_09`
in inventory. Switch startup still has the original baseline and the canonical
apply marker remains pending until verified persistence. Physical member
cable disconnect/recovery acceptance remains open; Task 7.5 is unchecked.


At 23:41 UTC, switch persistence passed under the original apply operation and
canonical lock. Both running and startup match the exact desired configuration;
complete VLAN tables remain correct, the temporary writer is absent, and the
accepted receipt was saved before the pending marker was cleared. See
`brocade_bond_vlan_persistence_2026_10_09`. The configured bond is now persistent;
physical member disconnect/reconnect acceptance remains outstanding.

## Controlled physical acceptance sequence

The October 10 06:00 UTC strict-SSH read confirms the installed bond still
prefers and uses `nic0`, both VMs are running, and the accepted interfaces
hash is unchanged. The guest agent currently reports Fedora at
`192.168.0.114/24`; workstation TCP reads reached Fedora SSH, PVE 8006,
TrueNAS 443 and PiKVM SSH. Refresh these observations immediately before tests.
See `pve_physical_failover_preparation_2026_10_10` in inventory.

Test one cable at a time, beginning with the inactive 40G standby (`nic5`,
Brocade `1/2/6`). Capture a healthy baseline, have the operator disconnect only
that member, and capture no standby carrier while `nic0` remains active at
10G. Check workstation management and both guest endpoints, then reconnect
and verify both links recover before proceeding. Next disconnect only the
primary 10G (`nic0`, Brocade `1/2/2`), leaving standby connected; require active
`nic5` at 40G, management and guest endpoint reachability. Reconnect primary
and require preferred-primary recovery, both accepted speeds and unchanged
configuration. Stop progression on failed checks and reconnect the disconnected
cable; do not disconnect the other member or improvise a reload.

Preserve raw stage observations, timestamps and operator confirmation of the
specific physical action. A stage snapshot cannot prove uninterrupted traffic
through the handoff, and TCP reachability does not establish certificate trust.
The observer must allow the intentionally disconnected member's absent speed,
while preserving strict health and speed checks for the connected member.
No software link-down, configuration write or persistence is part of this test.
