"""A claim's cost stays the same however long the history grows. Each node claims twice a second:
one query that read the jobs table once per retired project took 2.4 s and 2.7 GB of reads a
claim on a real node, a whole core for as long as its worker ran."""

from mulebox.common.protocol import JobState
from mulebox.coordinator import branch_lists, retire_cleanup
from mulebox.coordinator import store as st

from .helpers import submit_body
from .test_retire import claim, finished, retire, retire_orders

STEP = 100  # SQLite's own steps between two counts


def _steps(store, work):
    counted = []
    store._conn.set_progress_handler(lambda: counted.append(1) and None, STEP)
    try:
        work()
    finally:
        store._conn.set_progress_handler(None, 0)
    return len(counted) * STEP


def _retired(store, start, count, jobs=20):
    """`count` projects long retired and cleaned, with `jobs` finished jobs each."""
    with store.write() as conn:
        for n in range(start, start + count):
            for m in range(jobs):
                st.insert_job(conn, {
                    **submit_body(project=f"old-{n}"), "job_id": f"job-{n * 1000 + m:026d}",
                    "state": JobState.FINISHED, "created_at": 1.0, "queued_at": 1.0,
                    "timeout_min": 20})
            conn.execute("INSERT INTO retirements (project, at, origin) VALUES (?, 2.0, 'x')",
                         (f"old-{n}",))
            conn.execute("INSERT INTO retire_cleanups (retirement, worker, state, at) VALUES "
                         "(last_insert_rowid(), 'build-1', 'done', 3.0)")


def test_a_claim_costs_the_same_with_a_long_history(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    costs = []
    for start, count in ((1, 5), (100, 100)):
        _retired(store, start, count)
        claim(store, staging, "build-1", 200.0, free=0)
        costs.append(_steps(store, lambda: claim(store, staging, "build-1", 201.0, free=0)))
    assert costs[1] <= costs[0] + 20 * STEP + 100 * 20, costs  # a few steps a row, never a product


def test_what_every_claim_reads_comes_from_an_index_alone(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    with store.write() as conn:
        branch_lists_seen, seen = [], []
        conn.execute("INSERT INTO project_branches (project, client, branches, seen_at) "
                     "VALUES ('example-app', 'alice-dev', '[]', 5.0)")
        conn.set_trace_callback(seen.append)
        retire_cleanup.hand_out(conn, "build-1", 10.0)
        branch_lists.gone(conn, 10.0)
        conn.set_trace_callback(None)
        for sql in seen:
            if " jobs" not in sql:
                continue
            plan = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql)]
            branch_lists_seen += [step for step in plan if "jobs" in step or " j " in step]
    assert len(branch_lists_seen) == 2
    assert all("COVERING INDEX" in step for step in branch_lists_seen), branch_lists_seen


def test_a_waiting_cleanup_is_called_off_for_a_job_of_the_name_in_another_case(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store, project="Example-App")
    retire(store, staging, project="Example-App")
    with store.write() as conn:
        st.insert_job(conn, {**submit_body(project="example-app"), "job_id": "job-" + "7" * 26,
                             "state": JobState.QUEUED, "created_at": 150.0, "queued_at": 150.0,
                             "timeout_min": 20})
    assert retire_orders(claim(store, staging, "build-1", 151.0, free=0)) == []
    with store.read() as conn:
        assert [row[0] for row in conn.execute("SELECT state FROM retire_cleanups")] == ["cancelled"]
