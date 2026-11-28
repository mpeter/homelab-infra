#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ $# != 2 ]]; then
  echo 'usage: test-check-management-boundary-plan.sh private-baseline.json zones.json < decoded-plan.json' >&2
  exit 2
fi
fixture=$(cat)
gate() { bash "$root/check-firewall-policy-plan.sh" --management-boundary "$1" "$2"; }
printf '%s' "$fixture" | gate "$1" "$2"
for mutation in \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after.ipv6_interface_type="pd" else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after.multicast_dns=true else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after.firewall_zone_id="foreign" else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after.subnet="10.72.10.1/16" else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after.dhcp_server.stop="10.72.10.254" else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.after_unknown.multicast_dns=true | del(.change.after.multicast_dns) else . end)' \
  '.resource_changes |= map(if .address=="unifi_network.lab_routed[\"management\"]" then .change.actions=["delete","create"] else . end)' \
  '.resource_changes[0].change.actions=["update"]' \
  '.resource_changes[0].change.after_unknown.id=true' \
  '.resource_changes += [.resource_changes[0]]' \
  '.variables.enable_lab_segmentation.value=true' \
  '.resource_drift=[{}]' \
  '.errored=true' \
  '.complete=false'; do
  changed=$(jq "$mutation | . as \$p | .planned_values.root_module.resources=[\$p.resource_changes[]|{address,type,index,mode,provider_name,values:.change.after}]" <<< "$fixture")
  if printf '%s' "$changed" | gate "$1" "$2" >/dev/null 2>&1; then
    echo "expected management gate rejection: $mutation" >&2
    exit 1
  fi
done
echo 'management boundary actual-plan mutation tests PASS'
