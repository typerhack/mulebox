"""Several relays from the dev machine (design.md, M36.4): `mulebox away` and `mulebox remote nodes` with a name
or without, each on its own VPS; and which relays this machine uses, asked of the gateway."""

import json

import pytest

from mulebox.cli import main
from mulebox.client import away, far_node, relays, remote_pair, remote_state, route
from mulebox.client.remote import Remote, request
from mulebox.common import relay_files, ssh
from mulebox.common.config import load_client_config
from mulebox.common.protocol import Message, MessageType, encode

from . import test_far_node
from .test_far_node import ROW, node_toml, world as far_world  # noqa: F401
from .test_remote_pair import MADE, home  # noqa: F401

TRAVEL, UNTIL = "00112233445566ff", 2_000_000_000
FEATURES = ["remote-page-v1", "always-v1", "asks-v1", "relays-v1"]


def told(own=None):
    return own or [{"id": "first", "name": "home", "url": "wss://m.example.com", "token": "t1"},
                   {"id": TRAVEL, "name": "travel", "url": "wss://t.example.com", "token": "t2"}]


class World:
    """The gateway with two relays, each open or not, and a VPS for each."""

    def __init__(self):
        self.on, self.asked, self.ran = {"first": False, TRAVEL: False}, [], []
        self.nodes, self.dead, self.away_from_home, self.told = False, set(), False, told()

    def _status(self):
        rows = [{"id": i, "name": name, "host": host, "url": f"wss://{host}", "away": self.on[i], "always": False,
                 "until": UNTIL if self.on[i] else None, "service": {"connected": self.on[i]},
                 "users": [{"name": "alice-mac", "role": "device"}] if i == "first" else
                          [{"name": "office-1", "role": "node"}]}
                for i, name, host in (("first", "home", "m.example.com"), (TRAVEL, "travel", "t.example.com"))
                if i in self.on]
        return {"ok": True, "features": FEATURES, "relays": rows, "relay": {"url": rows[0]["url"]},
                **{k: rows[0][k] for k in ("away", "always", "until", "service")}}

    def answer(self, ask):
        command, relay = ask["command"], ask.get("relay", "first")
        if command == "away_on":
            self.on[relay] = True
            return {**self._status(), "away": True, "until": UNTIL, "relay_id": relay, "was_always": False}
        if command == "away_off":
            for one in ([ask["relay"]] if "relay" in ask else list(self.on)):
                self.on[one] = False
        if command in ("nodes_on", "nodes_off"):
            self.nodes = command == "nodes_on"
        if command.startswith("nodes"):
            return {"ok": True, "nodes": self.nodes}
        if command == "relays":
            return {"ok": True, "features": FEATURES, "relays": self.told}
        if command == "list":
            return {"ok": True, "devices": []}
        return self._status()

    def run_remote(self, target, argv, stdin=None, check=True, command=None, **_):
        if target == "build-1":
            if self.away_from_home:
                raise ssh.SSHUnavailable("no route to build-1")
            if argv[-1] == "rpc":
                return ssh.RemoteResult(0, encode(Message(MessageType.QUEUE_OK,
                                                          json.loads(stdin)["request_id"], {"jobs": []})), b"")
            self.asked.append(json.loads(stdin))
            return ssh.RemoteResult(0, json.dumps(self.answer(self.asked[-1])).encode(), b"")
        line = " ".join(argv)
        self.ran.append((target, "until" if line.endswith("until") else argv[-2] if "systemctl" in line else line,
                         stdin))
        if target in self.dead:
            return ssh.RemoteResult(1, b"", b"it broke")
        if "status.json" in line:
            told = [end for where, what, end in self.ran if (where, what) == (target, "until")]
            until = int(told[-1]) if told and told[-1].strip().isdigit() else None
            return ssh.RemoteResult(0, b"active\n" + json.dumps({"until": until, "nodes": False}).encode(), b"")
        return ssh.RemoteResult(0, b"active\n" if "is-active" in line else b"", b"")

    def did(self, target):
        return [what for where, what, _ in self.ran if where == target]


@pytest.fixture
def world(home, monkeypatch):  # noqa: F811
    made = World()
    monkeypatch.setattr(ssh, "run_remote", made.run_remote)
    monkeypatch.setattr(away, "CONNECT_WAIT_S", 0)
    monkeypatch.setattr(route, "answers_at_home", lambda target: True)
    relays.vps("vps-1")
    relays.vps("vps-2", TRAVEL)
    return made


def paired(world_=None, rows=None):
    remote_state.write(remote_state.folder() / "pairing.json", json.dumps(
        {"node": "build-1", "device": "alice-mac", "fingerprint": MADE["fingerprint"]}))
    if rows:
        relay_files.keep(remote_state.folder(), rows)


def test_on_with_a_name_opens_that_lock_and_starts_that_vps_alone(world, capsys):
    assert main(["away", "on", "--relay", "travel", "--for", "1h", "--code", "123456", "--json"]) == 0
    ask = next(a for a in world.asked if a["command"] == "away_on")
    # With the address that is said beside the name, before the code is asked.
    assert ask == {"command": "away_on", "relay": TRAVEL, "url": "wss://t.example.com", "seconds": 3600,
                   "code": "123456"}
    assert world.on == {"first": False, TRAVEL: True} and world.did("vps-1") == []
    said = capsys.readouterr()
    assert "start" in world.did("vps-2") and json.loads(said.out)["connected"] is True
    assert said.err.index("the relay is travel, at t.example.com") < said.err.index("lock is on")


def test_on_without_a_name_is_this_machines_own_relay(world):
    assert main(["away", "on", "--for", "1h", "--code", "123456"]) == 0
    assert "relay" not in world.asked[0]  # the first one: asked as before there were several
    paired(rows=told()[::-1])
    world.asked.clear()
    assert main(["away", "on", "--for", "1h", "--code", "123456"]) == 0
    ask = next(a for a in world.asked if a["command"] == "away_on")
    assert (ask["relay"], ask["url"]) == (TRAVEL, "wss://t.example.com") and "start" in world.did("vps-2")


def test_a_relay_that_does_not_start_shuts_its_own_lock_again_and_no_other(world):
    world.on["first"], world.dead = True, {"vps-2"}
    assert main(["away", "on", "--relay", "travel", "--for", "1h", "--code", "123456"]) == 1
    assert world.asked[-1] == {"command": "away_off", "relay": TRAVEL}
    assert world.on == {"first": True, TRAVEL: False}


def test_an_unknown_name_or_vps_is_said_with_what_there_is(world, capsys):
    assert main(["away", "on", "--relay", "work", "--code", "123456", "--json"]) == 2
    assert "home, travel" in json.loads(capsys.readouterr().out)["error"]["message"]
    remote_state.write(remote_state.folder() / relays.FILE, '{"vps": "vps-1"}')
    assert main(["away", "on", "--relay", "travel", "--code", "123456", "--json"]) == 2
    assert "--relay travel --vps" in json.loads(capsys.readouterr().out)["error"]["fix"]
    assert world.ran == [] and world.on == {"first": False, TRAVEL: False}


def test_off_is_all_of_them_or_the_one_that_is_named(world, capsys):
    world.on = {"first": True, TRAVEL: True}
    assert main(["away", "off", "--relay", "travel"]) == 0
    assert world.on == {"first": True, TRAVEL: False} and "stop" not in world.did("vps-1")
    assert main(["away", "off", "--json"]) == 0
    assert world.on == {"first": False, TRAVEL: False} and "stop" in world.did("vps-1")
    said = json.loads(capsys.readouterr().out)
    assert [(r["id"], r["relay"]) for r in said["relays"]] == [("first", "off"), (TRAVEL, "off")]


def test_off_from_away_with_the_node_out_of_reach_stops_every_vps_and_knows_the_names(world):
    assert main(["away", "status"]) == 0  # at home: the names are kept
    world.away_from_home = True
    assert main(["away", "off", "--relay", "travel"]) == 0
    assert "stop" in world.did("vps-2") and "stop" not in world.did("vps-1")
    assert main(["away", "off"]) == 0
    assert "stop" in world.did("vps-1")


def test_one_vps_that_fails_does_not_spare_the_other(world):
    world.dead = {"vps-1"}
    assert main(["away", "off"]) == 1
    assert "stop" in world.did("vps-2")


def test_off_leaves_the_relay_that_nodes_use(world):
    world.nodes = True
    assert main(["away", "off"]) == 0
    assert "stop" in world.did("vps-1") and "stop" not in world.did("vps-2")
    world.ran.clear()
    assert main(["away", "off", "--relay", "travel"]) == 0
    assert "stop" not in world.did("vps-2")


def test_status_has_a_line_each_and_forgets_the_vps_of_a_relay_that_is_gone(world, capsys):
    world.on[TRAVEL] = True
    assert main(["away", "status"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("home: off") and lines[1].startswith("travel: on until")
    del world.on[TRAVEL]
    assert main(["away", "status", "--json"]) == 0
    assert "relays" not in json.loads(capsys.readouterr().out) and relays.known() == {"first": "vps-1"}


def test_the_nodes_switch_holds_the_relays_that_nodes_use(world):
    assert main(["remote", "nodes", "on", "--code", "123456"]) == 0
    assert world.did("vps-1") == [] and world.did("vps-2") == ["until", "enable", "start"]
    assert main(["remote", "nodes", "off"]) == 0
    assert "stop" in world.did("vps-1") and "stop" in world.did("vps-2")


def test_remote_status_asks_which_relays_it_uses_and_says_which_is_in_use(world, capsys):
    paired(rows=told()[:1])
    assert main(["remote", "status"]) == 0
    ask = next(a for a in world.asked if a["command"] == "relays")
    assert ask["fingerprint"] == MADE["fingerprint"] and ask["have"] == [relay_files._hash("t1")]
    assert "t1" not in json.dumps(world.asked)
    assert "home, with travel as its backup; none was used yet" in capsys.readouterr().out
    (remote_state.folder() / relay_files.USED).write_text(json.dumps({"id": TRAVEL, "backup": True, "at": 5}))
    assert main(["remote", "status"]) == 0
    assert "last used: the backup, travel" in capsys.readouterr().out
    assert remote_state.forget() and not list(remote_state.folder().glob("rela*"))


def test_a_request_that_goes_well_asks_once_a_day_and_never_fails_for_it(world, capsys):
    paired(rows=told()[:1])
    remote = Remote(load_client_config())
    asks = lambda: sum(a["command"] == "relays" for a in world.asked)  # noqa: E731
    world.told = "broken"
    remote.call(request(MessageType.QUEUE))
    remote.call(request(MessageType.QUEUE))
    assert asks() == 1
    world.told = told()
    relay_files.doubt(remote_state.folder(), "relay.refused")
    remote.call(request(MessageType.QUEUE))
    remote.call(request(MessageType.QUEUE))
    assert asks() == 2 and "now uses home, with travel as its backup" in capsys.readouterr().err


def test_a_node_left_with_a_dead_relay_gets_its_new_one_from_home(far_world, monkeypatch):  # noqa: F811
    node_toml(far_world, "relay = true\n")
    far = far_world.far("")
    far.mkdir(parents=True)
    far_world.far("pairing.json").write_text(json.dumps({"fingerprint": MADE["fingerprint"]}))
    far_world.far("relay.json").write_text(json.dumps({"url": "wss://gone.example.com", "token": "old"}))
    far_world.nodes = [ROW]
    usual, asked = far_world.ask, []

    def ask(config, body):
        if body["command"] == "away_status":
            return {"ok": True, "features": FEATURES}
        if body["command"] == "relays":
            asked.append(body)
            return {"ok": True, "relays": told()}
        return usual(config, body)

    monkeypatch.setattr(remote_pair, "ask", ask)
    assert test_far_node.add() == 0
    assert asked[0]["have"] == [relay_files._hash("old")]
    assert [r["token"] for r in relay_files.held(far)] == ["t1", "t2"]
    assert (far / "relays.json").stat().st_mode & 0o777 == 0o600 and not (far / "new").exists()
    assert far_node.look("office").fingerprint == MADE["fingerprint"]


def test_off_from_away_names_every_relay_that_may_still_be_open(world, capsys):
    """Only the first VPS was named here: the second relay stays open, and that was said to be a success."""
    assert main(["away", "status"]) == 0
    remote_state.write(remote_state.folder() / relays.FILE, json.dumps(
        {"vps": "vps-1", "relays": {TRAVEL: {"name": "travel"}}}))
    world.away_from_home = True
    capsys.readouterr()
    assert main(["away", "off", "--json"]) == 1
    said = capsys.readouterr()
    error = json.loads(said.out)["error"]
    assert "stop" in world.did("vps-1") and error["code"] == "remote.relay_switch"
    assert "the relay travel: its VPS is not known here" in error["message"] and "home" not in error["message"]
    assert "away off --relay travel --vps <its ssh name>" in error["fix"]
    assert "nothing reaches" not in said.err and "keeps the node shut" not in said.err
    assert main(["away", "off", "--relay", "travel", "--vps", "vps-2"]) == 0, "the command it names"
    assert "stop" in world.did("vps-2") and "any other relay is as it was" in capsys.readouterr().err
    world.dead = {"vps-2"}
    assert main(["away", "off", "--json"]) == 1
    error = json.loads(capsys.readouterr().out)["error"]
    assert "the relay travel" in error["message"] and "it broke" in error["message"]
    assert "`mulebox away off --relay travel`" in error["fix"]


def test_a_relay_only_the_pairing_knows_is_not_forgotten_by_off(world):
    remote_state.write(remote_state.folder() / relays.FILE, '{"vps": "vps-1"}')
    paired(rows=told())
    world.away_from_home = True
    assert main(["away", "off"]) == 1


def test_a_first_relay_that_does_not_start_leaves_the_others_open(world):
    world.on[TRAVEL], world.dead = True, {"vps-1"}
    assert main(["away", "on", "--for", "1h", "--code", "123456"]) == 1
    assert world.asked[-1] == {"command": "away_off", "relay": "first"}
    assert world.on == {"first": False, TRAVEL: True}
