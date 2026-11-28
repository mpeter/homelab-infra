# Brocade execution-environment candidate

This image supports the accepted temporary read-only audit for task 7.4;
persistent identity and change/restore workflows remain open. It contains the deprecated ICX collection only for the
ICX6610 / FastIron 08.0.30uT7f3 compatibility experiment. Do not register it
as the general AAP environment or enable write-capable jobs from this preflight.

The definition pins the Fedora 44 base by digest, Python RPM 3.14.7-1.fc44,
Ansible Core 2.21.4, Runner 2.4.3, Paramiko 4.0.0, and all resolved Python
runtime dependencies in `requirements.txt`. Collection versions are pinned in
`requirements.yml`. The system dependency now explicitly names
`gnupg2-2.4.9-16.fc44`; that exact RPM is already present in the retained tested
image, and the smoke test checks its package version plus `gpg`/`gpgconf` 2.4.9.
This adds a rebuild requirement, not a claim that a new image has been built.
Broad collection dependency lists are excluded: this
candidate supplies Paramiko for ICX `network_cli` and does not support every
module in those collections. No SSH policy, credentials, host keys, inventory,
or switch commands are embedded.

## Build and offline check

Use Ansible Builder 3.1.1 in a task-local virtual environment and Podman.
Generate the build context in disposable scratch, not the repository:

```sh
scratch=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/agent-scratch/brocade-ee.XXXXXX")
uv venv "$scratch/builder-env"
uv pip install --python "$scratch/builder-env/bin/python" ansible-builder==3.1.1
"$scratch/builder-env/bin/ansible-builder" create \
  -f ansible/execution-environments/brocade/execution-environment.yml \
  -c "$scratch/context"
podman build --tag localhost/homelab-brocade-ee:preflight \
  --file "$scratch/context/Containerfile" "$scratch/context"
bash ansible/execution-environments/brocade/smoke-test.sh \
  localhost/homelab-brocade-ee:preflight
```

Create the scratch parent first if it does not exist. The build downloads
public RPMs, Python packages, and collections; it receives no workstation
credential mounts. Run long builds in a task-owned tmux session. Remove only
that owned scratch directory after recording results.

The smoke test runs a read-only container with networking disabled and a
temporary Ansible home. It checks Python and package versions, dependency
consistency, exactly one copy of each pinned collection, ICX/network CLI plugin
documentation loading, and the explicit GnuPG tools. It sends no switch command and creates no
backup. Base digest and Python dependency pins do not freeze every RPM or
Builder helper dependency; record the resulting image ID for each test and
use an immutable published image digest before AAP adoption.

### Verified preflight — 2026-10-06

Ansible Builder 3.1.1 generated the version 3 context and Podman built it
successfully on this workstation. The final local image ID is
`6a4fefa243f6739e374eaa21f92a0a28d14527e9dab2b7d094d1988d01eaa936`.
The revised smoke test passed all 18 Python pins, three collection pins,
dependency consistency, and the three expected plugin documentation checks.
The ICX deprecation warning remains visible. Separate disposable negative
controls rejected a missing ICX plugin and an incorrect Paramiko version.
These results establish offline image/package/plugin checks only; no switch
transport, command, configuration capture, or recovery test ran.

A subsequent unauthenticated handshake to the switch failed with
`no acceptable kex algorithm` before retrieving its host key. Paramiko 5 removed
the SHA-1 key exchanges and RSA/SHA-1 signatures this switch offers. The current
original candidate therefore fails the live transport gate; its offline checks
remain valid. A separately tagged Paramiko 4.0.0 variant passed the same offline
checks, imported network_cli without a DSSKey reference, and completed one
unauthenticated handshake. It retrieved a 1024-bit RSA key matching the historical
pin, negotiating diffie-hellman-group1-sha1, aes128-ctr, and hmac-sha1. This shows
key continuity, not an out-of-band host-identity verification. No credentials or
commands were sent.

The versioned definition now pins Paramiko 4.0.0 only in this Brocade image. A
fresh full Builder build passed the revised offline smoke test, which also
checks that the required legacy algorithms exist. Its local image ID is
`7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2`.
The live handshake used the separately tagged probe image
`60a0648b1c924862b9c5061a4d605c90a1c60e1fd98f9426063bb2f8497b650f`.
Revisit this legacy pin when switch-side SSH modernization and recovery gates
allow it; do not propagate it into the general environment.

## Live acceptance still required

### Offline parsing of real captures

`check-captured-config.sh` loads the private canonical running/startup capture
manifest and verifies sizes, hashes, firmware/end boundaries, and absence of
terminal controls. It uses the pinned image's actual `ansible.netcommon`
`NetworkConfig` parser with ICX's one-space indentation. Identical candidates
must produce no diff, and an in-memory synthetic changed candidate must produce
a diff. The container has networking disabled, a read-only filesystem and
capture mount, and no credential environment. Output contains metadata only.

```sh
bash ansible/execution-environments/brocade/check-captured-config.sh \
  localhost/homelab-brocade-ee:20261006-paramiko4 \
  inventory/local/brocade-ee-2026-10-06
```

On 2026-10-06, the current clean Telnet running/startup captures passed this
check in image `7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2`.
Their parsed configurations match. This tests offline configuration parsing
against real output, not live `network_cli` authentication, authorization,
pagination, writes, backup encryption, or restoration. Task 7.4 remains open.

### Remaining live gates

Verify the switch host key through the rescue console, prove the dedicated
read-only identity, and explicitly select the tested SSH backend. Keep host-key
checking enabled and automatic host-key additions disabled. Test pagination,
privilege behavior, fixed audit commands, and parsing against this firmware.
Capture/recovery workflows and apply/verify/rollback jobs remain behind task
7.2's configuration backups and tested rescue route. Paramiko package presence
does not establish successful SSH negotiation or authentication.

## Sources

The retained immutable image passed the temporary dedicated Ansible audit at
00:04 EDT on October 9, including strict accepted-key checking, own-credential
enable, complete 1/4/4-page reads and exact root comparison. The account was
removed afterward. The project-local compatibility aliases preserve the native
collection and image. See the [audit workflow](../../network-audit/README.md)
and `brocade_network_cli_temporary_audit_acceptance_2026_10_09` in inventory.
This does not accept a generic apply, device restore or AAP template.

- [Ansible Builder version 3 definition](https://docs.ansible.com/projects/builder/en/latest/definition/)
- [ICX platform guide](https://docs.ansible.com/projects/ansible/latest/network/user_guide/platform_icx.html)
- [Archived ICX collection](https://github.com/ansible-collections/community.network)
- [Paramiko 5 removal notes](https://www.paramiko.org/changelog.html)
