"""The bar icon in the dashboard's Settings (dashboard/bar_icon_api.py, M31.6)."""

import pytest

from mulebox.client import tray, tray_desktop
from mulebox.common import icon_state
from mulebox.services.base import ServiceError

from .conftest import NOW, FakeCanceller
from .test_controls import ask


class Part:
    """This machine's icon, as tray_linux.py has it."""

    def __init__(self):
        self.state, self.did, self.running, self.desktop, self.fails = "none", [], True, True, None

    def _do(self, what, state):
        if self.fails:
            raise ServiceError(self.fails)
        self.did.append(what)
        self.state = state

    def install(self):
        self._do("install", "on")

    def show(self):
        self._do("show", "on")

    def hide(self, until_login):
        self._do(("hide", until_login), "for-good")

    def notify(self, on):
        self._do(("notify", on), self.state)

    def status(self):
        return {"running": self.running, "notes": ["GNOME shows no tray"]}


@pytest.fixture
def icon(monkeypatch, data):
    part = Part()
    data.local_name = "build-1"
    monkeypatch.setattr(tray, "part", lambda: part)
    monkeypatch.setattr(tray_desktop, "logged_in", lambda: part.desktop)
    monkeypatch.setattr(icon_state, "read", lambda: {"os": "linux", "state": part.state, "notify": False})
    return part


def rows(call):
    async def go(client):
        return await (await client.get("/api/bar-icon")).json()
    return call(go)


def test_this_machines_row_is_what_is_so_now(call, icon):
    body = rows(call)
    assert body["here"] == "build-1" and body["editable"] is False
    [row] = body["machines"]
    assert (row["name"], row["here"], row["state"], row["seen_at"]) == ("build-1", True, "none", NOW)
    icon.state = "on"
    [row] = rows(call)["machines"]
    assert row["state"] == "on" and row["notes"] == ["GNOME shows no tray"]
    icon.running = False
    assert rows(call)["machines"][0]["state"] == "stopped"
    icon.state, icon.desktop = "none", False  # a server
    assert rows(call)["machines"] == []


def test_the_switches_run_what_mulebox_tray_runs(lan, icon):
    for body, did in (({"icon": True}, "install"), ({"icon": False}, ("hide", False)),
                      ({"icon": True}, "show"), ({"notify": True}, ("notify", True))):
        status, answer, asked = ask(lan, "/api/bar-icon", body)
        assert status == 200 and icon.did[-1] == did and asked == []
        assert answer["machines"][0]["name"] == "build-1" and answer["editable"]


@pytest.mark.parametrize("body", [{}, [], {"icon": "on"}, {"icon": 1}, {"icon": True, "notify": True},
                                  {"icon": True, "node": "x"}, {"install": True}])
def test_anything_else_is_refused(lan, icon, body):
    assert ask(lan, "/api/bar-icon", body)[0] == 400 and icon.did == []


def test_another_page_changes_nothing_and_a_failure_is_said(lan, icon):
    status, _, _ = ask(lan, "/api/bar-icon", {"icon": True}, headers={"Origin": "http://evil.example"})
    assert status == 403 and icon.did == []
    icon.fails = "no systemd here"
    status, text, _ = ask(lan, "/api/bar-icon", {"icon": True}, fake=FakeCanceller())
    assert status == 409 and "no systemd here" in text


def test_the_number_beside_every_icon_is_asked_of_the_coordinator_with_who(lan, icon):
    status, answer, asked = ask(lan, "/api/bar-icon", {"show_count": True})
    kind, sent = asked[0]
    assert status == 200 and kind == "asks" and (sent["action"], sent["on"]) == ("show_count", True)
    assert sent["by"].startswith("the dashboard, from ") and icon.did == []
    assert answer["show_count"] is False  # the stand-in changed nothing
    assert ask(lan, "/api/bar-icon", {"show_count": 1})[0] == 400
