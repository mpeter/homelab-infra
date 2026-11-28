#!/usr/bin/env bash
set -euo pipefail

image=${1:?Usage: check-captured-config.sh IMAGE PRIVATE_CAPTURE_DIRECTORY}
capture_dir=${2:?Usage: check-captured-config.sh IMAGE PRIVATE_CAPTURE_DIRECTORY}
command -v podman >/dev/null || { echo 'Required tool missing: podman' >&2; exit 1; }
capture_dir=$(cd -- "$capture_dir" && pwd)

podman run --rm -i --pull=never --network=none --read-only --userns=keep-id \
  --security-opt label=disable --security-opt no-new-privileges --cap-drop=all \
  --tmpfs /tmp:rw,nosuid,nodev \
  --volume "$capture_dir:/captures:ro" \
  --env PYTHONPATH=/usr/share/ansible/collections \
  --entrypoint python3 "$image" - <<'PY'
import hashlib
import json
from pathlib import Path

from ansible_collections.ansible.netcommon.plugins.module_utils.network.common.config import NetworkConfig

root = Path('/captures')
manifest = json.loads((root / 'telnet-canonical-readback.json').read_text())
configs = {}
for kind in ('running', 'startup'):
    entry = manifest['captures'][kind]
    path = root / entry['file']
    if path.parent != root:
        raise SystemExit('Capture filename must stay inside the private capture directory')
    raw = path.read_bytes()
    if len(raw) != entry['bytes'] or hashlib.sha256(raw).hexdigest() != entry['sha256']:
        raise SystemExit('Capture size/hash does not match its private manifest')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise SystemExit('Capture is not valid UTF-8') from None
    lines = text.splitlines()
    if not lines or lines[0] != 'ver 08.0.30uT7f3' or lines[-1] != 'end':
        raise SystemExit('Capture is missing the expected firmware/end boundary')
    controls = any(
        (ord(char) < 32 and char != '\n') or 127 <= ord(char) <= 159
        for char in text
    )
    if controls or '--More--' in text:
        raise SystemExit('Capture still contains terminal controls or a pager marker')
    configs[kind] = NetworkConfig(indent=1, contents=text)
    if not configs[kind].items:
        raise SystemExit('Ansible parsed no configuration items')

for kind, config in configs.items():
    if config.difference(config, match='exact'):
        raise SystemExit('Identical configuration unexpectedly produces a diff')
    # A synthetic candidate stays in memory; it is never sent to the switch.
    candidate = NetworkConfig(
        indent=1,
        contents=config.config_text + '\nhomelab-parser-negative-control\n',
    )
    if not candidate.difference(config, match='exact'):
        raise SystemExit('Parser failed to detect a synthetic changed candidate')

matches = not (
    configs['running'].difference(configs['startup'], match='exact')
    or configs['startup'].difference(configs['running'], match='exact')
)
print(json.dumps({
    'parser': 'ansible.netcommon NetworkConfig, ICX indent=1',
    'capture_hashes_verified': True,
    'running_startup_parser_match': matches,
    'identical_candidate_no_diff': True,
    'changed_candidate_detected': True,
    'network_enabled': False,
    'device_restore_tested': False,
}))
PY
