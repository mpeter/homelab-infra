#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || ! -f $1 ]]; then
  echo 'usage: check-empty-zone-plan.sh expected-dns.tfvars.json < plan.json' >&2
  exit 2
fi
baseline_gate=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check-plan.sh

# The pinned provider firewall_zone_resource.go modelToFirewallZone initializes
# NetworkIDs to [] and leaves it empty for null/unknown input. Computed membership
# is safe here only because configuration cannot supply a network_ids expression.
# Decrypted plans remain in the pipeline; never persist them in this gate.
if ! jq -se --slurpfile expected "$1" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" or type == "array" then all(.[]; known)
    else false end;
  def ipv4:
    type == "string" and test("^[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+$") and
    (split(".") | all(.[]; tonumber >= 0 and tonumber <= 255));
  def address($type; $key): $type + "[" + ($key | tojson) + "]";
  def identity:
    .mode == "managed" and .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    .change.importing == null;
  def noop:
    identity and .change.actions == ["no-op"] and
    all(.change.before, .change.after; type == "object") and
    .change.before == .change.after and
    (.change.after_unknown | type == "object" and known);
  def computed($field; $kind):
    .change as $c |
    if $c.after_unknown[$field] == true then $c.after[$field] == null
    else ($c.after_unknown[$field] == null or $c.after_unknown[$field] == false) and
      ($c.after | has($field)) and ($c.after[$field] | type == $kind) end;
  def zone($zones):
    .index as $key |
    identity and .type == "unifi_firewall_zone" and
    ($key | type == "string") and ($zones | has($key)) and
    .address == address("unifi_firewall_zone.lab"; $key) and
    .change.actions == ["create"] and .change.before == null and
    (.change.after | type == "object" and
      (keys - ["id", "site", "name", "network_ids", "zone_key", "default_zone", "timeouts"] == []) and
      .site == "default" and .name == $zones[$key] and has("timeouts") and .timeouts == null and
      (.network_ids == null or .network_ids == [])) and
    (.change.after_unknown | type == "object" and
      (keys - ["id", "zone_key", "default_zone", "network_ids", "site", "name", "timeouts"] == []) and
      (del(.id, .zone_key, .default_zone, .network_ids) | known)) and
    computed("id"; "string") and computed("zone_key"; "string") and
    computed("default_zone"; "boolean") and
    (.change.after.default_zone == null or .change.after.default_zone == false) and
    (if .change.after_unknown.network_ids == true then .change.after.network_ids == null
     else (.change.after_unknown.network_ids == null or .change.after_unknown.network_ids == false or .change.after_unknown.network_ids == []) and
       (.change.after | has("network_ids")) and .change.after.network_ids == [] end);
  def dns($records):
    .index as $name |
    noop and .type == "unifi_dns_record" and ($name | type == "string") and
    ($records | has($name)) and .address == address("unifi_dns_record.management"; $name) and
    (.change.after | keys == ["enabled", "id", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"] and
      (.id | type == "string" and length > 0) and .site == "default" and .name == $name and
      .record_type == "A" and .value == $records[$name] and .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null));
  {management:"lab-management",development:"lab-development",openshift:"lab-openshift",services:"lab-services"} as $zones |
  if ($expected | length == 1) and
     ($expected[0] | type == "object" and keys == ["management_dns_records"]) then
    $expected[0].management_dns_records else error("expected DNS input") end as $records |
  ["unifi_network.default", "unifi_wlan.existing", "unifi_client.usb"] as $baseline |
  ($baseline + [$records | keys[] | address("unifi_dns_record.management"; .)] +
    [$zones | keys[] | address("unifi_firewall_zone.lab"; .)] | sort) as $addresses |
  if ($records | type == "object" and keys == ["idrac01.lab.kcd.one", "nas01.lab.kcd.one", "pve01.lab.kcd.one"] and all(.[]; ipv4)) and length == 1 then
    .[0] |
    if .errored == false and
      (if has("complete") then .complete == true else .terraform_version == "1.13.0" and .format_version == "1.2" end) and
      .variables.enable_lab_firewall_zones.value == true and
      .variables.enable_lab_segmentation.value == false and
      (.planned_values.outputs // {}) == {} and
      (.planned_values.root_module | has("child_modules") | not) and
      (.configuration.root_module | has("module_calls") | not) and
      (.configuration.provider_config | keys == ["unifi"]) and
      (.configuration.provider_config.unifi | .full_name == "registry.opentofu.org/ubiquiti-community/unifi" and (.version_constraint == "= 0.59.0+homelab.2" or .version_constraint == "0.59.0+homelab.2")) and
      (.configuration.root_module.resources | type == "array" and
        (map(.address) | sort) == ($baseline + ["unifi_dns_record.management", "unifi_firewall_zone.lab", "unifi_network.lab_routed", "unifi_network.lab_storage"] | sort) and
        all(.[]; .mode == "managed" and .provider_config_key == "unifi" and
          .type == (.address | split(".")[0]))) and
      ([.configuration.root_module.resources[] | select(.address == "unifi_firewall_zone.lab")] |
        length == 1 and (.[0].expressions | keys == ["name", "site"] and
          .site == {constant_value:"default"} and .name == {references:["each.value.name", "each.value"]})) and
      (.resource_changes | type == "array" and (map(.address) | sort) == $addresses and
        all(.[];
          if .type == "unifi_firewall_zone" then zone($zones)
          elif .type == "unifi_dns_record" then dns($records)
          else .address as $a | noop and ($baseline | index($a)) != null end)) and
      (. as $plan | .planned_values.root_module.resources |
        type == "array" and (map(.address) | sort) == $addresses and
        all(.[]; . as $r |
          [$plan.resource_changes[] | select(.address == $r.address)] | length == 1 and
          (.[0] | .type == $r.type and .mode == $r.mode and .index == $r.index and
            .provider_name == $r.provider_name and .change.after == $r.values))) and
      all(.resource_changes[] | select(.address == "unifi_client.usb");
        .change.after.mac == "3c:18:a0:44:1e:95" and .change.after.fixed_ip == "192.168.0.190")
    then .resource_changes |= map(select(.address as $a | $baseline | index($a)))
    else error("unexpected empty zone plan") end
  else error("expected DNS records and single plan") end
' 2>/dev/null | bash "$baseline_gate" --network-wlan-client-nochange >/dev/null 2>&1; then
  echo 'empty zone plan gate rejected configuration, membership, DNS, baseline or plan status' >&2
  exit 1
fi
echo 'empty zone create plan gate PASS'
