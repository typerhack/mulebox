"""CI's question job goes past the line in its node's quick place (coordinator/gate_job.py)."""

from .test_reservations import T0, acquire, reserve


def full_node(store, staging):
    """build-1 with its one slot taken by a run, and another run waiting."""
    busy = reserve(store, staging, T0, run_id="1")
    assert acquire(store, staging, busy, T0 + 1)["state"] == "running"
    waiting = reserve(store, staging, T0 + 2, run_id="2", runner="build-1-b")
    assert acquire(store, staging, waiting, T0 + 3)["state"] == "queued"


def test_the_question_job_starts_with_every_slot_busy(store, staging):
    full_node(store, staging)
    gate = reserve(store, staging, T0 + 4, run_id="3", runner="build-1-c", job="mulebox-gate")
    assert acquire(store, staging, gate, T0 + 5)["state"] == "running"


def test_another_job_of_that_run_waits(store, staging):
    full_node(store, staging)
    other = reserve(store, staging, T0 + 4, run_id="3", runner="build-1-c", job="test")
    assert acquire(store, staging, other, T0 + 5)["state"] == "queued"


def test_a_second_question_job_waits_while_the_place_is_taken(store, staging):
    full_node(store, staging)
    first = reserve(store, staging, T0 + 4, run_id="3", runner="build-1-c", job="mulebox-gate")
    assert acquire(store, staging, first, T0 + 5)["state"] == "running"
    second = reserve(store, staging, T0 + 6, run_id="4", runner="build-1-d", job="mulebox-gate")
    assert acquire(store, staging, second, T0 + 7)["state"] == "queued"
