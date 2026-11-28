#!/usr/bin/python3
"""Install/check/remove only this version's certificate monitor artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import monitor

SOURCE = Path(__file__).resolve().parent
STATE = Path("/var/lib/pve-certificate-monitor")
LIBRARY = Path("/usr/local/lib/pve-certificate-monitor")
UNIT = "pve-certificate-monitor"
MARKER = "homelab-infra:pve-certificate-monitor:v1"
FILES = {
    "monitor.py": LIBRARY / "monitor.py",
    "monitor_notify.pl": LIBRARY / "monitor_notify.pl",
    "monitor_pins.json": LIBRARY / "monitor_pins.json",
    "monitor.service": Path(f"/etc/systemd/system/{UNIT}.service"),
    "monitor.timer": Path(f"/etc/systemd/system/{UNIT}.timer"),
    "monitor-subject.txt.hbs": Path(
        "/etc/pve/notification-templates/default/homelab-certificate-subject.txt.hbs"
    ),
    "monitor-body.txt.hbs": Path(
        "/etc/pve/notification-templates/default/homelab-certificate-body.txt.hbs"
    ),
    "monitor-body.html.hbs": Path(
        "/etc/pve/notification-templates/default/homelab-certificate-body.html.hbs"
    ),
}


def rooted(root: Path, path: Path) -> Path:
    return root / path.relative_to("/")


def no_symlink_parents(path: Path) -> None:
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("owned path has a symlink component")


def owned(root: Path) -> None:
    marker = rooted(root, STATE / "managed-by-code")
    no_symlink_parents(marker)
    if marker.read_text() != MARKER + "\n":
        raise ValueError("ownership marker differs")
    for name, target in FILES.items():
        path = rooted(root, target)
        no_symlink_parents(path)
        if not path.is_file() or path.read_bytes() != (SOURCE / name).read_bytes():
            raise ValueError("installed monitor artifact differs")
    library = rooted(root, LIBRARY)
    if {p.name for p in library.iterdir()} != {
        "monitor.py",
        "monitor_notify.pl",
        "monitor_pins.json",
    }:
        raise ValueError("unknown installed library member")


def capabilities(root: Path) -> None:
    pins = json.loads((SOURCE / "monitor_pins.json").read_text())
    for path, expected in pins.items():
        if (
            hashlib.sha256(rooted(root, Path(path)).read_bytes()).hexdigest()
            != expected
        ):
            raise ValueError("installed native notification capability drift")


def manage(mode: str, root: Path = Path("/")) -> None:
    state = rooted(root, STATE)
    library = rooted(root, LIBRARY)
    marker = state / "managed-by-code"
    for path in (state, library, *(rooted(root, p) for p in FILES.values())):
        no_symlink_parents(path)
    if mode == "preview":
        print(
            json.dumps(
                {name: str(path) for name, path in FILES.items()}, sort_keys=True
            )
        )
        return
    if mode in ("check", "rollback") or marker.exists():
        owned(root)
    else:
        if (
            state.exists()
            or library.exists()
            or any(rooted(root, p).exists() for p in FILES.values())
        ):
            raise ValueError("refusing existing unowned monitor paths")
    if mode == "rollback":
        if {p.name for p in state.iterdir()} - {
            "managed-by-code",
            "state.json",
            "lock",
        }:
            raise ValueError("unknown monitor state member")
        state_file = state / "state.json"
        if state_file.exists():
            value = json.loads(state_file.read_text())
            if (
                not isinstance(value, dict)
                or set(value) != {"health", "failed_tasks"}
                or value["health"]
                not in (
                    "healthy",
                    "expired",
                    "expiry-warning",
                    "invalid-san",
                    "invalid-expiry",
                    "invalid-leaf",
                    "tls-unavailable-or-invalid",
                )
                or not isinstance(value["failed_tasks"], list)
                or len(value["failed_tasks"]) > monitor.TASK_LIMIT
                or any(not isinstance(task, str) for task in value["failed_tasks"])
            ):
                raise ValueError("invalid saved monitor state")
        for path in state.iterdir():
            if path.is_symlink() or not path.is_file():
                raise ValueError("invalid monitor state member")
        subprocess.run(("systemctl", "disable", "--now", UNIT + ".timer"), check=True)
        subprocess.run(("systemctl", "stop", UNIT + ".service"), check=True)
        for path in FILES.values():
            rooted(root, path).unlink()
        for path in state.iterdir():
            path.unlink()
        state.rmdir()
        library.rmdir()
        subprocess.run(("systemctl", "daemon-reload"), check=True)
        return
    capabilities(root)
    if mode == "apply":
        monitor.route_check()
        if monitor.served_health(monitor.utc_timestamp()) != "healthy":
            raise ValueError("healthy production TLS required before installation")
        subprocess.run(
            ("systemctl", "is-active", "--quiet", "pve-daily-update.timer"), check=True
        )
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        library.mkdir(mode=0o755, parents=True, exist_ok=True)
        for name, target in FILES.items():
            path = rooted(root, target)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((SOURCE / name).read_bytes())
            # pmxcfs fixes file permissions and rejects chmod.
            if not target.is_relative_to("/etc/pve"):
                path.chmod(0o755 if name == "monitor.py" else 0o644)
        marker.write_text(MARKER + "\n")
        marker.chmod(0o600)
        subprocess.run(("systemctl", "daemon-reload"), check=True)
        subprocess.run(("systemctl", "enable", "--now", UNIT + ".timer"), check=True)
    for operation in ("is-enabled", "is-active"):
        subprocess.run(("systemctl", operation, "--quiet", UNIT + ".timer"), check=True)
    owned(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "apply", "check", "rollback"))
    args = parser.parse_args()
    if args.mode != "preview" and os.geteuid() != 0:
        parser.error("host operation requires root")
    manage(args.mode)
