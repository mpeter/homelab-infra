# Milestone 7 implementation — 2026-10-15

## Outcome and method

Complete the remaining acceptance in OpenSpec tasks 7.2, 7.6 and 7.7, retaining
their checkboxes until the complete task is proven. The acceptance authority is
[tasks.md](../../openspec/changes/build-r720-homelab/tasks.md), with the
[independent-recovery](../../openspec/changes/build-r720-homelab/specs/independent-recovery/spec.md)
and [managed-network](../../openspec/changes/build-r720-homelab/specs/managed-network/spec.md)
requirements. Do not expand into Group 8 or deferred Group 5.

Start with the failed operation's immutable source, journal, serial/SSH stream,
and test output. Reproduce the failure through the actual consumer before
changing code. Separate intent, bytes sent, switch acknowledgement, independent
configuration observation, and guest traffic: each proves a different boundary.
Use a failing regression followed by the same passing regression to establish a
software repair. Use fresh independent read-back and allowed/denied traffic to
establish live acceptance. Model agreement and component tests cannot substitute
for either result.

## Evidence baseline

- R8 operation `1eb2220cbb1f04fa4b7e27172aab7268fbc4605051f4e29e9c46d1ff3eb093e2`:
  immutable source, 35 phases and restoration/custody receipt under
  `~/.local/state/homelab-infra/r8-pending-custody/<operation>/`. Its 103,388-byte
  held-proof boundary and raw received stream are the first reproduction input.
  It is restored, but `qualification_admitted=false`; no restored guest proof.
- Earlier `202de73d…` completed a cycle but did not admit the guest boundary.
  Neither operation qualifies the current source.
- Fresh Brocade serial evidence:
  `inventory/local/pikvm-screen-capture-invocations-2026-10-09/current-brocade-version-20261015-attempt3/`.
  The operator correction and fresh `headwater#show version` identify Brocade
  ICX6610 / 08.0.30u. October 14 R720-cable and blank-stream conclusions are
  superseded. Network bypass of Brocade still needs reconciliation; a serial
  prompt does not prove network independence.
- Retain dated baseline, DNS, TLS, VPN and external-probe receipts linked from
  [inventory](../../inventory/network.yaml). Refresh only the observations used
  to admit a new operation. Historical observations are not current preflight.

## Execution and proof

| Order / task | Smallest action | Deciding proof and stop condition |
| --- | --- | --- |
| 1 — 7.6 R8 software | Replay the actual large held-proof phase through archived and current ledger/transport; inspect the original resident exception. Add a focused regression if absent. Do not infer a switch fault from missing inverse echo. | Archived source fails at the identified boundary; current source accepts the identical input. Focused cycle, ledger, transport and resident gates pass against frozen source pins. If the failure is not reproduced, stop before another live cycle. |
| 2 — 7.6 R8 live | Reconcile PiKVM network topology, refresh Brocade prompt, host/guest admission, running/startup and six VLAN tables, backup and pending-slot evidence. Then one bounded unsaved forward/held-proof/inverse/restored-proof cycle through the existing resident. | Source-bound qualification, accepted held AND restored guest proofs, exact independent running/startup restoration, no pending operation and unchanged custody. On uncertainty run only the existing exact restoration/custody path; no save, repeated experiment or broadened transport. A route dependent on the exercised switch is not an independent rescue path. |
| Independent — 7.6 primary link | Read host driver/media/PHY and switch port/optic details for `nic0` / `1/2/2`, comparing working standby without changing it. | Matched physical port/device observations identify an actionable cause. Then prepare a specific recovery and rollback. Do not repeat the already unsuccessful reseat. Any exception to required recovery is an explicit operator decision. |
| Independent — 7.7 DNS | Resolve the exposed Owner-key boundary, then use canonical encrypted UniFi state and pinned provider to produce a fresh sole-PVE-A-record update. Admit with `check-management-dns-plan.sh --pve-update`. | Exact reviewed plan only changes `.190` to `10.72.10.10`; post-apply API, gateway and workstation A answers agree; ordinary hostname HTTPS validates without override. A 401 or stale saved plan stops application. Never print or reuse the exposed key. |
| Independent — 7.2 audit identity | Establish the existing audit identity's authentication path. Select one documented benign write attempt against an owned disposable target, with preimage and recovery, using that identity. | Authenticated read succeeds, well-formed write is denied by the server, and independent before/after proves unchanged state. A login error or malformed-request rejection does not prove authorization denial. If no safe target is available, prepare it before asking for the remaining live action. |
| Independent — 7.7 TLS lifecycle | Use the existing attended iDRAC certificate runbook and accepted managed-client chain design. Prepare renewal, deployment, schedule and failure-notification evidence before a new order/import or conditional reset. | Matching renewed leaf, normal hostname/root validation in the actual managed consumer, scheduled renewal/deployment and delivered failure notification. Preserve current accepted PVE/NAS evidence. Leaf-only server presentation alone does not invalidate the accepted managed-chain design. |
| After rescue gates — 7.2 UniFi restore | Refresh versions, health, independent Owner/MFA access and a separate pre-window backup; prepare the exact native Restore All Applications and Settings scope in the existing runbook. Obtain the required fresh restore window before confirming it. | Real native restore, independent controller access, selected configuration identity and representative household/guest forwarding recovery. Backup custody and an opened/cancelled restore panel do not prove restore. |
| After credential and recovery gates — 7.6 remaining segmentation | Compare the canonical routed-network candidate and actual controller/guest state; produce the exact remaining cutover plan through the existing owner, then apply only the reviewed delta. The full-segmentation candidate is disabled by default; accepted VLAN 10 management does not establish the remaining VLAN 20/30/40/50 boundaries. | Intended networks, gateways/DHCP and L2-only storage semantics read back correctly; actual source clients exercise the required boundaries. Undeployed clients/services are missing acceptance inputs, not passing denials. Prepare disposable test clients where the existing design permits; do not deploy Group 8 services or silently waive their named requirements. |
| Independent preparation; after DNS for named tests — 7.6 / 7.7 matrix | Run the existing declared LAN, lab and management allow/deny cases; use the existing authorized WireGuard peer outside LAN for VPN cases. Repeat external management probes with successful controls and reconcile effective upstream/WAN policy. | Positive controls establish source/path health; intended endpoints succeed; unintended sources fail; native DNS/TLS succeed; external responder or contradictory historical result is explained. Do not create later-milestone endpoints merely to complete the matrix. |
| Final — all three | Reconcile OpenTofu, Ansible/native and host desired/live ownership; record only observed results and link raw receipts. Review owned diff and run applicable gates. | Each full task's acceptance is independently inspectable before changing its checkbox. Normal repository delivery must preserve the substantial pre-existing dirty work. |

R8 is not a prerequisite for DNS preparation, audit-identity evidence, VPN peer
availability, TLS preparation, or read-only PHY diagnosis. Restores and any
disruptive link recovery need their own current rescue/preflight and exact live
scope. Missing credentials or operator device access do not block independent
offline work.

## Implementation brief

Implement the remaining M7 acceptance one demonstrated gap at a time. Begin
with raw source-bound receipts and reproduce the exact failure through the
integrated consumer. Make the smallest supported repair, retain a regression
that fails before it and passes afterward, and freeze the source before live
validation. Reconcile operator corrections against fresh device identity and
time-stamped observations. Execute independent work concurrently where safe;
do not turn optional tooling into a dependency. Admit each live operation only
with its current recovery gates and exact scope. Report acceptance gained,
remaining evidence, and the next decisive check; never claim a complete task
from preparation, custody reconciliation, or a large passing test count.

## Execution record

Implementation began 2026-10-15 in `feat/group-7-native-recovery`. Investigation
and regression receipts are preserved under
`inventory/local/m7-implementation-2026-10-15/`, with file digests in
`receipt.json` and `receipt-addendum.json`. No M7 checkbox has been advanced.

- Reproduced the actual 103,388-byte phase through the source-bound archived
  ledger and current cycle/transport. The old 65,536-byte limit fails during
  durable read-back before inverse dispatch; the existing 1 MiB limit accepts
  the same record. The additional A/B restores and hash-verifies all 40 archived
  source files, uses the same archived transport/session for 17 forward commands
  and the first inverse, and changes only the in-memory ledger limit. At 64 KiB
  the capture exactly matches the historical failure; at 1 MiB the first inverse
  is acknowledged. This proves cap-only causality at that boundary, not a full
  archived cycle or current-source live qualification.
- Added `test_r8_large_held_proof_crosses_first_inverse_boundary`, using a valid
  large FDB proof through resident, runner, semantic admission, strict transport
  and private ledger. The old-limit run fails at the observed boundary; the
  current integrated selection passes 23 cases, including guest failures and
  all forward recovery boundaries. Full transport modules pass 309 cases.
  Independent Python review found no defects; Ruff, formatting and mypy pass.
  No additional production transport repair was justified.
- Current resident import verified all 37 dependency pins. Resident SHA-256:
  `94aa61ceaaf14b47ee66ad5614d22b26f9aa4a50b3fedd1aedbe59f94ccada74`.
  Source remains stable; the test addition changes no runtime source pins.
- Fresh pinned PVE read at 16:36 UTC: `nic0` / PCI `0000:01:00.0`, `bnx2x`,
  carrier absent, readable FS `Q-4SPC005` cable EEPROM (serial
  `CAS1902003501-1`); FEC query unsupported. Standby `nic5` is active at 40G.
  This narrows media identity but does not identify the link fault. No reset,
  reconfiguration or reseat occurred.
- The current-boot kernel warning calls this FS module unqualified. An all-boot
  kernel query then found the same warning followed by successful 10G link-up
  on October 9 and 10. The warning alone cannot explain the current failure.
  Last retained link-down is October 11 at 00:53:45 EDT, preceding the October
  14 boot. Raw current/all-boot journal queries are retained beside the receipt.
  Next decisive link test remains switch-side media/PHY correlation or a
  reviewed substitution, not another reset based solely on that warning.
- Fresh DNS at 16:40 UTC: gateway and workstation both answer `.190`; PVE
  `10.72.10.10` returns HTTPS 200 with normal CA/name validation using explicit
  resolution. This confirms the sole-record correction remains necessary.
- Authenticated UniFi UI places PiKVM `.250` on US24P250 port 2 and US24P250
  on DMSE port 8, matching the old bypass map. The workstation has a direct
  `.183` USB route to `.250`. This contradicts the latest handoff's unqualified
  network-through-Brocade statement, but is controller topology rather than an
  outage/exclusion proof. The operator subsequently confirmed Ethernet bypasses
  Brocade, resolving the physical-path dispute; operational admission still
  requires fresh reachability/console checks.
- Cross-vendor read-only review agrees the cap explains the stop and no parser
  repair follows from it. Its requested fully archived A/B now passes and
  strengthens the source attribution. Its old clock warning is superseded by the latest accepted held proof;
  its suggestion to drop preexisting fresh-session work is not adopted without
  separate evidence. Preserve that work and its source identity.
- OpenSpec strict validation and `git diff --check` pass. Tasks remain 26/38.

Operator decisions now confirm PiKVM Ethernet bypasses Brocade, authorize
Owner-key replacement and DNS-plan preparation, and make the iPhone available
on cellular. The exposed key was revoked; replacement private storage/readback
and normal-TLS API GETs pass. The fresh encrypted DNS plan passes the sole-PVE
update gate: `.190` to `10.72.10.10`, with the other 36 resources unchanged.
Canonical state is byte-identical; no apply ran. Receipt:
`inventory/local/m7-decisions-2026-10-15/dns-plan/plan-receipt.json`.
See the [restore-window proposal](unifi-restore-window-2026-10-16.md) for the
requested midnight–05:00 hours, using one fresh native restore rather than a
historical rewind. Exact date, artifacts and final live action remain for review.

Next: refresh rescue/console admission for one bounded current-source R8
qualification; review the prepared sole-PVE DNS plan and collect actual
cellular VPN results. Native UniFi restore retains its separate current backup, access
and exact-window gates.

## Authorized iPhone iDRAC exception — October 15

The operator's cellular WireGuard test reached NAS but timed out on iDRAC.
Fresh normal-TLS API reads confirmed Matts-iPhone is `192.168.4.10`; the VPN
zone had no allowance into lab-management. The operator authorized the proposed
narrow repair with “go”. The exact saved plan added only
`lab-vpn-idrac-https` and `lab-vpn-idrac-https-return`; its gate passed with
37 existing resources unchanged, no drift, and PVE DNS preserved at `.190`.
Independent security review found no concrete blockers and offline validation
passed. A fresh local native backup was downloaded, AES256-encrypted and
verified by exact decryption before apply; existing independently recovered
October 14 off-host custody remains preserved. The fresh artifact has not been
claimed as off-host or restore-tested.

Apply succeeded. Independent API read-back found exactly the two new policies,
all existing policy configuration unchanged (only `hits` and `last_hit`
telemetry excluded from comparisons), no zone/network/DNS changes, and the
forward exception at index 10000 ahead of the existing default block. Existing
admin-source iDRAC TCP443 still connects. The post-apply OpenTofu plan has no
actions. Its stricter semantic gate initially rejected provider-populated ICMP
metadata `ANY` on these exact TCP rules. The pinned provider source and its
firmware-field regression support that exact value; the gate correction passed
mutation tests, independent review and revalidation against the same saved
post-plan. HCL stayed unchanged and apply was not repeated. The operator subsequently confirmed “idrac works” after the requested cellular
WireGuard retry; denied paths and certificate details remain separate checks. Raw private receipts: `inventory/local/m7-vpn-fix-2026-10-15/`.

This state update makes the earlier saved sole-PVE DNS plan stale; regenerate
that plan against the 39-resource baseline before any later authorized DNS
apply. No M7 acceptance checkbox is closed by this policy change alone.

The sole-PVE DNS plan has now been regenerated against that accepted 39-resource
baseline: only `192.168.0.190` to `10.72.10.10`, with 38 resources unchanged,
no drift and byte-identical canonical state. It remains unapplied. Receipt:
`inventory/local/m7-vpn-fix-2026-10-15/dns-plan-after-vpn/plan-receipt.json`.

## UniFi audit identity denial — October 15

The existing local `homelab_audit` identity authenticated over normal hostname
TLS. Its zone reads returned 200 immediately before and after one valid PUT
to the existing unbound `lab-development` zone. The payload preserved the
observed ID, name, empty network list and non-default flag, using the pinned
SDK's zone-update method. The server returned 403 with `No permission`.
Independent Owner API reads before and after have identical canonical SHA-256
`c79f09ad8cdda0480b4c1b7a2bb673ebc9742c2eeccd35c3fa6215b24ce7f460`
for the entire zone collection. No recovery write was needed; no credentials
or cookies were retained. Receipt and both independent readbacks:
`inventory/local/m7-unifi-audit-denial-2026-10-15/authorization-proof.json`.

This satisfies the outstanding server-side denial check for this tested write
endpoint. It does not establish every endpoint's authorization semantics or
complete 7.2: actual UniFi restore and representative forwarding recovery
remain open. The source-bound R8 admission refresh is the next independent
gap; DNS apply and the native restore retain their review boundaries.


## R8 read-only admission refresh — October 15, 22:10 EDT

The existing `collect-port-evidence.py --port 1/1/47 --r8-vlan-tables` CLI
completed in the pinned Brocade image as `homelab_audit`, using the accepted
strict SSH host key. Independent semantic replay found running/startup equal
at the accepted R8 canonical hash `01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`;
all six VLAN membership and operational-state checks passed. The current
resident `--check` passes; the active pending slot is absent. Archived pending
records remain custody evidence. Private receipt:
`inventory/local/m7-r8-admission-2026-10-15/read-only-receipt.json`.

The collector is sufficient for this read-only observation, so no new admission
CLI was built. It is not the current-source observer's schema-2 admission
receipt and makes no independent-rescue assertion. Immediately before a live
cycle, collect that source-bound observation with fresh PVE, operational
PiKVM/USB rescue, backup and approved-window evidence. Do not reuse today's
observations past the resident's ten-minute limit. No switch configuration or
serial input was sent and no qualification was claimed.


## October 16 — authorized DNS apply and restore preparation

The operator approved the exact DNS apply and authorized the proposed native
restore when ready. A freshly planned/gated sole PVE A-record update was applied
once: `192.168.0.190` to `10.72.10.10`, 38 other resources unchanged, no drift.
Independent controller read-back matched the exact delta; the post-plan has
39 no-op resources. Gateway and ordinary workstation DNS now agree. Ordinary
`https://pve01.lab.kcd.one:8006/` returns 200 with CA/name validation and peer
`10.72.10.10`, without override. The temporary old workstation cache was
refreshed by a cache-bypassing query; no persistent resolver/hosts edit occurred.
Receipt: `inventory/local/m7-dns-apply-2026-10-16/receipt.json`.

Fresh PVE USB/default-route, Fedora uncached DNS/WAN TLS and workstation
management/WAN positive controls pass. The independently downloaded personal
Drive network recovery key is staged mode 0600. Fresh Owner password login
reached the authenticator-code prompt; session `m7-restore-20261016` is handed
to the operator, awaiting completion. Do not resume it without confirmation.
No restore confirmation has been sent. After MFA, create and recover fresh
post-DNS full-scope source and separate fallback backups, verify current
versions/preview/access/rescue, then perform the authorized bounded restore
only if those checks pass. October 15 21:03 backup predates VPN and DNS changes.
Readiness receipts: `inventory/local/m7-restore-readiness-2026-10-16/`.


## October 16 native restore result

One authorized full native restore completed, with independently recovered fresh
source/separate fallback in owner-only off-host custody. Owner, Protect doorbell,
settled device state, 39-resource no-op and PVE/guest DNS/HTTPS pass. Operator
reports Wi-Fi Internet and cellular VPN NAS/iDRAC all pass. Of 38 selected
configuration comparisons, 37 match after named runtime exclusions; enabled
Site Magic public/private keys differ, with zero configured tunnels before/after.
Cause/fidelity remains unresolved. Early adoption snapshot was transient; settled
readback matches baseline. PVE SSH timeout recovered without repair; cause is
unproven and no repeat restore was attempted. Current evidence/next step are in
the [handoff](../handoffs/2026-10-09-native-brocade-recovery.md); raw evidence is
encrypted under `inventory/local/m7-restore-readiness-2026-10-16/`. All three M7
tasks remain open.


## October 16 follow-up read-only verification

[Site Magic research](site-magic-key-research-2026-10-16.md) found no documented
restore-regeneration contract. The baseline postdates the source backup, so
restore causation is unproven. Fresh keys form a valid matching pair and are
stable across two GETs; no tunnels are configured. Preserve the fidelity limit
and continue independent work. The other-vendor review agreed on that scope;
its suggested qualified acceptance does not close the remaining 7.2 criteria.

Fresh actual pinned-EE Brocade reads at 05:32 UTC match accepted running/startup
and pass six-VLAN/operational guards. PiKVM fixed-owner/9600 checks pass without
serial input; pending absence and operational console capture are not proved.
Managed iDRAC normal root/name validation and HTTP 200 pass at 05:31 UTC using
issuance intermediates; default workstation TLS still lacks the served chain.
Controller readback finds no enabled port forwards, but fresh Check-Host
requests returned 403, including the positive control: no fresh external
exposure result. The operator subsequently confirmed that PVE HTTPS times out on iPhone cellular VPN while iDRAC still opens. This accepts that specific deny case with a positive control; it does not complete the access matrix.
Private receipts and current remaining gates are linked in the
[current handoff](../handoffs/2026-10-09-native-brocade-recovery.md). No live
configuration changes or qualification were performed in this follow-up.
