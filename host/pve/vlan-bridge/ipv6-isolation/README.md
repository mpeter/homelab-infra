# PVE IPv6 isolation window

This successor candidate disables IPv6 on `vmbr0`, where Fedora VM 100
previously reached PVE SSH and HTTPS over the directly connected ULA. It keeps
the accepted VLAN-aware bridge, both bond members, guest ports, and USB
management at `10.72.10.10/24` via `10.72.10.1`. The scoped IPv6 disable on the
USB management interface remains in place. The standalone accepted
`host/pve/usb-management/interfaces.vlan10` is the byte-exact baseline.

| File | SHA-256 |
| --- | --- |
| `interfaces.baseline` | `f2d3a8b2497e57c460251a6c46df9151e2f03a3247a4316109030209e9c6781f` |
| `interfaces` | `b1f388009711d016900a60f01f5d94e68b2be3c7e61e9e4347d8b02d2cfea579` |

`check-ipv6-window.py` is read-only. Its before phase requires the exact
baseline, active USB management address and route, bridge VLAN filtering and
PVID, and the current vmbr0 ULA address and route. Its after phase requires the
exact candidate, IPv6 disabled on vmbr0, no IPv6 address or route there, and an
unchanged guest/PCI snapshot. It also confirms that USB management and guest
interfaces remain intact. `ipv6-window.py` binds these checks to a five-minute
systemd rollback timer and preserves the installed configuration metadata for
rollback.

## Live procedure

Run only on PVE as root, with a current encrypted host configuration backup and
a separately verified console available. Copy these five files into a new,
root-owned mode-0700 directory on PVE, verify their hashes against this source,
and run the command there. The staging helper rejects user-owned source paths.
Keep the original VLAN bridge helper and its stage untouched.

```sh
cd /root/r720-pve-ipv6-isolation-source
python3 -I ipv6-window.py stage
python3 -I /var/lib/r720-pve-ipv6-isolation/ipv6-window.py status
python3 -I /var/lib/r720-pve-ipv6-isolation/ipv6-window.py rehearse
python3 -I /var/lib/r720-pve-ipv6-isolation/ipv6-window.py arm
python3 -I /var/lib/r720-pve-ipv6-isolation/ipv6-window.py apply
```

During the five-minute window, verify administrator SSH and trusted HTTPS over
USB VLAN 10, then run the after checker from Fedora and confirm TCP 22/8006 are
denied while gateway, DNS, WAN HTTPS, and guest traffic controls still pass.
Only after those external checks pass, record their receipts and run:

```sh
python3 -I /var/lib/r720-pve-ipv6-isolation/ipv6-window.py disarm
```

If any check fails or is incomplete, use the held console and run `rollback`;
then verify the exact baseline and prior ULA state. Do not disarm based only on
the local checker. The test suite exercises the exact checker sources and
wrapper against disposable host evidence; it does not substitute for the live
window, current backup, console, administrator path, or guest-forwarding proof.
