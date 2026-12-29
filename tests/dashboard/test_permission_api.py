"""A question from away answered on the node's dashboard, and what was changed from away (dashboard/
permission_api.py, access_news.py; M36.5). The gateway is faked at its request line."""

import asyncio

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, permission_asks, principal
from mulebox.coordinator.permission_asks import May
from mulebox.dashboard import access_news, machines, remote_route
from mulebox.dashboard.data import DashboardData
from tests.coordinator.helpers import request

from .conftest import NOW, FakeCanceller
from .test_controls import ask as post

ALICE = {"name": "alice-laptop", "fingerprint": "sha256:a", "projects": ["example-app"], "compose": []}
BOB = {**ALICE, "name": "bob-desktop", "fingerprint": "sha256:b"}
CODE = "123456"


def may(row):
    return May(row["fingerprint"], row["name"], row["projects"], row["compose"])


@pytest.fixture
def gateway(monkeypatch):
    """Its table and log, with the owner's code 123456."""
    has = {"ok": True, "devices": [{**ALICE}, {**BOB}], "news": [], "mark": 1}
    asked = []

    def fake(command, **body):
        asked.append((command, body))
        if command == "away_status":
            return {"ok": True, "away": True, "features": ["remote-page-v1", "asks-v1"], "audit_mark": has["mark"]}
        if command == "news":
            return has
        device = next(d for d in has["devices"] if d["fingerprint"] == body["fingerprint"])
        if command == "allow" and body.get("code") != CODE:
            return {"ok": False, "error": "remote.code_wrong", "message": "that code is wrong"}
        name = "compose" if body["kind"] == "compose" else "projects"
        had = [p for p in device[name] if p != body["project"]]
        device[name] = [*had, body["project"]] if command == "allow" else had
        has["mark"] += 1
        return {"ok": True, "changed": True}

    monkeypatch.setattr(remote_route, "installed", lambda env=None: True)
    monkeypatch.setattr(remote_route, "ask", fake)
    return has, asked


class ToTheStore(FakeCanceller):
    """What the page writes goes to the coordinator's own code."""

    def __init__(self, store, staging):
        super().__init__()
        self.store, self.staging = store, staging

    async def send(self, msg):
        reply = api.handle(self.store, self.staging, msg, NOW, caller=principal.DASHBOARD)
        assert reply.type is not MessageType.ERROR, reply.body
        self.asked.append((msg.body["action"], {k: v for k, v in msg.body.items() if k != "action"}))
        return reply


@pytest.fixture
def world(store, staging, lan, gateway):  # noqa: F811
    def ask(row=ALICE, kind="compose", project="example-app"):
        with store.write() as conn:
            return permission_asks.ask(conn, may(row), kind, project, NOW)["id"]

    def send(path="/api/permission", **body):
        return post(lan, path, body, fake=ToTheStore(store, staging))

    def row(ask_id):
        with store.read() as conn:
            return dict(permission_asks.get(conn, ask_id))
    send.ask, send.row = ask, row
    return send


def allows(gateway):
    return [body for command, body in gateway[1] if command == "allow"]


def test_a_yes_goes_to_the_gateway_with_the_code_and_what_the_question_was_about(world, gateway):
    ask = world.ask()
    status, said, _ = world(id=ask, answer="allow", code="000000")
    assert status == 409 and "remote.code_wrong" in said
    assert world.row(ask)["answered_at"] is None
    status, said, told = world(id=ask, answer="allow", code=CODE)
    assert (status, said["state"], said["about"]) == (200, "allowed", "example-app")
    assert allows(gateway)[-1] == {"fingerprint": "sha256:a", "kind": "compose", "project": "example-app",
                                   "code": CODE}
    assert told == [("answered", {"ask": ask})]
    assert gateway[0]["devices"][1]["compose"] == [], "not the other device with the same project"


def test_an_answer_counts_only_for_the_question_it_names(world, gateway):
    ask = world.ask()
    for body in ({"id": ask, "answer": "allow", "code": CODE, "project": "shop"},
                 {"id": ask, "answer": "allow", "code": CODE, "fingerprint": "sha256:b"},
                 {"id": ask, "answer": "yes"}, {"id": "example-app", "answer": "allow"},
                 {"id": ask, "answer": "allow", "code": "12345"}, {"id": ask, "answer": "not_now", "code": CODE}):
        assert world(**body)[0] == 400, body
    assert world(id="ask-000000000000", answer="allow", code=CODE)[0] == 404
    assert allows(gateway) == []


def test_one_answered_already_uses_no_code_and_changes_nothing(world, gateway):
    ask = world.ask()
    gateway[0]["devices"][0]["compose"] = ["example-app"]  # allowed meanwhile, on the other page
    status, said, told = world(id=ask, answer="allow", code=CODE)
    assert (status, said["state"], told, allows(gateway)) == (200, "allowed", [], [])
    no = world.ask(BOB)
    status, said, told = world(id=no, answer="not_now")
    assert (status, said["state"], told[0][0]) == (200, "declined", "decline")
    assert world(id=no, answer="allow", code=CODE)[1]["state"] == "declined" and allows(gateway) == []


@pytest.fixture
def read(call, data):
    """The page's read, the gateway asked through the panel's own cache; `read.clock` moves it."""
    clock = [NOW]
    data._route = remote_route.RouteCache(clock=lambda: clock[0])

    def go(*ask_ids):
        async def all_at_once(client):
            async def one(ask_id):
                reply = await client.get("/api/permission", params={"id": ask_id})
                return reply.status, await reply.json() if reply.status == 200 else None
            return await asyncio.gather(*(one(ask_id) for ask_id in ask_ids))
        found = call(all_at_once)
        return found if len(ask_ids) > 1 else found[0]
    go.clock = clock
    return go


def test_a_read_starts_no_more_than_the_panel_does(world, gateway, read):
    asked, ask = gateway[1], world.ask()
    assert {status for status, _ in read(*(f"ask-{n:012x}" for n in range(20)))} == {404}
    assert asked == [], "a question nobody asked starts nothing"
    assert {status for status, _ in read(*[ask] * 20)} == {200}
    assert [command for command, _ in asked] == ["away_status", "news"], "once, also all at the same time"
    read.clock[0] += remote_route.ROUTE_EVERY_S
    assert read(ask)[0] == 200
    assert [command for command, _ in asked[2:]] == ["away_status"], "its log did not move"


def test_the_page_reads_one_question_by_the_gateways_table(world, gateway, read):
    ask = world.ask(kind="project", project="shop")
    status, said = read(ask)
    assert (status, said["state"], said["known"], said["device"]) == (200, "waiting", False, "alice-laptop")
    gateway[0]["devices"], gateway[0]["mark"] = gateway[0]["devices"][1:], 2
    read.clock[0] += remote_route.ROUTE_EVERY_S
    assert read(ask)[1]["state"] == "ended", "its device is trusted no more"
    assert read("ask-ffffffffffff")[0] == 404 and read("x")[0] == 404


def test_the_panel_has_what_waits_and_what_was_changed_from_away(world, store, staging, gateway):
    clock = [NOW]
    data = DashboardData(store, staging, route=remote_route.RouteCache(clock=lambda: clock[0]))
    ask = world.ask()
    before = data.machines(NOW)
    assert [one["id"] for one in before["permission_asks"]] == [ask] and before["access_news"] == []
    has = gateway[0]
    has["devices"][0]["compose"], has["mark"] = ["example-app"], 2
    away = {"by": "alice-laptop from away", "away": True}
    has["news"] = [
        {"at": 9, "what": "locked", "device": "alice-laptop", "fingerprint": None, "project": None, **away},
        {"at": 8, "what": "compose", "device": "alice-laptop", "fingerprint": "sha256:a", "project": "example-app", **away},
        {"at": 7, "what": "project", "device": "alice-laptop", "fingerprint": "sha256:a", "project": "gone", **away},
        {"at": 6, "what": "revoked", "device": "old-laptop", "fingerprint": "sha256:o", "project": None, **away},
        {"at": 5, "what": "compose", "device": "alice-laptop", "fingerprint": "sha256:a", "project": "example-app", **away}]
    clock[0] += 11
    now = data.machines(NOW)
    assert now["permission_asks"] == [], "a yes given away closes it here"
    assert [(n["what"], n["about"]) for n in now["access_news"]] == [
        ("locked", None), ("compose", "example-app"), ("revoked", None)], "one taken off since is no news"
    assert machines.fingerprint(now) != machines.fingerprint(before)
    status, _, _ = world("/api/permission/seen", ids=[n["id"] for n in now["access_news"][1:]])
    assert status == 200 and [n["what"] for n in data.machines(NOW)["access_news"]] == ["locked"]
    asked = [command for command, _ in gateway[1]]
    assert asked.count("news") == 2, "read again only when its log moved"


def test_taking_back_asks_no_code(world, gateway):
    gateway[0]["devices"][0]["compose"] = ["example-app"]
    body = {"fingerprint": "sha256:a", "kind": "compose", "project": "example-app"}
    assert world("/api/permission/take", **body)[0] == 200
    assert gateway[1][-1] == ("take", body) and gateway[0]["devices"][0]["compose"] == []
    assert world("/api/permission/take", **body, code=CODE)[0] == 400
    assert world("/api/permission/take", **{**body, "kind": "steer"})[0] == 400


def test_an_older_gateway_shows_nothing_of_this(world, store, staging, monkeypatch, gateway):
    world.ask()
    asked = []
    monkeypatch.setattr(remote_route, "ask", lambda command, **b: asked.append(command) or {"ok": True, "away": True})
    panel = DashboardData(store, staging, route=remote_route.RouteCache(clock=lambda: NOW)).machines(NOW)
    assert (panel["permission_asks"], panel["access_news"], asked) == ([], [], ["away_status"])
    assert access_news.panel(None, None, NOW) == {"permission_asks": [], "access_news": []}


def test_the_projects_a_device_names_are_not_told_to_be_on_the_node(store, staging):  # noqa: F811
    caller = principal.device("alice-laptop", frozenset(), 5, key="sha256:a", asks=True)
    said = api.handle(store, staging, request("permission", action="ask", kind="project", project="shop"),
                      NOW, caller=caller)
    assert "known" not in said.body["ask"]
