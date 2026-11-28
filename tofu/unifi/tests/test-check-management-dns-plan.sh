#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
gate=$root/check-management-dns-plan.sh
expected=$root/../../network/management-access/management-dns.tfvars.json.example
manifest=$root/management-dns-accepted-resources.json
provider=registry.opentofu.org/ubiquiti-community/unifi

create_fixture=$(jq -n --arg provider "$provider" --slurpfile expected "$expected" '
  {format_version:"1.2",errored:false,complete:true,
   resource_changes:
    [{address:"unifi_network.default",type:"unifi_network",mode:"managed",
      previous_address:null,provider_name:$provider,
      change:{actions:["no-op"],after_unknown:{}}},
     {address:"unifi_wlan.existing",type:"unifi_wlan",mode:"managed",
      previous_address:null,provider_name:$provider,
      change:{actions:["no-op"],after_unknown:{},
        before:{passphrase:null,passphrase_wo:null},after:{passphrase:null,passphrase_wo:null}}},
     {address:"unifi_client.usb",type:"unifi_client",mode:"managed",
      previous_address:null,provider_name:$provider,
      change:{actions:["no-op"],after_unknown:{},
        before:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",hostname:"usb-management",last_ip:"192.168.0.190"},
        after:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",hostname:"usb-management",last_ip:"192.168.0.190"}}}]
    + [$expected[0].management_dns_records | to_entries[] |
      {address:("unifi_dns_record.management["+(.key|tojson)+"]"),index:.key,
       type:"unifi_dns_record",mode:"managed",previous_address:null,
       provider_name:$provider,
       change:{actions:["create"],before:null,after_unknown:{id:true},
         after:{site:"default",name:.key,record_type:"A",value:.value,
           enabled:true,ttl:"300s",port:null,priority:null,weight:null,timeouts:null}}}]}
')

expect_pass() { printf '%s' "$1" | bash "$gate" "$expected" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$gate" "$expected" >/dev/null 2>&1; then
    echo 'expected DNS plan rejection' >&2
    exit 1
  fi
}
expect_update_pass() {
  if ! printf '%s' "$1" | bash "$gate" --idrac-update "$update_expected" >/dev/null; then
    echo 'expected exact iDRAC DNS update to pass' >&2
    exit 1
  fi
}
expect_update_fail() {
  if printf '%s' "$1" | bash "$gate" --idrac-update "$update_expected" >/dev/null 2>&1; then
    echo 'expected iDRAC DNS update plan rejection' >&2
    exit 1
  fi
}
expect_pve_update_pass() {
  if ! printf '%s' "$1" | bash "$gate" --pve-update "$pve_expected" >/dev/null; then
    echo 'expected exact PVE DNS update to pass' >&2
    exit 1
  fi
}
expect_pve_update_fail() {
  if printf '%s' "$1" | bash "$gate" --pve-update "$pve_expected" >/dev/null 2>&1; then
    echo 'expected PVE DNS update plan rejection' >&2
    exit 1
  fi
}

expect_pass "$create_fixture"
expect_pass "$(jq '.resource_changes |= reverse' <<< "$create_fixture")"
for mutation in \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.value="192.168.0.99" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.name="other.lab.kcd.one" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.record_type="AAAA" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.site="other" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.ttl="1h" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.enabled=false else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after.extra=true else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.after_unknown.value=true else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.actions=["update"] else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" then .change.importing={id:"existing"} else . end)' \
  '.resource_changes += [.resource_changes[] | select(.type == "unifi_dns_record") | .]' \
  '.resource_changes |= map(select(.type != "unifi_dns_record"))' \
  '.resource_changes |= map(if .address == "unifi_wlan.existing" then .change.after.passphrase="example" else . end)' \
  '.output_changes={extra:{actions:["create"]}}' \
  '.diagnostics=[{severity:"error"}]' \
  '.errored=true' \
  '.complete=false'; do
  expect_fail "$(jq "$mutation" <<< "$create_fixture")"
done

tmp=$(mktemp -d "${TMPDIR:-/tmp}/management-dns-plan.XXXXXX")
trap 'command rm -rf -- "$tmp"' EXIT
jq '.management_dns_records["idrac01.lab.kcd.one"]="10.72.10.11" | .management_dns_records["pve01.lab.kcd.one"]="192.168.0.190"' "$expected" > "$tmp/expected.json"
update_expected=$tmp/expected.json
jq '.management_dns_records["idrac01.lab.kcd.one"]="10.72.10.11" | .management_dns_records["pve01.lab.kcd.one"]="10.72.10.10"' "$expected" > "$tmp/pve-expected.json"
pve_expected=$tmp/pve-expected.json

update_fixture=$(jq --arg provider "$provider" --slurpfile manifest "$manifest" '
  def noop($address; $type):
    {address:$address,type:$type,mode:"managed",previous_address:null,
     provider_name:$provider,
     change:{actions:["no-op"],before:{id:$address},after:{id:$address},after_unknown:{}}};
  .resource_changes |= map(
    if .address == "unifi_network.default" then .
    elif .address == "unifi_wlan.existing" then .
    elif .address == "unifi_client.usb" then .
    elif .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then
      .change = {actions:["update"],
        before:(.change.after + {id:"idrac-record"} | .value="192.168.0.80"),
        after:(.change.after + {id:"idrac-record"} | .value="10.72.10.11"),
        after_unknown:{id:false}}
    elif .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then
      .change = {actions:["no-op"],
        before:(.change.after + {id:"pve-record"} | .value="192.168.0.190"),
        after:(.change.after + {id:"pve-record"} | .value="192.168.0.190"),
        after_unknown:{}}
    elif .type == "unifi_dns_record" then
      .change = {actions:["no-op"],before:(.change.after + {id:.index}),
        after:(.change.after + {id:.index}),after_unknown:{}}
    else . end)
  | .resource_changes += [
      $manifest[0][] |
      select(startswith("unifi_firewall_policy.") or startswith("unifi_firewall_zone.") or startswith("unifi_network.lab_routed[")) |
      . as $address | noop($address; ($address | split(".")[0]))
    ]
' <<< "$create_fixture")
expect_update_pass "$update_fixture"

pve_update_fixture=$(jq --arg provider "$provider" '
  .resource_changes |= map(
    if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then
      .change = {actions:["update"],
        before:(.change.after + {id:"pve-record"} | .value="192.168.0.190"),
        after:(.change.after + {id:"pve-record"} | .value="10.72.10.10"),after_unknown:{id:false}}
    elif .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then
      .change = {actions:["no-op"],before:(.change.after + {id:"idrac-record"}),
        after:(.change.after + {id:"idrac-record"}),after_unknown:{}}
    else . end)
' <<< "$update_fixture")
expect_pve_update_pass "$pve_update_fixture"
for mutation in \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then .change.before.value="192.168.0.99" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then .change.after.value="10.72.10.12" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then .change.actions=["update"] else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then .change.importing={id:"pve-record"} else . end)'; do
  expect_pve_update_fail "$(jq "$mutation" <<< "$pve_update_fixture")"
done

usb='unifi_client.usb'
drift=$(jq --arg provider "$provider" '
  .resource_drift=[{
    address:"unifi_client.usb",type:"unifi_client",mode:"managed",
    provider_name:$provider,
    change:{actions:["update"],
      before:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",hostname:"usb-management",last_ip:"192.168.0.181"},
      after:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",hostname:"usb-management",last_ip:"192.168.0.190"},
      after_unknown:{}}
  }]
' <<< "$update_fixture")
expect_update_pass "$drift"

for mutation in \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then .change.before.value="192.168.0.81" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then .change.after.value="10.72.10.12" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "nas01.lab.kcd.one" then .change.actions=["update"] else . end)' \
  '.resource_changes |= map(if .type == "unifi_firewall_policy" then .change.actions=["update"] else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then .change.before.value="192.168.0.99" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "pve01.lab.kcd.one" then .change.before.name="other.lab.kcd.one" else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then .change.importing={id:"idrac-record"} else . end)' \
  '.resource_changes |= map(if .type == "unifi_dns_record" and .index == "idrac01.lab.kcd.one" then .change.after_unknown.extra=true else . end)' \
  '.resource_changes |= map(if .type == "unifi_firewall_policy" then .provider_name="registry.opentofu.org/other/unifi" else . end)' \
  '.resource_changes |= map(if .type == "unifi_firewall_policy" then .module_address="module.other" else . end)' \
  '.resource_changes |= map(if .type == "unifi_firewall_policy" then .previous_address="unifi_firewall_policy.old" else . end)' \
  '.resource_changes |= map(if .type == "unifi_firewall_policy" then .change.after_unknown={name:true} else . end)' \
  '.resource_changes |= map(select(.type != "unifi_firewall_policy"))' \
  '.resource_drift=[{}]' \
  '.resource_drift=[{},{}]' \
  '.resource_drift[0].change.after.hostname="changed"' \
  '.resource_drift[0].change.after.mac="00:11:22:33:44:55"' \
  '.resource_drift[0].change.after.fixed_ip="192.168.0.188"' \
  '.resource_drift[0].change.after_unknown.last_ip=true' \
  '.resource_drift[0].change.importing={id:"3c:18:a0:44:1e:95"}' \
  '.resource_drift[0].change.after.last_ip=null' \
  '.resource_drift[0].change.before.last_ip=17' \
  '.resource_changes |= map(if .address == "unifi_client.usb" then .change.after.last_ip="192.168.0.181" else . end)'; do
  expect_update_fail "$(jq "$mutation" <<< "$update_fixture")"
done

expect_fail 'not JSON'
expect_fail "$create_fixture$create_fixture"
if printf '%s' "$create_fixture" | bash "$root/check-plan.sh" --network-wlan-client-nochange >/dev/null 2>&1; then
  echo 'legacy baseline gate unexpectedly admitted DNS changes' >&2
  exit 1
fi
echo 'management DNS plan tests PASS'
