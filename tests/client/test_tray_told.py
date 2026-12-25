"""What `mulebox tray` tells the node of a change (client/tray_told.py), and the word every request
carries (client/dev_machine.py)."""

from mulebox import cli
from mulebox.client import dev_machine, node_here, tray, tray_told
from mulebox.common import icon_state
from mulebox.common.ssh import SSHUnavailable

SAID = dev_machine.said  # before conftest's stand-in
TELL = tray_told.tell


class Part:
    @staticmethod
    def hide(until_login=False):
        return {"hidden": "for-good"}

    @staticmethod
    def status():
        return {"installed": False}


def test_a_change_is_told_after_it_and_a_look_is_not(monkeypatch, tray_tells_nobody):
    monkeypatch.setattr(tray, "part", lambda: Part)
    assert cli.main(["tray", "status"]) == 0 and tray_tells_nobody == []
    assert cli.main(["tray", "hide"]) == 0 and tray_tells_nobody == [True]


def test_a_node_out_of_reach_fails_nothing(monkeypatch):
    calls = []

    class Away:
        def __init__(self, config):
            pass

        def call(self, msg):
            calls.append((msg.body["action"], self.connect_timeout_s))
            raise SSHUnavailable("no route")

    monkeypatch.setattr(tray_told, "Remote", Away)
    monkeypatch.setattr(tray_told, "load_client_config", lambda: None)
    monkeypatch.setattr(node_here, "is_node", lambda: False)
    TELL()
    assert calls == [("read", tray_told.CONNECT_S)]
    monkeypatch.setattr(node_here, "is_node", lambda: True)
    TELL()
    assert len(calls) == 1


def test_the_icons_word_is_read_anew_for_each_request(monkeypatch):
    monkeypatch.setattr(dev_machine, "_once", lambda: {"client": "mac-1"})
    states = iter(["on", "for-good"])
    monkeypatch.setattr(icon_state, "read", lambda: {"state": next(states)})
    assert [SAID()["icon"]["state"] for _ in range(2)] == ["on", "for-good"]
