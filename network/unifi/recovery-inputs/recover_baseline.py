#!/usr/bin/env python3
"""Reconstruct private UniFi variables from the two-resource adopted state."""

import argparse
import json
import math
import os
from pathlib import Path
import stat
import sys


PROVIDER = 'provider["registry.opentofu.org/ubiquiti-community/unifi"]'
NETWORK_STRINGS = (
    "name",
    "subnet",
    "purpose",
    "setting_preference",
    "domain_name",
    "firewall_zone_id",
    "ipv6_interface_type",
)
NETWORK_BOOLS = ("enabled", "multicast_dns", "internet_access")
WLAN_STRINGS = (
    "name",
    "network_id",
    "user_group_id",
    "security",
    "wpa_mode",
    "wpa_enc",
    "dtim_mode",
    "minrate_setting_preference",
    "pmf_mode",
    "ap_group_mode",
    "wlan_band",
)
WLAN_BOOLS = (
    "enabled",
    "hide_ssid",
    "is_guest",
    "multicast_enhance",
    "l2_isolation",
    "bss_transition",
    "fast_roaming_enabled",
    "wpa3_support",
    "wpa3_transition",
)


class RecoveryError(Exception):
    """An input or private output does not meet the recovery contract."""


def required(values: dict, key: str, kind: type):
    value = values.get(key)
    if type(value) is not kind:
        raise RecoveryError("required attribute has an invalid type")
    return value


def identifier(values: dict, key: str) -> str:
    value = required(values, key, str)
    if not value or value.isspace():
        raise RecoveryError("required identifier is empty")
    return value


def strings(values: dict, key: str, *, unordered: bool = False) -> list[str]:
    items = required(values, key, list)
    if any(type(item) is not str or not item or item.isspace() for item in items):
        raise RecoveryError("string collection contains an invalid item")
    if len(set(items)) != len(items):
        raise RecoveryError("string collection contains duplicate items")
    return sorted(items) if unordered else items


def reconstruct(state: dict) -> dict:
    if (
        type(state) is not dict
        or type(state.get("version")) is not int
        or state["version"] != 4
    ):
        raise RecoveryError("unsupported state format")
    serial = required(state, "serial", int)
    if serial < 0 or state.get("outputs") != {}:
        raise RecoveryError("unexpected state serial or outputs")
    resources = required(state, "resources", list)
    if len(resources) != 2:
        raise RecoveryError("expected exactly two managed resources")
    attributes = {}
    for resource in resources:
        if type(resource) is not dict:
            raise RecoveryError("invalid resource structure")
        address = (resource.get("type"), resource.get("name"))
        if address not in (("unifi_network", "default"), ("unifi_wlan", "existing")):
            raise RecoveryError("unexpected resource address")
        if address in attributes or resource.get("mode") != "managed":
            raise RecoveryError("duplicate or unmanaged resource")
        if "module" in resource or resource.get("provider") != PROVIDER:
            raise RecoveryError("unexpected resource scope or provider")
        instances = required(resource, "instances", list)
        if len(instances) != 1 or type(instances[0]) is not dict:
            raise RecoveryError("expected one resource instance")
        instance = instances[0]
        if any(key in instance for key in ("deposed", "index_key", "status")):
            raise RecoveryError("unexpected resource instance status or index")
        attributes[address] = required(instance, "attributes", dict)
    network = attributes[("unifi_network", "default")]
    wlan = attributes[("unifi_wlan", "existing")]
    for values in (network, wlan):
        if values.get("site") != "default":
            raise RecoveryError("unexpected controller site")
    for key in ("passphrase", "passphrase_wo"):
        if key not in wlan or wlan[key] is not None:
            raise RecoveryError("WLAN secret attribute must be known null")
    network_id = identifier(network, "id")
    wlan_id = identifier(wlan, "id")
    baseline = {key: required(network, key, str) for key in NETWORK_STRINGS}
    baseline.update({key: required(network, key, bool) for key in NETWORK_BOOLS})
    dhcp = required(network, "dhcp_server", dict)
    guard = required(network, "dhcp_guarding", dict)
    baseline.update(
        {
            "dhcp_enabled": required(dhcp, "enabled", bool),
            "guard_enabled": required(guard, "enabled", bool),
            "dhcp_start": required(dhcp, "start", str),
            "dhcp_stop": required(dhcp, "stop", str),
            "dhcp_lease": required(dhcp, "leasetime", str),
            "dhcp_conflict": required(dhcp, "conflict_checking", bool),
            "guard_servers": strings(guard, "servers"),
        }
    )
    wlan_baseline = {key: required(wlan, key, str) for key in WLAN_STRINGS}
    wlan_baseline.update({key: required(wlan, key, bool) for key in WLAN_BOOLS})
    for key in ("dtim_na", "dtim_ng"):
        value = wlan.get(key)
        if type(value) not in (int, float) or (
            type(value) is float and not math.isfinite(value)
        ):
            raise RecoveryError("required numeric attribute is invalid")
        wlan_baseline[key] = value
    for key in ("ap_group_ids", "wlan_bands"):
        wlan_baseline[key] = strings(wlan, key, unordered=True)
    for key in ("network_id", "user_group_id"):
        identifier(wlan, key)
    if wlan_baseline["network_id"] != network_id:
        raise RecoveryError("WLAN attachment does not match adopted Default")
    return {
        "network_id": network_id,
        "baseline": baseline,
        "wlan_id": wlan_id,
        "wlan_baseline": wlan_baseline,
    }


def write_private(output: Path, values: dict) -> None:
    output = output.absolute()
    if any(parent.is_symlink() for parent in output.parents):
        raise RecoveryError("private output path must not use symlinks")
    directory = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
            raise RecoveryError("output parent must be an owned private 0700 directory")
        descriptor = os.open(
            output.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(values, stream, indent=2, allow_nan=False)
            stream.write("\n")
    finally:
        os.close(directory)


def reject_constant(_value: str):
    raise RecoveryError("nonfinite JSON input is invalid")


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    values = {}
    for key, value in pairs:
        if key in values:
            raise RecoveryError("duplicate JSON object key is invalid")
        values[key] = value
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        state = json.load(
            sys.stdin, parse_constant=reject_constant, object_pairs_hook=unique_object
        )
        write_private(args.output, reconstruct(state))
    except (RecoveryError, OSError, ValueError, TypeError, KeyError):
        print(
            "recovery input rejected; no state or secret values are displayed",
            file=sys.stderr,
        )
        return 1
    print(f"private baseline written: {args.output.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
