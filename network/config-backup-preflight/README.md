# Network configuration backup preparation

Task 7.2 requires current encrypted Brocade and UniFi configuration backups and
tested recovery, independent of OpenTofu state. Temporary dedicated Brocade
capture passed on October 9, and the [private artifact helper](../../ansible/network-audit/README.md#private-configuration-artifact-workflow)
implements encrypted local pack/verify. Current operational backup retention,
independent destination recovery and device restore remain separate gates.

On 2026-10-06, the operator selected personal Google Drive for independent
network-backup and UniFi-state copies. The encrypted Brocade archive and fresh
UniFi Local backup were subsequently uploaded through the personal Drive
connector; metadata read-back matched source sizes and showed owner-only
permissions. The returned streamed download link failed with HTTP 403, so
that connector route did not verify remote recovery. Subsequent ordinary
personal Chrome downloads matched both source ciphertext hashes; decryption
with the existing keyring recovered the expected configuration/vendor-file
hashes. See `network_google_drive_upload_2026_10_06` and
`network_google_drive_recovery_readback_2026_10_06` in the inventory.
Opaque UniFi payload contents and actual device restoration remain unverified.
No UniFi OpenTofu state has been uploaded. The operator subsequently explicitly
authorized an unencrypted network-backup recovery key in the same personal
Drive folder. Its downloaded copy matches the export and decrypts both
Drive-retrieved artifacts without a keyring lookup; see
`network_google_drive_key_recovery_2026_10_06` in the inventory. Local staged
and downloaded plaintext key files were removed after verification. The local
GNOME Keyring entry is retained for existing workflows. Drive account access
now protects both ciphertext and its recovery key. This choice
is for Group 7 configuration/state recovery and does not reopen deferred
Group 5 workload backup or second-site provisioning.

The operator has no spare switch/controller hardware. A device restore test
would therefore require a separately planned live maintenance exercise, with
local console access and recovery material available before network loss.
No restore or downtime exercise is authorized by this destination selection.

The [maintenance recovery plan](maintenance-recovery-plan.md) separates switch
and UDM exercises, names the verified artifacts, and defines direct serial/file
transfer, offline recovery material, window, rollback and runtime acceptance.
It is preparation for Task 7.2; no device restore has run.

The [Brocade run sheet](brocade-recovery-run-sheet.md) binds the historical and
current rescue points, separates their account/read-back phases, and lists the
remaining offline-kit, path-exclusion and real LAN transfer prerequisites.
It is not executable admission or restore acceptance.

The fixed [transfer-help inspector](inspect-switch-restore-help.py) now accepts
`--export-help` for the three cancelled startup-config TFTP export queries.
At 15:27:57–15:28:01 UTC on October 9 they verified the installed server-address
and filename branches with unchanged complete configuration baselines. Host and
pinned offline suites each passed 16 tests; Ruff, format, mypy and independent
Python review passed. No transfer was executed. Its default restore-help mode
is retained; see `brocade_export_help_readback_2026_10_09` in inventory.

The [PiKVM LAN transfer-host candidate](pikvm-lan-transfer-plan.md) specifies
separate private staging, fixed address/source/port scope, daemon and firewall
ownership, interruption handling and cleanup. It is not deployed. The installed
LAN lifecycle, harmless switch-originated read and real denied-source test still
need implementation and verification; the isolated rehearsal does not prove them.

The separate [LAN runtime](lan-transfer-host.py) is prepared with a scoped
firewall, private pending records, pidfd-bound daemon handling and a task-owned
read-only bind mount. Its guardian revision passed 59 runtime and 13 invocation
tests on both host and pinned offline environments; the host skipped one
root-only credential-drop test and the pinned root run had no skips. Ruff,
format, mypy and independent Python/security review passed. Real synthetic
processes verify supervisor-loss/deadline handling and owned child reaping;
mount enforcement and daemon behavior on installed PiKVM remain unverified.
Unproven exit retains ownership and blocks dependent cleanup. See
`pikvm_lan_guardian_runtime_preparation_2026_10_09` in inventory. `--serve`
remains closed pending recovery-controller integration and real LAN acceptance.
The [fixed invocation launcher](invoke-lan-transfer-host.py) accepts `--check`
with an explicit `--phase qualification|historical|rescue` and retains complete
observations privately. Its 13 host and pinned tests
and independent reviews passed. The October 9 15:46 UTC actual read-only check
verified the fixed address/direct route, installed dnsmasq/account and free
specified UDP ports; it removed its temporary source stage. See the dated
runtime-preparation and `pikvm_lan_preflight_readback_2026_10_09` inventory entries.
No LAN serving, mount enforcement, filtering test or device restore ran.

The [synthetic LAN qualification plan](lan-qualification-plan.md) separates
fixed laptop reads and real PVE deny probes from switch restore transfers.
Read-only client readiness is recorded in
`pikvm_lan_qualification_client_readiness_2026_10_09`. The file-backed client
primitive and loopback tests prepare protocol checks only; the existing host
runtime still admits neither qualification serving nor public probe execution.
Phase profiles and the memory-source envelope loader are now implemented
locally. Remote SSH dispatch, ready/completion protocol, raw-counter correlation
and owning-controller admission remain implementation gates. No synthetic LAN or switch transfer acceptance is claimed.

The [fixed recovery snapshot verifier](verify-switch-recovery.py) accepts only
`--phase preflight`, `historical-staged`, `historical-booted`, `rescue-staged`
or `rescue-booted`. Each selects the dated run-sheet pair and identity; it sends
only `show version`, `show running-config` and `show configuration` with strict
host-key verification, complete-response validation and private evidence.
Eleven pinned offline tests, Ruff, default mypy and independent Python review
passed. At 11:52 UTC on October 9 its dedicated-audit `preflight` matched both
current configuration hashes; see `brocade_phase_preflight_readback_2026_10_09`
in inventory. No historical phase, transfer, reload or restore ran. Snapshot
matching remains separate from operation receipts and write admission. The
standalone lock rejects pending persistence; its snapshot receipt does not
establish a stateful recovery workflow or complete serial capture.

The [native persistence adapter](native-trunk-persistence.py) requires its injected
save callback to wait for the final FastIron flash completion before returning.
`Write startup-config done.` and the first EXEC prompt precede asynchronous
`Flash Memory Write (8192 bytes per dot) .`, `Copy Done.` and a fresh EXEC prompt.
Capture the owned log offset before the once-only dispatch and use
`wait_save_completion` with a custody-checked checkpoint and the existing absolute
deadline. Keep the serial outcome unknown on missing or malformed completion;
block read-back and repeat saves. This offline correction does not establish
live admission or replace independent running/startup acceptance.

The [owning recovery controller](brocade-recovery-controller.py) now integrates
only the read-only preflight under one canonical ledger lock, held through
capture, session closure and private receipt creation. At 16:05 UTC on October 9,
the fixed dedicated-audit invocation matched both current configuration hashes;
seven raw captures and eight source bindings were independently verified. Ten
host and pinned offline tests, static checks and independent Python/security
reviews passed. See `brocade_owning_preflight_readback_2026_10_09` in inventory.
Qualification and restore modes remain closed; read-only integration does not
establish the future write workflow's pending record, serving or restore gates.

The [SCREEN logfile-getter rehearsal](rehearse-screen-logfile.py) creates only
an owned synthetic session in a fresh private socket directory. It attaches an
80×24 blank virtual display, reads the nondefault logfile setting through that
display's PTY, detaches normally and reattaches to check the setting is preserved.
The synthetic child must survive both detaches, including with `autodetach off`.
It never selects the existing PiKVM session or opens the serial device. A
separately built upstream SCREEN 5.0.2 fixture passed this lifecycle on October 9;
that binary is not an attestation of PiKVM's custom build. Existing-session
attachment, atomic display routing and physical serial control remain unverified.
The first failed fixture is retained separately; its exact failure cause remains
unproven. The script rejects a getter mismatch rather than accepting partial text.
The final revision passed ten host tests with warnings treated as errors, Ruff,
default mypy and independent Python review. The host run includes the real
synthetic lifecycle and an injected cleanup failure; it is separate from pinned
execution-environment tests and from any installed PiKVM test.
See `screen_logfile_getter_rehearsal_2026_10_09` in inventory for dated source
bindings; the private archive retains success and failure receipts separately.

The [PiKVM serial settings inspector](inspect-pikvm-serial.py) is a dated,
fixed-owner diagnostic for the observed SCREEN process, FTDI adapter and kernel.
It duplicates SCREEN's existing descriptor and calls only `tcgetattr`; it never
opens the TTY, reads terminal bytes, sends input or changes settings. Linux
documents [descriptor duplication](https://man7.org/linux/man-pages/man2/pidfd_getfd.2.html)
and [attribute reads](https://man7.org/linux/man-pages/man3/tcgetattr.3.html);
the aarch64 syscall number is bound to the retained
[Linux v6.12 table](https://raw.githubusercontent.com/torvalds/linux/v6.12/scripts/syscall.tbl).
Nine pinned offline tests, Ruff, default mypy and independent Python review
passed. A strict-SSH read at 12:02 UTC on October 9 observed 9600 baud, 8N1,
`CRTSCTS=false`, `IXON=true`, `IXOFF=false`, `CLOCAL=true`, `HUPCL=false`.
See `pikvm_serial_settings_readback_2026_10_09` in inventory. This establishes
the existing settings only; privileged control, flow-control behavior, full
serial capture and outage independence remain unverified. Owner, adapter or
kernel drift requires fresh inspection and review, not a fallback TTY open.

The [fixed SCREEN hardcopy inspector](inspect-pikvm-screen.py) copies the
existing serial window's display and retained history into a private file,
without terminal input, attachment or logging changes. Nine pinned offline
tests, Ruff, default mypy and independent Python review passed. At 12:17 UTC on
October 9 it retained 6,174 bytes and cleaned both its hardcopy and temporary
source directories; see `pikvm_screen_hardcopy_readback_2026_10_09` in inventory.
The display repeats the [known PoE module fault](../../docs/brocade-poe-rca.md)
and has no identifiable final prompt. Its 100-line history is a bounded display
snapshot, not a complete command stream or evidence of present liveness.

The installed Screen 5.0.2 manual and
[upstream source](https://ftp.gnu.org/gnu/screen/screen-5.0.2.tar.gz) distinguish
hardcopy from future-output logging. Detached remote queries cannot retrieve
the existing logfile template; do not guess its default or issue `logfile flush`
without seconds. The displayed getter also clips text and removes control bytes,
so it cannot prove an unknown original template exactly. The installed PiKVM
binary is stripped and exposes no named `screenlogfile` symbol.

The [detached capture helper](pikvm-screen-capture.py) deliberately adopts a known private destination
after proving window 0 is not logging. It uses detached commands rather than a
display attachment, preserving the existing serial reader and avoiding failed
detach hazards. This is a scoped change to the logging template, not restoration
of its unknown prior value. Initial logging state, the owned file descriptor,
deadline, log-off and cleanup require verified read-back. Unknown timestamp
settings prevent a raw-UART identity claim. The bounded installed-host capture
passed on October 9; full command capture, privileged control and device restore
remain unverified.
Its `--check` action observes the fixed owner, binary, window and descriptors;
`--capture` adds a fixed ten-second logging interval owned by a detached local
process. An unresolved pending marker prevents another capture. The helper
retains private receipts and files; successful cleanup means logging is OFF and
its descriptor is closed, not that the prior template has been restored.
The one-MiB read/rejection limit is not a hard filesystem size cap, and command
cleanup can extend beyond the capture deadline. Synthetic tests use an owned
upstream session with timestamps explicitly disabled; they do not establish
byte identity on the installed PiKVM build. See
`pikvm_detached_logging_preparation_2026_10_09` in inventory for actual dated
metadata. Nineteen host and nineteen pinned, network-disabled tests passed, with warnings
treated as errors and no pinned skips; Ruff, default mypy and independent Python
review also passed. See `pikvm_detached_capture_rehearsal_2026_10_09` for frozen
source bindings and synthetic evidence.

The [fixed invoking controller](invoke-pikvm-screen-capture.py) pins the helper,
serial inspector and accepted SSH key, checks the current owner before capture,
and validates private runtime receipts before removing staged sources. Fourteen
host and fourteen pinned tests passed, with no skips, alongside Ruff, default
mypy and independent Python review. At 13:48 UTC on October 9 its live check
and ten-second capture passed: 256 bytes were retained, logging was observed ON
then OFF, the owned logfile descriptor closed, and the runner terminated with
no pending marker. A separate 13:49 UTC check confirmed logging OFF. Temporary
sources and local launcher sessions were cleaned; private remote runtime/log
files and the deliberately adopted destination remain retained. The output has
known PoE reset noise and no identifiable command prompt. See
`pikvm_detached_capture_readback_2026_10_09` in inventory. Clean privileged
serial control, complete command-response capture and outage independence are
the next acceptance work; this does not close Task 7.2.

The subsequent `--probe-prompt` revision sends one fixed Ctrl+C byte after
logging ON and ownership checks; it sends no Enter, command or credential and
never repeats uncertain input. Twenty-four helper and fifteen controller tests
passed both on the workstation and in the pinned network-disabled image;
Ruff, default mypy and independent Python review passed. The earlier capture
receipts retain their original sources and hashes.

At 14:09 UTC on October 9 the single attempt retained 271 bytes beginning with
`^C` and `headwater#`, immediately followed by PoE messages. The strict classifier
reported `unknown` because the prompt and noise share a line; this is a manual
observation of privileged prompt text, not a clean final prompt or complete
command response. Logging OFF, descriptor closure, unchanged owner/settings,
runner termination, pending clearance and staged-source cleanup passed. A
separate 14:11 UTC check confirmed logging OFF. Private runtime and log files
remain retained. See `pikvm_prompt_probe_readback_2026_10_09` in inventory.
The next step is a reviewed fixed read-only command capture that handles this
observed interleaving; no command, authentication or restore ran in this probe.

The later `--show-version` candidate passed 28 helper and 16 controller tests
on the workstation and in the pinned image, plus static checks and independent
Python review. Its 14:25 UTC live attempt qualified the cancellation response,
sent the fixed read once and advanced one pager, but timed out without complete
response acceptance. The 2,165-byte log has missing text and incomplete pager
erasure. Logging OFF, unchanged owner/settings/descriptors, child termination
and pending clearance passed; a separate 14:29 UTC check confirmed logging OFF.
Failed staged sources and private runtime remain retained.

The receipt exposes a capture-design defect: 255 OFF/ON checkpoints created
logging gaps while SCREEN continued receiving output. Missing chunks coincide
with saved prefix boundaries. Version-matched GNU source logs only while its
logger is open; reopening cannot backfill these gaps. This explains capture
loss without establishing a physical UART fault. See
`pikvm_show_version_failed_readback_2026_10_09` in inventory. This revision
does not qualify complete serial capture. The correction must keep the owned
logger ON uninterrupted, observe bounded append prefixes while waiting for the
existing flush behavior, and stop logging only for final cleanup and read-back.

The continuous-logging correction passed 32 helper and 16 controller tests
on the workstation and in the pinned image, static checks and independent
Python review before one live retry at 14:49 UTC. Its 1,552-byte capture retains
the expected firmware, model, full pager erasure and final prompt. Sixteen
inode-bound prefix observations matched the final file; logging stayed ON
through the command and OFF occurred only during cleanup. Unchanged owner,
settings and descriptors, terminal runner and cleared pending marker passed.
The attempt remains failed: its parser rejected a leading space on the exact
final status line. The later correction passed 33 helper and 16 controller tests in both
environments, static checks and independent review. It permits horizontal
whitespace only before that line and accepts these retained bytes offline. This is not a new
successful live invocation or full configuration capture. See
`pikvm_show_version_continuous_readback_2026_10_09` in inventory.

A separate owned upstream SCREEN fixture retained all 20,480 synthetic bytes
with continuous logging; a deliberate OFF interval lost 2,816 bytes. Its own
flush and timestamp settings differ from the unmodified PiKVM session, so it
proves the mechanism in that fixture, not physical UART fidelity. Earlier failed
captures and source revisions remain retained. A separate read-only after-check confirmed logging OFF, and the owned
launcher jobs and scratch were cleaned. The next live read should use the
reviewed whitespace correction; configuration capture, independent rescue,
transfer acceptance and both device restores remain open.

The fresh 14:56 UTC invocation using the final reviewed parser passed. It
retained a complete 1,552-byte version interaction, qualified cancellation,
advanced one exact pager and returned to the privileged prompt. Logging stayed
ON until final cleanup; the controller verified the complete response, runner
termination, pending clearance and source cleanup. A separate check confirmed
logging OFF, and owned launcher sessions and scratch were removed. See
`pikvm_show_version_accepted_readback_2026_10_09` in inventory. This qualifies
that fixed serial read only. Full running/startup capture, independent rescue,
transfer acceptance and both device restores remain open.

The fixed `--configurations` mode qualified cancellation, sent only
`show running-config` then `show configuration`, and advanced four exact pagers
for each read at 15:10 UTC. Both complete responses passed final flushed-log
checks. Their normalized 1,363-byte configurations match each other and the
saved rescue baseline exactly. The raw 5,472-byte log and canonical contents
remain private. The controller binds source, command order, raw segments and
hashes while trusting the frozen helper's grammar. Separate root verification
rederived canonical contents from both raw segments with the existing baseline
canonicalizer and obtained the same hashes.

The revision passed 36 helper and 17 controller tests on the workstation and
in the pinned image, static checks and independent Python review. Logging stayed
ON across both reads; 57 prefix observations match the final log. Cleanup,
runner termination, pending clearance and source removal passed. A separate
check confirmed logging OFF and owned launcher jobs and scratch were removed.
See `pikvm_configuration_capture_readback_2026_10_09` in inventory. This
qualifies the two configuration responses and dated saved-state equality;
physical UART byte identity, outage independence, transfer and device restore
remain unverified. The bounded mode has a 120-second deadline, 32 pagers per
command and a 1 MiB total log cap, with no retry after uncertain input.

The [fixed switch restore-help inspector](inspect-switch-restore-help.py) now
requests four fixed EXEC help queries without a line terminator, cancels each buffer,
and checks full configuration before/after under the existing private lock.
Twelve pinned offline tests and independent Python review passed for the current
extension. The original three-query revision also had independent security review.
Its first October 9 actual read confirmed the TFTP/startup-config/server-address help
surface with unchanged running/startup and sixteen private captures. It did not
transfer a file, reload, configure an address or test rescue/restore. The initial
container launch omitted interactive stdin and stopped before authentication;
that failure remains separately retained. The corrected launch and exact image
are in `inventory/local/brocade-restore-help-2026-10-09/`. This is configuration
recovery preparation only; it introduces no Group 5 workload backup.

A second read at 11:16 UTC added the fixed query
`copy tftp startup-config 192.168.0.250 ?`. Installed help returned
`ASCII string   File name`; all four queries were cancelled and six complete
baseline reads again matched. Eighteen private captures, frozen source/tests,
launch receipts and hashes are in
`inventory/local/brocade-filename-help-2026-10-09/`. Twelve focused tests passed
in the pinned network-disabled image; independent Python review approved the
extension. This verifies the filename argument only, not server reachability,
a file transfer, reload behavior, address recovery or a device restore.

At 11:22 UTC the unchanged dedicated-audit collector refreshed the recovery
path's full configuration and interface table: VE 1 Up, uplink `1/3/1`
Up/Forward at 10G/PVID 1 and `mgmt1` Down. Running/startup still match the
accepted baseline. The exact six-command receipt and ten raw captures are in
`inventory/local/brocade-recovery-path-read-2026-10-09/`. In-band VLAN 1/VE 1
addressing is observed; TFTP reachability under the rescue state and outage
independence remain unverified.

At 11:29 UTC the [fixed address-help inspector](inspect-switch-address-help.py)
verified the existing VE 1 prompt and six cancelled address/inverse help queries.
The exact dotted-mask address and `no` forms offer `<cr>`; neither was executed.
Six full before/after configuration reads matched. Twenty-one combined offline
address/restore tests and independent Python review passed. Its 26 private
captures and exact receipts are in
`inventory/local/brocade-address-help-2026-10-09/`. This closes installed help
syntax preparation; address/inverse execution and recovery remain unverified.

The 2026-10-06 Brocade root Telnet inspection obtained clean local running and
startup captures; canonical configuration contents match after terminal-control
rendering. Their private raw/canonical manifests and hashes are linked from
`brocade_telnet_capture_readback_2026_10_06` in `inventory/network.yaml`.
The real captures and canonical manifest were subsequently encrypted using
GPG/AES256 with a separate network-backup key in GNOME keyring. Retained
ciphertext readback, exact local decryption using the retrieved key, and
wrong-key rejection passed. See `brocade_encrypted_configuration_readback_2026_10_06`
in the inventory. The artifact is also retained in personal Google Drive,
with remote byte recovery verified as described above. Device restore, current complete UniFi payload coverage, and a dedicated
Brocade audit identity remain unverified.

The keyring definition is `service=homelab-network-config-backup`,
`purpose=configuration-envelope`, `version=1`. Keep its value out of commands,
logs, and Git. It is separate from Proxmox state and host-bundle keys. Loss of
the workstation/keyring is not covered by the current local decryption test;
the downloaded Drive recovery key now decrypts both remote artifacts without
consulting that keyring.

`check.sh` rehearses the existing host-bundle GPG/AES256 envelope pattern using
synthetic running/startup text and random bytes. Run it with Bash on the
break-glass workstation. It creates an ephemeral key and isolated GPG home,
encrypts a synthetic archive, verifies a byte-identical local copy and exact
decrypted contents, and requires wrong-key and truncated-envelope rejection.
Secrets are supplied by file descriptor; no persistent keyring value is used
or created. Its own temporary data and agent are removed on exit.

```sh
bash network/config-backup-preflight/check.sh
```

A successful `check.sh` run proves local envelope behavior only. The copy is on the same
workstation, not an independent receiver. No current network export, automation
authentication, controller backup format, device restore, or independent key
recovery is tested. Rejected decryption can produce partial plaintext before
failure; it must be discarded, never promoted to a recovery artifact.

## Isolated transfer-host rehearsal

[transfer_host_rehearsal.py](transfer_host_rehearsal.py) checks installed Linux
TFTP capability using public synthetic files in a fresh network namespace. It
requires root, Python, `unshare`, `ip`, `nft`, `ss` and dnsmasq. Stage a reviewed,
hash-verified copy in a private directory on the transfer host and run:

```sh
python3 -B transfer_host_rehearsal.py --rehearse
```

The helper accepts no LAN bind address, switch target or backup input. It checks
isolation before changing loopback/firewall state, verifies dnsmasq's actual
unprivileged identity, tests complete TFTP reads and rejections, removes owned
processes/files and compares fresh normalized host observations. Failure emits
bounded JSON diagnostics and never admits serving or cleanup. Keep the receipts
private; cleanup under arbitrary SIGKILL or host failure is not guaranteed.

The October 9 corrected source passed 36 pinned offline tests and the actual
PiKVM isolated rehearsal. Earlier failed attempts remain in inventory with
source hashes. This establishes host preparation only; actual LAN/switch
transfer, addressing-loss recovery, independent rescue access, disconnected
laptop kit and device restore remain open in the
[maintenance plan](maintenance-recovery-plan.md).

## UniFi recovery scope and access

Ubiquiti distinguishes System Config Backups (OS, application, and device
configuration) from Network-only backups (Network settings and device
configuration). For this UDM SE, prepare a System Config Backup for console
recovery; a Network-only `.unf` export is an additional application artifact,
not a replacement for console configuration. Protect recordings are not moved
by configuration migration. These are documented format/scope distinctions,
not verification of the contents of the lab's listed recovery points.

Cloud system backups belong to the Cloud Gateway Owner's UI account, and
Ubiquiti documents Owner-only management of them. Keep `homelab_audit` at
Network View. Its successful object GETs do not establish backup access;
do not widen it to Owner to make the export job work. Until a supported scoped
capture route is proven against this release, the Owner's existing UI session
can provide an operator-controlled export step, with AAP handling only the
verified encrypted artifact and retention. This is a proposed capture boundary,
not a tested automated workflow.

The documented recovery interface accepts a cloud recovery point or uploaded
file and offers all-configuration or selected application/settings restoration.
A test must record the scope actually selected and verify the corresponding
restored state. No factory reset, migration, device forgetting/re-adoption, or
production restoration is part of this preparation. Task 7.2 needs an approved
compatible test target or a separately planned live recovery exercise; a listed
cloud entry and successful envelope test cannot satisfy that acceptance.

The 2026-10-06 lab inspection found three Local and 21 visible Cloud entries,
with source selection verified; export contents and timezone remain unknown.
See `unifi_backup_source_readback_2026_10_06` in `inventory/network.yaml`.

A later Owner UI inspection downloaded the existing Local row labeled
`Oct 3, 06:54`: Chrome reported a complete 456,752-byte `.unifi` transfer.
The private artifact is opaque binary; its scope, vendor encoding, and
inclusion of the latest controller changes are unverified. A GPG/AES256
envelope using the separate network-backup key passed retained ciphertext
readback, exact local archive decryption, recovered vendor-file hash comparison,
and wrong-key rejection. The newly downloaded source and unenveloped private
copy were removed after verification. See
`unifi_backup_download_encryption_readback_2026_10_06` in the inventory.
That existing-point download generated no new backup and performed no restore.
It proves receipt and local artifact
encryption/recovery only; it does not close current-backup, independent custody,
or version-compatible device-restoration acceptance.

The Owner UI subsequently created a fresh Local snapshot at
`2026-10-06T21:40:48.919Z` (`Oct 6, 17:40`). The backup-now POST returned 204,
and the new row appeared in the successful Local list. Server metadata reports
timezone `America/New_York`, firmware `6.0.11`, successful Network
`10.6.106-36011-1`, Protect `7.2.105`, and Innerspace `1.4.1` captures, plus the
users service. These are controller-declared metadata, not decoded payload
verification. The selected snapshot ID matches the download request and the
filename. Chrome reports a complete 463,216-byte `.unifi` file; the list reports
463,742 bytes. The 526-byte difference equals the compact metadata JSON size
plus one line feed, which is consistent with separate metadata accounting.
That is an inference; server file-layout semantics and payload completeness
remain unverified. The private size-accounting note is linked from inventory.

The fresh file and its manifest were encrypted using the separate network key.
Retained readback, exact archive decryption, vendor-file hash recovery, and
wrong-key rejection passed. Newly created unenveloped copies were removed after
verification; the older encrypted October 3 artifact remains retained.
See `unifi_current_backup_readback_2026_10_06` in the inventory.
No network settings changed and no restore ran. Task 7.2 stays open for vendor
payload/size semantics, device recovery, and dedicated switch audit access.

### Sources

- [Ubiquiti: Backups and Migration in UniFi](https://help.ui.com/hc/en-us/articles/360008976393-Backups-and-Migration-in-UniFi), checked 2026-10-06.

## Capture and acceptance contract

1. Verify exact switch/controller identity and version, plus dedicated read-only
   credentials and complete, non-paged capture behavior. Brocade running and
   startup configurations must both be complete; a historical transcript is
   not a current configuration backup.
2. For UniFi, distinguish downloading an existing supported recovery backup
   from generating one. Backup generation is a controller operation, not a
   read-only health query. Verify the supported endpoint/UI, identity capability,
   version/format compatibility, and included application/settings scope before
   implementing it. Object GETs and OpenTofu state are not controller backups.
3. Stream or handle exports in private scratch, with strict error propagation,
   then encrypt using a separate network-backup key outside Git. Do not reuse
   state or host-bundle keys. Determine custody and independently recoverable
   key/ciphertext destinations before claiming recoverability. The operator
   has explicitly accepted unencrypted recovery-key custody beside encrypted
   network artifacts in owner-only personal Drive; preserve that account boundary.
4. Record timestamp, source identity/version, capture method, expected members,
   ciphertext hash/size, and permissions in private evidence. Keep plaintext
   addressing, configuration, password hashes, and key material out of logs and
   repository artifacts. Preserve the previous verified recovery point.
5. Read the retained ciphertext back from the actual destination, verify its
   hash, decrypt with recovered key material, and validate the real export's
   required contents. This verifies artifact recovery, not device restoration.
6. Prove the version-compatible restoration procedure on a real approved test
   target or through a separately approved device recovery exercise with tested
   rescue access. Record restored read-back and management/path acceptance;
   do not run a live restore merely to validate this document.

AAP owns the eventual capture, retention, health, and recovery jobs. Keep the
read-only audit job, backup-generation operation, and disruptive restore job
separate. Only the tested capture/restore workflow can close Task 7.2; this
offline rehearsal cannot unlock network writes or Group 5 data promotion.

The [offline-kit preparation record](offline-kit-preparation.md) separates the
locally copied ciphertexts/documents and installed tools from plaintext staging,
credential readiness, actual disconnect and device restore acceptance.

The October 9 fixed qualification client passed 15 tests on both host and the
network-disabled pinned execution image, plus Ruff formatting/lint, default
mypy and independent Python/security reviews. Receipts bind the current sources,
frozen copies and terminal logs. Late responses retain arrival evidence without
protocol acceptance; timeouts cannot establish filter denial. See
`pikvm_lan_qualification_client_preparation_2026_10_09` in inventory and the
[qualification plan](lan-qualification-plan.md). The authenticated memory-source
adapter, runtime phase profiles and owning-controller admission are still
unimplemented. No LAN qualification or device restore ran; Task 7.2 remains open.

The latest October 9 phase/runtime revision passed 77 host tests (one root-only
skip) and 77 pinned-root tests without skips; the client/envelope revision passed
24 tests in each environment. Static checks and independent Python/security
reviews passed for both. See `pikvm_lan_phase_runtime_preparation_2026_10_09` and
`pikvm_lan_client_envelope_preparation_2026_10_09`. Earlier dated records retain
their original source revisions. Installed phase checks, remote dispatch, owner
ready/completion, real packet/counter correlation and device restore remain open.


On October 10, a fresh supported Local snapshot at 19:12 UTC was downloaded
over normal TLS and encrypted with the separate network-backup key. Owner-only
Drive metadata, exact remote ciphertext, authenticated decryption using a freshly
downloaded recovery key, strict archive members and manifest, and exact vendor
file hash recovery passed. Owned plaintext copies were removed after acceptance.
See `unifi_current_backup_independent_recovery_2026_10_10` in inventory. The list
reports 465630 bytes while the downloaded file contains 465104 bytes; the
526-byte difference remains unresolved. No native payload validation or UDM
restore is claimed.

On October 14, the visible UDM SE backup manager confirmed a new full-scope Local
snapshot at `02:39` America/New_York. People, Network, Protect, InnerSpace and
UniFi OS Settings were visible in the row's scope titles. The 481,824-byte
native `.unifi` file was encrypted with AES-256 OpenPGP and uploaded to the
owner-only recovery folder. A normal Chrome ciphertext download matched the
upload, and the separately downloaded 65-byte Drive recovery key decrypted it
to the exact native source. See
`unifi_post_cutover_full_scope_backup_custody_2026_10_14` in inventory and the
[maintenance recovery plan](maintenance-recovery-plan.md). This supersedes the
October 10 snapshot as the selected UniFi exercise source; create and recover a
separate fresh rescue point immediately before any authorized restore. Payload
decoding, Safe Mode behavior and actual device restore remain unverified.

## Retired historical controller tests

`conftest.py` skips collection of four controller test files whose source pins
no longer match their revised dependencies. Their drift guards still fire; the
tests stay retired until the controllers are re-reviewed and re-pinned. See the
list and reason in [`conftest.py`](conftest.py).
