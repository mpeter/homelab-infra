# iDRAC7 certificate preparation

These workstation helpers prepare one independent certificate for
`idrac01.lab.kcd.one`. Ansible owns deployment; this directory provides a narrow
legacy RACADM adapter because OpenManage 7.6.1's certificate module requires
firmware newer than the installed iDRAC7 2.65.65.65. Initial execution is attended.
No scheduled renewal or AAP deployment has been accepted yet.

`issuer.py` builds one fixed Certbot DNS-Cloudflare order using the qualified
5.8.0 image, RSA2048, the selected personal contact, and the exact single SAN.
It does not execute an order. Production and staging state are disjoint under
`~/.local/state/homelab-certificates/idrac01/`; directories are owner0700 and
private files owner0600. Keep account keys and service keys outside Git and the
temporary scratch tree. The ephemeral DNS credential lives outside that state
in a separate private directory and is mounted read-only; secret values never
appear in argv. The existing token can edit the whole `kcd.one` zone, so compare
the complete DNS inventory before and after the order and inspect ambiguous
cleanup before another attempt.

`legacy.py` validates the selected public leaf/fullchain and matching traditional
RSA key, then permits only one explicitly authorized `sslkeyupload -t 1` and one
matching `sslcertupload -t 1`. Uploads use the frozen remote RACADM9.5 runtime,
read-only mounts, stdin credentials, bounded execution, and an exclusive durable
intent before submission. An existing intent blocks replay. A private result
receipt records the outcome; native rc0 is still unverified. There is no generic
command interface, reset implementation, or automatic retry.

Initial transport retains native `-S` and mounts only the exact original
self-signed leaf at `/etc/pki/tls/cert.pem`. A separate strict Python TLS check
requires original CN `idrac-9QYZF42` and original DER fingerprint. This is a
narrowly admitted TOFU bootstrap. Native hostname rejection and independent
authentication of the original leaf remain unproven. It does not establish trust
for the desired management name. The older `SSL_CERT_FILE` attempt remains a
failed historical result.

## Prepared attended renewal transport

`RuntimePaths.issued_trust` opts into the current issued-certificate mode;
leaving it unset preserves the original bootstrap behavior. Supply `IssuedTrust`
with private current-leaf, issuance-chain and native-CA-bundle paths plus the
independently recorded current leaf DER and chain-byte SHA256 hashes. These are
transport inputs for the currently served certificate, separate from the new
upload artifacts and their pins. The native bundle must contain exactly the
verified terminal ordinary root followed by the current issuance intermediates,
with no leaf, unrelated CA or other PEM material.

The precheck uses the existing shared verifier, normal system roots, the exact
management hostname, current leaf and original-root terminal anchor, with
`PARTIAL_CHAIN` disabled. It connects directly to `10.72.10.11`; the native
command also uses that fixed address, avoiding a second DNS resolution. Public
CA roots trust other certificates issued under those roots. They do not narrow
native identity to this lab certificate.

The retained frozen RACADM source inspection establishes its compiled-default
CA-file loading and chain-error callback; prior native help/view reads accepted
ordinary roots plus issuance intermediates. It does not establish native
hostname or exact-current-leaf enforcement. Those checks occur in the separate
Python connection. Another valid certificate under the selected root could be
accepted on the native credential connection. Therefore `execute_upload` rejects
issued mode unless the caller explicitly passes
`accept_native_identity_gap=True`; its default is false. This flag records a
caller's accepted disposition, and is not evidence of operator approval. The
journal retains the verified Python path, native bundle hash, fixed address and
explicit native identity limitations. Native `-S` remains required.

For an explicitly approved attended renewal, reuse the existing pinned issuer,
private encrypted custody/restore checks and new artifact pins. Establish the
current-certificate precheck and accepted native identity disposition, then
perform the existing one key upload and matching certificate upload with a fresh
private journal. Preserve ambiguous intent and inspect rather than replay. Use
strict authenticated SSH out of band for the separately authorized conditional
reset or documented factory fallback. Verify the new served leaf, ordinary
root/name path, application response and expiry after deployment; archive its
renewed service material under the existing recovery owner. A factory fallback
does not restore the old private key. This is prepared capability only: no live
issued-mode upload, scheduled renewal, monitoring, rollback exercise or AAP
workflow is qualified by these source changes.

The live packet must establish these gates in order:

1. Accept the existing SCP backup and independent restore evidence, confirm
   PiKVM/PVE USB and strict SSH recovery access, and release console operations.
2. Authorize one production order, snapshot the whole DNS zone, issue through
   the pinned issuer, inspect cleanup, and validate leaf/chain/key. Convert only
   a private upload copy to traditional RSA PEM. Archive the new account and
   service material encrypted independently and actually restore it before
   upload; compare the restored public SPKI to the selected leaf.
3. Pin the issued public artifacts and the exact reviewed source revision.
   Submit the key once, then the matching fullchain once. A partial or ambiguous
   result requires controller inspection and review; never replay to diagnose it.
4. Inspect the actual certificate-upload response. If it definitely requires a
   reset and the old certificate remains active, use the separately authorized
   strict SSH `racadm racreset soft` once. If the controller already restarted or
   serves the new leaf, issue no additional reset.
5. Verify normal CA/name TLS over actual UDM DNS to `idrac01.lab.kcd.one`, exact
   selected served DER, validity, server-provided intermediates and an HTTPS
   application response. Do not load the original or new leaf as a trust anchor.
   Browser/API and R720/guest-health read-back belong to the live packet owner.
6. Predeclare the bounded readiness window and separately authorize strict SSH
   `racadm sslresetcfg` for confirmed terminal no-TLS, wrong-leaf/name or missing
   chain failures. Ambiguous submission alone does not trigger a reset. Factory
   fallback restarts the web service and produces factory certificate state;
   it does not restore the original private key. Capture the replacement public
   identity before preparing another trust check.

Actual iDRAC7 fullchain import/serving remains unqualified. An accepted upload,
ACME renewal or scheduler invocation is never appliance acceptance. Before
declaring renewal operational, version and verify maintenance-aware renewal,
changed-leaf deployment, conditional reset, normal TLS read-back, failure delivery
and expiry monitoring. Reuse these narrow helpers rather than adding a second
certificate owner.

## October 11 managed-client disposition

[ADR 0019](../../docs/decisions/0019-complete-idrac-certificate-chains-in-managed-clients.md)
permits current issuance intermediates as client-side path-building inputs,
with ordinary root/name validation and partial-chain trust disabled. A separate
live check verified the selected leaf and a terminal root in the original
Fedora store; a gzip-capable HTTPS request returned the login page. This is
separate evidence, not a pass of the original server-chain acceptance window.

For explicitly qualified clients, this replaces gate 5's server-provided
intermediate prerequisite. Preserve the original failed packet and keep server
chain delivery unqualified. This disposition does not trigger gate 6's factory
reset. AAP execution-environment trust, browser-chain evidence and operational
renewal still require their own acceptance. Do not add either leaf certificate
as a trust anchor or enable `PARTIAL_CHAIN`.

Offline checks:

```sh
pytest -q ansible/idrac-certificates/test_issuer.py ansible/idrac-certificates/test_legacy.py
ruff check ansible/idrac-certificates
ruff format --check ansible/idrac-certificates
mypy --strict ansible/idrac-certificates/issuer.py ansible/idrac-certificates/legacy.py
```

Sources: [Certbot DNS plugin](https://certbot-dns-cloudflare.readthedocs.io/en/stable/),
[Certbot state and renewal](https://eff-certbot.readthedocs.io/en/stable/using.html),
[Dell legacy external key/certificate import](https://www.dell.com/support/manuals/en-ca/idrac7-8-with-lc-v2.20.20.20/idrac8_2.10.10.10_ug-v2/uploading-server-certificate-using-racadm?guid=guid-0531ef80-208d-4186-aef4-27fc0fa2aba9&lang=en-us).
