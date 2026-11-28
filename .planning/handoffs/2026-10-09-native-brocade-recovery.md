# Milestone 7 checkpoint — October 16, 2026

## Objective and ownership

Complete OpenSpec 7.2, 7.6 and 7.7 with current acceptance evidence. All three
remain unchecked; overall progress remains 26/38. Stop before Group 8 and
deferred Group 5. Worktree:
`/home/mpeter/work/homelab-infra.worktrees/feat-group-7-native-recovery`, branch
`feat/group-7-native-recovery`. Substantial unrelated dirty work predates this
work; preserve it. No commits/staging were performed in this continuation.
Historical detail: previous checkpoint `archive/2026-10-16-before-dns-acceptance.md` (kept on branch `archive/feat-group-7-native-recovery-20261117`, not published)
and [implementation record](../docs/milestone-7-implementation.md).

## UniFi restore completed — partial 7.2 acceptance

The operator completed Owner MFA and authorized one fresh same-device full
native restore whenever ready. It was submitted once at **04:39:39 UTC October
16**, accepted HTTP 202, and returned to normal settings by 04:41:50 UTC. Scope:
**Restore All Applications and Settings**, using the independently recovered
fresh source. No second restore or service/configuration repair was performed.

Source `ba55762a-dba1-464e-b972-afbb00829b7a`: 483,312 bytes, SHA
`d19bbfe1f19ddd6d732f22c9c4db5d6165e2c69590964998255f17d0f8e56e9a`.
Separate fallback `bbaf5a97-fd82-4109-a1e8-b4cb9a60d16a`: 483,360 bytes, SHA
`bcc8ebf10613ac9790a0442725187969d3ad3c1827faae389e9cc3b2d682313d`.
Both encrypted native files have owner-only Restricted personal Drive custody;
independent downloads/key recovery decrypt to exact native originals.

Private receipts and encrypted raw evidence:
`inventory/local/m7-restore-readiness-2026-10-16/`. Fresh Owner session remains
Owner; Protect 7.3.70 has its adopted doorbell connected. Settled readback matches
all seven devices' selected identity/adoption/state/IP/version fields: six online,
the same preexisting U7 Mesh offline. Early after/ capture caught five additional
devices offline during recovery; after-settled/ supersedes that runtime snapshot.
37 of 38 selected configuration endpoint comparisons match after named runtime
exclusions. The remaining setting is enabled `magic_site_to_site_vpn`: public
and private key values differ. No Site Magic tunnel is configured before or
after. Cause and native-backup key fidelity remain unproven; do not erase this
difference as runtime noise. The independent post-restore OpenTofu plan proves
all 39 managed resources unchanged/no drift.

PVE TCP22 timed out from the workstation after 04:39:43 and recovered by
04:48:47 UTC without repair. PVE HTTPS/API and gateway/iDRAC/WAN probes worked
during the failure. PVE-side bounded read-only capture caught recovered traffic,
so it does not localize the earlier failure. Strict PVE SSH at 04:49:31 verifies
USB management/default route, both VMs running and unchanged VM100 config;
guest identity/route, uncached DNS and WAN HTTPS pass at 04:49:32. Cause remains
unknown. Do not repeat a restore to diagnose it. Other-vendor advice supported
path localization before repair; its proposed PiKVM L2 control was inapplicable
because PiKVM is not on the management subnet.

The operator reports **“All three pass”** for post-restore iPhone home-Wi-Fi
external browsing and cellular VPN NAS/iDRAC access. These are operator checks,
not automated packet-level evidence. Fresh post-restore password/MFA login and
exhaustive application/credential equality were not tested.

Site Magic research found no vendor guarantee of intentional regeneration.
The baseline postdates the backup by six minutes, so even restore causation is
unproven. Fresh 05:28 UTC reads find a valid matching key pair, stable across two
GETs, and no configured tunnels. Preserve this fidelity limit; it does not block
independent R8/access work. Revisit before configuring Site Magic peers or if a
supported inspection of the exact native backup becomes available. See the
[research and evidence limits](../docs/site-magic-key-research-2026-10-16.md).
No full M7 checkbox closes from this restore slice.

## Accepted changes and evidence

- **PVE DNS applied and verified at 04:21 UTC:** sole A-record update from
  `192.168.0.190` to `10.72.10.10`; 38 resources unchanged; independent controller
  exact-delta check; post-plan 39 noops/no drift. Gateway and ordinary workstation
  DNS agree; ordinary `https://pve01.lab.kcd.one:8006/` returns 200 with valid
  TLS and peer `.10.10`, no override. Transient workstation cache was refreshed
  by a cache-bypassing query, without persistent resolver/hosts edits.
  Receipt: `inventory/local/m7-dns-apply-2026-10-16/receipt.json`.
  Canonical encrypted-state SHA:
  `c634e23568debf54d7b0668e5d24e6c2c16c004a540f1871466777201a284764`.
- **UniFi audit denial:** authenticated reads 200 before/after a valid same-value
  zone PUT, server 403 `No permission`, independent entire-zone collection
  unchanged. `inventory/local/m7-unifi-audit-denial-2026-10-15/`.
- **Narrow cellular iDRAC exception:** exact named iPhone HTTPS and established
  return policies applied, default deny preserved; operator confirms “idrac
  works”. Denied paths and certificate lifecycle remain separate.
  `inventory/local/m7-vpn-fix-2026-10-15/`.
- **Owner key replaced:** exposed key revoked; new private key reads pass over
  normal TLS. Do not use old key entries.

## R8 and remaining acceptance

PiKVM serial is **Brocade ICX6610 / 08.0.30u at 9600**, and the operator confirms
Ethernet bypasses Brocade. October 14 R720-cable claims are superseded. PiKVM
still depends on UniFi and is not dead-UDM rescue.

The failed R8 operation `1eb2220c…` is restored/custody-reconciled, explicitly
unqualified and missing restored-state guest proof. Preserve its immutable
source/phase archive. Cap-only archived A/B proves the old 64 KiB journal read
limit rejected the 103,388-byte held proof before inverse dispatch; current
1 MiB accepts it. Integrated regression and resident pins pass. No additional
production transport repair was justified.

At 10:32 UTC October 16, the fixed PiKVM helper completed a live read-only
`show version`: Brocade output and `headwater#` returned despite interleaved PoE
diagnostics. Logging/source cleanup pass and no capture marker remains. A paired
PVE parent read passes active `nic5`, USB management/default route and unchanged
running Fedora VM. The local active R8 pending slot is absent.
At 10:33 UTC, actual current-source `r8_current_observation.observe` in the pinned
EE captured accepted running/startup and all six VLAN tables. At 10:34 UTC,
resident semantic schema-2 preflight validation passed. This closes the
current-source observation/component-validation gap, not live qualification.
Freshness expires after ten minutes; do not reuse the receipt for a later run.
Receipts: `inventory/local/m7-r8-current-admission-2026-10-16/` and
`inventory/local/m7-r8-admission-2026-10-16-readonly/`.

At 12:48–12:49 UTC, a fresh firmware-native Brocade export and encrypted
owner-only Drive recovery pass. Native 1,790 bytes SHA `ed596aee…` canonicalizes
to accepted `01b4a646…`; exact destination ciphertext SHA `3cdf42da…` and
independent download/decryption pass. Both encoded account definitions match
previously restore-tested post-bond credentials. Receiver/filter/plaintext and
owned tmux cleanup pass. The old partial-export cleanup defect was corrected
before execution; offline complete/partial/empty/timed-out simulations pass.
This new native point has not itself been imported or reboot-tested.
Private receipts: `inventory/local/m7-current-native-backup-2026-10-16/`.

Current attempt (October 16): operator authorized one R8 run immediately.
Fresh admission passed at 15:17 UTC; pending operation `e8a53069…` was created
15:19 UTC. The cycle failed after command 14's intent; raw console confirms
that command was acknowledged. Pending custody remains intact. Independent
15:25 readback found primary `1/2/2` Up/10G and PVE active `nic0`, superseding
the admitted primary-down/`nic5` state. Startup remains exact `01b4a646…`.
Only recognized primary membership removals were observed. No held/restored
guest qualification or task completion is claimed.

Inverse-only restoration completed at 15:35:20 UTC; a separate pinned-EE
readback at 15:35:55 independently verifies exact full running/startup baseline
`01b4a646…`, all six VLAN tables, tag/PVID, standby Up/Forward/40G and uplink
Up/Forward/10G. Primary is again Down. The first recovery restored VLAN10 and
stopped when primary returned Down; its six-row chain is retained. The reviewed
remaining-inverse adapter accepted either exact Up/Forward/10G or Down/None
for restoration only. Original and restoration chains verify; pending is
retained unchanged, not cleared or qualified. No save or qualification retry.

Next: repair the production recovery carrier contract independently of
qualification, test both observed carrier transitions and preserve safe failure
causes, then reassess primary behavior and reconcile failed custody as restored/unqualified
before any new live qualification. Preserve original evidence throughout.
Independent 15:36 UTC checks pass: PVE active `nic5`, USB management/default
route healthy, VMs100/200 running; Fedora direct DNS NOERROR, gateway TCP443
and external HTTPS200 with normal TLS verification. Private receipts:
`inventory/local/m7-r8-authorized-now-2026-10-16/`.
[Failure diagnosis](../docs/r8-authorized-attempt-2026-10-16.md).
[Scope and stop conditions](../docs/r8-live-window-2026-10-16.md).

Primary `nic0` / Brocade `1/2/2` remains down; correlate PHY/media before repair
or obtain an explicit exception. Do not repeat the save or unsuccessful reseat.

At 05:30 UTC, ordinary workstation DNS and TCP access to PVE/iDRAC pass. At
05:31 UTC the managed iDRAC verifier proves normal root/name validation and
HTTP 200 using issuance intermediates, with PARTIAL_CHAIN disabled and the
accepted leaf unchanged. The default workstation TLS client still fails because
the server sends only its leaf; browser trust and renewal lifecycle are not
qualified by this check. Receipts: `inventory/local/m7-admin-readonly-2026-10-16/`.
The operator confirmed the iPhone cellular-VPN test: PVE HTTPS at
`10.72.10.10:8006` times out while named iDRAC HTTPS still opens. This accepts
that specific denied path with a same-peer positive control, not all VPN peers,
ports or denied networks. Operator receipt:
`inventory/local/m7-admin-readonly-2026-10-16/iphone-vpn-deny-operator.json`.
At 05:34 UTC the authenticated controller WAN read reports its current IPv4 and
zero enabled port forwards. Check-Host rejected all three management-port checks
and their positive control with HTTP 403; no new external reachability result
was produced. Effective upstream/WAN policy and IPv6 exposure remain unverified.
Receipt: `inventory/local/m7-admin-readonly-2026-10-16/external-exposure.json`.

The iDRAC renewal transport's stale target was corrected offline from
`192.168.0.80` to accepted `10.72.10.11`. Literal tests cover both native upload
operations and the separate TLS precheck; they failed before the fix. 45 related
tests plus 9 subtests, lint/format and strict mypy pass; independent Python
review has no blockers. Trust/identity/authorization guards are unchanged.
No issuance, upload or reset ran. Receipt:
`inventory/local/m7-r8-current-admission-2026-10-16/idrac-offline-address-fix.json`.

Remaining M7 acceptance: recorded Site Magic fidelity limit and remaining
representative forwarding recovery; current-source live R8 qualification/restoration and remaining routed
allowed/denied boundaries; iDRAC certificate lifecycle, remaining VPN denied cases and
external exposure reconciliation. No checkbox closes from the accepted slices.
