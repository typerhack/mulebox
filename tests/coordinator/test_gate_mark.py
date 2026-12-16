"""Related or full on a job's card, row and page (coordinator/gate_mark.py, M33.12)."""

from mulebox.coordinator import gate_mark

from .test_stats import ran


def job(**more):
    return {"kind": "job", "project": "example-app", "job": "check", "left_out": 0, **more}


def test_a_related_run_says_what_it_stands_in_for():
    assert gate_mark.mark(job(job="related", scope="related", narrows="check"), frozenset()) == {
        "scope": "related", "narrows": "check"}
    assert gate_mark.mark(job(scope="related"), frozenset()) == {"scope": "related"}


def test_only_a_full_run_of_a_gate_job_is_the_gate():
    seen = frozenset({("example-app", "check")})
    assert gate_mark.mark(job(), seen) == {"gate": True}
    assert gate_mark.mark(job(job="lint"), seen) == {}
    assert gate_mark.mark(job(project="other"), seen) == {}
    assert gate_mark.mark(job(kind="runner"), seen) == {}
    for partial in ({"from_stage": "command"}, {"group_id": "g1"}, {"tests": {"fewer": "why"}},
                    {"left_out": 3}, {"left_out": None}):
        assert gate_mark.mark(job(**partial), seen) == {}


def test_gates_come_from_ci_questions_and_related_runs(store, staging):
    ran(store, staging, 100.0, 30, project="example-app", scope="related", narrows="check")
    ran(store, staging, 100.0, 30, project="example-app", scope="related")  # an older client
    with store.write() as conn:
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, asked_at) "
                     "VALUES ('mulebox', 'check', 't', 1, 'w', 1)")
    with store.read() as conn:
        assert gate_mark.gates(conn) == {("example-app", "check"), ("mulebox", "check")}
