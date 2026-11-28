# Recover private UniFi baseline inputs

The helper reconstructs the current root's four variable inputs from decrypted
state containing exactly the adopted Default network and existing WLAN. It
reads JSON through stdin in memory and writes only an exclusive private JSON
file. It rejects other resources, outputs, invalid required values, and managed
or unknown WLAN passwords. Existing outputs and symlink paths are rejected.

Run from an initialized isolated restore root with its downloaded recovery key
already supplied as `TF_VAR_state_passphrase` through a protected child
environment. Retain the root's pinned provider mirror and private working-data
settings. The output parent must already exist, belong to the current user, and
have mode `0700`; the helper creates the file with mode `0600`.

```bash
set -o pipefail
tofu state pull -no-color |
  python3 /path/to/homelab-infra/network/unifi/recovery-inputs/recover_baseline.py \
    --output /private/recovery-inputs/recovered.tfvars.json
```

Never save or log the decrypted state JSON or print the recovery key. The
result can supply both baseline variable sets to an isolated no-change plan:

```bash
tofu plan -input=false -var-file=/private/recovery-inputs/recovered.tfvars.json \
  -out=/private/recovery-inputs/verified.plan
```

The saved plan must remain encrypted and pass the root's explicit
`--network-wlan-nochange` gate. This helper recovers lost private baseline
files from state. It does not recover controller credentials, the provider
package, root configuration, or a complete workstation. A state/key restore
using those local inputs remains a bounded recovery test.

Run focused tests with `python3 -m unittest discover -s network/unifi/recovery-inputs`.
