# Brocade recovery exercise run sheet — Task 7.2

October 9 authorization update: the operator permits Brocade and R720 operations
at any hour, superseding their scheduling/availability approval requirements
below. UniFi/UDM changes retain the 23:00–04:00 Eastern maintenance window.
Current backups, bounded execution, usable rescue and complete live read-back
remain required. Record actual Brocade execution times; no additional scheduling
approval is needed. This update does not authorize UniFi changes outside its window.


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

Prepared October 9, 2026; **not executed and not an admission to write**.
This is the switch-only companion to the
[maintenance recovery plan](maintenance-recovery-plan.md). UniFi restoration
has a separate access path, scope and acceptance procedure. Group 5 workload
backup and recovery remain outside this exercise.

Copy this sheet into the private, disk-backed offline kit and fill its evidence
references before execution. Do not put credentials, full configurations or
private Drive identifiers into this public template.

## Actual switch exercise — October 9, 2026

The historical startup was imported and booted, then the current rescue startup
was imported and booted. Complete manual reads matched both selected
running/startup pairs. PiKVM SSH and the established serial console remained
available during the actual switch SSH outage. The observed reboot prompts were
`Are you sure?` and `Do you want to continue the reload without saving the running
config?`; both required `y` without Enter. Their wording is essential: the
second answer explicitly continued **without saving** the old running state.

The archived display captures contained password placeholders. Importing them
changed authentication to those placeholders; equal visible hashes did not
establish credential recovery. The original root and audit credentials were
restored and persisted. Fresh strict-host-key SSH then verified root enable,
audit reads/configuration denial, and equal running/startup configurations at
20:09:32 UTC. One earlier authenticated shell produced no prompt; its failure
is retained separately from the successful follow-up.

The temporary TFTP service, owned filter, served files and local plaintext
restore stage were removed. The original serial SCREEN owner remains alive
and detached, and the owned persistence lease is released. Evidence:
`brocade_manual_recovery_exercise_2026_10_09` in
[inventory/network.yaml](../../inventory/network.yaml).

Task 7.2 remains open. The native credential-preserving switch export and
independent destination decryption are verified in
`brocade_native_export_custody_2026_10_09`. Next test its actual authentication
recovery, finish representative forwarding checks and complete the separately
scoped UniFi restore. The frozen version validator also rejected
the real warm-reload footer; the actual post-boot comparisons used narrow manual
validation with complete raw responses retained. Historical display captures
remain useful evidence, but must not be described as complete credential backups.

The current validator has now been corrected for horizontal whitespace in the
exact observed reload suffix. All 18 focused tests and both real boot-response
replays pass; separately frozen source pins remain unqualified and unchanged.
Post-rescue workstation TCP/ICMP checks reach PVE, the recorded TrueNAS endpoint
and the UniFi gateway. These checks establish management reachability, not TLS
identity or the full forwarding acceptance matrix.

### Next native recovery step

Native export, bounded upload receiver qualification, encrypted personal Drive
custody, exact destination readback and independently recovered-key decryption
are complete. See the dated native export record below and
`brocade_native_export_custody_2026_10_09` in inventory. Temporary receiver
resources and local plaintext were removed.

Actual native startup import, secondary boot and original password-only
root/enable and audit/read/configuration-denial checks passed on October 9.
No credential repair was performed. Full masked saved/running configurations
match the pre-import baseline. Same-source PVE probes match the earlier baseline,
including the unresolved PVE-to-iDRAC failure; full guest/household forwarding
remains open. Owned transfer resources and plaintext were removed, the original
serial SCREEN remains detached, and the operation lease is released. See
`brocade_native_restore_acceptance_2026_10_09` in inventory.

The operator confirmed physical reset-button access; the vendor password-reset
procedure remains untested. UniFi restoration remains a separate in-window
exercise with its own independent access and scoped acceptance. Do not reuse
native encoded fields as running-CLI password syntax or describe historical
display captures as complete credential backups.

## Exercise identity and recovery points

| Field | Recorded preparation / execution entry |
| --- | --- |
| Switch | ICX6610-48P, observed FastIron `08.0.30uT7f3`; recheck serial and selected boot image |
| Current management | In-band VLAN 1 → VE 1, `192.168.0.251/24`; not the dedicated management port |
| Transfer-host candidate | PiKVM `192.168.0.250/24`, `eth0`; reachability under restore/rescue states remains untested |
| Serial candidate | Existing PiKVM FTDI route; verify ownership, current framing and privileged prompt without competing with another session |
| Historical exercise point | October 6 startup member `brocade-startup-2026-10-06.cfg`; SHA-256 `bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101` |
| Historical ciphertext | `brocade-config-20261006T213212Z.tar.gz.gpg`, 1,247 bytes; SHA-256 `9a6a40adb9900384ff4d32cd3d7324342446f5adeb72332be21b0df71210d20f` |
| Current rescue candidate | October 9 archive member `brocade-startup.cfg`; canonical SHA-256 `97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b`; bind its own manifest and refresh if live state differs |
| Rescue ciphertext | `brocade-config-20261009T050805Z.tar.gpg`, 20,561 bytes; SHA-256 `a8342616e37278995d7790a49bd62fba63c757e6efb1c14c342e67977dc35bfe` |
| Allowed hours | Any hour for Brocade/R720 under October 9 operator authorization; UniFi remains window-bound |
| Actual exercise date, operator availability | Record execution time; separate availability approval superseded for Brocade |
| Affected scope and bound | Brocade forwarding/PoE, R720/guests and iDRAC; use a 30-minute bounded switch exercise, with no new historical exercise after minute 15; rescue remains allowed |
| Offline-kit, independent key/credential and path-exclusion receipts | **Not completed for this exercise** |
| Reviewed source/image hashes, concurrency owner and private run directory | **Bind at execution**; reject any unresolved pending change |

The two ciphertext hashes and sizes were rechecked locally on October 9.
That is not a new Drive download, decryption, offline-laptop test or device
restore. Retain the historical and rescue manifests separately; the archives
have different layouts. Rename only a separately staged rescue transfer copy to
`brocade-rescue-startup.cfg`, keeping its exact content hash unchanged.

Retained October 9 reads correlate PiKVM's 07:37 UTC `eth0` MAC with the
switch's 11:22 UTC Dynamic VLAN 1 entry on `1/3/1`. This is dated Layer 2
correlation, not physical tracing, TFTP reachability or recovery-path independence.

The October 9 15:27:57–15:28:01 UTC fixed export-help inspection verified
`copy startup-config tftp` accepts server-address and filename arguments. Each
query was cancelled without execution; complete before/after running/startup
baselines matched the current rescue hash. This closes the installed export
syntax question only. Daemon rejection, actual switch connectivity, permitted
reads, denied-client behavior and device restore acceptance remain open.

The October 9 15:46 UTC fixed PiKVM host preflight passed the expected address,
direct route, TFTP capability/account and free specified UDP ports, with complete
private observation and temporary source-stage cleanup. It started no transfer
service and installed no mount or firewall rule. Its evidence remains dated;
refresh all live admission facts for the actual exercise.

## Required preparation before the first write

1. Retrieve and integrity-check both selected points and the independently
   recoverable key. Decrypt privately with the appropriate artifact verifier,
   validate the complete member sets and hashes, and stage only the two startup
   files in the transfer root. Keep keys, running files and manifests outside it.
   Demonstrate the laptop kit is usable without the R720, Drive or a LAN share.
2. Refresh complete live running/startup, identity/image, VE/VLAN/interface
   state, PiKVM host/listener/firewall state and intended critical traffic.
   Require a current rescue point that matches live state; unexplained drift is
   a stop condition. Freeze concurrent configuration workflows.
3. Verify clean privileged serial control and the established laptop/PiKVM
   access route before import. Keep that console session available during the
   actual switch reboot and record its continued operation while forwarding
   is unavailable. This is the practical rescue check; no separate port-disable
   or laptop-disconnection exercise is required by the October 9 replan.
   A read-only descriptor query at 12:02 UTC on October 9 observed the existing
   FTDI connection at 9600 baud, 8N1, hardware flow control off, IXON on, IXOFF
   off, CLOCAL on and HUPCL off. It opened no new TTY and sent no input. These
   are observed settings, not privileged-control, flow-behavior or independent
   rescue acceptance; see the [settings inspector notes](README.md).
   A reviewed 13:48 UTC passive capture subsequently retained 256 bytes and
   verified logging ON then OFF, descriptor closure and unchanged owner/settings.
   The adopted destination and private runtime remain retained. Its PoE noise
   contains no identifiable command prompt; this does not establish privileged
   control or complete command-response capture. Use the
   [fixed controller](invoke-pikvm-screen-capture.py) evidence as logging-lifecycle
   preparation only, and keep those serial acceptance gates open.
   The next control qualification is a single cancellation byte (`0x03`),
   issued through this existing SCREEN owner only after logging ON and its
   owned descriptor are verified. It sends no Enter, newline, credential or
   command text. Record the attempted byte and resulting bounded output;
   submitting a cancellation byte does not prove the switch cleared its input
   buffer. A usable fresh prompt is evidence for the next read-only step, not
   privileged authentication or a restore. If the output is unknown or the
   send outcome is uncertain, retain the receipts and stop without repeating
   input. Authentication and command execution need their own observed prompt
   sequence and complete response checks.
   The version-matched [GNU SCREEN source](https://ftp.gnu.org/gnu/screen/screen-5.0.2.tar.gz)
   routes explicit `stuff` arguments to the selected window's input layer;
   overlays and queued input can affect delivery. A successful SCREEN command
   is not proof of a UART write or switch response. This source review does
   not attest the installed custom binary.
4. Prepare the installed-tool procedure below, using the
   [LAN transfer-host plan](pikvm-lan-transfer-plan.md) for the existing argument
   and filter previews. Custom controller implementation is optional. Bind only the
   verified address/interface, allow only the switch source to UDP 69 and the
   selected transfer ports, serve the two files read-only, retain before-state
   and verify listener/firewall/file cleanup. The loopback-only rehearsal is
   **not** that LAN procedure; do not remove its namespace guards to repurpose it.
5. Prepare complete read-back comparison for each distinct phase below.
   The [fixed snapshot verifier](verify-switch-recovery.py) prepares all five
   dated running/startup pairs below, using the audit identity before import
   and after rescue, and root for the historical boot/rescue-staging phases.
   Its October 9 read-only `preflight` matched the current pair; historical
   phases have offline coverage only. A matching snapshot does not prove an
   import, transfer or boot occurred and cannot admit reload. The standalone
   command rejects any pending persistence; integration into the owning
   recovery workflow remains unprepared; the operator-run procedure can instead
   retain complete serial reads and compare them to each selected manifest.
   No custom controller integration is required. The 15:10 UTC fixed serial collector
   accepted complete current running/startup with four pagers each and exact
   normalized rescue-baseline equality; this is dated capture acceptance, not
   phase verification after import or reload. Do not delete a pending record
   to run the verifier.
6. Record actual execution times and bound the switch exercise. Operator authorization now permits any-hour Brocade/R720 work; preserve the factual rescue and comparison prerequisites. UniFi remains a separate window-bound exercise.

## October 9 actual installed-tool qualification

Native dnsmasq and scoped nftables passed real LAN qualification: workstation
`.183` retrieved exact synthetic bytes; missing file returned TFTP File Not
Found, write returned Illegal Operation; PVE `.188` received zero bytes and
timed out while the owned deny counter increased. Allowed/denied counters were
5/2 packets. The nobody-owned daemon bound only `.250:69`, with transfer ports
51200–51207 and a native systemd 120-second runtime cap. Service, filter and
served files were stopped/removed, with listener/firewall baseline restored.
The first early UID observation saw systemd startup before privilege drop;
that attempt was stopped and independently cleaned before the successful retry.
This is qualification, not a switch restore. See
`brocade_stock_tftp_qualification_2026_10_09` in inventory.

Fresh fixed serial capture passed complete current rescue comparisons. A stock
SCREEN attachment to the same serial owner observed root enable authentication
and the version/footer/privileged prompt. A cancelled `reload ?` query exposed
`after`, `at`, `cancel`, `unit-id` and `<cr>`; no Enter was sent. Actual historical reload prompts were observed in sequence: first
`Are you sure? (enter 'y' or 'n')`, then `Do you want to continue the reload
without saving the running config? (enter 'y' or 'n')`. Both receive `y` because
the second explicitly confirms **without saving**, rather than offering to save.
The serial boot output followed. This supersedes the previously unknown prompt
sequence; later prompts must still match their actual meaning.
Offline network-disabled staging verified both complete files, identical root
credential configuration, VLAN 1/VE 1 and `.251/24`. Historical boot is still
unverified. The follow-up service must allow only switch `.251`, serve only the
two startup files, and use a fresh unit/table after qualification cleanup.

## Installed-tool procedure for the selected window

The commands below are a preparation sequence, not an executed transfer or
restore. Fill the private run directory and exercise timing before starting.
Use the already installed dnsmasq; no custom daemon or transport is required.

1. From the independently recovered local kit, verify the historical and fresh
   rescue members against the hashes above. In a network-isolated local process,
   verify that files, decryption key and rescue credentials can be read without
   Drive, GNOME Keyring or R720 access. Do not print credential values.
2. Refresh PiKVM address/route, available UDP ports and current firewall; retain
   the existing state. Refresh complete switch version/running/startup reads.
   The rescue pair must match the selected fresh rescue hash before import.
3. In the window, create a private, task-owned transfer directory on PiKVM and
   stage a synthetic test file first. Preview the exact dnsmasq arguments with
   `--test` using the existing plan. Then start that foreground daemon under a
   bounded, operator-observed session with DNS disabled, read-only files, and
   an owned source filter. Temporarily permit only the workstation for the
   synthetic read; verify the returned bytes and stop/clean the test service.
   This test does not alter switch startup state.
4. Stage only the two verified startup members, change the owned allow rule to
   the switch address, and start the bounded service. Retain actual daemon PID,
   start time, log and rule/table identity; schedule the stop before the recovery
   deadline. Keep recovery keys and unrelated files outside the served root.
5. Through the verified serial console, follow the historical import, complete
   comparison, no-save reload, rescue import, comparison and no-save reload
   sequence below. Preserve the complete observed prompts and traffic checks.
   If a prompt or comparison differs, stop progression and use the rescue point.
6. Stop only the owned service; remove only its owned filter and staged files.
   Verify process, listener, rules and file absence against the saved before-state.
   Require the final current/current configuration pair, audit account return,
   PVE/iDRAC reachability and representative forwarding before closing the
   switch exercise. UDM restore remains a separate Task 7.2 gate.

## Recovery phases

These outcomes apply to the operator-run procedure as well as any optional
controller. An earlier phase's success cannot stand in for a later transfer,
boot, restore or cleanup result.

| Controller phase | Intended operation and evidence | Current boundary |
| --- | --- | --- |
| Read-only preflight | Hold the existing canonical switch ledger lock once; reject pending changes; read the complete current/current pair with the dedicated audit identity; retain raw/source-bound evidence | New integration verified read-only on October 9; no write admission |
| LAN qualification | Verify installed file protection, daemon/filter ownership, permitted and denied traffic, rejection behavior and cleanup; use synthetic data for host qualification | Controller and actual qualification not implemented; no startup import to qualify the server |
| Historical staging and boot | Import the selected historical startup, compare current/historical before reload, then historical/historical after the observed boot | Disruptive exercise gates and actual operation evidence required |
| Rescue staging and boot | Import the selected fresh rescue, compare historical/current before reload, then current/current and dedicated audit return after boot | Same owning workflow and recovery gates; actual operation evidence required |

The read-only integration calls the reviewed snapshot library under its own
ledger scope; it must not call the standalone verifier that acquires a second
lock. Snapshot evidence still reports import, boot and restore as unverified.
LAN resource pending records belong to the PiKVM runtime, while switch
persistence pending belongs to the canonical switch ledger. Do not delete,
copy or fabricate either record to make another phase proceed. The future
controller must bind both owners and reconcile actual operation receipts;
that integration is not provided by a successful read-only snapshot.

Qualification does not establish a real startup-file download from the switch.
The accepted export grammar permits only the planned rejection probe, which
would establish limited connectivity if it receives the expected WRQ rejection.
Successful selected-file download remains tied to a separately admitted import
or a firmware-verified harmless read operation. No harmless read sink is known.

## Restore, verify and return to the current rescue state

Serial read qualification must retain the raw response and establish the fixed
`show version` echo, one `SW: Version 08.0.30uT7f3`, one
`UNIT 1: SL 1: ICX6610-48P POE 48-port Management Module`, the system-start
footer, and the return `headwater#` prompt. These are the existing firmware and
response boundaries, not a restore result. The October 6 serial transcript
contains these body markers but has corrupted echo/pager/prompt data; it cannot
serve as a passing complete-response fixture.

Only the five complete diagnostic records retained by the October 9 probe may
be excluded from this qualification. Preserve unknown text, command errors and
partial diagnostics as unresolved. Retain exact pager and erasure bytes before
normalization; do not use general terminal rendering to hide residual output.
Keep the owned logger ON throughout cancellation, command output and paging.
Observe bounded inode-bound append prefixes and require previously observed
bytes to remain unchanged; use OFF only for final cleanup and flushed-response
validation. Do not change unknown timestamp or flush settings. The failed
14:25 UTC attempt demonstrated missing text during intermediate OFF intervals.
The reviewed 14:56 UTC fixed version read passed with uninterrupted logging,
complete response checks and cleanup. Concurrent external keyboard activity is
not excluded by the advisory lock. That passing read is limited to its command;
configuration capture, outage independence, transfers and device restores still
require their own evidence.

These are command previews for the admitted serial-controlled exercise, not
commands to execute from this sheet now. The server address remains a candidate
until preparation proves the transfer path.

| Verification phase | Expected running | Expected startup |
| --- | --- | --- |
| Before import | Fresh rescue | Fresh rescue |
| Historical file staged, before reload | Fresh rescue | Historical point |
| After historical boot | Historical point | Historical point |
| Rescue file staged, before reload | Historical point | Fresh rescue |
| After rescue boot | Fresh rescue | Fresh rescue |

Each column means a complete comparison to its own selected manifest, not just
the presence of an account or management address.

1. Import the historical startup file:

   ```text
   copy tftp startup-config 192.168.0.250 brocade-startup-2026-10-06.cfg
   show configuration
   ```

   Require transfer completion and a complete startup comparison to the
   historical file. Running should still match the pre-window rescue baseline;
   this temporary running/startup difference is expected and must be checked
   explicitly. Stop on any unexpected prompt, generated difference or error.
2. Reload only after that comparison, with privileged serial rescue available.
   Record actual save/confirmation prompts. A prompt explicitly offering to
   save running configuration must receive the no-save response; a separate
   reboot confirmation may receive its explicitly named affirmative response.
   Abort any unknown prompt with Ctrl+C. If abort leaves running/current and
   startup/historical, re-import rescue and verify current/current without
   reboot. Never issue `write memory` or save old running configuration over
   the imported startup file. Do not guess a response to an
   unknown prompt, issue `write memory`, cut power or switch boot images.
3. At the historical point, compare complete running and startup to its own
   manifest through the reviewed root-console capture path. The historical
   point lacks `homelab_audit`; do not mislabel its expected absence as audit
   adoption failure or create an account during this phase. Check the required
   addressing, VLANs, ports and baseline traffic before accepting the point.
4. Return to the separately staged fresh rescue point:

   ```text
   copy tftp startup-config 192.168.0.250 brocade-rescue-startup.cfg
   show configuration
   ```

   Compare startup to the rescue manifest before the second reload. Preserve
   the same no-save rule. After boot, verify complete running/startup against
   the rescue point and prove dedicated audit reads plus denied configuration
   access again. Verify PVE, iDRAC, guest and household baseline traffic.

If addressing alone is lost but VLAN/VE/port/cable prerequisites remain valid,
use only the conditional exact-address bootstrap and inverse in the
[recovery plan](maintenance-recovery-plan.md#address-loss-bootstrap-preparation--october-9).
Their help grammar is verified; their execution/recovery behavior is not.
Do not remove an existing address or use the all-addresses wildcard. Import
and verify rescue startup before reloading without saving temporary running
state. Missing VLANs, ports, console or boot require the separately prepared
recovery boundary; no factory reset, password reset or firmware flash is implied.

## Completion record

Retain private source/image, identity, raw console/transfer, configuration,
traffic, timing and cleanup receipts. Report each phase separately: historical
startup import, historical boot/read-back, rescue import/boot, dedicated audit
return and cleanup. A failure retains its evidence and does not close Task 7.2.

The successful result would prove a same-device configuration restore through
the selected path and return to the current point. It would not prove factory-
reset recovery, replacement hardware, flash repair, UniFi recovery or workload
data recovery. Task 7.2 and Group 7 remain open until their full acceptance
requirements pass.

## Native upload receiver qualification — October 9, 2026

The installed BusyBox 1.36.1-4 receiver passed an actual workstation upload,
exact readback, missing-file rejection, absolute-path rejection with an unchanged
outside sentinel, and a denied PiKVM-source request. The initial nft syntax check
failed before any rule/service activation; its evidence is retained. The retry
passed; all owned unit/filter/files were removed and the prior listener/firewall
state returned.

BusyBox `tftpd -u nobody DIR` changes directory and drops identity; it does not
chroot. The qualified native unit therefore uses `ProtectSystem=strict`,
`ProtectHome=yes`, `NoNewPrivileges=yes`, and `ReadWritePaths` naming only the
precreated file. Its parent runs `busybox udpsvd -E -c 1 192.168.0.250 69`,
launching `busybox tftpd -l -u nobody DIR` without `-c`. The private directory is
0500 and the one file 0600, both owned by nobody. Runtime is limited to 120
seconds, the process tree stops together, and ExecStopPost deletes only the
owned nft table. Source filtering affects only PiKVM UDP/69; it does not affect
DNS or unrelated UDP services.

The actual export uses a new owned directory/unit/table and allows only
192.168.0.251. Run the firmware-native `copy startup-config tftp 192.168.0.250
brocade-native.cfg` through the accepted SSH key and existing root credential.
Capture the complete acknowledgement; privately retrieve the file over strict
PiKVM SSH, inspect completeness and credential representation, then encrypt it
with the independently recovered network-backup key. Stop the receiver and
verify listener/filter/file cleanup even if export fails. After proving the
receiver stopped, remove its owned file/directory independently of file
completeness validation: a partial or empty transfer must not leave plaintext
behind. Treat a timed-out unit with no remaining process as stopped; retain
separate transfer-validity and cleanup results. This export is not a restore
test and cannot by itself close Task 7.2.

Source semantics: [BusyBox 1.36.1 tftp.c](https://raw.githubusercontent.com/mirror/busybox/1_36_1/networking/tftp.c)
and [tcpudp.c](https://raw.githubusercontent.com/mirror/busybox/1_36_1/networking/tcpudp.c).

## Native export retained — October 9, 2026

The actual switch exported a complete 1,427-byte native startup file with two
encoded account password fields and no display placeholders. Account definitions
and all noncredential configuration match the current rescue point. The CLI
returned a prompt without a full transfer acknowledgement; completion was
established from the complete receiver file and verified bytes, not that prompt.

The archive is encrypted with the independently recovered network-backup key
and retained in the existing personal owner-only Drive folder. Exact destination
ciphertext readback, decryption, manifest hash and configuration comparison pass.
The streamed connector download failed HTTP 403 and the configured `gdrive:`
alias references a missing wrapped remote; both failures are retained. Bounded
legacy raw connector download succeeded. No workstation config was changed.
Receiver service/filter/files were removed; local plaintext was removed after
verified encryption. See `brocade_native_export_custody_2026_10_09` in inventory.

Next: recover this destination archive, recheck serial rescue and current
root/audit access, then exercise its native startup import and reboot under the
bounded switch run sheet. Verify saved/running configuration, original root
login/enable, audit reads/configuration denial, management and representative
forwarding, and cleanup. This was the pre-import status. The subsequent native acceptance below
verifies import, boot and original credentials; Task 7.2 and Group 7 remain incomplete. UniFi restore stays separately scoped
and restricted to the operator's maintenance window.

## Native credential parsing gate before reboot — October 9

The independent review distinguishes accepted **server host key** checking from
user authentication. Verification uses Paramiko `Transport.auth_password`, with
no public-key authentication or agent fallback. The native import must have an
actual served-file hash, switch transfer receipt and boot evidence; an unchanged
masked display alone cannot prove it executed.

Fresh password-only root login/enable and audit login/read/configuration-denial
checks passed before the proposed native restore. Complete masked running and
startup reads matched the current rescue baseline. Installed help for both
`username root password ?` and `username root password 8 ?` describes an
unencrypted cleartext password. Both incomplete commands were cancelled with
Ctrl-C; neither account was changed. This does not qualify applying the native
encoded account directives through the running CLI. The proposed held-session
credential parser test remains unexecuted and cannot serve as a reboot gate.

A held task-owned persistence lease excludes another local workflow; stop if a
canonical pending record already exists. Private receipts record actual steps.
Never fabricate or delete canonical pending state. Redact encoded account tokens
and plaintext passwords from command logs. After the test, require the original
complete masked running/startup baseline to match before proceeding.

For a post-boot loss of all known credentials, the Brocade ICX 6610 Hardware
Installation Guide (53-1003620-05, June 15, 2017, printed page 64) describes serial
boot-monitor password recovery: reset, interrupt boot with `b`, issue
`no password`, boot an image and assign a new password. Printed page 15 identifies
the physical reset button as a software restart, not a factory reset. This
procedure has not been tested here. Its example boots primary flash; the current
verified image is secondary `FCXR08030u.bin`, so do not copy that image-selection
example without checking the installed boot monitor.

No independently controllable switch reset/power path or APC outlet mapping has
been proved. Before importing and rebooting, establish that the operator can
reach the physical reset button, or verify an independent remote reset path.
The operator subsequently confirmed reset-button access on October 9. The
vendor reset procedure remains untested; actual native acceptance is recorded below.

Sources: [Brocade ICX 6610 hardware guide](https://manuals.plus/m/0d8b0bcbb7e6888ac8b9ebaa3ef4274b2544cb0124bf9f9c104d59df778d02be.pdf)
and [RUCKUS lost-password guidance](https://community.ruckuswireless.com/en/discussion/52396/how-to-recover-from-a-lost-password-icx-switches).

## Traffic baseline for the next native restore

At 21:06:46 UTC on October 9, fixed reads from PVE (`192.168.0.188`, `vmbr0`)
passed ICMP and TCP connects to the gateway, PiKVM, Brocade and TrueNAS. PVE's
ICMP and TCP/443 probes to iDRAC failed. A workstation control reached iDRAC on
TCP/22, /80 and /443; PVE's neighbor entry was STALE and its primary link stayed
up. The cause of the source-specific difference is unresolved. No tool was
installed or configuration changed. See
`network_recovery_traffic_baseline_2026_10_09` in inventory.

Repeat the same source/target probes after native restore, require previously
passing paths to remain available, and retain the iDRAC discrepancy separately.
A failed PVE-to-iDRAC probe is already part of the current baseline. These probes
do not establish guest/household traffic, endpoint identity, native credential
recovery or complete forwarding acceptance; those acceptance checks remain open.


## Native import/boot/original-auth acceptance — October 9, 21:35 UTC

The independently decrypted, hash-checked 1,427-byte native file was served
read-only on PiKVM through the owned bounded TFTP service. The actual switch
request appears in the transfer journal, and the serial console acknowledged
startup download completion. Full masked startup/running read-back matched the
baseline before reload. The switch accepted the observed reload confirmation;
no save prompt was presented and no running configuration save was issued.

Serial captured secondary `FCXR08030u.bin`, firmware integrity pass and the
post-boot prompt. At 21:34:44 UTC, strict host-key/password-only checks passed
original root login/enable and original audit reads/configuration denial before
any credential repair; none was needed. Full masked saved/running configuration
SHA256 remained `97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b`.
Same-source PVE probes at 21:35:01 UTC matched the earlier reachability/routes,
including the unresolved PVE-to-iDRAC failure. Existing PoE faults reappeared.
The initial boot clock banner showed 2036; evidence uses workstation UTC.

Owned daemon/filter/read-only mount and remote/local plaintext were removed.
Original serial SCREEN remains alive/detached and the canonical lease released.
See `brocade_native_restore_acceptance_2026_10_09` in inventory. This verifies
the native switch import/boot/original-auth check, with no erased-state or vendor
password-reset claim. Full guest/household forwarding and the separate UDM
restore remain open; Task 7.2 stays unchecked.

## Current post-bond native restore plan — October 10

Select the retained personal Drive download of the post-bond native archive,
SHA-256 `b3dc23ed90c109f02255a582cca8db4b431cd0a877d90a5fb697e91519a9216f`.
Its `brocade-native.cfg` member is 1,405 bytes, SHA-256
`caf6bba74a63ed88246b624c28e876950c3df15c877ceb10d3b6a9de158d0ca9`.
The expected complete masked running/startup baseline is
`8ba673bd4d2c842085b4fba39ff278192352c69926ab0c1c6b1c362edcfac2cd`.
These are a different point from the accepted October 9 native restore.

Use the previously accepted bounded PiKVM transfer and held serial procedure:

1. Decrypt the selected download with the independently recovered key. Verify
   native size/hash, fresh full saved/running equality, original root login/enable
   and audit reads/config denial. Hold the canonical persistence lease with no
   existing pending operation. Refresh serial access and PVE traffic baseline.
2. Serve only that file from an owned read-only TFTP root on PiKVM .250, with
   the existing fixed requester .251 and bounded service. Record the actual
   daemon PID and hashes; bind cleanup to that PID before import.
3. On the held privileged serial console execute
   `copy tftp startup-config 192.168.0.250 brocade-native.cfg`. Require actual
   requester/file transfer evidence and startup download completion. Verify the
   full saved/running baseline over pinned SSH before reboot.
4. Execute `reload`, confirm only the observed reload prompt, and never save
   running configuration. Preserve serial boot evidence including secondary
   image and firmware integrity result. Stop on an unexpected prompt or uncertain
   outcome; retain rescue material and operation phase.
5. Before any credential repair, verify the original root and audit credentials,
   full configuration and the same-source previously passing traffic paths.
   Record current-point acceptance separately. Stop and reconcile if they fail.
6. Verify owned service/filter/mount/plaintext cleanup, remove owned local
   plaintext, then release the lease. Preserve encrypted material and evidence.

This operation reloads the switch and briefly interrupts its attached network
paths. Brocade/R720 work is authorized at any hour; it makes no UniFi writes.
The physical reset-button availability was already confirmed. The current
point remains untested until actual import, boot and post-boot checks pass;
preflight and decryption do not close it or Task 7.2.

## Current post-bond native restore result — October 10

The plan above passed against the exact current point. The switch reported
startup download completion and the PiKVM journal recorded the transfer to .251
at 01:19:06 UTC. Full running/startup read-back matched `8ba673bd...2cd`
before reload and after secondary boot. Firmware integrity passed; original
root login/enable and audit login/reads/config denial passed at 01:27:08 UTC,
without credential repair or a running-configuration save.

PVE probes at 01:27:20 matched the pre-reboot routes, ICMP and TCP results:
gateway, PiKVM, Brocade and TrueNAS passed; the existing PVE-to-iDRAC failure
remained. Existing PoE faults and the incorrect 2036 boot-clock banner remain
recorded. An initial read attempt preceded SSH return and failed before login;
the accepted check ran after SSH became available.

Owned transfer service, firewall rules, read-only mount and remote plaintext
were removed, with unrelated PiKVM rules unchanged. Owned local native plaintext
was removed and the canonical operation lease released. Original serial access
was preserved. See `brocade_post_bond_native_restore_acceptance_2026_10_10` in
`inventory/network.yaml`; earlier custody observations keep their historical
status. Current-point import/boot is now verified. Task 7.2 remains open for
separate UDM recovery and full forwarding acceptance; certificate identity,
physical member tests and Group 5 workload recovery are not established here.
