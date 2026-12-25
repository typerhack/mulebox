"""Branches that wait with the same job: said and counted, never joined (coordinator/same_work.py)."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, principal, same_work

from .helpers import queued, request, submit_body
from .test_attendance import T0, call, running
from .test_reuse import finish


def history(store, staging, passed=20, failed=0):
    for n in range(passed + failed):
        job = running(store, staging, T0 + n, branch=f"old-{n}")
        finish(store, staging, job, *(("passed", 0) if n < passed else ("failed", 1)),
               now=T0 + n + 0.5)


def send(store, staging, now=T0 + 100, caller=principal.OWNER, **extra):
    reply = api.handle(store, staging, request("submit", **submit_body(**extra)), now,
                       caller=caller)
    assert reply.type is MessageType.SUBMIT_OK, reply.body
    return reply.body


def claim(store, staging, now=T0 + 200):
    reply = api.handle(store, staging, request("claim", worker="wrk-a", capabilities=["node"],
                                               free_slots=1), now, cluster_slots=10)
    assert reply.type is MessageType.CLAIM_OK, reply.body
    return {"job_id": reply.body["job_id"], "attempt_id": reply.body["attempt_id"]}


def counted(store, staging, now=T0 + 500, **body):
    reply = call(store, staging, "join", now, **body)
    assert reply.type is MessageType.JOIN_OK, reply.body
    return reply.body["jobs"]


def test_who_sends_the_same_job_hears_of_the_branch_that_waits(store, staging):
    history(store, staging)
    first = queued(store, staging, T0 + 60, branch="login")
    [said] = send(store, staging, branch="cache")["same_waiting"]
    assert (said["job_id"], said["branch"], said["waited_s"]) == (first, "login", 40.0)


@pytest.mark.parametrize("extra", [
    {"branch": "login"}, {"argv": ["pnpm", "test"]}, {"job": "lint"}, {"install": "pnpm i"},
    {"scope": "related", "narrows": "check"}, {"project": "other-app"},
    {"tests": {"mode": "auto", "fewer": "gone"}}, {"env": {"A": "1", "B": "2"}},
])
def test_other_work_is_not_the_same(store, staging, extra):
    history(store, staging)
    queued(store, staging, T0 + 60, branch="login")
    assert "same_waiting" not in send(store, staging, **{"branch": "cache", **extra})


def test_nothing_is_said_of_a_job_that_often_fails_or_is_new(store, staging):
    queued(store, staging, T0 - 5, branch="login", job="new")
    assert "same_waiting" not in send(store, staging, branch="cache", job="new")


def test_a_job_that_often_fails_is_counted_but_not_said(store, staging):
    history(store, staging, passed=12, failed=8)
    queued(store, staging, T0 + 60, branch="login")
    queued(store, staging, T0 + 61, branch="cache")
    assert "same_waiting" not in send(store, staging, branch="third")
    claim(store, staging)
    [found] = counted(store, staging)
    assert (found["pairs"], found["likely"]) == (1, 0)


def test_a_device_away_hears_of_no_other_branch(store, staging):
    history(store, staging)
    queued(store, staging, T0 + 60, branch="login")
    with store.write() as conn:
        class Away:
            caller = principal.Principal(principal.DEVICE_ROLE, "phone")
            now = T0 + 100
        job = {**submit_body(branch="cache"), "job_id": "job-x"}
        assert same_work.sent(conn, Away, job, ["a.ts"]) == {}


def test_a_start_counts_each_pair_once_with_how_both_ended(store, staging):
    history(store, staging)
    for n, (branch, paths) in enumerate((("login", ["a.ts", "b.ts"]), ("cache", ["c.ts"]),
                                         ("menu", ["b.ts"]))):
        queued(store, staging, T0 + 60 + n, branch=branch, changed=paths)
    jobs = [claim(store, staging) for _ in range(3)]
    [found] = counted(store, staging, project="example-app")
    assert (found["pairs"], found["likely"], found["ended"]) == (2, 2, 0)
    assert (found["files_known"], found["no_shared_file"]) == (2, 1)
    finish(store, staging, jobs[0], now=T0 + 300)
    finish(store, staging, jobs[1], now=T0 + 301)
    finish(store, staging, jobs[2], "failed", 1, now=T0 + 302)
    [found] = counted(store, staging)
    assert (found["ended"], found["both_passed"], found["likely_both_passed"]) == (2, 1, 1)
    assert counted(store, staging, project="other-app") == []
    assert counted(store, staging, now=T0 + 30 * 86400) == []


def test_the_paths_go_once_no_job_waits_with_them(store, staging):
    queued(store, staging, T0, branch="login", changed=["a.ts"])
    claim(store, staging)
    queued(store, staging, T0 + 300, branch="cache", changed=["b.ts"])
    with store.read() as conn:
        rows = conn.execute("SELECT paths FROM same_work_paths").fetchall()
    assert [row[0] for row in rows] == ['["b.ts"]']


def test_paths_that_are_no_paths_are_refused(store, staging):
    for bad in ("a.ts", [1], [""], ["x"] * (same_work.MAX_PATHS + 1)):
        body = submit_body(changed=bad)
        assert call(store, staging, "submit", T0, **body).type is MessageType.ERROR
