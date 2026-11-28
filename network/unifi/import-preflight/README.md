# Disposable Default-network import plan

This fixture tests community UniFi provider 0.59.0 resource import/read and
configuration fidelity for the existing Default network. It is a compatibility
probe for Task 7.3, not the persistent adoption root. Never apply this fixture.

Run only in a disposable private directory after checking the controller's
hostname with normal TLS validation. Before supplying credentials, require a
credential-free root GET to return HTTP 200 without following redirects. Stop
on a redirect, TLS failure, or other status: the SDK ignores discovery errors
and can otherwise select an unintended login path. Supply the existing network ID and baseline
from current allowlisted observations, an ephemeral encryption passphrase, and
the dedicated Network View identity through protected environment input. Clear
inherited provider and OpenTofu overrides; explicitly retain verified TLS and
disable cloud connector. Authentication creates a session; the reviewed resource
ImportState/Read path uses GET requests and does not update the network.

The baseline preserves the gateway-host CIDR, current domain and zone membership,
DHCP range, conflict checking, and guarding server. Lease duration must use the
provider's canonical Go duration representation (`24h0m0s` for 86400 seconds).
The import block targets a single stable ID. No WLAN secret is requested.

Initialize and validate the isolated fixture, then run a saved, encrypted plan
with detailed exit codes. Inspect its JSON in memory and retain only resource
addresses, actions, import metadata, changed field paths, fixture hash, and exit
codes. A planned import may exit 2 even when its resource actions are `no-op`;
that is not proof that persistent adoption occurred. Reject any proposed update
until its fields are reconciled from evidence. Do not suppress drift.

Delete the disposable plan, key, provider working directory, and any state after
the observation. Full plan JSON can contain sensitive API fields and must not be
written to plaintext evidence or logs. The fixture enforces encrypted state and
plan output; the separate [state rehearsal](../state-preflight/README.md) covers
wrong-key rejection and local lock contention.

Real backend/key recovery, controller configuration recovery, remaining object
classes, provider selection, and persistent import/no-change acceptance remain
separate gates. See [provider compatibility](../provider-compatibility.md) and
the [proposed provider decision](../../../docs/decisions/0016-propose-community-unifi-provider-with-builtin-exclusions.md).
