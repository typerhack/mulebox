"""One boost per node among running jobs (M16.9, coordinator/job_control.py)."""

from mulebox.coordinator import api
from mulebox.coordinator import store as st

from .helpers import claimed, queued, request
from .test_job_control import act, job
from .test_reservations import acquire, reserve


def heartbeat(store, staging, body, now=50.0):
    return api.handle(store, staging, request("heartbeat", job_id=body["job_id"], lease="worker",
                                              attempt_id=body["attempt_id"]), now).body


def test_boosting_a_second_running_job_takes_the_boost_from_the_first(store, staging):
    first = claimed(store, staging, now=1.0)
    second = claimed(store, staging, now=2.0)
    assert "boost_taken_from" not in act(store, staging, first["job_id"], "boost")
    reply = act(store, staging, second["job_id"], "boost")
    assert reply["boost"] is True and reply["boost_taken_from"] == [first["job_id"]]
    assert job(store, first["job_id"])["boost"] is False
    assert job(store, second["job_id"])["boost"] is True
    assert "boost" not in heartbeat(store, staging, first)  # its worker ends the boost from this
    assert heartbeat(store, staging, second)["boost"] is True


def test_boosting_the_boosted_job_again_takes_nothing(store, staging):
    running = claimed(store, staging, now=1.0)["job_id"]
    act(store, staging, running, "boost")
    assert "boost_taken_from" not in act(store, staging, running, "boost")
    assert job(store, running)["boost"] is True


def test_a_boost_on_another_node_stays(store, staging):
    here = claimed(store, staging, now=1.0, worker="wrk-a")["job_id"]
    there = claimed(store, staging, now=2.0, worker="wrk-b")["job_id"]
    act(store, staging, there, "boost")
    assert "boost_taken_from" not in act(store, staging, here, "boost")
    assert job(store, here)["boost"] is True and job(store, there)["boost"] is True


def test_waiting_jobs_may_all_be_boosted_and_take_nothing(store, staging):
    running = claimed(store, staging, now=1.0)["job_id"]
    act(store, staging, running, "boost")
    waiting = [queued(store, staging, now=float(n)) for n in (2, 3)]
    for job_id in waiting:
        assert "boost_taken_from" not in act(store, staging, job_id, "boost")
    assert all(job(store, job_id)["boost"] for job_id in [running, *waiting])


def test_a_github_run_takes_the_boost_from_a_job_on_its_node(store, staging):
    running = claimed(store, staging, now=1.0, worker="build-1")["job_id"]
    api.handle(store, staging, request("claim", worker="build-1", capabilities=["node"], free_slots=1,
                                       settings={"slots": 2}), 1.5)  # a node with two slots
    run = reserve(store, staging, now=2.0, worker="build-1")
    assert acquire(store, staging, run, now=3.0, slots=2)["state"] == "running"
    act(store, staging, running, "boost")
    assert act(store, staging, run, "boost")["boost_taken_from"] == [running]
    with store.read() as conn:
        assert st.require_job(conn, running)["boost"] == 0
    assert act(store, staging, running, "boost")["boost_taken_from"] == [run]
