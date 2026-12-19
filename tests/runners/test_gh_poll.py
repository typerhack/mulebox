"""runners/gh_poll.py: GitHub's queued jobs, read with ETags (M16.12)."""

import json
from types import SimpleNamespace

import pytest

from mulebox.runners import gh_poll
from mulebox.runners.gh_poll import Poller, PollPaused


def answer(status, body=None, **headers):
    head = [f"HTTP/2.0 {status} X"] + [f"{k.replace('_', '-')}: {v}" for k, v in headers.items()]
    return "\r\n".join(head) + "\r\n\r\n" + (json.dumps(body) if body is not None else "")


RUN = {"id": 7, "name": "ci", "head_branch": "main", "run_attempt": 1,
       "triggering_actor": {"login": "alice"}}
JOB = {"id": 70, "status": "queued", "name": "test", "labels": ["self-hosted", "Mulebox"],
       "created_at": "2026-12-15T08:00:00Z", "run_attempt": 1}


class FakeGh:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, argv):
        self.calls.append(argv)
        path = argv[-1]
        for prefix, reply in self.routes.items():
            if path.startswith(prefix):
                text = reply(argv) if callable(reply) else reply
                return SimpleNamespace(stdout=text, returncode=0)
        return SimpleNamespace(stdout=answer(404, {"message": "Not Found"}), returncode=1)


def routes(runs=(RUN,), jobs=(JOB,), etag='"e1"'):
    return {"repos/alice/app/actions/runs?status=queued":
                answer(200, {"workflow_runs": list(runs)}, ETag=etag),
            "repos/alice/app/actions/runs?status=in_progress":
                answer(200, {"workflow_runs": []}, ETag='"e2"'),
            "repos/alice/app/actions/runs/7/jobs": answer(200, {"jobs": list(jobs)}, ETag='"e3"')}


LABELS = ["self-hosted", "Linux", "X64", "mulebox"]


def test_a_queued_job_whose_labels_fit_is_found():
    jobs = Poller(run=FakeGh(routes())).queued_jobs("alice/app", LABELS)
    assert jobs == [{"repo": "alice/app", "gh_job_id": 70, "run_id": 7, "attempt": 1,
                     "name": "test", "workflow": "ci", "branch": "main",
                     "created_at": "2026-12-15T08:00:00Z",
                     "labels": ["self-hosted", "Mulebox"], "actor": "alice"}]


def test_labels_must_all_fit_and_a_running_job_is_not_queued():
    other = {**JOB, "id": 71, "labels": ["self-hosted", "gpu"]}
    running = {**JOB, "id": 72, "status": "in_progress"}
    jobs = Poller(run=FakeGh(routes(jobs=(other, running)))).queued_jobs("alice/app", LABELS)
    assert jobs == []


def test_an_unchanged_list_is_asked_with_its_etag_and_read_from_the_cache():
    gh = FakeGh(routes())
    poller = Poller(run=gh)
    poller.queued_jobs("alice/app", LABELS)
    gh.routes = {k: answer(304) for k in gh.routes}
    assert [j["gh_job_id"] for j in poller.queued_jobs("alice/app", LABELS)] == [70]
    assert ["-H", 'If-None-Match: "e1"'] == gh.calls[-3][3:5]


def test_a_failure_keeps_the_last_whole_answer():
    gh = FakeGh(routes())
    poller = Poller(run=gh)
    poller.queued_jobs("alice/app", LABELS)
    gh.routes = {}
    assert [j["gh_job_id"] for j in poller.queued_jobs("alice/app", LABELS)] == [70]


def test_a_token_near_its_limit_pauses_polls():
    gh = FakeGh({"repos/alice/app/actions/runs?status=queued":
                 answer(200, {"workflow_runs": []}, X_RateLimit_Remaining="12",
                        X_RateLimit_Reset="5000")})
    poller = Poller(run=gh, clock=lambda: 1000.0)
    with pytest.raises(PollPaused):
        poller.queued_jobs("alice/app", LABELS)
    calls = len(gh.calls)
    with pytest.raises(PollPaused):
        poller.queued_jobs("alice/app", LABELS)
    assert len(gh.calls) == calls and poller.paused_until == 5000.0


def test_a_signed_out_gh_pauses_a_minute_not_the_hour():
    gh = FakeGh({"repos/alice/app/actions/runs?status=queued":
                 answer(200, {"workflow_runs": []}, X_RateLimit_Remaining="58",
                        X_RateLimit_Limit="60", X_RateLimit_Reset="5000")})
    poller = Poller(run=gh, clock=lambda: 1000.0)
    with pytest.raises(PollPaused, match="without its token"):
        poller.queued_jobs("alice/app", LABELS)
    assert poller.paused_until == 1060.0


def test_retry_after_pauses_polls():
    gh = FakeGh({"repos/alice/app/actions/runs?status=queued":
                 answer(403, {"message": "secondary"}, Retry_After="60")})
    poller = Poller(run=gh, clock=lambda: 100.0)
    with pytest.raises(PollPaused):
        poller.queued_jobs("alice/app", LABELS)
    assert poller.paused_until == 160.0


def test_pages_are_followed_to_the_end(monkeypatch):
    monkeypatch.setattr(gh_poll, "PER_PAGE", 1)
    second = {**RUN, "id": 8}
    gh = FakeGh({
        "repos/alice/app/actions/runs?status=queued&per_page=1&page=1":
            answer(200, {"workflow_runs": [RUN]}),
        "repos/alice/app/actions/runs?status=queued&per_page=1&page=2":
            answer(200, {"workflow_runs": [second]}),
        "repos/alice/app/actions/runs?status=queued&per_page=1&page=3":
            answer(200, {"workflow_runs": []}),
        "repos/alice/app/actions/runs?status=in_progress": answer(200, {"workflow_runs": []}),
        "repos/alice/app/actions/runs/7/jobs?filter=latest&per_page=1&page=1":
            answer(200, {"jobs": [JOB]}),
        "repos/alice/app/actions/runs/7/jobs?filter=latest&per_page=1&page=2":
            answer(200, {"jobs": []}),
        "repos/alice/app/actions/runs/8/jobs?filter=latest&per_page=1&page=1":
            answer(200, {"jobs": [{**JOB, "id": 80}]}),
        "repos/alice/app/actions/runs/8/jobs?filter=latest&per_page=1&page=2":
            answer(200, {"jobs": []}),
    })
    assert [j["gh_job_id"] for j in Poller(run=gh).queued_jobs("alice/app", LABELS)] == [70, 80]


def test_a_repository_that_is_not_owner_name_is_refused():
    with pytest.raises(Exception):
        Poller(run=FakeGh({})).queued_jobs("../etc", LABELS)
