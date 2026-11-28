# Group 7 acceptance and next actions

Repository status checked October 14, 2026 UTC. OpenSpec reports 26 of 38
tasks complete. Group 7 tasks 7.2, 7.6 and 7.7 remain open. The dated observations
below distinguish live acceptance from preparation; recovered configuration
archives do not prove device or workload restoration.

The operator explicitly authorized UniFi/UDM, R720 and Brocade maintenance for
the October 10 weekend, superseding the earlier UniFi/UDM overnight scheduling
restriction for this authorized window. Brocade/R720 work still requires current
backups, a tested rescue path, a bounded operation and live read-back. Record
the actual execution time and recovery deadline in the private run sheet.

## TrueNAS notification preparation — October 11, 2026

Read-only retrieval of the installed renewal, job, certificate-alert and mail
sources confirms a daily native renewal job and daily certificate expiry alerts.
The expiry classes emit NOTICE, WARNING and CRITICAL. The inspected renewal
failure path marks its job FAILED and logs it; it does not itself send mail or
create a certificate alert. See
`truenas_native_notification_source_readback_2026_10_11` in
[inventory/network.yaml](../inventory/network.yaml) for complete installed-source
hashes and native download-job provenance. Renewal-failure notification remains
open.

The proposed owned Mail service uses NOTICE to include all three native expiry
levels and an explicit recipient. A workstation probe to the configured
Cloudflare SMTP hostname on port 465 passed normal CA/name validation and
received an SMTP greeting without authenticating. Installed stdlib inspection
confirms that native SMTP uses an unverified default context: the independent
probe does not add CA/name validation to that client. The supported native
setup uses the existing revocable send-only token under the operator's home-lab
setup authorization; this limitation remains explicit. The native SMTP configuration and owned NOTICE Mail service were subsequently
applied once. The native test alert and both labeled synthetic messages arrived
in personal Gmail with DKIM/SPF/DMARC pass. This verifies delivery, not an actual
renewal-failure trigger. The post-mail native configuration export was uploaded
and normally downloaded through personal Chrome; independent-key verification
matched both archive members. These dated observations are recorded in
`truenas_native_mail_delivery_2026_10_11` and
`truenas_post_mail_configuration_drive_recovery_2026_10_11`. No workload backup
or controller restore was performed.

## Trunk execution correction — October 11, 2026

The corrected runner now checks and uses the existing pinned Python interpreter
for the guest proof and switch collector. Its offline import preflight verifies
Paramiko 4.0.0, cryptography 50.0.2 and the frozen collector sources before SSH.
The strict post-inverse reader permits one fresh observation only for the exact
observed PoE echo splice at a known EXEC prompt, within the original read
deadline. It does not retry configuration commands or accept an unknown boundary.

Independent verification passed all 84 focused resident/wrapper tests and the
actual same-interpreter import preflight. Mandatory source review passed the
current source and final tests. These are preparation results: no new trunk
exercise ran, and forwarding qualification remains incomplete. The separate
read-only restoration receipt recorded in
`brocade_corrected_trunk_attempt_restoration_2026_10_11` remains the live
restoration evidence for the preceding failed attempt.

## Actual trunk qualification — October 11, 2026

The R7 unsaved native-trunk qualification passed on the active 40G path while
the primary link remained down. Both guest proofs passed, the resident restored
the exact baseline, and cleanup completed with no pending custody. Subsequent
actual checks passed uncached Fedora DNS and verified HTTPS, trusted PVE TLS,
pinned NAS continuity, and expected guest topology. This proves the unsaved
procedure and restoration; it does not yet establish persistence, primary-link
forwarding, redundancy, or the full allowed/denied matrix.

Persistence admission found a consumer defect: historical host samples with the
same final state were treated as candidates even when outside the final event's
freshness window. A separate corrected consumer will select the unique eligible
sample and retain the original qualification evidence and source bindings.
The actual R8 operation dispatched its guarded save but failed during the first
post-save read because reading began before asynchronous save output finished.
Two independent complete observations subsequently matched the saved target,
and post-save traffic passed. Existing journal and remote custody were closed;
the failed automated result remains preserved. Persistent target acceptance is
complete through that manual continuation, without a forward or save replay.
See `brocade_native_trunk_persistence_accepted_2026_10_11` in inventory. The
first VLAN 10 network attachment is the next live step. Tasks 7.2, 7.6 and 7.7
remain open.

## Management boundary corrections — October 11, 2026

The existing personal UniFi portal session provided access without a new login.
The management network now belongs to `lab-management`; Default remains Internal.
The UI saved Gateway mDNS Proxy Custom with only Default selected. Independent
CLI read-back confirms management mDNS disabled, Default preserved, and the
controller-derived management mDNS allow rule removed.

The saved Internal-to-management order is now PVE SSH, iDRAC HTTPS, iDRAC SSH,
NAS HTTPS, PVE HTTPS, the owned deny, then native Block All Traffic. Independent
read-back proves only the four expected owned policy indices changed; other
matches, actions, identities and native policies remain unchanged. Receipts are
`ui-mdns-independent-readback.json` and
`ui-policy-order-independent-readback.json` in the private management-boundary
run directory. These corrections enable the next paired USB management cutover;
they do not establish actual traffic acceptance or a UniFi restore.

Before cutover, the Owner UI created native snapshot
`52025755-854b-410c-ba4b-0879fe372e4a` at 2026-10-11 22:08:55 UTC.
Its encrypted export is retained in the local recovery kit; exact ciphertext
read-back, authenticated payload recovery and wrong-key rejection passed using
the previously recovered key. The private receipt is
`pre-cutover-backup/local-kit-custody.json` in the same run directory. At 22:22 UTC,
the fresh export and encrypted serial-41 state were uploaded as new files to the
existing owner-only personal Drive recovery folder. Independent downloads and
separately downloaded existing keys recovered the exact backup payload and full
37-object state. `drive-custody/independent-recovery-acceptance.json` records
acceptance; the first failed state comparison remains preserved, and its cause
is unestablished. Temporary downloaded keys were removed. Controller restoration
remains outstanding.
The corrected PVE VLAN 10 packet passed staging and rehearsal and remains
unarmed. No paired host or switch-port cutover is claimed by this preparation.

At 22:18 UTC, native state reconciliation accepted exactly the network zone,
zone membership and four owned policy-index changes. Encrypted canonical state
is serial 41 with 37 objects and no tainted management instance. The ordinary
plan reports 37 no-op objects, without drift or replacements; this reconciliation
performed no controller writes. The prior encrypted state is retained, and
`accepted-state-reconciliation-receipt.json` records the result.

## Actual switch exercise — October 9, 2026

The historical startup was imported and booted, then the current rescue startup
was imported and booted. Complete manual reads matched both selected
running/startup pairs. PiKVM SSH and the established serial console remained
available during the actual switch SSH outage. The observed reboot prompts were
`Are you sure?` and `Do you want to continue the reload without saving the running
config?`; both required `y` without Enter. Their wording is essential: the
second answer explicitly continued **without saving** the old running state.

The archived display captures contained password placeholders. Importing them
changed authentication to those placeholders; equal visible hashes did not
establish credential recovery. The original root and audit credentials were
restored and persisted. Fresh strict-host-key SSH then verified root enable,
audit reads/configuration denial, and equal running/startup configurations at
20:09:32 UTC. One earlier authenticated shell produced no prompt; its failure
is retained separately from the successful follow-up.

The temporary TFTP service, owned filter, served files and local plaintext
restore stage were removed. The original serial SCREEN owner remains alive
and detached, and the owned persistence lease is released. Evidence:
`brocade_manual_recovery_exercise_2026_10_09` in
[inventory/network.yaml](../inventory/network.yaml).

Task 7.2 remains open. The native credential-preserving switch export and
independent destination decryption are verified in
`brocade_native_export_custody_2026_10_09`. Native import, boot and original root/audit authentication now passed in
`brocade_native_restore_acceptance_2026_10_09`. Finish the full representative
forwarding matrix and the separately scoped UniFi restore. The frozen version validator also rejected
the real warm-reload footer; the actual post-boot comparisons used narrow manual
validation with complete raw responses retained. Historical display captures
remain useful evidence, but must not be described as complete credential backups.

The current validator has now been corrected for horizontal whitespace in the
exact observed reload suffix. All 18 focused tests and both real boot-response
replays pass; separately frozen source pins remain unqualified and unchanged.
Post-rescue workstation TCP/ICMP checks reach PVE, the recorded TrueNAS endpoint
and the UniFi gateway. These checks establish management reachability, not TLS
identity or the full forwarding acceptance matrix.

### Next native recovery step

Native export, bounded upload receiver qualification, encrypted personal Drive
custody, exact destination readback and independently recovered-key decryption
are complete. See the dated native export record below and
`brocade_native_export_custody_2026_10_09` in inventory. Temporary receiver
resources and local plaintext were removed.

Actual native startup import, secondary boot and original password-only
root/enable and audit/read/configuration-denial checks passed on October 9.
No credential repair was performed. Full masked saved/running configurations
match the pre-import baseline. Same-source PVE probes match the earlier baseline,
including the unresolved PVE-to-iDRAC failure; full guest/household forwarding
remains open. Owned transfer resources and plaintext were removed, the original
serial SCREEN remains detached, and the operation lease is released. See
`brocade_native_restore_acceptance_2026_10_09` in inventory.

The operator confirmed physical reset-button access; the vendor password-reset
procedure remains untested. UniFi restoration remains a separate exercise with its own independent access
and scoped acceptance; the operator lifted the scheduling restriction for this
weekend. Do not reuse
native encoded fields as running-CLI password syntax or describe historical
display captures as complete credential backups.

## Remaining acceptance

| Task | Evidence already recorded | Evidence still required |
| --- | --- | --- |
| 7.2: recover network devices | Encrypted configuration custody and independently recovered-key decryption; actual two-point startup import/boot with serial available during the switch outage; root/audit credentials repaired and independently authenticated; accepted Brocade privilege-5 identity; complete native export with exact personal Drive ciphertext/decryption readback; qualified bounded transfer services and verified cleanup; native import/secondary boot/original root and audit authentication without repair; October 15 UniFi audit reads 200 before/after a valid same-value PUT denied with 403 No permission, independent zone collection unchanged | October 16 full native UniFi restore completed: recovered source/fallback custody, Owner/Protect/adoption, 39-resource no-op and PVE/guest paths pass; operator Wi-Fi Internet and cellular VPN NAS/iDRAC pass. Remaining: Site Magic key-fidelity discrepancy (no configured tunnels), full scope fidelity and remaining representative forwarding. SSH transient recovered without repair; cause unknown. Historical masked display restores do not prove credential recovery. |
| 7.4: Brocade jobs — complete | Pinned EE, audit/backup reads and recovered native backup; tested privileged serial rescue; reviewed fixed CLI and failure tests; actual temporary writer lifecycle, firmware description insertion and exact inverse; nineteen complete audit observations and eight phases independently replayed | No remaining Task 7.4 acceptance. AAP registration is Task 8.2; this fixed exercise does not authorize arbitrary changes or establish least privilege. |
| 7.5: host bond — complete | Recorded admitted bond activation, saved standby VLAN alignment, independent iDRAC serial rescue and October 10 controlled each-member disconnect/reconnect; five accepted snapshots independently replayed, management/guest reachability passed and preferred-primary 10G/standby 40G recovered | No remaining Task 7.5 acceptance. Uninterrupted handoff and other Group 7 gates are not claimed. |
| 7.6: bridge and boundaries | Accepted segmentation design and selected UniFi ownership/imports; VLAN-aware bridge active with filtering 1/PVID 1; accepted persistent Brocade trunk target; paired VLAN 10 USB management cutover and IPv4 admin-allowed/Fedora-denied checks, with guest gateway, WAN HTTPS and direct uncached DNS controls (`pve_usb_vlan10_management_isolation_accepted_2026_10_12`); PVE IPv6 isolation accepted under a five-minute rollback window on October 13 (`pve_fedora_ipv6_management_isolation_accepted_2026_10_13`) | Current-source Brocade qualification and primary-link result, tagged/uplink forwarding, remaining selected VLAN paths and full desired/live reconciliation |
| 7.7: administration | UDM management DNS; PVE trusted certificate, staging renewal, recovered configuration and tested expiry/failure monitor; TrueNAS trusted production certificate, enabled expiry/renewal-failure monitor, two scheduled runs, labeled synthetic mailbox delivery and independently recovered post-enable configuration plus monitor files; iDRAC SSH metadata/export custody and issued management-name leaf served, with normal root/name TLS and credential-free gzip login verified by the shared client and immutable EE using client-supplied issuance intermediates, PARTIAL_CHAIN disabled; fresh normal personal Chrome HTTPS login page at the management DNS name; actual pinned OpenManage authenticated system GET over qualified TLS, HTTP 200 with gzip; 07:06 UDM 443 policy readback and 08:03 independent external timeouts on 22/443/8006 | iDRAC certificate lifecycle; server-chain limitation retained under ADR 0019; intended VPN client access and permitted/denied administration matrix; explain earlier single-node 443 connection and identify effective upstream/NAT responder |

### UDM post-cutover full-scope backup custody — October 14, 2026

The visible local-backup manager confirmed the newest row as `Oct 14, 02:39`
with the console timezone set to New York. Its scope icons are titled People,
Network, Protect, InnerSpace and UniFi OS Settings. The downloaded native
`.unifi` file is 481,824 bytes (SHA-256
`8c87b710098df57c5c5afe8f8d5ea8c1cdbcf8dd4bfcd3692fb6594c8ec37c47`). Its
AES-256 OpenPGP ciphertext was uploaded to the existing owner-only personal
Drive recovery folder. A normal Chrome download matched the uploaded
ciphertext byte for byte; a separately downloaded 65-byte recovery key
decrypted it to the exact native source file. This accepts current full-scope
backup custody and key recovery, not payload decoding or device restoration.
Safe Mode behavior remains unknown; no restore or configuration change was
performed. See
[`unifi_post_cutover_full_scope_backup_custody_2026_10_14`](../inventory/network.yaml)
and its private receipt.


TrueNAS monitor notification acceptance is complete under the operator's practical
confidence standard: the installed monitor exercised its actual transition and
verified SMTP path, both labeled test messages arrived in Gmail, two healthy
scheduled runs passed, and the enabled configuration plus monitor files were
independently recovered. This follows the monitor's approved acceptance sequence
in [its runbook](../host/truenas/monitoring/README.md), which explicitly avoids
forcing a production renewal or expiry. No real failed renewal has been observed;
retain that limitation without making a forced failure another milestone gate.

## VLAN 10 USB management cutover — October 12, 2026

The paired Owner-UI port and PVE host operation passed within the rehearsed
300-second rollback window. US24P250 port 5 now uses native network
`lab-management`; authenticated PVE read-back reports USB NIC1 at
`10.72.10.10/24`, gateway `10.72.10.1`, expected MAC, and the accepted
interface hash. Admin workstation `.183` reached SSH and normal-CA/name-verified
PVE HTTPS. Fedora `.114` could not reach PVE SSH/HTTPS while gateway TCP 443,
WAN HTTPS 200, direct uncached DNS NODATA, and a known DNS lookup passed. The
rollback timer was disarmed after acceptance. See
`pve_usb_vlan10_management_isolation_accepted_2026_10_12` in the inventory and
the private raw result under
`~/.cache/agent-scratch/usb-vlan10-preparation-20261011`.

This accepts the selected management path and its tested isolation pair; it
does not complete task 7.6. Brocade tagged/uplink and primary recovery, the
remaining VLAN route/firewall paths, and complete desired/live reconciliation
remain. Tasks 7.2 and 7.7 remain open.

The October 12 paired denial covered IPv4 only. A fresh October 13 probe found
Fedora VM 100 could reach the PVE `vmbr0` ULA on TCP 22 and 8006. The versioned
candidate then disabled IPv6 only on `vmbr0`. During the five-minute rollback
window, the fixed host checker confirmed no vmbr0 IPv6 address or route and an
unchanged guest/PCI snapshot; Fedora's real IPv6 probes to both ports returned
no route, while gateway ping, DNS lookup and WAN HTTPS 200 passed. Admin SSH
and normal-trust named PVE HTTPS remained available over USB VLAN 10. The
independent iDRAC console was attached and enabled, the encrypted host backup
was current, and the rollback timer is now disarmed after acceptance. See
`pve_fedora_ipv6_management_isolation_accepted_2026_10_13` and its prior failed
probe in inventory, with private evidence under
`~/.cache/agent-scratch/pve-ipv6-isolation-20261013/`.

The same live check exposed stale management DNS: `pve01.lab.kcd.one` still
resolves to `192.168.0.190`, while PVE management is now `10.72.10.10`. The
HTTPS test used a normal CA/name-verified connection with an explicit local
resolve override. Update and read back the A record through its encrypted
OpenTofu owner; task 7.7 remains open.

On October 12, a fresh read-only positive-path check from the reserved admin
workstation `192.168.0.183` resolved `idrac01.lab.kcd.one` to
`192.168.0.80`, connected to TCP 22 and 443, and received HTTP 200 from the
Redfish root. The probe disabled TLS peer verification and did not authenticate;
it proves permitted-source reachability only. The private receipt is
`~/.cache/agent-scratch/management-matrix-20261012/admin-idrac-path.json`,
recorded as `idrac_admin_vlan1_permitted_path_2026_10_12` in inventory. An
unauthorized-source denial check to iDRAC, authenticated administration and
trusted iDRAC TLS remain open.

The October 12 unauthorized-source check now provides a concrete failing
control: Fedora development guest `192.168.0.114` reached the same iDRAC on TCP
22 and 443. Its route to `192.168.0.80` is directly connected on `eth0`, so
traffic bypasses UDM inter-VLAN policy. The gateway TCP 443 positive control
passed. This violates the intended admin-only boundary; no live settings were
changed. See `idrac_nonadmin_vlan1_boundary_failed_2026_10_12` in inventory and
its private receipt under
`~/.cache/agent-scratch/management-matrix-20261012/`. Moving iDRAC into VLAN 10
or enforcing a same-subnet switch ACL is a concrete live change that needs its
own reviewed recovery window and read-back; keep this denial gate open until the
unauthorized source is actually denied.

On October 13, the isolated migration passed its bounded source test. iDRAC
`d4:be:d9:f0:c6:81` now uses device-side static `10.72.10.11/24`, gateway
`10.72.10.1`, with VLAN tagging disabled; US24P250 port 1 is native
`lab-management` (VLAN 10), retaining tagged Allow All, PoE+, and automatic
negotiation. Admin `.183` authenticated by strict-host-key SSH and read back the
BMC settings. Fedora `.114` timed out to TCP 22/443 while its gateway TCP 443
positive control connected. PVE `.10` remained reachable through strict-host-key
SSH. The current issuance chain passed name verification against the
workstation's normal root store and matched the live leaf. The iDRAC does not
send intermediates, so native system curl without the supplied chain still
reports issuer error 20. The existing DNS record now resolves to `.11` through
the VLAN 10 gateway and workstation resolver. Named Redfish HTTPS returned 200
with peer verification enabled and the supplied issuance chain; this accepts
the iDRAC isolation slice only. See
`idrac_vlan10_isolation_partial_2026_10_13` in inventory and the private receipt under
`~/.cache/agent-scratch/idrac-vlan10-20261013/`.

Current link exception, October 10 at 02:22 UTC: the complete saved/running
switch configuration and actual native/legacy membership are restored, but
primary 1/2/2 and host `nic0` have no carrier. Standby 1/2/6 / `nic5` carries
PVE management at 40G. Two unsaved full trunk attempts failed; fresh state
reconciliation does not turn either into a passing exercise. The operator
reports no cable movement. See the two new reconciliation/link-fault records
in inventory and the [primary-only recovery plan](brocade/primary-link-recovery.yaml).

A current-source R8 observer on October 14 at 07:44:44 UTC again reports
primary `1/2/2` Down/None and standby `1/2/6` Up/Forward at 40G. The pinned
`show interfaces brief` response hash is
`8b91ed015d24e95b7efb53774e2c4741c41a2ccaaa47e0b62bdfb0abda6d5164`, recorded
under `brocade_r8_live_baseline_readback_2026_10_14`. The October 10 saved-startup
reload had restored primary 10G once, but this newer read shows that recovery did
not persist. Switch/host link resets and that reload have already been tried;
do not repeat them without a changed physical condition.

Task 7.6 next requires primary carrier recovery and actual native VLAN 1/PVID
preservation qualification before another full tag sequence. The fixed full
cycle now checks all three physical links at every observation; this catches
the second attempt's already-down primary before pending or a send. Native
preservation is still unqualified, so that correction alone does not admit
another tag-only cycle. Controlled each-member physical acceptance and all
other Group 7 gates remain open.

At 02:30–02:32 UTC, one switch-primary disable/enable and one host-inactive-primary
down/up both completed, with durable read-back and pending clear. Neither
restored carrier. Saved configuration and the working 40G standby were
preserved. See `primary_link_reset_readback_2026_10_10` in inventory. The operator
subsequently reported probably reseating all cables. Fresh host and switch reads
still show primary down and standby forwarding at 40G. Both ends identify the
FS breakout assembly; this does not verify its high-speed pairs. The host's
unqualified-module warning also preceded earlier successful 10G link-up, so
it alone does not establish the fault. The next bounded recovery attempt is
the [saved-baseline switch reload](brocade/primary-startup-reload.yaml), with
independent serial capture and no save or controller change.

Task 7.4's [contract](../ansible/network-jobs/brocade-port-description.yaml)
retains its original draft flags; pure preview and saved-evidence checking do
not grant operational admission. The separate fixed CLI now has dated live
acceptance in `brocade_fixed_cli_cycle_acceptance_2026_10_09`. Its temporary
writer, exact description insertion/inverse and final account removal passed.
The original task summaries retain earlier intermediate failures; the later
acceptance closes Task 7.4 without advancing other Group 7 gates.

The [recovery exercise plan](config-backup-preflight/maintenance-recovery-plan.md)
owns the detailed restore checks. The October 6 historical switch restore target
and October 9 current rescue point have different configuration contents; select
and bind each explicitly instead of replacing one with the other. Brocade bypass
topology does not establish UDM-independent recovery.

## Execution plan — operator replan, October 9

Finish the network outcomes with the existing runbooks, installed tools and
working access paths. Custom transfer supervision, PVE probe envelopes and
additional synthetic security rehearsals are not prerequisites for this plan.
Do not execute a closed prototype by removing its admission check. Use a
versioned, bounded maintenance procedure with explicit start, stop, rollback
and live read-back instead. AAP remains the owner of routine Brocade jobs.

The interrupted owner-channel runtime was untested and incompatible with its
launcher/tests. Its source and the unfinished PVE transport were preserved in
private evidence. The runtime was restored byte-for-byte to the accepted phase
revision. No interrupted candidate is approved for execution.

| Order | Concrete work | Done when | Operator involvement |
| --- | --- | --- | --- |
| 1 — now | Recheck working switch SSH/serial access, PiKVM path, UDM local administration, versions and current configurations. Refresh encrypted rescue copies only if the saved baseline changed; retain the chosen historical point. Check that recovery files and independently recovered credentials are available locally. | Dated live reads identify both targets; current rescue material is available and verified; the run sheet names exact transfer, restore and rollback steps. | Only facts inaccessible through the existing connections. |
| 2 — switch exercise, 7.2 | Use installed TFTP tools for a bounded transfer service, one synthetic client read and cleanup check. Run the selected historical switch restore and return to the fresh rescue point through the working serial path. Keep this separate from network redesign. | Both restored running/startup configurations match their selected points; the audit account returns in the rescue state; PVE management and representative forwarding work; service and temporary rules/files are removed. The actual reboot exercises console access while the switch forwarding path is unavailable. | Physical help only if the established rescue path actually fails; timing already authorized. |
| 3 — separate UDM exercise, 7.2 | Verify local access and the exact native backup/restore scope, then exercise the selected native backup and return to the current baseline. | Native restore succeeds, the intended configuration/application scope returns, local management and household/lab connectivity work, and rescue/cleanup results are recorded. | Superseded October 16: operator authorized whenever ready; one full native restore completed. See current handoff and private restore receipts; do not repeat it speculatively. |
| 4 — 7.4 | Finish the existing small, fixed Brocade description job and its exact inverse; test the temporary writer lifecycle with the pinned execution environment. Avoid a general workflow engine. | Versioned audit/backup/change/verify jobs work on the live firmware, the description changes and returns exactly, and the temporary writer is removed. | Already authorized scope; no new infrastructure choice. |
| 5 — 7.5 | Discover the second NIC/port termination with existing controller, NIC and switch evidence. Prepare the minimal bond configuration and rollback; apply after rescue acceptance. | Both links have identified physical ends and carrier; management works with either member disconnected separately. | Cable identification or connection only if reads cannot establish it. No additional hardware purchase. |
| 6 — 7.6 | Apply the accepted VLAN/bridge/routing/firewall design in small steps, preserving management and testing each boundary immediately. | Live desired-state read-back and the actual permitted/denied path matrix pass; rollback remains usable. | Test-client access only where no existing client is available. |
| 7 — 7.7 | Resolve management DNS authority, configure DNS and trusted administration certificates, then VPN and effective external access checks. | Names resolve independently of R720 guests; endpoint identity/renewal works; intended VPN access succeeds and unauthorized/public access is denied. | DNS authority accepted on October 9; intended VPN client/source when this work is ready. |
| 8 — deliver | Reconcile inventory and OpenSpec against actual results; run checks once for the final change; commit, push, PR, merge and clean up owned branches/worktrees. | The entire Group 7 acceptance is verified on the merged revision. | No PR review required under standing merge authorization. |

### Device recovery scope for the fixed description exercise

The October 9 native switch restore now proves startup import, secondary boot,
original root/audit access and exact configuration recovery for the Brocade.
Task 7.4's first change touches only an unused port description, leaves startup
unchanged and returns the exact original running configuration. Its recovery
path is root SSH, PiKVM serial, unchanged startup boot and the tested native
switch restore. The separate UDM restore does not add recovery protection to
that isolated change and remains an independent Task 7.2 acceptance item.

Use the existing backup, live baseline, unused-port, source/image, serial control,
writer-access and durable intent gates for this exercise. Do not interpret this
scoped dependency as Task 7.2 completion or permission to begin VLAN, bridge,
routing, firewall or UDM changes before their own recovery acceptance. The first
writer help probe qualifies access to the two fixed commands; it makes no claim
of per-port authorization or least privilege. Failed or uncertain delivery keeps
pending state and stops writes; cleanup is a separately reconciled recovery step.

### Keep the work finite

- The next report must show a live fact or a completed acceptance test, not a
  new helper count. Finish the current row or name its concrete blocker.
- Use the established capture, encryption, serial and provider paths. Add code
  only for a demonstrated gap that blocks the next live operation. Prefer a
  small runbook or fixed Ansible job over another custom controller.
- Review a new disruptive command list once, against the current target and
  rollback. Repeat tests or reviews only when the relevant inputs changed or
  an actual failure justifies it.
- Preserve actual recovery and rollback gates. A successful file decryption
  does not close device restoration, and preparation does not close a task.
- Task 7.2 does not require a complete custom TFTP daemon/probe framework,
  full-range synthetic port coverage or a disconnected-laptop ceremony as
  separate engineering projects. Verify required offline files/material in a
  network-isolated local process; verify practical rescue during the bounded
  device exercise. The UDM exercise still needs its own usable recovery route.
- UniFi/UDM writes remain within 23:00–04:00 Eastern. Brocade and R720 work
  may proceed at any hour under the October 9 authorization, with their actual
  rescue and read-back gates intact. If a physical connection or unresolved
  operator decision blocks the step, report it rather than add scaffolding.

## Facts and decisions only the operator can supply

- ADR 0017 was accepted on October 9: UDM management DNS now, IdM service DNS later. Installed record precedence and forwarding still need verification.
  The decision resolves authority; it does not complete Task 7.7.
- For the separate UniFi/UDM exercise, confirm availability, affected household
  users, tolerated outage, current date/window and restore scope. The prior
  weekend authorization has expired. These timing questions do not block other
  independent M7 work.
- Establish UDM-independent rescue access where existing reads cannot prove it.
  The second bond cable is already correlated by module serial; no further
  operator cable identification is currently needed.
  The laptop need not move to the switch for the already proposed PiKVM route.
- Select the authorized remote-administration source networks/client for actual
  VPN and denied-path tests when those checks are ready to run.

Do not request another decision for already accepted SSH pins, maintenance
hours, personal profile, or configuration/key custody. Keep raw exports,
credentials, addresses tied to physical rescue and private run sheets outside
committed evidence.

## Delivery boundary

No task checkbox changes follow from this audit. Finish and verify the whole
Group 7 milestone before its commit/push/PR/merge ceremony. Preserve `.agents/`,
`.planning/` and private state. Group 5 remains planning-only; no workload backup,
receiver provisioning, remote restore or unique-data promotion is introduced.
Group 8 dependent services retain their independent-recovery prerequisites.

October 9 15:27:57–15:28:01 UTC: installed startup-config TFTP export grammar
verified through three fixed cancelled help queries, with complete unchanged
configuration baselines. See `brocade_export_help_readback_2026_10_09` in
inventory. This does not establish LAN transfer or restore acceptance.

October 9 18:38:30–18:38:33 UTC: a fresh dedicated `homelab_audit` read in the
pinned EE matched both complete running and startup configurations to the current
rescue point. The PiKVM fixed serial-owner check also passed and removed its
temporary source stage. See `brocade_outcome_preflight_2026_10_09_1838` in
inventory. The retained offline kit's 28 manifested files were rechecked;
its encrypted artifacts remain available, but it contains no staged passphrases
and does not establish independent offline credential recovery. No transfer,
network write, reboot or restore occurred. The installed-tool run sheet now
separates actual recovery outcomes from optional custom controller integration.

After goal resume, an independently downloaded personal Drive key validated
both selected Brocade startup points in a network-disabled process. Recovered
local encrypted Brocade console credentials passed strict SSH enable/version
read; PiKVM access passed with the laptop key file and its SSH agent disabled.
UDM local audit access works through its proper hostname. Owner restore access,
separate UDM rescue and actual exercise date/outage facts remain open. See
`network_recovery_material_readback_2026_10_09_1850` in inventory; no device
restore or forwarding interruption occurred.

October 10 current read-back supersedes the earlier Owner-access uncertainty:
personal Chrome reaches the authenticated native restore controls, including
Local source and Restore All Applications and Settings. The dialog was cancelled.
A direct LAN API read to `192.168.0.1:443`, using the controller hostname for
normal TLS verification without a DNS lookup, returned HTTP 200 and the exact
USB `.190` client identity. This proves local API access, not local Owner login
without cloud authentication or an independent physical rescue path. Actual
UniFi restore and its full forwarding acceptance remain open. See the dated
native-restore UI and direct-LAN read-back records in inventory.

October 9 second-link inspection correlated the host `nic5` module and switch
`1/2/6` by identical Mellanox DAC serial `MT1228VS06734`. The switch link is UP
at 40G, but untagged in VLAN 132; the existing primary management path is VLAN 1.
Stacking is disabled. The host NIC remains administratively down and unenslaved.
The next bond plan must explicitly align the second port's VLAN with the primary
before adding the member. No extra cable purchase or operator cable tracing is
needed for this correlation. Activation and each-member disconnect acceptance
remain open. See `pve_standby_endpoint_correlation_2026_10_09` in inventory.

## Native export retained — October 9, 2026

The actual switch exported a complete 1,427-byte native startup file with two
encoded account password fields and no display placeholders. Account definitions
and all noncredential configuration match the current rescue point. The CLI
returned a prompt without a full transfer acknowledgement; completion was
established from the complete receiver file and verified bytes, not that prompt.

The archive is encrypted with the independently recovered network-backup key
and retained in the existing personal owner-only Drive folder. Exact destination
ciphertext readback, decryption, manifest hash and configuration comparison pass.
The streamed connector download failed HTTP 403 and the configured `gdrive:`
alias references a missing wrapped remote; both failures are retained. Bounded
legacy raw connector download succeeded. No workstation config was changed.
Receiver service/filter/files were removed; local plaintext was removed after
verified encryption. See `brocade_native_export_custody_2026_10_09` in inventory.

The verified archive was subsequently decrypted with the independently retained
key, imported into startup configuration and booted. Original root/audit
password-only authentication passed before any repair; no repair was needed.
See the dated native restore acceptance record. Task 7.2 and Group 7 remain
incomplete: full forwarding and separate UniFi restoration still need acceptance.
The operator authorized UniFi, R720 and Brocade changes at any hour for this
weekend. Current backups, verified access and scoped read-back remain required.

## Traffic baseline for the next native restore

At 21:06:46 UTC on October 9, fixed reads from PVE (`192.168.0.188`, `vmbr0`)
passed ICMP and TCP connects to the gateway, PiKVM, Brocade and TrueNAS. PVE's
ICMP and TCP/443 probes to iDRAC failed. A workstation control reached iDRAC on
TCP/22, /80 and /443; PVE's neighbor entry was STALE and its primary link stayed
up. The cause of the source-specific difference is unresolved. No tool was
installed or configuration changed. See
`network_recovery_traffic_baseline_2026_10_09` in inventory.

The same source/target probes were repeated at 21:35:01 UTC after native restore.
Previously passing paths and exact routes remained available; the iDRAC
discrepancy remained unchanged.
A failed PVE-to-iDRAC probe is already part of the current baseline. These probes
do not establish guest/household traffic, endpoint identity, native credential
recovery or complete forwarding acceptance; those acceptance checks remain open.


## Guest traffic baseline after bond activation

At 23:47 UTC on October 9, strict-key SSH from the workstation to the discovered
Fedora VM100 address `192.168.0.114` ran read-only TCP/ICMP probes. Gateway,
PVE, TrueNAS, Brocade and PiKVM paths passed. iDRAC TCP443 timed out and ICMP
failed despite a reachable, directly connected ARP neighbor matching the
workstation's observed MAC. This corroborates the earlier PVE-source discrepancy;
it does not establish its cause. Initial guest-agent execution was permission
restricted and is retained as failed probe acquisition, not network denial.

An independent strict-SSH iDRAC read reports IP blocking enabled with a 60-second
penalty and IP range filtering disabled. It does not report an active source
block or explain the failed paths. No controller/guest policy was changed. See
`fedora_network_recovery_traffic_2026_10_09` and
`idrac_access_policy_readback_2026_10_09` in inventory. Guest traffic is stronger
recovery evidence than VM running status; complete forwarding and physical
failover acceptance still remain open.


## Focused iDRAC path and transport preparation

The October 9 23:52 UTC full switch read learns the gateway and dedicated iDRAC
MACs behind `1/3/1` in VLAN 1; running/startup still match the accepted saved
bond baseline. The 23:53 UTC PVE bond capture observes two TCP443 SYNs and two
ICMP requests to iDRAC's actual MAC, with no matching inbound packets and no
kernel capture drops. Timeout exit 124 is the intentional ten-second capture
limit. This narrows the evidence to requests leaving the host without observed
replies; it does not locate a downstream drop or prove receipt by iDRAC.
Strict iDRAC reads confirm Dedicated selection, MTU 1500 and VLAN tagging
disabled. See the three dated inventory records.

A focused other-vendor diagnosis recommended packet observation before any
policy change, then FDB/counter and iDRAC log checks. That advice was used for
the capture; its proposed Fedora capture was unavailable, so the installed PVE
tcpdump captured the host source instead. No configuration or login from the
failing sources changed. The unresolved path remains an acceptance gap.

The [Task 7.6 switch transport desired state](brocade/vlan-trunk.yaml) binds the
accepted saved baseline, both R720 members and the observed gateway direction.
It proposes only tagged L2 VLANs 10/20/30/40 on those paths while preserving
native VLAN 1 and legacy VLAN 132. VLAN 50 stays the local, unrouted host/NAS
path. Exact far-end/controller port, firmware command/inverse qualification,
current rescue capture, physical bond acceptance and live boundary tests remain
prerequisites; this preparation does not apply a trunk or close Task 7.6.

## October 10 qualification checkpoint

The native recovery point captured after the saved bond change passed actual
import, boot and original root/audit authentication, with exact full baseline
restored. See `brocade_post_bond_native_restore_acceptance_2026_10_10` in
inventory. The separate unsaved standby VLAN 10 addition/removal cycle passed
all six commands and exact final baseline; see
`brocade_standby_tagged_vlan_qualification_2026_10_10`. The full trunk writer
recognizes the recorded tag-add reply, with 108 writer/apply tests and a pinned
network-disabled real-response replay passing. Full trunk execution and traffic
acceptance remain open. These results replace the earlier outstanding current
native-point restore prerequisite; they do not close Task 7.6 or UniFi restore.


At 02:57 UTC, the single saved-startup switch reload recovered primary 10G.
The R720 uses `nic0`, both members are up (10G/40G), actual switch membership
is native VLAN 1 forwarding, and complete running/startup equals the tested
baseline. Original root/audit access and PVE-source gateway/PiKVM/switch/TrueNAS
reachability passed; host interfaces stayed unchanged. Durable read-back preceded
pending clear. See `brocade_primary_startup_reload_recovery_2026_10_10`.

No second reload is planned. The triggering fault remains unresolved. The next
Task 7.6 step is a bounded native-mode qualification on the inactive standby,
with primary and gateway left in their working native configuration. Its exact
leaf ordering, observed serializer/inverse and native membership must be qualified
before revising the full trunk sequence. Tag-only full execution remains closed.


The standby candidate now has a separate pure configuration/PVID observer and
fixed transport. Fresh cancelled help established the 40G interface prompt and
both forward/inverse help forms; native VLAN 1 and legacy VLAN 132 tables match
the restored baseline. A network-disabled pinned-image import and retained
baseline replay passed. Guarded step orchestration now passes its offline checks,
and the complete membership checker accepts the retained baseline tables.
The candidate still needs a source-bound live caller, actual VLAN 10/native-table
representation and live inverse qualification.
The first attempt created only an empty VLAN 10 before a timing stop; no tag or
native-mode leaf executed. Its complete captured tables corrected the empty-VLAN
parser. Explicit removal restored the full baseline at 03:34:57 UTC, with both
carriers, primary-active host state and source reachability verified before
durable completion and pending clearance. Initial rejected journal preparation
and the failed attempt remain retained. See
`brocade_standby_native_empty_vlan_reconciliation_2026_10_10` in inventory.
The next attempt needs a new source binding and fresh serial proof after wiring
is ready, with time reserved for repeated snapshots. No standby forwarding claim
is made; actual tagged/native membership and inverse remain unqualified.

The next source-bound attempt successfully tagged only inactive standby port
1/2/6, then stopped on its previously unqualified informational acknowledgement.
Complete read-back also established that VLAN 10 defaults to spanning tree Off.
Both exact response checks are corrected and pass 568 combined tests. Native
mode was never sent. Explicit tag removal briefly read standby carrier down;
the primary path stayed healthy, and a fresh complete read found standby back
at 40G. Its cause remains unverified.

Separate removal of the remaining empty VLAN restored the full running/startup
baseline at 04:12:51 UTC. Both carriers, primary-active host state, unchanged
interfaces and source reachability passed before durable completion and pending
clearance. See `brocade_standby_native_tagged_attempt_reconciliation_2026_10_10`
in inventory. No qualification retry or save occurred. Before another native
attempt, account for the observed carrier transition while preserving complete
read-back and failure handling. Tasks 7.5 and 7.6 remain open.

A read-only diagnostic completed at 04:23:51 UTC. The retained PVE kernel
window (04:05–04:10 UTC) records one standby `nic5` down/up pair lasting
2.109883 seconds and no primary `nic0` link event. The switch's 50-entry log
had already rotated past the incident. Port 1/2/6 currently reports 40G,
native VLAN 1, Forwarding, and zero input, CRC and output errors. Complete
running/startup configuration, VLAN membership, host interfaces and all four
source-reachability checks match the restored baseline. See
`brocade_standby_carrier_diagnostic_2026_10_10` in inventory for provenance.

The operator reports probably reseating all cables; the exact timing and
individual endpoints are not established. Neither that report nor this snapshot
explains the transient drop or satisfies controlled disconnect acceptance.
The initial diagnostic stopped on a capture-metadata interface bug; its raw
capture is preserved, and the corrected invocation passed a test exercising
the actual Console read/save interface. No configuration commands were sent.

The next check is repeated read-only host carrier counters and a full baseline
observation. A cross-vendor diagnosis recommended a bounded standby-only settle
only with supporting transition/counter evidence and strict primary checks.
No settling exception is implemented: the available historical evidence does
not establish the cause or exclude an intermittent physical fault. Native-mode
qualification, physical failover and tasks 7.5/7.6 remain open.

The next read-only check completed at 04:28:24 UTC: three samples ten seconds
apart show unchanged carrier counters and healthy 10G/40G links over 20.006
seconds. The full restored baseline and four source pings also passed. See
`brocade_standby_idle_counter_soak_2026_10_10` in inventory. This is a short
idle observation, not evidence excluding intermittent faults or explaining
the historical transition.

Preparation now adds carrier-counter tracking to every host observation and
a fixed three-second read-only hold after an exact acknowledged standby
membership/native leaf. The existing full healthy-link, configuration and
membership checks remain strict. A proposed checker permits at most one
completed standby down/up pair per acknowledged tag or untag leaf (indices 2
and 13), first observed immediately after that leaf. Native-mode leaves 5 and
10 require unchanged counters because their behavior has not been observed.
The checker retains each transition and rejects any primary
counter change, out-of-context transition, multiple pairs at one observation or
another pair for the same leaf. No failed link state passes. The
hold adds twelve seconds to the timing estimate. This preparation requires
tests, a fresh binding and
serial proof before execution; no new native qualification has run.

A wider retained PVE kernel window (03:00–04:30 UTC), captured at 04:32:38 UTC,
shows two distinct completed standby pairs: one at the prior tag operation and
one at its explicit untag cleanup. Both lasted about two seconds; no primary
link events appear in this window. This supersedes the initial global one-pair
proposal, which would reject the observed forward/inverse behavior. See
`brocade_standby_kernel_history_2026_10_10` in inventory. Per-leaf acceptance
is limited to the observed tag/untag operations; timing remains preparation
until the new caller is verified. Neither timing
correlation nor a successful short idle check establishes the cause.

Three read-only timings of the updated complete observer passed: 14.128,
15.264 and 15.232 seconds, including host counters and the fixed PiKVM SSH
route checks. Using the maximum plus 0.5 seconds per observation, 52 complete
observations, the existing 70-second reserve, twelve seconds of holds and
four seconds for eight added route checks estimates 905.723 seconds. The
original 900-second limit therefore remains non-admitting for this version.
Preparation revises the fixed execution cap to 960 seconds, leaving about
54 seconds of estimated margin. Initial serial proof age remains below 60
seconds and its held freshness window remains 1,200 seconds; the wrapper must
reserve the entire 960-second cap inside that window. Failure gates, command
scope and the absence of automatic retries remain unchanged. Fresh source
binding, deadline validation and serial proof are still required before any
new configuration attempt.

At 04:56:44 UTC on October 10, the next unsaved attempt stopped after
`dual-mode 1`: this firmware serializes that command as ` dual-mode`, while
the observer expected the numeric spelling. The retained brief also showed
the standby in `Listen`, so that snapshot did not satisfy native acceptance.
A separate read-only observation at 05:00 UTC captured the complete VLAN
tables and healthy host checks: standby `Forward` at 40G with PVID 1, VLAN 1
listing standby only under DualMode, VLAN 10 tagging only standby, and
unchanged VLAN 132 and startup. This establishes a native membership snapshot,
without proving standby packet traversal or the complete forward/inverse cycle.

A separately bound eight-command inverse completed at 05:10:20 UTC. Its
17 canonical intent/observed/completion records, full running/startup baseline,
both healthy host links and four source reachability checks were verified before
the exact owned pending record was cleared. No configuration was saved. Primary
carrier counters stayed unchanged; tag and untag each recorded one completed
standby pair, with cause unverified. See
`brocade_standby_native_snapshot_and_inverse_2026_10_10` in inventory.
The next qualification must recognize the observed serializer and establish a
bounded native forwarding-settle interval; neither the failed early `Listen`
snapshot nor the later healthy snapshot measures that interval. Tasks 7.5 and
7.6 remain open. The operator's report of probably reseating all cables is not
a controlled member-disconnect test.

The pure configuration observer now recognizes only the exact implicit
`dual-mode` serialization observed on this pinned firmware. Numeric, mixed,
duplicate and other-PVID variants remain rejected. Configuration recognition
does not relax the separate full membership, `Forward`, numeric PVID 1 or
healthy-host checks, and does not grant live admission.
The observer, membership and integrated cycle suite passes 352 tests after
updating the simulated serializer to the same captured spelling; focused
Python review, Ruff, scoped strict mypy, unique-key YAML parsing and strict
OpenSpec validation pass. These checks establish offline preparation only.

At 05:20:40 UTC on October 10, a new read-only capture verified the exact
running/startup baseline, unchanged host carrier counters, both links up and
all four source pings. Complete `show span vlan 1` output reports IEEE 802.1D,
root `1000f09fc2648248` through `1/3/1`, forward delay 15 seconds, max age
20 seconds, hello 2 seconds and topology-change count 2. Primary, standby
and gateway ports are all `FORWARDING`. See
`brocade_stp_baseline_2026_10_10` in inventory for dated provenance and raw hashes.
These are current baseline facts; the earlier native settling interval and
its cause remain unmeasured. A new bounded read-only settling check must
retain raw observations and finish with the existing strict whole-state gates
before another whole-cycle attempt can be accepted.

Three source-bound read-only timing probes finished at 05:32:29 UTC, with
complete healthy baseline observations taking 15.652, 14.216 and 15.150
seconds. The next candidate adds a 35-second read-only hold only after
acknowledged native leaf 5; the other three holds remain 3 seconds. This
uses the verified 15-second classic-STP timer and retains the unchanged
full Forward/PVID/membership/host checks afterward. The existing 52-observation
projection, jitter and reserves total 957.889 seconds against the 960-second
limit. No intermediate STP facts are inferred, and exact settling time remains
unmeasured. See `brocade_native35_timing_preparation_2026_10_10`; this is
preparation, with no qualification acceptance or configuration commands.

At 05:52:11 UTC on October 10, the newly bound standby-only native cycle
completed all 16 commands and restored the exact running/startup baseline.
The 35-second read-only hold after native leaf 5 was followed by strict
Forward/40G/PVID 1, full membership and healthy-host acceptance. Parent
verification matched all 33 canonical phase records to retained observations,
verified 32 interphase hash links and durable completion, and confirmed pending
clearance. An independent check verified 35 raw captures and their command/pager
boundaries. Primary carrier counters stayed unchanged; tag and untag each
recorded one completed standby counter pair, with cause unverified. No
configuration was saved. See `brocade_standby_native35_cycle_2026_10_10` in
inventory. This qualifies the scoped forward/inverse cycle; exact settling time,
standby packet traversal, controlled member disconnects, full trunks and routed
boundaries remain unverified. Tasks 7.5 and 7.6 remain unchecked.

Task 7.5 preparation at 06:06 UTC on October 10 adds a reviewed read-only
[physical-stage observer](../host/pve/bond/observe-failover.py), with
24 focused tests, Ruff, formatting, strict mypy and independent Python review
passing. Its actual strict-SSH baseline run passed exact configuration,
active-backup topology/address/route, 10G primary/40G standby, both VM status
reads and four source pings; separate workstation PVE/Fedora/TrueNAS/PiKVM
TCP checks passed. See `pve_physical_failover_observer_baseline_2026_10_10`
in inventory and the ordered physical acceptance procedure. No cable action
or configuration write occurred. Operator-confirmed one-member disconnects,
guest reachability through each remaining path and final recovery remain;
Task 7.5 stays unchecked.

At 06:32 UTC on October 10, existing strict SSH to Fedora verified its dynamic
`eth0` address `.114/24` and gateway `.1`. TCP and three-packet ICMP checks passed
to the gateway, PVE, TrueNAS, PiKVM and Brocade. iDRAC `.80:443` still failed from
Fedora (three ICMP probes received no replies), while a separate 06:33 UTC
workstation check connected to both iDRAC SSH and HTTPS. Cause remains unknown;
do not turn five passing paths into full forwarding acceptance. Earlier QEMU
agent route/ping execution was denied; guest permissions were left intact and
existing SSH supplied the actual probe results. See
`fedora_guest_forwarding_readback_2026_10_10` in inventory. Task 7.2's full
representative forwarding matrix and Task 7.5's controlled disconnects stay open.

Task 7.7's October 10 06:25 UTC public-only TrueNAS certificate query now proves
the selected `truenas_default` object matches the served leaf by DER SHA-256.
Normal TLS trust, historical fingerprint discrepancy, current VM attachment and
full administration acceptance remain unverified; the current UI shows a
deprecated-REST warning. See `truenas_public_certificate_identity_2026_10_10`.

A focused 06:38 UTC normal-TLS UniFi audit read validated UDM ports 8/11 and
US24P250 ports 1/12/24: all are up, enabled and report `forward: all`. UDM native
network settings and corresponding overrides match the existing Default network.
No isolation/ACL/filter/protection field is exposed on these selected rows;
missing fields do not prove effective hardware isolation disabled. Independently
reviewed retained Brocade running/startup configuration has no declared ACL,
protected/private VLAN, isolation or traffic-policy explanation. The iDRAC
source-specific failure remains open; inspect current target-side policy or
synchronized packet evidence before a change. See
`unifi_idrac_path_port_readback_2026_10_10` in inventory.

A subsequent October 10 strict-SSH iDRAC read confirms DHCP `.80/24`, gateway
`.1`, dedicated 1G/full-duplex link and disabled address-range filtering.
Failed-login blocking is enabled with three failures/60-second window and
60-second penalty; active blocking is unverified. Installed RACADM ping help
was read, and actual reverse probes received one reply each from the gateway
and workstation `.183`. Fedora `.114` and PVE `.188` probes returned an explicit
CLI error despite SSH exit zero; no packet counts or cause are inferred from
those errors. See `idrac_source_path_diagnostic_readback_2026_10_10`. Do not
disable filters or reset iDRAC to make acceptance pass. Further diagnosis needs
actual target/path packet evidence or effective policy inspection through an
established supported access path.

At 06:50 UTC on October 10, a bounded, non-promiscuous header-only capture
on active PVE `nic0` recorded all three Fedora ICMP requests addressed to
iDRAC's MAC and a subsequent fresh ARP request/reply pair. No ICMP reply
appeared in the 15-second capture; kernel drops were zero. Both processes
terminated, with the capture's expected timeout and the guest ping failure
recorded separately. See `pve_idrac_header_capture_2026_10_10` in inventory.
Bidirectional ARP now has current evidence; target IPv4 delivery and the
failure's cause remain unknown. Same-subnet frames do not establish routed
UDM firewall traversal. This is not controlled physical failover evidence.

The 06:57 UTC normal-TLS audit read inspected four unique network records and
64 unique policies. Default remains `192.168.0.1/24` in the Internal zone; its
only same-zone policy is the enabled predefined “Allow All Traffic” rule,
all protocols, IPv4/IPv6 and ANY-to-ANY. See
`unifi_idrac_same_zone_policy_readback_2026_10_10` in inventory. This verifies
declared controller policy, not effective hardware ACLs or the actual path
of same-subnet frames. No supported causal diagnosis or repair follows.

The next acceptance step is the documented controlled one-member cable test,
starting with standby, after operator availability and a fresh baseline/rescue
check. General reseating does not count as that test. UniFi administrator access
and actual restore outage/recovery scope remain pending operator facts; do not
repeat indirect probes or change filters to substitute for those prerequisites.
Group 7 remains open and no milestone commit is ready.

The 07:00 UTC all-interface header capture closes the preceding primary-only
observation gap. Three unique Fedora requests appeared at `tap100i0`, `bond0`
and `nic0` (also forwarded toward `tap200i0`); no ICMP replies or `nic5` records
appeared. A fresh iDRAC ARP reply returned through `nic0`/`bond0` to Fedora's
tap. Nineteen interface records were captured with zero kernel drops; these
include duplicates of the same packets. Both bounded processes terminated.
See `pve_idrac_all_interface_capture_2026_10_10` in inventory. The failure's
cause remains unknown; further useful localization requires target-side or
upstream packet evidence through established access, rather than more source
pings. No network configuration, task acceptance or failover claim changed.

Task 7.5's controlled standby-disconnected stage passed at 12:34 UTC on
October 10. Operator action and independent serial confirm `nic5` carrier down;
`nic0` remains active at 10G. Exact configuration, both running guests, host
source pings and workstation management/guest TCP pass. Separate Fedora pings
to gateway and TrueNAS each received 2/2 replies. See
`pve_physical_standby_disconnect_2026_10_10` in inventory. Standby reconnection,
primary disconnect/40G path and preferred-primary recovery are still required.
The initial cable attempt left both bond members up and is not accepted.

## Current DNS and WAN forwarding, October 10

At 17:13–17:14 UTC, the workstation and Fedora guest both received network
DNS answers with the local resolver cache disabled, through their configured
`192.168.0.1` resolver. Both made a credential-free HTTPS request to
`https://example.com/`, verified the public chain and hostname, and received
HTTP 200. Fedora used `eth0`/`.114`; the workstation used its direct UniFi
interface/`.183`. No configuration or package changed. See
`network_recovery_dns_wan_forwarding_2026_10_10` in inventory for receipt hashes.

This adds real current guest and workstation DNS/WAN samples to the accepted
switch recovery evidence. It is not a contemporaneous pre/post comparison or
proof of every household/application and allowed/denied path. Separate UDM
restoration and Task 7.2 remain open; the source-specific iDRAC exception is
unchanged and was not retested here.

### iDRAC configuration archive recovery — October 10

Authenticated inventory confirmed the PowerEdge R720 and service tag 9QYZF42.
The controller accepted one native Redfish XML configuration-export request
(job `JID_916906795325`). A subsequent GET resumed that same job and received
a 128,654-byte `SystemConfiguration` document. Its SHA-256 is
`5155b7657236d1f3e013cfd316f3acf96459b2b80ed1efcb968492da521a4426`.
The observed components include BIOS, iDRAC, Lifecycle Controller, system, event
filters and integrated NICs; no RAID component was observed in this export.

The export and its submission, polling and acceptance evidence were encrypted
with the existing network recovery key and uploaded to the owner-only recovery
folder in Google Drive. The independently downloaded 27,095-byte ciphertext
matched SHA-256
`3e31a52f223ed83f9fa7000401693f695b4f65ba52fb8a2b9c7c6d9cac6816f9`;
decryption with the independently recovered key reproduced the archive and
every recorded member hash. Private provenance is in the
`idrac-scp-export-20261010` run's `drive-recovery-receipt.json`.

This verifies recovery of the configuration archive. Controller import, boot
and functional restore acceptance remain unverified. TLS chain and hostname
checks used the observed controller certificate as a scoped trust anchor; the
initial identity uncertainty of that self-signed leaf remains open. Group 7
is incomplete. Deferred Group 5 workload backup and restore work is unchanged.

The temporary DHCP management address is disposable. Network acceptance
requires reachable management and verified host identity through the change,
then the planned management configuration; retaining the earlier random
address is not a gate.


October 11 standby acceptance: the bounded alternate-link test passed actual
uncached gateway DNS, gateway TCP 443 and verified TLS HTTPS 200. Captured packets
and counters tied the probes to nic5; the switch learned the Fedora MAC on
1/2/6 in VLAN 1. The selector restored nic0 and verified the read-back. See
`standby_active_traffic_acceptance_2026_10_11` in the observed inventory.
This proves handover with active guest traffic. It does not establish idle ingress
behavior or explain the preceding SSH timeout. The auxiliary finite ping recorded
118 transmitted and 116 received; it is not a separate passing acceptance test.
The switch inverse completed and read-back confirmed the exact saved baseline;
startup configuration was unchanged and no save occurred. See
`standby_switch_inverse_2026_10_11` in inventory. Complete trunk, routed boundaries
and Group 7 acceptance remain open. Keeping a particular DHCP management address is not a gate.

### PVE staging certificate configuration — October 11

Native staging account registration and Cloudflare plugin creation completed.
A strict-pinned SSH read at 00:52:41 UTC observed the requested account, domain
and plugin settings, with no custom certificate yet. The configure command's
post-check rejected an empty description inserted by the native node-config
parser. Pinned parser evidence confirmed that behavior; the helper now ignores
only that exact empty description in logical comparisons while retaining the
complete raw configuration/digest guard. Its 24 tests and Python review passed.

The original configure intent and receipts remain preserved. Issuance requires
explicit reconciliation with fresh host state and the corrected source binding;
the configure command must not be repeated. Staging issuance, production trust,
renewal and broader Task 7.7 acceptance remain unverified. See
`pve_acme_staging_configuration_2026_10_11` in inventory.

At 01:04:51 UTC the actual native staging order completed. The installed and
served leaf hashes match, its exact SAN is `pve01.lab.kcd.one`, and the key
matches. The issuer is Let's Encrypt staging; this proves issuance, not public
browser trust. Whole-state read-back preserved the network configuration and
cleared only the new operation's pending marker. Original configure evidence
remains intact. Renewal and encrypted staging-configuration archive recovery
precede cleanup. See `pve_acme_staging_issuance_2026_10_11` in inventory.

Forced staging renewal completed at 01:07:58 UTC with a changed leaf, exact SAN,
matching key and equal installed/served hashes. The subsequent authenticated
Cloudflare read at 01:09:15 UTC matched all 19 pre-issuance records, with zero
exclusions or changes and no remaining exact challenge record. Encrypted staging
configuration archive recovery and owned-object cleanup are still pending;
production trust and Task 7.7 remain open.

October 11 certificate configuration custody: an actual strict-SSH capture of
the renewed staging configuration was encrypted into 33,894 bytes. Local
recovery with the separately recovered network key verified all 56 regular
archive members, 19 required members, and the renewed certificate/key match.
A fresh personal Drive download matches the ciphertext SHA-256 exactly;
independent recovery verified every archived member and the certificate/key. This is configuration
archive custody, not a restored host or workload backup. Staging cleanup and
production trust remain open. See
`pve_acme_staging_configuration_custody_2026_10_11` in inventory.

October 11 native staging rollback: the owned custom certificate and key were
removed at 01:21:01 UTC. The restored generated certificate passed the
process-local cluster-CA check for `pve.localdomain` on the reachable management
socket. This verifies that DNS identity, not an IP SAN or public browser trust.
Restoration of the node configuration and staging plugin/account removal are
still in progress. See `pve_acme_staging_certificate_removal_2026_10_11`.

October 11 staging cleanup completed at 01:25:38 UTC. Actual sequential native
receipts verify original supported node configuration `{}`, custom certificate
and key absence, owned plugin removal and no active ACME account. The
historical account archive and original configure intent remain preserved.
The encrypted staging archive was independently recovered from personal Drive
before cleanup. This completes the staging exercise and rollback; production
certificate, renewal/alerts and wider Task 7.7 acceptance remain open. See
`pve_acme_staging_cleanup_2026_10_11` in inventory.

October 11 resident serial reads passed with the corrected SCREEN delayed-wrap
parser: all 11 fixed reads returned complete responses and exact EXEC, retained
the unchanged running/startup baseline, and completed logging cleanup with no
pending marker. This qualifies the reads. Nine phase observations took
23.673 seconds; the required 35-second native hold leaves only 1.327 seconds
under the existing 60-second cap before navigation and larger changed-state
responses. Live configuration timing remains unqualified. The next step is a
bounded observation schedule supported by the actual timing, followed by live
qualification; no configuration dispatch occurred. See
`brocade_resident_serial_qualification_2026_10_11` in inventory.

### Cleaned PVE configuration custody — October 11, 2026

After the staging rollback, a new encrypted configuration capture represents
the cleaned state: empty node configuration, no custom certificate/key or active
ACME account, and the exact retained deactivated staging account archive. Personal
Chrome uploaded the ciphertext to the existing restricted personal Drive folder
and downloaded it again. Recovery with the independently recovered key matched
all 54 regular members and 17 required members without exclusions at 01:36 UTC.
See `pve_acme_cleaned_configuration_custody_2026_10_11` in inventory. This
prepares production certificate setup; it proves configuration archive recovery,
not host restoration or production trust. Task 7.7 remains open.

### PVE production certificate — October 11, 2026

Native production registration, scoped DNS plugin setup, configuration and one
order completed with guarded read-back. An independent workstation handshake
verified `pve01.lab.kcd.one:8006` using the normal CA store and hostname check.
The exact single DNS SAN and installed/served leaf match; the certificate expires
January 9, 2027. See `pve_acme_production_issuance_2026_10_11` in inventory.
Production configuration archive recovery and actual delivered renewal-failure
and expiry alerts remain separate acceptance requirements. Task 7.7 stays open.


At 2026-10-11 01:57 UTC, the production configuration archive was recovered
from a fresh personal Google Drive download using the independently recovered
key. All 57 regular files matched the local capture, including the production
certificate/key, ACME account/plugin, and 19 required files. The receipt is
recorded as `pve_acme_production_configuration_custody_2026_10_11` in inventory.
This verifies configuration archive recovery; host and workload restore remain
unverified. Renewal warning/failure delivery acceptance remains open for 7.7.


At 2026-10-11 02:08 UTC, the installed PVE certificate monitor passed its real
healthy service run and its enabled timer read-back. Synthetic expiry-warning
and failed-native-renewal transitions exercised the installed dispatch path in
a matching service sandbox. Both exact event bodies arrived in the operator's
personal mailbox with passing DKIM, SPF and DMARC; the synthetic events did not
change real monitor state or initiate renewal. Inventory records installation
and actual mailbox receipts separately. Native PVE daily renewal remains the
issuer owner. These PVE checks do not complete the other endpoint, access, or
network acceptance requirements of task 7.7.

### TrueNAS configuration custody — October 11, 02:22 UTC

The native configuration export completed, and its encrypted archive was uploaded
through personal Chrome to the operator's Google Drive and downloaded through the
normal UI. The downloaded ciphertext matched exactly; verification with the
independently recovered envelope key compared the entire archive and both members
with the original export, without exclusions. Actual members are the SQLite
configuration database and encryption seed; requesting pool-key and root-key
export flags did not produce those additional members. Inventory records separate
Drive provenance and recovery receipts. This proves configuration custody, not a
controller restore or workload backup. NAS certificate configuration was unchanged;
trusted NAS identity and renewal acceptance remain open under Task 7.7.

### Native standby recovery and next trunk gate — October 11

The bounded serial exercise acknowledged eight standby forward commands, held
native mode for 35 seconds, and passed the completed-7 semantic observation.
An optional spanning-tree diagnostic failed on asynchronous pre-echo noise; its
original failure receipt is retained. Targeted inverse recovery acknowledged the
seven remaining commands and independently verified the original running/startup
baseline, including all 92 startup lines. A zero-input reconciliation then cleared
only the exact owned pending marker after durable restoration proof.

The narrow diagnostic-isolation correction passed 47 tests and review. It permits
rollback after this specific optional diagnostic failure only when command state
and the latest EXEC prompt remain known; it does not qualify the diagnostic or
relax core command, custody, deadline, or semantic checks. No new live cycle was
run for this correction.

The next full-trunk admission needs fresh guest and management traffic evidence
at the exact held standby state and a bounded workstation-to-PiKVM proof handoff.
Historical traffic evidence remains historical. Full-trunk, routing/firewall and
Task 7.6 acceptance remain open.

### Native NAS issuer preparation — October 11

The reviewed native dispatcher created the owned Cloudflare DNS authenticator
(ID 1) and CSR (ID 2, job 21387 SUCCESS). Actual public CSR verification passed:
valid signature, RSA4096, exact CN and sole SAN `nas01.lab.kcd.one`. The default
certificate remained selected. The per-event intent/job/completion ledger and
source binding are recorded in inventory. This checkpoint proves setup objects,
not issuance, served-certificate identity, renewal or trusted HTTPS. A staging
order is the next authorized step after renewed current-state preflight.

### Native NAS staging selection and rollback — October 11

Native job 21393 issued owned staging certificate 3, with exact management SAN
and verified CSR public-key association. Its selected-object and served-leaf
fingerprints matched. Rollback restored default certificate 1 and its original
served fingerprint. UI settings, services, VM configuration, pool health, alerts
and rescue access matched the fresh baseline. The existing REST API warning was
preserved; no new alarm was observed. This proves the staging selection/rollback
path, not public trust, production renewal or alert delivery. Cleanup of the
owned staging objects and native registration metadata remains in progress.

The disabled [routed network candidate](../tofu/unifi/routed-networks.md) now
prepares the ADR 0015 VLAN declarations. Offline schema validation passed; no
controller objects were created. Firewall policy, plan admission and actual
boundary tests remain required before enabling it.

### NAS staging cleanup accepted — October 11

Owned certificate 3, CSR 2 and DNS authenticator 1 are absent. The default
certificate and original served leaf are restored; services, VMs, pool health,
alerts and rescue access match the baseline. All 19 full Cloudflare objects are
unchanged with zero exclusions. The native configuration export retains staging
registration 1 with public status `valid`, zero attached certificates and no
active renewal dependency. This is documented retention through the supported
API, with no database edits or claimed account deactivation. The cleaned
configuration archive passed independent-key local recovery; a new Drive-copy
recovery has not been verified. Production issuance and trusted HTTPS remain
open under task 7.7.


October 11 full-trunk attempt: the guest proof never started because the wrapper
launch response omitted the runner starttime. The original deadline rejected a
late job. The same resident accepted the source-bound never-started result,
completed its inverse, and verified running/startup against the original `8ba`
baseline. Cleanup completed, pending state was absent and the resident exited.
See `brocade_full_trunk_rejected_restoration_2026_10_11` in inventory. This is
restoration evidence; full-trunk qualification remains open. A separate wrapper
identity correction passed 16 focused tests and review; no repeat was launched
at this checkpoint.


October 11 TrueNAS production selection passed: native job 21475 succeeded,
certificate 5 served DER `450d8006…`, and an actual workstation HTTPS handshake
verified normal system trust, `nas01.lab.kcd.one` and peer `192.168.0.186`.
UI/services, VMs/pool/alerts and held rescue remained unchanged; the caller
exited 0. See `truenas_native_production_selection_2026_10_11` in inventory.
Production renewal, failure-notification delivery and current production
configuration Drive recovery remain open; this does not close task 7.7.


The production TrueNAS configuration was subsequently exported by native job
21492 and encrypted before transfer. An actual personal Chrome Drive upload and
normal download matched all 62,589 ciphertext bytes; independent-key recovery
matched both native archive members. See
`truenas_production_configuration_drive_recovery_2026_10_11` in inventory.
This closes the current configuration-copy gap above. Controller restoration
and workload recovery were not exercised.


The corrected full-trunk attempt started its single guest proof within the
original deadline. Full qualification rejected because its switch collector
inherited system Python without Paramiko. The guest selector restored the
primary link. All switch inverse commands were acknowledged, but PoE diagnostic
output interrupted a final read command. A separate strict read-only
reconciliation then verified the complete original running/startup baseline,
closed logging and cleared the exact owned pending marker without replaying
configuration. See `brocade_corrected_trunk_attempt_restoration_2026_10_11` in
inventory. Full-trunk qualification remains open. The next correction binds the
existing pinned collector interpreter and checks its imports before launch;
it does not infer a network failure from the missing dependency.


The subsequent split-row correction completed the initial strict reads and ran
its sole guest proof. Fedora gateway, DNS and HTTPS checks passed and its MAC
was learned on standby port `1/2/6`, but selector acceptance rejected evidence
outside the active capture window. The same resident restored the original
running baseline and unchanged startup, completed cleanup and cleared its
owned pending marker. Independent postflight verified the primary link, USB
management, both running VMs and normal PVE/NAS TLS. See
`brocade_split_row_trunk_attempt_2026_10_11` in inventory. Full-trunk
qualification remains open. Subsequent source inspection found that the
collector starts after selection but floors both observation clocks to whole
seconds while the selector uses microsecond boundaries. The next correction
preserves microseconds in both producers and retains the timed acceptance
checks. The rejected run did not retain exact selector boundaries, so it does
not exclude clock skew.


### Timestamp-corrected trunk attempt, 2026-10-11

The corrected collector passed the timed standby selection and the parent
accepted its guest proof. The cycle then reached the primary native-VLAN block
and stopped because Brocade port 1/2/2 was down. All 152 runtime artifacts were
hash-checked. Its final receipt reports configuration restoration false,
logging cleanup complete, and the recovery marker retained. VLAN 10 tagging
and native VLAN 1 remain temporarily configured on 1/2/2 and 1/2/6; the gateway
and VLANs 20/30/40 were not changed. Full-trunk acceptance remains open.

Independent strict PVE read-back at 04:56:05 UTC confirms the primary down,
40G standby active, USB management default route, unchanged host interfaces,
and both VMs running. See `brocade_timestamp_trunk_attempt_2026_10_11` in the
inventory. Exact configuration reconciliation must finish before another
trunk attempt. A failed carrier test cannot establish restoration; restoring
task-owned configuration does not require claiming that carrier recovered.
The operator permits management addresses to change; working access and
consistent references remain the requirements.


### Baseline reconciliation completed, 2026-10-11

The inverse operations removed the temporary VLAN configuration. A separate
read-only run verified the complete original running baseline, unchanged startup,
all VLAN tables and port settings, then cleared the original pending marker.
It sent zero configuration commands. Independent postflight at 05:17:57 UTC
confirmed the 40G standby active, USB default route, unchanged PVE interfaces,
both VMs running, and normal CA/name verification for PVE and TrueNAS.
See `brocade_baseline_reconciliation_2026_10_11` in the inventory. The primary
10G carrier remains down; its cause and full-trunk acceptance remain open.
The failed attempt above remains historical evidence, not the current VLAN state.


### Current state recovery and console correction, 2026-10-11

The latest targeted switch recovery completed two console-mode exits and eleven
inverse commands. Its complete running/startup configuration and all six VLAN
tables match the baseline; logging is closed and the pending marker is reported
cleared. Independent inspection of the retained capture confirms restoration.
See `brocade_state9_targeted_restoration_2026_10_11` in the network inventory.
This supersedes the preceding temporary state9 observation and does not prove
full-trunk traffic or persistence acceptance.

The mode-aware console parser now preserves complete asynchronous PoE rows at
configuration prompts. The exact captured truncation is reproduced in a public
regression, alongside actual command-path tests across all forward/inverse
steps. The focused suite passed 522 tests and independent Python review. A new
source-bound full-trunk packet passed 122 offline checks, including rejection of
an existing timestamp-valid adapter cache; fresh transport and no-input serial
ownership checks passed. The subsequent live attempt passed its held-7 guest
traffic test but rejected qualification binding because the packet validator
retained the previous resident hash. It acknowledged eight forward and eight
inverse commands; independent retained-evidence checks confirm baseline
restoration and logging cleanup. A subsequent read-only audit verified the full
baseline again. The zero-serial closure accepted current host and console custody,
retained a durable restoration receipt, and cleared the exact pending marker.
The accepted receipt was downloaded and its hash verified. See
`brocade_mode_aware_trunk_binding_rejection_2026_10_11` and
`brocade_binding_failure_restoration_closure_2026_10_11` in inventory.
The validator correction is prepared; full-trunk qualification remains open.

Current encrypted UniFi state serial38 was downloaded from personal Drive and
recovered using the separately downloaded key. All 36 untainted instances match
the complete canonical reference; wrong-key rejection and temporary key removal
passed. The reference phase used keyring material, while the recovery phase did
not. See `unifi_serial38_independent_drive_recovery_2026_10_11` in inventory.
This proves network-state artifact recovery, not workstation-loss or workload
recovery. Firewall ordering, traffic acceptance and remaining Group 7 gates
remain open.


## Full-trunk traffic passed; inverse observation expired — October 11, 2026

The new validator-bound attempt passed both held-7 and full-35 guest traffic
checks. ROOT verified all 449 embedded artifact hashes. The serial evidence
contains 41 forward acknowledgements and 11 inverse acknowledgements, ending at
inverse state 10. A repeated gateway-settle observation reached its existing
cutoff during paged interface output. No later configuration input was captured.
See `brocade_full35_qualification_inverse_observation_expiry_2026_10_11` in
[inventory/network.yaml](../inventory/network.yaml) for receipt and proof hashes.

The terminal reports cleanup complete but restoration false and pending retained.
The earlier successful restoration closure belongs to the preceding operation;
it does not establish restoration after this attempt. Fresh switch, serial-owner
and host observations must establish current state before targeted recovery.
Full qualification, persistence and Task 7.6 remain open. The management address
may change; acceptance requires reachable management and reconciled references.


The subsequent strict SSH inspection passed after correcting the EE dependency
path. Independent classification proves exact inverse state 10, unchanged startup,
complete six-VLAN membership and healthy recovery operational state. A validated
host sample confirms reachable USB management, active 40G standby and both VMs
running. These are current-state observations, not new guest traffic or restoration
proof. See `brocade_inverse_state10_complete_readback_2026_10_11` in inventory.
The next operation must cancel the retained pager, qualify the fresh EXEC prompt,
and execute only the remaining 18 inverse commands before verifying restoration.

Management-address acceptance follows the operator’s October 11 clarification:
no particular DHCP address is required. A replacement address must identify the
verified PVE host, provide reachable management through the intended interface
and route, and be reflected in client references. Checks for guest operation,
bond membership and unexpected carrier transitions still apply. The targeted
recovery preparation removes historical address, gateway and interfaces-file
equality checks; its live restoration acceptance remains unverified. The
persistence preparation still inherits address equality from the observer and
requires a scoped correction and qualification before it supports this policy.


## Targeted inverse restoration verified — October 11, 2026

The once-only recovery executed and acknowledged exactly the remaining inverse
indices 11–28. Independent classification of the downloaded remote events
verified baseline running/startup configuration, all six VLAN memberships and
recovery operational state. The actual durable accepted-before-clear receipt
was downloaded and hash-checked; a separate strict SSH read verified the pending
marker absent. A separate post-terminal PVE sample verified reachable USB
management, active 40G standby and both guests running. Logging cleanup passed;
no forward replay or startup save occurred. See
`brocade_validator_binding_targeted_inverse_restoration_2026_10_11` in inventory.

This closes recovery of the interrupted attempt. It supplies no new guest
traffic proof or persistent trunk acceptance. Task 7.6 remains open. The next
implementation work is integrating and qualifying the prepared persistence
service, including the disposable-address observer correction and live transport.

A subsequent independent strict SSH switch audit and separate PVE sample also
verified the restored baseline, all six VLAN tables, recovery operational state
and both guests running. This inspection sent no serial or configuration input.
The evidence and independent acceptance hashes are recorded with the recovery
observation above.
