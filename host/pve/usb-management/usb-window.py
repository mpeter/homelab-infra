#!/usr/bin/env python3
"""Fixed pve USB management maintenance mechanics; external recovery/traffic gates remain operator-owned.

Run stage from the reviewed directory as root on pve. Thereafter run the staged
script: rehearse, arm, apply, verify, rollback, disarm, status. Hold the privileged
independent ttyS0 console and verify USB termination, address reservation and independent rescue before apply. Disarm
only after fresh workstation management and representative guest traffic pass.
This script cannot verify those external facts or authorize the maintenance.
"""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import ipaddress
import json
import os
import re
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
import tempfile
from types import ModuleType
import time
from typing import Any, Callable, Iterator

sys.dont_write_bytecode = True

STAGE = Path("/var/lib/r720-usb-management-window")
ROOT = Path("/")
FILES = (
    "usb-window.py",
    "check-usb-window.py",
    "preflight.py",
    "verify.py",
    "check-bond.py",
    "interfaces",
    "interfaces.baseline",
)
TIMER = "r720-usb-management-rollback"
REHEARSAL = "r720-usb-management-rehearsal"
APPLY = "r720-usb-management-apply"
RELOAD_SECONDS = 45
LOCK_SECONDS = 190
GATES = (
    "External gates are NOT verified here: hold privileged independent ttyS0 "
    "recovery; verify USB termination/address ownership before apply; verify fresh "
    "workstation management and representative guest traffic before disarm."
)


class Rejected(ValueError):
    """Mechanical maintenance gate failed; reconcile through the held console."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Rejected(message)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def regular(path: Path) -> tuple[bytes, os.stat_result]:
    require(not path.is_symlink(), f"symlink file: {path}")
    for parent in path.parents:
        require(not parent.is_symlink(), f"symlink ancestor: {parent}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOATIME)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode), f"not a regular file: {path}")
        data = stream.read()
        current = path.lstat()
        require(
            (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size)
            == (current.st_dev, current.st_ino, current.st_mtime_ns, current.st_size),
            f"file changed while reading: {path}",
        )
        return data, info


def run(argv: list[str], timeout: int = 15) -> str:
    binaries = {
        "systemctl": "/usr/bin/systemctl",
        "systemd-run": "/usr/bin/systemd-run",
        "ip": "/usr/sbin/ip",
        "ping": "/usr/bin/ping",
        "busctl": "/usr/bin/busctl",
    }
    argv = [binaries.get(argv[0], argv[0]), *argv[1:]]
    result = subprocess.run(
        argv, capture_output=True, text=True, timeout=timeout, check=False
    )
    require(
        result.returncode == 0, f"command failed: {argv[0]}: {result.stderr.strip()}"
    )
    return result.stdout


def trusted_sources(directory: Path) -> None:
    for parent in (directory, *directory.parents):
        info = parent.lstat()
        require(
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == 0
            and not stat.S_IMODE(info.st_mode) & 0o022,
            "source ancestor ownership/mode unsafe: " + str(parent),
        )
    for name in FILES:
        _, info = regular(directory / name)
        require(
            info.st_uid == 0 and not stat.S_IMODE(info.st_mode) & 0o022,
            "source ownership/mode unsafe: " + name,
        )


def checker(directory: Path, expected: dict[str, bytes] | None = None) -> Any:
    trusted_sources(directory)
    require(
        not (directory / "__pycache__").exists()
        and not (directory / "__pycache__").is_symlink(),
        "checker bytecode cache forbidden",
    )
    names = ("check-bond.py", "preflight.py", "verify.py", "check-usb-window.py")
    sources = {name: regular(directory / name)[0] for name in names}
    if expected is not None:
        require(sources == expected, "checker source changed")
    else:
        receipt = json.loads(regular(STAGE / "receipt.json")[0])
        for name, source in sources.items():
            require(
                digest(source) == receipt["sha256"][name], "checker hash drift: " + name
            )
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    module = ModuleType("fixed_usb_window_check")
    module.__file__ = str(directory / "check-usb-window.py")
    exec(
        compile(sources["check-usb-window.py"], module.__file__, "exec"),
        module.__dict__,
    )
    return module


def bounded_check(phase: str, before: dict[str, Any] | None = None) -> dict[str, Any]:
    # The aggregate budget includes every checker command, not just each query.
    process = subprocess.Popen(
        ["/usr/bin/python3", "-I", str(STAGE / "usb-window.py"), "_check", phase],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        output, error = process.communicate(json.dumps(before).encode(), timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate(timeout=5)
        raise Rejected("aggregate checker budget exceeded; runtime uncertain") from None
    require(process.returncode == 0, "host checker failed: " + error.decode().strip())
    result: dict[str, Any] = json.loads(output)
    return result


def atomic(
    path: Path,
    data: bytes,
    metadata: dict[str, Any] | None = None,
    before_replace: Callable[[Path], None] | None = None,
) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".usb-management-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            if metadata:
                os.fchown(stream.fileno(), metadata["uid"], metadata["gid"])
                os.fchmod(stream.fileno(), metadata["mode"])
                for name, value in metadata["xattrs"].items():
                    os.setxattr(stream.fileno(), name, bytes.fromhex(value))
                os.utime(
                    stream.fileno(), ns=(metadata["atime_ns"], metadata["mtime_ns"])
                )
            else:
                os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        if before_replace:
            before_replace(Path(temporary))
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def save(receipt: dict[str, Any]) -> None:
    atomic(STAGE / "receipt.json", (json.dumps(receipt, indent=2) + "\n").encode())


def load() -> dict[str, Any]:
    info = STAGE.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and stat.S_IMODE(info.st_mode) == 0o700,
        "private stage ownership/mode drift",
    )
    data, info = regular(STAGE / "receipt.json")
    require(
        info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600,
        "receipt metadata drift",
    )
    receipt: dict[str, Any] = json.loads(data)
    for name in FILES:
        content, info = regular(STAGE / name)
        require(
            info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600,
            f"staged metadata drift: {name}",
        )
        require(
            digest(content) == receipt["sha256"][name], f"staged hash drift: {name}"
        )
    require(
        digest(regular(Path(__file__).absolute())[0])
        == receipt["sha256"]["usb-window.py"],
        "executing source hash drift",
    )
    require(
        receipt["boot_id"]
        == (ROOT / "proc/sys/kernel/random/boot_id").read_text().strip(),
        "host rebooted; reconcile maintenance window",
    )
    return receipt


@contextmanager
def locked() -> Iterator[None]:
    # This lock serializes only our workers, never Proxmox or manual writers.
    info = STAGE.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == 0
        and stat.S_IMODE(info.st_mode) == 0o700,
        "private stage unavailable",
    )
    fd = os.open(STAGE / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + LOCK_SECONDS
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(
                    time.monotonic() < deadline, "task worker lock timed out; reconcile"
                )
                time.sleep(0.1)
        yield
    finally:
        os.close(fd)


def guests(directory: Path, module: Any = None) -> dict[str, Any]:
    # JSON normalizes the checker's inode tuples to the receipt representation.
    result: dict[str, Any] = json.loads(
        json.dumps((module or checker(directory)).bond.guest_snapshot(ROOT))
    )
    return result


def guards(receipt: dict[str, Any]) -> bytes:
    source = ROOT / "etc/network/interfaces"
    content, info = regular(source)
    require(
        [info.st_dev, info.st_ino]
        in [receipt["installed_identity"], receipt.get("replacement_identity")],
        "installed interfaces replaced by another writer",
    )
    require(
        info.st_uid == receipt["metadata"]["uid"]
        and info.st_gid == receipt["metadata"]["gid"]
        and stat.S_IMODE(info.st_mode) == receipt["metadata"]["mode"]
        and info.st_mtime_ns == receipt["metadata"]["mtime_ns"],
        "installed interfaces metadata drift",
    )
    require(
        {name: os.getxattr(source, name).hex() for name in os.listxattr(source)}
        == receipt["metadata"]["xattrs"],
        "installed interfaces extended metadata drift",
    )
    pending = ROOT / "etc/network/interfaces.new"
    require(
        not pending.exists() and not pending.is_symlink(), "pending interfaces file"
    )
    included = ROOT / "etc/network/interfaces.d"
    require(
        not included.is_symlink()
        and included.is_dir()
        and not list(included.iterdir()),
        "interfaces includes drift",
    )
    require(guests(STAGE) == receipt["guests"], "guest snapshot drift")
    require(
        receipt["boot_id"]
        == (ROOT / "proc/sys/kernel/random/boot_id").read_text().strip(),
        "boot drift",
    )
    backup, backup_info = regular(STAGE / "baseline.backup")
    require(backup == regular(STAGE / "interfaces.baseline")[0], "backup bytes drift")
    require(
        backup_info.st_uid == receipt["metadata"]["uid"]
        and backup_info.st_gid == receipt["metadata"]["gid"]
        and stat.S_IMODE(backup_info.st_mode) == receipt["metadata"]["mode"]
        and backup_info.st_mtime_ns == receipt["metadata"]["mtime_ns"]
        and backup_info.st_atime_ns == receipt["metadata"]["atime_ns"],
        "backup metadata drift",
    )
    require(
        {
            name: os.getxattr(STAGE / "baseline.backup", name).hex()
            for name in os.listxattr(STAGE / "baseline.backup")
        }
        == receipt["metadata"]["xattrs"],
        "backup extended metadata drift",
    )
    return content


def stage(directory: Path) -> None:
    require(
        not STAGE.exists() and not STAGE.is_symlink(),
        "stage already exists; retain evidence",
    )
    trusted_sources(directory)
    sources = {name: regular(directory / name)[0] for name in FILES}
    require(
        sources["usb-window.py"] == regular(Path(__file__).absolute())[0],
        "source directory does not contain executing source",
    )
    check = checker(
        directory,
        {
            name: sources[name]
            for name in (
                "check-bond.py",
                "preflight.py",
                "verify.py",
                "check-usb-window.py",
            )
        },
    )
    require(
        digest(sources["interfaces.baseline"]) == check.BASELINE_SHA256,
        "baseline hash drift",
    )
    require(
        digest(sources["interfaces"]) == check.CANDIDATE_SHA256, "candidate hash drift"
    )
    source = ROOT / "etc/network/interfaces"
    original, info = regular(source)
    require(info.st_uid == 0, "installed interfaces must be root-owned")
    require(original == sources["interfaces.baseline"], "installed baseline drift")
    require(
        not (ROOT / "etc/network/interfaces.d").is_symlink(),
        "included directory symlink",
    )
    guest_state = guests(directory, check)
    before_check = check.check(sources["interfaces"], "before", ROOT)
    original_ipv6 = ipv6_flag()
    require(original_ipv6 == ("1" if getattr(check, "USB_TO_USB", False) else "0"), "original USB IPv6 policy drift")
    require(
        guests(directory, check) == guest_state, "guest snapshot drift during stage"
    )
    final, final_info = regular(source)
    require(
        final == original
        and (
            final_info.st_dev,
            final_info.st_ino,
            final_info.st_uid,
            final_info.st_gid,
            final_info.st_mode,
            final_info.st_mtime_ns,
        )
        == (
            info.st_dev,
            info.st_ino,
            info.st_uid,
            info.st_gid,
            info.st_mode,
            info.st_mtime_ns,
        ),
        "installed interfaces changed during stage",
    )
    metadata = {
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "atime_ns": info.st_atime_ns,
        "mtime_ns": info.st_mtime_ns,
        "xattrs": {
            name: os.getxattr(source, name).hex() for name in os.listxattr(source)
        },
    }
    require(not STAGE.parent.is_symlink(), "stage parent symlink")
    for name, content in sources.items():
        current, source_info = regular(directory / name)
        require(
            current == content
            and source_info.st_uid == 0
            and not stat.S_IMODE(source_info.st_mode) & 0o022,
            "source changed or ownership/mode unsafe: " + name,
        )
    competing_units()
    STAGE.mkdir(mode=0o700)
    with locked():
        for name, content in sources.items():
            atomic(STAGE / name, content)
        atomic(STAGE / "baseline.backup", original, metadata)
        save(
            {
                "sha256": {name: digest(content) for name, content in sources.items()},
                "metadata": metadata,
                "guests": guest_state,
                "before_check": before_check,
                "original_ipv6": original_ipv6,
                "phase": "staged",
                "installed_identity": [info.st_dev, info.st_ino],
                "boot_id": (ROOT / "proc/sys/kernel/random/boot_id")
                .read_text()
                .strip(),
            }
        )


def arping_capability() -> None:
    result = subprocess.run(
        ["/usr/bin/busybox", "arping", "--help"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    help_text = result.stdout + result.stderr
    require(
        result.returncode == 0
        and bool(help_text.splitlines())
        and help_text.splitlines()[0]
        == "BusyBox v1.37.0 (Debian 1:1.37.0-6+b8) multi-call binary."
        and "Unsolicited ARP mode, update your neighbors" in help_text
        and all(
            option in help_text
            for option in ("-I IFACE", "-s SRC_IP", "-c N", "-w TIMEOUT", "-b")
        ),
        "pinned BusyBox arping capability drift",
    )


def announce(receipt: dict[str, Any], interface: str, baseline: bool = False) -> None:
    expected = regular(
        STAGE / ("interfaces.baseline" if baseline or interface != "nic1" else "interfaces")
    )[0]
    require(guards(receipt) == expected, "announcement configuration drift")
    links = checker(STAGE).preflight.indexed(
        json.loads(run(["ip", "-j", "link", "show"], timeout=5))
    )
    link = links[interface]
    require(
        link.get("mtu") == 1500
        and {"UP", "LOWER_UP"} <= set(link.get("flags", []))
        and link.get("master") is None,
        "announcement interface ownership/carrier drift",
    )
    if interface == "nic1":
        require(
            link.get("address") == checker(STAGE).preflight.USB_MAC,
            "announcement USB MAC drift",
        )
        require(
            str((ROOT / "sys/class/net/nic1/device").resolve())
            == receipt["before_check"]["usb_device_path"],
            "announcement USB path drift",
        )
    else:
        require(interface == "vmbr0", "announcement interface not owned")
    profile = getattr(checker(STAGE), "USB_TO_USB", False)
    management_address = (
        ("192.168.0.190" if baseline else "10.72.10.10")
        if profile else ("192.168.0.190" if interface == "nic1" else "192.168.0.188")
    )
    output = run(
        [
            "/usr/bin/busybox",
            "arping",
            "-U",
            "-b",
            "-I",
            interface,
            "-s",
            management_address,
            "-c",
            "3",
            "-w",
            "5",
            management_address,
        ],
        timeout=7,
    )
    receipt.setdefault("announcements", []).append(
        {
            "interface": interface,
            "returncode": 0,
            "stdout": output,
            "observed_at": time.time(),
        }
    )
    save(receipt)
    lines = output.splitlines()
    # BusyBox 1.37.0 aliases -c and its internal UNICASTING bit. Its
    # broadcast counter is therefore zero; sent counts full sendto writes.
    # -b keeps the destination broadcast even if a response is received.
    require(
        lines.count(
            f"ARPING {management_address} from {management_address} {interface}"
        )
        == 1
        and lines.count("Sent 3 probe(s) (0 broadcast(s))") == 1
        and lines.count("Received 0 response(s) (0 request(s), 0 broadcast(s))") == 1,
        "unsolicited ARP transmission evidence missing",
    )


def competing_units() -> None:
    for prefix in ("r720-bond", "r720-vlan-bridge"):
        for suffix in (
            "rollback.timer",
            "rollback.service",
            "apply.service",
            "rehearsal.timer",
            "rehearsal.service",
        ):
            state = run(
                [
                    "systemctl",
                    "show",
                    prefix + "-" + suffix,
                    "--property=ActiveState",
                    "--value",
                ]
            ).strip()
            require(
                state in ("inactive", "failed", ""),
                "competing maintenance unit: " + prefix + "-" + suffix,
            )


def deadline_ready(receipt: dict[str, Any], reserve: int = 0) -> None:
    now = time.monotonic()
    require(now + reserve < receipt.get("deadline", 0), "rollback deadline reached")
    require(
        int((now + reserve) * 1_000_000) < receipt.get("timer_deadline_us", 0),
        "raw rollback deadline reached",
    )


def ipv6_flag() -> str:
    return (ROOT / "proc/sys/net/ipv6/conf/nic1/disable_ipv6").read_text().strip()


def usb_runtime_admission(receipt: dict[str, Any]) -> bool:
    """Read-only admission before restoration and again before residual cleanup."""
    module = checker(STAGE)
    preflight = module.preflight
    links = preflight.indexed(json.loads(run(["ip", "-j", "link", "show"], timeout=5)))
    usb = links["nic1"]
    require(
        usb.get("address") == preflight.USB_MAC
        and usb.get("mtu") == 1500
        and "master" not in usb,
        "rollback USB identity/ownership drift",
    )
    device = ROOT / "sys/class/net/nic1/device"
    require(
        str(device.resolve()) == receipt["before_check"]["usb_device_path"]
        and device.is_symlink()
        and device.resolve().is_relative_to(ROOT / "sys/devices"),
        "rollback USB device drift",
    )
    require(
        (device / "driver").is_symlink()
        and (device / "driver").resolve().name == "r8152"
        and (device.resolve().parent / "idVendor").read_text().strip() == "0bda"
        and (device.resolve().parent / "idProduct").read_text().strip() == "8153",
        "rollback USB hardware drift",
    )
    addresses = preflight.indexed(
        json.loads(run(["ip", "-j", "address", "show"], timeout=5))
    )["nic1"]["addr_info"]
    owned = []
    for address in addresses:
        if (
            address.get("family") == "inet"
            and address.get("local") in (
                {"192.168.0.190", "10.72.10.10"}
                if getattr(module, "USB_TO_USB", False) else {"192.168.0.190"}
            )
            and address.get("prefixlen") == 24
        ):
            owned.append(address)
        else:
            require(
                address.get("family") == "inet6"
                and address.get("scope") == "link"
                and ipaddress.ip_address(address.get("local", "")).is_link_local,
                "unknown USB address; rollback refused",
            )
    installed = guards(receipt)
    flag = ipv6_flag()
    baseline = regular(STAGE / "interfaces.baseline")[0]
    candidate = regular(STAGE / "interfaces")[0]
    require(installed in (baseline, candidate), "rollback configuration drift")
    if getattr(module, "USB_TO_USB", False):
        require(
            len(owned) <= 2
            and len({address["local"] for address in owned}) == len(owned)
            and flag == "1" and receipt["original_ipv6"] == "1",
            "USB-to-USB rollback IPv6 policy drift",
        )
        return bool(owned)
    expected = "1" if installed == candidate else "0"
    require(
        len(owned) <= 1
        and receipt["original_ipv6"] == "0"
        and (
            flag == expected
            or (
                installed == candidate
                and receipt["phase"] in ("applying", "uncertain")
                and flag == "0"
            )
            or (
                installed == baseline
                and receipt["phase"] == "rolling-back"
                and flag == "1"
            )
        ),
        "rollback original IPv6 policy drift",
    )
    return bool(owned)


def teardown_usb(receipt: dict[str, Any]) -> None:
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
        "teardown baseline drift",
    )
    owned = usb_runtime_admission(receipt)
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
        "teardown configuration changed",
    )
    if getattr(checker(STAGE), "USB_TO_USB", False):
        # ifreload restores baseline address/default; remove only residual candidate.
        addresses = checker(STAGE).preflight.indexed(
            json.loads(run(["ip", "-j", "address", "show"], timeout=5))
        )["nic1"]["addr_info"]
        if any(row.get("local") == "10.72.10.10" for row in addresses):
            run(["ip", "address", "del", "10.72.10.10/24", "dev", "nic1"], timeout=5)
        return
    if owned:
        run(["ip", "address", "del", "192.168.0.190/24", "dev", "nic1"], timeout=5)
    run(["ip", "link", "set", "dev", "nic1", "down"], timeout=5)
    flag = ROOT / "proc/sys/net/ipv6/conf/nic1/disable_ipv6"
    flag.write_text("1\n")
    flag.write_text(receipt["original_ipv6"] + "\n")


def timer_properties() -> dict[str, str]:
    properties = run(
        [
            "systemctl",
            "show",
            TIMER + ".timer",
            "--property=LoadState",
            "--property=ActiveState",
            "--property=SubState",
            "--property=NextElapseUSecMonotonic",
            "--property=Unit",
            "--property=TimersMonotonic",
        ]
    )
    values = dict(line.split("=", 1) for line in properties.splitlines() if "=" in line)
    # systemctl formats this property as a human duration; D-Bus returns raw microseconds.
    raw = (
        run(
            [
                "busctl",
                "get-property",
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1/unit/r720_2dusb_2dmanagement_2drollback_2etimer",
                "org.freedesktop.systemd1.Timer",
                "NextElapseUSecMonotonic",
            ]
        )
        .strip()
        .split()
    )
    require(
        len(raw) == 2 and raw[0] == "t" and raw[1].isdigit(),
        "timer deadline unavailable",
    )
    values["NextElapseUSecMonotonic"] = raw[1]
    return values


def timer_ready(receipt: dict[str, Any], reserve: int = 0) -> None:
    require(
        receipt.get("phase")
        in ("armed", "applying", "applied", "verified", "uncertain"),
        "rollback timer not armed",
    )
    require(
        time.monotonic() + reserve < receipt.get("deadline", 0),
        "rollback deadline reached",
    )
    values = timer_properties()
    require(
        values.get("LoadState") == "loaded"
        and values.get("ActiveState") == "active"
        and values.get("SubState") == "waiting",
        "rollback timer absent or not waiting",
    )
    deadline = int(values.get("NextElapseUSecMonotonic", "0"))
    require(
        deadline == receipt.get("timer_deadline_us")
        and deadline > int((time.monotonic() + reserve) * 1_000_000),
        "systemd timer schedule differs or deadline reached",
    )
    schedule = values.get("TimersMonotonic", "")
    require(
        values.get("Unit") == TIMER + ".service"
        and len(re.findall("OnActiveUSec=", schedule)) == 1
        and "OnActiveUSec=5min " in schedule,
        "rollback timer service/schedule drift",
    )
    properties = run(
        [
            "systemctl",
            "show",
            TIMER + ".service",
            "--property=LoadState",
            "--property=ExecStart",
            "--property=Type",
            "--property=User",
            "--property=TimeoutStartUSec",
            "--property=TimeoutStopUSec",
            "--property=KillMode",
        ]
    )
    service = dict(
        line.split("=", 1) for line in properties.splitlines() if "=" in line
    )
    execution = service.get("ExecStart", "")
    expected = f"argv[]=/usr/bin/python3 -I {STAGE}/usb-window.py _rollback ;"
    require(
        service.get("LoadState") == "loaded"
        and service.get("Type") == "oneshot"
        and service.get("User") in ("", "root")
        and service.get("TimeoutStartUSec") == "5min 30s"
        and service.get("TimeoutStopUSec") == "5s"
        and service.get("KillMode") == "control-group"
        and execution.count("{ path=") == 1
        and "path=/usr/bin/python3 ;" in execution
        and expected in execution,
        "rollback service executable/identity/timeouts drift",
    )
    deadline_ready(receipt, reserve)


def start_timer(unit: str, seconds: int, operation: str) -> None:
    run(
        [
            "systemd-run",
            "--unit=" + unit,
            "--on-active=" + str(seconds) + "s",
            "--timer-property=AccuracySec=1s",
            "--property=Type=oneshot",
            "--property=RuntimeMaxSec=330s",
            "--property=TimeoutStartSec=330s",
            "--property=TimeoutStopSec=5s",
            "--property=KillMode=control-group",
            "/usr/bin/python3",
            "-I",
            str(STAGE / "usb-window.py"),
            operation,
        ]
    )


def arm(receipt: dict[str, Any]) -> None:
    require(receipt["phase"] in ("staged", "rehearsed"), "window cannot be rearmed")
    require(
        receipt.get("rehearsal_passed") is True
        and receipt.get("rehearsal_worker") == REHEARSAL + ".service"
        and receipt.get("rehearsal_boot") == receipt["boot_id"],
        "read-only timer rehearsal has not passed",
    )
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0], "baseline drift"
    )
    bounded_check("before")
    arping_capability()
    competing_units()
    receipt.update(phase="armed", deadline=time.monotonic() + 300)
    save(receipt)
    try:
        start_timer(TIMER, 300, "_rollback")
        deadline = int(timer_properties().get("NextElapseUSecMonotonic", "0"))
        require(
            receipt["deadline"] * 1_000_000
            <= deadline
            <= (receipt["deadline"] + 15) * 1_000_000,
            "timer did not arm for five minutes",
        )
        receipt.update(deadline=deadline / 1_000_000, timer_deadline_us=deadline)
        timer_ready(receipt)
        save(receipt)
    except Exception:
        receipt["phase"] = "arm-failed"
        save(receipt)
        raise


def reload_interfaces() -> None:
    process = subprocess.Popen(
        ["/usr/sbin/ifreload", "-a"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        _, stderr = process.communicate(timeout=RELOAD_SECONDS)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate(timeout=5)
        raise Rejected(
            "ifreload timed out; runtime uncertain, console reconciliation required"
        ) from None
    require(
        process.returncode == 0 and not stderr.strip(),
        "ifreload failed or reported diagnostics; runtime uncertain",
    )


def replace_interfaces(
    expected: bytes, replacement: bytes, receipt: dict[str, Any]
) -> None:
    # Recheck immediately before rename; the task lock cannot exclude other writers.
    require(guards(receipt) == expected, "interfaces changed before replacement")

    def unchanged(temporary: Path) -> None:
        _, info = regular(temporary)
        receipt["replacement_identity"] = [info.st_dev, info.st_ino]
        save(receipt)
        require(
            guards(receipt) == expected,
            "interfaces changed during replacement preparation",
        )
        if receipt["phase"] == "applying":
            deadline_ready(receipt, 100)

    atomic(ROOT / "etc/network/interfaces", replacement, receipt["metadata"], unchanged)
    content, info = regular(ROOT / "etc/network/interfaces")
    require(
        content == replacement
        and [info.st_dev, info.st_ino] == receipt["replacement_identity"],
        "interfaces replaced after own rename; reconcile",
    )
    receipt["installed_identity"] = receipt.pop("replacement_identity")
    save(receipt)


def verify_host(receipt: dict[str, Any]) -> None:
    require(
        guards(receipt) == regular(STAGE / "interfaces")[0],
        "candidate is not installed",
    )
    report = bounded_check("after", receipt["before_check"])
    require(report.get("host_readback_passed") is True, "host read-back missing")
    require(
        guards(receipt) == regular(STAGE / "interfaces")[0],
        "configuration changed during read-back",
    )
    receipt["after_check"] = report
    save(receipt)


def apply_worker(receipt: dict[str, Any]) -> None:
    timer_ready(receipt, 180)
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0], "baseline drift"
    )
    fresh = bounded_check("before")
    require(fresh["guest_snapshot"] == receipt["guests"], "fresh preflight guest drift")
    require(ipv6_flag() == receipt["original_ipv6"], "USB IPv6 policy drift")
    receipt["before_check"] = fresh
    competing_units()
    timer_ready(receipt, 100)
    receipt["phase"] = "applying"
    save(receipt)
    try:
        replace_interfaces(
            regular(STAGE / "interfaces.baseline")[0],
            regular(STAGE / "interfaces")[0],
            receipt,
        )
        reload_interfaces()
        require(ipv6_flag() == "1", "candidate USB IPv6 policy drift")
        announce(receipt, "nic1")
        gateway = "10.72.10.1" if getattr(checker(STAGE), "USB_TO_USB", False) else "192.168.0.1"
        run(["ping", "-I", "nic1", "-c", "1", "-W", "3", gateway], timeout=5)
        verify_host(receipt)
    except Exception:
        receipt["phase"] = "uncertain"
        save(receipt)
        raise
    receipt["phase"] = "applied"
    save(receipt)


def rollback(receipt: dict[str, Any]) -> None:
    try:
        rollback_owned(receipt)
    except Exception:
        receipt["phase"] = "rollback-uncertain"
        save(receipt)
        raise


def rollback_owned(receipt: dict[str, Any]) -> None:
    content = guards(receipt)
    baseline = regular(STAGE / "interfaces.baseline")[0]
    if content == baseline:
        require(
            receipt["phase"] in ("armed", "rolled-back"),
            "baseline with uncertain reload requires console reconciliation; no blind retry",
        )
        try:
            bounded_check("before")
        except Exception:
            receipt["phase"] = "rollback-uncertain"
            save(receipt)
            raise
        receipt["phase"] = "rolled-back"
        save(receipt)
        return
    require(
        receipt["phase"] in ("applying", "applied", "verified", "uncertain"),
        "candidate phase provenance unknown",
    )
    require(
        content == regular(STAGE / "interfaces")[0],
        "unknown interfaces; console reconciliation required",
    )
    usb_runtime_admission(receipt)
    receipt["phase"] = "rolling-back"
    save(receipt)
    replace_interfaces(content, baseline, receipt)
    try:
        reload_interfaces()
        teardown_usb(receipt)
        bounded_check("before")
        if getattr(checker(STAGE), "USB_TO_USB", False):
            announce(receipt, "nic1", baseline=True)
        else:
            announce(receipt, "vmbr0")
    except Exception:
        receipt["phase"] = "rollback-uncertain"
        save(receipt)
        raise
    receipt["phase"] = "rolled-back"
    save(receipt)


def worker_context(operation: str) -> None:
    unit = {"_apply": APPLY, "_rollback": TIMER, "_rehearsal": REHEARSAL}[
        operation
    ] + ".service"
    groups = (ROOT / "proc/self/cgroup").read_text().splitlines()
    require(
        any(line.split(":", 2)[-1].endswith("/" + unit) for line in groups),
        "internal operation requires its fixed systemd service",
    )

    properties = run(
        [
            "systemctl",
            "show",
            unit,
            "--property=MainPID",
            "--property=User",
            "--property=ExecStart",
        ]
    )
    values = dict(line.split("=", 1) for line in properties.splitlines() if "=" in line)
    require(
        values.get("MainPID") == str(os.getpid())
        and values.get("User") in ("", "root")
        and f"argv[]=/usr/bin/python3 -I {STAGE}/usb-window.py {operation} ;"
        in values.get("ExecStart", "")
        and values.get("ExecStart", "").count("{ path=") == 1,
        "worker service identity drift",
    )


def operate(
    operation: str, receipt: dict[str, Any], accept_external: bool = False
) -> None:
    if operation == "_rollback" and receipt["phase"] == "disarmed":
        return
    if operation.startswith("_"):
        worker_context(operation)
    if operation == "rehearse":
        require(receipt["phase"] == "staged", "rehearsal requires original stage")
        require(
            guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
            "baseline drift",
        )
        bounded_check("before")
        start_timer(REHEARSAL, 5, "_rehearsal")
    elif operation == "_rehearsal":
        require(receipt["phase"] == "staged", "rehearsal phase drift")
        require(
            guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
            "baseline drift",
        )
        bounded_check("before")
        receipt.update(
            phase="rehearsed",
            rehearsal_passed=True,
            rehearsal_worker=REHEARSAL + ".service",
            rehearsal_boot=receipt["boot_id"],
        )
        save(receipt)
    elif operation == "arm":
        arm(receipt)
    elif operation == "apply":
        require(
            receipt["phase"] == "armed", "apply already started or window unavailable"
        )
        timer_ready(receipt, 180)
        run(
            [
                "systemd-run",
                "--no-block",
                "--unit=" + APPLY,
                "--property=Type=oneshot",
                "--property=RuntimeMaxSec=180s",
                "--property=TimeoutStartSec=180s",
                "--property=TimeoutStopSec=5s",
                "--property=KillMode=control-group",
                "/usr/bin/python3",
                "-I",
                str(STAGE / "usb-window.py"),
                "_apply",
            ]
        )
    elif operation == "_apply":
        require(receipt["phase"] == "armed", "apply already started")
        apply_worker(receipt)
    elif operation in ("rollback", "_rollback"):
        rollback(receipt)
    elif operation in ("verify", "disarm"):
        require(
            receipt["phase"] in ("applied", "verified"),
            "apply not verified successfully",
        )
        timer_ready(receipt)
        verify_host(receipt)
        timer_ready(receipt)
        receipt.update(phase="verified", verified_at=time.time())
        save(receipt)
        if operation == "disarm":
            require(accept_external, "disarm requires explicit --accept-external")
            deadline_ready(receipt, 20)
            run(["systemctl", "stop", TIMER + ".timer"], timeout=5)
            require(
                run(
                    [
                        "systemctl",
                        "show",
                        TIMER + ".timer",
                        "--property=ActiveState",
                        "--value",
                    ],
                    timeout=5,
                ).strip()
                == "inactive",
                "timer did not stop",
            )
            # A timer that fired concurrently queues a locked rollback worker. It
            # must observe disarmed phase and abstain, never undo accepted state.
            deadline_ready(receipt)
            receipt["phase"] = "disarmed"
            save(receipt)
    elif operation == "status":
        print(json.dumps(receipt, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog=GATES)
    parser.add_argument(
        "operation",
        choices=[
            "stage",
            "rehearse",
            "arm",
            "apply",
            "verify",
            "rollback",
            "disarm",
            "status",
            "_apply",
            "_rollback",
            "_rehearsal",
            "_check",
        ],
    )
    parser.add_argument(
        "--accept-external",
        action="store_true",
        help="caller accepts workstation, guest, rescue and address-ownership evidence",
    )
    parser.add_argument("check_phase", nargs="?", choices=["before", "after"])
    args = parser.parse_args()
    print(GATES, file=sys.stderr)
    try:
        require(sys.flags.isolated == 1, "invoke with python3 -I")
        require(
            os.geteuid() == 0 and socket.gethostname() == "pve",
            "requires root on fixed host pve",
        )
        if args.operation == "_check":
            receipt = load()
            require(args.check_phase in ("before", "after"), "checker phase required")
            before = json.loads(sys.stdin.buffer.read())
            report = checker(STAGE).check(
                regular(STAGE / "interfaces")[0], args.check_phase, ROOT, before
            )
            load()
            print(json.dumps(report))
        elif args.operation == "stage":
            stage(Path(__file__).absolute().parent)
        else:
            with locked():
                receipt = load()
                if args.operation == "_rollback" and receipt["phase"] == "disarmed":
                    return 0
                operate(args.operation, receipt, args.accept_external)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        print(f"USB management window rejected: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
