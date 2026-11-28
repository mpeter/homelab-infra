# Project-scoped patched UniFi provider

`wlan-import-null-plan.patch` applies to community provider v0.59.0, commit
`0b36e14d0f857571e53278a485d9714f71c12123`. The operator accepted maintenance
of this bounded local patch on 2026-10-06. The original WLAN-only distribution was
`0.59.0+homelab.1`; the verification and rehearsal records below describe that
historical build. Its 2026-10-06 record left Task 7.3 adoption and real-state
import gates open. The current cumulative distribution is `0.59.0+homelab.2`,
whose separate preparation and adoption gates are described below. Mirror
installation remains scoped to an explicit CLI configuration.

The unmodified WLAN import plan leaves deprecated `bandsteering_mode` unknown,
even though the provider always reads it as null. The patch adds the framework's
standard `UseStateForUnknown` modifier to that attribute. Framework v1.19.0
copies null when whole-resource state exists, config is known, and the planned
attribute is unknown. It leaves unknown config and known configured values
untouched. No API request, import/read, flattening, or write conversion changes.

The regression test fetches the actual resource schema and runs its attached
modifiers with an existing resource ID and null field state. It failed before
the patch (`plan = <unknown>, want <null>`) and passed afterward. Existing tests
that check the deprecated field never reaches the wire and reads back null also
passed. This unit test checks schema-bound modifier behavior; disposable live
plans remain necessary to establish complete import-plan behavior.

## Firewall endpoint empty lists

The cumulative distribution `0.59.0+homelab.2` retains the WLAN patch unchanged and
adds `firewall-policy-empty-endpoint-lists.patch`. It converts nil API lists to
known typed empty lists only when flattening firewall source and destination
`network_ids`, `client_macs`, `ips`, `web_domains`, and `regions`. Explicit HCL
empty lists now read back as empty lists. Requests, schema, endpoint flags,
security fields, and populated list order remain unchanged.

The regression covers omitted, empty, and populated lists on both endpoints,
checks all five typed values, and round-trips through the existing request
conversion with exact outgoing JSON equality. Omitted-list cases failed before
the fix. This candidate has passed focused Go tests and a build; installation,
controller refresh, state correction, and adoption remain separate gates.

## Build and verify a private distribution

Run `build-provider.sh` with a new absolute private output directory outside the
repository. It requires Git, Go **1.27.1**, OpenTofu **1.13.0**, Python 3, and ordinary
GNU shell tools. The source fetch and initial module downloads require network
access; provider installation and schema verification use the local mirror.
Long builds belong in a task-owned tmux session; see the shared `tmux` skill.

```sh
bash network/unifi/provider-patches/build-provider.sh \
  "$HOME/.cache/agent-scratch/unifi-provider-distribution-1"
```

The script verifies source commit and patch SHA-256
`36c03fa3c4ac031cc676377b256ced151f68b2650391934153c2ff0d354cdadc`,
checks a clean source checkout, applies both checksum-pinned patches, and runs firewall policy tests, endpoint
flattening regressions, and the existing WLAN modifier/deprecation tests.
It disables automatic Go toolchain downloads, builds with module read-only mode,
`CGO_ENABLED=0`, and `-trimpath`, and checks that module files did not change.
It leaves the earlier prototype untouched and removes its own source scratch.
A failed step exits nonzero; a partial output is not a verified distribution.
Use a new destination when retrying, preserving failed logs for diagnosis.

The output contains:

- `mirror/registry.opentofu.org/ubiquiti-community/unifi/0.59.0+homelab.2/<platform>/`
  with the provider binary for the build machine's native platform.
- `provider.tfrc`, allowing only this provider from that filesystem mirror and
  explicitly excluding it from direct registry installation.
- `fixture/`, containing a credentials-free provider requirement, the local
  package checksum lock file, and schema JSON; no resources or backend.
- `logs/`, including source fetch, focused tests, build, init, mirror lock,
  read-only lock init, schema, and tampered-package rejection logs.
- `manifest.json`, written only after all gates pass, recording source, patch,
  tool versions, observation time, script hash, build flags, platform, tests,
  command return gates, binary hash, and lock hash.

The fixture runs `tofu init -backend=false`, `tofu providers lock -fs-mirror`,
then init with `-lockfile=readonly` and schema loading. It verifies the exact
version in the lock, a package `h1` checksum, and the deprecated optional/computed
WLAN field and all ten optional/computed firewall endpoint list fields. A separate pristine fixture copies that lock and attempts installation
from a deliberately tampered package; it must fail with a checksum mismatch.
The original mirror is never modified by this negative check. Its OpenTofu process receives a clean environment and a private
HOME, with no inherited controller credentials or shared provider cache.
Schema loading does not configure the controller; no plan, apply, import, or
persistent infrastructure state is created.

## Use in an authorized project root

Set the root's provider requirement to the exact local version, then select the
private CLI configuration explicitly for each command:

```hcl
unifi = {
  source  = "registry.opentofu.org/ubiquiti-community/unifi"
  version = "= 0.59.0+homelab.2"
}
```

```sh
TF_CLI_CONFIG_FILE=/absolute/private/distribution/provider.tfrc tofu init
TF_CLI_CONFIG_FILE=/absolute/private/distribution/provider.tfrc \
  tofu providers lock -fs-mirror=/absolute/private/distribution/mirror \
  registry.opentofu.org/ubiquiti-community/unifi
TF_CLI_CONFIG_FILE=/absolute/private/distribution/provider.tfrc \
  tofu init -lockfile=readonly
```

The local checksum establishes package consistency, not upstream registry
signing. Review the manifest and binary hash, retain the package and lock for
recovery, and never mix upstream v0.59.0 checksums with the patched version.
The unpacked mirror is symlinked during installation: keep it available and
unchanged for every subsequent command. Build and verify each additional
platform separately before extending a shared lock file. No shared CLI settings
or global `dev_overrides` are changed. Mirror adoption does not authorize
controller writes or bypass import/no-change and recovery gates.

For a new upstream version, review whether the fix is present, refresh the
source/patch/toolchain pins deliberately, increment the local distribution
version if retaining a patch, rerun focused tests and offline checks, and repeat
the authorized disposable live import-plan rehearsal before real-state adoption.
Do not reuse the same version for different patch content. No upstream issue or
PR was published by this patch.

OpenTofu's [CLI configuration documentation](https://opentofu.org/docs/cli/config/config-file/)
defines the unpacked mirror layout, provider inclusion/exclusion, explicit
`TF_CLI_CONFIG_FILE` selection, and symlink behavior. Its
[provider lock documentation](https://opentofu.org/docs/cli/commands/providers/lock/)
describes recording checksums from a filesystem mirror.

## Distribution verification

On 2026-10-06, fresh native `linux_amd64` builds passed both focused Go tests,
mirror init, mirror checksum locking, read-only lock init, and provider schema
loading under OpenTofu 1.13.0. A pristine fixture rejected a deliberately altered
binary with the expected checksum mismatch. The final run also passed with
`PYTHONOPTIMIZE=1`; embedded Python uses isolated mode so inherited optimization
cannot remove its verification gates. Two fresh builds had identical SHA-256:
`bd4fe85df6891e6fb2d0e04a2510cf0d8920381e4e5446bafa0a0a6d22b6fb45`.

The private verified output is
`~/.cache/agent-scratch/homelab-unifi-provider-distribution/distribution-3/`.
Its manifest, CLI configuration, lock file, schema, and logs are local evidence;
A clean copy of the verified mirror, manifest, lock and logs was subsequently
retained under `../homelab-private/providers/unifi/0.59.0+homelab.1/linux_amd64/`
(relative to this repository), with its CLI configuration regenerated for the
durable mirror. Binary and lock hashes matched after copying. This is local
package retention; independent package recovery is not established.
Bash syntax and independent embedded-Python parsing, Ruff, and mypy checks
passed. ShellCheck was unavailable. No controller operation was run during
these distribution checks.

## Earlier isolated rehearsal

On 2026-10-06, the isolated patch passed the failing-then-passing regression and
existing deprecation tests, and built with Go 1.27.1. At 14:32:35 and 14:32:41 EDT,
the patched WLAN and Default import plans each proposed one import with `no-op`
resource actions, zero updates, and no persistent state. WLAN unknown fields
were empty and both unmanaged password attributes null. These results are
distinct from the signed registry artifact's unresolved WLAN update.

Private records are `wlan-patched-import-plan.json`,
`default-patched-import-plan.json`, and `wlan-provider-patch-rehearsal.json`
under `inventory/local/unifi-api-2026-10-06/`. Binary SHA-256 was
`9a808f8e5526fd7e71ddf01fcf2f061867e1088364317482efea3959ad527ad6`.

## Firewall distribution verification

On 2026-10-11, the cumulative `0.59.0+homelab.2` distribution passed focused
Go tests, build, filesystem-mirror installation, checksum locking, read-only
lock initialization, schema loading, and pristine tampered-package rejection.
The credential-free fixture created no infrastructure state and did not configure
the controller. The private manifest records binary SHA-256
`bfc6d3cf64da6c8b327452628c0bf3e66672e37167a9874d66c940429e69f6c0`
and lock SHA-256
`57257d137b80199d1ac75515ffb0a6e19a2fd6ad20615debe0ae235e58971d89`.
Actual isolated untaint/read-plan and saved zero-action apply rehearsals passed,
followed by the reviewed authoritative state adoption: exactly26 taints cleared,
approved typed empty lists persisted, finalserial38 and whole36 zero remote
actions. Complete controller configuration and policy order were unchanged.
Independent recovery of the serial11 preimage used separately downloaded Drive
ciphertext and recovery key; wrong-key rejection passed. This does not prove
policy-order/traffic qualification. Subsequent serial38 recovery used the
separately downloaded Drive key and verified all 36 untainted instances against
the complete canonical reference. Wrong-key rejection and temporary-key removal
also passed; see `unifi_serial38_independent_drive_recovery_2026_10_11` in
[inventory](../../../inventory/network.yaml). This is encrypted network-state
recovery evidence; workstation-loss and workload recovery remain unverified.

The exact distribution is now retained at
`../homelab-private/providers/unifi/0.59.0+homelab.2/linux_amd64/` relative to the
repository root. Its private CLI configuration changes only the mirror path;
binary, manifest, lock, schema and logs retain their original hashes.

The reconciled public `.2` source passed a fresh normal plan against serial38
and the retained mirror: all 36 resources were unchanged, complete controller
comparisons matched, and canonical ciphertext stayed unchanged. Receipt
`48840e2729b06fd29a1b9198e09a1f44d48d160876f4d65020c0b22174badecc`
is recorded in [the network inventory](../../../inventory/network.yaml).
