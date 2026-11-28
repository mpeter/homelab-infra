# ADR 0019: Complete iDRAC certificate chains in managed clients

Date: 2026-10-11

## Status

Accepted within the authorized management-certificate work; managed-client
implementation and execution-environment acceptance remain pending.

## Context

The installed iDRAC7 serves the selected public certificate for
`idrac01.lab.kcd.one`, but the observed TLS handshake sends only its leaf.
The original bounded acceptance failed with a missing issuer, despite a
successful annotated-chain upload and soft reset. That receipt remains failed;
server-provided chain support is unqualified.

A separate live read-only check supplied the issuance intermediates to a
client using the ordinary Fedora root store, hostname verification and
`PARTIAL_CHAIN` disabled. The verified path ended at a root already present
in the original store, and its leaf matched the issued certificate. The HTTPS
login page returned 200 when the request advertised gzip. Personal Chrome also
loaded that page normally; its rendered page and HTTP capture do not constitute
a cryptographic browser-chain receipt. Dated evidence is in
`inventory/network.yaml`.

## Decision

Managed iDRAC clients may supply the public intermediate chain from the current
issuance artifacts for path building. They must retain normal CA and hostname
validation, disable partial-chain trust, match the selected leaf and require
the terminal certificate to be a self-signed root in their original root store,
outside the supplied chain. Neither the leaf nor a supplied intermediate may
become a terminal trust anchor.

Keep this verifier under the existing certificate owner. Bind each supplied
chain to its issuance leaf, check every verified link's expiry, and repeat
acceptance in each actual client runtime and execution-environment root store.
A workstation result does not qualify AAP or vendor tools. Renewal remains
unaccepted until deployment, read-back and failure delivery pass.

This disposition replaces the server-sent-intermediate prerequisite for
explicitly qualified managed clients. It does not convert the original failed
packet into a pass, qualify server-chain delivery, or authorize a factory
certificate reset. Required browser and other client acceptance remain separate.

## Alternatives considered

- Continue controller uploads and resets until intermediates are served:
  current evidence does not establish a supported repair, while working
  management TLS can be validated without another live certificate change.
- Disable TLS validation or trust the leaf directly: either discards the
  ordinary root-chain validation that the management design requires.
- Introduce a TLS reverse proxy: it adds another management endpoint, service
  and certificate owner before the existing controller path needs one.

## Consequences

Client-supplied intermediates preserve authenticated TLS while placing chain
delivery in the managed client. Clients without that capability still need
their own verified solution. The chain can change at renewal, including its
cross-signed path; it must be obtained from the corresponding issuance rather
than maintained as a permanent intermediate fingerprint.

Sources: [OpenSSL certificate verification](https://docs.openssl.org/3.4/man1/openssl-verification-options/),
[Dell RACADM certificate upload](https://www.dell.com/support/manuals/en-us/idrac7-8-lifecycle-controller-v2.40.40.40/idrac%20racadm%202.40.40.40/sslcertupload?guid=guid-c1610ee7-2216-4f05-904c-50ae536e8412&lang=en-us).
