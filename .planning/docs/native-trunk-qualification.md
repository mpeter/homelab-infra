# Native trunk qualification — current status, October 14

## Current-source integration update — October 14

The current-source R8 guest-proof parent is now implemented and connected to
the resident entry point. `run_r8_full_trunk_audited_candidate()` constructs
`R8GuestParent`, which binds the fixed PVE host/VM, management TLS, NAS TLS,
Fedora traffic, Brocade observer, acceptance policy and current source closure.
The cycle source manifest includes the parent and guest artifacts; the resident
imports and pins the parent. The audited-runner wiring and source-manifest
contracts are covered by focused tests.

Fresh focused offline verification on October 14 passed 358 tests across the
R8 observer, guest acceptance/producer/generator/parent, root session and
integrated unsaved-cycle suites, followed by 359 resident tests. The resident
suite emitted 16 existing `os.fork()` deprecation warnings; all tests passed.
These results supersede the October 13 notes below that say the current-source
parent was not implemented or that guest collectors and policy remain caller
supplied. This remains synthetic/offline evidence: no live VLAN cycle, held
guest proof, or R8 restoration has run, and the resident still requires a clean
independent recovery prompt plus fresh exact live preflight.

The primary link also remains down after the operator's reported reseat. The
October 14 post-reseat reads show PVE `nic0` without carrier and Brocade
`1/2/2` Down/None, while the accepted R8 baseline and standby path remain
intact. A further read-only PVE `ethtool`/module-diagnostics attempt did not
reach the host: SSH to the stored USB-management address had no route, and the
alternate address rejected root authentication before any command ran. No new
NIC or PHY evidence was obtained; do not repeat that query until its route or
authentication path changes.

## Accepted result and next acceptance gap

R3 corrects only synthetic holder-request serialization. Thirty tests, Ruff,
formatting, scoped mypy, focused independent Python review and actual strict-SSH
transport rehearsal pass. The rehearsal exited 0 in 2.91 seconds. Its source
closure is `17e8b91adbccee101ded7c65276395e8d12a683628ef36b887ece3d3550d1b6f`;
evidence seal is
`06962cbe1d62fd77dfb0ed0ca2fd9fbcffa8aa7813c6f405bdddc27e1f5eb2f2`. This proves
source staging and synthetic artifact transport only.

The next acceptance gap is one current-source, unsaved forward/inverse trunk
qualification, with exact restoration. Production persistence remains gated by
semantic admission and successful source-qualified qualification/restoration. No
root-admission.json may be fabricated from historical replay or failed runs. The
offline blockers are repaired in R4; actual live acceptance is still pending.

## Smallest supported path

Retain the existing strict-SSH transport, PiKVM serial ownership controls,
resident command sequence, observer and read-only guest proof. The transport
blocker required one serializer correction; no new service, protocol, resident
supervisor or generic validation framework is needed. Keep attempted R2 and
successful R3 source stable and retain both actual outcomes.

Inspection found the existing qualification-only cycle at the private
native-full-trunk-split-row-cycle-20261011/cycle.py and its corresponding
held-state-proof.py integration. Both pin historical resident
`71ef92e6017184e4f556a60d4af50df110416a31c71f9e52979d6b1d742414dc`. The accepted
R3 packet instead pins resident
`5e141e089e31dc31404d337c6214450b8191df2bebb4a1d06f6b3bcb96f6fb59`. The
historical consumer is therefore not ready to qualify the current source. Do not
relabel its receipts or replace only a pin while leaving an incompatible
validator/observer path.

The operator authorized fixing both blockers offline. The selected path adds a
separate `qualify` entry point to the current launcher and remote runner in the
editable `native-trunk-qualification-admission-r4-20261011` packet. It reuses
the current staging, observer rendezvous and guest validator. This replaces the
historical duplicate consumer for this acceptance gap. A Claude design
consultation supported this choice; its output remains under
`offline-qualification-admission-20261011/consult.stdout` in the scratch root.

Qualification must omit `operation`, persistence holder/save hooks and service
objects when launching the resident, selecting its normal unsaved inverse path.
The remote parent constructs its channel after the fork and explicitly pumps
observer/guest events until terminal export. This avoids retaining persistence
custody on a normal unsaved cycle and leaking SSH channel descriptors into the
resident. These boundaries passed local subprocess regressions and focused
review; they have not yet been exercised in a live R4 qualification.

R4 implementation is complete and verified offline: 59 tests pass; the 22
affected semantic/admission tests passed again after test-only style fixes.
Ruff, formatting, scoped mypy and offline-check pass. Focused independent Python
review has no remaining correctness blocker. The exact code closure is
`8300dfc72c02c95092722b2b306f00d7efee8551806c0bdc0e0a50b3bc26addf`; the evidence
seal is `4a6ddb9ab2d2a25889ce8a7f4b523ca7d56ee172125671e0d2ca28a077f27aa3` (127
files). See the packet result.md and verification-r4 outputs. No R4 live
transport or qualification occurred. These checks remain offline. Do not invoke
its `qualify` or `run` mode against a live endpoint as part of this repair.
Distinct qualification and restoration summaries reference one immutable,
source-bound operation record outside the code closure. The semantic and
consumer regressions and independent review pass; the exact R4 sources are now
frozen. A changed closure needs its own matching synthetic transport receipt
before any later live launch; R3's receipt cannot admit R4. Live
custody/baseline/recovery preparation remains a separate checkpoint.

## Admission preparation

Semantic validation is implemented in the current consumer before production.
Keep its current manifest, checksum, path and transport checks. Successful
admission must additionally establish, from actual receipt contents:

- The qualification and restoration operations completed successfully; rejected,
  failed, timed-out, incomplete or synthetic receipts cannot qualify persistence.
- The resident/observer/guest-validator sources and complete relevant source
  closure are the ones being admitted. Historical old-source receipts cannot be
  relabeled as current qualification.
- Qualification and restoration name the same operation, baseline, expected
  target, environment and recovery bindings. Receipt hashes alone are insufficient.
- Restoration read back both running and startup at the selected baseline,
  recovered guest/management behavior and cleared only its owned pending marker.
- Evidence retains original timestamps and provenance; replay does not become
  fresh live evidence by replacing source identifiers or recomputing hashes.

The verifier uses actual produced schemas and reruns the current guest
validator. Its final host sample establishes
topology/guest-running/USB-management restoration; it does not claim a
post-inverse guest DNS/TLS probe. Full network acceptance still requires the
live checks below. Use the actual produced schemas. If a required assertion is
absent, keep the receipt non-qualifying rather than infer it. Focused
regressions must reject hash-correct failed receipts, old-source receipts,
synthetic receipts and mismatched baseline/operation bindings, while admitting a
complete current-source successful pair. Any consumer source change requires its
own freeze and matching transport receipt; the R3 result cannot admit a
different launcher closure.

## Live prerequisites and exact scope

### October 12 accepted-target mismatch

The accepted R8 save is still current: pinned read-only Brocade capture at
08:14:09 UTC reports running=startup=`01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`,
ICX6610-48P / 08.0.30uT7f3, 111 canonical lines. A later dedicated-audit
collector completed at 08:36:48 UTC with all 65 active MAC entries, but did not
contain iDRAC MAC `d4:be:d9:f0:c6:81`; the Brocade is not the port-identification
source for iDRAC. The collector made no switch change. Its private evidence is
under `~/.cache/agent-scratch/management-matrix-20261012/brocade-mac-lookup/`.

The frozen R4 plan still pins the older saved baseline
`8ba673bd4d2c842085b4fba39ff278192352c69926ab0c1c6b1c362edcfac2cd`. Its
forward creates VLANs 10–40 and dual-mode leaves; its inverse deletes those VLANs
and removes native leaves. It must not be launched against the accepted R8
target. A focused replay against the current accepted `expected-target.cfg`
returns `target VLAN already exists`; bypassing that planner guard reaches the
observer rejection `baseline native mode already configured`. This proves the
R4 consumer is bound to the old topology as well as the old hash.

The independent design consult recommended preserving R8 as the exact start and
end state and qualifying an additive temporary VLAN delta. The accepted target
contains VLANs 1, 10, 20, 30, 40 and 132; VLAN 50 is reserved for the local
PVE/NAS storage path. A synthetic configuration replay inserting VLAN 60
`M7-QUALIFY` with only port `1/2/2` tagged changed the hash to
`2057415e9716e42488ccdde5d1ec0e9838b204febd353cf306559170e3d2d274`; removing
that exact stanza restored R8 hash `01b4a646...` byte-for-byte. This is only a
configuration model check, not a switch serializer, forwarding, or source-bound
qualification result. The selected experiment keeps the test VLAN on primary
port `1/2/2` only, which was down in the current read; it avoids deleting a tag
from active standby `1/2/6`, where prior evidence recorded a transient carrier
drop. VLAN 60 was absent from the current Brocade configuration and repository
desired state. Do not add it to the UDM or uplink; confirm the source closure,
controller allocation boundary, current primary-down state, and exact inverse
before any live use.

The current-source R8 full-tag path is now implemented in
`ansible/network-jobs/native_trunk_plan.py`, `native_trunk_observation.py`,
`empty_vlan_cycle.py`, `native_trunk_transport.py`, `r8_probe_admission.py`, and
`r8_probe_runner.py`, with the resident entry point in
`network/config-backup-preflight/native-trunk-resident.py`. It temporarily removes
and restores only primary `1/2/2` tags for VLANs 10/20/30/40. Synthetic integration
through the resident, strict prompt parser, durable ledger, semantic consumer and
exact inverse passes. The test requires primary down and active standby/uplink
forwarding rows throughout.

The current-source semantic consumer now captures all six VLAN table readbacks,
binds the baseline tables on the first observation, and checks the exact
per-command membership delta while preserving VLAN 1 and 132. A hash-correct
table-drift receipt is rejected. The focused trunk/observation/plan/transport
suite passes (448 tests); the resident `--check` still truthfully reports
`execution_qualified: false` and `live_admission: false`.

On October 12, final R8 full-trunk admission was tightened to require the final
running and startup configuration hashes to equal the captured baseline. A
re-chained receipt with unchanged VLAN membership but a reordered target stanza
is rejected by the integrated semantic consumer; the synthetic device now
preserves the original stanza order when restored. This closes the config-hash
restoration assertion offline, but does not prove switch serialization or a
live restore. The R4 guest-proof bridge remains attached to the older native
cycle; the current R8 full-trunk caller still needs a source-bound held-state
guest proof and its complete remote caller closure before it can qualify.

On October 12, the current R8 cycle gained a held-state callback exactly between
its 14 forward and 14 inverse commands. The result is chained into the first
inverse intent and bound to operation identity, forward boundary, exact observed
state digest, and current source manifest. Semantic admission rejects changed
proof contents. A failed callback does not skip restoration: the tested synthetic
path runs the full inverse, returns to the original state, and leaves pending
custody unresolved. This is an integration seam only; the synthetic callback
does not establish guest DNS/TLS or forwarding and must not be treated as the
current-source R4 qualification.

On October 13, `r8_current_observation.observe` was corrected for use during an
unsaved cycle: it now requires the accepted startup configuration while
returning the actual running configuration, including transient forward/inverse
states. The collector still validates complete command boundaries, canonical
configuration parsing, and the persisted audit identity. The R8 cycle's
semantic classifier remains responsible for admitting only the exact expected
running state at each command boundary. The focused observer and integrated
synthetic cycle suites pass 210 tests; Ruff, formatting, strict mypy, and the
resident source pin pass. This repairs one observer contract defect, not the
missing fixed production parent, live guest-proof collection, or live VLAN
qualification.

The existing R4 guest job/validator contains substantive DNS/TLS, host/VM
continuity, FDB and sustained-traffic checks, but pins the old resident source
and runner context. Its validator accepts held states 7 or 35, and the R4
`qualify` parent launches the old `Runner.cycle`; changing only a baseline or
digest cannot make that consumer current-source R8 evidence.

The current R8 full-trunk cycle is implemented and has resident-level synthetic
coverage. `run_r8_full_trunk_candidate` delegates to the source-pinned R8 runner,
which owns the 14-command forward/inverse, held-state callback, semantic
admission, and fresh-session recovery. `test_empty_vlan_cycle.py` injects
uncertain outcomes at all 14 forward command indices and checks exact restoration
from a fresh observed state; those tests already cover cycle-level failure
recovery and should not be duplicated. They do not bind the real guest proof or
qualify switch behavior.

On October 13, a source-pinned selector-free Fedora traffic generator was added
for the R8 held proof. It uses strict SSH to the fixed Fedora guest, a dedicated
host-key pin, finite gateway ping, and an owned process group with bounded
readiness, terminal evidence, and cleanup. Its factory is available through the
current guest producer, and its tests cover the process contract without network
or switch writes. This closes the concrete traffic-process gap only. Production
collectors, the fixed R8 proof policy and boundary construction are still
caller-supplied; the parent is not yet source-closed and no live VLAN cycle is
qualified.

The live caller remains absent: `launch_candidate` still starts the older R4
resident lifecycle, and the executable accepts only `--check`. The R8 runner
requires caller-owned observation, console, admission, source binding, held-state
guest-proof, and fresh-recovery-session callbacks. `native_trunk_transport.py`
consumes a caller-owned channel; it does not open or authenticate SSH. The pinned
port-evidence collector is read-only, and `port_writer.py` is scoped to the
separate port-description operation. The prior privilege-4 `homelab_writer`
was rejected before VLAN configuration; the later privilege-0 exercise proved
only fixed VLAN help and cancellation, not a trunk write. Therefore there is
not yet an identified live trunk-writer/session owner or a source-bound parent
that validates the existing guest-proof substance against R8 boundary 14. Keep
PiKVM as the independent recovery route and do not add a second resident
evidence schema.

The current collector now has `--r8-vlan-tables`. On October 12 at 13:07 UTC,
the exact pinned EE and accepted dedicated audit identity read the current
worktree source from the switch in one read-only strict-SSH session. Running and
startup both matched accepted R8 hash `01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`; all six VLAN table readbacks passed the current semantic
membership check; primary `1/2/2` was down while standby/uplink remained
forwarding; and all standard/VLAN raw capture digests matched. The private
evidence is under
`~/.cache/agent-scratch/milestone7-r8-vlan-read-20261012/runtime/brocade-port-evidence-thmkm2i6/`.
No configuration command ran. This is current live read-only baseline evidence,
not guest-proof or trunk-cycle acceptance.

The next implementation step is the missing live caller and proof binding, not
another cycle or per-index recovery test. Establish the supported owner for the
privileged trunk session, then integrate a parent that publishes the observed
boundary 14 and validates a fresh R8-bound guest artifact using the existing
DNS/TLS, host/VM continuity, FDB and sustained-traffic checks. The parent must
also provide a genuinely fresh recovery session; recovery must independently
observe a supported exact state, verify running/startup restoration, retain
pending custody, and stop on unknown or unsupported state. The available R9
guest job is not a baseline probe: it pins a different resident/state and
temporarily changes the PVE NIC selector; do not use it as the current R8 proof.
Keep the frozen R4 packet and its old-baseline receipts out of this path. Only
after the source-bound parent is exercised offline should a refreshed live
run-sheet and current prerequisites be considered for the unsaved 14-command
cycle. The Oct 10 maintenance window expired; a new live cycle still will not
qualify primary-link forwarding by itself.
The Oct 10 maintenance window expired. A new live configuration cycle needs
refreshed recovery/topology/custody and a concrete run sheet; this synthetic path
has not qualified firmware behavior or primary-link forwarding.

### October 12 read-only prerequisite retry

The fixed pinned-EE audit was retried against the accepted dedicated identity
before preparing a live admission. Its launcher accepted the private paths and
identity attestations, but the playbook failed in `Enable only the audit account`
before any show command or capture. The task uses `no_log`; the retained private
process output therefore does not identify whether authentication or the enable
prompt failed. No configuration command ran and no switch change is indicated.
Do not use that failed Ansible run as a current-state observation.

The R4 host sampler's pinned SSH endpoint is PiKVM `192.168.0.250`. The exact
packet key matched a fresh strict-SSH read of the PiKVM identity and its own
Ed25519 public-key fingerprint; a fixed read-only `python3 -I` no-op also passed.
The October 11 R4 diagnostic remains a failed transport receipt and is not
reclassified from this later check.

A direct fixed-command Paramiko read using the accepted dedicated audit identity
then completed `show version`, `show running-config` and `show configuration`
under the pinned Brocade EE. ICX6610-48P / 08.0.30uT7f3 running and startup both
read back as `01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`
(111 canonical lines); no configuration command ran. The private receipt and
seven mode-0600 terminal captures are under
`~/.cache/agent-scratch/brocade-bootstrap-2026-10-08/root-r4-current-readonly-20261012/audit-user-cli-retry/`.
The fresh state is the accepted R8 target, not R4's dated `8ba673bd...` baseline.

The R4 planner is not safe to run from this state: it requires the old baseline,
rejects target VLANs already present, models its initial trunk state as empty,
and its fixed inverse removes VLANs 10–40 and native-mode leaves. Do not change
only its baseline hash or launch it against the accepted target. The R7 live run
also is not current R4 evidence: R7 used resident `dda44e128e922c8c5d704e5e1265126fa825ad9a1b38b700b49fe4b4b153b002` and guest validator `56bc7e03cbbde5c328c3135bf0196577283511b190407e953761f8ac62018ba7`; R4 pins resident `5e141e089e31dc31404d337c6214450b8191df2bebb4a1d06f6b3bcb96f6fb59` and guest validator `94f2e1236c007d36aadb01293f063fe352e92fec266dda4d74d5a162ad7b8aa3`.

A focused Claude design consult recommended crediting the R7/R8 pair only if
source identity matched, otherwise moving to the 7.6 route/firewall matrix. The
identity comparison found the resident and guest-validator mismatch above, so
R7/R8 cannot satisfy the explicitly requested current-source R4 checkpoint.
The remaining choice is whether to rebase a qualification to start and end at
the accepted target, or to schedule a deliberate return to R4's old baseline;
neither live sequence is admitted by the existing R4 source.

The October 12 read refresh is recorded as
`brocade_current_saved_target_readonly_2026_10_12` in `inventory/network.yaml`.
The R4 current-source unsaved qualification remains required and unperformed;
the accepted R8 save remains current. No switch command has been dispatched
since the successful read-only capture.

Refresh running/startup, software identity, serial owner/lock and pending-marker
state independently before the live cycle. The last recorded baseline is
`8ba673bd4d2c842085b4fba39ff278192352c69926ab0c1c6b1c362edcfac2cd`; it is dated
evidence, not a current assertion. Unknown or held custody stops a new launch;
do not restart an existing operation or clear its marker.

Verify current encrypted rescue material and independently recovered credentials
are available and match the refreshed saved configuration. Reuse unchanged
recovery evidence when its bindings still match. Check PiKVM and independent USB
management access, actual active40G/primary-down topology and both running
guests. Management address continuity is not required; reachable/discoverable
management and endpoint identity are. Do not touch the handed-off UniFi MFA
browser.

Bind the exact fixed remainingTrunk primary-down command sequence and supported
inverse boundaries to the live run sheet. No unrelated host, DNS, certificate,
UniFi, guest configuration or persistence writes belong in this qualification.
Record the start time, original 1800-second resident ceiling, 600-second inverse
reserve, 20-second cleanup reserve and measured consumer duration mapping before
launch. Do not raise these budgets to hide a failure.

## Acceptance and rollback

A successful qualification performs the reviewed forward sequence without
saving, verifies expected VLAN/native membership and actual forwarding with the
current source-bound guest proof, then executes its exact supported inverse.
Complete running/startup reads must equal the refreshed baseline, host and guest
acceptance must pass, and operation-owned custody must close normally. Complete
raw responses, phase identities, source bindings and actual terminal exit status
are required. A command acknowledgement or packet hash is not acceptance.

On a known state at a supported inverse boundary, execute only the prebound
inverse within its reserve. On missing acknowledgement, unknown serial mode,
source drift, lost custody, missing proof or ambiguous runtime state, preserve
evidence and pending custody; independently observe state before targeted
recovery. Never replay a configuration command, signal/relaunch a resident or
save an uncertain state merely to obtain a green receipt. If the bounded path
fails, diagnose that specific failure before any additional attempt.

## Persistence and milestone boundary

Only after the successful current-source qualification/restoration pair and
semantic admission negatives pass should a separate concrete persistence run
sheet be prepared. Recheck the baseline, rescue route and fresh admission for
that exact source. Preserve the inherited 300-second hold and 786432-byte cap,
preopened once-only save lane, durable save intent, two saved snapshots and
terminal export. No persistence operation is authorized by the synthetic result.

Tasks 7.2, 7.6 and 7.7 remain open. Complete routed/firewalled permitted/denied
paths, recovery and access acceptance before marking the network milestone done.
Group 5 receiver/backups/restores/promotion remain deferred.

## October 13 current-source continuation

This section supersedes the October 12 R4-specific *next live sequence* above;
the dated R4 failures and source pins remain historical evidence. Do not restore
the old `8ba673bd...` state, rerun an R8 save, or use the R4 parent as the
qualification consumer. The milestone goal now calls for an unsaved
current-source qualification from the accepted R8 state, then the remaining
7.6/7.2/7.7 acceptance work.

The current R8 code path owns the fixed 14-command forward/inverse cycle,
semantic checks and fresh-observation recovery. The focused recovery suite
passed 206 tests, including all 14 uncertain forward command positions. A
pinned R8 root-session bridge now reuses the strict root SSH handshake, wraps
the channel for the R8 transport, and opens a distinct session for recovery.
The isolated resident manifest includes the bridge and its account-session
dependency. The adapter and R8 transport suite passed 210 tests; the resident
suite passed 354 tests, including its isolated staged launch; strict OpenSpec
validation passed. These tests are synthetic and do not establish a live
switch result. The bridge still receives observation, held guest-proof and
recovery-observation callbacks from its caller; the current-source parent that
binds those callbacks to the operation manifest is not implemented yet.

The R7 live parent and guest validator remain available in the private
`native-trunk-qualification-admission-r7-20261011` packet. Reuse the substantive
checks (host/VM continuity, DNS/TLS, FDB and sustained traffic) only after
rebinding them to the current resident, R8 boundary 14, and the current operation
manifest. Do not reuse its historical resident pins, proof artifacts, or parent
receipt as current evidence.

The selected implementation direction is a narrow current-source R8 parent
using the tested strict SSH session bridge, the R8 transport and a fresh root
SSH session for inverse recovery; retain PiKVM as the independent rescue path.
The bridge reuses `writer_account.py`'s pinned switch-host-key and root enable
handshake without exposing the account-management API. Do not use the
privilege-4 `homelab_writer`, which was denied before VLAN configuration.
Read-only audit observations remain on the dedicated audit identity. The held
proof parent must rebind the R7 guest checks (host/VM continuity, DNS/TLS, FDB
and sustained traffic) to R8 boundary 14 and this operation's manifest.

The October 13 second opinion recommended adapting the resident to PiKVM serial
because it had not inspected the R7 packet or the existing root SSH channel
primitives. After checking those sources, I diverge on transport: the established
pinned root handshake and channel contract make direct SSH the shorter supported
writer path, while PiKVM remains independent recovery. I retain the consult's
core recommendation: do not carry forward the frozen R7 parent or its historical
source pins; reuse only the substantive guest checks.

Before any live command, complete and test the source-bound guest-proof parent,
held-state and final-proof exchange, and bind it to the tested root-session
bridge and fresh-session recovery. Replay the R8 parser against retained switch
SSH captures and perform a read-only fresh-prompt exchange. Confirm current running/startup state equals
the accepted R8 baseline, pending/lock state is clear, the exact firmware is
supported, primary `1/2/2` remains down, and the independent PiKVM/USB paths
work. The single unsaved cycle must restore exact running/startup state and
verify post-inverse guest/management behavior; unknown outcomes retain custody
and stop. A passing R8 qualification does not establish primary-link forwarding
while `1/2/2` is down.

### October 13 adapter continuation

The R8 held-proof adapter is now included in the current source manifest and
resident dependency pins. It checks the exact 14-command boundary, collects a
bounded interval, and always attempts generator cleanup. Start/hold must finish
synchronously; deferred lifecycle results and cleanup exceeding two seconds
reject the proof. The affected producer, root-session, integrated cycle and
isolated-resident suites pass (584 tests), as do Ruff, formatting, strict
OpenSpec validation and `git diff --check`. This is adapter and synthetic
integration evidence only: collectors, generator, policy, and semantic parser
are still caller supplied. Next, bind those dependencies to the current source
closure and R8 boundary before any live cycle.

The October 12 parser replay is superseded by the October 13 read described in
the current handoff. The exact audit identity keyring attributes are
`service=brocade`, `host=192.168.0.251`, and `username=homelab_audit`; the
earlier failed lookup used the wrong `account` attribute. The October 13 pinned
read-only observation confirmed the accepted running/startup hash, all six VLAN
tables, primary-down state and active standby/uplink forwarding. The current
guest parser was replayed against that raw evidence and accepted Fedora's unique
dynamic VLAN 1 FDB entry on forwarding port `1/2/6`. No live VLAN cycle,
held-state guest proof, or restoration has run.

At 10:52:31 UTC on October 13, the repaired current-source observer again
passed the integrated R8 semantic classifier for all six VLAN tables and the
accepted running/startup anchor. Its sanitized receipt is recorded in the
current handoff. This confirms the observer repair against live state; the
fixed source-bound collector/policy parent, held guest proof, VLAN cycle and
exact restoration are still open. No write occurred.

The current guest runner's embedded host-key file pin was stale: `run.py`
expected `549dd867…` while the shipped file is `1b176280…`. The runner, outer
source pins and resident manifest now agree with the shipped file. A regression
protects that equality. The focused generator, producer and integrated-cycle
tests pass (234 tests), and the isolated resident source check passes. This
fixes a launch failure but supplies no live guest proof; the fixed source-bound
collectors and policy remain the next gap.
