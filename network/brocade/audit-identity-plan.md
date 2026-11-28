# Brocade audit identity bootstrap — Tasks 7.2 and 7.4

Prepared 2026-10-07; not applied. The [desired account](audit-identity.yaml)
uses a new local `homelab_audit` identity at privilege 5. Root remains the rescue
account, not the routine audit identity. The approved network owner remains AAP;
this document prepares bootstrap and acceptance before AAP exists.

## Observed baseline and documented behavior

The October 7 PiKVM serial test reached `headwater#` using `root`, then its
existing keyring password at the separate username/password prompts. `exit`
returned to `headwater>`. The retained October 6 startup configuration specifies
local login and enable AAA. This is dated evidence, not a fresh configuration
comparison or proof of a new account's authorization.

The vendor's FastIron 08.0.30 security guide defines privilege 5 as read-only
access to User EXEC and Privileged EXEC, and documents local account creation
with `username NAME privilege 5 password SECRET`. It also allows per-command
privilege enhancements: review those overrides before trusting the level alone.
The guide documents `show users`; its output contains password representations
and must be handled as secret-bearing data. These documented behaviors still
need acceptance on the observed `08.0.30uT7f3` switch.

## Current baseline refresh — 2026-10-07

Fresh private Telnet reads completed four pager advances per configuration and
returned to the switch prompt. Running and startup each match the prior canonical
configuration byte for byte (1,313 bytes, SHA-256
`bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101`).
Root is the only configured account; `homelab_audit` is absent, no privilege
override lines were present, and both local AAA method lists remain present.
See `brocade_audit_baseline_readback_2026_10_07` in inventory. Refresh these
checks at application time; this checkpoint does not authorize or apply a change.

The privileged serial `show crypto` probe was also rejected. A subsequent
question-mark SSH help probe lacked a fresh recognized echo and is inconclusive.
Neither obtained the public key. Exact SSH identity remains open.

## Preparation and bounded application

Use [the maintenance recovery plan](../config-backup-preflight/maintenance-recovery-plan.md)
for current encrypted backups, target-specific rescue and recovery gates. Account
bootstrap changes configuration even when forwarding is unchanged. Do not apply
this proposal as a side effect of an audit or use it to bypass those gates.

### Scoped admission for an unpersisted account

This account step adds one running-config line without reload or `write memory`.
Its recovery requirements differ from the device restore exercises: require the
approved window, frozen concurrent changes, fresh identical running/startup
captures and recoverable encrypted baseline, strict accepted-key root SSH,
responsive independent **privileged** PiKVM serial rescue kept open, and the
verified new-account removal command. Reserve an hour before the 04:00 deadline;
start no later than 03:00 Eastern. Keep forwarding, root, AAA and keys unchanged.
The TFTP/addressing-loss/reload kit remains required for the separate device
restore; it is not exercised by this additive account step.

Stage removal and verification before creation. On failure, remove only the new
account after confirming its exact delta, then require running and startup to
match the baseline and fresh root access to work. Unknown unrelated changes or
failed rollback stop the procedure with private evidence. No automatic device
commit-confirm capability is assumed; a scripted rollback depends on a usable
root connection, with serial as the independent fallback. A reload to discard
unsaved state is a separate disruptive recovery action, never implicit here.

Do not leave an uncertain or rejected identity active. Successful unpersisted
acceptance also needs a deliberate next step: reviewed persistence with updated
encrypted recovery points, or verified removal. Until then running/startup
difference is intentional and the generic preflight's equality gate will reject
another bootstrap. Device restoration and full Group 7 acceptance remain open.

Before application, refresh private complete running/startup captures and account
metadata. Require `homelab_audit` to be absent; an existing account is a conflict
to resolve, not permission to change its password or privileges. Confirm root
rescue, the selected release, available account capacity and privilege overrides.
Resolve unsaved differences before any persistence command.

Generate a unique password within the guide's 48-character limit and applicable
live password policy. Store and retrieve it using the declared keyring attributes
before transmission. Do not generate or reserve a credential merely to validate
this proposal. Command echo, detached screen logging and configuration captures
can retain the password or its representation; verify private handling before
submitting a credential. Do not change password masking or AAA globally to make
this step easier. Private captures remain outside Git and ordinary job output.

The intended configuration delta is one local privilege-5 account. Confirm exact
command syntax on this firmware before the bounded bootstrap; do not modify root,
enable passwords, AAA lists, server keys, transport settings or privilege
augmentation. Compare complete configuration after the account change and before
persistence. Stop on any unrelated semantic delta. Persistence and rollback
commands require the same exact-firmware review as account creation.

## Acceptance and rollback

Keep acceptance before persistence: verify account privilege, fresh audit
login, complete fixed-command reads, explicit configuration-mode denial and
fresh root rescue access against the running configuration first. Then persist
only the reviewed account delta using the release-verified command. Read back
both running and startup configurations and require the intended semantic delta
in each before refreshing encrypted recovery points. A failed pre-persistence
check requires removal of only the new account and comparison to the baseline;
after any persisted rollback, read back startup as well as running configuration.
Do not claim a running-only rollback persists across boot.

Read back the new account's privilege without publishing its password fields.
Authenticate a fresh session and run only the fixed `show version`,
`show running-config` and `show configuration` commands. Verify pager completion,
return prompts, version/end boundaries, and comparison to the private baseline.
Nonempty output does not establish a complete configuration capture.

Test `configure terminal` once at privileged EXEC using only the audit identity
and its own enable credential. Require no configuration-mode entry and either
explicit denial or the exact release-observed four-line unavailable-command
response, with a successful root configuration-entry control in the same run.
The latter is observed behavior, not a vendor-documented error string. If configuration
mode unexpectedly opens, send no configuration commands, leave it, and reject
read-only authorization. Do not grant additional privileges to make capture pass.
Keep the audit launcher's identity attestation unset until these checks pass.

The [pinned audit launcher](../../ansible/network-audit/README.md) additionally
requires the exact SSH server key under the accepted trust route recorded below.
Console type/size and a network-retrieved key without that trust decision do not
close that gate. The October 7 user-exec
`show crypto` probe was rejected; it obtained no public key. No supported
console export or authenticated exact-key comparison has yet been verified.
Preserve that uncertainty without regenerating the switch key.

Verify root access remains usable, compare the forwarding/AAA configuration and
refresh encrypted off-host configuration recovery points after any persisted
account change. Device restore, outage independence and full Group 7 acceptance
remain separate checks. If account acceptance fails before any consumer adopts
it, remove only that new account through the reviewed bootstrap rollback, compare
configuration and verify root access again. No reboot or factory reset belongs
in this account exercise.

## Sources

- [Vendor-authored FastIron 08.0.30 security guide, local accounts and management privileges](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-securityguide.pdf)

The vendor manual is hosted by a mirror. Indexed release-matched excerpts were
available; the full PDF fetch timed out during this preparation. No offline
manual kit or live account authorization is claimed.

## SSH identity follow-up — 2026-10-07

Fresh serial help showed a `config` option under `show ip ssh ?`. Broader
`show ?` reached a pager and was not completely enumerated; no server key was
exposed. After leaving the pager, a later user-exec prompt was verified beyond
the old pager marker. Existing serial session and credentials were preserved.

A credential-free strict SSH handshake from PiKVM displayed RSA fingerprint
`SHA256:UJulVmfAMmHcUctvJrlGzBZR7I7uN8/TWNeJIs25yks`, matching the retained
October 6 workstation observation. The fresh workstation probe failed algorithm
negotiation. PiKVM's client rejected the untrusted key before switch
authentication. This is corroboration over the LAN, not independently verified
server identity; no known-host pin was accepted or audit attestation enabled.
See `brocade_ssh_identity_corroboration_2026_10_07` in inventory.

A read-only second opinion found no proven console export and recommended help
inspection. It correctly kept corroboration separate from independent identity.
Its suggested conflict between the old and new SSH-help records was not accepted:
those records describe different dated probes. Neither partial help inspection
proves the complete absence of a supported export. An operator decision on the
existing key's acceptable trust route remains pending.

## Accepted key and maintenance window — 2026-10-08

The operator accepted the concrete existing corroborated RSA key and selected
23:00–04:00 America/New_York for maintenance. This supersedes the pending trust
question above. The exact accepted fingerprint is retained in a private pin;
a fresh credential-free pinned-EE handshake matched it, then strict root SSH
read `show version` successfully. Operator acceptance supplies this key's trust
basis; independent console/direct-cable key export remains unverified.

The audit account has not been created. Its read-only authorization and live
`network_cli` acceptance remain open. Keep root rescue separate from audit
acceptance and respect the maintenance/recovery admission checklist before writes.
See `brocade_accepted_ssh_key_and_window_2026_10_08` in inventory.

Strict root SSH help on October 8 accepted the `username`,
`username homelab_audit privilege` and `no username` argument surfaces; privileged
`write ?` listed `memory` and `terminal`. Partial help lines were cleared before
Return, configuration context was exited and user-exec restored. No account,
password, setting or persistence change occurred.

A further strict pinned SSH help read at 22:38 EDT verified that privilege 5
accepts `password`, the password argument accepts `ASCII`, and account removal
and `write memory` expose a carriage-return terminator. Restore help accepts an
IPv4 address after `copy tftp startup-config`; remaining file arguments and
transfer/reload behavior remain unverified. Every partial line was cleared and
user-exec restored before closing the connection. These help probes establish
argument surfaces, not successful account creation, persistence or restore.
See `brocade_complete_account_help_readback_2026_10_08` in inventory.

The initial versioned [bootstrap preflight](../../ansible/network-audit/bootstrap-identity.py)
prepared strict SSH and complete baseline collection, with write modes unavailable
at that checkpoint. At 22:50 EDT it captured all three commands with one/four/four
pager advances. The process rejected the startup header. After adding that exact
observed header, offline replay of the retained captures passed model/release,
root-only/local-AAA and complete running/startup equality checks, with the same
1,313-byte configuration hash above. The final parser has 12 passing pinned-EE
offline tests plus lint, formatting and scoped type checks. This does not claim
a final-revision end-to-end live process pass or account acceptance. See
`brocade_versioned_identity_preflight_2026_10_08` in inventory.

## Guarded account exercise — 2026-10-08, 23:05 EDT

The extended workflow now implements admitted, unpersisted creation and guarded
rollback. Twenty-four pinned-EE offline tests, lint/format/type checks and an
independent Python review passed. A window-start read-only run passed end to end;
its complete baseline matched the recovered encrypted configuration hash.
Privileged PiKVM serial rescue was verified and left open. The new 40-character
alphanumeric audit credential was stored and retrieved from its declared keyring
entry before transmission; root's credential was preserved.

The one-account creation and exact privilege-5 read-back passed. A fresh strict
audit login completed all three reads. `configure terminal` returned
`Invalid input -> configure terminal` with `Type ? for a list` at user EXEC;
the verifier did not accept this as an explicit authorization denial. It removed
only the new account, verified complete running/startup restoration to the
1,313-byte baseline, and verified fresh root local enable and reads. No
persistence command or reboot occurred. The account is currently absent.

Before another application, investigate audit privileged EXEC using only its own
credential and establish release-specific command-denial evidence. Keep the
failed acceptance open; do not weaken the verifier to accept arbitrary errors.
Ansible `network_cli`, persistent account acceptance, device restoration and
Group 7 remain incomplete. See
`brocade_guarded_audit_account_exercise_2026_10_08` in inventory.


## Privileged audit exercise — 2026-10-08, 23:18 EDT

The reviewed enable path now uses the audit username and its own credential.
Twenty-five pinned-EE offline tests passed. A fresh privileged serial rescue
read passed before another guarded account-only attempt. The new audit session
reached privileged EXEC with its own credential and completed all three fixed
reads, including startup via `show configuration`.

At `SSH@headwater#`, `configure terminal` returned the same exact command-unavailable
response as the earlier user-EXEC test. The strict explicit-denial verifier
rejected it. Automatic rollback and fresh root reads restored both configurations
to the recovered baseline hash. The audit account is absent; nothing was persisted.
The user-EXEC explanation is now excluded, but firmware-specific denial acceptance
remains open. See `brocade_privileged_audit_account_exercise_2026_10_08` in inventory.


## Guarded acceptance and removal — 2026-10-08, 23:23 EDT

The verifier now accepts the exact observed four-line unavailable-command
response only at privileged EXEC with a successful root configuration-entry
control in the same apply run. Generic errors and near matches remain rejected.
This rule follows the independent denial review and the release-specific
[FastIron 08.0.30 Security Guide](https://wiki.spoje.net/lib/exe/fetch.php/howto/network/fastiron-08030-securityguide.pdf),
which includes both EXEC modes in read-only access. The error signature itself
comes from live observations, not a documented vendor guarantee. This probe
establishes configuration-mode unavailability, not exhaustive rejection of all
potentially mutating EXEC commands; the audit launcher retains its fixed reads.

Twenty-seven pinned-EE tests, lint/format/type checks and the independent Python
review passed. A fresh guarded apply then passed all acceptance checks. Deliberate
account-only removal also passed, with private raw replay confirming fresh root
running/startup equality to the recovered baseline. Nothing was persisted; the
account is absent. The earlier failed attempts remain recorded as failed attempts.
Persistent identity, complete Ansible `network_cli` capture, encrypted recovery
refresh, AAP job acceptance and Group 7 remain open. See
`brocade_guarded_audit_acceptance_and_removal_2026_10_08` in inventory.

## Current persisted-state acceptance — 2026-10-09

The audit account is now present in both running and startup, with fresh own
authentication, complete fixed-command reads and configuration denial verified.
The original configuration was restored during the deliberate removal exercise;
a subsequent final save needed state-based reconciliation after an empty initial
SSH shell response. The reason for that response remains uncertain. Reviewed
`--verify-persisted` bound the exact pending event and original capture, verified
fresh root/audit state, and cleared pending without another save.

Current operational configuration ciphertext and the independent Drive-held key
were downloaded from the authorized personal recovery folder and verified in the
network-disabled EE. Temporary plaintext key material was removed. See
`brocade_stable_audit_and_drive_recovery_2026_10_09` in inventory. Actual device
restoration, executable generic change jobs and Group 7 completion remain open.
