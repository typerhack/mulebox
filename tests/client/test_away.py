"""`mulebox away` against a stand-in node and VPS: both locks with one command, the gateway's
first so a wrong code changes nothing on the VPS, and off whatever one side answers."""

import json

import pytest

from mulebox.cli import main
from mulebox.client import away, remote_pair
from mulebox.common import ssh

from .test_remote_pair import home  # noqa: F401  (the fixture)

UNTIL = 2_000_000_000
LOOK = ("sh -c systemctl is-active mulebox-relay.service; cat /run/mulebox-relay/status.json 2>/dev/null", None)
ASK = {"command": "away_status"}


def act(word):
    return f"sudo -n systemctl {word} mulebox-relay.service", None


class World:
    """The node's gateway (over the owner's ssh, `build-1`) and the VPS (`vps-1`)."""

    def __init__(self, gateway=None, vps=None):
        self.gateway = list(gateway or [])
        self.vps = dict(vps or {})
        self.asked, self.ran = [], []
        self.relay = {"until": UNTIL, "nodes": False}  # its status file

    def run_remote(self, target, argv, stdin=None, check=True, **_):
        if target == "build-1":
            self.asked.append(json.loads(stdin))
            reply = self.gateway.pop(0) if len(self.gateway) > 1 else self.gateway[0]
            return ssh.RemoteResult(0 if reply.get("ok") else 1, json.dumps(reply).encode(), b"")
        assert target == "vps-1", target
        line = " ".join(argv)
        self.ran.append((line, stdin))
        for start, answer in self.vps.items():
            if line.startswith(start):
                return answer
        if "status.json" in line:
            return ssh.RemoteResult(0, b"active\n" + json.dumps(self.relay).encode(), b"")
        return ssh.RemoteResult(0, b"active\n" if "is-active" in line else b"", b"")


def on_reply(**more):
    return {"ok": True, "away": True, "until": UNTIL, **more}


def connected(yes=True):
    return {"ok": True, "away": yes, "until": UNTIL, "service": {"connected": yes}}


@pytest.fixture
def world(home, monkeypatch):  # noqa: F811
    made = World()
    monkeypatch.setattr(ssh, "run_remote", made.run_remote)
    monkeypatch.setattr(away, "CONNECT_WAIT_S", 0)
    return made


def test_on_sets_the_relays_end_then_starts_it(world, capsys):
    world.gateway = [on_reply(), connected()]
    assert main(["away", "on", "--for", "2h", "--code", "123456", "--vps", "vps-1",
                 "--json"]) == 0
    assert world.asked[0] == {"command": "away_on", "seconds": 7200, "code": "123456"}
    assert world.ran == [
        ("sudo -n -u mulebox-relay /usr/local/bin/mulebox-relay --state /var/lib/mulebox-relay "
         "until", f"{UNTIL}\n".encode()),
        act("start"), LOOK, act("disable")]
    end = json.loads(capsys.readouterr().out)
    assert end["away"] and end["until"] == UNTIL and end["connected"] and end["relay"] == "on"
    assert away.vps(None) == "vps-1"


def test_a_relay_in_docker_takes_its_end_through_its_image(world):
    world.gateway = [on_reply(), connected()]
    world.vps = {"sudo -n -u": ssh.RemoteResult(1, b"", b"sudo: unknown user mulebox-relay\n")}
    assert main(["away", "on", "--code", "123456", "--vps", "vps-1", "--json"]) == 0
    told = f"{UNTIL}\n".encode()
    assert world.ran[1:] == [
        ("sudo -n docker run -i --rm --pull never --read-only --cap-drop ALL --security-opt "
         "no-new-privileges --user 65532:65532 -v mulebox-relay:/var/lib/mulebox-relay --network "
         "none mulebox-relay:installed --state /var/lib/mulebox-relay until", told),
        act("start"), LOOK, act("disable")]


def test_a_wrong_code_changes_nothing_on_the_vps(world):
    world.gateway = [{"ok": False, "error": "remote.code_wrong", "message": "wrong code"}]
    assert main(["away", "on", "--code", "000000", "--vps", "vps-1"]) == 4
    assert world.ran == []


def test_without_a_code_or_a_person_it_asks_for_one(world, capsys):
    world.gateway = [{"ok": True, "away": False}]
    assert main(["away", "on", "--vps", "vps-1", "--json"]) == 4
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.code_needed"
    assert world.asked == [ASK] and world.ran == []


def test_a_relay_that_will_not_start_turns_the_gateway_off_again(world, capsys):
    world.gateway = [on_reply(), on_reply(), {"ok": True, "away": False}]
    refused = ssh.RemoteResult(1, b"", b"sudo: a password is required\n")
    world.vps = {"sudo -n -u": refused, "sudo -n docker": refused}
    assert main(["away", "on", "--code", "123456", "--vps", "vps-1", "--json"]) == 1
    assert world.asked[-1] == {"command": "away_off"}
    end = json.loads(capsys.readouterr().out)
    assert end["error"]["code"] == "remote.relay_switch" and "relay install" in end["error"]["fix"]


def always_node(**more):
    return {"ok": True, "away": True, "always": True, "until": None, "features": ["always-v1"],
            "service": {"connected": True}, **more}


def test_always_has_no_end_and_the_relay_comes_back_after_a_restart(world, capsys):
    world.gateway = [always_node(away=False, always=False), always_node()]
    assert main(["away", "on", "--always", "--code", "123456", "--vps", "vps-1", "--json"]) == 0
    assert world.asked[1] == {"command": "always_on", "code": "123456"}
    assert world.ran[0][1] == b"no end\n" and world.ran[1:] == [act("start"), act("enable")]
    end = json.loads(capsys.readouterr().out)
    assert end["always"] and "until" not in end and end["connected"]


def test_an_older_gateway_is_asked_no_code_for_always(world, capsys):
    world.gateway = [{"ok": True, "away": False, "features": ["remote-page-v1"]}]
    assert main(["away", "on", "--always", "--code", "123456", "--vps", "vps-1", "--json"]) == 4
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.gateway_old"
    assert world.asked == [ASK] and world.ran == []


def test_an_older_relay_that_knows_no_no_end_shuts_the_lock_again(world, capsys):
    world.gateway = [always_node(away=False, always=False), always_node(), {"ok": True, "away": False}]
    refused = ssh.RemoteResult(2, b"", b"mulebox-relay: not a time: no end\n")
    world.vps = {"sudo -n -u": refused, "sudo -n docker": refused}
    assert main(["away", "on", "--always", "--code", "123456", "--vps", "vps-1", "--json"]) == 1
    assert world.asked[-1] == {"command": "away_off"}
    assert "too old to run with no end" in json.loads(capsys.readouterr().out)["error"]["fix"]


def test_a_time_ends_always_and_says_so_and_no_length_leaves_it(world, capsys):
    world.gateway = [on_reply(was_always=True), connected()]
    assert main(["away", "on", "--for", "8h", "--code", "123456", "--vps", "vps-1"]) == 0
    assert "that ends at the same time" in capsys.readouterr().err
    world.gateway, world.asked, world.ran = [always_node()], [], []
    assert main(["away", "on"]) == 0, "no code: the lock is open already"
    assert {ask["command"] for ask in world.asked} == {"away_status"}
    assert world.ran[0][1] == b"no end\n"


def test_two_lengths_are_refused(world):
    assert main(["away", "on", "--always", "--for", "8h", "--code", "123456", "--vps", "vps-1"]) == 2
    assert world.asked == [] and world.ran == []


def test_a_relay_that_stays_for_nodes_comes_back_after_a_time_too(world):
    world.gateway, world.relay = [on_reply(), connected()], {"until": None, "nodes": True}
    assert main(["away", "on", "--for", "2h", "--code", "123456", "--vps", "vps-1"]) == 0
    assert world.ran[-1] == act("enable")


def test_an_unknown_vps_is_asked_for(world, capsys):
    assert main(["away", "on", "--code", "123456", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.vps_unknown"
    assert world.asked == []


def test_off_needs_no_code_and_stops_both(world, capsys):
    away.vps("vps-1")
    world.gateway = [{"ok": True, "away": False}]
    assert main(["away", "off", "--json"]) == 0
    assert world.asked == [{"command": "away_off"}, {"command": "nodes_status"}]
    assert world.ran == [act("stop"), act("disable")]
    assert json.loads(capsys.readouterr().out) == {"away": False, "relay": "off",
                                                   "gateway": "off", "vps": "vps-1",
                                                   "nodes": False}


def test_off_stops_the_relay_even_when_the_node_does_not_answer(world):
    away.vps("vps-1")
    world.gateway = [{"ok": False, "error": "node.refused", "message": "down"}]
    assert main(["away", "off"]) == 4
    assert world.ran == [act("stop"), act("disable")]


def test_status_says_both(world, capsys):
    away.vps("vps-1")
    world.gateway = [connected()]
    assert main(["away", "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["away"] and found["relay"] == "on" and found["connected"]
    assert world.ran == [("systemctl is-active mulebox-relay.service", None)]


def test_a_bad_vps_name_is_refused(world):
    with pytest.raises(remote_pair.RemoteError):
        away.vps("-oProxyCommand=x")


def test_off_stops_the_relay_when_ssh_to_the_node_fails(world, monkeypatch, capsys):
    away.vps("vps-1")
    real = world.run_remote

    def node_down(target, argv, **kw):
        if target == "build-1":
            raise ssh.SSHUnavailable("no route to build-1")
        return real(target, argv, **kw)

    monkeypatch.setattr(ssh, "run_remote", node_down)
    assert main(["away", "off", "--json"]) == 0, "away from home: the relay off closes access"
    assert world.ran == [act("stop"), act("disable")]
    out = json.loads(capsys.readouterr().out)
    assert out["relay"] == "off" and out["gateway"] == "not reached"


def test_off_with_the_node_and_the_vps_out_of_reach_fails(world, monkeypatch):
    away.vps("vps-1")

    def all_down(target, argv, **kw):
        raise ssh.SSHUnavailable(f"no route to {target}")

    monkeypatch.setattr(ssh, "run_remote", all_down)
    assert main(["away", "off"]) != 0


@pytest.mark.parametrize("said, code", [(b"enabled\n", 1), (b"", 1), (b"disabled\n", 0)])
def test_a_relay_that_may_come_back_with_the_vps_is_not_off(world, capsys, said, code):
    """A sudo rule from before `disable` passes only where systemd says that it stays off."""
    away.vps("vps-1")
    world.gateway = [{"ok": True, "away": False}]
    world.vps = {act("disable")[0]: ssh.RemoteResult(1, b"", b"sudo: a password is required\n"),
                 "systemctl is-enabled": ssh.RemoteResult(0, said, b"")}
    assert main(["away", "off", "--json"]) == code
    out = json.loads(capsys.readouterr().out)
    if code:
        assert "may start again when the VPS restarts" in out["error"]["message"]
        assert "relay install" in out["error"]["fix"]


def test_a_time_beside_nodes_in_other_places_says_the_relay_runs_on(world, capsys):
    world.gateway, world.relay = [on_reply(), connected()], {"until": None, "nodes": True}
    assert main(["away", "on", "--for", "2h", "--code", "123456", "--vps", "vps-1"]) == 0
    assert "runs on after that" in capsys.readouterr().err
