# Task 7.6 fixed switch trunk preparation

The [desired L2 state](vlan-trunk.yaml) extends VLANs 10, 20, 30 and 40 across
the two R720 links and the gateway direction. Native VLAN 1 remains unchanged;
VLAN 132 and every unrelated setting remain unchanged. VLAN 50 stays on the
local PVE/NAS virtual path. UniFi owns routing and firewall policy.

## Installed firmware evidence

On October 10 UTC, help queries on ICX6610-48P firmware 08.0.30uT7f3 accepted
each complete named VLAN creation form below and each `no vlan <id>` form.
Within the existing VLAN 132 context, help accepted `tagged ethernet <port>`
and `no tagged ethernet <port>` for all three selected ports. All fourteen
queries were cancelled with Ctrl+C and an empty prompt before further input.
No new VLAN or membership command was executed.

Four complete running/startup captures before and after the queries matched
`8ba673bd4d2c842085b4fba39ff278192352c69926ab0c1c6b1c362edcfac2cd`.
The original wrapper reported failure because it also compared time-varying
version output. Retained raw captures passed a separate offline replay of the
configuration, help, cancellation and mode-transition boundaries. That replay
does not turn the original wrapper into a successful invocation.

See `brocade_trunk_help_readback_2026_10_10` in
[network inventory](../../inventory/network.yaml). Help proves recognition of
these forms in the inspected contexts. Actual command acknowledgements, new
VLAN serialization and forwarding still require operational qualification.

## Forward candidate

The offline [fixed planner](../../ansible/network-jobs/trunk_plan.py) checks
complete, identical running/startup configurations against the saved baseline
above and returns exactly the 22 commands below. It rejects existing target
VLANs, missing VLAN 1 or 132, firmware mismatch and unrelated baseline drift.
Its tests and replay of both retained help-session configuration pairs pass.
This replay uses captured evidence, not a fresh live inspection. The planner
exposes no writer or inverse and does not predict unverified serialization;
`live_admission` and `execution_qualified` remain false.

The [configuration observer](../../ansible/network-jobs/trunk_observation.py)
classifies unchanged, partial and complete candidates while requiring exact
preservation of startup and every unrelated running line. Its candidate forms
remain diagnostic until the actual firmware serializer is qualified. A fresh
read-only audit capture at 00:45 UTC on October 10 matched the saved baseline;
the observer classified it as unchanged. See
`brocade_trunk_preparation_readback_2026_10_10` in inventory.

The [operation journal](../../ansible/network-jobs/trunk_ledger.py) shares the
existing persistence lock and writes intent before each command. It retains
unanswered intent across reopening and exposes no sendable next command in that
state. Observation hashes identify caller evidence; they do not prove command
success. Even a full recorded sequence retains pending state. No live journal,
writer, inverse or persistence workflow has been adopted for this trunk.

The [step checker](../../ansible/network-jobs/trunk_step.py) requires the exact
VLAN presence and membership for every command position, including empty VLANs
after creation and unchanged configuration after mode transitions. The
[transport library](../../ansible/network-jobs/trunk_writer.py) accepts only
the ordered fixed commands on a caller-supplied verified console; its current
acknowledgement parser now requires the exact observed tag-add success line;
its complete live sequence remains unqualified.
The [sequence runner](../../ansible/network-jobs/trunk_apply.py) connects fresh
audit observations, admission callbacks and durable intent, then records each
exact intermediate observation. It checks the actual source manifest digest
and retains pending on failure or after the full sequence. It exposes no CLI,
connection, inverse, save, retry or completion operation. Offline tests and a
network-disabled pinned-image import/recorded baseline replay pass; no live
trunk command ran. Runtime firmware and recovery qualification remain required.

This is a command preview, not an apply entrypoint. Execute through the Ansible
switch workflow after its exact baseline, durable intent and recovery checks.
The preimage contains only VLANs 1 and 132; reject any existing VLAN 10, 20, 30
or 40 rather than treating it as ours. Observe full configuration after each
VLAN creation and each membership leaf; reject unrelated differences.

```text
configure terminal
vlan 10 name LAB-MGMT by port
tagged ethernet 1/2/2
tagged ethernet 1/2/6
tagged ethernet 1/3/1
exit
vlan 20 name LAB-DEV by port
tagged ethernet 1/2/2
tagged ethernet 1/2/6
tagged ethernet 1/3/1
exit
vlan 30 name LAB-LAB by port
tagged ethernet 1/2/2
tagged ethernet 1/2/6
tagged ethernet 1/3/1
exit
vlan 40 name LAB-SERVICES by port
tagged ethernet 1/2/2
tagged ethernet 1/2/6
tagged ethernet 1/3/1
exit
exit
```

No `write memory` belongs in the forward block. Startup must remain the
accepted preimage until coordinated host/controller and actual traffic checks
pass. The operational workflow must first qualify the exact saved serializer
and full expected diff; this preview does not predict that serialization.

## Recovery candidate

Delete only the newly created VLANs confirmed by this operation's journal and
fresh readback. A partially completed operation needs only its proven created
subset; never send this whole block blindly after an uncertain response. If
fresh observations show other changes in one of those VLANs, stop for explicit
reconciliation rather than deleting someone else's work.

```text
configure terminal
no vlan 40
no vlan 30
no vlan 20
no vlan 10
exit
```

Actual deletion acknowledgement and restoration of the complete baseline must
be qualified before this becomes an automatic rollback. Do not persist a
partial or ambiguous outcome. The native recovery point captured after bond
activation is available in personal Drive and passed exact destination
readback/decryption; that exact point subsequently passed import, boot and original-credential
authentication on October 10; see the dated inventory acceptance record.

## Empty VLAN firmware qualification preparation

`ansible/network-jobs/empty_vlan_cycle.py` prepares a separate unsaved test:
enter configuration mode, create VLAN 10 with no membership commands, exit its
mode, delete VLAN 10, and return to exec mode. It uses the shared persistence
lock and pending journal. Fresh audited whole configurations must show only
an empty VLAN 10 during the test and the exact starting configuration afterward;
startup must remain unchanged throughout. An uncertain command stops the cycle
and retains its pending record for reconciliation.

The runner accepts supplied transport and admission callbacks; it has no live
connection or operational CLI. Its 20 focused tests and 170 shared predicate
tests pass, along with Ruff and strict mypy. These are offline checks. No empty
VLAN has been created or deleted on the switch, and acknowledgement, serializer
and inverse qualification remain open. Raw acknowledgement capture is diagnostic;
it does not qualify the existing echo-only trunk writer parser.

## Actual empty VLAN qualification — October 10

At 01:08–01:09 UTC, the fixed five-command test ran against the installed
ICX6610-48P firmware using root SSH with independent privileged serial held.
Full audit read-back after each command showed only an empty VLAN 10 during
creation, unchanged startup throughout, and the exact full running/startup
baseline after deletion. No port membership or save command was sent. All eleven
journal phases completed before the operation removed its own pending record.
See `brocade_empty_vlan_qualification_2026_10_10` in inventory.

Creation and deletion both returned command echo plus the expected prompt.
A network-disabled replay in the pinned image verified the retained raw audit
hashes and all five resulting configurations. It also passed the trunk parser
against the actual configuration-entry and VLAN-10-creation responses. Tagged
membership responses and full trunk execution remain unqualified. The current
native recovery point still has no import/boot test; this test did not reload
startup or restore a native file.

The pending header had an inaccurate temporary-writer label; the operational
session actually authenticated as root. A separate private correction records
that fact without rewriting the original command evidence. Future runner
metadata now says caller-supplied transport. After that metadata correction,
229 combined tests, Ruff and strict mypy pass; the command sequence and state
predicates are unchanged.

## Remaining execution gates

- Complete the physical member disconnect/reconnect tests for Task 7.5.
- Retain live independent serial and current native recovery custody.
- Qualify command acknowledgements, each intermediate configuration and the
  inverse against this firmware in the pinned execution environment.
- Prepare separate bounded host bridge apply/rollback for the current bond.
- Coordinate with imported UniFi desired state, firewall acceptance and its
  23:00–04:00 Eastern maintenance window; start no new persistence after 03:00.
- Test permitted and denied traffic from actual sources using the
  [acceptance matrix](../../host/pve/vlan-bridge/acceptance-matrix.md).

Task 7.6 remains incomplete until these live acceptance criteria pass.

## Standby tagged VLAN qualification plan — October 10

After the current post-bond native point passed import and boot, qualify
only VLAN 10 tagging on standby port `1/2/6`. The seven-command unsaved
sequence is configuration entry, empty VLAN 10 creation,
`tagged ethernet 1/2/6`, `no tagged ethernet 1/2/6`, VLAN-mode exit,
`no vlan 10`, and configuration exit. Neither primary `1/2/2` nor
gateway-facing `1/3/1` is touched. Native VLAN 1 stays unchanged.

Hold the shared persistence lock and independent privileged serial. Record
intent before each command and require full audited running/startup read-back
after each step. Only the single tagged leaf is accepted after addition;
require empty VLAN 10 again after removal and the exact full baseline after
deletion. Startup stays unchanged throughout. Stop on uncertain response or
unexpected serialization and retain pending evidence for reconciliation.
No save, PVE bridge change, UniFi write, routing or traffic cutover belongs
in this qualification. Physical member failover and full trunk forwarding
remain separate gates.

### Firmware observations and corrected sequence

The initial seven-command attempt stopped after tag addition: firmware wrote
` tagged ethe 1/2/6`, while the unqualified observer expected `ethernet`.
A pinned offline replay confirmed that this was the sole intended running
change, with startup and unrelated configuration unchanged. The observer now
accepts only the exact `ethe` and `ethernet` spellings.

Explicit reconciliation then sent `no tagged ethernet 1/2/6` once. It returned
`Deleted tagged port(s) to port-vlan 10.` and automatically moved to the parent
configuration prompt. The expected VLAN prompt was incorrect, so that runner
also stopped. Fresh whole-configuration read-back proved empty VLAN 10; a
separate recorded three-command cleanup deleted it and restored the exact
full saved/running baseline before clearing the original pending record.
These stopped invocations remain failures, with original intent and wire
captures preserved. Neither tag addition nor removal was blindly retried.

The corrected fixed profile therefore contains six commands:

```text
configure terminal
vlan 10 name LAB-MGMT by port
tagged ethernet 1/2/6
no tagged ethernet 1/2/6
no vlan 10
exit
```

Expected prompts are exec, config, VLAN 10, VLAN 10, config, config, exec.
A new complete cycle must verify the corrected profile; the stopped attempts
and offline checks alone do not qualify the full operational cycle.

### Corrected standby qualification result

The fresh six-command cycle passed at 01:43:12–01:44:48 UTC on October 10.
All 13 journal phases completed, full configuration returned to
`8ba673bd...2cd`, and canonical pending cleared after durable completion.
Startup and every unrelated running line stayed unchanged. A network-disabled
pinned-image replay verified raw audit hashes, phase-to-observation bindings
and all six resulting configurations. See
`brocade_standby_tagged_vlan_qualification_2026_10_10` in inventory.

The actual addition response includes
`Added tagged port(s) ethe 1/2/6 to port-vlan 10.`; removal includes
`Deleted tagged port(s) to port-vlan 10.` and the parent config prompt.
The full trunk writer now accepts this exact success message only when its
port, VLAN and prompt match the commanded step. Its complete live sequence
still requires qualification. This acceptance covers only the unsaved standby
VLAN 10 cycle; Task 7.6 remains open.

The serializer and mode corrections passed 275 combined step, observer, cycle
and transport tests, Ruff and strict mypy. Earlier stopped operations remain
recorded as failed and reconciled, not relabeled as successful runs.

### Full trunk acknowledgement correction — October 10

The writer and apply suites pass all 108 tests. Focused checks cover all twelve
tagged leaves, reject wrong or missing acknowledgements, and preserve the
no-retry latch after an uncertain attempt. Ruff and scoped mypy pass.

A network-disabled replay in pinned image `7eb690b9...13c2e2` accepted the actual
standby addition reply at full-sequence step 4 after verifying its recorded
response hash `c0610e93...897d8`. The source phase hash was
`2991e4c1...a4a2`. This establishes recognition of that captured reply;
`EXECUTION_QUALIFIED` remains false. No live command ran for this correction.
The subsequent full-sequence attempts below remain failed. Another tag-only
full cycle is not ready: actual link and native-membership admission must be
corrected first.

### Unsaved full trunk exercise plan — October 10

The attempted fixed qualification used the 22 forward commands above, followed by
the six-command recovery block. It does not save startup, activate PVE VLAN
filtering or modify the controller. Verify exact baseline, current native
restore acceptance and live serial control before beginning. Journal each
command intent before sending once, then require the exact expected whole
running configuration and unchanged startup. The inverse removes only this
operation's four newly created VLANs in reverse order. Any uncertain reply or
unrelated difference stops the sequence and retains pending for reconciliation.
Final acceptance requires exact complete baseline before pending can clear.
This exercise qualifies switch configuration behavior; routed/firewalled paths
and the coordinated bridge/controller cutover remain separate Task 7.6 gates.
The attempts below revealed that configuration comparison alone misses link
failure and implicit native VLAN membership. This historical plan is not an
admitted next operation.

### First full exercise stopped and reconciled — October 10

The first full exercise stopped after the second tag addition because firmware
serialized both ports as ` tagged ethe 1/2/2 ethe 1/2/6`, repeating the label
before each port. Seven journal phases ended at `command_3_intent`; the original
wrapper exited 1 and the tagging sequence was not replayed.

Fresh complete reads then confirmed exactly that owned two-port VLAN 10 and
unchanged startup/unrelated configuration. Explicit `configure terminal`,
`no vlan 10`, `exit` reconciliation passed, returning the exact complete
`8ba673bd...2cd` running/startup baseline at 02:03:14 UTC. Durable reconciliation
preceded pending clear. See
`brocade_full_trunk_stopped_reconciled_2026_10_10` in inventory. The original
exercise remains failed; it does not establish full trunk qualification.

### Second full exercise and current link fault — October 10

After narrow repeated-`ethe` parsing correction, a new source-bound exercise
sent five commands and stopped awaiting the gateway-tag response. Nine journal
phases ended at `command_4_intent`. Fresh SSH and serial reads confirmed that
VLAN 10 contained exactly primary, standby and gateway tags, despite the absent
reply. The original sequence remains failed and was not replayed.

Explicit reconciliation deleted the verified owned VLAN 10 once. Its first
post-delete SSH read failed during a reachability gap; the deletion was not
resent. A later read-only completion at 02:11:54 UTC confirmed the whole
`8ba673bd...2cd` running/startup baseline and durably recorded it before clearing
pending. This restored configuration, not a passing original exercise.

Pager-aware reads at 02:15:17 UTC verified all three ports untagged in VLAN 1,
legacy VLAN 132 still containing only tagged 1/1/48, and unchanged full
configuration. Primary 1/2/2 was physically down; standby 1/2/6 was up at 40G
and gateway 1/3/1 up at 10G. PVE reads at 02:17 and 02:22 UTC confirmed `nic0`
has no carrier and active-backup `bond0` is using `nic5` at 40G. The accepted
host interfaces hash remains unchanged.

Saved audits place primary link loss between 02:01:00 and 02:01:05 UTC during
the first primary-tag command; the host kernel logged link down at 02:01:04.
The second attempt's initial audit already showed it down. Cause remains open:
the evidence does not establish a cable fault, driver fault, or tagging-induced
physical failure. STP BLOCKING while carrier is down is not a diagnosis.

Next, restore primary carrier and admit only fresh link/speed evidence. Before
tagging the working management path again, qualify actual native VLAN 1
membership and PVID preservation. The previous standby result compared
configuration and did not inspect native membership while tagged. Ruckus's
[VLAN configuration guidance](https://support.ruckuswireless.com/articles/000006352)
uses `dual-mode` for mixed tagged/untagged ports before 08.0.80; this is a
candidate for installed 08.0.30, not verified syntax/order or live acceptance.
Keep the tag-only full profile unavailable until that design is qualified.
Task 7.6 and physical disconnect/reconnect Task 7.5 remain open.

### Installed native-mode help — October 10

On primary interface 1/2/2, cancelled `dual-mode ?` lists an optional decimal
default VLAN ID and `<cr>`; `dual-mode 1 ?` lists `<cr>`; cancelled inverse help
lists the decimal ID and `<cr>`. The actual interface prompt identifies
`config-if-e10000-1/2/2`. All three queries were cancelled and the session
returned to exec without sending a dual-mode leaf.

The original wrapper failed afterward on an obsolete capture-close call.
Exact offline replay of all raw transitions/help/cancellations and a separate
fresh full configuration audit passed at 02:38:17 UTC; queries were not resent
and the original failure was preserved. See
`brocade_native_mode_help_readback_2026_10_10` in inventory. This verifies help
grammar, not execution ordering, serializer, inverse or native traffic.
