"""Time saved apart from job minutes (coordinator/time_saved.py, M34.6)."""

from mulebox.common.protocol import MessageType
from mulebox.coordinator import store as st
from mulebox.coordinator import time_saved
from mulebox.coordinator.stats_api import answer

from .test_attendance import T0, call
from .test_passed import TREE, ran
from .test_stats import DAY
from .test_stats import ran as ran_for

RUN = "https://github.com/example-org/example-app/actions/runs/"


def steps(store, job_id, seconds, start=T0 - 500):
    with store.write() as conn:
        conn.execute("INSERT INTO job_steps (job_id, seq, stage, started_at, finished_at) "
                     "VALUES (?, 1, 'command', ?, ?)", (job_id, start, start + seconds))


def answered(store, project="example-app", job="check", passed=1, usual_s=240.0, at=T0,
             run_url=None):
    with store.write() as conn:
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, run_url, "
                     "asked_at, usual_s) VALUES (?, ?, ?, ?, 'w', ?, ?, ?)",
                     (project, job, TREE, passed, run_url, at, usual_s if passed else None))


def saved(store, start=0.0, end=T0 + DAY, project=None):
    with store.read() as conn:
        return time_saved.summary(conn, start, end, project)


def test_a_yes_keeps_the_usual_length_it_had(store, staging):
    job = ran(store, staging)
    steps(store, job["job_id"], 250)
    reply = call(store, staging, "passed", T0 + 100, project="example-app", job="check",
                 argv=["pnpm", "check"], tree=TREE)
    assert reply.type is MessageType.PASSED_OK and reply.body["passed"] is True
    reply = call(store, staging, "passed", T0 + 100, project="example-app", job="check",
                 argv=["pnpm", "check"], tree="e" * 64)
    with store.read() as conn:
        rows = [tuple(r) for r in conn.execute("SELECT passed, usual_s FROM gate_answers")]
    assert rows == [(1, 250.0), (0, None)]


def test_ci_runs_not_run_count_yeses_at_their_usual_length(store, staging):
    answered(store, run_url=RUN + "1")
    answered(store, run_url=RUN + "1", usual_s=900.0)  # a re-run counts once, at the first yes
    answered(store, run_url=RUN + "2", passed=0)
    answered(store, run_url=RUN + "3", usual_s=None)  # no usual length yet
    answered(store, project="mulebox", usual_s=60.0)
    answered(store, at=T0 + 2 * DAY)  # outside the range
    ci = saved(store)["ci"]
    assert (ci["asked"], ci["yes"], ci["seconds"], ci["no_length"]) == (4, 3, 300.0, 1)
    assert [(r["project"], r["asked"], r["yes"], r["seconds"]) for r in ci["by"]] == [
        ("example-app", 3, 2, 240.0), ("mulebox", 1, 1, 60.0)]
    assert saved(store, project="mulebox")["ci"]["yes"] == 1
    assert saved(store)["since"] == T0


def test_related_runs_beside_an_estimate_of_the_full_runs(store, staging):
    full = ran_for(store, staging, T0 - 1000, 600, project="example-app", outcome="passed")
    with store.write() as conn:
        st.update_job(conn, full, job="check")
    steps(store, full, 600)
    for seconds in (30, 50):
        ran_for(store, staging, T0, seconds, project="example-app", scope="related",
                narrows="check", outcome="passed")
    ran_for(store, staging, T0, 20, project="example-app", scope="related",
            outcome="passed")  # an older client: no full job named
    ran_for(store, staging, T0, 999, project="example-app", outcome="passed")  # a full run
    related = saved(store)["related"]
    assert (related["runs"], related["seconds"], related["estimate_s"],
            related["no_estimate"]) == (3, 100.0, 1200.0, 1)
    assert related["estimated_s"] == 80.0 and related["since"] == T0
    assert saved(store, project="mulebox")["related"]["runs"] == 0


def test_the_stats_reply_carries_saved_apart_from_the_totals(store, staging):
    answered(store)
    found = answer(store, {"from": 0.0}, T0 + 10)
    assert found["saved"]["ci"]["seconds"] == 240.0
    assert found["total"]["seconds"] == 0.0


def test_an_old_yes_with_no_kept_length_takes_todays(store, staging):
    job = ran(store, staging)
    steps(store, job["job_id"], 120)
    answered(store, usual_s=None)  # given before 1.131.0
    answered(store, job="lint", usual_s=None)  # and a job with no history at all
    ci = saved(store)["ci"]
    assert (ci["yes"], ci["seconds"], ci["no_length"]) == (2, 120.0, 1)
