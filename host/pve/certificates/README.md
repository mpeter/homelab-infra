# Native PVE ACME staging preparation

This fixed source prepares `pve01.lab.kcd.one` on node `pve`, using native PVE
ACME with Let's Encrypt staging and personal contact from `inventory/local/operator.json`.
It does not install a service or change renewal scheduling. Production issuance
is a separate reviewed change after staging acceptance and rollback.

`python3 staging.py preview` prints the fixed forward and inverse commands.
`python3 staging.py check` is a host-side, read-only initial baseline check.
The latter expects root on the PVE appliance; invoke through the existing
strict SSH transport to `192.168.0.190`, retaining the verified host-key alias
`192.168.0.188`. The alias identifies the existing SSH key, not the host address.
No helper retrieves credentials or accepts a password/token value in argv.
No live command was executed during this source preparation.

The accepted VLAN-aware bridge configuration is pinned by `/etc/network/interfaces`
SHA256 `2e0adf7db47cdd766f5617423491408de0f0807f1f0d687deae1c092acdd90e9`.
October 10 read-only reconciliation observed VLAN filtering enabled, active slave
`nic0`, USB management `.190` and both guests running. The earlier `f093d674...`
configuration is rejected by the helper. This rebase prepares staging against the
accepted bridge; it does not establish current rescue or encrypted configuration
custody for that configuration. Obtain those fresh proofs before any write.

## Execution contract

A reviewed workstation wrapper imports this source on the host and records a
source-bound task journal under its own exclusive lock. Its sequence is
check, preview, review, explicit step execution, and read-back. The provided
`guarded_config_apply(expected, read_config, run_native)` API compares the full
fresh public config before the native command and verifies the result afterward.
For rollback, pass the saved full preconfig as `original`. `native_command`,
`owned_delete` and `remove_objects` build only this task's fixed commands.
The wrapper must persist intent before each send and preserve pending intent
on a failed/ambiguous send or mismatched read-back. No automatic inverse or retry
is supplied. This source is a host helper and plan; it is not a completed live
admission wrapper. Passing `check` is not backup, rescue, DNS or TLS acceptance.

Before registration, the wrapper must bind current independent strict SSH and
iDRAC console evidence, the accepted USB `.190` interfaces hash, unchanged
VM100/VM200 status/config, and a current encrypted off-host host-config backup
with independently tested recovery. Record source/version pins, full public
preconfig, initial absence of custom proxy certificate **and key**, empty account
list, and absent plugin config. Freeze concurrent host/certificate changes
through this task's serialization. Retain the generated cluster certificate and
private key; never modify `pve-ssl` or cluster CA files.

Capture the Cloudflare zone before execution using the existing verified token
custody path. Verify gateway/admin-client resolution of the exact name to `.190`
and no public lab A/AAAA publication. Credential authority is Zone Read/DNS Edit
for all `kcd.one`; it is not limited to ACME records. Staging must prove preservation
of all unrelated records, pre-existing TXT values, and challenge cleanup. If the
native plugin fails that test, stop with evidence rather than broadening scope.

## Forward steps and read-back

1. Native `pvenode acme account register kcd-pve-staging <email from inventory/local/operator.json>`
   with the explicit staging directory. Use a real TTY: installed CLI source
   obtains and displays the CA terms and asks for actual acceptance. Do not pipe
   a blind answer or invent an unattended `--tos` option. Record directory,
   terms/contact and successful active account identity without private keys.
2. Supply a root-owned mode 0600, single-link regular file in a protected `/run`
   directory containing exactly `CF_Token`, `CF_Account_ID`, `CF_Zone_ID` lines.
   `token_file` validates this structure without emitting values. `run_native`
   rechecks it before plugin ingestion. Native `--data` loads the file and
   base64url-encodes storage; encoding is not encryption. Native command errors
   are not printed. Remove only the task's input file after verified ingestion.
   Retain the task-owned plugin's public identity and private config-file hash
   for ownership checks; encrypted recovery custody must cover plugin data.
3. Immediately read supported `pvesh get /nodes/pve/config --output-format json`.
   For the current absent/empty baseline it returns `{}` and no digest. The first
   `pvenode config set` therefore has no digest; the helper compares exact `{}`
   immediately before sending under the task lock. This does **not** provide
   atomic absence CAS against an unrelated native writer. Installed PVE API
   independently acquires the native config lock, reloads config and applies
   its digest check when supplied. Do not invent SHA1(empty). Later writes use
   the actual returned native SHA1 digest, rejecting every other field change.
   Read-back must equal only the fixed account and exact domain/plugin fields.
4. Run native staging order, which installs a custom certificate and restarts
   `pveproxy`. Capture the installed public leaf/chain, exact single DNS SAN,
   validity, staging issuer and local public-key match without copying the
   private key. Capture the served public DER leaf without sending credentials
   and require equality with the installed public leaf. Such passive collection
   is explicitly untrusted; a staging leaf is not public-browser trust acceptance.
   Check native task success and proxy active/service health through strict SSH.
5. Exercise one explicit forced **staging** renewal, verify a changed issued leaf
   and served-leaf equality again, and capture cleanup/zone comparison. Bind the
   resulting leaf hash as the task-owned rollback identity. Read the unchanged
   active daily-update timer and installed renewal path; do not retime it.

The process-local cluster-CA check for DNS identity `pve.localdomain` on the
current `.190` socket must fail while staging is served. Do not turn a disabled-verification connection, an old leaf pin or a
original generated-certificate identity check into staging acceptance. Keep strict SSH USB `.190` and current
iDRAC console as rescue paths throughout proxy replacement. Normal DNS-name
browser/API trust, automatic renewal and expiry/failure notification remain
production acceptance work.

## Explicit rollback

First capture an encrypted off-host snapshot of the task's account, plugin,
custom certificate/key and complete public node config; verify its custody and
restore prerequisites. Do this before removing the plugin or account.

`owned_delete` permits `pvenode cert delete 1` only when the original custom
certificate was absent, the currently installed leaf equals the exact latest
task-owned leaf, and the generated cluster certificate hash is unchanged.
Verify restart, default served leaf and the original normal cluster-CA check using DNS identity `pve.localdomain` on
the current `.190` socket, with the restored generated certificate DER pin.
The unchanged generated certificate has no `.190` IP SAN; do not claim IP-name
verification or change an address to satisfy this check.
Then use `guarded_config_apply(owned_config, read_config, run_native,
original=preconfig)` to restore the complete original config with the **current**
native digest. Reject unknown settings/digest changes. Empty rollback may leave
a zero-byte native config file rather than restoring filesystem absence; its
supported logical read-back is `{}`. Do not unlink the native config file.

After full config restoration and custom-cert absence, `remove_objects` requires
an encrypted snapshot, exact task-owned plugin hash and only the task's account
before producing plugin removal and account deactivation commands. Refresh these
ownership checks immediately before each respective command under the task lock;
verify the plugin is absent after removal and active account list empty after
deactivation. The supported deactivate command contacts the staging CA and
renames the local account file to `_deactivated_kcd-pve-staging_N`. It does not
purge that archive. Retain this private archive in encrypted custody and report
its presence; direct archive deletion is outside this preparation.

Final acceptance requires exact logical preconfig, no custom proxy certificate
or key, unchanged cluster certificate/interfaces/guests, native service health,
original served-leaf trust for `pve.localdomain` on the `.190` socket, and exact Cloudflare zone restoration. Record failed,
held and rolled-back outcomes separately. Do not report certificate task 7.7
complete from staging alone.

## Verified source basis and tests

October 10 strict read-only native source evidence confirms PVE 9.2.2,
empty supported node-config/API read and account list, absent plugin/custom
certificate, and the pinned installed CLI, NodeConfig, account API, DNS plugin
and renewal sources in `staging.py`. The singular installed
`PVE/API2/NodeConfig.pm` shows native locking and digest checks. Account source
shows CA deactivation and local archival. These are capabilities, not tested
registration, secret ingestion, challenge, renewal or rollback.

Run offline checks from the worktree:

```sh
python3 -m unittest discover -s host/pve/certificates -p 'test_*.py'
ruff check host/pve/certificates
mypy --strict host/pve/certificates/staging.py
python3 -m py_compile host/pve/certificates/*.py
```

The native node-config parser adds an empty `description` field for a nonempty
configuration without comments. Logical ACME read-back ignores that exact empty
field and the native digest; it preserves nonempty descriptions and every other
field. The immediate pre-send guard still compares the complete raw configuration
and uses its actual digest. A failed post-send check requires fresh read-back and
reconciliation before another operation; it does not authorize retrying the send.
