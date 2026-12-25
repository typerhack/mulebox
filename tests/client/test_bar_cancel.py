"""A job cancelled from the bar's menu (`mulebox cancel <job> --bar`): what came of it is said."""

import io

import pytest

from mulebox.client.bar import cancel
from mulebox.client.bar.keep import Keep
from mulebox.client.remote import CoordinatorError
from mulebox.common.config import ClientConfig
from mulebox.common.protocol import Message, MessageType

from .bar_cases import NOW, facts


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = ClientConfig(coordinator="build-1")
    monkeypatch.setattr(cancel.node_here, "steering_config", lambda: config)
    Keep("build-1").write_last(facts(), 0, NOW)


def click(reply, job_id="j-7", kept=True, code=0):
    asked = []

    class Node:
        def __init__(self, config):
            assert config.coordinator == "build-1"

        def call(self, msg):
            asked.append((msg.type, msg.body["job_id"]))
            if isinstance(reply, Exception):
                raise reply
            return Message(MessageType.STATUS_OK, "r-1", {"job_id": job_id, **reply})

    out = io.StringIO()
    assert cancel.run(job_id, out, connect=Node, clock=lambda: NOW) == code
    assert asked == [(MessageType.CANCEL, job_id)]
    said = Keep("build-1").answer()
    if not kept:
        assert not said
        return out.getvalue()
    assert said["text"] in out.getvalue() and said["at"] == NOW
    return said["text"]


@pytest.mark.parametrize(("reply", "said"), [
    ({"state": "running", "was": "running", "kind": "job", "cancel_requested": True},
     "Asked to stop check on main"),
    ({"state": "finished", "was": "queued", "kind": "job"}, "Cancelled check on main"),
    ({"state": "finished", "was": "finished"}, "check on main had already ended"),
    ({"state": "running", "was": "running", "kind": "runner", "cancel_requested": True},
     "Could not stop check on main: a GitHub run is cancelled on GitHub"),
    ({"state": "running", "was": "running", "kind": "job", "cancel_requested": False},
     "Could not stop check on main: the node did not take it"),
    ({"state": "running"}, "Asked to stop check on main"),  # a coordinator that sends no `was`
    ({"state": "finished", "outcome": "cancelled"}, "check on main has ended"),
])
def test_only_what_the_reply_proves_is_said(reply, said):
    assert click(reply) == said


def test_a_job_the_menu_no_longer_has_is_named_by_its_id():
    assert click({"state": "finished", "was": "queued"}, "j-99") == "Cancelled job j-99"


REFUSED = CoordinatorError("alice may not cancel job j-7: it is the user's call", error_code="job.not_yours")


def test_why_not_is_said():
    assert click(REFUSED) == "Did not cancel check on main: it was not sent from this machine"
    assert click(OSError("no route")) == "Did not cancel check on main: no route"


def test_a_refusal_that_cannot_be_kept_fails_so_the_tray_says_it(monkeypatch):
    def full(*args):
        raise OSError("no space left")
    monkeypatch.setattr("mulebox.client.bar.keep.private_file.write", full)
    assert "it was not sent from this machine" in click(REFUSED, kept=False, code=1)
    runs = {"state": "running", "was": "running", "kind": "runner"}
    assert "Could not stop" in click(runs, kept=False, code=1)
    asked = {"state": "running", "was": "running", "kind": "job"}
    assert "Asked to stop" in click(asked, kept=False)  # that one worked
