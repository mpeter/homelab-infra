#!/usr/bin/env bash
set -euo pipefail

for tool in tofu jq; do
  command -v "$tool" >/dev/null || { echo "Required tool missing: $tool" >&2; exit 1; }
done

scratch_parent="${XDG_CACHE_HOME:-$HOME/.cache}/agent-scratch"
mkdir -p "$scratch_parent"
scratch=$(mktemp -d "$scratch_parent/unifi-provider-schema.XXXXXX")
trap 'command rm -rf -- "$scratch"' EXIT

check_candidate() {
  local name=$1 source=$2 version=$3 required=$4
  local root="$scratch/$name"
  mkdir "$root"
  cat > "$root/main.tf" <<EOF
terraform {
  required_providers {
    unifi = {
      source  = "$source"
      version = "$version"
    }
  }
}
EOF

  if ! tofu -chdir="$root" init -backend=false -input=false -no-color > "$root/init.log" 2>&1; then
    cat "$root/init.log" >&2
    return 1
  fi
  tofu -chdir="$root" validate -no-color
  tofu -chdir="$root" providers schema -json > "$root/schema.json"
  jq -e --arg source "$source" --argjson required "$required" \
    '($required - (.provider_schemas[$source].resource_schemas | keys)) | length == 0' \
    "$root/schema.json" >/dev/null
  printf '%s %s: required resource types present; schema preflight passed\n' "$source" "$version"
}

check_candidate community registry.opentofu.org/ubiquiti-community/unifi 0.59.0 \
  '["unifi_network", "unifi_wlan", "unifi_client", "unifi_dns_record", "unifi_firewall_zone", "unifi_firewall_policy"]'
check_candidate integration registry.terraform.io/badgerops/unifi 0.3.1 \
  '["unifi_network", "unifi_wifi_broadcast", "unifi_dhcp_reservation", "unifi_dns_policy", "unifi_firewall_zone", "unifi_firewall_policy"]'

echo 'No controller configuration, import, plan, apply, or managed state is used. Live compatibility remains unverified.'
