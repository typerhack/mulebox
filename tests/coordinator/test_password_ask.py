"""An agent asks the owner to set the dashboard's password (coordinator/password_ask.py)."""

import argparse

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, principal
from mulebox.dashboard import password_ask_command

from .helpers import request


def asks(store, staging, now=10.0, **body):
    return api.handle(store, staging, request("asks", **body), now)


def test_an_ask_waits_is_answered_and_the_history_keeps_no_password(store, staging):
    said = asks(store, staging, action="password_ask", reason="open to the\noffice", client="Codex")
    assert said.body["password_ask"] == {"reason": "open to the office", "who": "Codex",
                                         "asked_at": 10.0, "state": "waiting"}
    asks(store, staging, 20.0, action="password_answer", what="set", by="the dashboard")
    body = asks(store, staging, action="password_read").body
    assert body["password_ask"]["state"] == "set" and body["password_ask"]["answered_at"] == 20.0
    change = body["changes"][0]
    assert (change["setting"], change["how"], change["old"], change["new"]) == (
        "dashboard_password", "password", None, "on") and change["undoable"] is False


def test_not_now_is_no_change_and_a_reason_is_needed(store, staging):
    assert asks(store, staging, action="password_ask", reason=" ").type is MessageType.ERROR
    asks(store, staging, action="password_ask", reason="why")
    asks(store, staging, action="password_answer", what="not_now")
    body = asks(store, staging, action="password_read").body
    assert body["password_ask"]["state"] == "not_now" and body["changes"] == []


def test_a_dev_machines_key_may_ask_but_never_answer():
    allowed = principal._ACTIONS[(principal.LAN_DEVICE_ROLE, MessageType.ASKS)]
    assert "password_ask" in allowed and "password_answer" not in allowed


@pytest.mark.parametrize("info, says", [
    ({"url": "http://192.168.1.50:8090"}, "http://192.168.1.50:8090/#/settings/password"),
    ({"url": None}, "mulebox dashboard open"), (None, "asked: the owner")])
def test_the_command_gives_the_link(monkeypatch, capsys, info, says):
    monkeypatch.setattr(password_ask_command, "_call", lambda **body: {"dashboard": info})
    assert password_ask_command.run(argparse.Namespace(ask="why", asked=False)) == 0
    assert says in capsys.readouterr().out
