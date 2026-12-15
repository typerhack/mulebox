"""coordinator/gh_waiting.py and gh_queue.py: rows waiting in GitHub's queue (M16.12)."""

from mulebox.coordinator import api, gh_waiting

from .helpers import request

JOB = {"repo": "alice/app", "gh_job_id": 70, "run_id": 7, "attempt": 1, "name": "test",
       "workflow": "ci", "branch": "main", "created_at": "2026-12-15T08:00:00Z",
       "labels": ["self-hosted"], "actor": "alice"}


def send(store, staging, jobs, now, worker="build-1"):
    return api.handle(store, staging, request("gh_queue", worker=worker, jobs=jobs), now)


def waiting(store, now):
    with store.read() as conn:
        return gh_waiting.listing(conn, now)


def test_a_reported_job_is_listed_and_the_feature_announced(store, staging):
    reply = send(store, staging, [JOB], 100.0)
    assert reply.body["features"] == ["github-queue", "github-grants"]
    assert [(j["gh_job_id"], j["workers"]) for j in waiting(store, 100.0)] == [(70, ["build-1"])]


def test_a_job_leaves_after_two_lists_without_it(store, staging):
    send(store, staging, [JOB], 100.0)
    send(store, staging, [], 110.0)
    assert [j["gh_job_id"] for j in waiting(store, 110.0)] == [70]
    send(store, staging, [], 120.0)
    assert waiting(store, 120.0) == []


def test_two_nodes_reporting_one_job_make_one_row(store, staging):
    send(store, staging, [JOB], 100.0)
    send(store, staging, [JOB], 101.0, worker="build-2")
    rows = waiting(store, 101.0)
    assert len(rows) == 1 and sorted(rows[0]["workers"]) == ["build-1", "build-2"]


def test_a_silent_node_s_report_goes_stale(store, staging):
    send(store, staging, [JOB], 100.0)
    assert waiting(store, 100.0 + gh_waiting.STALE_S + 1) == []


def test_the_queue_reply_carries_them(store, staging):
    send(store, staging, [JOB], 100.0)
    reply = api.handle(store, staging, request("queue"), 100.0)
    assert [j["gh_job_id"] for j in reply.body["github_waiting"]] == [70]


def test_a_job_with_no_id_is_refused(store, staging):
    reply = send(store, staging, [{"repo": "alice/app"}], 100.0)
    assert reply.type == "error"
