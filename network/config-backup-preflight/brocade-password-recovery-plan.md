# Brocade privileged-password recovery preparation

Status: contingency only; **not required for current access**, superseded by
verified local-account enable authentication on 2026-10-07 (local date).
No reboot, password replacement or reset occurred. `enable` prompts for
`User Name:` before `Password:`; entering `root` followed by its saved keyring
credential reached `headwater#`. A read-only SSH configuration query passed and
`exit` restored `headwater>`. The retained October 6 startup configuration has
`aaa authentication enable default local`, matching this observed sequence.
The earlier password-only attempts do not establish that either supplied value
was rejected as a password. No further guessing or recovery execution is needed.
See `brocade_local_enable_authentication_verified_2026_10_07` in inventory.

The remaining sections preserve an unexecuted future contingency. They are not
an execution-ready plan or Group 7 acceptance evidence. Any future credential
change would also require secret-safe console handling and fresh encrypted
configuration recovery points; command echo and configuration captures may
contain secrets.

## Target and preserved configuration

Target: ICX6610-48P, `headwater`, current read-back FastIron `08.0.30uT7f3`.
Fresh serial `show flash` confirms `FCXR08030u.bin` / `08.0.30uT7f3` in
**secondary**, older `FCXR08030t.bin` / `08.0.30tT7f3` in primary, and boot
monitor `10.1.00T7f5`. Read-only `show boot-preference` reports configured
`Boot system flash secondary`; default order is primary, then secondary.
Refresh both observations before any future reboot.
Keep VLANs, ports, routing, startup configuration and both firmware images.
A factory reset is outside this proposal.

The ICX6610 installation guide and FastIron 08.0.30 security guide describe
lost-password recovery through serial: reboot, interrupt startup with `b`, use
boot-monitor `no password`, boot a flash image, then assign a new password.
Their example boots primary. Do not copy that primary example onto this target:
it would select the recorded older image. Obtain release/boot-monitor-matched
secondary-image syntax and verify the selected slot before proceeding.
Boot-monitor bypass is temporary access, not proof that a replacement password
has been persisted or that all other login methods are unchanged.

## Before the maintenance window

1. Verify current serial framing, a responsive prompt and uninterrupted PiKVM
   control. UniFi reports laptop and PiKVM paths through the 24-port switch/UDM,
   bypassing Brocade; remote serial user-exec read has passed. PoE diagnostics
   interleave. Ensure the boot interruption can be seen and controlled despite
   that noise. Preserve the existing detached screen session.
2. Refresh read-only image-slot/boot-preference evidence and running/startup
   captures. Compare to the encrypted off-host backups. Resolve any unsaved
   configuration difference before reboot; do not blindly save or discard it.
3. Retain the exact guide pages offline. Verify current boot-monitor version,
   supported bypass and secondary boot commands, and the privilege-password
   replacement syntax for this release. If any is uncertain, stop preparation.
4. Prepare a new enable credential in the approved private secret store. Keep
   its value out of argv, logs, repository and terminal captures. Treat the
   existing root login credential according to the observed local AAA sequence;
   do not assume a separate enable password.
5. Agree on a bounded outage window, R720/NAS workload handling and a fallback
   if the serial boot prompt is missed. PiKVM and laptop stay at their locations.
   Switch forwarding and Brocade-powered devices may be interrupted even though
   the observed rescue network bypasses it. Do not reset power, reboot, erase
   startup or enter recovery merely to test this document.

## Proposed execution and read-back

After the exact commands and window are reviewed and execution is authorized:
reboot the switch using the agreed method, interrupt startup on serial, apply
only the documented temporary password bypass, boot the verified current
secondary image, and regain privileged CLI. Replace only the required enable
credential. Compare complete configuration before persisting; the intended
semantic delta is the credential change alone. Use release-matched save/read-back
steps, then reauthenticate in a fresh session with the new enable credential and
verify existing root login still behaves as intended. Verify forwarding and
R720/NAS reachability, versions, boot preference and unexpected configuration
changes. Decide separately whether another reboot is needed to test persistence.

If boot control, image identity, parser output or configuration comparison is
uncertain, stop and use the prepared rescue decision. Do not erase configuration,
flash firmware, change AAA policy or factory-reset as an improvised workaround.
This credential exercise does not close device-restore or Group 7 gates.

## Sources

- [Brocade ICX6610 installation guide, password recovery page 64](https://www.manualslib.com/manual/1213336/Brocade-Communications-Systems-Icx-6610.html?page=64)
- [Brocade FastIron 08.0.30 security guide, recovery section page 38](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-securityguide.pdf)

These are vendor-authored manuals hosted by mirrors. Relevant cached extracts
were inspected; the 08.0.30 PDF fetch later timed out. No complete offline kit or
secondary boot-monitor syntax verification is claimed.
