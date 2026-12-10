"""`setup --when-idle` follows its upgrade's row (client/setup_follow.py, M32.2)."""

import pytest

from mulebox.client import setup, setup_follow
from mulebox.common.protocol import Message, MessageType

JOB = "job-01M70000000000000000000000"


class Coordinator:
    """Answers each status from a script; None is a node that does not answer."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.sent = []

    def call(self, msg):
        self.sent.append(msg.type)
        if msg.type == MessageType.CANCEL:
            return Message(MessageType.STATUS_OK, "r", {"job_id": JOB, "state": "finished"})
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if answer is None:
            raise OSError("connection refused")
        return Message(MessageType.STATUS_OK, "r", {"job_id": JOB, **answer})


def follow(answers, clock=None):
    said = []
    body = setup_follow.follow(Coordinator(answers), JOB, said.append, sleep=lambda s: None,
                               clock=clock or (lambda: 0.0))
    return body, said


def test_it_says_each_change_once_and_ends_with_the_result():
    waiting = {"state": "queued", "position": 1, "waiting_for": "1 job runs on build-1"}
    body, said = follow([waiting, waiting, {"state": "running"}, None, None,
                         {"state": "finished", "outcome": "passed"}])
    assert body["outcome"] == "passed"
    assert said == ["the upgrade waits, #1 in line: 1 job runs on build-1",
                    setup_follow.describe({"state": "running"}),
                    "the node does not answer now; asking again"]


def test_a_node_silent_past_the_install_lease_stops_with_how_to_look():
    times = iter(range(0, 10_000, 1000))
    with pytest.raises(setup.SetupError, match=f"mulebox status {JOB}"):
        follow([{"state": "running"}, None], clock=lambda: float(next(times)))


@pytest.mark.parametrize("state, cancels", [("queued", True), ("running", False)])
def test_ctrl_c_takes_back_only_a_waiting_upgrade(state, cancels):
    remote, said = Coordinator([{"state": state}]), []
    setup_follow._stopped(remote, JOB, said.append)
    assert (MessageType.CANCEL in remote.sent) is cancels
    assert ("cancelled" in said[0]) is cancels


def test_an_upgrade_that_did_not_pass_stops_setup_with_its_log(monkeypatch):
    monkeypatch.setattr(setup_follow.setup_queued, "run", lambda target, say, follow: JOB)
    monkeypatch.setattr(setup_follow, "_coordinator",
                        lambda target: Coordinator([{"state": "finished", "outcome": "failed"}]))
    monkeypatch.setattr(setup_follow.time, "sleep", lambda s: None)
    with pytest.raises(setup.SetupError, match=f"mulebox logs {JOB}"):
        setup_follow.upgrade_in_line("build-1", lambda line: None)
