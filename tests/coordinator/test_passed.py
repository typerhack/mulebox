"""Whether exactly these files passed the full job (coordinator/passed.py, M34.4)."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import store as st

from .test_attendance import T0, call, running
from .test_reuse import finish, ran_on

TREE = "d" * 64


def ask(store, staging, now=T0 + 100, **extra):
    body = {"project": "example-app", "job": "check", "argv": ["pnpm", "check"], "tree": TREE,
            **extra}
    reply = call(store, staging, "passed", now, **body)
    assert reply.type is MessageType.PASSED_OK, reply.body
    return reply.body


def ran(store, staging, now=T0, outcome="passed", code=0, end=None, **extra):
    job = running(store, staging, now, tree=TREE, left_out=0, commit="c" * 40, **extra)
    finish(store, staging, job, outcome, code, now=end or now + 10)
    return job


def test_a_full_verified_pass_of_the_same_files_is_yes(store, staging):
    job = ran(store, staging)
    found = ask(store, staging)
    assert found == {"passed": True, "why": "these files passed the full job",
                     "job_id": job["job_id"]}


def test_other_files_or_no_run_is_no(store, staging):
    ran(store, staging)
    assert ask(store, staging, tree="e" * 64)["passed"] is False
    assert "no full pass" in ask(store, staging, tree="e" * 64)["why"]


def test_another_recipe_is_no(store, staging):
    ran(store, staging)
    assert ask(store, staging, install="pnpm install")["passed"] is False
    assert ask(store, staging, argv=["pnpm", "test"])["passed"] is False


@pytest.mark.parametrize("extra, why", [
    ({"scope": "related"}, "partial"),
    ({"tests": {"mode": "auto", "fewer": "why"}}, "partial"),
])
def test_a_partial_pass_is_no(store, staging, extra, why):
    ran(store, staging, **extra)
    assert why in ask(store, staging)["why"]


def test_a_pass_that_left_files_out_or_from_an_old_client_is_no(store, staging):
    job = running(store, staging, T0, tree=TREE, left_out=2)
    finish(store, staging, job)
    assert "left 2" in ask(store, staging)["why"]


def test_a_failure_that_finished_later_is_no(store, staging):
    ran(store, staging)
    failed = running(store, staging, T0 + 20, tree=TREE, left_out=0)
    ran_on(store, failed, "0.0.1")
    finish(store, staging, failed, "failed", 1, now=T0 + 50)
    assert ask(store, staging)["why"] == "the latest run of these files failed"


def test_an_old_pass_is_no(store, staging):
    ran(store, staging)
    assert ask(store, staging, now=T0 + 90000)["passed"] is False


def test_every_answer_is_kept(store, staging):
    ran(store, staging)
    ask(store, staging, run_url="https://github.com/example-org/example-app/actions/runs/1")
    ask(store, staging, tree="e" * 64)
    with store.read() as conn:
        rows = conn.execute("SELECT passed, run_url FROM gate_answers ORDER BY seq").fetchall()
    assert [tuple(r) for r in rows] == [
        (1, "https://github.com/example-org/example-app/actions/runs/1"), (0, None)]


def test_a_later_job_that_never_started_is_no(store, staging):
    ran(store, staging)
    failed = running(store, staging, T0 + 20, tree=TREE, left_out=0)
    finish(store, staging, failed, "failed", None, now=T0 + 50)
    assert ask(store, staging)["passed"] is False
