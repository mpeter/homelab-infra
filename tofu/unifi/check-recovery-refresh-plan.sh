#!/usr/bin/env bash
set -euo pipefail

# Inspect decrypted plan JSON through stdin only; it can contain secrets.
if [[ $# != 2 ]]; then
  echo 'usage: check-recovery-refresh-plan.sh <observed-controller-last-ip> <original-usb-state-sha256> < plan.json' >&2
  exit 2
fi
expected_last_ip=$1
expected_original_sha=$2

if ! jq -en --arg ip "$expected_last_ip" '
  ($ip | split(".")) as $octets |
  ($octets | length == 4) and
  all($octets[]; test("^(0|[1-9][0-9]{0,2})$") and (tonumber <= 255)) and
  ([$octets[] | tonumber | tostring] | join(".")) == $ip
' >/dev/null 2>&1; then
  echo 'controller last_ip must be a canonical IPv4 address' >&2
  exit 2
fi

if [[ ! $expected_original_sha =~ ^[0-9a-f]{64}$ ]]; then
  echo 'original USB state SHA-256 must be 64 lowercase hexadecimal characters' >&2
  exit 2
fi

# Bind refresh drift to the USB values from the independently validated original state.
plan_json=$(cat)
if ! original_drift_sha=$(jq -cS '.resource_drift[0].change.before' <<< "$plan_json" 2>/dev/null | sha256sum | cut -d ' ' -f 1) ||
  [[ $original_drift_sha != "$expected_original_sha" ]]; then
  echo 'refresh drift does not match the validated original USB state' >&2
  exit 1
fi

if ! jq -se --arg expected_last_ip "$expected_last_ip" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" then all(.[]; known)
    elif type == "array" then all(.[]; known)
    else false end;
  def same_sensitive_metadata:
    (has("before_sensitive") == has("after_sensitive")) and
    (if has("before_sensitive") then .before_sensitive == .after_sensitive else true end);
  def state_resource($address; $resource_type; $name):
    .address == $address and .type == $resource_type and .name == $name and
    .mode == "managed" and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    ((.values | type) == "object");
  def exact_state_resources($resources):
    ($resources | type == "array") and
    ([$resources[].address] | sort == ["unifi_client.usb", "unifi_network.default", "unifi_wlan.existing"]) and
    all($resources[];
      if .address == "unifi_network.default" then state_resource("unifi_network.default"; "unifi_network"; "default")
      elif .address == "unifi_wlan.existing" then state_resource("unifi_wlan.existing"; "unifi_wlan"; "existing")
      else state_resource("unifi_client.usb"; "unifi_client"; "usb") end);
  def refresh_drift:
    .address == "unifi_client.usb" and
    .type == "unifi_client" and
    .name == "usb" and
    .mode == "managed" and
    .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi" and
    ((keys - ["address", "index", "mode", "name", "previous_address", "provider_name", "type", "change"]) | length == 0) and
    .change.actions == ["update"] and
    ((.change | keys - ["actions", "after", "after_identity", "after_sensitive", "after_unknown", "before", "before_identity", "before_sensitive"]) | length == 0) and
    (.change | has("importing") | not) and
    (.change | has("before") and has("after")) and
    .change.before_identity == {mac: "3c:18:a0:44:1e:95"} and
    .change.after_identity == .change.before_identity and
    (.change.before | type == "object" and has("last_ip") and
      .mac == "3c:18:a0:44:1e:95" and .fixed_ip == "192.168.0.190") and
    (.change.after | type == "object" and has("last_ip") and
      .mac == "3c:18:a0:44:1e:95" and .fixed_ip == "192.168.0.190") and
    .change.before.last_ip != $expected_last_ip and
    .change.after.last_ip == $expected_last_ip and
    (.change.before | del(.last_ip)) == (.change.after | del(.last_ip)) and
    (.change | same_sensitive_metadata) and
    (if .change | has("after_unknown") then (.change.after_unknown | known) else true end);
  length == 1 and (.[0] |
    type == "object" and
    .terraform_version == "1.13.0" and
    .format_version == "1.2" and
    .errored == false and
    (if has("complete") then .complete == true else true end) and
    (if has("deferred_changes") then .deferred_changes == [] else true end) and
    (if has("diagnostics") then
      (.diagnostics | type == "array" and all(.[]; type == "object" and .severity == "warning"))
    else true end) and
    # OpenTofu 1.13.0 omits resource_changes in refresh-only JSON plans.
    (has("resource_changes") | not) and
    (if has("output_changes") then .output_changes == {} else true end) and
    ((.prior_state.values.outputs // {}) == {}) and
    ((.planned_values.outputs // {}) == {}) and
    (.prior_state.values.root_module | has("child_modules") | not) and
    (.planned_values.root_module | has("child_modules") | not) and
    (.prior_state.values.root_module.resources as $state_resources |
     exact_state_resources($state_resources) and
     (.planned_values.root_module | type == "object" and keys == []) and
     ([$state_resources[] | select(.address == "unifi_network.default")][0].values as $network |
      [$state_resources[] | select(.address == "unifi_wlan.existing")][0].values as $wlan |
      [$state_resources[] | select(.address == "unifi_client.usb")][0].values as $usb_state |
      ($wlan.passphrase == null and $wlan.passphrase_wo == null) and
      ($usb_state.mac == "3c:18:a0:44:1e:95" and $usb_state.fixed_ip == "192.168.0.190") and
      (.resource_drift | type == "array" and length == 1 and all(.[]; refresh_drift)) and
      (.resource_drift[0].change.after == $usb_state) and
      (.resource_drift[0].change.before | del(.last_ip)) == ($usb_state | del(.last_ip)) and
      .resource_drift[0].change.before.last_ip != $expected_last_ip and
      $usb_state.last_ip == $expected_last_ip and
      ($network | type == "object")))
  )
' <<< "$plan_json" >/dev/null 2>&1; then
  echo 'refresh-only gate rejected unexpected plan, drift, identity, or changed field' >&2
  exit 1
fi
echo 'recovery refresh plan gate PASS'
