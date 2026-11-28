"""Fixed synthetic qualification primitive. Controller integration is still closed."""

import argparse
import hashlib
import importlib.abc
import json
import socket
import struct
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

SERVER = "192.168.0.250"
ALLOWED_SOURCE = "192.168.0.183"
DENIED_SOURCE = "192.168.0.188"
REQUEST_PORT = 69
DATA_PORTS = tuple(range(51200, 51208))
SYNTHETIC_FILES = {
    "qualification-1024.bin": bytes(range(256)) * 4,
    "qualification-513.bin": bytes(range(256)) * 2 + b"Q",
}
OPERATIONS = {
    "read_1024": (1, "qualification-1024.bin"),
    "read_513": (1, "qualification-513.bin"),
    "missing": (1, "qualification-missing.bin"),
    "traversal": (1, "../qualification-escape.bin"),
    "write": (2, "qualification-write.bin"),
}
DEADLINE_SECONDS = 3.0
RETRY_SECONDS = 0.2
MAX_SENDS = 12
MAX_PACKETS = 32
MAX_DUPLICATES = 4
MAX_PAYLOAD = 1024
RETAINED_SOURCE_ORIGIN = "qualification:retained-source"


def _bind_source_reader() -> Callable[[], bytes]:
    if __spec__ is not None and __spec__.origin == RETAINED_SOURCE_ORIGIN:
        if (
            __spec__.has_location
            or "__file__" in globals()
            or not isinstance(__spec__.loader, importlib.abc.SourceLoader)
        ):
            raise ValueError("invalid retained source binding")
        get_data = __spec__.loader.get_data

        def retained_bytes() -> bytes:
            data = get_data(RETAINED_SOURCE_ORIGIN)
            if type(data) is not bytes:
                raise OSError("retained source bytes required")
            return data

        return retained_bytes
    source_path = Path(__file__)
    return source_path.read_bytes


_SOURCE_READER = _bind_source_reader()


def source_digest() -> str:
    return hashlib.sha256(_SOURCE_READER()).hexdigest()


SOURCE_SHA256 = source_digest()


def source_unchanged() -> bool:
    try:
        return source_digest() == SOURCE_SHA256
    except OSError:
        return False


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def request(operation: str) -> bytes:
    opcode, filename = OPERATIONS[operation]
    return struct.pack("!H", opcode) + filename.encode("ascii") + b"\0octet\0"


def receipt(operation: str, source: str) -> dict[str, object]:
    filename = OPERATIONS[operation][1] if operation in OPERATIONS else None
    if operation == "denied_read":
        filename = OPERATIONS["read_513"][1]
    expected = SYNTHETIC_FILES.get(filename or "", b"")
    return {
        "operation": operation,
        "source_sha256": SOURCE_SHA256,
        "started_at": timestamp(),
        "finished_at": None,
        "source_expected": source,
        "source_observed": None,
        "server_expected": SERVER,
        "server_observed": None,
        "peer_tid": None,
        "peer_observed": None,
        "expected_bytes": len(expected),
        "actual_bytes": 0,
        "expected_sha256": hashlib.sha256(expected).hexdigest() if expected else None,
        "actual_sha256": hashlib.sha256(b"").hexdigest(),
        "packets_received": 0,
        "packets_sent": 0,
        "error_code": None,
        "stage": "initial",
        "protocol_observation": False,
        "actual_lan_acceptance": False,
        "device_acceptance": False,
    }


def _bounded_send(
    client: socket.socket, packet: bytes, endpoint: tuple[str, int], deadline: float
) -> None:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    client.settimeout(remaining)
    client.sendto(packet, endpoint)


def probe(operation: str) -> dict[str, object]:
    """Run one fixed operation; owning controller must provide admission outside this core."""
    if operation not in OPERATIONS:
        raise ValueError("fixed operation required")
    result = receipt(operation, ALLOWED_SOURCE)
    if not source_unchanged():
        result.update(stage="source_changed", finished_at=timestamp())
        return result
    content = bytearray()
    expected = SYNTHETIC_FILES.get(OPERATIONS[operation][1])
    endpoint = (SERVER, REQUEST_PORT)
    outgoing = request(operation)
    block = 1
    previous = b""
    duplicates = 0
    sends = 0
    packets = 0
    deadline = time.monotonic() + DEADLINE_SECONDS
    retry_at = 0.0
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.bind((ALLOWED_SOURCE, 0))
            result["source_observed"] = client.getsockname()
            result["stage"] = "exchange"
            while time.monotonic() < deadline and packets < MAX_PACKETS:
                now = time.monotonic()
                if now >= retry_at:
                    if sends >= MAX_SENDS:
                        result["stage"] = "send_budget"
                        break
                    _bounded_send(client, outgoing, endpoint, deadline)
                    sends += 1
                    retry_at = now + RETRY_SECONDS
                client.settimeout(
                    max(0.000001, min(deadline, retry_at) - time.monotonic())
                )
                try:
                    packet, peer = client.recvfrom(517)
                except TimeoutError:
                    continue
                packets += 1
                result["server_observed"] = peer[0]
                result["peer_observed"] = peer
                if time.monotonic() >= deadline:
                    result["stage"] = "timeout"
                    break
                if peer[0] != SERVER or peer[1] not in (REQUEST_PORT, *DATA_PORTS):
                    result["stage"] = "unexpected_peer"
                    break
                if result["peer_tid"] is not None and peer != endpoint:
                    result["stage"] = "tid_drift"
                    break
                if len(packet) < 4 or len(packet) > 516:
                    result["stage"] = "packet_length"
                    break
                opcode, number = struct.unpack("!HH", packet[:4])
                if opcode == 5:
                    # Message is bounded and structurally checked, never retained or disclosed.
                    if (
                        len(packet) < 5
                        or packet[-1:] != b"\0"
                        or b"\0" in packet[4:-1]
                        or number > 7
                    ):
                        result["stage"] = "malformed_error"
                        break
                    result["peer_tid"] = peer[1]
                    result["error_code"] = number
                    result["stage"] = (
                        "rejection_response_observed"
                        if expected is None
                        else "read_error"
                    )
                    result["protocol_observation"] = expected is None
                    break
                if expected is None or opcode != 3 or peer[1] not in DATA_PORTS:
                    result["stage"] = "unexpected_opcode"
                    break
                if number == block - 1 and block > 1:
                    duplicates += 1
                    if packet != previous or duplicates > MAX_DUPLICATES:
                        result["stage"] = "duplicate_budget_or_content"
                        break
                    outgoing = struct.pack("!HH", 4, number)
                    retry_at = 0.0
                    continue
                if number != block:
                    result["stage"] = "unexpected_block"
                    break
                endpoint = peer
                result["peer_tid"] = peer[1]
                chunk = packet[4:]
                if len(content) + len(chunk) > min(MAX_PAYLOAD, len(expected)):
                    result["stage"] = "payload_budget"
                    break
                if chunk != expected[len(content) : len(content) + len(chunk)]:
                    result["stage"] = "content_mismatch"
                    break
                content.extend(chunk)
                previous = packet
                outgoing = struct.pack("!HH", 4, number)
                # ACK immediately, including the mandatory empty terminal block.
                if sends >= MAX_SENDS:
                    result["stage"] = "send_budget"
                    break
                _bounded_send(client, outgoing, endpoint, deadline)
                sends += 1
                retry_at = time.monotonic() + RETRY_SECONDS
                if time.monotonic() >= deadline:
                    result["stage"] = "timeout"
                    break
                if len(chunk) < 512:
                    result["stage"] = (
                        "complete" if bytes(content) == expected else "short_content"
                    )
                    result["protocol_observation"] = bytes(content) == expected
                    break
                block += 1
            else:
                result["stage"] = (
                    "packet_budget" if packets >= MAX_PACKETS else "timeout"
                )
    except TimeoutError:
        result["stage"] = "timeout"
    except OSError:
        result["stage"] = "socket_error"
    result.update(
        finished_at=timestamp(),
        actual_bytes=len(content),
        actual_sha256=hashlib.sha256(content).hexdigest(),
        packets_received=packets,
        packets_sent=sends,
    )
    return result


def probe_denied() -> list[dict[str, object]]:
    """Observe fixed denied-candidate ports; absence alone establishes no denial acceptance."""
    observations = []
    for port in (REQUEST_PORT, *DATA_PORTS):
        result = receipt("denied_read", DENIED_SOURCE)
        result["request_port"] = port
        result["denial_acceptance"] = False
        result["denial_status"] = "no_denial_acceptance"
        result["stage"] = "initial"
        if not source_unchanged():
            result.update(stage="source_changed", finished_at=timestamp())
            observations.append(result)
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.bind((DENIED_SOURCE, 0))
                result["source_observed"] = client.getsockname()
                deadline = time.monotonic() + RETRY_SECONDS
                _bounded_send(client, request("read_513"), (SERVER, port), deadline)
                result["packets_sent"] = 1
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    client.settimeout(remaining)
                    _, peer = client.recvfrom(517)
                    result["server_observed"] = peer[0]
                    result["peer_observed"] = peer
                    result["peer_tid"] = peer[1]
                    result["packets_received"] = 1
                    result["stage"] = (
                        "response_after_deadline"
                        if time.monotonic() >= deadline
                        else "response_observed"
                    )
                except TimeoutError:
                    result["stage"] = "timeout_observed"
        except TimeoutError:
            result["stage"] = "send_timeout"
        except OSError:
            result["stage"] = "socket_error"
        result["finished_at"] = timestamp()
        observations.append(result)
    return observations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    if args.describe:
        print(
            json.dumps(
                {
                    "source_sha256": SOURCE_SHA256,
                    "server": SERVER,
                    "allowed_source": ALLOWED_SOURCE,
                    "denied_candidate": DENIED_SOURCE,
                    "request_port": REQUEST_PORT,
                    "data_ports": DATA_PORTS,
                    "synthetic_files": {
                        name: {
                            "bytes": len(value),
                            "sha256": hashlib.sha256(value).hexdigest(),
                        }
                        for name, value in SYNTHETIC_FILES.items()
                    },
                    "operations": list(OPERATIONS),
                    "integration": "closed",
                    "actual_lan_acceptance": False,
                    "device_acceptance": False,
                }
            )
        )
        return 0
    parser.error("owning controller integration required; network execution is closed")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
