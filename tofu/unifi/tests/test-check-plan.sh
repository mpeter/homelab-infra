#!/usr/bin/env bash
set -euo pipefail
gate=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/check-plan.sh
fixture='{"format_version":"1.2","errored":false,"complete":true,"resource_changes":[{"address":"unifi_network.default","mode":"managed","type":"unifi_network","provider_name":"registry.opentofu.org/ubiquiti-community/unifi","change":{"actions":["no-op"],"importing":{"id":"network-id"},"after_unknown":{}}}]}'
expect_pass() { printf '%s' "$1" | bash "$gate" "${@:2}" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$gate" "${@:2}" >/dev/null 2>&1; then
    echo 'expected plan rejection' >&2
    exit 1
  fi
}
expect_pass "$fixture" --default-import network-id
expect_pass "$(jq 'del(.resource_changes[0].change.importing)' <<< "$fixture")"
expect_pass "$(jq '.resource_changes[0].change.importing=null' <<< "$fixture")"
expect_fail "$fixture"
expect_fail "$(jq '.resource_changes[0].change.importing=null' <<< "$fixture")" --default-import network-id
expect_fail "$fixture" --default-import wrong-id
for mutation in \
  '.resource_changes[0].address="unifi_network.other"' \
  '.resource_changes[0].type="unifi_wlan"' \
  '.resource_changes[0].mode="data"' \
  '.resource_changes[0].previous_address="unifi_network.other"' \
  '.resource_changes[0].change.importing.identity={"id":"other"}' \
  '.resource_changes[0].provider_name="registry.opentofu.org/other/unifi"' \
  '.resource_changes[0].change.actions=["update"]' \
  '.resource_changes[0].change.actions=["delete","create"]' \
  '.resource_changes[0].change.actions=["delete"]' \
  '.resource_changes[0].change.actions=["create"]' \
  '.resource_changes[0].change.after_unknown={"id":true}' \
  '.resource_changes[0].change.after_unknown={"id":"false"}' \
  '.resource_changes[0].change.after_unknown={"id":null}' \
  '.resource_changes[0].change.importing.unknown=true' \
  '.resource_changes += [.resource_changes[0]]' \
  '.resource_changes=[]' \
  '.output_changes={"new":{"actions":["create"]}}' \
  '.output_changes={"new":{"actions":["no-op"]}}' \
  '.output_changes={"new":{"actions":["no-op"],"after_unknown":true}}' \
  '.complete=false' \
  '.errored=true' \
  'del(.errored)' \
  '.deferred_changes=[{}]' \
  '.deferred_changes=false' \
  '.resource_drift=[{}]' \
  '.resource_drift=false' \
  '.output_changes=false' \
  '.diagnostics=false' \
  '.diagnostics=[{}]' \
  '.diagnostics=[{"severity":"error"}]' \
  'del(.format_version)' \
  '.format_version="2.0"'; do
  expect_fail "$(jq "$mutation" <<< "$fixture")" --default-import network-id
done
expect_fail 'not JSON' --default-import network-id
expect_fail "$fixture$fixture" --default-import network-id
expect_fail "$fixture" --default-import
wlan_fixture=$(jq '
  del(.resource_changes[0].change.importing) |
  .resource_changes += [{
    address:"unifi_wlan.existing",mode:"managed",type:"unifi_wlan",
    provider_name:"registry.opentofu.org/ubiquiti-community/unifi",
    change:{actions:["no-op"],importing:{id:"wlan-id"},after_unknown:{},
      before:{passphrase:null,passphrase_wo:null},after:{passphrase:null,passphrase_wo:null}}
  }]' <<< "$fixture")
expect_pass "$wlan_fixture" --wlan-import wlan-id
expect_pass "$(jq '.resource_changes |= reverse' <<< "$wlan_fixture")" --wlan-import wlan-id
expect_fail "$wlan_fixture"
expect_fail "$wlan_fixture" --default-import network-id
expect_fail "$wlan_fixture" --wlan-import wrong-id
expect_fail "$wlan_fixture" --network-wlan-nochange
both_nochange=$(jq 'del(.resource_changes[1].change.importing)' <<< "$wlan_fixture")
expect_pass "$both_nochange" --network-wlan-nochange
expect_pass "$(jq '.resource_changes[0].change.importing=null | .resource_changes[1].change.importing=null' <<< "$both_nochange")" --network-wlan-nochange
expect_fail "$both_nochange"
expect_fail "$both_nochange" --wlan-import wlan-id
for mutation in \
  '.resource_changes[0].change.importing={id:"network-id"}' \
  '.resource_changes[1].address="unifi_wlan.other"' \
  '.resource_changes[1].type="unifi_network"' \
  '.resource_changes[1].mode="data"' \
  '.resource_changes[1].provider_name="registry.opentofu.org/other/unifi"' \
  '.resource_changes[1].previous_address="unifi_wlan.old"' \
  '.resource_changes[1].change.actions=["update"]' \
  '.resource_changes[1].change.actions=["delete","create"]' \
  '.resource_changes[1].change.actions=["delete"]' \
  '.resource_changes[1].change.actions=["create"]' \
  '.resource_changes[1].change.after_unknown={passphrase:true}' \
  '.resource_changes[1].change.after_unknown={passphrase_wo:true}' \
  '.resource_changes[1].change.after_unknown={passphrase:null}' \
  '.resource_changes[1].change.after_unknown={passphrase:"false"}' \
  '.resource_changes[1].change.after.passphrase="example"' \
  '.resource_changes[1].change.after.passphrase_wo="example"' \
  '.resource_changes[1].change.before.passphrase="example"' \
  '.resource_changes[1].change.before.passphrase_wo="example"' \
  'del(.resource_changes[1].change.after.passphrase)' \
  'del(.resource_changes[1].change.after.passphrase_wo)' \
  '.resource_changes[1].change.importing.id="wrong-id"' \
  '.resource_changes[1].change.importing.unknown=true' \
  '.resource_changes[1].change.importing.identity={id:"other"}' \
  '.resource_changes += [.resource_changes[0]]' \
  '.resource_changes += [.resource_changes[1]]' \
  '.resource_changes |= .[1:]' \
  '.resource_changes |= .[:1]' \
  '.resource_changes[0].address="unifi_network.other"' \
  '.complete=false' \
  'del(.errored)' \
  '.errored=true' \
  '.deferred_changes=[{}]' \
  '.resource_drift=[{}]' \
  '.output_changes={extra:{actions:["no-op"]}}' \
  '.diagnostics=[{severity:"error"}]'; do
  expect_fail "$(jq "$mutation" <<< "$wlan_fixture")" --wlan-import wlan-id
done
expect_fail 'not JSON' --wlan-import wlan-id
expect_fail "$wlan_fixture$wlan_fixture" --wlan-import wlan-id
expect_fail "$wlan_fixture" --wlan-import
expect_fail "$both_nochange" --network-wlan-nochange unexpected
usb_mac=3c:18:a0:44:1e:95
client_fixture=$(jq --arg mac "$usb_mac" '
  .resource_changes += [{
    address:"unifi_client.usb",mode:"managed",type:"unifi_client",
    provider_name:"registry.opentofu.org/ubiquiti-community/unifi",
    change:{actions:["no-op"],importing:{id:$mac},after_unknown:{},
      before:{mac:$mac,name:"existing-usb-client"},after:{mac:$mac,name:"existing-usb-client"}}
  }]' <<< "$both_nochange")
client_nochange=$(jq 'del(.resource_changes[2].change.importing)' <<< "$client_fixture")
for permutation in '0,1,2' '0,2,1' '1,0,2' '1,2,0' '2,0,1' '2,1,0'; do
  expect_pass "$(jq ".resource_changes |= [.[ $permutation ]]" <<< "$client_fixture")" --usb-client-import "$usb_mac"
  expect_pass "$(jq ".resource_changes |= [.[ $permutation ]]" <<< "$client_nochange")" --network-wlan-client-nochange
  expect_pass "$(jq ".resource_changes[2].change.importing=null | .resource_changes |= [.[ $permutation ]]" <<< "$client_fixture")" --network-wlan-client-nochange
done
expect_pass "$(jq '.resource_changes[2].change.importing.unknown=false' <<< "$client_fixture")" --usb-client-import "$usb_mac"
expect_pass "$(jq '.resource_changes[2].change.after_unknown={mac:false,attributes:[{name:false}]}' <<< "$client_fixture")" --usb-client-import "$usb_mac"
expect_fail "$client_fixture" --network-wlan-client-nochange
expect_fail "$client_nochange" --usb-client-import "$usb_mac"
expect_fail "$client_fixture" --usb-client-import wrong-mac
expect_fail "$client_fixture" --usb-client-import 3C:18:A0:44:1E:95
expect_fail "$client_fixture" --usb-client-import
expect_fail "$client_fixture" --usb-client-import "$usb_mac" unexpected
expect_fail "$client_nochange" --network-wlan-client-nochange unexpected
for old_mode in --network-wlan-nochange --wlan-import --default-import; do
  if [[ $old_mode == --network-wlan-nochange ]]; then
    expect_fail "$client_nochange" "$old_mode"
  else
    expect_fail "$client_fixture" "$old_mode" network-id
  fi
done
expect_fail "$client_nochange"
for mutation in \
  '.resource_changes[0].change.importing={id:"network-id"}' \
  '.resource_changes[1].change.importing={id:"wlan-id"}' \
  '.resource_changes[2].address="unifi_client.other"' \
  '.resource_changes[2].change.before.mac="00:11:22:33:44:55"' \
  '.resource_changes[2].change.after.mac="00:11:22:33:44:55"' \
  '(.resource_changes[2].change.before.mac,.resource_changes[2].change.after.mac)="00:11:22:33:44:55"' \
  'del(.resource_changes[2].change.before.mac)' \
  'del(.resource_changes[2].change.after.mac)' \
  '.resource_changes[2].change.before=null' \
  '.resource_changes[2].change.after=[]' \
  '.resource_changes[2].change.before.name="other"' \
  '.resource_changes[2].change.after.name="other"' \
  '.resource_changes[2].change.after.extra=true' \
  '.resource_changes[1].change.before.passphrase="example"' \
  '.resource_changes[1].change.after.passphrase="example"' \
  '.resource_changes[1].change.before.passphrase_wo="example"' \
  '.resource_changes[1].change.after.passphrase_wo="example"' \
  'del(.resource_changes[1].change.before.passphrase)' \
  'del(.resource_changes[1].change.after.passphrase_wo)' \
  '.resource_changes += [.resource_changes[2]]' \
  '.resource_changes += [.resource_changes[2] | .address="unifi_client.extra"]' \
  '.resource_changes=[]' \
  '.resource_changes=false' \
  '.complete=false' \
  '.errored=true' \
  'del(.errored)' \
  '.deferred_changes=[{}]' \
  '.deferred_changes=false' \
  '.resource_drift=[{}]' \
  '.resource_drift=false' \
  '.output_changes={extra:{actions:["no-op"]}}' \
  '.output_changes=false' \
  '.diagnostics=false' \
  '.diagnostics=[{}]' \
  '.diagnostics=[{severity:"error"}]' \
  'del(.format_version)' \
  '.format_version="2.0"'; do
  expect_fail "$(jq "$mutation" <<< "$client_fixture")" --usb-client-import "$usb_mac"
  expect_fail "$(jq "$mutation" <<< "$client_nochange")" --network-wlan-client-nochange
done
for index in 0 1 2; do
  for mutation in \
    ".resource_changes[$index].type=\"wrong_type\"" \
    ".resource_changes[$index].mode=\"data\"" \
    ".resource_changes[$index].provider_name=\"registry.opentofu.org/other/unifi\"" \
    ".resource_changes[$index].previous_address=\"unifi_client.old\"" \
    ".resource_changes[$index].change.actions=[\"update\"]" \
    ".resource_changes[$index].change.actions=[\"delete\",\"create\"]" \
    ".resource_changes[$index].change.actions=[\"delete\"]" \
    ".resource_changes[$index].change.actions=[\"create\"]" \
    ".resource_changes[$index].change.after_unknown={mac:true}" \
    ".resource_changes[$index].change.after_unknown={mac:null}" \
    ".resource_changes[$index].change.after_unknown={mac:\"false\"}" \
    "del(.resource_changes[$index])"; do
    expect_fail "$(jq "$mutation" <<< "$client_fixture")" --usb-client-import "$usb_mac"
    expect_fail "$(jq "$mutation" <<< "$client_nochange")" --network-wlan-client-nochange
  done
done
for mutation in \
  '.resource_changes[2].change.importing.id="wrong-mac"' \
  'del(.resource_changes[2].change.importing.id)' \
  '.resource_changes[2].change.importing.unknown=true' \
  '.resource_changes[2].change.importing.unknown=null' \
  '.resource_changes[2].change.importing.identity={mac:"other"}' \
  '.resource_changes[2].change.importing=null'; do
  expect_fail "$(jq "$mutation" <<< "$client_fixture")" --usb-client-import "$usb_mac"
done
expect_pass "$(jq '.resource_changes[2].change.importing=null' <<< "$client_nochange")" --network-wlan-client-nochange
expect_fail 'not JSON' --usb-client-import "$usb_mac"
expect_fail "$client_fixture$client_fixture" --usb-client-import "$usb_mac"
expect_fail 'not JSON' --network-wlan-client-nochange
expect_fail "$client_nochange$client_nochange" --network-wlan-client-nochange

reservation_fixture=$(jq '
  .resource_changes[0].change.before={id:"network-id",name:"Default",attributes:{enabled:true}} |
  .resource_changes[0].change.after=.resource_changes[0].change.before |
  .resource_changes[2].change.actions=["update"] |
  .resource_changes[2].change.before += {fixed_ip:"",id:"retained-client-id",network_id:"retained-network-id",use_fixedip:false,blocked:false,note:null,attributes:{retained:["one",null,false,3]}} |
  .resource_changes[2].change.after=.resource_changes[2].change.before |
  .resource_changes[2].change.after.fixed_ip="192.168.0.190"
' <<< "$client_nochange")
for permutation in '0,1,2' '0,2,1' '1,0,2' '1,2,0' '2,0,1' '2,1,0'; do
  expect_pass "$(jq ".resource_changes |= [.[ $permutation ]]" <<< "$reservation_fixture")" --usb-client-reservation
done
expect_pass "$(jq '.resource_changes[2].change.importing=null' <<< "$reservation_fixture")" --usb-client-reservation
expect_pass "$(jq '.resource_changes[].change.importing=null' <<< "$reservation_fixture")" --usb-client-reservation
expect_pass "$(jq '.resource_changes[2].change.after_unknown={fixed_ip:false,attributes:[{retained:false}]}' <<< "$reservation_fixture")" --usb-client-reservation
computed_reservation_fixture=$(jq '
  .resource_changes[2].change.before += {hostname:"observed-host",last_ip:"192.168.0.188"} |
  .resource_changes[2].change.after += {hostname:null,last_ip:null} |
  .resource_changes[2].change.after_unknown={hostname:true,last_ip:true,fixed_ip:false}
' <<< "$reservation_fixture")
expect_pass "$computed_reservation_fixture" --usb-client-reservation
serialized_reservation_fixture=$(jq '
  .terraform_version="1.13.0" |
  del(.complete,.resource_changes[2].change.after.hostname,.resource_changes[2].change.after.last_ip)
' <<< "$computed_reservation_fixture")
expect_pass "$serialized_reservation_fixture" --usb-client-reservation
for mutation in \
  '.complete=false' \
  '.complete=null' \
  '.complete="true"' \
  '.terraform_version="1.12.0"' \
  '.terraform_version="1.13.1"' \
  '.terraform_version=null' \
  'del(.terraform_version)' \
  '.format_version="1.1"' \
  '.format_version="1.3"' \
  'del(.format_version)' \
  '.resource_changes[2].change.after_unknown.hostname=false' \
  '.resource_changes[2].change.after_unknown.last_ip=false' \
  'del(.resource_changes[2].change.after_unknown.hostname)' \
  'del(.resource_changes[2].change.after_unknown.last_ip)'; do
  expect_fail "$(jq "$mutation" <<< "$serialized_reservation_fixture")" --usb-client-reservation
done
expect_pass "$(jq '(.resource_changes[2].change.before.hostname,.resource_changes[2].change.before.last_ip)=null' <<< "$computed_reservation_fixture")" --usb-client-reservation
for field in hostname last_ip; do
  expect_pass "$(jq --arg field "$field" 'del(.resource_changes[2].change.after[$field])' <<< "$computed_reservation_fixture")" --usb-client-reservation
  expect_pass "$(jq --arg field "$field" '
    .resource_changes[2].change.after_unknown[$field]=false |
    .resource_changes[2].change.after[$field]=.resource_changes[2].change.before[$field]
  ' <<< "$computed_reservation_fixture")" --usb-client-reservation
  expect_pass "$(jq --arg field "$field" '
    del(.resource_changes[2].change.after_unknown[$field]) |
    .resource_changes[2].change.after[$field]=.resource_changes[2].change.before[$field]
  ' <<< "$computed_reservation_fixture")" --usb-client-reservation
  for mutation in \
    'del(.resource_changes[2].change.before[$field])' \
    'del(.resource_changes[2].change.after[$field]) | .resource_changes[2].change.after_unknown[$field]=false' \
    '.resource_changes[2].change.before[$field]=false' \
    '.resource_changes[2].change.before[$field]=3' \
    '.resource_changes[2].change.before[$field]=[]' \
    '.resource_changes[2].change.before[$field]={}' \
    '.resource_changes[2].change.after[$field]="known-change"' \
    '.resource_changes[2].change.after[$field]={}' \
    '.resource_changes[2].change.after_unknown[$field]=false' \
    '.resource_changes[2].change.after_unknown[$field]=null' \
    '.resource_changes[2].change.after_unknown[$field]="true"' \
    '.resource_changes[2].change.after_unknown[$field]="false"' \
    '.resource_changes[2].change.after_unknown[$field]=1' \
    '.resource_changes[2].change.after_unknown[$field]={observed:true}' \
    '.resource_changes[2].change.after_unknown[$field]=[true]' \
    'del(.resource_changes[2].change.after_unknown[$field])'; do
    expect_fail "$(jq --arg field "$field" "$mutation" <<< "$computed_reservation_fixture")" --usb-client-reservation
  done
done
for mutation in \
  '.resource_changes[2].change.after_unknown.name=true | .resource_changes[2].change.after.name=null' \
  '.resource_changes[2].change.after_unknown.network_id=true | .resource_changes[2].change.after.network_id=null' \
  '.resource_changes[2].change.after_unknown.id=true | .resource_changes[2].change.after.id=null' \
  '.resource_changes[2].change.after_unknown.extra=true' \
  '.resource_changes[2].change.after_unknown.attributes={retained:[true]}' \
  '.resource_changes[2].change.after.use_fixedip=true' \
  '.resource_changes[2].change.after.note="changed"' \
  '.resource_changes[2].change.after.extra=null' \
  'del(.resource_changes[2].change.after.note)' \
  '.resource_changes[2].change.after_unknown=true' \
  '.resource_changes[2].change.after_unknown=false' \
  '.resource_changes[2].change.after_unknown=[]' \
  '.resource_changes[0].change.after_unknown.hostname=true' \
  '.resource_changes[1].change.after_unknown.last_ip=true'; do
  expect_fail "$(jq "$mutation" <<< "$computed_reservation_fixture")" --usb-client-reservation
done
expect_fail "$computed_reservation_fixture" --network-wlan-client-nochange
expect_fail "$computed_reservation_fixture" --usb-client-import "$usb_mac"
expect_fail "$reservation_fixture" --usb-client-reservation unexpected
expect_fail "$reservation_fixture" --usb-client-reservation "$usb_mac"
expect_fail "$client_nochange" --usb-client-reservation
expect_fail "$client_fixture" --usb-client-reservation
expect_fail "$reservation_fixture" --network-wlan-client-nochange
expect_fail "$reservation_fixture" --usb-client-import "$usb_mac"
expect_fail "$reservation_fixture" --network-wlan-nochange
expect_fail "$reservation_fixture"
for mutation in \
  '.resource_changes[2].change.before.mac="00:11:22:33:44:55"' \
  '.resource_changes[2].change.after.mac="00:11:22:33:44:55"' \
  '(.resource_changes[2].change.before.mac,.resource_changes[2].change.after.mac)="00:11:22:33:44:55"' \
  '.resource_changes[2].change.after.fixed_ip="192.168.0.199"' \
  '.resource_changes[2].change.before.fixed_ip="192.168.0.188"' \
  '.resource_changes[2].change.before.fixed_ip="192.168.0.199"' \
  '.resource_changes[2].change.before.fixed_ip=null' \
  '.resource_changes[2].change.after.fixed_ip=null' \
  'del(.resource_changes[2].change.before.fixed_ip)' \
  'del(.resource_changes[2].change.after.fixed_ip)' \
  '.resource_changes[2].change.after.use_fixedip=true' \
  '.resource_changes[2].change.after.network_id="another-network"' \
  '.resource_changes[2].change.after.name="renamed"' \
  '.resource_changes[2].change.after.id="new-client-id"' \
  '.resource_changes[2].change.after.blocked=true' \
  '.resource_changes[2].change.after.note="new-note"' \
  '.resource_changes[2].change.after.attributes.retained[1]="new-value"' \
  '.resource_changes[2].change.after.extra=null' \
  'del(.resource_changes[2].change.after.note)' \
  '.resource_changes[2].change.before={}' \
  '.resource_changes[2].change.after=null' \
  '.resource_changes[0].change.after.name="other-network"' \
  '.resource_changes[1].change.after.extra=true' \
  '.resource_changes[1].change.after.passphrase="example"' \
  '.resource_changes[1].change.before.passphrase="example"' \
  '.resource_changes[1].change.after.passphrase_wo="example"' \
  '.resource_changes[1].change.before.passphrase_wo="example"' \
  'del(.resource_changes[1].change.after.passphrase)' \
  'del(.resource_changes[1].change.before.passphrase_wo)' \
  '.resource_changes += [.resource_changes[2]]' \
  '.resource_changes += [.resource_changes[2] | .address="unifi_client.extra"]' \
  '.complete=false' \
  '.errored=true' \
  'del(.errored)' \
  '.resource_drift=[{}]' \
  '.resource_drift=false' \
  '.deferred_changes=[{}]' \
  '.deferred_changes=false' \
  '.output_changes={extra:{actions:["no-op"]}}' \
  '.output_changes=false' \
  '.diagnostics=[{severity:"error"}]' \
  'del(.format_version)' \
  '.format_version="2.0"'; do
  expect_fail "$(jq "$mutation" <<< "$reservation_fixture")" --usb-client-reservation
done
for index in 0 1 2; do
  for mutation in \
    ".resource_changes[$index].address=\"unexpected_resource\"" \
    ".resource_changes[$index].type=\"wrong_type\"" \
    ".resource_changes[$index].mode=\"data\"" \
    ".resource_changes[$index].provider_name=\"registry.opentofu.org/other/unifi\"" \
    ".resource_changes[$index].previous_address=\"unifi_client.old\"" \
    ".resource_changes[$index].change.importing={id:\"import-id\"}" \
    ".resource_changes[$index].change.actions=[\"delete\",\"create\"]" \
    ".resource_changes[$index].change.actions=[\"create\"]" \
    ".resource_changes[$index].change.actions=[\"delete\"]" \
    ".resource_changes[$index].change.after_unknown={fixed_ip:true}" \
    ".resource_changes[$index].change.after_unknown={fixed_ip:null}" \
    ".resource_changes[$index].change.after_unknown={fixed_ip:\"false\"}" \
    "del(.resource_changes[$index])"; do
    expect_fail "$(jq "$mutation" <<< "$reservation_fixture")" --usb-client-reservation
  done
  if [[ $index == 2 ]]; then
    expect_fail "$(jq ".resource_changes[$index].change.actions=[\"no-op\"]" <<< "$reservation_fixture")" --usb-client-reservation
  else
    expect_fail "$(jq ".resource_changes[$index].change.actions=[\"update\"]" <<< "$reservation_fixture")" --usb-client-reservation
  fi
done
expect_fail 'not JSON' --usb-client-reservation
expect_fail "$reservation_fixture$reservation_fixture" --usb-client-reservation
# An empty network object is a complete no-op snapshot; WLAN retains required null passwords.
expect_pass "$(jq '(.resource_changes[0].change.before,.resource_changes[0].change.after)={}' <<< "$reservation_fixture")" --usb-client-reservation
expect_pass "$(jq '(.resource_changes[1].change.before,.resource_changes[1].change.after)={passphrase:null,passphrase_wo:null}' <<< "$reservation_fixture")" --usb-client-reservation
for index in 0 1; do
  for mutation in \
    "del(.resource_changes[$index].change.before)" \
    "del(.resource_changes[$index].change.after)" \
    "del(.resource_changes[$index].change.before,.resource_changes[$index].change.after)" \
    "(.resource_changes[$index].change.before,.resource_changes[$index].change.after)=null" \
    ".resource_changes[$index].change.before=null" \
    ".resource_changes[$index].change.after=null" \
    "(.resource_changes[$index].change.before,.resource_changes[$index].change.after)=[]" \
    "(.resource_changes[$index].change.before,.resource_changes[$index].change.after)=false" \
    "(.resource_changes[$index].change.before,.resource_changes[$index].change.after)=\"object\"" \
    "(.resource_changes[$index].change.before,.resource_changes[$index].change.after)=1"; do
    expect_fail "$(jq "$mutation" <<< "$reservation_fixture")" --usb-client-reservation
  done
done
expect_fail "$(jq 'del(.complete)' <<< "$reservation_fixture")" --usb-client-reservation
for index in 0 1 2; do
  expect_fail "$(jq "del(.resource_changes[$index].change.after_unknown)" <<< "$reservation_fixture")" --usb-client-reservation
done
# Legacy modes retain their existing compatibility with omitted completion/known evidence.
expect_pass "$(jq 'del(.complete,.resource_changes[].change.after_unknown)' <<< "$fixture")" --default-import network-id
expect_pass "$(jq 'del(.complete,.resource_changes[].change.after_unknown)' <<< "$wlan_fixture")" --wlan-import wlan-id
expect_pass "$(jq 'del(.complete,.resource_changes[].change.after_unknown)' <<< "$both_nochange")" --network-wlan-nochange
expect_pass "$(jq 'del(.complete,.resource_changes[].change.after_unknown)' <<< "$client_fixture")" --usb-client-import "$usb_mac"
expect_pass "$(jq 'del(.complete,.resource_changes[].change.after_unknown)' <<< "$client_nochange")" --network-wlan-client-nochange
echo 'check-plan tests PASS'
