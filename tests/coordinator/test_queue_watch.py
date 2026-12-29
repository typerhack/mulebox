"""What a desktop's bar hears from the coordinator: `queue` with `bar`, and `queue_watch` (M31.2)."""

import io
import json

import pytest

from mulebox.common import off_mark
from mulebox.common.protocol import MessageType, encode
from mulebox.coordinator import api, bar, principal, rpc, steer_rules
from mulebox.coordinator.errors import BadRequest
from mulebox.coordinator.queue_watch import queue_watch

from .helpers import claimed, queued, request

LAPTOP = principal.lan_device("alice-laptop", "SHA256:home")
DESKTOP = principal.lan_device("alice-desktop", "SHA256:desk")
AWAY = principal.device("alice-laptop", frozenset({"example-app"}), 20, key="SHA256:away")


@pytest.fixture(autouse=True)
def no_gateway(monkeypatch):
    monkeypatch.setattr(bar, "away_until", lambda caller: {"away_until": 2000.0})


def ask(store, staging, caller=principal.OWNER, now=1000.0, **body):
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(request("queue", bar=True, **body))), out,
                io.StringIO(), clock=lambda: now, caller=caller, dashboard={"url": "http://x"})
    reply = json.loads(out.getvalue().splitlines()[0])
    assert reply["type"] == "queue_ok", reply
    return reply["body"]


def send(store, staging, caller, **extra):
    from mulebox.coordinator import uploads

    from .helpers import snapshot, submit_body
    msg = principal.stamp(caller, request("submit", **submit_body(**extra)))
    job_id = api.handle(store, staging, msg, 1000.0, caller=caller).body["job_id"]
    data, digest = snapshot()
    uploads.accept_upload(store, staging, job_id, digest, io.BytesIO(data), 1000.0)
    return job_id


def mine(body):
    return {job["job_id"]: job["mine"] for job in body["jobs"]}


def test_mine_comes_from_the_key_not_from_what_a_job_says(store, staging):
    own = send(store, staging, LAPTOP)
    theirs = send(store, staging, DESKTOP)
    owners = queued(store, staging, client="alice-laptop")  # the owner's login, the same name
    said = mine(ask(store, staging, LAPTOP, client="alice-desktop"))
    assert said == {own: True, theirs: False, owners: False}


def test_the_same_dev_machine_from_away_still_knows_its_job(store, staging):
    own = send(store, staging, LAPTOP)
    send(store, staging, DESKTOP)
    assert [job for job, is_mine in mine(ask(store, staging, AWAY)).items() if is_mine] == [own]


def test_over_the_owners_login_the_name_it_says_is_compared(store, staging):
    own = queued(store, staging, client="alice-laptop")
    other = queued(store, staging, client="alice-desktop")
    assert mine(ask(store, staging, client="alice-laptop")) == {own: True, other: False}
    assert mine(ask(store, staging)) == {own: False, other: False}


def test_my_last_results_come_even_after_many_of_others(store, staging):
    own = queued(store, staging, client="alice-laptop")
    api.handle(store, staging, request("cancel", job_id=own), 1001.0)
    for _ in range(25):
        job = queued(store, staging, client="alice-desktop")
        api.handle(store, staging, request("cancel", job_id=job), 1002.0)
    assert mine(ask(store, staging, client="alice-laptop")) == {own: True}


def test_whose_a_job_is_is_found_without_reading_every_mark(store, staging):
    send(store, staging, LAPTOP)
    asked = []
    with store.read() as conn:
        conn.set_trace_callback(asked.append)
        bar.body(conn, 1000.0, caller=LAPTOP, client=None, cluster_slots=1, dashboard=None)
        conn.set_trace_callback(None)
        marks = [sql for sql in asked if "job_marks" in sql and sql.startswith("SELECT")]
        plans = [row["detail"] for sql in marks for row in conn.execute(f"EXPLAIN QUERY PLAN {sql}")]
    assert any("sender = " in sql for sql in marks)
    assert not [step for step in plans if "SCAN job_marks" in step]


def test_the_bar_has_nodes_pauses_asks_and_the_feature(store, staging):
    claimed(store, staging, worker="build-1", cluster_slots=2)
    with store.write() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES ('pause:example-api', '5000')")
        conn.execute("UPDATE workers SET slots = 2")
    body = ask(store, staging, away=True)
    assert body["features"] == ["queue-watch"]
    assert body["bar"]["workers"] == [{"worker": "build-1", "online": True, "slots": 2,
                                       "draining": False, "busy": 1}]
    assert body["bar"]["projects_paused"][0]["project"] == "example-api"
    assert body["bar"]["away_until"] == 2000.0
    assert "usual_s" in body["jobs"][0]
    assert "away_until" not in ask(store, staging)["bar"]


def test_from_away_only_its_own_projects_are_told(store, staging):
    claimed(store, staging, worker="build-1", project="secret-app")
    seen = send(store, staging, LAPTOP)
    with store.write() as conn:
        for name in ("secret-app", "example-app"):
            conn.execute("INSERT INTO meta (key, value) VALUES (?, '5000')", (f"pause:{name}",))
    body = ask(store, staging, AWAY)
    assert list(mine(body)) == [seen]
    assert "secret-app" not in json.dumps(body)
    assert [p["project"] for p in body["bar"]["projects_paused"]] == ["example-app"]
    assert "busy" not in body["bar"]["workers"][0]  # it would count the others' jobs
    assert body["bar"]["projects"] == ["example-app"] and "dashboard" not in body


@pytest.mark.parametrize("caller", [principal.worker("build-2"),
                                    principal.far_worker("build-3", frozenset({"example-app"}))])
def test_no_node_may_hold_the_stream(store, caller):
    with pytest.raises(BadRequest, match="may not"):
        principal.check(store, caller, request("queue_watch"))
    principal.check(store, LAPTOP, request("queue_watch"))
    principal.check(store, AWAY, request("queue_watch"))


def stream(store, steps, max_s=60.0, caller=principal.OWNER):
    """The stream's lines, `steps[n]` run in the n-th second."""
    now, out, at = [1000.0], io.BytesIO(), []

    class Out(io.BytesIO):
        def write(self, data):
            at.append(now[0] - 1000.0)
            return out.write(data)

    def sleep(seconds):
        now[0] += seconds
        if step := steps.get(int(now[0] - 1000)):
            step(now[0])
    assert queue_watch(store, request("queue_watch", client="alice-laptop"), io.BytesIO(), Out(),
                       caller=caller, clock=lambda: now[0], sleep=sleep, max_s=max_s) == 0
    return at, [json.loads(line)["body"] for line in out.getvalue().splitlines()]


def test_the_stream_tells_a_change_soon_and_otherwise_stays_quiet(store, staging):
    at, bodies = stream(store, {7: lambda now: queued(store, staging, now=now)}, max_s=29)
    assert at[0] == 0 and len(at) == 2 and 7 <= at[1] <= 12
    assert not bodies[0]["jobs"] and len(bodies[1]["jobs"]) == 1


def test_a_job_that_came_and_ended_between_two_looks_is_told_soon(store, staging):
    def quick(now):
        job_id = queued(store, staging, now=now, client="alice-laptop")
        api.handle(store, staging, request("cancel", job_id=job_id), now)
    at, bodies = stream(store, {7: quick}, max_s=29)
    assert len(at) == 2 and 7 <= at[1] <= 12
    assert [job["state"] for job in bodies[1]["jobs"]] == ["finished"]


def test_the_stream_speaks_every_half_minute_and_ends_by_itself(store):
    at, _ = stream(store, {}, max_s=70)
    assert at == [0, 30, 60]


def test_a_node_gone_silent_is_told(store, staging):
    claimed(store, staging, worker="build-1")
    at, bodies = stream(store, {}, max_s=600)
    gone = next(i for i, body in enumerate(bodies) if not body["bar"]["workers"][0]["online"])
    assert bodies[0]["bar"]["workers"][0]["online"] and at[gone] < 600


def test_a_pause_is_a_change(store, staging):
    msg = request("project_pause", action="pause", projects=["example-app"], minutes=5)
    _, bodies = stream(store, {3: lambda now: api.handle(store, staging, msg, now)}, max_s=20)
    assert [p["project"] for p in bodies[-1]["bar"]["projects_paused"]] == ["example-app"]


def test_a_running_job_says_its_count_and_who_may_cancel_it(store, staging):
    own = send(store, staging, LAPTOP)
    claimed(store, staging, worker="build-1")

    def of(caller):
        return next(j for j in ask(store, staging, caller)["jobs"] if j["state"] in ("starting", "running"))
    assert of(LAPTOP)["count"] is None and of(LAPTOP)["job_id"] == own
    counter = {"runner": "playwright", "done": 212, "total": 480}
    report = {"progress": {"runner": "playwright", "seen": {}, "counter": counter}}
    with store.write() as conn:
        conn.execute("UPDATE jobs SET activity = ? WHERE job_id = ?", (json.dumps(report), own))
    assert of(LAPTOP)["count"] == {"source": "counter", **counter}
    may = {str(who): of(who)["may_cancel"] for who in (principal.OWNER, LAPTOP, DESKTOP)}
    assert may == {str(principal.OWNER): True, str(LAPTOP): True, str(DESKTOP): False}
    with store.read() as conn:
        job = {"job_id": own, "kind": "job", "state": "running", "client": "alice-laptop"}
        assert not steer_rules.may_cancel(conn, principal.worker("build-1"), job)
        assert steer_rules.may_cancel(conn, principal.OWNER, job)
        for kind in ("upgrade", "runner"):  # a GitHub run in a slot only GitHub stops
            assert not steer_rules.may_cancel(conn, principal.OWNER, {**job, "kind": kind})


def test_the_stream_through_the_relay_tells_only_its_own_projects(store, staging):
    claimed(store, staging, worker="build-1", project="secret-app")
    seen = send(store, staging, LAPTOP)
    _, said = stream(store, {}, max_s=3.0, caller=AWAY)
    assert said and "secret-app" not in json.dumps(said) and seen in json.dumps(said)


def test_mulebox_off_and_on_are_told_within_two_seconds_and_no_device_away_hears_who(store, staging, tmp_path,
                                                                                      monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    mark = {"since": 990.0, "by": {"person": "alice"}, "why": "moving house", "node": "build-1", "was": {}}
    claimed(store, staging, worker="build-1")
    api.handle(store, staging, request("machine", worker="build-1", action="drain", off=True, by=mark["by"]), 999.0)
    steps = {3: lambda now: off_mark.write({**mark, "state": "off"}), 12: lambda now: off_mark.remove()}
    at, bodies = stream(store, steps, max_s=25)
    said = [body.get("off") for body in bodies]
    back = next(i for i, off in enumerate(said) if i and off is None)
    assert at[1] <= 5 and 12 <= at[back] <= 14 and said[0] is None
    assert said[1] == {"state": "off", **{k: mark[k] for k in ("since", "by", "why", "node")}}
    assert bodies[0]["bar"]["workers"][0]["off"] is True
    off_mark.write({**mark, "state": "off"})
    api.handle(store, staging, request("project_pause", action="pause", projects=["example-app"], by=mark["by"],
                                       why="moving house"), 999.0)
    away = ask(store, staging, AWAY)
    assert [p["note"] for p in away["bar"]["projects_paused"]] == [None] and "moving house" not in json.dumps(away)
    assert "moving house" in json.dumps(ask(store, staging, LAPTOP)["bar"]["projects_paused"])
    assert away["off"] == {"state": "off", "since": 990.0, "node": "build-1"} and "alice" not in json.dumps(away["off"])
    assert away["bar"]["workers"][0]["off"] is True and "drain_note" not in away["bar"]["workers"][0]
