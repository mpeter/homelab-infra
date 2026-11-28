#!/usr/bin/env python3
"""Fixed pve bond maintenance mechanics; external recovery/traffic gates remain operator-owned.

Run stage from the reviewed directory as root on pve. Thereafter run the staged
script: rehearse, arm, apply, verify, rollback, disarm, status. Hold the privileged
independent ttyS0 console and verify switch/cable/VLAN/MTU before apply. Disarm
only after fresh workstation management and representative guest traffic pass.
This script cannot verify those external facts or authorize the maintenance.
"""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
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

STAGE = Path("/var/lib/r720-bond-window")
ROOT = Path("/")
FILES = ("bond-window.py", "check-bond.py", "interfaces", "interfaces.baseline")
TIMER = "r720-bond-rollback"
REHEARSAL = "r720-bond-rehearsal"
APPLY = "r720-bond-apply"
RELOAD_SECONDS = 45
LOCK_SECONDS = 190
GATES = (
    "External gates are NOT verified here: hold privileged independent ttyS0 "
    "recovery; verify switch ports/cables/VLAN/MTU before apply; verify fresh "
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
    for parent in path.parents:
        require(not parent.is_symlink(), f"symlink ancestor: {parent}")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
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


def checker(directory: Path, expected: bytes | None = None) -> Any:
    trusted_sources(directory)
    source = regular(directory / "check-bond.py")[0]
    if expected is not None:
        require(source == expected, "checker source changed")
    else:
        receipt = json.loads(regular(STAGE / "receipt.json")[0])
        require(
            digest(source) == receipt["sha256"]["check-bond.py"], "checker hash drift"
        )
    module = ModuleType("fixed_bond_check")
    # Execute verified bytes directly; a stale adjacent pycache is never trusted.
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    exec(compile(source, str(directory / "check-bond.py"), "exec"), module.__dict__)
    return module


def atomic(
    path: Path,
    data: bytes,
    metadata: dict[str, Any] | None = None,
    before_replace: Callable[[Path], None] | None = None,
) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".bond-", dir=path.parent)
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
        == receipt["sha256"]["bond-window.py"],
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
        json.dumps((module or checker(directory)).guest_snapshot(ROOT))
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
        and stat.S_IMODE(info.st_mode) == receipt["metadata"]["mode"],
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
    return content


def stage(directory: Path) -> None:
    require(
        not STAGE.exists() and not STAGE.is_symlink(),
        "stage already exists; retain evidence",
    )
    trusted_sources(directory)
    sources = {name: regular(directory / name)[0] for name in FILES}
    require(
        sources["bond-window.py"] == regular(Path(__file__).absolute())[0],
        "source directory does not contain executing source",
    )
    check = checker(directory, sources["check-bond.py"])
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
    check.check(sources["interfaces"], ROOT)
    require(
        guests(directory, check) == guest_state, "guest snapshot drift during stage"
    )
    require(regular(source)[0] == original, "installed interfaces changed during stage")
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
    STAGE.mkdir(mode=0o700)
    for name, content in sources.items():
        atomic(STAGE / name, content)
    save(
        {
            "sha256": {name: digest(content) for name, content in sources.items()},
            "metadata": metadata,
            "guests": guest_state,
            "phase": "staged",
            "installed_identity": [info.st_dev, info.st_ino],
            "boot_id": (ROOT / "proc/sys/kernel/random/boot_id").read_text().strip(),
        }
    )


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
                "/org/freedesktop/systemd1/unit/r720_2dbond_2drollback_2etimer",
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
    expected = f"argv[]=/usr/bin/python3 -I {STAGE}/bond-window.py _rollback ;"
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
            str(STAGE / "bond-window.py"),
            operation,
        ]
    )


def arm(receipt: dict[str, Any]) -> None:
    require(receipt["phase"] in ("staged", "rehearsed"), "window cannot be rearmed")
    require(
        receipt.get("rehearsal_passed") is True,
        "read-only timer rehearsal has not passed",
    )
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0], "baseline drift"
    )
    checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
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
        process.communicate()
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
    text = (ROOT / "proc/net/bonding/bond0").read_text()
    sections = text.split("Slave Interface: ")
    require(len(sections) == 3, "bond slave count drift")
    header = sections[0]
    require(
        "Bonding Mode: fault-tolerance (active-backup)" in header
        and "Primary Slave: nic0 " in header
        and "MII Status: up" in header
        and "MII Polling Interval (ms): 100" in header,
        "bond mode/primary/MII drift",
    )
    require(
        any(
            "Currently Active Slave: " + name + "\n" in header
            for name in ("nic0", "nic5")
        ),
        "bond has no known active slave",
    )
    slaves = {part.splitlines()[0]: part for part in sections[1:]}
    require(
        set(slaves) == {"nic0", "nic5"}
        and all("MII Status: up" in part for part in slaves.values()),
        "bond slave/MII drift",
    )
    links = json.loads(run(["ip", "-j", "link", "show"]))
    by_name = {item["ifname"]: item for item in links}
    require(len(by_name) == len(links), "duplicate links")
    for name in ("nic0", "nic5", "bond0", "vmbr0"):
        require(
            name in by_name
            and by_name[name]["mtu"] == 1500
            and "UP" in by_name[name]["flags"],
            "link/MTU drift: " + name,
        )
    require(
        by_name["nic0"].get("master") == "bond0"
        and by_name["nic5"].get("master") == "bond0"
        and by_name["bond0"].get("master") == "vmbr0",
        "bond/bridge membership drift",
    )
    addresses = json.loads(run(["ip", "-j", "address", "show"]))
    ipv4 = [
        entry
        for item in addresses
        if item["ifname"] == "vmbr0"
        for entry in item["addr_info"]
        if entry["family"] == "inet"
    ]
    require(
        len(ipv4) == 1
        and ipv4[0]["local"] == "192.168.0.188"
        and ipv4[0]["prefixlen"] == 24,
        "management address drift",
    )
    require(
        all(
            not item["addr_info"]
            for item in addresses
            if item["ifname"] in ("nic0", "nic5", "bond0")
        ),
        "member address drift",
    )
    routes = json.loads(run(["ip", "-j", "-4", "route", "show", "default"]))
    require(
        routes == [{"dst": "default", "gateway": "192.168.0.1", "dev": "vmbr0"}]
        or (
            len(routes) == 1
            and routes[0].get("dst") == "default"
            and routes[0].get("gateway") == "192.168.0.1"
            and routes[0].get("dev") == "vmbr0"
        ),
        "management route drift",
    )
    require(
        guards(receipt) == regular(STAGE / "interfaces")[0],
        "configuration changed during read-back",
    )


def apply_worker(receipt: dict[str, Any]) -> None:
    timer_ready(receipt, 180)
    require(
        guards(receipt) == regular(STAGE / "interfaces.baseline")[0], "baseline drift"
    )
    checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
    timer_ready(receipt, 100)
    receipt["phase"] = "applying"
    save(receipt)
    replace_interfaces(
        regular(STAGE / "interfaces.baseline")[0],
        regular(STAGE / "interfaces")[0],
        receipt,
    )
    try:
        reload_interfaces()
        verify_host(receipt)
    except Exception:
        receipt["phase"] = "uncertain"
        save(receipt)
        raise
    receipt["phase"] = "applied"
    save(receipt)


def rollback(receipt: dict[str, Any]) -> None:
    content = guards(receipt)
    baseline = regular(STAGE / "interfaces.baseline")[0]
    if content == baseline:
        require(
            receipt["phase"] in ("armed", "rolled-back"),
            "baseline with uncertain reload requires console reconciliation; no blind retry",
        )
        if receipt["phase"] == "armed":
            checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
        receipt["phase"] = "rolled-back"
        save(receipt)
        return
    require(
        content == regular(STAGE / "interfaces")[0],
        "unknown interfaces; console reconciliation required",
    )
    receipt["phase"] = "rolling-back"
    save(receipt)
    replace_interfaces(content, baseline, receipt)
    try:
        reload_interfaces()
        checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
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


def operate(operation: str, receipt: dict[str, Any]) -> None:
    if operation.startswith("_"):
        worker_context(operation)
    if operation == "rehearse":
        require(receipt["phase"] == "staged", "rehearsal requires original stage")
        require(
            guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
            "baseline drift",
        )
        checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
        start_timer(REHEARSAL, 5, "_rehearsal")
    elif operation == "_rehearsal":
        require(receipt["phase"] == "staged", "rehearsal phase drift")
        require(
            guards(receipt) == regular(STAGE / "interfaces.baseline")[0],
            "baseline drift",
        )
        checker(STAGE).check(regular(STAGE / "interfaces")[0], ROOT)
        receipt.update(phase="rehearsed", rehearsal_passed=True)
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
                str(STAGE / "bond-window.py"),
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
            run(["systemctl", "stop", TIMER + ".timer"])
            require(
                run(
                    [
                        "systemctl",
                        "show",
                        TIMER + ".timer",
                        "--property=ActiveState",
                        "--value",
                    ]
                ).strip()
                == "inactive",
                "timer did not stop",
            )
            # A timer that fired concurrently queues a locked rollback worker. It
            # must observe disarmed phase and abstain, never undo accepted state.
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
        ],
    )
    args = parser.parse_args()
    print(GATES, file=sys.stderr)
    try:
        require(sys.flags.isolated == 1, "invoke with python3 -I")
        require(
            os.geteuid() == 0 and socket.gethostname() == "pve",
            "requires root on fixed host pve",
        )
        if args.operation == "stage":
            stage(Path(__file__).absolute().parent)
        else:
            with locked():
                receipt = load()
                if args.operation == "_rollback" and receipt["phase"] == "disarmed":
                    return 0
                operate(args.operation, receipt)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        print(f"bond window rejected: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
