"""A restart that waits for running jobs, the node's side (services/restart_wait.py, M16.6)."""

import argparse
import types

import pytest

from mulebox.common import off_mark
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import Message, MessageType
from mulebox.services import commands, restart_wait
from mulebox.services.base import MISSING, RUNNING, STOPPED

JOB = "job-01M70000000000000000000000"


class Manager:
    def __init__(self, states=None, detach_fails=False):
        self.states = states or {}
        self.detached, self.restarted = [], []
        self.detach_fails = detach_fails

    def state(self, name):
        return self.states.get(name, RUNNING)

    def detach(self, name, argv):
        if self.detach_fails:
            raise MuleboxError("systemd-run failed")
        self.detached.append((name, argv))

    def restart(self, name):
        self.restarted.append(name)


class Link:
    """Answers each call with the next reply; an Exception in the list is raised."""

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def call(self, msg):
        self.sent.append((msg.type, msg.body))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if reply.get("error"):
            return Message(MessageType.ERROR, "r", {"code": "bad_request", "message": reply["error"]})
        return Message(MessageType.STATUS_OK, "r", {"job_id": JOB, **reply})


@pytest.fixture
def node(monkeypatch):
    found = types.SimpleNamespace(manager=Manager(), link=Link([]))
    monkeypatch.setattr(restart_wait, "for_platform", lambda: found.manager)
    monkeypatch.setattr(restart_wait.upgrade_wait, "open_node",
                        lambda: (types.SimpleNamespace(name="build-1"), found.link, None))
    monkeypatch.setattr(restart_wait, "settled_state", lambda m, n: m.state(n))
    return found


def test_it_goes_in_line_starts_its_waiter_and_can_leave_it(node):
    node.link = Link([{"state": "queued", "position": 1, "restart": ["coordinator", "worker"]}])
    said = []
    assert restart_wait.when_idle(["coordinator", "worker"], True, said.append) == 0
    kind, body = node.link.sent[0]
    assert kind == MessageType.UPGRADE and body["restart"] == ["coordinator", "worker"]
    assert body["worker"] == "build-1" and body["first"] is True
    assert body["client"].startswith("restart by ")
    name, argv = node.manager.detached[0]
    assert name == f"mulebox-restart-{JOB.lower()}"
    assert argv[1:] == ["service", "restart-wait", JOB, "coordinator", "worker"]
    assert said[0].startswith(f"restart of coordinator, worker is in line as {JOB} (#1 in line)")
    assert f"mulebox cancel {JOB}" in said[1]


def test_a_service_this_node_lacks_is_refused_before_anything(node):
    node.manager.states = {"coordinator": MISSING}
    with pytest.raises(MuleboxError, match="coordinator is not installed"):
        restart_wait.when_idle(["coordinator"], True, print)
    assert node.link.sent == []


def test_an_older_coordinator_is_named_as_such(node):
    node.link = Link([{"error": "field 'version' must be a non-empty string"}])
    with pytest.raises(MuleboxError, match="older than restarts that wait"):
        restart_wait.when_idle(["worker"], True, print)


def test_a_waiter_that_cannot_start_takes_the_row_back(node):
    node.manager.detach_fails = True
    node.link = Link([{"state": "queued", "position": 1}, {"state": "finished"}])
    with pytest.raises(MuleboxError, match="could not start the restart's waiter"):
        restart_wait.when_idle(["worker"], True, print)
    assert node.link.sent[1][0] == MessageType.CANCEL


def test_following_says_each_change_once_and_ends_with_the_services(node):
    running = [{"job_id": "job-a", "project": "example-app", "job": "check"}]
    node.link = Link([{"state": "queued", "running": running}, {"state": "queued", "running": running},
                      MuleboxError("coordinator restarting"), {"state": "running"},
                      {"state": "finished", "outcome": "passed"}])
    said = []
    code = restart_wait.follow(node.link, JOB, ["worker"], said.append, sleep=lambda s: None)
    assert code == 0
    assert said == ["waiting for 1 running job(s): job-a (example-app check)",
                    "restarting worker", "worker is running",
                    "restarted worker; the line goes on"]


def test_following_ends_badly_when_a_service_does_not_run(node):
    node.manager.states = {"worker": STOPPED}
    node.link = Link([{"state": "finished", "outcome": "passed"}])
    said = []
    assert restart_wait.follow(node.link, JOB, ["worker"], said.append) == 1
    assert said[-1] == "not every service runs: mulebox service logs worker"


def test_following_gives_up_on_a_coordinator_gone_for_long(node):
    clock = iter(range(0, 1000, 50))
    node.link = Link([MuleboxError("down")] * 10)
    with pytest.raises(MuleboxError, match="the restart goes on"):
        restart_wait.follow(node.link, JOB, ["worker"], print, sleep=lambda s: None,
                            clock=lambda: next(clock))


def test_the_waiter_restarts_in_order_and_reports_once_the_coordinator_answers(node, monkeypatch):
    monkeypatch.setattr(restart_wait.upgrade_wait, "wait_turn", lambda link, job_id: True)
    node.link = Link([MuleboxError("connection refused"), {"state": "finished"}])
    code = restart_wait.wait_and_restart(JOB, ["coordinator", "worker"], sleep=lambda s: None)
    assert code == 0 and node.manager.restarted == ["coordinator", "worker"]
    _, body = node.link.sent[1]
    assert body["action"] == "done" and body["passed"] is True
    assert body["log"] == "restarted coordinator: running\nrestarted worker: running\n"


def test_a_cancelled_restart_restarts_nothing(node, monkeypatch):
    monkeypatch.setattr(restart_wait.upgrade_wait, "wait_turn", lambda link, job_id: False)
    assert restart_wait.wait_and_restart(JOB, ["worker"]) == 0
    assert node.manager.restarted == []


def test_detach_goes_only_with_when_idle(capsys):
    args = argparse.Namespace(action="restart", names=["worker"], when_idle=False, detach=True)
    assert commands._each(args) == 2
    assert "--detach goes with --when-idle" in capsys.readouterr().err


def test_a_node_turned_off_after_the_turn_came_restarts_nothing(node, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    class Late(Link):
        def call(self, msg):
            off_mark.write({"state": off_mark.TURNING_OFF, "since": 1.0})
            return super().call(msg)
    node.link = Late([{"go": True, "state": "running"}, {"state": "finished"}])
    assert restart_wait.wait_and_restart(JOB, ["worker"]) == 1
    assert node.manager.restarted == [] and "not restarted" in node.link.sent[-1][1]["log"]
