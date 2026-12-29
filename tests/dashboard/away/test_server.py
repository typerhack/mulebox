"""The page's server on a dev machine away from home, against a node's stream made here."""

import asyncio
import json
import queue
import time

import pytest
from aiohttp.test_utils import TestClient, TestServer

from mulebox.common.protocol import Message, MessageType, encode
from mulebox.client import route
from mulebox.client.remote import CoordinatorError
from mulebox.common.relay_call import RelayRefused
from mulebox.dashboard.away import door as doors
from mulebox.dashboard.away import feed as feeds
from mulebox.dashboard.away import peer, server
from mulebox.dashboard.away.app_keys import LOOK
from mulebox.dashboard.away.facts import Facts
from mulebox.dashboard.away.relay_look import UNKNOWN, RelayLook
from mulebox.dashboard.away.server import build_app
from mulebox.dashboard.away.way import Way

JOB = "job-01ARZ3NDEKTSV4RRFFQ69G5FAV"
ROW = {"job_id": JOB, "project": "example-app", "job": "check", "state": "running", "created_at": 1.0,
       "may_cancel": True}
REMOTE = {"features": ["remote-page-v1"], "device": {"name": "alice-laptop"}, "may": ["compose_on"]}
LOAD = {"worker": "build-1", "last_seen": 0.0, "load": {"cpu": [10.0], "memory": None, "disk": None}}


class Stream:
    def __init__(self):
        self.lines, self.closed = queue.Queue(), False

    def say(self, **body):
        self.lines.put(encode(Message(MessageType.BOARD_OK, "r-1", body)))

    def readline(self, limit):
        return self.lines.get()

    def end(self):
        self.lines.put(b"")

    def finish(self):
        pass

    def close(self):
        self.closed = True
        self.end()


class Node:
    def __init__(self):
        self.streams, self.logs, self.asked, self.refuse = [], [], [], None
        self.route = route.Route(link="mulebox-link")
        self.job = {**ROW, "log_size": 4}

    def pick(self):
        return self.route

    remote = property(lambda self: self)
    call_away = Way.call_away

    def open_stream(self, msg):
        if self.refuse:
            raise self.refuse
        stream = Stream()
        if msg.body["action"] == "log":
            self.logs.append((msg.body["offset"], stream))
            return stream
        self.streams.append(stream)
        stream.say(action="live", now=time.time(), queue={"running": [ROW], "queued": [], "recent": []},
                   machines={"machines": [{"name": "build-1", "host": True}], "logo": {"logo": "b", "at": 5.0}},
                   loads=[{**LOAD, "last_seen": time.time()}])
        return stream

    def call(self, msg):
        self.asked.append((str(msg.type.value), dict(msg.body)))
        if self.refuse:
            raise self.refuse
        if msg.type is MessageType.CANCEL:
            return Message(MessageType.STATUS_OK, "r-1", {"job_id": JOB, "state": "running"})
        if msg.type is MessageType.REMOTE_READ:
            return Message(MessageType.REMOTE_READ_OK, "r-1", REMOTE)
        if msg.type is MessageType.REMOTE_CHANGE:
            return Message(MessageType.REMOTE_CHANGE_OK, "r-1", {"change": msg.body["change"], "changed": True, "ends": False})
        action = msg.body["action"]
        return Message(MessageType.BOARD_OK, "r-1", {"action": action, action: self.job if action == "job" else {"jobs": []}})


@pytest.fixture
def run(tmp_path):
    (tmp_path / "index.html").write_text('<!doctype html><html lang="en"><body></body></html>')
    (tmp_path / "assets").mkdir()

    def go(scene, *, enter=True):
        async def main():
            node = Node()
            feed, door = feeds.Feed(node), doors.Door("secret")
            app = build_app(feed, Facts(node, feed), door, lambda n: f"proof-{n}",
                            {"node": "build-1", "device": 'alice"s'}, app_dir=tmp_path,
                            look=RelayLook(asks=lambda: dict(UNKNOWN)))
            async with TestClient(TestServer(app, host="127.0.0.1")) as client:
                client.node, client.feed, client.door = node, feed, door
                if enter:
                    reply = await client.get("/open", params={"pass": doors.new_pass("secret")},
                                             allow_redirects=False)
                    assert (reply.status, reply.headers["Location"]) == (303, f"/#key={door.token}")
                    client.session.cookie_jar.update_cookies(
                        {doors.COOKIE: door.cookie}, reply.url)
                    _with_key(client, door.token)
                return await asyncio.wait_for(scene(client), 10)
        return asyncio.run(main())
    return go


def _with_key(client, key):
    """The page's requests, each with its key (web/src/lib/away.ts, `keyed`)."""
    for name in ("get", "post"):
        send = getattr(client, name)
        setattr(client, name, lambda path, send=send, **more: send(
            path, **{**more, "params": {"key": key, **more.get("params", {})}}))


async def _event(reply):
    kind = data = None
    while (line := (await reply.content.readline()).decode()) != "":
        if line.startswith("event:"):
            kind = line[6:].strip()
        elif line.startswith("data:"):
            data = json.loads(line[5:])
        elif line == "\n" and kind:
            return kind, data
    return None, None


def test_without_the_cookie_nothing_is_said(run):
    async def scene(client):
        for path in ("/healthz", "/api/queue", "/api/session", f"/api/jobs/{JOB}", "/api/events"):
            assert (await client.get(path)).status == 401
        page = await client.get("/", allow_redirects=False)
        assert (page.status, page.headers["Location"]) == (303, "/closed")
        assert "mulebox dashboard open" in await (await client.get("/closed")).text()
        assert (await client.post(f"/api/jobs/{JOB}/cancel")).status == 401
        assert (await client.post("/stop")).status == 403
        assert not client.node.asked and not client.node.streams
    run(scene, enter=False)


def test_a_failed_way_says_its_code_what_the_relay_does_and_an_update_going_on(run, monkeypatch):
    async def scene(client):
        monkeypatch.setattr(client.app[LOOK], "_asks", lambda: {**UNKNOWN, "state": "off"})
        reply = await client.get("/api/events")
        await _event(reply)
        assert (await (await client.get("/healthz")).json())["problem_code"] is None
        host = client.feed.host()
        client.feed._take({"queue": {"pauses": [{"kind": "upgrade", "target": host, "state": "running"}]}})
        client.node.refuse = RelayRefused("through the relay: no", error_code="remote.away_off")
        client.node.streams[-1].end()
        for _ in range(200):
            if client.feed.problem_code:
                break
            await asyncio.sleep(0.02)
        said = await (await client.get("/healthz")).json()
        assert (said["problem_code"], said["relay"], said["standing"]) == ("remote.away_off", "off", "updating")
        reply.close()
    run(scene)


def test_the_vps_is_asked_only_where_the_relay_may_be_why_and_not_again_at_once():
    asked, now = [], [0.0]

    async def main():
        look = RelayLook(asks=lambda: asked.append(1) or {**UNKNOWN, "state": "on"}, clock=lambda: now[0])
        assert await look.state("remote.revoked") is None and not asked
        assert [await look.state("relay.unreachable") for _ in range(3)] == ["on"] * 3 and len(asked) == 1
        now[0] = 61.0
        assert await look.state("relay.unreachable") == "on" and len(asked) == 2
    asyncio.run(main())


def test_a_page_that_is_not_there_or_fails_is_a_screen(run, monkeypatch):
    async def scene(client):
        page = {"Accept": "text/html"}
        missing = await client.get("/nothing", headers=page)
        assert missing.status == 404 and "Nothing at this address" in await missing.text()
        assert (await client.get("/api/nothing", headers=page)).status == 404
        monkeypatch.setattr(server.logo_api, "with_logo", lambda text, logo: 1 / 0)
        broken = await client.get("/", headers=page)
        assert broken.status == 500 and "mulebox dashboard open" in await broken.text()
    run(scene)


def test_the_way_in_is_good_once_and_leads_to_a_job(run):
    async def scene(client):
        given = {"pass": doors.new_pass("secret"), "job": JOB}
        first = await client.get("/open", params=given, allow_redirects=False)
        assert first.headers["Location"] == f"/#key={client.door.token}&job={JOB}"
        cookie = first.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        again = await client.get("/open", params=given, allow_redirects=False)
        assert again.headers["Location"] == "/closed" and "Set-Cookie" not in again.headers
        bad = await client.get("/open", params={"pass": doors.new_pass("secret"), "job": "//evil.example"},
                               allow_redirects=False)
        assert bad.status == 404
    run(scene, enter=False)


def test_the_cookie_without_the_pages_key_opens_no_fact(run):
    """Another user's server on another port of 127.0.0.1 is sent this cookie by the browser."""
    async def scene(client):
        for key in ("", "wrong", client.door.cookie):
            for path in ("/healthz", "/api/queue", "/api/events", f"/api/jobs/{JOB}/log.txt"):
                assert (await client.get(path, params={"key": key})).status == 401
        assert client.door.token not in await (await client.get("/")).text()
    run(scene)


def test_a_pass_in_another_users_hands_opens_nothing(run, monkeypatch):
    async def scene(client):
        given = {"pass": doors.new_pass("secret")}
        monkeypatch.setattr(server, "another_users", lambda peer, here: True)
        assert (await client.get("/open", params=given, allow_redirects=False)).status == 403
        monkeypatch.setattr(server, "another_users", lambda peer, here: False)
        assert (await client.get("/open", params=given, allow_redirects=False)).status == 303  # still good
    run(scene, enter=False)


def test_whose_connection_it_is_from_the_systems_table(tmp_path):
    table = tmp_path / "tcp"
    one, two = peer._hex(("127.0.0.1", 50000)), peer._hex(("127.0.0.1", 8097))
    table.write_text("  sl  local_address rem_address\n"
                     f"   0: {two} {one} 01 0:0 00:0 0 1000 0 1\n   1: {one} {two} 01 0:0 00:0 0 1001 0 2\n")
    ends = (("127.0.0.1", 50000), ("127.0.0.1", 8097))
    assert peer.another_users(*ends, table, uid=1000) and not peer.another_users(*ends, table, uid=1001)
    assert not peer.another_users(*ends, tmp_path / "none", uid=1000)


def test_a_job_off_the_devices_list_is_no_such_job(run):
    async def scene(client):
        client.node.refuse = RelayRefused("through the relay: no", error_code="remote.project_not_allowed")
        assert (await client.get(f"/api/jobs/{JOB}")).status == 404
        client.node.refuse = RelayRefused("through the relay: no", error_code="remote.not_allowed")
        assert (await client.get(f"/api/jobs/{JOB}")).status == 409
    run(scene)


def test_another_host_name_is_refused(run):
    async def scene(client):
        assert (await client.get("/", headers={"Host": "evil.example"})).status == 421
    run(scene)


def test_the_page_knows_it_is_away(run):
    async def scene(client):
        text = await (await client.get("/")).text()
        assert "data-away=\"{&quot;node&quot;: &quot;build-1&quot;" in text and 'alice"s' not in text
        session = await (await client.get("/api/session")).json()
        assert session == {"action_token": None, "cancel_token": None}
        assert (await client.get("/api/stats")).status == 404
    run(scene)


def test_two_pages_share_one_stream_and_hear_what_changes(run):
    async def scene(client):
        one, two = await client.get("/api/events"), await client.get("/api/events")
        for reply in (one, two):
            kinds = [await _event(reply) for _ in range(3)]
            assert [kind for kind, _ in kinds] == ["queue", "machines", "metrics_history"]
            assert kinds[0][1]["running"][0]["job_id"] == JOB
            assert len(kinds[2][1]["history"]) == 1
        assert len(client.node.streams) == 1
        client.node.streams[0].say(action="live", now=time.time(), queue={"running": [], "queued": [], "recent": []})
        for reply in (one, two):
            assert (await _event(reply)) == ("queue", {"running": [], "queued": [], "recent": []})
    run(scene)


def test_a_stream_that_ends_by_itself_is_opened_again_under_an_open_page(run):
    async def scene(client):
        reply = await client.get("/api/events")
        for _ in range(3):
            await _event(reply)
        client.node.streams[0].end()
        assert (await _event(reply))[0] == "queue"
        assert len(client.node.streams) == 2
    run(scene)


def test_a_node_out_of_reach_ends_the_pages_stream_and_says_why(run, monkeypatch):
    async def scene(client):
        reply = await client.get("/api/events")
        for _ in range(3):
            await _event(reply)
        client.node.refuse = CoordinatorError("away mode is off")
        client.node.streams[0].end()
        assert (await _event(reply))[0] is None
        assert (await (await client.get("/healthz")).json())["problem"] == "away mode is off"
        monkeypatch.setattr(feeds, "FIRST_ANSWER_S", 0.05)
        refused = await client.get("/api/events")
        assert refused.status == 503 and "away mode is off" in await refused.text()
        assert (await client.get("/api/queue")).status == 503
    run(scene)


def test_an_older_node_is_named_as_that():
    why, code = feeds._why(CoordinatorError("unknown message type 'board'"))
    assert "too old" in why and code == "remote.gateway_old"


def test_a_job_is_asked_of_the_node_only_when_it_changed(run):
    async def scene(client):
        await client.get("/api/events")
        await client.feed.connected.wait()
        for _ in range(3):
            assert (await client.get(f"/api/jobs/{JOB}")).status == 200
        assert len(client.node.asked) == 1
        client.feed._marks[JOB] = "changed"
        await client.get(f"/api/jobs/{JOB}")
        assert len(client.node.asked) == 2
        assert (await client.get("/api/jobs/nope")).status == 404
    run(scene)


def test_the_history_filters_reach_the_node(run):
    async def scene(client):
        assert (await client.get("/api/history?project=example-app&limit=20&x=1")).status == 200
        assert client.node.asked[-1] == ("board", {"action": "history", "project": "example-app", "limit": 20})
        assert (await client.get("/api/history?limit=abc")).status == 400
        assert (await client.get("/api/history?before=nan")).status == 400
    run(scene)


def test_a_log_goes_on_over_an_ended_stream_to_its_end(run):
    def chunk(offset, data, eof=False, state="running"):
        return {"job_id": JOB, "offset": offset, "data": data, "next_offset": offset + len(data),
                "eof": eof, "state": state}

    async def scene(client):
        reply = await client.get(f"/api/jobs/{JOB}/log?offset=0")
        while not client.node.logs:  # the answer begins before the stream is open
            await asyncio.sleep(0.01)
        first = client.node.logs[0][1]
        first.say(action="log", chunk=chunk(0, "one\n"), ended=False)
        assert (await _event(reply)) == ("state", {"state": "running"})
        assert (await _event(reply))[1]["data"] == "one\n"
        first.end()
        while len(client.node.logs) < 2:
            await asyncio.sleep(0.01)
        offset, second = client.node.logs[1]
        assert offset == 4
        client.node.job = {**client.node.job, "state": "finished"}
        second.say(action="log", chunk=chunk(4, "two\n", True, "finished"), ended=True)
        assert (await _event(reply))[0] == "state"
        assert (await _event(reply))[1]["next_offset"] == 8
        kind, job = await _event(reply)
        assert kind == "end" and job["state"] == "finished"
    run(scene)


def test_a_cancel_needs_this_pages_token_and_origin(run):
    async def scene(client):
        path, origin = f"/api/jobs/{JOB}/cancel", f"http://127.0.0.1:{client.port}"
        token = {"X-Mulebox-Token": client.door.token}
        for headers in ({}, token, {"Origin": origin}, {**token, "Origin": "http://evil.example"},
                        {**token, "Origin": "http://127.0.0.1:1"}):
            assert (await client.post(path, headers=headers)).status == 403
        assert not client.node.asked
        assert (await client.post(path, headers={**token, "Origin": origin})).status == 200
        assert client.node.asked == [("cancel", {"job_id": JOB})]
        client.node.refuse = CoordinatorError("it is the user's call", code="bad_request")
        refused = await client.post(path, headers={**token, "Origin": origin})
        assert refused.status == 400 and "user's call" in await refused.text()
    run(scene)


ON = {"change": "compose_on", "project": "example-app", "code": "123456"}


def _from_page(client):
    return {"X-Mulebox-Token": client.door.token, "Origin": str(client.make_url("/")).rstrip("/")}


@pytest.mark.parametrize("way", [route.SSH, route.Route(link="mulebox-link", auto=True)])
def test_a_code_never_goes_by_a_way_that_may_be_ssh(run, way):
    async def scene(client):
        client.node.route = way
        reply = await client.post("/api/remote/change", json=ON, headers=_from_page(client))
        assert reply.status >= 400 and (await client.get("/api/remote")).status >= 400
        assert client.node.asked == []
    run(scene)


def test_remote_access_is_read_and_changed_by_the_page_alone(run, caplog):
    async def scene(client):
        assert await (await client.get("/api/remote")).json() == REMOTE
        for wrong in ({}, {**_from_page(client), "X-Mulebox-Token": "x"},
                      {**_from_page(client), "Origin": "http://evil.example"}):
            assert (await client.post("/api/remote/change", json=ON, headers=wrong)).status == 403
        assert [kind for kind, _ in client.node.asked] == ["remote_read"]
        reply = await client.post("/api/remote/change", json=ON, headers=_from_page(client))
        assert (reply.status, (await reply.json())["changed"]) == (200, True)
        assert client.node.asked[-2:] == [("remote_change", ON), ("permission", {"action": "look"})]
    with caplog.at_level("DEBUG"):
        run(scene)
    assert "compose_on" in caplog.text and "123456" not in caplog.text


@pytest.mark.parametrize("body", [
    {"change": "away_on"}, {"change": "lock", "code": "123456"}, {**ON, "device": "bob-desktop"},
    {"change": "compose_on"}, {**ON, "project": 3}, {**ON, "code": "12 456"}, {**ON, "project": "x" * 9000},
    ["lock"], {}])
def test_an_odd_change_never_leaves_this_machine(run, body):
    async def scene(client):
        assert (await client.post("/api/remote/change", json=body, headers=_from_page(client))).status == 400
        assert not client.node.asked
    run(scene)


@pytest.mark.parametrize("code, message, error, says", [
    ("remote.not_allowed", "`{kind}` is for the LAN only: a device from away may not send it",
     "remote.gateway_old", "mulebox remote upgrade"),
    ("remote.not_allowed", "that change is not open from away", "remote.not_allowed", "that change is not"),
    ("remote.code_wrong", "that code is wrong", "remote.code_wrong", "that code is wrong")])
def test_the_gateways_refusal_reaches_the_page_in_its_words(run, code, message, error, says):
    async def scene(client):
        for kind in ("remote_read", "remote_change"):
            client.node.refuse = RelayRefused("through the relay: " + message.format(kind=kind), error_code=code)
            reply = await (client.get("/api/remote") if kind == "remote_read" else
                           client.post("/api/remote/change", json=ON, headers=_from_page(client)))
            said = await reply.json()
            assert (reply.status, said["error"]) == (409, error)
            assert says in said["message"] and "through the relay" not in said["message"]
    run(scene)
