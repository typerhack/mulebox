"""Who may steer a job, and two lifts in a row per project before the user's code (M16.13)."""

import pytest

from mulebox.common.protocol import JobState
from mulebox.coordinator import api, code_check, gateway_admin, principal
from mulebox.coordinator import store as st

from .helpers import queued, request, snapshot, submit_body

ALICE = principal.lan_device("alice-laptop", "SHA256:" + "a" * 43)
BOB = principal.lan_device("bob-desktop", "SHA256:" + "b" * 43)
GATEWAY = gateway_admin.Gateway(["mulebox-gateway"], protected=True)


def act(store, staging, job_id, action, caller=ALICE, now=1000.0, **extra):
    msg = request("job_control", job_id=job_id, action=action, **extra)
    return api.handle(store, staging, msg, now, caller=caller).body


def mine(store, staging, now=1000.0, caller=ALICE, **extra):
    """A job sent through `caller`'s key, uploaded, so it waits in line."""
    import io

    from mulebox.coordinator import uploads

    body = submit_body(client=caller.name, **extra)
    job_id = api.handle(store, staging, request("submit", **body), now, caller=caller).body["job_id"]
    data, digest = snapshot()
    uploads.accept_upload(store, staging, job_id, digest, io.BytesIO(data), now)
    return job_id


def running(store, staging, now=1000.0, caller=ALICE, **extra):
    job_id = mine(store, staging, now, caller, **extra)
    reply = api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=["node", "docker"], free_slots=1), now,
        cluster_slots=10)
    assert reply.body["job_id"] == job_id, reply.body
    return job_id


def ran_plain(store, staging, now):
    """A job of example-app that ran to the end with no lift."""
    job_id = queued(store, staging, now)
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = ?, outcome = 'passed', started_at = ?, "
                     "finished_at = ? WHERE job_id = ?",
                     (JobState.FINISHED.value, now, now + 1, job_id))
    return job_id


@pytest.fixture
def gateway(monkeypatch):
    """The gateway's answers to `confirm`, one per call; the requests it got."""
    asked, answers = [], []

    def run(gw, ask):
        asked.append(ask)
        return 0, answers.pop(0)

    monkeypatch.setattr(gateway_admin, "locate", lambda: GATEWAY)
    monkeypatch.setattr(gateway_admin, "run", run)
    return asked, answers


def test_two_lifts_in_a_row_go_and_the_third_needs_a_code(store, staging, gateway):
    asked, answers = gateway
    a, b, c = (mine(store, staging, now=float(i)) for i in (1, 2, 3))
    assert act(store, staging, a, "boost")["boost"] is True
    assert act(store, staging, b, "first")["state"] == "queued"
    refused = act(store, staging, c, "up")
    assert refused["error_code"] == "boost.code_needed"
    assert "2 jobs of example-app in a row" in refused["message"]
    assert "mulebox project priority example-app +1" in refused["fix"]
    assert f"`mulebox up {c}` themselves at their terminal" in refused["fix"] and not asked
    answers.append({"ok": True, "confirmed": "x"})
    assert act(store, staging, c, "up", code=" 123456 ")["state"] == "queued"
    assert asked[0]["command"] == "confirm" and asked[0]["code"] == "123456"
    assert asked[0]["by"] == "lan-device alice-laptop" and c in asked[0]["what"]


def test_lifting_a_job_already_lifted_counts_nothing_new(store, staging, gateway):
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    assert act(store, staging, b, "first")["state"] == "queued"
    assert not act(store, staging, a, "normal").get("boost")  # giving one up is free


def test_a_job_that_ran_with_no_lift_starts_the_count_again(store, staging, gateway):
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost", now=10.0)
    act(store, staging, b, "boost", now=11.0)
    ran_plain(store, staging, now=12.0)
    c = mine(store, staging, now=20.0)
    assert "error_code" not in act(store, staging, c, "boost", now=30.0)


def test_another_projects_lifts_do_not_count(store, staging, gateway):
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    other = mine(store, staging, now=3.0, project="other-app")
    assert "error_code" not in act(store, staging, other, "boost")


def test_the_owner_is_not_held_to_the_count_but_its_lifts_count(store, staging, gateway):
    a, b, c = (mine(store, staging, now=float(i)) for i in (1, 2, 3))
    for job_id in (a, b, c):
        assert "error_code" not in act(store, staging, job_id, "boost", caller=principal.OWNER)
    d = mine(store, staging, now=4.0)
    assert act(store, staging, d, "boost")["error_code"] == "boost.code_needed"


def test_a_wrong_code_lifts_nothing(store, staging, gateway):
    _, answers = gateway
    a, b, c = (mine(store, staging, now=float(i)) for i in (1, 2, 3))
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    answers.append({"ok": False, "error": "remote.code_wrong", "message": "that code is wrong"})
    assert act(store, staging, c, "boost", code="000000")["error_code"] == "remote.code_wrong"
    with store.read() as conn:
        assert not st.require_job(conn, c)["boost"]


def test_a_gateway_without_confirm_is_said_too_old(store, staging, gateway):
    _, answers = gateway
    a, b, c = (mine(store, staging, now=float(i)) for i in (1, 2, 3))
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    answers.append({"ok": False, "error": "remote.request_invalid",
                    "message": 'unknown command "confirm"'})
    assert act(store, staging, c, "boost", code="123456")["error_code"] == "node.too_old"


def test_codes_are_not_taken_from_the_store_jobs_can_read(monkeypatch):
    monkeypatch.setattr(gateway_admin, "locate",
                        lambda: gateway_admin.Gateway(["mulebox-gateway"], protected=False))
    with pytest.raises(code_check.BadRequest) as found:
        code_check.confirm("123456", "boost of job j-1", "lan-device alice-laptop",
                           run=lambda gw, ask: pytest.fail("asked an unprotected gateway"))
    assert found.value.error_code == "remote.two_factor_unset"


def test_a_key_steers_only_the_jobs_it_sent(store, staging):
    theirs = mine(store, staging, caller=BOB)
    for action in ("pause", "first", "down", "normal"):
        assert act(store, staging, theirs, action)["error_code"] == "job.not_yours"
    cancel = api.handle(store, staging, request("cancel", job_id=theirs), 1000.0, caller=ALICE)
    assert cancel.body["error_code"] == "job.not_yours"
    assert "sent by bob-desktop" in cancel.body["message"]
    own = mine(store, staging)
    for action in ("pause", "resume", "down", "last", "normal"):
        assert "error_code" not in act(store, staging, own, action), action
    assert act(store, staging, theirs, "pause", caller=principal.OWNER)["paused"] is True
    done = api.handle(store, staging, request("cancel", job_id=own), 1000.0, caller=ALICE)
    assert done.body["state"] == "finished"


def test_a_github_run_is_the_users(store, staging):
    run = api.handle(store, staging, request(
        "reserve", runner="build-1-example-app", worker="build-1", job="test", run_id="100",
        run_attempt="1", repository="example-org/example-app"), 1000.0).body
    job_id = run.get("job_id")
    assert job_id, run
    refused = act(store, staging, job_id, "boost")
    assert refused["error_code"] == "job.not_yours" and "a GitHub run" in refused["message"]


def test_a_key_takes_the_boost_only_from_its_own_jobs(store, staging):
    theirs = running(store, staging, caller=BOB)
    own = running(store, staging, now=1001.0)
    own_2 = {"job_id": running(store, staging, now=1002.0, project="other-app")}
    act(store, staging, theirs, "boost", caller=BOB)
    refused = act(store, staging, own, "boost")
    assert refused["error_code"] == "job.not_yours" and theirs in refused["message"]
    act(store, staging, theirs, "normal", caller=BOB)
    act(store, staging, own, "boost")
    taken = act(store, staging, own_2["job_id"], "boost")
    assert taken["boost_taken_from"] == [own]


def test_the_key_through_rpc_is_who_steers_whatever_the_body_says(store, staging):
    import io
    import json

    from mulebox.common.protocol import encode
    from mulebox.coordinator import rpc

    theirs = mine(store, staging, caller=BOB)
    msg = request("job_control", job_id=theirs, action="pause", client="bob-desktop")
    out = io.BytesIO()
    rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(),
                clock=lambda: 1000.0, sleep=lambda s: None, caller=ALICE)
    reply = json.loads(out.getvalue().splitlines()[0])
    assert reply["body"]["error_code"] == "job.not_yours"


def test_a_key_lets_go_only_of_its_own_hold(store, staging):
    api.handle(store, staging, request(  # wrk-a is known once it asked for work
        "claim", worker="wrk-a", capabilities=["node"], free_slots=1), 999.0)
    made = api.handle(store, staging, request(
        "hold", action="make", node="wrk-a", client="bob-desktop", for_s=600), 1000.0,
        caller=BOB).body
    job_id = made.get("job_id")
    assert job_id, made
    refused = api.handle(store, staging, request("hold", action="release", job_id=job_id),
                         1000.0, caller=ALICE).body
    assert refused["error_code"] == "job.not_yours"
    let_go = api.handle(store, staging, request("hold", action="release", job_id=job_id),
                        1000.0, caller=BOB).body
    assert "error_code" not in let_go


def finish(store, job_id, outcome, exit_code=None, started=True, at=50.0):
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = ?, outcome = ?, exit_code = ?, started_at = ?, "
                     "finished_at = ? WHERE job_id = ?",
                     (JobState.FINISHED.value, outcome, exit_code, at if started else None,
                      at + 1, job_id))


@pytest.mark.parametrize("outcome, exit_code", [
    ("cancelled", None), ("interrupted", 75), ("timed_out", None), ("failed", 5)])
def test_only_a_job_that_ran_to_its_end_starts_the_count_again(store, staging, gateway,
                                                                outcome, exit_code):
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost", now=10.0)
    act(store, staging, b, "boost", now=11.0)
    finish(store, queued(store, staging, now=12.0), outcome, exit_code, at=12.0)
    c = mine(store, staging, now=20.0)
    assert act(store, staging, c, "boost", now=30.0)["error_code"] == "boost.code_needed"
    finish(store, queued(store, staging, now=31.0), "failed", 1, at=31.0)
    assert "error_code" not in act(store, staging, c, "boost", now=40.0)


def test_a_job_the_owner_sent_is_no_keys_even_under_its_name(store, staging):
    owners = queued(store, staging, client="alice-laptop")  # through the owner's own login
    refused = act(store, staging, owners, "pause")
    assert refused["error_code"] == "job.not_yours" and "not through this key" in refused["message"]
    cancel = api.handle(store, staging, request("cancel", job_id=owners), 1000.0, caller=ALICE)
    assert cancel.body["error_code"] == "job.not_yours"


def test_no_code_is_spent_on_a_lift_refused_for_something_else(store, staging, gateway):
    asked, _ = gateway
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    body = submit_body(client="alice-laptop")
    uploading = api.handle(store, staging, request("submit", **body), 3.0,
                           caller=ALICE).body["job_id"]
    refused = act(store, staging, uploading, "up", code="123456")
    assert refused["error_code"] == "request.conflict" and not asked


def test_replies_announce_the_rules(store, staging):
    job_id = mine(store, staging)
    assert "steer-rules" in act(store, staging, job_id, "pause")["features"]
    rules = api.handle(store, staging, request("queue_rules", action="get"), 1000.0,
                       caller=ALICE).body
    assert "steer-rules" in rules["features"]


def rules(store, staging, caller=ALICE, **body):
    return api.handle(store, staging, request("queue_rules", **body), 1000.0,
                      caller=caller).body


def test_the_order_rules_are_the_owners(store, staging, gateway):
    asked, answers = gateway
    assert "rules" in rules(store, staging, action="get")
    change = {"projects": {"example-app": 3}}
    assert rules(store, staging, action="set", rules=change)["error_code"] == "order.code_needed"
    assert rules(store, staging, action="reset")["error_code"] == "order.code_needed"
    bad = rules(store, staging, action="set", rules={"projects": {"example-app": 9}}, code="1")
    assert bad["error_code"] == "request.invalid" and not asked
    answers.append({"ok": True, "confirmed": "x"})
    done = rules(store, staging, action="set", rules=change, code="123456")
    assert done["rules"]["projects"] == {"example-app": 3}
    assert asked[0]["command"] == "confirm" and "example-app" in asked[0]["what"]
    owner = rules(store, staging, caller=principal.OWNER, action="reset")
    assert owner["rules"]["projects"] == {} and len(asked) == 1


def test_the_marks_keep_the_stores_version_so_a_rollback_still_opens_it(store, staging):
    mine(store, staging)
    with store.read() as conn:
        version = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        assert int(version[0]) == st.SCHEMA_VERSION  # no version of its own
        assert conn.execute("SELECT COUNT(*) FROM job_marks").fetchone()[0] == 1


def test_a_new_key_under_the_same_name_is_not_the_old_one(store, staging):
    old = mine(store, staging)
    new_key = principal.lan_device("alice-laptop", "SHA256:" + "c" * 43)
    assert act(store, staging, old, "pause", caller=new_key)["error_code"] == "job.not_yours"
    unknown = principal.lan_device("alice-laptop")  # a line from before the fingerprint
    assert act(store, staging, old, "pause", caller=unknown)["error_code"] == "job.not_yours"
    nobodys = mine(store, staging, caller=unknown)
    assert act(store, staging, nobodys, "pause", caller=unknown)["error_code"] == "job.not_yours"
    assert act(store, staging, old, "pause")["paused"] is True


def test_a_lift_that_changes_nothing_asks_no_code(store, staging, gateway):
    asked, _ = gateway
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    c = mine(store, staging, now=3.0, project="other-app")
    act(store, staging, c, "first", caller=principal.OWNER)  # c is first, and not of example-app
    act(store, staging, c, "normal", caller=principal.OWNER)
    d = mine(store, staging, now=4.0)
    for job_id in (a, b, c):
        api.handle(store, staging, request("cancel", job_id=job_id), 5.0)
    refused = act(store, staging, d, "up", code="123456")
    assert refused["error_code"] == "request.conflict" and "no code is asked" in refused["message"]
    assert not asked


def test_a_job_claimed_while_the_code_is_checked_says_the_code_was_used(store, staging, gateway,
                                                                         monkeypatch):
    asked, answers = gateway
    a, b, c = (mine(store, staging, now=float(i)) for i in (1, 2, 3))
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    for job_id in (a, b):
        api.handle(store, staging, request("cancel", job_id=job_id), 4.0)

    def claimed_meanwhile(gw, ask):
        asked.append(ask)
        api.handle(store, staging, request(
            "claim", worker="wrk-a", capabilities=["node", "docker"], free_slots=1), 5.0,
            cluster_slots=10)
        return 0, {"ok": True, "confirmed": "x"}

    monkeypatch.setattr(gateway_admin, "run", claimed_meanwhile)
    refused = act(store, staging, c, "first", code="123456")
    assert refused["error_code"] == "request.conflict" and len(asked) == 1
    assert "the code given was used up" in refused["message"]
    assert asked[0]["asker"] == "key SHA256:" + "a" * 43



def test_the_same_key_under_a_new_name_is_still_the_sender(store, staging):
    job_id = mine(store, staging)
    renamed = principal.lan_device("alice-desktop", ALICE.key)
    assert act(store, staging, job_id, "pause", caller=renamed)["paused"] is True


def test_a_lift_is_stamped_at_its_write_after_the_code(store, staging, gateway, monkeypatch):
    import itertools

    asked, _ = gateway
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost", now=10.0)
    act(store, staging, b, "boost", now=11.0)
    c, d, e = (mine(store, staging, now=float(i)) for i in (12, 13, 14))
    ticks = itertools.count(0.0, 5.0)
    monkeypatch.setattr("mulebox.coordinator.job_control.time.monotonic", lambda: next(ticks))

    def plain_job_ends_meanwhile(gw, ask):
        asked.append(ask)
        finish(store, queued(store, staging, now=30.0), "passed", 0, at=31.0)
        return 0, {"ok": True, "confirmed": "x"}

    monkeypatch.setattr(gateway_admin, "run", plain_job_ends_meanwhile)
    assert "error_code" not in act(store, staging, c, "boost", now=30.0, code="123456")
    assert "error_code" not in act(store, staging, d, "boost", now=40.0)
    assert act(store, staging, e, "boost", now=41.0)["error_code"] == "boost.code_needed"


def test_a_lift_that_became_a_no_op_while_checked_says_the_code_was_used(store, staging, gateway,
                                                                          monkeypatch):
    asked, _ = gateway
    a, b = mine(store, staging, now=1.0), mine(store, staging, now=2.0)
    act(store, staging, a, "boost")
    act(store, staging, b, "boost")
    for job_id in (a, b):
        api.handle(store, staging, request("cancel", job_id=job_id), 3.0)
    ahead, c = mine(store, staging, now=4.0, project="other-app"), mine(store, staging, now=5.0)

    def ahead_goes_meanwhile(gw, ask):
        asked.append(ask)
        api.handle(store, staging, request("cancel", job_id=ahead), 6.0)
        return 0, {"ok": True, "confirmed": "x"}

    monkeypatch.setattr(gateway_admin, "run", ahead_goes_meanwhile)
    refused = act(store, staging, c, "up", now=6.0, code="123456")
    assert refused["error_code"] == "request.conflict" and len(asked) == 1
    assert "the code given was used up" in refused["message"]
