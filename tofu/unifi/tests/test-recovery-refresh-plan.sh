#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
gate=$root/check-recovery-refresh-plan.sh
ip=192.168.0.190

expect_pass() { printf '%s' "$1" | bash "$gate" "$ip" "$original_sha" >/dev/null; }
expect_fail() {
  if printf '%s' "$1" | bash "$gate" "$ip" "$original_sha" >/dev/null 2>&1; then
    echo 'expected recovery refresh plan rejection' >&2
    exit 1
  fi
}

original_usb=$(jq -n --arg ip "$ip" '
  {mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",use_fixedip:true,
   last_ip:"192.168.0.188",hostname:"usb-management"}
')
original_sha=$(jq -cS . <<< "$original_usb" | sha256sum | cut -d ' ' -f 1)
fixture=$(jq -n --arg ip "$ip" --argjson before "$original_usb" '
  {format_version:"1.2",terraform_version:"1.13.0",errored:false,
   prior_state:{values:{outputs:{},root_module:{resources:[
     {address:"unifi_network.default",mode:"managed",type:"unifi_network",name:"default",
       provider_name:"registry.opentofu.org/ubiquiti-community/unifi",values:{id:"network-id",name:"Default"}},
     {address:"unifi_wlan.existing",mode:"managed",type:"unifi_wlan",name:"existing",
       provider_name:"registry.opentofu.org/ubiquiti-community/unifi",values:{id:"wlan-id",passphrase:null,passphrase_wo:null}},
     {address:"unifi_client.usb",mode:"managed",type:"unifi_client",name:"usb",
       provider_name:"registry.opentofu.org/ubiquiti-community/unifi",
       values:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",use_fixedip:true,
         last_ip:$ip,hostname:"usb-management"}}
   ]}}},
   planned_values:{outputs:{},root_module:{}},
   resource_drift:[{
     address:"unifi_client.usb",mode:"managed",type:"unifi_client",name:"usb",
     provider_name:"registry.opentofu.org/ubiquiti-community/unifi",
     change:{actions:["update"],
       before:$before,
       after:{mac:"3c:18:a0:44:1e:95",fixed_ip:"192.168.0.190",
         use_fixedip:true,last_ip:$ip,hostname:"usb-management"},
       before_identity:{mac:"3c:18:a0:44:1e:95"},after_identity:{mac:"3c:18:a0:44:1e:95"},
       before_sensitive:{},after_sensitive:{},after_unknown:{last_ip:false}}
   }]}
')
expect_pass "$fixture"
expect_pass "$(jq '.resource_drift[0].change.after_unknown={}' <<< "$fixture")"
expect_fail "$(jq '.resource_changes=[]' <<< "$fixture")"
for mutation in \
  '.format_version="1.1"' \
  '.format_version="2.0"' \
  'del(.terraform_version)' \
  '.terraform_version="1.13.1"' \
  '.errored=true' \
  'del(.errored)' \
  '.complete=false' \
  '.deferred_changes=[{}]' \
  '.deferred_changes=false' \
  '.output_changes={extra:{actions:["update"]}}' \
  '.output_changes=false' \
  '.diagnostics=[{severity:"error"}]' \
  '.diagnostics=[{}]' \
  '.diagnostics=false' \
  'del(.resource_drift)' \
  '.resource_drift=false' \
  '.resource_drift=[]' \
  '.resource_drift += [.resource_drift[0]]' \
  '.resource_drift[0].address="unifi_client.other"' \
  '.resource_drift[0].type="unifi_network"' \
  '.resource_drift[0].mode="data"' \
  '.resource_drift[0].previous_address="unifi_client.old"' \
  '.resource_drift[0].provider_name="registry.opentofu.org/other/unifi"' \
  '.resource_drift[0].change.actions=["delete"]' \
  '.resource_drift[0].change.actions=["delete","create"]' \
  '.resource_drift[0].change.before_identity.mac="00:11:22:33:44:55"' \
  '.resource_drift[0].change.after_identity.mac="00:11:22:33:44:55"' \
  '.resource_drift[0].change.importing={id:"3c:18:a0:44:1e:95"}' \
  '.resource_drift[0].change.before.mac="00:11:22:33:44:55"' \
  '.resource_drift[0].change.after.mac="00:11:22:33:44:55"' \
  '.resource_drift[0].change.before.fixed_ip=""' \
  '.resource_drift[0].change.after.fixed_ip="192.168.0.188"' \
  '.resource_drift[0].change.before.last_ip="192.168.0.190"' \
  '.resource_drift[0].change.after.last_ip="192.168.0.188"' \
  '.resource_drift[0].change.after.hostname="other"' \
  '.resource_drift[0].change.before_sensitive={secret:true}' \
  '.resource_drift[0].change.after_sensitive={secret:true}' \
  '.resource_drift[0].change.after_unknown={last_ip:true}' \
  '.resource_drift[0].change.after_unknown={last_ip:"false"}' \
  'del(.resource_drift[0].change.before.last_ip)' \
  'del(.resource_drift[0].change.after.last_ip)' \
  '.resource_drift[0].change.after.extra=true'; do
  expect_fail "$(jq "$mutation" <<< "$fixture")"
done
if printf '%s' "$fixture" | bash "$gate" "$ip" "${original_sha^^}" >/dev/null 2>&1; then
  echo 'expected uppercase original state hash rejection' >&2
  exit 1
fi
if printf '%s' "$fixture" | bash "$gate" "$ip" "$(printf '0%.0s' {1..64})" >/dev/null 2>&1; then
  echo 'expected mismatched original state hash rejection' >&2
  exit 1
fi
expect_fail 'not JSON'
expect_fail "$fixture$fixture"
for invalid_ip in 192.168.0 192.168.0.256 192.168.00.190 192.168.-1.1 192.168.0.190/24; do
  if printf '%s' "$fixture" | bash "$gate" "$invalid_ip" "$original_sha" >/dev/null 2>&1; then
    echo 'expected invalid IPv4 rejection' >&2
    exit 1
  fi
done

for tool in tofu python3; do
  command -v "$tool" >/dev/null || { echo "Required tool missing: $tool" >&2; exit 1; }
done
export UNIFI_REFRESH_TEST_ROOT="$root"
python3 <<'PY'
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

repo = Path(os.environ['UNIFI_REFRESH_TEST_ROOT'])
cache = Path.home() / '.cache' / 'agent-scratch'
cache.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
for key in list(env):
    if key.startswith(('TF_VAR_', 'TF_LOG', 'TF_CLI_ARGS', 'TF_ENCRYPTION', 'UNIFI_')) or key in (
        'TF_DATA_DIR', 'TF_WORKSPACE', 'TF_CLI_CONFIG_FILE'
    ):
        env.pop(key, None)
env.update({
    'TF_IN_AUTOMATION': '1',
    'CHECKPOINT_DISABLE': '1',
    'TF_VAR_state_passphrase': secrets.token_urlsafe(48),
})

def run(root, *args):
    result = subprocess.run(
        ['tofu', '-chdir=' + str(root), *args], env=env,
        capture_output=True, text=True, timeout=90,
    )
    if result.returncode != 0:
        raise RuntimeError('OpenTofu ' + args[0] + ' failed; raw output withheld')
    return result

with tempfile.TemporaryDirectory(prefix='unifi-recovery-refresh-', dir=cache) as work:
    work = Path(work)
    cli_config = work / 'tofurc'
    cli_config.write_text('')
    env['TF_CLI_CONFIG_FILE'] = str(cli_config)
    root = work / 'root'
    root.mkdir()
    config = (repo.parents[1] / 'network' / 'unifi' / 'state-preflight' / 'main.tf').read_text()
    config = config.replace('unifi-offline-encryption-probe', 'refresh-only-original')
    (root / 'main.tf').write_text(config)

    run(root, 'init', '-input=false', '-no-color')
    run(root, 'apply', '-auto-approve', '-input=false', '-no-color')
    state_path = root / 'terraform.tfstate'
    initial_bytes = state_path.read_bytes()
    if 'encrypted_data' not in json.loads(initial_bytes):
        raise RuntimeError('fixture state was not encrypted at rest')
    initial_state = json.loads(run(root, 'state', 'pull', '-no-color').stdout)
    if b'refresh-only-original' in initial_bytes:
        raise RuntimeError('encrypted initial state exposed fixture data')

    (root / 'main.tf').write_text(config.replace('refresh-only-original', 'configuration-only-change'))
    run(root, 'plan', '-refresh-only', '-input=false', '-no-color', '-out=refresh.plan')
    refresh_plan = root / 'refresh.plan'
    refresh_bytes = refresh_plan.read_bytes()
    if b'configuration-only-change' in refresh_bytes:
        raise RuntimeError('encrypted refresh-only plan exposed fixture data')
    shown = json.loads(run(root, 'show', '-json', str(refresh_plan)).stdout)
    if shown.get('terraform_version') != '1.13.0' or shown.get('format_version') != '1.2':
        raise RuntimeError('unexpected pinned refresh-only plan format')
    if shown.get('errored') is not False or 'resource_changes' in shown or 'resource_drift' in shown:
        raise RuntimeError('unexpected no-drift refresh-only JSON shape')
    if shown.get('output_changes', {}) != {}:
        raise RuntimeError('unexpected refresh-only output changes')

    run(root, 'apply', '-input=false', '-no-color', str(refresh_plan))
    refreshed_bytes = state_path.read_bytes()
    refreshed_state = json.loads(run(root, 'state', 'pull', '-no-color').stdout)
    if b'refresh-only-original' in refreshed_bytes or b'configuration-only-change' in refreshed_bytes:
        raise RuntimeError('encrypted refreshed state exposed fixture data')
    if initial_state['serial'] != refreshed_state['serial'] or initial_state['resources'] != refreshed_state['resources']:
        raise RuntimeError('no-drift refresh-only apply changed state values')

    run(root, 'plan', '-input=false', '-no-color', '-out=normal.plan')
    normal = json.loads(run(root, 'show', '-json', str(root / 'normal.plan')).stdout)
    changes = normal.get('resource_changes', [])
    if len(changes) != 1 or changes[0]['change']['actions'] != ['update']:
        raise RuntimeError('normal plan did not retain the config-only update')
    before = changes[0]['change']['before']['input']
    after = changes[0]['change']['after']['input']
    if before != 'refresh-only-original' or after != 'configuration-only-change':
        raise RuntimeError('refresh-only plan unexpectedly applied configuration')

print('refresh-only saved-plan semantics PASS: pinned JSON omits resource_changes/resource_drift when no drift, encrypted saved plan applies without changing logical state, and normal plan still sees the config-only update')
PY

echo 'recovery refresh plan tests PASS'
