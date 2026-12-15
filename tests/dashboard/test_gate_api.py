"""Smart or standard CI on the dashboard (dashboard/gate_api.py, M34.7)."""

from mulebox.coordinator import api
from tests.coordinator.helpers import request

from .conftest import NOW
from .test_controls import ask


def _switch(store, staging, now, **body):
    api.handle(store, staging, request("gate", by={"agent": "claude-code"}, **body), now)


def _asked(store, project, passed, at):
    with store.write() as conn:
        conn.execute("INSERT INTO gate_answers (project, job, tree, passed, why, asked_at) "
                     "VALUES (?, 'test', 't', ?, 'x', ?)", (project, int(passed), at))


def test_the_window_lists_projects_that_asked_or_have_their_own(call, store, staging):
    _asked(store, "example-app", True, NOW - 3600)
    _asked(store, "example-app", False, NOW - 7200)
    _asked(store, "example-app", True, NOW - 30 * 86400)  # older than the week
    _switch(store, staging, NOW - 60, project="docs-site", action="standard")

    async def go(client):
        return await (await client.get("/api/gate")).json()

    body = call(go)
    assert body["default"] == {"mode": "smart", "from": "default"}
    docs, app = body["projects"]  # by name
    assert app == {"project": "example-app", "mode": "smart", "from": "default", "own": None,
                   "last_asked": NOW - 3600, "asked_week": 2, "skipped_week": 1}
    assert (docs["mode"], docs["from"], docs["last_asked"]) == ("standard", "project", None)
    assert docs["own"]["by"] == {"agent": "claude-code"}
    assert body["changes"][0]["project"] == "docs-site"


def test_the_node_default_says_who_set_it(call, store, staging):
    _switch(store, staging, NOW - 60, default=True, action="standard")

    async def go(client):
        return (await (await client.get("/api/gate")).json())["default"]

    found = call(go)
    assert (found["mode"], found["from"], found["by"]) == ("standard", "node default", {"agent": "claude-code"})


def test_a_switch_is_the_gate_request_with_the_dashboard_as_its_maker(lan):
    status, _, asked = ask(lan, "/api/gate", {"project": "example-app", "mode": "default"})
    assert status == 200
    assert asked[0]["action"] == "clear" and asked[0]["project"] == "example-app"
    assert asked[0]["by"]["person"] == "the dashboard"
    status, _, asked = ask(lan, "/api/gate", {"default": True, "mode": "standard"})
    assert status == 200 and asked[0]["default"] is True and asked[0]["action"] == "standard"


def test_a_bad_switch_is_refused_before_the_coordinator(lan):
    for body in ({"default": True, "mode": "default"}, {"project": "x", "mode": "off"}, {"mode": "smart"},
                 {"project": "x", "default": True, "mode": "smart"}, {"project": "x", "mode": ["smart"]},
                 {"project": "", "mode": "smart"}, ["smart"]):
        status, _, asked = ask(lan, "/api/gate", body)
        assert status == 400 and asked == []
