# UniFi control plane

OpenTofu owns supported UniFi networks, WLANs, DHCP, DNS, and firewall policy.
AAP owns controller backup, health checks, workflow approvals, and orchestration
around plans and applies.

## Selected provider

The operator selected the community 0.59.0 provider with the maintained
[WLAN null-plan patch](provider-patches/README.md).
[ADR 0016](../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md)
records that decision and its ownership exclusions. Keep the distribution
project-scoped and verify its source, patch, tests, and binary checksums.
Persistent state recovery, imports, and adopted-resource no-change plans remain
Task 7.3 acceptance gates.

## Provider compatibility gate

The original
[`paultyng/unifi` provider](https://github.com/paultyng/terraform-provider-unifi)
is archived. Two candidates to test are the
[`BadgerOps/unifi` Integration API provider](https://registry.terraform.io/providers/BadgerOps/unifi/latest/docs)
and the
[`ubiquiti-community/unifi` provider](https://registry.terraform.io/providers/ubiquiti-community/unifi/latest/docs).
Before adding provider code:

1. Record the controller product, application version, network-device firmware,
   API capabilities, and authentication methods.
2. Compare a current Integration API provider with the active community fork
   for the specific objects this lab uses.
3. Use a dedicated least-privileged identity or API key and test only read
   operations.
4. Record the chosen provider, version, unsupported resources, and upgrade test
   in an ADR update.

## Import-first adoption

The [2026-10-06 provider preflight](provider-compatibility.md) records signed
installation and offline schema checks for the two candidates. The operator
subsequently selected the maintained community patch in ADR 0016. Candidate
checks do not satisfy persistent import or adopted-resource no-change gates.

The [field fidelity record](provider-field-fidelity.md#disposable-default-import-plan)
also contains a successful disposable Default-network import plan: one planned
import, zero updates, no apply, and no persistent state. The
[import fixture](import-preflight/README.md) preserves the observed configuration
and exposes duration normalization before adoption. This single-object probe
does not replace the real backend, recovery, and remaining-object gates.

Create a dedicated UniFi root and state backend. Export the current object list,
map stable controller IDs to resource addresses, import one resource class at a
time, and reconcile configuration until `tofu plan` reports no changes. Review
any field that the API omits or normalizes before suppressing drift. Only then
make a bounded desired-state edit.

Keep controller backups independent of OpenTofu state. A syntactically valid
plan does not prove traffic policy: every firewall, VLAN, DHCP, DNS, or WLAN
change needs API read-back plus permitted and denied path tests.

The [prepared OpenTofu root](../../tofu/unifi/README.md) separates the real
UniFi backend and encryption alias from Proxmox and the disposable fixtures.
The Default network and existing WLAN are now persistently adopted with a
verified whole-root no-change plan and unchanged retained controller fields.
Actual Drive ciphertext/key recovery passed for the current two-resource state,
with baseline inputs reconstructed solely from recovered state and a normal-TLS
whole-root no-change plan. Task 7.3 passed independent acceptance. Separate
Drive package/key recovery verified the frozen configuration and provider.
These checks retain local runtime/audit-credential prerequisites and do not
prove full workstation-loss recovery or traffic policy; see the managed root
for dated evidence and remaining Group 7 gates.
