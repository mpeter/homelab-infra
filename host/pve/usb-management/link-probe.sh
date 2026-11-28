#!/usr/bin/env bash
# Link-only evidence; address ownership and management cutover remain separate gates.
set -euo pipefail
export LC_ALL=C
case "${1:---check}" in
    --check) probe=false ;;
    --probe) probe=true ;;
    *) printf 'Usage: %s [--check|--probe]\n' "$0" >&2; exit 2 ;;
esac
test "$#" -le 1
reject() { printf 'Rejected: %s\n' "$*" >&2; exit 1; }
expected=09267b8fbec5b0bd152880ef76754078f0ee199d5bdfb5756b32a98eaec21e29
baseline() {
    test "$(sha256sum /etc/network/interfaces | cut -d ' ' -f 1)" = "$expected" || reject 'network baseline drift'
    test ! -e /etc/network/interfaces.new && test ! -L /etc/network/interfaces.new || reject 'pending network configuration'
    test -d /etc/network/interfaces.d && test -z "$(find /etc/network/interfaces.d -mindepth 1 -print -quit)" || reject 'network includes drift'
}
# Ignore ticking address lifetimes, but retain every address, main route and other link.
state() {
    /usr/bin/python3 -I - "$1" <<'PY'
import json, subprocess, sys

def read(*args):
    return json.loads(subprocess.check_output(['/usr/sbin/ip', '-j', *args], timeout=5))
links = read('link', 'show')
addresses = read('address', 'show')
routes = [read('-4', 'route', 'show', 'table', 'main'), read('-6', 'route', 'show', 'table', 'main')]
usb = next(x for x in links if x['ifname'] == 'nic1')
assert usb['address'] == '3c:18:a0:44:1e:95' and usb['mtu'] == 1500 and 'master' not in usb, 'USB identity/ownership drift'
assert not next(x for x in addresses if x['ifname'] == 'nic1')['addr_info'], 'USB address present'
assert not {'NOARP', 'LOOPBACK'} & set(usb['flags']), 'USB interface not ARP-capable'
if sys.argv[1] == 'down':
    assert 'UP' not in usb['flags'], 'USB must start/stay administratively down'
for name, master in [('nic0', 'bond0'), ('nic5', 'bond0'), ('bond0', 'vmbr0'), ('vmbr0', None)]:
    link = next(x for x in links if x['ifname'] == name)
    assert {'UP', 'LOWER_UP'} <= set(link['flags']) and link.get('master') == master, 'bond health/membership drift'
management = [x for x in next(x for x in addresses if x['ifname'] == 'vmbr0')['addr_info'] if x['family'] == 'inet']
assert len(management) == 1 and management[0]['local'] == '192.168.0.188' and management[0]['prefixlen'] == 24, 'management address drift'
defaults = [x for x in routes[0] if x['dst'] == 'default']
assert len(defaults) == 1 and defaults[0].get('dev') == 'vmbr0' and defaults[0].get('gateway') == '192.168.0.1', 'default route drift'
for link in addresses:
    for address in link['addr_info']:
        for key in ['valid_life_time', 'preferred_life_time']:
            address.pop(key, None)
print(json.dumps([[x for x in addresses if x['ifname'] != 'nic1'], routes, [x for x in links if x['ifname'] != 'nic1']], sort_keys=True))
PY
}
test "$(id -u)" = 0 && test "$(hostname -s)" = pve || reject 'PVE root execution required'
baseline
before=$(state down)
device=$(readlink -f /sys/class/net/nic1/device)
test "$(basename "$(readlink -f "$device/driver")")" = r8152 || reject 'USB driver drift'
test "$(cat "$device/../idVendor")" = 0bda && test "$(cat "$device/../idProduct")" = 8153 || reject 'USB hardware drift'
driver_info=$(ethtool -i nic1)
[[ "$driver_info" == *'driver: r8152'* && "$driver_info" == *'bus-info: usb-0000:00:1a.0-1.4'* ]] || reject 'USB bus identity drift'
printf '%s\n' "$driver_info"
printf 'carrier-before: '; cat /sys/class/net/nic1/carrier || printf 'unavailable while DOWN\n'
ipv6_path=/proc/sys/net/ipv6/conf/nic1/disable_ipv6
ipv6=$(cat "$ipv6_path")
[[ "$ipv6" =~ ^[01]$ ]] || reject 'per-interface IPv6 state unavailable'
arping_ready=false
if test -x /usr/bin/busybox; then
    version=$(/usr/bin/busybox --help 2>&1)
    version=${version%%$'\n'*}
    printf 'ARP tool: /usr/bin/busybox arping; %s\n' "$version"
    if [[ "$version" == 'BusyBox v1.37.0 '* ]] && /usr/bin/busybox --list | grep -x arping > /dev/null; then arping_ready=true; fi
else
    printf 'BusyBox arping unavailable: gateway L2 evidence not collected; link status is unproven\n'
fi
printf 'Gateway DAD probe: sender=0.0.0.0; exit 1 with gateway reply=reachable, exit 0=no reply, others=error\n'
printf 'apply_admitted=false management_verified=false arping_ready=%s\n' "$arping_ready"
"$probe" || exit 0
"$arping_ready" || reject 'installed BusyBox 1.37.0 arping required before probe'
exec 9>/run/lock/r720-usb-link-probe.lock
flock -n 9 || reject 'another USB link probe holds the lock'
unit="r720-usb-link-probe-$$-$RANDOM"
test "$(systemctl show "$unit.timer" -p LoadState --value)" = not-found || reject 'rollback unit already exists'
test "$(systemctl show "$unit.service" -p LoadState --value)" = not-found || reject 'rollback service already exists'
changed=false
armed=false
restore() {
    /usr/sbin/ip link set dev nic1 down && printf '%s\n' "$ipv6" > "$ipv6_path" &&
        test "$(cat "$ipv6_path")" = "$ipv6" && test "$(state down)" = "$before"
}
cleanup() {
    result=$?
    trap - EXIT
    if "$changed"; then
        if restore; then changed=false; else printf 'Cleanup failed; independent rollback retained\n' >&2; exit 1; fi
    fi
    if "$armed"; then systemctl stop "$unit.timer" || result=1; fi
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
systemd-run --unit="$unit" --on-active=60s --timer-property=AccuracySec=1s \
    --property=Type=oneshot --property=TimeoutStartSec=10s --property=TimeoutStopSec=5s \
    /bin/sh -c '/usr/sbin/ip link set dev nic1 down && printf "%s\n" "$1" > /proc/sys/net/ipv6/conf/nic1/disable_ipv6' rollback "$ipv6"
armed=true
# Recheck immediately before the first network write; cleanup owns both local changes.
baseline
test "$(state down)" = "$before" && test "$(cat "$ipv6_path")" = "$ipv6" || reject 'network state changed before probe'
# Admit writes only after the slow checks, with time for the bounded probe.
test "$(systemctl show "$unit.timer" -p ActiveState --value)" = active || reject 'rollback not armed'
test "$(systemctl show "$unit.timer" -p SubState --value)" = waiting || reject 'rollback not waiting'
test "$(systemctl show "$unit.timer" -p Unit --value)" = "$unit.service" || reject 'rollback target drift'
timer_path="/org/freedesktop/systemd1/unit/${unit//-/_2d}_2etimer"
read -r deadline_type deadline < <(busctl get-property org.freedesktop.systemd1 "$timer_path" org.freedesktop.systemd1.Timer NextElapseUSecMonotonic)
[[ "$deadline_type" = t && "$deadline" =~ ^[0-9]+$ ]] || reject 'rollback monotonic deadline unavailable'
/usr/bin/python3 -I - "$deadline" <<'PYTIME'
import sys, time
assert 35 <= int(sys.argv[1]) / 1_000_000 - time.monotonic() <= 65, 'rollback deadline lacks probe reserve or exceeds bound'
PYTIME
changed=true
printf '1\n' > "$ipv6_path"
/usr/sbin/ip link set dev nic1 up
sleep 2
test "$(state any)" = "$before" || reject 'addresses, routes or other links changed'
printf 'carrier-during: '; cat /sys/class/net/nic1/carrier
ethtool nic1
arp_result=0
arp_output=$(timeout 8s /usr/bin/busybox arping -D -s 0.0.0.0 -I nic1 -c 3 -w 5 192.168.0.1 2>&1) || arp_result=$?
printf '%s\n' "$arp_output"
restore || reject 'probe restoration failed'
changed=false
baseline
printf 'probe_restored=true arp_exit_status=%s apply_admitted=false management_verified=false\n' "$arp_result"
# DAD targets the known occupied gateway, so a reply deliberately returns 1.
if test "$arp_result" = 1 && [[ "$arp_output" == *'ARPING 192.168.0.1 from 0.0.0.0 nic1'* && "$arp_output" == *'cast reply from 192.168.0.1 ['* ]]; then
    printf 'gateway_l2_reachable=true management_verified=false\n'
else
    printf 'gateway_l2_reachable=false management_verified=false\n'
    exit 1
fi
