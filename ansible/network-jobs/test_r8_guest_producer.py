"""Synthetic callback production and generator cleanup contract."""

import copy
import pytest

import r8_guest_acceptance as acceptance
import r8_guest_generator
import r8_guest_producer as producer
from test_r8_guest_acceptance import (
    stamp,
    synthetic_evidence,
)


class Generator:
    def __init__(self, result, events, failure=None):
        self.result, self.events, self.failure = result, events, failure

    def start(self, deadline):
        self.events.append("start")
        if self.failure == "start":
            raise RuntimeError("start failed")

    def readiness(self, deadline):
        return {"observed_at": stamp(1_800_000_000)}

    def active(self, deadline):
        return self.failure != "inactive"

    def hold(self, deadline, start, offsets):
        self.events.append("hold")

    def finish(self, deadline):
        if self.failure == "finish":
            raise RuntimeError("finish failed")
        return self.result

    def stop(self, timeout):
        assert timeout == 2
        self.events.append("stop")
        if self.failure == "stop":
            raise RuntimeError("cleanup failed")


def setup(failure=None):
    proof, binding, policy = synthetic_evidence()
    held = {"sample": "held observation"}
    binding["boundary_observation_sha256"] = acceptance.digest(held)
    events = []
    host_reads = iter([proof["host_before"], proof["host_after"]])
    epochs = iter(
        [1_800_000_000 - 0.1, 1_800_000_000 + 0.1, 1_800_000_001, 1_800_000_011]
    )

    def management(deadline):
        assert deadline == 210
        events.append("management")
        if failure == "collection":
            raise RuntimeError("collection failed")
        return proof["management"]

    collectors = producer.Collectors(
        sources=lambda deadline: copy.deepcopy(policy["sources"]),
        host=lambda deadline: next(host_reads),
        vm=lambda deadline: proof["vm_before"],
        management=management,
        nas=lambda deadline: proof["nas"],
        fedora=lambda deadline: (proof["fedora"], proof["dns"]),
        switch=lambda deadline: proof["switch"],
    )
    adapter = producer.Producer(
        collectors,
        Generator(proof["generator"], events, failure),
        monotonic=lambda: 0,
        epoch=lambda: next(epochs),
    )
    return adapter, held, binding, policy, events


def test_success_is_accepted_by_current_schema():
    adapter, held, binding, policy, events = setup()
    proof = adapter(held, binding)
    assert proof["activity"]["successful_replies_in_window"] == 3
    assert acceptance.validate(
        proof,
        binding=binding,
        policy=policy,
    ) == acceptance.digest(proof)
    assert events == ["start", "management", "hold", "stop"]


def test_fixed_generator_factory_uses_source_owned_traffic_process():
    adapter, _, _, _, _ = setup()

    fixed = producer.Producer.with_fixed_generator(adapter.collectors)

    assert isinstance(fixed.generator, r8_guest_generator.FiniteGuestGenerator)
    assert fixed.collectors.fedora is r8_guest_generator.collect_network
    assert fixed.collectors.sources is adapter.collectors.sources
    assert fixed.collectors.host is adapter.collectors.host
    assert fixed.collectors.vm is adapter.collectors.vm
    assert fixed.collectors.management is adapter.collectors.management
    assert fixed.collectors.nas is adapter.collectors.nas
    assert fixed.collectors.switch is adapter.collectors.switch


@pytest.mark.parametrize(
    "field,value",
    [
        ("forward_count", 13),
        ("forward_count", True),
        ("operation_id", "wrong"),
        ("source_binding_sha256", "wrong"),
        ("boundary_observation_sha256", "a" * 64),
        ("extra", "field"),
    ],
)
def test_rejected_binding_never_starts(field, value):
    adapter, held, binding, _, events = setup()
    binding[field] = value
    with pytest.raises(acceptance.Rejected):
        adapter(held, binding)
    assert events == []


def test_source_collection_failure_does_not_stop_unstarted_generator():
    adapter, held, binding, _, events = setup()
    collectors = producer.Collectors(
        sources=lambda deadline: (_ for _ in ()).throw(RuntimeError("source read")),
        host=adapter.collectors.host,
        vm=adapter.collectors.vm,
        management=adapter.collectors.management,
        nas=adapter.collectors.nas,
        fedora=adapter.collectors.fedora,
        switch=adapter.collectors.switch,
    )
    adapter = producer.Producer(
        collectors, adapter.generator, adapter.monotonic, adapter.epoch
    )
    with pytest.raises(RuntimeError, match="source read"):
        adapter(held, binding)
    assert events == []


@pytest.mark.parametrize(
    "failure", ["collection", "start", "finish", "inactive", "stop"]
)
def test_failure_cleans_up_and_never_returns_passing_proof(failure):
    adapter, held, binding, _, events = setup(failure)
    with pytest.raises((RuntimeError, acceptance.Rejected)):
        adapter(held, binding)
    assert events[-1] == "stop"
    assert events.count("stop") == 1


def test_deadline_expiry_stops_without_collection():
    adapter, held, binding, _, events = setup()
    ticks = iter([0, 210, 210, 210])
    adapter = producer.Producer(
        adapter.collectors,
        adapter.generator,
        monotonic=lambda: next(ticks),
        epoch=adapter.epoch,
    )
    with pytest.raises(TimeoutError):
        adapter(held, binding)
    assert events == []


def test_deadline_expiry_before_start_does_not_stop_unstarted_generator():
    adapter, held, binding, _, events = setup()
    ticks = iter([0, 0, 0, 210, 210, 210])
    adapter = producer.Producer(
        adapter.collectors,
        adapter.generator,
        monotonic=lambda: next(ticks),
        epoch=adapter.epoch,
    )

    with pytest.raises(TimeoutError):
        adapter(held, binding)

    assert events == []


@pytest.mark.parametrize("method", ["start", "hold", "stop"])
@pytest.mark.parametrize("result", ["unexpected", "awaitable"])
def test_lifecycle_methods_must_finish_synchronously(method, result):
    adapter, held, binding, _, events = setup()
    generator = adapter.generator
    if result == "awaitable":

        async def pending():
            return None

        value = pending
    else:

        def unexpected():
            return "unexpected"

        value = unexpected
    setattr(generator, method, lambda *args: value())

    with pytest.raises((TypeError, acceptance.Rejected)):
        adapter(held, binding)
    assert events.count("stop") <= 1


def test_cleanup_overrun_is_rejected():
    adapter, held, binding, _, events = setup()

    class Clock:
        now = 0.0

        def __call__(self):
            return self.now

    clock = Clock()
    original_stop = adapter.generator.stop

    def slow_stop(timeout):
        original_stop(timeout)
        clock.now += 2.1

    adapter.generator.stop = slow_stop
    adapter = producer.Producer(
        adapter.collectors,
        adapter.generator,
        monotonic=clock,
        epoch=adapter.epoch,
    )
    with pytest.raises(TimeoutError, match="cleanup exceeded"):
        adapter(held, binding)
    assert events[-1] == "stop"
