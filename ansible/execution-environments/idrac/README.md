# iDRAC7 execution-environment candidate

Task 7.7 has a tested local candidate image for the R720's legacy iDRAC7.
It is separate from the Brocade and general AAP images. Real controller identity,
inventory/SCP export, recovery and AAP admission remain open.

## Build inputs

The Ansible Builder 3.1.1 version-3 definition pins the Fedora 44 base by digest
and Python RPM 3.11.16-1.fc44.x86_64. Its base step installs all 28 workload
packages from `requirements-py311.lock` with `--require-hashes`. This extends
[the verified local runtime](../../idrac-preflight/README.md) with Runner 2.4.3
and its dependencies, preserving the previously tested versions.

The definition copies the retained, locally built OpenManage 7.6.1 artifact from
`inventory/local/openmanage-preparation-2026-10-09/`. It rejects a checksum
mismatch before collection installation and disables implicit collection
dependencies. It does not download an unverified Galaxy distribution or use the
collection's broad dependency list. No credentials, host keys, inventory or live
playbook enter the build context.

Use Builder 3.1.1 installed in task-local scratch and generate the context there:

```sh
"$scratch/builder/bin/ansible-builder" create \
  -f ansible/execution-environments/idrac/execution-environment.yml \
  -c "$scratch/context"
podman build --pull=never --tag localhost/homelab-idrac-ee:20261009-py311 \
  --file "$scratch/context/Containerfile" "$scratch/context"
image_id=$(podman image inspect localhost/homelab-idrac-ee:20261009-py311 --format '{{.Id}}')
bash ansible/execution-environments/idrac/smoke-test.sh "$image_id"
```

The pinned base must already be present; fetch its exact digest with normal
registry TLS if needed. The build fetches public RPMs and hash-checked Python
packages, with no workstation credential mounts. Run long builds in owned tmux
scratch and retain receipts before removing that scratch.

The 28 workload pins do not freeze the entire image. Builder/bootstrap adds pip
26.0.1, setuptools 80.10.2 and dumb-init 1.2.5 in the tested result; its helper
installation and transitive system RPMs are outside the workload hash lock.
Installed metadata and the final immutable local image ID identify this result.
A future rebuild must be tested and identified anew. No registry publication or
full-image reproducibility is claimed.

## Verified local image — October 9

Local image ID:
`611b428033f099ccd2c7929975f4ec21fed45e3718da3e02ef7939c3760df6ab`.
The build and final smoke test passed. The test requires an immutable image ID
and runs as UID/GID 65534 with networking disabled, a read-only root, dropped
capabilities and writable temporary storage only under `/tmp`.

Checks cover the pinned Python RPM and all workload versions, dependency
consistency, actual OMSDK iDRAC driver discovery, one OpenManage collection,
both module imports and their TLS defaults/CA inputs. A disposable Runner
localhost job executes Core 2.15.13 and driver discovery through its actual
Ansible module path. Explicit remote temporary storage under `/tmp` fixes an
initial non-root Runner failure; that failed attempt remains retained. Negative
controls reject both an incorrect OMSDK version and a mutable image tag.

Inside this exact image, six real synthetic TLS requests exercised WS-Man HTTP
and Redfish helpers with certificate verification enabled. Each accepted a
trusted matching certificate and rejected an untrusted certificate and a trusted
wrong-name certificate before any application request. The server bound only to
loopback in a container with networking disabled. Synthetic keys were deleted
and the listener closed. This does not establish real iDRAC identity, run a
WS-Man inventory or SCP export, or test AAP integration.

Private receipts, generated context, installed metadata, failed attempts and
hashes are retained at `inventory/local/idrac-ee-2026-10-09/` with modes 700/600.
The local image is retained; owned build scratch and sessions are removed after
archival. No global Python dependency installation or R720 change occurred.

## Remaining acceptance

Resolve trusted controller identity and the export-before-certificate bootstrap
before sending HTTPS credentials. Then verify firmware-specific export/license
behavior and actual encrypted configuration recovery. Register only an accepted
immutable published image in AAP; local offline acceptance does not authorize
live jobs. Group 5 workload backups and Task 8.3 AAP acceptance remain separate.

## System CA path correction — October 11

The original image's CA package contains the extracted system bundle, but
Python's default `/etc/pki/tls/cert.pem` path is absent. A fresh check found
zero default roots. The definition now sets `SSL_CERT_FILE` and
`REQUESTS_CA_BUNDLE` to `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem`.
The smoke test requires a nonempty ordinary root store, hostname verification,
partial-chain trust disabled, and the same bundle selected by Requests.

A local derivative of the exact October 9 image changes only those environment
variables. Its immutable ID is
`d48ac89740a6d4e2844d6903e2fdbe4261fcdc9e5bb1c65a60ab7fff63d19b36`.
The full network-disabled smoke test passed; the original image failed the new
root-path check. This derivative is not a full rebuild of the updated Builder
definition and has not been published or registered in AAP.

An actual credential-free check in the corrected image completed the current
iDRAC issuance chain using the ordinary 121-root bundle. It verified the exact
served leaf, management name, and a self-signed terminal anchor already present
in the original root set, with partial-chain trust disabled. HTTPS
`/login.html` with gzip returned 200. The chain inspection used the pinned
CPython 3.11 `_sslobj` APIs and the reviewed shared verifier's path checks;
it does not establish an authenticated OpenManage/OMSDK or AAP module path.
See `idrac_execution_environment_client_trust_2026_10_11` in
`inventory/network.yaml`. Server-provided intermediates, browser chain evidence,
renewal monitoring and Task 7.7 completion remain separate.

## Sources

- [Ansible Builder version-3 definition and custom build steps](https://docs.ansible.com/projects/builder/en/stable/definition/)
- [OpenManage 7.6.1 support and prerequisites](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/README.md)
