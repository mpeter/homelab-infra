# R8 qualification packet — October 16

## Observable result and scope

Qualify the current-source unsaved trunk cycle once: temporarily remove and
restore only primary Brocade port `1/2/2`'s selected VLAN/native membership.
Require source-bound guest connectivity proof both while held and after exact
restoration. Running and startup must finish at accepted canonical SHA-256
`01b4a646e764f2874a2310b7e0efd1622f779f230d1d77a41a176b720a327eff`.
Do not save, move the active bond member, repair the primary cable, or change
UniFi. Primary remains down; standby `nic5` / `1/2/6` must remain forwarding.
Success qualifies this automation path, not primary redundancy or all of 7.6.

## Actual preparation evidence

- 10:32:01–33 UTC: existing fixed PiKVM helper completed `show version`, with
  Brocade version output and `headwater#` prompt. PoE diagnostics are still
  interleaved. Capture cleanup and source cleanup pass; no capture pending marker
  retained. Ethernet bypasses Brocade by operator confirmation, but still depends
  on UniFi. No dead-UDM rescue or outage-exclusion test is claimed.
- 10:32:53 UTC: actual current PVE parent collector passes; active member `nic5`,
  USB management/default route through `10.72.10.1`, accepted VM100 configuration
  and running guest. The local active R8 pending slot is absent.
- 10:33:20–26 UTC: actual `r8_current_observation.observe` in the pinned EE
  captures running/startup, six VLAN tables and interface state. Raw captures and
  source bindings verify. This replaces the generic collector as the actual
  current-source observation input.
- 10:34:28 UTC: resident `validate_r8_preflight` accepts the assembled schema-2
  component receipt, including its semantic VLAN/operational checks. No live
  candidate was invoked. Machine validation does not establish every operational
  prerequisite or authorize a write.

Private evidence: `inventory/local/m7-r8-current-admission-2026-10-16/` and
`inventory/local/m7-r8-admission-2026-10-16-readonly/`.
The observation expires after ten minutes; this packet is not a reusable live
admission receipt.

## Before execution

1. Operator explicitly authorized one R8 run now, overriding 00:00–05:00 for
   this attempt. Preserve the one-attempt and unsaved-operation scope.
2. Current native recovery backup is bound to the accepted R8 state as of
   12:49 UTC: a fresh 1,790-byte firmware-native startup export canonicalizes to
   `01b4a646…`. Owner-only Drive ciphertext readback and decryption with the
   existing independently recovered key pass; both encoded account definitions
   match the previously restore-tested post-bond point. Ciphertext SHA-256:
   `3cdf42da0af330eccfe8c1b4f0595dc71a4ab2a0cfbfe7f2afabe2d2072ddbef`.
   Private receipts: `inventory/local/m7-current-native-backup-2026-10-16/`.
   Receiver/filter/plaintext cleanup passes. This new point was not imported or
   reboot-tested. Recheck that the saved configuration has not changed before
   relying on this artifact for a later run.
3. Refresh current-source observation, paired PVE sample, actual rescue console
   and pending custody immediately before the run. Assemble the schema-2 receipt
   only from those actual checks, then run the existing validator.
4. Use the current resident's explicit CLI, not historical R4/R9 launchers:
   `native-trunk-resident.py --r8-full-trunk --pin <accepted-private-pin>
   --preflight-receipt <fresh-private-schema-2-receipt>`.
   Use the existing source-pinned workstation resident and private credential
   channels; credentials must never appear in argv or logs. The separate
   admission observation runs in the pinned EE. The resident itself uses the
   workstation SSH/sshpass tools and performs its own source-bound observations;
   its expected-image field does not attest to container execution. Existing optional
   `--pve-credential-fd` carries the PVE credential through a private descriptor.

The existing resident bounds the operation to 1,800 seconds with an inverse
reserve. Preserve ambiguous outcomes and pending custody; do not replay forward
commands or clear a marker to get another attempt. A failed held or restored
guest proof does not qualify the cycle. Reassess against the retained failure
before any further change.

## Proof required at completion

Retain actual per-command observations, held and restored guest proofs, source
closure, complete running/startup and six-VLAN restoration, durable semantic
acceptance and exact owned-pending cleanup. Independently read back PVE/guest
health and the switch. A successful process exit alone is insufficient.

## Attempt outcome supersedes preparation

The operator's immediate timing override was used for one failed attempt.
Primary carrier changed from Down to Up during membership removal, and the
shared qualification/recovery operational guard rejected it. Pending custody
remains retained; no repeat qualification is authorized by the consumed
one-attempt scope. See [the failure and restoration record](r8-authorized-attempt-2026-10-16.md)
and current handoff for exact recovery status. Preparation observations above
are historical and must not be reused as current admission.
