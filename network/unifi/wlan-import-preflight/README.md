# Disposable existing-WLAN import plan

Task 7.3's plan-only fixture checks community provider 0.59.0 against the
existing WLAN. It is not a production adoption root. Never apply it.

Follow the isolation, credential-free nonredirected root HTTP200, verified TLS,
environment-override cleanup, encrypted plan, in-memory inspection, and cleanup
requirements of the [Default import fixture](../import-preflight/README.md).
Supply the stable WLAN ID and baseline from allowlisted current observations,
including network/user-group IDs, AP groups, bands, security mode, and existing
behavior flags. Authenticate with the dedicated Network View account.

Both `passphrase` and `passphrase_wo` are deliberately omitted. Pinned source
review verifies they are optional, ImportState only sets local identity/state,
and Read GETs the existing WLAN. When prior passphrase is null, Read restores
null after processing the API response. Check that both password fields remain
null in the resulting plan; never retain their values in evidence. The API
response can still contain a secret in memory even though it is unmanaged.

Retain only addresses, action counts, planned-import metadata, changed field
paths, exit codes, fixture hash, and the null-secret assertion. Delete the
disposable encrypted plan/key and working directory. A successful import-only
plan proves neither password management nor safe future updates: later desired
state must explicitly establish credential ownership and write acceptance.

This fixture owns no predefined policy or controller backup. Real independent
state recovery and persistent adoption remain gates in the
[provider compatibility record](../provider-compatibility.md).
