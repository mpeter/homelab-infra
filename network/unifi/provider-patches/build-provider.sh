#!/usr/bin/env bash
set -euo pipefail
umask 077

source_commit=0b36e14d0f857571e53278a485d9714f71c12123
patch_sha256=36c03fa3c4ac031cc676377b256ced151f68b2650391934153c2ff0d354cdadc
firewall_patch_sha256=f641f3fb7d2c7e394d7f30b28ee935f74a6879003372649945b4be74ef2eb300
provider_version=0.59.0+homelab.2
go_version=go1.27.1
tofu_version=1.13.0
provider_address=registry.opentofu.org/ubiquiti-community/unifi
tests='^(Test.*[fF]irewallPolicy.*|Test_apiSourceToEndpointModel|Test_apiDestinationToEndpointModel|TestWLANImportedNullBandSteeringPlan|Test_bandsteeringMode_deprecated)$'
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repository_dir=$(cd -- "$script_dir/../../.." && pwd -P)
patch_file=$script_dir/wlan-import-null-plan.patch
firewall_patch_file=$script_dir/firewall-policy-empty-endpoint-lists.patch

fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 1 ]] || fail "Usage: $0 /absolute/private/new-output-directory"
for tool in git go tofu python3 sha256sum realpath cut mkdir mktemp rm env dirname; do
    command -v "$tool" >/dev/null || fail "Required tool is missing: $tool"
done
[[ $1 == /* ]] || fail 'Output directory must be absolute.'
output=$(realpath -m -- "$1")
case "$output/" in
    "$repository_dir/"*) fail 'Output must be outside the repository.' ;;
esac
[[ ! -e $output ]] || fail 'Output already exists; use a new private directory.'
[[ $(env GOTOOLCHAIN=local go env GOVERSION) == "$go_version" ]] || fail "Require $go_version; toolchain auto-download is disabled."
[[ $(env -i HOME="$HOME" PATH="$PATH" CHECKPOINT_DISABLE=1 tofu version -json | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["terraform_version"])') == "$tofu_version" ]] || fail "Require OpenTofu $tofu_version."
[[ $(sha256sum "$patch_file" | cut -d ' ' -f 1) == "$patch_sha256" ]] || fail 'Patch checksum does not match the reviewed patch.'
[[ $(sha256sum "$firewall_patch_file" | cut -d ' ' -f 1) == "$firewall_patch_sha256" ]] || fail 'Firewall patch checksum does not match the reviewed patch.'
mkdir -p -- "$(dirname -- "$output")"
mkdir -- "$output"
mkdir -- "$output/home" "$output/logs" "$output/fixture"
scratch_root=$HOME/.cache/agent-scratch/homelab-unifi-provider-build
mkdir -p -- "$scratch_root"
scratch=$(mktemp -d "$scratch_root/source.XXXXXX")
trap 'command rm -rf -- "$scratch"' EXIT

git -C "$scratch" init -q
git -C "$scratch" remote add origin https://github.com/ubiquiti-community/terraform-provider-unifi.git
git -C "$scratch" fetch --depth=1 origin "$source_commit" >"$output/logs/source.log" 2>&1
git -C "$scratch" checkout --detach -q FETCH_HEAD
[[ $(git -C "$scratch" rev-parse HEAD) == "$source_commit" ]] || fail 'Source commit mismatch.'
[[ -z $(git -C "$scratch" status --porcelain) ]] || fail 'Source checkout is not clean.'
git -C "$scratch" apply --check "$patch_file"
git -C "$scratch" apply "$patch_file"
git -C "$scratch" apply --check "$firewall_patch_file"
git -C "$scratch" apply "$firewall_patch_file"

go_clean() {
    env -i HOME="$HOME" PATH="$PATH" GOTOOLCHAIN=local GOFLAGS=-mod=readonly CGO_ENABLED=0 go "$@"
}
platform=$(go_clean env GOOS)_$(go_clean env GOARCH)
package_dir=$output/mirror/$provider_address/$provider_version/$platform
mkdir -p -- "$package_dir"
binary=$package_dir/terraform-provider-unifi_v$provider_version
(
    cd -- "$scratch"
    go_clean test ./unifi -run "$tests" -count=1 -v >"$output/logs/tests.log" 2>&1
    go_clean build -mod=readonly -trimpath -o "$binary" . >"$output/logs/build.log" 2>&1
    git diff --exit-code -- go.mod go.sum
)

python3 -I - "$output" "$provider_address" "$provider_version" << 'PY'
import json
import pathlib
import sys

output = pathlib.Path(sys.argv[1])
address, version = sys.argv[2:]
mirror = json.dumps(str(output / "mirror"))
(output / "provider.tfrc").write_text(f'''provider_installation {{
  filesystem_mirror {{
    path = {mirror}
    include = ["{address}"]
  }}
  direct {{
    exclude = ["{address}"]
  }}
}}
''')
(output / "fixture" / "main.tf").write_text(f'''terraform {{
  required_providers {{
    unifi = {{
      source = "{address}"
      version = "= {version}"
    }}
  }}
}}
''')
PY
tofu_clean() {
    env -i HOME="$output/home" PATH="$PATH" TF_CLI_CONFIG_FILE="$output/provider.tfrc" \
        TF_IN_AUTOMATION=1 CHECKPOINT_DISABLE=1 tofu -chdir="$output/fixture" "$@"
}
tofu_clean init -backend=false -input=false -no-color >"$output/logs/init.log" 2>&1
tofu_clean providers lock -fs-mirror="$output/mirror" -platform="$platform" >"$output/logs/lock.log" 2>&1
tofu_clean init -backend=false -input=false -lockfile=readonly -no-color >"$output/logs/locked-init.log" 2>&1
tofu_clean providers schema -json >"$output/fixture/schema.json" 2>"$output/logs/schema.log"
python3 -I - "$output" "$scratch" "$binary" << 'PY'
import json
import pathlib
import shutil
import sys

output, scratch, binary = map(pathlib.Path, sys.argv[1:])
negative = scratch / "negative"
negative.mkdir()
mirror = scratch / "tampered-mirror"
tampered = mirror / binary.relative_to(output / "mirror")
tampered.parent.mkdir(parents=True)
shutil.copy2(binary, tampered)
with tampered.open("ab") as stream:
    stream.write(b"checksum-negative-test")
for name in ("main.tf", ".terraform.lock.hcl"):
    shutil.copy2(output / "fixture" / name, negative / name)
config = (output / "provider.tfrc").read_text()
config = config.replace(json.dumps(str(output / "mirror")), json.dumps(str(mirror)))
(scratch / "negative.tfrc").write_text(config)
PY
if env -i HOME="$output/home" PATH="$PATH" TF_CLI_CONFIG_FILE="$scratch/negative.tfrc" \
    TF_IN_AUTOMATION=1 CHECKPOINT_DISABLE=1 tofu -chdir="$scratch/negative" \
    init -backend=false -input=false -lockfile=readonly -no-color >"$output/logs/tampered-init.log" 2>&1; then
    fail 'Tampered package unexpectedly passed pristine readonly-lock initialization.'
else
    negative_exit=$?
fi
python3 -I - "$output" "$binary" "$source_commit" "$patch_sha256" "$firewall_patch_sha256" "$go_version" "$provider_version" "$platform" "$tests" "$tofu_version" "${BASH_SOURCE[0]}" "$negative_exit" << 'PY'
import datetime
import hashlib
import json
import pathlib
import re
import sys

output, binary = map(pathlib.Path, sys.argv[1:3])
commit, patch_hash, firewall_patch_hash, go, version, platform, tests, tofu, script, negative_exit = sys.argv[3:]
schema = json.loads((output / "fixture/schema.json").read_text())
provider = schema["provider_schemas"]["registry.opentofu.org/ubiquiti-community/unifi"]
field = provider["resource_schemas"]["unifi_wlan"]["block"]["attributes"]["bandsteering_mode"]
assert field["optional"] and field["computed"] and field["deprecated"], field
endpoints = provider["resource_schemas"]["unifi_firewall_policy"]["block"]["attributes"]
for endpoint in ("source", "destination"):
    for name in ("network_ids", "client_macs", "ips", "web_domains", "regions"):
        field = endpoints[endpoint]["nested_type"]["attributes"][name]
        assert field["optional"] and field["computed"] and field["type"] == ["list", "string"], field
lock = (output / "fixture/.terraform.lock.hcl").read_text()
assert re.search(r'version\s*=\s*"' + re.escape(version) + '"', lock), lock
assert '"h1:' in lock, lock
assert not list((output / "fixture").glob("*.tfstate*")), "Unexpected state file"
negative_log = (output / "logs/tampered-init.log").read_text()
assert "doesn't match any of the checksums" in negative_log, negative_log
test_log = (output / "logs/tests.log").read_text()
for test in ("TestWLANImportedNullBandSteeringPlan", "Test_bandsteeringMode_deprecated",
             "TestFirewallPolicyEndpointEmptyLists", "Test_apiSourceToEndpointModel",
             "Test_apiDestinationToEndpointModel"):
    assert f"--- PASS: {test} " in test_log, f"Missing passing test: {test}"
manifest = {
    "source_repository": "https://github.com/ubiquiti-community/terraform-provider-unifi",
    "source_commit": commit, "upstream_version": "0.59.0", "patch_sha256": patch_hash,
    "firewall_patch_sha256": firewall_patch_hash,
    "go_version": go, "provider_version": version, "platform": platform,
    "tofu_version": tofu, "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "script_sha256": hashlib.sha256(pathlib.Path(script).read_bytes()).hexdigest(),
    "build_flags": ["-mod=readonly", "-trimpath"], "CGO_ENABLED": "0", "tests": tests,
    "binary": str(binary.relative_to(output)),
    "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    "lock_sha256": hashlib.sha256(lock.encode()).hexdigest(),
    "verification": ["focused Go tests", "filesystem mirror init", "mirror lock checksum",
                     "readonly lock init", "provider schema", "no state created",
                     "pristine init rejects tampered package checksum"],
    "command_exit_codes": {"tests": 0, "build": 0, "init": 0, "mirror_lock": 0,
                           "readonly_init": 0, "schema": 0, "tampered_init": int(negative_exit)},
}
(output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
PY
printf 'Verified provider distribution: %s\nCLI configuration: %s/provider.tfrc\nManifest: %s/manifest.json\n' "$output" "$output" "$output"
