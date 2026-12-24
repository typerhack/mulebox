"""2FA from the dashboard's Settings (dashboard/two_factor_api.py, M35.3); the gateway faked."""

import pytest

from mulebox.dashboard import remote_route, two_factor_api

from .conftest import NOW
from .test_controls import ask as post

SHOWN = {"ok": True, "secret": "ABC", "qr": ["101"], "label": "build-1", "until": NOW + 60}


@pytest.fixture
def gateway(monkeypatch):
    asked = []
    replies = {"list": {"ok": True, "protected": True, "two_factor": "none"},
               "two_factor_begin": SHOWN, "two_factor_finish": {"ok": True, "two_factor": "set"}}

    def fake(command, **body):
        asked.append((command, body))
        return replies[command]

    monkeypatch.setattr(two_factor_api.sys, "platform", "linux")
    monkeypatch.setattr(remote_route, "installed", lambda env=None: True)
    monkeypatch.setattr(remote_route, "ask", fake)
    return replies, asked


def state(call):
    async def go(client):
        return await (await client.get("/api/two-factor")).json()
    return call(go)


def test_the_state_the_settings_show(gateway, call, monkeypatch):
    replies, _ = gateway
    assert state(call)["state"] == "off"
    replies["list"]["two_factor_key_until"] = NOW + 60
    assert state(call) == {"state": "key", "key_until": NOW + 60, "plain": False,
                           "editable": state(call)["editable"]}
    replies["list"].update(two_factor="set", two_factor_since=NOW - 9)
    assert state(call)["since"] == NOW - 9
    replies["list"]["protected"] = False
    assert state(call)["state"] == "off", "a store jobs can read counts for nothing"
    replies["list"] = {"ok": False, "error": "remote.store", "message": "sudo asked for a password"}
    assert (state(call)["state"], state(call)["why"]) == ("unknown", "sudo asked for a password")
    monkeypatch.setattr(two_factor_api.sys, "platform", "darwin")
    assert state(call)["state"] == "cannot"


def test_the_key_shows_the_secret_once_and_a_code_keeps_it(gateway, lan, caplog):
    caplog.set_level("DEBUG")
    status, body, _ = post(lan, "/api/two-factor/begin", {"key": "ABCD-EFGH"})
    assert status == 200 and body["secret"] == "ABC" and body["qr"] == ["101"]
    status, body, _ = post(lan, "/api/two-factor/finish", {"key": "ABCD-EFGH", "code": "123456"})
    assert status == 200 and body["two_factor"] == "set"
    assert gateway[1] == [("two_factor_begin", {"key": "ABCD-EFGH"}),
                          ("two_factor_finish", {"key": "ABCD-EFGH", "code": "123456"})]
    assert "ABCD-EFGH" not in caplog.text and "123456" not in caplog.text


def test_refusals_come_back_in_the_gateways_words(gateway, lan):
    gateway[0]["two_factor_begin"] = {"ok": False, "error": "remote.setup_key_wrong",
                                      "message": "that is not the one-time key; 4 more tries"}
    status, body, _ = post(lan, "/api/two-factor/begin", {"key": "AAAA"})
    assert status == 409 and "4 more tries" in body
    gateway[0]["two_factor_begin"] = {"ok": False, "error": "remote.request_invalid",
                                      "message": 'unknown command "two_factor_begin"'}
    status, body, _ = post(lan, "/api/two-factor/begin", {"key": "AAAA"})
    assert status == 409 and "node.too_old" in body


def test_other_pages_and_other_shapes_never_reach_the_gateway(gateway, lan):
    for sent in ({}, {"key": 1}, {"key": "A" * 65}):
        assert post(lan, "/api/two-factor/begin", sent)[0] == 400
    assert post(lan, "/api/two-factor/finish", {"key": "A", "code": "12"})[0] == 400
    assert post(lan, "/api/two-factor/begin", {"key": "A"},
                headers={"Origin": "http://evil.example"})[0] == 403
    assert gateway[1] == []
