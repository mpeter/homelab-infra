# UniFi native restore — execution result and historical proposal

Prepared October 15, 2026; authorization updated October 16. The operator approved
the sole PVE DNS correction and instructed “do it whenever your ready” for the
restore. One fresh same-device full native restore is authorized when readiness
gates pass. This supersedes the proposed fixed-date scheduling hold; backup,
access, rescue and acceptance requirements remained. One restore completed October 16.
The original midnight–05:00 outline below is a preparation/recovery budget,
not a claim that its old confirmation deadline still governs this authorization.

## October 16 execution result

One full native restore submitted 04:39:39 UTC, HTTP 202; normal settings returned
by 04:41:50 UTC. Fresh independently recovered source and separate fallback
custody are verified. Owner, Protect doorbell, settled adoption, 39 managed
resources no-op, PVE and guest DNS/HTTPS pass. Operator confirms Wi-Fi Internet
and cellular VPN NAS/iDRAC pass. Site Magic public/private keys differ despite
no configured tunnels; fidelity remains unresolved. PVE SSH briefly timed out
and recovered without repair; cause unknown. No second restore.

Authoritative current result: [handoff](../handoffs/2026-10-09-native-brocade-recovery.md),
private receipts `inventory/local/m7-restore-readiness-2026-10-16/`. Preparation
checklists below are historical, not a fresh approval request or pending MFA hold.

## Smallest acceptance test

Perform **one full native restore of a fresh post-rotation System Config backup**
on the existing UDM SE, site DMSE. End in the same accepted pre-window state.
No historical rewind, synthetic delta or routine second restore is proposed.
[Task 7.2](../../openspec/changes/build-r720-homelab/tasks.md) requires a real
UniFi restore with independent access and exact configuration/traffic read-back;
it does **not** require a historical backup. The
[managed-network spec](../../openspec/changes/build-r720-homelab/specs/managed-network/spec.md)
requires current inventory, encrypted off-host backups, proven read-only access
and a tested management rescue path; it does not require historical restoration.

Use the native UI procedure in the
[recovery runbook](../../network/config-backup-preflight/maintenance-recovery-plan.md#exercise-b--udm-se-system-config-restore),
with this fresh source replacing its October 14 exercise selection. That source
change needs review; the older runbook's historical selection is not a task/spec
requirement. Scope: **Restore All Applications and Settings**. Record every app
shown in the fresh backup/preview. Protect recordings are not configuration
backup evidence. No firmware, Brocade, storage, adoption-reset or OpenTofu apply
is included.

## Evidence already available

[Inventory](../../inventory/network.yaml) records October 14 full-scope custody
and independently recovered-key decryption for
`unifi-post-cutover-20261014.unifi` (481,824 bytes; SHA-256
`8c87b710098df57c5c5afe8f8d5ea8c1cdbcf8dd4bfcd3692fb6594c8ec37c47`).
Retain it as **historical custody evidence only**, not this exercise source or
an assumed current fallback. Its vendor payload remains opaque; decryption does
not establish native restoration or decoded contents.

October 15 correction confirms PiKVM serial on **Brocade**; the operator now
confirms PiKVM Ethernet bypasses Brocade. Neither fact establishes a UDM rescue
path: PiKVM networking still depends on UniFi. R720 direct-UniFi USB management
is a second observer, not dead-UDM recovery. Owner API-key rotation is complete;
The sole PVE DNS correction is now approved and executing separately. Capture actual
DNS state in the fresh backup/baseline, including known differences from desired
state. Earlier normal-TLS LAN API access and cancelled restore previews do not
prove fresh Owner login or actual restoration. Cloud-independent Owner login
remains unverified; prior fresh login required SSO MFA.

## Fresh gates before restore confirmation

1. Confirm date, full scope, affected household users, maximum tolerated outage,
   operator availability and recovery contact. Reserve recovery time explicitly.
2. Freeze controller writers; capture current console identity/serial, health,
   UniFi OS/Network/app versions and complete private configuration baseline.
   October 14 observed OS `6.0.12` / Network `10.6.106`; verify actual versions.
   Include object IDs/values for networks, WLAN, DHCP/reservations, actual DNS,
   policy/zones, routes, VPN, adoption, users/admins and selected apps.
3. Create/recover the **fresh post-rotation full backup**, recording native
   filename, timestamp, scope, **exact bytes and SHA-256**, releases and custody
   receipt. These fields are pending and must be filled before final approval.
   Use existing encrypted off-host custody and independently recovered key;
   require integrity-checked decryption and exact native-file comparison.
4. Retain a **separate recoverable current fallback/preimage** and its own
   filename/hash/manifest. Verify current-state applicability and independent
   recovery; do not substitute the October 14 file without explicit review.
   Stage source, fallback, credentials/MFA recovery and runbook privately outside
   Git on the laptop, available without R720, Keyring or live Drive access.
5. Verify Owner identity and fresh local normal-TLS login without ending the
   existing session. Keep Owner credentials/MFA recovery independent of the
   gateway and R720; verify alternate Internet access if SSO is needed. Record
   the tested UDM management rescue path and physical operator fallback. Brocade
   serial/bypass proof cannot substitute for this UDM-specific policy gate.
6. Verify visible native preview, exact full scope and release compatibility.
   Resolve Safe Mode **if a current warning/control is visible or relevant to
   restoration**; unexplained applicable warnings or parser errors stop the run.
   A selected file or enabled button does not prove successful native parsing.
7. Run the baseline checks below. Record preexisting failures and actual source
   addresses. Recheck backup/baseline consistency after any intervening change.

## Proposed clock and execution

| Local EDT | Action / deadline |
| --- | --- |
| Before 00:00 | Stage both recoverable artifacts and access material; prepare approval packet with exact source/fallback hashes. |
| 00:00–00:30 | Refresh identity, health, access and baseline; review native preview and applicable warnings. |
| **00:30 latest restore start** | Confirm once only if gates and specific live authority are satisfied; otherwise no-go for this window. |
| 00:30–01:30 | Observe native completion and independently verify configuration, access and forwarding. |
| **01:30 failure decision** | On critical failure, use the approved current fallback through a responsive normal console after the active write finishes; a second restore is failure recovery only. |
| **02:00 escalation** | If baseline/critical service is not recovered, stop exercise attempts and escalate; retain **02:00–05:00** for recovery and final checks. |
| 04:00–05:00 | Stable-state checks and incident handoff; no new exercise. Record actual outcome at 05:00. |

Earlier outage-limit, access, adoption or critical-traffic failure triggers
recovery sooner. Deadlines are decisions, not measured restore durations. Never
cut power during an active write to meet a deadline. If normal UI is unavailable,
escalate to the operator using the prepared emergency procedure; factory reset,
Recovery Mode and firmware flashing require separate action authority.

After live approval, use the normal-TLS local Owner console at
`redacted.id.ui.direct` (verify LAN peer
`192.168.0.1`). Open **Settings > Control Plane > Backups > Restore**, verify
actual navigation, upload the recovered fresh `.unifi` and capture preview/scope.
Confirm **Restore All Applications and Settings** once. Retain progress/errors;
then obtain independent fresh Owner access and run the same checks as baseline.

## Before/after acceptance and remaining decisions

| Source | Required before/after checks |
| --- | --- |
| Household wired and Wi-Fi clients | Association/DHCP/gateway, direct uncached household/public DNS, trusted WAN HTTPS and actual Internet recovery. |
| Fedora guest (confirm current address; historically `192.168.0.114`) | Gateway, uncached DNS, trusted WAN HTTPS, representative existing lab path and expected denied management paths with successful positive controls. |
| Admin laptop and separate R720 observer | Independent local controller read-back; current allowed PVE/iDRAC/NAS paths; actual DNS answers versus baseline; normal TLS verification. |
| Controller/apps | Exact selected configuration IDs/important values, adoption/online state and selected app health; record preexisting offline devices and generated/runtime-only differences. Verify rotated credential works and old-key revocation remains effective without exposing key values. |

Record source/destination/protocol/port/time, private receipts and actual outage.
Preserve canonical encrypted state; any read-only plan uses actual accepted DNS
inputs and does not apply prepared DNS changes. Broader VPN, identity-denial and
Group 7 criteria remain separately tracked; do not infer their completion.

**Historical pre-execution no-go (superseded by the execution result above):** exact fresh source and separate fallback hashes/custody; fresh
Owner/MFA and tested UDM rescue evidence; named
household/guest clients and current preview. Recommend **no-go until these
concrete gates pass**. Escalate unresolved access/recovery or applicable vendor
warnings to the operator; do not add tooling to substitute for them.


## Historical October 16 00:18 EDT checkpoint (superseded)

At 00:18 EDT, fresh normal-TLS Owner password login reached App Authentication.
The browser session is handed to the operator for the authenticator-code step;
no code is requested in chat. DNS apply proceeds independently. The October 15
21:03 backup predates the VPN exception and approved DNS correction; create and
recover fresh full-scope source/fallback artifacts after DNS acceptance. Existing
personal Drive recovery-key custody is being refreshed independently. No native
restore confirmation has been sent.
