"""What the node answered a smart CI run, matched to the run's row (smart_answers.py, M33.14)."""

from mulebox.common.protocol import MessageType
from mulebox.common.run_keys import job_key
from mulebox.coordinator import history_api, smart_answers
from mulebox.dashboard.data import DashboardData

from .test_passed import ask
from .test_reservations import REPO, acquire, call, reserve
from .test_stats import ran

RUN = "https://github.com/example-org/example-app/actions/runs/"


def runner(store, staging, run, start, end, job="test"):
    return ran(store, staging, start, end - start, kind="runner", client="github", job=job,
               run_url=RUN + run, finished_at=end, outcome="passed",
               ci_result={"result": "succeeded"})


def answered(store, run, at, passed=1, job_id=None, usual_s=360.0, asked_by=None):
    with store.write() as conn:
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, job_id, run_url, "
                     "asked_at, usual_s, asked_by) VALUES ('example-app', 'check', 't', ?, ?, ?, "
                     "?, ?, ?, ?)",
                     (passed, "these files passed the full job" if passed else
                      "no full pass of exactly these files in the last 24 hours", job_id,
                      RUN + run if run else None, at, usual_s if passed else None, asked_by))


def found(store, ids):
    with store.read() as conn:
        rows = [dict(conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone())
                for job_id in ids]
        return smart_answers.for_rows(conn, rows)


def test_a_yes_is_matched_to_its_run_with_the_job_it_rests_on(store, staging):
    gate = ran(store, staging, 900.0, 300, left_out=0, finished_at=1200.0, outcome="passed")
    ci = runner(store, staging, "1", 1300.0, 1320.0)
    answered(store, "1", 1305.0, job_id=gate)
    assert found(store, [ci]) == {ci: [{
        "passed": True, "why": "these files passed the full job", "job": "check", "job_id": gate,
        "asked_at": 1305.0, "usual_s": 360.0, "passed_at": 1200.0, "took_s": 300.0,
        "asked_in": None, "skipped": []}]}


def test_a_no_says_why(store, staging):
    ci = runner(store, staging, "2", 1300.0, 1800.0)
    answered(store, "2", 1310.0, passed=0)
    (answer,) = found(store, [ci])[ci]
    assert answer["passed"] is False and "passed_at" not in answer
    assert answer["why"].startswith("no full pass")


def test_each_attempt_gets_the_answer_its_own_row_asked(store, staging):
    first = runner(store, staging, "3", 1000.0, 1100.0)
    again = runner(store, staging, "3", 2000.0, 2100.0)
    answered(store, "3", 1010.0, passed=0, asked_by=first)
    answered(store, "3", 2010.0, asked_by=again)
    got = found(store, [first, again])
    assert [a["passed"] for a in got[first]] == [False]
    assert [a["passed"] for a in got[again]] == [True]


def test_an_older_answer_is_shown_only_when_its_run_had_one_row_here(store, staging):
    left = runner(store, staging, "4", 1000.0, 1100.0, job="lint")
    right = runner(store, staging, "4", 1000.0, 1100.0, job="test")  # side by side
    answered(store, "4", 1050.0)
    first = runner(store, staging, "8", 1000.0, 1100.0)
    again = runner(store, staging, "8", 2000.0, 2100.0)  # a re-run: two rows, whose is it?
    answered(store, "8", 1010.0)
    lone = runner(store, staging, "5", 1000.0, 1100.0)
    answered(store, "5", 5000.0)  # the only row of its run ever: its own, whenever asked
    answered(store, None, 1050.0)  # asked with no run address
    assert found(store, [left, right, first, again, lone]).keys() == {lone}


def test_an_answer_whose_question_named_no_row_here_goes_nowhere(store, staging):
    ci = runner(store, staging, "9", 1000.0, 1100.0)
    answered(store, "9", 1050.0, asked_by="")  # a job of the run on a runner not this node's
    assert found(store, [ci]) == {}


def _on_node(store, staging, run_id, job, now):
    job_id = reserve(store, staging, now=now, run_id=run_id, job=job,
                     run_url=RUN + run_id, runner=f"build-1-{job}")
    acquire(store, staging, job_id, now=now, slots=2)
    return job_id, job_key(REPO, run_id, "1", job, f"build-1-{job}")


def _smart(store, job_id):
    with store.read() as conn:
        rows = {row["job_id"]: row for row in history_api.page(conn, {}, None)["jobs"]}
    return rows[job_id].get("smart")


def _end(store, staging, job_id, now):
    reply = call(store, staging, "release", now=now, job_id=job_id, outcome="passed")
    assert reply.type is not MessageType.ERROR, reply.body


def test_the_node_records_which_row_asked_and_shows_it_there_only(store, staging):
    """Two jobs of one run on the node: the question names its own reservation, and the
    answer is on that row, not its neighbour (by address and time either could have asked)."""
    lint, _ = _on_node(store, staging, "11", "lint", 1000.0)
    test, key = _on_node(store, staging, "11", "test", 1000.0)
    ask(store, staging, now=1010.0, run_url=RUN + "11", reservation=key)
    for job_id in (lint, test):
        _end(store, staging, job_id, 1100.0)
    assert _smart(store, lint) is None
    assert [a["passed"] for a in _smart(store, test)] == [False]


def test_a_question_from_a_runner_this_node_does_not_reserve_is_not_shown(store, staging):
    """The run's other job ran on a GitHub-hosted runner and asked while this one was on the
    node: the key it named is no row here, so the node's row says nothing."""
    here, _ = _on_node(store, staging, "12", "lint", 1000.0)
    ask(store, staging, now=1010.0, run_url=RUN + "12",
        reservation=job_key(REPO, "12", "1", "test", "GitHub Actions 3"))
    _end(store, staging, here, 1100.0)
    assert _smart(store, here) is None
    with store.read() as conn:
        assert conn.execute("SELECT asked_by FROM gate_answers").fetchone()[0] == ""


def test_history_rows_carry_the_answer(store, staging):
    ci = runner(store, staging, "6", 1300.0, 1320.0)
    plain = runner(store, staging, "7", 1300.0, 1320.0)
    answered(store, "6", 1305.0)
    with store.read() as conn:
        rows = {row["job_id"]: row for row in history_api.page(conn, {}, None)["jobs"]}
    assert rows[ci]["run_kind"] == "ci" and rows[ci]["smart"][0]["passed"] is True
    assert "smart" not in rows[plain]


def test_the_queue_carries_the_answer_on_the_running_row_that_asked(store, staging):
    """The card's line (M34.8): a running GitHub run has the node's answer as soon as it asked."""
    asked, key = _on_node(store, staging, "13", "test", 1000.0)
    other, _ = _on_node(store, staging, "13", "lint", 1000.0)
    ask(store, staging, now=1010.0, run_url=RUN + "13", reservation=key)
    rows = {row["job_id"]: row for row in DashboardData(store, staging).queue_jobs(1020.0)}
    assert [a["passed"] for a in rows[asked]["smart"]] == [False]
    assert "smart" not in rows[other]


def test_an_answer_carries_the_step_that_asked_and_what_it_skipped(store, staging):
    """M34.8: the run's steps as its worker reported them prove which steps the yes skipped."""
    from mulebox.coordinator import ci_steps
    gate = ran(store, staging, 900.0, 300, left_out=0, finished_at=1200.0, outcome="passed")
    ci = runner(store, staging, "14", 1300.0, 1320.0)
    answered(store, "14", 1306.5, job_id=gate, asked_by=ci)
    rows = ci_steps.rows_from({"steps": [
        {"seq": 0, "stage": "Checkout", "started_at": 1302.0, "finished_at": 1306.0, "result": "passed"},
        {"seq": 1, "stage": "Ask the node", "started_at": 1306.0, "finished_at": 1307.0, "result": "passed",
         "step_id": "ask", "asks": True},
        {"seq": 2, "stage": "Test", "started_at": 1307.0, "finished_at": 1307.0, "result": "skipped",
         "step_id": "__run", "condition": "success() && steps.ask.outputs.passed != 'true'"},
        {"seq": 3, "stage": "Lint", "started_at": 1307.0, "finished_at": 1307.0, "result": "skipped",
         "condition": "failure()"},
        {"seq": 4, "stage": "Build", "started_at": 1307.0, "finished_at": 1307.0, "result": "skipped",
         "condition": "steps.scope.outputs.docs_only != 'true' && steps.ask.outputs.passed != 'true'",
         "skipped_on": "ask"},
        {"seq": 5, "stage": "Docs", "started_at": 1307.0, "finished_at": 1307.0, "result": "skipped",
         "condition": "success() && steps.ask.outputs.passed != 'true'", "skipped_on": ""}]})
    with store.write() as conn:
        ci_steps.save(conn, ci, rows)
    (answer,) = found(store, [ci])[ci]
    assert answer["asked_in"] == {"name": "Ask the node", "started_at": 1306.0}
    assert answer["skipped"] == [{"name": "Test", "started_at": 1307.0}, {"name": "Build", "started_at": 1307.0}]
