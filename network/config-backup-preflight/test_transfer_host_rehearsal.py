"""Offline safety and wire-protocol tests; never start a service or namespace."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

SPEC = importlib.util.spec_from_file_location(
    "rehearsal", Path(__file__).with_name("transfer_host_rehearsal.py")
)
assert SPEC is not None and SPEC.loader is not None
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)


def data(block, payload, port=51200):
    return struct.pack("!HH", 3, block) + payload, (r.SERVER, port)


class Wire:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.sent = []
        self.bound = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def bind(self, address):
        self.bound = address

    def settimeout(self, timeout):
        assert 0 < timeout <= 3

    def sendto(self, payload, address):
        self.sent.append((payload, address))

    def recvfrom(self, size):
        assert size == 517
        value = next(self.responses)
        if isinstance(value, Exception):
            raise value
        return value


class IsolationTests(unittest.TestCase):
    def guard(self, **changes):
        values = dict(
            current="net:[3]",
            origin="net:[2]",
            initial="net:[1]",
            links=[{"ifname": "lo", "flags": ["LOOPBACK"]}],
            routes4=[],
            routes6=[],
            rules={"nftables": [{"metainfo": {}}]},
        )
        values.update(changes)
        r.validate_isolation(**values)

    def test_fresh_namespace(self):
        self.guard()

    def test_refuses_origin_and_initial(self):
        for identity in ("net:[1]", "net:[2]"):
            with self.subTest(identity=identity), self.assertRaises(r.Rejected):
                self.guard(current=identity)

    def test_refuses_links_routes_and_rules(self):
        cases = [
            dict(links=[{"ifname": "eth0", "flags": []}]),
            dict(links=[{"ifname": "lo", "flags": ["UP"]}]),
            dict(links=[None]),
            dict(links=[{"ifname": "lo"}]),
            dict(routes4=[{"dst": "default"}]),
            dict(routes6=[{"dst": "::/0"}]),
            dict(rules={"nftables": [{"table": {"name": "existing"}}]}),
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(r.Rejected):
                self.guard(**case)

    def test_guard_precedes_all_mutations(self):
        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r, "parent_death_signal"),
            patch.object(r, "install_handlers"),
            patch.object(r, "child_guard", side_effect=r.Rejected("unsafe")),
            patch.object(r, "command") as command,
            patch.object(r, "write_public") as write,
            patch.object(r.subprocess, "Popen") as popen,
        ):
            with self.assertRaises(r.Rejected):
                r.child(5, 6, 7, r.SOURCE_SHA256)
            command.assert_not_called()
            write.assert_not_called()
            popen.assert_not_called()

    def test_normalization_preserves_policy_and_order(self):
        original = {
            "nftables": [
                {
                    "rule": {
                        "expr": [
                            {"counter": {"packets": 9, "bytes": 12}},
                            {"accept": None},
                        ],
                        "expires": 40,
                    }
                }
            ]
        }
        normalized = r.normalize(original)
        self.assertEqual(normalized["nftables"][0]["rule"]["expires"], 40)
        self.assertEqual(
            normalized["nftables"][0]["rule"]["expr"],
            [{"counter": {}}, {"accept": None}],
        )
        self.assertEqual(
            r.normalize([{"expires": 4, "dst": "default"}], context="route"),
            [{"dst": "default"}],
        )
        self.assertEqual(
            r.normalize({"addr_info": [{"valid_life_time": 4, "local": "x"}]}),
            {"addr_info": [{"local": "x"}]},
        )
        self.assertEqual(r.normalize({"valid_life_time": 4}), {"valid_life_time": 4})

    def test_listener_queues_only_are_excluded(self):
        a = 'udp UNCONN 0 0 127.0.0.1:69 0.0.0.0:* users:(("dnsmasq",pid=5,fd=4))'
        self.assertEqual(r.listeners(a), r.listeners(a.replace("0 0", "3 4", 1)))
        self.assertNotEqual(
            r.listeners(a), r.listeners(a.replace("127.0.0.1", "0.0.0.0", 1))
        )
        self.assertNotEqual(r.listeners(a), r.listeners(a.replace("pid=5", "pid=6")))

    def test_dnsmasq_fixed_flags_and_privilege_drop(self):
        flags = r.dnsmasq_argv(Path("/tmp/public/root"))
        self.assertIn("--keep-in-foreground", flags)
        self.assertNotIn("--no-daemon", flags)
        for flag in (
            "--conf-file=/dev/null",
            "--port=0",
            "--no-hosts",
            "--no-resolv",
            "--listen-address=127.0.0.1",
            "--enable-tftp=lo",
            "--tftp-secure",
            "--user=nobody",
            "--group=nobody",
            "--pid-file=",
            "--tftp-port-range=51200,51207",
        ):
            self.assertIn(flag, flags)
        status = "Uid:\t65534 65534 65534 65534\nGid:\t65534 65534 65534 65534\nGroups:\t65534\n"
        self.assertEqual(r.daemon_identity(status)["Uid"], [65534] * 4)
        for invalid in (
            status.replace("65534", "0", 1),
            status.replace("Groups:\t65534", "Groups:\t0"),
        ):
            with self.assertRaises(r.Rejected):
                r.daemon_identity(invalid)


class DaemonIdentityTests(unittest.TestCase):
    def test_empty_groups_does_not_consume_following_proc_field(self):
        status = "Uid:\t65534\t65534\t65534\t65534\nGid:\t65534\t65534\t65534\t65534\nGroups:\t\nNStgid:\t123\n"
        identity = r.daemon_identity(status)
        self.assertEqual(identity["Groups"], [])
        self.assertEqual(identity["Uid"], [65534] * 4)
        self.assertEqual(identity["Gid"], [65534] * 4)
        for invalid in (
            status.replace("Groups:\t", "Groups:\tnot-numeric"),
            status.replace("Uid:\t65534", "Uid:\t"),
            status.replace("Groups:\t\n", "Groups:\t0\n"),
        ):
            with self.subTest(status=invalid), self.assertRaises(r.Rejected):
                r.daemon_identity(invalid)


class TFTPTests(unittest.TestCase):
    def transfer(self, responses):
        wire = Wire(responses)
        with patch.object(r.socket, "socket", return_value=wire):
            result = r.rrq("uneven.bin")
        return result, wire

    def test_uneven_multiblock_hash_and_ack(self):
        payload = r.FILES["uneven.bin"]
        responses = [
            data(i // 512 + 1, payload[i : i + 512])
            for i in range(0, len(payload), 512)
        ]
        result, wire = self.transfer(responses)
        self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(result["size"], len(payload))
        self.assertFalse(result["final_empty_block"])
        self.assertEqual(wire.bound, (r.ALLOWED, 40000))
        self.assertEqual(
            wire.sent[0], (b"\x00\x01uneven.bin\x00octet\x00", (r.SERVER, 69))
        )
        self.assertEqual(
            [packet for packet, _ in wire.sent[1:]],
            [struct.pack("!HH", 4, i) for i in range(1, 5)],
        )

    def test_exact_multiple_requires_empty_final_block(self):
        result, wire = self.transfer(
            [data(1, b"x" * 512), data(2, b"y" * 512), data(3, b"")]
        )
        self.assertEqual(result["blocks"], 3)
        self.assertEqual(result["size"], 1024)
        self.assertTrue(result["final_empty_block"])
        self.assertEqual(wire.sent[-1][0], struct.pack("!HH", 4, 3))

    def test_wrong_tid_rejects_and_returns_unknown_tid_error(self):
        wire = Wire([data(1, b"x" * 512), data(2, b"tail", 51201)])
        with (
            patch.object(r.socket, "socket", return_value=wire),
            self.assertRaises(r.Rejected),
        ):
            r.rrq("uneven.bin")
        self.assertEqual(
            wire.sent[-1],
            (b"\x00\x05\x00\x05Unknown transfer ID\x00", (r.SERVER, 51201)),
        )

    def test_invalid_sequence_datagram_and_source(self):
        for response in (
            data(2, b"tail"),
            data(1, b"x" * 513),
            (b"\x00\x03\x00\x01tail", ("127.0.0.9", 51200)),
            data(1, b"tail", 69),
            (b"bad", (r.SERVER, 51200)),
        ):
            with self.subTest(response=response), self.assertRaises(r.Rejected):
                self.transfer([response])

    def test_duplicate_block_rejects(self):
        with self.assertRaises(r.Rejected):
            self.transfer([data(1, b"x" * 512), data(1, b"x" * 512)])

    def test_payload_limit(self):
        with self.assertRaises(r.Rejected):
            self.transfer([data(i, b"x" * 512) for i in range(1, 10)])

    def test_error_response_and_malformed_error(self):
        with self.assertRaises(r.TFTPError) as caught:
            self.transfer([(b"\x00\x05\x00\x01Missing\x00", (r.SERVER, 69))])
        self.assertEqual(caught.exception.code, 1)
        for packet in (
            b"\x00\x05\x00\x01Missing",
            b"\x00\x05\x00\x09bad\x00",
            b"\x00\x05\x00\x01a\x00b\x00",
        ):
            with self.assertRaises(r.Rejected):
                r.error_code(packet)

    def test_timeout_does_not_retry_request(self):
        wire = Wire([socket.timeout()])
        with (
            patch.object(r.socket, "socket", return_value=wire),
            self.assertRaises(socket.timeout),
        ):
            r.rrq("exact.bin")
        self.assertEqual(len(wire.sent), 1)

    def test_denial_requires_timeout_and_counter_increment(self):
        for counts, response, accepts in (
            ([1, 2], socket.timeout(), True),
            ([1, 1], socket.timeout(), False),
            ([1, 2], data(1, b"tail"), False),
        ):
            wire = Wire([response])
            with (
                patch.object(r.socket, "socket", return_value=wire),
                patch.object(r, "drop_count", side_effect=counts),
            ):
                if accepts:
                    r.denied_probe(51207)
                else:
                    with self.assertRaises(r.Rejected):
                        r.denied_probe(51207)
            self.assertEqual(wire.bound, (r.DENIED, 40001))
            self.assertEqual(wire.sent[0][1], (r.SERVER, 51207))

    def test_missing_traversal_write_error_from_allowed_source(self):
        for opcode, name in (
            (1, "missing.bin"),
            (1, "../sentinel.bin"),
            (2, "upload.bin"),
        ):
            wire = Wire([(b"\x00\x05\x00\x02Denied\x00", (r.SERVER, 69))])
            with patch.object(r.socket, "socket", return_value=wire):
                self.assertEqual(r.expect_error(opcode, name, {2}), 2)
            self.assertEqual(wire.bound[0], r.ALLOWED)
            self.assertEqual(wire.sent[0][0], r.request_packet(opcode, name))


class CleanupTests(unittest.TestCase):
    def test_exact_owned_files_removed_without_following_links(self):
        runtime = Path(tempfile.mkdtemp(prefix="transfer-host-rehearsal-"))
        fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY)
        try:
            (runtime / "root").mkdir()
            for name in r.FILES:
                (runtime / "root" / name).write_bytes(b"public")
            (runtime / "sentinel.bin").write_bytes(b"public")
            (runtime / "rehearsal.py").write_bytes(b"source")
            r.cleanup_files(runtime, fd)
            self.assertFalse(runtime.exists())
        finally:
            os.close(fd)

    def test_root_symlink_rejected_and_target_preserved(self):
        with (
            tempfile.TemporaryDirectory() as target,
            tempfile.TemporaryDirectory() as runtime_text,
        ):
            runtime = Path(runtime_text)
            sentinel = Path(target) / "uneven.bin"
            sentinel.write_bytes(b"keep")
            (runtime / "root").symlink_to(target)
            fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(OSError):
                    r.cleanup_files(runtime, fd)
                self.assertEqual(sentinel.read_bytes(), b"keep")
            finally:
                os.close(fd)

    def test_daemon_termination_escalates_and_waits(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("dnsmasq", 2), 0]
        r.stop_process(process)
        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    def outer(self, *, changed=False, timeout=False, cleanup_error=False):
        process = Mock(pid=987654, returncode=0)
        output = (
            json.dumps({"event": "isolated", "namespace": "net:[9988]"})
            + "\n"
            + json.dumps(
                {
                    "event": "result",
                    "namespace": "net:[9988]",
                    "isolated_tests_passed": True,
                }
            )
        )
        process.communicate.side_effect = (
            subprocess.TimeoutExpired("unshare", 35, output=output.encode())
            if timeout
            else None
        )
        process.communicate.return_value = (output, "")
        snapshots = [
            {"namespace": "net:[1]", "routes": []},
            {"namespace": "net:[1]", "routes": ["changed"] if changed else []},
        ]
        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r.shutil, "which", return_value="tool"),
            patch.object(r, "install_handlers"),
            patch.object(r.signal, "signal"),
            patch.object(r, "host_snapshot", side_effect=snapshots),
            patch.object(r.subprocess, "Popen", return_value=process) as start,
            patch.object(
                r,
                "stop_group",
                side_effect=r.Rejected("cleanup") if cleanup_error else None,
            ) as stop,
            patch.object(r, "namespace_members", return_value=[]) as members,
            patch.object(r, "cleanup_files", wraps=r.cleanup_files) as cleanup,
        ):
            if changed or timeout or cleanup_error:
                with self.assertRaises(r.Rejected):
                    r.rehearse()
            else:
                report = r.rehearse()
                self.assertTrue(report["rehearsal_passed"])
                self.assertFalse(report["device_restore_verified"])
            self.assertTrue(start.call_args.kwargs["start_new_session"])
            self.assertEqual(start.call_args.args[0][:2], ["unshare", "--net"])
            stop.assert_called_once_with(process, "net:[9988]")
            members.assert_called_once_with("net:[9988]")
            cleanup.assert_called_once()
            self.assertFalse(cleanup.call_args.args[0].exists())

    def test_signal_delivery_after_popen_handle_assignment_still_cleans_group(self):
        process = Mock(pid=987654)
        masks = []

        def mask(operation, values):
            masks.append(operation)
            if len(masks) == 4:
                raise InterruptedError("pending termination delivered")
            return set()

        def start(*args, **kwargs):
            self.assertEqual(masks[-1], signal.SIG_BLOCK)
            return process

        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r.shutil, "which", return_value="tool"),
            patch.object(r, "install_handlers"),
            patch.object(r.signal, "signal"),
            patch.object(r.signal, "pthread_sigmask", side_effect=mask),
            patch.object(r, "host_snapshot", return_value={"namespace": "net:[1]"}),
            patch.object(r.subprocess, "Popen", side_effect=start),
            patch.object(r, "stop_group") as stop,
            patch.object(r, "cleanup_files", wraps=r.cleanup_files) as cleanup,
        ):
            with self.assertRaises(r.Rejected):
                r.rehearse()
            stop.assert_called_once_with(process, None)
            process.communicate.assert_called_once_with(timeout=0.2)
            cleanup.assert_called_once()
            self.assertFalse(cleanup.call_args.args[0].exists())

    def child_run(self, fail_daemon=False):
        runtime = Path(tempfile.mkdtemp(prefix="transfer-host-rehearsal-", dir="/tmp"))
        fd = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY)
        actual_fstat = os.fstat
        sequence = []

        def root_stat(handle):
            values = list(actual_fstat(handle))
            values[4] = 0
            return os.stat_result(values)

        def transfer(name):
            payload = r.FILES[name]
            return dict(
                sha256=hashlib.sha256(payload).hexdigest(),
                size=len(payload),
                blocks=len(payload) // 512 + 1,
                final_empty_block=len(payload) % 512 == 0,
            )

        def daemon(*args, **kwargs):
            kwargs["stderr"].write(b"dnsmasq: synthetic startup failure\x1b\r\n")
            return Mock()

        def chown(handle, uid, gid):
            self.assertEqual((uid, gid), (65534, 65534))
            sequence.append(("chown", handle))

        try:
            with (
                patch.object(r.os, "geteuid", return_value=0),
                patch.object(r.os, "fstat", side_effect=root_stat),
                patch.object(r, "parent_death_signal"),
                patch.object(
                    r,
                    "install_handlers",
                    side_effect=lambda: sequence.append("handlers"),
                ),
                patch.object(
                    r.signal,
                    "pthread_sigmask",
                    side_effect=lambda op, values: sequence.append(("mask", op)),
                ),
                patch.object(r.signal, "signal"),
                patch.object(
                    r,
                    "child_guard",
                    side_effect=lambda origin: sequence.append("guard") or "net:[3]",
                ),
                patch.object(
                    r.pwd, "getpwnam", return_value=Mock(pw_uid=65534, pw_gid=65534)
                ),
                patch.object(r.os, "fchown", side_effect=chown),
                patch.object(
                    r,
                    "write_public",
                    side_effect=lambda path, payload: sequence.append(
                        ("file", path.name)
                    ),
                ),
                patch.object(r, "public_tree", return_value={}),
                patch.object(r, "command", return_value=""),
                patch.object(r.subprocess, "Popen", side_effect=daemon),
                patch.object(
                    r,
                    "wait_daemon",
                    return_value={"Uid": [65534] * 4},
                    side_effect=r.Rejected("dnsmasq startup failed")
                    if fail_daemon
                    else None,
                ),
                patch.object(r, "rrq", side_effect=transfer),
                patch.object(r, "denied_probe") as denied,
                patch.object(r, "expect_error", return_value=2),
                patch.object(r, "stop_process"),
                patch.object(r, "netns", return_value="net:[3]"),
            ):
                if fail_daemon:
                    with self.assertRaises(r.Rejected) as caught:
                        r.child(5, fd, 7, r.SOURCE_SHA256)
                    diagnostic = caught.exception.diagnostics
                    self.assertEqual(diagnostic["stage"], "daemon_verification")
                    self.assertEqual(
                        diagnostic["cleanup"],
                        {"daemon": "verified", "firewall": "verified"},
                    )
                    self.assertEqual(diagnostic["causes"], ["dnsmasq startup failed"])
                    self.assertIn(
                        "synthetic startup failure", diagnostic["daemon_log_excerpt"]
                    )
                    self.assertNotIn("\x1b", diagnostic["daemon_log_excerpt"])
                    denied.assert_not_called()
                else:
                    result = r.child(5, fd, 7, r.SOURCE_SHA256)
                    self.assertTrue(result["isolated_tests_passed"])
                self.assertEqual(
                    sequence[:3], ["handlers", ("mask", signal.SIG_UNBLOCK), "guard"]
                )
                self.assertEqual(sequence[-1], ("chown", fd))
                first_chown = next(
                    i
                    for i, item in enumerate(sequence)
                    if isinstance(item, tuple) and item[0] == "chown"
                )
                self.assertEqual(
                    [item[0] for item in sequence[3:first_chown]], ["file"] * 3
                )
                if not fail_daemon:
                    self.assertEqual(
                        [call.args[0] for call in denied.call_args_list],
                        [69, *r.TRANSFER_PORTS],
                    )
        finally:
            r.cleanup_files(runtime, fd)
            os.close(fd)

    def test_interrupted_communicate_recovers_receipt_and_real_group_cleanup(self):
        output = '{"event":"isolated","namespace":"net:[9988]"}\n'
        process = Mock(pid=987654, returncode=2)
        process.poll.return_value = 2
        process.communicate.side_effect = [
            InterruptedError("termination"),
            (output, ""),
        ]
        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r.shutil, "which", return_value="tool"),
            patch.object(r, "install_handlers"),
            patch.object(r.signal, "signal"),
            patch.object(r, "host_snapshot", return_value={"namespace": "net:[1]"}),
            patch.object(r.subprocess, "Popen", return_value=process),
            patch.object(r, "group_members", side_effect=[[77], [], []]),
            patch.object(r, "netns", return_value="net:[9988]"),
            patch.object(r.os, "killpg") as kill,
            patch.object(r, "namespace_members", return_value=[]) as remaining,
            patch.object(r, "cleanup_files", wraps=r.cleanup_files) as cleanup,
        ):
            with self.assertRaises(r.Rejected):
                r.rehearse()
            self.assertEqual(
                process.communicate.call_args_list[1].kwargs, {"timeout": 0.2}
            )
            kill.assert_called_once_with(987654, signal.SIGTERM)
            process.wait.assert_called_once_with(timeout=2)
            remaining.assert_called_once_with("net:[9988]")
            cleanup.assert_called_once()
            self.assertFalse(cleanup.call_args.args[0].exists())
            process.stdout.close.assert_called_once()
            process.stderr.close.assert_called_once()

    def test_child_unmasks_after_handlers_and_publishes_parent_last(self):
        self.child_run()

    def test_failed_daemon_retains_bounded_diagnostic_and_actual_cleanup(self):
        self.child_run(fail_daemon=True)

    def test_partial_result_preserves_guard_receipt_for_exited_child_cleanup(self):
        output = '{"event":"isolated","namespace":"net:[9988]"}\n{"event":'
        self.assertEqual(r.isolation_receipt(output), "net:[9988]")
        with self.assertRaises(ValueError):
            r.events(output)
        process = Mock(pid=987654, returncode=2)
        process.poll.return_value = 2
        process.communicate.return_value = (output, "")
        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r.shutil, "which", return_value="tool"),
            patch.object(r, "install_handlers"),
            patch.object(r.signal, "signal"),
            patch.object(r, "host_snapshot", return_value={"namespace": "net:[1]"}),
            patch.object(r.subprocess, "Popen", return_value=process),
            patch.object(r, "group_members", side_effect=[[77], [], []]),
            patch.object(r, "netns", return_value="net:[9988]"),
            patch.object(r.os, "killpg") as kill,
            patch.object(r, "namespace_members", return_value=[]),
            patch.object(r, "cleanup_files", wraps=r.cleanup_files) as cleanup,
        ):
            with self.assertRaises(r.Rejected):
                r.rehearse()
            kill.assert_called_once_with(987654, signal.SIGTERM)
            cleanup.assert_called_once()
            self.assertFalse(cleanup.call_args.args[0].exists())

    def test_runtime_fd_acquisition_failure_cleans_directory_and_origin_fd(self):
        original_open = os.open
        original_close = os.close
        acquired = []
        directories = []
        real_mkdtemp = tempfile.mkdtemp

        def open_checked(path, flags, *args, **kwargs):
            if isinstance(path, Path) and path.name.startswith(
                "transfer-host-rehearsal-"
            ):
                raise OSError("injected directory fd failure")
            result = original_open(path, flags, *args, **kwargs)
            acquired.append(result)
            return result

        def create(**kwargs):
            result = real_mkdtemp(**kwargs)
            directories.append(Path(result))
            return result

        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(r.shutil, "which", return_value="tool"),
            patch.object(r, "install_handlers"),
            patch.object(r.signal, "signal"),
            patch.object(r, "host_snapshot", return_value={"namespace": "net:[1]"}),
            patch.object(r.os, "open", side_effect=open_checked),
            patch.object(r.os, "close", wraps=original_close) as close,
            patch.object(r.tempfile, "mkdtemp", side_effect=create),
            patch.object(r.subprocess, "Popen") as start,
        ):
            with self.assertRaises(r.Rejected):
                r.rehearse()
            start.assert_not_called()
            self.assertEqual(len(directories), 1)
            self.assertFalse(directories[0].exists())
            close.assert_called_once_with(acquired[0])

    def test_outer_success_only_after_cleanup_and_comparison(self):
        self.outer()

    def test_host_change_blocks_pass(self):
        self.outer(changed=True)

    def test_deadline_still_cleans_owned_group_and_files(self):
        self.outer(timeout=True)

    def test_group_cleanup_failure_still_attempts_file_cleanup(self):
        self.outer(cleanup_error=True)

    def test_owned_group_signal_is_exact_and_waited(self):
        process = Mock(pid=987654)
        process.poll.return_value = None
        with (
            patch.object(r, "group_members", side_effect=[[987654], [], []]),
            patch.object(r.os, "killpg") as kill,
        ):
            r.stop_group(process, "net:[9]")
        kill.assert_called_once_with(987654, signal.SIGTERM)
        process.wait.assert_called_once_with(timeout=2)

    def test_reused_group_identity_never_killed(self):
        process = Mock(pid=987654)
        process.poll.return_value = 0
        with (
            patch.object(r, "group_members", return_value=[7]),
            patch.object(r, "netns", return_value="net:[different]"),
            patch.object(r.os, "killpg") as kill,
        ):
            with self.assertRaises(r.Rejected):
                r.stop_group(process, "net:[9]")
        kill.assert_not_called()


class DiagnosticTests(unittest.TestCase):
    def test_arbitrary_exception_text_and_controls_not_emitted(self):
        error = OSError("private arbitrary exception with terminal\x1b and secret")
        receipt = r.failure_receipt(error, daemon_log="public\x1b\r\n" + "x" * 4096)
        self.assertEqual(receipt["causes"], ["OSError"])
        self.assertNotIn("secret", json.dumps(receipt))
        self.assertNotIn("\x1b", receipt["daemon_log_excerpt"])
        self.assertLessEqual(len(receipt["daemon_log_excerpt"]), 2048)
        self.assertTrue(receipt["daemon_log_truncated"])
        self.assertFalse(receipt["rehearsal_passed"])
        self.assertEqual(set(receipt["cleanup"].values()), {"not_verified"})

    def test_missing_tool_is_named_without_cleanup_claim(self):
        with (
            patch.object(r.os, "geteuid", return_value=0),
            patch.object(
                r.shutil,
                "which",
                side_effect=lambda binary: None if binary == "ss" else "tool",
            ),
        ):
            with self.assertRaises(r.Rejected) as caught:
                r.rehearse()
        self.assertEqual(caught.exception.diagnostics["stage"], "required_tool_ss")
        self.assertEqual(
            set(caught.exception.diagnostics["cleanup"].values()), {"not_verified"}
        )

    def test_child_diagnostic_source_binding_and_bounds(self):
        receipt = r.failure_receipt(
            r.Rejected("dnsmasq startup failed"), stage="daemon_verification"
        )
        self.assertEqual(r.child_failure_receipt(json.dumps(receipt)), receipt)
        receipt["source_sha256"] = "0" * 64
        self.assertIsNone(r.child_failure_receipt(json.dumps(receipt)))
        self.assertIsNone(r.child_failure_receipt("x" * 16385))


if __name__ == "__main__":
    unittest.main()
