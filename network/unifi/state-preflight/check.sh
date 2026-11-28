#!/usr/bin/env bash
set -euo pipefail
umask 077

for tool in tofu python3; do
  command -v "$tool" >/dev/null || { echo "Required tool missing: $tool" >&2; exit 1; }
done
fixture=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export UNIFI_STATE_PREFLIGHT_FIXTURE="$fixture"
python3 <<'PY'
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import time

fixture = Path(os.environ['UNIFI_STATE_PREFLIGHT_FIXTURE'])
parent = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'agent-scratch'
parent.mkdir(parents=True, exist_ok=True)
env = os.environ.copy()
for key in list(env):
    if key.startswith(('TF_VAR_', 'TF_LOG', 'TF_CLI_ARGS', 'TF_ENCRYPTION', 'UNIFI_')) or key in ('TF_DATA_DIR', 'TF_WORKSPACE', 'TF_CLI_CONFIG_FILE'):
        env.pop(key)
env['TF_IN_AUTOMATION'] = '1'
env['CHECKPOINT_DISABLE'] = '1'
passphrase = secrets.token_urlsafe(48)
env['TF_VAR_state_passphrase'] = passphrase

def run(root, args, command_env=env, expected=0):
    result = subprocess.run(['tofu', '-chdir=' + str(root), *args],
                            env=command_env, capture_output=True, text=True, timeout=90)
    if result.returncode != expected:
        raise RuntimeError('OpenTofu ' + args[0] + ' returned unexpected status; raw output withheld')
    return result

with tempfile.TemporaryDirectory(prefix='unifi-state-preflight-', dir=parent) as work:
    cli_config = Path(work) / 'tofurc'
    cli_config.write_text('')
    env['TF_CLI_CONFIG_FILE'] = str(cli_config)
    root = Path(work) / 'original'
    root.mkdir()
    shutil.copyfile(fixture / 'main.tf', root / 'main.tf')
    run(root, ['init', '-input=false', '-no-color'])
    run(root, ['validate', '-json'])
    run(root, ['plan', '-input=false', '-no-color', '-out=encrypted.plan'])
    run(root, ['apply', '-input=false', '-no-color', 'encrypted.plan'])
    state = root / 'terraform.tfstate'
    state_bytes = state.read_bytes()
    envelope = json.loads(state_bytes)
    if 'encrypted_data' not in envelope or b'unifi-offline-encryption-probe' in state_bytes:
        raise RuntimeError('State ciphertext acceptance failed')
    if passphrase.encode() in state_bytes:
        raise RuntimeError('Passphrase was present in state')
    plan = root / 'encrypted.plan'
    if b'unifi-offline-encryption-probe' in plan.read_bytes():
        raise RuntimeError('Saved plan exposed fixture input')
    shown = json.loads(run(root, ['show', '-json', str(plan)]).stdout)
    if shown['planned_values']['root_module']['resources'][0]['values']['input'] != 'unifi-offline-encryption-probe':
        raise RuntimeError('Saved plan did not decrypt to the intended fixture')
    wrong_env = env.copy()
    wrong_env['TF_VAR_state_passphrase'] = secrets.token_urlsafe(48)
    rejected = subprocess.run(['tofu', '-chdir=' + str(root), 'state', 'list'],
                              env=wrong_env, capture_output=True, text=True, timeout=90)
    if rejected.returncode != 1 or 'decrypt' not in rejected.stderr.lower():
        raise RuntimeError('State wrong-key test did not report a decryption failure')
    rejected_plan = subprocess.run(['tofu', '-chdir=' + str(root), 'show', '-json', str(plan)],
                                   env=wrong_env, capture_output=True, text=True, timeout=90)
    if rejected_plan.returncode != 1 or 'decrypt' not in rejected_plan.stderr.lower():
        raise RuntimeError('Saved-plan wrong-key test did not report a decryption failure')
    holder = subprocess.Popen(['tofu', '-chdir=' + str(root), 'console', '-no-color'],
                              env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)
    try:
        lock_file = root / '.terraform.tfstate.lock.info'
        deadline = time.monotonic() + 30
        while not lock_file.exists():
            if holder.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('Console did not acquire the disposable state lock')
            time.sleep(0.05)
        contended = subprocess.run(['tofu', '-chdir=' + str(root), 'plan', '-input=false',
                                   '-no-color', '-lock-timeout=0s'],
                                  env=env, capture_output=True, text=True, timeout=90)
        if contended.returncode != 1 or 'Error acquiring the state lock' not in contended.stderr:
            raise RuntimeError('Concurrent plan did not report state lock contention')
    finally:
        try:
            holder.communicate(input='exit\n', timeout=30)
        except subprocess.TimeoutExpired:
            holder.kill()
            holder.communicate()
            raise RuntimeError('Disposable console did not exit after lock release request')
    if holder.returncode != 0 or lock_file.exists():
        raise RuntimeError('Console state lock release failed')
    run(root, ['plan', '-input=false', '-no-color', '-detailed-exitcode'])
    restored = Path(work) / 'restored'
    restored.mkdir()
    shutil.copyfile(fixture / 'main.tf', restored / 'main.tf')
    shutil.copyfile(state, restored / 'terraform.tfstate')
    if hashlib.sha256((restored / 'terraform.tfstate').read_bytes()).digest() != hashlib.sha256(state_bytes).digest():
        raise RuntimeError('Restored ciphertext differs')
    run(restored, ['init', '-input=false', '-no-color'])
    listed = run(restored, ['state', 'list']).stdout.splitlines()
    if listed != ['terraform_data.probe']:
        raise RuntimeError('Restored state did not list the fixture')
    run(restored, ['plan', '-input=false', '-no-color', '-detailed-exitcode'])
    print('PASS: encrypted disposable state/plan, wrong-key rejection for state and plan, concurrent lock rejection/release, byte-identical local copy recovery, restored no-change plan')
    print('No controller/provider credentials, network calls, production state, or independent off-host recovery tested.')
PY
