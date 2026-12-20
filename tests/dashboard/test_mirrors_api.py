"""Docker mirrors on the dashboard (dashboard/mirrors_api.py, M16.17)."""

from mulebox.coordinator import api
from tests.coordinator.helpers import request

from .conftest import NOW
from .test_controls import ask


def _mirrors(store, staging, now, **body):
    api.handle(store, staging, request("mirrors", by={"agent": "Claude Code", "machine": "dev-1"},
                                       **body), now)


def _get(call):
    async def go(client):
        return await (await client.get("/api/mirrors")).json()
    return call(go)


def test_nothing_set_is_docker_hub_alone_with_the_rules_the_page_checks_by(call):
    body = _get(call)
    assert body["node"] == ["docker.io"] and body["node_set"] is False
    assert body["projects"] == {} and body["changes"] == []
    assert (body["hub"], body["max"], body["max_length"], body["now"]) == ("docker.io", 10, 200, NOW)


def test_every_list_and_every_change_with_its_maker(call, store, staging):
    _mirrors(store, staging, NOW - 120, action="add", source="mirror.example.com")
    _mirrors(store, staging, NOW - 60, action="set", project="example-app",
             sources=["registry.example.net:5000/hub", "docker.io"])
    _mirrors(store, staging, NOW - 30, action="set", project="web-shop", sources=["mirror.example.com"])
    _mirrors(store, staging, NOW - 10, action="clear", project="web-shop")
    body = _get(call)
    assert body["node"] == ["docker.io", "mirror.example.com"] and body["node_set"] is True
    assert body["projects"] == {"example-app": ["registry.example.net:5000/hub", "docker.io"]}
    first, *_, last = body["changes"]
    assert (first["project"], first["sources"], first["at"]) == ("web-shop", None, NOW - 10)
    assert first["by"] == {"agent": "Claude Code", "machine": "dev-1"}
    assert (last["project"], last["sources"]) == (None, ["docker.io", "mirror.example.com"])
    assert len(body["changes"]) == 4


def test_a_change_is_the_mirrors_request_made_by_the_dashboard(lan):
    status, _, asked = ask(lan, "/api/mirrors", {"project": "example-app", "sources": ["mirror.example.com", "docker.io"]})
    assert status == 200
    kind, sent = asked[0]
    assert kind == "mirrors" and sent["action"] == "set" and sent["project"] == "example-app"
    assert sent["sources"] == ["mirror.example.com", "docker.io"]
    assert sent["by"]["person"] == "the dashboard"
    status, _, asked = ask(lan, "/api/mirrors", {"project": "", "sources": None, "base": ["docker.io"]})
    assert status == 200 and asked[0][1]["action"] == "clear" and "project" not in asked[0][1]
    assert asked[0][1]["base"] == ["docker.io"]


def test_a_body_that_is_no_change_is_refused_before_the_coordinator(lan):
    for body in ({}, {"project": "x"}, {"project": "   ", "sources": None}, {"project": " x", "sources": None},
                 {"sources": ["docker.io"]}, {"project": "x", "sources": None, "base": "docker.io"}, {"project": "x", "sources": []}, {"project": "x", "sources": "docker.io"},
                 {"project": 3, "sources": ["docker.io"]}, {"sources": [1]}, ["docker.io"]):
        status, _, asked = ask(lan, "/api/mirrors", body)
        assert status == 400 and asked == []


def test_each_list_keeps_its_own_recent_changes(call, store, staging):
    _mirrors(store, staging, NOW - 500, action="set", project="example-app", sources=["a.example.com"])
    for n in range(25):
        _mirrors(store, staging, NOW - 400 + n, action="set", sources=["docker.io", f"m{n}.example.com"])
    changes = _get(call)["changes"]
    assert [c["project"] for c in changes].count(None) == 20
    assert [c["project"] for c in changes].count("example-app") == 1


def test_a_retired_project_is_offered_no_list(call, store):
    """The picker for giving a project its own list leaves retired projects out, as the Order
    window does (M33.4); seen on the real node, where 130 drills were offered."""
    from mulebox.coordinator import retired
    from tests.coordinator.test_retire import finished

    finished(store, project="example-app")
    finished(store, project="old-drill")
    with store.write() as conn:
        retired.take(conn, "old-drill", why=None, by=None, origin="owner", now=NOW - 5, files=[],
                     files_bytes=0, snapshot_bytes=0)
    assert _get(call)["known"] == ["example-app"]
