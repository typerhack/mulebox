"""`mulebox setup <host> --slices` (slices_setup.py, slices_script.py, slices_commands.py; M16.14):
what it finds at each step, what it leaves for whom, the owner's line and its script; the node
faked."""

import hashlib
import subprocess

import pytest

from mulebox.client import remote_setup_script, slices_commands, slices_script, slices_setup

VERSION = "1.141.0"
READY = {"systemd": "yes", "cgroup2": "yes", "installed": f"mulebox-slices {VERSION}",
         "config": "yes", "unit": "yes", "slice": "yes", "socket": "yes", "active": "active",
         "staged": f"mulebox-slices {VERSION}", "user": "alice", "home": "/home/alice",
         "node": "build-1"}


@pytest.fixture
def node(monkeypatch):
    world = {"state": dict(READY), "staged": 0}
    monkeypatch.setattr(slices_setup, "node_state", lambda target: dict(world["state"]))

    def stage(target, state, version, link, get=None, **ways):
        world["staged"] += 1
        return "sudo sh -c 'the line'"

    monkeypatch.setattr(slices_setup, "stage", stage)
    return world


def run():
    return slices_setup.run("build-1", lambda line: None, version=VERSION, link="/bin/true")


def left(report):
    step = report.first_left()
    return (step.step, step.who, step.code) if step else None


def test_a_node_without_systemd_or_cgroup_v2_cannot_hold_slices(node):
    node["state"].update(cgroup2="no")
    report = run()
    assert left(report) == ("node", "owner", "slices.unsupported")
    assert "cgroup v2" in report.first_left().found and node["staged"] == 0


def test_programs_of_another_version_are_the_agents_step(node):
    node["state"]["staged"] = "mulebox-slices 1.140.0"
    report = run()
    assert left(report) == ("programs", "agent", "slices.setup_programs")
    assert "mulebox setup build-1" in report.first_left().left


def test_what_needs_root_is_one_line_for_the_owner(node):
    for key in ("installed", "config", "unit", "slice", "socket", "active"):
        node["state"].pop(key)
    report = run()
    assert left(report) == ("service_binary", "owner", "slices.setup_owner_step")
    assert report.owner_line == "sudo sh -c 'the line'" and node["staged"] == 1
    assert not report.ready


def test_a_running_service_is_ready_and_stages_nothing(node):
    report = run()
    assert report.ready and report.owner_line is None and node["staged"] == 0


def test_an_older_service_counts_as_installed_and_is_upgraded_by_setup(node):
    node["state"]["installed"] = "mulebox-slices 1.140.0"
    report = run()
    assert report.ready and "upgrades it with no password" in report.steps[2].found


def test_a_service_with_no_socket_waits_for_the_owner(node):
    node["state"].pop("socket")
    report = run()
    assert left(report) == ("service", "owner", "slices.setup_owner_step")


def test_the_weight_comes_from_node_toml_and_falls_back_to_50():
    assert slices_setup.weight({"weight": "80"}) == 80
    assert slices_setup.weight({"weight": "500"}) == 50 and slices_setup.weight({}) == 50


def test_the_script_is_sh_checks_every_file_and_the_line_checks_it(tmp_path):
    body = slices_script.script("alice", "/home/alice", VERSION, "a" * 64, "b" * 64, 50)
    file = tmp_path / "s.sh"
    file.write_text(body)
    assert subprocess.run(["sh", "-n", str(file)], check=False).returncode == 0
    for needed in ("sha256sum -c", "/usr/local/lib/mulebox-slices/$V/mulebox-slices",
                   '"previous":null', "systemd-unit", "slice-unit --weight 50",
                   'config --uid "$UID_" --gid "$GID_"', "--setup \"$U\"",
                   "systemctl enable mulebox-slices", "/run/mulebox-slices/socket"):
        assert needed in body, needed
    assert "a" * 64 in body and "b" * 64 in body
    assert "Environment" not in body
    line = remote_setup_script.owner_line("/home/alice", body, slices_script.NAME)
    assert hashlib.sha256(body.encode()).hexdigest() in line
    assert "/home/alice/.mulebox/upgrade/slices-setup.sh" in line


@pytest.mark.parametrize("row, words", [
    (None, "no such machine"),
    ({"version": "1.139.0"}, "reports no slices"),
    ({"slices": {"setting": True, "state": "on", "version": "1.141.0", "weight": 50}},
     "on, every new job in a slice of its own"),
    ({"slices": {"setting": True, "state": "unavailable", "why": "no service"}},
     "not in use: no service"),
    ({"slices": {"setting": False, "state": "off"}}, "off (`mulebox machine slices on build-1`"),
])
def test_status_says_what_the_worker_reports(row, words):
    assert words in slices_commands.status_line("build-1", row)
