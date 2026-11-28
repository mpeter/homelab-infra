# Managed UniFi root

`management-dns.tf` prepares the three management A records under the same
provider and encrypted state owner. Its default map is empty. See the
[explicit candidate and execution gates](../../network/management-access/management-dns-preparation.md)
before enabling it. `check-management-dns-plan.sh` admits the exact three-create
change, the iDRAC move from `192.168.0.80` to `10.72.10.11` with
`--idrac-update`, or the PVE move from `192.168.0.190` to `10.72.10.10` with
`--pve-update`. Each update mode requires other DNS records and the
adopted Default, WLAN, and USB client to remain unchanged. It requires the USB
client's accepted MAC and `192.168.0.190` reservation, with every client
attribute unchanged, then reuses
`check-plan.sh --network-wlan-client-nochange` for the complete baseline. Any
drift, reservation update, import, unknown value, output, or other resource
change rejects the plan. Keep decoded plan JSON in a direct pipe to the gate.
Test it with `bash tofu/unifi/tests/test-check-management-dns-plan.sh`.

This UniFi root is separate from Proxmox. `networks.tf`, `wlans.tf`, and
`usb-client.tf` declare the three adopted resources using observed private
baseline variables and destroy protection. Their one-time import blocks were
removed after adoption; do not restore them for routine plans. The three-resource
encrypted state passed independent recovery and a whole-root no-change gate; see
`unifi_usb_client_adoption_2026_10_10`,
`unifi_three_resource_drive_recovery_2026_10_10`, and
`unifi_usb190_independent_state_recovery_pass_2026_10_10` in inventory. The root
declares no data sources or outputs. State adoption and recovery do not authorize
controller configuration changes or complete task 7.3.

OpenTofu 1.13.0 is pinned. The local backend uses
`../../../homelab-private/tofu/unifi/terraform.tfstate`, relative to the root
module. That path reaches the canonical private state from the primary clone
layout, but resolves under `homelab-infra.worktrees` from a branch worktree.
Do not run canonical operations from the worktree with that initialized backend.
The October 10 verified execution used a hash-bound private source snapshot at
the original directory depth and a private copy of initialized backend metadata,
with exact canonical path and provider mirror checks. No backend init or migration
was needed. See `unifi_canonical_usb190_refresh_2026_10_10` in inventory; the
refresh changed only observed USB `last_ip` and passed a normal no-change plan.
State and saved plans enforce PBKDF2/AES-GCM encryption with metadata alias
`r720-unifi-state`. This backend, lock, credentials, recovery copies, and key
custody are independent of Proxmox. Local locking coordinates processes on
this workstation; it does not establish cross-machine coordination.

## Firewall stages

`firewall-zones.tf` prepares four empty lab zones under the separate
`enable_lab_firewall_zones` switch, which defaults to false. It creates no policy
or network membership. Backend-disabled initialization and validation passed
with the pinned package on 2026-10-11. `check-empty-zone-plan.sh` now checks
exactly four empty zone creates, with the six adopted resources unchanged and
segmentation disabled. Offline fixtures pass; an actual saved plan and current
controller read-back remain required before enabling it. Follow the
[staged firewall preparation](firewall-preparation.md) for zone IDs, policy
ordering, exact boundaries, and network attachment.

## Provider package and lock provenance

The current provider is exactly `registry.opentofu.org/ubiquiti-community/unifi`
version `0.59.0+homelab.2`. It retains the accepted WLAN modifier patch and adds
known empty firewall endpoint lists. The root lock is a byte-for-byte copy of
the verified distribution's `fixture/.terraform.lock.hcl`, including its header.
Its native `linux_amd64` checksum establishes local package consistency; do not
mix upstream registry checksums into it or extend platforms without verification.

The verified distribution is durably retained at
`../homelab-private/providers/unifi/0.59.0+homelab.2/linux_amd64/` relative to the
repository root, with its mirror, manifest, lock, schema and build/test logs.
Use its `provider.tfrc` explicitly through `TF_CLI_CONFIG_FILE`. Only the retained
filesystem mirror is eligible for this provider. Retention changes only the
mirror path in that private CLI configuration; the original manifest and every
other retained file remain byte-identical. The private retention receipt records
the source and rebound config hashes. Preserve the unpacked mirror while its
installed symlinks are in use; do not use global development overrides.

The verified binary SHA-256 is
`bfc6d3cf64da6c8b327452628c0bf3e66672e37167a9874d66c940429e69f6c0`;
the lock SHA-256 is
`57257d137b80199d1ac75515ffb0a6e19a2fd6ad20615debe0ae235e58971d89`.
The earlier WLAN-only `0.59.0+homelab.1` package remains retained separately;
its dated verification records remain in the
[patch documentation](../../network/unifi/provider-patches/README.md).

On 2026-10-11, independent recovery of the serial-11 encrypted preimage from
personal Drive using its separately downloaded recovery key passed full36 state
comparison and wrong-key rejection without keyring or controller access. The
reviewed `.2` adoption then cleared exactly26 policy taints and persisted only
the approved typed empty lists, reaching serial38. Its whole36 plan had zero
remote actions, and full controller configuration/order stayed unchanged.
Historical backup custody remains local-only. A new no-change check of this
reconciled public source and independent recovery of the new serial38 state
remain separate checks; adoption does not establish policy order or traffic
qualification. The deny-before-allow ordering issue remains a future controller
change.

## Runtime environment and key custody

Before an authorized controller operation, start a clean child environment:
clear inherited `UNIFI_*`, `TF_VAR_*`, `TF_CLI_ARGS*`, `TF_LOG*`, and
`TF_ENCRYPTION*`, plus `TF_DATA_DIR`, `TF_WORKSPACE`, and `TF_CLI_CONFIG_FILE`.
Set `CHECKPOINT_DISABLE=1` and explicitly select the retained `provider.tfrc`.
Supply `UNIFI_API` as the verified HTTPS controller hostname without an API
path. Current Owner-authorized automation uses `UNIFI_API_KEY` from private
keyring custody; leave `UNIFI_USERNAME` and `UNIFI_PASSWORD` unset for that path.
The earlier password-based adoption path used the opposite credential selection.
Set `UNIFI_INSECURE=false` and `UNIFI_CLOUD_CONNECTOR=false`. Environment
fallback can override explicit false values.
The provider selects site `default` and requires normal TLS verification.

Supply `TF_VAR_state_passphrase` through the child process environment from
private key custody; it must contain at least 32 characters. A dedicated persistent UniFi key was stored and read back on 2026-10-07 in
GNOME Keyring (`service=homelab-unifi-state`, `purpose=state-encryption`,
`version=1`). Its owner-only personal Drive recovery copy was downloaded and
byte-compared to the export; temporary plaintext copies were removed. See
`unifi_state_key_custody_2026_10_07` in [inventory](../../inventory/network.yaml).
The real encrypted backend was subsequently initialized with an empty saved
plan (zero resources/outputs). Encryption and wrong-key rejection passed; the
initial console-lock test failed. An owner-only Drive upload matches the local
886-byte size, but remote state download/restore and locking were unverified at that checkpoint.
See `unifi_actual_backend_bootstrap_2026_10_07` in inventory. Empty state is not
adopted-resource recovery evidence. A subsequent actual Drive ciphertext/key
download restored this empty state in an isolated backend: hash comparison,
decryption without keyring, no-change plan and wrong-key rejection passed.
The downloaded plaintext key was removed. See
`unifi_empty_backend_drive_restore_2026_10_07` in inventory. Retest independent
recovery after real resource adoption.
Do not reuse the Proxmox passphrase. Use the approved private personal Drive recovery custody for the encrypted
state copy and dedicated recovery key, retaining an independent off-host copy.
The operator may keep both in the same approved Drive folder; use a distinct
UniFi key rather than the Proxmox key. Never put secret values in HCL, command arguments, committed variable
files, logs, or chezmoi. Restrict private directory permissions and retain the
provider package with the recovery evidence.

## Remaining acceptance gates

Before persistent read-only adoption, verify the actual backend and lock,
independent encrypted state recovery with the dedicated key, and the scoped
controller identity and TLS route. Current controller backups and the tested
network rescue path are required before controller writes or restore exercises. The
[disposable encryption rehearsal](../../network/unifi/state-preflight/README.md)
does not establish recovery of this real backend. Preserve controller-created
built-ins and unsupported fields according to the
[UniFi contract](../../network/unifi/README.md).

Existing objects require persistent import and read-back in this backend,
followed by a reviewed no-change plan for every adopted resource before any
desired-state change. Package checks and disposable import rehearsals are
separate evidence. Controller operations and eventual apply remain subject to
[R720 change control](../../docs/r720-change-control.md) and specific live-action
authorization. The 2026-10-07 exact reviewed encrypted import plan was applied
for state-only Default adoption: one import, zero additions, changes or
deletions. A subsequent encrypted plan passed the no-change gate and fresh
scoped controller read-back matched the retained baseline. See
`unifi_default_persistent_adoption_2026_10_07` in inventory. A separate fresh Drive ciphertext/key restore subsequently passed in an
isolated backend: exactly that resource, serial 2, no outputs, wrong-key
rejection and a gated normal-TLS no-change plan. See
`unifi_default_adopted_state_drive_restore_2026_10_07` in inventory. The test
reused local configuration, provider package, private baseline and keyring
audit credential; the encryption key came only from Drive. It does not prove
complete workstation-loss recovery.

Offline root checks use only a private disposable copy, a temporary HOME, a
clean environment, and the retained mirror configuration. Run
`tofu init -backend=false -lockfile=readonly` and `tofu validate` there.
These checks need neither controller credentials nor a persistent passphrase
and do not initialize the real backend. Provider schema loading in this root
requires the encryption variable; use the verified distribution fixture for
credentials-free package schema evidence instead. Keep generated
`.terraform` working data out of this source directory.

## Actual backend locking

The 2026-10-07 corrected test acquired the actual private backend lock,
rejected a concurrent real-root plan, released the lock, and then produced a
no-change plan with unchanged ciphertext. See
`unifi_actual_backend_lock_corrected_2026_10_07` in inventory.

For console-based verification, pass the absolute actual state path with
`-state`: OpenTofu 1.13.0 [console defaults](https://github.com/opentofu/opentofu/blob/v1.13.0/internal/command/arguments/console.go#L26-L29)
and [local CLI overrides](https://github.com/opentofu/opentofu/blob/v1.13.0/internal/backend/local/cli.go#L19-L22)
otherwise select working-directory state instead of this configured backend.
The initial failed observation is retained, not counted as a passing test.
This local lock test does not establish cross-machine coordination. Repeat
independent recovery whenever adoption changes the state.

For isolated recovery, use a distinct `recovered.tfstate` backend filename and
`tofu init -reconfigure`; persist and compare ciphertext hashes before and
after each phase. The first same-directory `terraform.tfstate` attempt left
an empty isolated target and an encrypted backup. Implicit migration is the
leading explanation, not a proven root cause. Its failed receipt is retained;
the corrected test preserved bytes through every phase. Never accept an empty
state as a successful restore of adopted resources.

## Default-network adoption gate

Keep `network_id` and `baseline` in private custody; supply their JSON through
child-process variables or a private file outside this root. The baseline maps
actual API DHCP server/guard flags and `dhcpd_ip_1..3` server slots, filters absent
slots, and canonicalizes the observed numeric lease to provider duration syntax.
Do not invent missing values or suppress drift with `ignore_changes`.

Pipe decrypted saved-plan JSON directly into `check-plan.sh`; do not save the
JSON, because provider fields may contain unmarked secrets. Before adoption,
`check-plan.sh --default-import <expected-controller-id>` accepts only one
`unifi_network.default` no-op import from the pinned provider, with no outputs,
unknowns, drift, deferred work or error diagnostics. Without arguments it
requires the same one-resource no-change plan without a new import. The gate
requires the supported `errored: false` field; `complete` is absent from this
OpenTofu 1.13.0 JSON but must be true if supplied. Negative cases are checked by
`bash tofu/unifi/tests/test-check-plan.sh`.

The semantic gate alone does not bind an apply artifact. Recheck source, lock,
baseline, actual state and saved-plan hashes, compare a fresh controller read,
and run the gate again on that exact encrypted artifact before applying it.
An import-only apply updates OpenTofu state; any create/update/delete or live
drift stops this adoption path. Require encrypted-state read-back and a
subsequent no-change plan, then recover the adopted state from independent
custody. Initial empty-backend recovery does not cover these resource contents.

## Two-resource adoption checkpoint — 2026-10-07

The exact reviewed encrypted WLAN plan imported one WLAN with zero additions,
changes or deletions. State now contains `unifi_network.default` and
`unifi_wlan.existing`, serial 3, with no outputs. Fresh retained controller
fields matched, and a subsequent encrypted whole-root plan passed the no-change
gate. Both `passphrase` and `passphrase_wo` remain known null; the root does not
manage the existing WLAN password. See
`unifi_wlan_persistent_adoption_2026_10_07` in inventory.

Keep `wlan_id` and `wlan_baseline` private alongside the network variables.
`check-plan.sh --wlan-import <expected-wlan-id>` accepts only existing Default
no-op without an import plus the expected WLAN no-op import. The current
whole-root no-change mode is `check-plan.sh --network-wlan-nochange`; it
requires exactly both addresses without imports and known null WLAN passphrase
attributes before/after. No-argument and `--default-import` modes deliberately
remain Default-only for their earlier checkpoint; they do not automatically
accept an expanded root. Tests cover positive and negative cases for each mode.

At this checkpoint, the two-resource state and its dedicated key were recovered from
personal Drive at 20:24 UTC on 2026-10-07. Isolated recovery verified exact
resource identities, serial 3, null unmanaged WLAN passwords, recovered-state-only
baseline reconstruction, wrong-key rejection and a normal-TLS whole-root
no-change plan. All 22 ciphertext checkpoints matched; source and actual backend
were unchanged. Task 7.3 passed independent acceptance and is complete.
Local HCL/runtime/provider mirror and the audit credential were reused, so this
is not full workstation-loss recovery. Earlier browser/download failures remain
historical receipts. See `unifi_two_resource_drive_recovery_2026_10_07` in inventory.


## USB management client adoption preparation — 2026-10-10

This preparation was superseded later on 2026-10-10: the exact USB client was
imported through a gated encrypted plan, and the resulting three-resource state
passed independent recovery. See `unifi_usb_client_adoption_2026_10_10`,
`unifi_three_resource_drive_recovery_2026_10_10`, and
`unifi_usb190_independent_state_recovery_pass_2026_10_10` in inventory. The
one-time import blocks have been removed from the managed source. The details
below record the preparation sequence and remain useful as the import contract.

The management client is MAC `3c:18:a0:44:1e:95`; its import ID is that
colon-separated MAC, not the controller client object ID.

Before any provider read or import plan, confirm that this exact client still
exists through a normal-TLS API read. The pinned provider's client Read can
create a missing client, so a nominal refresh is not inherently read-only.
Until that fallback is removed, client import planning and refresh also wait
for the UniFi maintenance window; a fresh existence read cannot eliminate a
concurrent removal race. No such provider call has run.
Preserve its mapped writable fields from a fresh allowlisted controller read;
missing booleans are not observed false. Do not set the resource's `network_id`
from ordinary LAN membership: it controls a virtual network override.

Prepare baseline adoption without `fixed_ip`, with `prevent_destroy` and
`skip_forget_on_destroy = true`. The dedicated
`check-plan.sh --usb-client-import 3c:18:a0:44:1e:95` mode admits exactly the
existing network/WLAN no-ops and the expected USB client no-op import, including
identical client before/after values and MAC identity. After adoption,
`--network-wlan-client-nochange` requires the same three resources without
imports. These modes are preparation gates; they do not expand the present
root or replace the current two-resource gate until adoption occurs.

Setting `.188` as `fixed_ip` is a separate proposed update after baseline
adoption, address-conflict/reservation checks and administrator verification.
The no-op gate rejects that update. The separate
`check-plan.sh --usb-client-reservation` gate admits only the adopted USB client's
update from an explicitly empty `fixed_ip` to `192.168.0.188`, alongside the
existing network/WLAN no-ops. It requires the same MAC, no import or relocation,
explicit `complete: true` and known-value evidence on every resource, actual
object snapshots for network/WLAN, and exact equality of every other client
field and key. Missing,
null or already-reserved before values require reconciliation, not this gate.
Bind the reviewed encrypted artifact to fresh controller/state/source evidence
and verify the controller's address ownership and mapped-field read-back before
host cutover. The gate alone does not prove reservation application or exclusivity.
UniFi writes retain the 23:00–04:00 Eastern maintenance window and 03:00 new
persistence cutoff. Host cutover and independent rescue acceptance remain in
[the USB management plan](../../host/pve/usb-management/plan.md).

## Isolated recovery refresh gate

`check-recovery-refresh-plan.sh <observed-controller-last-ip>
<original-usb-values-sha256>` is separate from the normal no-change gate. It
accepts only an OpenTofu 1.13.0/JSON 1.2 refresh-only plan with one USB client
drift update: exact MAC and reserved `fixed_ip` remain unchanged, and `last_ip`
alone changes to the canonical IPv4 address supplied from a fresh allowlisted
controller read. The second argument binds the drift's `before` object to the
canonical hash of `unifi_client.usb.values` from the independently validated
original state. The pinned 1.13.0 refresh-only serializer omits
`resource_changes`, emits no planned resources, and puts refreshed resource
values in `prior_state`; the gate requires this shape and cross-checks that the
single drift's `after` object equals that refreshed USB state. It rejects
outputs, imports, incomplete/error/deferred plans, unknowns, other drift, and
any other changed value or sensitive-value mask.

The gate checks plan contents, not how the plan was produced. An isolated
recovery runner must invoke the pinned `tofu plan -refresh-only -out=<private
plan>` itself, retain the encrypted saved plan, derive the USB values hash from
the validated original state without printing it, and feed `tofu show -json`
directly to this gate with the fresh controller `last_ip` and hash. It can then
apply the exact same saved plan by hash. Keep decoded JSON in memory; saved
plans and `show -json` may contain sensitive values. After the state-only
refresh on the isolated recovered backend, run a fresh normal plan through the
unchanged `--network-wlan-client-nochange` gate. Never use this gate to admit a
normal plan or a controller update. The provider's client Read can create a
missing client, so require the immediate normal-TLS existence check and keep
the known concurrent-removal race in the execution decision.

`bash tofu/unifi/tests/test-recovery-refresh-plan.sh` checks the drift gate's
positive and negative cases and runs an encrypted, local-only
`terraform_data` saved-plan rehearsal with OpenTofu 1.13.0. That fixture
confirms the real no-drift refresh-only JSON omits `resource_changes` and
`resource_drift`, applies only the reviewed saved plan, and leaves logical
state unchanged even when configuration has a pending update. The synthetic
single-drift fixture checks the gate's pinned JSON shape and original-state
hash binding. Neither fixture exercises a provider refresh or UniFi
controller; they are not evidence for the live USB client.

## Portable configuration and provider custody — 2026-10-07

An explicit 11-member recovery package now retains the frozen root HCL, lock,
strict gate, baseline helper and patched linux_amd64 binary/manifest, together
with a relocatable mirror recipe. It excludes state, plans, credentials, private
baselines, keys and working data. Extracted member hashes, checksum-locked
backend-disabled initialization and exact-root validation passed. Provider
schema loading passed in a separate minimal provider-only fixture without a
backend; schema discovery against the full backend-disabled root required
backend initialization and failed. The original failure is preserved.

The package was encrypted with the existing network configuration-envelope key,
with exact local decryption and wrong-key rejection verified, then uploaded to
owner-only personal Drive beside that key's existing recovery copy. Returned
size, parent and permissions were verified. At that custody checkpoint, remote download/decryption had not been tested;
the later actual Drive recovery below supersedes that open gate. Local loading
and upload metadata alone do not prove workstation-loss recovery. Receipts are under ignored
`inventory/local/unifi-package-recovery-2026-10-07/`, with dated provenance in
`inventory/network.yaml`.

After relocation, regenerate the package's mirror configuration and always
initialize an actual restore with `-reconfigure` plus a fresh absolute
`-backend-config=path=.../recovered.tfstate`. Never use the bundled relative
backend path unchanged. The separately recovered UniFi state key is still
needed for state; this package's envelope uses the network-backup key.


A subsequent supported connector original-file download returned the current
8,526-byte state ciphertext with exactly the expected SHA-256, using its raw
inline response rather than the previously failing streamed file reference.
This verifies remote state bytes without browser use. At that connector checkpoint no plaintext recovery key
was materialized and no isolated current-state restore ran; the later 20:24 UTC
recovery above completed those gates. See `unifi_two_resource_state_raw_connector_download_2026_10_07` in inventory.


## Actual package Drive recovery — 2026-10-07, 20:25 UTC

Ordinary personal Chrome downloads supplied the encrypted package and the
network-envelope key. Without keyring lookup, exact archive decryption,
wrong-key rejection and all 11 allowlisted member hashes passed. The downloaded
provider mirror loaded after relocation with a checksum-locked, backend-disabled
init; exact-root validation and separate backend-free schema discovery passed
(28 resource types). No controller call or state restore occurred in this
package check. The actual backend was unchanged. Local OpenTofu remains a
prerequisite; this does not prove full workstation recovery. Downloaded plaintext
keys and task-owned duplicate Downloads files were removed. See
`unifi_portable_package_drive_recovery_2026_10_07` in inventory.

The reservation mode and legacy modes pass both scoped plan fixture suites and
Bash syntax checks. The fixtures reject missing snapshots/completion/known-value
evidence, wrong address or MAC, unrelated field/key changes, imports and
replacement, while preserving legacy omission behavior. No actual reservation
plan, provider refresh, import, update or controller acceptance has run.


## Owner API-key authentication, October 10

The operator completed MFA for the existing Owner account. Normal-TLS
`/api/users/self` read-back verified Owner, Super Admin and Network admin
permissions; a separate requests client repeated the identity check using the
privately retained session. The pinned provider cannot consume that session or
complete the MFA challenge. Its supported local API-key path avoids password
login. A named `homelab-tofu-group7` key was created through the installed
Integrations control and stored with exact read-back in GNOME keyring:
`service=unifi`, the verified controller hostname,
`purpose=opentofu-api-key`, `name=homelab-tofu-group7`. No value belongs in HCL.

For this path, clear inherited variables as above, supply `UNIFI_API_KEY`
privately, and leave `UNIFI_USERNAME` and `UNIFI_PASSWORD` unset. Keep normal
TLS and local routing enabled. API-key-only GETs for networkconf, rest/user and
static-dns returned 200 on October 10. This establishes those reads, not a
configuration-write permission test. The key inherits the Owner account's
permissions; it is not the dedicated read-only audit identity.

The initial USB import declaration set `allow_existing=false` and
`skip_forget_on_destroy=true`. The real import plan proposed an update because
its importer supplies the opposite defaults; the gate rejected it and no apply
ran. Baseline adoption now uses the importer defaults and `prevent_destroy`,
without a reservation or network override. Do not weaken the import-only gate
to admit a controller update disguised as adoption.
