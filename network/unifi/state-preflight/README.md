# UniFi state encryption rehearsal

Task 7.3 requires UniFi state separate from Proxmox state. This fixture tests
OpenTofu 1.13.0's existing PBKDF2/AES-GCM pattern with a disposable local backend
and built-in `terraform_data` resource. It has no controller provider,
credentials, imports, or network configuration. It does not select a production
backend or create the managed UniFi root.

Run from the repository:

```sh
bash network/unifi/state-preflight/check.sh
```

The script creates a private temporary directory under the workstation's
`agent-scratch` cache, generates a temporary passphrase in memory, and applies
only the built-in fixture there. It clears inherited provider variables,
OpenTofu logging/arguments, encryption overrides, data/workspace paths, and CLI
configuration; an empty temporary CLI configuration is used and update checks
are disabled. No state or plan is written in this source directory.

Acceptance checks cover an encrypted state envelope without the fixture marker
or passphrase, successful saved-plan decryption with the correct key, explicit
decryption failures with a wrong key for both state and plan, a byte-identical
local ciphertext copy, and a no-change plan after restoring that copy in a new
working directory. A live `tofu console` process holds the same local backend
lock; a concurrent plan must report lock contention. The console is then
released and reaped, its lock file must disappear, and a no-change plan must
succeed against that backend. Raw command output and decrypted data stay in memory;
only the result is printed. Temporary state, saved plans, configuration, and
passphrase are discarded on normal completion or Python error.

This is local copy recovery, not independent off-host recovery. The real UniFi
backend path, persistent key custody, production lock verification, independent recovery
copy, provider selection, imports, and adopted-resource no-change plan remain
acceptance gates. The fixture's encryption alias is intentionally separate
from the Proxmox alias and from any eventual production UniFi alias.

The full rehearsal passed on 2026-10-06. Local locking coordinates processes
on this workstation; cross-machine coordination is not tested or established.
