#!/usr/bin/env bash
# Recover only an already-down primary while the accepted standby carries management.
set -euo pipefail

test "$#" -le 1
case "${1:---check}" in
    --check) execute=false ;;
    --execute) execute=true ;;
    *) printf 'Usage: %s [--check|--execute]\n' "$0" >&2; exit 2 ;;
esac

expected_interfaces=09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29
test "$(id -u)" = 0
test "$(hostname -s)" = pve
test "$(sha256sum /etc/network/interfaces | cut -d ' ' -f 1)" = "$expected_interfaces"
test "$(cat /sys/class/net/nic0/carrier)" = 0
test "$(cat /sys/class/net/nic5/carrier)" = 1
test "$(cat /sys/class/net/nic5/speed)" = 40000
test "$(cat /sys/class/net/bond0/bonding/active_slave)" = nic5
test "$(cat /sys/class/net/bond0/bonding/primary)" = nic0
test "$(cat /sys/class/net/bond0/bonding/slaves)" = 'nic0 nic5'
test "$(cat /sys/class/net/bond0/bonding/mode)" = 'active-backup 1'

printf 'primary-reset-preflight-passed\n'
if ! "$execute"; then
    exit 0
fi

ip link set dev nic0 down
printf 'primary-admin-down-completed\n'
ip link set dev nic0 up
printf 'primary-admin-up-completed\n'

test "$(sha256sum /etc/network/interfaces | cut -d ' ' -f 1)" = "$expected_interfaces"
test "$(cat /sys/class/net/nic5/carrier)" = 1
test "$(cat /sys/class/net/bond0/bonding/slaves)" = 'nic0 nic5'
printf 'configuration-and-standby-preserved\n'
cat /proc/net/bonding/bond0
ip -brief link show nic0
ip -brief link show nic5
