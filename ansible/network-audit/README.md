# Brocade read-only audit preparation

This candidate reads `show version`, `show running-config`, and
`show configuration`, the commands present in the recorded complete FastIron
08.0.30uT7f3 captures. It enables the audit identity using only its own credential,
answers at most 128 exact pager prompts per command, then closes the connection.
Paging settings and the account's privilege remain unchanged. The temporary
dedicated audit passed live acceptance on October 9; it is not a recovery
backup job or persistent identity acceptance.
Task 7.4 remains open. Writes, apply and rollback remain gated on configuration
recovery and the tested rescue route.

## Root bootstrap preflight

`bootstrap-identity.py` prepares the dedicated account transition through a
read-only root inspection. It runs in the same pinned EE as the audit candidate,
with `BROCADE_KNOWN_HOSTS` and `BROCADE_RUNTIME_PRIVATE` private inputs below.
Mount this directory at `/project/ansible/network-audit` to retain its repository
path structure. Supply only a `root_password` field as JSON on private standard
input; never place the value in arguments or job logs. This is a bootstrap
inspection, not permission to substitute root for the audit identity.

Before reading credential input, it checks the exact operator-accepted RSA pin
and compares the remote SSH handshake key. It then handles local enable's
username/password prompts, reads only the three fixed commands, and retains raw
responses in exclusive 0600 files under a new private runtime. It checks the
ICX6610-48P model, exact release, pagination, configuration boundaries,
running/startup equality, root-only accounts and local AAA. Configuration
indentation is preserved; unsupported cursor controls are rejected.

`--apply` and `--rollback` require `BROCADE_BOOTSTRAP_ADMITTED=yes` and
`BROCADE_ROOT_RESCUE_VERIFIED=yes`, plus 23:00–03:00 America/New_York and
`BROCADE_BOOTSTRAP_BASELINE_SHA256` containing the canonical configuration hash
verified through encrypted recovery. The fresh apply baseline and the explicit
rollback's saved baseline must match that hash before a write. These
attestations require the [scoped admission checks](../../network/brocade/audit-identity-plan.md)
to have actually passed; they do not establish rescue themselves. Apply takes
exactly `root_password` and `audit_password` in private stdin JSON. The audit
password must be 32–48 ASCII alphanumeric characters and already stored and
retrieved from the declared secret store.

Apply saves private `before.json`, creates only the new privilege-5 account,
checks the exact running delta and unchanged startup, then checks fresh audit
reads and configuration-mode denial or exact release-observed unavailability
at privileged EXEC with same-run root control, followed by fresh root read-back. Any
failure after attempted creation triggers guarded removal and verification;
unrelated deltas prevent blind deletion and uncertain rollback exits nonzero.
Explicit rollback takes root-only stdin JSON and `BROCADE_BOOTSTRAP_BASELINE`
pointing to that owned 0600 canonical baseline. An already restored account
state is a verified no-op. The bootstrap itself has no persistence command;
successful acceptance leaves the account unpersisted for a separate deliberate
persist-or-remove step.
Sanitized failures identify the stage and private runtime; private diagnostics
also record the rejected gate where available.

Run `test_bootstrap_identity.py` in the pinned network-disabled EE using the same
offline test invocation below with that test filename. Its tests cover split
pagers, local enable prompts, mismatched keys before credentials, wrong
model/release, hierarchy changes, unsupported cursor controls, account conflicts,
unrelated deltas, admission/window rejection, failed-apply rollback and uncertain
recovery, and diagnostic-storage failure without secret output. These are
offline controls, not live account or restore acceptance.

## Guarded account persistence

`persist-identity.py` provides separate `--persist`, `--rollback-persisted`
and `--verify-persisted` entrypoints. Use the same pinned EE, exact private host
pin, recovered baseline hash, rescue admission and 23:00–03:00 Eastern start
window as the bootstrap. Guarded recovery is admitted only before 04:00 Eastern.
This helper passed offline validation and independent Python/security reviews;
live persistence acceptance and device restoration remain separate gates.

All modes require `BROCADE_BOOTSTRAP_BASELINE` pointing to the original private
`before.json` and `BROCADE_PERSIST_EXPECTED` pointing to private JSON with exactly
`host`, `version`, `running` and `startup`: the accepted temporary-account running
configuration and the original startup configuration. The entire expected
running configuration must differ from the recovered baseline by exactly the
one privilege-5 audit-account line. Evidence files must be absolute, owned 0600
regular files outside the runtime's project checkout, without symlinks. Keep
these files and the helper's receipts private.

Persistence and read-only reconciliation additionally require
`BROCADE_PERSIST_AUDIT_CAPTURE`, the complete
`audit-capture.json` produced by a fresh actual Ansible audit, and stdin JSON
containing only `root_password` and `audit_password`. The operator/job must bind
that actual run's time, immutable image and source hashes to its capture; file
content validation alone cannot establish its origin. The helper compares full
capture contents to the expected state, establishes fresh root configuration
entry/exit without changing a setting, and verifies the dedicated account's own
authentication, complete reads and configuration denial. It rechecks full root
running/startup state immediately before one allowlisted `write memory`, then
requires fresh root and audit verification of running=startup=expected.

Persisted rollback takes only `root_password` in stdin JSON. Each current
configuration must be exactly original or exactly expected. It removes only the
audit account when present in running, and saves the original running state only
when startup still contains the expected account. Original/original is a
verified no-op. Unrelated changes stop the operation; no baseline paste, reload
or blind retry is allowed. Attempt evidence precedes each mutation. An uncertain
write triggers fresh read-only state classification and a nonzero exit without
an acceptance receipt or a second write; use the guarded rollback after resolving
the recorded state. Freeze concurrent switch writers: full readback is a guard,
not an atomic device-side lock. Keep the independent privileged serial rescue
session available throughout.

The helper creates a stable owned-0700 `brocade-persistence-ledger` directory
beside the private runtime and holds its owned-0600, no-follow writer lock through
the operation. Keep that parent directory stable across runs. Before the first
mutation it exclusively creates and fsyncs a private pending record binding the
host, accepted key, original/expected configuration hashes, source hashes and
capture provenance. Any existing pending record blocks new persistence. Explicit
recovery requires two fresh matching observations of a known original/expected
state pair; unrelated or unreadable state stops without changes. A durable
acceptance receipt, including runtime and parent-directory fsync, precedes pending
cleanup. Storage or cleanup failure preserves a blocking uncertain outcome.

New persistence stops at 03:00 Eastern; guarded recovery stops at 04:00. Admission
is checked immediately before each mutation, including after configuration-entry
response and before account deletion. These controls do not replace a responsive
privileged serial rescue or freeze other switch writers. The October 9 fresh
receive-log check verified privileged prompt, firmware and prompt despite known
PoE fault messages scrolling the screen. The live save then passed complete
root/audit acceptance. Deliberate removal returned uncertainty even though fresh
readback showed original/original; explicit guarded reconciliation subsequently
verified that original state and cleared the pending record without another
write. That initial exercise left the account absent. The next verification
connection had an empty initial-shell capture after the 20-second prompt deadline; early channel closure
is not excluded. The save acknowledgement itself was complete and successful.
That initial exercise alone did not establish a stable operational identity.
The 103 combined offline tests, playbook syntax and independent reviews passed.

`--verify-persisted` resolves an existing pending save by observing the intended
persisted state. It requires the original accepted capture hash, a pending mode
of `persist`, and a private original runtime directly under the stable parent
with an exact matching `save-attempt.json`. It performs two independent root
running/startup comparisons, root configuration entry/exit as a positive control,
fresh audit authentication, complete reads and configuration denial, then a final
root comparison. All configurations must equal the expected state. It sends no
save, account-removal or other setting command. A separate durable
`verified-persistence.json` records state-based acceptance, both source
provenances, UTC verification time, and that save acknowledgement was not checked
and no save command was reissued. Only then does it clear pending. Any failure
keeps the outcome uncertain and the pending guard intact. This proves device
state; it does not explain a previous empty-shell transport response.

The final verifier revision passed all 109 combined offline tests, lint, scoped
type checks and independent Python/security review.

Run `test_persist_identity.py` in the network-disabled pinned EE before live use.
On October 9 at 01:12 Eastern, the read-only verifier accepted the final
persisted identity and cleared pending. At 01:14, the actual personal Drive
ciphertext and separately stored key were downloaded and authenticated offline
recovery reproduced that complete accepted state. Temporary plaintext key
material was deleted. See `brocade_stable_audit_and_drive_recovery_2026_10_09`
in inventory. Generic change-job and actual device-restore gates remain open.

Use only the Brocade EE image
`7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2`.
The candidate uses Ansible Core 2.21.4, ansible.netcommon 8.6.2,
community.network 5.1.0 and Paramiko 4.0.0. Do not replace this image with the
general EE or a mutable tag. Image selection is a job/operator prerequisite;
the Python launcher does not inspect or enforce a container image digest itself.
No AAP objects or credential schemas are provisioned.

## Private prerequisites

Run `run-audit.py` inside that exact EE with these injected environment inputs:

- `BROCADE_AUDIT_USER` and `BROCADE_AUDIT_PASSWORD`: a dedicated identity whose
  read-only authorization has been established. Root is rejected. Password-only
  authentication is the current narrow candidate, not a recommendation to store
  passwords in project variables.
- `BROCADE_AUDIT_IDENTITY_VERIFIED=yes`: the operator attests that authorization
  has been verified; this flag does not establish privileges itself.
- `BROCADE_KNOWN_HOSTS`: an absolute private file, owned by the runtime user and
  mode 0600, containing exactly one ordinary `192.168.0.251 ssh-rsa ...` entry.
  Obtain and verify the exact server key through an operator/OOB-approved route.
  Do not use ssh-keyscan continuity, algorithm/size comparison or the historical
  pin as evidence of that verification. No current key is supplied here.
- `BROCADE_SERVER_KEY_VERIFIED=yes`: operator attestation of that exact-key check or the explicitly accepted
  exact-key trust route. On October 8 the operator accepted the retained LAN-
  corroborated RSA key; this is not console/direct-cable export evidence.
- `BROCADE_RUNTIME_PRIVATE`: an existing absolute owned 0700 directory outside
  the project checkout, writable inside the EE. Mount it privately; do not publish
  it as an AAP artifact or sync it into Git. Paths must contain no symlinks or parent-traversal components.

The launcher rejects absent prerequisites before starting Ansible. It creates a
fresh private HOME, copies only the supplied host pin to `.ssh/known_hosts`, and
uses a clean child environment with fixed EE PATH `/usr/local/bin:/usr/bin:/bin`
and private Ansible configuration. Both controller-local temporary files and
delegated module staging are directed into the owned private runtime, avoiding
the immutable image's read-only `/runner` home. It rejects
nonempty system known_hosts files to avoid accepting another server pin.
Credentials are environment inputs, never command-line arguments. Do not invoke
`audit.yml` directly or provide extra variables, inventory overrides, verbosity,
callback logging, become credentials or arbitrary commands. The launcher is
part of the guard boundary. Its sanitized terminal result contains only process
status and the private runtime path; raw Ansible callback output is suppressed.

AAP setup remains preparatory: select the immutable Brocade EE, inject the
identity/password and verified private host-key file through appropriately
scoped credentials, supply a private runtime mount, and invoke the launcher as
an approved custom job entry point. Standard playbook templates do not by
themselves invoke this launcher. Validate AAP injection/mount/entry-point behavior
before enabling any job; no speculative credential/template schema is supplied.

## Transport and capture evidence

Primary API evidence is the installed plugin documentation and source inside
that pinned image, not an assumed current upstream API:

- `ansible-doc -t connection ansible.netcommon.network_cli --json` documents
  `ansible_network_cli_ssh_type`, `ansible_host_key_checking`,
  `ansible_ssh_host_key_checking`, `ANSIBLE_HOST_KEY_AUTO_ADD` and
  `ansible_persistent_log_messages`. Auto-add defaults true, so this candidate
  explicitly sets it false. Host-key checking remains true and response logging
  false in both the private config and applicable variables/environment.
- The installed `network_cli.py` Paramiko shim reads HOME `.ssh/known_hosts` and
  system known_hosts. With a nonempty password and no private-key-file option,
  its `set_options` sets `look_for_keys=False`, and `_connect_uncached` passes
  `allow_agent=False`. The clean HOME/environment has no private keys or SSH
  agent. These source behaviors must be rechecked before changing the EE.
- The installed ICX terminal plugin's `on_open_shell` sends no command.
  `become: false` avoids its password-only enable implementation; the playbook
  uses `cli_command` with the observed local username/password prompt sequence
  and the audit account's own credentials. It does not substitute root.

Each CLI task uses `no_log: true`, including registered responses and the local
capture task. `capture.py` writes only the three responses to an exclusive 0600
`audit-capture.json` in the private runtime. Existing outputs, malformed results,
empty responses, unsafe permissions and symlinks are rejected. The validator
requires the pinned firmware, primary management module, complete version tail,
and exact version/end configuration boundaries; errors, residual pagers and
unsupported terminal controls fail closed. Running and startup need not match
for an unpersisted account exercise; acceptance compares them with concurrent
trusted root observations. Configuration output can contain sensitive material;
retain/encrypt it privately, never expose it in AAP result logs. On failure the
launcher retains callback output exclusively in private 0600
`audit-process-output.json`, while terminal output remains sanitized.

The pinned Paramiko `network_cli` receive loop consumes finite prompt sequences.
The playbook supplies 128 identical exact, end-anchored pager prompts and space
answers with `check_all: true` and `newline: false`. In this pinned source the
device prompt ends the response even when pool entries remain; that differs
from the module documentation's description of `check_all`. Source hashes and
tests against the actual receive loop guard this dependency. Other transports
or collection versions require renewed verification.

A strict live root probe on October 8 verified session isolation:
its own pager counts changed from 1/4/4 to 0/0/0, a concurrent fresh session stayed
at 1/4/4, and restoration returned to 1/4/4. All complete configurations matched
the baseline. This is session behavior evidence, not dedicated live Ansible
acceptance. A subsequent dedicated Ansible attempt enabled the audit account
but privilege 5 could not run `skip-page-display`. The account was removed with
verified rollback; the candidate therefore handles paging without that command.
The [release command guide](https://support.ruckuswireless.com/documents/1977-fastiron-08-0-30-command-reference-guide)
describes paging control; the [Ansible module documentation](https://docs.ansible.com/projects/ansible/latest/collections/ansible/netcommon/cli_command_module.html)
describes finite prompt sequencing. The validator accepts only the exact marker
followed by all 66 observed backspace-space-backspace erasures, rejects residual
markers/backspaces and excess pages, and retains the raw response privately.
A timeout or command failure stops the job; connection cleanup is attempted in
`always`. An unreachable host may bypass that cleanup, so guarded temporary
account exercises also remove the account from a separate root connection.
The corrected October 9 launcher passed dedicated transport and complete capture:
1/4/4 pager prompts, private 0600 output, and exact running/startup comparison
with same-run root observations. Deliberate account removal restored the original
baseline. See `brocade_network_cli_temporary_audit_acceptance_2026_10_09` in
inventory. Persistent identity and the backup workflow remain separate gates.
A complete configuration capture is not a tested device restore.

## ICX command-interface compatibility

The first live dedicated Ansible attempt failed before enable: netcommon 8.6.2
passes `newline` to the command interface, but community.network 5.1.0's ICX
`get()` method does not accept it. Account-only removal and fresh root baseline
verification passed; that attempt is not live audit acceptance.

The launcher now selects the project-local `homelab_icx` aliases using only its
private Ansible configuration. The cliconf alias inherits the pinned ICX plugin,
adds the explicit `newline` argument and forwards it to `send_command`; it does
not ignore unknown arguments. The terminal alias preserves the native filters
except `b'\\x08.'`, which would corrupt paginated output by deleting a backspace
and its following character. The capture validator handles only the observed
complete erasure sequence. The installed collection, immutable image and global plugin
paths are untouched. Fixed commands, dedicated credentials, strict host-key
settings, response privacy and capture shape retain their existing boundaries.

The compatibility tests check actual alias loader resolution, argument forwarding,
unknown-argument rejection, upstream signatures and upstream source hashes in
the exact image. Revisit the aliases when either collection pin changes; remove
them once the selected native ICX API supports the required call. Offline checks
alone are not live transport acceptance; the dated temporary exercise above
provides that evidence for its checked revision.

## Offline verification

Run these checks in the exact image with networking disabled, a read-only
project mount and temporary private HOME (syntax inputs are synthetic):

```sh
podman run --rm --pull=never --userns=keep-id --network=none --read-only \
  --security-opt label=disable --entrypoint /bin/sh \
  --tmpfs /tmp:rw,mode=1777 \
  -e HOME=/tmp/audit-home -e ANSIBLE_LOCAL_TEMP=/tmp/ansible-local \
  -v "$PWD/ansible/network-audit:/audit:ro" \
  7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2 \
  -c 'set -eu; mkdir -m 700 "$HOME"; python3 -m unittest discover -s /audit -p test_audit.py; ansible-playbook -i "192.0.2.1," /audit/audit.yml --syntax-check'
```

The negative execution invokes the actual launcher without credentials and
requires exit 2 before transport. Other controls verify root/missing-key rejection
without a subprocess, and exclusive/secure synthetic capture. The disabled
container network ensures these checks cannot contact the switch.

## Private configuration artifact workflow

`backup.py pack` consumes the launcher's owned 0600 `audit-capture.json`, an
explicit timezone-bearing observation timestamp, and an owned 0700 runtime
outside the checkout. It validates all three responses before producing a
private AES256 GPG envelope. Supply only a `network_backup_passphrase` field as
JSON on private stdin, using the existing separate network-configuration key;
never place its value in arguments, environment variables or logs.

```sh
python3 /project/ansible/network-audit/backup.py pack \
  --capture /private-source/audit-capture.json \
  --observed-at 2026-10-09T04:04:01.821635+00:00 \
  --snapshot-kind exercise --private-runtime /private-runtime
```

Use a timestamp from the actual capture receipt. `operational` is the default
snapshot kind and requires identical canonical running/startup configurations.
The example is explicitly an exercise because the temporary audit account
exists only in running configuration. An exercise artifact cannot replace a
current operational recovery point or satisfy independent recovery gates.
Observation metadata is supplied by the caller; encryption does not attest
device origin or make an old snapshot current.

The envelope contains exactly `manifest.json`, `audit-capture.json`,
`brocade-running.cfg`, `brocade-startup.cfg` and `brocade-version.txt`. Its private
manifest records target/model/release, capture method and time, source hash,
snapshot kind, equality, and each payload's size/hash. The private receipt
records ciphertext size/hash/mode. Raw terminal responses are preserved; the
configuration files contain canonical version-through-end text.

`backup.py verify` takes only an envelope and the private runtime, plus the
recovered passphrase on stdin. It needs no original capture:

```sh
python3 /project/ansible/network-audit/backup.py verify \
  --envelope /private-source/envelope.gpg --private-runtime /private-runtime
```

Verification requires successful authenticated AES256 decryption, a bounded
10 MiB regular-file archive with only the fixed members, matching manifest
hashes and sizes, and exact reconstruction from the included complete capture.
It rejects duplicate, extra, linked, extended or traversal members and trailing
data. It does not extract archive paths. All plaintext and the isolated GPG home
are removed and that home's agent stopped before a success receipt is written.
Failure retains private diagnostics without printing their contents; an envelope
without a successful receipt is not an accepted artifact. Existing inputs and
previous recovery points are preserved.

Run this entrypoint in the same pinned EE with networking disabled and only the
selected private input/output mounts. GnuPG is explicitly pinned in the EE
definition and checked by its smoke test. `test_backup.py` uses real GPG for
independent verification, wrong-key/truncation rejection, malicious archive
checks, snapshot-kind enforcement and cleanup failures. This workflow verifies
local artifact integrity. Destination readback with independently recovered
key material and an actual device restore remain separate acceptance steps.

## Accepted bootstrap transport — 2026-10-08


The operator accepted the existing exact RSA fingerprint recorded in
`brocade_accepted_ssh_key_and_window_2026_10_08` in inventory. A fresh pinned-EE
handshake matched it before any credential was sent; a private exact-host pin
was retained. Strict `RejectPolicy` root authentication and `show version` then
passed one pager and returned to user-exec. Root is still not the audit identity,
and this Paramiko probe is not live `network_cli` or audit-playbook acceptance.

Use ownership-preserving `--userns=keep-id` when privately mounting host-owned
0700/0600 inputs into this nonroot image. Do not loosen file modes to resolve a
container UID mismatch. No switch configuration or global host pin changed.
The routine audit identity and its authorization attestation remain unset.
