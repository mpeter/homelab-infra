# Fixed VLAN bridge activation window

Task 7.6 uses [vlan-bridge-window.py](vlan-bridge-window.py) for the exact
accepted USB management baseline and VLAN bridge candidate. It is a separate fixed copy
of the proven bond maintenance mechanics: the original bond helper, checker,
stage and unit names remain unchanged. Keep corrections to shared mechanics
consistent in both helpers when their behavior is changed later.

The only interface delta is VLAN awareness, PVID 1 and admitted VIDs
1/10/20/30/40/50. Management remains standalone on `nic1` at `192.168.0.190/24`,
with default route via `192.168.0.1` and scoped `disable-ipv6 yes`; `vmbr0`
remains a manual guest bridge. The helper does not configure
switch trunks, UniFi routing/firewalls, guest tags or management migration.

## Preparation and read-only rehearsal

Collect these five files in one root-owned, non-writable-by-others directory
on the PVE host, with private files and trusted ancestors:

| Flat staged filename | Versioned source |
| --- | --- |
| `vlan-bridge-window.py` | This directory |
| `check-vlan-bridge.py` | This directory |
| `check-bond.py` | Sibling `../bond/` directory |
| `interfaces` | This directory |
| `interfaces.baseline` | This directory; byte-identical to `../usb-management/interfaces` |

Check the transfer hashes before running the reviewed helper as root. Stage
only once; an existing stage is retained evidence, not a request to replace it.

```sh
python3 -I /root/<reviewed-directory>/vlan-bridge-window.py stage
python3 -I /var/lib/r720-vlan-bridge-window/vlan-bridge-window.py rehearse
python3 -I /var/lib/r720-vlan-bridge-window/vlan-bridge-window.py status
```

Stage captures the full guest/PCI identities, interface metadata, boot ID,
source hashes and an internally produced before receipt. Both checkers are
loaded from verified bytes in the flat stage; adjacent bytecode cannot replace
them. Rehearsal invokes the before check in a separate five-second systemd
timer worker. It must reach `rehearsed` with `rehearsal_passed: true`. This
preparation writes private maintenance files and transient systemd units only;
it does not arm rollback or reload networking.

The historical 2026-10-10 rehearsal stage used the old bond management baseline;
keep it as historical evidence. A later fresh stage for this USB `.190` baseline
and exact VLAN candidate passed the five-second read-only rehearsal on
2026-10-10 at 20:07 UTC. Its receipt recorded phase `rehearsed`,
`rehearsal_passed: true`, baseline SHA-256
`f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c`, and
candidate SHA-256
`2e0adf7db47cdd766f5617423491408de0f0807f1f0d687deae1c092acdd90e9`.
This records host preflight only: it did not verify the external gates below,
arm rollback or reload networking. The existing `arm` operation rechecks the
staged source hashes and boot ID, installed interface content/metadata, guest
snapshot, candidate parser/runtime state, bond and management route. Keep this
stage and its receipt; reconcile any failed check, and restage only if a bound
source or captured host input changed.

## Activation gates and sequence

Before `arm`, finish physical each-member cable disconnect/reconnect acceptance,
refresh the current encrypted native switch rescue, and hold verified privileged
independent PVE/Brocade consoles. Reconcile the switch transport and the coordinated
UniFi plan/window. The helper cannot discover or attest those external gates.
Recheck source/stage hashes, boot ID, interfaces and guests immediately before
activation. Any mismatch requires reconciliation rather than a forced retry.

Use the staged helper for each operation:

1. `arm` verifies the before state and establishes the separate five-minute
   `r720-vlan-bridge-rollback.timer`. It validates the exact monotonic deadline,
   linked service, interpreter, script and bounded worker settings.
2. `apply` starts the separate bounded apply worker. It atomically replaces only
   the owned baseline, preserving metadata, and bounds `ifreload -a` to 45 seconds.
   Observe the same worker/status after an observation timeout; do not restart it.
3. `verify` runs the after checker using the internally captured before receipt.
   Require kernel filtering 1/PVID 1, fixed configuration, bond/address/route/MTU,
   unchanged guests and repeat read-back. A failed or uncertain read leaves
   rollback armed.
4. Test fresh workstation management and representative guest/native traffic.
   Then run `disarm`, which repeats host checks, stops the timer and confirms it
   inactive. Do not automate disarm in a finally/cleanup block.

Keep per-port VID membership, actual tagged forwarding, firewall/source tests
and management migration in the [acceptance matrix](acceptance-matrix.md).
Passing this helper does not satisfy those tests or complete Task 7.6.

## Rollback and reconciliation

The timer or explicit `rollback` restores the fixed accepted USB management baseline only
when ownership, interface identity, metadata and guests still match. Unknown
configuration is never overwritten. The post-rollback before check must observe
kernel filtering 0/PVID 1, preserved USB management and the accepted bond. An
uncertain reload or failed read-back stays `rollback-uncertain`; use the held
console to reconcile it without a blind retry. Retain the stage and receipts.

The installed ifupdown2 bridge module defaults absent `bridge-vlan-aware` to
`no` and has a netlink update path that clears a changed cached filtering value.
That source observation assumes no overriding policy default and a known cache
value. It is not an actual rollback test; the runtime check remains mandatory.
The installed source hash/version are recorded in
`pve_vlan_bridge_rollback_source_2026_10_10` in inventory.
