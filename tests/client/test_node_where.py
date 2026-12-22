"""`--on`, `--prefer` and `--why`, and how a picked node is said."""

from argparse import Namespace

import pytest

from mulebox.client import node_where, send_job
from mulebox.client.remote import CoordinatorError
from mulebox.common.protocol import Message, MessageType


BODY = {"project": "example-app", "job": "check", "argv": ["true"], "idempotency_key": "k",
        "fingerprint": "f", "base_commit": "c", "client": "alice-laptop"}


def test_nothing_is_sent_when_no_node_is_picked():
    assert node_where.fields(Namespace(on=None, prefer=None, why="x")) == {}
    assert node_where.fields(Namespace()) == {}


def test_who_asks_and_why_go_with_a_pick(monkeypatch):
    monkeypatch.setattr(node_where.actor, "who", lambda: {"agent": "Codex"})
    assert node_where.fields(Namespace(on=None, prefer="office-1", why=" Safari ")) == {
        "prefer": "office-1", "by": {"agent": "Codex"}, "why": "Safari"}


@pytest.mark.parametrize("state, end", [
    ("in_force", ""), ("waiting", "; your user has to agree, and until then it goes by the order of nodes"),
    ("declined", "; declined, so it goes by the order of nodes")])
def test_a_pick_in_words(state, end):
    pick = {"node": "office-1", "only": False, "why": "Safari 18", "by": {"agent": "Codex"}, "state": state}
    assert node_where.text({"pick": pick}) == f"node: office-1 first, chosen by Codex: Safari 18{end}"
    assert node_where.text({}) is None


@pytest.mark.parametrize("mark", node_where.MARKS)
def test_a_node_too_old_for_a_pick_gets_the_job_cancelled(mark):
    sent = []

    class Old:
        def call(self, msg):
            sent.append(msg.type)
            return Message(MessageType.SUBMIT_OK, "r", {"job_id": "job-1", "state": "uploading"})
    with pytest.raises(CoordinatorError, match=f"--{mark}"):
        send_job.submit(Old(), {**BODY, mark: "office-1"})
    assert sent[-1] is MessageType.CANCEL
