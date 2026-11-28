"""Captured FastIron save ordering; no switch connection or configuration data."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location(
    "save_persistence", Path(__file__).with_name("native-trunk-persistence.py")
)
p = module_from_spec(spec)
spec.loader.exec_module(p)

# R8 /events/15/result/artifacts/window-output.log, SHA256
# 8194f644434419a19153ed154f9301f2f0923eec4c4fc84ed9ee700a1a308748.
# Echo at 170424, intervening running read at 170479, flash at 171027,
# Copy Done at 171070. Only these nonsecret save rows are retained.
EARLY = b"write memory\r\n\rWrite startup-config done.\n\r\n\rheadwater#"
FINAL = b"Flash Memory Write (8192 bytes per dot) .\n\rCopy Done.\n\rheadwater#"


def rows(raw):
    return [
        line.rstrip()
        for line in raw.decode("ascii").replace("\r", "\n").splitlines()
        if line.strip()
    ]


def test_early_exec_does_not_release_readback(monkeypatch):
    timeline = []
    chunks = iter((EARLY[:10], EARLY, EARLY + FINAL[:-10], EARLY + FINAL))
    monkeypatch.setattr(p.time, "sleep", lambda _: None)
    monkeypatch.setattr(p.time, "monotonic", lambda: 0)

    def checkpoint(deadline):
        assert deadline == 20
        raw = next(chunks)
        timeline.append(raw)
        return b"prior headwater#" + raw

    p.wait_save_completion(checkpoint, len(b"prior headwater#"), 20, rows)
    timeline.append("reobserve")
    assert timeline[-2] == EARLY + FINAL
    assert timeline[1] == EARLY


@pytest.mark.parametrize(
    "raw",
    [
        EARLY,
        EARLY + FINAL[:-10],
        EARLY + FINAL.replace(b"Copy Done.", b"Copy Failed."),
        b"",
    ],
)
def test_missing_completion_expires_without_read_or_write(monkeypatch, raw):
    ticks = iter((0, 1, 20))
    monkeypatch.setattr(p.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(p.time, "sleep", lambda _: None)
    with pytest.raises(p.storage.Rejected, match="deadline"):
        p.wait_save_completion(lambda _: raw, 0, 20, rows)


@pytest.mark.parametrize(
    "raw",
    [
        EARLY.replace(b"write memory", b"write mem") + FINAL,
        EARLY + FINAL.replace(b"8192", b"4096"),
        EARLY + b"show running-config\n" + FINAL,
    ],
)
def test_malformed_completion_rejected(monkeypatch, raw):
    monkeypatch.setattr(p.time, "monotonic", lambda: 0)
    with pytest.raises(p.storage.Rejected, match="malformed"):
        p.wait_save_completion(lambda _: raw, 0, 20, rows)
