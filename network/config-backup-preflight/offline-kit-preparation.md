# Offline network recovery kit — Task 7.2

October 9 authorization update: the operator permits Brocade and R720 operations
at any hour, superseding their scheduling/availability approval requirements
below. UniFi/UDM changes retain the 23:00–04:00 Eastern maintenance window.
Current backups, bounded execution, usable rescue and complete live read-back
remain required. Record actual Brocade execution times; no additional scheduling
approval is needed. This update does not authorize UniFi changes outside its window.


The October 9 preparation copied the two selected Brocade encrypted points and
the October 6 UniFi encrypted point to a private, disk-backed directory on the
operator laptop. All three ciphertext sizes and hashes match the recovery plan.
The private receipt records the exact directory and copied document hashes;
see `inventory/local/offline-kit-preparation-2026-10-09/`.

Four documents were copied: the Brocade run sheet, maintenance recovery plan,
PiKVM LAN transfer plan and mirrored vendor-authored FastIron Administration
Guide. The mirror's custody and version limitations remain in the recovery plan.
Local Python, GPG/GPGconf, SSH and Podman versions and executable hashes were
recorded, and the exact pinned execution image was confirmed locally present.
This initial receipt covers copying and tool presence. Later local artifact
validation is recorded separately below; no disconnected-laptop test has run.

## Brocade startup staging

Historical and rescue envelopes have different archive layouts. The historical
point is a gzip-compressed three-member tar with local PAX `mtime` metadata
before each file and its own pinned manifest hash;
the rescue point is the five-member uncompressed audit artifact validated by
`ansible/network-audit/backup.py`. A verifier that deletes its plaintext cannot
also serve as the transfer-file staging step.

The separate staging helper is being verified against the existing artifacts. It must verify
both ciphertext pins and authenticated decryption, bound decompression and all
archive member paths/types/hashes, then stage exactly:

- `brocade-startup-2026-10-06.cfg`, unchanged historical startup bytes.
- `brocade-rescue-startup.cfg`, unchanged current startup bytes under a transfer filename.

Keep manifests, running configurations, receipts, credentials and keys outside
the transfer directory. Finish transient plaintext and isolated GPG cleanup
before promoting a complete new transfer directory. Reject partial, replaced,
linked, extra-member or cross-layout inputs; never overwrite an existing output.
A local staging receipt cannot attest a network disconnect or device restore.
The initial kit retained no recovery key. The October 9 independent-recovery
check below added a fresh Drive-retrieved key under a private recovery-access
directory for maintenance readiness; keep it outside the served root. Any startup plaintext created for a
local compatibility check must be removed after its hashes are verified; create
fresh transfer payloads for the actual maintenance exercise.

Treat a private `failure.json` as rejection even if a success receipt survived
failed cleanup. Acceptance requires terminal success, the matching source and
content receipt, exactly two owned output files and verified transient cleanup.
File presence alone is insufficient. SIGKILL or power loss cannot run normal
cleanup: reconcile the exact private invocation before reuse. Preserve a failed
GPG home and its socket route for controlled agent cleanup when stop is unproven;
remove only that invocation's plaintext and temporary files after checking process
ownership. Never delete an unrelated or replaced destination as rollback.

## Historical archive compatibility evidence

The first two local staging attempts rejected the historical archive and cleaned
their transient plaintext. The second receipt identifies `validate_historical`
after both authenticated decryptions had succeeded. A separate bounded metadata
inspection found exactly the three expected regular members, with matching
configuration and manifest hashes, and only local PAX `mtime` metadata. The
decrypted gzip is 1,178 bytes; the tar is 10,240 bytes. Evidence is retained in
`inventory/local/offline-kit-artifact-check-2026-10-09/` and
`inventory/local/historical-archive-metadata-2026-10-09/`.

The compatibility parser is limited to that historical layout and binds the
whole compressed plaintext as well as the ciphertext and member hashes. It
ignores timestamps and metadata header names, never uses them as extraction
paths, and rejects other extension keys, links, additional members and nonzero
padding or trailing data. The current five-member validator remains unchanged.
These failed attempts and metadata inspection did not establish successful
staging. The corrected local check below is separate evidence.

## Corrected local artifact check — October 9

At 16:53 UTC, the corrected helper passed against both existing Brocade
ciphertexts in the pinned execution image with networking disabled. Its six-file
source closure was copied to the private kit; 34 tests passed from those copies
with isolated Python and no original checkout, ciphertext or key mounted in the
test container. Host and pinned-environment suites also each passed 34 tests;
Ruff format/lint, default mypy, and independent Python/security reviews passed
for helper `703dfe3c7d714ab8a480b987b150d3106d93f3569878a5ba6f4eb2666845e8e9`
and tests `effbd2d70d9c41b05fc3695c3341465ce619e8c76297c74a7bde1966718f50c9`.

The actual check authenticated both decryptions and validated their distinct
archive layouts. Independent read-back found exactly these private regular files:

| Transfer filename | Bytes | SHA-256 |
| --- | ---: | --- |
| `brocade-startup-2026-10-06.cfg` | 1,313 | `bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101` |
| `brocade-rescue-startup.cfg` | 1,363 | `97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b` |

Transient plaintext and GPG cleanup passed. Both startup files were removed
immediately after their hashes were checked; the kit retains encrypted inputs,
copied sources, documents and private receipts. Terminal containers and the
owned launcher were removed. Evidence and exact source snapshots are retained
in `inventory/local/offline-kit-artifact-check-2026-10-09/attempt-3/`; synthetic
check receipts are under `inventory/local/offline-switch-staging-2026-10-09/`.
Earlier failed attempts remain recorded. A root read-back initially expected a
bare path instead of the helper's fixed success sentence; correcting that
read-only parser required no artifact retry.

This actual check retrieved the existing GNOME keyring value in memory and
passed it through stdin. It did not independently recover a key, disconnect the
laptop, serve files, contact a device or create a new backup. Recreate the two
transfer payloads from verified inputs for the maintenance exercise; file
presence from this check is not a remaining readiness gate.

## Remaining acceptance gates

| Gate | Required evidence |
| --- | --- |
| Exercise source closure | The six-file staging closure passed from copied sources; use the copied verified sources and installed tools; optional custom controllers are not a prerequisite |
| Credentials and key | Required owner/enable, PiKVM and separate UniFi access recoverable locally; encrypted envelopes decrypt using independently recoverable keys |
| Complete kit | Address/port/cable map, software, access recovery material and acceptance checklist available locally; no required input sourced only from R720, a LAN share or Drive |
| Offline material | Network-isolated local decryption, member validation and two-file staging using locally recovered inputs; retain timestamps and hashes. No separate laptop-disconnection ceremony is required by the October 9 replan |
| Serial and rescue route | Privileged console control before import and continued console operation during the actual switch reboot; the UDM has a separate recovery route |
| LAN transfer | Installed lifecycle and cleanup, source restriction and complete permitted reads with exact payload hashes; export rejection alone does not prove import reads |
| Device restore | Approved historical startup import/read-back, observed boot and historical running/startup match, then current rescue import/boot/read-back |
| UniFi restore | Separate run sheet, independent access route and real vendor restore acceptance; no Brocade receipt closes this gate |

The operator still needs to supply the actual exercise date, availability,
affected users and maximum tolerated outage when the exercise is otherwise
ready. Allowed hours are **23:00–04:00 America/New_York**, with no new persistence
after 03:00. Group 7 and Task 7.2 remain incomplete; Group 5 workload backups,
receiver provisioning and promotion remain deferred.

## Independent key recovery — October 9, after goal resume

A fresh download from the verified personal Drive recovery folder supplied the
65-byte recovery key; it was moved from Downloads to a private 0700 directory
with a 0600 key file. That downloaded value, without a GNOME Keyring read,
authenticated both selected Brocade decryptions in the pinned execution image
with networking disabled, using only the copied six-source closure and local
ciphertexts. The historical 1,313-byte and rescue 1,363-byte startup files matched
the exact hashes above. Both test plaintext files were removed after read-back.

The key is retained privately for the maintenance exercise and is excluded
from Git and any served directory. This proves recovery of the decryption key
and both startup points; it does not prove independent Owner/enable credentials,
PiKVM access after workstation loss, a switch restore, or a UDM restore. Private
receipts are in `inventory/local/outcome-preflight-2026-10-09/`.

The existing Brocade root/enable credential was then encrypted into a private
local console-access envelope with the independently downloaded key. Exact
local decryption passed, and the recovered credential passed strict-host-key
SSH enable authentication plus a fixed version read without using Keyring.
No plaintext credential file was created and nothing was uploaded. PiKVM strict
SSH also passed with the existing laptop key file and the SSH agent disabled.
The private key was not exported. These checks establish locally usable access
inputs; console continuity during a switch reboot remains untested.

The UDM direct `id.ui.direct` hostname reached the local audit account without
a TLS interstitial and reported UniFi OS 6.0.11 / Network 10.6.106. The IP URL
showed a privacy error, and remote Site Manager reported unreachable; neither
was bypassed or treated as a proven device outage. Owner access and the actual
System Config restore preview remain open. The operator browser session is
handed off for Owner login; resume automation only after confirmation.
