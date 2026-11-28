#!/usr/bin/env python3
"""Adapter for frozen USB preparation/read-back and unchanged bond snapshots."""

from pathlib import Path
from types import ModuleType
from typing import Any

BASE = Path(__file__).resolve().parent


def module(name: str) -> Any:
    loaded = ModuleType("usb_window_" + name)
    loaded.__file__ = str(BASE / name)
    exec(compile((BASE / name).read_bytes(), loaded.__file__, "exec"), loaded.__dict__)
    return loaded


bond = module("check-bond.py")
preflight = module("preflight.py")
verify = module("verify.py")
BASELINE_SHA256 = preflight.BASELINE_SHA256
CANDIDATE_SHA256 = preflight.CANDIDATE_SHA256


def check(
    candidate: bytes, phase: str, root: Path, before: dict[str, Any] | None = None
) -> dict[str, Any]:
    if phase == "before":
        result: dict[str, Any] = preflight.check(candidate, bond, root)
    else:
        preflight.require(
            phase == "after" and before is not None, "retained preflight required"
        )
        result = verify.check(before, bond, root)
    return result
