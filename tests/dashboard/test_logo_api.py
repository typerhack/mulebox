"""The logo on the dashboard: picked for everyone, and in the page before its first paint."""

from pathlib import Path

import pytest

from mulebox.coordinator import logo
from mulebox.dashboard import logo_api, machines

from .conftest import NOW, FakeCanceller
from .test_controls import ask

WEB = Path(__file__).parents[2] / "web"


def pick(store, letter, now=NOW):
    with store.write() as conn:
        logo.pick(conn, letter, "the dashboard", now)


def test_a_pick_is_asked_of_the_coordinator_with_who(lan):
    status, _, asked = ask(lan, "/api/logo", {"logo": "b"})
    kind, sent = asked[0]
    assert status == 200 and kind == "asks" and (sent["action"], sent["logo"]) == ("logo", "b")
    assert sent["by"].startswith("the dashboard, from ")
    for wrong in ({}, {"logo": "z"}, {"logo": ["a"]}, []):
        status, _, asked = ask(lan, "/api/logo", wrong)
        assert status == 400 and not asked


def test_open_pages_hear_a_pick(store, data):
    before, _ = data.fleet(NOW)
    assert before["logo"] is None
    pick(store, "c")
    after, _ = data.fleet(NOW)
    assert after["logo"] == {"logo": "c", "at": NOW}
    assert machines.fingerprint(before) != machines.fingerprint(after)


@pytest.mark.parametrize("path, name", [("/", "index.html"), ("/login", "login.html")])
def test_each_page_carries_the_nodes_logo_once_there_is_one(lan, store, tmp_path, path, name):
    async def page(http, url):
        (tmp_path / "app" / name).write_text('<!doctype html><html lang="en"><title>x</title>')
        reply = await http.get(f"{url}{path}")
        return reply.headers["Cache-Control"], await reply.text()
    signed = {"with_password": path == "/login"}
    cache, text = lan(page, FakeCanceller(), **signed)
    assert '<html lang="en">' in text and cache in ("no-cache", "no-store")
    pick(store, "c")
    assert f'<html lang="en" data-node-logo="c" data-node-logo-at="{NOW}">' in lan(
        page, FakeCanceller(), **signed)[1]


def test_the_built_pages_open_with_what_the_logo_is_written_on():
    for name in ("index.html", "login.html"):
        assert logo_api._HTML in (WEB / name).read_text(encoding="utf-8")
