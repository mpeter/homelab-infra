# October 16 authorized R8 attempt

The operator authorized one immediate unsaved R8 cycle, overriding the earlier
00:00–05:00 window. That attempt failed. No qualification retry is authorized
by that one-attempt instruction. Tasks 7.2, 7.6 and 7.7 remain unchecked.

## Proven sequence

Fresh 15:17 UTC source-bound admission passed with primary `1/2/2` Down and
PVE active `nic5`; the current native recovery backup matched startup baseline
`01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`.
Pending operation `e8a53069b33dc67f75a5e8002804eb4769eba01c6acb23e9fbe2ad2bf59cb4a8`
was created at 15:19:25 UTC. There are 29 immutable phase rows, ending at
command 14 intent. Raw root output shows `no tagged ethernet 1/2/2` acknowledged
at the VLAN30 prompt. The following audit records show primary Up/Listen/10G,
then Up/Forward/10G. Exact configuration replay matches that command's expected
post-state; startup is unchanged. The operational validator rejects those
captures because it requires the primary link Down.

Automatic recovery opened a new root EXEC session but dispatched no inverse:
its initial exact-state observation uses the same primary-down guard before
writing the first recovery row. No original recovery rows exist. The terminal
records only exception type `Rejected`; the detailed exception chain is
reproduced from raw captures and source, rather than directly logged.

Independent 15:25 readback found the recognized primary membership removals,
unchanged startup, primary Up/10G and PVE active `nic0`. USB management and both
VMs remained reachable. The physical cause of the carrier change is unproven.

## Bounded inverse recovery

A separately reviewed attempt-specific adapter retains all original phase and
pending bytes, checks the current state against the exact inverse path, and
checks complete configuration, all six VLAN tables, actual tag/PVID and active
standby/uplink state before and after every command. It cannot save, qualify,
clear pending or replay forward commands.

The first inverse restored VLAN10, then its Up-only restoration guard stopped
when the primary returned Down. Six recovery rows and raw acknowledgement are
retained. A second independently reviewed adapter accepts exact primary
Up/Forward/10G or Down/None for restoration only, carries the prior chain forward,
and recomputes only the remaining inverse from fresh state. Qualification still
requires its original primary-down admission; no passing qualification is inferred.

Restoration outcome: **exact baseline restored**, with pending custody retained.
The final recovery receipt is at 15:35:20 UTC. A separate pinned-EE audit at
15:35:55 UTC independently matches full running/startup baseline `01b4a646…`,
all six VLAN tables and tag/PVID. Primary is again Down; standby is
Up/Forward/40G and uplink Up/Forward/10G. Both original and restoration hash
chains verify, and pending bytes/identity are unchanged. No save or
qualification pass is claimed. Independent 15:36 UTC checks pass: PVE active `nic5`, USB management/default
route healthy, VMs100/200 running, Fedora direct DNS NOERROR, gateway TCP443
and external HTTPS200 with normal TLS verification. No held-state guest
qualification was obtained.

## Smallest follow-up

After verified restoration, repair the production recovery carrier contract
without relaxing qualification or configuration/VLAN checks. Regress both
Down→Up after last-tag removal and Up→Down during inverse; retain safe forward
and recovery exception causes. Reassess the now-observed primary-link behavior
before proposing another qualification attempt. Reconcile retained failed-operation
custody as restored and unqualified, without minting acceptance or deleting raw evidence. A passing component test alone
will not close the live held-and-restored guest-proof gap.

Private receipts: `inventory/local/m7-r8-authorized-now-2026-10-16/`.
