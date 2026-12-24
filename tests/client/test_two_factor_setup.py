"""`mulebox 2fa` (two_factor_setup.py, M35.3): 2FA with no relay; the node faked."""

import json
import subprocess

import pytest

from mulebox import cli
from mulebox.client import (remote_pair, remote_setup, remote_setup_script, setup_rust,
                            two_factor_commands, two_factor_setup)

from .test_remote_pair import home  # noqa: F401 - the fixture

VERSION = "1.183.0"
BIN = f"mulebox-gateway {VERSION}"
OFF = {"ok": True, "protected": True, "two_factor": "none"}
ON = {"ok": True, "protected": True, "two_factor": "set", "two_factor_since": 1_796_558_400}


@pytest.fixture
def node(monkeypatch):
    world = {"state": {"gateway": BIN, "user": "alice", "home": "/home/alice"}, "says": None,
             "after": ON, "ran": [], "exit": 0, "body": "", "target": "x86_64-unknown-linux-musl"}
    monkeypatch.setattr(remote_setup, "node_state", lambda target: dict(world["state"]))
    monkeypatch.setattr(setup_rust, "node_target", lambda target: world["target"])
    monkeypatch.setattr(two_factor_commands, "get_version", lambda: VERSION)

    def listing(config):
        if world["says"] is None:
            raise remote_pair.error("no gateway", "remote.not_installed")
        return world["says"]

    def stage(target, state, version, link, name, write, get=None, **ways):
        world["body"] = write("alice", "/home/alice", "a" * 64, "b" * 64)
        return "sudo sh -c 'the line'"

    def call(argv):
        world["ran"].append(argv)
        world["says"] = world["after"]
        return world["exit"]

    monkeypatch.setattr(remote_pair, "listing", listing)
    monkeypatch.setattr(remote_setup, "stage_script", stage)
    monkeypatch.setattr(two_factor_setup.subprocess, "call", call)
    return world


@pytest.fixture
def person(monkeypatch):
    monkeypatch.setattr(two_factor_commands, "_at_terminal", lambda: True)


def test_a_person_gets_the_qr_code_over_their_own_ssh(home, node, person, capsys):  # noqa: F811
    assert cli.main(["2fa", "setup"]) == 0
    argv = node["ran"][0]
    assert "-tt" in argv and argv[-1].endswith("the line'\"'\"''") and "build-1" in argv
    assert node["body"].splitlines()[-1] == '$GW init --label "$(hostname)"'
    assert "relay set" not in node["body"] and "systemctl" not in node["body"]
    assert "2FA is on, since 2026-12-06" in capsys.readouterr().out


def test_on_page_ends_with_the_one_time_key(home, node, person, capsys):  # noqa: F811
    node["after"] = {**OFF, "two_factor_key_until": 1_796_559_300}
    assert cli.main(["2fa", "setup", "--on-page"]) == 0
    assert node["body"].splitlines()[-1] == '$GW init --on-page --label "$(hostname)"'
    assert "Settings, 2FA" in capsys.readouterr().out


def test_a_step_that_failed_says_how_to_go_on(home, node, person, capsys):  # noqa: F811
    node.update(after=None, exit=1)
    assert cli.main(["2fa", "setup"]) != 0
    assert "did not finish" in capsys.readouterr().err
    node["after"] = {**OFF, "two_factor_key_until": 1_796_559_300}  # a key from an earlier run
    assert cli.main(["2fa", "setup", "--on-page"]) != 0


def test_an_agent_runs_nothing_and_gets_the_line(home, node, capsys):  # noqa: F811
    assert cli.main(["2fa", "setup", "--json"]) != 0
    out = json.loads(capsys.readouterr().out)
    assert out["owner_line"] == "sudo sh -c 'the line'" and node["ran"] == []
    assert out["steps"][-1]["code"] == "remote.two_factor_owner_step"


def test_2fa_that_is_on_is_left_alone(home, node, capsys):  # noqa: F811
    node["state"]["rule"] = "yes"
    node["says"] = ON
    assert cli.main(["2fa", "setup"]) == 0
    assert node["body"] == "" and node["ran"] == []
    assert cli.main(["2fa", "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["on"] is True


def test_the_store_for_trying_out_is_not_2fa_that_counts():
    assert not two_factor_setup.step_of({**ON, "protected": False}).done


@pytest.mark.parametrize(("change", "code"), [
    ({"target": "aarch64-apple-darwin"}, "remote.two_factor_unsupported"),
    ({"state": {"gateway": "mulebox-gateway 1.92.0"}}, "remote.setup_programs"),
    ({"state": {"gateway": BIN, "gateway_installed": "yes", "running": "mulebox-gateway 1.92.0"}},
     "remote.setup_programs")])
def test_a_node_that_cannot_yet_says_why(home, node, change, code, capsys):  # noqa: F811
    node.update(change)
    assert cli.main(["2fa", "setup", "--json"]) != 0
    assert json.loads(capsys.readouterr().out)["steps"][0]["code"] == code


def test_the_script_is_sh(tmp_path):
    for on_page in (True, False):
        file = tmp_path / "s.sh"
        file.write_text(remote_setup_script.two_factor_script("alice", "/home/alice", "a" * 64,
                                                              "b" * 64, on_page))
        assert subprocess.run(["sh", "-n", str(file)], check=False).returncode == 0
