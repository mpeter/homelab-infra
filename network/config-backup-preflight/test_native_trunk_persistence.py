"""Real durable ledger and injected console/holder failure regressions."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

spec = spec_from_file_location(
    "native_persistence", Path(__file__).with_name("native-trunk-persistence.py")
)
assert spec is not None and spec.loader is not None
p = module_from_spec(spec)
spec.loader.exec_module(p)
s = p.storage
BINDING = {key: str(index) * 64 for index, key in enumerate(sorted(p.BINDINGS), 1)}


def owner(operation, pending):
    return {
        "operation_id": operation,
        "pending_sha256": pending,
        "boot_id": "11111111-1111-1111-1111-111111111111",
        "pid": 123,
        "starttime": 456,
        "marker_identity": [1, 2],
        "marker_sha256": "a" * 64,
        "lock_identity": [1, 3],
    }


@pytest.fixture
def context(tmp_path):
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    with s.locked_exercise(tmp_path, runtime) as ledger:
        journal = p.Journal(ledger)
        journal.begin(BINDING, lambda: None)
        yield journal


def applied(journal):
    journal.bind_remote(owner)
    journal.append("apply_accepted", {"state": 35})
    return journal


def evidence(journal, saved=False):
    return {
        "running_sha256": BINDING["expected_sha256"],
        "startup_sha256": BINDING["expected_sha256" if saved else "baseline_sha256"],
        "acceptance_complete": True,
        "holder_guarded": True,
        "log_bytes": 10,
        "source_sha256": BINDING["source_sha256"],
    }


def test_canonical_pending_registered_exclusive_and_blocks_other_client(context):
    assert context.ledger.pending.name == "pending.json"
    assert context.ledger.pending in context.ledger.files
    with pytest.raises(s.Uncertain):
        context.ledger.begin({key: "a" * 64 for key in s.BINDING_KEYS})
    with pytest.raises(s.Rejected):
        context.begin(BINDING, lambda: None)


def test_remote_binding_is_after_pending_before_dispatch(context):
    seen = []

    def create(operation, pending):
        assert s.digest(context.ledger.pending.read_bytes()) == pending
        seen.append(operation)
        return owner(operation, pending)

    with pytest.raises(s.Rejected):
        context.dispatch_guard(lambda _: None)
    context.bind_remote(create)
    context.dispatch_guard(lambda remote: seen.append(remote["operation_id"]))
    assert seen == [context.data["operation_id"]] * 2


def test_remote_bind_durability_failure_blocks_dispatch(context):
    with patch.object(s, "exclusive_write", side_effect=OSError("disk")):
        with pytest.raises(s.Uncertain):
            context.bind_remote(owner)
    with pytest.raises(s.Uncertain):
        context.dispatch_guard(lambda _: pytest.fail("dispatch"))
    assert context.ledger.pending.exists()


def test_predispatch_abort_needs_operation_specific_proof(context):
    with pytest.raises(s.Rejected):
        context.abort_before_dispatch(lambda _: {"marker_absent": True})
    context.abort_before_dispatch(
        lambda operation: {
            "operation_id": operation,
            "marker_absent": True,
            "holder_never_launched": True,
            "configuration_dispatches": 0,
        }
    )
    assert not context.ledger.pending.exists()


def test_bound_operation_cannot_abort(context):
    context.bind_remote(owner)
    with pytest.raises(s.Rejected):
        context.abort_before_dispatch(lambda _: pytest.fail("abort"))


def test_same_console_guards_then_durable_intent_then_wire_only(context):
    applied(context)
    console = object()
    events = []

    def guard(current, remote):
        assert current is console and remote == context.payload("remote_bound")
        assert context.payload("save_intent") is None
        events.append("guards")
        return evidence(context)

    def save(current):
        assert current is console
        assert (
            context.path("save_intent").read_bytes()
            == context.ledger.files[context.path("save_intent")][0]
        )
        events.append("wire")

    p.save_once(context, console, guard, save)
    assert events == ["guards", "wire"]
    with pytest.raises(s.Rejected):
        p.save_once(context, console, guard, save)
    assert events == ["guards", "wire"]


@pytest.mark.parametrize("failure", ["guards", "durability", "wire"])
def test_save_failure_no_resend_and_retains_pending(context, failure):
    applied(context)
    sends = []

    def guard(*args):
        if failure == "guards":
            raise s.Rejected("holder dead")
        return evidence(context)

    def save(console):
        sends.append(console)
        raise OSError("lost ack")

    if failure == "durability":
        with patch.object(s, "exclusive_write", side_effect=OSError("disk")):
            with pytest.raises(s.Uncertain):
                p.save_once(context, object(), guard, save)
    else:
        with pytest.raises((OSError, s.Rejected)):
            p.save_once(context, object(), guard, save)
    assert context.ledger.pending.exists() and len(sends) <= 1
    if failure != "guards":
        with pytest.raises(s.Rejected):
            p.save_once(context, object(), lambda *args: evidence(context), save)
        assert len(sends) <= 1


@pytest.mark.parametrize(
    "change",
    [
        "running_sha256",
        "startup_sha256",
        "holder_guarded",
        "acceptance_complete",
        "log_bytes",
    ],
)
def test_preintent_drift_never_sends(context, change):
    applied(context)
    e = evidence(context)
    e[change] = p.HOLD_LOG_CAP if change == "log_bytes" else False
    with pytest.raises(s.Rejected):
        p.save_once(context, object(), lambda *args: e, lambda _: pytest.fail("save"))
    assert context.payload("save_intent") is None


def test_postintent_matrix(context):
    applied(context)
    expect, baseline = BINDING["expected_sha256"], BINDING["baseline_sha256"]
    assert p.state_action(context, expect, expect) == "external-writer-hold"
    assert p.state_action(context, expect, baseline) == "save-eligible"
    p.save_once(context, object(), lambda *args: evidence(context), lambda _: None)
    assert p.state_action(context, expect, expect) == "fresh-acceptance"
    assert p.state_action(context, expect, baseline) == "manual-targeted-recovery"
    assert p.state_action(context, baseline, expect) == "manual-targeted-recovery"


def finalized(context):
    applied(context)
    p.save_once(context, object(), lambda *args: evidence(context), lambda _: None)
    return p.accept_and_request_finalize(context, lambda: evidence(context, saved=True))


def test_acceptance_fsync_precedes_single_finalize_and_local_clear_last(
    context, tmp_path
):
    request = finalized(context)
    assert context.path("accepted").exists() and context.path("clear_intent").exists()
    marker = tmp_path / "remote-marker"
    s.exclusive_write(marker, b"marker")
    calls = []

    def guard(*args):
        assert marker.exists()
        calls.append("guard")

    terminal = p.holder_finalize(
        request,
        context.payload("remote_bound"),
        request["previous_sha256"],
        marker,
        tmp_path / "remote-lock",
        guard,
        lambda: calls.append("off"),
        lambda: True,
        lambda record: calls.append("terminal"),
    )
    assert calls == ["guard", "off", "guard", "terminal"]
    assert context.ledger.pending.exists() and not marker.exists()
    p.accept_terminal(context, request, terminal)
    assert not context.ledger.pending.exists()


def test_holder_logger_failure_never_unlinks(context, tmp_path):
    request = finalized(context)
    marker = tmp_path / "marker"
    s.exclusive_write(marker, b"marker")
    with pytest.raises(s.Rejected):
        p.holder_finalize(
            request,
            context.payload("remote_bound"),
            request["previous_sha256"],
            marker,
            tmp_path / "lock",
            lambda *args: None,
            lambda: None,
            lambda: False,
            lambda _: pytest.fail("terminal"),
        )
    assert marker.exists() and context.ledger.pending.exists()


def test_stale_artifact_never_turns_logger_off(context, tmp_path):
    request = finalized(context)
    with pytest.raises(s.Rejected):
        p.holder_finalize(
            request,
            context.payload("remote_bound"),
            "b" * 64,
            tmp_path / "marker",
            tmp_path / "lock",
            lambda *args: None,
            lambda: pytest.fail("off"),
            lambda: True,
            lambda _: None,
        )


def test_marker_absence_uncertain_until_local_clear_intent(context):
    applied(context)
    with pytest.raises(s.Rejected):
        p.reattach(context, False, lambda: True, lambda _: None)
    p.save_once(context, object(), lambda *args: evidence(context), lambda _: None)
    p.accept_and_request_finalize(context, lambda: evidence(context, saved=True))
    assert (
        p.reattach(context, False, lambda: pytest.fail("lock"), lambda _: None)
        == "cleanup-only"
    )


def test_reattach_always_attempts_fresh_lock(context):
    context.bind_remote(owner)
    attempts = iter([False, True])
    calls = []
    assert (
        p.reattach(
            context, True, lambda: next(attempts), lambda _: calls.append("live")
        )
        == "live-artifacts"
    )
    assert (
        p.reattach(context, True, lambda: next(attempts), lambda _: pytest.fail("live"))
        == "terminal-adoption"
    )
    assert calls == ["live"]


def test_reopen_intent_crash_never_resends(tmp_path):
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    with s.locked_exercise(tmp_path, runtime) as ledger:
        j = p.Journal(ledger)
        j.begin(BINDING, lambda: None)
        applied(j)
        p.save_once(j, object(), lambda *args: evidence(j), lambda _: None)
    with s.locked_exercise(tmp_path, runtime) as ledger:
        j = p.Journal(ledger)
        j.load(BINDING)
        with pytest.raises(s.Rejected):
            p.save_once(
                j,
                object(),
                lambda *args: pytest.fail("guards"),
                lambda _: pytest.fail("wire"),
            )
        assert ledger.pending.exists()


def test_replaced_pending_blocks(context):
    raw = context.ledger.pending.read_bytes()
    context.ledger.pending.unlink()
    s.exclusive_write(context.ledger.pending, raw)
    with pytest.raises(s.Uncertain):
        context.guard()


@pytest.mark.parametrize(
    "now,size,interrupted", [(301, 0, False), (0, p.HOLD_LOG_CAP, False), (0, 0, True)]
)
def test_hold_expiry_closes_logger_retains_marker_without_inverse(
    now, size, interrupted
):
    runner = SimpleNamespace(deadline=1800)
    calls = []
    assert p.enter_hold(runner, 0) == 300
    assert runner.deadline == 1800
    assert not p.hold_tick(
        runner.hold_deadline,
        now,
        size,
        interrupted,
        lambda: calls.append("off"),
        lambda record: calls.append(record),
        "a" * 64,
        "b" * 64,
    )
    assert (
        calls[0] == "off"
        and calls[1]["pending_retained"] is True
        and calls[1]["automatic_inverse"] is False
    )
    assert p.verified_resident().TOTAL_SECONDS == 1800


def test_fresh_lock_fd_noninheritable_and_exclusive(tmp_path):
    lock = tmp_path / "lock"
    s.exclusive_write(lock, b"lock")
    fd = p.fresh_lock(lock)
    try:
        assert fd is not None
        assert not p.os.get_inheritable(fd)
        assert p.fresh_lock(lock) is None
    finally:
        p.os.close(fd)


@pytest.mark.parametrize("drift", [None, "boot", "start", "locks", "marker", "lock"])
def test_holder_boot_pid_marker_and_proc_lock_guards(tmp_path, drift):
    proc = tmp_path / "proc"
    (proc / "sys/kernel/random").mkdir(parents=True)
    boot = "11111111-1111-1111-1111-111111111111"
    (proc / "sys/kernel/random/boot_id").write_text(
        boot if drift != "boot" else "other"
    )
    (proc / "123").mkdir()
    fields = ["S"] + ["0"] * 18 + ["456" if drift != "start" else "789"]
    (proc / "123/stat").write_text("123 (holder spaces) " + " ".join(fields))
    marker, lock = tmp_path / "marker", tmp_path / "lock"
    s.exclusive_write(marker, b"marker")
    s.exclusive_write(lock, b"lock")
    o = owner("a" * 64, "b" * 64)
    o["marker_identity"] = list(s.identity(marker.stat()))
    o["marker_sha256"] = s.digest(marker.read_bytes())
    o["lock_identity"] = list(s.identity(lock.stat()))
    info = lock.stat()
    device = (
        f"{p.os.major(info.st_dev):02x}:{p.os.minor(info.st_dev):02x}:{info.st_ino}"
    )
    (proc / "locks").write_text(
        f"1: FLOCK ADVISORY WRITE 123 {device} 0 EOF\n" if drift != "locks" else ""
    )
    if drift == "marker":
        marker.write_bytes(b"different")
    if drift == "lock":
        o["lock_identity"] = [0, 0]
    if drift is None:
        p.holder_guard(o, marker, lock, proc)
    else:
        with pytest.raises(s.Rejected):
            p.holder_guard(o, marker, lock, proc)


def test_crash_after_remote_unlink_allows_bound_cleanup_only(context):
    finalized(context)
    clear = s.digest(context.ledger.files[context.path("clear_intent")][0])
    with pytest.raises(s.Rejected):
        p.cleanup_after_remote_absence(context, lambda: {"marker_absent": True})
    p.cleanup_after_remote_absence(
        context,
        lambda: {
            "operation_id": context.data["operation_id"],
            "clear_intent_sha256": clear,
            "marker_absent": True,
            "logger_closed": True,
        },
    )
    assert not context.ledger.pending.exists()


def test_clear_fsync_failure_restores_blocker(context):
    request = finalized(context)
    terminal = {
        **request,
        "logger_closed": True,
        "marker_removed": True,
        "status": "finalized",
    }
    context.append("terminal", terminal)
    sync = s.sync_directory
    calls = []

    def fail_first(path):
        calls.append(path)
        if len(calls) == 1:
            raise OSError("sync")
        sync(path)

    with patch.object(s, "sync_directory", side_effect=fail_first):
        with pytest.raises(s.Uncertain):
            context.clear_last()
    assert context.ledger.pending.exists() and context.ledger.failed


def test_source_drift_before_intent_blocks_save(context):
    applied(context)
    e = evidence(context)
    e["source_sha256"] = "f" * 64
    with pytest.raises(s.Rejected):
        p.save_once(context, object(), lambda *args: e, lambda _: pytest.fail("save"))
    assert context.payload("save_intent") is None


def test_late_hold_keeps_original_forward_deadline():
    runner = SimpleNamespace(deadline=1800)
    assert p.enter_hold(runner, 1700) == 2000
    assert runner.deadline == 1800
    assert runner.hold_deadline == 2000


@pytest.mark.parametrize("crash_phase", ["accepted", "clear_intent", "terminal"])
def test_reopen_finalization_crash_resumes_without_save_or_reacceptance(
    tmp_path, crash_phase
):
    tmp_path.chmod(0o700)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    with s.locked_exercise(tmp_path, runtime) as ledger:
        journal = p.Journal(ledger)
        journal.begin(BINDING, lambda: None)
        applied(journal)
        p.save_once(journal, object(), lambda *args: evidence(journal), lambda _: None)
        accepted = journal.append("accepted", evidence(journal, saved=True))
        if crash_phase != "accepted":
            journal.append("clear_intent", {"accepted_sha256": accepted})
            request = p.accept_and_request_finalize(
                journal, lambda: pytest.fail("reacceptance")
            )
            terminal = {
                **request,
                "logger_closed": True,
                "marker_removed": True,
                "status": "finalized",
            }
            if crash_phase == "terminal":
                journal.append("terminal", terminal)
        retained = {path: path.read_bytes() for path in runtime.glob("*.json")}
    with s.locked_exercise(tmp_path, runtime) as ledger:
        journal = p.Journal(ledger)
        journal.load(BINDING)
        request = p.accept_and_request_finalize(
            journal, lambda: pytest.fail("reacceptance")
        )
        assert all(path.read_bytes() == raw for path, raw in retained.items())
        with pytest.raises(s.Rejected):
            p.save_once(
                journal,
                object(),
                lambda *args: pytest.fail("guards"),
                lambda _: pytest.fail("save resent"),
            )
        terminal = {
            **request,
            "logger_closed": True,
            "marker_removed": True,
            "status": "finalized",
        }
        p.accept_terminal(journal, request, terminal)
        assert not ledger.pending.exists()
