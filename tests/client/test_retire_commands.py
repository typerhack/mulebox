"""`mulebox project retire|unretire` and `mulebox projects --retired` (client/retire_commands.py,
M33.4)."""

import json

import pytest

from mulebox.cli import build_parser
from mulebox.client import actor, commands, retire_commands
from mulebox.client.remote import CoordinatorError
from mulebox.common import retire_feature
from mulebox.common.protocol import MessageType

PREVIEW = {"project": "example-app", "blockers": [], "snapshot_bytes": 2048,
           "nodes": [{"node": "build-1", "online": True, "supported": True, "bytes": 4_000_000_000,
                      "folders": 3, "caches": 0},
                     {"node": "build-2", "online": False, "supported": False, "bytes": None,
                      "folders": 0, "caches": 0}],
           "kept_files": {"jobs": 2, "bytes": 1 << 20}, "total_bytes": 0, "jobs": 212,
           "stays": {"images": True, "shared": ["browsers", "toolchains"]},
           "features": ["retire", "steer-rules"]}
ROW = {"id": 3, "project": "example-app", "why": "done", "by": {"agent": "claude"},
       "origin": "device alice", "at": 0, "freed": 1 << 30,
       "nodes": [{"node": "build-1", "state": "pending"}]}


@pytest.fixture(autouse=True)
def _nobody(monkeypatch):
    monkeypatch.setattr(actor, "who", lambda *a, **kw: {"agent": "claude"})


class Reply:
    def __init__(self, body):
        self.body = body


class Remote:
    def __init__(self, answers):
        self.answers, self.sent = answers, []

    def call(self, msg):
        assert msg.type is MessageType.RETIRE
        self.sent.append(msg.body)
        found = self.answers[msg.body["action"]]
        if isinstance(found, list):
            found = found.pop(0)
        if isinstance(found, Exception):
            raise found
        return Reply(found)


def run(monkeypatch, argv, answers):
    remote = Remote(answers)
    monkeypatch.setattr(retire_commands, "connect", lambda: remote)
    args = build_parser().parse_args(argv)
    return args.func(args), remote.sent


def test_without_yes_it_only_says_what_would_go(monkeypatch, capsys):
    code, sent = run(monkeypatch, ["project", "retire", "example-app"], {"preview": PREVIEW})
    out = capsys.readouterr().out
    assert code == 0 and [b["action"] for b in sent] == ["preview"]
    assert "build-1: its folders and package caches, 4.0 GB" in out
    assert "build-2" in out and "too old: its files stay" in out and "offline" in out
    assert "kept files of 2 job(s)" in out and "Docker images" in out
    assert "Nothing removed: add --yes" in out


def test_a_blocked_project_says_why_and_exits_1(monkeypatch, capsys):
    blocked = {**PREVIEW, "blockers": ["its job job-1 is waiting; retire it once that ended"]}
    code, _ = run(monkeypatch, ["project", "retire", "example-app"], {"preview": blocked})
    assert code == 1 and "Cannot retire now: its job job-1" in capsys.readouterr().out


def test_yes_retires_with_who_and_why(monkeypatch, capsys):
    code, sent = run(monkeypatch, ["project", "retire", "example-app", "--yes", "--reason",
                                   "drill done", "--json"],
                     {"preview": PREVIEW, "retire": {"retirement": ROW}})
    assert code == 0 and sent[-1] == {"action": "retire", "project": "example-app",
                                      "by": {"agent": "claude"}, "why": "drill done"}
    assert json.loads(capsys.readouterr().out)["id"] == 3


def test_kept_files_from_an_agent_need_the_users_code(monkeypatch):
    needed = CoordinatorError("needs the code", "bad_request", error_code="retire.code_needed")
    code, sent = run(monkeypatch, ["project", "retire", "example-app", "--yes", "--code",
                                   "123456"],
                     {"preview": PREVIEW, "retire": [{"retirement": ROW}]})
    assert code == 0 and sent[-1]["code"] == "123456"
    with pytest.raises(CoordinatorError) as found:
        retire_commands._call(Remote({"retire": needed}), action="retire")
    assert found.value.error_code == "retire.code_needed"


@pytest.mark.parametrize("said", ["'retire' is not a request the coordinator answers here",
                                  "unknown message type 'retire'"])
def test_an_older_node_says_it_is_too_old(said):
    old = CoordinatorError(said, "bad_request")
    with pytest.raises(CoordinatorError) as found:
        retire_commands._call(Remote({"list": old}), action="list")
    assert found.value.error_code == "node.too_old" and "mulebox setup" in str(found.value)


def test_unretire_and_the_retired_list(monkeypatch, capsys):
    code, _ = run(monkeypatch, ["project", "unretire", "example-app"],
                  {"back": {"retirement": {**ROW, "ended_how": "hand"}}})
    assert code == 0 and "next job starts cold" in capsys.readouterr().out
    monkeypatch.setattr(commands, "connect", lambda: None)
    code, _ = run(monkeypatch, ["projects", "--retired"], {"list": {"retirements": [ROW]}})
    out = capsys.readouterr().out
    assert code == 0 and "example-app: retired" in out and "build-1 pending" in out


def test_a_submit_that_brought_a_project_back_says_it_starts_cold():
    line = retire_feature.brought_back_line({"brought_back": {"project": "example-app"}})
    assert "starts cold" in line and retire_feature.brought_back_line({}) is None


def test_a_twin_and_what_the_coordinator_left_are_said():
    lines = retire_commands.preview_lines({**PREVIEW, "twins": ["Example-App"]})
    assert any(line.startswith("Shared: Example-App differs only in case") for line in lines)
    line = retire_commands.retirement_line({**ROW, "left": [
        {"what": "kept files", "job_id": "job-1", "error": "read-only file system"}]})
    assert "not removed on the coordinator: kept files of job-1 (read-only file system)" in line
