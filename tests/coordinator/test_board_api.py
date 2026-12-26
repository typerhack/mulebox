"""`board` (M27.22): what a dev machine's own dashboard page shows from away, of its projects alone."""

import io
import json

import pytest

from mulebox.common.protocol import Message, MessageType, encode
from mulebox.coordinator import api, needs, principal, remote_views, reservations, rpc
from mulebox.coordinator.board_watch import MAX_S, board_watch
from mulebox.coordinator.errors import BadRequest

from .helpers import claimed, queued, request

AWAY = principal.device("alice-laptop", frozenset({"example-app"}), 5)
NOW = 1000.0


def ask(store, staging, caller=AWAY, now=NOW, **body):
    msg = request("board", **body)
    principal.check(store, caller, msg)
    return remote_views.shape(caller, api.handle(store, staging, msg, now, caller=caller))


def live(store, staging, caller=AWAY, steps=(), now=NOW):
    """The bodies a page is sent until its stream ends by itself; `steps[i]` runs in second i."""
    at, out = [now], io.BytesIO()

    def sleep(seconds):
        second = int(at[0] - now)
        if second < len(steps) and steps[second]:
            steps[second]()
        at[0] += seconds if second < len(steps) else MAX_S
    code = rpc.run_rpc(store, staging, io.BytesIO(encode(request("board", action="live"))), out,
                       io.StringIO(), clock=lambda: at[0], sleep=sleep, caller=caller)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert code == 0 and {reply["type"] for reply in replies} == {"board_ok"}, replies
    return [reply["body"] for reply in replies]


def finish(store, staging, job, now=NOW + 5):
    api.handle(store, staging, request("job_update", job_id=job["job_id"], state="running",
                                       attempt_id=job["attempt_id"]), now)
    api.handle(store, staging, request("result", job_id=job["job_id"], attempt_id=job["attempt_id"],
                                       outcome="passed", exit_code=0, duration_s=5.0), now)


def test_live_gives_the_queue_and_the_machines_of_its_projects_only(store, staging):
    theirs = claimed(store, staging, project="secret-app", branch="secret-branch")
    mine = queued(store, staging)
    body = live(store, staging)[0]
    assert [job["job_id"] for job in body["queue"]["queued"]] == [mine]
    assert body["queue"]["running"] == []
    [node] = body["machines"]["machines"]
    assert node["name"] == "wrk-a" and node["jobs"] == [] and node["free_slots"] == node["slots"] - 1
    assert theirs["job_id"] not in json.dumps(node) and "secret" not in json.dumps(body)


def test_only_what_changed_is_sent_and_the_readings_every_five_seconds(store, staging):
    claimed(store, staging)
    first, *later = live(store, staging, steps=[None, lambda: queued(store, staging), *[None] * 5])
    assert set(first) == {"action", "now", "queue", "machines", "loads"}
    assert [(set(body) - {"action", "now"}, body["now"] - NOW) for body in later] == [
        ({"queue"}, 2), ({"loads"}, 5)]
    assert len(later[0]["queue"]["queued"]) == 1


def test_pauses_of_other_projects_and_who_stopped_a_node_are_not_sent(store, staging):
    queued(store, staging)
    queued(store, staging, project="secret-app")
    who = {"by": {"client": "secret-machine"}, "why": "secret reason"}
    api.handle(store, staging, request("project_pause", action="pause", minutes=60,
                                       projects=["secret-app", "example-app"], **who), NOW)
    api.handle(store, staging, request("drain", seconds=600, **who), NOW)
    paused = live(store, staging)[0]["queue"]["pauses"]
    assert {(p["kind"], p["target"]) for p in paused if p["kind"] == "project"} == {
        ("project", "example-app")}
    [node] = [p for p in paused if p["kind"] == "node"]
    assert node["why"] is None and node["who"] is None and node["by"] == {}
    assert "secret-app" not in json.dumps(paused)


def test_a_job_of_its_projects_and_no_other(store, staging):
    mine, theirs = queued(store, staging), queued(store, staging, project="secret-app")
    job = ask(store, staging, action="job", job_id=mine).body["job"]
    assert job["job_id"] == mine and "log_size" in job and "env" not in job
    with pytest.raises(BadRequest) as refused:
        ask(store, staging, action="job", job_id=theirs)
    assert refused.value.error_code == "remote.project_not_allowed"


@pytest.mark.parametrize("type_", ["board", "history"])
def test_history_counts_and_pages_only_its_projects(store, staging, type_):
    finish(store, staging, claimed(store, staging, client="alice-laptop"))
    for _ in range(3):
        finish(store, staging, claimed(store, staging, project="secret-app", client="secret-pc"))
    extra = {"action": "history"} if type_ == "board" else {}
    msg = request(type_, limit=1, **extra)
    principal.check(store, AWAY, msg)
    body = remote_views.shape(AWAY, api.handle(store, staging, msg, NOW, caller=AWAY)).body
    found = body["history"] if type_ == "board" else body
    assert [job["project"] for job in found["jobs"]] == ["example-app"]
    assert found["counts"]["total"] == 1 and "secret" not in json.dumps(body)
    if type_ == "board":
        assert found["choices"]["project"] == ["example-app"]


def test_only_a_device_away_asks_it_and_only_its_actions(store, staging):
    with pytest.raises(BadRequest):
        ask(store, staging, caller=principal.lan_device("alice-laptop"), action="live")
    with pytest.raises(BadRequest) as refused:
        ask(store, staging, action="settings")
    assert refused.value.error_code == "remote.not_allowed"


def test_a_device_with_no_projects_sees_none(store, staging):
    claimed(store, staging)
    nobody = principal.device("alice-laptop", frozenset(), 5)
    body = live(store, staging, nobody)[0]
    assert body["queue"]["running"] == [] and body["machines"]["machines"][0]["jobs"] == []
    msg = ask(store, staging, caller=nobody, action="history")
    assert msg.type is MessageType.BOARD_OK and msg.body["history"]["jobs"] == []


def test_a_jobs_log_is_streamed_and_its_result_stays_untold(store, staging):
    """A page is nobody waiting: `watch` would renew the lease and count the result as told."""
    from mulebox.coordinator import reuse

    job = claimed(store, staging)
    word = {"job_id": job["job_id"], "attempt_id": job["attempt_id"]}
    api.handle(store, staging, request("job_update", state="running", **word), NOW)
    api.handle(store, staging, request("log_chunk", offset=0, data="one\n", **word), NOW)
    leases = {store.get_job(job["job_id"])["client_lease_until"]}
    at, out = [NOW], io.BytesIO()
    told = []

    def sleep(seconds):
        at[0] += seconds
        leases.add(store.get_job(job["job_id"])["client_lease_until"])
        if at[0] == NOW + 1:
            api.handle(store, staging, request("log_chunk", offset=4, data="two\n", **word), at[0])
            api.handle(store, staging, request("result", outcome="passed", exit_code=0,
                                               duration_s=1.0, **word), at[0])
    real, reuse.told = reuse.told, lambda *a: told.append(a)
    try:
        rpc.run_rpc(store, staging, io.BytesIO(encode(request(
            "board", action="log", job_id=job["job_id"], offset=0))), out, io.StringIO(),
            clock=lambda: at[0], sleep=sleep, caller=AWAY)
    finally:
        reuse.told = real
    said = [json.loads(line)["body"] for line in out.getvalue().splitlines()]
    assert "".join(body["chunk"]["data"] for body in said) == "one\ntwo\n"
    assert [body["ended"] for body in said][-1] is True and not told
    assert len(leases) == 1


def test_the_log_of_another_project_is_refused(store, staging):
    theirs = queued(store, staging, project="secret-app")
    out = io.BytesIO()
    assert rpc.run_rpc(store, staging, io.BytesIO(encode(request(
        "board", action="log", job_id=theirs, offset=0))), out, io.StringIO(), caller=AWAY) == 4
    assert json.loads(out.getvalue())["body"]["error_code"] == "remote.project_not_allowed"


def test_only_what_this_device_sent_may_be_cancelled(store, staging):
    me = principal.device("alice-laptop", frozenset({"example-app"}), 5, key="SHA256:me")
    msg = principal.stamp(me, request("submit", **{**_body(), "client": "x"}))
    mine = api.handle(store, staging, msg, NOW, caller=me).body["job_id"]
    other = queued(store, staging, client="alice-laptop")  # the owner's, under the same name
    rows = live(store, staging, me)[0]["queue"]["queued"]
    assert {row["job_id"]: row["may_cancel"] for row in rows} == {mine: True, other: False}
    assert ask(store, staging, me, action="job", job_id=other).body["job"]["may_cancel"] is False


def _body():
    from .helpers import submit_body
    return submit_body()


def test_why_a_job_waits_names_no_person_and_no_note_to_a_device():
    fleet = [{"worker": "build-1", "last_seen": NOW, "capabilities": [], "draining": 1, "slots": 2,
              "drain_note": {"why": "secret-app release", "by": {"name": "bob"}}}]
    paused = needs.waiting_for(fleet, [], NOW)
    assert "secret-app release" in paused
    held = "build-1 is held (the whole node) by bobs-laptop until 14:30 at most (job-1)"
    for said, wanted in ((paused, "every node for this job is paused by the owner"),
                         (held, "build-1 is held (the whole node) until 14:30 at most (job-1)"),
                         ("offline: by hand until later", "offline: by hand until later")):
        reply = Message(MessageType.STATUS_OK, "r-1", {"job_id": "job-1", "state": "queued", "waiting_for": said})
        assert remote_views.shape(AWAY, reply).body["waiting_for"] == wanted
        assert remote_views.shape(principal.OWNER, reply).body["waiting_for"] == said


def test_a_refusal_does_not_name_the_other_project(store, staging):
    job = queued(store, staging, NOW, project="secret-app")
    with pytest.raises(BadRequest) as refused:
        principal.check_job(store, AWAY, job)
    assert "secret-app" not in str(refused.value)
    assert refused.value.error_code == "remote.project_not_allowed"


def test_a_runs_last_step_that_comes_after_its_end_is_still_sent(store, staging, monkeypatch):
    job = claimed(store, staging, NOW)
    finish(store, staging, job)
    late = iter([True, True, False])
    monkeypatch.setattr(reservations, "takes_late_log", lambda job, now: next(late))
    out = io.BytesIO()
    msg = request(MessageType.BOARD, action="log", job_id=job["job_id"], offset=0)
    board_watch(store, staging, msg, io.BytesIO(), out, caller=AWAY, clock=lambda: NOW + 6,
                sleep=lambda s: None)
    ends = [json.loads(line)["body"]["ended"] for line in out.getvalue().splitlines()]
    assert ends[0] is False and ends[-1] is True
