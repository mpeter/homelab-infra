# Brocade change-job preparation

The [port-description contract](brocade-port-description.yaml) defines the first
bounded switch-change workflow required by Task 7.4. Its actual fixed CLI cycle
and exact inverse passed on October 9; Task 7.4 is complete. See
`brocade_fixed_cli_cycle_acceptance_2026_10_09` in inventory and the fixed CLI
section below. Port `1/1/47` was selected from fresh link/MAC reads and repository
reserved-purpose review. Future runs require fresh admission evidence.

Preview binds the stable baseline, forward/inverse commands and expected delta.
Apply requires that exact preview, a fresh independently recovered encrypted
configuration backup, a dedicated write identity and the tested rescue path.
Verify compares complete configuration and checks recorded management paths.
Rollback restores only the description after excluding unrelated changes; it
does not restore the appliance or change forwarding. The first exercise remains
unpersisted and must finish with an exact original-baseline readback.

The existing [audit-identity bootstrap](../network-audit/README.md) is a separate
account-admission workflow. Its successful apply/read/remove exercise does not
satisfy the generic switch-change jobs or device-restore acceptance. Native AAP
registration follows Task 8.2; repository entrypoints and their offline checks
can be prepared first.

The preparation notes below retain their original limited results. The later
fixed CLI acceptance supersedes their open Task 7.4 status. Separate UDM recovery
and forwarding gates in Task 7.2 remain open; AAP registration is Task 8.2.

The [read-only port collector](collect-port-evidence.py) is now executable and
verified separately from the change jobs. It accepts one front-panel candidate
from `1/1/1` through `1/1/47`, authenticates only as `homelab_audit`, and runs
the existing three audit reads plus `show interfaces brief`, `show mac-address`
and `show interfaces ethernet <candidate>`. It preserves the original audit
allowlist. Complete raw responses and their hashes stay in an exclusive private
runtime; the public result does not include configuration or credentials.

Run `python3 collect-port-evidence.py --port 1/1/47` inside the pinned execution
environment, with `BROCADE_KNOWN_HOSTS` naming the accepted private pin and
`BROCADE_RUNTIME_PRIVATE` naming an owned mode-0700 directory outside Git.
Supply only an `audit_password` JSON object through stdin. The accepted launch
uses a read-only source mount, `--userns=keep-id`, `--security-opt label=disable`,
a fresh tmpfs `/tmp`, `PYTHONPYCACHEPREFIX=/tmp/fresh-source-cache`, and
`PYTHONDONTWRITEBYTECODE=1`. The fresh cache path prevents loading workstation
bytecode in place of the reviewed sources. Do not use Podman's `:Z` or `:z`
mount options: they change the workstation's source labels.

For the current R8 trunk qualification read, add `--r8-vlan-tables`. This adds
fixed `show vlan` reads for VLANs 1, 10, 20, 30, 40 and 132 in the same pinned
session and records each command's raw-capture digest. It remains read-only.

On October 9 at 01:31 EDT, the reviewed collector completed in the exact pinned
image. Candidate `1/1/47` was down, its detailed read reported about 16 days
without link, and none of the complete 64 learned-MAC entries used it. Full
running/startup hashes still matched the accepted persistent-audit baseline.
See `brocade_port_evidence_collection_2026_10_09` in
[inventory](../../inventory/network.yaml). These are dated observations;
reserved-purpose review, exact description syntax/serialization, a dedicated
writer and the recovery prerequisites remain open. The collector deliberately
does not assert unused-port readiness or perform an interface change.

Twelve network-disabled tests, lint/format and scoped type checks passed, with
independent Python and security review. Future preview/verification should use
a credential-free configuration engine; apply/rollback need a separate bounded
writer that coordinates the existing per-switch lock and pending guard. Neither
an offline preview nor a disabled writer stub closes the change-job acceptance.

The credential-free `port_description.py` now renders a private draft preview and
classifies complete configuration readback as unchanged, applied or uncertain.
Its actual captured-baseline replay passed with `unchanged`. Ordered full-state
comparison preserves opaque interface stanzas and the persisted audit account.
The draft always reports `admitted: false` and `apply_enabled: false`: predicted
insertion order for an absent interface is not observed device serialization.
It has no network transport or apply/rollback implementation. Fourteen pinned
network-disabled tests and independent Python/security reviews passed.

The separate `inspect-port-syntax.py` uses the accepted pin and root diagnostic
session to inspect only fixed `port-name ?` and `no port-name ?` help on `1/1/47`.
Neither query includes a carriage return; Ctrl-C must produce a fresh empty
prompt before continuing. Complete configuration reads bracket the inspection.
The first attempt stopped on an unexpected help echo without `?`, before any
setting value or reset command. A fresh dedicated-audit read at 01:50 EDT verified
the original matching running/startup hashes. That failed attempt is retained.
The observed echo form now has complete and byte-fragmented fixtures; all fourteen
pinned offline tests and independent Python/security reviews pass. Help inspection
does not prove serialization, apply/inverse acceptance or device recovery.

The second help inspection stopped on the literal `^C` cancellation echo, before
the second query or a post-inspection read. Fresh dedicated-audit readback at
01:55 EDT independently verified the unchanged full running/startup baseline.
The cancellation-only fix accepts one exact `^C` followed by the required newline
and empty pinned prompt; fifteen offline tests and both reviews passed. All 41
combined network-job tests pass. Both failed attempts remain genuine failures.

At 01:57 EDT the reviewed inspector completed both help queries, cancelled each
to an empty prompt, exited configuration mode and verified the complete original
running/startup configuration before and after. `port-name ?` offers an ASCII
string; `no port-name ?` also offers a carriage-return option. No setting value or
reset command was executed. See `brocade_port_description_help_2026_10_09` in
inventory. This establishes help behavior; observed serialization and an actual
description/inverse exercise remain open.

The first serialization exercise is specified separately from an operational
preview in [the temporary writer plan](writer-identity-plan.md). The new
`classify_observed_serialization` engine API recognizes an actual insertion by
removing only the target block and comparing every remaining ordered line with
the baseline. It permits the temporary writer's intentionally different startup
anchor. The capture wrapper requires an exact final restore; any final drift
reports uncertainty, even if the initial description read was unchanged.
Twenty-three pinned offline engine tests pass. A real unchanged-baseline replay
passed as a negative control and reported no observed insertion. These checks
establish classifier behavior, not live serialization or writer admission.

`port_writer.py` supplies a separate fixed-identity transport library; it has no
CLI or exercise admission path. The caller must hold the shared lock, preserve
pending intent, prove its fresh baseline and recovery gates, and durably record
intent before a leaf send. The transport-free exercise orchestration now exists;
its operational adapter, account bootstrap and live acceptance remain open. Do not use the library directly
as an accepted apply job.

Both reviews approved the corrected writer library. Seventeen pinned offline
transport tests and all 67 combined network-job tests pass with warnings treated
as errors. An initial review rejection is preserved in inventory: an async intent
callback could bypass recording. The corrected boundary permits only a synchronous
`None` result and rejects every other result before sending the leaf. These checks
cover the library; they do not admit its missing outer exercise workflow.


The legacy audit-bootstrap mutating CLI now holds the canonical
`brocade-persistence-ledger/lock` and rejects any existing `pending.json` before
transport or credentials. Read-only preflight remains available. This guard
covers the CLI routes; trusted direct library callers must hold the outer guard.
Both reviews approved this boundary and its writer source-binding update.
All six isolated audit modules passed 117 pinned offline tests with warnings
as errors; the bootstrap/writer integration passed 52 tests.

`port_exercise_ledger.py` prepares an operation-specific journal under that same
lock. `port_exercise.py` coordinates the temporary account, fixed description,
exact inverse and account removal through an injected trusted adapter. Each
write requires durable intent and a fresh full prior-state check; uncertainty
retains pending and stops further writes. These are library implementations;
no operational adapter, CLI or live exercise admission is supplied. Initial
ledger review found descriptor-lifetime and recovered-record durability defects;
its first passing tests did not establish acceptance. Both defects are repaired
and independently re-reviewed: closed contexts reject reused descriptors, and
validated recovered records and their directories must sync successfully before
continuation. Twenty-two real-filesystem ledger tests pass.

The exercise receipt distinguishes the temporary account-only serialization
baseline from the original and final saved configurations. Initial Python review
caught the earlier ambiguous hash labels; the corrected fields and complete-cycle
assertions preserve each state's identity. Sixteen real-ledger orchestration
tests and all 105 combined network-job tests pass. These checks establish the
library protocol; fresh source-bound live evidence remains required.

The proposed temporary account uses privilege 4, as defined in the vendor's
08.0.30 guide linked in [the writer plan](writer-identity-plan.md). That level
permits broader port configuration. Exact firmware access and denial behavior,
account bootstrap/removal, fresh capture provenance and the contract's recovery
requirements remain live prerequisites. Local lock exclusion depends on every
caller adopting the same runtime parent; it is not a cross-host lock.


The fixed account transport is now implemented in `writer_account.py`.
`account_session` verifies the accepted SSH key before reading the root
credential, then completes root's own enable challenge. Each session permits
only one creation or removal of `homelab_writer`; creation fixes privilege 4
and requires the synchronous intent callback before sending its leaf. Nineteen
pinned offline tests and both independent reviews passed. This supplies transport,
not writer-privilege acceptance or authority to bootstrap the account live.

`exercise_observation.py` supplies separate audit-only reads during the temporary
account cycle. Startup must remain the original anchor; the outer classifier
checks the unsaved running state. The ordinary stable collector continues to
require matching running/startup. The observer's private bootstrap specialization
captures received bytes before decoding and adds its own source provenance;
complete authentication/command captures remain intact. Initial review rejected
its inherited immediate-prompt return because a queued final denial could remain
unread. The next correction exposed a second problem: terminal rendering could
erase raw initial/enable denials behind a carriage return. Both rejected sources
and findings remain in inventory. The accepted reader drains queued bytes, checks
raw errors and overwrite controls before rendering, and requires a bounded quiet
interval before accepting a complete boundary. Twenty-three pinned tests and
both targeted reviews passed, including raw-denial, queued-tail, fragmented-prompt
and permitted-pager controls. All 159 combined network-job tests pass with
warnings treated as errors. This establishes bounded library behavior; it does
not prove a live observation or rule out arbitrarily delayed network data.

`exercise_adapter.py` connects the fixed account and description transports to
independent observations and the reviewed orchestrator. It requires explicit
trusted admission/recovery/access callbacks and lazy credential providers; those
callbacks own actual operational facts. Twelve real-ledger composition tests and
independent reviews passed. Each write uses a fresh pinned session and guarded
intent callback, and failure leaves the outer pending journal intact. Returning
`None` from a gate is a synchronous contract, not evidence that live prerequisites
passed. No operational CLI or admission policy is supplied. The adapter remains
dependent on accepted observer behavior and fresh source-bound live evidence.

An October 9 review found that repeated configuration equality alone did not
recheck whether the selected port had become active. The adapter now obtains a
fresh complete observation and invokes the existing unused-port parser at every
new-change gate, including the durable callback immediately before a leaf is
sent. Link activity, a learned MAC, incomplete tables or an existing description
reject the new change. The parser and its dependencies join the source bindings.
Inverse/removal continue to use the separate recovery gate, so the exercise's
own description does not block its inverse. Offline tests cover activation
during writer-session setup and preserve pending intent without automatic
inverse or removal. This correction supplies no operational admission or CLI;
actual recovery, writer and live exercise acceptance remain open.


The first actual observer attempt stopped during an ordinary incomplete MAC
response. Its completed running/startup reads matched the saved baseline; it did
not complete the six-command workflow. A correction to wait for delayed bodies
and split CRLF passed 26 tests, both reviews and 162 combined tests. The next
switch attempt stopped at a normal startup page prompt awaiting its erasure;
only its complete running read is accepted. Both failed captures keep their
original source bindings in inventory. A check-only admission report is being
prepared separately; neither failure admits a writer or completes Task 7.4.


The pager correction now waits for only an exact trailing prefix of the observed
page prompt and its erasure, within the existing deadline. Complete prompts or
challenges before pager traffic reject before sending a continuation; a pending
pager never completes a command. Initial review reproduced a pager-after-prompt
acceptance defect; that rejected source remains recorded. Thirty pinned tests,
static checks and both targeted reviews passed after the chronology repair.
All nine existing network-job modules passed 166 pinned offline tests.

At 03:12 EDT the corrected observer completed all six fixed reads in the actual
pinned image. All ten private captures, response correspondence and wire digest
were independently replayed; complete running/startup remained the saved
baseline. See `brocade_exercise_observer_attempt_4_acceptance_2026_10_09` in
inventory. This is read-only observation acceptance. Writer privileges, actual
description serialization/inverse and the recovery gates remain open.


`exercise_admission.py` now provides a credential-free, check-only CLI. Run it
inside the pinned image with a read-only private capture mount:

```sh
python3 exercise_admission.py --check \
  --evidence /private-evidence/evidence.json \
  --captures /private-evidence/homelab_audit-fh3geoe8
```

Supply the actual directory containing the ten captures. The checker records its
explicit mapping from the original container path; it never rewrites the saved
capture provenance or opens a transport. It verifies private file ownership and
modes, every capture hash, wire concatenation, own-audit authentication, complete
command boundaries, reviewed source bindings and the stable full baseline. Its
complete brief/MAC/detail parsing rejects active ports, truncated tables and
contradictory descriptions.

Exit zero means only that saved inspection passed. The report stays
`draft_blocked`, `admitted: false` and `execute_available: false`. External gates
are labeled as facts not verified by this check, preserving separate dated
backup/help/window evidence. It does not authenticate original execution, verify
the actual image, establish current access or invent an expiration interval.

Both reviews initially rejected SGR-hidden terminal/denial handling and a
contradictory selected-port name. The corrected checker and 26 focused tests
passed static checks and both independent reviews; all ten network-job modules
passed 192 pinned offline tests. Root replay of the accepted 03:12 EDT capture
verified 66 physical-port rows and 67 learned-MAC entries, with port `1/1/47`
down, no learned MAC and no description. See
`brocade_saved_evidence_inspection_acceptance_2026_10_09` in inventory. These
saved observations do not admit a configuration change.


## October 9 observer source requalification

The audit and configuration validators now accept the exact observed warm-start
`reloaded=by "reload"` footer with horizontal whitespace while rejecting partial
or unfamiliar suffixes. A shared-vector regression checks both validators;
provenance regressions reject mixtures of current and historical source hashes.
The fresh read-only six-command observation and complete raw/wire inspection
passed against the unchanged rescue baseline. Archived observer evidence was
rejected by the current inspector, with twelve original artifacts unchanged.
See `brocade_observer_source_requalification_2026_10_09` in inventory.

The qualifying suite contains 203 network-job and 18 network-audit unittest tests
in the exact pinned image with a read-only worktree mount and fresh Python cache.
The earlier failed runtime has no evidence manifest; the accepted run used a
new private runtime. Historical observations retain their original provenance.
The separate frozen restoration suite is excluded: its old source pins fail
closed, and those restoration entrypoints remain unqualified. Updated writer
pins have offline review only. No writer or restore was admitted; Task 7.4
still requires operational entrypoints, recovery, serialization and inverse
acceptance.


After the native switch restore, a read-only account-transport probe passed
root login/enable on the actual pinned image without invoking any account leaf.
Fresh dedicated audit evidence at 21:45 UTC still shows selected port `1/1/47`
down, no learned MACs or description, and complete running/startup hashes equal
to the restored baseline. Saved capture inspection passed. See
`brocade_fixed_job_transport_readback_2026_10_09` in inventory. Writer privilege,
account creation/removal and description/inverse remain untested; this read-only
qualification does not admit a live exercise.


## Fixed operational CLI

`port_exercise_cli.py` composes the reviewed adapter and durable ledger for one
unsaved description cycle on `1/1/47`. Its `--dry-run` mode enters the root
configuration path, performs two independent audit observations at the account
leaf boundary, then stops before account creation and verifies the full baseline
again. It creates no pending write intent. The pinned worker decrypts the native
backup with the independent recovery key before device access. Credentials are
JSON on stdin; passwords never appear in command arguments or public receipts.

`--execute` additionally requires fresh privileged serial control evidence held
by the operator, then verifies the temporary writer's fixed help commands after
creation. Each leaf repeats admission and complete baseline checks. Uncertainty
retains pending intent; the CLI initiates no error cleanup, retry or save.
Recovery steps retain their gates without inheriting the forward time deadline.
The launcher fixes the EE image, entrypoint, read-only source and fresh cache.

The October 9 live dry run passed with four independently replayed audit
observations, unchanged running/startup and no pending intent. See
`brocade_fixed_cli_dry_run_2026_10_09` in inventory for exact source and evidence
bindings. The subsequent cache-isolation launcher edit passed 52 tests and 46
subtests plus Ruff and scoped Mypy. Actual writer access, description
serialization and exact inverse remain unverified; Task 7.4 remains open.


## October 9 fixed cycle acceptance

The actual fixed CLI cycle passed at 22:05 UTC. Root created the temporary
writer, whose fixed help access passed; the writer set and cleared the selected
unused-port description; root then removed the writer. All nineteen independent
audit observations, 190 raw captures and eight durable phases replayed
successfully. Startup never changed. Both final configurations exactly match
the original baseline, the completion receipt passed, and pending intent is
absent. Original serial SCREEN remains detached and task-owned sessions were
cleaned. See `brocade_fixed_cli_cycle_acceptance_2026_10_09` in inventory.

Observed firmware insertion included the permitted separator and differed from
the diagnostic prediction. The classifier accepted only the target insertion,
and the inverse restored every original ordered line without normalization.
This establishes the fixed job's actual serialization and inverse; it does not
establish least privilege or permission for arbitrary switch changes. The pure
preview/classifier and original draft contract retain their conservative flags;
the operational CLI's dated acceptance is separate evidence. Task 7.4 is
complete. AAP registration remains Task 8.2, and other Group 7 acceptance remains
open.
# Fixed standby VLAN preparation — Task 7.5

`bond_vlan.py` predicts and classifies only removal of the single untagged
`1/2/6` line from the existing VLAN 132 stanza. Every other ordered running
line and the complete startup anchor must remain unchanged; inverse acceptance
requires the entire original configuration. Distinct temporary writer-account
and startup anchors are preserved. It accepts no arbitrary target or commands.
The original archived live baseline passes its preview; live serialization and
default VLAN 1 membership still need observation.

`bond_vlan_writer.py` reuses the exact qualified dedicated-writer transport and
adds only the existing VLAN 132 scope and two fixed leaf forms. A synchronous
durable intent callback must succeed before a leaf is sent. No save, retry or
automatic recovery is supplied. Verified sibling source bytes are executed
directly, preventing foreign cached-module substitution. The observed firmware
help cancellation uses `^C`; longer erase-triplet responses remain unqualified
and fail closed. Dedicated writer help access is not yet verified for VLANs.

The 68 engine, transport and membership tests, Ruff lint/format, scoped strict
mypy and Python/security reviews passed. `bond_vlan_membership.py` consumes the
complete fixed VLAN 1 and VLAN 132 tables, rejecting unexplained fields or
membership changes. Its original-state fixtures match the October 9 read-only
capture; the expected post-change fixture is synthetic and is not live evidence.

`bond_vlan_ledger.py` composes the existing shared lock and canonical pending
path with separate fixed probe, cycle and apply phase chains. Apply retains
pending; only a fully accepted probe or cycle can finish. Its 22 filesystem
tests passed, including an interrupt immediately after pending removal; the
marker is restored before uncertainty is reported. Integration remains in progress. These are libraries for the [fixed desired delta](../../network/brocade/bond-standby-vlan.yaml),
not an operational Ansible admission entrypoint. Shared exclusion, canonical
pending intent, native backup, held serial recovery, fresh host/switch baseline,
exact full read-back and default membership checks belong to that integration.
Task 7.5 remains open; no VLAN leaf has run.


`bond_vlan_probe.py` prepares the help-only writer probe. It uses `1/1/47` solely
as the existing read-only collector anchor for complete configuration evidence;
the fixed VLAN target remains `1/2/6`. Account creation/removal requires durable
intent callbacks, and independent observations must show only the temporary
account delta with saved startup unchanged. Help failure retains pending and
performs no automatic cleanup. Its 27 behavioral/filesystem tests, including caller-binding mutation during
observation, Ruff and
scoped strict mypy passed. The operational CLI launcher is implemented. The dated live results below distinguish CLI failure from separately verified writer access.

`bond_vlan_probe_cli.py --probe` is the operational help-only launcher. It starts
the pinned execution image with read-only sources and credentials on stdin,
checks the independently decrypted native recovery material, and holds the
canonical persistence lock. New actions require fresh privileged serial proof;
recovery checks the same proof identity and live SCREEN without rejecting cleanup
solely because the timestamp aged. No VLAN change or save mode is exposed.
Its 33 offline launcher/composition tests, Ruff and scoped strict mypy passed
(`no-untyped-call` is disabled for the existing untyped CLI helpers). The privilege-4 writer was denied VLAN scope. The dedicated privilege-0 writer verified both fixed help forms in a separate guarded operation, then was removed with exact original configuration read-back; see the October 9 inventory records. The CLI stopped before help on the firmware omission of default privilege 0; its classifier has been corrected. No VLAN leaf has run.

`bond_vlan_observation.py` captures only `show vlan 1` and `show vlan 132` through the dedicated audit identity, with guarded reads, exact echo/prompt boundaries and raw hashes. Twenty offline tests, Ruff and scoped strict mypy passed. The separate membership parser owns before/after acceptance.

`bond_vlan_cycle.py` prepares a fixed unsaved forward/inverse cycle with complete configuration and VLAN membership at each boundary. Twenty-four offline tests, Ruff and scoped strict mypy passed. The October 9 live operation verified both the move and restoration of standby 1/2/6; its inverse response included a normal acknowledgement that the echo-only parser rejected. Automatic cycle completion therefore failed. A separate fixed inspection and account cleanup verified original running/startup and membership, with 418 raw captures independently replayed. See `brocade_bond_vlan_actual_change_restore_2026_10_09` in inventory. This is switch change/restore evidence; Task 7.5 still needs host activation and physical disconnect acceptance.


`bond_vlan_apply.py` performs the fixed unsaved standby alignment with complete
configuration and membership checks. Its successful seven-phase operation removes
the temporary writer and retains the canonical pending record. The October 9
actual apply passed; subsequent Proxmox activation and normal management/guest
traffic also passed. See `brocade_bond_vlan_alignment_2026_10_09` and
`pve_bond_activation_2026_10_09` in inventory.

`bond_vlan_persist.py` continues that exact apply under its original lock and
runtime. It requires the original source binding and phase chain, fresh host
acceptance and exact configuration/membership; it writes intent before one save,
verifies both running and startup against the desired state, then writes a durable
receipt before clearing pending. Unknown outcomes retain the blocker and cannot
blindly resend. Twenty-one focused persistence tests plus the existing apply and
ledger tests pass (70 total); Ruff and scoped strict mypy pass. Transport and live
admission remain the caller's responsibility. Physical cable failover acceptance
is separate, so persistence does not complete Task 7.5.

`trunk_plan.py` is the offline Task 7.6 command planner for the saved bond
baseline, firmware and three selected trunk ports. Its public API binds the
complete running/startup pair to the fixed baseline and produces the reviewed
22 commands. Eighteen tests cover invalid inputs and drift; both retained
help-session configuration pairs also pass, with exact command-preview equality.
It has no live writer, qualified inverse or predicted configuration serializer.
See the [trunk execution prerequisites](../../network/brocade/vlan-trunk-commands.md).

`trunk_observation.py` diagnoses the complete unsaved trunk configuration while
requiring exact baseline startup and preservation of all unrelated running
lines. Candidate grouping and ordering remain unqualified firmware behavior.
The fresh October 10 00:45 UTC audit capture passes as unchanged; see inventory.

`trunk_ledger.py` records intent and observation for each fixed command under
the existing persistence lock. Reopening validates the original runtime and
entire record chain; unanswered intent prevents automatic resend. Every outcome
retains pending state until a future qualified completion or recovery workflow
handles it. The library supplies no transport, inverse, save or pending-clear
operation. These modules prepare Task 7.6; they do not authorize execution.

`trunk_step.py`, `trunk_writer.py` and `trunk_apply.py` connect the fixed
command plan to per-command observation and journal intent. The runner checks
exact intermediate VLAN membership, fresh audit evidence and the actual source
manifest; callbacks expire after each send and failures stop the sequence.
The supplied-console transport permits only commands 1–22 and has a conservative
echo-only parser that still requires firmware qualification. No connection or
operational CLI is supplied. All outcomes retain pending; no inverse or save is
available. The combined trunk and legacy journal suite passes 362 tests plus
four subtests; Ruff and combined strict mypy with `--follow-imports=silent` pass.
The exact pinned image also passes network-disabled imports and recorded
step-zero replay. These checks do not establish live command or recovery acceptance.


The standby native preparation is separate from the tag-only trunk profile.
`standby_native_observation.py` permits only VLAN 10 on standby 1/2/6 and its
exact `dual-mode 1` leaf while preserving the complete saved baseline and
unrelated running state. Its operational check requires a complete table,
accepted link speeds and native PVID 1 on the primary/gateway; the native phase
also requires PVID 1 on standby. These checks do not prove packet traversal.

`standby_native_transport.py` supplies only the fixed sixteen-command candidate
forward/inverse on a caller-owned root session. It binds its sources, uses the
observed 40G `e40000` interface prompt, and stops on an unexpected echo, prompt
or acknowledgement. The separate standby-native cycle in `empty_vlan_cycle.py`
records all 33 intent/observation phases and checks the exact intermediate
configuration, carrier and PVID state. `standby_native_membership.py` checks
complete VLAN 1/10/132 tables against the restored baseline. Table collection,
source-bound host reads and recovery remain caller-owned; there is no operational
CLI or live admission. Integration passed 772 related tests; the membership
parser and its existing parser passed 88 tests, with lint and scoped strict typing.
See the [standby qualification candidate](../../network/brocade/standby-native-qualification.yaml).
The installed cancelled forward/inverse help and fresh native VLAN 1/132 tables
are recorded in `brocade_standby_native_preparation_readback_2026_10_10`.
The first attempt created only an empty VLAN 10 before an explicit timing stop.
Actual read-back showed that an empty configured VLAN reports no members and
does not increase the installed member-table count. The checker now accepts
only that exact captured marker; it infers neither VLAN existence nor name from
the marker. Those facts remain configuration-owned. Explicit removal passed
complete baseline/host/table checks at 03:34:57 UTC, followed by durable completion
and pending clearance. No tag or native-mode leaf has executed through this
candidate. See `brocade_standby_native_empty_vlan_reconciliation_2026_10_10`.


## Full native trunk preparation — October 11

`native_trunk_plan.py` defines the fixed 35-command forward and 23-command
inverse for standby, primary and gateway ports, preserving native VLAN 1 before
adding VLANs 20/30/40. Partial inverses accept the exact reachable boundaries 7, 13, 19 and 35.
Removing a nonlast tagged port remains in the VLAN prompt and requires an
explicit `exit`; removing the last tagged port returns to the parent
configuration prompt. The plan derives that transition from VLAN membership.

`native_trunk_observation.py` checks exact configuration, startup preservation,
VLAN membership and native operational state. `native_trunk_transport.py` reuses
the existing fixed transport with command-specific prompts, synchronous durable
intent, one dispatch and a permanent failure latch on uncertain responses.
83 plan/observation tests and 124 transport tests passed, alongside Ruff and
scoped strict typing. Python review passed. Dependency-wide strict typing still
reports the inherited `port_writer.py:133` error.

This is preparation, with execution qualification false. The full serial writer
and mode-aware serial observations remain unqualified. The proven standby
exercise uses direct switch SSH; it does not establish a resident gateway-cutover
path. Keep the fixed plan separate from a live admission and retain partial or
unknown outcomes for explicit reconciliation.

### Resident serial preparation

The fixed `native_trunk_serial_plan.py` variant adds explicit EXEC read-back
boundaries: 41 forward commands and 29 inverse commands. The resident candidate
at `network/config-backup-preflight/native-trunk-resident.py` imports the frozen
serial helper and uses two fixed phases. Native hold and read-back share a
60-second deadline; bounded guest validation preserves the 600-second inverse
and 20-second cleanup reserves within the 1,800-second overall deadline.
Unknown dispatch outcomes retain their pending evidence.

The 23 focused resident/serial-plan tests, Ruff, scoped typing, and Python review
passed. Tests emit fork/multithread deprecation warnings; actual target runtime
was read-only verified as Python 3.14.7. This prepares the runner, but does not
qualify actual serial timing, switch modes, gateway cutover, or guest traffic.
The CLI exposes only `--check`; live admission remains false.


### Carrier-failure rollback correction — October 11

The failed live attempt exposed a primary carrier rejection before the inverse
loop and an incorrect nonlast tagged-port prompt assumption. The corrected
resident accepts rollback only from an acknowledged, exact configuration and
membership boundary after the specific primary carrier rejection. Unknown
dispatches and other semantic failures still stop for reconciliation. Recovery
may record the primary Down while requiring the standby and gateway Up/Forward;
complete baseline and unchanged startup remain required. This never converts a
carrier failure into full-trunk qualification. The corrected code passed 299
offline tests; independent review and live qualification are separate gates.


### Active 40G qualification with the primary link down

The resident supports an explicit `PRIMARY_DOWN` qualification mode. It keeps
switch configuration, startup preservation, command acknowledgement and inverse
checks, while accepting the observed primary link Down and requiring the active
40G path and gateway to remain Up. A source-bound read-only PVE observer checks
host state at phase boundaries; it does not select or restore a bond slave.
Guest traffic must independently prove forwarding over the active path, first
at the standby hold and again at the final full trunk state. A missing final
proof with a lost host observer still permits the exact inverse from a verified
switch boundary; unsafe or unknown switch state remains unresolved.

The October 11 read-only host observation confirmed nic5 active at 40G, nic0
Down, USB management reachable and both VMs running. The helper accepts the
bridge's kernel IPv6 link-local address and still rejects unexpected address
ownership or later drift. Management address retention is not required: after
an address change, discover the endpoint and update dependent references.

The resident and helper pins agree, and 205 focused tests passed. The existing
workstation launcher still needs the fresh observer transport and matching
guest-proof integration before this mode can run. This preparation does not
qualify the trunk or admit a permanent switch change.
