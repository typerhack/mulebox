"""The relay's switch on the dev machine's own page (dashboard/away/relay.py, M36.2), and the way its server
reaches the node (way.py). The VPS is a stand-in for ssh; the page is the real server."""

import asyncio
import json
import logging
import time

import pytest
from aiohttp.test_utils import TestClient, TestServer

from mulebox.client import away, relay_switch, relays, remote_pair, route
from mulebox.common.errors import MuleboxError
from mulebox.common import ssh
from mulebox.common.config import ClientConfig
from mulebox.dashboard.away import door as doors
from mulebox.dashboard.away import feed as feeds
from mulebox.dashboard.away.app_keys import LOOK
from mulebox.dashboard.away.facts import Facts
from mulebox.dashboard.away.relay import Relay
from mulebox.dashboard.away.server import build_app
from mulebox.dashboard.away.way import Way

from .test_server import Node

CONFIG = ClientConfig(coordinator="build-1")
AWAY, HOME = route.Route(link="mulebox-link"), route.SSH


class World:
    """The VPS `vps-1` and, at home, the node's gateway."""

    def __init__(self):
        self.on, self.status, self.ran, self.asked, self.gateway = False, {"until": None, "nodes": False}, [], [], {}
        self.slow, self.stale = 0.0, False

    def run_remote(self, target, argv, stdin=None, **_):
        assert target == "vps-1", target
        line = " ".join(argv)
        self.ran.append((line, stdin))
        time.sleep(self.slow)
        for word, on in ((" start ", True), (" stop ", False)):
            if word in line:
                self.on = on
        if line.endswith("until") and not self.stale and (
                self.status.get("nodes") is False or self.status.get("until") is not None):
            said = stdin.decode().strip()  # its status names an end only while that stops it
            self.status = {**self.status, "until": int(said) if said.isdigit() else None}
        if "is-active" in line:
            return ssh.RemoteResult(0, b"active\n" + json.dumps(self.status).encode() if self.on else b"inactive\n", b"")
        return ssh.RemoteResult(0, b"", b"")

    def ask(self, config, request):
        self.asked.append(request)
        said = self.gateway.get(request["command"], {"ok": True})
        if isinstance(said, Exception):
            raise said
        return said


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    made = World()
    monkeypatch.setattr(ssh, "run_remote", made.run_remote)
    monkeypatch.setattr(remote_pair, "ask", made.ask)
    monkeypatch.setattr(away, "CONNECT_WAIT_S", 0)
    return made


@pytest.fixture
def page(tmp_path, world):
    (tmp_path / "index.html").write_text("<html ><body></body></html>")
    (tmp_path / "assets").mkdir()

    def go(scene, way=AWAY):
        async def main():
            node, door = Node(), doors.Door("secret")
            node.route = way
            feed = feeds.Feed(node)
            app = build_app(feed, Facts(node, feed), door, str, {"node": "build-1"}, app_dir=tmp_path,
                            switch=Relay(CONFIG, node))
            async with TestClient(TestServer(app, host="127.0.0.1")) as client:
                client.node, client.feed, client.door = node, feed, door
                client.session.cookie_jar.update_cookies({doors.COOKIE: door.cookie}, client.make_url("/"))
                client.ours = {"X-Mulebox-Token": door.token, "Origin": str(client.make_url("/")).rstrip("/")}
                return await asyncio.wait_for(scene(client), 10)
        return asyncio.run(main())
    return go


async def act(client, body, headers=None):
    return await client.post("/api/relay", params={"key": client.door.token}, json=body,
                             headers=client.ours if headers is None else headers)


async def look(client):
    return await (await client.get("/api/relay", params={"key": client.door.token})).json()


def test_another_origin_or_no_key_switches_nothing(page, world):
    away.vps("vps-1")

    async def scene(client):
        token = {"X-Mulebox-Token": client.door.token}
        for headers in ({}, token, {"Origin": client.ours["Origin"]}, {**token, "Origin": "http://evil.example"},
                        {**token, "Origin": "http://127.0.0.1:1"}, {**client.ours, "X-Mulebox-Token": "x"}):
            assert (await act(client, {"act": "off"}, headers)).status == 403
        assert (await client.post("/api/relay", json={"act": "off"}, headers=client.ours)).status == 401
        assert (await client.get("/api/relay")).status == 401
    page(scene)
    assert world.ran == []


@pytest.mark.parametrize("body", [
    {}, [], {"act": "on"}, {"act": "start"}, {"act": "on", "seconds": 60}, {"act": "on", "seconds": 8 * 86400},
    {"act": "on", "seconds": True}, {"act": "on", "always": "yes"}, {"act": "on", "always": True, "seconds": 600},
    {"act": "on", "always": False, "seconds": 600}, {"act": "on", "seconds": 600, "vps": "elsewhere"},
    {"act": "on", "seconds": 600, "code": "12345; ls"}, {"act": "off", "vps": "x"}, {"act": "off", "lock": "yes"}])
def test_the_page_sends_an_act_and_a_time_and_nothing_else(page, world, body):
    away.vps("vps-1")

    async def scene(client):
        assert (await act(client, body)).status == 400
    page(scene)
    assert world.ran == []


def test_away_it_starts_the_relay_with_no_code_and_the_feed_hurries(page, world):
    away.vps("vps-1")

    async def scene(client):
        before = await look(client)
        assert before == {"node": "build-1", "vps": True, "home": False, "lock": None,
                          "relay": {"state": "off", "until": None, "nodes": None}}
        done = await (await act(client, {"act": "on", "seconds": 28800})).json()
        assert abs(done["until"] - time.time() - 28800) < 5
        assert client.feed._hurry_until > time.time()
        assert (await look(client))["relay"]["state"] == "on"
        assert (await act(client, {"act": "on", "always": True})).status == 200
        refused = await act(client, {"act": "on", "always": True, "code": "123456"})
        assert (await refused.json())["error"] == "remote.not_allowed", "the lock opens at home alone"
    page(scene)
    words = [stdin for line, stdin in world.ran if line.endswith("until")]
    assert words[0].strip().isdigit() and words[1] == b"no end\n" and len(words) == 2
    assert world.asked == []


def test_at_home_a_code_opens_the_lock_first_and_stays_out_of_the_log(page, world, caplog):
    away.vps("vps-1")
    caplog.set_level(logging.DEBUG)
    lock = {"ok": True, "away": True, "always": True, "features": ["always-v1"], "service": {"connected": True}}
    world.gateway = {"away_status": {**lock, "away": False, "always": False}, "always_on": lock}

    async def scene(client):
        assert (await look(client))["lock"]["can_always"] is True
        done = await (await act(client, {"act": "on", "always": True, "code": "654321"})).json()
        assert done["on"] is True and done["until"] is None
        world.gateway["always_on"] = remote_pair.error("that code is wrong", "remote.code_wrong")
        ran = len(world.ran)
        refused = await act(client, {"act": "on", "always": True, "code": "654321"})
        assert refused.status == 409 and (await refused.json())["error"] == "remote.code_wrong"
        assert len(world.ran) == ran, "the VPS is not touched"
    page(scene, HOME)
    assert "654321" not in caplog.text


def test_stop_leaves_the_lock_or_shuts_it_first(page, world):
    away.vps("vps-1")

    async def scene(client):
        assert (await act(client, {"act": "off"})).status == 200
        assert client.node.asked == []
        assert (await act(client, {"act": "off", "lock": True})).status == 200
        assert client.node.asked == [("remote_change", {"change": "lock"})]
        client.node.refuse = remote_pair.error("no", "remote.internal")
        ran = len(world.ran)
        assert (await act(client, {"act": "off", "lock": True})).status == 409
        assert len(world.ran) == ran, "with the lock still open the relay is left, and the page says so"
    page(scene)
    assert [line for line, _ in world.ran] == ["sudo -n systemctl stop mulebox-relay.service",
                                               "sudo -n systemctl disable mulebox-relay.service"] * 2


def test_the_vps_is_asked_in_one_way_and_at_once_after_an_act(page, world):
    away.vps("vps-1")

    async def scene(client):
        look = client.app[LOOK]
        asked = lambda: sum("is-active" in line for line, _ in world.ran)  # noqa: E731
        assert await look.state("remote.away_off") == "off" and asked() == 1
        assert await look.state("remote.away_off") == "off" and asked() == 1, "within the minute"
        await act(client, {"act": "on", "seconds": 600})
        before = asked()
        assert await look.state("remote.away_off") == "on" and asked() == before + 1
        assert (await globals()["look"](client))["relay"]["state"] == "on"
        assert await look.state("remote.away_off") == "on" and asked() == before + 2, "the switch's answer serves both"
    page(scene)


def test_one_act_at_a_time(page, world):
    away.vps("vps-1")
    world.slow = 0.2

    async def scene(client):
        first = asyncio.create_task(act(client, {"act": "off"}))
        await asyncio.sleep(0.1)
        second = await act(client, {"act": "on", "seconds": 600})
        assert second.status == 409 and (await second.json())["error"] == "busy"
        assert (await first).status == 200
    page(scene)


@pytest.mark.parametrize("name", ["-oProxyCommand=x", "vps-1; rm -rf x", "vps 1", "", None, 5])
def test_a_vps_name_that_is_not_one_reaches_no_ssh(page, world, name):
    kept = relays.remote_state.folder() / relays.FILE
    kept.write_text(json.dumps({"vps": name}))

    async def scene(client):
        found = await look(client)
        assert found["vps"] is False and found["relay"]["state"] == "unknown"
        refused = await act(client, {"act": "on", "seconds": 600})
        assert refused.status == 409 and (await refused.json())["error"] == "remote.vps_unknown"
    page(scene)
    assert world.ran == []


def test_the_words_for_the_vps_are_fixed_and_what_it_says_is_read_with_care(world):
    away.vps("vps-1")
    world.on = True
    for status, until in (({"until": 7}, 7), ({"until": "soon"}, None), ([1], None), ("x", None)):
        world.status = status
        found = relay_switch.look("vps-1")
        assert (found["state"], found["until"], found["nodes"]) == ("on", until, None)
    assert {line for line, _ in world.ran} == {f"sh -c {relay_switch.LOOK}"}


class Reached:
    """client/remote.py's Remote, without a node."""

    target = "build-1"

    def __init__(self):
        self.route, self.said = route.SSH, []

    def call(self, msg):
        self.said.append(self.route)


def test_the_way_is_looked_at_anew_and_away_it_is_the_relay_alone(monkeypatch):
    monkeypatch.delenv(route.ENV, raising=False)
    at_home, chosen, now = [True], [], [0.0]

    def answers(target):
        return at_home[0]
    answers.cache_clear = lambda: None
    monkeypatch.setattr(route, "answers_at_home", answers)
    monkeypatch.setattr(route, "choose", lambda target, env: chosen.append(env[route.ENV]) or AWAY)
    way = Way(CONFIG, clock=lambda: now[0], remote=Reached())
    assert not way.pick().relay
    at_home[0] = False
    assert not way.pick().relay, "a moment ago it was home"
    now[0] += 30
    way.call(None)
    assert way.remote.said == [AWAY] and chosen == ["relay"] and not AWAY.auto
    at_home[0] = True
    way.forget()
    assert not way.pick().relay


def test_a_code_goes_by_the_way_that_was_looked_at_though_the_machine_comes_home(monkeypatch):
    """The page's stream may give the way another route while a code is on its way."""
    monkeypatch.setenv(route.ENV, "relay")
    sent = []

    class Node:
        route = AWAY

        def call(self, msg):
            way.remote.route = HOME  # home is found just now, by the stream beside this
            sent.append((self.route, msg))
            return msg

    way = Way(CONFIG, remote=Node())
    assert way.call_away("a code") == "a code"
    assert sent == [(AWAY, "a code")]
    with pytest.raises(MuleboxError):
        way.call_away("another")
    assert len(sent) == 1


def test_a_time_that_nodes_in_other_places_would_outlast_is_refused(page, world):
    """A relay that is off tells of them only once it runs: it is put back off."""
    away.vps("vps-1")
    world.status = {"until": None, "nodes": True}

    async def scene(client):
        for was in (False, True):
            world.on = was
            refused = await act(client, {"act": "on", "seconds": 10800})
            assert refused.status == 409 and (await refused.json())["error"] == "remote.relay_held"
            assert world.on is was
        assert (await act(client, {"act": "on", "always": True})).status == 200
    page(scene)
    assert sum(line.endswith("until") for line, _ in world.ran) == 2, "running, nothing was changed"


@pytest.mark.parametrize("said, was, passes", [
    ({}, False, False),                       # no status file that reads
    ({"until": None}, False, False),          # 1.164 to 1.217, with nodes: it says no end
    ({"until": 5}, False, True),              # the same relay without: an end it says stops it
    ({"until": 5}, True, True)])
def test_a_time_passes_only_when_the_relay_says_it_stops_it(page, world, monkeypatch, said, was, passes):
    away.vps("vps-1")
    monkeypatch.setattr(relay_switch, "END_WAIT_S", 0)
    world.status, world.on = said, was

    async def scene(client):
        done = await act(client, {"act": "on", "seconds": 10800})
        assert (done.status == 200) is passes
        if not passes:
            message = (await done.json())["message"]
            assert "its end could not be checked" in message and "it is off again" in message
    page(scene)
    assert world.on is passes


def test_an_old_status_confirms_no_end(page, world, monkeypatch):
    """Nodes were let in a moment ago: the relay runs on, and its status file is from before."""
    away.vps("vps-1")
    monkeypatch.setattr(relay_switch, "END_WAIT_S", 0)
    world.status, world.on, world.stale = {"until": 1_900_000_000, "nodes": False}, True, True

    async def scene(client):
        refused = await act(client, {"act": "on", "seconds": 10800})
        assert refused.status == 409 and "it runs as before" in (await refused.json())["message"]
    page(scene)
    assert relay_switch.start("vps-1", 2_000_000_000) is None, "`mulebox away on --for` says that it did not say"


@pytest.mark.parametrize("other", [1_900_000_000, None])
@pytest.mark.parametrize("was", ["on", "off"])
def test_what_another_machine_did_at_the_same_moment_is_left_alone(world, monkeypatch, other, was):
    monkeypatch.setattr(relay_switch, "END_WAIT_S", 0)
    looks = iter([{"state": was, "until": 1_800_000_000 if was == "on" else None}, *[{"state": "on", "until": other}] * 2])
    monkeypatch.setattr(relay_switch, "look", lambda *a: {"nodes": False, "said": True, **next(looks)})
    with pytest.raises(MuleboxError, match="somebody else switched it just now"):
        relay_switch.start("vps-1", 2_000_000_000, must_end=True)
    assert [stdin for line, stdin in world.ran if line.endswith("until")] == [b"2000000000\n"]
    assert not any(" stop " in line for line, _ in world.ran)


def test_a_start_that_cannot_be_undone_says_that_the_relay_may_run(world, monkeypatch):
    usual = ssh.run_remote

    def run_remote(target, argv, stdin=None, **more):
        if any(f" {word} " in " ".join(argv) for word in ("start", "stop")):
            raise ssh.SSHUnavailable("no route to vps-1")
        return usual(target, argv, stdin, **more)
    monkeypatch.setattr(ssh, "run_remote", run_remote)
    with pytest.raises(MuleboxError, match="no route.*could not be put back as it was and may run with no end"):
        relay_switch.start("vps-1", 2_000_000_000, must_end=True)


def test_a_running_relay_that_did_not_say_gets_its_end_back(world, monkeypatch):
    monkeypatch.setattr(relay_switch, "END_WAIT_S", 0)
    ends = iter([{"until": 1_900_000_000}, {"until": None}, {"until": None}])
    monkeypatch.setattr(relay_switch, "look", lambda *a: {"state": "on", "nodes": None, "said": True, **next(ends)})
    with pytest.raises(MuleboxError, match="it runs as before"):
        relay_switch.start("vps-1", 2_000_000_000, must_end=True)
    assert [stdin for line, stdin in world.ran if line.endswith("until")] == [b"2000000000\n", b"1900000000\n"]


@pytest.mark.parametrize("first", ["dead", "no status"])
def test_a_time_changes_nothing_while_the_relays_state_is_not_known(page, world, monkeypatch, first):
    away.vps("vps-1")
    world.status, usual, looks = {"until": None, "nodes": True}, ssh.run_remote, []

    def run_remote(target, argv, stdin=None, **more):
        if "status.json" in " ".join(argv) and not looks:
            looks.append(1)
            if first == "dead":
                raise ssh.SSHUnavailable("no route to vps-1")
            return ssh.RemoteResult(0, b"active\n", b"")
        return usual(target, argv, stdin, **more)
    monkeypatch.setattr(ssh, "run_remote", run_remote)

    async def scene(client):
        refused = await act(client, {"act": "on", "seconds": 10800})
        assert refused.status == 409 and "nothing was changed" in (await refused.json())["message"]
    page(scene)
    assert world.on is False and not any("sudo" in line for line, _ in world.ran)
