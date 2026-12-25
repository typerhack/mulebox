"""`mulebox tray count` (client/tray_count.py): one setting on the node, for every machine's icon."""

import json

import pytest

from mulebox import cli
from mulebox.client import tray_count
from mulebox.client.remote import CoordinatorError
from mulebox.common.protocol import Message, MessageType


class Node:
    def __init__(self, on=False):
        self.on, self.asked = on, []

    def call(self, msg):
        self.asked.append(msg.body)
        if msg.body["action"] == "show_count":
            self.on = msg.body["on"]
        said = {"asks": [], "changes": [], "agents": "ask",
                **({} if self.on is None else {"show_count": self.on})}
        return Message(MessageType.ASKS_OK, msg.request_id, said)


@pytest.fixture
def node(monkeypatch):
    here = Node()
    monkeypatch.setattr(tray_count, "connect", lambda on_node: here)
    monkeypatch.setenv("MULEBOX_AGENT", "Codex")
    return here


def test_it_says_which_and_changes_it(node, capsys, tray_tells_nobody):
    assert cli.main(["tray", "count"]) == 0
    assert "no number beside the icon" in capsys.readouterr().out and len(node.asked) == 1
    assert cli.main(["tray", "count", "on", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"show_count": True}
    sent = node.asked[-1]
    assert sent["on"] is True and sent["agent"] == "Codex" and sent["by"].startswith("Codex on ")
    assert cli.main(["tray", "count", "off"]) == 0 and node.on is False
    assert tray_tells_nobody == []  # nothing changed on this machine


def test_an_older_node_and_a_refusal_are_said_plainly(node, capsys, monkeypatch):
    node.on = None
    assert cli.main(["tray", "count", "on"]) != 0
    said = capsys.readouterr().err
    assert "older" in said and "mulebox setup" in said and len(node.asked) == 1

    def no(on_node):
        raise CoordinatorError("device mac-1 may not change it", error_code="remote.not_allowed")
    monkeypatch.setattr(tray_count, "connect", no)
    assert cli.main(["tray", "count", "on"]) != 0
    assert "may not" in capsys.readouterr().err
