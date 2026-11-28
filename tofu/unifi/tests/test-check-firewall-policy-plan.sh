#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
gate=$root/check-firewall-policy-plan.sh
tmp=$(mktemp -d "${TMPDIR:-/tmp}/firewall-policy-plan.XXXXXX")
trap 'command rm -rf -- "$tmp"' EXIT
jq -n '
  {management:"6acb364c6944bec33c97920a",development:"6acb364c6944bec33c979212",
   openshift:"6acb364c6944bec33c97920d",services:"6acb364c6944bec33c97920f"} as $z |
  {serial:10,resources:[
    {type:"unifi_network",name:"default",instances:[{attributes:{id:"6608147212525308ab412e6e",name:"Default",firewall_zone_id:"6882db3358c4e952bbf32ae5"}}]},
    {type:"unifi_wlan",name:"existing",instances:[{attributes:{id:"wlan",passphrase:null,passphrase_wo:null}}]},
    {type:"unifi_client",name:"usb",instances:[{attributes:{id:"client",mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190"}}]},
    {type:"unifi_dns_record",name:"management",instances:[
      ["idrac01.lab.kcd.one","192.168.0.80"],["nas01.lab.kcd.one","192.168.0.186"],["pve01.lab.kcd.one","192.168.0.190"] |
      {index_key:.[0],attributes:{id:("dns-"+.[0]),site:"default",name:.[0],value:.[1],record_type:"A",ttl:"300s",enabled:true}}]},
    {type:"unifi_firewall_zone",name:"lab",instances:[$z|to_entries[]|
      {index_key:.key,attributes:{id:.value,site:"default",name:("lab-"+.key),network_ids:[],default_zone:false,zone_key:"",timeouts:null}}]}]}
' > "$tmp/state.json"
jq '[.resources[]|select(.type=="unifi_firewall_zone")|.instances[]|{_id:.attributes.id,name:.attributes.name,network_ids:[]}] +
  [{_id:"6882db3358c4e952bbf32ae5",name:"Internal",network_ids:["6608147212525308ab412e6e"]},
   {_id:"6882db3358c4e952bbf32ae6",name:"External",network_ids:["wan"]},
   {_id:"gateway",name:"Gateway",network_ids:[]},{_id:"vpn",name:"Vpn",network_ids:[]},
   {_id:"hotspot",name:"Hotspot",network_ids:[]},{_id:"dmz",name:"Dmz",network_ids:[]}]' "$tmp/state.json" > "$tmp/zones.json"
fixture=$(jq -n --slurpfile state "$tmp/state.json" '
  "registry.opentofu.org/ubiquiti-community/unifi" as $provider |
  def addr($type;$name;$key): $type+"."+$name+(if $key==null then "" else "["+($key|tojson)+"]" end);
  def ep($zone;$target;$ips;$nets;$port):
    {zone_id:$zone,matching_target:$target,ips:$ips,network_ids:$nets,
     client_macs:[],web_domains:[],regions:[],port:$port,
     port_matching_type:(if $port==null then "ANY" else "SPECIFIC" end),
     port_group_id:"",ip_group_id:"",match_opposite_ips:false,match_opposite_networks:false,
     match_opposite_ports:false,match_mac:false};
  def policy($key;$src;$dst;$deny;$reverse):
    {key:$key,value:{site:"default",name:("lab-"+$key),action:(if $deny then "BLOCK" else "ALLOW" end),
     protocol:(if $deny then "all" else "tcp" end),ip_version:(if $deny then "BOTH" else "IPV4" end),
     connection_state_type:(if $reverse then "CUSTOM" else "ALL" end),
     connection_states:(if $reverse then ["ESTABLISHED","RELATED"] else [] end),
     enabled:true,create_allow_respond:false,match_opposite_protocol:false,description:"",logging:false,
     source:$src,destination:$dst,timeouts:null,
     schedule:{mode:"ALWAYS",normalize:true,date:null,date_start:null,date_end:null,
       repeat_on_days:[],time_all_day:null,time_range_start:null,time_range_end:null}}};
  {internal:"6882db3358c4e952bbf32ae5",external:"6882db3358c4e952bbf32ae6",
   management:"6acb364c6944bec33c97920a",development:"6acb364c6944bec33c979212",
   openshift:"6acb364c6944bec33c97920d",services:"6acb364c6944bec33c97920f"} as $z |
  ([["pve-https","10.72.10.10/32","8006"],["pve-ssh","10.72.10.10/32","22"],
    ["idrac-https","10.72.10.11/32","443"],["idrac-ssh","10.72.10.11/32","22"],
    ["nas-https","10.72.10.12/32","443"]] | map(. as $s |
      policy("admin-"+$s[0];ep($z.internal;"IP";["192.168.0.183/32"];[];null);
        ep($z.management;"IP";[$s[1]];[];$s[2]);false;false))) +
  [policy("household-smb";ep($z.internal;"NETWORK";[];["6608147212525308ab412e6e"];null);
    ep($z.services;"IP";["10.72.40.10/32"];[];"445");false;false)] as $forward |
  ($forward + [$forward[]|policy(.key+"-return";.value.destination;.value.source;false;true)] +
   ["management","development","openshift","services" | . as $src |
    ["management","development","openshift","services"][] | . as $dst | select($src!=$dst) |
    policy("deny-"+$src+"-to-"+$dst;ep($z[$src];"ANY";[];[];null);ep($z[$dst];"ANY";[];[];null);true;false)] +
   [policy("deny-internal-to-management";ep($z.internal;"ANY";[];[];null);ep($z.management;"ANY";[];[];null);true;false),
    policy("deny-openshift-to-external";ep($z.openshift;"ANY";[];[];null);ep($z.external;"ANY";[];[];null);true;false)]) as $rules |
  {format_version:"1.2",terraform_version:"1.13.0",errored:false,complete:true,
   variables:{enable_lab_firewall_policies:{value:true},enable_lab_firewall_zones:{value:true},enable_lab_segmentation:{value:false}},
   resource_changes:([$state[0].resources[]|. as $r|.instances[]|
     {address:addr($r.type;$r.name;.index_key),type:$r.type,index:.index_key,mode:"managed",provider_name:$provider,
      change:{actions:["no-op"],before:.attributes,after:.attributes,after_unknown:{}}}] +
    [$rules[]|{address:addr("unifi_firewall_policy";"lab";.key),type:"unifi_firewall_policy",index:.key,
      mode:"managed",provider_name:$provider,change:{actions:["create"],before:null,after:.value,
        after_unknown:{id:true,index:true,icmp_typename:true,icmp_v6_typename:true,
          source:{matching_target_type:true},destination:{matching_target_type:true}}}}])} |
  .configuration={provider_config:{unifi:{full_name:$provider,version_constraint:"= 0.59.0+homelab.2"}},
    root_module:{resources:([["unifi_client","usb"],["unifi_network","default"],["unifi_wlan","existing"],
      ["unifi_dns_record","management"],["unifi_firewall_zone","lab"],["unifi_firewall_policy","lab"],
      ["unifi_network","lab_routed"],["unifi_network","lab_storage"]]|map({
        address:(.[0]+"."+.[1]),type:.[0],mode:"managed",provider_config_key:"unifi",expressions:{}}))}} |
  .configuration.root_module.resources[5].expressions=($rules[0].value|del(.timeouts)|with_entries(.value={constant_value:.value})) |
  .configuration.root_module.resources[1].expressions.firewall_zone_id={references:["var.baseline.firewall_zone_id","var.baseline"]} |
  .planned_values={root_module:{resources:[.resource_changes[]|{address,type,index,mode,provider_name,values:.change.after}]}}
')
align='. as $p | .planned_values.root_module.resources=[$p.resource_changes[]|{address,type,index,mode,provider_name,values:.change.after}]'
expect_pass() { printf '%s' "$1" | bash "$gate" "$tmp/state.json" "$tmp/zones.json" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$gate" "$tmp/state.json" "$tmp/zones.json" >/dev/null 2>&1; then
    echo "expected policy gate rejection: $2" >&2
    exit 1
  fi
}
expect_pass "$fixture"
expect_pass "$(jq 'del(.complete) | .configuration.provider_config.unifi.version_constraint="0.59.0+homelab.2" | .resource_changes |= reverse' <<< "$fixture")"
expect_pass "$(jq '.resource_changes[10:] |= map(.change.after.id="new-id" | .change.after.index=30001 |
  .change.after.icmp_typename="" | .change.after.icmp_v6_typename="" |
  .change.after.source.matching_target_type=(if .change.after.source.matching_target=="ANY" then "ANY" else "SPECIFIC" end) |
  .change.after.destination.matching_target_type=(if .change.after.destination.matching_target=="ANY" then "ANY" else "SPECIFIC" end) |
  .change.after_unknown={}) | '"$align" <<< "$fixture")"
expect_pass "$(jq '.resource_changes[10:] |= map(
  if .change.after.source.port==null then .change.after_unknown.source.port=true | del(.change.after.source.port) else . end |
  if .change.after.destination.port==null then .change.after_unknown.destination.port=true | del(.change.after.destination.port) else . end) | '"$align" <<< "$fixture")"
for mutation in \
  '.resource_changes += [.resource_changes[10]]' \
  '.resource_changes |= .[:35]' \
  '.resource_changes[10].address="unifi_firewall_policy.foreign"' \
  '.resource_changes[10].index="foreign"' \
  '.resource_changes[10].mode="data"' \
  '.resource_changes[10].provider_name="foreign"' \
  '.resource_changes[10].previous_address="old"' \
  '.resource_changes[10].change.importing={id:"old"}' \
  '.resource_changes[10].change.before={id:"old"}' \
  '.resource_changes[10].change.actions=["delete","create"]' \
  '.resource_changes[10].change.actions=["update"]' \
  '.resource_changes[10].change.after.action="BLOCK"' \
  '.resource_changes[10].change.after.protocol="all"' \
  '.resource_changes[10].change.after.ip_version="BOTH"' \
  '.resource_changes[10].change.after.enabled=false' \
  '.resource_changes[10].change.after.create_allow_respond=true' \
  '.resource_changes[10].change.after.match_opposite_protocol=true' \
  '.resource_changes[10].change.after.connection_state_type="RESPOND_ONLY"' \
  '.resource_changes[10].change.after.connection_states=["NEW"]' \
  '.resource_changes[10].change.after.schedule.mode="EVERY_DAY"' \
  '.resource_changes[10].change.after.schedule.normalize=false' \
  '.resource_changes[10].change.after.timeouts={create:"1h"}' \
  '.resource_changes[10].change.after.extra=false' \
  '.resource_changes[10].change.after_unknown.extra=true' \
  '.resource_changes[10].change.after.id="known-with-unknown-marker"' \
  '.resource_changes[10].change.after_unknown.id="true"' \
  '.resource_changes[10].change.after.source.matching_target="ANY"' \
  '.resource_changes[10].change.after.source.ips=["192.168.0.0/24"]' \
  '.resource_changes[10].change.after.destination.ips=["10.72.10.0/24"]' \
  '.resource_changes[10].change.after.destination.port="22,443"' \
  '.resource_changes[10].change.after.destination.zone_id="foreign"' \
  '.resource_changes[10].change.after.source.network_ids=["foreign"]' \
  '.resource_changes[10].change.after.source.client_macs=["aa:bb:cc:dd:ee:ff"]' \
  '.resource_changes[10].change.after.source.regions=["US"]' \
  '.resource_changes[10].change.after.destination.ip_group_id="foreign"' \
  '.resource_changes[10].change.after.destination.port_group_id="foreign"' \
  '.resource_changes[10].change.after.source.match_opposite_ips=true' \
  '.resource_changes[10].change.after.source.match_opposite_networks=true' \
  '.resource_changes[10].change.after.destination.match_opposite_ports=true' \
  '.resource_changes[10].change.after.source.match_mac=true' \
  '.resource_changes[10].change.after.source.port_matching_type="SPECIFIC"' \
  '.resource_changes[10].change.after.source.port="443"' \
  '.resource_changes[10].change.after.source.matching_target_type="OBJECT" | .resource_changes[10].change.after_unknown.source.matching_target_type=false' \
  '.resource_changes[10].change.after.icmp_typename="SPECIFIC" | .resource_changes[10].change.after_unknown.icmp_typename=false' \
  '.resource_changes[0].change.actions=["update"]' \
  '.resource_changes[0].change.after.fixed_ip="192.168.0.99"' \
  '.resource_changes[0].change.before.fixed_ip="192.168.0.99" | .resource_changes[0].change.after.fixed_ip="192.168.0.99"' \
  '.resource_changes[6].change.after.network_ids=["foreign"]' \
  '.resource_changes[6].change.before.network_ids=["foreign"] | .resource_changes[6].change.after.network_ids=["foreign"]' \
  '.configuration.root_module.resources[4].expressions.network_ids={constant_value:[]}' \
  '.configuration.root_module.resources[1].expressions.firewall_zone_id={constant_value:"foreign"}' \
  '.configuration.root_module.resources[5].expressions.index={constant_value:100}' \
  '.configuration.root_module.resources[5].expressions.extra={constant_value:false}' \
  '.configuration.root_module.resources[5].provider_config_key="other"' \
  '.configuration.root_module.resources += [.configuration.root_module.resources[5]]' \
  '.configuration.root_module.module_calls={other:{}}' \
  '.configuration.provider_config.unifi.version_constraint="= 0.59.0+homelab.1"' \
  '.configuration.provider_config.unifi.version_constraint=">= 0.59.0"' \
  '.variables.enable_lab_firewall_policies.value=false' \
  '.variables.enable_lab_firewall_zones.value=false' \
  '.variables.enable_lab_segmentation.value=true' \
  '.deferred_changes=[{}]' \
  '.resource_drift=[{}]' \
  '.output_changes={other:{}}' \
  '.planned_values.outputs={other:{}}' \
  '.planned_values.root_module.child_modules=[]' \
  '.diagnostics=[{severity:"error"}]' \
  '.errored=true' \
  '.complete=false'; do
  expect_fail "$(jq "$mutation | $align" <<< "$fixture")" "$mutation"
done
# Every policy security field must be known, including both endpoint matches.
for field in action protocol ip_version enabled connection_state_type connection_states create_allow_respond match_opposite_protocol schedule; do
  expect_fail "$(jq --arg f "$field" '.resource_changes[10].change.after_unknown[$f]=true | '"$align" <<< "$fixture")" "unknown $field"
done
for side in source destination; do
  for field in zone_id matching_target ips network_ids client_macs web_domains regions port_matching_type ip_group_id port_group_id match_opposite_ips match_opposite_networks match_opposite_ports match_mac; do
    expect_fail "$(jq --arg s "$side" --arg f "$field" '.resource_changes[10].change.after_unknown[$s][$f]=true | '"$align" <<< "$fixture")" "unknown $side.$field"
  done
done
expect_fail "$(jq '.resource_changes[10].change.after_unknown.destination.port=true | '"$align" <<< "$fixture")" 'unknown specific port'
expect_fail "$(jq '.planned_values.root_module.resources[10].values.action="BLOCK"' <<< "$fixture")" 'planned values mismatch'
expect_fail 'not JSON' 'invalid JSON'
expect_fail "$fixture$fixture" 'multiple plans'
echo 'firewall policy plan mutation tests PASS'
