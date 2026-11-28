"""Offline checks for the Fedora-side raw DNS evidence parser."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import pytest

PATH = Path(__file__).with_name("r8-guest-traffic") / "guest.py"
spec = spec_from_file_location("r8_guest_traffic", PATH)
assert spec is not None and spec.loader is not None
guest = module_from_spec(spec)
spec.loader.exec_module(guest)


def response_packet():
    transaction = 0x1234
    query = guest._dns_question("example.com", transaction)
    answer = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04\x01\x01\x01\x01"
    header = (
        transaction.to_bytes(2, "big") + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00"
    )
    return transaction, header + query[12:] + answer


def test_identity_emits_acceptance_compatible_default_route(monkeypatch):
    records = iter(
        [
            {
                "exit": 0,
                "stderr": "",
                "stdout": '[{"ifname":"eth0","address":"bc:24:11:f0:d6:4d",'
                '"addr_info":[{"family":"inet","local":"192.168.0.114"}]}]',
            },
            {
                "exit": 0,
                "stderr": "",
                "stdout": '[{"dst":"192.168.0.1","from":"192.168.0.114",'
                '"dev":"eth0","flags":[]}]',
            },
            {
                "exit": 0,
                "stderr": "",
                "stdout": '[{"dst":"default","gateway":"192.168.0.1",'
                '"dev":"eth0","prefsrc":"192.168.0.114"}]',
            },
        ]
    )
    monkeypatch.setattr(guest, "command_record", lambda *_: next(records))

    _, route = guest.identity(guest.time.monotonic() + 5)

    assert route["exit"] == 0
    assert guest.json.loads(route["stdout"]) == [
        {
            "dst": "192.168.0.1",
            "dev": "eth0",
            "gateway": "192.168.0.1",
            "prefsrc": "192.168.0.114",
        }
    ]


@pytest.mark.parametrize(
    ("gateway", "prefsrc"),
    [("192.168.0.254", "192.168.0.114"), ("192.168.0.1", "192.168.0.115")],
)
def test_identity_rejects_unexpected_default_route(monkeypatch, gateway, prefsrc):
    outputs = iter(
        [
            '[{"ifname":"eth0","address":"bc:24:11:f0:d6:4d",'
            '"addr_info":[{"family":"inet","local":"192.168.0.114"}]}]',
            '[{"dst":"192.168.0.1","from":"192.168.0.114","dev":"eth0"}]',
            json.dumps(
                [
                    {
                        "dst": "default",
                        "gateway": gateway,
                        "dev": "eth0",
                        "prefsrc": prefsrc,
                    }
                ]
            ),
        ]
    )
    monkeypatch.setattr(
        guest,
        "command_record",
        lambda *_: {"exit": 0, "stderr": "", "stdout": next(outputs)},
    )

    with pytest.raises(RuntimeError, match="default route identity differs"):
        guest.identity(guest.time.monotonic() + 5)


def test_raw_dns_parser_accepts_one_compressed_a_answer():
    transaction, packet = response_packet()

    assert guest._dns_answers(packet, transaction, "example.com") == ["1.1.1.1"]


@pytest.mark.parametrize("mutation", ["transaction", "truncated", "wrong_name"])
def test_raw_dns_parser_rejects_mismatched_or_incomplete_packet(mutation):
    transaction, packet = response_packet()
    if mutation == "transaction":
        transaction += 1
    elif mutation == "truncated":
        packet = packet[:-1]
    else:
        packet = packet.replace(b"example", b"examplex", 1)

    with pytest.raises(RuntimeError):
        guest._dns_answers(packet, transaction, "example.com")
