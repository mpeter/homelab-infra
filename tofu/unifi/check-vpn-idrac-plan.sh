#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || ( $1 != --create && $1 != --nochange ) || ! -f $2 ]]; then
  echo 'usage: check-vpn-idrac-plan.sh --create|--nochange baseline-state.json < plan.json' >&2
  exit 2
fi
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# The private decrypted baseline is a current state pull; plan secrets stay in stdin.
if jq -se --arg mode "$1" --slurpfile state "$2" \
  --slurpfile manifest "$root/management-dns-accepted-resources.json" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" or type == "array" then all(.[]; known)
    else false end;
  def addr($r; $i):
    $r.type + "." + $r.name + (if $i.index_key == null then "" else "[" + ($i.index_key|tojson) + "]" end);
  def policy_addr($key): "unifi_firewall_policy.vpn_idrac[" + ($key|tojson) + "]";
  def endpoint($zone; $ip; $port):
    {zone_id:$zone,matching_target:"IP",ips:[$ip],network_ids:[],client_macs:[],web_domains:[],regions:[],
     port:$port,port_matching_type:(if $port == null then "ANY" else "SPECIFIC" end),
     port_group_id:"",ip_group_id:"",match_opposite_ips:false,match_opposite_networks:false,
     match_opposite_ports:false,match_mac:false};
  def expected($key):
    endpoint("6882db3358c4e952bbf32ae8";"192.168.4.10/32";null) as $peer |
    endpoint("6acb364c6944bec33c97920a";"10.72.10.11/32";"443") as $service |
    {site:"default",name:("lab-vpn-idrac-"+$key),action:"ALLOW",enabled:true,protocol:"tcp",ip_version:"IPV4",
     connection_state_type:(if $key == "https" then "ALL" else "CUSTOM" end),
     connection_states:(if $key == "https" then [] else ["ESTABLISHED","RELATED"] end),
     create_allow_respond:false,match_opposite_protocol:false,description:"",logging:false,
     source:(if $key == "https" then $peer else $service end),
     destination:(if $key == "https" then $service else $peer end),timeouts:null,
     schedule:{mode:"ALWAYS",normalize:true,date:null,date_start:null,date_end:null,
       repeat_on_days:[],time_all_day:null,time_range_start:null,time_range_end:null}};
  def identity:
    .mode == "managed" and .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    .previous_address == null and .change.importing == null and
    (has("module_address")|not) and (has("deposed")|not);
  def computed($a; $u; $field; valid):
    if $u[$field] == true then $a[$field] == null
    else ($u[$field] == null or $u[$field] == false) and
      ($a|has($field)) and ($a[$field]|valid) end;
  def policy:
    .index as $key | .change.after as $a | .change.after_unknown as $u |
    expected($key) as $expected |
    identity and .type == "unifi_firewall_policy" and
    ($key == "https" or $key == "https-return") and .address == policy_addr($key) and
    ($a|type == "object") and ($u|type == "object") and
    computed($a;$u;"id";type == "string" and length > 0) and
    computed($a;$u;"index";type == "number" and floor == . and . >= 0) and
    all("icmp_typename","icmp_v6_typename"; . as $field |
      computed($a;$u;$field;. == "" or . == null or . == "ANY")) and
    all("source","destination"; . as $side |
      ($a[$side]|type == "object") and
      ($u[$side] == null or ($u[$side]|type == "object")) and
      computed($a[$side];($u[$side] // {});"matching_target_type";. == "SPECIFIC") and
      if $expected[$side].port == null then
        computed($a[$side];($u[$side] // {});"port";. == null or . == "")
      else true end) and
    ($u|del(.id,.index,.icmp_typename,.icmp_v6_typename,
      .source.matching_target_type,.destination.matching_target_type) |
      if $key == "https" then del(.source.port) else del(.destination.port) end | known) and
    ($a|del(.id,.index,.icmp_typename,.icmp_v6_typename,
      .source.matching_target_type,.destination.matching_target_type) |
      if $key == "https" then .source.port = null else .destination.port = null end) == $expected and
    if $mode == "--create" then .change.actions == ["create"] and .change.before == null
    else .change.actions == ["no-op"] and .change.before == $a and ($u|known) end;
  if length != 1 or ($state|length) != 1 or ($manifest|length) != 1
    then error("one plan, state and manifest required") else .[0] end |
  . as $plan |
  ($state[0].resources | [.[] | . as $r | .instances[] | . as $i |
    {key:addr($r;$i),value:{type:$r.type,index:$i.index_key,values:$i.attributes}}]) as $instances |
  ($instances|from_entries) as $baseline |
  (["https","https-return"]|map(policy_addr(.))) as $new |
  if ($manifest[0]|type == "array" and length == 37 and length == (unique|length)) and
    ($instances|length) == ($baseline|length) and
    ($baseline|keys) == (if $mode == "--create" then $manifest[0] else ($manifest[0]+$new|sort) end) and
    ($state[0].outputs // {}) == {} and
    ($baseline["unifi_dns_record.management[\"pve01.lab.kcd.one\"]"].values|
      .site == "default" and .name == "pve01.lab.kcd.one" and .record_type == "A" and
      .value == "192.168.0.190" and .enabled == true and .ttl == "300s") and
    ($baseline["unifi_dns_record.management[\"idrac01.lab.kcd.one\"]"].values|
      .site == "default" and .name == "idrac01.lab.kcd.one" and .record_type == "A" and
      .value == "10.72.10.11" and .enabled == true and .ttl == "300s") and
    .errored == false and .format_version == "1.2" and .terraform_version == "1.13.0" and
    (if has("complete") then .complete == true else true end) and
    (.resource_drift // []) == [] and (.deferred_changes // []) == [] and
    (.output_changes // {}) == {} and (.planned_values.outputs // {}) == {} and
    (.diagnostics // []|type == "array" and all(.[];.severity == "warning")) and
    (.checks // []|type == "array" and all(.[];.status == "pass")) and
    .variables.enable_vpn_idrac_https.value == true and
    .variables.enable_lab_management_boundary.value == true and
    .variables.enable_lab_firewall_policies.value == true and
    .variables.enable_lab_firewall_zones.value == true and .variables.enable_lab_segmentation.value == false and
    (.configuration.root_module|has("module_calls")|not) and
    (.planned_values.root_module|has("child_modules")|not) and
    (.configuration.provider_config|keys == ["unifi"]) and
    (.configuration.provider_config.unifi|.full_name == "registry.opentofu.org/ubiquiti-community/unifi" and
      (.version_constraint == "= 0.59.0+homelab.2" or .version_constraint == "0.59.0+homelab.2")) and
    ([.configuration.root_module.resources[]|select(.address == "unifi_firewall_policy.vpn_idrac")]|
      length == 1 and (.[0]|.mode == "managed" and .type == "unifi_firewall_policy" and
        .provider_config_key == "unifi" and (.expressions|keys == (["site","name","action","enabled",
          "protocol","ip_version","connection_state_type","connection_states","create_allow_respond",
          "match_opposite_protocol","description","logging","source","destination","schedule"]|sort)))) and
    (.resource_changes|type == "array" and (map(.address)|sort) == ($manifest[0]+$new|sort) and
      all(.[]; . as $r | identity and
        if (.address as $address | $new|index($address)) != null then
          policy and (if $mode == "--nochange" then .change.before == $baseline[$r.address].values else true end)
        else .type == $baseline[$r.address].type and .index == $baseline[$r.address].index and
          .change.actions == ["no-op"] and .change.before == $baseline[$r.address].values and
          .change.after == .change.before and (.change.after_unknown|type == "object" and known) end)) and
    (.planned_values.root_module.resources|type == "array" and
      (map(.address)|sort) == ($plan.resource_changes|map(.address)|sort) and
      all(.[]; . as $r | [$plan.resource_changes[]|select(.address == $r.address)]|
        length == 1 and (.[0]|.type == $r.type and .index == $r.index and .mode == $r.mode and
          .provider_name == $r.provider_name and .change.after == $r.values)))
  then .resource_changes |= map(select(.address == "unifi_network.default" or
    .address == "unifi_wlan.existing" or .address == "unifi_client.usb"))
  else error("unexpected VPN exception, baseline, DNS, drift or plan status") end
' | bash "$root/check-plan.sh" --network-wlan-client-nochange >/dev/null 2>&1; then
  echo "VPN iDRAC HTTPS $1 plan gate PASS"
else
  echo 'VPN iDRAC plan gate rejected policy, baseline, DNS, drift or plan status' >&2
  exit 1
fi
