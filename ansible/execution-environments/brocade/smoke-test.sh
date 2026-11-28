#!/usr/bin/env bash
set -euo pipefail

image=${1:?Usage: smoke-test.sh IMAGE}
command -v podman >/dev/null || { echo 'Required tool missing: podman' >&2; exit 1; }
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python_requirements=$(cat "$script_dir/requirements.txt")
[[ -n "$python_requirements" ]] || { echo 'Python requirements are empty' >&2; exit 1; }

podman run --rm -i --pull=never --network=none --read-only \
  --tmpfs /tmp:rw,nosuid,nodev \
  --env ANSIBLE_HOME=/tmp/ansible \
  --env PIP_NO_CACHE_DIR=1 \
  --env "BROCADE_PYTHON_REQUIREMENTS=$python_requirements" \
  --entrypoint /bin/bash "$image" -s <<'CHECKS'
set -euo pipefail
[[ $(rpm -q gnupg2) == gnupg2-2.4.9-16.fc44.x86_64 ]]
[[ $(gpg --version | head -n 1) == 'gpg (GnuPG) 2.4.9' ]]
[[ $(gpgconf --version | head -n 1) == 'gpgconf (GnuPG) 2.4.9' ]]
echo 'Pinned GnuPG package and private-agent control available.'
python3 -m pip check
python3 - <<'PY'
import importlib.metadata
import json
import os
import paramiko
import subprocess
import sys

assert sys.version_info[:3] == (3, 14, 7), sys.version
for requirement in os.environ['BROCADE_PYTHON_REQUIREMENTS'].splitlines():
    name, expected = requirement.split('==')
    actual = importlib.metadata.version(name)
    assert actual == expected, (name, actual, expected)
    print(f'{name} {actual}')

collections = json.loads(subprocess.check_output(
    ['ansible-galaxy', 'collection', 'list', '--format', 'json'], text=True
))
for name, expected in {
    'community.network': '5.1.0',
    'ansible.netcommon': '8.6.2',
    'ansible.utils': '6.1.0',
}.items():
    found = [entries[name]['version'] for entries in collections.values() if name in entries]
    assert found == [expected], (name, found, expected)
    print(f'{name} {expected}')

for required, supported in [
    ('diffie-hellman-group1-sha1', paramiko.Transport._preferred_kex),
    ('ssh-rsa', paramiko.Transport._preferred_keys),
    ('hmac-sha1', paramiko.Transport._preferred_macs),
]:
    assert required in supported, required
    print(f'{required}: legacy switch algorithm available')

for kind, name in [
    ('cliconf', 'community.network.icx'),
    ('connection', 'ansible.netcommon.network_cli'),
    ('module', 'ansible.netcommon.cli_command'),
]:
    documentation = json.loads(subprocess.check_output(
        ['ansible-doc', '-t', kind, '--json', name], text=True
    ))
    entry = documentation.get(name, {})
    assert entry.get('doc') and not entry.get('error'), (name, entry)
    print(f'{name}: documentation loaded')
PY
echo 'Offline package and plugin checks passed; no switch was contacted.'
CHECKS
