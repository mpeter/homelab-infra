# Installed iDRAC management capabilities

Task 7.7 read-only preparation, 2026-10-09. Direct SSH to the inventoried iDRAC
succeeded using the existing accepted ECDSA host key and keyring root credential
through an anonymous file descriptor. Strict host-key checking remained enabled;
no algorithms, trust files, service settings or credentials were changed.

`racadm getversion` reports BIOS 2.9.0 and both iDRAC/Lifecycle Controller
2.65.65.65. These fresh observations agree with the older host inventory; they
do not replace its October 1 observation date.

## Certificate identity corroboration

The installed `racadm help sslcertview` documents `-t 1` for the server
certificate. The actual read succeeded and reports:

- Serial: `E2B2E0A56F809578`
- Valid from: December 27, 2020, 03:52:00 GMT
- Valid to: December 28, 2030, 03:52:56 GMT

These values match the independently collected October 9 passive TLS leaf.
RACADM returned subject/issuer metadata but no certificate bytes or fingerprint.
Thus the authenticated SSH read corroborates metadata; it does not prove an
exact selected-object/served-leaf fingerprint match or repair the missing
management-name SAN and failed HTTPS trust checks. The existing SSH pin was
reused, not independently re-established out of band. Final trusted HTTPS by
`idrac01.lab.kcd.one` and independent rescue acceptance remain open.

## Export interfaces and ownership

Installed `racadm help get` describes XML/JSON configuration export and remote
CIFS/NFS/HTTP/HTTPS targets. It also exposes `--includeph` for password hashes.
No export was executed, no transfer listener/share was created and no
controller job or reboot was requested. Help syntax is capability evidence,
not a tested transfer or recovery path.

`racadm help systemconfig` describes configuration/firmware backup and restore
and names a required Server Profile Export and Import license. That license
was not verified by that initial help read. This interface is distinct from `get` configuration export;
do not infer that either produces the required Server Configuration Profile
with a successful command or that export implies a restore test.

The accepted owner for iDRAC configuration remains Ansible/OpenManage, including
the inventory/SCP-export gate before certificate writes. The current Brocade
execution environment does not include a dedicated OpenManage definition.
Direct RACADM inspection complements that preparation; it does not satisfy
Task 8.3's audited AAP workflow or replace the intended owner.

The [OpenManage preparation](../../ansible/idrac-preflight/README.md) now pins
7.6.1 and initially verified source/build/doc/helper loading without OMSDK. The
subsequent runtime and image checks described below now pass offline driver and
transport acceptance. Resolve its TLS bootstrap and inspect
actual license/API/transfer capability before running inventory/export. Keep
credentials out of argv, output and configuration archives; classify any
exported sensitive fields and encrypt/custody the real export under the
accepted recovery process. Do not use broad exports as public inventory.
Before any certificate install/reset, accept the actual export and tested
independent rescue, then preview the supported bounded change and read-back.
Keep Group 5 workload backups/receiver/restores deferred.

## Evidence

Private command receipts and manifest:
`inventory/local/idrac-certificate-capability-2026-10-09/`.
Public dated observation:
`idrac_certificate_capability_readback_2026_10_09` in `inventory/network.yaml`.
All observed commands returned zero with expected output; command completion
is not export, certificate-install or recovery acceptance. No live apply was run.

A subsequent [isolated dependency proof](../../ansible/idrac-preflight/README.md#isolated-dependency-and-transport-proof--october-9) supplies a hash-enforced Python 3.11 candidate with successful OMSDK driver discovery and synthetic TLS transport checks. It preserves the failed latest-SNMP resolution. No real controller identity, inventory/export, immutable EE or AAP acceptance follows from that offline evidence.

The [local iDRAC7 image candidate](../../ansible/execution-environments/idrac/README.md) subsequently built and passed container driver discovery, a non-root localhost Runner job and six synthetic TLS helper cases. The image ID and private receipts identify that offline result; actual controller trust and export acceptance remain open.

## Bootstrap and installed license follow-up — October 9

The first follow-up SSH attempt restricted authentication to password and failed
before commands ran. iDRAC advertises keyboard-interactive; selecting
`keyboard-interactive,password` with the same keyring credential succeeded.
Strict existing host-key verification remained enabled, and no SSH policy,
credential, algorithm or controller service changed.

Installed `racadm help sslcertdownload` describes server certificate type 1 and
client-local file output, but explicitly says the subcommand is unsupported in
the current firmware SSH interface. No download was attempted. The older vendor
[iDRAC7/8 RACADM reference](https://www.dell.com/support/manuals/en-na/idrac7-8-with-lc-v2.10.10.10/idrac_racadm_pub-v1/sslcertdownload?guid=guid-8c4c22cd-342b-4339-a31d-73ee8b2f1098&lang=en-us)
also distinguishes the remote RACADM interface from firmware RACADM. A remote
client would still need an accepted transport and credential path; installing a
client or disabling HTTPS verification is not a solution established here.

`racadm license help view` and the actual component-scoped read
`racadm license view -c iDRAC.Embedded.1` succeeded. Allowlisted output reports
**iDRAC7 Enterprise License**, **PERPETUAL**, and two **OK** status fields.
Opaque device, transaction and entitlement identifiers were not retained.
This confirms the installed license description/status. It does not test the
specific Server Profile Export/Import feature or prove an export/restore works.

A single focused personal-Chrome session opened the current IP endpoint. The
snapshot could not attach; the authoritative owned-tab list identified a
**Privacy error** page. No application credentials were sent, no certificate
view/download was reached and no warning was bypassed. The owned session was
closed. This is a browser TLS barrier, not evidence of a new browser-policy
rejection or an authenticated iDRAC page. Exact selected-certificate identity
and trusted HTTPS remain unresolved.

Private hashed receipts:
`inventory/local/idrac-bootstrap-capability-2026-10-09/`.
Public observation: `idrac_bootstrap_capability_readback_2026_10_09` in inventory.
No export, license export, certificate action, reset or configuration write ran.
Do not use newer [vendor Redfish certificate-download recipes](https://infohub.delltechnologies.com/en-au/l/methods-to-manage-web-server-certificates-on-idrac/how-to-download-the-certificate-from-idrac/)
as evidence that this exact iDRAC7 firmware exposes that action; its installed
capability and trusted transport have not been verified.

## Existing certificate-name probe — October 10

An unauthenticated handshake collected the current public leaf at `.80:443`: its
self-signed CN is `idrac-9QYZF42`, it has no SAN extension, and its validity runs
from December 2020 to December 2030. A second handshake enabled normal certificate
verification, used that observed leaf as the trust anchor, and selected its
existing CN as the server name. Verification succeeded and the served DER
matched exactly. No credentials were sent or controller settings changed.

This demonstrates a matching-name bootstrap transport candidate. The initial leaf
collection was not independently authenticated, so it does not prove appliance
identity, public trust, or trust for `idrac01.lab.kcd.one` or `.80`. Actual
OpenManage transport compatibility and bootstrap trust admission remain open.
See `idrac_existing_certificate_name_probe_2026_10_10` in
`inventory/network.yaml`; task 7.7 remains incomplete.

The immutable iDRAC execution environment subsequently performed an actual
`ansible.builtin.uri` GET to `/redfish/v1/` with certificate verification enabled,
a container-only mapping of the existing CN to `.80`, and the observed leaf as
its scoped anchor. It returned HTTP 200 with `changed: false`, without credentials
or controller changes. This verifies matching-name TLS compatibility in that
image, while retaining the initial leaf trust uncertainty. Authenticated
OpenManage inventory/SCP export and final management-name trust remain open.
See `idrac_pinned_ee_matching_name_tls_2026_10_10` in inventory.

The subsequent read-only OpenManage inventory attempt failed and returned no
inventory. A focused Requests probe reproduced its TLS name mismatch: this
transport rejects the existing CN-only leaf when SAN matching is required.
A process-local HTTPAdapter supplying an explicit common-name-compatible SSL
context then accepted the matching name and rejected both a trusted wrong name
and an untrusted leaf in actual requests to the controller. Chain and hostname
verification stayed enabled; these three controls sent no credentials and made
no configuration change. The compatibility path is not yet integrated into
OpenManage, and initial leaf trust remains as described above. See
`idrac_legacy_cn_requests_controls_2026_10_10` in inventory.

## Current certificate implementation boundary — October 11

Actual R720 inventory, exact-firmware SCP export and independent encrypted Drive
configuration recovery have since passed. Private SCP acceptance receipt
`7f61781eb969ee8c570d4c7f9e022927d0b7c7ff0534f6bad43e5f46f9e14eb8`
and Drive recovery receipt
`7c1f5664f09a2d967ed3e077250da5b8b0d7e31acab482a8780edfcb6331b104`
record that progress. Configuration recovery does not prove controller restore or
recovery of the installed TLS private key.

The pinned OpenManage 7.6.1 certificate module explicitly requires iDRAC firmware
5.10.10.00 or newer. The locally retained official source archive and module bytes
were independently checked: module SHA-256
`e3ba0fdc781b59dd9bd09ee8c4cc42d4b75428472985967039a6768122da73e7`.
Its [firmware requirement](https://github.com/dell/dellemc-openmanage-ansible-modules/blob/v7.6.1/plugins/modules/idrac_certificates.py)
does not cover the installed 2.65.65.65 firmware, despite broader collection support
for iDRAC7. Do not use this module as a qualified certificate writer here.

Next preparation is a legacy remote RACADM certificate-import path with a separate
per-service key and exact `idrac01.lab.kcd.one` SAN. Confirm installed upload/reset
help, accepted client transport, formats and bounded read-back first. Retain
independent PiKVM and PVE USB access during iDRAC restart. The SCP does not contain
an identified installed certificate/private-key recovery path; an explicit
supported default-certificate fallback may be used without claiming preservation
of the previous leaf. Certificate import, restart, normal trust, renewal and alert
acceptance remain unverified. No certificate mutation occurred in this assessment.

### Installed legacy command help — October 11

Five fresh strict-host-key SSH reads completed: `help sslkeyupload`,
`help sslcertupload`, `help sslcsrgen`, `help sslresetcfg`, and `help racreset`.
Both upload commands explicitly report that this SSH interface does not support
them. Installed certificate help lists types 1–4; do not infer newer type-6 support
from another firmware's guide. `sslresetcfg` documents factory web-certificate
restoration, and `racreset` documents soft/hard management-controller reset.
These are help observations only; neither upload nor reset was executed.

Dell's [legacy remote upload reference](https://www.dell.com/support/manuals/en-us/idrac7-8-with-lc-v2.10.10.10/idrac_racadm_pub-v1/sslcertupload?guid=guid-c1610ee7-2216-4f05-904c-50ae536e8412&lang=en-us)
corroborates the remote-only upload surface. The official
[Linux RACADM repository](https://linux.dell.com/repo/hardware/dsu/os_dependent/RHEL8_64/racadm/)
lists an `srvadmin-idracadm7` package candidate. Package listing is not client,
credential-transport, current-firmware import, or recovery acceptance. Inspect the
client offline and test its read-only transport before any certificate upload.

## Actual legacy remote-client probe — October 11

The isolated official 9.5.0 client loaded successfully with its task-private
OpenSSL dependencies. One fixed `getversion` attempt used interactive credential
input and native `-S` certificate-error rejection. The preceding Python TLS check
accepted the exact observed leaf using a scoped trust anchor and its existing CN.
The native client nevertheless rejected that self-signed certificate and returned
12 before command completion. Its use of the supplied trust-anchor environment
setting is therefore unproven. No upload, reset or controller setting changed.

The exact failed receipt is recorded as
`idrac_legacy_remote_client_probe_2026_10_11` in inventory. Keep this attempt as
failed transport qualification; neither parser/library loading nor the independent
TLS precheck proves native authenticated access. The existing strict-SSH and
accepted scoped Redfish inspection/export paths remain available. A supported
certificate-install path and final trusted management-name HTTPS remain open.

## Corrected legacy client trust path — October 11

Offline inspection of the frozen legacy RACADM binary shows that its TLS path
calls `X509_get_default_cert_file` and passes that compiled-default filename
to `SSL_CTX_load_verify_locations`, with no CA-directory argument. The frozen
library returns `/etc/pki/tls/cert.pem`. The previous failed native probe set
`SSL_CERT_FILE` but did not mount the leaf at this path; that failed receipt
remains historical evidence.

A network-disabled test in the exact immutable image successfully loaded the
sole original leaf from a container-only read-only mount at that filename.
The original DER remains
`8d019f59a31206d317f6419559d422bbdad24cbdc7afab59089b752580710a30`.
The frozen client, libraries and private CA copy retain their recorded hashes;
workstation trust was not changed. Evidence is the private
`idrac-native-trust-preparation-20261011` findings, frozen-input manifest and
`offline-scoped-mount-receipt.json`.

The other-vendor read-only consultation corroborated the fixed-path finding.
The inspected native API surface does not establish hostname validation.
The next prepared test therefore retains `-S`, the exact original leaf as its
sole trust anchor, a separate matching-CN/exact-DER precheck, and one fixed
read-only `getversion`. It uses bootstrap trust on first use; it does not
resolve independent leaf identity or final `idrac01.lab.kcd.one` HTTPS trust.
No new live query, certificate upload or reset ran at this checkpoint.


The subsequent single fixed query passed at 04:11:49 UTC: native return code 0,
empty stderr and no certificate alert. BIOS is 2.9.0; iDRAC and Lifecycle
Controller are 2.65.65.65; IDSDM is 1.10. Receipt SHA-256 is
`eb17ddab99e7b022e3cee067bfe57179143f05cfda9ca1d09bbca115649d4d3c`.
This qualifies the scoped native TOFU bootstrap query. It does not establish
native hostname rejection, independently authenticate the original leaf, or
accept final management-name HTTPS. No device configuration changed.
