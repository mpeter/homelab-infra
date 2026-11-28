#!/usr/bin/env bash
set -euo pipefail
mode=policies
if [[ ${1:-} == --management-boundary ]]; then
  mode=management
  shift
fi
if [[ $# != 2 || ! -f $1 || ! -f $2 ]]; then
  echo 'usage: check-firewall-policy-plan.sh [--management-boundary] baseline-state.json zones.json < plan.json' >&2
  exit 2
fi

if [[ $mode == management ]]; then
  if ! jq -se --slurpfile state "$1" --slurpfile zones "$2" '
    def known:
      if type == "boolean" then . == false
      elif type == "object" or type == "array" then all(.[]; known)
      else false end;
    def address($r;$i):
      $r.type+"."+$r.name+(if $i.index_key == null then "" else "["+($i.index_key|tojson)+"]" end);
    "registry.opentofu.org/ubiquiti-community/unifi" as $provider |
    "unifi_network.lab_routed[\"management\"]" as $new |
    ($state[0].resources|[.[]|. as $r|.instances[]|. as $i|
      {key:address($r;$i),value:{type:$r.type,index:$i.index_key,values:$i.attributes}}]|from_entries) as $baseline |
    ($state|length==1) and ($zones|length==1) and length==1 and
    ($state[0]|.serial==38 and (.outputs // {})=={} and (.resources|type=="array")) and
    ($baseline|length==36 and ([.[]|select(.type=="unifi_firewall_policy")]|length==26)) and
    ($baseline|has($new)|not) and
    ($baseline["unifi_firewall_zone.lab[\"management\"]"].values|
      .id=="6acb364c6944bec33c97920a" and .network_ids==[]) and
    ($zones[0]|type=="array" and length==10 and
      ([.[]|select(._id=="6acb364c6944bec33c97920a" and .name=="lab-management" and .network_ids==[])]|length==1)) and
    (.[0]|
      .errored==false and (if has("complete") then .complete==true else true end) and
      .terraform_version=="1.13.0" and .format_version=="1.2" and
      (.deferred_changes // [])==[] and (.resource_drift // [])==[] and
      (.output_changes // {})=={} and (.planned_values.outputs // {})=={} and
      (.diagnostics // []|all(.[];.severity=="warning")) and
      (.checks // []|all(.[];.status=="pass")) and
      (.variables.enable_lab_management_boundary.value==true or .variables.enable_lab_management_boundary.value=="true") and
      .variables.enable_lab_firewall_policies.value==true and
      .variables.enable_lab_firewall_zones.value==true and
      .variables.enable_lab_segmentation.value==false and
      (.configuration.provider_config|keys==["unifi"]) and
      (.configuration.provider_config.unifi|.full_name==$provider and
        (.version_constraint=="= 0.59.0+homelab.2" or .version_constraint=="0.59.0+homelab.2")) and
      (.configuration.root_module|has("module_calls")|not) and
      (.planned_values.root_module|has("child_modules")|not) and
      ([.configuration.root_module.resources[]|select(.address=="unifi_network.lab_routed")]|length==1 and
        (.[0].expressions.firewall_zone_id.references|index("unifi_firewall_zone.lab")!=null)) and
      (.resource_changes|type=="array" and length==37 and
        (map(.address)|sort)==(($baseline|keys)+[$new]|sort) and
        all(.[];
          . as $r|.mode=="managed" and .provider_name==$provider and
          .previous_address==null and .change.importing==null and
          if .address==$new then
            .type=="unifi_network" and .index=="management" and
            .change.actions==["create"] and .change.before==null and
            (.change.after as $a|$a=={
              site:"default",name:"lab-management",vlan:10,purpose:"corporate",
              third_party_gateway:false,gateway_type:"default",subnet:"10.72.10.1/24",
              enabled:true,setting_preference:"manual",firewall_zone_id:"6acb364c6944bec33c97920a",
              auto_scale:false,ipv6_interface_type:"none",ipv6_ra:false,multicast_dns:false,
              internet_access:true,network_isolation:false,igmp_snooping:false,
              dhcp_guarding:null,dhcp_relay:null,dhcp_v6_server:null,
              ip_aliases:null,ipv6_aliases:null,ipv6_pd_interface:null,ipv6_pd_prefixid:null,
              ipv6_static_subnet:null,nat_outbound_ip_addresses:null,timeouts:null,
              dhcp_server:{enabled:true,start:"10.72.10.100",stop:"10.72.10.199",
                conflict_checking:true,dns_enabled:false,dns_servers:null,gateway_enabled:false,
                leasetime:"24h0m0s",ntp_enabled:false,ntp_servers:null,tftp_server:null,
                time_offset_enabled:false,unifi_controller:null,wins:{addresses:null,enabled:false},wpad_url:null}}) and
            .change.after_unknown=={id:true,domain_name:true,lte_lan:true,
              ipv6_client_address_assignment:true,ipv6_pd_auto_prefixid_enabled:true,
              ipv6_pd_start:true,ipv6_pd_stop:true,ipv6_ra_preferred_lifetime:true,
              ipv6_ra_priority:true,ipv6_ra_valid_lifetime:true,dhcp_server:{boot:true,wins:{}}}
          else
            .type==$baseline[$r.address].type and .index==$baseline[$r.address].index and
            .change.actions==["no-op"] and .change.before==$baseline[$r.address].values and
            .change.after==.change.before and (.change.after_unknown|known)
          end)) and
      (. as $p|.planned_values.root_module.resources|type=="array" and length==37 and
        (map(.address)|sort)==($p.resource_changes|map(.address)|sort) and
        all(.[];. as $r|[$p.resource_changes[]|select(.address==$r.address)]|
          length==1 and (.[0]|.type==$r.type and .mode==$r.mode and .index==$r.index and
            .provider_name==$r.provider_name and .change.after==$r.values))))
  ' >/dev/null 2>&1; then
    echo 'management boundary gate rejected network, IPv4 boundary, baseline or plan status' >&2
    exit 1
  fi
  echo 'management boundary gate PASS (one VLAN 10 create, 36 strict no-ops; packet acceptance pending)'
  exit 0
fi

# Decrypted plans stay in stdin. The baseline is a private, current read-back,
# not a repository fixture. This gate admits preparation, not packet acceptance.
if ! jq -se --slurpfile state "$1" --slurpfile zones "$2" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" or type == "array" then all(.[]; known)
    else false end;
  def address($type; $name; $key):
    $type + "." + $name + (if $key == null then "" else "[" + ($key | tojson) + "]" end);
  def endpoint($zone; $target; $ips; $networks; $port):
    {zone_id:$zone,matching_target:$target,ips:$ips,network_ids:$networks,
     client_macs:[],web_domains:[],regions:[],port:$port,
     port_matching_type:(if $port == null then "ANY" else "SPECIFIC" end),
     port_group_id:"",ip_group_id:"",match_opposite_ips:false,
     match_opposite_networks:false,match_opposite_ports:false,match_mac:false};
  def expected:
    [
      ["admin-pve-https","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","IP",["192.168.0.183/32"],[],null,"IP",["10.72.10.10/32"],[],"8006","ALL"],
      ["admin-pve-https-return","ALLOW","6acb364c6944bec33c97920a","6882db3358c4e952bbf32ae5","IP",["10.72.10.10/32"],[],"8006","IP",["192.168.0.183/32"],[],null,"CUSTOM"],
      ["admin-pve-ssh","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","IP",["192.168.0.183/32"],[],null,"IP",["10.72.10.10/32"],[],"22","ALL"],
      ["admin-pve-ssh-return","ALLOW","6acb364c6944bec33c97920a","6882db3358c4e952bbf32ae5","IP",["10.72.10.10/32"],[],"22","IP",["192.168.0.183/32"],[],null,"CUSTOM"],
      ["admin-idrac-https","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","IP",["192.168.0.183/32"],[],null,"IP",["10.72.10.11/32"],[],"443","ALL"],
      ["admin-idrac-https-return","ALLOW","6acb364c6944bec33c97920a","6882db3358c4e952bbf32ae5","IP",["10.72.10.11/32"],[],"443","IP",["192.168.0.183/32"],[],null,"CUSTOM"],
      ["admin-idrac-ssh","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","IP",["192.168.0.183/32"],[],null,"IP",["10.72.10.11/32"],[],"22","ALL"],
      ["admin-idrac-ssh-return","ALLOW","6acb364c6944bec33c97920a","6882db3358c4e952bbf32ae5","IP",["10.72.10.11/32"],[],"22","IP",["192.168.0.183/32"],[],null,"CUSTOM"],
      ["admin-nas-https","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","IP",["192.168.0.183/32"],[],null,"IP",["10.72.10.12/32"],[],"443","ALL"],
      ["admin-nas-https-return","ALLOW","6acb364c6944bec33c97920a","6882db3358c4e952bbf32ae5","IP",["10.72.10.12/32"],[],"443","IP",["192.168.0.183/32"],[],null,"CUSTOM"],
      ["household-smb","ALLOW","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920f","NETWORK",[],["6608147212525308ab412e6e"],null,"IP",["10.72.40.10/32"],[],"445","ALL"],
      ["household-smb-return","ALLOW","6acb364c6944bec33c97920f","6882db3358c4e952bbf32ae5","IP",["10.72.40.10/32"],[],"445","NETWORK",[],["6608147212525308ab412e6e"],null,"CUSTOM"],
      ["deny-management-to-development","BLOCK","6acb364c6944bec33c97920a","6acb364c6944bec33c979212","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-management-to-openshift","BLOCK","6acb364c6944bec33c97920a","6acb364c6944bec33c97920d","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-management-to-services","BLOCK","6acb364c6944bec33c97920a","6acb364c6944bec33c97920f","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-development-to-management","BLOCK","6acb364c6944bec33c979212","6acb364c6944bec33c97920a","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-development-to-openshift","BLOCK","6acb364c6944bec33c979212","6acb364c6944bec33c97920d","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-development-to-services","BLOCK","6acb364c6944bec33c979212","6acb364c6944bec33c97920f","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-openshift-to-management","BLOCK","6acb364c6944bec33c97920d","6acb364c6944bec33c97920a","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-openshift-to-development","BLOCK","6acb364c6944bec33c97920d","6acb364c6944bec33c979212","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-openshift-to-services","BLOCK","6acb364c6944bec33c97920d","6acb364c6944bec33c97920f","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-services-to-management","BLOCK","6acb364c6944bec33c97920f","6acb364c6944bec33c97920a","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-services-to-development","BLOCK","6acb364c6944bec33c97920f","6acb364c6944bec33c979212","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-services-to-openshift","BLOCK","6acb364c6944bec33c97920f","6acb364c6944bec33c97920d","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-internal-to-management","BLOCK","6882db3358c4e952bbf32ae5","6acb364c6944bec33c97920a","ANY",[],[],null,"ANY",[],[],null,"ALL"],
      ["deny-openshift-to-external","BLOCK","6acb364c6944bec33c97920d","6882db3358c4e952bbf32ae6","ANY",[],[],null,"ANY",[],[],null,"ALL"]
    ] | map(. as $r |
      {key:$r[0],value:{site:"default",name:("lab-"+$r[0]),action:$r[1],
       enabled:true,protocol:(if $r[1]=="BLOCK" then "all" else "tcp" end),
       ip_version:(if $r[1]=="BLOCK" then "BOTH" else "IPV4" end),
       connection_state_type:$r[12],
       connection_states:(if $r[12]=="CUSTOM" then ["ESTABLISHED","RELATED"] else [] end),
       create_allow_respond:false,match_opposite_protocol:false,description:"",logging:false,
       source:endpoint($r[2];$r[4];$r[5];$r[6];$r[7]),
       destination:endpoint($r[3];$r[8];$r[9];$r[10];$r[11]),
       schedule:{mode:"ALWAYS",normalize:true,date:null,date_start:null,date_end:null,
                 repeat_on_days:[],time_all_day:null,time_range_start:null,time_range_end:null},
       timeouts:null}}) | from_entries;
  def identity:
    .mode == "managed" and .previous_address == null and .change.importing == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi";
  # IDs/index and firmware selector representation cannot change configured
  # packet matches. Unused ANY ports serialize unknown because null is Computed.
  # The provider sends empty ICMP metadata on create; nonempty metadata is denied.
  def computed($after; $unknown; $field; valid):
    if $unknown[$field] == true then $after[$field] == null
    else ($unknown[$field] == null or $unknown[$field] == false) and
      ($after | has($field)) and ($after[$field] | valid) end;
  def policy($rules):
    .index as $key | .change.after as $a | .change.after_unknown as $u |
    identity and .type == "unifi_firewall_policy" and
    ($key | type == "string") and ($rules | has($key)) and
    .address == address("unifi_firewall_policy"; "lab"; $key) and
    .change.actions == ["create"] and .change.before == null and
    ($a | type == "object") and ($u | type == "object") and
    computed($a;$u;"id";type == "string" and length > 0) and
    computed($a;$u;"index";type == "number" and floor == . and . >= 0) and
    all("icmp_typename","icmp_v6_typename"; . as $f | computed($a;$u;$f;. == "" or . == null)) and
    all("source","destination"; . as $side |
      ($a[$side] | type == "object") and ($u[$side] == null or ($u[$side] | type == "object")) and
      computed($a[$side];($u[$side] // {});"matching_target_type";
        . == (if $rules[$key][$side].matching_target == "ANY" then "ANY" else "SPECIFIC" end)) and
      (if $rules[$key][$side].port == null then
        computed($a[$side];($u[$side] // {});"port";. == null or . == "")
       else true end)) and
    ($u | del(.id,.index,.icmp_typename,.icmp_v6_typename,
      .source.matching_target_type,.destination.matching_target_type) |
      if $rules[$key].source.port == null then del(.source.port) else . end |
      if $rules[$key].destination.port == null then del(.destination.port) else . end | known) and
    ($a | del(.id,.index,.icmp_typename,.icmp_v6_typename,
      .source.matching_target_type,.destination.matching_target_type) |
      if $rules[$key].source.port == null then .source.port = null else . end |
      if $rules[$key].destination.port == null then .destination.port = null else . end) == $rules[$key];
  expected as $rules |
  if ($state | length == 1) and ($zones | length == 1) and length == 1 and
     ($state[0] | .serial == 10 and (.resources | type == "array"))
  then . else error("expected serial-10 baseline, zones and single plan") end |
  if ([$state[0].resources[].instances[]] | length == 10)
  then . else error("expected ten baseline instances") end |
  ($state[0].resources | [ .[] | . as $r | .instances[] |
    {key:address($r.type;$r.name;.index_key),value:{type:$r.type,index:.index_key,values:.attributes}} ] | from_entries) as $baseline |
  ($baseline | keys) == ([
    "unifi_network.default","unifi_wlan.existing","unifi_client.usb",
    "unifi_dns_record.management[\"idrac01.lab.kcd.one\"]",
    "unifi_dns_record.management[\"nas01.lab.kcd.one\"]",
    "unifi_dns_record.management[\"pve01.lab.kcd.one\"]",
    "unifi_firewall_zone.lab[\"development\"]","unifi_firewall_zone.lab[\"management\"]",
    "unifi_firewall_zone.lab[\"openshift\"]","unifi_firewall_zone.lab[\"services\"]"] | sort) and
  ($zones[0] | type == "array" and length == 10 and
    ([.[] | ._id] | unique | length == 10)) and
  all($baseline | to_entries[] | select(.value.type == "unifi_firewall_zone");
    . as $r | .value.values.network_ids == [] and .value.values.site == "default" and
    .value.values.id == {
      development:"6acb364c6944bec33c979212",management:"6acb364c6944bec33c97920a",
      openshift:"6acb364c6944bec33c97920d",services:"6acb364c6944bec33c97920f"
    }[$r.value.index] and
    ([$zones[0][] | select(._id == $r.value.values.id and .name == $r.value.values.name and .network_ids == [])] | length == 1)) and
  ([$zones[0][] | select(.name == "Internal" and ._id == "6882db3358c4e952bbf32ae5" and .network_ids == ["6608147212525308ab412e6e"])] | length == 1) and
  ([$zones[0][] | select(.name == "External" and ._id == "6882db3358c4e952bbf32ae6")] | length == 1) and
  (.[0] |
    .errored == false and
    (if has("complete") then .complete == true else .terraform_version == "1.13.0" and .format_version == "1.2" end) and
    (.deferred_changes // []) == [] and (.resource_drift // []) == [] and
    (.output_changes // {}) == {} and (.diagnostics // [] | type == "array" and all(.[];.severity == "warning")) and
    .variables.enable_lab_firewall_policies.value == true and
    .variables.enable_lab_firewall_zones.value == true and .variables.enable_lab_segmentation.value == false and
    (.planned_values.outputs // {}) == {} and
    (.planned_values.root_module | has("child_modules") | not) and
    (.configuration.root_module | has("module_calls") | not) and
    (.configuration.provider_config | keys == ["unifi"]) and
    (.configuration.provider_config.unifi | .full_name == "registry.opentofu.org/ubiquiti-community/unifi" and
      (.version_constraint == "= 0.59.0+homelab.2" or .version_constraint == "0.59.0+homelab.2")) and
    (.configuration.root_module.resources | type == "array" and
      (map(.address) | sort) == (["unifi_client.usb","unifi_network.default","unifi_wlan.existing",
        "unifi_dns_record.management","unifi_firewall_zone.lab","unifi_firewall_policy.lab",
        "unifi_network.lab_routed","unifi_network.lab_storage"] | sort) and
      all(.[]; .mode == "managed" and .provider_config_key == "unifi" and .type == (.address | split(".")[0]) and
        (.expressions | has("network_ids") or has("index") | not) and
        (if .address == "unifi_network.default" then
          .expressions.firewall_zone_id == {references:["var.baseline.firewall_zone_id","var.baseline"]}
          or .expressions.firewall_zone_id == {constant_value:"6882db3358c4e952bbf32ae5"}
         else (.expressions | has("firewall_zone_id") | not) end))) and
    ([.configuration.root_module.resources[] | select(.address == "unifi_firewall_policy.lab")] |
      length == 1 and (.[0].expressions | keys == (["site","name","action","enabled","protocol","ip_version",
        "connection_state_type","connection_states","create_allow_respond","match_opposite_protocol",
        "description","logging","source","destination","schedule"] | sort))) and
    (.resource_changes | type == "array" and
      (map(.address) | sort) == (($baseline | keys) + [$rules | keys[] | address("unifi_firewall_policy";"lab";.)] | sort) and
      all(.[]; . as $r |
        if .type == "unifi_firewall_policy" then policy($rules)
        else identity and .change.actions == ["no-op"] and
          .type == $baseline[$r.address].type and .index == $baseline[$r.address].index and
          .change.before == $baseline[$r.address].values and .change.after == .change.before and
          (.change.after_unknown | type == "object" and known) end)) and
    (. as $p | .planned_values.root_module.resources | type == "array" and
      (map(.address) | sort) == ($p.resource_changes | map(.address) | sort) and
      all(.[]; . as $r | [$p.resource_changes[] | select(.address == $r.address)] |
        length == 1 and (.[0] | .type == $r.type and .mode == $r.mode and .index == $r.index and
          .provider_name == $r.provider_name and .change.after == $r.values))))
' >/dev/null 2>&1; then
  echo 'firewall policy preparation gate rejected baseline, membership, policy, configuration or plan status' >&2
  exit 1
fi
echo 'firewall policy preparation gate PASS (26 creates, 10 strict no-ops; partial table only)'
