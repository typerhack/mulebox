"""What kind of run, in History (M33.14): run_kinds.py's word and filter, the period and its
counts (history_query.py, history_counts.py, history_api.py)."""

import pytest

from mulebox.coordinator import gate_mark, history_api, history_query, run_kinds
from mulebox.coordinator import store as st
from mulebox.coordinator.errors import BadRequest

from .test_stats import ran

DAY = 86400.0


def done(store, staging, end, outcome="passed", **fields):
    """A finished job that ended at `end`."""
    return ran(store, staging, end - 30, 30, outcome=outcome, finished_at=end, **fields)


@pytest.fixture
def jobs(store, staging):
    """One job of every kind and the cases near a gate; {name: job_id}."""
    with store.write() as conn:  # CI asked about example-app/check: it is a gate job
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, asked_at) "
                     "VALUES ('example-app', 'check', 't', 1, 'w', 1)")
    made = {
        "gate": done(store, staging, DAY + 10, left_out=0),
        "related": done(store, staging, DAY + 20, scope="related", narrows="check", job="related"),
        "ordinary": done(store, staging, DAY + 30, job="build", left_out=0),
        "from_stage": done(store, staging, DAY + 40, left_out=0, from_stage="command"),
        "fewer": done(store, staging, DAY + 50, left_out=0, tests={"fewer": "flaky"}),
        "shard": done(store, staging, DAY + 60, left_out=0, group_id="g1"),
        "old_client": done(store, staging, DAY + 70),  # left_out unknown: never a gate
        "ci": done(store, staging, DAY + 80, "failed", kind="runner", client="github",
                   ci_result={"result": "failed"}),
        "upgrade": done(store, staging, DAY + 90, kind="upgrade", job="upgrade"),
        "hold": done(store, staging, DAY + 100, "cancelled", kind="hold", job="hold"),
        "yesterday": done(store, staging, 50.0, left_out=0),
    }
    return made


def kinds_of(store, ids):
    with store.read() as conn:
        seen = gate_mark.gates(conn)
        return {name: run_kinds.of(st.fetch_job(conn, job_id), seen) for name, job_id in ids.items()}


def test_every_job_has_one_kind(store, jobs):
    assert kinds_of(store, jobs) == {
        "gate": "gate", "related": "related", "ordinary": "ordinary", "from_stage": "ordinary",
        "fewer": "ordinary", "shard": "ordinary", "old_client": "ordinary", "ci": "ci",
        "upgrade": "upgrade", "hold": "hold", "yesterday": "gate"}


def test_the_filter_finds_exactly_the_jobs_the_word_names(store, jobs):
    named = kinds_of(store, jobs)
    with store.read() as conn:
        for kind in run_kinds.KINDS:
            where, params = history_query.where({"run_kind": kind})
            found = {row["job_id"] for row in st.select_jobs(conn, where, params, "seq")}
            assert found == {jobs[name] for name, said in named.items() if said == kind}, kind


def test_history_rows_carry_their_kind_and_the_period_its_counts(store, jobs):
    with store.read() as conn:
        page = history_api.page(conn, {}, None, 50, (DAY, 2 * DAY))
    assert len(page["jobs"]) == 10  # yesterday's is outside
    assert {row["run_kind"] for row in page["jobs"]} == set(run_kinds.KINDS)
    assert page["counts"] == {"total": 10, "passed": 8, "failed": 1, "cancelled": 1, "other": 0}
    assert page["kinds"] == {"gate": 1, "related": 1, "ordinary": 5, "ci": 1, "upgrade": 1,
                             "hold": 1}


def test_each_count_leaves_out_only_its_own_filter(store, jobs):
    with store.read() as conn:
        page = history_api.page(conn, {"run_kind": "ci"}, None, 50, (DAY, 2 * DAY))
        assert [row["job_id"] for row in page["jobs"]] == [jobs["ci"]]
        assert page["counts"]["total"] == 1 and page["kinds"]["ordinary"] == 5
        page = history_api.page(conn, {"result": "passed"}, None, 50, (DAY, None))
        assert page["counts"]["failed"] == 1 and page["kinds"]["ci"] == 0
        more = history_api.page(conn, {}, DAY + 50, 50, (DAY, None))
        assert "counts" not in more and "kinds" not in more  # only on the first page


def test_filters_and_periods_are_checked():
    assert history_query.filters({"run_kind": "gate"}) == {"run_kind": "gate"}
    with pytest.raises(BadRequest, match="run_kind must be one of"):
        history_query.filters({"run_kind": "runner"})
    with pytest.raises(BadRequest, match="to must not be before from"):
        history_query.span(20.0, 10.0)
    assert history_query.span(None, 10.0) == (None, 10.0)
    for bound in (float("nan"), float("inf"), float("-inf")):  # SQLite: no bound, or every row
        with pytest.raises(BadRequest, match="finite"):
            history_query.span(bound, None)
        with pytest.raises(BadRequest, match="finite"):
            history_query.span(None, bound)
