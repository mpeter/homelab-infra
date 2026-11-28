# Patched-provider adoption plan

Use the accepted cumulative `0.59.0+homelab.2` package, its retained mirror and checksum
lock, and the separate encrypted `tofu/unifi` backend. Provider selection is
settled by [ADR 0016](../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md).
Task 7.3 passed independent acceptance on 2026-10-07. Adoption records existing configuration in state; it
precedes the VLAN, policy, DNS and VPN changes in later tasks.

## Verified first object

On 2026-10-07, the exact reviewed saved Default-network plan imported one
resource with zero additions, changes or deletions. The subsequent encrypted
plan passed the no-change gate. Fresh scoped API reads matched the retained
controller fields before and after. A fresh Drive state/key restore also
passed for this one resource, including wrong-key rejection and no-change
plan; local configuration/package/audit credential inputs were reused. The
first failed isolated attempt remains recorded. This is not an API write audit or proof
of effective traffic policy. Dated inventory and private receipt provenance
are linked from [the managed root](../../tofu/unifi/README.md).

## Existing-object scope refresh — 2026-10-07

A fresh normal-TLS read under `homelab_audit` returned four network objects
and one WLAN. IDs and observed fields are private in
`inventory/local/unifi-wlan-adoption-2026-10-07/scoped-network-wlan-observed.json`.
No secret fields were retained or controller configuration changed.

| Existing object class | Count | Adoption disposition |
| --- | --- | --- |
| Corporate Default network | 1 | Already adopted; retain its no-change result while expanding the root. |
| WLAN attached to Default | 1 | Adopted by state-only import; associations and unmanaged null passphrase fields preserved. |
| WAN networks | 2 | Preserve existing WAN behavior outside `unifi_network` adoption. |
| Remote-user VPN network | 1 | Preserve existing VPN behavior outside `unifi_network` adoption; remote-administration work remains Task 7.7. |

The pinned network resource accepts configured purposes only `corporate`,
`guest` and `vlan-only`; its list implementation filters the same three.
WAN and remote-user-VPN are therefore outside this resource's supported
configuration purposes. This is a source-backed resource limitation, not proof
that another provider resource cannot represent some VPN configuration. The
observed `attr_no_delete` flag alone does not establish ownership: Default
also carries it. The same scoped refresh returned six zones, all with `default_zone: true`
and built-in `zone_key` values, and 64 policies, all explicitly `predefined: true`.
There were no non-default zones or non-predefined policies in these complete
collection responses. Retain these controller baselines outside custom-resource
adoption under ADR 0016; network membership stays owned on the network side.
Absent policy edit/delete flags do not prove mutability or immutability.
Private provenance is `scoped-zone-policy-observed.json` beside the network/WLAN
receipt. This snapshot does not prove later zone-pair ordering or traffic behavior.

Source: [pinned network schema and list implementation](https://github.com/ubiquiti-community/terraform-provider-unifi/blob/0b36e14d0f857571e53278a485d9714f71c12123/unifi/network_resource.go).

## Remaining sequence

1. Completed for Default and WLAN on 2026-10-07; repeat whenever adoption changes state.
   Recover the newly adopted encrypted state and dedicated key from the
   approved personal Drive custody into an isolated backend. Verify resource
   identity, wrong-key rejection and a reviewed no-change plan. Preserve the
   actual backend; distinguish downloaded recovery inputs from local package,
   configuration and controller credentials used for this test.
2. Completed scoped network/WLAN/zone/policy enumeration on 2026-10-07; refresh before further adoption. Enumerate every existing object,
   retain IDs and relevant fields privately, and record the ownership decision
   for each. The prior capture contained four networks and one WLAN; refresh
   these counts before expanding the root. Controller-owned WAN objects and
   predefined policies require explicit ownership assessment rather than
   automatic import.
3. Completed the existing WLAN preparation and expanded gate on 2026-10-07,
   using the patched null-plan behavior. Preserve the existing associations,
   security fields and unmanaged null passphrases. Do not substitute invented
   secret values or `ignore_changes`. Extend the saved-plan gate and its
   negative cases to accept only the already-adopted Default no-op plus the
   exact expected WLAN no-op import, rejecting all other actions and unknowns.
4. WLAN saved-plan review, state-only adoption, retained-field read-back and
   whole-root no-change verification passed on 2026-10-07. Current-state Drive
   ciphertext/key recovery and recovered-state-only baseline reconstruction passed. For any further adoption, review the encrypted saved
   plan against fresh observations, exact source,
   provider, key and starting-state bindings. Adopt only that saved artifact
   when its state-only gate passes. Compare scoped controller read-back, verify
   a whole-root no-change plan, and repeat independent recovery for the new
   state. A changed field, unknown or unexpected resource stops adoption for
   diagnosis; do not apply an update to make import succeed.
5. The selected supported, operator-owned scope is complete. Repeat when new
   objects enter scope. Document each
   excluded object and its reason. Preserve controller-owned predefined
   firewall policies: the provider does not preserve their ownership flags.
   Accept Task 7.3 only after the selected existing-object scope, actual
   backend locking, dedicated key custody, recovery and whole-root no-change
   evidence are complete.

Controller changes remain separate from adoption. Before later network writes,
use current configuration backups and the tested rescue path in the
[maintenance recovery plan](../config-backup-preflight/maintenance-recovery-plan.md).
Firewall ordering and allowed/denied path tests remain implementation gates;
provider schema coverage and no-change plans do not establish traffic behavior.
Commit, push and PR the milestone after all Group 7 acceptance gates pass.

## Recovering private baseline inputs

The [recovery helper](recovery-inputs/README.md) reconstructs the four variable
inputs from exactly the adopted Default network and WLAN in decrypted state.
The 2026-10-07 local comparison matched retained inputs after normalization of
the two WLAN sets, with unchanged state and root sources. It used the existing
local key, made no controller calls and retained no raw state JSON. The later
20:24 UTC Drive restore reconstructed these inputs solely from recovered state
and passed a normal-TLS whole-root no-change plan. It does not recover credentials
or the pinned provider package. Package recovery is a separate verified check
in the managed-root documentation; full workstation-loss recovery remains unproven.
