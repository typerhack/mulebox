"""`mulebox remote setup` (remote_setup*.py, M27.15): what it finds at each step, what it leaves
for whom, the owner's one line and its script; the node faked."""

import hashlib
import json
import subprocess

import pytest

from mulebox.client import remote_pair, remote_setup, remote_setup_run, remote_setup_script
from mulebox.relay.check import Result

from .test_remote_pair import home  # noqa: F401 - the fixture

VERSION = "1.92.0"
ALL = {"gateway": f"mulebox-gateway {VERSION}", "gateway_user": "yes", "user": "alice", "home": "/home/alice",
       "rule": "yes", "store": "yes", "upgrader": "yes", "entry_dir": "yes", "entry": "yes",
       "active": "active", "gateway_installed": "yes"}
LISTED = {"ok": True, "protected": True, "two_factor": "set", "relay": "wss://m.example.com",
          "devices": []}


@pytest.fixture
def node(monkeypatch):
    world = {"state": dict(ALL), "listing": dict(LISTED), "staged": [], "restarted": 0,
             "paired": False, "relay_ok": True}
    monkeypatch.setattr(remote_setup, "node_state", lambda target: dict(world["state"]))
    monkeypatch.setattr(remote_setup_run, "node_state", lambda target: dict(world["state"]))
    monkeypatch.setattr(remote_pair, "listing", lambda config: dict(world["listing"]))

    def outside(name, probe=None):
        return [Result("an upgrade", world["relay_ok"], "404", "fix it")]

    monkeypatch.setattr(remote_setup.relay_check, "outside", outside)

    def stage(target, state, version, link, relay, get=None, **ways):
        world["staged"].append(relay)
        return "sudo sh -c 'the line'"

    monkeypatch.setattr(remote_setup_run, "stage", stage)

    def restart(target):
        world["restarted"] += 1
        world["state"]["entry"] = "yes"

    monkeypatch.setattr(remote_setup_run, "restart_coordinator", restart)
    monkeypatch.setattr(remote_setup_run, "paired_here", lambda target: world["paired"])

    def pair(config, say, name, code, read_code):
        world["paired"] = code
        return {"device": "alice-laptop", "projects": ["example-app"]}

    monkeypatch.setattr(remote_pair, "pair", pair)
    return world


def run(**given):
    from mulebox.common.config import load_client_config

    return remote_setup_run.run(load_client_config(), lambda line: None, version=VERSION,
                                link="/bin/true", **given)


def left(report):
    step = report.first_left()
    return (step.step, step.who, step.code) if step else None


def test_programs_of_another_version_are_the_agents_step(home, node):
    node["state"]["gateway"] = "mulebox-gateway 1.91.0"
    report = run()
    assert left(report) == ("programs", "agent", "remote.setup_programs")
    assert "mulebox setup build-1" in report.first_left().left


def test_with_no_relay_named_it_asks_once_and_points_to_relay_plan(home, node):
    node["state"].update(rule="no")  # no sudo rule yet: the node's gateway names no relay
    asked = []
    report = run(ask_relay=lambda: asked.append(1) or None)
    assert asked == [1] and left(report) == ("relay", "owner", "remote.no_relay")
    assert "mulebox relay plan" in report.first_left().left


def test_the_root_steps_become_one_line_for_the_owner(home, node):
    node["state"].update(gateway_user="no", rule="no", upgrader="no", entry_dir="no", active="",
                         entry="no")
    report = run(relay="m.example.com")
    assert report.owner_line == "sudo sh -c 'the line'" and node["staged"] == ["m.example.com"]
    owners = [s.step for s in report.steps if s.who == "owner" and not s.done]
    assert owners == ["gateway_user", "upgrader", "entry_folder", "relay_address", "service",
                      "two_factor"]
    assert left(report)[2] == "remote.setup_owner_step"
    assert node["restarted"] == 0, "nothing past the owner's step yet"


def test_after_the_owners_line_it_opens_the_entry_and_pairs_with_one_code(home, node):
    node["state"]["entry"] = "no"
    report = run()
    assert left(report) == ("paired", "owner", "remote.code_needed")
    assert node["restarted"] == 1 and node["staged"] == []
    report = run(code="123456")
    assert report.ready and node["paired"] == "123456"
    assert json.loads(json.dumps(report.as_json()))["ready"] is True


def test_a_relay_that_does_not_answer_as_one_is_said_with_its_check(home, node):
    node["relay_ok"] = False
    report = run(code="123456")
    assert left(report) == ("relay", "agent", "relay.check")
    assert "mulebox relay check m.example.com" in report.first_left().left


def test_the_command_prints_json_and_exits_with_the_code_of_what_is_left(home, node, capsys,
                                                                         monkeypatch):
    from mulebox import cli
    from mulebox.client import remote_commands

    monkeypatch.setattr(remote_commands, "get_version", lambda: VERSION)
    assert cli.main(["remote", "setup", "--json"]) == 4
    out = json.loads(capsys.readouterr().out)
    assert out["ready"] is False and out["steps"][-1]["code"] == "remote.code_needed"
    assert cli.main(["remote", "setup", "--code", "123456"]) == 0
    assert "away on" in capsys.readouterr().err


def test_the_script_is_sh_and_the_line_checks_it_before_root_runs_it(tmp_path):
    body = remote_setup_script.script("alice", "/home/alice", "a" * 64, "b" * 64,
                                      "wss://m.example.com")
    file = tmp_path / "s.sh"
    file.write_text(body)
    assert subprocess.run(["sh", "-n", str(file)], check=False).returncode == 0
    for needed in ("sha256sum -c", "visudo -cqf", "--setup \"$U\"", "relay set --url",
                   "init --label", "install -d -o \"$U\" -g mulebox-gateway -m 2750"):
        assert needed in body, needed
    assert "a" * 64 in body and "b" * 64 in body
    line = remote_setup_script.owner_line("/home/alice", body)
    assert hashlib.sha256(body.encode()).hexdigest() in line
    assert line.startswith("sudo sh -c ") and "/home/alice/.mulebox/upgrade/remote-setup.sh" in line
    assert remote_setup_script.owner_line("/home/alice", body) == line, "the same each time"


def test_the_relays_name_comes_without_its_port_or_path(home):
    assert remote_setup.known_relay({"relay": "wss://m.example.com:443/mulebox/relay"}) == (
        "m.example.com")
    assert remote_setup.known_relay({"relay": "wss://m.example.com"}) == "m.example.com"
    assert remote_setup.known_relay({}) is None


def test_the_root_script_installs_the_builder_rule_where_the_kernel_asks_for_it():
    from mulebox.common import apparmor_rule
    body = remote_setup_script.script("alice", "/home/alice", "a" * 64, "b" * 64,
                                      "wss://m.example.com")
    assert str(apparmor_rule.SYSCTL) in body and f"apparmor_parser -r {apparmor_rule.PATH}" in body
    assert "profile mulebox-builder flags=(unconfined)" in body
