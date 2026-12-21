"""`mulebox remote upgrade` (client/remote_upgrade.py, M27.20): asked only through the relay, a
code asked once when the node needs one, followed through a silent node, each ending said."""

import pytest

from mulebox.client import remote_upgrade
from mulebox.client.remote import CoordinatorError
from mulebox.common.protocol import Message, MessageType

JOB = "job-01M70000000000000000000000"


class Route:
    def __init__(self, relay):
        self.relay = relay


class Node:
    """Answers each request from a script of (type, body) or None for a node that is silent."""

    def __init__(self, answers, relay=True):
        self.answers = list(answers)
        self.sent = []
        self.route = Route(relay)

    def call(self, msg):
        self.sent.append(dict(msg.body))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if answer is None:
            raise OSError("connection refused")
        kind, body = answer
        return Message(kind, "r", body)


def error(code):
    return (MessageType.ERROR, {"code": "bad_request", "error_code": code, "message": code})


def row(**more):
    return (MessageType.STATUS_OK, {"job_id": JOB, "worker": "build-1", "version": "1.160.0",
                                    **more})


def test_it_is_asked_only_through_the_relay():
    with pytest.raises(remote_upgrade.UpgradeAway) as caught:
        remote_upgrade.ask(Node([row(state="queued")], relay=False), "1.160.0", "build-1",
                           "123456", None, print)
    assert caught.value.error_code == "upgrade.at_home"


def test_a_code_is_asked_once_when_the_node_needs_one():
    node = Node([error("remote.code_needed"), row(state="queued")])
    said = []
    made = remote_upgrade.ask(node, "1.160.0", "build-1", None, lambda: " 654321 ", said.append)
    assert made["job_id"] == JOB
    assert node.sent[0] == {"action": "release", "version": "1.160.0", "node": "build-1",
                            "code": ""}
    assert node.sent[1]["code"] == "654321"
    assert said == ["upgrading the node from away needs a code from your authenticator app"]


def test_a_given_code_that_is_refused_is_not_asked_again():
    node = Node([error("remote.code_wrong")])
    with pytest.raises(CoordinatorError, match="remote.code_wrong"):
        remote_upgrade.ask(node, "1.160.0", "build-1", "111111", lambda: "222222", print)
    assert len(node.sent) == 1


def test_an_older_gateway_is_said_as_one_to_upgrade_at_home():
    with pytest.raises(remote_upgrade.UpgradeAway) as caught:
        remote_upgrade.ask(Node([error("remote.not_allowed")]), "1.160.0", "build-1", "1",
                           None, print)
    assert caught.value.error_code == "upgrade.unsupported"


def test_the_node_is_named_or_the_clusters_one():
    one = Node([(MessageType.MACHINES_OK, {"version": "1", "workers": [{"worker": "build-1"}]})])
    assert remote_upgrade.node_named(one, None) == "build-1"
    assert remote_upgrade.node_named(one, "build-2") == "build-2"
    two = Node([(MessageType.MACHINES_OK, {"version": "1", "workers": [
        {"worker": "build-1"}, {"worker": "build-2"}]})])
    with pytest.raises(remote_upgrade.UpgradeAway, match="--node"):
        remote_upgrade.node_named(two, None)


def test_it_follows_through_the_restart_to_upgraded():
    fetching = row(state="queued", steps=[{"stage": "prepare", "finished_at": None}])
    node = Node([fetching, row(state="running", steps=[]), None, None,
                 row(state="finished", outcome="passed", steps=[])])
    said = []
    body = remote_upgrade.follow(node, JOB, said.append, sleep=lambda s: None,
                                 clock=lambda: 0.0)
    assert all(sent == {"action": "follow", "job_id": JOB} for sent in node.sent)
    assert said[0] == "the node fetches the signed release and checks it"
    assert "the node does not answer now; asking again" in said
    assert remote_upgrade.ended(body, said.append) == 0
    assert said[-1] == "upgraded build-1 to 1.160.0: its services passed their trial"


def test_silence_past_the_install_lease_is_unknown_not_failed():
    times = iter(range(0, 10_000, 1000))
    with pytest.raises(remote_upgrade.UpgradeAway) as caught:
        remote_upgrade.follow(Node([None]), JOB, print, sleep=lambda s: None,
                              clock=lambda: next(times))
    assert caught.value.error_code == "upgrade.no_answer"
    assert f"--follow {JOB}" in str(caught.value)


def test_each_ending_is_said_with_its_exit_code():
    said = []
    base = {"job_id": JOB, "worker": "build-1", "version": "1.160.0"}
    assert remote_upgrade.ended({**base, "outcome": "failed",
                                 "why": "[upgrade.check_failed] digest"}, said.append) == 4
    assert "stopped before installing" in said[-1]
    assert remote_upgrade.ended({**base, "outcome": "failed"}, said.append) == 1
    assert "puts the version before back" in said[-1]
    assert remote_upgrade.ended({**base, "outcome": "cancelled"}, said.append) == 1
