"""`mulebox remote nodes` against a stand-in node and VPS (test_away.py's): the relay runs all the
time while nodes in other places are let in, beside away mode and never in its way."""

import json

import pytest

from mulebox.cli import main
from mulebox.client import away
from mulebox.common import ssh

from .test_away import connected, on_reply, world  # noqa: F401  (the fixture)
from .test_remote_pair import home  # noqa: F401

UNTIL_LINE = ("sudo -n -u mulebox-relay /usr/local/bin/mulebox-relay --state /var/lib/mulebox-relay "
              "until")
NODES_OFF, NODES_ON = {"ok": True, "nodes": False}, {"ok": True, "nodes": True, "since": 1}


def act(name):
    return (f"sudo -n systemctl {name} mulebox-relay.service", None)


@pytest.fixture
def known(world):  # noqa: F811
    away.vps("vps-1")
    return world


def test_on_marks_the_relay_and_starts_it_at_boot_too(known, capsys):
    known.gateway = [NODES_OFF, NODES_ON, connected()]
    assert main(["remote", "nodes", "on", "--code", "123456", "--json"]) == 0
    assert known.asked[1] == {"command": "nodes_on", "code": "123456"}
    assert known.ran == [(UNTIL_LINE, b"nodes on\n"), act("enable"), act("start")]
    done = json.loads(capsys.readouterr().out)
    assert done == {"nodes": True, "relay": "on", "vps": "vps-1", "connected": True}


def test_a_wrong_code_changes_nothing_on_the_vps(known):
    known.gateway = [NODES_OFF, {"ok": False, "error": "remote.code_wrong", "message": "wrong"}]
    assert main(["remote", "nodes", "on", "--code", "000000"]) == 4
    assert known.ran == []


@pytest.mark.parametrize("before, undone", [(NODES_OFF, True), (NODES_ON, False)])
def test_an_old_relay_is_named_and_a_working_switch_is_left(known, capsys, before, undone):
    known.gateway = [before, NODES_ON]
    refused = ssh.RemoteResult(2, b"", b"usage: mulebox-relay ...\n")
    known.vps = {UNTIL_LINE: refused, "sudo -n docker": refused}
    assert main(["remote", "nodes", "on", "--code", "123456", "--json"]) == 1
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["code"] == "remote.relay_switch" and "1.164.0" in error["fix"]
    assert ({"command": "nodes_off"} in known.asked) is undone
    assert act("start") not in known.ran


@pytest.mark.parametrize("is_away", [False, True])
def test_off_stops_the_relay_unless_away_mode_needs_it(known, capsys, is_away):
    known.gateway = [NODES_OFF, connected(is_away)]
    assert main(["remote", "nodes", "off", "--json"]) == 0
    assert known.asked[0] == {"command": "nodes_off"}
    assert known.ran == [act("disable"), (UNTIL_LINE, b"nodes off\n"),
                         *([] if is_away else [act("stop")])]
    assert json.loads(capsys.readouterr().out)["relay"] == ("on" if is_away else "off")


def test_away_off_leaves_the_relay_running_for_the_nodes(known, capsys):
    known.gateway = [{"ok": True, "away": False}, NODES_ON]
    assert main(["away", "off", "--json"]) == 0
    assert all("stop" not in line for line, _ in known.ran)
    done = json.loads(capsys.readouterr().out)
    assert done["nodes"] and done["relay"] == "on" and not done["away"]


def test_away_on_sets_its_end_beside_the_nodes_mark(known):
    known.gateway = [on_reply(), connected()]
    assert main(["away", "on", "--code", "123456"]) == 0
    assert act("enable") not in known.ran and known.ran[-1] == act("start")


def test_status_says_since_when(known, capsys):
    known.gateway = [NODES_ON, connected()]
    assert main(["remote", "nodes"]) == 0
    assert "let in since" in capsys.readouterr().out
