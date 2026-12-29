"""`machine` requests: a drained worker claims nothing, a removed one is forgotten."""

import pytest

from mulebox.common import off_mark
from mulebox.coordinator import api, principal, queue, workers
from mulebox.coordinator.errors import BadRequest, Conflict, NotFound

from .helpers import claimed, queued, request, submit_body


def act(store, staging, name, action, now=1.0, **more):
    reply = api.handle(store, staging, request("machine", worker=name, action=action, **more), now)
    if reply.type == "error":
        raise {"conflict": Conflict, "not_found": NotFound}.get(reply.body["code"], RuntimeError)(
            reply.body["message"])
    return reply.body


def test_drained_worker_claims_nothing_until_resumed(store, staging):
    queued(store, staging)
    queue.claim(store, "wrk-a", [], 0, 5, now=1.0)  # registers, no slot free
    assert act(store, staging, "wrk-a", "drain")["running"] == []
    assert queue.claim(store, "wrk-a", [], 2, 5, now=2.0) is None
    assert queue.claim(store, "wrk-b", [], 2, 5, now=2.0) is not None  # others still claim
    queued(store, staging)
    act(store, staging, "wrk-a", "resume")
    assert queue.claim(store, "wrk-a", [], 2, 5, now=3.0) is not None


def test_drain_lists_what_still_runs(store, staging):
    queued(store, staging)
    job = queue.claim(store, "wrk-a", [], 1, 5, now=1.0)
    assert act(store, staging, "wrk-a", "drain")["running"] == [job["job_id"]]


def test_remove_is_refused_while_online_or_busy(store, staging):
    queued(store, staging)
    queue.claim(store, "wrk-a", [], 1, 5, now=1.0)
    with pytest.raises(Conflict, match="online"):
        act(store, staging, "wrk-a", "remove", now=2.0)
    with pytest.raises(Conflict, match="still has 1 job"):
        act(store, staging, "wrk-a", "remove", now=1.0 + workers.OFFLINE_AFTER_S + 1)


def test_remove_forgets_a_stopped_worker(store, staging):
    queue.claim(store, "wrk-a", [], 1, 5, now=1.0)
    act(store, staging, "wrk-a", "remove", now=100.0)
    with store.read() as conn:
        assert workers.get(conn, "wrk-a") is None
    with pytest.raises(NotFound):
        act(store, staging, "wrk-a", "drain", now=100.0)


def test_unknown_action_is_refused(store, staging):
    queue.claim(store, "wrk-a", [], 1, 5, now=1.0)
    with pytest.raises(RuntimeError, match="action"):
        act(store, staging, "wrk-a", "explode")


# --- `mulebox off`: the queue's own machine, or one node (coordinator/off.py) -------------------------

@pytest.fixture
def off(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    def write(state=off_mark.OFF):
        off_mark.write({"v": 1, "state": state, "since": 1000.0, "by": {"person": "alice"},
                        "why": "moving house", "was": {}})
    return write


@pytest.mark.parametrize("state", [off_mark.TURNING_OFF, off_mark.OFF, off_mark.TURNING_ON])
def test_a_queue_that_is_off_takes_nothing_new_and_still_answers(store, staging, off, state):
    job = queued(store, staging)
    off(state)
    for kind, body in (("submit", submit_body()), ("hold", {"action": "make", "worker": "wrk-a"}),
                       ("upgrade", {"action": "queue", "worker": "wrk-a", "version": "9.9.9"})):
        reply = api.handle(store, staging, request(kind, **body), 1.0)
        assert reply.body["error_code"] == "node.off" and "moving house" in reply.body["message"]
    assert queue.claim(store, "wrk-a", [], 2, 5, now=1.0) is None
    assert api.handle(store, staging, request("status", job_id=job), 1.0).type != "error"
    said = api.handle(store, staging, request("queue"), 1.0).body
    assert said["off"]["state"] == state and "mulebox on" in said["jobs"][0]["waiting_for"]
    assert api.handle(store, staging, request("cancel", job_id=job), 1.0).type != "error"
    off_mark.remove()
    assert "off" not in api.handle(store, staging, request("queue"), 1.0).body
    queued(store, staging)
    assert queue.claim(store, "wrk-a", [], 2, 5, now=1.0) is not None


def test_a_result_from_another_node_is_kept_while_the_queue_is_off(store, staging, off):
    job = claimed(store, staging)
    off()
    done = request("result", job_id=job["job_id"], attempt_id=job["attempt_id"], outcome="passed",
                   exit_code=0, duration_s=1.0)
    assert api.handle(store, staging, done, 1001.0).type != "error"


def test_a_node_pauses_itself_by_off_alone_and_never_lifts_its_owners_pause(store, staging):
    me = principal.worker("wrk-a")

    def send(action, caller=me, **more):
        msg = request("machine", worker="wrk-a", action=action, **more)
        principal.check(store, caller, msg)
        return api.handle(store, staging, msg, 1.0, caller=caller).body
    queue.claim(store, "wrk-a", [], 0, 5, now=1.0)
    for action, more in (("drain", {}), ("resume", {}), ("remove", {"off": True})):
        with pytest.raises(BadRequest):
            send(action, **more)
    with pytest.raises(BadRequest):
        send("drain", principal.worker("wrk-b"), off=True)
    assert send("drain", off=True, by={"person": "alice"}, why="mulebox off")["already"] is False
    assert send("drain", off=True)["already"] is False  # its own, again
    assert send("resume", off=True)["already"] is False
    assert queue.claim(store, "wrk-a", [], 0, 5, now=1.0) is None
    act(store, staging, "wrk-a", "drain")
    assert send("drain", off=True)["already"] is True and send("resume", off=True)["already"] is True
    queued(store, staging)
    assert queue.claim(store, "wrk-a", [], 2, 5, now=1.0) is None  # still the owner's pause


def test_an_owners_pause_during_offs_takes_it_over(store, staging):
    queue.claim(store, "wrk-a", [], 0, 5, now=1.0)
    act(store, staging, "wrk-a", "drain", off=True, why="mulebox off")
    act(store, staging, "wrk-a", "drain")  # said by no one, as an older dev machine does
    assert act(store, staging, "wrk-a", "resume", off=True)["already"] is True
    queued(store, staging)
    assert queue.claim(store, "wrk-a", [], 2, 5, now=1.0) is None


RUN = {"repository": "alice/example-app", "job": "test", "run_attempt": "1", "runner": "app-1"}


def test_a_run_a_runner_took_ends_on_the_node_that_turns_off_and_no_new_one_is_taken(store, staging, off):
    def ask(kind, **body):
        return api.handle(store, staging, request(kind, **body), 1000.0, cluster_slots=2).body
    queue.claim(store, "wrk-a", [], 2, 5, now=1000.0)
    ahead = queued(store, staging)  # a job in line before the run, which nothing here will start
    off_mark.write({"state": off_mark.TURNING_OFF, "since": 1000.0, "node": "wrk-a"})
    took = ask("reserve", worker="wrk-a", run_id="1", **RUN)
    assert ask("acquire", job_id=took["job_id"])["state"] == "running"
    assert queue.claim(store, "wrk-a", [], 2, 5, now=1000.0) is None
    assert ask("reserve", worker="wrk-b", run_id="2", **RUN)["error_code"] == "node.off"
    off()  # off now, no longer waiting
    assert ask("reserve", worker="wrk-a", run_id="3", **RUN)["error_code"] == "node.off"
    assert ask("status", job_id=ahead)["state"] == "queued"


def test_a_run_ends_on_a_node_that_turns_off_alone_but_waits_through_its_owners_pause(store, staging):
    def ask(kind, **body):
        return api.handle(store, staging, request(kind, **body), 1000.0, cluster_slots=2).body
    queue.claim(store, "wrk-a", [], 2, 5, now=1000.0)
    act(store, staging, "wrk-a", "drain")
    job = ask("reserve", worker="wrk-a", run_id="1", **RUN)["job_id"]
    assert ask("acquire", job_id=job)["state"] == "queued"
    act(store, staging, "wrk-a", "resume")
    act(store, staging, "wrk-a", "drain", off=True)
    assert ask("acquire", job_id=job)["state"] == "running"
