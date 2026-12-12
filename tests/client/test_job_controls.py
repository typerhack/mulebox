"""`mulebox boost` and the other job controls: what they say, and `--json` (M16.9)."""

import json

import pytest

from mulebox.cli import build_parser
from mulebox.client import actor, attention, job_controls, owner_code
from mulebox.common.protocol import MessageType


@pytest.fixture(autouse=True)
def _nobody(monkeypatch):
    """No agent and no dev machine known: the bodies below are exactly what each test names."""
    monkeypatch.setattr(actor, "who", lambda *a, **kw: {})


class Reply:
    def __init__(self, body):
        self.body = body


class Remote:
    """The node: `job_control` answered with `body`, the features read (`queue_rules` get) with
    `features`; `sent` keeps the job_control bodies, `reads` counts the reads."""

    def __init__(self, body, features=("steer-rules",)):
        self.body, self.sent, self.reads, self.features = body, [], 0, list(features)

    def call(self, msg):
        if msg.type is MessageType.QUEUE_RULES:
            self.reads += 1
            return Reply({"rules": {}, "features": self.features})
        self.sent.append(msg.body)
        return Reply(self.body)


def run(monkeypatch, argv, body, features=("steer-rules",)):
    remote = Remote(body, features)
    monkeypatch.setattr(job_controls, "connect", lambda: remote)
    monkeypatch.setattr(attention, "tell_here", lambda out: None)
    args = build_parser().parse_args(argv)
    return args.func(args), remote.sent


def test_a_boost_that_moved_names_the_job_that_lost_it():
    said = job_controls.line("job-2", "boost", {"state": "running", "boost": True,
                                                "boost_taken_from": ["job-1"]})
    assert said == ("mulebox: job job-2 boosted: state running; job job-1 on its machine is back "
                    "to normal, as one running job per machine is boosted")
    plain = job_controls.line("job-2", "boost", {"state": "running", "boost": True})
    assert "back to normal" not in plain
    two = job_controls.line("job-3", "boost", {"state": "running", "boost_taken_from": ["a", "b"]})
    assert "jobs a, b on its machine are back to normal" in two


def test_boost_json_says_which_job_lost_the_boost(monkeypatch, capsys):
    code, sent = run(monkeypatch, ["boost", "job-2", "--json"],
                     {"job_id": "job-2", "state": "running", "worker": "build-1", "boost": True,
                      "boost_taken_from": ["job-1"]})
    out, err = capsys.readouterr()
    end = json.loads(out)
    assert code == 0 and sent == [{"job_id": "job-2", "action": "boost"}]
    assert end["boost"] is True and end["boost_taken_from"] == ["job-1"]
    assert end["action"] == "boost" and end["state"] == "running" and end["exit"] == 0
    assert "job job-1 on its machine is back to normal" in err


def test_json_without_a_moved_boost_has_no_such_key(monkeypatch, capsys):
    run(monkeypatch, ["pause", "job-2", "--json"],
        {"job_id": "job-2", "state": "queued", "position": 3, "paused": True})
    end = json.loads(capsys.readouterr().out)
    assert end["paused"] is True and end["position"] == 3 and "boost_taken_from" not in end


def test_a_code_goes_with_a_lift_and_only_with_one(monkeypatch, capsys):
    _, sent = run(monkeypatch, ["first", "job-2", "--code", " 123456 "],
                  {"job_id": "job-2", "state": "queued", "position": 1})
    assert sent == [{"job_id": "job-2", "action": "first", "code": "123456"}]
    capsys.readouterr()
    for action in ("pause", "normal", "down", "last"):
        parser = build_parser()
        try:
            parser.parse_args([action, "job-2", "--code", "1"])
        except SystemExit:
            continue
        raise AssertionError(f"{action} took --code")


def test_a_code_is_asked_at_a_terminal_when_the_node_needs_one(monkeypatch, capsys):
    from mulebox.client.remote import CoordinatorError

    class Needs(Remote):
        def call(self, msg):
            if msg.type is MessageType.QUEUE_RULES:
                return super().call(msg)
            self.sent.append(msg.body)
            if "code" not in msg.body:
                raise CoordinatorError("2 jobs in a row", "bad_request",
                                       error_code="boost.code_needed")
            return Reply({"job_id": "job-2", "state": "queued", "boost": True})

    remote = Needs({})
    monkeypatch.setattr(job_controls, "connect", lambda: remote)
    monkeypatch.setattr(attention, "tell_here", lambda out: None)
    monkeypatch.setattr(owner_code.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(owner_code.getpass, "getpass", lambda prompt: "654321")
    args = build_parser().parse_args(["boost", "job-2"])
    assert args.func(args) == 0
    assert remote.sent[-1] == {"job_id": "job-2", "action": "boost", "code": "654321"}


def test_a_code_on_stdin_stays_out_of_the_command_line(monkeypatch, capsys):
    import io

    monkeypatch.setattr(owner_code.sys, "stdin", io.StringIO("246810\n"))
    _, sent = run(monkeypatch, ["boost", "job-2", "--code", "-"],
                  {"job_id": "job-2", "state": "queued", "features": ["steer-rules"]})
    assert sent == [{"job_id": "job-2", "action": "boost", "code": "246810"}]
    assert "older" not in capsys.readouterr().err


def test_an_older_node_is_said_before_a_lift_and_gets_no_code(monkeypatch, capsys):
    code, sent = run(monkeypatch, ["first", "job-2", "--code", "1", "--json"],
                     {"job_id": "job-2", "state": "queued"}, features=())
    out, err = capsys.readouterr()
    assert code == 0 and "older than the rules on boosts" in err
    assert sent == [{"job_id": "job-2", "action": "first"}]
    assert json.loads(out)["node_rules"] is False


def test_only_a_lift_reads_the_features_first(monkeypatch, capsys):
    remote = Remote({"job_id": "job-2", "state": "queued", "paused": True}, features=())
    monkeypatch.setattr(job_controls, "connect", lambda: remote)
    monkeypatch.setattr(attention, "tell_here", lambda out: None)
    args = build_parser().parse_args(["pause", "job-2"])
    assert args.func(args) == 0 and remote.reads == 0
    assert "older" not in capsys.readouterr().err


def test_a_node_that_refuses_the_probe_is_an_older_one(monkeypatch, capsys):
    from mulebox.client.remote import CoordinatorError

    class Old(Remote):
        def call(self, msg):
            if msg.type is MessageType.QUEUE_RULES:
                raise CoordinatorError("'queue_rules' is not a request", "bad_request")
            return super().call(msg)

    remote = Old({"job_id": "job-2", "state": "queued"})
    monkeypatch.setattr(job_controls, "connect", lambda: remote)
    monkeypatch.setattr(attention, "tell_here", lambda out: None)
    args = build_parser().parse_args(["boost", "job-2", "--code", "1"])
    assert args.func(args) == 0
    assert remote.sent == [{"job_id": "job-2", "action": "boost"}]
    assert "older than the rules" in capsys.readouterr().err


def test_every_control_says_who_asks(monkeypatch, capsys):
    """The node puts it on the row: "boosted by Claude Code" (coordinator/line_why.py)."""
    who = {"agent": "Claude Code", "machine": "alice-mac", "from": "example-app"}
    monkeypatch.setattr(actor, "who", lambda *a, **kw: who)
    _, sent = run(monkeypatch, ["last", "job-2"], {"job_id": "job-2", "state": "queued", "position": 4})
    assert sent == [{"job_id": "job-2", "action": "last", "by": who}]
