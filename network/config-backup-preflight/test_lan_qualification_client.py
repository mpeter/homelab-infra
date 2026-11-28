"""Loopback-only UDP fixtures for the fixed qualification primitive."""

import contextlib
import hashlib
import importlib.util
import io
from pathlib import Path
import socket
import struct
import sys
import threading
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "qualification", Path(__file__).with_name("lan-qualification-client.py")
)
assert SPEC is not None and SPEC.loader is not None
q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(q)


def data(block, payload):
    return struct.pack("!HH", 3, block) + payload


class ProbeTests(unittest.TestCase):
    def exchange(
        self,
        operation,
        packets,
        *,
        source="127.0.0.1",
        drop=0,
        peer_source="127.0.0.1",
        allow_port=True,
    ):
        seen = []
        failures = []
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.bind(("127.0.0.1", 0))
            server.settimeout(0.4)
            port = server.getsockname()[1]

            def serve():
                try:
                    for _ in range(drop + 1):
                        incoming, peer = server.recvfrom(517)
                        seen.append(incoming)
                    for packet in packets:
                        if peer_source != "127.0.0.1":
                            with socket.socket(
                                socket.AF_INET, socket.SOCK_DGRAM
                            ) as spoof:
                                spoof.bind((peer_source, 0))
                                spoof.sendto(packet, peer)
                        else:
                            server.sendto(packet, peer)
                        if packet[:2] == b"\0\3":
                            try:
                                incoming, _ = server.recvfrom(517)
                                seen.append(incoming)
                            except TimeoutError:
                                break
                except Exception as error:
                    failures.append(error)

            worker = threading.Thread(target=serve)
            with (
                patch.object(q, "SERVER", "127.0.0.1"),
                patch.object(q, "ALLOWED_SOURCE", source),
                patch.object(q, "REQUEST_PORT", port),
                patch.object(q, "DATA_PORTS", (port,) if allow_port else (1,)),
                patch.object(q, "DEADLINE_SECONDS", 0.25),
                patch.object(q, "RETRY_SECONDS", 0.02),
            ):
                worker.start()
                result = q.probe(operation)
                worker.join(timeout=1)
            self.assertFalse(worker.is_alive())
            self.assertEqual(failures, [])
            self.assertFalse(result["actual_lan_acceptance"])
            self.assertFalse(result["device_acceptance"])
            self.assertIsNotNone(result["source_observed"])
            return result, seen

    def test_exact_multiblock_and_zero_terminal(self):
        payload = q.SYNTHETIC_FILES["qualification-1024.bin"]
        result, seen = self.exchange(
            "read_1024", [data(1, payload[:512]), data(2, payload[512:]), data(3, b"")]
        )
        self.assertEqual(result["stage"], "complete")
        self.assertEqual(result["actual_bytes"], 1024)
        self.assertEqual(result["actual_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(seen[-1], b"\0\4\0\3")
        self.assertTrue(result["protocol_observation"])

    def test_exact_513_and_duplicate_ack(self):
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        result, seen = self.exchange(
            "read_513",
            [data(1, payload[:512]), data(1, payload[:512]), data(2, payload[512:])],
        )
        self.assertEqual(result["stage"], "complete")
        self.assertEqual(seen[1:3], [b"\0\4\0\1"] * 2)

    def test_retry_request_then_complete(self):
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        result, seen = self.exchange(
            "read_513", [data(1, payload[:512]), data(2, payload[512:])], drop=1
        )
        self.assertEqual(result["stage"], "complete")
        self.assertEqual(seen[:2], [q.request("read_513")] * 2)

    def test_no_terminal_is_not_success(self):
        payload = q.SYNTHETIC_FILES["qualification-1024.bin"]
        result, _ = self.exchange(
            "read_1024", [data(1, payload[:512]), data(2, payload[512:])]
        )
        self.assertIn(result["stage"], ("send_budget", "timeout"))
        self.assertFalse(result["protocol_observation"])
        self.assertLessEqual(result["packets_sent"], q.MAX_SENDS)

    def test_rejections_and_malformed_packets(self):
        cases = [
            ("missing", b"\0\5\0\1missing\0", "rejection_response_observed"),
            ("traversal", b"\0\5\0\2access\0", "rejection_response_observed"),
            ("write", b"\0\5\0\2access\0", "rejection_response_observed"),
            ("write", b"\0\4\0\0", "unexpected_opcode"),
            ("missing", b"\0\5\0\1no-null", "malformed_error"),
            ("missing", b"\0\5\0\x08bad\0", "malformed_error"),
            ("missing", b"\0\5\0\1x\0y\0", "malformed_error"),
            ("read_513", b"\0\6\0\0", "unexpected_opcode"),
            ("read_513", b"\0\3", "packet_length"),
            ("read_513", data(1, b"x" * 513), "packet_length"),
            ("read_513", data(2, b"x"), "unexpected_block"),
            ("read_513", data(1, b"wrong"), "content_mismatch"),
            ("read_513", data(1, b""), "short_content"),
        ]
        for operation, packet, stage in cases:
            with self.subTest(operation=operation, stage=stage):
                result, seen = self.exchange(operation, [packet])
                self.assertEqual(result["stage"], stage)
                self.assertNotIn("message", result)
                if operation == "write":
                    self.assertEqual(seen, [q.request("write")])

    def test_error_from_request_port_and_negative_data(self):
        result, seen = self.exchange(
            "missing", [b"\0\5\0\1missing\0"], allow_port=False
        )
        self.assertEqual(result["stage"], "rejection_response_observed")
        self.assertEqual(result["error_code"], 1)
        self.assertEqual(result["peer_tid"], result["peer_observed"][1])
        self.assertEqual(len(seen), 1)
        for operation in ("missing", "traversal", "write"):
            result, seen = self.exchange(operation, [data(1, b"ignored")])
            self.assertEqual(result["stage"], "unexpected_opcode")
            self.assertEqual(len(seen), 1)

    def test_payload_budget_and_duplicate_budget(self):
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        result, _ = self.exchange("read_513", [data(1, payload[:512]), data(2, b"xx")])
        self.assertEqual(result["stage"], "payload_budget")
        result, _ = self.exchange("read_513", [data(1, payload[:512])] * 6)
        self.assertEqual(result["stage"], "duplicate_budget_or_content")

    def test_tid_drift_and_spoof(self):
        with (
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server,
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other,
        ):
            server.bind(("127.0.0.1", 0))
            other.bind(("127.0.0.1", 0))
            server.settimeout(0.4)
            port = server.getsockname()[1]
            other_port = other.getsockname()[1]

            def serve():
                _, peer = server.recvfrom(517)
                server.sendto(
                    data(1, q.SYNTHETIC_FILES["qualification-513.bin"][:512]), peer
                )
                server.recvfrom(517)
                other.sendto(data(2, b"Q"), peer)

            with (
                patch.object(q, "SERVER", "127.0.0.1"),
                patch.object(q, "ALLOWED_SOURCE", "127.0.0.1"),
                patch.object(q, "REQUEST_PORT", port),
                patch.object(q, "DATA_PORTS", (port, other_port)),
            ):
                worker = threading.Thread(target=serve)
                worker.start()
                result = q.probe("read_513")
                worker.join(1)
            self.assertEqual(result["stage"], "tid_drift")
        result, _ = self.exchange("read_513", [data(1, b"Q")], peer_source="127.0.0.2")
        self.assertEqual(result["stage"], "unexpected_peer")
        result, _ = self.exchange("read_513", [data(1, b"Q")], allow_port=False)
        self.assertEqual(result["stage"], "unexpected_opcode")

    def test_denied_timeouts_never_acceptance(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
            server.bind(("127.0.0.1", 0))
            port = server.getsockname()[1]
            with (
                patch.object(q, "SERVER", "127.0.0.1"),
                patch.object(q, "DENIED_SOURCE", "127.0.0.1"),
                patch.object(q, "REQUEST_PORT", port),
                patch.object(q, "DATA_PORTS", (port,) * 8),
                patch.object(q, "RETRY_SECONDS", 0.002),
            ):
                results = q.probe_denied()
            self.assertEqual(len(results), 9)
            for result in results:
                self.assertEqual(result["stage"], "timeout_observed")
                self.assertFalse(result["denial_acceptance"])
                self.assertEqual(result["denial_status"], "no_denial_acceptance")
                self.assertEqual(result["expected_bytes"], 513)
                self.assertFalse(result["actual_lan_acceptance"])

    def test_socket_closure_on_exchange_and_bind_errors(self):
        real_socket = socket.socket
        opened = []

        def tracked(*args, **kwargs):
            client = real_socket(*args, **kwargs)
            opened.append(client)
            return client

        with patch.object(q.socket, "socket", tracked):
            result, _ = self.exchange("write", [b"\0\4\0\0"])
            self.assertEqual(result["stage"], "unexpected_opcode")
            with patch.object(q, "ALLOWED_SOURCE", "192.0.2.254"):
                result = q.probe("read_513")
            self.assertEqual(result["stage"], "socket_error")
        self.assertTrue(opened)
        self.assertTrue(all(client.fileno() == -1 for client in opened))

    def test_packet_budget_and_source_drift(self):
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        with patch.object(q, "MAX_PACKETS", 1):
            result, _ = self.exchange("read_513", [data(1, payload[:512])])
        self.assertEqual(result["stage"], "packet_budget")
        self.assertFalse(result["protocol_observation"])
        with (
            patch.object(q, "source_digest", return_value="changed"),
            patch.object(q.socket, "socket") as factory,
        ):
            self.assertEqual(q.probe("read_513")["stage"], "source_changed")
            self.assertTrue(
                all(row["stage"] == "source_changed" for row in q.probe_denied())
            )
            factory.assert_not_called()

    def test_changed_duplicate_content(self):
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        result, _ = self.exchange(
            "read_513", [data(1, payload[:512]), data(1, b"changed")]
        )
        self.assertEqual(result["stage"], "duplicate_budget_or_content")

    def test_send_deadlines_and_descriptor_closure(self):
        real_socket = socket.socket
        payload = q.SYNTHETIC_FILES["qualification-513.bin"]
        for fault in (
            "initial_timeout",
            "retry_expiry",
            "ack_expiry",
            "final_ack_expiry",
            "final_send_expiry",
        ):
            with self.subTest(fault=fault):
                clock = [0.0]
                opened = []
                sent = []

                class FaultSocket(real_socket):
                    def sendto(self, packet, endpoint):
                        self.assert_timeout()
                        if fault == "initial_timeout":
                            raise TimeoutError
                        sent.append(packet)
                        if fault == "final_send_expiry" and packet == b"\0\4\0\2":
                            clock[0] = q.DEADLINE_SECONDS
                        return len(packet)

                    def assert_timeout(self):
                        if (
                            self.gettimeout() is None
                            or self.gettimeout() > q.DEADLINE_SECONDS - clock[0]
                        ):
                            raise AssertionError("send did not use remaining deadline")

                    def recvfrom(self, size):
                        if fault == "retry_expiry":
                            clock[0] = q.DEADLINE_SECONDS
                            raise TimeoutError
                        block = 1 if len(sent) == 1 else 2
                        if fault == "ack_expiry" or (
                            fault == "final_ack_expiry" and block == 2
                        ):
                            clock[0] = q.DEADLINE_SECONDS
                        return data(
                            block, payload[:512] if block == 1 else payload[512:]
                        ), (q.SERVER, q.DATA_PORTS[0])

                def factory(*args):
                    client = FaultSocket(*args)
                    opened.append(client)
                    return client

                with (
                    patch.object(q.socket, "socket", factory),
                    patch.object(q, "ALLOWED_SOURCE", "127.0.0.1"),
                    patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
                ):
                    result = q.probe("read_513")
                self.assertEqual(result["stage"], "timeout")
                self.assertFalse(result["protocol_observation"])
                self.assertTrue(all(client.fileno() == -1 for client in opened))
                self.assertEqual(len(sent), result["packets_sent"])
                if fault in ("retry_expiry", "ack_expiry"):
                    self.assertEqual(sent, [q.request("read_513")])
                if fault == "final_ack_expiry":
                    self.assertEqual(sent, [q.request("read_513"), b"\0\4\0\1"])

    def test_late_error_never_accepted_and_arrival_retained(self):
        real_socket = socket.socket
        clock = [0.0]
        opened = []

        class DelayedSocket(real_socket):
            def sendto(self, packet, endpoint):
                return len(packet)

            def recvfrom(self, size):
                clock[0] += q.DEADLINE_SECONDS
                return b"\0\5\0\2access\0", (q.SERVER, q.DATA_PORTS[0])

        def factory(*args):
            client = DelayedSocket(*args)
            opened.append(client)
            return client

        with (
            patch.object(q.socket, "socket", factory),
            patch.object(q, "ALLOWED_SOURCE", "127.0.0.1"),
            patch.object(q, "DENIED_SOURCE", "127.0.0.1"),
            patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
        ):
            result = q.probe("missing")
            denied = q.probe_denied()
        self.assertEqual(result["stage"], "timeout")
        self.assertFalse(result["protocol_observation"])
        self.assertEqual(result["packets_received"], 1)
        self.assertEqual(result["peer_observed"], (q.SERVER, q.DATA_PORTS[0]))
        self.assertIsNone(result["error_code"])
        for row in denied:
            self.assertEqual(row["stage"], "response_after_deadline")
            self.assertEqual(row["packets_received"], 1)
            self.assertIsNotNone(row["peer_observed"])
            self.assertFalse(row["denial_acceptance"])
        self.assertTrue(all(client.fileno() == -1 for client in opened))

    def test_file_guard_detects_mutation_and_deletion(self):
        source = Path(__file__).with_name("lan-qualification-client.py").read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "client.py"
            path.write_bytes(source)
            spec = importlib.util.spec_from_file_location("file_guard_client", path)
            assert spec is not None and spec.loader is not None
            client = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(client)
            self.assertTrue(client.source_unchanged())
            path.write_bytes(source + b"\n")
            self.assertFalse(client.source_unchanged())
            path.unlink()
            self.assertFalse(client.source_unchanged())
            with patch.object(socket, "socket") as factory:
                self.assertEqual(client.probe("read_513")["stage"], "source_changed")
                factory.assert_not_called()

    def test_closed_cli_and_unknown_operation_no_socket(self):
        with patch.object(q.socket, "socket") as factory:
            with (
                patch.object(sys, "argv", ["client"]),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as stopped:
                    q.main()
                self.assertEqual(stopped.exception.code, 2)
            with (
                patch.object(sys, "argv", ["client", "--describe"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(q.main(), 0)
            with self.assertRaises(ValueError):
                q.probe("arbitrary")
            factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
