"""A GitHub job's steps in its slot: kept apart from mulebox's stages, their usual lengths, and
the slot's progress in `status`, its card and its page."""

from mulebox.common.protocol import MessageType
from mulebox.coordinator import ci_steps, retention
from mulebox.coordinator import progress as coordinator_progress
from mulebox.dashboard.data import DashboardData

from .test_reservations import T0, acquire, call, reserve

STEPS = [("Set up job", 2), ("Run actions/checkout", 4), ("Run tests", 60),
         ("Run actions/checkout", 6)]


def rows(lengths, at=T0, open_last=False):
    out, now = [], at
    for seq, (name, took) in enumerate(lengths):
        last = open_last and seq == len(lengths) - 1
        out.append({"seq": seq, "stage": name, "started_at": now,
                    "finished_at": None if last else now + took,
                    "result": None if last else "passed"})
        now += took
    return out


def held(store, staging, run_id, now):
    job_id = reserve(store, staging, now=now, run_id=run_id)
    acquire(store, staging, job_id, now=now)
    return job_id


def report(store, staging, job_id, steps, now):
    return call(store, staging, "steps", now=now, job_id=job_id, steps=steps)


def passed_runs(store, staging, n):
    for i in range(n):
        start = T0 + i * 1000
        job_id = held(store, staging, str(100 + i), start)
        assert report(store, staging, job_id, rows(STEPS, start), start + 80).type is \
            MessageType.STATUS_OK
        call(store, staging, "release", now=start + 80, job_id=job_id, outcome="passed")


def test_a_slots_steps_are_kept_apart_from_mulebox_stages(store, staging):
    job_id = held(store, staging, "100", T0)
    reply = report(store, staging, job_id, rows(STEPS[:2], open_last=True), T0 + 3)
    assert reply.type is MessageType.STATUS_OK, reply.body
    with store.read() as conn:
        found = ci_steps.for_job(conn, job_id)
        assert conn.execute("SELECT COUNT(*) FROM job_steps").fetchone()[0] == 0
    assert [(r["name"], r["stage"]) for r in found] == [
        ("Set up job", "Set up job\n1"), ("Run actions/checkout", "Run actions/checkout\n1")]
    status = call(store, staging, "status", now=T0 + 4, job_id=job_id).body
    assert status["steps"] == [] and status.get("stage") is None  # mulebox's stages: none


def test_a_repeated_name_is_its_own_row_and_compared_by_its_place(store, staging):
    passed_runs(store, staging, 3)
    job = store.get_job(held(store, staging, "200", T0 + 5000))
    with store.read() as conn:
        found = ci_steps.usual(conn, job)
    assert found == {"runs": 3, "stages": {"Set up job\n1": 2.0, "Run actions/checkout\n1": 4.0,
                                           "Run tests\n1": 60.0, "Run actions/checkout\n2": 6.0}}


def test_steps_of_a_finished_slot_are_taken_only_just_after_its_release(store, staging):
    job_id = held(store, staging, "100", T0)
    call(store, staging, "release", now=T0 + 10, job_id=job_id, outcome="passed")
    assert report(store, staging, job_id, rows(STEPS[:1]), T0 + 12).type is MessageType.STATUS_OK
    late = report(store, staging, job_id, rows(STEPS[:1]), T0 + 10_000)
    assert late.type is MessageType.ERROR


def test_a_bad_row_is_refused(store, staging):
    job_id = held(store, staging, "100", T0)
    bad = report(store, staging, job_id, [{"seq": 0, "stage": "x", "started_at": T0,
                                           "result": "exploded"}], T0 + 1)
    assert bad.type is MessageType.ERROR


def test_progress_by_steps_with_three_passed_runs(store, staging):
    passed_runs(store, staging, 3)
    start = T0 + 5000
    job_id = held(store, staging, "200", start)
    report(store, staging, job_id, rows(STEPS[:3], start, open_last=True), start + 36)
    call(store, staging, "heartbeat", now=start + 36, job_id=job_id, lease="worker",
         activity={"step": "Run tests", "steps_total": 3})
    found = call(store, staging, "status", now=start + 36,
                 job_id=job_id).body["activity"]["progress"]
    # 2 + 4 done, 30 of Run tests' 60: 36 of 72
    assert (found["pct"], found["whole"], found["source"]) == (50, 50, "stages")
    assert (found["step"], found["steps"], found["runs"]) == (3, 4, 3)
    assert found["text"] == ("about 50% (step 3 of 4, Run tests, against the usual length of "
                             "each step over 3 runs)")
    row = DashboardData(store, staging).queue_jobs(start + 36)
    assert [r["doing"]["progress"]["pct"] for r in row if r["job_id"] == job_id] == [50]
    detail = DashboardData(store, staging).job(job_id, start + 36)
    assert detail["ci_usual"]["runs"] == 3


def test_a_test_counter_places_the_step_and_only_its_own_step(store, staging):
    passed_runs(store, staging, 3)
    start = T0 + 5000
    job_id = held(store, staging, "200", start)
    report(store, staging, job_id, rows(STEPS[:3], start, open_last=True), start + 10)
    counter = {"counter": {"runner": "pytest", "done": 50, "total": 100}, "runner": "pytest"}
    call(store, staging, "heartbeat", now=start + 10, job_id=job_id, lease="worker",
         activity={"step": "Run tests", "progress": counter})
    found = call(store, staging, "status", now=start + 10,
                 job_id=job_id).body["activity"]["progress"]
    assert found["pct"] == 50 and found["runner"] == "pytest"  # (6 + 30) of 72
    call(store, staging, "heartbeat", now=start + 11, job_id=job_id, lease="worker",
         activity={"step": "Set up job", "progress": counter})  # an older step's reading
    found = call(store, staging, "status", now=start + 11,
                 job_id=job_id).body["activity"]["progress"]
    assert found["runner"] is None and found["pct"] == 15  # (6 + 5) of 72, by time alone


def test_with_fewer_runs_the_steps_the_job_lists_count_and_none_without_them(store, staging):
    passed_runs(store, staging, 2)
    start = T0 + 5000
    job_id = held(store, staging, "200", start)
    report(store, staging, job_id, rows(STEPS[:3], start, open_last=True), start + 10)
    call(store, staging, "heartbeat", now=start + 10, job_id=job_id, lease="worker",
         activity={"step": "Run tests"})
    assert call(store, staging, "status", now=start + 10,
                job_id=job_id).body["activity"]["progress"] is None
    call(store, staging, "heartbeat", now=start + 11, job_id=job_id, lease="worker",
         activity={"step": "Run tests", "steps_total": 5})
    found = call(store, staging, "status", now=start + 11,
                 job_id=job_id).body["activity"]["progress"]
    # "Set up job" is the runner's own, not one the job lists: checkout done, Run tests the 2nd
    assert (found["pct"], found["source"], found["step"], found["steps"]) == (20, "steps", 2, 5)
    assert found["text"].startswith("about 20% (step 2 of 5, counting the steps the job lists")


def test_a_finished_slot_has_no_progress(store, staging):
    passed_runs(store, staging, 3)
    job = store.get_job(held(store, staging, "200", T0 + 5000))
    with store.read() as conn:
        assert coordinator_progress.for_ci(conn, {**job, "state": "finished"},
                                           ci_steps.keyed([{**r, "name": r["stage"]} for r in rows(STEPS)]),
                                           T0) is None


def test_old_steps_go_with_old_stages(store, staging):
    passed_runs(store, staging, 1)
    _, gone = retention.sweep(store, staging, T0 + 400 * 86400, log_days=30, step_days=90)
    assert gone == 4
    with store.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM ci_steps").fetchone()[0] == 0


def test_a_name_that_looks_like_a_repeat_is_not_taken_for_one(store, staging):
    lengths = [("Build", 2), ("Build", 4), ("Build (2)", 8)]
    for i in range(3):
        start = T0 + i * 1000
        job_id = held(store, staging, str(100 + i), start)
        report(store, staging, job_id, rows(lengths, start), start + 20)
        call(store, staging, "release", now=start + 20, job_id=job_id, outcome="passed")
    start = T0 + 5000
    job_id = held(store, staging, "200", start)
    report(store, staging, job_id, rows(lengths, start, open_last=True), start + 7)
    call(store, staging, "heartbeat", now=start + 7, job_id=job_id, lease="worker",
         activity={"step": "Build (2)"})
    found = call(store, staging, "status", now=start + 7,
                 job_id=job_id).body["activity"]["progress"]
    assert (found["step"], found["steps"], found["stage"]) == (3, 3, "Build (2)")
    assert found["pct"] == 50  # 2 + 4 done, 1 of 8: 7 of 14
