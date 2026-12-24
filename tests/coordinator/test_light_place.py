"""The light place: a job that hardly uses the node holds none of its slots (light_place.py)."""

import json

from mulebox.coordinator import (api, beside, light_place, light_runs, light_state, light_words,
                                 queue, sizes, workers)
from mulebox.coordinator import store as st
from mulebox.dashboard.data import DashboardData

from .helpers import queued, request
from .test_quick_lane import GB, T, load
from .test_reservations import acquire, reserve

CAPS = ["node", "docker", "job-slices"]
QUIET = {"peak_cores": 2.4, "cpu_s": 40.0, "samples": 60, "peak_memory": GB, "unseen": []}


def finished(store, staging, usage, duration=600.0, at=10.0, **fields):
    job_id = queued(store, staging, now=at, **fields)
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished' WHERE job_id = ?", (job_id,))
        st.update_job(conn, job_id, outcome="passed", started_at=at, finished_at=at + duration,
                      duration_s=duration, worker="wrk-a", usage=usage)
    return job_id


def past(store, staging, job="scan", usage=QUIET, runs=5, **fields):
    for n in range(runs):
        finished(store, staging, usage, at=10.0 + n, job=job, **fields)


def exceptions(store, *slots, off=()):
    with store.write() as conn:
        light_state.save_choices(conn, list(off), list(slots), {"at": 1.0})


SCAN = ("example-app", "scan", "job", "")


def claim(store, now, free, worker="wrk-a", **extra):
    extra = {"light": True, "slots": 2, "load": load(), **extra}
    return queue.claim(store, worker, extra.pop("caps", CAPS), free, 10, now=now, **extra)


def judged(store, job_id):
    with store.read() as conn:
        return light_runs.judge(conn, st.require_job(conn, job_id))


# -- the rule ------------------------------------------------------------------------------

def test_a_job_is_light_by_its_average_so_a_burst_is_fine(store, staging):
    past(store, staging)
    found = judged(store, queued(store, staging, now=T, job="scan"))
    assert found["light"] and found["runs"] == 5 and found["cores"] < 0.1
    assert found["memory"] == GB


def test_a_job_is_not_light_with_one_busy_run_too_few_or_unwatched_ones(store, staging):
    past(store, staging, runs=4)
    assert judged(store, queued(store, staging, now=T, job="scan"))["code"] == "counting"
    finished(store, staging, {**QUIET, "cpu_s": 700.0}, at=20.0, job="scan")
    assert judged(store, queued(store, staging, now=T, job="scan"))["code"] == "busy"
    old = {k: v for k, v in QUIET.items() if k != "unseen"}  # nobody watched for builds
    past(store, staging, job="old", usage=old)
    assert judged(store, queued(store, staging, now=T, job="old"))["code"] == "counting"


def test_a_job_docker_builds_for_is_never_light(store, staging):
    past(store, staging, runs=4)
    finished(store, staging, {**QUIET, "unseen": ["docker build"]}, at=20.0, job="scan")
    found = judged(store, queued(store, staging, now=T, job="scan"))
    assert (found["code"], found["unseen"]) == ("unseen", ["docker build"])


def test_a_changed_command_starts_again(store, staging):
    past(store, staging)
    assert judged(store, queued(store, staging, now=T, job="scan",
                                argv=["other", "command"]))["code"] == "counting"


# -- the place -----------------------------------------------------------------------------

def test_a_light_job_leaves_both_slots_to_the_heavy_ones(store, staging):
    past(store, staging)
    scan = queued(store, staging, now=T, job="scan")
    heavy = [queued(store, staging, now=T + n, job=f"build{n}", project=f"p{n}") for n in (1, 2, 3)]
    first = claim(store, T + 4, 2)
    assert (first["job_id"], first["place"]) == (scan, "light")
    assert [claim(store, T + 5, 2)["job_id"], claim(store, T + 6, 1)["job_id"]] == heavy[:2]
    assert claim(store, T + 7, 0) is None  # both slots and the place are taken
    with store.read() as conn:
        assert queue.active_on(conn, "wrk-a") == 2 and beside.placed(conn) == {scan}
        assert queue.active_on(conn, "wrk-a", beside=True) == 3  # an upgrade waits for it too
        assert len(sizes.running(conn, "wrk-a")) == 2


def test_it_starts_beside_two_full_slots_past_a_heavy_job_that_waits(store, staging):
    past(store, staging)
    for n in (1, 2, 3):
        queued(store, staging, now=T + n, job="build", project=f"p{n}")
    claim(store, T + 4, 2), claim(store, T + 5, 1)
    scan = queued(store, staging, now=T + 6, job="scan")
    with store.write() as conn:
        workers.touch(conn, "wrk-a", T + 7, load())
    assert claim(store, T + 8, 0)["job_id"] == scan


def test_it_waits_for_a_slot_while_the_place_is_off_excepted_or_the_node_cannot(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="scan")
    exceptions(store, off=["wrk-a"])
    assert claim(store, T + 1, 0) is None
    exceptions(store, SCAN)
    assert claim(store, T + 2, 0) is None
    exceptions(store)
    assert claim(store, T + 3, 0, caps=["node", "docker"]) is None  # no slices
    assert claim(store, T + 4, 0, light=False) is None  # an older worker
    assert claim(store, T + 5, 0, load=load(available=GB // 2)) is None  # not the memory
    assert claim(store, T + 6, 0)["place"] == "light"


def test_a_job_that_is_not_light_takes_a_slot(store, staging):
    past(store, staging, usage={**QUIET, "cpu_s": 900.0})
    scan = queued(store, staging, now=T, job="scan")
    taken = claim(store, T + 1, 1)
    assert taken["job_id"] == scan and "place" not in taken


def test_only_a_jobs_newest_runs_are_read(store, staging, monkeypatch):
    past(store, staging)
    monkeypatch.setattr(light_runs, "_JOB", light_runs._JOB.replace(
        f"LIMIT {light_runs.LOOKED}", "LIMIT 2"))
    assert judged(store, queued(store, staging, now=T, job="scan"))["runs"] == 2


def test_readings_without_the_cpu_used_cover_no_time(store, staging):
    past(store, staging, usage={**QUIET, "cpu_samples": 6})  # 60 readings, 1 minute of 10 known
    assert judged(store, queued(store, staging, now=T, job="scan"))["code"] == "counting"


def test_room_is_kept_for_a_big_light_job_the_place_cannot_hold(store, staging):
    past(store, staging)
    past(store, staging, job="big", project="p-big", usage={**QUIET, "peak_memory": 900 * GB})
    queued(store, staging, now=T, job="build")
    claim(store, T + 1, 2)
    queued(store, staging, now=T + 2, job="big", project="p-big", size={"cores": 4})
    queued(store, staging, now=T + 3, job="scan")
    assert claim(store, T + 4, 1) is None


def test_no_place_while_room_is_kept_for_a_big_job(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="build")
    claim(store, T + 1, 2)
    queued(store, staging, now=T + 2, job="big", project="p-big", size={"cores": 4})
    queued(store, staging, now=T + 3, job="scan")
    assert claim(store, T + 4, 1) is None


def test_a_boosted_light_job_gets_a_slot(store, staging):
    past(store, staging)
    scan = queued(store, staging, now=T, job="scan")
    with store.write() as conn:
        st.update_job(conn, scan, boost=1)
    assert "place" not in claim(store, T + 1, 1)


def beat(store, staging, job, now, **usage):
    return api.handle(store, staging, request(
        "heartbeat", lease="worker", job_id=job["job_id"], attempt_id=job["attempt_id"],
        activity={"usage": {"samples": 9, "peak_cores": 3.0, "unseen": [], **usage}}), now)


def test_a_run_that_turns_heavy_goes_on_and_counts_as_a_slot(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="scan")
    for n in (1, 2, 3):
        queued(store, staging, now=T + n, job="build", project=f"p{n}")
    light = claim(store, T + 4, 2)
    claim(store, T + 5, 2)
    beat(store, staging, light, T + 60, cpu_s=590.0)  # within one core over its usual 10 minutes
    with store.read() as conn:
        assert beside.placed(conn) == {light["job_id"]}
    reply = beat(store, staging, light, T + 90, cpu_s=640.0)
    assert not reply.body.get("cancel") and reply.body["light_place"] is True
    with store.read() as conn:
        assert beside.placed(conn) == set() and queue.active_on(conn, "wrk-a") == 2
        assert light_state.left(conn)[light["job_id"]]["code"] == "busy"
        assert light_place.turned(conn, "wrk-a") == 1
    # The worker still counts it beside its slots, so it says one is free: none is.
    assert claim(store, T + 91, 1, light=False) is None
    again = queued(store, staging, now=T + 91, job="scan", branch="other")
    assert claim(store, T + 92, 1) is None  # the place stays its own until it ends
    with store.read() as conn:
        rows = [dict(conn.execute("SELECT * FROM jobs WHERE job_id = ?", (again,)).fetchone())]
        rows[0]["argv"] = json.loads(rows[0]["argv"])
        assert light_words.for_rows(conn, rows)[again]["after"] == [light["job_id"]]
    row = DashboardData(store, staging).machines(T + 92)["machines"][0]
    assert row["light_place"] == "busy" and row["free_slots"] == 0
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished' WHERE job_id = ?", (light["job_id"],))
    assert claim(store, T + 93, 0)["job_id"] == again


def test_a_meter_that_starts_again_does_not_forget_what_the_run_used(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="scan")
    light = claim(store, T + 1, 1)
    beat(store, staging, light, T + 60, cpu_s=500.0)
    beat(store, staging, light, T + 90, cpu_s=5.0)
    with store.read() as conn:
        assert light_state.places(conn)["wrk-a"]["cpu_before"] == 500.0
    beat(store, staging, light, T + 200, cpu_s=120.0)
    with store.read() as conn:
        assert light_state.left(conn)[light["job_id"]]["code"] == "busy"


def test_a_build_seen_in_a_light_run_takes_it_out_of_the_place(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="scan")
    light = claim(store, T + 1, 1)
    beat(store, staging, light, T + 5, cpu_s=0.1, unseen=["docker build"])
    with store.read() as conn:
        assert light_state.left(conn)[light["job_id"]]["unseen"] == ["docker build"]


def test_a_job_that_ended_frees_the_place(store, staging):
    past(store, staging)
    queued(store, staging, now=T, job="scan")
    light = claim(store, T + 1, 1)
    again = queued(store, staging, now=T + 2, job="scan", branch="other")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished' WHERE job_id = ?", (light["job_id"],))
        workers.touch(conn, "wrk-a", T + 3, load())
    assert claim(store, T + 4, 0)["job_id"] == again


# -- GitHub runs ---------------------------------------------------------------------------

def test_a_light_github_run_takes_the_place_beside_full_slots(store, staging):
    first = reserve(store, staging, now=1.0, workflow="ci")
    with store.read() as conn:
        run = st.require_job(conn, first)
    with store.write() as conn:
        for n in range(5):
            st.insert_job(conn, {**{k: run[k] for k in ("project", "job", "kind", "pinned_worker",
                                                       "runner", "workflow", "argv", "base_commit", "timeout_min", "needs", "client")},
                                 "job_id": f"job-{n}", "idempotency_key": f"past-{n}",
                                 "fingerprint": "", "state": "finished", "created_at": 1.0 + n})
            st.update_job(conn, f"job-{n}", outcome="passed", duration_s=600.0, usage=QUIET)
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'failed' WHERE job_id = ?",
                     (first,))
    worker = run["pinned_worker"]
    for n in (1, 2):
        queued(store, staging, now=T + n, job="build", project=f"p{n}")
    claim(store, T + 3, 2, worker=worker), claim(store, T + 4, 1, worker=worker)
    with store.write() as conn:
        workers.touch(conn, worker, T + 5, load())
    second = reserve(store, staging, now=T + 6, run_id="200", workflow="ci")
    assert acquire(store, staging, second, now=T + 7, slots=2)["state"] == "running"
    with store.read() as conn:
        assert light_state.placed(conn) == {second}
        assert queue.active_on(conn, worker) == 2


def test_a_run_whose_hook_names_no_workflow_is_not_judged():
    assert light_runs.judge(None, {"kind": "runner", "workflow": None})["code"] == "no_workflow"


def test_a_store_with_a_broken_record_reads_as_none(store):
    with store.write() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES (?, ?), (?, ?)",
                     (light_state.CHOICES_KEY, "[", light_state.PLACES_KEY, json.dumps([1])))
    with store.read() as conn:
        assert light_state.choices(conn)["slots"] == [] and light_state.placed(conn) == set()
