"""Production R8 parent binds fixed inputs to the current held-proof adapter."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import r8_guest_acceptance as acceptance
import r8_guest_parent as parent_module
import r8_guest_producer as guest_producer
from test_r8_guest_acceptance import host_sample


@pytest.fixture
def parent(monkeypatch: pytest.MonkeyPatch):
    instance = parent_module.R8GuestParent(
        Path("/private/pin"),
        Path("/private/runtime"),
        ("baseline",),
        lambda: "audit-secret",
        lambda: "pve-secret",
    )
    sample = host_sample(1_800_000_000)
    vm = {
        "active": "nic5",
        "interfaces_sha256": sample["interfaces_sha256"],
        "vm100_sha256": parent_module.VM100_SHA256,
        "vm100_status": "status: running",
        "vm100_bridge": "vmbr0",
        "vm100_mac": parent_module.FEDORA_MAC,
        "usb_up": True,
        "usb_default": True,
    }
    monkeypatch.setattr(instance, "_sources", lambda deadline: {"parent": "a" * 64})
    monkeypatch.setattr(instance, "_host", lambda deadline: sample)
    monkeypatch.setattr(instance, "_vm", lambda deadline: vm)
    return instance


def test_prepare_binds_current_baseline_and_fixed_policy(parent):
    producer, policy = parent.prepare()

    assert isinstance(producer, guest_producer.Producer)
    assert policy["sources"] == {"parent": "a" * 64}
    assert policy["host_helper_sha256"] == parent_module.HOST_SOURCE_SHA256
    assert policy["host_baseline_sha256"] == acceptance.digest(
        parent_module.host.validate(parent._host(0))
    )
    assert policy["fedora_vm_config_sha256"] == parent_module.VM100_SHA256
    assert policy["pve_leaf_sha256"] == parent_module.PVE_LEAF_SHA256
    assert policy["nas_leaf_sha256"] == parent_module.NAS_LEAF_SHA256
    assert policy["max_clock_uncertainty_seconds"] == 2
    assert policy["switch_facts"] == {
        "mac": parent_module.FEDORA_MAC,
        "port": "1/2/6",
        "vlan": 1,
        "forwarding": True,
    }


def test_prepare_rejects_changed_fedora_vm(parent, monkeypatch):
    vm = parent._vm(0) | {"vm100_mac": "02:00:00:00:00:01"}
    monkeypatch.setattr(parent, "_vm", lambda deadline: vm)

    with pytest.raises(parent_module.Rejected, match="preflight differs"):
        parent.prepare()


def test_remote_host_payload_accepts_its_pinned_transformed_source():
    script = parent_module._remote_parent_script().replace(
        b"sample=module.collect()\n",
        b"print(module.SOURCE_SHA256)\nraise SystemExit\n",
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-"],
        input=script,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout.decode().strip() == parent_module.HOST_SOURCE_SHA256


def test_host_and_vm_share_one_pinned_remote_sample(monkeypatch):
    instance = parent_module.R8GuestParent(
        Path("/private/pin"),
        Path("/private/runtime"),
        ("baseline",),
        lambda: "audit-secret",
        lambda: "pve-secret",
    )
    sample = host_sample(1_800_000_000)
    nic1 = next(item for item in sample["addresses"] if item["ifname"] == "nic1")
    nic1["addr_info"][0]["local"] = parent_module.PVE_ADDRESS
    sample["routes"] = [
        {
            "dst": "default",
            "gateway": parent_module.PVE_GATEWAY_IPV4,
            "dev": "nic1",
        }
    ]
    raw_vm = {
        "vm100_sha256": parent_module.VM100_SHA256,
        "vm100_status": "status: running",
        "net0": f"virtio={parent_module.FEDORA_MAC},bridge=vmbr0",
    }
    calls = []

    def collect(script, deadline, credential):
        calls.append(script)
        return json.dumps({"host": sample, "vm": raw_vm}).encode()

    monkeypatch.setattr(parent_module, "_pve_script", collect)

    observed_host = instance._host(1_800_000_000)
    observed_vm = instance._vm(1_800_000_000)

    assert len(calls) == 1
    assert observed_host["sampled_at"] == sample["sampled_at"]
    assert observed_vm["interfaces_sha256"] == observed_host["interfaces_sha256"]
    assert observed_vm["usb_default"] is True
    with pytest.raises(parent_module.Rejected, match="paired PVE host sample"):
        instance._vm(1_800_000_000)


def test_failed_host_sample_clears_pending_vm(monkeypatch):
    instance = parent_module.R8GuestParent(
        Path("/private/pin"),
        Path("/private/runtime"),
        ("baseline",),
        lambda: "audit-secret",
        lambda: "pve-secret",
    )
    sample = host_sample(1_800_000_000)
    raw_vm = {
        "vm100_sha256": parent_module.VM100_SHA256,
        "vm100_status": "status: running",
        "net0": f"virtio={parent_module.FEDORA_MAC},bridge=vmbr0",
    }
    monkeypatch.setattr(
        parent_module,
        "_pve_script",
        lambda script, deadline, credential: json.dumps(
            {"host": sample, "vm": raw_vm}
        ).encode(),
    )
    instance._host(1_800_000_000)
    monkeypatch.setattr(
        parent_module,
        "_pve_script",
        lambda script, deadline, credential: (_ for _ in ()).throw(TimeoutError()),
    )

    with pytest.raises(TimeoutError):
        instance._host(1_800_000_000)
    with pytest.raises(parent_module.Rejected, match="paired PVE host sample"):
        instance._vm(1_800_000_000)


def test_vm_accepts_current_pve_usb_gateway(parent, monkeypatch):
    sample = host_sample(1_800_000_000)
    nic1 = next(item for item in sample["addresses"] if item["ifname"] == "nic1")
    nic1["addr_info"][0]["local"] = "10.72.10.10"
    sample["routes"] = [
        {"dst": "default", "gateway": parent_module.PVE_GATEWAY_IPV4, "dev": "nic1"}
    ]
    vm = {
        "vm100_sha256": parent_module.VM100_SHA256,
        "vm100_status": "status: running",
        "net0": f"virtio={parent_module.FEDORA_MAC},bridge=vmbr0",
    }
    monkeypatch.setattr(
        parent_module,
        "_pve_script",
        lambda script, deadline, credential: json.dumps(
            {"host": sample, "vm": vm}
        ).encode(),
    )

    parent._host(1_800_000_000)
    assert parent._vm(1_800_000_000)["usb_default"] is True
