#!/usr/bin/env python3
"""Prepared, fixed PiKVM LAN lifecycle; public serving admission remains closed.

--check performs host reads only; its complete JSON stdout is private network
and process evidence for the fixed controller to retain. --serve rejects before acquiring resources:
no frozen owning recovery controller/evidence protocol currently exists. The
internal lifecycle is executable but is not an operator bypass or LAN receipt.
SIGKILL and host failure require ownership-based orphan recovery. Linux clears
PDEATHSIG on effective/filesystem UID/GID changes. A separate direct-child
guardian bounds daemon lifetime after supervisor loss; installed PiKVM
acceptance remains unverified. Guardian SIGKILL and power loss require review.
"""

import argparse
import array
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import select
import signal
import socket
import stat
import subprocess
import sys
import time
from typing import Any, Iterator, NamedTuple, NoReturn
from types import MappingProxyType

SERVER = "192.168.0.250"
INTERFACE = "eth0"
NOBODY = 65534
PORTS = frozenset((69, *range(51200, 51208)))


class Member(NamedTuple):
    name: str
    size: int
    sha256: str
    content: bytes | None = None


class Phase(NamedTuple):
    name: str
    client: str
    members: tuple[Member, ...]


PROFILES = MappingProxyType(
    {
        "qualification": Phase(
            "qualification",
            "192.168.0.183",
            (
                Member(
                    "qualification-1024.bin",
                    1024,
                    hashlib.sha256(bytes(range(256)) * 4).hexdigest(),
                    bytes(range(256)) * 4,
                ),
                Member(
                    "qualification-513.bin",
                    513,
                    hashlib.sha256(bytes(range(256)) * 2 + b"Q").hexdigest(),
                    bytes(range(256)) * 2 + b"Q",
                ),
            ),
        ),
        "historical": Phase(
            "historical",
            "192.168.0.251",
            (
                Member(
                    "brocade-startup-2026-10-06.cfg",
                    1313,
                    "bb8f8514fada422c5b5718f377c77c07f3fc3e0aae9dc420aa1c9fc463ffc101",
                ),
            ),
        ),
        "rescue": Phase(
            "rescue",
            "192.168.0.251",
            (
                Member(
                    "brocade-rescue-startup.cfg",
                    1363,
                    "97997daab378af8467dcb05244f2f9c03b2df33c694d373c1dc4a891cb4bbb3b",
                ),
            ),
        ),
    }
)
SOURCE = Path(__file__).resolve()
SOURCE_SHA256 = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
LOCK = Path("/run/homelab-pikvm-transfer.lock")
PENDING = Path("/run/homelab-pikvm-transfer.pending.json")
RECEIPTS = Path("/root/homelab-pikvm-transfer-receipts")
MAX_FILE = 1024 * 1024
MAX_SECONDS = 120
ENVIRONMENT = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
EXCLUSIONS = (
    "address preferred_life_time/valid_life_time remaining values",
    "route expires remaining value",
    "nft counter packets/bytes and element expires remaining values",
    "listener receive/send queues",
)


class Rejected(RuntimeError):
    """A bounded invariant failed; arbitrary diagnostic text stays private."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def require_phase(phase: Phase) -> None:
    if type(phase) is not Phase or PROFILES.get(phase.name) is not phase:
        raise Rejected("explicit fixed immutable phase required")


def phase_record(phase: Phase) -> dict[str, Any]:
    require_phase(phase)
    policy = {
        "phase": phase.name,
        "client": phase.client,
        "server": SERVER,
        "interface": INTERFACE,
        "ports": sorted(PORTS),
        "members": [
            {"name": member.name, "size": member.size, "sha256": member.sha256}
            for member in phase.members
        ],
        "firewall": "fixed-source-allow-and-destination-deny-v1",
    }
    return {**policy, "policy_sha256": digest(canonical(policy))}


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def unchanged_source() -> None:
    if digest(SOURCE.read_bytes()) != SOURCE_SHA256:
        raise Rejected("source changed")


def namespace(path: str = "/proc/self/ns/net") -> str:
    value = os.readlink(path)
    if re.fullmatch(r"net:\[[0-9]+\]", value) is None:
        raise Rejected("namespace identity")
    return value


def mount_namespace() -> str:
    value = os.readlink("/proc/self/ns/mnt")
    if re.fullmatch(r"mnt:\[[0-9]+\]", value) is None:
        raise Rejected("mount namespace identity")
    return value


def normalize(value: Any, context: str = "") -> Any:
    if isinstance(value, dict):
        return {
            key: normalize(item, key)
            for key, item in value.items()
            if not (
                context == "addr_info"
                and key in {"preferred_life_time", "valid_life_time"}
            )
            and not (context in {"route", "elem"} and key == "expires")
            and not (context == "counter" and key in {"packets", "bytes"})
        }
    if isinstance(value, list):
        return [normalize(item, context) for item in value]
    return value


def udp_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[0] not in {"UNCONN", "ESTAB"}:
            raise Rejected("UDP socket shape")
        if not all(field.isdecimal() for field in fields[1:3]):
            raise Rejected("UDP socket queues")
        for endpoint in fields[3:]:
            if ":" not in endpoint:
                raise Rejected("UDP endpoint shape")
            host, port = endpoint.rsplit(":", 1)
            if port != "*" and (not port.isdecimal() or not 0 <= int(port) <= 65535):
                raise Rejected("UDP endpoint port")
            if host != "*":
                try:
                    ipaddress.ip_address(host.removeprefix("[").removesuffix("]"))
                except ValueError as error:
                    raise Rejected("UDP endpoint address") from error
        rows.append([fields[0], *fields[3:]])
    return sorted(rows)


def network_signature(snapshot: dict[str, Any]) -> dict[str, Any]:
    value = {
        key: normalize(snapshot[key], "route" if key.startswith("routes") else "")
        for key in ("namespace", "links", "addresses", "routes4", "routes6", "nftables")
    }
    rows = []
    value["udp_sockets"] = udp_rows(snapshot["udp_sockets"])
    value["phase_profile"] = snapshot["phase_profile"]
    for line in snapshot["listeners"].splitlines():
        fields = line.split()
        if len(fields) < 6 or not fields[2].isdigit() or not fields[3].isdigit():
            raise Rejected("listener shape")
        rows.append([*fields[:2], *fields[4:]])
    value["listeners"] = sorted(rows)
    return value


def execute(argv: list[str], text: str | None = None) -> str:
    result = subprocess.run(
        argv,
        input=text,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
        env=ENVIRONMENT,
    )
    if (
        result.returncode
        or len(result.stdout) > 8 * MAX_FILE
        or len(result.stderr) > MAX_FILE
    ):
        raise Rejected("bounded command failed")
    return result.stdout


def snapshot(phase: Phase) -> dict[str, Any]:
    require_phase(phase)
    account = pwd.getpwnam("nobody")
    binary = Path("/usr/bin/dnsmasq")
    if not binary.exists():
        binary = Path("/usr/sbin/dnsmasq")
    return {
        "observed_at": timestamp(),
        "phase_profile": phase_record(phase),
        "namespace": namespace(),
        "links": json.loads(execute(["ip", "-j", "-d", "link", "show"])),
        "addresses": json.loads(execute(["ip", "-j", "address", "show"])),
        "routes4": json.loads(
            execute(["ip", "-j", "-4", "route", "show", "table", "all"])
        ),
        "routes6": json.loads(
            execute(["ip", "-j", "-6", "route", "show", "table", "all"])
        ),
        "route_to_client": json.loads(
            execute(["ip", "-j", "-4", "route", "get", phase.client])
        ),
        "listeners": execute(["ss", "-H", "-lntup"]),
        "udp_sockets": execute(["ss", "-H", "-uan"]),
        "nftables": json.loads(execute(["nft", "-j", "list", "ruleset"])),
        "nobody": [account.pw_uid, account.pw_gid],
        "dnsmasq": str(binary.resolve()),
        "dnsmasq_sha256": digest(binary.read_bytes()),
        "dnsmasq_version": execute([str(binary), "--version"]),
        "mounts": Path("/proc/self/mountinfo").read_text(),
        "run_space": list(os.statvfs("/run")),
    }


def table_name(token: str) -> str:
    if re.fullmatch(r"[0-9a-f]{32}", token) is None:
        raise Rejected("job token")
    return "homelab_pikvm_transfer_" + token


def firewall_batch(phase: Phase, token: str) -> str:
    require_phase(phase)
    table = table_name(token)
    return (
        f"create table ip {table}\n"
        f"add counter ip {table} allowed\n"
        f"add counter ip {table} denied\n"
        f"add chain ip {table} input {{ type filter hook input priority 0; policy accept; }}\n"
        f'add rule ip {table} input iifname "eth0" ip daddr {SERVER} ip saddr {phase.client} '
        "udp dport { 69, 51200-51207 } counter name allowed accept\n"
        f"add rule ip {table} input ip daddr {SERVER} udp dport {{ 69, 51200-51207 }} "
        "counter name denied drop\n"
    )


def ruleset_entries(value: Any) -> list[dict[str, Any]]:
    if (
        not isinstance(value, dict)
        or set(value) != {"nftables"}
        or not isinstance(value["nftables"], list)
    ):
        raise Rejected("nft shape")
    if any(
        not isinstance(entry, dict) or len(entry) != 1 for entry in value["nftables"]
    ):
        raise Rejected("nft entry shape")
    return value["nftables"]


def reject_collision(ruleset: Any, token: str) -> None:
    table = table_name(token)
    for entry in ruleset_entries(ruleset):
        record = next(iter(entry.values()))
        if (
            isinstance(record, dict)
            and record.get("family") == "ip"
            and record.get("name") == table
        ):
            raise Rejected("table collision")


def table_structure(phase: Phase, value: Any, token: str) -> None:
    """Require the candidate policy, preserving handles in the retained record."""
    require_phase(phase)
    table = table_name(token)
    entries = [entry for entry in ruleset_entries(value) if "metainfo" not in entry]
    kinds = [next(iter(entry)) for entry in entries]
    if kinds != ["table", "counter", "counter", "chain", "rule", "rule"]:
        raise Rejected("installed table member set")
    records = [next(iter(entry.values())) for entry in entries]
    if any(
        not isinstance(item, dict)
        or item.get("family") != "ip"
        or type(item.get("handle")) is not int
        for item in records
    ):
        raise Rejected("installed table identity")
    if records[0].get("name") != table or any(
        item.get("table") != table for item in records[1:]
    ):
        raise Rejected("installed table scope")
    if [records[1].get("name"), records[2].get("name")] != ["allowed", "denied"]:
        raise Rejected("installed counter set")
    chain = records[3]
    if {
        key: item
        for key, item in chain.items()
        if key not in {"family", "table", "handle"}
    } != {
        "name": "input",
        "type": "filter",
        "hook": "input",
        "prio": 0,
        "policy": "accept",
    }:
        raise Rejected("installed chain policy")

    def match(left: Any, right: Any) -> dict[str, Any]:
        return {"match": {"op": "==", "left": left, "right": right}}

    address = {"payload": {"protocol": "ip", "field": "daddr"}}
    ports = {"payload": {"protocol": "udp", "field": "dport"}}
    scope = [
        match(address, SERVER),
        match(ports, {"set": [69, {"range": [51200, 51207]}]}),
    ]
    expected = [
        [
            match({"meta": {"key": "iifname"}}, INTERFACE),
            scope[0],
            match({"payload": {"protocol": "ip", "field": "saddr"}}, phase.client),
            scope[1],
            {"counter": "allowed"},
            {"accept": None},
        ],
        [*scope, {"counter": "denied"}, {"drop": None}],
    ]
    for rule, expressions in zip(records[4:], expected, strict=True):
        if rule.get("chain") != "input" or rule.get("expr") != expressions:
            raise Rejected("installed rule policy")


def preflight(phase: Phase, value: dict[str, Any], token: str) -> None:
    require_phase(phase)
    if value["namespace"] != namespace("/proc/1/ns/net"):
        raise Rejected("host namespace required")
    if value["nobody"] != [NOBODY, NOBODY]:
        raise Rejected("nobody IDs")
    matches = [item for item in value["addresses"] if item.get("ifname") == INTERFACE]
    if len(matches) != 1 or not any(
        item.get("family") == "inet"
        and item.get("local") == SERVER
        and item.get("prefixlen") == 24
        for item in matches[0].get("addr_info", [])
    ):
        raise Rejected("fixed host address")
    if value.get("phase_profile") != phase_record(phase):
        raise Rejected("phase observation binding")
    routes = value["route_to_client"]
    if (
        len(routes) != 1
        or routes[0].get("dst") != phase.client
        or routes[0].get("dev") != INTERFACE
        or routes[0].get("prefsrc") != SERVER
        or routes[0].get("gateway")
    ):
        raise Rejected("direct fixed route")
    for line in value["listeners"].splitlines():
        fields = line.split()
        if len(fields) < 6:
            raise Rejected("listener shape")
        if fields[0] == "udp" and fields[4].rsplit(":", 1)[-1] in {
            str(port) for port in PORTS
        }:
            raise Rejected("occupied UDP port")
    for fields in udp_rows(value["udp_sockets"]):
        if fields[1].rsplit(":", 1)[-1] in {str(port) for port in PORTS}:
            raise Rejected("occupied UDP port")
    reject_collision(value["nftables"], token)
    if (
        "Dnsmasq version 2.93" not in value["dnsmasq_version"]
        or "no-TFTP" in value["dnsmasq_version"]
        or " TFTP " not in value["dnsmasq_version"]
    ):
        raise Rejected("installed dnsmasq capability")
    run_mounts = [
        line.split()
        for line in value["mounts"].splitlines()
        if len(line.split()) > 8 and line.split()[4] == "/run"
    ]
    if len(run_mounts) != 1 or run_mounts[0][run_mounts[0].index("-") + 1] != "tmpfs":
        raise Rejected("volatile staging required")
    if value["run_space"][0] * value["run_space"][4] < 8 * MAX_FILE:
        raise Rejected("staging free space")


def dnsmasq_argv(root: Path, binary: str) -> list[str]:
    if root.parent != Path("/run") or not root.name.startswith(
        "homelab-pikvm-transfer-"
    ):
        raise Rejected("fixed staging parent")
    return [
        binary,
        "--keep-in-foreground",
        "--conf-file=/dev/null",
        "--no-hosts",
        "--no-resolv",
        "--port=0",
        "--bind-interfaces",
        f"--listen-address={SERVER}",
        f"--enable-tftp={INTERFACE}",
        "--tftp-secure",
        f"--tftp-root={root}",
        "--tftp-port-range=51200,51207",
        "--user=nobody",
        "--group=nobody",
        "--log-facility=-",
        "--pid-file=",
    ]


def identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def directory(path: Path, owner: int, mode: int) -> os.stat_result:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != owner
        or info.st_gid != owner
        or stat.S_IMODE(info.st_mode) != mode
    ):
        raise Rejected("directory custody")
    return info


def safe_parents(path: Path) -> None:
    if not path.is_absolute() or ".." in path.parts:
        raise Rejected("absolute custody path")
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise Rejected("parent custody")


def read_private(path: Path, maximum: int = MAX_FILE) -> bytes:
    safe_parents(path)
    directory(path.parent, 0, 0o700)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
            or not 0 < info.st_size <= maximum
        ):
            raise Rejected("private file custody")
        data = os.read(fd, maximum + 1)
        after = os.fstat(fd)
        if (
            (identity(after), after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            != (identity(info), info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            or identity(path.lstat()) != identity(info)
            or len(data) != info.st_size
        ):
            raise Rejected("private file changed")
        return data
    finally:
        os.close(fd)


def write_exclusive(path: Path, data: bytes) -> tuple[int, int]:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as output:
            output.write(data)
            output.flush()
            os.fsync(fd)
        return identity(os.fstat(fd))
    finally:
        os.close(fd)


def validate_payloads(phase: Phase, payloads: dict[str, bytes]) -> None:
    require_phase(phase)
    if set(payloads) != {member.name for member in phase.members}:
        raise Rejected("exact phase member set")
    for member in phase.members:
        data = payloads[member.name]
        if (
            not isinstance(data, bytes)
            or len(data) != member.size
            or digest(data) != member.sha256
            or (member.content is not None and data != member.content)
        ):
            raise Rejected("canonical phase content hash or size")


class Staging:
    def __init__(self, phase: Phase, token: str):
        require_phase(phase)
        self.phase = phase
        table_name(token)
        self.parent = Path("/run") / ("homelab-pikvm-transfer-" + token + "-private")
        self.path = self.parent / "root"
        self.parent_fd: int | None = None
        self.fd: int | None = None
        self.members: dict[str, tuple[int, int]] = {}
        self.handed = False

    def acquire(self, payloads: dict[str, bytes]) -> None:
        validate_payloads(self.phase, payloads)
        safe_parents(self.parent)
        self.parent.mkdir(mode=0o700)
        self.parent_fd = os.open(
            self.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        )
        self.path.mkdir(mode=0o700)
        self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        for name, data in payloads.items():
            fd = os.open(
                name,
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=self.fd,
            )
            try:
                with os.fdopen(fd, "wb", closefd=False) as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(fd)
                os.lseek(fd, 0, os.SEEK_SET)
                if os.read(fd, MAX_FILE + 1) != data:
                    raise Rejected("staged hash")
                os.fchown(fd, NOBODY, NOBODY)
                os.fchmod(fd, 0o400)
                self.members[name] = identity(os.fstat(fd))
            finally:
                os.close(fd)
        self.verify()

    def handoff(self, mount: "ReadOnlyMount") -> None:
        # The bind must be read-only while the source directory remains root
        # 0700. Only then expose traversal, using the retained source FD.
        mount.verify()
        assert self.fd is not None
        os.fchown(self.fd, NOBODY, NOBODY)
        self.handed = True
        self.verify()
        mount.verify()

    def verify(self) -> None:
        if self.parent_fd is None or identity(self.parent.lstat()) != identity(
            os.fstat(self.parent_fd)
        ):
            raise Rejected("private staging parent identity")
        directory(self.parent, 0, 0o700)
        if os.listdir(self.parent_fd) != ["root"]:
            raise Rejected("private staging parent member drift")
        if self.fd is None or identity(self.path.lstat()) != identity(
            os.fstat(self.fd)
        ):
            raise Rejected("staging identity changed")
        directory(self.path, NOBODY if self.handed else 0, 0o700)
        if set(os.listdir(self.fd)) != set(self.members):
            raise Rejected("staging member drift")
        payloads = {}
        for name, expected in self.members.items():
            fd = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd
            )
            try:
                info = os.fstat(fd)
                if (
                    identity(info) != expected
                    or not stat.S_ISREG(info.st_mode)
                    or info.st_nlink != 1
                    or info.st_uid != NOBODY
                    or info.st_gid != NOBODY
                    or stat.S_IMODE(info.st_mode) != 0o400
                ):
                    raise Rejected("staged member drift")
                payloads[name] = os.read(fd, MAX_FILE + 1)
            finally:
                os.close(fd)

        validate_payloads(self.phase, payloads)

    def cleanup(self) -> None:
        if self.fd is None:
            return
        self.verify()
        for name in self.members:
            os.unlink(name, dir_fd=self.fd)
        os.rmdir(self.path)
        os.close(self.fd)
        self.fd = None
        os.rmdir(self.parent)
        assert self.parent_fd is not None
        os.close(self.parent_fd)
        self.parent_fd = None
        if os.path.lexists(self.path):
            raise Rejected("staging remains")


def mount_records(text: str) -> list[dict[str, Any]]:
    def decode(value: str) -> str:
        return re.sub(
            r"\\(040|011|012|134)", lambda match: chr(int(match[1], 8)), value
        )

    result = []
    for line in text.splitlines():
        words = line.split()
        if "-" not in words:
            raise Rejected("mountinfo shape")
        split = words.index("-")
        if (
            split < 6
            or len(words) != split + 4
            or not all(word.isdigit() for word in words[:2])
        ):
            raise Rejected("mountinfo fields")
        result.append(
            {
                "id": int(words[0]),
                "parent": int(words[1]),
                "device": words[2],
                "root": decode(words[3]),
                "target": decode(words[4]),
                "options": sorted(words[5].split(",")),
                "optional": words[6:split],
                "type": words[split + 1],
                "source": decode(words[split + 2]),
                "super_options": sorted(words[split + 3].split(",")),
            }
        )
    if len({item["id"] for item in result}) != len(result):
        raise Rejected("mountinfo duplicate identity")
    return result


class ReadOnlyMount:
    """A single job-created bind target; never adopt or remount an existing target."""

    def __init__(self, token: str, staging: Staging):
        self.path = Path("/run") / ("homelab-pikvm-transfer-" + token + "-serve")
        self.staging = staging
        self.namespace = mount_namespace()
        self.fd: int | None = None
        self.owned: dict[str, Any] | None = None
        self.attempted = False

    def records(self) -> list[dict[str, Any]]:
        if mount_namespace() != self.namespace:
            raise Rejected("mount namespace changed")
        return mount_records(Path("/proc/self/mountinfo").read_text())

    def target(self) -> dict[str, Any]:
        matches = [item for item in self.records() if item["target"] == str(self.path)]
        if len(matches) != 1:
            raise Rejected("owned mount target missing or stacked")
        return matches[0]

    def acquire(self) -> None:
        self.staging.verify()
        assert self.staging.fd is not None
        safe_parents(self.path)
        before = self.records()
        if os.path.lexists(self.path) or any(
            item["target"] == str(self.path) for item in before
        ):
            raise Rejected("mount target collision")
        sources = [
            item
            for item in before
            if self.staging.path.is_relative_to(Path(item["target"]))
        ]
        if not sources:
            raise Rejected("staging source mount missing")
        source = max(sources, key=lambda item: len(item["target"]))
        if source["type"] != "tmpfs":
            raise Rejected("staging source not volatile")
        source_root = str(
            Path(source["root"]) / self.staging.path.relative_to(source["target"])
        )
        self.path.mkdir(mode=0o700)
        self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.attempted = True
        execute(["mount", "--bind", str(self.staging.path), str(self.path)])
        current = self.target()
        if (
            current["id"] in {item["id"] for item in before}
            or any(current[key] != source[key] for key in ("device", "type", "source"))
            or current["root"] != source_root
            or identity(self.path.lstat()) != identity(os.fstat(self.staging.fd))
        ):
            raise Rejected("bind mount source identity")
        self.owned = current
        # Check exact identity immediately before remounting only this new bind.
        self.verify(read_only=False)
        execute(
            [
                "mount",
                "-o",
                "remount,bind,ro,nosuid,nodev,noexec",
                str(self.staging.path),
                str(self.path),
            ]
        )
        final = self.target()
        if {key: value for key, value in current.items() if key != "options"} != {
            key: value for key, value in final.items() if key != "options"
        }:
            self.owned = None
            raise Rejected("mount identity drift during remount")
        self.owned = final
        self.verify()
        self.staging.handoff(self)

    def verify(self, read_only: bool = True) -> None:
        if (
            self.owned is None
            or self.target() != self.owned
            or self.staging.fd is None
            or identity(self.path.lstat()) != identity(os.fstat(self.staging.fd))
        ):
            raise Rejected("owned mount drift")
        if read_only and not {"ro", "nosuid", "nodev", "noexec"}.issubset(
            self.owned["options"]
        ):
            raise Rejected("read-only mount flags missing")

    def cleanup(self) -> None:
        if self.fd is None:
            return
        if self.attempted:
            self.verify(read_only=False)
            execute(["umount", "--", str(self.path)])
            if any(item["target"] == str(self.path) for item in self.records()):
                raise Rejected("owned mount remains")
        if identity(self.path.lstat()) != identity(os.fstat(self.fd)):
            raise Rejected("underlying mountpoint replaced")
        directory(self.path, 0, 0o700)
        os.rmdir(self.path)
        os.close(self.fd)
        self.fd = None


def process_identity(pid: int) -> dict[str, Any]:
    root = Path(f"/proc/{pid}")
    fields = (root / "stat").read_text().rsplit(")", 1)[1].split()
    return {
        "pid": pid,
        "parent": int(fields[1]),
        "starttime": int(fields[19]),
        "exe": os.readlink(root / "exe"),
        "argv": (root / "cmdline").read_bytes().split(b"\0")[:-1],
        "namespace": namespace(str(root / "ns/net")),
    }


def verify_ids(text: str) -> None:
    values = {}
    for field in ("Uid", "Gid", "Groups"):
        matches = re.findall(r"^" + field + r":[ \t]*([^\r\n]*)$", text, re.M)
        if len(matches) != 1 or (
            matches[0].strip()
            and re.fullmatch(r"[0-9]+(?:[ \t]+[0-9]+)*", matches[0].strip()) is None
        ):
            raise Rejected("daemon ID shape")
        values[field] = [int(word) for word in matches[0].split()]
    if (
        values["Uid"] != [NOBODY] * 4
        or values["Gid"] != [NOBODY] * 4
        or not set(values["Groups"]).issubset({NOBODY})
    ):
        raise Rejected("daemon privilege drop")


def socket_endpoints(pid: int) -> tuple[set[str], list[tuple[str, int]]]:
    inodes = set()
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        match = re.fullmatch(r"socket:\[([0-9]+)\]", os.readlink(fd))
        if match:
            inodes.add(match[1])
    endpoints = []
    seen = set()
    for family in ("udp", "udp6", "tcp", "tcp6", "raw", "raw6"):
        for line in Path(f"/proc/{pid}/net/{family}").read_text().splitlines()[1:]:
            words = line.split()
            if len(words) < 10 or words[9] not in inodes:
                continue
            if family != "udp":
                raise Rejected("daemon non-IPv4-UDP socket")
            address, port = words[1].split(":")
            endpoints.append(
                (
                    socket.inet_ntop(socket.AF_INET, bytes.fromhex(address)[::-1]),
                    int(port, 16),
                )
            )
            seen.add(words[9])
    # Unix/netlink control descriptors are not network listeners. DNS/TCP/raw
    # descriptors are rejected above; every UDP descriptor is checked by inode.
    return seen, sorted(endpoints)


def verify_endpoints(endpoints: list[tuple[str, int]], initial: bool) -> None:
    if initial and endpoints != [(SERVER, 69)]:
        raise Rejected("initial sole TFTP endpoint")
    if (
        not endpoints
        or (SERVER, 69) not in endpoints
        or any(address != SERVER or port not in PORTS for address, port in endpoints)
    ):
        raise Rejected("daemon endpoint scope")


def parent_death(expected_parent: int) -> None:
    if (
        ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM, 0, 0, 0)
        or os.getppid() != expected_parent
    ):
        raise Rejected("supervisor parent changed")


def interrupted(signum: int, frame: Any) -> NoReturn:
    raise InterruptedError("bounded supervisor interrupted")


@contextmanager
def acquiring() -> Iterator[None]:
    previous = signal.pthread_sigmask(
        signal.SIG_BLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM}
    )
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def reset_child_signals() -> None:
    if ctypes.CDLL(None, use_errno=True).prctl(1, 0, 0, 0, 0):
        raise Rejected("guardian parent-death reset")
    for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGCHLD):
        signal.signal(signum, signal.SIG_DFL)
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_SETMASK, set())


def close_inherited(keep: set[int]) -> None:
    for entry in Path("/proc/self/fd").iterdir():
        descriptor = int(entry.name)
        if descriptor not in keep:
            try:
                os.close(descriptor)
            except OSError:
                # The directory iterator's own descriptor may already be closed.
                if Path(f"/proc/self/fd/{descriptor}").exists():
                    raise


def guardian_admitted(parent_fd: int, deadline: float) -> None:
    if time.monotonic() >= deadline or select.select([parent_fd], [], [], 0)[0]:
        raise Rejected("guardian startup admission expired")


def guardian(
    wire: socket.socket, parent_fd: int, argv: list[str], log_fd: int, deadline: float
) -> NoReturn:
    child = None
    child_fd = None
    status = None
    try:
        reset_child_signals()
        close_inherited({wire.fileno(), parent_fd, log_fd})
        wire.setblocking(False)
        while time.monotonic() < deadline:
            readable, _, _ = select.select([wire, parent_fd], [], [], 0.02)
            if parent_fd in readable:
                os._exit(0)
            if wire in readable:
                if wire.recv(16) != b"START":
                    os._exit(0)
                break
        else:
            os._exit(0)
        guardian_admitted(parent_fd, deadline)
        child = os.fork()
        if child == 0:
            try:
                reset_child_signals()
                signal.signal(signal.SIGPIPE, signal.SIG_DFL)
                null = os.open(os.devnull, os.O_RDONLY)
                os.dup2(null, 0)
                os.dup2(log_fd, 1)
                os.dup2(log_fd, 2)
                close_inherited({0, 1, 2})
                os.execve(argv[0], argv, ENVIRONMENT)
            except BaseException:
                os._exit(127)
        child_fd = os.pidfd_open(child)
        guardian_admitted(parent_fd, deadline)
        wire.sendmsg(
            [str(child).encode()],
            [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [child_fd]))],
        )
        while time.monotonic() < deadline:
            if os.fstat(log_fd).st_size > MAX_FILE:
                raise Rejected("bounded guardian log exceeded")
            observed, status = os.waitpid(child, os.WNOHANG)
            if observed:
                break
            status = None
            readable, _, _ = select.select([wire, parent_fd], [], [], 0.02)
            if parent_fd in readable or (wire in readable and wire.recv(16) == b""):
                break
            if wire in readable:
                raise Rejected("unexpected guardian command")
    except BaseException:
        pass
    finally:
        cleanup_failed = False
        if child is not None and status is None:
            # This is our direct, unreaped child. Even pidfd_open failure cannot
            # allow PID reuse before waitpid releases that ownership.
            for signum in (signal.SIGTERM, signal.SIGKILL):
                try:
                    if child_fd is None:
                        os.kill(child, signum)
                    else:
                        signal.pidfd_send_signal(child_fd, signum)
                except ProcessLookupError:
                    pass
                except OSError:
                    cleanup_failed = True
                stop_deadline = time.monotonic() + 2
                while time.monotonic() < stop_deadline:
                    try:
                        observed, result = os.waitpid(child, os.WNOHANG)
                    except OSError:
                        cleanup_failed = True
                        break
                    if observed:
                        status = result
                        break
                    time.sleep(0.02)
                if status is not None:
                    break
        if cleanup_failed or (child is not None and status is None):
            try:
                wire.send(b"FAIL")
            except OSError:
                pass
        if child is not None and status is None:
            # Keep the unreaped direct child and its birth handle. A kernel
            # task that has not exited cannot be declared cleaned up.
            while status is None:
                try:
                    _, status = os.waitpid(child, 0)
                except ChildProcessError:
                    os._exit(1)
                except OSError:
                    time.sleep(0.02)
        if status is not None and not cleanup_failed:
            try:
                wire.send(str(os.waitstatus_to_exitcode(status)).encode())
            except OSError:
                pass
        os._exit(0 if status is not None and not cleanup_failed else 1)


class GuardedChild:
    def __init__(self, argv: list[str], log: Any, seconds: int):
        self.argv = argv
        self.pid = 0
        self.pidfd: int | None = None
        self.birth: dict[str, Any] | None = None
        self.returncode: int | None = None
        self.guard_status: int | None = None
        self.guard_fd: int | None = None
        self.guard_pid = 0
        self.guard_identity: dict[str, Any] | None = None
        self.log = log
        self.seconds = seconds
        self.wire, self.other = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)

    def launch(self) -> None:
        deadline = time.monotonic() + self.seconds + 7
        other = self.other
        try:
            parent_fd = os.pidfd_open(os.getpid())
        except BaseException:
            self.close()
            raise
        try:
            self.guard_pid = os.fork()
        except BaseException:
            os.close(parent_fd)
            other.close()
            self.wire.close()
            raise
        if self.guard_pid == 0:
            self.wire.close()
            guardian(
                other,
                parent_fd,
                self.argv,
                self.log.fileno(),
                deadline,
            )
        other.close()
        os.close(parent_fd)
        try:
            self.guard_fd = os.pidfd_open(self.guard_pid)
            self.guard_identity = process_identity(self.guard_pid)
            self.wire.send(b"START")
            self.wire.settimeout(3)
            try:
                data, ancillary, flags, _ = self.wire.recvmsg(
                    32, socket.CMSG_SPACE(4), socket.MSG_CMSG_CLOEXEC
                )
            except OSError:
                raise Rejected("guardian birth protocol unavailable") from None
            descriptors = array.array("i")
            try:
                invalid = False
                for level, kind, value in ancillary:
                    if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                        descriptors.frombytes(value)
                    else:
                        invalid = True
                if invalid or len(descriptors) != 1:
                    raise Rejected("guardian handle protocol")
            except BaseException:
                for descriptor in descriptors:
                    os.close(descriptor)
                raise
            self.pidfd = descriptors[0]
            if flags & ~socket.MSG_CMSG_CLOEXEC or not re.fullmatch(
                rb"[1-9][0-9]{0,9}", data
            ):
                raise Rejected("guardian birth protocol")
            self.pid = int(data)
            if (
                f"Pid:\t{self.pid}\n"
                not in Path(f"/proc/self/fdinfo/{self.pidfd}").read_text()
            ):
                raise Rejected("guardian birth handle mismatch")
            stat_fields = (
                Path(f"/proc/{self.pid}/stat").read_text().rsplit(")", 1)[1].split()
            )
            self.birth = {
                "pid": self.pid,
                "starttime": int(stat_fields[19]),
                "parent": int(stat_fields[1]),
            }
            if self.birth["parent"] != self.guard_pid:
                raise Rejected("guardian direct-child binding")
            self.wire.setblocking(False)
            self.verify_guard()
        except BaseException:
            self.wire.close()
            if self.pidfd is not None:
                os.close(self.pidfd)
                self.pidfd = None
            self.reap_guard(5)
            raise

    def reap_guard(self, timeout: float) -> None:
        if self.guard_pid == 0 or self.guard_status is not None:
            return
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            pid, result = os.waitpid(self.guard_pid, os.WNOHANG)
            if pid:
                self.guard_status = result
                return
            time.sleep(0.02)
        raise Rejected("guardian child exit unproven")

    def evidence(self) -> dict[str, Any]:
        guard = self.guard_identity
        return {
            "guardian": None
            if guard is None
            else {
                **guard,
                "argv": [
                    item.decode("utf-8", "surrogateescape") for item in guard["argv"]
                ],
            },
            "daemon_birth": self.birth,
            "daemon_pid": self.pid,
            "child_exit_proven": self.returncode is not None and self.guard_status == 0,
        }

    def verify_guard(self) -> None:
        if self.guard_fd is None or select.select([self.guard_fd], [], [], 0)[0]:
            raise Rejected("guardian lifetime lost")
        if process_identity(self.guard_pid) != self.guard_identity:
            raise Rejected("guardian identity drift")

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        try:
            data = self.wire.recv(32)
        except BlockingIOError:
            try:
                self.verify_guard()
            except (Rejected, OSError):
                # Exit notification precedes guardian exit. Re-read after a
                # racing liveness observation before rejecting a missing proof.
                try:
                    data = self.wire.recv(32)
                except BlockingIOError:
                    raise Rejected("guardian lifetime lost") from None
            else:
                return None
        if not re.fullmatch(rb"-?[0-9]{1,3}", data):
            raise Rejected("guardian exit protocol")
        self.returncode = int(data)
        return self.returncode

    def wait(self, timeout: float) -> int:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = self.poll()
            if result is not None:
                if self.guard_status is not None:
                    if self.guard_status != 0:
                        raise Rejected("guardian cleanup failed")
                    return result
                pid, status = os.waitpid(self.guard_pid, os.WNOHANG)
                if pid:
                    self.guard_status = status
                    if status != 0:
                        raise Rejected("guardian cleanup failed")
                    return result
            time.sleep(0.02)
        raise subprocess.TimeoutExpired(self.argv, timeout)

    def close(self) -> None:
        self.other.close()
        self.wire.close()
        if self.guard_fd is not None:
            os.close(self.guard_fd)
            self.guard_fd = None
        if self.pidfd is not None:
            os.close(self.pidfd)
            self.pidfd = None


class Daemon:
    def __init__(
        self, argv: list[str], log: Any, host_namespace: str, seconds: int = MAX_SECONDS
    ):
        self.seconds = seconds
        self.argv = argv
        self.log = log
        self.namespace = host_namespace
        self.process: subprocess.Popen[bytes] | GuardedChild | None = None
        self.pidfd: int | None = None
        self.owned: dict[str, Any] | None = None
        self.inodes: set[str] = set()
        self.children_observed = False

    def start(self) -> None:
        deadline = time.monotonic() + 3
        self.process = GuardedChild(self.argv, self.log, self.seconds)
        try:
            self.process.launch()
        finally:
            self.pidfd = self.process.pidfd
        parent = self.process.guard_pid
        # Capture the executable identity after exec, never use a pre-exec PID
        # observation as permission to signal a later unrelated process.
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise Rejected("daemon startup failed")
            current = process_identity(self.process.pid)
            if (
                current["exe"] == self.argv[0]
                and current["argv"] == [item.encode() for item in self.argv]
                and current["parent"] == parent
                and current["namespace"] == self.namespace
            ):
                self.owned = current
                try:
                    self.verify(initial=True)
                    return
                except Rejected:
                    pass
            time.sleep(0.02)
        raise Rejected("daemon startup ownership or endpoint")

    def verify(self, initial: bool = False) -> None:
        if (
            self.process is None
            or self.process.poll() is not None
            or self.owned is None
            or process_identity(self.process.pid) != self.owned
        ):
            raise Rejected("daemon process ownership changed")
        if (
            Path(f"/proc/{self.process.pid}/task/{self.process.pid}/children")
            .read_text()
            .strip()
        ):
            self.children_observed = True
            raise Rejected("unexpected daemon children")
        verify_ids(Path(f"/proc/{self.process.pid}/status").read_text())
        inodes, endpoints = socket_endpoints(self.process.pid)
        verify_endpoints(endpoints, initial)
        self.inodes.update(inodes)

    def stop(self) -> None:
        if self.process is None:
            return
        try:
            if isinstance(self.process, GuardedChild) and self.process.pid == 0:
                self.process.wire.close()
                self.process.reap_guard(5)
                if self.process.guard_status not in (None, 0):
                    raise Rejected("guardian startup cleanup failed")
                return
            if self.process.poll() is None:
                # The retained birth pidfd cannot address a reused PID.
                if self.pidfd is None:
                    raise Rejected("daemon retained handle missing")
                if (
                    self.owned is not None
                    and process_identity(self.process.pid) != self.owned
                ):
                    raise Rejected("daemon identity drift before stop")
                if (
                    Path(f"/proc/{self.process.pid}/task/{self.process.pid}/children")
                    .read_text()
                    .strip()
                ):
                    self.children_observed = True
                for signum in (signal.SIGTERM, signal.SIGKILL):
                    signal.pidfd_send_signal(self.pidfd, signum)
                    try:
                        self.process.wait(timeout=2)
                        break
                    except subprocess.TimeoutExpired:
                        if (
                            self.owned is not None
                            and process_identity(self.process.pid) != self.owned
                        ):
                            raise Rejected("daemon identity drift before escalation")
                else:
                    raise Rejected("daemon stop deadline")
            if isinstance(self.process, GuardedChild):
                self.process.wait(timeout=2)
            if self.children_observed:
                raise Rejected("unexpected children require ownership review")
            for family in ("udp", "udp6", "tcp", "tcp6"):
                rows = Path(f"/proc/self/net/{family}").read_text().splitlines()[1:]
                if any(
                    len(row.split()) >= 10 and row.split()[9] in self.inodes
                    for row in rows
                ):
                    raise Rejected("owned socket remains")
        finally:
            if self.pidfd is not None:
                os.close(self.pidfd)
                self.pidfd = None
                if isinstance(self.process, GuardedChild):
                    self.process.pidfd = None
            if isinstance(self.process, GuardedChild):
                self.process.close()


class Firewall:
    def __init__(self, phase: Phase, token: str, host_namespace: str):
        require_phase(phase)
        self.phase = phase
        self.token = token
        self.table = table_name(token)
        self.namespace = host_namespace
        self.owned: Any = None
        self.attempted = False

    def observe(self) -> Any:
        return normalize(
            json.loads(execute(["nft", "-j", "list", "table", "ip", self.table]))
        )

    def install(self) -> None:
        reject_collision(
            json.loads(execute(["nft", "-j", "list", "ruleset"])), self.token
        )
        execute(["nft", "-c", "-f", "-"], firewall_batch(self.phase, self.token))
        reject_collision(
            json.loads(execute(["nft", "-j", "list", "ruleset"])), self.token
        )
        self.attempted = True
        execute(["nft", "-f", "-"], firewall_batch(self.phase, self.token))
        self.owned = self.observe()
        try:
            table_structure(self.phase, self.owned, self.token)
        except Rejected:
            self.owned = None
            raise

    def verify(self) -> None:
        if (
            namespace() != self.namespace
            or self.owned is None
            or self.observe() != self.owned
        ):
            raise Rejected("owned table drift")

    def cleanup(self) -> None:
        if not self.attempted:
            return
        self.verify()
        execute(["nft", "delete", "table", "ip", self.table])
        rules = json.loads(execute(["nft", "-j", "list", "ruleset"]))
        reject_collision(rules, self.token)


class Journal:
    """Fixed job-local lock and pending record, separate from switch persistence."""

    def __init__(self, phase: Phase, token: str):
        require_phase(phase)
        self.phase = phase
        self.token = token
        self.fd: int | None = None
        self.pending_identity: tuple[int, int] | None = None
        self.pending_sha256: str | None = None
        self.runtime: Path | None = None
        self.runtime_identity: tuple[int, int] | None = None
        self.sequence = 0

    def acquire(self) -> None:
        safe_parents(LOCK)
        self.fd = os.open(
            LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
        )
        info = os.fstat(self.fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
            or identity(LOCK.lstat()) != identity(info)
        ):
            raise Rejected("job lock custody")
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Rejected("concurrent LAN job") from error
        if os.path.lexists(PENDING):
            raise Rejected("pending LAN job")
        safe_parents(RECEIPTS)
        if not RECEIPTS.exists():
            RECEIPTS.mkdir(mode=0o700)
        directory(RECEIPTS, 0, 0o700)
        self.runtime = RECEIPTS / self.token
        self.runtime.mkdir(mode=0o700)
        self.runtime_identity = identity(directory(self.runtime, 0, 0o700))
        pending_data = canonical(
            {
                "schema": 1,
                "job": self.token,
                "source_sha256": SOURCE_SHA256,
                "phase_profile": phase_record(self.phase),
                "private_runtime": str(self.runtime),
                "created_at": timestamp(),
                "orphan_requires_ownership_review": True,
            }
        )
        self.pending_identity = write_exclusive(PENDING, pending_data)
        self.pending_sha256 = digest(pending_data)
        self.event("acquired", {})

    def event(self, stage: str, value: Any) -> None:
        if (
            self.runtime is None
            or identity(directory(self.runtime, 0, 0o700)) != self.runtime_identity
        ):
            raise Rejected("receipt custody changed")
        self.sequence += 1
        write_exclusive(
            self.runtime / f"{self.sequence:03d}-{stage}.json",
            canonical(
                {
                    "schema": 1,
                    "observed_at": timestamp(),
                    "source_sha256": SOURCE_SHA256,
                    "phase_profile": phase_record(self.phase),
                    "job": self.token,
                    "stage": stage,
                    "value": value,
                }
            ),
        )
        fd = os.open(self.runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def finish(self) -> None:
        if (
            self.pending_identity is None
            or identity(PENDING.lstat()) != self.pending_identity
        ):
            raise Rejected("pending identity changed")
        fd = os.open(PENDING, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if (
                identity(info) != self.pending_identity
                or info.st_uid != 0
                or info.st_gid != 0
                or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600
                or digest(os.read(fd, 16385)) != self.pending_sha256
            ):
                raise Rejected("pending content or custody changed")
        finally:
            os.close(fd)
        os.unlink(PENDING)

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def admission() -> NoReturn:
    raise Rejected(
        "owning recovery controller integration and evidence protocol missing"
    )


def supervise(
    phase: Phase, token: str, payloads: dict[str, bytes], seconds: int = MAX_SECONDS
) -> dict[str, Any]:
    """Prepared lifecycle for future controller integration; not publicly admitted.

    The controller must freeze and enforce recovery/window/serial/policy facts
    before calling this function. No controller currently has this authority.
    This function never transmits a TFTP request or switch command.
    """
    require_phase(phase)
    if os.geteuid() != 0 or type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS:
        raise Rejected("root and bounded local deadline required")
    unchanged_source()
    table_name(token)
    validate_payloads(phase, payloads)
    before = snapshot(phase)
    preflight(phase, before, token)
    journal = Journal(phase, token)
    staging = Staging(phase, token)
    mount = ReadOnlyMount(token, staging)
    firewall = Firewall(phase, token, before["namespace"])
    daemon = None
    failure = None
    stage = "lock"
    cleanup = {
        "daemon": "not_acquired",
        "firewall": "not_acquired",
        "mount": "not_acquired",
        "staging": "not_acquired",
        "host": "not_verified",
    }
    old_handlers = {
        number: signal.signal(number, interrupted)
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM)
    }
    try:
        parent_death(os.getppid())
        with acquiring():
            journal.acquire()
        fresh = snapshot(phase)
        preflight(phase, fresh, token)
        if (
            network_signature(fresh) != network_signature(before)
            or fresh["dnsmasq_sha256"] != before["dnsmasq_sha256"]
        ):
            raise Rejected("pre-acquisition host drift")
        journal.event("phase-profile", phase_record(phase))
        journal.event("before", before)
        stage = "staging"
        journal.event("staging-intent", {"path": str(staging.path)})
        with acquiring():
            staging.acquire(payloads)
        assert staging.fd is not None
        journal.event(
            "staged",
            {"identity": identity(os.fstat(staging.fd)), "members": staging.members},
        )
        stage = "read-only-mount"
        journal.event(
            "mount-intent",
            {
                "source": str(staging.path),
                "target": str(mount.path),
                "namespace": mount.namespace,
            },
        )
        with acquiring():
            mount.acquire()
        journal.event("mount-acquired", mount.owned)
        assert journal.runtime is not None
        logpath = journal.runtime / "daemon.log"
        logfd = os.open(
            logpath, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
        )
        with os.fdopen(logfd, "wb") as log:
            argv = dnsmasq_argv(mount.path, before["dnsmasq"])
            stage = "dnsmasq-syntax"
            execute([*argv, "--test"])
            stage = "firewall"
            unchanged_source()
            journal.event(
                "firewall-intent",
                {"table": firewall.table, "namespace": firewall.namespace},
            )
            with acquiring():
                firewall.install()
            journal.event("firewall-acquired", firewall.owned)
            stage = "daemon"
            journal.event("daemon-intent", {"argv": argv})
            daemon = Daemon(argv, log, before["namespace"], seconds)
            with acquiring():
                daemon.start()
            assert daemon.owned is not None
            journal.event(
                "daemon-acquired",
                {
                    **daemon.owned,
                    "argv": argv,
                    "socket_inodes": sorted(daemon.inodes),
                    "guardian": daemon.process.evidence()
                    if isinstance(daemon.process, GuardedChild)
                    else None,
                },
            )
            stage = "supervision"
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if os.fstat(log.fileno()).st_size > MAX_FILE:
                    raise Rejected("bounded daemon log exceeded")
                unchanged_source()
                daemon.verify()
                firewall.verify()
                staging.verify()
                mount.verify()
                time.sleep(0.1)
    except (Exception, KeyboardInterrupt) as error:
        failure = type(error).__name__
    finally:
        for number in old_handlers:
            signal.signal(number, signal.SIG_IGN)
        try:
            try:
                if daemon is not None:
                    daemon.stop()
                    cleanup["daemon"] = "verified"
            except Exception:
                cleanup["daemon"] = "failed"
            try:
                if cleanup["daemon"] != "failed":
                    firewall.cleanup()
                    cleanup["firewall"] = (
                        "verified" if firewall.attempted else "not_acquired"
                    )
            except Exception:
                cleanup["firewall"] = "failed"
            try:
                if cleanup["daemon"] != "failed":
                    mount.cleanup()
                    cleanup["mount"] = "verified" if mount.attempted else "not_acquired"
            except Exception:
                cleanup["mount"] = "failed"
            try:
                if cleanup["daemon"] != "failed" and cleanup["mount"] != "failed":
                    staging.cleanup()
                    cleanup["staging"] = (
                        "verified" if staging.members else "not_acquired"
                    )
            except Exception:
                cleanup["staging"] = "failed"
            try:
                after = snapshot(phase)
                journal.event("after", after)
                if network_signature(before) != network_signature(after):
                    raise Rejected("host network drift")
                if before["mounts"] != after["mounts"]:
                    raise Rejected("host mount drift")
                cleanup["host"] = "verified"
            except Exception:
                cleanup["host"] = "failed"
            if journal.pending_identity is not None:
                journal.event(
                    "result",
                    {
                        "failure_type": failure,
                        "failure_stage": stage,
                        "cleanup": cleanup,
                        "normalization_exclusions": EXCLUSIONS,
                        "actual_LAN_acceptance": False,
                        "independent_daemon_parent_death_verified": False,
                        "guardian": daemon.process.evidence()
                        if daemon is not None
                        and isinstance(daemon.process, GuardedChild)
                        else None,
                    },
                )
                if failure is None and all(
                    value in {"verified", "not_acquired"} for value in cleanup.values()
                ):
                    journal.finish()
        finally:
            journal.close()
            if staging.fd is not None:
                os.close(staging.fd)
                staging.fd = None
            for descriptor in (staging.parent_fd, mount.fd):
                if descriptor is not None:
                    os.close(descriptor)
            for number, handler in old_handlers.items():
                signal.signal(number, handler)
    if failure is not None or any(value == "failed" for value in cleanup.values()):
        raise Rejected("LAN candidate failed; pending ownership review required")
    return {
        "source_sha256": SOURCE_SHA256,
        "phase_profile": phase_record(phase),
        "job": token,
        "cleanup": cleanup,
        "actual_LAN_acceptance": False,
        "task_7_2_complete": False,
    }


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Rejected("fixed check or serve mode required")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--serve", action="store_true")
    parser.add_argument("--phase", choices=tuple(PROFILES))
    try:
        args = parser.parse_args(argv)
        if args.serve:
            admission()
        if args.phase is None:
            raise Rejected("explicit fixed immutable phase required")
        phase = PROFILES[args.phase]
        unchanged_source()
        if os.geteuid() != 0:
            raise Rejected("root required for complete read-only host observations")
        before = snapshot(phase)
        preflight(phase, before, "0" * 32)
        print(
            json.dumps(
                {
                    "schema": 1,
                    "mode": "check",
                    "phase_profile": phase_record(phase),
                    "observed_at": before["observed_at"],
                    "source_sha256": SOURCE_SHA256,
                    "host_observation_sha256": digest(canonical(before)),
                    "host_observation": before,
                    "dnsmasq_sha256": before["dnsmasq_sha256"],
                    "read_only_preflight_passed": True,
                    "serving_admitted": False,
                    "controller_integrated": False,
                    "actual_LAN_acceptance": False,
                    "task_7_2_complete": False,
                },
                sort_keys=True,
            )
        )
        return 0
    except (Exception, KeyboardInterrupt) as error:
        reason = str(error) if isinstance(error, Rejected) else type(error).__name__
        print(
            json.dumps(
                {
                    "schema": 1,
                    "source_sha256": SOURCE_SHA256,
                    "failure": reason,
                    "serving_admitted": False,
                    "actual_LAN_acceptance": False,
                    "task_7_2_complete": False,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
