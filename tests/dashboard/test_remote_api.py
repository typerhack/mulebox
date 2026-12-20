"""The Remote access page and the header's route mark (dashboard/remote_api.py, remote_route.py,
M27.10). The gateway is faked at its request line (`ask`)."""

import pytest

from mulebox.dashboard import remote_api, remote_route

from .conftest import NOW
from .test_controls import ask as post

SERVICE = {"running": True, "version": "1.153.5", "at": NOW - 3, "connected": True,
           "connected_since": NOW - 600, "last_error": None, "sessions": [{"device": "alice-laptop", "since": NOW - 60}],
           "store": "/var/lib/mulebox-gateway", "pid": 42}
DEVICE = {"name": "alice-laptop", "short": "c2d8", "fingerprint": "sha256:c2d8", "algorithm": "ed25519",
          "projects": ["example-app"], "paired_at": NOW - 86400, "last_used": NOW - 60, "trust_ends": NOW + 86400,
          "state": "trusted", "revoked_at": None, "revoked_why": None}


@pytest.fixture
def gateway(monkeypatch):
    asked = []
    replies = {"list": {"ok": True, "devices": [DEVICE], "two_factor": "set", "root": "x", "protected": True},
               "away_status": {"ok": True, "away": True, "until": NOW + 3600, "set_by": "the owner",
                               "relay": {"url": "wss://m.example.com", "set_at": NOW - 9}, "token": "never shown",
                               "limits": {"sessions": 8}, "service": SERVICE},
               "revoke": {"ok": True, "revoked": "alice-laptop"}, "away_off": {"ok": True, "away": False}}

    def fake(command, **body):
        asked.append((command, body))
        return replies[command]

    monkeypatch.setattr(remote_route, "installed", lambda env=None: True)
    monkeypatch.setattr(remote_api, "installed", lambda env=None: True)
    monkeypatch.setattr(remote_route, "ask", fake)
    monkeypatch.setattr(remote_api, "ask", fake)
    return replies, asked


def test_the_route_is_nothing_while_away_mode_is_off_and_words_its_state_while_on():
    away = {"away": True, "until": NOW + 60, "service": dict(SERVICE)}
    assert remote_route.route_of({"away": False, "service": SERVICE}, NOW) is None
    assert remote_route.route_of(away, NOW) == {"state": "away", "until": NOW + 60}
    away["service"].update(connected=False)
    assert remote_route.route_of(away, NOW)["state"] == "connecting"
    away["service"].update(last_error="relay refused")
    assert remote_route.route_of(away, NOW)["state"] == "unreachable"
    away["service"].update(at=NOW - 60)
    assert remote_route.route_of(away, NOW)["state"] == "unknown"
    assert remote_route.route_of({"away": True, "until": None}, NOW)["state"] == "unknown"


def test_the_route_is_asked_of_the_gateway_at_most_every_ten_seconds(gateway):
    clock = [NOW]
    cache = remote_route.RouteCache(clock=lambda: clock[0])
    assert cache.route()["state"] == "away"
    clock[0] += 5
    cache.route()
    clock[0] += 6
    cache.route()
    assert [c for c, _ in gateway[1]] == ["away_status", "away_status"]


def test_the_page_has_devices_away_mode_limits_and_the_service_never_the_token(gateway, call):
    async def go(client):
        return await (await client.get("/api/remote")).json()
    body = call(go)
    assert body["installed"] and body["protected"] and body["two_factor"] == "set"
    assert body["devices"][0]["name"] == "alice-laptop" and "algorithm" not in body["devices"][0]
    assert body["away"] == {"on": True, "until": NOW + 3600, "set_by": "the owner"}
    assert body["relay"] == "wss://m.example.com" and body["route"]["state"] == "away"
    assert body["service"]["sessions"] == [{"device": "alice-laptop", "since": NOW - 60}]
    assert "never shown" not in str(body) and "pid" not in body["service"]


def test_no_gateway_here_says_so(monkeypatch, call):
    monkeypatch.setattr(remote_api, "installed", lambda env=None: False)

    async def go(client):
        return await (await client.get("/api/remote")).json()
    assert call(go) == {"installed": False, "route": None}


def test_a_refusal_of_the_gateway_is_said_not_hidden(gateway, call):
    gateway[0]["list"] = {"ok": False, "error": "remote.store", "message": "sudo asked for a password"}

    async def go(client):
        return await (await client.get("/api/remote")).json()
    body = call(go)
    assert body == {"installed": True, "error": "sudo asked for a password", "route": None}


def test_revoke_and_away_off_from_the_page_need_no_code(gateway, lan):
    status, body, _ = post(lan, "/api/remote/revoke", {"name": "alice-laptop"})
    assert status == 200 and body["revoked"] == "alice-laptop"
    status, body, _ = post(lan, "/api/remote/away-off", {})
    assert status == 200 and body["away"] is False
    assert gateway[1] == [("revoke", {"name": "alice-laptop"}), ("away_off", {})]
    status, _, _ = post(lan, "/api/remote/revoke", {"name": ""})
    assert status == 400


def test_the_page_controls_refuse_a_request_from_elsewhere(gateway, lan):
    status, _, _ = post(lan, "/api/remote/away-off", {}, headers={"Origin": "http://evil.example"})
    assert status == 403 and gateway[1] == []


def test_the_machines_panel_carries_the_route_for_the_header(store, staging):
    from mulebox.dashboard.data import DashboardData
    from mulebox.dashboard.machines import fingerprint

    quiet = DashboardData(store, staging).machines(NOW)
    assert quiet["route"] is None
    away = DashboardData(store, staging, route=lambda: {"state": "away", "until": NOW + 60}).machines(NOW)
    assert away["route"] == {"state": "away", "until": NOW + 60}
    assert fingerprint(quiet) != fingerprint(away)
