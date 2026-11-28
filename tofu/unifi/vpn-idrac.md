# Named VPN peer to iDRAC HTTPS

`enable_vpn_idrac_https` defaults to false. Enabling it prepares exactly two
policies: `lab-vpn-idrac-https` and `lab-vpn-idrac-https-return`. The forward
policy permits IPv4 TCP from Matts-iPhone `192.168.4.10/32` in Vpn
`6882db3358c4e952bbf32ae8` to `10.72.10.11/32:443` in lab-management
`6acb364c6944bec33c97920a`. Its reverse permits only `ESTABLISHED` and `RELATED`
traffic, with source port 443. Automatic response-policy creation is disabled.
Both resources use `prevent_destroy`; index remains controller-assigned.

The exception does not establish the identity of a device using that source IP.
Admission requires a fresh controller read-back binding this exact address to
the intended VPN peer, current backups and the parent change's recovery custody.
Policy creation must be followed by controller read-back and packet tests to
establish effective ordering ahead of the built-in block and actual access.
The provider cannot manage policy ordering.

## Saved-plan admission

Pass a private decrypted current state pull as the baseline argument; pipe the
saved plan JSON through stdin. Keep both out of version control.

```sh
bash tofu/unifi/check-vpn-idrac-plan.sh --create baseline-state.json < plan.json
bash tofu/unifi/check-vpn-idrac-plan.sh --nochange after-state.json < after-plan.json
```

Create mode requires the exact 37 addresses in
`management-dns-accepted-resources.json`, unchanged from the supplied baseline,
plus precisely the two policy creates. Post-apply mode requires all 39 resources
unchanged and revalidates the exact exception. Both modes preserve PVE DNS at
`192.168.0.190` and iDRAC DNS at `10.72.10.11`; the separate prepared PVE DNS
update is outside this exception. Imports, replacements, deletes, moves,
unrelated actions, resource drift and unknown security fields are rejected.
The existing core plan gate is also run on the validated three core resources.

The pinned `0.59.0+homelab.2` schema retained under
`homelab-private/providers/unifi/0.59.0+homelab.2/linux_amd64/fixture/schema.json`
is the basis for computed-field admission. Policy `id`, `index`, endpoint
`matching_target_type`, `icmp_typename` and `icmp_v6_typename` are computed-only.
The optional/computed unused endpoint `port` can also be unknown when its
`port_matching_type` is `ANY`. Unknown computed fields require absent/null after
values. Known endpoint target types must be `SPECIFIC`; known unused ports must
be null or empty. Known ICMP metadata must be null, empty or exactly `ANY`.
The HTTPS port and every configured packet
match must be known and exact. No-op mode admits no unknown values.

The provider source at retained upstream commit
`0b36e14d0f857571e53278a485d9714f71c12123` declares the ICMP metadata computed
with `UseStateForUnknown` in `unifi/firewall_policy_resource.go`; its
`firewallPolicyToModel` copies both firmware values independently of protocol,
and `modelToFirewallPolicy` preserves them. The adjacent
`TestFirewallPolicyPreservesFirmwareFields` explicitly checks `ANY` round trips.
The October 15 post-create TCP policy read-back reported both values as `ANY`.
This observed firmware representation is admitted only while the complete
policy still matches the exact TCP exception; it does not admit ICMP traffic.

Offline checks:

```sh
bash -n tofu/unifi/check-vpn-idrac-plan.sh tofu/unifi/tests/test-check-vpn-idrac-plan.sh
bash tofu/unifi/tests/test-check-vpn-idrac-plan.sh
tofu fmt -check tofu/unifi/vpn-idrac.tf
```

Validate the complete configuration in an isolated scratch copy initialized
with `-backend=false` and the retained provider mirror. These checks do not
perform a live plan, API mutation or apply and do not establish packet acceptance.
