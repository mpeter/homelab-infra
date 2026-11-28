# Site Magic key difference — October 16, 2026

The evidence does not establish either intentional regeneration or a defect.
This difference remains a limit on native-backup fidelity, but does not block
independent R8 or management-access work. No Site Magic tunnels are configured.
Tasks 7.2, 7.6 and 7.7 remain open against their other acceptance gaps.

## Evidence and causal limit

The single authorized native restore completed. Of 38 selected configuration
endpoint comparisons, 37 match after documented runtime exclusions. The enabled
`magic_site_to_site_vpn` setting has different public/private key values; its
configured-tunnel collection is empty before and after. This is an identity-key
difference, not evidence of ordinary session rekeying.

The source backup was created around 04:29 UTC; the comparison baseline was
captured around 04:35 UTC, six minutes later. The backup payload has not been
decoded. Consequently, the comparison cannot distinguish restoration of older
backed-up keys from regeneration during restore or an intervening change. It
does not prove that restore generated new keys.

Two authenticated normal-TLS GET pairs at 05:28:06 UTC found no tunnels and a
valid matching Curve25519 key pair, unchanged across those consecutive reads.
That rules out change between these two samples only. No raw key values were
retained. Receipt:
`inventory/local/m7-restore-readiness-2026-10-16/site-magic-current-readonly.json`.

Ubiquiti's [SD-WAN documentation](https://help.ui.com/hc/en-us/articles/16750417515159-UniFi-Gateway-Setting-Up-SD-WAN-with-UniFi-Site-Manager-and-Fabrics)
describes centrally configured fabrics and topologies, but supplies no restore
key-lifecycle contract. The [Network 10.6.106 release notes](https://community.ui.com/releases/UniFi-Network-Application-10-6-106/f206c01d-3f73-471b-b4a5-2da48f157ea6)
do not establish intentional regeneration either. Focused primary-source
research found no explicit guarantee; absence of documentation is not proof of
a bug. SSH host-key behavior and WireGuard session rekeys do not answer this
identity-key question.

## Disposition and decisive evidence

Keep the exact discrepancy visible; do not claim complete configuration equality
or expected regeneration. A Claude read-only second opinion agreed that this
does not block independent work. Its suggested qualified task acceptance does
not close 7.2: representative forwarding recovery and other criteria remain.
Consult receipt: `inventory/local/m7-restore-readiness-2026-10-16/site-magic-second-opinion.txt`.

No additional restore or key mutation is justified. Revisit before creating any
Site Magic peer/fabric. A vendor-supported inspection of this exact source
backup, or an explicit version-specific vendor lifecycle statement, would
resolve the narrow fidelity question. A future configured fabric would also
need actual peer identity and connectivity checks; key validity alone is not
end-to-end acceptance.
