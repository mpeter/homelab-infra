# Management A record preparation

Task 7.7 uses the accepted UDM management authority in ADR 0017. The existing
UniFi OpenTofu root now contains `unifi_dns_record.management`, driven by an
explicit map of the three approved management names. Its default is empty, so
adding this configuration does not enable records in the adopted environment.
It uses the existing site, verified TLS provider configuration, pinned package
and encrypted state owner. No second writable state owner is introduced.

The adjacent `management-dns.tfvars.json.example` is an explicit input, not an
automatically loaded variable file. Its current values are PVE
`10.72.10.10`, iDRAC `10.72.10.11`, and NAS `192.168.0.186`. The PVE A record
still has the old `.190` value and needs a single exact update through the
existing encrypted state owner. Regenerate the saved plan from current state
and admit only `--pve-update`; the earlier iDRAC update was separately admitted
by `--idrac-update`. PVE's named certificate remains valid for
`pve01.lab.kcd.one`; until DNS read-back succeeds, verify it with a normal TLS
connection that explicitly resolves the name to `10.72.10.10`.

The A-record TTL is 300 seconds. No AAAA address, service alias, DHCP suffix or
conditional forwarding setting is selected by this candidate.

## Before the first apply

1. Refresh the static and client-derived DNS reads and query the gateway for
   each exact name. Preserve the unrelated household record and Default's
   `localdomain` suffix. If a name already exists, resolve its ownership and
   import its ID before planning; do not create a competing record.
2. Verify current target addresses and preserve the adopted network/WLAN
   no-change baseline. Refresh network recovery before a controller write.
3. Use the existing encrypted backend, pinned provider and scoped credential
   process. Enable only these three records through an explicit variable file.
   Inspect the complete plan for three intended creates and no network, WLAN,
   household-record or other changes. A conflicting existing record instead
   needs an import plan followed by no-change acceptance.
4. Pipe the saved plan JSON into `tofu/unifi/check-management-dns-plan.sh`
   with the independently checked expected-record variable file. This gate
   accepts only the three exact creates and reuses the unchanged network/WLAN
   no-change checker for the adopted baseline and whole-plan status. Both test
   suites and an actual read-only controller plan passed on 2026-10-10 UTC.
   Creation, import and subsequent read fidelity still need live acceptance.
5. The operator lifted the UniFi, R720 and Brocade maintenance-window
   restriction for the October 10 weekend. Keep the configuration recovery and
   exact-plan gates above. Read back each resulting record and actual gateway A answers.
   Check AAAA and public recursive answers separately. Test the named LAN/VPN
   sources and certificates through normal hostname and chain validation.

## Recovery and acceptance

Keep the created record IDs and exact preimage in the private change receipt.
If a new record must be removed, admit a plan that deletes only the records
created by this operation, after checking for concurrent changes. Imported
records require restoration of their verified preimage instead. Do not delete
the client-derived household record or alter the Default network to roll back
this change.

Static management records do not require IdM to exist. Conditional forwarding
for later service DNS remains a separate provider capability question; do not
encode an unsupported record type to resolve it. Schema validation is not live
DNS or certificate acceptance. Task 7.7 remains incomplete.

## October 10 applied read-back

The explicit pre-transition map was applied through the canonical encrypted
UniFi backend. The saved plan admitted only the three DNS creations and three
adopted-resource no-ops. API read-back confirms enabled A records with TTL 300,
and direct queries to gateway `192.168.0.1` return `.190` for PVE, `.80` for
iDRAC and `.186` for NAS. The follow-up whole-root plan reports no changes.
See `unifi_management_dns_apply_2026_10_10` in inventory. The default map remains
empty; future normal plans must include the explicit management DNS input to
preserve these managed records. This does not establish management-name
certificate trust, VPN access or Task 7.7 completion.

## October 13 PVE address reconciliation

The accepted USB management path moved PVE from `.190` to `10.72.10.10`, but
the gateway and workstation still returned `.190` for `pve01.lab.kcd.one`.
The existing resource is already managed by this root, so update its value in
place and preserve its ID. The exact-plan gate admits only that one update,
requires the iDRAC `.11` and NAS `.186` records plus every other accepted
resource to remain unchanged, and rejects imports, replacements or unrelated
drift. After apply, read the resource from the controller and query both the
gateway and workstation resolver; then test PVE HTTPS with its normal hostname
and CA without an override.
