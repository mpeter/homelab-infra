# UniFi read-only provider fixture

This is a compatibility experiment for task 7.3, not the managed UniFi root.
The exact community provider 0.59.0 configuration fetches the site network collection and selects the existing
Default network locally for its data-source result. It declares no managed resources or
outputs. Internal and External firewall-zone data sources are also included;
each reads the site zone collection and selects its named zone. The first live run on 2026-10-06 used OpenTofu 1.13.0 and the scoped
local `homelab_audit` identity; initialization, validation, and the data read
passed, with zero changes and no persistent state.

Run only from a task-owned disposable copy. Before credentials, verify the
observed hostname with the normal TLS trust store and require a credential-free,
non-redirected root GET to return HTTP 200 for this UniFi OS controller. SDK
1.36.0 ignores API-style probe errors, so an unexpected root status must stop
the experiment before authentication. Do not use a bare IP TLS exception.

Clear inherited `UNIFI_*`, `TF_VAR_*`, `TF_CLI_ARGS*`, `TF_LOG*`, and
`TF_ENCRYPTION*` settings, plus `TF_DATA_DIR`, `TF_WORKSPACE`, and
`TF_CLI_CONFIG_FILE`. Use an empty CLI configuration in the disposable root
and disable update checks with `CHECKPOINT_DISABLE=1`.
Set `UNIFI_API` to the verified hostname without an API path, and supply
`UNIFI_USERNAME`/`UNIFI_PASSWORD` from keyring in the child environment.
Explicitly set `UNIFI_INSECURE=false` and `UNIFI_CLOUD_CONNECTOR=false`; leave
`UNIFI_API_KEY` unset. Provider environment fallback can override explicit
false values. Never print credentials or place them in HCL or command arguments.

Initialize with `-backend=false`, validate, then run `tofu plan -json` with
no `-out` file, imports, or apply. Process output transiently and retain only
allowlisted completion/status/change counts. The data source includes computed
fields such as `wan_username` without sensitive marking; do not retain a full
plan, JSON plan, or diagnostic log. Confirm no state was created and remove the
disposable root after retaining sanitized evidence.

The JSON event name `apply_complete` is also used for a data-source read during
plan; it does not mean `tofu apply` was run. Check the resource address is
one of the three declared data addresses and the change summary operation is
`plan`. Require all three reads, zero managed changes, and no state artifact.

This fixture does not establish WLAN/firewall field compatibility, effective
server-side network-write denial, scoped Integration API keys, encrypted
backend recovery, import fidelity, or a no-change plan for adopted resources.
See [provider acceptance](../provider-compatibility.md).

The expanded fixture passed all three reads on 2026-10-06 with no diagnostics.
Private allowlisted results are recorded as `community-zone-read.json`.
