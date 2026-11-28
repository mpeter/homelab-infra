# Network maintenance recovery exercise — Task 7.2

## Current status — October 14, 2026

The October 10 any-hour-weekend authorization has expired. This document is
preparation only; it does not authorize a current live restore, device write or
downtime window. Request fresh action authority only after the exact source,
scope, separate pre-window rescue point, recovery route, rollback and
post-restore checks are ready. The October 14 full-scope UniFi backup below is
the selected exercise source; it is not the separate pre-window rescue point.

October 10 authorization update: the operator permits Brocade, R720 and UniFi
changes at any hour this weekend. This supersedes the earlier 23:00–04:00 Eastern
schedule. Current backups, bounded execution, usable access and complete live
read-back remain required. Record actual execution times and a recovery deadline;
no additional scheduling approval was needed during that authorization window.


October 9 execution replan: follow the outcome order in
[Group 7 readiness](../group-7-readiness.md#execution-plan--operator-replan-october-9).
Use the existing installed tools and a versioned operator-run procedure for the
bounded device exercise. The custom LAN runtime/controller described below is
an optional automation prototype; its unfinished integration is not a task
acceptance requirement. Keep its public admission closed. Preserve the actual
backup, target identity, rescue, maintenance-window and post-restore checks.
Offline material can be checked in a network-isolated local process; practical
console independence is exercised during the actual switch reboot. A separate
UDM recovery route and restore scope are still required.

The [Brocade run sheet](brocade-recovery-run-sheet.md) records the exact
historical/rescue points and phase-specific comparisons for the switch exercise.
Its open prerequisites are not satisfied by this preparation document.

Prepared 2026-10-06 for review. **Documentation only; no restore, reboot,
configuration write, cable move, or downtime exercise is authorized by this
plan.** There is no spare switch or controller. Restoring the production
devices requires an approved maintenance window and can interrupt household
and lab connectivity. Successful file recovery cannot make that exercise
non-disruptive.

## Evidence and remaining acceptance

The dated records in [network inventory](../../inventory/network.yaml) and the
[backup preparation README](README.md) establish actual running/startup capture,
fresh Local UniFi backup creation, encrypted personal Drive custody, downloaded
ciphertext hashes, and decryption with the downloaded recovery key without
GNOME Keyring. Personal Drive access protects both ciphertext and the explicitly
authorized unencrypted key. These tests do not prove recovery after Drive
account loss, vendor payload completeness, or restoration to either device.

| Target | Recorded baseline | Exercise boundary |
| --- | --- | --- |
| Brocade | ICX6610-48P; FastIron `08.0.30uT7f3`; boot monitor `10.1.00T7f5`; prompt `headwater>` | Restore startup file and boot it on the same switch/image, then compare complete running/startup state and forwarding |
| UniFi | UDM SE; firmware `6.0.12`; Network `10.6.106` (October 14 observation); current app versions and health must be re-read before execution | Same-console Local System Config file restore, with recorded application/settings scope and read-back |
| R720 path | `nic0` is sole physical member of `vmbr0`; learned path is Brocade `1/2/2`, Up/10G/PVID 1 | Preserve this configuration; test reachability after switch recovery |
| Candidate second link | `nic5`, Mellanox `0000:48:00.0`, port 0; DAC/40G reported, admin DOWN, no master | Switch termination/carrier unverified; provides no accepted fallback |

The October 14 exercise source is `unifi-post-cutover-20261014.unifi`, 481,824
bytes, SHA-256
`8c87b710098df57c5c5afe8f8d5ea8c1cdbcf8dd4bfcd3692fb6594c8ec37c47`. The
visible backup-manager row is `Oct 14, 02:39` in America/New_York and its scope
icons are People, Network, Protect, InnerSpace and UniFi OS Settings. Its
AES-256 OpenPGP ciphertext and independently downloaded Drive recovery key
round-tripped exactly through the owner-only personal Drive folder. See
`unifi_post_cutover_full_scope_backup_custody_2026_10_14` in
`inventory/network.yaml`. This current full-scope exercise point supersedes the
older October 6 size discrepancy below as the chosen source; that discrepancy
remains historical evidence for the October 6 file only. The `.unifi` payload
remains opaque: preserve the exact downloaded file, do not append metadata,
unpack it speculatively, convert it to `.unf`, or treat it as OpenTofu state.

Ubiquiti's current [System Config backup guidance](https://help.ui.com/hc/en-us/articles/360008976393-Backups-and-Migration-in-UniFi)
states that System Config backups include OS, application and device
configurations. It describes restore from the Console's Backups page, upload of
the local backup, and `Restore All Applications and Settings` as the default
scope. The visible October 14 scope titles are consistent with that full-system
scope. The vendor guide does not establish this file's release-specific
compatibility or prove that the restore parser accepts it; the target's actual
preview and selected scope must still be checked before confirmation.

The Ubiquiti guide was rechecked on October 14, 2026: it confirms the default
full restore and selective app/settings option, but does not explain Safe Mode.
At 07:31 UTC, the authenticated personal Chrome session visibly showed
`Safe Mode Active` on the UDM SE dashboard (Network 10.6.106, UniFi OS 6.0.12).
The restore dialog was not visually present; extracted hidden-page text is not
evidence that it was open. The banner's meaning and effect on backup restoration
remain unknown; do not infer that it is a restore option or safety guarantee.
Before final confirmation, capture the visible restore dialog and exact selected
scope. Proceed only if the behavior of any visible Safe Mode control or warning
is established from release-matched vendor guidance; otherwise stop before
confirming the restore. See
`unifi_safe_mode_dashboard_readback_2026_10_14` in the inventory.

Ubiquiti lists the UDM SE as supporting [Recovery Mode](https://help.ui.com/hc/en-us/articles/360043360253-UniFi-Recovery-Mode)
and documents direct Port 1 access at `http://192.168.1.30` with a client
statically addressed in `192.168.1.0/24`. Entering that mode requires power-off
and reset-button intervention; it is a last-resort firmware recovery interface,
not a tested configuration rollback or a substitute for a separately reachable
normal management path. Do not invoke it for this exercise without a distinct
recovery plan and action authority.

## Admission checklist — required before approval to execute

- Operator is available with powered laptop, local privileged credentials and
  time for rescue. The laptop may remain at the desk. Use the existing PiKVM
  serial adapter when its access route bypasses the device under maintenance;
  retain physical cable/console intervention as a separately identified fallback.
  Record actual window, affected users, start/end time, rescue deadline and
  maximum tolerated outage. The October 8 **23:00–04:00 America/New_York**
  restriction was superseded by the October 10 weekend authorization, but both
  are expired as of October 14. Record the exercise date, affected users, start
  time and a bounded recovery deadline in the private run sheet. Reserve time
  for recovery; a duration estimate does not guarantee how long the device will
  be unavailable.
- Freeze automation and concurrent configuration changes for the window. Record
  fresh versions, health, topology and configuration baseline; refresh encrypted
  off-host backups if the October 6 points no longer match current state. Retain
  both the chosen exercise point and the fresh pre-window rescue point.
- Complete the offline kit below and prove retrieval, decryption, member hashes,
  local credentials and access with Wi-Fi/VPN disconnected on the operator
  laptop. This does not require disconnecting infrastructure or changing it.
- Resolve the switch file-transfer/rescue path and UniFi compatibility/scope
  facts below. Attach exact vendor pages, observed help/prompt behavior, private
  addresses/port mapping and bounded rescue commands to the private run sheet.
- Review the concrete command/file/scope list and separately authorize **one**
  device exercise. Do not combine it with VLAN adoption, bonding, firmware
  upgrades, PoE repair, gateway replacement or a provider apply.

### Rescue independence is specific to the device being changed

For the **Brocade exercise**, an existing PiKVM serial connection over a UDM/AP
or other switching path that bypasses the Brocade is a candidate rescue route.
The UDM need not be unavailable in this separate switch-only exercise. Moving
the laptop to the switch is not required. On 2026-10-07 the operator confirmed
that both laptop and PiKVM network paths bypass the Brocade; this is operator
reported topology. A subsequent normal-TLS audit client/device read corroborated
PiKVM on Switch 24 PoE 250W port 2, laptop on Flex Mini port 3, Flex Mini
uplink to the 24-port switch port 12, and that switch uplink to UDM SE port 8.
Neither reported path includes Brocade. Strict pinned-host-key SSH reached
PiKVM and its 9600-baud FTDI device; an existing detached screen owns serial.
A later remote serial read established `headwater>` and identified ICX6610,
firmware `08.0.30uT7f3`. PoE diagnostics interleaved with output; this is not a
clean configuration capture. Correctly handling `enable` as **username, then
password** verified `headwater#` using `root` and its existing keyring credential.
A privileged `show ip ssh config` read passed; it did not establish the exact
SSH fingerprint. `exit` restored `headwater>` and preserved the existing session.
The earlier separate-enable-password diagnosis was incorrect: its failed input
sequence did not establish credential rejection. See
`brocade_local_enable_authentication_verified_2026_10_07` in inventory. These
checks are not an outage-independence or restore test.
See `brocade_rescue_route_topology_2026_10_07` in network inventory.

Before switch writes, record the PiKVM and laptop access path through each
intermediate device, verify the serial adapter and 9600-baud switch prompt,
privileged control and a clean read command. Verify actual framing/flow settings.
Demonstrate that console access remains available while the Brocade network
path is excluded in a separately reviewed bounded test; do not improvise a
production unplug test. Also establish the configuration-transfer path and
recovery bootstrap below. Direct laptop serial remains an optional fallback,
not a mandatory topology. An empty laptop `/dev/serial/by-id` does not reject
this remote serial route.

For the **UDM exercise**, a route through the UDM is not independent rescue.
Identify a separate reachable PiKVM/direct management path and recovery access
for that device before its exercise. Neither the operator's Brocade bypass
confirmation nor a switch-only console test closes the UDM recovery gate.

The existing PoE reset messages can corrupt serial captures. Keep serial for
control and rescue, and use the established complete capture/parser path for
comparison when available. If interleaving prevents reliable command/prompt
interpretation, stop before any write; suppressing diagnostics is not part of
this exercise.

## Offline kit on the operator laptop

Prepare a private disk-backed directory outside Git, such as
`~/.cache/agent-scratch/network-maintenance-<window>/`, mode `0700`; files mode
`0600`. Keep plaintext only for the window, on the operator laptop, and remove
task-owned plaintext/key copies afterward. Preserve encrypted recovery points
and non-secret evidence. No R720 VM, LAN share, Drive connection, AAP job or
running switch is permitted to be the only source of a required file.

Stage these named October 6 artifacts, or a newer explicitly selected manifest
with its own immutable hashes. Copy the private manifests and downloaded-key
verification receipts as well. The current ciphertext copies are under ignored
`inventory/local/google-drive-network-2026-10-06/`.

| Ciphertext file | Bytes | SHA-256 |
| --- | ---: | --- |
| `brocade-config-20261006T213212Z.tar.gz.gpg` | 1,247 | `9a6a40adb9900384ff4d32cd3d7324342446f5adeb72332be21b0df71210d20f` |
| `unifi-local-20261006-1740.tar.gz.gpg` | 464,955 | `145e9ebda00b191d40847542fa5dd0b318798da17c06b029efdf1378f27b3288` |

Recover the key from the owner-only personal Drive folder before the outage;
its export filename/folder/file IDs are in private custody receipts. Do not
record its value in this run sheet, shell arguments, terminal history or logs.
Use a private key file/passphrase file descriptor and isolated GPG home; require
successful integrity-checked decryption before promoting any output. Reject and
remove partial plaintext on failure. Inspect archive member paths before
extraction, and extract each archive into a separate directory.

The Brocade archive must recover exactly
`brocade-running-2026-10-06.cfg`, `brocade-startup-2026-10-06.cfg` and
`manifest.json`. Both configuration member hashes are
`bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101`.
The UniFi archive must recover `unifi-local-20261006-1740.unifi` and its
`manifest.json`; the vendor file must be 463,216 bytes with SHA-256
`5c7bc7067218903c652f8c082ff74d5343c380faf87564057dc83ae3cc761886`.
Bind the private run sheet to the source snapshot
`2026-10-06T21:40:48.919Z` and selected target identity.

The October 6 Brocade point predates the now-persistent audit identity. For a
future exercise, explicitly select its intended historical target separately
from the current rescue point. The current rescue candidate is
`brocade-config-20261009T050805Z.tar.gpg`, 20,561 bytes, SHA-256
`a8342616e37278995d7790a49bd62fba63c757e6efb1c14c342e67977dc35bfe`.
The retained Drive-readback copy is under
`inventory/local/brocade-audit-identity-2026-10-08/`; its ciphertext hash was
rechecked October 9. The dated `final-drive-operational-recovery.json` receipt
records independent key download and successful decryption to current full
running/startup hash
`97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b`.
That hash also matches the later complete 07:12 UTC switch read. Do not apply
the October 6 member layout to this newer artifact; use its own manifest and
reviewed artifact helper. The current ciphertext recheck is not a new
decryption, disconnected-laptop kit test or device restore. Refresh the rescue
point if a future pre-window live read differs.

Also stage the reviewed run sheet, offline vendor restoration/recovery pages,
serial software and tested settings, required TFTP software, local Owner/enable
credentials and MFA recovery access, current addressing/port/cable map, expected
object inventory, and acceptance checklist. Stage any vendor-approved UDM SE
firmware needed for a separately approved emergency recovery, with product,
version, source and hash recorded; none is verified as staged by this plan.
Do not depend on downloading packages or documentation during an outage.

## Exercise A — switch configuration restore

### Restore transport and rescue gate

The release-matched FastIron Administration Guide documents startup import from
TFTP and reload activation. Its indexed page 93 supports the command preview
below. The publisher's full download was authentication-blocked; a complete
baseline guide from a nonvendor mirror is now retained offline as recorded
below. Its printed page 100 documents startup TFTP transfer. Publisher
provenance verification and exact live-patch recovery behavior remain open. The [official guide entry](https://support.ruckuswireless.com/documents/1471-fastiron-08-0-30-administration-guide)
explicitly includes ICX6610. [Indexed vendor PDF, page 93](https://docs-be.commscope.com/bundle/fastIron-08030-adminguide/raw/resource/enus/fastIron-08030-adminguide.pdf)
supports TFTP startup import and `reload`; live syntax/prompt behavior remains
unverified.

Serial controls the CLI; TFTP file bytes still require an Ethernet path. Before
approval, identify and test laptop-to-switch direct management/data-port access
without depending on the Brocade forwarding configuration being restored.
A transfer host on a verified independent UDM/PiKVM path may remain remote;
verify reachability under both the exercise and rescue configurations and retain
a console-driven recovery bootstrap. Do not require UDM independence for this
switch-only exercise. Record exact
port, IPv4 addresses, mask, route, source restriction, TFTP root and laptop
firewall settings privately. Serve only the selected startup file and rescue
file, read-only, for the bounded window; TFTP carries plaintext. Do not run the
server on the R720 or expose the private directory to the household LAN.

The pre-window direct path must work under both the selected saved configuration
and the fresh rescue configuration. For loss of addressing after reload, prepare
a reviewed serial-only minimum address/port bootstrap, backed by the exact
08.0.30 vendor syntax and observed CLI help; its purpose is to recover direct
TFTP transfer of the rescue file. **That bootstrap and independence of the
transfer path are not verified. Without them, no-go.** No serial-only complete
configuration file-transfer procedure has been established; do not assume
XMODEM, USB import, or bulk terminal paste is supported by this device/release.

#### Address-loss bootstrap preparation — October 9

The retained October 9 full configuration binds VLAN 1 to `ve 1`, assigns
`192.168.0.251/24` on that VE, disables DHCP and has a default route via
`192.168.0.1`. This is in-band addressing. A dedicated-audit read at
11:22:26–11:22:31 UTC refreshed the complete interface table: `ve1` Up,
`1/3/1` Up/Forward at 10G with PVID 1, and `mgmt1` Down. Its complete running
and startup configurations match the baseline hash below. These are dated
observations, not proof of transfer reachability or independence during an
outage; repeat the relevant preflight before the exercise. Original sources are the private
`brocade-restore-help-2026-10-09/accepted-help/runtime/root-0r50w4n8/capture-15.txt`
and `brocade-ee-2026-10-06/port-mapping-interfaces-2026-10-06.txt` under
`inventory/local/`. The later filename-help read independently matched the same
complete baseline. The fresh six-command, ten-capture receipt is in
`inventory/local/brocade-recovery-path-read-2026-10-09/`; see
`brocade_recovery_path_readback_2026_10_09` in inventory. No switch setting or
file transfer was requested. Do not substitute an unverified dedicated-management port.

If VLAN 1, its VE binding and the independently verified Ethernet path survive,
DHCP is still disabled, and `.251` is absent rather than conflicting, the narrow
address-only **candidate preview** is:

```text
configure terminal
interface ve 1
ip address 192.168.0.251 255.255.255.0
exit
exit
```

This preview is not executable acceptance: exact installed VE address/inverse
help is now observed, while address-change and recovery behavior still need
verification. PiKVM `.250/24` is on the same
subnet, so this case does not require adding a default route. It does not repair
missing VLAN membership, disabled ports, a missing VE binding or a lost cable
path. Capture the complete before-state, add only the missing address and never
save temporary running state over the rescue startup file. Remove only an
address actually added by this bootstrap; never delete a pre-existing address,
VE or VLAN as cleanup. The retained manual's Ethernet address-removal example
does not verify VE inverse execution semantics.

At 11:29:56–11:30:01 UTC, the [fixed address-help inspector](inspect-switch-address-help.py)
entered the already-observed VE 1 context and confirmed
`headwater(config-vif-1)#`. Six fixed contextual address/inverse queries were
sent without CR/LF, cancelled to fresh empty VE prompts, and followed by exits
to CONFIG and EXEC. Six full before/after baseline reads matched the hash below.
Both `ip address 192.168.0.251 255.255.255.0 ?` and its `no` form offer `<cr>`.
This verifies the accepted help grammar only; neither command was executed.
The exact-address inverse **preview**, only for an address added by this
temporary bootstrap, is:

```text
configure terminal
interface ve 1
no ip address 192.168.0.251 255.255.255.0
exit
exit
```

The help also exposes `*` as deleting all addresses; that form is excluded from
this recovery sequence. Private source/image/launch and 26-capture evidence is
in `inventory/local/brocade-address-help-2026-10-09/`; see
`brocade_address_help_readback_2026_10_09` in inventory. Twenty-one combined
offline tests and independent Python review passed. The retained Security
Configuration Guide `53-1003630-01` (March 31, 2015; supporting 08.0.30) documents
VE context on page 159 and dotted-mask addressing on page 135; its hash/path
are in the private receipt. Installed help is stronger syntax evidence for this
patch than those examples. No address change, inverse execution, transfer or
reload ran. Actual bootstrap behavior, offline kit, path exclusion and device
restoration remain required before accepting the recovery exercise.

### PiKVM transfer-host preparation — 2026-10-08

A strict pinned SSH read at 22:40 EDT confirmed PiKVM `eth0` has
`192.168.0.250/24`, a directly connected route to `192.168.0.251`, and the
existing detached serial session. Its installed dnsmasq 2.93 includes TFTP.
No UDP port 69 listener or nftables rules were present in that snapshot.
This establishes host capability and a current route, not physical independence
under a restored switch configuration.

The installed binary's `--test` accepted an isolated TFTP candidate with DNS
disabled (`--port=0`), no inherited configuration (`--conf-file=/dev/null`),
`eth0`/`192.168.0.250` binding, a dedicated transfer root, `--tftp-secure`,
`nobody` ownership and transfer ports 51200–51207. No server, transfer directory,
firewall rule or infrastructure configuration was created. Syntax acceptance
does not verify service-user permissions, file reads or transfer behavior.

Before starting that candidate, verify the service user/group, stage only the
two selected files in its private root, and prepare a temporary source filter
allowing only the switch to UDP 69 and those transfer ports. Preserve existing
firewall rules and remove only task-owned rules/processes/files afterward.
Test an allowed hash-matching read and denied reads from another client before
using it for import. The exact switch file arguments, addressing-loss bootstrap,
reload prompts and outage acceptance remain open. See
`brocade_pikvm_transfer_host_preparation_2026_10_08` in inventory; the private
receipt retains the candidate syntax and current route/firewall evidence.

### Offline manual and isolated rehearsal preparation — 2026-10-09

The private offline kit now contains the complete vendor-authored FastIron
08.0.30 Administration Guide from a nonvendor mirror: document 53-1003625-01,
31 March 2015, 388 pages, 2,290,360 bytes; SHA-256
`9313385db583d92079f8a186aa4d11f393d0ef504036a465c53e7405de7349f0`.
Local PDF metadata and the title page were checked. Printed page 100 documents
startup configuration transfer. This is the baseline release guide, not proof
of the live `08.0.30uT7f3` patch's prompts or authenticity against the publisher's
current download. The command-reference download and exact-device reload and
addressing-loss recovery behavior remain open.

A fresh strict-known-host SSH read at 07:37:44 UTC confirmed PiKVM's current
address/direct switch route, dnsmasq 2.93 TFTP support, nobody UID/GID 65534,
no UDP 69 listener, no nftables rules and the existing detached serial session.
The private manual provenance and host receipt are under
`inventory/local/network-maintenance-vendor-2026-10-09/`. These reads did not
change host or switch configuration or interact with the serial session.

A 07:39:22 UTC namespace guard probe confirmed a fresh network namespace,
`lo` alone and down, no routes and no nftables rules. It did not raise an
interface or start a server. The private probe receipt is in the same kit.

The versioned [transfer-host rehearsal](transfer_host_rehearsal.py) restricts
synthetic serving to a fresh loopback-only network namespace. Its first reviewed
attempt failed with generic diagnostics; a diagnostic revision identified a
`ValueError` during daemon identity verification. An empty supplementary-groups
field reproduced a line-parsing defect. Both failed attempts and their exact
source hashes remain recorded in inventory; neither counts as acceptance.

The narrowly corrected source
`f6b1f81ae8a5f0fb1c4a10a3ff33163925a177a50f9213f95ebd9ecc2148ccec` passed
36 pinned offline tests, static checks and independent Python/security reviews.
At 08:11:04–08:11:07 UTC it passed on PiKVM's installed dnsmasq 2.93: observed
UID/GID 65534 with no supplementary groups; exact 1,550-byte and 1,024-byte
multi-block transfers, including the latter's empty final block; denied-source
drop counters for UDP 69 and all eight transfer ports; and allowed-source
rejection of missing files, traversal and writes with an unchanged synthetic
tree. Normalized host observations matched before and after. A separate
08:11:53 UTC read found no candidate processes or runtime directories; owned
staged source and local controller were removed. Private frozen source/tests
and receipts are under `parser-freeze-f6b1/` and `rehearsal-c549fd6db7d6/` in
the same kit. Remaining lifetimes, expiry, counters and listener queues are
excluded from comparison; policy and configuration are retained.

This closes the installed-host permissions/serving/filtering preparation gap.
It does not verify LAN serving, actual switch-to-host transfer, recovery after
management-address loss, physical path independence, disconnected laptop
recovery or device restoration. Prepare and approve those separate actions
before execution. Task 7.2 remains open.

### Approved-window sequence

An October 9 read-only inspection at 11:06:16–11:06:19 UTC used the pinned
Brocade image, accepted SSH key and root credential to query `copy ?`,
`copy tftp ?` and `copy tftp startup-config ?` at EXEC. No carriage return
executed a copy command; each retained input was cancelled with Ctrl-C and a
fresh empty EXEC prompt was required. Installed help offers `tftp` as a source,
`startup-config` as a destination, then IPv4/IPv6 server addresses. Six full
baseline reads before/after matched the current canonical running/startup hash
`97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b`.
The [fixed inspector](inspect-switch-restore-help.py) retains private captures
and source bindings. File-name arguments, transfer completion, reload prompts,
address-loss bootstrap, path independence and an actual restore remain open.
See `brocade_restore_help_readback_2026_10_09` in inventory; no setting changed.

At 11:16:32–11:16:36 UTC a second read added the fixed contextual query
`copy tftp startup-config 192.168.0.250 ?`. The switch returned
`ASCII string   File name`. Four queries were sent without CR/LF and cancelled
to fresh empty EXEC prompts; six full baseline reads again matched the hash
above. The eighteen raw captures and exact launch/source/image receipts are in
`inventory/local/brocade-filename-help-2026-10-09/`; see
`brocade_filename_help_readback_2026_10_09` in inventory. This closes the filename
argument gap, while transfer completion, reload prompts, address-loss bootstrap,
path independence and device restoration remain unverified. No TFTP server was
started and no file transfer or configuration change was requested.

1. Confirm model/serial/version, chosen boot image, current health and startup
   backup on direct serial; capture current complete running/startup using the
   established read path. Compare to the approved manifest. If running and
   startup differ, determine which is the intended rescue point before writing.
2. Keep the verified independent serial session and verified transfer path active. The
   private run sheet substitutes the verified laptop IPv4 address into this
   **preview, not an instruction to execute now**:

   ```text
   headwater# copy tftp startup-config <verified-laptop-IPv4> brocade-startup-2026-10-06.cfg
   headwater# show configuration
   headwater# reload
   ```

   Review live `copy tftp startup-config ?` help before import. Verify transfer
   completion and complete startup read-back against the selected file before
   reload. Stop on any error or unexpected prompt. Confirm the exact reload
   save/confirmation behavior on this release; do not accept an option that
   overwrites the restored startup file with the old running configuration.
   Do not issue `write memory` between import and reload.
3. Observe the entire boot on the verified serial route; record start/end, image/version,
   parser errors and return to privileged control. Restore to the same image
   baseline; the retained primary 08.0.30t image is not a substitute for a
   configuration rollback. Firmware changes require their own approved plan.
4. Perform acceptance below. If failure occurs while FastIron remains responsive,
   use the verified direct path/serial bootstrap to import the fresh rescue
   startup file, verify it, and reload without saving the failed running state.
   If console or boot is unusable, stop the exercise and escalate to the
   separately prepared vendor boot-recovery procedure; do not erase startup,
   flash another image, reset passwords or factory-reset as an improvised test.

This is a real same-device configuration import/boot test. Because the selected
running/startup contents currently match, it does not prove restoration from an
empty or factory-reset switch, removal of every possible configuration delta,
hardware replacement, or recovery from damaged flash. Do not invent a destructive
failure to strengthen the test.

## Current switch acceptance and next independent exercise

Native Brocade startup import, captured secondary boot and original root/audit
password-only authentication passed on October 9 without credential repair.
Full masked running/startup configurations and same-source PVE reachability
match the pre-import baseline. Temporary transfer resources were removed and
the original serial owner preserved. See
`brocade_native_restore_acceptance_2026_10_09` in inventory.

The next fixed unused-port description exercise can use that device-specific
recovery acceptance as described in [Group 7 readiness](../group-7-readiness.md).
Separate UDM restoration and full forwarding remain open in Task 7.2.

The operator prefers CLI administration. UDM SSH is enabled and its accepted
pin exists, but the laptop key was rejected; only the audit credential is
available in GNOME keyring. Normal-TLS audit login and health reads pass.
The exact native backup/restore command and application scope have not been
verified against the installed gateway. Obtain the existing UDM SSH credential,
inspect installed tool help and native backup metadata read-only, then reconcile
the concrete in-window procedure below. Do not widen the audit account, guess a
restore command or enable SSH again. A supported CLI or authenticated API route
still needs actual release-specific verification; the vendor's GUI procedure
alone does not establish a CLI implementation.

## Exercise B — UDM SE System Config restore

Run separately after switch acceptance and a stable baseline. For this ordinary
same-device restore, use the verified R720 USB direct-UniFi LAN connection to
observe the gateway, with strict SSH and native iDRAC serial access to the R720.
The operator laptop may remain at the desk on the unchanged Brocade path.
Record both paths and probe results before confirmation. This provides an
additional observation point; it does not prove management availability while
the UDM is down or establish dead-controller recovery.

Use the existing authenticated Owner session on the normal-TLS local console.
Fresh password login currently requires cloud SSO MFA; cloud-independent Owner
login is unverified. Confirm the operator can complete MFA if the restore ends
the session. A new local Full Access administrator is not evidence of Owner
restore permission. The direct Port 1 cable and firmware/recovery-mode procedure
below remain separate emergency preparation, not a mandatory laptop move for a
healthy native restore. Do not claim that emergency path is tested.

1. Reconfirm UniFi OS `6.0.12` and Network `10.6.106`, as observed on October
   14, plus every app selected for restore; record complete current
   settings/object inventory and device/adoption health. Create and recover a
   fresh pre-window System Config backup as the rescue point. Preserve the
   chosen exercise file separately. If versions changed since the October 14
   observation, stop: obtain vendor compatibility evidence and reselect the
   backup/target. Do not upgrade/downgrade to make the exercise proceed.
2. In the local Owner UI, open **Settings > Control Plane > Backups > Restore**
   and upload the recovered `.unifi` vendor file, not the `.gpg` or tar archive.
   Ubiquiti documents local upload and selectable restore scope. Record the
   current release's actual path, source snapshot/version evidence and complete
   preview before confirmation; stop if the identity/scope differs or the file is
   rejected. File selection alone does not prove server parsing; preserve any
   absent detected-version information rather than inventing it.
   [Ubiquiti backup and restore procedure](https://help.ui.com/hc/en-us/articles/360008976393-Backups-and-Migration-in-UniFi).
3. Proposed Task 7.2 scope is **Restore All Applications and Settings**, including
   the apps and users/admin settings reported in the saved snapshot. The operator
   must approve this scope explicitly: Network-only selection provides narrower
   evidence and cannot establish full console recovery. Keep local Owner access
   and the fresh rescue point usable if restoring admin settings changes login.
   The generic guide does not establish a version-specific compatibility matrix.
   The historical October 6 file-size discrepancy remains unresolved and is not
   a fact about the new October 10 exercise file. Bind the fresh source snapshot,
   unchanged source/target versions and exact recovered file; verify actual
   server acceptance and restoration instead of claiming pre-confirmation parsing.
4. Confirm only within the approved window and observe restore/restart progress
   locally. Expect disruption of routing, WAN/VPN, DHCP/DNS, Wi-Fi/device control
   and selected applications; extent and duration are unmeasured. Do not reset,
   forget or re-adopt devices as part of normal acceptance.
5. If healthy local UI returns but settings/health fail acceptance, restore the
   separately staged fresh pre-window point using the same approved scope.
   If local UI does not return, stop and escalate using the prepared emergency
   procedure. [Ubiquiti Recovery Mode](https://help.ui.com/hc/en-us/articles/360043360253-UniFi-Recovery-Mode)
   identifies UDM SE and direct Port 1 laptop access on `192.168.1.0/24` at
   `http://192.168.1.30`; this is a last-resort firmware recovery interface, not
   a `.unifi` upload target. Its reset/power/firmware sequence is outside routine
   exercise scope and requires a separate live-action decision. No firmware
   reflash, factory reset or recordings/storage reformat is pre-authorized here.

System configuration recovery does not establish recovery of Protect recordings
or other workload data. Preserve existing storage and verify application health
without claiming those data are backed up by this exercise.

## Outage, abort and acceptance contract

A Brocade reload interrupts forwarding for R720/PVE/guest, iDRAC and other
paths that depend on it. The latest October 10 MAC-table evidence places the
workstation through Brocade gateway port `1/3/1`; its earlier bypass observation
is no longer the current topology. PVE USB management connects directly to
UniFi. PiKVM historically bypasses Brocade but depends on the UDM, and its
current independent rescue path remains unverified. Record affected ports and
power dependencies in the private topology sheet.
A running R720 is not redundant management connectivity. UDM restore can interrupt household Internet and VPN
even while Brocade continues forwarding. Schedule and communicate those separate
impacts before approval; no continuous-service claim is made.

Abort before a write on identity/version drift, missing file/key/hash, unusable
local credentials, absent independent serial/direct transfer, unresolved restore
scope, unexpected health degradation or insufficient rescue time. After a write,
switch to the prepared rescue sequence on configuration mismatch, missing
management/critical traffic, adoption loss or the agreed rescue deadline. A
timeout is not permission to cut power mid-write/reflash; preserve console/local
progress evidence and follow the vendor-supported recovery boundary.

| Acceptance | Required observed result |
| --- | --- |
| Switch contents | Complete `show running-config` and `show configuration`, no paging truncation/interleaving, canonical comparison to restored source; explain any changed/generated lines instead of silently normalizing them away |
| Switch runtime | Same model/serial/image, expected VLAN/port membership and management addressing; `1/2/2` Up/10G/PVID 1; `nic0`/`vmbr0` unchanged and PVE reachable from authorized workstation; iDRAC and local serial usable |
| Forwarding | Baseline household gateway/WAN/DNS and reproducible guest traffic pass; test existing allowed/denied paths from the recorded baseline, without treating proposed VLAN rules as deployed |
| UniFi contents | Selected scope and source snapshot recorded; complete networks/WLAN/DHCP/reservations, routes, firewall/zone policy, VPN, device/adoption and users/admin read-back compared with private pre-window inventory, including IDs/counts and important values |
| UniFi runtime | Local Owner login works; expected apps/versions healthy; expected devices online; client DHCP/DNS/WAN and authorized VPN/management paths work; selected Protect/Innerspace services checked |
| Evidence custody | Private timestamped before/import/boot/restore/after receipts and hashes, actual duration, every failure/rescue result; only sanitized outcome and evidence paths committed |

Restoration success requires these live read-backs, not a transfer-complete
message or green restore dialog. Record each exercise separately as passed,
failed or partial. Resolve unsupported payload/size claims with vendor evidence;
do not convert a successful runtime sample into proof of every opaque member.
Task 7.2 remains open until its recovery acceptance is met and dedicated
read-only switch capture access is established. Task 7.4's transport/EE gates,
provider imports and the R720 bond/cable-disconnect tests remain separate work.

## Sources and verification of this preparation

- [RUCKUS FastIron 08.0.30 Administration Guide](https://support.ruckuswireless.com/documents/1471-fastiron-08-0-30-administration-guide), ICX6610 applicability; [indexed official PDF](https://docs-be.commscope.com/bundle/fastIron-08030-adminguide/raw/resource/enus/fastIron-08030-adminguide.pdf), page 93, startup TFTP/reload; checked 2026-10-06. Publisher download verification and exact-device prompts remain pending; the separately recorded mirrored baseline manual is now available offline.
- [Vendor-authored FastIron 08.0.30 Administration Guide, mirrored PDF](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-adminguide.pdf), document 53-1003625-01; local edition, size, page count and hash checked 2026-10-09. Mirror authenticity against the publisher is unverified.
- [RUCKUS FastIron 08.0.30 Command Reference](https://support.ruckuswireless.com/documents/1977-fastiron-08-0-30-command-reference-guide), identified release-matched reference; full download was authentication-blocked. No unreviewed command was promoted from its table of contents.
- [Ubiquiti: Backups and Migration in UniFi](https://help.ui.com/hc/en-us/articles/360008976393-Backups-and-Migration-in-UniFi), local restore interface/scope; checked 2026-10-06.
- [Ubiquiti: UniFi Recovery Mode](https://help.ui.com/hc/en-us/articles/360043360253-UniFi-Recovery-Mode), emergency boundary/direct gateway connection; checked 2026-10-06.
- Repository evidence checked: current inventory, backup README, Brocade README,
  networking plan, R720 change-control document, firmware/PoE history and private
  encryption/Drive recovery manifests. Dated host reads and isolated namespace
  guard probes are preparation evidence, not device restore acceptance. Resolve
  the admission gates and prepare the exact per-device action before executing
  a maintenance exercise in the approved window.
