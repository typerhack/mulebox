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
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if msg.type == MessageType.CANCEL:
            if answer["state"] != "queued":  # the coordinator says no once it installs
                return Message(MessageType.ERROR, "r", {"code": "conflict", "message": "under way"})
            return Message(MessageType.STATUS_OK, "r", {"job_id": JOB, "state": "finished"})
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
                    setup_follow.usual_text(None),
                    "the node does not answer now; asking again"]


def test_a_node_silent_past_the_install_lease_stops_with_how_to_look():
    times = iter(range(0, 10_000, 1000))
    with pytest.raises(setup.SetupError, match=f"mulebox status {JOB}"):
        follow([{"state": "running"}, None], clock=lambda: float(next(times)))


@pytest.mark.parametrize("state, cancels", [("queued", True), ("running", False)])
def test_ctrl_c_takes_back_only_a_waiting_upgrade(state, cancels):
    remote, said = Coordinator([{"state": state}]), []
    setup_follow._stopped(remote, JOB, said.append)
    assert remote.sent == [MessageType.CANCEL]  # one request: the coordinator decides
    assert ("cancelled" in said[0]) is cancels and ("goes on" in said[0]) is not cancels


def test_the_row_is_followed_where_it_is_known(monkeypatch, tmp_path):
    config = tmp_path / "client.toml"
    config.write_text('coordinator = "build-1"\n')
    monkeypatch.setattr(setup_follow, "client_config_path", lambda: config)
    target = object()
    monkeypatch.setattr(setup_follow.setup, "remote_for", lambda name: target)
    asked = []

    def call(remote, msg):
        asked.append(remote.target)
        return Message(MessageType.ERROR, "r", {"code": "not_found", "message": "no such job"})
    monkeypatch.setattr(setup_follow.Remote, "call", call)
    assert setup_follow.coordinator_for("other-1", JOB) is target  # a node of another cluster
    assert asked == ["build-1"]


def test_an_upgrade_that_did_not_pass_stops_setup_with_its_log(monkeypatch):
    monkeypatch.setattr(setup_follow.setup_queued, "run", lambda target, say, follow: setup_follow.setup_queued.Queued(JOB, []))
    monkeypatch.setattr(setup_follow, "coordinator_for", lambda target, job_id: Coordinator(
        [{"state": "finished", "outcome": "failed"}]))
    monkeypatch.setattr(setup_follow.time, "sleep", lambda s: None)
    with pytest.raises(setup.SetupError, match=f"mulebox logs {JOB}"):
        setup_follow.upgrade_in_line("build-1", lambda line: None)


def test_a_cancelled_upgrade_says_nothing_was_installed(monkeypatch):
    monkeypatch.setattr(setup_follow.setup_queued, "run", lambda target, say, follow: setup_follow.setup_queued.Queued(JOB, []))
    monkeypatch.setattr(setup_follow, "coordinator_for", lambda target, job_id: Coordinator(
        [{"state": "finished", "outcome": "cancelled"}]))
    with pytest.raises(setup.SetupError, match="nothing was installed"):
        setup_follow.upgrade_in_line("build-1", lambda line: None)


def test_the_step_under_way_is_said_in_words():
    body = {"state": "running", "steps": [{"stage": "install", "finished_at": 5.0},
                                          {"stage": "restart", "finished_at": None}]}
    assert setup_follow.describe(body) == f"installing: {setup_follow.STEP_WORDS['restart']}"
    assert setup_follow.describe({"state": "running", "steps": []}).startswith("installing; ")


def test_prepare_and_send_go_onto_the_row_and_an_older_coordinator_is_no_matter():
    queued = setup_follow.setup_queued.Queued(JOB, [{"stage": "prepare"}])
    sent = []

    class Old:
        def call(self, msg):
            sent.append(msg.body)
            raise setup_follow.refusal({"code": "bad_request", "message": "unknown action"})
    setup_follow.report_sent(Old(), queued)  # says nothing, stops nothing
    assert sent[0]["action"] == "step" and sent[0]["steps"] == [{"stage": "prepare"}]


def test_the_usual_time_is_said_once_with_how_many_it_comes_from():
    assert setup_follow.usual_text({"runs": 3, "job_s": 92.0}) == \
        "usually about 1m 32s here, from 3 upgrades"
    assert setup_follow.usual_text({"runs": 1, "job_s": 30.0}).endswith("from 1 upgrade")
    assert setup_follow.usual_text(None).startswith("no usual time yet")
