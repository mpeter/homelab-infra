# Brocade switch

AAP owns switch inventory, configuration backups, approved changes, verification,
and rollback. The desired configuration is expressed as reviewed variables and
templates after the current running configuration has been captured and
normalized.

## Compatibility gate

Before write access is enabled:

1. Record the exact model, FastIron/ICX firmware, boot image, stacking state,
   license state, SSH algorithms, and console recovery procedure.
2. Run read-only commands from a pinned Brocade execution environment.
3. Test privilege escalation and configuration parsing against captured output.
4. Back up both running and startup configuration and prove restoration through
   the rescue path.
5. Approve write-capable AAP job templates only after a lab-safe change and
   rollback both succeed.

The old `community.network.icx` platform support may be pinned only inside this
execution environment. The
[`community.network` repository](https://github.com/ansible-collections/community.network)
is archived and its
[`icx_config` module](https://docs.ansible.com/projects/ansible/10/collections/community/network/icx_config_module.html)
is deprecated, so compatibility is a fact to prove and monitor. If it fails,
use maintained
[`ansible.netcommon` CLI primitives](https://docs.ansible.com/projects/ansible/latest/collections/ansible/netcommon/)
through a tested adapter rather than patching the shared AAP environment.

### Workstation preflight — 2026-10-06

An isolated scratch install of `community.network` 5.1.0, `ansible.netcommon`
8.6.2, and `ansible.utils` 6.1.0 under Ansible Core 2.21.4 loaded the ICX
cliconf documentation, `network_cli`, and `cli_command`. Ansible emits the
ICX collection's deprecation warning; upstream archived the collection on
2026-01-05. This only verifies plugin discovery and documentation metadata. It
does not validate a containerized execution environment, transport, command
pagination, or behavior against FastIron 08.0.30uT7f3. The workstation's
Ansible Python has neither `paramiko` nor `ansible-pylibssh` installed, and the
two strict SSH attempts recorded in `inventory/network.yaml` did not reach a
command. No candidate collection was added to the general environment or the
repository, and no live switch command was run for this preflight.

The subsequent [Brocade-only image preflight](../../ansible/execution-environments/brocade/README.md)
built a pinned candidate and passed offline version/plugin checks, including
negative controls for missing plugins and mismatched Python packages. It did
not contact the switch or establish live compatibility.

Keep task 7.4 open. Before accepting this candidate,
check the host key without auto-adding it; prove read-only authentication;
verify pager handling and the fixed `show` command set against this firmware;
and test the parser against complete captured output. The write, backup, and
recovery jobs remain gated on task 7.2 and the tested console rescue path.

## Initial adoption boundary

Port `1/2/2` is the known active R720 path. Its access/PVID behavior remains
unchanged until the second link, Proxmox bond, VLAN trunk, management reachability,
and switch rescue path have been tested. Early automation is read-only and
backs up configuration; the first write should be a reversible description or
unused-port change.

## Serial access readback — 2026-10-06

The authenticated PiKVM terminal now reaches `headwater>` through a root-launched
9600-baud serial session. `show ip ssh config` reports SSH enabled and RSA 1024.
Known PoE fault/reset messages interleave with serial output; that capture
was not accepted as a complete configuration backup.

The [FastIron 08.0.30 Security Configuration Guide](https://support.ruckuswireless.com/documents/1470-fastiron-08-0-30-security-configuration-guide)
documents server-key type/size in `show ip ssh` and `show ip ssh config`;
these are not a fingerprint comparison. `show ip client-pub-key` concerns
authorized client keys. The guide describes the server public key as readable,
but the reviewed command surface supplies no serial public-key export command.
Live `show ip ssh ?` lists `config` and `<cr>`. Preserve the exact-key uncertainty;
do not label an algorithm/size match as verification of a network-presented key.
See `brocade_serial_access_2026_10_06` in `inventory/network.yaml`.

## Clean local configuration capture — 2026-10-06

The previously authorized root Telnet route returned `show version`,
`show running-config`, and `show configuration` on the management LAN. Both
configuration reads advanced four pager prompts and returned to the switch
prompt with version/end markers, no command errors, and no observed PoE
interleaving. Canonical running and startup files match byte for byte after
rendering terminal carriage returns/backspaces and excluding blank pager rows.
The raw and canonical files remain ignored, private, and mode `0600`.
See `brocade_telnet_capture_readback_2026_10_06` in `inventory/network.yaml`.

No switch configuration changed. Root is not a dedicated read-only identity,
and Telnet does not verify the SSH host key. The real captures now have an
encrypted workstation artifact with exact local decryption verified using a
separate keyring key; see `brocade_encrypted_configuration_readback_2026_10_06`.
Independent retention/key recovery and device restoration remain untested;
Task 7.2 stays open.


## Prepared read-only audit job — 2026-10-07

The [audit candidate](../../ansible/network-audit/README.md) supplies a guarded
private launcher, fixed three-command playbook and exclusive capture writer.
Eight tests and syntax validation passed in the pinned image with networking
disabled. Root, missing prerequisites, unsafe paths and inherited PATH are
rejected before transport or capture. Required operator attestations do not
establish server-key identity or audit privileges. Live SSH/pagination and AAP
injection/entry-point acceptance remain unverified; no live audit ran. Capture
completeness, encryption and device restoration remain separate gates.

## Audit account bootstrap preparation — 2026-10-07

The [desired identity](audit-identity.yaml) and [bootstrap plan](audit-identity-plan.md)
prepare a dedicated local privilege-5 account, preserve root/local AAA, require
private secret handling and complete capture/denied-configuration acceptance,
and keep exact SSH-key verification open. Neither account nor credential was
created. Correct username-then-password serial enable authentication now works
with the saved root credential; password recovery is not required. Tasks 7.2
and 7.4 remain open.

## Persistent audit identity and configuration recovery — 2026-10-09

The dedicated privilege-5 audit identity is now verified in matching running and
startup configurations. The guarded save exercised deliberate removal and
original-state recovery first. A later save attempt returned uncertainty when a
fresh SSH session supplied no initial prompt; the reason for that empty response
remains unknown. The reviewed read-only reconciliation verified exact persisted
state, fresh root control and audit authentication/reads/denial, then cleared the
pending guard without another save or account removal.

A complete operational Ansible capture was encrypted and retained in the existing
personal Drive network-recovery folder. The actual destination ciphertext and
separately stored recovery key were downloaded; authenticated offline decryption
and content checks reproduced both accepted configuration hashes. Temporary
plaintext key material was deleted. This verifies configuration-artifact recovery,
not a device restore or deferred Group 5 workload recovery. See
`brocade_stable_audit_and_drive_recovery_2026_10_09` in inventory. Task 7.4 remains
open for executable generic preview/apply/verify/rollback jobs; Task 7.2 still
requires its actual device-restore gates.


The later October 9 native restore passed actual startup transfer, secondary
boot and original password-only root/enable and audit read/configuration-denial
checks without credential repair. Full masked running/startup read-back and
same-source PVE traffic match the pre-import baseline. Temporary transfer
resources and plaintext were removed; original serial SCREEN is preserved.
See `brocade_native_restore_acceptance_2026_10_09` and the
[run sheet](../config-backup-preflight/brocade-recovery-run-sheet.md).
Task 7.2 remains open for full forwarding and separate UDM restoration; existing
PVE-to-iDRAC source differences and certificate uncertainty remain unresolved.
