# OpenSpec evidence log

This file preserves dated evidence narratives moved from `tasks.md`. It is chronological context, not a task-status authority. Current task state and acceptance criteria remain in [tasks.md](tasks.md); dated observations and receipt identifiers remain indexed in [inventory/network.yaml](../../../inventory/network.yaml) and [network/group-7-readiness.md](../../../network/group-7-readiness.md). When statements conflict, use the latest source-bound receipt and update the concise task status rather than inferring acceptance from chronology.

## Group 7 dated evidence

  October 9 recovery preparation obtained a privately retained mirrored baseline FastIron manual with edition/hash provenance, refreshed PiKVM host and namespace guards, and separated the historical restore target from the current rescue backup. The corrected isolated transfer rehearsal passed 31 pinned offline tests and both reviews, but its actual 07:56 UTC attempt failed with an undiagnosed generic rejection. Independent after-reads found no candidate processes/directories, host TFTP listener or firewall rules; owned staging/controller were cleaned. The diagnostic retry identified a daemon-verification parser exception, and the narrow correction passed 36 pinned tests and both reviews. At 08:11 UTC the actual isolated rehearsal passed complete synthetic reads, source filtering, application rejections and cleanup; separate leftover verification passed. See `brocade_pikvm_recovery_preparation_2026_10_09`, both failed attempt records and `brocade_transfer_rehearsal_acceptance_2026_10_09` in inventory. This closes installed-host preparation only; actual switch transfer, independent path, offline kit and device restore remain unverified. Task 7.2 stays unchecked.

  At 11:06 UTC on October 9 the reviewed fixed restore-help inspector requested three EXEC queries without executing a copy, cancelled each to an empty prompt, and verified six full baseline reads with unchanged running/startup. Installed help confirms TFTP, startup-config and IPv4/IPv6 server-address arguments. Twelve offline tests and independent reviews passed. The initial stdin-unattached launch failed before authentication and is retained separately. See `brocade_restore_help_readback_2026_10_09` in inventory and the [recovery plan](../../../network/config-backup-preflight/maintenance-recovery-plan.md). A second 11:16 UTC four-query read verified the ASCII filename argument for fixed server `192.168.0.250`, cancelled every query and again matched six full baseline reads. Twelve focused pinned tests and independent Python review passed for that extension; see `brocade_filename_help_readback_2026_10_09`. At 11:22 UTC the unchanged dedicated-audit collector refreshed VE 1 Up, uplink 1/3/1 Up/Forward at 10G/PVID 1 and mgmt1 Down; complete running/startup still match the recovery baseline. See `brocade_recovery_path_readback_2026_10_09`; this is not transfer or outage-independence proof. The recovery plan now separates a conditional VE 1 address-only preview from unverified VLAN/port/path recovery and exact VE inverse behavior. At 11:29 UTC a reviewed fixed VE 1 inspector confirmed the installed address and exact dotted-mask inverse help, cancelling six queries and returning to EXEC before complete unchanged baseline reads. Twenty-one combined offline tests passed; see `brocade_address_help_readback_2026_10_09`. The [Brocade run sheet](../../../network/config-backup-preflight/brocade-recovery-run-sheet.md) now binds historical/current artifacts and all five phase-specific running/startup comparisons. Independent review and retained ciphertext checks passed. The fixed phase-specific snapshot verifier now prepares all five dated pairs and audit/root identities; eleven pinned offline tests, Ruff, default mypy and independent Python review passed. Its 11:52 UTC dedicated-audit preflight matched complete current running/startup with seven private captures; see `brocade_phase_preflight_readback_2026_10_09` in inventory. Historical phases, owning-pending integration, complete serial capture, the real LAN transfer procedure, offline kit and path exclusion remain unprepared or unverified. A matching pair does not prove an import or boot. At 12:02 UTC a reviewed strict-SSH settings-only query duplicated the existing PiKVM SCREEN descriptor and observed 9600/8N1, hardware flow control off, IXON on and IXOFF off with unchanged process start time. Nine pinned offline tests and static checks passed; see `pikvm_serial_settings_readback_2026_10_09`. No terminal input or setting changed. Privileged control, complete serial capture, flow behavior and outage independence remain unverified. At 12:17 UTC a reviewed SCREEN hardcopy-only inspector retained the display and 100-line history without terminal input or attachment, then cleaned its temporary files. Nine pinned tests and static checks passed; see `pikvm_screen_hardcopy_readback_2026_10_09`. The snapshot repeats the documented PoE reset noise and has no identifiable final prompt; it is not a complete stream or fresh liveness proof. Existing detached logging destination/state still needs observation and preservation before full capture. Actual address/inverse execution, reload behavior, transfer, independent rescue and device restore remain open; Task 7.2 remains unchecked.

  The [PiKVM LAN transfer-host candidate](../../../network/config-backup-preflight/pikvm-lan-transfer-plan.md) now specifies scoped staging, source filtering, owned daemon/table lifecycle, interruption receipts and exact cleanup. Its dated evidence is separated from execution-time preflight. No LAN server was deployed; installed lifecycle acceptance, a harmless switch-originated read, real denied-source tests and owning-controller integration remain open.

  An owned synthetic upstream SCREEN 5.0.2 rehearsal read a nondefault logfile setting through a blank virtual display, detached normally, preserved the child and geometry, and confirmed the setting on reattachment. The failed first attempt remains separate, with cause unproven. This does not attest the installed PiKVM custom build, admit existing-session attachment or prove physical serial control. See the [rehearsal](../../../network/config-backup-preflight/rehearse-screen-logfile.py); live logging-state preservation and Task 7.2 acceptance remain open.

  Subsequent source review establishes that the displayed logfile getter clips and filters bytes; it cannot prove the exact unknown prior template. The installed PiKVM binary is stripped with no usable named symbol. Preparation now selects deliberate private logging-destination adoption after verified logging OFF, without display attachment or a guessed prior-value reset. This is a planned scoped template change; no live logging change or full-stream acceptance has occurred. The [detached capture helper](../../../network/config-backup-preflight/pikvm-screen-capture.py) now prepares a fixed ten-second interval, explicit log-on/off read-back, owned-file custody, a detached deadline and an unresolved-capture interlock. Nineteen host and nineteen pinned network-disabled tests, Ruff, default mypy and independent Python review passed at the frozen revision; the owned synthetic fixture captured all 256 byte values with known timestamp settings and verified logging OFF. Synthetic fixture verification is separate from the installed PiKVM build. Deployment and fresh checks subsequently passed at 13:48 UTC through the reviewed fixed invoking controller (fourteen host and fourteen pinned tests plus static checks and independent Python review). Its ten-second installed-host capture retained 256 bytes and verified logging ON→OFF, unchanged owner/settings, logfile descriptor closure, runner termination, cleared pending state and source cleanup. A separate 13:49 UTC check again observed logging OFF. The adopted destination and private runtime/log are intentionally retained; no prior-template reset is claimed. See `pikvm_detached_capture_readback_2026_10_09`. No clean privileged prompt, complete command response, raw-UART fidelity, independence or restore is verified; Task 7.2 remains unchecked.

  At 14:09 UTC on October 9 a reviewed single Ctrl+C probe through the existing SCREEN owner retained 271 bytes beginning with caret-C and `headwater#`, immediately interleaved with PoE output. Twenty-four helper and fifteen controller tests passed in both host and pinned environments, with independent Python review and static checks. Logging OFF, unchanged owner/settings/descriptors, runner termination, pending clearance and source cleanup passed; a separate 14:11 UTC check confirmed logging OFF. The strict classifier reports unknown for the interleaved prompt. See `pikvm_prompt_probe_readback_2026_10_09`; clean final prompt, complete fixed-command capture, independent path and device restores remain open. No Enter, command, credential or restore was sent. Task 7.2 stays unchecked.

  A subsequent 14:25 UTC fixed serial `show version` attempt qualified the privileged cancellation response and advanced one pager but failed complete capture after its 40-second deadline. Twenty-eight helper and sixteen controller tests and independent review had passed. The retained 2,165-byte log exposes logger gaps from 255 OFF/ON checkpoints, not a proven UART fault. Logging OFF and unchanged owner/settings/descriptors passed; the separate 14:29 UTC check confirmed OFF. See `pikvm_show_version_failed_readback_2026_10_09`. Keep the logger uninterrupted in the corrective revision; full serial response, path independence and restores remain unverified. Task 7.2 remains unchecked.

  The 14:49 UTC continuous-logging retry retained 1,552 bytes with expected firmware/model, complete pager erasure and final prompt, with sixteen prefix observations and only final-cleanup OFF. Its original receipt remains failed because the exact footer parser rejected leading horizontal whitespace. A narrow correction accepts the retained bytes offline; this is not live acceptance of the corrected invocation. The separate synthetic continuous-writer fixture retained 20,480 bytes while its deliberate OFF control lost 2,816 bytes. See `pikvm_show_version_continuous_readback_2026_10_09`; fresh corrected invocation, complete configuration capture, independent path and device restores remain open. Task 7.2 stays unchecked.
  The fresh 14:56 UTC fixed serial version invocation passed with the final reviewed parser: complete 1,552-byte response, uninterrupted logging, one pager, privileged prompt and verified cleanup. A separate check confirmed logging OFF. See `pikvm_show_version_accepted_readback_2026_10_09`. This qualifies the fixed read, not full configuration capture or outage rescue; Task 7.2 remains unchecked.
  At 15:10 UTC the reviewed fixed serial configuration collector accepted complete running/startup responses with four pagers each, uninterrupted logging and verified cleanup. Both normalized 1,363-byte configurations equal the saved current rescue baseline; separate raw-segment canonical rederivation passed. Thirty-six helper and seventeen controller tests passed on both host and pinned environments, with static checks and independent Python review. See `pikvm_configuration_capture_readback_2026_10_09`. This closes these fixed-response capture checks only; LAN transfer, independent rescue, offline kit and device restores remain open. Task 7.2 stays unchecked.

  On October 9 at 15:27:57–15:28:01 UTC, the fixed cancelled export-help queries verified installed startup-config TFTP server-address and filename branches. Complete before/after running/startup baselines remained equal to the current rescue hash. Host and pinned offline suites each passed 16 tests, with independent Python review. See `brocade_export_help_readback_2026_10_09` in inventory. No transfer or restore ran; Task 7.2 remains open.

  The separate LAN runtime and fixed check-only launcher passed 35 and 13 host/pinned offline tests respectively, plus independent Python/security review. At 15:46 UTC on October 9, the actual PiKVM read-only host preflight retained a complete hash-bound observation and passed fixed address/direct route, installed capability/account and free specified UDP-port checks. Temporary source-stage cleanup passed. See `pikvm_lan_preflight_readback_2026_10_09` in inventory. Serving remains closed pending owning recovery-controller integration; installed mount/orphan handling, real LAN tests and restores remain unverified.

  At 16:05 UTC on October 9, the fixed owning recovery controller completed
  read-only preflight under one canonical ledger lock through session closure
  and private receipt creation. Both current configuration hashes matched;
  seven raw captures and eight source bindings were independently verified.
  Ten host/pinned offline tests and independent Python/security reviews passed.
  See `brocade_owning_preflight_readback_2026_10_09` in inventory. Qualification
  and restore modes remain closed; this does not admit serving or writes or
  complete Task 7.2.

  At 16:53 UTC, a historical-only PAX timestamp compatibility fix passed local validation of both existing Brocade encrypted points under the network-disabled pinned image. Exactly two startup-only files matched their expected 1,313-byte historical and 1,363-byte rescue hashes; transient cleanup passed and both plaintext files were removed after independent read-back. Thirty-four tests passed each on host, pinned environment and the copied six-source kit closure, with static checks and independent Python/security reviews. See [offline kit preparation](../../../network/config-backup-preflight/offline-kit-preparation.md) and `offline_network_kit_staging_readback_2026_10_09` in `inventory/network.yaml`. The check used the existing workstation keyring, with no independent key recovery, laptop disconnect, serving, device transfer or restore. Task 7.2 remains unchecked.

  The October 9 guardian revision passed 59 runtime and 13 invocation tests on both host and exact network-disabled pinned image; the host skipped one root-only test, while the pinned root run exercised real credential drop with no skips. Independent Python/security reviews and static gates passed after correcting the pre-fork deadline and startup-loss checks. Real synthetic processes verify owned-child lifetime and reaping after supervisor loss; unproven exit blocks dependent cleanup. See `pikvm_lan_guardian_runtime_preparation_2026_10_09` and [the LAN plan](../../../network/config-backup-preflight/pikvm-lan-transfer-plan.md). Installed PiKVM lifecycle, actual LAN qualification, recovery-controller integration and device restores remain unverified. Task 7.2 stays unchecked.

  The October 9 fixed qualification client passed 15 host and 15 network-disabled pinned-image tests, static gates and independent Python/security reviews. Source copies and terminal log hashes were verified. See `pikvm_lan_qualification_client_preparation_2026_10_09` and [the qualification plan](../../../network/config-backup-preflight/lan-qualification-plan.md). Authenticated memory-source transport, runtime phase profiles and controller admission remain unimplemented; actual LAN qualification and device restores remain unverified. Task 7.2 stays unchecked.

  Later October 9 preparation integrated canonical qualification/historical/rescue profiles through route, payload, staging, firewall, pending ownership and receipts; the launcher compiles retained verified bytes and connected UDP sockets are checked for conflicts. Seventy-seven host tests (one root-only skip) and 77 pinned-root tests passed. The authenticated memory-source loader passed 24 host and 24 pinned tests, static/Python 3.13 grammar checks and independent Python/security review. See `pikvm_lan_phase_runtime_preparation_2026_10_09`, `pikvm_lan_client_envelope_preparation_2026_10_09` and [qualification plan](../../../network/config-backup-preflight/lan-qualification-plan.md). Remote dispatch, owner ready/completion and admission, installed LAN acceptance and device restores remain open. Task 7.2 stays unchecked.

  On 2026-10-10, the current post-bond native point (1,405 bytes, `caf6bba7...0ca9`) passed actual startup import, secondary boot and original password-only root/audit checks without repair. Full saved/running configuration matched `8ba673bd...2cd` before and after reboot; same-source PVE traffic matched its baseline, including the existing iDRAC failure. Owned transfer service, firewall, mount and plaintext were removed and the lease released. See `brocade_post_bond_native_restore_acceptance_2026_10_10` in `inventory/network.yaml` and the recovery run sheet. Separate UDM recovery, full forwarding and certificate uncertainty remain open; this task stays unchecked.
- [x] 7.3 Select and test a compatible UniFi provider in a separate locked state; import existing objects and obtain a no-change plan. The 2026-10-06 [provider preflight](../../../network/unifi/provider-compatibility.md) installed signed community 0.59.0 and Integration API 0.3.1 candidates in separate disposable roots; both passed OpenTofu 1.13.0 validation and schema discovery. The reproducible script verifies relevant resource names without controller configuration or managed state. A later scoped community-provider Default-network data read passed without managed resources or persistent state. The disposable state fixture also passed encrypted state/plan, wrong-key rejection, concurrent local lock contention/release, and local-copy recovery with a restored no-change plan. A subsequent encrypted disposable Default-resource import plan passed with one planned import and no-op resource actions after canonical DHCP duration reconciliation; no persistent import, state, or apply occurred. See [the import fidelity record](../../../network/unifi/provider-field-fidelity.md#disposable-default-import-plan). The WLAN import/read probe preserved null unmanaged password fields but still proposed an update with deprecated bandsteering_mode unknown; no-change acceptance remains unresolved and no update was applied. An isolated standard-plan-modifier patch then passed red-green regression/deprecation tests and WLAN/Default import-only plans with no updates; no production override was installed. The operator subsequently accepted maintaining the pinned patch; ADR 0016 and the project-scoped distribution workflow record that choice. The pinned `0.59.0+homelab.1` filesystem-mirror distribution passed focused tests, checksum locking, schema loading and tampered-package rejection; two fresh builds produced the same binary hash. The dedicated `tofu/unifi` root now pins that package/checksum lock and a distinct encrypted backend/alias; disposable backend-disabled initialization and validation passed. No persistent state or managed resources were created. A dedicated UniFi state key was subsequently stored/read back in GNOME Keyring and its owner-only personal Drive recovery copy was downloaded and byte-compared; temporary plaintext copies were removed. See `unifi_state_key_custody_2026_10_07` in inventory. The real encrypted empty backend now exists (zero resources/outputs), and wrong-key rejection passed. Its actual Drive ciphertext/key download was restored in an isolated backend with matching bytes, decryption without keyring, wrong-key rejection and no-change plan. Corrected actual-backend locking passed acquisition/contention/release and a subsequent no-change plan; the earlier console test used the default working-directory state override. Those recovery results cover empty state only. Subsequently, the exact reviewed encrypted Default import plan was applied to the real backend: one import, zero additions, changes or deletions. The subsequent encrypted plan passed the no-change gate and retained scoped controller fields matched before/after. State now contains one resource and no outputs. Fresh Drive ciphertext/key recovery then passed for that resource in an isolated backend, including wrong-key rejection, byte preservation and a gated normal-TLS no-change plan. Local configuration/package/baseline and the audit credential were reused; this is not complete workstation-loss recovery. The initial failed same-name backend attempt remains recorded. Fresh full collection reads then confirmed four networks (one corporate Default, two WAN, one remote-user-VPN), one WLAN, six default zones and 64 predefined policies. The existing WLAN was subsequently imported from its exact reviewed saved plan with zero mutations, null unmanaged passphrase attributes, unchanged retained controller fields and a two-resource whole-root no-change plan. WAN/VPN purposes are outside the network resource validator/list and remain preserved; default zones/predefined policies remain controller baselines per ADR 0016. The [baseline recovery helper](../../../network/unifi/recovery-inputs/README.md) also reconstructed both private baselines from actual state in memory, matching the retained inputs after set normalization without controller calls or state changes. This local preparation does not prove off-host recovery. A portable frozen configuration/provider package passed local isolated loading and independent review, followed by encrypted owner-only Drive custody. Earlier download/bootstrap failures remain historical evidence. At 20:24 UTC on 2026-10-07, the current Drive ciphertext and freshly downloaded dedicated Drive key restored the exact two-resource serial-3 state in an isolated absolute-path backend without an encryption-key keyring lookup. Baselines were reconstructed solely from recovered state; wrong-key rejection, normal-TLS read-only planning and the strict whole-root no-change gate passed. All 22 ciphertext checkpoints matched and the actual backend/source remained unchanged. See `unifi_two_resource_drive_recovery_2026_10_07` in inventory. At 20:25 UTC, actual Drive package/network-key downloads also passed exact decryption, all 11 member hashes, relocated checksum-locked provider loading and exact-root validation; see `unifi_portable_package_drive_recovery_2026_10_07`. Temporary downloaded plaintext keys were removed. Independent acceptance passed for Task 7.3 only: selected-object scope/exclusions, provider, separate locked encrypted backend, dedicated custody, persistent imports, no-change and current-state recovery are verified. The state test reused local HCL/runtime/mirror and the audit credential; the package test required local OpenTofu. These are not full workstation-loss or device-restore tests. Other Group 7 gates and controller changes remain separate. Follow [the adoption plan](../../../network/unifi/adoption-plan.md) before controller changes.
- [x] 7.4 Validate the pinned Brocade execution environment and audit/backup workflow without switch writes; prepare reviewed apply/verify/rollback jobs. A 2026-10-06 isolated plugin-discovery preflight loaded `community.network` 5.1.0 with `ansible.netcommon` 8.6.2 and `ansible.utils` 6.1.0 under Ansible Core 2.21.4, with an ICX deprecation warning. A subsequent [isolated image build](../../../ansible/execution-environments/brocade/README.md) with Python 3.14.7, Core 2.21.4, Runner 2.4.3, and Paramiko 5.0.0 passed offline checks for all 18 Python pins, three collections, and three plugin documentation records; negative controls rejected a missing plugin and version mismatch. The Paramiko 5 handshake then failed before authentication; a separately tagged Paramiko 4.0.0 variant completed an unauthenticated handshake and retrieved the historical host-key fingerprint unchanged. The versioned candidate now pins 4.0.0 and its full rebuild passed offline checks. A subsequent network-disabled container check validated hashes/boundaries and parsed the actual clean local running/startup captures with the pinned netcommon ICX-indent parser; identical candidates produce no diff and an in-memory changed candidate produces a diff. This is offline parsing evidence only. On October 8 the operator accepted the corroborated exact RSA key; a fresh credential-free handshake matched it, then strict pinned root Paramiko authentication and `show version` passed one pager and returned to the prompt. Root CLI help also confirmed account/privilege and write-memory surfaces without a setting change. See `brocade_accepted_ssh_key_and_window_2026_10_08` and `brocade_account_help_readback_2026_10_08` in inventory. Independent OOB key export is not claimed. Dedicated read-only authentication, live network_cli pager/command behavior, and audit/backup workflows remain unvalidated; this root Paramiko probe is not audit-workflow acceptance. The [read-only audit candidate](../../../ansible/network-audit/README.md) now prepares three fixed commands, strict host-key settings, pre-transport dedicated-identity/key guards and exclusive private capture. Eight network-disabled tests and playbook syntax passed in the exact pinned image, including root/missing-prerequisite/path-traversal rejection. No live authentication, commands or AAP job registration occurred; see the dated preparation record in inventory. See [the Brocade compatibility notes](../../../network/brocade/README.md). Keep this task open.
  October 8 bootstrap preparation adds a versioned strict SSH root preflight with unavailable write modes. Twelve pinned-EE offline tests, lint, formatting and scoped type checks passed. A fresh live read captured the three fixed commands through one/four/four pages but rejected the startup header; final-parser replay passed complete unchanged running/startup comparison. See `brocade_versioned_identity_preflight_2026_10_08` in inventory. Dedicated account authorization, final-revision live workflow, apply/verify/rollback and AAP jobs remain open.

  At 23:05 EDT the extended guarded workflow briefly created the privilege-5 audit account and proved strict fresh authentication and all three complete reads. Configuration entry returned command-unavailable text at user EXEC, so acceptance failed; automatic account-only rollback and fresh root verification restored both configurations exactly. No persistence or reboot occurred. See `brocade_guarded_audit_account_exercise_2026_10_08`. Maximum-privilege denial semantics, persistent identity and network_cli/AAP acceptance remain open.
  At 23:18 EDT a second guarded attempt enabled privileged EXEC using only the audit identity and its own credential, then completed all fixed reads. Configuration entry returned the same unavailable-command response at `#`; the strict verifier rejected acceptance and fresh-root rollback restored the recovered baseline. See `brocade_privileged_audit_account_exercise_2026_10_08`. The account remains absent and Task 7.4 remains unchecked.
  At 23:23 EDT the reviewed exact-response verifier passed a fresh guarded exercise at audit privileged EXEC with same-run root control, then deliberate removal restored running/startup baseline and fresh root access. See `brocade_guarded_audit_acceptance_and_removal_2026_10_08`. The temporary account is absent; persistent identity, encrypted recovery refresh, network_cli/AAP acceptance and Task 7.4 remain open.
  A subsequent dedicated launcher attempt failed at the enable task: netcommon `cli_command` supplies `newline`, which the pinned legacy ICX `get()` API does not accept. The temporary account was deliberately removed and fresh root captures restored the baseline. See `brocade_network_cli_api_failure_2026_10_08`; live audit acceptance remains open pending a reviewed compatibility fix. Repository-side job preparation belongs here; AAP registration, credential injection and runtime acceptance follow provision of AAP in Task 8.2.
  The reviewed project-local alias then passed own-credential enable, but privilege 5 rejected `skip-page-display`. Deliberate removal and final root running/startup replay verified the exact baseline. See `brocade_network_cli_privilege5_paging_failure_2026_10_08`; bounded pager handling is under preparation, without privilege escalation. This is progress, not Task 7.4 completion.
  At 00:04 EDT on October 9, the corrected pinned-EE launcher completed the temporary dedicated audit with strict key pinning, own-credential enable and bounded paging (1/4/4 prompts). Complete running/startup captures matched same-run trusted root observations. Deliberate account removal and fresh root read-back restored the exact baseline; nothing was persisted. See `brocade_network_cli_temporary_audit_acceptance_2026_10_09` in inventory. Persistent identity, recovery refresh, the backup workflow and reviewed apply/verify/rollback jobs remain open; keep Task 7.4 unchecked.
  At 00:17 EDT, the new private artifact helper encrypted that real temporary-audit capture and independently verified the envelope in the network-disabled pinned EE. Operational-kind rejection, wrong-key rejection and plaintext/isolated-agent cleanup passed; the artifact remains explicitly an exercise with unequal running/startup, not a current operational recovery point. Fourteen real-GPG tests and independent Python/security reviews passed. The EE definition now declares its already-present exact GnuPG RPM; Builder generation and the revised smoke test passed without rebuilding or changing the accepted image. A reviewed [unused-port description job contract](../../../ansible/network-jobs/README.md) records the generic change boundaries, but has no selected port or executable jobs. See `brocade_configuration_artifact_workflow_preparation_2026_10_09`. Operational destination recovery, persistent identity and executable change jobs remain open; Task 7.4 is not complete.
  At 00:26 EDT, a fresh strict pinned read-only root preflight and private raw replay verified the recovered original running/startup baseline with no audit account. The separate persistence helper subsequently passed 14 focused tests, all 89 combined audit tests, playbook syntax, lint and scoped type checks in offline validation, plus security review and real historical audit-evidence replay. Cross-run pending-save handling and recovery admission through 04:00 still need implementation; the helper is not admitted for live saving. See `brocade_persistence_helper_preparation_2026_10_09` and `brocade_persistence_preparation_baseline_2026_10_09` in inventory. No account or forwarding setting changed; Task 7.4 remains unchecked.
  Subsequent ledger/deadline preparation implements the stable cross-run pending guard, exclusive private writer lock, two-read explicit recovery classification and durable receipt-before-cleanup. New persistence stops at 03:00 Eastern and recovery at 04:00, with immediate pre-mutation checks. All 103 combined pinned offline tests and syntax passed; independent production Python/security reviews passed. A fresh personal Drive key download decrypted the retained October 6 destination ciphertext to both original configuration hashes; its temporary plaintext key was deleted. The current serial screen is reachable but a fresh privileged switch prompt remains unverified, so no live persistence was attempted. See `brocade_persistence_ledger_preparation_2026_10_09`. Task 7.4 and Group 7 remain open.
  At 00:54 EDT a fresh private serial receive log verified privileged prompt/firmware/prompt despite active PoE error messages. The guarded account save passed actual Ansible capture and fresh root/audit persistence acceptance. Deliberate persisted removal returned uncertainty after a valid save acknowledgement; readback observed original/original. At 00:57 EDT explicit guarded reconciliation verified the restored original state and cleared the pending ledger without another write. The audit account is absent again. See `brocade_persistence_live_exercise_2026_10_09`. Final stable identity and current operational destination recovery remain open.
  At 01:12 EDT the reviewed read-only pending verifier accepted the final account in matching running/startup, with exact origin runtime/save-attempt/capture bindings, fresh root control and own audit authentication/reads/denial. It cleared pending without another save or removal. All 109 pinned offline tests, syntax, lint/type checks and Python/security review passed. The operational capture matches the accepted full state. At 01:14 EDT the actual owner-only personal Drive ciphertext and independently held key were downloaded and authenticated offline recovery reproduced the accepted configurations; temporary plaintext key material was deleted. See `brocade_stable_audit_and_drive_recovery_2026_10_09`. The empty initial SSH shell response cause remains unknown. Generic executable jobs and actual device restore remain open; Task 7.4 is not checked off.
  At 01:31 EDT, the separately reviewed fixed-command port collector completed all six reads using the persistent audit identity in the pinned EE. Candidate `1/1/47` was down with zero entries in the complete 64-entry learned-MAC table; full running/startup still matched the accepted baseline. Twelve offline tests, lint/format, type checks and independent Python/security reviews passed. See `brocade_port_evidence_collection_2026_10_09` and the [collector documentation](../../../ansible/network-jobs/README.md). Reserved-purpose acceptance, exact firmware description syntax/serialization, dedicated writer, executable change jobs and Task 7.2 recovery gates remain open; do not mark Task 7.4 complete.






  Further October 9 preparation selects `1/1/47` after dated link/MAC reads and repository reserved-use review. The credential-free draft engine passed real complete-capture replay as unchanged; fourteen pinned offline tests and independent Python/security reviews passed. Draft admission and apply remain disabled pending observed firmware serialization and recovery/writer gates. The first read-only help attempt failed on the firmware's omitted `?` echo; a fresh 01:50 EDT dedicated-audit read independently verified the original matching saved state. The narrow echo fix passed fourteen pinned tests and independent reviews. See `brocade_port_preparation_2026_10_09`; no description/inverse exercise or device restore is accepted.
  At 01:57 EDT the reviewed fixed-help inspector completed both queries and cancellation, returned to EXEC, and verified exact original full running/startup configuration before and after. All 41 combined offline network-job tests pass. See `brocade_port_description_help_2026_10_09`. No description value or reset was executed; serializer proof, dedicated writer, live forward/inverse and recovery gates remain open.
  Further offline preparation implements an exact-insertion classifier and dedicated-writer transport library, with 67 combined pinned tests passing after the reviewed synchronous intent-callback correction. The real unchanged-baseline replay reports no observed insertion. The temporary writer plan separates account-only bootstrap/removal, description serialization observation and exact inverse acceptance. No writer account, live description change or orchestration admission is present. See `brocade_serialization_and_writer_preparation_2026_10_09`; keep Task 7.4 unchecked.

  Further October 9 offline preparation guards the older audit-bootstrap mutating CLI with the canonical lock/pending boundary and adds an operation-specific durable journal plus transport-free description-cycle orchestration. All 117 isolated audit tests and 105 combined network-job tests pass with warnings treated as errors; lint/format, scoped type checks and strict OpenSpec validation passed. Initial journal review failures are retained with the corrected source records in `brocade_exercise_coordination_initial_review_2026_10_09` and `brocade_exercise_coordination_correction_2026_10_09`. Both corrected library pairs passed independent Python/security re-review. Receipt fields distinguish the account-only serialization state from the original and final saved baseline. No live adapter, writer account or description/inverse acceptance is supplied; Task 7.4 remains unchecked.

  Further offline implementation adds the fixed root account transport, audit-only observer for the intentionally unsaved account state, and concrete transport adapter. The account's 19 tests and adapter's 12 composition tests passed independent Python/security review. Initial observer review reproduced unread queued denial after a final prompt; a second review exposed raw-denial masking during initial/enable rendering. The final raw-before-render correction passed 23 tests and both targeted reviews. All 159 combined pinned network-job tests, lint/format and scoped type checks passed. The stable collector's matching running/startup rule remains unchanged. See `brocade_account_and_observer_preparation_2026_10_09` and `brocade_exercise_observer_raw_control_correction_2026_10_09`; both prior observer rejections remain recorded. No account creation or live description/inverse is accepted; operational admission and CLI remain open.

  A subsequent October 9 read-only pinned-image probe qualified the actual root account transport's login/enable without an account leaf. Fresh audit observation and capture inspection matched the restored full baseline and found port `1/1/47` down, with no learned MACs or description. See `brocade_fixed_job_transport_readback_2026_10_09`. Operational admission, writer privileges/lifecycle and description/inverse acceptance remain open; Task 7.4 stays unchecked.

  The fixed `port_exercise_cli.py` now composes operational admission and the reviewed adapter/ledger. Its October 9 live dry run reached root configuration mode, completed four independent audit observations with all forty raw captures replayed, and stopped before account creation; full running/startup remained unchanged and no pending intent remained. See `brocade_fixed_cli_dry_run_2026_10_09` in inventory for dated source bindings. Python/security reviews and 52 focused tests passed; the final launcher cache-isolation edit is separately identified from the live dry-run source. Held privileged serial proof, actual writer help access, description serialization and exact inverse still require the live fixed cycle. Task 7.4 remains unchecked.

  Acceptance at 22:05 UTC on October 9: the actual fixed CLI created and independently observed the temporary writer, verified its fixed help access, set and cleared the description, then removed the writer. Nineteen complete audit observations, all 190 raw captures and eight durable phases independently replayed; saved startup never changed and final running/startup exactly matched the original baseline. The actual permitted separator differed from the prediction; observed insertion classification and exact inverse both passed. Completion receipt verified, pending absent, original serial SCREEN preserved detached and owned sessions cleaned. See `brocade_fixed_cli_cycle_acceptance_2026_10_09` in inventory. This closes Task 7.4 for the fixed reviewed jobs; it does not claim least privilege, arbitrary apply, AAP registration (Task 8.2), UDM recovery or Group 7 completion.

- [x] 7.5 Apply the reviewed PVE bond with fallback management access and prove management survives either bonded link being disconnected. A paired 2026-10-06 read correlated current nic0/vmbr0 MAC learning with Brocade port 1/2/2 (Up, 10G, PVID 1); see `pve_brocade_port_correlation_2026_10_06` in `inventory/network.yaml`. LLDP is not running. Physical cable tracing, second member identity, bond apply, and disconnect acceptance remain open.
  October 9 read-only endpoint correlation matched PVE `nic5` and Brocade `1/2/6` by Mellanox DAC serial `MT1228VS06734`. The switch side is UP at 40G but untagged VLAN 132, while the primary management member is VLAN 1; stacking is disabled. Host `nic5` remains administratively down and unenslaved. Align VLAN membership in the reviewed change before bonding; no activation, bond, VLAN write or disconnect test occurred. See `pve_standby_endpoint_correlation_2026_10_09` in `inventory/network.yaml`. Task 7.5 remains open.
  At 19:10 UTC, a fresh strict-host-key PVE capture found no pending or included network files. The versioned candidate in `host/pve/bond/` adds active-backup `bond0` with `nic0` preferred and `nic5` standby while preserving management and unrelated configuration. Installed ifupdown2 parser and dependency queries passed without file replacement or reload; the source hash remained unchanged. See `pve_bond_candidate_2026_10_09` in the inventory. VLAN alignment, admitted apply/rollback and physical failover acceptance remain open. A 19:13 UTC sysfs/configuration read verified MTU 1500 for both members and `vmbr0`, unenslaved Mellanox-bound `nic5`, and exclusion from current direct/named guest PCI assignments; TrueNAS `nas-hba` maps to `0000:02:00.0`. See `pve_bond_ownership_readback_2026_10_09` in inventory. A subsequent fixed switch read found MTU 10200 on both selected ports and VLAN 132 containing only untagged `1/2/6` plus tagged `1/1/48`. Scope the membership delta to `1/2/6`; preserve VLAN 132 and its tagged uplink. See `brocade_bond_port_prerequisites_2026_10_09` in inventory.
  The October 9 20:50:54 UTC executable [host candidate check](../../../host/pve/bond/check-bond.py) passed on the actual R720 over strict host-key SSH. It checked exact source/candidate hashes, pending/includes absence, installed parser, NIC ownership/PCI/driver/MTU, management address/default route and unchanged source afterward. Its 22 focused tests and Python review passed. See `pve_bond_candidate_check_2026_10_09` in inventory. No configuration was written or reloaded; complete recovery, apply/rollback and each-member failover acceptance remain open. Task 7.5 stays unchecked.

  October 9 CLI recovery preparation now proves root login to PVE through iDRAC's existing Serial-over-LAN path, on `/dev/ttyS0`, with the exact original interfaces hash. Installed NIC settings report Dedicated with no failover. Root logout and native detach passed; no controller or host setting changed. Fresh candidate and guest PCI checks passed at 22:12 UTC. The exact rollback source is versioned as `host/pve/bond/interfaces.baseline`; the bounded apply plan describes the fixed host maintenance script implemented later in this task. See `pve_bond_recovery_cli_readback_2026_10_09`. VLAN alignment, actual host apply/rollback and physical failover acceptance remain open.

  October 9 22:24 UTC CLI help verified the exact standby-port VLAN removal and inverse forms in existing VLAN 132. Both input buffers were cancelled before execution; complete before/after audit captures independently replayed to the unchanged baseline. The [fixed standby delta](../../../network/brocade/bond-standby-vlan.yaml) records the forms and remaining live membership, serialization and inverse gates. See `brocade_bond_vlan_help_readback_2026_10_09` in inventory. No VLAN leaf or host reload ran. Task 7.5 remains open.

  October 9 22:28 UTC the fixed [host maintenance script](../../../host/pve/bond/bond-window.py) passed 108 tests, lint/format, strict mypy and Python/security reviews, then staged on PVE and completed an actual five-second read-only timer rehearsal. Structured journal invocation and completion, the host receipt and unchanged interfaces hash passed independent checks. See `pve_bond_window_rehearsal_2026_10_09`. No rollback was armed or network reloaded. VLAN alignment, actual host apply/rollback, traffic and physical member acceptance remain open.

  Fixed standby VLAN libraries now supply exact ordered-configuration preview/removal/inverse classification and a dedicated-writer transport limited to the two verified forms. The original archived full baseline passes preview; 39 focused tests, lint/format, scoped strict mypy and Python/security reviews pass. Operational Ansible integration and live dedicated-writer help, VLAN membership and forward/inverse qualification are still open. No VLAN leaf ran.

  Further CLI preparation: the complete VLAN-table parser verified the October 9 read-only baseline: VLAN 1 excludes `1/2/6`, while VLAN 132 contains untagged `1/2/6` and tagged `1/1/48`. See `brocade_bond_vlan_membership_readback_2026_10_09` in inventory. The engine, fixed transport and membership parser passed 68 focused tests and Python/security reviews; the separate shared-lock ledger passed 22 filesystem tests. These checks prepare the writer-access probe; they do not establish a live VLAN delta, default membership after removal or bond acceptance. Task 7.5 remains open.

  Actual fixed CLI writer probe: privilege 4 was rejected when entering existing VLAN 132, before either VLAN leaf. One hundred probe audit captures independently replayed and showed only the temporary writer account. Explicit guarded recovery removed that account; thirty additional captures verified exact original running/startup and pending absent. See `brocade_bond_vlan_writer_denial_2026_10_09` in inventory. A dedicated ephemeral privilege-0 writer subsequently verified both fixed VLAN help forms and their cancellation. The CLI stopped on omitted-default privilege serialization; a separate fixed help/recovery operation passed, with forty independent audit captures and exact original running/startup after account removal. See `brocade_bond_vlan_privilege0_help_2026_10_09`. The classifier now accepts that observed form. This makes no least-privilege claim; no VLAN leaf or host bond apply has run.
  The subsequent fixed unsaved VLAN cycle executed the forward move and inverse restoration on standby 1/2/6. Full configuration and both VLAN tables independently verified each state; 340 configuration and 78 membership captures replayed. The inverse succeeded but returned an extra normal acknowledgement rejected by the parser, so automatic completion stopped. Separate explicit cleanup verified original membership/configuration before removing the account, then exact original running/startup and empty canonical pending. See `brocade_bond_vlan_actual_change_restore_2026_10_09`. Host bond apply and physical each-member disconnect acceptance remain open.


  Acceptance on October 10 at 12:26–12:41 UTC: the operator disconnected only the verified 40G standby, reconnected it and verified recovery, then disconnected only the primary 10G and reconnected it. Five reviewed observer snapshots independently replayed with matching source/raw hashes. Exact configuration, both running guests, four host source pings and workstation PVE/Fedora/TrueNAS/PiKVM TCP checks passed at each accepted phase. Fedora gateway/NAS pings each received 2/2 replies while either member was disconnected and after recovery. Final state is preferred `nic0` at 10G with `nic5` at 40G; independent iDRAC root serial remained available throughout the controlled physical stages. The first, wrong-cable attempt left both bond members up and is excluded. See `pve_physical_standby_disconnect_2026_10_10`, `pve_physical_standby_reconnect_2026_10_10`, `pve_physical_primary_disconnect_2026_10_10` and `pve_physical_final_recovery_2026_10_10` in inventory. Together with the recorded admitted bond activation, saved VLAN alignment and rescue evidence, this closes Task 7.5 only. Snapshot checks do not prove uninterrupted handoff, full forwarding, VLAN/firewall or certificate acceptance. Earlier dated open statements above describe historical preparation.

- [ ] 7.6 Apply the VLAN-aware bridge and routed/firewalled boundaries with current backups and rescue access; test permitted and denied paths.
  At 01:43:12–01:44:48 UTC on 2026-10-10, a fresh fixed six-command unsaved VLAN 10 standby tagging cycle passed on `1/2/6`. Full audited read-back verified tag addition, removal, VLAN deletion, unchanged startup/unrelated settings and exact final `8ba673bd...2cd`; all 13 phases completed and pending cleared durably. Actual firmware spells the leaf `tagged ethe` and returns automatically to parent config mode after tag removal. Two earlier stopped invocations were separately reconciled and retain their failure evidence. Pinned offline replay and 275 combined tests passed. See `brocade_standby_tagged_vlan_qualification_2026_10_10` in inventory and the command preview. Full trunk acknowledgement handling, other ports/VLANs, physical member tests, host/controller cutover and forwarding remain unverified; Task 7.6 stays unchecked.
  October 10 USB management preparation: the existing adapter negotiated a
  gateway-reaching link and was restored to its original down/no-address state;
  dated inventory records identify UniFi switch port 5. The
  [USB management plan](../../../host/pve/usb-management/plan.md) now includes
  baseline client adoption gates, a read-only post-cutover checker and a
  separate bounded window. The reviewed seven-input stage and five-second
  read-only timer rehearsal passed on PVE at 17:07 UTC; independent postflight
  confirmed original configuration, USB down/no-address state, management via
  vmbr0 and unchanged guests. See the dated window rehearsal inventory record.
  This rehearsal does not establish management migration, address
  ownership, routed boundaries or external connectivity acceptance. No USB
  client import, reservation update or persistent cutover has run; task 7.6
  remains open. Old VLAN checks require revalidation against the eventual
  accepted management baseline before activation.

  October 10 USB preparation adopted the existing client through an exact import-only
  plan and passed independent Drive state/key recovery for all three adopted
  resources. A fresh supported UniFi vendor backup also passed exact independent
  ciphertext/key recovery; actual UDM restore remains separate. The fresh USB
  reservation plan passed, but its controller PUT was rejected with
  `api.err.FixedIpAlreadyUsedByClient`. Cookie-authenticated active-client reads
  show `.188` still on the live bond MAC, with no explicit reservation. PVE
  remains on `vmbr0`; no cutover occurred. The [USB plan](../../../host/pve/usb-management/plan.md)
  now requires any conditional transient move to retain rollback until the USB
  reservation and runtime acceptance pass. Task 7.6 stays unchecked.

  A subsequent bounded cutover installed the USB candidate and retained SSH,
  but its announcement check rejected the installed BusyBox broadcast counter;
  USB also acquired an IPv6 ULA outside the prepared rollback allowlist. Scoped
  urgent recovery removed that one new USB address and invoked the versioned
  rollback. Independent full preflight verified the original bridge address,
  route, USB-down state and unchanged guests before stopping the owned timer.
  The helper retains `rollback-uncertain` because its announcement check failed
  after restoration too. See `pve_usb_cutover_failed_readback_2026_10_10`.
  Correct and verify source, then reconcile the frozen stage before retry.

- [ ] 7.7 Establish DNS, trusted certificates, and VPN administration; verify PVE/iDRAC remain off the public internet and test access from allowed and denied networks. Scoped 2026-10-06 HTTPS collection reads confirmed zero legacy firewall rules/groups/static routes, one disabled port forward, 64 enabled predefined zone policies, and UPnP/NAT-PMP disabled. The gateway reports an active global WAN address. See `unifi_exposure_collection_readback_2026_10_06` in `inventory/network.yaml`; At that checkpoint, effective firewall order, upstream filtering, external denied access, VPN connectivity, and trusted administration endpoints remained unverified.

  A read-only October 9 TLS refresh observed current PVE, TrueNAS and iDRAC leaves without bypassing validation. PVE's IP name matches but local issuer trust fails; TrueNAS/iDRAC are self-signed and do not name their IPs. The TrueNAS leaf matches the October 3 15:23 fingerprint; the earlier differing fingerprint, configured certificate selector, current VM attachment and guest alert status remain unresolved. A strict-host-key PVE SSH corroboration attempt failed authentication. See `management_tls_readback_2026_10_09` in inventory and the management-access section of `docs/networking-plan.md`. No certificate, DNS, VPN or network state was changed; Task 7.7 remains unchecked. A subsequent existing-keyring, strict-host-key PVE SSH read retrieved the cluster CA; process-local TLS verification then passed for the same PVE leaf and IP name without changing system/browser trust. VM 200 net0 matches a STALE workstation neighbor, which is corroboration only. See `management_identity_readback_2026_10_09`; configured TrueNAS identity, alerts and final task acceptance remain open. A subsequent read-only personal-Chrome WebUI pass freshly confirmed the selected GUI object is `truenas_default` (CN/SAN localhost) and observed the deprecated-REST warning; the alert list is not clear. Current object fingerprint matching and trusted endpoint identity remain unverified. See `truenas_management_webui_readback_2026_10_09`; no configuration, alert dismissal or backup execution occurred. A proposed [management implementation plan](../../../network/management-access/implementation-plan.md) records certificate targets and supported-device gates. [ADR 0017](../../../docs/decisions/0017-propose-independent-management-dns.md) addresses the Group 8 IdM dependency/recovery conflict; the operator accepted UDM management DNS now with IdM service DNS later on October 9. DNS has not been applied. Public recursive DNS reads found no A/AAAA answers for the three selected management names and recorded Cloudflare nameservers, without authenticating to or changing the zone. See `management_public_dns_readback_2026_10_09`. A subsequent View-only UniFi read distinguished zero static records from one device-derived household record; its existing A answer was corroborated at the gateway, while the three management names had no A answers. Conditional-forwarding support, record precedence and provider write/import fidelity remain unverified. See `unifi_management_dns_capability_readback_2026_10_09`; the DNS authority decision was subsequently accepted on October 9; installed precedence and Task 7.7 acceptance remain unverified. The [DNS capability assessment](../../../network/management-access/dns-capability.md) grounds Forward Domain in official vendor documentation and identifies the pinned provider’s explicit enum limitation; installed form/schema and runtime precedence remain open. An [installed PVE capability read](../../../network/management-access/pve-certificate-capability.md) confirms native DNS-01/token inputs and the daily renewal branch, without issuance or mutation. Unattended-renewal policy, actual credential/challenge and served renewal acceptance remain open; see `pve_certificate_capability_readback_2026_10_09`. A subsequent authenticated TrueNAS 25.10.7 read found a separate API Token field in the Cloudflare authenticator form; the blank form was closed without saving. No token validation, issuance or identity uncertainty was resolved; see `truenas_acme_authenticator_capability_readback_2026_10_09`. An [iDRAC direct SSH capability read](../../../network/management-access/idrac-certificate-capability.md) confirms firmware and corroborates server certificate serial/validity; exact fingerprint and HTTPS trust remain open. Export help was inspected, but no OpenManage SCP export or restore occurred; see `idrac_certificate_capability_readback_2026_10_09`. The isolated [OpenManage preparation](../../../ansible/idrac-preflight/README.md) pins 7.6.1, the last explicitly supported iDRAC7 release, and passes source/build/doc/helper loading checks. OMSDK, full runtime and TLS/export bootstrap remain open; no live job is admitted. See `openmanage_idrac7_offline_preparation_2026_10_09`. A subsequent isolated Python 3.11/Core 2.15.13/OMSDK 1.2.509 proof caught and corrected a legacy SNMP dependency mismatch, then passed actual iDRAC driver discovery, hash-enforced dependency replay and six synthetic TLS transport cases. See `openmanage_idrac7_runtime_preparation_2026_10_09`; this is not an immutable EE, real controller identity, inventory/export or AAP acceptance. Task 7.7 remains unchecked. A subsequent [isolated image candidate](../../../ansible/execution-environments/idrac/README.md) built and passed actual container driver loading, a non-root localhost Runner job, package/tag negative controls and six synthetic TLS cases. See `openmanage_idrac7_ee_preparation_2026_10_09`; local image acceptance does not establish real controller trust, inventory/export, registry publication or AAP integration. A subsequent strict-SSH component license read confirmed an OK perpetual iDRAC7 Enterprise license. Installed help explicitly excludes certificate download from firmware SSH; a focused personal-Chrome attempt stopped at a Privacy error page. See `idrac_bootstrap_capability_readback_2026_10_09`; feature/export/restore, exact certificate identity and HTTPS trust remain unverified. The [export contract](../../../ansible/idrac-preflight/export-contract.yml) now passes offline parameter validation against the tested image; source inspection confirms that check mode still exports and local polling has no overall deadline. Bounded job-reference persistence, reconciliation and real artifact/recovery acceptance remain prerequisites; no executable or live job was admitted. A subsequent actual-helper offline probe confirms submission-only access to the response/Location before polling; it also reproduces the response success-predicate defect. The documented helper candidate requires explicit TLS, redirect/reference restrictions and unknown-outcome reconciliation before adoption. No controller job ran. A subsequent native Core URI proof passes five actual synthetic TLS/status cases, with no redirect follow and no application requests on TLS rejection. The transport direction uses native URI rather than private-helper overrides; [reference/deadline checks](../../../ansible/idrac-preflight/export_reference.py) now pass focused offline tests. Durable job custody, firmware task/content behavior and real endpoint/recovery acceptance remain open; no live executor is available. A subsequent [local custody library](../../../ansible/idrac-preflight/export_journal.py) now records private intent and validated job reference with exclusive writes, fsync and same-root locking; resumed ambiguity blocks another begin. The combined offline suite has 31 passing tests and Python/security reviews passed. Actual persistent EE mounting, firmware reconciliation and controller integration remain unverified; no journal root or live operation was adopted. A subsequent disposable persistent-mount rehearsal passes across three exact-image containers with explicit rootless UID mapping, unchanged intent/deadline/job bytes and four rejection checks. See the [custody preparation](../../../ansible/idrac-preflight/README.md); orderly local restarts do not establish accepted live storage, AAP integration, crash durability or controller/recovery acceptance.

  Actual observer captures exposed two wait defects. The first failed during an incomplete MAC response, after full running/startup reads matched the saved baseline. Its delayed-body/CRLF correction passed 26 tests, both reviews and 162 combined tests. The subsequent attempt failed during startup paging; only the full running read matched. Failures and source-bound private evidence are preserved in `brocade_exercise_observer_attempt_1_2026_10_09` and `brocade_exercise_observer_attempt_3_2026_10_09`. No writer or description change was attempted; Task 7.4 remains unchecked.

  The pager wait correction initially passed 29 tests but both reviews reproduced pager erasure hiding an event after a completed prompt. The repaired chronology checks passed 30 pinned tests, static checks and both reviews. At 03:12 EDT the current observer completed all six read-only commands in the actual pinned image; independent full private replay verified all ten captures and unchanged running/startup. See `brocade_exercise_observer_pager_initial_review_2026_10_09`, `brocade_exercise_observer_pager_correction_2026_10_09` and `brocade_exercise_observer_attempt_4_acceptance_2026_10_09`. No writer, description or inverse was attempted; live change admission and Task 7.4 remain open.

  A credential-free check-only inspector now verifies saved capture ownership, hashes, own-audit authentication, full raw/response correspondence, source bindings, the stable baseline and complete unused-port tables. The corrected inspector passed 26 focused tests, both independent reviews, actual current capture replay and 192 combined pinned tests after initial findings were retained and repaired. Its report scopes external facts to those not verified by this saved check; admission and execution remain false. See `brocade_saved_evidence_inspection_initial_review_2026_10_09` and `brocade_saved_evidence_inspection_acceptance_2026_10_09`. This is concrete read-only preparation; Task 7.4 is still unchecked. A subsequent adapter correction rechecks complete unused-port observations at each new-change callback, including immediately before a leaf send; unchanged configuration no longer suffices when link or MAC activity changes. The final revision passes 90 focused pinned-image tests, with pending-state and writer-transition regressions. Operational admission, CLI and live recovery/exercise acceptance remain open.

  The October 9 manual switch exercise imported/booted the historical point and returned through a second import/boot to the current rescue point. Complete visible running/startup pairs matched, and PiKVM SSH/serial remained available during the actual switch outage. Importing password display placeholders changed authentication, so these archived captures do not prove credential-preserving backup recovery. The original root/audit credentials were repaired, persisted and verified through fresh strict-key SSH, including audit configuration denial. Temporary transfer resources were removed and the original serial owner was preserved/detached. See `brocade_manual_recovery_exercise_2026_10_09` in inventory. Native credential-preserving backup/restore acceptance, forwarding checks and the separate UniFi restore remain open; Task 7.2 stays unchecked. The real warm-reload version footer also exposed a frozen validator false-negative; complete post-boot evidence used narrow manual validation instead.

  A subsequent October 9 native switch export produced complete saved configuration with encoded account fields instead of display placeholders. Its encrypted personal Drive copy passed exact destination ciphertext readback, independent-key decryption and noncredential rescue-baseline comparison; temporary receiver resources and local plaintext were removed. See `brocade_native_export_custody_2026_10_09`. Native import/boot/authentication recovery, representative forwarding and the separate UniFi restore remain unverified; Task 7.2 remains unchecked.

  A subsequent October 9 read-only source requalification corrected the exact warm-reload footer in both validators and updated the observer/admission pin chain. The fresh pinned-image six-command observation and all ten raw/wire captures passed saved inspection; running/startup matched the rescue baseline. Shared footer parity and mixed old/current provenance regressions are included in 221 passing pinned tests. Actual archived evidence was rejected for source drift with all twelve artifacts unchanged. See `brocade_observer_source_requalification_2026_10_09`. The initial failed attempt is retained as non-evidence. Frozen restoration entrypoints remain unqualified and their separate suite is excluded from these observer checks; no writer, persistence, restore or Task 7.4 acceptance is claimed.

  A subsequent October 9 native startup import and captured secondary boot passed original password-only root login/enable and audit read/configuration-denial checks before any repair; none was needed. Full masked running/startup configurations match the pre-import baseline, and same-source PVE routes/ICMP/TCP match the earlier baseline, including the unresolved PVE-to-iDRAC failure. Owned transfer resources/plaintext were removed, original serial SCREEN preserved and lease released. See `brocade_native_restore_acceptance_2026_10_09`. This closes the native switch import/boot/original-auth check, not the full forwarding matrix or separate UDM restore; Task 7.2 remains unchecked.

  A subsequent pre-native-restore traffic baseline from PVE passes ICMP and TCP to the gateway, PiKVM, Brocade and TrueNAS. PVE-to-iDRAC ICMP/TCP fails while the workstation reaches iDRAC on 22/80/443; the cause remains unresolved. See `network_recovery_traffic_baseline_2026_10_09`. This dated source-specific baseline is for later comparison, not post-restore or full forwarding acceptance. Stale readiness text now points to the completed native export and the remaining actual import/boot/authentication test. No configuration changed and Task 7.2 remains open.

  Task 7.5's executable host preflight now also validates the reviewed single-node, two-VM/no-container PCI baseline and pinned HBA mapping before/after its host reads, rejecting custom QEMU args and guest/mapping/membership drift. The extended script passed on the R720 at 21:13:01 UTC with empty stderr and exit zero; 64 focused regression cases and static checks pass. See `pve_bond_guest_ownership_check_2026_10_09`. This removes reliance on the earlier PCI inventory for that scoped check; switch alignment, recovery, bounded apply/rollback, concurrent-change exclusion and actual failover remain open. No configuration changed; Task 7.5 stays unchecked.

  At 23:36 UTC on October 9, Task 7.5's actual unsaved switch alignment and host bond activation passed. Strict SSH and independent serial/kernel read-back verified active-backup `bond0`, primary/active `nic0` up at 10G and `nic5` up at 40G, preserved management address/route/MTU, both guests running and workstation management/NAS traffic. The rollback window reached `disarmed`; see `brocade_bond_vlan_alignment_2026_10_09` and `pve_bond_activation_2026_10_09` in inventory. Switch persistence subsequently passed at 23:41 UTC, with running/startup both matching the desired configuration and canonical pending cleared; see `brocade_bond_vlan_persistence_2026_10_09`. Physical each-member cable disconnection and recovery acceptance remain open; Task 7.5 stays unchecked.

  Task 7.6 preparation at 23:43 UTC on October 9 parsed a minimal VLAN-aware bridge candidate using the installed R720 ifupdown2. Complete parsed stanzas differ only in VLAN awareness, PVID 1 and the six selected VLAN IDs; before/after live interfaces matched the accepted bond configuration. See `pve_vlan_bridge_candidate_2026_10_09` in inventory and the [bridge preparation/test matrix](../../../host/pve/vlan-bridge/README.md). No reload, guest tag, switch trunk, routing or firewall change occurred. Task 7.6 remains unchecked pending live per-layer and actual-source permitted/denied acceptance.

  At 00:07 UTC on October 10, Task 7.6 preparation additionally captured fourteen cancelled help queries for the named VLAN creation/deletion forms and tagged membership/inverse forms on the installed switch firmware. Four before/after running/startup captures match the saved bond baseline. The original wrapper failed on a comparison of time-varying version output; separate offline replay of all help/cancellation and configuration boundaries passed. See `brocade_trunk_help_readback_2026_10_10` and the [fixed command/recovery preview](../../../network/brocade/vlan-trunk-commands.md). No new VLAN or tagging command was executed; operational acknowledgement, serializer, inverse and traffic acceptance remain open. Task 7.6 stays unchecked.

  Task 7.7 preparation on October 10 refreshed normal-TLS DNS API and gateway evidence: zero static records, one unrelated client-derived record, and six `NOERROR` responses with empty management A/AAAA answers. The three-name static-record candidate now lives in the existing UniFi OpenTofu root with an empty default map; isolated whole-root validation against the retained provider and existing plan-gate tests pass. See `unifi_management_dns_preparation_2026_10_10` and the [candidate execution gates](../../../network/management-access/management-dns-preparation.md). No live DNS plan or mutation occurred; DNS-create admission, actual serializer/import/runtime behavior, certificates and permitted/denied acceptance remain open. Task 7.7 stays unchecked.

  Task 7.7 preparation, 2026-10-10 UTC: exact three-record DNS-create admission
  and existing network/WLAN tests pass. Actual normal-TLS audit plan passed with
  three creates and two adopted-resource no-ops, canonical state unchanged. See
  `unifi_management_dns_plan_2026_10_10` in inventory. No apply; Task 7.7 remains
  unchecked pending installed DNS, certificate and source-specific acceptance.

  Task 7.6 preparation at 00:26 UTC on October 10: the new fixed VLAN bridge
  before/after checker passed its before phase on the R720 over strict SSH.
  Actual bond, management and kernel filtering/PVID evidence plus end checks
  passed; 123 focused tests and lint/format/type checks pass. See
  `pve_vlan_bridge_preflight_2026_10_10` in inventory and the bridge README.
  No host staging, activation or after-phase acceptance; Task 7.6 stays unchecked.

  Task 7.6 preparation at 00:33 UTC on October 10: the dedicated fixed VLAN
  activation/rollback helper passed 232 focused tests and lint/format/type checks.
  Actual private host staging and five-second read-only worker rehearsal reached
  `rehearsed`, with unchanged interfaces/filtering and inactive rollback timer.
  See `pve_vlan_bridge_rehearsal_2026_10_10` and the [fixed apply plan](../../../host/pve/vlan-bridge/apply-plan.md).
  No arm/apply or live rollback test; physical failover, transport/firewall and
  actual-source acceptance remain open. Task 7.6 stays unchecked.

  Task 7.6 offline preparation: the [fixed trunk planner](../../../ansible/network-jobs/trunk_plan.py)
  binds complete running/startup configurations to the saved bond baseline and
  produces exactly the reviewed 22 commands. Eighteen focused tests and replay
  of both retained help-session configuration pairs pass. This is captured
  evidence, not current live observation. No writer, serializer or inverse is
  qualified; physical failover and coordinated live acceptance remain open.
  Task 7.6 stays unchecked.

  Task 7.6 preparation now includes the [configuration observer](../../../ansible/network-jobs/trunk_observation.py)
  and [durable command journal](../../../ansible/network-jobs/trunk_ledger.py).
  The observer preserves the complete baseline outside diagnostic target VLAN
  additions; the journal retains unanswered intent and pending state without
  retry, inverse or save operations. At 00:45 UTC on October 10, a fresh audit
  capture matched the saved baseline and classified as unchanged; see
  `brocade_trunk_preparation_readback_2026_10_10` in inventory. No live writer or
  journal was adopted. Firmware command/inverse and traffic acceptance remain
  open, so Task 7.6 stays unchecked.

  Task 7.6 sequence preparation: the fixed transport and runner now connect
  fresh whole-configuration observations to exact command-prefix checks and
  durable intent. All 22 intermediate positions are checked; failures retain
  pending without retry, inverse or save. The combined suite passes 362 tests
  plus four subtests, lint and strict type checks. Network-disabled imports and
  recorded step-zero replay pass in the pinned execution image. No live trunk
  command ran; firmware acknowledgement, recovery and traffic acceptance remain
  open. Task 7.6 stays unchecked.

  Task 7.6 live firmware qualification at 01:08–01:09 UTC on October 10:
  a fixed unsaved empty-VLAN-10 create/delete cycle passed. Whole audit read-back
  proved only that empty VLAN was added, startup stayed unchanged and the full
  baseline returned after deletion; all eleven journal phases completed and
  pending cleared. No port membership or save command was sent. Actual raw audit
  and creation acknowledgements replay successfully in the pinned image. See
  `brocade_empty_vlan_qualification_2026_10_10` in inventory and the command
  preview. Tagged membership, full trunk/bridge/firewall acceptance, physical
  member tests and current native-point import/boot remain open. Task 7.6 stays
  unchecked.

  Task 7.6 qualification on October 10 subsequently encountered two stopped
  unsaved full trunk attempts. Explicit reconciliation restored the complete
  saved/running switch baseline and native/legacy membership, but the primary
  10G link remained down; PVE management uses the 40G standby. A new carrier
  gate checks all three actual links before pending/send and every full-profile
  observation; 512 related tests, lint and strict typing pass. One switch-port
  reset and one host inactive-NIC reset both completed without restoring carrier
  or changing persistent configuration. See the dated reconciliation/link/reset
  records in inventory and [current readiness](../../../network/group-7-readiness.md).
  Actual native VLAN 1/PVID preservation while tagged remains unqualified;
  configuration equality alone does not establish it. Restore primary carrier
  before another full qualification. A single saved-startup switch reload then
  recovered primary 10G at 02:57 UTC; both members, original authentication,
  complete baseline and same-source management reachability passed. See
  `brocade_primary_startup_reload_recovery_2026_10_10` in inventory. The fault
  cause and native preservation while tagged remain unverified. Tasks 7.5 and
  7.6 stay unchecked.

  Task 7.6 standby native preparation now includes a separate narrow observer
  and fixed sixteen-command transport. Their 216 focused tests, lint and scoped
  strict typing pass; network-disabled import and current captured baseline
  replay pass in the pinned image. Actual cancelled standby help and native
  VLAN 1/132 read-back passed at 03:02–03:03 UTC on October 10. No tag or
  dual-mode leaf was sent. Guarded step integration now passes 772 related
  tests; complete membership parsing passes 88 tests and the retained baseline
  table replay. A source-bound live caller, actual tagged/native membership and
  inverse qualification still remain; Task 7.6 stays unchecked.

  The first native candidate attempt created only an empty VLAN 10 before an
  explicit timing stop. Actual empty-table evidence corrected the parser;
  explicit removal restored the full saved baseline and host/native membership
  at 03:34:57 UTC before durable pending clearance. No tag or native-mode leaf
  executed. See `brocade_standby_native_empty_vlan_reconciliation_2026_10_10`
  in inventory. A new binding and fresh serial proof after wiring is ready are
  required for the next bounded attempt; Task 7.6 remains unchecked.

  A subsequent source-bound attempt successfully tagged inactive standby
  1/2/6, then stopped on the exact informational acknowledgement; native mode
  was never sent. Actual VLAN 10 spanning tree Off and the forward/inverse
  acknowledgements now have narrow regression coverage. The combined related
  suite passes 568 tests. Explicit tag removal observed a transient standby
  carrier drop with primary reachability intact; a fresh complete read found
  standby recovered at 40G. Separate empty-VLAN removal restored the full
  baseline at 04:12:51 UTC with both carriers and host/source checks passing
  before canonical completion and pending clearance. See
  `brocade_standby_native_tagged_attempt_reconciliation_2026_10_10` in inventory.
  No save or qualification retry occurred. The carrier transition cause,
  native-mode acceptance, standby forwarding and physical failover remain open;
  Tasks 7.5 and 7.6 remain unchecked.


  Task 7.6 qualification at 04:56 UTC on October 10 stopped after `dual-mode 1`
  serialized as `dual-mode`; the brief then showed standby `Listen`. A separate
  05:00 UTC read verified complete native membership, `Forward`/PVID 1, healthy
  links and unchanged startup. The separately bound inverse restored the exact
  running/startup baseline at 05:10:20 UTC, with a verified canonical completion
  before pending clearance. See
  `brocade_standby_native_snapshot_and_inverse_2026_10_10` in inventory. Serializer
  recognition and forwarding-settle qualification remain preparation; the whole
  cycle, standby packet traversal and controlled disconnect acceptance remain
  open. Tasks 7.5 and 7.6 stay unchecked.

  Task 7.6 preparation at 05:20:40 UTC on October 10 added a complete read-only
  STP and host baseline. VLAN 1 reports IEEE 802.1D with forward delay 15 seconds,
  root through gateway port 1/3/1 and topology-change count 2; primary, standby
  and gateway are Forward. Running/startup, host counters and all four source
  pings remain at the accepted baseline. See `brocade_stp_baseline_2026_10_10`
  in inventory. Native settling remains unmeasured; the bounded check and whole
  forward/inverse acceptance are still required. Task 7.6 remains unchecked.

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
[physical-stage observer](../../../host/pve/bond/observe-failover.py), with
24 focused tests, Ruff, formatting, strict mypy and independent Python review
passing. Its actual strict-SSH baseline run passed exact configuration,
active-backup topology/address/route, 10G primary/40G standby, both VM status
reads and four source pings; separate workstation PVE/Fedora/TrueNAS/PiKVM
TCP checks passed. See `pve_physical_failover_observer_baseline_2026_10_10`
in inventory and the ordered physical acceptance procedure. No cable action
or configuration write occurred. Operator-confirmed one-member disconnects,
guest reachability through each remaining path and final recovery remain;
Task 7.5 stays unchecked.

Task 7.7 preparation on October 10 corrected the management certificate plan's
blanket maintenance window to match the operator's October 9 authorization:
Brocade/R720 work may run at any hour, while UniFi writes retain the separate
window and persistence cutoff. The existing PVE daily timer therefore does not
create a UniFi scheduling blocker; no timer was changed and actual ACME
ownership/renewal acceptance remains open. A focused personal-Chrome attempt
to inspect the installed DNS form reached the UniFi OS sign-in page instead.
No forwarding-form capability, authenticated wire schema or new DNS/certificate
acceptance was verified; requested browser login is pending. Task 7.7 stays
unchecked.

Task 7.7 preparation at October 10 06:25 UTC authenticated to TrueNAS using the
existing keyring credential and one reviewed, peer-pinned JSON-RPC read of only
public certificate fields. The selected `truenas_default` object ID 1 exactly
matches the served leaf by DER SHA-256. No private key, download or configuration
change occurred. The alert drawer displays a deprecated-REST warning, not an
empty alert list. See `truenas_public_certificate_identity_2026_10_10` in inventory
and the management-access plan. Normal chain/name trust, current VM attachment,
historical fingerprint discrepancy and full Task 7.7 acceptance remain open.

Task 7.2/7.5 read-back at October 10 06:32 UTC used existing Fedora SSH to
verify guest TCP/ICMP reachability to the gateway, PVE, TrueNAS, PiKVM and
Brocade. Guest access to iDRAC still failed while a separate workstation probe
connected to iDRAC SSH/HTTPS. Guest-agent route/ping execution was denied; no
guest permissions were changed. See `fedora_guest_forwarding_readback_2026_10_10`
in inventory. Source-specific iDRAC failure, full forwarding and controlled
member disconnect acceptance remain open; neither task advances from this read.

Task 7.7 preparation on October 10 completed authenticated read-only OpenManage
inventory and one native iDRAC XML configuration export. The recorded Redfish
job was resumed by GET after a Running HTTP 202 response; no second submission
was sent. Independent Drive ciphertext download and decryption reproduced the
export archive and every member hash. Initial self-signed-leaf identity
uncertainty and controller restore acceptance remain open. See
`idrac_authenticated_inventory_2026_10_10` and
`idrac_scp_configuration_archive_recovery_2026_10_10` in inventory. This also
prepares the inventory/export portion of Task 8.3; it does not complete its AAP
workflow or authorize an iDRAC configuration import.

Task 7.6 preparation at October 11 00:04 UTC captured the current VLAN-aware
PVE host configuration. Independent Drive recovery matched all regular archive
members, including the accepted interfaces hash. See
`pve_vlan_aware_configuration_archive_recovery_2026_10_11` in inventory. This is
configuration archive recovery, not a host or workload restore. The temporary
DHCP management address is disposable; retaining a previous random address is
not an acceptance gate. Tasks 7.2, 7.6 and 7.7 remain unchecked.

  October 11 certificate progress: PVE native production issuance and normal
  management-name TLS verification passed; native staging renewal and synthetic
  certificate warning/failure email delivery are recorded in inventory. TrueNAS
  native staging issuance, exact CSR/leaf identity, selected-object/served-leaf
  matching, rollback and owned-object cleanup passed. The cleaned native
  configuration archive was recovered from its actual personal Drive download
  with an independently recovered key and exact archive/member matching. The
  retained staging registration has zero attached certificates and no active
  renewal dependency. TrueNAS production issuance/trust/renewal alerts remain
  open. The iDRAC legacy client rejected its self-signed leaf under its strict
  certificate option; remote upload qualification and final trusted HTTPS remain
  open. No VPN or WAN-isolation acceptance follows from these certificate checks.
  See the dated inventory rows and `network/group-7-readiness.md`; Task 7.7
  remains unchecked.

October 11 production update: TrueNAS native job 21475 succeeded and certificate
5 was selected. Actual workstation HTTPS verified the normal system CA chain,
`nas01.lab.kcd.one`, peer `192.168.0.186` and exact served DER `450d8006…`.
UI/services, VMs, pool, alerts and rescue remained unchanged; the production
caller exited 0. The post-order comparison verified all 19 Cloudflare objects
unchanged with zero exclusions. See
`truenas_native_production_selection_2026_10_11` in inventory. Current production configuration Drive recovery subsequently passed exact
ciphertext and all-member checks using the independently recovered key; see
`truenas_production_configuration_drive_recovery_2026_10_11` in inventory.
Renewal/failure notification remains open, as do iDRAC trust and
VPN/allowed-denied network acceptance. Task 7.7 remains unchecked.

Current October 11 evidence narrows task 7.7's remaining acceptance. TrueNAS's
enabled expiry/renewal-failure monitor completed two scheduled runs; labeled
synthetic messages arrived in the mailbox, and the post-enable native
configuration and monitor files were independently recovered. See
`truenas_monitor_delivery_and_enable_2026_10_11`,
`truenas_monitor_scheduled_acceptance_2026_10_11` and
`truenas_post_enable_configuration_custody_2026_10_11` in inventory. iDRAC
serves the issued management-name leaf. The shared verifier and immutable EE
passed normal root/name TLS and credential-free gzip login using client-supplied
issuance intermediates, with PARTIAL_CHAIN disabled; see
`idrac_fresh_leaf_dns_reconciliation_2026_10_11`,
`idrac_client_completed_chain_readback_2026_10_11` and
`idrac_execution_environment_client_trust_2026_10_11`. The server still supplies
only the leaf. Authenticated iDRAC automation/integration, certificate lifecycle,
browser/server-provided-chain acceptance, an actual TrueNAS renewal-failure
trigger, VPN and effective WAN/allowed/denied access remain open. Task 7.7 stays
unchecked.

## Post-task evidence

Task 7.6 progress, October 10 at 19:57 UTC: direct-UniFi USB management accepted
at `192.168.0.190/24` after the operator released `.188` retention. Exact
reservation apply/no-change and controller read-back passed before the versioned
cutover. Host verification, strict same-node SSH, trusted certificate DNS identity
and leaf, preserved running guests and Fedora forwarding passed; explicit disarm
and inactive timer were verified. See `pve_usb_management_accepted_2026_10_10`.
Boot persistence, VLAN/trunk activation and complete Group 7 acceptance remain
open; task 7.6 is not complete.


Task 7.6 preparation at October 10 20:06 UTC: the VLAN candidate now uses the
accepted USB `.190` baseline. The corrected checker requires exact reviewed
guest NICs and runtime ports; 166 VLAN tests and focused Python review passed.
Actual strict-SSH before checks, source-bound staging and the five-second
read-only systemd rehearsal passed. The old rehearsal stage was archived with
its receipt/source unchanged after quiescence and fresh baseline checks. See
`pve_vlan_bridge_usb190_preflight_and_rehearsal_2026_10_10` in inventory. No
rollback was armed and no interface reload or VLAN activation occurred; Task
7.6 remains unchecked.


Task 7.2 preparation later on October 10: a fresh supported all-applications
UniFi configuration download captured after the accepted USB `.190` reservation
was encrypted, retained in owner-only personal Drive and recovered with the
independently downloaded Drive key. Exact ciphertext, strict archive/manifest,
authenticated decryption and exact original vendor bytes passed; owned plaintext
key/vendor files were removed. See
`unifi_usb190_supported_backup_independent_recovery_2026_10_10` in inventory.
The earlier backup remains historical; native payload validation and actual
controller restore remain unverified. Task 7.2 stays unchecked.


Task 7.2 additional preparation on October 10: current encrypted UniFi state
was downloaded from personal Drive with its independent key. Serial 7 and all
three adopted resources decrypted, wrong-key rejection and validation passed.
The normal-TLS live plan proposed no configuration actions; the strict gate
rejected changed observed `unifi_client.usb.last_ip` metadata. Full strict
recovery acceptance remains open. A separate controller GET verified the USB
`.190` reservation is enabled; live backend bytes remained unchanged and the
downloaded plaintext key was removed. Task 7.2 remains unchecked.


Task 7.6 preparation at October 10 20:32:45 UTC: the reviewed fixed inspector
verified four cancelled primary/gateway native-mode help queries and the actual
10G interface prompts. Complete dedicated-audit before/after running/startup
comparisons stayed at the saved baseline. Current MAC learning places the
writer workstation on uplink `1/3/1`; that transition needs a serial writer.
See `brocade_primary_gateway_native_help_2026_10_10` in inventory. No native or
tagged leaf executed. The earlier PiKVM version check rejected a valid warm-start
footer, not interleaved PoE output. After the targeted parser fix, the 20:41:58 UTC
read verified a fresh privileged prompt, cancellation and complete version output,
with logging off and cleanup complete. See
`brocade_serial_fresh_version_read_2026_10_10` in inventory. Exclusive serial
control and independent rescue remain unproven. Task 7.6 remains unchecked.

October 10 USB190 independent state recovery passed with an isolated copied
backend: exact three identities decrypted, wrong-key rejection passed, the
hash-bound refresh changed only computed USB `last_ip`, and the unchanged strict
three-resource no-change gate passed with plan exit 0. Check-result array ordering
was normalized while preserving every passing entry and field. Canonical state,
remote ciphertext and controller configuration stayed unchanged; downloaded key
copies were removed. See `unifi_usb190_independent_state_recovery_pass_2026_10_10`.
This proves the scoped state recovery, not whole-workstation loss or an actual
native UDM restore. Task 7.2 remains unchecked.

Task 7.7 preparation at October 10 22:02 UTC: a dedicated replacement
Cloudflare DNS-01 token was stored and read back in GNOME Keyring. The
saved-token summary limits Zone:Read/DNS:Edit to `kcd.one`; normal-TLS API
reads verified active status and zone identity. The exposed predecessor was
deleted. See `cloudflare_dns01_credential_2026_10_10` in inventory. This is
zone-wide authority, not record-only scope. No DNS challenge/write, appliance
credential installation, issuance, renewal or independent token recovery was
performed. Task 7.7 remains unchecked.

Task 7.2 progress at October 10 22:20 UTC: a new native local configuration
backup after the accepted DNS changes was encrypted, uploaded to personal Drive
and recovered exactly with an independently downloaded recovery key. The native
restore preview now holds that recovered file with full applications/settings
scope; no restore was confirmed or server payload validation claimed. Complete
pre-restore settings/app evidence was retained. Current encrypted serial9 state
also has exact Drive ciphertext custody; isolated serial9 decryption is not yet
verified. See the dated inventory observations. Owner SSO MFA remains required
for fresh password login; no local full administrator exists in the complete
user listing. Task 7.2 remains unchecked.

Task 7.2 progress, October 10: independently downloaded UniFi serial-9 encrypted
state and recovery key now pass isolated decryption, wrong-key rejection, source
validation and a normal-TLS read-only plan with exactly six no-op instances,
including the three explicit management DNS records. Canonical state and copied
ciphertext remain unchanged; saved plan is encrypted and temporary key removed.
See `unifi_serial9_independent_state_recovery_2026_10_10` in inventory. Native UDM
restore and whole-workstation-loss acceptance are not established; 7.2 stays open.

Read-only task 7.7 progress on 2026-10-10: a normal TLS handshake to the current
PVE `.190:8006` socket verified DNS identity `pve.localdomain` using the cluster
CA recovered from the independently downloaded configuration archive. The served
leaf exactly matched the recovered original certificate. This proves the original
certificate rollback endpoint; it does not establish `.190` IP identity or public
trust for `pve01.lab.kcd.one`. No credentials were sent or live configuration
changed. See `pve_original_certificate_dns_identity_2026_10_10` in
`inventory/network.yaml`; task 7.7 remains unchecked.

Task 7.6 progress, October 10: the versioned VLAN-aware bridge candidate is now
installed and verified, with filtering 1/PVID 1, unchanged guest configuration
and working USB management. Fedora gateway and normal TLS HTTPS traffic passed
before and after reload; the maintenance rollback was then disarmed. Direct
uncached DNS was not verified because the probe required missing `dig`. Tagged
forwarding, routing/firewall acceptance and management migration remain open.
See `pve_vlan_bridge_activation_2026_10_10` in inventory; 7.6 remains unchecked.

Task 7.7 progress, October 10: matching-name verified TLS reached iDRAC Redfish
through the immutable EE's actual Ansible URI module. OpenManage inventory then
failed because its Requests transport rejects the legacy CN-only certificate.
Actual process-local common-name-compatible TLS controls passed the matching
name and rejected trusted wrong-name and untrusted certificates. No controller
configuration changed; OpenManage integration/export and final trusted names
remain open. See the dated iDRAC observations in inventory.


Group 7 progress on October 11, 2026 UTC: the native TrueNAS SMTP configuration
and owned NOTICE Mail service passed one bounded apply/read-back. ROOT verified
actual personal Gmail receipt of the native test alert and both clearly labeled
synthetic expiry/failure messages, with DKIM/SPF/DMARC pass. The updated native
configuration export was uploaded and normally downloaded through personal
Chrome; independent-key recovery matched every archive member. This is
configuration custody, not a controller restore or workload backup. An actual
native renewal-failure notification trigger remains open, and installed native
SMTP's internal CA/name validation limitation remains documented.

The single corrected legacy iDRAC read-only native query also passed, using the
sole original leaf at the client's fixed container-only CA path after strict
CN/DER precheck. This establishes a scoped TOFU bootstrap transport, not native
hostname rejection, independently authenticated initial identity, or final
management-name certificate acceptance. See the dated observations in
`inventory/network.yaml` and `network/management-access/idrac-certificate-capability.md`.
Tasks 7.2, 7.6 and 7.7 remain unchecked; no new trunk qualification or routed
firewall boundary is claimed by these observations.

Task 7.6 progress, October 12: the paired VLAN 10 direct-USB management
cutover passed within the rehearsed 300-second rollback window. UniFi US24P250
port 5 now uses native `lab-management`; authenticated PVE read-back confirms
USB NIC1 `10.72.10.10/24`, gateway `10.72.10.1`, and the expected MAC. Admin
`.183` reached SSH and normal-CA/name-verified HTTPS. Fedora `.114` was denied
PVE SSH/HTTPS while gateway, WAN HTTPS and direct DNS positive/negative controls
passed. The rollback timer was disarmed. See
`pve_usb_vlan10_management_isolation_accepted_2026_10_12` in inventory. This
accepts the selected management path, not the full task: tagged/uplink and
primary recovery, remaining route/firewall matrix and complete desired/live
reconciliation remain open. Task 7.6 stays unchecked.

Task 7.6 progress, October 13: iDRAC isolation now passes its network boundary
pair. A fresh supported UniFi local backup was downloaded, encrypted with the
existing network key, and decrypted locally for exact byte verification. The
iDRAC static address `10.72.10.11/24` was read back through both RACADM and
independent local IPMI; UniFi's live port table shows the matching MAC on US24P250
port 1 native `lab-management` VLAN 10. Admin `.183` authenticated strict-key
SSH, Fedora `.114` timed out on iDRAC TCP 22/443 with gateway TCP 443 reachable,
and PVE `.10` remained reachable through strict-key SSH. Current issuance-chain
validation passed the live leaf against the workstation's normal root store and
the requested name. The server omits intermediates, so system curl without the
supplied chain still fails issuer validation. The existing DNS record remains
stale; the real one-record OpenTofu update is pending. The iDRAC certificate lifecycle,
remaining route/firewall matrix,
current-source Brocade qualification, real UniFi restore and other 7.2/7.7
criteria remain open. See `idrac_vlan10_isolation_partial_2026_10_13` in
`inventory/network.yaml`; task 7.6 remains unchecked.

## Task 7.2 historical summary

- [ ] 7.2 Capture and recovery-test encrypted off-host Brocade and UniFi configuration backups; prove read-only automation identities against the live firmware/controller. The 2026-10-06 credential readback confirms the supplied Brocade root value is in GNOME keyring and its temporary file is absent, but root is not a dedicated read-only identity. Both direct strict SSH attempts stopped before a command. A later previously authorized root Telnet inspection captured current running/startup output through four pager advances each, with return prompts, version/end markers, and no observed PoE interleaving or command error. Private canonical configurations match byte for byte; see `brocade_telnet_capture_readback_2026_10_06` in `inventory/network.yaml`. Telnet does not verify the SSH host key. A separate network-backup key in GNOME keyring now encrypts the real Brocade running/startup captures and manifest on the workstation; retained ciphertext readback, exact local decryption with the keyring-retrieved key, and wrong-key rejection passed. See `brocade_encrypted_configuration_readback_2026_10_06`. A later existing UniFi Local backup labeled Oct 3, 06:54 downloaded completely as an opaque .unifi file and was encrypted with the separate network key; exact archive decryption and recovered vendor-file hash checks passed. See `unifi_backup_download_encryption_readback_2026_10_06`. A subsequent Owner-triggered Local snapshot at 21:40:48 UTC was downloaded and encrypted, with exact local recovery verified; metadata reports successful Network, Protect, and Innerspace captures plus users and America/New_York timezone. See `unifi_current_backup_readback_2026_10_06`. The opaque payload is not decoded; list size 463742 differs from received file size 463216, with semantics unresolved. The encrypted Brocade and fresh UniFi artifacts were later uploaded to personal Google Drive with source-size and owner-only metadata read-back; connector download materialization failed HTTP 403. Subsequent personal Chrome downloads verified exact remote ciphertext hashes and decryption with expected member hashes using the existing workstation keyring. See `network_google_drive_upload_2026_10_06` and `network_google_drive_recovery_readback_2026_10_06`. The operator then authorized exporting the network-backup key unencrypted beside the artifacts in owner-only personal Drive; a downloaded matching key decrypted both Drive-retrieved artifacts without consulting GNOME Keyring. See `network_google_drive_key_recovery_2026_10_06`. Correct username-then-password local enable authentication through PiKVM reached `headwater#` with the saved root credential on October 7; a read-only command passed and user-exec mode was restored. No reset or credential change was needed; see `brocade_local_enable_authentication_verified_2026_10_07`. The [dedicated privilege-5 account plan](../../../network/brocade/audit-identity-plan.md) now defines desired state, private bootstrap handling, complete fixed-command capture checks and denied configuration-mode acceptance; no account or credential was created. Fresh October 7 reads match running/startup and the prior encrypted configuration member hashes exactly; root is the only account, the proposed audit account is absent and no privilege overrides were present. See `brocade_audit_baseline_readback_2026_10_07`. Vendor-payload validation, device restoration, and dedicated Brocade audit identity remain open. An offline synthetic GPG/AES256 envelope rehearsal passed exact local copy/decryption, wrong-key and damaged-file rejection, and a plaintext-copy negative control; it tested no live capture, device restore, independent destination, or key recovery. See [backup preparation](../../../network/config-backup-preflight/README.md), `inventory/network.yaml`, and [the network plan](../../../docs/networking-plan.md). The [maintenance recovery plan](../../../network/config-backup-preflight/maintenance-recovery-plan.md) now defines separate same-device exercises and rescue/acceptance gates; it has not been executed.


Task 7.6 iDRAC DNS acceptance, October 13: the exact saved, gated OpenTofu
plan updated only `unifi_dns_record.management["idrac01.lab.kcd.one"]` from
`192.168.0.80` to `10.72.10.11`; apply reported zero additions, one change and
zero deletions. The VLAN 10 gateway and workstation resolver both returned
`10.72.10.11`, and named Redfish HTTPS returned 200 with peer verification
enabled using the current issuance chain and normal workstation root store.
The post-apply plan reported no changes. See
`idrac_vlan10_isolation_partial_2026_10_13` in `inventory/network.yaml` and
[the cutover sheet](../../../network/management-access/idrac-vlan10-plan.md).
This accepts the iDRAC isolation slice only; current-source Brocade qualification
and the remaining routed matrix keep Task 7.6 open.

Task 7.6 PVE IPv6 boundary failure, October 13: a fresh pinned SSH probe from
Fedora VM 100 read its ULA and direct route to `fd69:3d03:d12e:428e::/64`, then
connected to the PVE `vmbr0` ULA on TCP 22 and 8006. Independent strict-key PVE
read-back confirmed router-advertised ULA on `vmbr0`, `disable_ipv6=0`,
`accept_ra=1`, `autoconf=1`, and IPv6 listeners on both management services.
The `ifupdown2` parser accepted a read-only candidate with `disable-ipv6 yes`
on `vmbr0`; no configuration was changed. This disproves dual-stack PVE
isolation despite the valid earlier IPv4 denial. Close the path using a
versioned host-network change with the USB management route and independent
console held, then repeat Fedora denial and admin positive-control probes.
See `pve_fedora_ipv6_management_path_failed_2026_10_13` in
`inventory/network.yaml`.

Task 7.6 current-source R8 proof strengthening, October 14: the fixed full-trunk
cycle now captures and validates a second source-bound guest proof after the
inverse and exact switch restoration, tied to the final observation. A rejected
restored-state proof leaves pending custody in place. The complete focused
`test_empty_vlan_cycle.py` suite passed (210 tests); Python review found no
correctness or security blockers, and the runner/resident source pins matched.
This is synthetic qualification evidence only; it does not close the live
current-source operation or primary-link acceptance. See the
[qualification plan](../../../.planning/docs/native-trunk-qualification.md).

Task 7.2 current UniFi backup custody, October 14: the visible UDM SE local
backup manager showed the newest row as `Oct 14, 02:39` in New York time, with
People, Network, Protect, InnerSpace and UniFi OS Settings scope. The native
481,824-byte `.unifi` file was encrypted with the network recovery key and
uploaded to the existing owner-only personal Drive folder. A normal Chrome
download matched the remote ciphertext exactly, and a separately downloaded
Drive recovery key decrypted it to the exact native source. See
`unifi_post_cutover_full_scope_backup_custody_2026_10_14` in
`inventory/network.yaml`. Payload decoding, Safe Mode effects, real restore and
post-restore acceptance remain open; Task 7.2 is not complete.

Task 7.6 current-source live baseline, October 14: the exact pinned Brocade EE
and current R8 observer read firmware `08.0.30uT7f3`, matching running/startup
hash `01b4a646…a327eff`, and all six R8 VLAN tables. The current-source
membership validator compared the live tables with the accepted October 12
baseline and exact current R8 configuration; all memberships matched. Private
evidence is
`~/.cache/agent-scratch/m7-r8-baseline-mewMEk/r8-current-observation.json`,
SHA-256 `87ca09a0ba67ca836a5ddf2713601a37603365cb6b74330bc2e918b36490e4c4`.
This is a refreshed live baseline, not write/inverse qualification or live
admission. A separate fixed 10-second no-input PiKVM capture at 07:46 UTC
completed and cleaned up, but saw two PoE errors/resets and no prompt marker;
current privileged serial control remains unverified. See
`brocade_r8_live_baseline_readback_2026_10_14` and
`pikvm_no_input_stream_check_2026_10_14` in `inventory/network.yaml`.

Task 7.6 R8 preflight consumer correction, October 14: the resident previously
accepted a claimed semantic-success boolean and configuration hashes without
checking the six VLAN table contents. Schema 2 now carries the full current
source observation. Before opening a writer session, admission validates the
observation with the pinned configuration parser, checks running/startup against
the accepted baseline, parses every VLAN table and compares its membership with
the baseline configuration, verifies the primary-down/standby-forwarding
interface state, and checks current observation source bindings. Regression
tests reject stale source bindings and changed table contents even with the
capture hash unchanged. The integrated resident, observer, full-trunk cycle and
guest-proof suites passed 744 tests in 67 seconds (16 fork-related deprecation
warnings). A subsequent timezone-aware timestamp guard passed its focused
consumer regression; Ruff lint/format and the resident source-pin check passed.
This is offline implementation evidence only: no switch command or live
qualification ran, and 7.6 remains open. See
[`native-trunk-resident.py`](../../../network/config-backup-preflight/native-trunk-resident.py)
and its focused tests.


Task 7.7 external management exposure refresh, October 14: `api.ipify.org`
returned `redacted-wan-ipv4`, matching the address displayed by the authenticated
UDM SE WAN1 dashboard. Three external vantage points (Los Angeles, Zurich and
Viana) timed out on TCP 22, 443 and 8006 to that IPv4 address, while each
connected to the Google TCP/443 positive control. Fresh strict-host-key PVE
readback showed only IPv6 loopback and no IPv6 route. Strict-host-key RACADM
readback at the current iDRAC address confirmed IPv6 disabled with no address
or gateway. No configuration changed. Check-Host's documented asynchronous
TCP probe API was used: https://check-host.net/about/api. These checks establish
current tested-path unreachability, but an earlier October 14 round had one
inconsistent TCP/443 connection that did not identify its service. Effective
upstream/WAN policy and that historical response remain unresolved; task 7.7
stays open. See `external_management_exposure_readback_2026_10_14` in
`inventory/network.yaml` and the private receipt linked there.


A bounded authenticated `unifi.ui.com` revisit after the external probe loaded
the current UDM SE Network dashboard and reconfirmed the WAN address. It did not
reach the effective WAN firewall/NAT policy view; no settings or backup/restore
controls were activated. A fresh screenshot shows the dashboard with no restore
dialog visibly open. This does not resolve the earlier TCP/443 discrepancy or
identify the effective upstream policy. See the private screenshot and the
`external_management_exposure_readback_2026_10_14` inventory record.

M7 checkpoint reconciliation, October 14: current goal and task summaries now
account for existing acceptance evidence without closing tasks. Brocade's
privilege-5 read-only identity acceptance is recorded in
`brocade_stable_audit_and_drive_recovery_2026_10_09`; its use is refreshed by
the current-source R8 read in `brocade_r8_live_baseline_readback_2026_10_14`.
Task 7.2's remaining identity evidence is UniFi server-side write denial; no
write request was sent. The 07:06 authenticated UDM Firewall Zone Matrix and
All Policies readback found four 443-matching rows, none in the external zone,
with External-to-Internal `Allow Return (3)`; see
`unifi_wan_firewall_443_policy_readback_2026_10_14`. Together with the 08:03
external TCP timeouts, this is partial 7.7 evidence. It does not explain the
earlier single-node 443 connection or identify upstream/NAT behavior. Tasks
7.2, 7.6 and 7.7 remain unchecked.

Task 7.6 live prerequisite refresh, October 14 at 08:12 UTC: the fixed
current-source PiKVM screen capture completed over strict pinned SSH, retained
256 bytes, recorded four PoE-related lines (two errors and two resets) and no
prompt marker, sent no serial
input, and removed its source stage. Its private receipt is under
`inventory/local/pikvm-screen-capture-invocations-2026-10-09/invoke-d97_721u/`;
inventory key `pikvm_no_input_stream_check_2026_10_14_0812` records the
sanitized result. The capture hash matches the prior 07:46 sample, so this does
not qualify command control; no R8 cycle was admitted. A read-only `ip`/`wg`
check found no workstation WireGuard interface or tunnel route, so this host
cannot supply the approved VPN client path for 7.7. No task acceptance changed.

Task 7.7 WAN IPv6 dashboard readback, October 14 at 08:16 UTC: the authenticated
UDM SE dashboard shows an `IPv6 Detected on WAN1` notice and an `Enable` control,
but no WAN IPv6 address or prefix. The read-only rendered screenshot is
`unifi_wan_dashboard_ipv6_availability_readback_2026_10_14` in inventory; its
mode is 0600. This establishes ISP IPv6 availability only. It does not establish
current WAN IPv6 configuration, effective IPv6 firewall policy, or external
reachability. Existing strict-key PVE and RACADM reads show no configured IPv6
endpoint path. No IPv6 enable action or other controller change occurred; 7.7
remains open.


Task 7.7 WAN IPv6 address readback, October 14 at 08:20 UTC: the authenticated
`unifi.ui.com` Network > Settings > Internet page showed WAN1 (`AT&T Internet`)
Online with IPv4 `redacted-wan-ipv4` and IPv6 Address `-`. The sanitized page-text
receipt is `inventory/local/unifi-wan-ipv6-readback-2026-10-14/readback.json`
(SHA-256 `e76e7cc0d4e2423a5e7e3ed753e03cd8ad97e6aa9c0725f31487288b40d90788`,
mode 0600). Two screenshot attempts timed out in the Chrome debugger; no
screenshot was retained for this settings view. No controller setting changed.
This establishes no IPv6 address assigned to WAN1 at read time, but not effective
IPv6 firewall policy or public reachability, and does not explain the earlier
inconsistent IPv4 TCP/443 result. Task 7.7 remains open.


Task 7.7 PVE management DNS refresh, October 14 at 08:24 UTC: a fresh
read-only query still returned `192.168.0.190` for `pve01.lab.kcd.one` from
both gateway `192.168.0.1` and workstation NSS; AAAA was NODATA. A normal-TLS
request to that hostname explicitly resolved to PVE `10.72.10.10` returned
HTTP 200 with TLS verification result 0. The owner-only private receipt is
`inventory/local/pve-management-dns-readback-2026-10-14/current.json` (SHA-256
`52b1a7a64fd184e7eec6cd9ee2090a7c325775ef9e1fe6fb7b5ca0c28f8bc2bc`, mode
0600). No controller setting changed. The exact saved-plan update remains
blocked on authorization to replace the stored Owner API key after its prior
HTTP 401; the existing exact-plan gate admits only the PVE A-record update.
Task 7.7 remains open.


## October 16 authorized R8 attempt — failed, exact restoration verified

The operator authorized one immediate unsaved R8 cycle. Fresh admission passed;
operation `e8a53069…` failed after command14 was acknowledged. Raw capture replay
proves its exact expected configuration and unchanged startup, but primary
changed Down→Up/Listen→Up/Forward at 10G. The primary-down operational guard
rejects all three captures. Automatic inverse used the same guard before its
first recovery row and sent no inverse. The terminal retained only `Rejected`;
the detailed exception chain is reproduced, rather than directly logged.

Inverse-only recovery restored VLAN10 and stopped on Up→Down. A separately
reviewed remaining-inverse adapter preserved that six-row chain, all original
custody/source checks and exact configuration/VLAN checks, allowing either exact
primary carrier state for restoration only. At 15:35:20 restoration reached
original `01b4a646…` running/startup. Independent pinned-EE audit at 15:35:55
verified full configurations, six VLAN tables, actual tag/PVID and unchanged
active standby/uplink. Primary is again Down. Pending remains unchanged; original
and recovery hash chains verify. No save, qualification retry or task closure.
See [diagnosis](../../../.planning/docs/r8-authorized-attempt-2026-10-16.md) and
`inventory/local/m7-r8-authorized-now-2026-10-16/`.
