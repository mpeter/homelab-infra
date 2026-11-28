# Direct UniFi USB management migration

Implementation is pending. ADR 0018 records the operator-approved transport
choice; this preparation does not complete Task 7.6 or Group 7.

## Verified preparation, 2026-10-10

The operator confirms that the existing USB Ethernet cable terminates on UniFi,
bypassing Brocade. PVE reports `nic1`, MAC `3c:18:a0:44:1e:95`, Realtek
`0bda:8153`, driver `r8152`; its USB attachment is 480 Mb/s. The interface is
administratively down and has no management address. Physical termination is
operator evidence; the dated link acceptance below supplies carrier, switch-port
learning and gateway reachability evidence.

At 15:29:25 UTC the existing `homelab_audit` identity successfully read UniFi
through normal verified HTTPS. Fixed read-only routes were
`/proxy/network/api/s/default/rest/networkconf`, `stat/sta` and `rest/user`.
The configured-client route was checked against the pinned go-unifi SDK before
use; no provider resource refresh with creation fallback was invoked.
The private allowlisted receipt is `unifi-clients.json` in the task-owned
`usb-management-vifxvl6n` scratch directory, not a controller backup.

Default network ID `6608147212525308ab412e6e` has subnet `192.168.0.1/24`
and enabled DHCP range `.6`–`.254`, with a 86400-second lease. The active
bond MAC `00:0a:f7:14:8c:90` reports `.188` via UDM port 11. Both that MAC
and the USB MAC appear among 114 configured clients, but neither selected row
contains `fixed_ip` or `use_fixedip`. Missing fields are not affirmative lease
ownership. The USB MAC is absent from the 58 active clients; its historical
`last_ip: 192.168.0.188` does not establish a current lease or working path.
Offline static conflicts and authoritative current lease ownership remain open.

The exact candidate moves `.188/24` and gateway `.1` from `vmbr0` to `nic1`.
`vmbr0` remains an automatic manual-address bridge over the unchanged bond.
USB is not a bridge member. Baseline SHA256 is
`09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29`;
candidate SHA256 is
`c66ac17e6fda01494189050600adc0e8557187727a8ce3da2e2173410085358d`.
The read-only preflight and its 16 focused tests passed independent review,
Ruff and strict mypy. At 16:09:05 UTC, the frozen preflight passed on PVE with installed
`ifupdown2 3.3.0-1+pmx12`; a separate `ifquery` receipt confirms the exact
candidate parse. This is preparation, not apply or live-path admission.
A package simulation found `iputils-arping` available, but it is not installed.
The existing BusyBox 1.37.0 includes the standard `arping` applet. The bounded
probe will explicitly use that applet in zero-sender DAD mode against the
known occupied gateway; its documented reply exit status is 1, not normal
command success. This is gateway L2 evidence, never an address-free test.
No host network or UniFi configuration changed.

## Corrected candidate after the first cutover attempt

The October 10 attempt restored the original management connection after an
ARP output check failed. BusyBox 1.37.0 aliases the `-c` option bit with its
internal unicast flag: its broadcast counter reports zero while the sent count
records complete `sendto` writes. The corrected announcement adds `-b` to keep
broadcast transmission and retains the full output. This proves local frame
submission; remote reachability remains a separate acceptance gate.

The candidate now uses `disable-ipv6 yes` only on `nic1` to prevent the unexpected
router-advertisement address seen during that attempt. Strict SSH inspection of
the installed `ifupdown2 3.3.0-1+pmx12` address addon confirms support and scoped
sysctl behavior. Its read-only `ifquery -i /dev/stdin -a -o json` parsed candidate
SHA256 `13d80fef4640c7ffaa23c59b9910c8400db85425f7361439cb105f21eefcb6bf`
with that exact attribute. Runtime acceptance and rollback read-back are still
required. Preserve the failed stage and original receipt until a separately
verified baseline reconciliation permits archival and restaging.

## Current address decision

The operator explicitly released the requirement to retain `.188` after the
second reservation rejection. Use `192.168.0.190/24` for the USB candidate;
`.188` remains only the restored bridge address for rollback. Fresh complete
controller client, reservation and device reads found no `.190` match. A bounded
zero-sender ARP conflict probe on the existing bridge sent three probes and
received no replies. Neither observation alone guarantees an unused address.
Apply the exact USB `.190` reservation through the adopted OpenTofu client and
verify its read-back before the next cutover. The prior conditional cutover-first
sequence is historical and no longer applies. Preserve gateway `.1`, guest
addresses, bridge/bond configuration and the original rollback baseline.

## Admission and execution order

1. Stage the frozen candidate, read-only preflight and existing bond checker
   privately on PVE; run the installed-parser preflight. Reject changed baseline,
   pending/includes, guest configuration, interface identity or parser results.
2. Prepare a bounded, reversible link-only probe: raise `nic1` without adding
   addresses or routes, read carrier and prove gateway L2 reachability, then
   restore its prior administrative state. Use `link-probe.sh --check` before
   `--probe`; the probe uses the existing BusyBox applet and independent bounded
   restoration. Read the resulting
   UniFi client/port evidence and establish the native Default network profile.
3. Resolve `.188` lease/reservation ownership for the USB MAC using current
   controller evidence and supported desired state. The operator lifted the maintenance-window restriction for UniFi,
   R720 and Brocade for the October 10 weekend. Recovery and read-back gates
   still apply. Do not guess a
   temporary free address or treat historical client data as a reservation.
   The October 10 reservation attempt was rejected with
   `api.err.FixedIpAlreadyUsedByClient`. A subsequent cookie-authenticated
   v2 active-client read and legacy `stat/sta` show the bond MAC actively using
   `.188`; both bond and USB records have no fixed reservation. The earlier
   API-key `stat/sta` empty result did not establish absence of an active owner.
   If current full client/device reads still show only that same-host owner and
   DHCP conflict checking remains enabled, use a bounded transient cutover to
   move the existing static address before reservation. Re-plan and apply the
   exact USB reservation after the controller observes the USB MAC. Reservation
   and controller read-back must pass before disarming the rollback. If they
   cannot pass within the window, restore the original bridge state. Do not
   forget the active client, alter the DHCP pool, or substitute an unverified IP.
4. Prepare and verify the exact bounded apply/rollback mechanics and metadata-
   preserving baseline backup. Hold fresh authenticated iDRAC host serial;
   old detached console sessions are not rescue evidence. Rehearse the rollback
   timer before admission, then use the existing bounded reload convention.
5. Move the single management address/default route to USB. Verify installed
   configuration, exactly one main default via `nic1`, neighbor/forwarding using
   the USB MAC, workstation SSH and PVE access, gateway and required host/guest
   paths, both running guests, unchanged guest configurations and bond state.
   Refresh neighbor advertisement on the correct interface as required.
6. Disarm rollback only after acceptance; otherwise restore the exact baseline,
   verify management returns through `vmbr0` and retain failure evidence.
   Record boot/USB enumeration as unverified until an actual boot test occurs.
7. Rebase and revalidate later VLAN desired state and preflight against the new
   accepted management baseline before Task 7.6 activation. Preserve the dated
   Task 7.5 bond acceptance rather than overwriting its historical results.

## Concrete next action

The frozen PVE preflight and bounded USB link probe have passed. UniFi learned
the USB MAC on switch `f0:9f:c2:64:82:48`, port 5. The 16:26 UTC read
reports forwarding all, enabled, and no port overrides. It omits a native network
ID and does not prove every effective restriction; the gateway probe proves
reachability for that test. Prepare the exact existing-client reservation
adoption and bounded management cutover after verifying administrator access. Persistent cutover remains unadmitted until address ownership and
independent rescue gates pass. The October 10 weekend authorization permits
execution outside the previously specified maintenance window.

## Prepared post-cutover read-back

`verify.py` is a read-only host checker, not an apply command. Run it only
against an installed candidate with a fresh, retained successful preflight
receipt from the same admission. Receipt freshness and provenance are caller
responsibilities; this checker does not authenticate the receipt or enforce a
time-to-live. Stage its sibling `preflight.py` and the
unchanged `../bond/check-bond.py` in the expected layout; bind the source and
receipt hashes before execution. The isolated CLI is:

```sh
python3 -I host/pve/usb-management/verify.py --expected-preflight /private/preflight.json
```

It checks installed candidate/parser identity, USB hardware and standalone
link, the single management IPv4 address/default route, gateway neighbor,
preserved healthy bond and both running VMs. The guest configuration and PCI
mapping snapshot must match the retained preflight before and after collection.
Loopback remains expected and is excluded from the management singleton.

A passing result sets only `host_readback_passed`; cutover acceptance,
workstation access, guest forwarding, rescue, address ownership and boot
persistence remain false until their separate tests pass. This checker has
only been verified offline against hypothetical cutover fixtures. The combined
preflight/read-back suite passes 63 tests, including malformed snapshots, JSON
identity normalization, loopback, isolated CLI loading and stale bridge neighbors;
Ruff and strict scoped typing also pass. The live host is still at the original management baseline. Retain private receipts
without committing them. Run the focused fixture suite with:

```sh
python3 -m pytest -q host/pve/usb-management/test_preflight.py host/pve/usb-management/test_verify.py
```

## Diagnostic tool provenance

The installed BusyBox 1.37.0 help and the [official 1.37.0 source](https://busybox.net/downloads/busybox-1.37.0.tar.bz2) establish the explicit DAD sender/result convention. Ordinary BusyBox zero-source ARP can attempt source-address discovery; the probe therefore uses DAD intentionally against the gateway and verifies reply text as well as status. This does not test whether the management address is available.

## Live link acceptance, 2026-10-10

At 16:21 UTC, the frozen probe negotiated 1000 Mb/s full duplex, observed
carrier and received a zero-sender ARP reply from gateway `.1` at
`60:22:32:81:25:ae`. DAD status 1 and reply text were both verified. The probe
restored `nic1` DOWN without addresses and its original per-interface IPv6
setting. Separate readback found its timer/service absent and inactive, with
the default route still on `vmbr0`. The full preflight passed afterward; both
guests remained running and their configurations and PCI mapping unchanged.
The source uses a 60-second independent rollback with 35 seconds of minimum
reserve checked after the slow reads. This proves link/gateway reachability,
not management service access or sustained throughput. Dated inventory records
carry the exact transcript and source hashes.

## Prepared maintenance window

`usb-window.py` and `check-usb-window.py` implement a separate bounded window.
The reviewed inputs have been staged and their timer worker rehearsed on PVE;
no cutover has been armed or applied. Preparation does
not admit cutover or complete Group 7.

Prepare a reviewed, root-owned source directory containing `usb-window.py`,
`check-usb-window.py`, `preflight.py`, `verify.py`, the unchanged bond
`check-bond.py`, `interfaces` and `interfaces.baseline`. Run the source window
with `/usr/bin/python3 -I` as root on `pve`, using operation `stage`. It freezes
these seven inputs under `/var/lib/r720-usb-management-window`, binds their
hashes, guest snapshot and boot ID, and preserves the baseline's ownership,
mode, timestamps and extended attributes. Retain the private receipts.

Subsequent operations use the staged script:

```sh
/usr/bin/python3 -I /var/lib/r720-usb-management-window/usb-window.py OPERATION
```

Run `rehearse`, then inspect `status` for the independent five-second worker's
success. Rehearsal checks execution and baseline without replacing configuration
or reloading networking. Before `arm`, verify current USB termination,
authoritative `.188` address ownership and fresh authenticated independent
rescue. These are caller-owned admission facts, separate from host checks.

`arm` establishes a 300-second independent rollback; `apply` launches a detached
systemd worker. It checks deadline reserve after slow reads and before the
atomic configuration replacement, bounds `ifreload -a` to 45 seconds, and
performs host read-back against the retained preflight. After actual fresh
workstation SSH and trusted PVE access, gateway reachability, representative
guest forwarding and unchanged running-guest checks pass, use:

```sh
/usr/bin/python3 -I /var/lib/r720-usb-management-window/usb-window.py disarm --accept-external
```

The flag records the caller's acceptance; it does not collect or authenticate
external evidence. Disarm also requires fresh host verification and a valid
rollback deadline. Otherwise retain rollback or invoke `rollback`.

Rollback checks USB hardware and its address allowlist before configuration
replacement and checks again before residual cleanup. It restores only the exact
owned candidate to the metadata-preserving baseline. Verified USB normalization permits only residual `.188/24` and
link-local IPv6, removes only that owned IPv4 address, returns `nic1` DOWN,
and clears generated IPv6 through its per-interface setting before restoring
the retained setting. Baseline read-back requires no USB addresses and
management through `vmbr0`. Unknown addresses, hardware or configuration drift,
reload failure and incomplete read-back require reconciliation. Baseline bytes
alone never justify retrying an uncertain reload. No broad address flush or
global route repair is performed. Boot persistence awaits a real boot test.

The final offline window/helper/bond/VLAN suite passes 256 tests; Ruff lint and
format checks, strict scoped typing and strict OpenSpec validation pass. Focused
review confirmed rollback admission precedes replacement/reload. External
writers must remain quiescent: task locks serialize these workers, not manual
network changes, and later drift requires uncertain-state reconciliation.

## Live timer rehearsal, 2026-10-10

At 17:07 UTC, strict-host-key SSH read-back confirmed phase `rehearsed`, the
fixed five-second worker success and the retained current boot ID. Independent
postflight passed the full baseline preflight, exact original interfaces hash,
USB DOWN with no addresses, management default through `vmbr0` and unchanged
guest snapshot. Rehearsal, apply and rollback units were absent/inactive after
collection. No cutover timer was armed, no networking reload ran and no
management address moved. Dated inventory binds the private receipt hashes.
The private stage remains for continuation; revalidate admission before arm.

The reservation admission gate is prepared as
`tofu/unifi/check-plan.sh --usb-client-reservation`: exactly the adopted USB
client's explicit empty `fixed_ip` becomes `.188`, with network/WLAN unchanged
and every other writable client key/value preserved. Only the pinned provider's
Computed-only `hostname` and `last_ip` may be unknown. The gate accepts the
pinned OpenTofu 1.13.0 JSON format 1.2 omission of `complete`; an explicit false
value or an unsupported serializer without that field is rejected. This is
offline plan validation, not proof of
controller reservation, conflict freedom or current lease ownership.


## Accepted USB management path — October 10

The `.190` reservation passed exact plan admission, apply, whole-root no-change
and normal-TLS controller read-back before cutover. The reviewed candidate then
passed the independent timer rehearsal and actual host read-back. Strict SSH to
`.190` verified the existing node host key; HTTPS to `.190` verified the existing
`pve.localdomain` certificate identity, retained CA and exact leaf fingerprint.
This does not claim an IP SAN for `.190`. Both guests remained running with
unchanged configuration, Fedora gateway and management forwarding passed, and
the NAS TCP 443 endpoint remained reachable. No NAS certificate claim follows
from that TCP check. Explicit disarm passed and the fresh receipt is `disarmed`
with an inactive rollback timer. Management now uses standalone `nic1` at
`192.168.0.190/24`; the bond and `vmbr0` serve guest traffic. Boot persistence has
not been tested. See the dated accepted observation in `inventory/network.yaml`.
