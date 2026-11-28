#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
scratch_parent="${XDG_CACHE_HOME:-$HOME/.cache}/agent-scratch"
mkdir -p "$scratch_parent"
tmp=$(mktemp -d "$scratch_parent/vpn-idrac-tests.XXXXXX")
trap 'command rm -rf -- "$tmp"' EXIT
# The endpoint, schedule and computed fields follow the pinned homelab.2
# provider schema and existing firewall-policy create fixtures.
jq -n --slurpfile manifest "$root/management-dns-accepted-resources.json" '
  {version:4,serial:42,outputs:{},resources:[$manifest[0][] |
    capture("^(?<type>[^.]+)\\.(?<name>[^\\[]+)(?:\\[(?<key>.*)\\])?$") |
    . as $r | {type:.type,name:.name,instances:[{
      index_key:(if .key == null then null else (.key|fromjson) end),
      attributes:({id:(.type+"."+.name)} +
        if .type == "unifi_wlan" then {passphrase:null,passphrase_wo:null}
        elif .type == "unifi_client" then {mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",last_ip:"192.168.0.190"}
        elif .type == "unifi_dns_record" then
          {site:"default",name:(.key|fromjson),record_type:"A",enabled:true,ttl:"300s",
           value:(if .key == "\"idrac01.lab.kcd.one\"" then "10.72.10.11"
                  elif .key == "\"pve01.lab.kcd.one\"" then "192.168.0.190" else "192.168.0.186" end)}
        else {} end)}]}]}
' > "$tmp/state.json"
fixture=$(jq -n --slurpfile state "$tmp/state.json" '
  "registry.opentofu.org/ubiquiti-community/unifi" as $provider |
  def ep($zone;$ip;$port):
    {zone_id:$zone,matching_target:"IP",matching_target_type:null,ips:[$ip],network_ids:[],client_macs:[],
     web_domains:[],regions:[],port:$port,port_matching_type:(if $port == null then "ANY" else "SPECIFIC" end),
     ip_group_id:"",port_group_id:"",match_opposite_ips:false,match_opposite_networks:false,
     match_opposite_ports:false,match_mac:false};
  ep("6882db3358c4e952bbf32ae8";"192.168.4.10/32";null) as $peer |
  ep("6acb364c6944bec33c97920a";"10.72.10.11/32";"443") as $service |
  {format_version:"1.2",terraform_version:"1.13.0",errored:false,complete:true,
   variables:{enable_vpn_idrac_https:{value:true},enable_lab_management_boundary:{value:true},
     enable_lab_firewall_policies:{value:true},enable_lab_firewall_zones:{value:true},enable_lab_segmentation:{value:false}},
   configuration:{provider_config:{unifi:{full_name:$provider,version_constraint:"= 0.59.0+homelab.2"}},
     root_module:{resources:[{address:"unifi_firewall_policy.vpn_idrac",mode:"managed",type:"unifi_firewall_policy",
       provider_config_key:"unifi",expressions:(["site","name","action","enabled","protocol","ip_version",
         "connection_state_type","connection_states","create_allow_respond","match_opposite_protocol",
         "description","logging","source","destination","schedule"]|map({key:.,value:{}})|from_entries)}]}},
   resource_changes:([$state[0].resources[]|. as $r|.instances[]|
     {address:($r.type+"."+$r.name+(if .index_key == null then "" else "["+(.index_key|tojson)+"]" end)),
      type:$r.type,index:.index_key,mode:"managed",provider_name:$provider,
      change:{actions:["no-op"],before:.attributes,after:.attributes,after_unknown:{}}}] +
    ["https","https-return"|. as $key|
      {address:("unifi_firewall_policy.vpn_idrac["+($key|tojson)+"]"),type:"unifi_firewall_policy",
       index:$key,mode:"managed",provider_name:$provider,
       change:{actions:["create"],before:null,
         after_unknown:{id:true,index:true,icmp_typename:true,icmp_v6_typename:true,
           source:{matching_target_type:true},destination:{matching_target_type:true}},
         after:{site:"default",name:("lab-vpn-idrac-"+$key),action:"ALLOW",enabled:true,
           protocol:"tcp",ip_version:"IPV4",connection_state_type:(if $key == "https" then "ALL" else "CUSTOM" end),
           connection_states:(if $key == "https" then [] else ["ESTABLISHED","RELATED"] end),
           create_allow_respond:false,match_opposite_protocol:false,description:"",logging:false,
           source:(if $key == "https" then $peer else $service end),
           destination:(if $key == "https" then $service else $peer end),timeouts:null,
           schedule:{mode:"ALWAYS",normalize:true,date:null,date_start:null,date_end:null,
             repeat_on_days:[],time_all_day:null,time_range_start:null,time_range_end:null}}}}])}
')
align='. as $p | .planned_values={root_module:{resources:[$p.resource_changes[]|{address,type,index,mode,provider_name,values:.change.after}]}}'
fixture=$(jq "$align" <<< "$fixture")
expect_pass() { printf '%s' "$1" | bash "$root/check-vpn-idrac-plan.sh" "${2:---create}" "${3:-$tmp/state.json}" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$root/check-vpn-idrac-plan.sh" "${3:---create}" "${4:-$tmp/state.json}" >/dev/null 2>&1; then
    echo "expected VPN gate rejection: $2" >&2; exit 1
  fi
}
expect_pass "$fixture"
expect_pass "$(jq 'del(.complete) | .resource_changes |= reverse' <<< "$fixture")"
expect_pass "$(jq '.resource_changes[37].change.after_unknown.source.port=true |
  del(.resource_changes[37].change.after.source.port) |
  .resource_changes[38].change.after_unknown.destination.port=true |
  del(.resource_changes[38].change.after.destination.port) | '"$align" <<< "$fixture")"
for mutation in \
  '.resource_changes[37].change.after.source.ips=["192.168.4.0/24"]' \
  '.resource_changes[37].change.after.source.zone_id="6882db3358c4e952bbf32ae5"' \
  '.resource_changes[37].change.after.destination.ips=["10.72.10.10/32"]' \
  '.resource_changes[37].change.after.destination.port="22"' \
  '.resource_changes[37].change.after.destination.port="443,8006"' \
  '.resource_changes[37].change.after.destination.port_matching_type="ANY"' \
  '.resource_changes[37].change.after.source.matching_target="ANY"' \
  '.resource_changes[37].change.after.source.match_opposite_ips=true' \
  '.resource_changes[37].change.after.destination.match_opposite_ports=true' \
  '.resource_changes[37].change.after.destination.zone_id="other"' \
  '.resource_changes[37].change.after.source.network_ids=["other"]' \
  '.resource_changes[37].change.after.source.ip_group_id="other"' \
  '.resource_changes[37].change.after.destination.port_group_id="other"' \
  '.resource_changes[37].change.after.source.port="443"' \
  '.resource_changes[37].change.after.action="BLOCK"' \
  '.resource_changes[37].change.after.protocol="all"' \
  '.resource_changes[37].change.after.ip_version="BOTH"' \
  '.resource_changes[37].change.after.enabled=false' \
  '.resource_changes[37].change.after.create_allow_respond=true' \
  '.resource_changes[37].change.after.match_opposite_protocol=true' \
  '.resource_changes[38].change.after.connection_state_type="ALL"' \
  '.resource_changes[38].change.after.connection_states=["NEW","ESTABLISHED","RELATED"]' \
  '.resource_changes[38].change.after.source.port="8006"' \
  '.resource_changes[38].change.after.destination.ips=["192.168.4.0/24"]' \
  '.resource_changes[37].change.after.schedule.mode="EVERY_DAY"' \
  '.resource_changes[37].change.after.schedule.normalize=false' \
  '.resource_changes[37].change.after.extra=false' \
  '.resource_changes[37].change.after.id="contradictory-unknown"' \
  '.resource_changes[37].change.after_unknown.id="true"' \
  '.resource_changes[37].change.after.icmp_typename="SPECIFIC" | .resource_changes[37].change.after_unknown.icmp_typename=false' \
  '.resource_changes[37].change.after.source.matching_target_type="ANY" | .resource_changes[37].change.after_unknown.source.matching_target_type=false' \
  '.resource_changes[37].change.actions=["update"]' \
  '.resource_changes[37].change.actions=["delete","create"]' \
  '.resource_changes[37].change.before={id:"old"}' \
  '.resource_changes[37].change.importing={id:"old"}' \
  '.resource_changes[37].previous_address="old"' \
  '.resource_changes[37].module_address="module.foreign"' \
  '.resource_changes[37].deposed="old"' \
  '.resource_changes[37].index="other"' \
  '.resource_changes[37].provider_name="other"' \
  '.resource_changes[0].change.actions=["update"]' \
  '.resource_changes[0].change.after.fixed_ip="192.168.0.99"' \
  '.resource_changes[0].change.before.fixed_ip="192.168.0.99" | .resource_changes[0].change.after.fixed_ip="192.168.0.99"' \
  '.resource_changes |= map(if .index == "pve01.lab.kcd.one" then .change.after.value="10.72.10.10" else . end)' \
  '.resource_changes |= .[1:]' \
  '.resource_changes += [.resource_changes[37]]' \
  '.resource_drift=[{}]' \
  '.deferred_changes=[{}]' \
  '.output_changes={foreign:{}}' \
  '.diagnostics=[{severity:"error"}]' \
  '.checks=[{status:"unknown"}]' \
  '.errored=true' \
  '.complete=false' \
  '.variables.enable_vpn_idrac_https.value=false' \
  '.variables.enable_lab_segmentation.value=true' \
  '.configuration.provider_config.unifi.version_constraint=">=0.59.0"' \
  '.configuration.root_module.resources[0].expressions.index={constant_value:100}' \
  '.configuration.root_module.module_calls={foreign:{}}'; do
  expect_fail "$(jq "$mutation | $align" <<< "$fixture")" "$mutation"
done
for field in action enabled protocol ip_version connection_state_type connection_states create_allow_respond match_opposite_protocol schedule extra; do
  expect_fail "$(jq --arg f "$field" '.resource_changes[37].change.after_unknown[$f]=true | '"$align" <<< "$fixture")" "unknown $field"
done
for side in source destination; do
  for field in zone_id matching_target ips network_ids client_macs web_domains regions port_matching_type ip_group_id port_group_id match_opposite_ips match_opposite_networks match_opposite_ports match_mac; do
    expect_fail "$(jq --arg s "$side" --arg f "$field" '.resource_changes[37].change.after_unknown[$s][$f]=true | '"$align" <<< "$fixture")" "unknown $side.$field"
  done
done
expect_fail "$(jq '.resource_changes[37].change.after_unknown.destination.port=true | '"$align" <<< "$fixture")" 'unknown HTTPS port'
expect_fail "$(jq '.planned_values.root_module.resources[37].values.destination.port="22"' <<< "$fixture")" 'planned values mismatch'
expect_fail 'not JSON' 'invalid JSON'
expect_fail "$fixture$fixture" 'multiple plans'
noop=$(jq '.resource_changes[37:] |= map(.change.after += {id:("new-"+.index),index:30001,icmp_typename:"",icmp_v6_typename:""} |
  .change.after.source.matching_target_type="SPECIFIC" | .change.after.destination.matching_target_type="SPECIFIC" |
  .change.before=.change.after | .change.actions=["no-op"] | .change.after_unknown={}) | '"$align" <<< "$fixture")
jq --slurpfile plan <(printf '%s' "$noop") '.resources += [$plan[0].resource_changes[37:][] |
  {type:"unifi_firewall_policy",name:"vpn_idrac",instances:[{index_key:.index,attributes:.change.after}]}]' \
  "$tmp/state.json" > "$tmp/after-state.json"
expect_pass "$noop" --nochange "$tmp/after-state.json"
canonical_noop=$(jq '.resource_changes[37:] |= map(
  .change.after.icmp_typename="ANY" | .change.after.icmp_v6_typename="ANY" |
  .change.before=.change.after) | '"$align" <<< "$noop")
jq '.resources |= map(if .name == "vpn_idrac" then
  .instances |= map(.attributes.icmp_typename="ANY" | .attributes.icmp_v6_typename="ANY")
  else . end)' "$tmp/after-state.json" > "$tmp/canonical-state.json"
expect_pass "$canonical_noop" --nochange "$tmp/canonical-state.json"
# Match before/after and baseline too, so rejection exercises policy semantics
# rather than only the unchanged-resource check.
for mutation in \
  '.icmp_typename="SPECIFIC"' \
  '.icmp_v6_typename="ALL"' \
  '.icmp_typename="any"' \
  '.protocol="all"' \
  '.protocol="icmp"' \
  '.protocol="icmpv6"' \
  '.match_opposite_protocol=true'; do
  bad_noop=$(jq '.resource_changes[37:] |= map(.change.after |= ('"$mutation"') |
    .change.before=.change.after) | '"$align" <<< "$canonical_noop")
  jq '.resources |= map(if .name == "vpn_idrac" then
    .instances |= map(.attributes |= ('"$mutation"')) else . end)' \
    "$tmp/canonical-state.json" > "$tmp/bad-state.json"
  expect_fail "$bad_noop" "canonical ICMP metadata with invalid $mutation" --nochange "$tmp/bad-state.json"
done
expect_fail "$(jq '.resource_changes[37].change.after_unknown.icmp_typename=true | '"$align" <<< "$canonical_noop")" \
  'known ANY contradicts unknown marker' --nochange "$tmp/canonical-state.json"
expect_fail "$noop" 'noop in create mode'
expect_fail "$fixture" 'create in noop mode' --nochange "$tmp/after-state.json"
expect_fail "$(jq '.resource_changes[38].change.after.connection_states=[] | '"$align" <<< "$noop")" 'return weakened after apply' --nochange "$tmp/after-state.json"
echo 'VPN iDRAC plan tests PASS'
