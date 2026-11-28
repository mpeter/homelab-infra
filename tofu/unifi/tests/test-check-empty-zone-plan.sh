#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
gate=$root/check-empty-zone-plan.sh
expected=$root/../../network/management-access/management-dns.tfvars.json.example
fixture=$(jq -n --slurpfile expected "$expected" '
  "registry.opentofu.org/ubiquiti-community/unifi" as $provider |
  def r($address; $type; $values):
    {address:$address,type:$type,mode:"managed",provider_name:$provider,
     change:{actions:["no-op"],before:$values,after:$values,after_unknown:{}}};
  {format_version:"1.2",terraform_version:"1.13.0",errored:false,complete:true,
   variables:{enable_lab_firewall_zones:{value:true},enable_lab_segmentation:{value:false}},resource_changes:
   [r("unifi_network.default";"unifi_network";{id:"network",site:"default",name:"Default",vlan_id:0}),
    r("unifi_wlan.existing";"unifi_wlan";{id:"wlan",passphrase:null,passphrase_wo:null}),
    r("unifi_client.usb";"unifi_client";{id:"client",mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190"})] +
   [$expected[0].management_dns_records | to_entries[] | . as $dns |
    r(("unifi_dns_record.management["+(.key|tojson)+"]");"unifi_dns_record";
      {id:("dns-"+.key),site:"default",name:.key,record_type:"A",value:.value,
       enabled:true,ttl:"300s",port:null,priority:null,weight:null,timeouts:null}) + {index:$dns.key}] +
   ["management","development","openshift","services" | . as $key |
    {address:("unifi_firewall_zone.lab["+($key|tojson)+"]"),index:$key,type:"unifi_firewall_zone",
     mode:"managed",provider_name:$provider,change:{actions:["create"],before:null,
       after:{site:"default",name:("lab-"+$key),timeouts:null},
       after_unknown:{id:true,zone_key:true,default_zone:true,network_ids:true}}}]} |
   .configuration={provider_config:{unifi:{full_name:$provider,version_constraint:"= 0.59.0+homelab.2"}},
     root_module:{resources:([.resource_changes[:3][] | {address,type,mode,provider_config_key:"unifi"}] +
       [{address:"unifi_dns_record.management",type:"unifi_dns_record",mode:"managed",provider_config_key:"unifi"},
        {address:"unifi_firewall_zone.lab",type:"unifi_firewall_zone",mode:"managed",provider_config_key:"unifi",
         expressions:{site:{constant_value:"default"},name:{references:["each.value.name","each.value"]}}},
        {address:"unifi_network.lab_routed",type:"unifi_network",mode:"managed",provider_config_key:"unifi"},
        {address:"unifi_network.lab_storage",type:"unifi_network",mode:"managed",provider_config_key:"unifi"}])}} |
   .planned_values={root_module:{resources:[.resource_changes[] | {address,type,mode,provider_name,index,values:.change.after}]}}
')
# Keep planned values aligned for mutations intended to test other contracts.
align='. as $p | .planned_values.root_module.resources=[$p.resource_changes[] | {address,type,mode,provider_name,index,values:.change.after}]'
expect_pass() { printf '%s' "$1" | bash "$gate" "$expected" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$gate" "$expected" >/dev/null 2>&1; then
    echo "expected empty zone plan rejection: ${2:-invalid fixture}" >&2
    exit 1
  fi
}
expect_pass "$fixture"
# OpenTofu normalizes an exact equality constraint by omitting the equals sign.
expect_pass "$(jq '.configuration.provider_config.unifi.version_constraint="0.59.0+homelab.2" | del(.complete)' <<< "$fixture")"
expect_pass "$(jq '.resource_changes |= reverse' <<< "$fixture")"
expect_pass "$(jq 'del(.complete)' <<< "$fixture")"
expect_pass "$(jq '.resource_changes[6:10] |= map(.change.after += {id:null,zone_key:null,default_zone:null,network_ids:null}) | '"$align" <<< "$fixture")"
expect_pass "$(jq '.resource_changes[6:10] |= map(.change.after += {id:"new-id",zone_key:"new-key",default_zone:false,network_ids:[]} | .change.after_unknown={}) | '"$align" <<< "$fixture")"
for mutation in \
  '.resource_changes += [.resource_changes[6]]' \
  '.resource_changes |= .[:9]' \
  '.resource_changes[6].index="foreign"' \
  '.resource_changes[6].address="unifi_firewall_zone.other"' \
  '.resource_changes[6].type="unifi_network"' \
  '.resource_changes[6].change.after.name="other"' \
  '.resource_changes[6].change.after.site="other"' \
  '.resource_changes[6].change.after.network_ids=["network"]' \
  '.resource_changes[6].change.after_unknown.network_ids=[true]' \
  '.resource_changes[6].change.after_unknown.site=true' \
  '.resource_changes[6].change.after_unknown.name=true' \
  '.resource_changes[6].change.after_unknown.extra=true' \
  '.resource_changes[6].change.after.extra=false' \
  '.resource_changes[6].change.after.timeouts={create:"1h"}' \
  '.resource_changes[6].change.after.default_zone=true' \
  '.resource_changes[6].change.after_unknown.id="true"' \
  '.resource_changes[6].change.after.id="id"' \
  'del(.resource_changes[6].change.after_unknown)' \
  '.resource_changes[6].change.actions=["delete","create"]' \
  '.resource_changes[6].change.actions=["update"]' \
  '.resource_changes[6].change.before={id:"existing"}' \
  '.resource_changes[6].change.importing={id:"existing"}' \
  '.resource_changes[6].previous_address="old"' \
  '.resource_changes[6].mode="data"' \
  '.resource_changes[6].provider_name="other"' \
  '.configuration.root_module.resources[4].expressions.network_ids={constant_value:[]}' \
  '.configuration.root_module.resources[4].expressions.network_ids={references:["unifi_network.default.id"]}' \
  '.configuration.root_module.resources[4].expressions.site.constant_value="other"' \
  '.configuration.root_module.resources[4].expressions.name={constant_value:"other"}' \
  '.configuration.root_module.resources[4].address="unifi_firewall_zone.other"' \
  '.configuration.root_module.resources[4].type="unifi_network"' \
  '.configuration.root_module.resources[4].provider_config_key="other"' \
  '.configuration.root_module.resources += [.configuration.root_module.resources[4]]' \
  '.configuration.root_module.module_calls={other:{}}' \
  '.configuration.provider_config.unifi.version_constraint="= 0.59.0"' \
  '.configuration.provider_config.unifi.version_constraint="0.59.0"' \
  '.configuration.provider_config.unifi.version_constraint="= 0.59.0+homelab.1"' \
  '.configuration.provider_config.unifi.version_constraint=">= 0.59.0+homelab.2"' \
  '.configuration.provider_config.unifi.version_constraint="~> 0.59.0"' \
  '.configuration.provider_config.unifi.version_constraint=""' \
  '.configuration.provider_config.unifi.version_constraint=null' \
  '.configuration.provider_config.unifi.full_name="other"' \
  '.variables.enable_lab_firewall_zones.value=false' \
  '.variables.enable_lab_segmentation.value=true' \
  '.resource_changes[3].change.after.value="192.168.0.99"' \
  '.resource_changes[3].change.after_unknown.value=true' \
  '.resource_changes[3].change.actions=["create"]' \
  '.resource_changes[3].change.importing={id:"dns"}' \
  '.resource_changes[0].change.after.vlan_id=72' \
  '.resource_changes[0].change.actions=["update"]' \
  '.resource_changes[0].change.importing={id:"network"}' \
  '.resource_changes[1].change.after_unknown.passphrase=true' \
  '.resource_changes[2].change.after.fixed_ip="192.168.0.99"' \
  '.resource_changes[2].change.before.fixed_ip="192.168.0.99" | .resource_changes[2].change.after.fixed_ip="192.168.0.99"' \
  '.planned_values.root_module.child_modules=[]' \
  '.planned_values.outputs={extra:{}}' \
  '.errored=true' \
  '.complete=false' \
  'del(.complete) | .terraform_version="1.12.0"' \
  '.deferred_changes=[{}]' \
  '.resource_drift=[{}]' \
  '.output_changes={extra:{}}' \
  '.diagnostics=[{severity:"error"}]'; do
  expect_fail "$(jq "$mutation | $align" <<< "$fixture")" "$mutation"
done
for mutation in \
  '.planned_values.root_module.resources[6].values.name="other"' \
  '.planned_values.root_module.resources[6].type="unifi_network"' \
  '.planned_values.root_module.resources += [.planned_values.root_module.resources[6]]' \
  'del(.planned_values)' \
  'del(.configuration)'; do
  expect_fail "$(jq "$mutation" <<< "$fixture")" "$mutation"
done
expect_fail 'not JSON'
expect_fail "$fixture$fixture"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/empty-zone-plan.XXXXXX")
trap 'command rm -rf -- "$tmp"' EXIT
for mutation in \
  '.management_dns_records["pve01.lab.kcd.one"]="192.168.0.99"' \
  '.management_dns_records["pve01.lab.kcd.one"]="999.168.0.188"' \
  'del(.management_dns_records["pve01.lab.kcd.one"])' \
  '.extra=true'; do
  jq "$mutation" "$expected" > "$tmp/expected.json"
  if printf '%s' "$fixture" | bash "$gate" "$tmp/expected.json" >/dev/null 2>&1; then
    echo 'expected DNS input rejection' >&2
    exit 1
  fi
done
# Match plan DNS values to the expected input so this tests IPv4 validation itself.
for value in '192.168.0.191' '999.168.0.190' '192x168x0x190' '192\168\0\190' '192.168.0' '192.168.0.190.1' '-1.168.0.190'; do
  jq --arg value "$value" '.management_dns_records["pve01.lab.kcd.one"]=$value' "$expected" > "$tmp/expected.json"
  matching=$(jq --arg value "$value" '
    .resource_changes |= map(if .index == "pve01.lab.kcd.one" then
      .change.before.value=$value | .change.after.value=$value else . end) | '"$align" <<< "$fixture")
  if [[ $value == '192.168.0.191' ]]; then
    printf '%s' "$matching" | bash "$gate" "$tmp/expected.json" >/dev/null
  elif printf '%s' "$matching" | bash "$gate" "$tmp/expected.json" >/dev/null 2>&1; then
    echo "expected IPv4 input rejection: $value" >&2
    exit 1
  fi
done
if printf '%s' "$fixture" | bash "$root/check-plan.sh" --network-wlan-client-nochange >/dev/null 2>&1; then
  echo 'legacy baseline gate unexpectedly admitted zone changes' >&2
  exit 1
fi
echo 'empty zone plan tests PASS'
