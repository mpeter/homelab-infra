"""Offline tests: synthetic child processes only; no LAN or dnsmasq launch."""

import contextlib
import copy
import ctypes
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import sys
import select
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "lan_transfer", Path(__file__).with_name("lan-transfer-host.py")
)
assert SPEC is not None and SPEC.loader is not None
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)
TOKEN = "a" * 32
NET = "net:[7]"
PHASE = h.PROFILES["qualification"]
SYNTHETIC = {member.name: member.content for member in PHASE.members}
HASHES = {member.name: member.sha256 for member in PHASE.members}
DIRECTORY_CHECK = h.directory


def directory_fixture(path, owner, mode):
    return DIRECTORY_CHECK(path, os.getuid() if owner == 0 else owner, mode)


def observation():
    return {
        "observed_at": "2026-10-09T12:00:00+00:00",
        "namespace": NET,
        "links": [{"ifname": "eth0", "flags": ["UP"]}],
        "addresses": [
            {
                "ifname": "eth0",
                "addr_info": [{"family": "inet", "local": h.SERVER, "prefixlen": 24}],
            }
        ],
        "routes4": [],
        "routes6": [],
        "route_to_client": [{"dst": PHASE.client, "dev": "eth0", "prefsrc": h.SERVER}],
        "phase_profile": h.phase_record(PHASE),
        "udp_sockets": "",
        "listeners": "",
        "nftables": {"nftables": []},
        "nobody": [65534, 65534],
        "dnsmasq": "/usr/bin/dnsmasq",
        "dnsmasq_sha256": "b" * 64,
        "dnsmasq_version": "Dnsmasq version 2.93\nCompile time options: IPv6 TFTP auth\n",
        "mounts": "1 2 0:1 / /run rw - tmpfs tmpfs rw\n",
        "run_space": [4096, 4096, 4096, 4096, 4096],
    }


def installed_table():
    name = h.table_name(TOKEN)

    def record(kind, **data):
        return {
            kind: {"family": "ip", "table": name, "handle": len(entries) + 1, **data}
        }

    def match(left, right):
        return {"match": {"op": "==", "left": left, "right": right}}

    destination = match({"payload": {"protocol": "ip", "field": "daddr"}}, h.SERVER)
    ports = match(
        {"payload": {"protocol": "udp", "field": "dport"}},
        {"set": [69, {"range": [51200, 51207]}]},
    )
    entries = [{"table": {"family": "ip", "name": name, "handle": 1}}]
    entries.append(record("counter", name="allowed", packets=0, bytes=0))
    entries.append(record("counter", name="denied", packets=0, bytes=0))
    entries.append(
        record(
            "chain", name="input", type="filter", hook="input", prio=0, policy="accept"
        )
    )
    entries.append(
        record(
            "rule",
            chain="input",
            expr=[
                match({"meta": {"key": "iifname"}}, "eth0"),
                destination,
                match({"payload": {"protocol": "ip", "field": "saddr"}}, PHASE.client),
                ports,
                {"counter": "allowed"},
                {"accept": None},
            ],
        )
    )
    entries.append(
        record(
            "rule",
            chain="input",
            expr=[destination, ports, {"counter": "denied"}, {"drop": None}],
        )
    )
    return {"nftables": entries}


class ProfileTests(unittest.TestCase):
    def test_table_immutable_and_only_canonical_profiles_admitted(self):
        with self.assertRaises(TypeError):
            h.PROFILES["extra"] = PHASE
        for phase in (
            None,
            "qualification",
            PHASE._replace(client="192.168.0.251"),
            PHASE._replace(),
        ):
            with (
                self.subTest(phase=phase),
                patch.object(h, "snapshot") as read,
                patch.object(h, "Journal") as journal,
                self.assertRaises(h.Rejected),
            ):
                h.supervise(phase, TOKEN, SYNTHETIC, 1)
            read.assert_not_called()
            journal.assert_not_called()
        with self.assertRaises(AttributeError):
            PHASE.client = "192.168.0.251"

    def test_exact_profile_members_and_sizes(self):
        self.assertEqual(
            [(m.name, m.size) for m in h.PROFILES["historical"].members],
            [("brocade-startup-2026-10-06.cfg", 1313)],
        )
        self.assertEqual(
            [(m.name, m.size) for m in h.PROFILES["rescue"].members],
            [("brocade-rescue-startup.cfg", 1363)],
        )
        for phase in h.PROFILES.values():
            self.assertIn(f"ip saddr {phase.client}", h.firewall_batch(phase, TOKEN))
            self.assertEqual(h.phase_record(phase)["phase"], phase.name)
        self.assertEqual(
            len({h.phase_record(p)["policy_sha256"] for p in h.PROFILES.values()}), 3
        )
        for phase in h.PROFILES.values():
            if phase is not PHASE:
                with self.assertRaises(h.Rejected):
                    h.validate_payloads(phase, SYNTHETIC)
        for data in (
            b"x" * 1024,
            SYNTHETIC["qualification-1024.bin"][:-1],
            SYNTHETIC["qualification-1024.bin"] + b"x",
        ):
            with self.assertRaises(h.Rejected):
                h.validate_payloads(
                    PHASE, {**SYNTHETIC, "qualification-1024.bin": data}
                )

    def test_profile_route_policy_and_connected_udp_conflicts(self):
        for phase in h.PROFILES.values():
            value = observation()
            value["phase_profile"] = h.phase_record(phase)
            value["route_to_client"][0]["dst"] = phase.client
            with patch.object(h, "namespace", return_value=NET):
                h.preflight(phase, value, TOKEN)
                value["route_to_client"][0]["dst"] = "192.168.0.1"
                with self.assertRaises(h.Rejected):
                    h.preflight(phase, value, TOKEN)
        for sockets, rejected in (
            ("ESTAB 0 0 192.168.0.250:51207 192.168.0.183:4444", True),
            ("UNCONN 0 0 *:69 *:*", True),
            ("ESTAB 0 0 192.168.0.250:40000 192.168.0.183:51207", False),
            ("broken", True),
        ):
            value = observation()
            value["udp_sockets"] = sockets
            with patch.object(h, "namespace", return_value=NET):
                if rejected:
                    with self.assertRaises(h.Rejected):
                        h.preflight(PHASE, value, TOKEN)
                else:
                    h.preflight(PHASE, value, TOKEN)
        with self.assertRaises(h.Rejected):
            h.table_structure(
                h.PROFILES["historical"], h.normalize(installed_table()), TOKEN
            )
        drift = observation()
        drift["udp_sockets"] = "ESTAB 0 0 *:40000 *:40001"
        self.assertNotEqual(
            h.network_signature(drift), h.network_signature(observation())
        )


class EntryTests(unittest.TestCase):
    def test_serve_closed_before_any_host_read_or_resource(self):
        with (
            patch.object(h, "snapshot") as read,
            patch.object(h, "supervise") as serve,
            contextlib.redirect_stderr(io.StringIO()) as output,
        ):
            self.assertEqual(h.main(["--serve"]), 2)
        read.assert_not_called()
        serve.assert_not_called()
        self.assertIn("integration", output.getvalue())

    def test_arbitrary_target_command_path_or_abbreviations_rejected(self):
        cases = [
            ["--check", "--host", "1.2.3.4"],
            ["--serve", "--admission", "/tmp/a"],
            ["--check", "--command", "sh"],
            ["--che"],
            ["--check", "--serve"],
            [],
        ]
        for args in cases:
            with (
                self.subTest(args=args),
                patch.object(h, "snapshot") as read,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(h.main(args), 2)
                read.assert_not_called()

    def test_check_only_reads_and_admits_nothing(self):
        with (
            patch.object(h.os, "geteuid", return_value=0),
            patch.object(h, "snapshot", return_value=observation()),
            patch.object(h, "namespace", return_value=NET),
            patch.object(h, "execute") as execute,
            patch.object(h, "Journal") as journal,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(h.main(["--check", "--phase", PHASE.name]), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["read_only_preflight_passed"])
        self.assertFalse(result["serving_admitted"])
        self.assertFalse(result["actual_LAN_acceptance"])
        self.assertEqual(
            result["host_observation_sha256"],
            h.digest(h.canonical(result["host_observation"])),
        )
        self.assertNotIn("links", result)
        execute.assert_not_called()
        journal.assert_not_called()

    def test_read_snapshot_has_only_fixed_read_commands(self):
        values = iter(
            [
                "[]",
                "[]",
                "[]",
                "[]",
                "[]",
                "",
                "",
                '{"nftables": []}',
                "Dnsmasq version 2.93 TFTP",
            ]
        )
        with (
            patch.object(h, "namespace", return_value=NET),
            patch.object(
                h.pwd, "getpwnam", return_value=Mock(pw_uid=65534, pw_gid=65534)
            ),
            patch.object(h.Path, "exists", return_value=True),
            patch.object(h.Path, "resolve", return_value=Path("/usr/bin/dnsmasq")),
            patch.object(h.Path, "read_bytes", return_value=b"binary"),
            patch.object(h.Path, "read_text", return_value="mounts"),
            patch.object(h.os, "statvfs", return_value=(1, 2, 3, 4, 5)),
            patch.object(
                h, "execute", side_effect=lambda argv: next(values)
            ) as command,
        ):
            h.snapshot(PHASE)
        calls = [call.args[0] for call in command.call_args_list]
        self.assertEqual(calls[-1], ["/usr/bin/dnsmasq", "--version"])
        self.assertTrue(
            all(
                "show" in argv
                or "get" in argv
                or "--version" in argv
                or argv[0] == "ss"
                or argv == ["nft", "-j", "list", "ruleset"]
                for argv in calls
            )
        )
        self.assertFalse(any("-f" in argv or "--test" in argv for argv in calls))

    def test_preflight_rejects_current_drift(self):
        changes = [
            lambda value: value.update(namespace="net:[99]"),
            lambda value: value.update(nobody=[0, 0]),
            lambda value: value["addresses"][0]["addr_info"][0].update(prefixlen=32),
            lambda value: value["route_to_client"][0].update(gateway="192.168.0.1"),
            lambda value: value.update(
                listeners="udp UNCONN 0 0 0.0.0.0:51205 0.0.0.0:*"
            ),
            lambda value: value.update(nftables=installed_table()),
            lambda value: value.update(mounts="1 2 0:1 / /run rw - ext4 x rw"),
            lambda value: value.update(dnsmasq_version="Dnsmasq version 2.93 no-TFTP"),
            lambda value: value.update(run_space=[1, 1, 1, 1, 1]),
        ]
        for change in changes:
            value = observation()
            change(value)
            with (
                self.subTest(value=value),
                patch.object(h, "namespace", return_value=NET),
                self.assertRaises(h.Rejected),
            ):
                h.preflight(PHASE, value, TOKEN)

    def test_fixed_argv_and_firewall_have_no_inherited_config(self):
        root = Path("/run/homelab-pikvm-transfer-" + TOKEN)
        argv = h.dnsmasq_argv(root, "/usr/bin/dnsmasq")
        for option in (
            "--conf-file=/dev/null",
            "--no-hosts",
            "--no-resolv",
            "--port=0",
            "--listen-address=192.168.0.250",
            "--enable-tftp=eth0",
            "--tftp-port-range=51200,51207",
            "--tftp-secure",
            "--user=nobody",
            "--group=nobody",
        ):
            self.assertIn(option, argv)
        batch = h.firewall_batch(PHASE, TOKEN)
        self.assertIn(
            'iifname "eth0" ip daddr 192.168.0.250 ip saddr 192.168.0.183', batch
        )
        self.assertNotIn("flush", batch)
        self.assertEqual(batch.count("create table"), 1)
        for token in ("a", "A" * 32, "a" * 31 + ";", "a" * 33):
            with self.assertRaises(h.Rejected):
                h.firewall_batch(PHASE, token)

    def test_normalization_excludes_only_identified_quantities(self):
        before = observation()
        after = copy.deepcopy(before)
        after["observed_at"] = "later"
        after["addresses"][0]["addr_info"][0]["valid_life_time"] = 2
        self.assertEqual(h.network_signature(before), h.network_signature(after))
        after["routes4"] = [{"dst": "default", "gateway": "192.168.0.1"}]
        self.assertNotEqual(h.network_signature(before), h.network_signature(after))
        self.assertEqual(
            h.normalize({"counter": {"packets": 2, "bytes": 5, "name": "x"}}),
            {"counter": {"name": "x"}},
        )
        self.assertEqual(
            h.normalize({"rule": {"expires": 5}}), {"rule": {"expires": 5}}
        )


class CustodyTests(unittest.TestCase):
    def test_canonical_payloads_cannot_be_substituted(self):
        with self.assertRaises(h.Rejected):
            h.validate_payloads(PHASE, {})
        with contextlib.nullcontext():
            h.validate_payloads(PHASE, SYNTHETIC)
            for payload in (
                {},
                {**SYNTHETIC, "manifest": b"x"},
                {**SYNTHETIC, next(iter(SYNTHETIC)): b"wrong"},
            ):
                with self.assertRaises(h.Rejected):
                    h.validate_payloads(PHASE, payload)

    def staged(self, temporary):
        staging = h.Staging(PHASE, TOKEN)
        staging.parent = Path(temporary) / "private"
        staging.path = staging.parent / "root"
        staging.acquire(SYNTHETIC)
        staging.handoff(Mock())
        return staging

    def test_exact_regular_0400_tree_and_cleanup_real_files(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.nullcontext(),
            patch.object(h, "NOBODY", os.getuid()),
            patch.object(h, "safe_parents"),
            patch.object(
                h,
                "directory",
                side_effect=lambda path, owner, mode: directory_fixture(
                    path, owner, mode
                ),
            ),
        ):
            staging = self.staged(temporary)
            try:
                self.assertEqual(
                    set(staging.path.iterdir()),
                    {staging.path / name for name in HASHES},
                )
                self.assertTrue(
                    all(
                        (staging.path / name).stat().st_mode & 0o777 == 0o400
                        for name in HASHES
                    )
                )
                staging.verify()
                staging.cleanup()
                self.assertFalse(staging.path.exists())
            finally:
                if staging.fd is not None:
                    os.close(staging.fd)
                if staging.parent_fd is not None:
                    os.close(staging.parent_fd)

    def test_extra_member_symlink_hardlink_mode_or_replacement_refuse_cleanup(self):
        for kind in ("extra", "symlink", "hardlink", "mode", "content", "replacement"):
            with (
                self.subTest(kind=kind),
                tempfile.TemporaryDirectory() as temporary,
                contextlib.nullcontext(),
                patch.object(h, "NOBODY", os.getuid()),
                patch.object(h, "safe_parents"),
                patch.object(
                    h,
                    "directory",
                    side_effect=lambda path, owner, mode: directory_fixture(
                        path, owner, mode
                    ),
                ),
            ):
                staging = self.staged(temporary)
                member = staging.path / next(iter(HASHES))
                try:
                    if kind == "extra":
                        (staging.path / "manifest").write_bytes(b"private")
                    elif kind == "symlink":
                        member.unlink()
                        member.symlink_to("/etc/passwd")
                    elif kind == "hardlink":
                        os.link(member, Path(temporary) / "alias")
                    elif kind == "mode":
                        member.chmod(0o600)
                    elif kind == "content":
                        member.chmod(0o600)
                        member.write_bytes(b"x" * 1024)
                        member.chmod(0o400)
                    else:
                        staging.path.rename(Path(temporary) / "original")
                        staging.path.mkdir(mode=0o700)
                    with self.assertRaises((h.Rejected, OSError)):
                        staging.cleanup()
                    self.assertTrue(staging.path.exists())
                finally:
                    assert staging.fd is not None
                    os.close(staging.fd)
                    if staging.parent_fd is not None:
                        os.close(staging.parent_fd)

    def test_private_reader_rejects_symlink_hardlink_and_public_mode(self):
        for kind in ("symlink", "hardlink", "mode"):
            with (
                self.subTest(kind=kind),
                tempfile.TemporaryDirectory() as temporary,
                patch.object(h, "safe_parents"),
                patch.object(h, "directory"),
            ):
                file = Path(temporary) / "input"
                file.write_bytes(b"secret")
                file.chmod(0o600)
                if kind == "symlink":
                    file.unlink()
                    file.symlink_to("/etc/passwd")
                elif kind == "hardlink":
                    os.link(file, Path(temporary) / "alias")
                else:
                    file.chmod(0o644)
                with self.assertRaises((h.Rejected, OSError)):
                    h.read_private(file)


class MountTests(unittest.TestCase):
    def test_mountinfo_keeps_identity_namespace_flags_and_decodes_paths(self):
        records = h.mount_records(
            "7 2 0:8 /private/root /run/served\\040tree ro,nosuid,nodev,noexec - tmpfs tmpfs rw\n"
        )
        self.assertEqual(records[0]["target"], "/run/served tree")
        self.assertEqual(records[0]["id"], 7)
        self.assertEqual(
            set(records[0]["options"]), {"ro", "nosuid", "nodev", "noexec"}
        )
        for malformed in ("garbage", "7 2 0:8 / /run rw - tmpfs tmpfs rw\n" * 2):
            with self.assertRaises(h.Rejected):
                h.mount_records(malformed)

    def exercise(self, fault=None):
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.ExitStack() as stack,
        ):
            stack.enter_context(contextlib.nullcontext())
            stack.enter_context(patch.object(h, "NOBODY", os.getuid()))
            stack.enter_context(patch.object(h, "safe_parents"))
            stack.enter_context(
                patch.object(h, "directory", side_effect=directory_fixture)
            )
            stack.enter_context(
                patch.object(h, "mount_namespace", return_value="mnt:[8]")
            )
            staging = h.Staging(PHASE, TOKEN)
            staging.parent = Path(temporary) / "private"
            staging.path = staging.parent / "root"
            staging.acquire(SYNTHETIC)
            mount = h.ReadOnlyMount(TOKEN, staging)
            mount.path = Path(temporary) / "serve"
            base = {
                "id": 1,
                "parent": 0,
                "device": "0:8",
                "root": "/",
                "target": temporary,
                "options": ["rw"],
                "optional": [],
                "type": "tmpfs",
                "source": "tmpfs",
                "super_options": ["rw"],
            }
            current = []
            operations = []
            original_lstat = Path.lstat

            def lstat(path):
                if path == mount.path and current:
                    return original_lstat(staging.path)
                return original_lstat(path)

            def command(argv, text=None):
                operations.append(argv)
                if argv[:2] == ["mount", "--bind"]:
                    self.assertFalse(staging.handed)
                    if fault == "bind":
                        raise h.Rejected("bind rejected")
                    current.append(
                        {
                            **base,
                            "id": 2,
                            "parent": 1,
                            "root": "/private/root",
                            "target": str(mount.path),
                        }
                    )
                elif argv[0] == "mount":
                    self.assertFalse(staging.handed)
                    if fault == "remount":
                        raise h.Rejected("remount rejected")
                    current[0]["options"] = ["ro", "nosuid", "nodev", "noexec"]
                    if fault == "flags":
                        current[0]["options"].remove("nodev")
                else:
                    if fault == "unmount":
                        raise h.Rejected("unmount rejected")
                    current.clear()
                return ""

            stack.enter_context(patch.object(h.Path, "lstat", lstat))
            stack.enter_context(
                patch.object(
                    mount,
                    "records",
                    side_effect=lambda: [base, *copy.deepcopy(current)],
                )
            )
            stack.enter_context(patch.object(h, "execute", side_effect=command))
            try:
                if fault in {"bind", "remount", "flags"}:
                    with self.assertRaises(h.Rejected):
                        mount.acquire()
                    self.assertFalse(staging.handed)
                    self.assertTrue(staging.path.exists())
                else:
                    mount.acquire()
                    self.assertTrue(staging.handed)
                    if fault == "drift":
                        current[0]["id"] = 999
                    if fault in {"drift", "unmount"}:
                        with self.assertRaises(h.Rejected):
                            mount.cleanup()
                        self.assertTrue(staging.path.exists())
                    else:
                        mount.cleanup()
                        staging.cleanup()
                        self.assertFalse(mount.path.exists())
                        self.assertFalse(staging.parent.exists())
                return operations
            finally:
                for fd in (mount.fd, staging.fd, staging.parent_fd):
                    if fd is not None:
                        os.close(fd)

    def test_bind_remount_verified_before_traversal_handoff_and_cleanup(self):
        calls = self.exercise()
        self.assertEqual(calls[1][2], "remount,bind,ro,nosuid,nodev,noexec")
        self.assertEqual(calls[2][0:2], ["umount", "--"])
        self.assertFalse(
            any(
                "--lazy" in call or "--force" in call or "-l" in call or "-f" in call
                for call in calls
            )
        )

    def test_partial_bind_remount_and_missing_flags_never_handoff(self):
        for fault in ("bind", "remount", "flags"):
            with self.subTest(fault=fault):
                self.exercise(fault)

    def test_drift_or_unmount_failure_keeps_owned_plaintext(self):
        for fault in ("drift", "unmount"):
            with self.subTest(fault=fault):
                calls = self.exercise(fault)
                if fault == "drift":
                    self.assertEqual(len(calls), 2)

    def test_namespace_drift_rejects_before_any_command(self):
        with (
            patch.object(h, "mount_namespace", side_effect=["mnt:[8]", "mnt:[9]"]),
            patch.object(h, "execute") as command,
        ):
            mount = h.ReadOnlyMount(TOKEN, Mock())
            with self.assertRaises(h.Rejected):
                mount.records()
        command.assert_not_called()

    def test_target_collision_never_adopts_or_remounts(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.object(h, "mount_namespace", return_value="mnt:[8]"),
            patch.object(h, "safe_parents"),
            patch.object(h, "execute") as command,
        ):
            staging = Mock()
            staging.fd = 1
            mount = h.ReadOnlyMount(TOKEN, staging)
            mount.path = Path(temporary)
            with (
                patch.object(mount, "records", return_value=[]),
                self.assertRaises(h.Rejected),
            ):
                mount.acquire()
            command.assert_not_called()


class ProcessTests(unittest.TestCase):
    def test_all_four_ids_and_groups_are_required(self):
        good = "Uid:\t65534 65534 65534 65534\nGid:\t65534 65534 65534 65534\nGroups:\t65534\n"
        h.verify_ids(good)
        h.verify_ids(good.replace("Groups:\t65534", "Groups:\t"))
        for bad in (
            good.replace("Uid:\t65534", "Uid:\t0", 1),
            good.replace("Gid:\t65534", "Gid:\t0", 1),
            good.replace("Groups:\t65534", "Groups:\t0"),
            good + "Uid: 65534\n",
            good.replace("Groups:\t65534", "Groups:\t-1"),
        ):
            with self.assertRaises(h.Rejected):
                h.verify_ids(bad)

    def test_fixed_listener_and_transfer_scope(self):
        h.verify_endpoints([(h.SERVER, 69)], True)
        h.verify_endpoints([(h.SERVER, 69), (h.SERVER, 51207)], False)
        for endpoints, initial in (
            ([("0.0.0.0", 69)], True),
            ([(h.SERVER, 51200)], False),
            ([(h.SERVER, 69), (h.SERVER, 51208)], False),
            ([(h.SERVER, 69), ("::", 69)], False),
        ):
            with self.assertRaises(h.Rejected):
                h.verify_endpoints(endpoints, initial)

    def test_pid_reuse_argv_namespace_or_parent_drift_never_signaled(self):
        owned = {
            "pid": 123,
            "starttime": 456,
            "argv": [b"dnsmasq"],
            "namespace": NET,
            "parent": 10,
            "exe": "/usr/bin/dnsmasq",
        }
        for field, value in (
            ("starttime", 999),
            ("argv", [b"other"]),
            ("namespace", "net:[9]"),
            ("parent", 11),
            ("exe", "/bin/sh"),
        ):
            daemon = h.Daemon(["/usr/bin/dnsmasq"], None, NET)
            daemon.process = Mock(pid=123)
            daemon.process.poll.return_value = None
            daemon.pidfd = 77
            daemon.owned = owned
            with (
                self.subTest(field=field),
                patch.object(
                    h, "process_identity", return_value={**owned, field: value}
                ),
                patch.object(h.signal, "pidfd_send_signal") as send,
                patch.object(h.os, "close"),
                self.assertRaises(h.Rejected),
            ):
                daemon.stop()
            send.assert_not_called()

    def test_term_then_kill_only_on_same_retained_pidfd(self):
        daemon = h.Daemon(["/usr/bin/dnsmasq"], None, NET)
        daemon.process = Mock(pid=123)
        daemon.process.poll.return_value = None
        daemon.process.wait.side_effect = [subprocess.TimeoutExpired("dnsmasq", 2), 0]
        daemon.pidfd = 77
        daemon.owned = {"pid": 123, "starttime": 456}
        with (
            patch.object(h, "process_identity", return_value=daemon.owned),
            patch.object(h.signal, "pidfd_send_signal") as send,
            patch.object(h.os, "close"),
            patch.object(h.Path, "read_text", return_value=""),
        ):
            daemon.stop()
        self.assertEqual(
            [call.args for call in send.call_args_list],
            [(77, signal.SIGTERM), (77, signal.SIGKILL)],
        )

    def test_escalation_stops_on_identity_drift(self):
        daemon = h.Daemon(["/usr/bin/dnsmasq"], None, NET)
        daemon.process = Mock(pid=123)
        daemon.process.poll.return_value = None
        daemon.process.wait.side_effect = subprocess.TimeoutExpired("dnsmasq", 2)
        daemon.pidfd = 77
        daemon.owned = {"starttime": 456}
        with (
            patch.object(
                h, "process_identity", side_effect=[daemon.owned, {"starttime": 999}]
            ),
            patch.object(h.signal, "pidfd_send_signal") as send,
            patch.object(h.os, "close"),
            patch.object(h.Path, "read_text", return_value=""),
            self.assertRaises(h.Rejected),
        ):
            daemon.stop()
        self.assertEqual(send.call_count, 1)


class GuardianTests(unittest.TestCase):
    def setUp(self):
        libc = ctypes.CDLL(None, use_errno=True)
        previous = ctypes.c_int()
        self.assertEqual(libc.prctl(37, ctypes.byref(previous), 0, 0, 0), 0)
        self.assertEqual(libc.prctl(36, 1, 0, 0, 0), 0)
        self.addCleanup(lambda: libc.prctl(36, previous.value, 0, 0, 0))
        self.log = open(os.devnull, "wb")
        self.addCleanup(self.log.close)
        self.children = []
        self.addCleanup(self.cleanup_children)

    def cleanup_children(self):
        for child in reversed(self.children):
            if child.pidfd is not None:
                try:
                    h.signal.pidfd_send_signal(child.pidfd, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            child.wire.close()
            try:
                child.reap_guard(6)
            finally:
                child.close()
            if child.pid:
                try:
                    os.waitpid(child.pid, 0)
                except ChildProcessError:
                    pass

    def child(self, source="import time; time.sleep(60)", seconds=120):
        child = h.GuardedChild(
            [str(Path(sys.executable).resolve()), "-c", source], self.log, seconds
        )
        self.children.append(child)
        child.launch()
        return child

    def exited(self, child, timeout=6):
        self.assertTrue(select.select([child.pidfd], [], [], timeout)[0])

    def test_normal_stop_reaps_owned_child_and_guardian(self):
        child = self.child()
        h.signal.pidfd_send_signal(child.pidfd, signal.SIGTERM)
        self.assertEqual(child.wait(3), -signal.SIGTERM)
        self.assertEqual(child.guard_status, 0)
        with self.assertRaises(ChildProcessError):
            os.waitpid(child.guard_pid, os.WNOHANG)

    def test_eof_stops_child_without_supervisor_death(self):
        child = self.child()
        child.wire.close()
        self.exited(child)
        child.reap_guard(3)
        self.assertEqual(child.guard_status, 0)

    def test_stopped_stubborn_child_is_killed_at_guardian_deadline(self):
        child = self.child(
            "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)",
            -6,
        )
        h.signal.pidfd_send_signal(child.pidfd, signal.SIGSTOP)
        self.exited(child, 5)
        self.assertEqual(child.wait(3), -signal.SIGKILL)

    def test_stubborn_child_escalates_on_lifeline_loss(self):
        child = self.child(
            "import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(60)"
        )
        time.sleep(0.1)
        child.wire.shutdown(h.socket.SHUT_WR)
        self.assertEqual(child.wait(5), -signal.SIGKILL)

    def test_unproven_reap_rejects_and_guardian_retains_ownership(self):
        real = os.waitpid
        parent = os.getpid()

        def waiting(pid, flags):
            if os.getpid() != parent:
                if flags == os.WNOHANG:
                    return (0, 0)
                time.sleep(1)
            return real(pid, flags)

        with patch.object(h.os, "waitpid", side_effect=waiting):
            child = self.child()
        child.wire.shutdown(h.socket.SHUT_WR)
        with self.assertRaises(h.Rejected):
            child.wait(5)
        child.verify_guard()
        self.assertFalse(child.evidence()["child_exit_proven"])
        self.assertEqual(child.evidence()["daemon_birth"]["parent"], child.guard_pid)
        child.reap_guard(3)

    def test_guardian_signal_error_retains_direct_child_until_reap(self):
        parent = os.getpid()
        real = h.signal.pidfd_send_signal

        def sending(fd, signum):
            if os.getpid() != parent:
                raise PermissionError("synthetic stop failure")
            return real(fd, signum)

        with patch.object(h.signal, "pidfd_send_signal", side_effect=sending):
            child = self.child()
        child.wire.shutdown(h.socket.SHUT_WR)
        with self.assertRaises(h.Rejected):
            child.wait(5)
        child.verify_guard()
        self.assertFalse(child.evidence()["child_exit_proven"])
        self.assertFalse(select.select([child.pidfd], [], [], 0)[0])

    def test_inherited_signal_handler_and_mask_are_reset(self):
        previous = signal.signal(signal.SIGTERM, h.interrupted)
        try:
            with h.acquiring():
                child = self.child()
        finally:
            signal.signal(signal.SIGTERM, previous)
        signal.pidfd_send_signal(child.pidfd, signal.SIGTERM)
        self.assertEqual(child.wait(3), -signal.SIGTERM)

    def test_guardian_loss_rejects_exit_proof(self):
        child = self.child()
        h.signal.pidfd_send_signal(child.guard_fd, signal.SIGKILL)
        self.assertTrue(select.select([child.guard_fd], [], [], 3)[0])
        with self.assertRaises(h.Rejected):
            child.poll()
        self.assertFalse(child.evidence()["child_exit_proven"])

    def test_daemon_integrates_guardian_verification_and_stop(self):
        argv = [
            str(Path(sys.executable).resolve()),
            "-c",
            "import time; time.sleep(60)",
        ]
        daemon = h.Daemon(argv, self.log, os.readlink("/proc/self/ns/net"), 1)
        with (
            patch.object(h, "verify_ids"),
            patch.object(h, "socket_endpoints", return_value=(set(), [(h.SERVER, 69)])),
        ):
            try:
                daemon.start()
                self.assertIsInstance(daemon.process, h.GuardedChild)
                self.assertEqual(daemon.owned["parent"], daemon.process.guard_pid)
                daemon.verify()
            finally:
                daemon.stop()
        self.assertEqual(daemon.process.guard_status, 0)

    def test_child_does_not_inherit_lifeline_or_journal_lock(self):
        with tempfile.TemporaryFile() as lock:
            marker = os.readlink(f"/proc/self/fd/{lock.fileno()}")
            source = (
                "import os,time; paths=[os.readlink('/proc/self/fd/'+n) for n in os.listdir('/proc/self/fd') if os.path.exists('/proc/self/fd/'+n)]; assert "
                + repr(marker)
                + " not in paths; assert not any(p.startswith('socket:') for p in paths); time.sleep(60)"
            )
            child = self.child(source)
            time.sleep(0.1)
            self.assertIsNone(child.poll())
            self.assertFalse(
                any(
                    os.readlink(entry).startswith("socket:")
                    for entry in Path(f"/proc/{child.pid}/fd").iterdir()
                )
            )

    def test_parent_handle_failure_before_birth_closes_inherited_wire(self):
        child = h.GuardedChild(["/unused"], self.log, 1)
        self.children.append(child)
        with patch.object(h.os, "pidfd_open", side_effect=OSError("synthetic")):
            with self.assertRaises(OSError):
                child.launch()
        self.assertEqual(child.pid, 0)

    def test_guard_handle_failure_before_start_never_births_child(self):
        child = h.GuardedChild(["/unused"], self.log, 1)
        self.children.append(child)
        real = os.pidfd_open
        calls = 0

        def opening(pid):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("synthetic")
            return real(pid)

        with patch.object(h.os, "pidfd_open", side_effect=opening):
            with self.assertRaises(OSError):
                child.launch()
        self.assertEqual(child.pid, 0)
        self.assertEqual(child.guard_status, 0)

    def test_exec_failure_is_reaped_and_reported(self):
        child = self.child("import time; time.sleep(0.1); raise SystemExit(73)")
        self.assertEqual(child.wait(3), 73)
        self.assertEqual(child.guard_status, 0)

    def test_birth_handle_failure_stops_direct_unreaped_child(self):
        child = h.GuardedChild(
            [str(Path(sys.executable).resolve()), "-c", "import time; time.sleep(60)"],
            self.log,
            1,
        )
        self.children.append(child)
        real = os.pidfd_open
        parent = os.getpid()

        def opening(pid):
            if os.getpid() != parent:
                raise OSError("synthetic birth handle failure")
            return real(pid)

        with patch.object(h.os, "pidfd_open", side_effect=opening):
            with self.assertRaises(h.Rejected):
                child.launch()
        self.assertEqual(child.guard_status, 0)

    def test_blocked_exec_does_not_block_guardian_deadline(self):
        child = h.GuardedChild(["/unused"], self.log, -6)
        self.children.append(child)
        with patch.object(
            h.os,
            "execve",
            side_effect=lambda *args: os.kill(os.getpid(), signal.SIGSTOP),
        ):
            child.launch()
        self.exited(child, 5)
        self.assertEqual(child.wait(3), -signal.SIGKILL)

    def test_guardian_enforces_log_bound_without_supervisor_loop(self):
        with tempfile.TemporaryFile() as log:
            child = h.GuardedChild(
                [
                    str(Path(sys.executable).resolve()),
                    "-c",
                    "import os,time; os.write(1,b'x'*8192); time.sleep(60)",
                ],
                log,
                120,
            )
            self.children.append(child)
            with patch.object(h, "MAX_FILE", 1024):
                child.launch()
            self.exited(child)
            self.assertEqual(child.wait(3), -signal.SIGTERM)

    def test_supervisor_loss_before_start_never_births_daemon(self):
        reader, writer = os.pipe()
        supervisor = os.fork()
        if supervisor == 0:
            try:
                os.close(reader)
                original = h.process_identity

                def pause(pid):
                    value = original(pid)
                    os.write(writer, str(pid).encode())
                    os.kill(os.getpid(), signal.SIGSTOP)
                    return value

                with patch.object(h, "process_identity", side_effect=pause):
                    child = h.GuardedChild(["/unused"], self.log, 120)
                    child.launch()
            finally:
                os._exit(1)
        os.close(writer)
        guard = None
        try:
            self.assertTrue(select.select([reader], [], [], 3)[0])
            guard = int(os.read(reader, 32))
            os.kill(supervisor, signal.SIGKILL)
            os.waitpid(supervisor, 0)
            supervisor = None
            self.assertEqual(os.waitpid(guard, 0)[1], 0)
            guard = None
        finally:
            os.close(reader)
            if supervisor is not None:
                os.kill(supervisor, signal.SIGKILL)
                os.waitpid(supervisor, 0)
            if guard is not None:
                os.waitpid(guard, 0)

    def test_delayed_guardian_cannot_renew_absolute_deadline(self):
        original_fork = os.fork
        supervisor = os.getpid()
        with tempfile.TemporaryFile() as log:

            def observed_fork():
                if os.getpid() != supervisor:
                    os.write(log.fileno(), b"unexpected daemon birth")
                pid = original_fork()
                if pid == 0 and os.getppid() == supervisor:
                    # Delay the child branch before it can compute or renew
                    # any deadline; the supervisor has already queued START.
                    time.sleep(1.2)
                return pid

            child = h.GuardedChild(["/unused"], log, -6)
            self.children.append(child)
            with patch.object(h.os, "fork", side_effect=observed_fork):
                with self.assertRaises(h.Rejected):
                    child.launch()
            self.assertEqual(child.pid, 0)
            log.seek(0)
            self.assertEqual(log.read(), b"")

    def test_queued_start_after_expiry_never_births_daemon(self):
        original = h.guardian_admitted
        supervisor = os.getpid()
        original_fork = os.fork
        with tempfile.TemporaryFile() as log:

            def delayed(parent_fd, deadline):
                if os.getpid() != supervisor:
                    time.sleep(1.2)
                original(parent_fd, deadline)

            def observed_fork():
                if os.getpid() != supervisor:
                    os.write(log.fileno(), b"unexpected daemon birth")
                return original_fork()

            child = h.GuardedChild(["/unused"], log, -6)
            self.children.append(child)
            with (
                patch.object(h, "guardian_admitted", side_effect=delayed),
                patch.object(h.os, "fork", side_effect=observed_fork),
            ):
                with self.assertRaises(h.Rejected):
                    child.launch()
            log.seek(0)
            self.assertEqual(log.read(), b"")

    def test_pre_handoff_supervisor_failure_reaps_registered_guardian(self):
        self.parent_loss(drop=False, startup_failure=True)

    def test_parent_loss_before_ready_reaps_owned_birth(self):
        self.parent_loss(drop=False, startup_loss=True)

    @unittest.skipUnless(
        os.geteuid() == 0, "real UID/GID drop requires root; pinned EE runs root"
    )
    def test_credential_drop_and_supervisor_sigkill_leave_decoy_alive(self):
        self.parent_loss(drop=True)

    def test_supervisor_sigkill_after_handoff(self):
        self.parent_loss(drop=False)

    def test_stopped_supervisor_cannot_extend_guardian_deadline(self):
        self.parent_loss(drop=False, stop=True)

    def parent_loss(self, drop, stop=False, startup_failure=False, startup_loss=False):
        # Become subreaper only for the synthetic descendants owned by this test.
        libc = ctypes.CDLL(None, use_errno=True)
        previous = ctypes.c_int()
        self.assertEqual(libc.prctl(37, ctypes.byref(previous), 0, 0, 0), 0)
        self.assertEqual(libc.prctl(36, 1, 0, 0, 0), 0)
        self.addCleanup(lambda: libc.prctl(36, previous.value, 0, 0, 0))
        reader, writer = os.pipe()
        supervisor = os.fork()
        if supervisor == 0:
            try:
                os.close(reader)
                code = "import time; time.sleep(60)"
                if drop:
                    code = "import os,time; os.setgroups([]); os.setresgid(65534,65534,65534); os.setresuid(65534,65534,65534); time.sleep(60)"
                child = h.GuardedChild(
                    [str(Path(sys.executable).resolve()), "-c", code],
                    self.log,
                    -6 if stop else 120,
                )
                original_fork = os.fork
                owner = os.getpid()

                def registered_fork():
                    pid = original_fork()
                    if os.getpid() == owner and pid:
                        os.write(writer, (str(pid) + "\n").encode())
                    return pid

                def fail_before_handoff(pid):
                    os._exit(71)

                admission = h.guardian_admitted
                admissions = 0

                def lose_before_ready(parent_fd, deadline):
                    nonlocal admissions
                    admissions += 1
                    if admissions == 2:
                        os.kill(owner, signal.SIGKILL)
                        if not select.select([parent_fd], [], [], 3)[0]:
                            os._exit(72)
                    admission(parent_fd, deadline)

                with contextlib.ExitStack() as patches:
                    patches.enter_context(
                        patch.object(h.os, "fork", side_effect=registered_fork)
                    )
                    if startup_loss:
                        patches.enter_context(
                            patch.object(
                                h, "guardian_admitted", side_effect=lose_before_ready
                            )
                        )
                    if startup_failure:
                        patches.enter_context(
                            patch.object(
                                h, "process_identity", side_effect=fail_before_handoff
                            )
                        )
                    child.launch()
                os.write(writer, (str(child.pid) + "\n").encode())
                time.sleep(60)
            finally:
                os._exit(1)
        os.close(writer)
        daemon_fd = None
        guardian_pid = None
        decoy = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            buffered = b""

            def registered_pid():
                nonlocal buffered
                deadline = time.monotonic() + 3
                while b"\n" not in buffered:
                    remaining = deadline - time.monotonic()
                    self.assertGreater(remaining, 0)
                    self.assertTrue(select.select([reader], [], [], remaining)[0])
                    data = os.read(reader, 128)
                    if not data:
                        raise EOFError("synthetic supervisor exited before handoff")
                    buffered += data
                line, buffered = buffered.split(b"\n", 1)
                return int(line)

            guardian_pid = registered_pid()
            if startup_failure or startup_loss:
                with self.assertRaises(EOFError):
                    registered_pid()
                self.assertEqual(
                    os.waitpid(supervisor, 0)[1],
                    signal.SIGKILL if startup_loss else 71 << 8,
                )
                supervisor = None
                self.assertEqual(os.waitpid(guardian_pid, 0)[1], 0)
                guardian_pid = None
                self.assertIsNone(decoy.poll())
                return
            daemon_pid = registered_pid()
            daemon_fd = os.pidfd_open(daemon_pid)
            if drop:
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    try:
                        h.verify_ids(Path(f"/proc/{daemon_pid}/status").read_text())
                        break
                    except h.Rejected:
                        time.sleep(0.02)
                else:
                    self.fail("synthetic daemon did not drop credentials")
            if stop:
                os.kill(supervisor, signal.SIGSTOP)
                self.assertTrue(select.select([daemon_fd], [], [], 6)[0])
            os.kill(supervisor, signal.SIGKILL)
            os.waitpid(supervisor, 0)
            supervisor = None
            self.assertTrue(select.select([daemon_fd], [], [], 6)[0])
            self.assertEqual(os.waitpid(guardian_pid, 0)[1], 0)
            guardian_pid = None
            self.assertIsNone(decoy.poll())
        finally:
            os.close(reader)
            decoy.kill()
            decoy.wait()
            if supervisor is not None:
                os.kill(supervisor, signal.SIGKILL)
                os.waitpid(supervisor, 0)
            if daemon_fd is not None:
                try:
                    signal.pidfd_send_signal(daemon_fd, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.close(daemon_fd)
            if guardian_pid is not None:
                os.waitpid(guardian_pid, 0)


class FirewallTests(unittest.TestCase):
    def test_complete_policy_readback_and_counter_normalization(self):
        value = installed_table()
        h.table_structure(PHASE, h.normalize(value), TOKEN)
        drift = copy.deepcopy(value)
        drift["nftables"][-1]["rule"]["expr"][-1] = {"accept": None}
        with self.assertRaises(h.Rejected):
            h.table_structure(PHASE, h.normalize(drift), TOKEN)

    def test_collision_precedes_any_firewall_mutation(self):
        firewall = h.Firewall(PHASE, TOKEN, NET)
        with (
            patch.object(
                h, "execute", return_value=json.dumps(installed_table())
            ) as command,
            self.assertRaises(h.Rejected),
        ):
            firewall.install()
        self.assertEqual(command.call_count, 1)
        self.assertFalse(firewall.attempted)

    def test_install_checks_syntax_and_absence_then_readback(self):
        firewall = h.Firewall(PHASE, TOKEN, NET)
        replies = [
            '{"nftables": []}',
            "",
            '{"nftables": []}',
            "",
            json.dumps(installed_table()),
        ]
        with patch.object(h, "execute", side_effect=replies) as command:
            firewall.install()
        self.assertEqual(
            [call.args[0] for call in command.call_args_list][1],
            ["nft", "-c", "-f", "-"],
        )
        self.assertIsNotNone(firewall.owned)

    def test_changed_table_handle_policy_or_namespace_refuses_delete(self):
        for kind in ("handle", "policy", "namespace"):
            firewall = h.Firewall(PHASE, TOKEN, NET)
            firewall.attempted = True
            firewall.owned = h.normalize(installed_table())
            observed = copy.deepcopy(firewall.owned)
            if kind == "handle":
                observed["nftables"][0]["table"]["handle"] = 999
            elif kind == "policy":
                observed["nftables"][-1]["rule"]["expr"][-1] = {"accept": None}
            with (
                self.subTest(kind=kind),
                patch.object(
                    h,
                    "namespace",
                    return_value="net:[9]" if kind == "namespace" else NET,
                ),
                patch.object(firewall, "observe", return_value=observed),
                patch.object(h, "execute") as command,
                self.assertRaises(h.Rejected),
            ):
                firewall.cleanup()
            command.assert_not_called()

    def test_failed_readback_has_no_permission_to_delete(self):
        firewall = h.Firewall(PHASE, TOKEN, NET)
        firewall.attempted = True
        with (
            patch.object(h, "namespace", return_value=NET),
            patch.object(h, "execute") as command,
            self.assertRaises(h.Rejected),
        ):
            firewall.cleanup()
        command.assert_not_called()


class JournalTests(unittest.TestCase):
    def setup_paths(self, temporary, stack):
        parent = Path(temporary)
        stack.enter_context(patch.object(h, "LOCK", parent / "lock"))
        stack.enter_context(patch.object(h, "PENDING", parent / "pending.json"))
        stack.enter_context(patch.object(h, "RECEIPTS", parent / "receipts"))
        stack.enter_context(patch.object(h, "safe_parents"))
        stack.enter_context(
            patch.object(h, "directory", side_effect=lambda path, *args: path.lstat())
        )
        original = os.fstat

        def root_stat(fd):
            fields = list(original(fd))
            fields[4] = fields[5] = 0
            return os.stat_result(fields)

        stack.enter_context(patch.object(h.os, "fstat", side_effect=root_stat))

    def test_real_flock_collision_and_pending_block(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.ExitStack() as stack,
        ):
            self.setup_paths(temporary, stack)
            first = h.Journal(PHASE, TOKEN)
            second = h.Journal(PHASE, "b" * 32)
            try:
                first.acquire()
                with self.assertRaises(h.Rejected):
                    second.acquire()
                second.close()
                first.close()
                with self.assertRaises(h.Rejected):
                    second.acquire()
                self.assertTrue(h.PENDING.exists())
            finally:
                first.close()
                second.close()

    def test_pending_content_or_inode_replacement_never_deleted(self):
        for kind in ("content", "inode"):
            with (
                self.subTest(kind=kind),
                tempfile.TemporaryDirectory() as temporary,
                contextlib.ExitStack() as stack,
            ):
                self.setup_paths(temporary, stack)
                journal = h.Journal(PHASE, TOKEN)
                try:
                    journal.acquire()
                    if kind == "inode":
                        h.PENDING.rename(Path(temporary) / "original")
                    h.PENDING.write_bytes(b"different owner record")
                    h.PENDING.chmod(0o600)
                    with self.assertRaises(h.Rejected):
                        journal.finish()
                    self.assertTrue(h.PENDING.exists())
                finally:
                    journal.close()

    def test_private_receipts_and_success_remove_only_pending(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.ExitStack() as stack,
        ):
            self.setup_paths(temporary, stack)
            journal = h.Journal(PHASE, TOKEN)
            try:
                journal.acquire()
                journal.event("cleanup", {"daemon": "verified"})
                journal.finish()
                self.assertFalse(h.PENDING.exists())
                self.assertTrue(h.LOCK.exists())
                self.assertTrue(
                    all(
                        path.stat().st_mode & 0o777 == 0o600
                        for path in journal.runtime.iterdir()
                    )
                )
            finally:
                journal.close()


class LifecycleTests(unittest.TestCase):
    def run_lifecycle(self, fault=None):
        events = []
        with (
            tempfile.TemporaryDirectory() as temporary,
            contextlib.ExitStack() as stack,
        ):
            fd = os.open(temporary, os.O_RDONLY | os.O_DIRECTORY)
            journal = Mock(runtime=Path(temporary), pending_identity=(1, 2))
            journal.event.side_effect = lambda stage, value: events.append(stage)
            journal.finish.side_effect = lambda: events.append("pending-removed")
            journal.close.side_effect = lambda: events.append("lock-closed")
            staging = Mock(
                parent_fd=None,
                path=Path("/run/homelab-pikvm-transfer-" + TOKEN),
                fd=fd,
                members={},
            )
            staging.cleanup.side_effect = lambda: events.append("staging-cleaned")
            mount = Mock(
                path=Path("/run/homelab-pikvm-transfer-" + TOKEN + "-serve"),
                namespace="mnt:[8]",
                fd=None,
                attempted=True,
                owned={},
            )
            mount.cleanup.side_effect = lambda: events.append("mount-cleaned")
            firewall = Mock(
                table=h.table_name(TOKEN), namespace=NET, attempted=True, owned={}
            )
            firewall.cleanup.side_effect = lambda: events.append("firewall-cleaned")
            daemon = Mock(owned={"pid": 123}, inodes={"12"})
            daemon.stop.side_effect = lambda: events.append("daemon-stopped")
            if fault == "start":
                daemon.start.side_effect = h.Rejected("partial startup")
            elif fault == "signal":
                daemon.verify.side_effect = InterruptedError("controller lost")
            elif fault == "stop":
                daemon.stop.side_effect = h.Rejected("uncertain daemon")
            elif fault == "mount":
                mount.cleanup.side_effect = h.Rejected("mount drift")
            elif fault == "firewall":
                firewall.cleanup.side_effect = h.Rejected("table drift")
            before = observation()
            after = copy.deepcopy(before)
            if fault == "host":
                after["routes4"] = [{"dst": "default"}]
            for target, value in (
                ("Journal", journal),
                ("Staging", staging),
                ("ReadOnlyMount", mount),
                ("Firewall", firewall),
                ("Daemon", daemon),
            ):
                stack.enter_context(patch.object(h, target, return_value=value))
            stack.enter_context(
                patch.object(h, "snapshot", side_effect=[before, before, after])
            )
            stack.enter_context(patch.object(h, "preflight"))
            stack.enter_context(patch.object(h, "validate_payloads"))
            stack.enter_context(patch.object(h, "parent_death"))
            stack.enter_context(patch.object(h.os, "geteuid", return_value=0))
            stack.enter_context(patch.object(h, "execute", return_value=""))
            stack.enter_context(patch.object(h.time, "sleep"))
            stack.enter_context(
                patch.object(h.time, "monotonic", side_effect=[0, 0, 2])
            )
            if fault:
                with self.assertRaises(h.Rejected):
                    h.supervise(PHASE, TOKEN, SYNTHETIC, 1)
            else:
                result = h.supervise(PHASE, TOKEN, SYNTHETIC, 1)
                self.assertFalse(result["actual_LAN_acceptance"])
            return events

    def test_bounded_deadline_cleans_process_before_filter_before_files(self):
        events = self.run_lifecycle()
        self.assertLess(
            events.index("daemon-stopped"), events.index("firewall-cleaned")
        )
        self.assertLess(events.index("firewall-cleaned"), events.index("mount-cleaned"))
        self.assertLess(events.index("mount-cleaned"), events.index("staging-cleaned"))
        self.assertLess(events.index("result"), events.index("pending-removed"))
        self.assertIn("lock-closed", events)

    def test_partial_start_and_interruption_cleanup_but_keep_pending(self):
        for fault in ("start", "signal"):
            events = self.run_lifecycle(fault)
            self.assertIn("daemon-stopped", events)
            self.assertIn("firewall-cleaned", events)
            self.assertIn("staging-cleaned", events)
            self.assertNotIn("pending-removed", events)

    def test_uncertain_daemon_retains_firewall_and_plaintext_for_ownership_review(self):
        events = self.run_lifecycle("stop")
        self.assertNotIn("firewall-cleaned", events)
        self.assertNotIn("staging-cleaned", events)
        self.assertNotIn("pending-removed", events)

    def test_firewall_or_after_state_failure_keeps_pending(self):
        for fault in ("firewall", "host", "mount"):
            events = self.run_lifecycle(fault)
            self.assertNotIn("pending-removed", events)
            if fault == "mount":
                self.assertNotIn("staging-cleaned", events)

    def test_invalid_source_payload_or_duration_never_acquires_lock(self):
        for duration in (0, 121, True):
            with (
                patch.object(h.os, "geteuid", return_value=0),
                patch.object(h, "Journal") as journal,
                self.assertRaises(h.Rejected),
            ):
                h.supervise(PHASE, TOKEN, SYNTHETIC, duration)
            journal.assert_not_called()
        with (
            patch.object(h.os, "geteuid", return_value=0),
            patch.object(h, "Journal") as journal,
            self.assertRaises(h.Rejected),
        ):
            h.supervise(PHASE, TOKEN, {}, 1)
        journal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
