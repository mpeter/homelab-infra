---
status: open
---
# Resume original Group 7 acceptance

## Objective and authority

The operator cancelled the VPN-disjoint address migration, approved resuming
original `build-r720-homelab` Group 7 acceptance on existing addressing, and said
“ok go”. Do not resume the cancelled `172.27` migration, its witnesses, IPMI
qualification or address setters. Do not provision Groups 8/9 or reopen unrelated
historical closure work. No work-VPN policy, route or hosts-file exception.

## Workspace

Own worktree: `/home/mpeter/work/homelab-infra.worktrees/resume-group7-acceptance`,
branch `resume/group7-acceptance`, created from main `af00e3f`. Preserve the dirty
primary, native-recovery and cancelled migration worktrees. None was reset,
switched or cleaned. Private evidence base:
`/home/mpeter/work/homelab-infra-audit-evidence/closure-continuation-2026-10-23-group7-resume/`.

## Verified state

- PVE paired parent collector and full active40G validator passed at 05:25–05:27
  UTC: USB management `10.72.10.10`, gateway `10.72.10.1`, active member `nic5`,
  VMs 100/200 running, exact interfaces hash `b1f38800…fea579`. No setter.
- Pinned-EE read at 05:30 UTC passed unchanged switch running/startup
  `01b4a646…327eff`, strict primary-down and all six VLAN membership checks.
  Private `switch-readonly/result.json` retains raw evidence; no writer ran.
- Actual fixed serial `show version` passed at 05:34 UTC, runner ended and source
  stage removed, pending not retained. Artifacts preserved off-worktree and owned
  local tmux closed. No outage or restore proof. Original failed local launch
  lacked only the worktree-private PiKVM pin; exact retained bytes were copied.
- At 05:40 UTC independent personal Drive key/ciphertext downloads and in-memory
  native recovery passed. Ciphertext `3cdf42da…ddbef`; payload `ed596aee…e4`;
  masked configuration matches current switch. No plaintext configuration written,
  import, reboot or new keyring recovery. Both old documented local key copies
  were absent; retain the failed receipt, use the passing `*-v2.json` receipt.
- Ordinary DNS/system-root TLS passes for PVE and NAS. iDRAC resolves to `.11`
  but ordinary TLS fails with missing issuer, consistent with ADR 0019's known
  managed-client chain limitation. No certificate/trust change or new exception.
- Independent inventory confirms 7.1/7.3/7.4/7.5 have accepted evidence in the dirty
  native-recovery checkout; don't replay accepted bond or restore tests. Main's
  older checkboxes and unpublished source still require delivery reconciliation.
  No distinct new R06 matrix row is supported by the presently available clients;
  do not invent deferred VLAN clients or repeat accepted management-denial rows.

## Active gate and next action

R04 remains failed-and-restored, never qualified. Read
`docs/r04-carrier-restoration.md` (October 23 section) and the closure ledger.
Independent review verified all 1,661 archived manifest entries, original
operation identity `e8a53069…cb4a8`, corrected replay and 37 current resident pins.
Active root/marker remain absent; disappearance cause remains unknown.

Obtain the operator's explicit custody disposition: retain the historical attempt
as failed-and-restored/unqualified, archive intact, disappearance unexplained;
permit preparation of a separate future attempt without releasing/recreating or
reusing the original slot. Then prepare the current-revision exact packet and
remaining exclusive ownership/bypass/rescue proof for a separately reviewed live
window. Refresh schema-2 admission only when ready (switch lifetime <600 seconds).
Keep the 1,800/600/212/20-second budgets, held/post-inverse guest proofs and final
independent read-back. No current packet is executable or approved by this record.

The downloaded recovery key was removed after verified use; the fresh ciphertext
was byte-verified into the evidence base. `recovery-key-cleanup.json` records
cleanup. Reacquire the existing key normally from personal Drive before a future
operation; never assume scratch-cache persistence. The Drive browser session was
closed. Older migration cancellation receipts remain in the October
21 evidence base; the PVE migration source was archived outside its execution
path, and recovery preimages remain untouched. VPN was reconnected during
cancellation, then disconnected via GNOME by a later desktop action; don't
silently reconnect it.

## Checkpoint verification

Independent documentation/metadata review passed with no blockers; scoped links
and diff whitespace check passed. The cancelled-address-change strict validation
passed. Original `build-r720-homelab` strict validation exits 1 on its unchanged
`independent-recovery/spec.md` requirement exceeding 500 characters (a warning
treated as failure in strict mode); that unrelated requirement was not edited.
No new Group 7 task is marked complete and no live-write approval is claimed.
