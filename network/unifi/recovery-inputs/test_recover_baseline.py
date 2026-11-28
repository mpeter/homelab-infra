import copy
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("recover_baseline.py")
SPEC = importlib.util.spec_from_file_location("recover_baseline", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("recovery helper module could not be loaded")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture():
    network = {key: "example" for key in MODULE.NETWORK_STRINGS}
    network.update({key: False for key in MODULE.NETWORK_BOOLS})
    network.update(
        {
            "id": "network-example",
            "site": "default",
            "name": "Default",
            "dhcp_server": {
                "enabled": True,
                "start": "192.0.2.10",
                "stop": "192.0.2.20",
                "leasetime": "24h0m0s",
                "conflict_checking": False,
            },
            "dhcp_guarding": {"enabled": True, "servers": ["192.0.2.2", "192.0.2.1"]},
        }
    )
    wlan = {key: "example" for key in MODULE.WLAN_STRINGS}
    wlan.update({key: False for key in MODULE.WLAN_BOOLS})
    wlan.update(
        {
            "id": "wlan-example",
            "site": "default",
            "network_id": "network-example",
            "passphrase": None,
            "passphrase_wo": None,
            "dtim_na": 3,
            "dtim_ng": 1,
            "ap_group_ids": ["group-z", "group-a"],
            "wlan_bands": ["5g", "2g"],
        }
    )
    return {
        "version": 4,
        "serial": 3,
        "outputs": {},
        "resources": [
            {
                "mode": "managed",
                "type": "unifi_network",
                "name": "default",
                "provider": MODULE.PROVIDER,
                "instances": [{"attributes": network}],
            },
            {
                "mode": "managed",
                "type": "unifi_wlan",
                "name": "existing",
                "provider": MODULE.PROVIDER,
                "instances": [{"attributes": wlan}],
            },
        ],
    }


class ReconstructionTests(unittest.TestCase):
    def test_mapping_and_collection_order(self):
        result = MODULE.reconstruct(fixture())
        self.assertEqual(
            set(result), {"network_id", "baseline", "wlan_id", "wlan_baseline"}
        )
        self.assertEqual(result["baseline"]["dhcp_conflict"], False)
        self.assertEqual(
            result["baseline"]["guard_servers"], ["192.0.2.2", "192.0.2.1"]
        )
        self.assertEqual(
            result["wlan_baseline"]["ap_group_ids"], ["group-a", "group-z"]
        )
        self.assertEqual(result["wlan_baseline"]["wlan_bands"], ["2g", "5g"])
        self.assertNotIn("passphrase", result["wlan_baseline"])

    def test_rejects_structural_and_secret_changes(self):
        mutations = [
            lambda s: s.update(version=4.0),
            lambda s: s.update(serial=True),
            lambda s: s.update(serial=None),
            lambda s: s.update(outputs={"extra": {"value": "example"}}),
            lambda s: s["resources"].pop(),
            lambda s: s["resources"].append(copy.deepcopy(s["resources"][0])),
            lambda s: s["resources"].__setitem__(1, copy.deepcopy(s["resources"][0])),
            lambda s: s["resources"][1].update(name="other"),
            lambda s: s["resources"][1].update(type="other"),
            lambda s: s["resources"][1].update(mode="data"),
            lambda s: s["resources"][1].update(provider="other"),
            lambda s: s["resources"][1].update(module="module.other"),
            lambda s: s["resources"][1]["instances"].append({}),
            lambda s: s["resources"][1]["instances"][0].update(status="tainted"),
            lambda s: s["resources"][1]["instances"][0].update(deposed="example"),
            lambda s: s["resources"][1]["instances"][0].update(index_key=0),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                state = fixture()
                mutate(state)
                with self.assertRaises(MODULE.RecoveryError):
                    MODULE.reconstruct(state)
        for key in ("passphrase", "passphrase_wo"):
            for value in ("example-secret", {"unknown": True}, False):
                state = fixture()
                state["resources"][1]["instances"][0]["attributes"][key] = value
                with self.subTest(key=key, value_type=type(value).__name__):
                    with self.assertRaises(MODULE.RecoveryError):
                        MODULE.reconstruct(state)
            state = fixture()
            del state["resources"][1]["instances"][0]["attributes"][key]
            with self.assertRaises(MODULE.RecoveryError):
                MODULE.reconstruct(state)

    def test_required_fields_missing_or_wrong_type(self):
        for index in (0, 1):
            attributes = fixture()["resources"][index]["instances"][0]["attributes"]
            for key in attributes:
                state = fixture()
                del state["resources"][index]["instances"][0]["attributes"][key]
                with self.subTest(resource=index, key=key):
                    with self.assertRaises(MODULE.RecoveryError):
                        MODULE.reconstruct(state)
        for key, value in [
            ("enabled", "false"),
            ("dtim_na", True),
            ("dtim_ng", float("inf")),
            ("network_id", ""),
            ("network_id", "other-network"),
            ("wlan_bands", ["2g", None]),
            ("ap_group_ids", ["same", "same"]),
        ]:
            state = fixture()
            state["resources"][1]["instances"][0]["attributes"][key] = value
            with self.subTest(key=key):
                with self.assertRaises(MODULE.RecoveryError):
                    MODULE.reconstruct(state)


class OutputTests(unittest.TestCase):
    def test_exclusive_private_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "baseline.json"
            values = MODULE.reconstruct(fixture())
            MODULE.write_private(output, values)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            self.assertEqual(json.loads(output.read_text()), values)
            with self.assertRaises(FileExistsError):
                MODULE.write_private(output, {})
            self.assertEqual(json.loads(output.read_text()), values)

    def test_unsafe_parent_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            parent.chmod(0o755)
            with self.assertRaises(MODULE.RecoveryError):
                MODULE.write_private(parent / "baseline.json", {})
            parent.chmod(0o700)
            target = parent / "target.json"
            target.write_text("unchanged")
            link = parent / "link.json"
            link.symlink_to(target)
            with self.assertRaises(FileExistsError):
                MODULE.write_private(link, {})
            alias = parent / "alias"
            alias.symlink_to(parent, target_is_directory=True)
            with self.assertRaises(MODULE.RecoveryError):
                MODULE.write_private(alias / "new.json", {})
            self.assertEqual(target.read_text(), "unchanged")

    def test_cli_does_not_echo_private_values_and_survives_optimization(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "baseline.json"
            command = [sys.executable, str(SCRIPT), "--output", str(output)]
            result = subprocess.run(
                command, input=json.dumps(fixture()), text=True, capture_output=True
            )
            self.assertEqual(result.returncode, 0)
            self.assertNotIn("network-example", result.stdout + result.stderr)
            self.assertNotIn("wlan-example", result.stdout + result.stderr)
            state = fixture()
            state["resources"][1]["instances"][0]["attributes"]["passphrase"] = (
                "example-secret"
            )
            result = subprocess.run(
                command,
                input=json.dumps(state),
                text=True,
                capture_output=True,
                env=dict(os.environ, PYTHONOPTIMIZE="1"),
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("example-secret", result.stdout + result.stderr)
            result = subprocess.run(
                command, input="invalid JSON", text=True, capture_output=True
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("Traceback", result.stderr)
            duplicate = json.dumps(fixture()).replace(
                '"serial": 3', '"serial": 3, "serial": 4'
            )
            result = subprocess.run(
                command, input=duplicate, text=True, capture_output=True
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
