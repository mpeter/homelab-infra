#!/usr/bin/env bash
set -euo pipefail

mode=create
if [[ ${1:-} == --idrac-update || ${1:-} == --pve-update ]]; then
  mode=${1#--}
  shift
fi
if [[ $# != 1 || ! -f $1 ]]; then
  echo 'usage: check-management-dns-plan.sh [--idrac-update|--pve-update] expected-dns.tfvars.json < plan.json' >&2
  exit 2
fi
baseline_gate=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check-plan.sh
address_manifest=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/management-dns-accepted-resources.json

# Keep decrypted plan JSON in the pipeline. The accepted-state manifest pins
# every currently managed resource during the one-record iDRAC update.
if jq -se --arg mode "$mode" --slurpfile expected "$1" --slurpfile address_set "$address_manifest" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" then all(.[]; known)
    elif type == "array" then all(.[]; known)
    else false end;
  def dns_address($name): "unifi_dns_record.management[" + ($name | tojson) + "]";
  def no_import:
    (.change | has("importing") | not) or .change.importing == null;
  def ipv4:
    type == "string" and test("^[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+$") and
    (split(".") | all(.[]; tonumber >= 0 and tonumber <= 255));
  def core_addresses:
    ["unifi_client.usb", "unifi_network.default", "unifi_wlan.existing"];
  def dns_create($records):
    .index as $name |
    .address == dns_address($name) and
    .type == "unifi_dns_record" and .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    ($records | has($name)) and
    .change.actions == ["create"] and
    .change.before == null and .change.importing == null and
    (.change.after_unknown | type == "object" and .id == true and (del(.id) | known)) and
    (.change.after | type == "object" and
      ((keys - ["id"]) == ["enabled", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"]) and
      ((has("id") | not) or .id == null) and .site == "default" and .name == $name and
      .record_type == "A" and .value == $records[$name] and
      .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null));
  def dns_idrac_update($records):
    .address == dns_address("idrac01.lab.kcd.one") and
    .index == "idrac01.lab.kcd.one" and
    .type == "unifi_dns_record" and .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    .change.actions == ["update"] and no_import and
    (.change.before | type == "object" and
      .name == "idrac01.lab.kcd.one" and .site == "default" and
      .record_type == "A" and .value == "192.168.0.80" and
      .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null)) and
    (.change.after | type == "object" and
      .name == "idrac01.lab.kcd.one" and .site == "default" and
      .record_type == "A" and .value == $records["idrac01.lab.kcd.one"] and
      .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null)) and
    (.change.before | keys) == ["enabled", "id", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"] and
    (.change.after | keys) == ["enabled", "id", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"] and
    (.change.before.id | type == "string" and length > 0) and
    .change.after.id == .change.before.id and
    (.change.after_unknown | type == "object" and known);
  def dns_pve_update($records):
    .address == dns_address("pve01.lab.kcd.one") and
    .index == "pve01.lab.kcd.one" and
    .type == "unifi_dns_record" and .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    .change.actions == ["update"] and no_import and
    (.change.before | type == "object" and
      .name == "pve01.lab.kcd.one" and .site == "default" and
      .record_type == "A" and .value == "192.168.0.190" and
      .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null)) and
    (.change.after | type == "object" and
      .name == "pve01.lab.kcd.one" and .site == "default" and
      .record_type == "A" and .value == $records["pve01.lab.kcd.one"] and
      .enabled == true and .ttl == "300s" and
      all(.port, .priority, .weight, .timeouts; . == null)) and
    (.change.before | keys) == ["enabled", "id", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"] and
    (.change.after | keys) == ["enabled", "id", "name", "port", "priority", "record_type", "site", "timeouts", "ttl", "value", "weight"] and
    (.change.before.id | type == "string" and length > 0) and
    .change.after.id == .change.before.id and
    (.change.after_unknown | type == "object" and known);
  def dns_noop($records):
    .index as $name |
    .address == dns_address($name) and
    .type == "unifi_dns_record" and .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    ($records | has($name)) and
    .change.actions == ["no-op"] and no_import and
    .change.before == .change.after and
    (.change.before | type == "object" and
      .name == $name and .site == "default" and .record_type == "A" and
      .value == $records[$name] and .enabled == true and .ttl == "300s") and
    (.change.after_unknown | type == "object" and known);
  def core_noop($address; $type):
    .address == $address and .type == $type and .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    .change.actions == ["no-op"] and no_import and
    .change.after_unknown == {};
  def usb_client_noop:
    core_noop("unifi_client.usb"; "unifi_client") and
    all(.change.before, .change.after;
      type == "object" and .mac == "3c:18:a0:44:1e:95" and
      .fixed_ip == "192.168.0.190");
  def extra_noop:
    .type != "unifi_dns_record" and
    (.address as $address | core_addresses | index($address) == null) and
    .mode == "managed" and .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    (has("module_address") | not) and (has("deposed") | not) and
    .change.actions == ["no-op"] and no_import and
    (.change.before | type == "object") and
    .change.before == .change.after and
    (.change.after_unknown | type == "object" and known);
  def usb_last_ip_drift($usb):
    .address == "unifi_client.usb" and .type == "unifi_client" and
    .mode == "managed" and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    (has("module_address") | not) and
    .change.actions == ["update"] and no_import and
    .change.after_unknown == {} and
    (.change.before | type == "object" and .mac == "3c:18:a0:44:1e:95" and
      .fixed_ip == "192.168.0.190" and (.last_ip | type == "string")) and
    (.change.after | type == "object" and .mac == "3c:18:a0:44:1e:95" and
      .fixed_ip == "192.168.0.190" and (.last_ip | type == "string")) and
    (.change.before | del(.last_ip)) == (.change.after | del(.last_ip)) and
    .change.after.last_ip == $usb.change.before.last_ip;
  def accepted_drift($usb; $plan):
    if $mode == "create" then
      ($plan.resource_drift // []) == []
    else
      ($plan.resource_drift // []) as $drift |
      ($drift | type == "array") and
      (($drift | length) == 0 or
        (($drift | length) == 1 and ($drift[0] | usb_last_ip_drift($usb))))
    end;
  if ($expected | length) != 1 or
    ($expected[0] | type != "object" or keys != ["management_dns_records"]) then
    error("expected record input")
  else $expected[0].management_dns_records end as $records |
  if ($records | type) == "object" and
    ($records | keys) == ["idrac01.lab.kcd.one", "nas01.lab.kcd.one", "pve01.lab.kcd.one"] and
    ($records | all(.[]; ipv4)) and
    (if $mode == "create" then true
     elif $mode == "idrac-update" then
       $records["idrac01.lab.kcd.one"] == "10.72.10.11" and
       $records["nas01.lab.kcd.one"] == "192.168.0.186" and
       $records["pve01.lab.kcd.one"] == "192.168.0.190"
     elif $mode == "pve-update" then
       $records["idrac01.lab.kcd.one"] == "10.72.10.11" and
       $records["nas01.lab.kcd.one"] == "192.168.0.186" and
       $records["pve01.lab.kcd.one"] == "10.72.10.10"
     else false end) and length == 1 then
    .[0] |
    if ($address_set | length) == 1 and
       ($address_set[0] | type == "array" and
        length == (unique | length) and all(.[]; type == "string")) and
       (.resource_changes | type == "array") and
       ((.resource_changes | map(.address) | sort) ==
         (if $mode == "create" then
           (core_addresses + [$records | keys[] | dns_address(.)] | sort)
          else $address_set[0]
          end)) and
       ([.resource_changes[] | select(.address == "unifi_network.default") | core_noop("unifi_network.default"; "unifi_network")] | all) and
       ([.resource_changes[] | select(.address == "unifi_wlan.existing") |
         core_noop("unifi_wlan.existing"; "unifi_wlan") and
         (.change.before | type == "object" and has("passphrase") and has("passphrase_wo") and .passphrase == null and .passphrase_wo == null) and
         (.change.after | type == "object" and has("passphrase") and has("passphrase_wo") and .passphrase == null and .passphrase_wo == null)] | all) and
       ([.resource_changes[] | select(.address == "unifi_client.usb") | usb_client_noop] | all) and
       (if $mode == "create" then
          ([.resource_changes[] | select(.type == "unifi_dns_record") | dns_create($records)] | all)
        else
          ([.resource_changes[] | select(.type == "unifi_dns_record") |
            if $mode == "idrac-update" and .index == "idrac01.lab.kcd.one" then dns_idrac_update($records)
            elif $mode == "pve-update" and .index == "pve01.lab.kcd.one" then dns_pve_update($records)
            else dns_noop($records)
            end] | all) and
          ([.resource_changes[] | select(.address != "unifi_network.default" and .address != "unifi_wlan.existing" and .address != "unifi_client.usb" and .type != "unifi_dns_record") | extra_noop] | all)
        end) and
       (. as $plan |
         ([.resource_changes[] | select(.address == "unifi_client.usb")][0]) as $usb |
         accepted_drift($usb; $plan))
    then
      .resource_changes |= map(select(.address == "unifi_network.default" or .address == "unifi_wlan.existing" or .address == "unifi_client.usb")) |
      .resource_drift = []
    else error("unexpected DNS delta, accepted-resource set, or drift") end
  else error("expected records or single plan required") end
' | bash "$baseline_gate" --network-wlan-client-nochange >/dev/null 2>&1; then
  echo "management DNS $mode plan gate PASS"
else
  echo 'DNS plan gate rejected unexpected records, values, actions, state resources or drift' >&2
  exit 1
fi
