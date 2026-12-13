"""A running job's progress in `status`, the check-ins and the watch stream's notices."""

import json

from mulebox.coordinator import progress

from .helpers import queued
from .test_attendance import T0, beat, call, running, stream


def passed_before(store, staging, runners):
    """A finished passing run of the same job, with the counts test_proof.py keeps."""
    job_id = queued(store, staging, T0 - 100)
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'passed', tests = ? "
                     "WHERE job_id = ?", (json.dumps({"runners": runners}), job_id))
    return job_id


def test_status_gives_tests_seen_against_the_last_pass(store, staging):
    passed_before(store, staging, {"cargo": {"ran": 190, "skipped": 10}})
    job = running(store, staging)
    beat(store, staging, job, T0 + 40, progress={"counter": None, "seen": {"cargo": 50},
                                                 "runner": "cargo", "announced": 60})
    found = call(store, staging, "status", T0 + 42, job_id=job["job_id"]).body["activity"]
    assert found["progress"]["pct"] == 25 and found["progress"]["source"] == "tests"


def test_a_counter_off_the_wire_is_checked(store, staging):
    job = running(store, staging)
    beat(store, staging, job, T0 + 40, progress={
        "counter": {"runner": "pytest", "done": 45, "total": 100}, "runner": "pytest"})
    found = call(store, staging, "status", T0 + 42, job_id=job["job_id"]).body["activity"]
    assert found["progress"]["text"] == "45% (pytest's own counter)"
    beat(store, staging, job, T0 + 50, progress={"counter": {"runner": "pytest", "done": 450,
                                                             "total": 100}})
    assert call(store, staging, "status", T0 + 52,
                job_id=job["job_id"]).body["activity"]["progress"] is None


def test_an_older_worker_with_no_reading_and_no_history_shows_none(store, staging):
    job = running(store, staging)
    beat(store, staging, job, T0 + 40, idle_s=0.0)
    assert call(store, staging, "status", T0 + 42,
                job_id=job["job_id"]).body["activity"]["progress"] is None


def test_the_last_pass_is_of_the_same_command(store, staging):
    passed_before(store, staging, {"pytest": {"ran": 10, "skipped": 0}})
    job = store.get_job(running(store, staging)["job_id"])
    with store.read() as conn:
        assert progress.last_counts(conn, job) == {"pytest": {"ran": 10, "skipped": 0}}
        assert progress.last_counts(conn, {**job, "argv": ["other"]}) == {}


def test_the_stream_tells_each_tenth_once(store, staging):
    job = running(store, staging)

    def told(now, done):
        beat(store, staging, job, now, progress={
            "counter": {"runner": "pytest", "done": done, "total": 100}, "runner": "pytest"})
        return [b["progress"] for b in stream(store, staging, job["job_id"], now, log=False)
                if "progress" in b]

    assert told(T0 + 10, 5) == []
    first = told(T0 + 20, 34)
    assert [(p["pct"], p["number"]) for p in first] == [(34, 1)]
    teller = progress.Teller()
    row = store.get_job(job["job_id"])
    with store.read() as conn:
        assert teller.notices(conn, row, [], T0 + 30)[0][1]["pct"] == 34
        assert teller.notices(conn, row, [], T0 + 40) == []  # the same tenth


def test_a_count_with_no_history_is_given_and_never_announced(store, staging):
    """M33.10: a `mulebox run` of vitest, new each time: its count, with no percentage."""
    job = running(store, staging)
    beat(store, staging, job, T0 + 40, progress={"counter": None, "seen": {"vitest": 466},
                                                 "runner": "vitest"})
    found = call(store, staging, "status", T0 + 42, job_id=job["job_id"]).body["activity"]
    assert found["progress"]["source"] == "count" and found["progress"]["pct"] is None
    assert found["progress"]["done"] == 466
    assert not [b for b in stream(store, staging, job["job_id"], T0 + 43, log=False)
                if "progress" in b]
