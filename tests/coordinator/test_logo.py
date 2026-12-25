"""The logo everybody is shown (coordinator/logo.py, M31.6)."""

import io
import json

import pytest

from mulebox.common.protocol import MessageType, encode
from mulebox.coordinator import bar as bar_reply
from mulebox.coordinator import logo, principal, rpc, shown

from .helpers import request
from .test_api import T0, call


def pick(store, staging, letter, now=T0):
    return call(store, staging, "asks", now=now, action="logo", logo=letter, by="the dashboard, from 192.168.1.7")


def test_nobody_picked_one_then_everybody_has_it_with_who_picked(store, staging):
    with store.read() as conn:
        assert logo.current(conn) is None
    assert call(store, staging, "queue", bar=True).body["bar"]["logo"] is None
    body = pick(store, staging, "b").body
    assert body["logo"] == {"logo": "b", "at": T0}
    change = body["changes"][0]
    assert (change["setting"], change["how"], change["old"], change["new"], change["undoable"]) == (
        "logo", "logo", None, "b", False)
    assert change["by"].startswith("the dashboard")
    assert call(store, staging, "queue", bar=True).body["bar"]["logo"] == "b"


def test_the_same_one_again_is_no_change_and_a_later_pick_is_always_newer(store, staging):
    pick(store, staging, "b")
    assert len(pick(store, staging, "b", T0 + 5).body["changes"]) == 1
    assert pick(store, staging, "c", T0 - 9).body["logo"]["at"] > T0  # the clock went back


@pytest.mark.parametrize("letter", ["z", "", 3, None])
def test_an_unknown_logo_is_refused(store, staging, letter):
    assert pick(store, staging, letter).type is MessageType.ERROR


def count(store, staging, caller=principal.OWNER, now=T0, **body):
    msg = request("asks", action="show_count", by="`mulebox tray count` on mac-1", **body)
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(), clock=lambda: now,
                sleep=lambda s: None, caller=caller)
    return json.loads(out.getvalue().splitlines()[0])["body"]


def test_the_number_beside_the_icons_is_off_until_turned_on_and_keeps_who(store, staging):
    def bar():
        return call(store, staging, "queue", bar=True).body["bar"]["show_count"]
    assert bar() is False and call(store, staging, "asks").body["show_count"] is False
    assert count(store, staging, on=False)["changes"] == []  # it was off
    with store.read() as conn:
        before = bar_reply.changes(conn, T0)
    body = count(store, staging, on=True)
    assert body["show_count"] is True and bar() is True
    change = body["changes"][0]
    assert (change["setting"], change["old"], change["new"], change["by"], change["undoable"]) == (
        "show_count", None, True, "`mulebox tray count` on mac-1", False)
    with store.read() as conn:
        assert bar_reply.changes(conn, T0) != before  # an open icon hears it at once
    assert count(store, staging, on=False, now=T0 + 1)["show_count"] is False
    assert "message" in count(store, staging) and "message" in count(store, staging, on="yes")


def test_a_dev_machines_key_at_home_may_named_by_its_key(store, staging):
    body = count(store, staging, principal.lan_device("mac-1"), on=True, agent="Claude Code")
    assert body["changes"][0]["by"] == "Claude Code on mac-1"


@pytest.mark.parametrize("caller", [principal.device("mac-1", frozenset({"example-app"}), 5),
                                    principal.worker("build-2"),
                                    principal.far_worker("far-1", frozenset({"example-app"}))])
def test_a_device_from_away_and_a_worker_are_refused(store, staging, caller):
    assert "may not" in count(store, staging, caller, on=True)["message"]
    with store.read() as conn:
        assert shown.count(conn) is False


def test_no_devices_key_may_pick_it():
    for (_, kind), actions in principal._ACTIONS.items():
        assert kind is not MessageType.ASKS or "logo" not in actions
