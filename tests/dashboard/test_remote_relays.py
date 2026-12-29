"""The node's several relays on its dashboard (dashboard/remote_relays.py, remote_on.py; M36.4)."""

import pytest

from mulebox.dashboard import remote_on, remote_route

from .conftest import NOW
from .test_controls import ask as post
from .test_remote_api import DEVICE, HOME_TOKEN, SERVICE, gateway  # noqa: F401  (the fixture)

TRAVEL = "00112233445566ff"


def relay(id_, on=True, connected=True, always=False, users=(), **line):
    return {"id": id_, "name": id_[:4], "named": id_ != "first", "host": f"{id_[:4]}.example.com",
            "url": f"wss://{id_[:4]}.example.com", "away": on, "always": always, "token_hash": "never shown",
            "until": NOW + 3600 if on and not always else None, "users": list(users),
            "service": {"connected": connected, "last_error": None if connected else "it is off", **line}}


def status(*relays, **service):
    return {"ok": True, "features": ["always-v1", "relays-v1"], "away": relays[0]["away"], "relays": list(relays),
            "always": relays[0]["always"], "until": relays[0]["until"], "service": {**SERVICE, **service}}


def test_the_mark_counts_the_relays_that_are_on_and_those_that_are_lost():
    said = lambda *r, **s: remote_route.route_of(status(*r, **s), NOW)  # noqa: E731
    one = said(relay("first", on=False), relay(TRAVEL, always=True))
    assert one == {"state": "away", "until": None, "always": True}  # the one that is on, as if it were alone
    assert said(relay("first"), relay(TRAVEL)) == {"state": "away", "until": None, "count": 2, "lost": 0}
    assert said(relay("first"), relay(TRAVEL, connected=False)) == {
        "state": "away", "until": None, "count": 2, "lost": 1}
    lost = said(relay("first", connected=False), relay(TRAVEL, connected=False))
    assert (lost["state"], lost["lost"]) == ("unreachable", 2)
    assert said(relay("first"), relay(TRAVEL), at=NOW - 99)["state"] == "unknown"
    assert said(relay("first", on=False), relay(TRAVEL, on=False)) == {"state": "off"}
    node = [{"name": "office-1", "role": "node"}]
    assert said(relay("first"), relay(TRAVEL, on=False, users=node), nodes=True)["count"] == 2


def test_the_page_has_a_row_a_relay_and_who_uses_which(gateway, call):  # noqa: F811
    gateway[0]["away_status"] = status(relay("first"), relay(TRAVEL, on=False, users=[
        {"name": "alice-laptop", "role": "device", "backup": True, "fingerprint": "x"}]))
    gateway[0]["list"]["devices"] = [{**DEVICE, "relays": ["first", TRAVEL], "relays_heard": ["first"]}]

    async def go(client):
        return await (await client.get("/api/remote")).json()
    body = call(go)
    assert [(r["id"], r["away"]["on"], r["service"]["at"]) for r in body["relays"]] == [
        ("first", True, NOW - 3), (TRAVEL, False, NOW - 3)]
    assert (body["relays"][1]["url"], body["relays"][1]["broken"]) == ("wss://0011.example.com", None)
    assert body["relays"][1]["users"] == [{"name": "alice-laptop", "role": "device", "backup": True}]
    assert body["devices"][0]["relays_heard"] == ["first"] and "never shown" not in str(body)
    gateway[0]["away_status"].update(features=["always-v1"])
    assert "relays" not in call(go)  # an older gateway


def test_each_act_names_its_relay(gateway, lan):  # noqa: F811
    replies, asked = gateway
    for command in ("relay_probe", "always_on", "away_off", "relay_name", "relay_forget", "device_relays", "relay_add"):
        replies[command] = {"ok": True, "was_always": True}
    for path, body in (("probe", {"relay": TRAVEL}), ("on", {"relay": TRAVEL, "always": True, "code": "123456",
                                                               "url": "wss://t.example.com"}),
                       ("away-off", {"relay": TRAVEL}), ("away-off", {}),
                       ("relay-name", {"relay": TRAVEL, "name": " travel "}), ("relay-name", {"relay": TRAVEL}),
                       ("relay-remove", {"relay": TRAVEL}),
                       ("device-relays", {"name": "alice-laptop", "set": [TRAVEL, "first"], "code": "123456",
                                          "urls": {TRAVEL: "wss://t.example.com"}}),
                       ("relay", {"add": True, "name": "travel", "url": "t.example.com", "token": HOME_TOKEN,
                                  "always": True, "code": "123456"})):
        code, said, _ = post(lan, f"/api/remote/{path}", body)
        assert code == 200 and said["was_always"] is True
    assert asked == [
        ("relay_probe", {"relay": TRAVEL}), ("always_on", {"relay": TRAVEL, "code": "123456", "wait_s": 20,
                                                              "url": "wss://t.example.com"}),
        ("away_off", {"relay": TRAVEL}), ("away_off", {}),
        ("relay_name", {"relay": TRAVEL, "name": "travel"}), ("relay_name", {"relay": TRAVEL}),
        ("relay_forget", {"relay": TRAVEL}),
        ("device_relays", {"name": "alice-laptop", "set": [TRAVEL, "first"], "code": "123456",
                           "urls": {TRAVEL: "wss://t.example.com"}}),
        ("relay_add", {"url": "wss://t.example.com", "token": HOME_TOKEN, "name": "travel", "wait_s": 20,
                       "always": True, "code": "123456"})]


@pytest.mark.parametrize("path, body", [
    ("probe", {"relay": "m.example.com"}), ("on", {"relay": "../x", "always": True}), ("away-off", {"relay": 1}),
    ("relay-remove", {}), ("relay-name", {"name": "x"}), ("relay-name", {"relay": TRAVEL, "name": 5}),
    ("device-relays", {"name": "a", "set": "first"}), ("device-relays", {"name": "a", "set": ["wss://x"]}),
    ("device-relays", {"name": "a", "set": ["first", TRAVEL, "0" * 16]}),
    ("device-relays", {"name": "a", "set": ["first"], "urls": {TRAVEL: "wss://x"}}),
    ("device-relays", {"name": "a", "set": ["first"], "urls": {"first": 5}}),
    ("on", {"relay": TRAVEL, "always": True, "code": "123456", "url": ""})])
def test_what_is_no_id_reaches_no_gateway(gateway, lan, path, body):  # noqa: F811
    assert post(lan, f"/api/remote/{path}", body)[0] == 400
    assert gateway[1] == []


def test_a_home_token_is_not_taken_over_plain_http_from_the_network(gateway, lan, monkeypatch, caplog):  # noqa: F811
    """The page came over the LAN: whoever listens there would hold the home's own token."""
    caplog.set_level("DEBUG")
    monkeypatch.setattr(remote_on, "sealed", lambda request: False)
    code, said, _ = post(lan, "/api/remote/relay", {"url": "m.example.com", "token": HOME_TOKEN, "always": True,
                                                    "code": "123456"})
    assert code == 403 and "mulebox dashboard open" in said and gateway[1] == []
    assert HOME_TOKEN not in said + caplog.text


@pytest.mark.parametrize("secure, remote, yes", [
    (True, "192.168.1.77", True), (False, "127.0.0.1", True), (False, "::1", True), (False, "192.168.1.77", False),
    (False, None, False), (False, "", False)])
def test_where_a_home_token_may_be_typed(secure, remote, yes):
    class Request:
        pass
    Request.secure, Request.remote = secure, remote
    assert remote_on.sealed(Request()) is yes


def test_a_refusal_says_how_the_lock_stands(gateway, lan):  # noqa: F811
    gateway[0]["away_on"] = {"ok": False, "error": "remote.relay_off", "message": "off", "put_back": False,
                             "away": True, "always": False, "until": NOW + 60, "secret": "x"}
    code, said, _ = post(lan, "/api/remote/on", {"seconds": 600, "code": "123456"})
    assert code == 409 and '"put_back": false' in said and '"until"' in said and "secret" not in said
