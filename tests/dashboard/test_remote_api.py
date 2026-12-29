"""The Remote access page and the header's route mark (dashboard/remote_api.py, remote_route.py,
M27.10). The gateway is faked at its request line (`ask`)."""

from types import SimpleNamespace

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
               "nodes_status": {"ok": True, "nodes": False, "since": None, "set_by": None},
               "nodes_off": {"ok": True, "nodes": False},
               "revoke": {"ok": True, "revoked": "alice-laptop"}, "away_off": {"ok": True, "away": False},
               "audit": {"ok": True, "entries": [{"at": NOW - 5, "event": "revoked", "log": "pairing"}],
                         "more": True},
               "limits": {"ok": True, "limits": {"uploads": 3}},
               "projects": {"ok": True, "device": "alice-laptop", "projects": ["example-app"]}}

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
    assert remote_route.route_of({"away": False, "service": SERVICE}, NOW) == {"state": "off"}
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
    assert body["away"] == {"on": True, "until": NOW + 3600, "always": False,
                            "since": None, "set_by": "the owner"}
    assert body["relay"] == "wss://m.example.com" and body["route"]["state"] == "away"
    assert body["service"]["sessions"] == [{"device": "alice-laptop", "since": NOW - 60}]
    assert "never shown" not in str(body) and "pid" not in body["service"]


def test_the_relay_s_trouble_is_said_while_only_nodes_in_other_places_are_let_in():
    away = {"away": False, "until": None, "service": {**SERVICE, "nodes": True}}
    assert remote_route.route_of(away, NOW) == {"state": "nodes", "until": None}
    assert remote_route.route_of(away, NOW, nodes=False) == {"state": "off"}
    away["service"].update(connected=False, last_error="relay refused")
    assert remote_route.route_of(away, NOW, nodes=True) == {"state": "unreachable", "until": None}


def test_a_node_in_another_place_has_its_line_with_what_moves(gateway, call, store, staging):
    from tests.coordinator.helpers import queued, request
    from tests.coordinator.test_far_worker import FAR, send
    from mulebox.coordinator import transfers

    gateway[0]["list"]["nodes"] = [{**DEVICE, "name": "office-1"}, {**DEVICE, "name": "office-2"}]
    gateway[0]["nodes_status"] = {"ok": True, "nodes": True, "since": NOW - 99, "set_by": "alice"}
    job = queued(store, staging, NOW, project="example-app")
    send(store, staging, request("claim", worker="office-1", capabilities=["node", "docker"],
                                 free_slots=1), FAR, NOW)
    counter = transfers.Counter(store, job, transfers.TO_NODE, "office-1", 4000, 0, lambda: NOW)
    staging.append_log(job, 0, b"hello")

    async def go(client):
        return await (await client.get("/api/remote")).json()
    body = call(go)
    assert body["far"] == {"on": True, "since": NOW - 99, "set_by": "alice"}
    busy, unseen = body["nodes"]
    assert busy["online"] and busy["projects"] == ["example-app"] and "compose" not in busy
    [on] = busy["jobs"]
    assert (on["job_id"], on["snapshot"]) == (job, {"bytes": 0, "total": 4000, "quiet_s": 0.0})
    assert on["log"]["bytes"] == 5
    assert "online" not in unseen  # paired, and never here yet
    with store.read() as conn:
        assert transfers.live(conn, NOW) == {}  # not the job's own transfer on its card
    counter.at(4000)
    counter.end()
    assert call(go)["nodes"][0]["jobs"][0]["snapshot"] is None


def test_nodes_are_let_in_no_more_from_the_page(gateway, lan):
    status, body, _ = post(lan, "/api/remote/nodes-off", {})
    assert status == 200 and body["nodes"] is False and gateway[1] == [("nodes_off", {})]


def test_an_older_gateway_knows_no_switch_for_nodes(gateway, call):
    gateway[0]["nodes_status"] = {"ok": False, "error": "remote.request_invalid", "message": "unknown command"}

    async def go(client):
        return await (await client.get("/api/remote")).json()
    assert call(go)["far"] is None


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
    away = DashboardData(store, staging, route=SimpleNamespace(
        route=lambda: {"state": "away", "until": NOW + 60}, allowed=lambda: None, decoys=[], decoys_off=[])).machines(NOW)
    assert away["route"] == {"state": "away", "until": NOW + 60}
    assert fingerprint(quiet) != fingerprint(away)


def test_the_audit_log_is_read_through_the_gateway_in_pages(gateway, call):
    async def go(client):
        first = await (await client.get("/api/remote/audit")).json()
        earlier = await (await client.get(f"/api/remote/audit?before={NOW - 5}")).json()
        wrong = (await client.get("/api/remote/audit?before=soon")).status
        return first, earlier, wrong
    first, earlier, wrong = call(go)
    assert first == {"entries": [{"at": NOW - 5, "event": "revoked", "log": "pairing"}], "more": True}
    assert earlier["more"] is True and wrong == 400
    assert gateway[1] == [("audit", {"limit": 100}), ("audit", {"limit": 100, "before": int(NOW - 5)})]


def test_the_page_lists_the_node_s_projects_a_device_may_be_given(gateway, call, run_job):
    run_job(project="example-app")

    async def go(client):
        return await (await client.get("/api/remote")).json()
    known = call(go)["known"]
    assert [k["name"] for k in known] == ["example-app"] and not known[0]["away"]


def test_a_known_project_says_when_each_device_last_sent_a_job_of_it(gateway, call, store, staging):
    from tests.coordinator.helpers import queued
    from mulebox.coordinator import transfers

    for device, at in (("alice-laptop", NOW - 900), ("alice-laptop", NOW - 60), ("alice-desktop", NOW - 300)):
        job_id = queued(store, staging, at)
        with store.write() as conn:
            transfers.mark_sent(conn, job_id, device)

    async def go(client):
        return await (await client.get("/api/remote")).json()
    assert call(go)["known"][0]["away"] == {"alice-laptop": NOW - 60, "alice-desktop": NOW - 300}


def test_a_limit_or_project_change_passes_the_code_and_the_gateway_decides(gateway, lan):
    status, body, _ = post(lan, "/api/remote/limits", {"set": {"uploads": 3}, "code": "123456"})
    assert status == 200 and body["limits"] == {"uploads": 3}
    status, _, _ = post(lan, "/api/remote/projects", {"name": "alice-laptop", "set": ["example-app"]})
    assert status == 200
    status, _, _ = post(lan, "/api/remote/projects", {"name": "alice-laptop", "compose": ["example-app"],
                                                       "code": "654321"})
    assert gateway[1] == [("limits", {"set": {"uploads": 3}, "code": "123456"}),
                          ("projects", {"name": "alice-laptop", "set": ["example-app"]}),
                          ("projects", {"name": "alice-laptop", "compose": ["example-app"], "code": "654321"})]


def test_a_refused_code_comes_back_in_the_gateway_s_words(gateway, lan):
    gateway[0]["limits"] = {"ok": False, "error": "remote.code_needed", "message": "raising a limit needs a code"}
    status, body, _ = post(lan, "/api/remote/limits", {"set": {"uploads": 9}})
    assert status == 409 and "needs a code" in body


@pytest.mark.parametrize("path,body", [
    ("/api/remote/limits", {"set": {"rockets": 1}}),
    ("/api/remote/limits", {"set": {"uploads": -1}}),
    ("/api/remote/limits", {"set": {"uploads": 3}, "code": "12ab56"}),
    ("/api/remote/projects", {"name": "alice-laptop"}),
    ("/api/remote/projects", {"name": "alice-laptop", "set": [" padded"]}),
    ("/api/remote/projects", {"name": "alice-laptop", "set": [], "compose": []}),
])
def test_a_change_that_is_not_one_is_refused_before_the_gateway(gateway, lan, path, body):
    status, _, _ = post(lan, path, body)
    assert status == 400 and gateway[1] == []


HOME_TOKEN = "mbh1_" + "ab" * 32


def test_turning_on_waits_for_the_line_unless_it_is_asked_not_to(gateway, lan):
    replies, asked = gateway
    replies.update(always_on={"ok": True, "always": True}, relay_probe={"ok": True, "answers": True},
                   away_on={"ok": True, "away": True})
    assert post(lan, "/api/remote/probe", {})[0] == 200
    assert post(lan, "/api/remote/on", {"always": True, "code": "123456"})[0] == 200
    assert post(lan, "/api/remote/on", {"seconds": 10800, "code": "123456", "anyway": True})[0] == 200
    assert asked == [("relay_probe", {}), ("always_on", {"code": "123456", "wait_s": 20}),
                     ("away_on", {"seconds": 10800, "code": "123456"})]


def test_a_home_token_goes_to_the_gateway_alone(gateway, lan, caplog):
    caplog.set_level("DEBUG")
    replies, asked = gateway
    body = {"url": "m.example.com", "token": f" {HOME_TOKEN} ", "seconds": 600, "code": "123456"}
    for reply in ({"ok": True, "away": True}, {"ok": False, "error": "remote.relay_off", "message": "off"}):
        replies["relay_set"] = reply
        status, said, _ = post(lan, "/api/remote/relay", body)
        assert status == (200 if reply["ok"] else 409) and HOME_TOKEN not in str(said)
    assert asked[0] == ("relay_set", {"url": "wss://m.example.com", "token": HOME_TOKEN, "seconds": 600,
                                      "code": "123456", "wait_s": 20})
    status, said, _ = post(lan, "/api/remote/relay", {**body, "seconds": 5})
    assert status == 400 and HOME_TOKEN not in said + caplog.text


@pytest.mark.parametrize("path, body", [
    ("on", {}), ("on", {"seconds": 60}), ("on", {"seconds": 600, "always": True}), ("on", {"always": 1}),
    ("on", {"always": True, "code": "12"}), ("on", {"seconds": True}), ("relay", {"always": True}),
    ("relay", {"url": "m.example.com", "token": ["x"], "always": True})])
def test_a_turning_on_of_another_shape_asks_nothing(gateway, lan, path, body):
    assert post(lan, f"/api/remote/{path}", body)[0] == 400
    assert gateway[1] == []


def test_always_and_a_trust_that_ends_soon_are_in_the_route():
    soon = [{"name": "alice-laptop", "ends": NOW + 9, "unused": False}]
    found = remote_route.route_of({"away": True, "always": True, "until": None, "service": SERVICE,
                                   "trust_ends_soon": soon}, NOW)
    assert found == {"state": "away", "until": None, "always": True, "trust_soon": soon}
