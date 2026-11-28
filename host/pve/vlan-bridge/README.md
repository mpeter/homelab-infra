# VLAN-aware bridge preparation — Task 7.6

The candidate [interfaces](interfaces) adds VLAN filtering to the accepted
`bond0`/`vmbr0` configuration. It retains native/PVID 1, the current management
address and gateway, both bond members, all other stanzas and guest settings.
It admits VLANs 1, 10, 20, 30, 40 and 50 at the bridge; it does not create a
routed network, tag a VM interface, move management or establish isolation.

The baseline is byte-identical to `../usb-management/interfaces` (SHA-256
`f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c`).
Management stays on standalone `nic1` at `192.168.0.190/24`, default route via
`192.168.0.1`, with scoped IPv6 disabled. `vmbr0` remains a manual guest bridge.
Historical October 9/10 parsing, preflight and rehearsal receipts used the old
bond management baseline and do not qualify this rebased candidate. Readiness
is frozen until a fresh live preflight and separately admitted stage/rehearsal.

## Read-only preflight and read-back

[check-vlan-bridge.py](check-vlan-bridge.py) checks the fixed before/after host
configuration and reuses the existing bond checker's guest/PCI snapshot. Its
`before` phase requires the installed accepted USB management baseline; `after` requires
the exact VLAN candidate and a saved successful before receipt with unchanged
full guest/PCI snapshot, including file and directory identities. Both phases parse the complete baseline and candidate
with installed ifupdown2, verify bond members, address, route and MTU, and check
actual kernel VLAN filtering/PVID. Both phases verify USB MAC, r8152/RTL8153 hardware, controller/device path and scoped IPv6 policy; after must retain the before device path. Guest runtime membership is fixed to `tap100i0`, `tap200i0` and `bond0` on
`vmbr0`, matching the active VM100/VM200 `net0` MAC, bridge and `firewall=0`
fields. Changed NIC/firewall topology and guest-prefix lookalikes fail closed.
Configuration, guests and runtime are checked
again before accepting the observation.

Run with the adjacent candidate and the sibling `bond/check-bond.py` dependency:

```sh
python3 -I check-vlan-bridge.py --phase before > before.json
# After a separately admitted bounded activation:
python3 -I check-vlan-bridge.py --phase after --before-receipt before.json > after.json
```

Keep receipts outside Git. `--candidate-hex` supports an exact candidate passed
through the existing strict-SSH read-only invocation; the API also supports
in-memory loading of the versioned dependency. This checker has no apply,
reload, installation or interface-repair operation. It does not test per-port
VID membership, tagged guest forwarding or switch/firewall acceptance. A
passed check alone does not admit activation or disable rollback.

## Apply sequence

1. Finish Task 7.5 physical member disconnect/reconnect acceptance. Refresh
   encrypted network rescue material against the newly saved switch baseline;
   retain the original recovery point separately. Hold independent PVE and
   Brocade serial recovery, and reconcile current configurations and guest tags.
2. Use the [switch transport desired state](../../../network/brocade/vlan-trunk.yaml),
   whose October 9 MAC read places the gateway direction on `1/3/1`; verify its
   exact far-end controller port and both R720 switch members. Prepare tagged VLAN
   10/20/30/40 transport while preserving native VLAN 1. VLAN 50 is an L2-only
   host/NAS storage path, not a routed UDM network; do not infer that it needs
   transport onto the household uplink from its presence in the bridge list.
3. Prepare/import the supported UniFi objects and exact firewall rule order.
   Run a no-change adoption plan before the desired change plan. The operator
   lifted network maintenance windows for the October 10 weekend; recovery and
   per-layer approval gates still apply.
4. Use the [separate fixed activation/rollback helper](apply-plan.md), anchored
   to the accepted USB management configuration. Fresh staging, timer rehearsal,
   actual activation and rollback acceptance remain open.
   The Task 7.5 helper keeps its original baseline/candidate hashes.
5. Apply and read back one layer at a time. Preserve current management until
   VLAN 10 access, guest paths and independent recovery are tested. Reconcile
   Linux bridge VLAN/PVID state, both switch members/uplink, routed networks
   and effective policy, then run the [acceptance matrix](acceptance-matrix.md).

Task 7.6 remains unchecked. Parsing and allowed bridge VIDs do not demonstrate
actual tagged forwarding, firewall behavior, management migration or recovery.
