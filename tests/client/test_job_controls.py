"""`mulebox boost` and the other job controls: what they say, and `--json` (M16.9)."""

import json

from mulebox.cli import build_parser
from mulebox.client import attention, job_controls


class Reply:
    def __init__(self, body):
        self.body = body


class Remote:
    def __init__(self, body):
        self.body, self.sent = body, []

    def call(self, msg):
        self.sent.append(msg.body)
        return Reply(self.body)


def run(monkeypatch, argv, body):
    remote = Remote(body)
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
