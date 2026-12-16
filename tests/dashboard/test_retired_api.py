"""Retired projects on the dashboard (dashboard/retired_api.py, M33.4)."""

from mulebox.coordinator import api
from tests.coordinator.helpers import queued, request

from .conftest import NOW
from .test_controls import ask


def _get(call, path):
    async def go(client):
        reply = await client.get(path)
        return reply.status, (await reply.json() if reply.status == 200 else await reply.text())
    return call(go)


def test_the_page_lists_every_retirement_and_the_rule(call, store, staging):
    queued(store, staging, now=NOW - 7200)
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'passed', "
                     "finished_at = ?", (NOW - 7000,))
    api.handle(store, staging, request("retire", action="retire", project="example-app",
                                       why="drill done"), NOW - 3600)
    status, body = _get(call, "/api/retired")
    assert status == 200 and body["retired"] == ["example-app"]
    row = body["retirements"][0]
    assert row["why"] == "drill done" and row["origin"] == "owner" and row["jobs"] == 1
    assert body["auto"]["days"] == 0 and body["editable"] is False
    status, preview = _get(call, "/api/retired/preview?project=example-app")
    assert status == 200 and preview["retired"] is True and preview["stays"]["images"] is True
    assert _get(call, "/api/retired/preview?project=none")[0] == 404
    assert _get(call, "/api/retired/preview")[0] == 400
    assert body["next_before"] is None
    status, older = _get(call, "/api/retired?before=1")
    assert status == 200 and older["retirements"] == []  # past ones before id 1: none
    assert _get(call, "/api/retired?before=x")[0] == 400


def test_a_retirement_from_the_page_is_the_owners_retire_request(lan):
    status, answer, asked = ask(lan, "/api/retired/retire", {"project": "example-app",
                                                             "reason": " done "})
    assert status == 200 and answer["retirement"]["project"] == "example-app"
    kind, body = asked[0]
    assert kind == "retire" and body["action"] == "retire" and body["why"] == "done"
    assert body["by"]["person"] == "the dashboard"
    status, _, asked = ask(lan, "/api/retired/auto", {"days": 30, "include_kept": True})
    assert status == 200 and asked[0][1]["days"] == 30 and asked[0][1]["include_kept"] is True
    for path in ("/api/retired/back", "/api/retired/keep"):
        status, _, asked = ask(lan, path, {"project": "example-app"})
        assert status == 200 and asked[0][1]["action"] == path.rsplit("/", 1)[1]


def test_a_bad_body_is_refused_before_the_coordinator(lan):
    for path, body in (("/api/retired/retire", {}), ("/api/retired/retire", {"project": 3}),
                       ("/api/retired/auto", {"days": "30"}),
                       ("/api/retired/retire", {"project": "x", "reason": 5})):
        status, _, asked = ask(lan, path, body)
        assert status == 400 and asked == []


def test_a_job_page_says_its_kept_files_went_with_the_retirement(call, store, staging):
    from tests.coordinator.test_retire import finished, pack

    job_id = finished(store, now=NOW - 7200, keep=True)
    pack(staging, job_id)
    api.handle(store, staging, request("retire", action="retire", project="example-app"),
               NOW - 3600)
    status, page = _get(call, f"/api/jobs/{job_id}")
    assert status == 200 and page["project_retired"] is True
    assert page["files_pack"]["bytes"] is None and page["files_pack"]["retired_at"] == NOW - 3600
