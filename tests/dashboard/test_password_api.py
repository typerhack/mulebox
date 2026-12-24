"""The dashboard's password from its Settings (dashboard/password_api.py, signin.py): on a real LAN
listener, with the gateway's code check stood in for."""

import asyncio
import ipaddress
import json

import pytest
from aiohttp import ClientSession, CookieJar
from aiohttp.test_utils import TestServer, unused_port

from mulebox.coordinator.errors import BadRequest
from mulebox.dashboard import password, password_api, signin
from mulebox.dashboard.server import build_app
from mulebox.dashboard.session import FREE_FAILURES, LanAccess, LoginLimiter
from mulebox.dashboard.sessions import Sessions

from .conftest import NOW, FakeCanceller, fake_app

HOST, OLD, NEW = "127.0.0.1", "correct horse", "plum ferry tide"


@pytest.fixture(autouse=True)
def gateway(monkeypatch):
    """The owner's code is 123456; `has` says whether 2FA is set up."""
    asked = {"has": True, "what": []}

    def confirm(code, what, by, *, asker=""):
        asked["what"].append((what, by, asker))
        if code != "123456":
            raise BadRequest("the code was wrong", error_code="remote.code_wrong")

    monkeypatch.setattr(password_api.code_check, "confirm", confirm)
    monkeypatch.setattr(password_api, "has_code", lambda: asked["has"])
    return asked


@pytest.fixture
def world(data, hub, tmp_path):
    """Run `async fn(url, access, canceller)`; `first` is the password set before it starts."""
    def run(fn, first=None):
        async def main():
            clock, port, directory = (lambda: NOW), unused_port(), tmp_path / "dashboard"
            if first:
                signin.turn_on(directory, first, False)
            access = LanAccess(ipaddress.ip_network("127.0.0.0/8"), frozenset({HOST}), (HOST, port),
                               signin.in_force(directory, False), Sessions(clock),
                               LoginLimiter(clock), directory=directory, configured=False,
                               seen=signin.stamp(directory))
            canceller = FakeCanceller()
            app = build_app(data, hub, clock=clock, start_hub=False, lan=access,
                            app_dir=fake_app(tmp_path / "app"), canceller=canceller)
            server = TestServer(app, port=port)
            await server.start_server()
            try:
                return await fn(f"http://{HOST}:{port}", access, canceller)
            finally:
                await server.close()
        return asyncio.run(main())
    return run


def browser():
    return ClientSession(cookie_jar=CookieJar(unsafe=True))


async def post(http, url, path, **body):
    token = (await (await http.get(f"{url}/api/session")).json())["action_token"]
    reply = await http.post(url + path, json=body, headers={"X-Mulebox-Token": token, "Origin": url})
    text = await reply.text()
    return reply.status, json.loads(text) if text.startswith("{") else text


async def reads(http, url):
    return (await http.get(f"{url}/api/queue")).status


def test_setting_the_first_one_takes_the_code_and_signs_only_this_browser_in(world, gateway):
    async def go(url, access, canceller):
        async with browser() as mine, browser() as other:
            assert (await reads(mine, url), await reads(other, url)) == (200, 200)
            for given in ({}, {"code": "000000"}, {"current": NEW}):
                status, said = await post(mine, url, "/api/password", password=NEW, **given)
                assert status == 409 and access.password_hash is None, said
            status, said = await post(mine, url, "/api/password", password="short", code="123456")
            assert status == 409 and said["error"] == "dashboard.password_short"
            status, said = await post(mine, url, "/api/password", password=NEW, code="123456")
            assert (status, said) == (200, {"done": "set", "ended": 0})
            assert (await reads(mine, url), await reads(other, url)) == (200, 401)
            view = await (await mine.get(f"{url}/api/password")).json()
            assert view["set"] and view["signed_in"] == 1 and view["others"] == 0
            signed = await other.post(f"{url}/login", data={"password": NEW}, allow_redirects=False)
            assert signed.status == 303 and await reads(other, url) == 200
        return canceller
    canceller = world(go)
    assert gateway["what"][-1] == ("setting the dashboard's password",
                                   "the dashboard, from 127.0.0.1", "dashboard 127.0.0.1")
    assert NEW not in json.dumps(canceller.asked, default=str)


def test_changing_takes_the_current_one_or_a_code_and_ends_the_others(world):
    async def go(url, access, canceller):
        async with browser() as mine, browser() as other:
            for http in (mine, other):
                await http.post(f"{url}/login", data={"password": OLD})
            status, said = await post(mine, url, "/api/password", password=NEW, current="not it")
            assert status == 409 and said["error"] == "dashboard.password_wrong"
            assert await reads(other, url) == 200
            status, said = await post(mine, url, "/api/password", password=NEW, current=OLD)
            assert (status, said) == (200, {"done": "changed", "ended": 1})
            assert (await reads(mine, url), await reads(other, url)) == (200, 401)
            assert (await post(mine, url, "/api/password", password=OLD, code="123456"))[0] == 200
    world(go, first=OLD)


def test_wrong_current_passwords_wait_like_sign_ins(world):
    async def go(url, access, canceller):
        async with browser() as mine:
            await mine.post(f"{url}/login", data={"password": OLD})
            for _ in range(FREE_FAILURES + 1):
                status, said = await post(mine, url, "/api/password/remove", current="nope")
                assert said["error"] == "dashboard.password_wrong"
            status, said = await post(mine, url, "/api/password/remove", current=OLD)
            assert status == 409 and said["error"] == "dashboard.password_wait"
            assert said["wait_s"] == 30 and access.password_hash is not None
            assert (await post(mine, url, "/api/password/remove", code="123456"))[0] == 200
    world(go, first=OLD)


def test_removed_it_opens_to_the_network_and_stays_so_after_a_restart(world, tmp_path):
    async def go(url, access, canceller):
        async with browser() as mine, browser() as other:
            await mine.post(f"{url}/login", data={"password": OLD})
            assert await reads(other, url) == 401
            assert (await post(mine, url, "/api/password/remove"))[0] == 409
            assert (await post(mine, url, "/api/password/remove", current=OLD))[0] == 200
            assert await reads(other, url) == 200
    world(go, first=OLD)
    directory = tmp_path / "dashboard"
    assert signin.in_force(directory, False) is None
    assert not (directory / password.FILE_NAME).exists()


def test_sign_out_everywhere_keeps_this_browser(world):
    async def go(url, access, canceller):
        async with browser() as mine, browser() as other:
            for http in (mine, other):
                await http.post(f"{url}/login", data={"password": OLD})
            assert await post(mine, url, "/api/password/sign-out") == (
                200, {"done": "signed_out", "ended": 1})
            assert (await reads(mine, url), await reads(other, url)) == (200, 401)
    world(go, first=OLD)


def test_an_open_stream_ends_when_a_password_is_set(world, monkeypatch):
    monkeypatch.setattr("mulebox.dashboard.streams.BEAT_S", 0.05)

    async def go(url, access, canceller):
        async with browser() as mine, browser() as other:
            stream = await other.get(f"{url}/api/events")
            assert (await post(mine, url, "/api/password", password=NEW, code="123456"))[0] == 200
            await asyncio.wait_for(stream.read(), 5)  # it ends instead of going on
            assert (await other.get(f"{url}/api/events")).status == 401
    world(go)


def test_one_set_on_the_nodes_command_line_applies_with_no_restart(world):
    async def go(url, access, canceller):
        async with browser() as mine:
            await mine.post(f"{url}/login", data={"password": OLD})
            assert await reads(mine, url) == 200
            signin.turn_on(access.directory, NEW, False)
            assert await reads(mine, url) == 401
            (access.directory / password.FILE_NAME).write_text("broken")
            assert await reads(mine, url) == 401 and access.password_hash is not None
    world(go, first=OLD)


def test_an_open_page_closes_when_the_choice_cannot_be_read(world):
    async def go(url, access, canceller):
        async with browser() as mine:
            assert await reads(mine, url) == 200
            access.directory.mkdir(parents=True, exist_ok=True)
            (access.directory / signin.FILE_NAME).write_text("broken")
            assert await reads(mine, url) == 401
            said = await mine.post(f"{url}/login", data={"password": ""}, allow_redirects=False)
            assert said.status == 401
            signin.turn_off(access.directory, False)
            assert await reads(mine, url) == 200
    world(go)


def test_a_password_replaced_during_a_change_refuses_it(world, monkeypatch):
    async def go(url, access, canceller):
        async with browser() as mine:
            await mine.post(f"{url}/login", data={"password": OLD})
            check = password.verify

            def meanwhile(given, stored):
                signin.turn_on(access.directory, "set on the node", False)
                return check(given, stored)

            monkeypatch.setattr(password_api.password, "verify", meanwhile)
            status, said = await post(mine, url, "/api/password/remove", current=OLD)
            assert status == 409 and said["error"] == "dashboard.password_changed"
            assert await reads(mine, url) == 401
            assert signin.wanted(access.directory, False) is True
    world(go, first=OLD)


def test_another_site_or_no_token_changes_nothing(world):
    async def go(url, access, canceller):
        async with browser() as mine:
            body = {"password": NEW, "code": "123456"}
            for headers in ({"Origin": url}, {"Origin": "http://elsewhere.example"}):
                assert (await mine.post(f"{url}/api/password", json=body,
                                        headers=headers)).status == 403
            assert access.password_hash is None
    world(go)


def test_with_no_lan_there_is_nothing_to_guard(call):
    async def go(client):
        return await (await client.get("/api/password")).json()
    assert call(go) == {"lan": False, "set": False, "editable": False}


@pytest.mark.parametrize("configured", [True, False])
def test_the_last_word_wins_between_the_page_and_node_toml(tmp_path, configured):
    assert signin.wanted(tmp_path, configured) is configured
    signin.turn_on(tmp_path, NEW, configured)
    assert signin.wanted(tmp_path, configured) is True
    signin.turn_off(tmp_path, configured)
    assert signin.wanted(tmp_path, configured) is False
    assert signin.wanted(tmp_path, not configured) is (not configured)  # node.toml edited since
