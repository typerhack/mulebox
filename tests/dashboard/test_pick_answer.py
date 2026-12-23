"""On a job, where it goes and why, and the owner's answer to a pick (dashboard/pick_answer.py)."""

import pytest

from mulebox.client.remote import CoordinatorError
from mulebox.common import view_marks
from mulebox.coordinator import job_places, picks

from .conftest import NOW, FakeCanceller
from .test_controls import ask

PICK = {"node": "office-1", "only": False, "state": "waiting", "why": "needs Safari 18",
        "by": {"agent": "Claude Code"}, "origin": "owner", "at": NOW - 5.25}


def _row(data, job_id):
    return next(row for row in data.queue_jobs(NOW) if row["job_id"] == job_id)


def test_a_row_and_a_page_say_the_pick_and_why_the_node_took_it(data, store, run_job):
    job_id, _ = run_job()
    plain = _row(data, job_id)
    assert "pick" not in plain and "placed" not in plain
    with store.write() as conn:
        picks.write(conn, job_id, PICK)
        job_places.write(conn, job_id, "the first in the order of nodes")
    for shown in (_row(data, job_id), data.job(job_id, NOW)):
        assert shown["pick"]["why"] == "needs Safari 18" and shown["pick"]["at"] == PICK["at"]
        assert shown["placed"] == {"node": shown["worker"], "why": "the first in the order of nodes"}


def test_an_answered_pick_redraws_the_page():
    before, after = {"job_id": "job-1", "pick": PICK}, {"job_id": "job-1", "pick": {**PICK, "state": "in_force"}}
    assert view_marks.fingerprint([before]) != view_marks.fingerprint([after])
    assert view_marks.fingerprint([before]) == view_marks.fingerprint([{**before, "pick": dict(PICK)}])


def test_an_answer_goes_to_the_coordinator_with_the_pick_it_is_for(lan):
    status, body, asked = ask(lan, "/api/jobs/job-1/node", {"answer": "approve", "at": NOW - 5.25})
    assert status == 200 and body == {"job_id": "job-1", "pick": {"state": "in_force"}}
    kind, sent = asked[0]
    assert kind == "node_pick" and (sent["action"], sent["at"]) == ("approve", NOW - 5.25)
    assert sent["by"]["person"] == "the dashboard" and "agent" not in sent["by"]


@pytest.mark.parametrize("said", [{}, {"answer": "order", "at": 1}, {"answer": "approve"},
                                  {"answer": "approve", "at": "now"}, []])
def test_anything_else_is_refused_here(lan, said):
    status, _, asked = ask(lan, "/api/jobs/job-1/node", said)
    assert status == 400 and asked == []


@pytest.mark.parametrize("code", ["conflict", "no_worker"])
def test_a_refusal_is_the_coordinators_words(lan, code):
    fake = FakeCanceller(CoordinatorError("another node was picked since", code))
    status, text, _ = ask(lan, "/api/jobs/job-1/node", {"answer": "decline", "at": 1.0}, fake=fake)
    assert status == 409 and "another node" in text


def test_another_page_answers_nothing(lan):
    status, _, asked = ask(lan, "/api/jobs/job-1/node", {"answer": "approve", "at": 1.0},
                           headers={"Origin": "http://evil.example"})
    assert status == 403 and asked == []
