# UniFi provider preflight — 2026-10-06

Current persistent adoption status and the remaining sequence are recorded in
[the patched-provider adoption plan](adoption-plan.md). The dated experiments
below retain their original scope and limitations.

The operator subsequently accepted maintaining the versioned WLAN null-plan
patch on community 0.59.0; see
[ADR 0016](../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md)
and the [distribution workflow](provider-patches/README.md). The dated
experiments below preserve their original limits. Provider selection is now
resolved. Task 7.3 later passed on 2026-10-07 with real protected state,
persistent adoption, current-state Drive recovery and whole-root no-change
acceptance; see the adoption plan for that dated evidence.

At this experimental checkpoint, Task 7.3 remained open. The initial preflight tests provider distribution and
schema coverage without controller access. Later sections record scoped live
reads and a disposable import-block plan, without configuring the controller,
creating persistent managed state, performing a persistent import, or applying
a change. These limited tests do not prove full compatibility with the
observed UDM SE / Network 10.6.106 controller.

The registry version APIs were queried on 2026-10-06. Both candidates installed
as signed releases in separate disposable roots under OpenTofu 1.13.0;
`tofu validate` and `tofu providers schema -json` succeeded.

| Candidate | Tested distribution | Schema resources relevant to the plan |
|---|---|---|
| Community fork | `registry.opentofu.org/ubiquiti-community/unifi` 0.59.0 | `unifi_network`, `unifi_wlan`, `unifi_client`, `unifi_dns_record`, `unifi_firewall_zone`, `unifi_firewall_policy`; also exposes VPN and WireGuard resource types |
| Integration API | `registry.terraform.io/badgerops/unifi` 0.3.1 | `unifi_network`, `unifi_wifi_broadcast`, `unifi_dhcp_reservation`, `unifi_dns_policy`, `unifi_firewall_zone`, `unifi_firewall_policy` |

BadgerOps was absent from OpenTofu's default registry at this check. Its
explicit Terraform Registry address installed successfully. The community
schema exposes API-key and username/password options; the Integration API
schema requires an API key and URL. Schema presence does not prove field
semantics, effective permissions, import fidelity, or drift behavior.

Run the reproducible distribution/schema check from the repository root:

```sh
bash network/unifi/check-provider-schema.sh
```

The script requires `tofu`, `jq`, registry access, and writable task scratch.
It cleans up its own temporary roots. Its exact version pins are experiment
inputs, not a selected production provider or a production state lock.

## Read-only UI API evidence — 2026-10-06

Original browser response bodies from the authenticated UI show HTTP 200 reads
for the legacy `rest/networkconf` and `rest/wlanconf` routes under site
`default`. The responses dated 13:04:33 EDT contain four network objects and
one WLAN. The Default network's DHCP pool, lease, domain suffix, guarding, and
conflict detection match inventory; its API gateway CIDR normalizes to the
recorded subnet. The WLAN references the Default object's ID and reports
`wpapsk`, `wpa2`, and bands `5g`/`2g`. Stable IDs and original values are
retained only in the allowlisted private evidence linked from
`inventory/network.yaml` under `ui_api_body_inspection_2026_10_06`.

A fresh UI navigation also captured 64 enabled predefined zone policies and
six zones through the v2 UI API. This identifies the observed firewall model;
it does not establish provider field mapping, effective packet behavior, or
the separate Integration API surface. The sole legacy port-forward object
reports `enabled=false` in its 13:04:33 response. No credential headers or
secret-bearing object fields were retained. No provider was configured, API
write attempted, object imported, or state created.

These reads use the existing interactive session. Dedicated read-only
automation permission, trusted local endpoint identity, Integration API
capability, import fidelity, and no-change acceptance remain unverified.

## Controller Integration API discovery — 2026-10-06

The controller-presented documentation is titled `UniFi Network API
(10.6.106)` and describes API-key authentication. Its application-info response
sample says `9.1.0`; that sample is not a live version read-back. The private
capture is `inventory/local/unifi-api-2026-10-06/controller-api-docs.txt`.

The documented base path is `/proxy/network/integration/v1`. Read endpoints
include `/info`, `/sites`, and, beneath `/sites/{siteId}`, `/networks`,
`/wifi/broadcasts`, `/firewall/zones`, `/firewall/policies`, and `/dns/policies`.
The site-list ID and site path parameter are typed as UUID. Do not substitute
the legacy UI site name `default` for this identifier.

The Integrations screen displayed `API Key (0)`. Opening its creation form
showed Name, Description, and Expiry fields; no permission selector was observed
in that form. It was cancelled without entering values or creating a key. The
People screen displayed one Owner; no dedicated automation identity was
observed there. Its empty Add New Person form was closed without submission.
These observations do not establish that read-only keys are unsupported, or
that keys inherit the creator's permissions. The inspected authentication
documentation does not resolve either question.

A subsequent unsaved administrator-form inspection exposed Custom permissions:
Network offers Full, Hotspot, View, and None; Management & People offers Full,
View, and None. Selecting Network View and Local Account Only in the draft
revealed Username and Password fields. No values were entered and the form
was closed without submission. Private role-option captures accompany the
controller documentation. This establishes visible account controls, not
runtime API authorization.

The proposed audit account uses Local Account Only, Network View, and None for
Management & People and every other application, with endpoint-bound credentials
stored outside Git. Custom permissions initially defaulted to Full, so every
application must be explicitly inspected and read back before submission.
Confirm whether the scoped account can issue a suitably restricted API key;
if it cannot, document the limitation rather than silently using an Owner key.
Do not send an invitation or grant extra management privileges merely to make
the provider work.

The next live compatibility test needs a verified local TLS endpoint and an
identity whose effective read-only permission is established. Then read
`/info`, enumerate all `/sites` pages, bind the actual site UUID, and compare
its network, WiFi, zone, policy, and DNS reads with the existing inventory.
Record response provenance and stable IDs privately, excluding credentials and
secret-bearing fields. Verify write denial with a documented non-mutating
permission check; do not issue a real configuration write as a negative test.
Provider selection, state initialization, import, and no-change acceptance
remain pending. No Integration API request was made during this discovery.

## Verified endpoint and unauthenticated reads — 2026-10-06

At 17:30:29 UTC, the observed browser `id.ui.direct` hostname resolved to and
connected to the inventoried gateway. Python's default trust store verified the
certificate chain and hostname without a TLS exception. The connection used
TLS 1.3; the Let's Encrypt YR2 certificate expires November 20, 2026. Exact
hostname, peer address, SANs, and certificate fingerprint are retained privately
in `tls-identity.json`, with sanitized inventory provenance.

At 17:30:56 UTC, credential-free GETs to the documented `/info` and `/sites`
endpoints each returned HTTP 401 with JSON content type and no redirect.
`integration-unauthenticated.json` retains response status, Date, and body hash;
no headers containing credentials or response bodies were saved. No controller
change occurred. This verifies the endpoint's current TLS identity and observed
authentication rejection. It does not verify authenticated reads, effective
read-only permissions, provider compatibility, or import fidelity. The bare-IP
endpoint and TrueNAS certificate identity are separate unresolved checks.

Use this verified hostname for the next scoped-identity test, rechecking its
resolution and TLS before sending credentials. The earlier discovery's
unverified TLS flag describes that earlier observation, not this later result.

## Audit identity bootstrap — 2026-10-06

The versioned [audit identity](audit-identity.yaml) was bootstrapped through the
existing Owner's People UI after confirming only the Owner was listed.
`homelab_audit` is local-only, with Custom Network View and None for Management
& People, Protect, Access, and InnerSpace. The email field was left empty;
no invitation was requested. Reopening the new identity confirmed every listed
permission and local-only setting. The existing Owner remains present. A
random password was stored and re-read in GNOME keyring without printing it.
The private read-back capture and hash manifest are linked from inventory.

This changes audit-identity metadata only. No network configuration, API key,
provider state, or import changed. Authenticated login, effective write denial,
and API-key capability are still to be tested. The earlier cancelled discovery
forms remain historical evidence; their no-person-created flags do not describe
this subsequent bootstrap. Before any further account mutation, inspect its
current state rather than recreate or broaden it.

## Scoped login and permission read-back — 2026-10-06

The audit account logged in through the verified hostname after a fresh TLS
check. Original `/api/users/self` JSON identifies `homelab_audit`, local-only,
Custom role, `network.management: ["readonly"]`, permission mask 0, and
`hasUpdateAndInstallPermission: false`. Only those fields were retained in
`audit-self-allowlisted.json`; headers and unrelated user fields were excluded.
The settings UI made successful legacy network/WLAN GETs and showed disabled
write controls. Their original bodies were inspected transiently (four networks,
one WLAN), but were no longer available for retention after navigation; the
later self response and prohibited-page capture remain hashed evidence.

Navigating to Integrations returned Access Prohibited. No key was created and
no extra permission was granted. This prevents self-service API-key creation
through the observed UI; it does not prove whether an Owner-created key can be
scoped to this identity. Server-declared readonly permissions and disabled UI
controls do not prove write denial at every endpoint. No network write was
attempted. Next, test the community candidate's username/password read path
against this identity without managed state, import, or apply. Keep Integration
API compatibility unresolved unless suitable scoped-key semantics are verified.

## Community provider live data read — 2026-10-06

The [data-only fixture](read-preflight/) passed signed provider initialization,
validation, and a live Default network read under OpenTofu 1.13.0 with community
0.59.0 and `homelab_audit`. At 17:41:37 UTC the plan completed with zero additions,
changes, imports, removals, or forget actions. No managed resources, state,
saved plan, import, or apply were created. Only allowlisted JSON event results
were retained privately. A data-read `apply_complete` event is emitted during
plan; it is not evidence of an apply command.

Pinned provider source commit `0b36e14d0f857571e53278a485d9714f71c12123`
and SDK 1.36.0 commit `c4ab115a9459151608ec85283b5e19c15223c410` were reviewed
before credentials. This call path probes the root, authenticates with a session
POST, and reads the full site network list by GET, selecting Default locally. SDK API-style discovery errors are
ignored by its constructor; the experiment therefore required a credential-free
unredirected root HTTP 200 before authentication. TLS remained verified, API-key
and cloud overrides were cleared, and inherited logging was disabled. Full plans
were not retained because computed fields can contain unmarked account data.

This is limited live compatibility evidence for the Default-network data
source. It does not select the final provider or establish imported-resource
no-change acceptance. The source has no WLAN data source; WLAN and firewall
resource field fidelity need their own tests within the remaining adoption gates.

## Disposable state encryption rehearsal — 2026-10-06

The [offline state fixture](state-preflight/) passed under OpenTofu 1.13.0.
Its state used an encrypted envelope; the saved plan decoded with the correct
key; state and saved-plan reads both rejected a wrong key with decryption
errors. A byte-identical ciphertext copy restored into a fresh local working
directory produced a no-change plan. Review findings about inherited data paths
and weak wrong-key assertions were corrected before the passing rerun.
Sanitized results and fixture hashes are retained privately in
`inventory/local/unifi-api-2026-10-06/state-encryption-rehearsal.json`.

This tests the encryption pattern with a disposable built-in resource only.
It does not establish real UniFi state, concurrent locking, persistent key
custody, independent recovery, imports, or an adopted-resource no-change plan.
At this experimental checkpoint, Task 7.3 remained open.

## Disposable local lock contention — 2026-10-06

The state fixture now holds the local backend lock with a live OpenTofu console
process. A second plan against the same backend was rejected with a state-lock
error. Exiting the holder removed the lock, and the next plan reported no
changes. The complete encryption and local-copy recovery checks also passed
again on this revision; independent review found no remaining issues in scope.
Sanitized results and hashes are retained privately in
`inventory/local/unifi-api-2026-10-06/state-lock-rehearsal.json`.

This proves concurrent-process locking for the disposable local pattern on this
workstation. It does not prove cross-machine coordination or the eventual
production UniFi backend. Persistent key custody, independent recovery, resource
field fidelity, imports, and adopted-resource no-change acceptance remain open.

## Live field comparison and zone read — 2026-10-06

The [field fidelity comparison](provider-field-fidelity.md) records ten passing
live comparisons/presence checks from scoped network/WLAN GETs and the pinned
resource mappings. WPA mode and encryption are explicitly supported; the
observed values are `wpapsk`/`wpa2`/`ccmp`. The gateway host address must be
preserved when converting inventory subnet evidence to configuration.

The expanded data-only fixture read Default plus Internal and External zones
successfully at 17:58:28 UTC. Initialization, validation, and plan returned zero;
no diagnostics, managed changes, persistent state, import, or apply occurred.
Private evidence is `community-zone-read.json`. This tests zone GET compatibility,
not policy writes, full field fidelity, or adopted-resource no-change behavior.

## Policy ownership and proposed selection — 2026-10-06

Fresh scoped policy GETs retained three External-to-Internal representatives
matching the prior capture, plus the Internal-to-Internal Allow All baseline.
There are 64 enabled predefined policies and six zones at this observation.
Source review found supported traffic-match fields but missing controller
ownership flags and computed-only ordering. See the [field comparison](provider-field-fidelity.md).

[ADR 0016](../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md)
proposes community 0.59.0 with predefined-policy exclusions and explicit ordering
and effective-boundary gates. It remains proposed pending resource adoption and
no-change evidence. No policy import, update, deletion, packet test, or final
provider selection occurred. Persistent state/key recovery destination is still
an operator decision; safe disposable compatibility preparation may continue.

## Disposable Default resource import/read — 2026-10-06

At 14:18:52 EDT, the [encrypted import fixture](import-preflight/README.md)
passed init/validation and a scoped resource import/read plan with one planned
import and `no-op` resource actions. The initial duration-only diff was resolved
using canonical `24h0m0s` for the observed 86400-second DHCP lease. No update,
apply, persistent import, or persistent state occurred; the temporary encrypted
plan/key were removed. See the [field fidelity evidence](provider-field-fidelity.md#disposable-default-import-plan).
This narrows the Default-network fidelity gate; it does not close remaining
object, backend/recovery, or milestone acceptance.

## WLAN resource probe — unresolved no-change gate

The [WLAN fixture](wlan-import-preflight/README.md) passed init/validation and
read-only resource discovery at 14:23:44 EDT. Omitted passphrase attributes
remained null. Its import plan still proposed an update, with only deprecated
`bandsteering_mode` unknown and no known-value differences. The
[fidelity record](provider-field-fidelity.md#wlan-importread-unresolved-computed-field-update)
documents the evidence and source limitation. No update was applied. WLAN
no-change acceptance and final provider selection remain open.

An [isolated one-line provider patch](provider-patches/README.md) subsequently
passed a failing-then-passing regression, existing deprecated-field tests, and
both WLAN/Default import-only plans without updates. This is a prototype local
development override, separate from the signed registry distribution. No
production override, apply, or persistent adoption occurred. Distribution and
maintenance ownership remain a decision before accepting this path.

## Remaining acceptance

1. Verify the controller's API surface, endpoint TLS identity, site identifier,
   object identifiers, and effective read-only automation permissions. Do not
   infer these from an authenticated browser session.
2. Compare read-only responses for the existing Default network and WLAN with
   the observed inventory, including DHCP, DNS suffix, and firewall model.
3. Choose a provider in an ADR after those tests; record unsupported fields
   and objects. Do not hide unexplained normalization with ignored drift.
4. Establish a separate encrypted UniFi backend, locking, credential source,
   and recovery evidence before import. Never use the Proxmox state.
5. Import existing objects by stable ID and obtain a reviewed no-change plan.
   Network writes still require task 7.2's backups and tested rescue path.

## Sources

- [Pinned community provider source](https://github.com/ubiquiti-community/terraform-provider-unifi/tree/v0.59.0)
- [Pinned SDK source](https://github.com/ubiquiti-community/go-unifi/tree/v1.36.0)

- [Community provider version API](https://registry.terraform.io/v1/providers/ubiquiti-community/unifi/versions)
- [Integration API provider version API](https://registry.terraform.io/v1/providers/BadgerOps/unifi/versions)
- [Community provider source](https://github.com/ubiquiti-community/terraform-provider-unifi)
- [Integration API provider documentation](https://registry.terraform.io/providers/BadgerOps/unifi/latest/docs)
