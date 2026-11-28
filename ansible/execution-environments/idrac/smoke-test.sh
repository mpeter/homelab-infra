#!/usr/bin/env bash
set -euo pipefail
image=${1:?Usage: smoke-test.sh IMMUTABLE_IMAGE_ID}
[[ $image =~ ^(sha256:)?[0-9a-f]{64}$ ]] || { echo 'Use an immutable local image ID' >&2; exit 1; }
command -v podman >/dev/null || { echo 'Required tool missing: podman' >&2; exit 1; }
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
lock=$(cat "$script_dir/requirements-py311.lock")
podman run --rm -i --pull=never --network=none --read-only \
  --cap-drop=all --security-opt=no-new-privileges --user=65534:65534 \
  --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
  --env HOME=/tmp --env ANSIBLE_HOME=/tmp/ansible \
  --env ANSIBLE_COLLECTIONS_PATHS=/usr/share/ansible/collections \
  --env PYTHONPATH=/usr/share/ansible/collections \
  --env "IDRAC_REQUIREMENTS=$lock" --entrypoint /bin/bash "$image" -s << 'CHECKS'
set -euo pipefail
[[ $(rpm -q python3.11) == python3.11-3.11.16-1.fc44.x86_64 ]]
/usr/bin/python3.11 -m pip check
/usr/bin/python3.11 - << 'PY'
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import ssl
import ansible_runner
import requests
from omsdk.sdkinfra import sdkinfra
from ansible_collections.dellemc.openmanage.plugins.module_utils.dellemc_idrac import (
    HAS_OMSDK,
)

assert sys.version_info[:3] == (3, 11, 16), sys.version
assert os.getuid() == 65534 and os.getgid() == 65534
ca_path = "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"
assert os.environ.get("SSL_CERT_FILE") == ca_path
assert os.environ.get("REQUESTS_CA_BUNDLE") == ca_path
assert ssl.get_default_verify_paths().cafile == ca_path
trust = ssl.create_default_context()
assert trust.check_hostname and trust.verify_mode == ssl.CERT_REQUIRED
assert not trust.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN
assert len(trust.get_ca_certs(binary_form=True)) > 0
assert requests.Session().merge_environment_settings(
    "https://idrac01.lab.kcd.one", {}, False, None, None
)["verify"] == ca_path
requirements = re.findall(
    r"^([\w-]+)==([^\s\\]+)", os.environ["IDRAC_REQUIREMENTS"], re.MULTILINE
)
assert len(requirements) == 28, len(requirements)
for name, expected in requirements:
    assert importlib.metadata.version(name) == expected, name
for module in ["idrac_system_info", "idrac_server_config_profile"]:
    importlib.import_module(
        "ansible_collections.dellemc.openmanage.plugins.modules." + module
    )
assert HAS_OMSDK
sdk = sdkinfra()
sdk.importPath()
assert hasattr(sdk.driver_enum, "iDRAC")
collections = json.loads(
    subprocess.check_output(
        ["ansible-galaxy", "collection", "list", "--format", "json"], text=True
    )
)
found = [
    entry["dellemc.openmanage"]["version"]
    for entry in collections.values()
    if "dellemc.openmanage" in entry
]
assert found == ["7.6.1"], found
for module in [
    "dellemc.openmanage.idrac_system_info",
    "dellemc.openmanage.idrac_server_config_profile",
]:
    docs = json.loads(
        subprocess.check_output(["ansible-doc", "--json", module], text=True)
    )
    assert docs[module]["doc"]["options"]["validate_certs"]["default"] is True
    assert "ca_path" in docs[module]["doc"]["options"]
private = Path("/tmp/runner-proof")
(private / "project").mkdir(parents=True)
(private / "project/probe.yml").write_text("""---
- hosts: localhost
  gather_facts: false
  tasks:
    - ansible.builtin.assert:
        that: ansible_version.full == '2.15.13'
    - ansible.builtin.command:
        argv:
          - /usr/bin/python3.11
          - -c
          - "from omsdk.sdkinfra import sdkinfra; sdk=sdkinfra(); sdk.importPath(); assert hasattr(sdk.driver_enum, 'iDRAC')"
      changed_when: false
""")
result = ansible_runner.run(
    private_data_dir=str(private),
    playbook="probe.yml",
    inventory={
        "all": {
            "hosts": {
                "localhost": {
                    "ansible_connection": "local",
                    "ansible_python_interpreter": "/usr/bin/python3.11",
                    "ansible_remote_tmp": "/tmp/ansible-remote",
                }
            }
        }
    },
    quiet=True,
)
if result.rc != 0:
    print(result.stdout.read())
assert result.rc == 0 and result.status == "successful", (result.rc, result.status)
print(
    "PASS: 28 runtime pins, iDRAC driver loading, TLS module options and disposable localhost Runner play; network disabled"
)
PY
CHECKS
