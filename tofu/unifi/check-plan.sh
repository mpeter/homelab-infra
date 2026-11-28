#!/usr/bin/env bash
set -euo pipefail

# Inspect decrypted plan JSON through stdin only; it can contain secrets.
mode=${1:-}
expected_id=${2:-}
if ! { [[ $# == 0 ]] || [[ $# == 1 && ( $mode == --network-wlan-nochange || $mode == --network-wlan-client-nochange || $mode == --usb-client-reservation ) ]] || [[ $# == 2 && ( $mode == --default-import || $mode == --wlan-import ) && -n $expected_id ]] || [[ $# == 2 && $mode == --usb-client-import && $expected_id == 3c:18:a0:44:1e:95 ]]; }; then
  echo 'usage: check-plan.sh [--default-import expected_id|--wlan-import expected_id|--network-wlan-nochange|--usb-client-import 3c:18:a0:44:1e:95|--network-wlan-client-nochange|--usb-client-reservation] < plan.json' >&2
  exit 2
fi

if ! jq -se --arg mode "$mode" --arg expected_id "$expected_id" '
  def known:
    if type == "boolean" then . == false
    elif type == "object" then all(.[]; known)
    elif type == "array" then all(.[]; known)
    else false end;
  def resource_identity($address; $type):
    .address == $address and .type == $type and
    .mode == "managed" and .previous_address == null and
    .provider_name == "registry.opentofu.org/ubiquiti-community/unifi";
  def resource_metadata($address; $type):
    resource_identity($address; $type) and
    (if .change | has("after_unknown") then (.change.after_unknown | known) else true end);
  def resource($address; $type):
    resource_metadata($address; $type) and .change.actions == ["no-op"];
  def no_import:
    (.change | has("importing") | not) or .change.importing == null;
  def reservation:
    resource_identity("unifi_client.usb"; "unifi_client") and
    no_import and
    .change.actions == ["update"] and
    all(.change.before, .change.after;
      type == "object" and has("fixed_ip") and .mac == "3c:18:a0:44:1e:95") and
    .change.before.fixed_ip == "" and .change.after.fixed_ip == "192.168.0.190" and
    (.change.after_unknown | type == "object" and (del(.hostname, .last_ip) | known)) and
    # The pinned provider observes these Computed-only strings; neither is writable.
    (.change as $change |
      all("hostname", "last_ip";
        . as $field |
        if $change.after_unknown | has($field) then
          ($change.before | has($field)) and
          ($change.before[$field] | type == "string" or type == "null") and
          if $change.after_unknown[$field] == true then
            # OpenTofu omits unknown values from after; explicit null is equivalent.
            $change.after[$field] == null
          else
            $change.after_unknown[$field] == false and
            ($change.after | has($field)) and
            $change.before[$field] == $change.after[$field]
          end
        else true end) and
      ([$change.after_unknown | to_entries[] |
        select((.key == "hostname" or .key == "last_ip") and .value == true) | .key] as $observed |
        ($change.before | del(.fixed_ip) | delpaths($observed | map([.]))) ==
        ($change.after | del(.fixed_ip) | delpaths($observed | map([.])))));
  def expected_import:
    .change.importing.id == $expected_id and
    ((.change.importing | keys) - ["id", "unknown"] == []) and
    (if .change.importing | has("unknown") then .change.importing.unknown == false else true end);
  def null_passwords:
    all(.change.before, .change.after;
      type == "object" and has("passphrase") and has("passphrase_wo") and
      .passphrase == null and .passphrase_wo == null);
  length == 1 and (.[0] |
    type == "object" and
    (.format_version | type == "string" and test("^1\\.[0-9]+$")) and
    .errored == false and
    (if has("complete") then .complete == true else true end) and
    (if $mode == "--usb-client-reservation" then
      if has("complete") then .complete == true
      # The pinned OpenTofu serializer does not emit complete in format 1.2.
      else .terraform_version == "1.13.0" and .format_version == "1.2" end
    else true end) and
    (if has("deferred_changes") then .deferred_changes == [] else true end) and
    (if has("resource_drift") then .resource_drift == [] else true end) and
    (if has("diagnostics") then
      (.diagnostics | type == "array" and all(.[]; type == "object" and .severity == "warning"))
    else true end) and
    ((.resource_changes // []) | type == "array") and
    (if has("output_changes") then .output_changes == {} else true end) and
    ((.resource_changes // []) as $changes |
      if $mode == "--usb-client-import" or $mode == "--network-wlan-client-nochange" or $mode == "--usb-client-reservation" then
        ($changes | map(.address) | sort) == ["unifi_client.usb", "unifi_network.default", "unifi_wlan.existing"] and
        all($changes[];
          (if $mode == "--usb-client-reservation" then (.change | has("after_unknown")) else true end) and
          (if $mode == "--usb-client-reservation" and .address != "unifi_client.usb" then
            no_import and
            (.change | has("before") and has("after")) and
            all(.change.before, .change.after; type == "object") and
            .change.before == .change.after
          else true end) and
          if .address == "unifi_network.default" then
            resource("unifi_network.default"; "unifi_network") and .change.importing == null
          elif .address == "unifi_wlan.existing" then
            resource("unifi_wlan.existing"; "unifi_wlan") and null_passwords and .change.importing == null
          elif $mode == "--usb-client-reservation" then
            reservation
          else
            resource("unifi_client.usb"; "unifi_client") and
            all(.change.before, .change.after; type == "object" and .mac == "3c:18:a0:44:1e:95") and
            .change.before == .change.after and
            (if $mode == "--usb-client-import" then expected_import else no_import end)
          end)
      elif $mode == "--wlan-import" or $mode == "--network-wlan-nochange" then
        ($changes | map(.address) | sort) == ["unifi_network.default", "unifi_wlan.existing"] and
        all($changes[];
          if .address == "unifi_network.default" then
            resource("unifi_network.default"; "unifi_network") and .change.importing == null
          else
            resource("unifi_wlan.existing"; "unifi_wlan") and null_passwords and
            (if $mode == "--wlan-import" then expected_import else .change.importing == null end)
          end)
      else
        ($changes | length == 1) and
        all($changes[];
          resource("unifi_network.default"; "unifi_network") and
          (if $mode == "--default-import" then expected_import else .change.importing == null end))
      end
    )
  )
' >/dev/null 2>&1; then
  echo 'plan gate rejected unexpected resource, import, action, unknown or incomplete plan' >&2
  exit 1
fi
echo 'plan gate PASS'
