# Goal: complete Milestone 7 with accepted network and recovery evidence

## Objective

Close OpenSpec Group 7 tasks **7.2, 7.6 and 7.7** with current, independently
checkable evidence. Deliver the owned repository changes through normal review
and merge, verify the merged revision, then stop. Do not start Milestone 8 or the
deferred Group 5 workload-backup work; the umbrella OpenSpec change remains open
for Groups 8 and 9.

Aim for practical confidence that the scripts and recovery work: exercise the
integrated consumer or live operation, confirm the intended state, and prove its
recovery. Prefer one decisive run with independent read-back over repeated
checks. Reuse accepted evidence while its inputs remain unchanged. Re-run a gate
only after relevant source or live state changes, or when a failure needs
diagnosis.

## Current accepted state and remaining gaps

Latest restore result: [current handoff](../handoffs/2026-10-09-native-brocade-recovery.md).
October 16 follow-up: operational Brocade console and paired PVE checks pass;
actual current-source observation and semantic schema-2 component validation
pass. Time-limited evidence must be refreshed before live qualification.
[Live-run scope and remaining gates](r8-live-window-2026-10-16.md).
The iDRAC renewal helper now targets `10.72.10.11`; offline tests/review pass.
The iPhone VPN PVE-denied/iDRAC-allowed test is accepted. No live trunk cycle or
certificate renewal has been performed in this follow-up.
The dated preparation narrative below is superseded where it says DNS apply or
restore authorization is pending. Both were authorized and performed October 16.

The [October 15 implementation plan](milestone-7-implementation.md) controls
the next work. The dated October 14 console narrative below is historical:
the operator's corrected map and fresh October 15 `headwater#show version`
receipt establish that the PiKVM serial lead is on the **Brocade**, at 9600
baud. Do not use the older R720-cable/blank-stream conclusion to require
recabling or diagnose a switch fault. The operator subsequently confirmed
PiKVM Ethernet bypasses the Brocade, agreeing with the fresh controller map.
This resolves the physical-path dispute; refresh operational reachability and
console ownership before a live cycle. See
`inventory/local/pikvm-screen-capture-invocations-2026-10-09/current-brocade-version-20261015-attempt3/`.

The operator authorized revocation/replacement of the exposed UniFi key and
preparation of the sole PVE DNS plan. On October 15 the exposed key was removed
through Integrations; its exact Keyring entry was cleared without reading it.
Replacement `homelab-tofu-group7-rotated-20261015` was stored and privately
read back; normal-TLS network/static-DNS GETs returned 200. This supersedes the
historical credential hold below. The earlier encrypted DNS plan passed `--pve-update`: only PVE `.190` to
`10.72.10.10`, with 36 other resources unchanged. The later authorized VPN
exception changed canonical state, so that saved DNS plan is now stale and must
be regenerated against all 39 resources before any later DNS apply. That
regeneration is now complete: the replacement plan admits the sole PVE update
with 38 resources unchanged; see
`inventory/local/m7-vpn-fix-2026-10-15/dns-plan-after-vpn/plan-receipt.json`.
DNS apply is not authorized by plan preparation. Historical receipt:
`inventory/local/m7-decisions-2026-10-15/dns-plan/plan-receipt.json`.
The operator
reports NAS loads over cellular WireGuard but iDRAC times out. Fresh policy
readback shows VPN-to-Internal Allow All and VPN-to-lab-management Block All
with no exception; admin-LAN iDRAC TCP/443 connects. This identifies the
missing named-peer management allowance. The operator authorized its narrow
repair with “go”: exactly `192.168.4.10/32` to `10.72.10.11/32` TCP443 and an
explicit established/related reverse policy were applied through an admitted
saved OpenTofu plan. Controller read-back shows the forward rule at index 10000,
ahead of the preserved built-in VPN-to-management block. All 37 prior resources
and existing controller policy configuration remain unchanged; DNS remains as
before. The operator subsequently confirmed “idrac works” in response to the requested
cellular WireGuard retry. This accepts that access path; certificate details,
authenticated console use and denied paths are not separately established. Receipts:
`inventory/local/m7-vpn-2026-10-15/readback.json` and
`inventory/local/m7-vpn-fix-2026-10-15/`. A
[restore-window proposal](unifi-restore-window-2026-10-16.md) uses the requested
00:00–05:00 local hours; its October 16 date and live action remain for review.

OpenSpec `build-r720-homelab` is **26/38**. Tasks 7.1 and 7.3–7.5 are complete;
7.2, 7.6 and 7.7 remain open. [OpenSpec tasks](../../openspec/changes/build-r720-homelab/tasks.md)
are the acceptance authority. The [Group 7 readiness matrix](../../network/group-7-readiness.md),
[inventory](../../inventory/network.yaml), and linked run sheets hold live
observations and operation-specific evidence.

- **7.2 — recovery:** encrypted off-host Brocade and UniFi custody, independent
  key recovery, Brocade native export/import/boot, original-authentication
  recovery, Brocade privilege-5 read-only identity acceptance, and current
  backup evidence are accepted. The live People UI again showed `homelab_audit`
  as local-only Custom with Network View and all other application permissions
  None. On October 15 EDT, authenticated reads before and after a valid same-value
  zone PUT returned 200; that PUT returned 403 `No permission`. Independent
  Owner reads proved all zones exactly unchanged. This establishes server-side
  denial for the tested endpoint without broadening the identity.
  October 16: one full native UniFi restore completed; Owner, Protect, settled
  adoption, managed 39-resource no-op, PVE/guest paths and operator Wi-Fi/
  cellular VPN NAS/iDRAC pass. Still required: resolve Site Magic public/private
  key fidelity (no configured tunnels), full scope fidelity and remaining
  representative forwarding. SSH transient recovered without repair; cause unknown.
- **7.6 — network boundaries:** the VLAN-aware bridge, VLAN 10 USB management,
  PVE IPv4/IPv6 isolation, and the iDRAC VLAN 10 isolation slice are accepted.
  Still required: live current-source R8 operation and exact restoration,
  primary-link recovery or an accepted exception, the remaining permitted/denied
  route matrix, and desired/live reconciliation. The current-source guest-proof
  parent is now wired into the resident and its focused offline integration is
  green (358 R8 observer/guest/cycle tests and 359 resident tests on October 14);
  this closes an offline implementation gap but is not live qualification or
  restoration evidence. See the [qualification plan](native-trunk-qualification.md).
- **7.7 — private administration:** scoped management DNS and TLS results are
  accepted. The October 16 sole PVE A-record correction is applied; gateway and
  workstation DNS agree at `10.72.10.10`, and ordinary hostname HTTPS returns
  200 with valid TLS. Still required: full iDRAC certificate lifecycle, VPN allowed
  and denied paths, explanation of the prior inconsistent TCP/443 external
  response and effective upstream/WAN policy readback, and the complete
  administration matrix. The October 14 UniFi read-back confirms the existing
  One-Click WireGuard server and `Matts-iPhone` peer, but the workstation has no
  active lab VPN tunnel and no allowed/denied VPN route test has run; see
  [`unifi_vpn_server_readback_2026_10_14`](../../inventory/network.yaml). At
  08:03 UTC, three external vantage points timed out on TCP 22, 443 and 8006
  to the current UDM-reported WAN IPv4, while Google TCP/443 controls
  connected. PVE currently has only IPv6 loopback and no IPv6 route; current
  strict-key iDRAC readback confirms IPv6 disabled. This refreshes the
  tested-path exposure result. A current rendered UDM dashboard also shows an
  IPv6-available-on-WAN1 notice and an Enable control. A later read-only
  Network > Settings > Internet view shows WAN1 online with IPv4
  `redacted-wan-ipv4` and its IPv6 Address field `-`; the sanitized private receipt
  is `inventory/local/unifi-wan-ipv6-readback-2026-10-14/readback.json`
  (SHA-256 `e76e7cc0…d90788`, mode 0600). Screenshot capture timed out twice,
  so this is a retained page-text read, not a screenshot. It confirms no IPv6
  address is assigned to WAN1 at that observation, but does not establish
  firewall policy or external reachability. Do not enable IPv6 as a test. The
  07:06 UDM Firewall Zone Matrix and All Policies readback found four
  443-matching rows, none in the external zone;
  External-to-Internal remains `Allow Return (3)`. The earlier one-node TCP/443
  connection and effective upstream/NAT responder remain unexplained; see
  [`external_management_exposure_readback_2026_10_14`](../../inventory/network.yaml).

At 07:25 UTC, the current-source pinned PiKVM helper check passed over SSH from
admin workstation `.183` and verified the fixed screen-owned serial descriptor;
it sent no serial input. A fresh route read at 07:38 UTC reaches PiKVM `.250`
directly over the workstation's USB Ethernet interface. The October 9 UniFi
topology readback places that laptop path on USMINI port 3 through US24P250 port
12 and its uplink to UDM SE port 8; both records show the path bypasses Brocade.
This supports Brocade-independent access topology, but no outage/exclusion test
has been run. A 07:34 UTC `--show-version` attempt sent only Ctrl-C and failed to
qualify the prompt: the serial log remained at the same 45-byte prefix while
PoE reset diagnostics continued. It sent no `show version` or configuration
command. A fresh 08:12 UTC fixed 10-second no-input capture again recorded 256
bytes, four PoE-related lines (two errors and two resets) and no prompt marker;
cleanup passed and no serial
input was sent. Preserve both receipts and do not invoke the R8 writer until
the console condition is resolved. Current serial command control remains
unverified. See
[`pikvm_current_fixed_serial_owner_check_2026_10_14`](../../inventory/network.yaml)
and [`pikvm_workstation_route_readback_2026_10_14`](../../inventory/network.yaml).

At 07:44 UTC, the pinned Brocade EE and current-source R8 observer captured
firmware `08.0.30uT7f3`, matching running/startup hash
`01b4a646…a327eff`, and all six R8 VLAN tables. The current-source membership
validator matched those tables against the accepted October 12 baseline and
the exact current R8 configuration. This refreshes the live baseline; it does
not qualify the write/inverse cycle or establish live admission. The private
observer's `show interfaces brief` response at 07:44:44 UTC reports primary
`1/2/2` Down/None and standby `1/2/6` Up/Forward at 40G. The October 10 saved-
startup reload had once restored primary 10G, but the latest live read shows it
down again; the cause remains unverified. The operator has now inspected and
reseated the existing primary breakout at the R720 `nic0` and Brocade `1/2/2`
ends, while leaving working standby `nic5` / `1/2/6` connected. Fresh host and
switch observations at 16:03 and 16:12 UTC still show `nic0` / `1/2/2` down;
a fixed detail read at 16:14 UTC reports the port down for 2 days 19 hours and
32 minutes, with actual speed unknown. This same reseat-and-still-down outcome
has occurred before, so do not repeat the reseat. The accepted running/startup
configuration and all six VLAN tables remain valid, and the standby path remains
forwarding. Next investigate the primary link's media/PHY state using read-only
evidence before selecting another recovery action. At 07:46 UTC,
a fixed 10-second PiKVM screen-only capture sent no serial input and succeeded,
but recorded two PoE errors/resets and no switch prompt marker. The refreshed
08:12 UTC capture again retained 256 bytes with four PoE-related lines and no
prompt; its SHA-256 matches the 07:46 capture exactly. The fixed SCREEN helper
copies only the current display and retained scrollback; it does not establish
a fresh prompt or serial liveness. Repeating it without a changed console
condition cannot resolve this blocker. It sent no serial input and cleaned up
successfully. Serial command control remains unverified; do not invoke the R8
writer until the console state changes and a clean prompt is established.
See
[`brocade_r8_live_baseline_readback_2026_10_14`](../../inventory/network.yaml)
and [`pikvm_no_input_stream_check_2026_10_14_0812`](../../inventory/network.yaml).

At 17:18 UTC, the operator corrected the physical map: PiKVM has no video input
connected, and its USB serial cable is connected to the R720, not the Brocade.
The old `m7-console` screen was configured for 9600 baud and retained PoE
scrollback; that output is not evidence of current Brocade behavior. The old
reader was stopped and a new `m7-r720-console` reader was opened at the R720's
recorded 115200-baud setting. Its read-only capture remained blank after one
carriage return. This does not establish PiKVM R720 serial visibility or an
independent Brocade console. Do not infer a Brocade hardware fault from the old
scrollback or run the R8 writer until an independent recovery route is verified.

Fresh current-source pinned Brocade read at 14:08 UTC still reported `1/2/2`
Down, while `1/2/6` forwarded at 40G and `1/3/1` at 10G. Running and startup
remained the accepted R8 hash, and all six VLAN table memberships matched the
previous validated read. The evidence is recorded as
`brocade_r8_link_refresh_2026_10_14_1408` in inventory. A fresh strict-host-key
R720 read at 14:15 confirmed `nic0` remained an UP bond slave with carrier 0,
while active-backup bond0 remained healthy on `nic5` at 40G. At that point the
operator had offered to reseat the primary breakout; the later 16:03 host and
16:12 switch reads documented above confirm the reseat was performed and did
not restore carrier. See the dated Brocade and PVE records in
[`inventory/network.yaml`](../../inventory/network.yaml); private PVE receipt
`~/.cache/agent-scratch/m7-pve-primary-link-refresh.W8tyYS/readback.txt` has
SHA-256 `4e621d5b70ccca873dd1dd8118a53b287309fe7bc438a1c49a3510722221a7ce`.

On October 14, a fresh read-only check confirmed the PVE A record still returns
`192.168.0.190` from both the gateway and workstation; AAAA is NODATA. PVE at
`10.72.10.10` returned HTTPS 200 with normal CA/name verification when queried
under the intended hostname, confirming the stale A record is the immediate
name-resolution gap. The receipt is
[`pve_management_dns_readback_2026_10_14`](../../inventory/network.yaml).
`unifi.ui.com` also authenticated the existing personal Chrome profile and
showed the UDM SE online/up to date, but no native backup, local administration,
or restore was verified in that session. PiKVM's current HTTPS endpoint presents
a self-signed `CN=localhost` certificate, and the pinned workstation SSH probe
was previously denied; independent serial rescue is still unverified. A direct
root-site read at 08:44 UTC on October 14 authenticated the `operator-personal-account`
Chrome profile but displayed Site Manager identity
`operator-secondary-account`. The operator later confirmed that this account is
also theirs and authorized for the UDM console. At 17:15 UTC, opening the exact
`https://unifi.ui.com/` root in that profile reached Site Manager; its account
menu displayed `operator-secondary-account`, confirming the active identity.
This resolves the account-authorization question. It does not itself accept
UniFi write-denial, restore, or traffic-forwarding criteria.

At 06:15 UTC on October 14, a fresh route readback from admin `.183` connected
to PVE `.10` on TCP 22/8006 and iDRAC `.11` on TCP 22/443. Fedora VM100 `.114`
timed out on all four management ports while its gateway HTTPS control connected;
its DNS still returned PVE `.190` and iDRAC `.11`, and normal-trust WAN HTTPS
returned 200. See
[`management_boundary_route_readback_2026_10_14`](../../inventory/network.yaml).
This refreshes only that management-boundary slice; the remaining VLAN matrix,
desired/live reconciliation, VPN, and public-exposure checks remain open.

At 06:20 UTC, a read-only distributed external TCP probe reached the public
IPv4 address from three vantage points. TCP 22 and 8006 were unreachable from
all three; TCP 443 connected from one and was unreachable from two, while the
`example.com:443` control connected from all three. The result is recorded as
[`external_management_exposure_probe_2026_10_14`](../../inventory/network.yaml).
An HTTPS follow-up request was accepted by the probe service. The first result
poll omitted its documented `Accept: application/json` header and returned 403;
polling the same request with the required header returned timeouts from all
three nodes. No endpoint response was obtained. The responding service and
effective WAN rule are not identified; 7.7 external exposure remains unresolved.
The authenticated UDM SE dashboard is up to date and displays both
“CGNAT detected on WAN” and “Upstream NAT detected on WAN”; those notices do not
identify the TCP/443 responder or prove effective WAN filtering. See
[`unifi_dashboard_wan_notice_readback_2026_10_14`](../../inventory/network.yaml).
The Network Settings overview showed one visible port-forward summary, TCP/UDP
to `192.168.0.67:61555`, with no port-443 forward displayed. This is not a full
WAN firewall/NAT policy read-back and does not identify the TCP/443 responder;
see [`unifi_port_forward_overview_2026_10_14`](../../inventory/network.yaml).

At 06:30 UTC, the workstation resolved `idrac01.lab.kcd.one` to `10.72.10.11`
and observed the expected management-name leaf, issued by Let's Encrypt YR1.
The server presented only one certificate; ordinary curl/OpenSSL verification
failed with `unable to get local issuer certificate`, before an HTTP request was
sent. Its DER hash matches both the retained production artifact and the leaf in
the October 11 managed-client chain acceptance. The certificate is valid through
January 9, 2027. The default-client failure is the existing server-chain
limitation described by ADR 0019; do not rotate this three-day-old production
certificate to address it. Renewal automation and failure delivery remain open.
See [`idrac_normal_client_tls_readback_2026_10_14` and
`idrac_current_certificate_match_2026_10_14`](../../inventory/network.yaml).

At 06:51 UTC, the visible UDM backup manager confirmed the newest local row as
`Oct 14, 02:39`, with the console timezone set to New York and the full scope
People, Network, Protect, InnerSpace, and UniFi OS Settings. The 481,824-byte
native `.unifi` file was encrypted with AES-256 OpenPGP and uploaded to the
existing owner-only personal Drive recovery folder. An ordinary Chrome download
matched the uploaded ciphertext exactly; the separately downloaded recovery
key decrypted it to the exact native file. This accepts current full-scope
backup custody and independent key recovery. The opaque payload was not decoded,
Safe Mode behavior remains unverified, and no restore or configuration change
occurred. See
[`unifi_post_cutover_full_scope_backup_custody_2026_10_14`](../../inventory/network.yaml)
and its private receipt.

Ubiquiti's current [backup and migration guide](https://help.ui.com/hc/en-us/articles/360008976393-Backups-and-Migration-in-UniFi)
places Cloud Gateway System Config restoration in Settings > Control Plane >
Backups. It does not explain the observed Safe Mode banner, so restore admission
and Safe Mode behavior remain unverified. Ubiquiti's [Network 10.5.62 release
notes](https://community.ui.com/releases/5068df72-8188-4778-909f-e3fa870b119a)
say the application adds information to CyberSecure settings when Safe Mode is
active. The current console runs Network 10.6.106. A later authenticated
dashboard snapshot at 17:04 UTC no longer showed the earlier Safe Mode banner;
the CyberSecure card offered an “Activate” action, which was not selected. A
read-only Settings > CyberSecure inspection at 17:11 UTC showed Enhanced,
Intrusion Prevention On, and no explicit Safe Mode status or restore
explanation. No settings changed. Safe Mode state and its effect on backup
restoration remain unverified. See
[`unifi_cybersecure_safe_mode_readback_2026_10_14`](../../inventory/network.yaml).

A fresh exact PVE DNS plan was attempted from a current-source snapshot using the
pinned OpenTofu 1.13.0 binary and existing encrypted backend metadata. UniFi
rejected the saved Owner API key with HTTP 401 while refreshing firewall-policy
resources, so no acceptable plan was produced and no apply ran. The failed plan
artifact is not reusable. The later keyring inspection found a separate
same-scope rotated Owner key, but did not establish whether it is active on the
controller or authorized for reuse. At 08:24 UTC, fresh read-only gateway and workstation
queries still returned `.190` for `pve01.lab.kcd.one` and AAAA was NODATA. A
normal-TLS request to the same hostname explicitly resolved to current PVE
`10.72.10.10` returned HTTP 200 with verification result 0. Private receipt:
`inventory/local/pve-management-dns-readback-2026-10-14/current.json` (SHA-256
`52b1a7a64fd184e7eec6cd9ee2090a7c325775ef9e1fe6fb7b5ca0c28f8bc2bc`, mode
0600). No DNS or controller setting changed. A bounded follow-up could not
retrieve the stored API key because this shell had no session D-Bus
(`secret-tool` reported `Cannot autolaunch D-Bus without X11 $DISPLAY`); it
sent no authenticated requests. A later read-only keyring search, using the
active session bus, found the Owner key `homelab-tofu-group7-rotated-20261013c`,
under a different name than the one queried. The search output included its
secret value, so treat that credential as exposed; it was not used for an HTTP
request, and no controller action followed. Do not retrieve or use it again.
The local history index reports two files unindexed, so it does not establish
the key-creation approval provenance. The exposed key must not be retrieved or
used. Revocation/replacement through the UniFi Integrations UI is awaiting the
operator's explicit confirmation; use no API credential until that is resolved.

At 07:31 UTC on October 14, the authenticated personal Chrome session visibly
showed `Safe Mode Active` on the UDM SE dashboard (Network 10.6.106, UniFi OS
6.0.12). The restore dialog was not visually open. The banner's meaning and its
effect on backup restoration remain unknown; no restore or configuration change
occurred. See
[`unifi_safe_mode_dashboard_readback_2026_10_14`](../../inventory/network.yaml)
and the recovery plan.

The R8 full-trunk cycle records source-bound guest proof at both the held
boundary and after inverse restoration, each tied to its switch observation. A
rejected proof retains pending custody. The October 14 implementation now
propagates the 1,800-second deadline through SSH session setup and reads, and
uses bounded cancellation for Paramiko PTY and shell requests, which otherwise
can wait indefinitely. The October 14 admission fix removed a hash-only gap in
the R8 preflight: schema 2 now carries the actual current-source observation,
and the resident revalidates its running/startup configurations, all six VLAN
table contents, primary-down/standby-forwarding state, and current observation
source bindings before any writer session. A boolean claim or hash-correct but
semantically changed table is rejected. The integrated resident, observer, R8
cycle and guest-proof suites passed 744 tests. A follow-up timezone-aware
timestamp rejection passed the focused consumer regression; Ruff lint/format
checks and the resident source-pin check passed. These results establish
software behavior only. The resident `--check` still reports
`execution_qualified: false` and `live_admission: false`; no current-source live
cycle has run. OpenSpec remains 26/38, and no additional M7 task has been
accepted. Accepted R8 persistence must not be repeated.

## Ordered closure work

| Step | Required result |
| --- | --- |
| 1. Current-source R8 runner — implementation ready | The resident exposes `--r8-full-trunk --pin --preflight-receipt`; it uses the pinned root-session bridge, fixed guest parent, R8 transport, structured current-source admission, and held/restored guest proof. Its 1,800-second budget preserves the 600-second inverse and 20-second cleanup reserves. Schema 2 admission consumes the actual current observation and checks VLAN semantics against the accepted running configuration; the boolean-only schema 1 is rejected. The integrated offline suite and relevant code gates have passed. This is implementation evidence only; do not repeat these checks without a relevant source change or failure. The resident remains `execution_qualified: false` and `live_admission: false`. |
| 2. Refresh live prerequisites, then run one unsaved R8 qualification | The operator correction and October 15 fresh `headwater#show version` identify PiKVM serial as Brocade ICX6610 / 08.0.30u at 9600 baud. The operator confirms PiKVM Ethernet bypasses Brocade, agreeing with fresh controller topology. October 14 R720-cable and blank-stream conclusions are superseded. Refresh operational console/reachability proof, running/startup state, firmware, encrypted backups, clear lock/pending state, primary/standby topology, USB management and the approved maintenance window. Produce a fresh structured preflight receipt, then invoke the existing resident at most once. Require held guest forwarding, exact running/startup restoration, post-inverse guest and management proof, semantic admission and resolution of only this operation's pending custody. On uncertainty preserve custody and use the existing exact restoration path. Resolve `1/2/2` forwarding or obtain an explicitly accepted limitation; do not repeat the accepted R8 save. |
| 3. Finish the 7.6 route matrix and reconcile live policy | Derive remaining paths from the accepted design and test each required source/destination/protocol with an allowed or denied result and a positive control. Include affected VLAN clients, DNS, gateway/WAN access, and management services. Compare UniFi, Brocade, and PVE desired state with live read-back; correct drift through each owning system. Keep the existing PVE and iDRAC results unless their inputs changed. |
| 4. Complete 7.2 recovery acceptance | Current full-scope UniFi backup custody and independent Drive key recovery are now verified; retain that exact exercise file. Before the restore window, create and recover a separate fresh pre-window rescue point, resolve Safe Mode's effect, and prepare the bounded restore/rollback plan. Finish the remaining identity criteria and representative Brocade forwarding recovery. Perform the UniFi restore only with current live-change authority, then independently verify controller access, selected configuration, and traffic. The native payload remains opaque, so successful encryption/decryption alone does not pass restoration acceptance. |
| 5. Complete 7.7 private administration and exposure | Preserve the accepted October 16 OpenTofu PVE A-record correction and gateway/workstation/normal-TLS readbacks. Complete the supported iDRAC certificate issuance, installation, trust, and renewal/notification lifecycle. From the approved VPN client prove intended administration and test denied paths. From an external vantage point verify PVE/iDRAC management services are unreachable. Complete the remaining allowed/denied administration matrix and confirm it matches effective policy. |
| 6. Close and deliver M7 | Refresh inventory, runbooks, and evidence links. Check every 7.2, 7.6, and 7.7 criterion against current evidence; mark a task complete only when all its criteria pass. Run strict OpenSpec validation and relevant code/configuration gates. Complete normal review, commit/merge owned changes, verify the merged revision and final task count, and record a short completion handoff. Stop before Groups 8 and 9. |

## Execution boundaries

Proceed with repository inspection, implementation, test, backup preparation, and
read-only live checks within existing authority. Keep one live acceptance gap as
the active unit of work, but continue independent
read-only preparation for 7.2 and 7.7 while a switch-maintenance window or
controller restore is unavailable. Do not let an unavailable live action turn
into another tooling or planning cycle when a different acceptance gap can
advance. Before a live configuration
write or UniFi restore, prepare the exact scope, current backup, independent
recovery path, rollback, positive/negative checks, and expected read-back. Ask
for the remaining maintenance window or action approval only after that plan is
ready. A request to complete M7 does not authorize an unplanned switch write or
controller restore.

Work one acceptance gap at a time. If a step produces only another preparation
artifact, compare the existing CLI/UI/SSH/Ansible path with the smallest bounded
operator procedure and choose the one that can reach the acceptance result. Do
not build a general framework. After one cycle fails, preserve its receipt and
custody, inspect actual state, and fix the identified cause before retrying. Do
not broaden verification after the changed behavior and its integrated consumer
pass unless a failure or changed input gives a reason.

Stop if the current backup, independent management/recovery path, identity,
source binding, or actual state is uncertain. Do not clear pending custody,
relabel historical evidence, or infer success from hashes or component tests.
Keep failed evidence and provenance intact.

Milestone 7 is complete only when OpenSpec 7.2, 7.6 and 7.7 satisfy all listed
acceptance criteria with current evidence, there is no unexplained pending
operation or unresolved exception, and owned work has merged and been verified.
A synthetic test or passing check is useful implementation evidence, not a
substitute for live acceptance.
