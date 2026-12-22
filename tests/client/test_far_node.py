"""`mulebox remote add-node` against a stand-in gateway, its scripts run by a real sh in a home
folder of their own, as the far node would."""

import json
import os
import subprocess

import pytest

from mulebox.cli import main
from mulebox.client import far_node, remote_pair, setup, setup_rust, setup_worker
from mulebox.common.protocol import Message, MessageType

from .test_remote_pair import MADE, home  # noqa: F401  (the fixture)

DONE = {"ok": True, "role": "node", "device": "office-1", "fingerprint": MADE["fingerprint"],
        "certificate": "CERT", "root_certificate": "ROOT", "root": "sha256:r",
        "gateway_pin": "sha256:g", "projects": ["example-app"], "paired_at": 1, "trust_ends": 2,
        "certificate_ends": 99, "relay": "wss://m.example.com", "relay_token": "secret-token"}
ROW = {"name": "office-1", "state": "trusted", "fingerprint": MADE["fingerprint"],
       "projects": ["example-app"]}


class World:
    def __init__(self, there):
        self.there, self.asked, self.installs = there, [], []
        self.nodes, self.let_in, self.at_home, self.jobs = [], True, ["build-1"], []
        self.begun = {"ok": True, "role": "node", "pairing": "p1", "needs": "code",
                      "fingerprint": MADE["fingerprint"], "short": MADE["short"]}
        self.done = dict(DONE)

    def sh(self, target, script, stdin=None):
        assert target == "office"
        done = subprocess.run(["sh", "-c", script], input=stdin or b"", capture_output=True,
                              env={"HOME": str(self.there), "PATH": os.environ["PATH"]},
                              check=False)
        assert done.returncode == 0, done.stderr
        return done.stdout.decode()

    def ask(self, config, request):
        self.asked.append(request)
        command = request["command"]
        if command == "list":
            return {"ok": True, "devices": [], "nodes": self.nodes, "relay": "wss://m.example.com"}
        if command == "nodes_status":
            return {"ok": True, "nodes": self.let_in,
                    "node_projects": [{"project": "example-app"}, {"project": "other-app"}]}
        if command == "revoke":
            return {"ok": True}
        return self.begun if command == "pair_begin" else self.done

    def commands(self):
        return [a["command"] for a in self.asked]

    def far(self, name):
        return (self.there / ".mulebox" / "far" / name)


@pytest.fixture
def world(home, tmp_path, monkeypatch):  # noqa: F811
    there = tmp_path / "there"
    link = there / ".mulebox" / "bin" / "mulebox-link"
    link.parent.mkdir(parents=True)
    link.write_text(f"#!/bin/sh\necho private > \"$3\"\necho '{json.dumps(MADE)}'\n")
    link.chmod(0o755)
    made = World(there)

    class Remote:
        def call(self, msg):
            if msg.type is MessageType.QUEUE:
                return Message(MessageType.QUEUE_OK, "r", {"jobs": made.jobs})
            return Message(MessageType.MACHINES_OK, "r", {"version": "1",
                "workers": [{"worker": n, "online": True} for n in made.at_home]
                + [{"worker": "office-1", "online": True, "slots": 2}] * bool(made.installs)})
    monkeypatch.setattr(setup, "check_login", lambda t: None)
    monkeypatch.setattr(setup, "remote_for", lambda t: Remote())
    monkeypatch.setattr(setup, "install", lambda t, env: made.installs.append(env))
    monkeypatch.setattr(setup, "find_offers", lambda t, say: None)
    monkeypatch.setattr(setup_worker, "run_there", made.sh)
    monkeypatch.setattr(setup_rust, "for_node", lambda t, say, version, names: list(names))
    monkeypatch.setattr(remote_pair, "ask", made.ask)
    return made


def add(*words):
    return main(["remote", "add-node", "office", "--name", "office-1", "--json", *words])


def node_toml(world, text):
    path = world.there / ".config" / "mulebox" / "node.toml"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    python = world.there / ".mulebox" / "venv" / "bin" / "python"  # it reads the name from node.toml
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\necho office-1\n")
    python.chmod(0o755)


def test_a_new_node_is_paired_and_installed(world, capsys):
    assert add("--projects", "example-app", "--code", "123456") == 0
    begin = next(a for a in world.asked if a["command"] == "pair_begin")
    assert begin["role"] == "node" and begin["projects"] == ["example-app"]
    assert "private" not in json.dumps(world.asked)
    assert world.asked[-1] == {"command": "pair_finish", "pairing": "p1", "code": "123456"}
    assert world.far("device.key").read_text() == "private\n"
    assert world.far("device.crt").read_text() == "CERT"
    assert json.loads(world.far("relay.json").read_text()) == {"url": "wss://m.example.com",
                                                               "token": "secret-token"}
    assert json.loads(world.far("pairing.json").read_text())["certificate_ends"] == 99
    assert sorted(p.name for p in world.far("").iterdir()) == [
        "device.crt", "device.key", "pairing.json", "relay.json", "root.crt"]
    assert all(p.stat().st_mode & 0o077 == 0 for p in [world.far(""), *world.far("").iterdir()])
    assert world.installs == [{"MULEBOX_RELAY": "1", "MULEBOX_NODE_NAME": "office-1"}]
    out = capsys.readouterr()
    assert json.loads(out.out)["online"] is True and "secret-token" not in out.out + out.err


def test_again_it_is_upgraded_with_no_code(world):
    assert add("--code", "123456") == 0
    world.nodes, world.asked = [ROW], []
    node_toml(world, 'name = "office-1"\nrelay = true\n')
    assert main(["remote", "add-node", "office", "--name", "office-1"]) == 0
    assert "pair_begin" not in world.commands() and len(world.installs) == 2


def test_a_second_machine_of_the_same_name_never_cuts_off_the_first(world, capsys):
    world.nodes = [{**ROW, "fingerprint": "sha256:another"}]
    assert add("--code", "123456") != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.node_name"
    assert "pair_begin" not in world.commands() and not world.installs


def test_a_revoked_node_is_paired_again(world):
    assert add("--code", "123456") == 0
    world.nodes, world.asked = [{**ROW, "state": "revoked"}], []
    assert add("--code", "654321") == 0
    assert "pair_finish" in world.commands()


def test_an_upgrade_waits_for_the_switch_but_a_new_node_does_not(world, capsys):
    world.let_in = False
    assert add("--code", "123456") == 0
    assert json.loads(capsys.readouterr().out)["online"] is False
    world.nodes = [ROW]
    node_toml(world, 'name = "office-1"\nrelay = true\n')
    assert add() != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.nodes_off"
    assert len(world.installs) == 1


@pytest.mark.parametrize("change, code", [
    (lambda w: node_toml(w, 'name = "office-1"\nroles = ["coordinator", "worker"]\n'),
     "setup.failed"),
    (lambda w: w.at_home.append("office-1"), "remote.node_name"),
    (lambda w: w.jobs.append({"job_id": "job-1", "worker": "office-1", "state": "running"}),
     "setup.failed"),
])
def test_what_is_refused_before_a_code_is_spent(world, capsys, change, code):
    change(world)
    assert add("--code", "123456") != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == code
    assert "pair_begin" not in world.commands() and not world.installs


@pytest.mark.parametrize("part, code", [({"fingerprint": "sha256:other"}, "remote.device_invalid"),
                                        ({"role": None}, "node.too_old")])
def test_another_key_or_an_old_gateway_pairs_nothing(world, capsys, part, code):
    world.begun.update(part)
    assert add("--code", "123456") != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == code
    assert "pair_finish" not in world.commands()
    assert not world.far("device.key.new").exists() and not world.installs


def test_a_node_signed_as_a_device_is_revoked(world, capsys):
    world.done["role"] = "device"
    assert add("--code", "123456") != 0
    assert world.asked[-1] == {"command": "revoke", "name": "office-1"}
    assert not world.far("device.crt").exists() and not world.installs


def test_without_a_code_the_user_is_asked_for(world, capsys):
    assert add() != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "remote.code_needed"
    assert not world.installs


def test_a_node_keeps_the_name_it_has(world, capsys):
    node_toml(world, 'name = "office-1"\nrelay = true\n')
    assert main(["remote", "add-node", "office", "--name", "office-2", "--json"]) != 0
    assert "called office-1" in json.loads(capsys.readouterr().out)["error"]["message"]


def test_the_scripts_say_what_a_machine_is(world):
    assert far_node.look("office").state == "new"
    node_toml(world, 'name = "x"\ncoordinator = "ssh://alice@192.168.1.50:22"\n')
    assert far_node.look("office").state == "home"
