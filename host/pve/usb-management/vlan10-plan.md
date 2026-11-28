# USB management VLAN 10 successor window

Preparation only. ADR 0018 keeps PVE management on standalone USB `nic1`
(Realtek RTL8153, MAC `3c:18:a0:44:1e:95`) directly connected to UniFi.
This successor changes only its address and default gateway. It retains
`disable-ipv6 yes`, the VLAN-aware `vmbr0`, and the guest bond. The current
primary-down, active-`nic5` state is permitted but must remain unchanged across
this window. No `vmbr0.10`, second management address, or policy routing is added.

| Artifact | SHA-256 |
| --- | --- |
| `interfaces.vlan10.baseline` | `2e0adf7db47cdd766f5617423491408de0f0807f1f0d687deae1c092acdd90e9` |
| `interfaces.vlan10` | `f2d3a8b2497e57c460251a6c46df9151e2f03a3247a4316109030209e9c6781f` |

The baseline is byte-identical to the accepted VLAN bridge source. The successor
has `nic1` at `10.72.10.10/24`, gateway `10.72.10.1`; rollback restores
`192.168.0.190/24`, gateway `192.168.0.1`, on USB **UP** with IPv6 disabled.
The historical initial USB configs/checker remain intact. `usb-window.py` opts
into USB-to-USB behavior only with the successor checker's `USB_TO_USB = True`.
It retains the existing 300-second rollback timer and 45-second reload budget.

## Assemble the reviewed source

Make a fresh private, root-owned source directory on PVE, outside any existing
stage. Transfer reviewed files there through the existing verified transport.
Use these destination names (do not edit installed interfaces):

| Source in repository | Destination name |
| --- | --- |
| `usb-management/usb-window.py` | `usb-window.py` |
| `usb-management/check-vlan10-window.py` | `check-usb-window.py` |
| `usb-management/preflight.py` | `preflight.py` |
| `usb-management/verify.py` | `verify.py` |
| `bond/check-bond.py` | `check-bond.py` |
| `usb-management/interfaces.vlan10` | `interfaces` |
| `usb-management/interfaces.vlan10.baseline` | `interfaces.baseline` |

These paths are relative to `host/pve/`. Legacy preflight supplies shared
read-only utilities; the successor checker performs its own baseline/parser,
USB, route, guest, bridge and bond checks. Its assembled `check-bond.py` is
included in the existing staged source hashes. Retain the previous completed
stage and receipts under a distinct archive path before using the fixed stage
path `/var/lib/r720-usb-management-window`; do not overwrite or replay them.
Do not run competing host/bond/VLAN windows.

## Paired execution and rollback

1. First create and read back `lab-management` VLAN 10 on UniFi. Complete the
   separately reviewed policy ordering that permits the administrator's actual
   path to PVE and the required guest paths. Capture current US24P250 switch
   `f0:9f:c2:64:82:48`, **port 5**, including its entire existing profile and
   tagged-network settings. Confirm the current native network before selecting rollback. Retain that exact
   UI rollback selection and current network backups. Confirm address ownership
   for `10.72.10.10`, target gateway `.1`, and the workstation's VLAN 10 route.
2. Hold the authenticated privileged iDRAC `ttyS0` console throughout the
   paired operation. Stage from the reviewed source directory with
   `python3 -I ./usb-window.py stage`. Thereafter use
   `python3 -I /var/lib/r720-usb-management-window/usb-window.py <operation>`.
   Run `rehearse`, wait for its successful worker receipt, then `arm` and
   confirm `status` reports the independent 300-second rollback deadline.
3. From UniFi UI, change only port 5's native network to `lab-management`,
   preserving the captured tagged/profile fields. Immediately run `apply`
   through the held iDRAC console; this launches the existing bounded worker.
   The old USB SSH connection may disappear when the native network changes.
   Do not use it to launch the host operation after the port change.
4. Run `verify` and inspect `status`. From the workstation, make fresh SSH and
   trusted HTTPS connections to `10.72.10.10`, verify the USB MAC, gateway,
   required guest reachability, and UniFi port native-network read-back.
   Run `disarm` only after both sides and external traffic pass. If the
   deadline cannot accommodate acceptance, roll back; do not extend/rearm it.
5. On any failure, use the independent console to run `rollback` (or let the
   armed timer restore PVE), and restore port 5's **exact captured profile** in
   UniFi UI, including the captured native network and prior tagged-network settings.
   Both restores are required: the PVE timer cannot restore the UniFi port.
   Inspect `status`, confirm PVE baseline bytes, USB UP at `.190`, sole default
   via `nic1` to `192.168.0.1`, IPv6 disabled, and fresh workstation SSH/HTTPS
   at `.190`; verify port-profile read-back and guest traffic before closing.
   An uncertain receipt requires console reconciliation; do not blindly retry
   an apply or clear retained evidence.

No UI operation or runtime staging/apply has been performed by this preparation.
The operator's October 10 weekend maintenance authorization, recorded in
`network/group-7-readiness.md`, supersedes ADR 0018's earlier overnight window
for this authorized operation.
Boot persistence and DNS acceptance remain separate checks.
