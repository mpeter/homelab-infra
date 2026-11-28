# PVE active-backup bond candidate — task 7.5

`interfaces` is a prepared replacement for `/etc/network/interfaces`, not an
applied configuration. It inserts `bond0` in active-backup mode with `nic0`
preferred, `nic5` standby, and 100 ms link monitoring. Only `vmbr0`'s physical
member changes to `bond0`. Its address, gateway, STP, forwarding delay, remaining
NIC stanzas and include directive are preserved byte-for-byte. VLAN filtering
and task 7.6 segmentation are separate changes.

## One-time recovery of the inactive primary

After the October 10 unsaved switch exercise, primary `nic0` remained without
carrier while standby `nic5` carried management at 40G. The switch-only primary
disable/enable returned the exact saved/running baseline but did not restore
carrier. The operator reports no cable movement; cause remains unverified.

[`reset-primary-link.sh`](reset-primary-link.sh) prepares one host-side recovery
attempt. Its default `--check` requires the accepted interfaces hash, primary
already down, active 40G standby, and unchanged two-member active-backup bond.
With explicit `--execute`, it sends only `ip link set dev nic0 down` then `up`;
it does not reload the bridge or edit persisted configuration. Invoke over the
verified strict-host-key PVE connection with a durable intent and source hash,
then retain a fresh host bond/link read. A command failure is not permission to
repeat the reset: inspect actual state first. Exit success establishes command
completion and preserved configuration/standby, not restored primary carrier.
This recovery does not close controlled physical-failover acceptance in 7.5.

## Captured baseline and parser verification

Strict-host-key reads at 2026-10-09 19:10 UTC found no pending
`/etc/network/interfaces.new` and no included files. The source SHA-256 is
`f2693a086393766f52f6a088961f20d7c2b6fc686aa3f1ce02ae95456dddc78a`.
The candidate SHA-256 is
`09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29`.

The installed PVE `ifupdown2` package, `3.3.0-1+pmx12`, successfully parsed the
candidate through `ifquery -i /dev/stdin -a -o json` and returned the intended
bond and bridge attributes. Its dependency query returned
`vmbr0 -> bond0 -> nic0,nic5`. The candidate was supplied on stdin; no host
configuration file was replaced and no network reload ran. Source hash stayed
unchanged. Private raw files, live addresses/routes/link/VLAN observations,
command exits and parser output are retained in
`inventory/local/pve-bond-preparation-2026-10-09/`; dated provenance is in
`inventory/network.yaml`. Parsing establishes configuration structure only,
not link activation, failover, traffic continuity or a complete apply preflight.

A separate 19:13 UTC read found `nic0`, `nic5` and `vmbr0` all at MTU 1500.
`nic0` is a member of `vmbr0`; `nic5` has no master and is bound to `mlx4_core`
at `0000:48:00.0`. The two configured VMs (100 and 200), no configured
containers, and named PCI resource mappings were inspected. Neither direct
assignments nor mappings select `nic5`; `nas-hba` resolves to `0000:02:00.0`.
These checks must be refreshed before apply and do not establish switch MTU or
physical failover. See `pve_bond_ownership_readback_2026_10_09` in inventory.

A subsequent fixed read through the accepted Brocade SSH pin and pinned execution
environment reports both `1/2/2` and `1/2/6` UP with MTU 10200, accommodating
the observed host MTU 1500. VLAN 132 (`DEFAULT-DECKPIN`) has only `1/2/6`
untagged and `1/1/48` tagged. See
`brocade_bond_port_prerequisites_2026_10_09` in inventory. The intended reversible
switch delta is membership of `1/2/6` alone: VLAN 132 to VLAN 1 before bond
activation; inverse returns that port to VLAN 132 after host rollback. Preserve
VLAN 132, its name and tagged `1/1/48`, and every other VLAN/port setting. This
is a bounded desired-state delta, not a firmware-tested command list or a
completed switch change.

## Before the maintenance window

Refresh the source hash, included files, pending PVE config, addresses/routes,
bridge membership, NIC ownership and switch port state. Refuse drift from this
baseline rather than overwriting it. Current cable correlation places `nic5`
on Brocade `1/2/6`, untagged VLAN 132; primary `nic0` uses `1/2/2`, VLAN 1.
The reviewed switch delta must move only `1/2/6` to VLAN 1 before bond activation,
preserving VLAN 132 and its other members. Check guest passthrough assignments
and both ports' effective MTU again before admission; the observed MTUs
do not establish end-to-end traffic or failover acceptance.

Finish task 7.2's actual rescue exercise and prepare bounded host apply and
rollback under the operator's any-hour Brocade/R720 authorization and
[R720 change control](../../../docs/r720-change-control.md). This directory
now supplies the desired file, verified parser preview and fixed host maintenance
mechanics in `bond-window.py`. Preserve the exact source and included files outside the host
before any admitted apply. Rollback must restore those exact bytes via the
tested out-of-band path, reload using the installed tooling, and read back
management reachability. Do not use this candidate as permission to run a
reload or replace files now.

Task 7.5 closes only after live bond/address/route/bridge read-back and separate
each-member disconnect tests preserve management and guest traffic, followed
by cable restoration and link recovery. It remains unchecked.

## Executable read-only host candidate check

`check-bond.py` checks the fixed candidate against the exact captured host file,
absence of pending/included configuration, installed ifupdown2 version, primary
and standby link ownership, standby PCI device/driver, MTU, management address
and default route. It parses the candidate with the installed `ifquery` and
rechecks the source file and pending/includes afterward. Each command has a
15-second limit; a failed command or diagnostic fails the check. It never calls
`ifreload`, writes configuration, or brings up a link.

From this directory, using the existing accepted PVE SSH pin and authentication:

```bash
candidate_hex=$(od -An -v -tx1 interfaces | tr -d ' \n')
ssh -F /dev/null -T -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$PVE_KNOWN_HOSTS" -o GlobalKnownHostsFile=/dev/null \
  -o ConnectTimeout=8 root@192.168.0.188 \
  python3 -B - --candidate-hex "$candidate_hex" < check-bond.py
```

The script runs from stdin without installation on PVE. The hex argument contains
only the versioned candidate, whose hash is checked before any subprocess runs.
Use `python3 -m pytest -q host/pve/bond/test_check_bond.py` from the repository
root for its drift/error tests. Exit zero proves only this host candidate check;
the report keeps `apply_admitted: false` and lists the remaining guest-assignment,
switch, rescue, backup/apply/rollback and failover gates. These reads are a dated
snapshot and do not exclude concurrent changes or authorize a later apply.

At 20:50:54 UTC on October 9 the actual R720 check passed through strict host-key
SSH, with an empty stderr and exit zero. No configuration was written or network
reloaded. See `pve_bond_candidate_check_2026_10_09` in inventory. The 22 focused
tests and Python review passed; Task 7.5 remains open.


## Fresh guest PCI ownership check

The read-only check now validates the reviewed single-node guest baseline before
and after its command reads: node `pve`, VMs 100 and 200, no containers, VM 100
without PCI assignments, and VM 200 with only the exact `nas-hba` assignment.
It binds the complete PCI mapping file to the observed HBA mapping at
`0000:02:00.0`, excluding the standby NIC at `0000:48:00.0`. Unknown guest/node
membership, altered PCI fields, pending/snapshot PCI fields, custom QEMU `args`
or changed mapping bytes reject the check. Ordinary non-PCI VM fields may vary
at initial observation; any complete-file drift during the check rejects it.

Individual guest/mapping file symlinks are rejected, while the normal local
PVE guest-directory aliases are checked against the selected node. Complete-file
hashes, file/directory identities and directory membership are compared across
the check. This is a fixed reviewed baseline, not a general PCI configuration
validator or an atomic exclusion of concurrent writers. A future guest/mapping
change requires review of this baseline before reuse. Native mapping semantics
are documented in the [Proxmox PCI passthrough reference](https://github.com/proxmox/pve-docs/blob/master/qm-pci-passthrough.adoc).

Switch/cable/VLAN prerequisites, usable recovery, bounded host apply/rollback,
concurrent-change exclusion and physical failover acceptance still remain open.
The report continues to set `apply_admitted: false`.


At 21:13:01 UTC on October 9, this extended check passed on the actual R720
through strict host-key SSH with empty stderr and exit zero. Complete guest
files and mappings stayed unchanged across the host reads. The 64 focused
pytest cases, Ruff format/lint and scoped type checks pass. See
`pve_bond_guest_ownership_check_2026_10_09` in inventory. Earlier inventory
snapshots retain their original source hashes and limitations.


## Host recovery through iDRAC CLI — October 9

A fresh strict-host-key PVE SSH check at 22:12 UTC passed the exact candidate
and guest PCI exclusion checks again, with unchanged interfaces hash and no
host write. PiKVM remains reachable, but its local HID API reports both keyboard
and mouse offline and the USB controller says `not attached`. It is not accepted
as a working host-input recovery path at this snapshot.

The existing iDRAC path works: Serial-over-LAN is enabled at 115200, matching
PVE's kernel console and active `serial-getty@ttyS0`. A strict pinned SSH
`console com2` attachment reached PVE's login. Root authenticated and read
hostname `pve`, UID 0, `/dev/ttyS0`, and the exact original interfaces hash.
Root then logged out; native detach closed SSH with exit zero. No BIOS, iDRAC,
USB, guest or network setting was changed. The original raw stream and dated
proof are private; see `pve_bond_recovery_cli_readback_2026_10_09` in inventory.
Dell documents the [native SSH serial attachment](https://dl.dell.com/topicspdf/idrac7-8-lifecycle-controller-v2505050_users-guide_en-us.pdf).

This establishes current privileged access through the management controller.
A future bond apply must reauthenticate and hold that route, preserve exact
host source bytes off the host, provide bounded apply and independent rollback,
and verify management and guests after reload. A host rollback timer alone is
not proof of working serial recovery. No bond, VLAN or network reload occurred;
Task 7.5 remains open.


Installed `iDRAC.NIC` read-back reports `Selection=Dedicated` and
`Failover=None`; this controller path does not share either bond member.
The exact current host file is now versioned as `interfaces.baseline`, with the
same enforced source hash. A private byte-identical copy was retained outside
the R720 for this network change. This is host network rollback custody, not
workload backup or off-host restore acceptance. See the
[bounded apply plan](apply-plan.md) for the next implementation.


## Fixed maintenance implementation and actual timer rehearsal

`bond-window.py` now provides fixed root-private staging, a read-only rehearsal,
armed rollback, detached apply, host verification and disarm. Run it with
`python3 -I`; see [the apply plan](apply-plan.md) for ordered admission gates.
The 108 focused tests, Ruff lint/format, strict mypy and Python/security reviews
passed on the source recorded in `pve_bond_window_rehearsal_2026_10_09`.

At 22:28 UTC on October 9, the actual PVE five-second timer fired and completed
the baseline check. Its matching journal invocation and `JOB_RESULT=done`, the
`rehearsed` receipt, and unchanged interfaces hash were verified. The completed
transient service had unloaded by the later status read; default unit properties
were not used as completion evidence. Host stage and reviewed source are retained
for the next step. No rollback timer was armed, interfaces replaced or network
reloaded. The standby VLAN delta and actual host/failover acceptance remain open.

## Physical failover observation

[`observe-failover.py`](observe-failover.py) is a read-only installed-bond
observer for Task 7.5. Run it on the verified PVE host through strict-host-key
SSH as `python3 -I - <phase>`, supplying the reviewed script on stdin. Phases
are `baseline`, `standby-disconnected`, `primary-disconnected` and `recovered`.
It retains complete bond, link, address, route, carrier-counter, source-ping and
VM-status reads before checking the requested stage. Configuration bytes must
match the accepted interfaces hash before and after collection. A disconnected
member may report absent or stale speed; the connected member must retain its
accepted speed and carry management on the expected active slave.

Preserve stdout, stderr and the exit status even on rejection. Exit zero proves
only the captured stage checks, not a physical cable action or uninterrupted
handoff. Corroborate physical actions with the operator and repeat workstation
PVE/Fedora/TrueNAS reachability checks while each member is disconnected.
Follow the ordered [physical acceptance procedure](apply-plan.md#controlled-physical-acceptance-sequence)
and restore both cables between tests. The 24 focused tests, Ruff, format check,
strict mypy and independent Python review pass; live stage acceptance is separate.

## Controlled physical acceptance — October 10

Task 7.5 is complete. Operator-confirmed standby removal/reconnection and then
primary removal/reconnection passed all five accepted baseline/stage/recovery
snapshots. Independent replay verified raw/source hashes, exact configuration,
VM status, host source pings and workstation management/guest TCP. Actual
Fedora gateway/NAS probes passed with each member disconnected. Final recovery
restored preferred `nic0` at 10G and `nic5` at 40G; independent iDRAC serial
remained available during the test. The initial wrong-cable attempt is excluded.
See the October 10 physical disconnect/recovery records in inventory. This
proves current reachability through either bonded member, not uninterrupted
traffic, certificate trust, VLAN/firewall acceptance or Group 7 completion.
