"""Retired projects: the record, what holds one, the cleanup per node and its generation
(coordinator/retired.py, retire_act.py, retire_cleanup.py, retire_api.py; M33.4)."""

from mulebox.common.ids import new_id
from mulebox.common.protocol import JobState, MessageType
from mulebox.common.retire_feature import CAPABILITY
from mulebox.coordinator import api, files, retire_cleanup
from mulebox.coordinator import store as st

from .helpers import queued, request, submit_body

RETIRES = ("node", CAPABILITY)


def ask(store, staging, now, caller=None, **body):
    extra = {"caller": caller} if caller is not None else {}
    return api.handle(store, staging, request("retire", **body), now, **extra)


def retire(store, staging, now=100.0, project="example-app", **body):
    reply = ask(store, staging, now, action="retire", project=project, **body)
    assert reply.type is MessageType.RETIRE_OK, reply.body
    return reply.body["retirement"]


def claim(store, staging, worker, now, caps=RETIRES, free=1):
    return api.handle(store, staging, request("claim", worker=worker, capabilities=list(caps),
                                              free_slots=free), now, cluster_slots=4)


def finished(store, now=10.0, project="example-app", job_id=None, keep=False):
    body = submit_body(project=project)
    job_id = job_id or new_id("job")
    with store.write() as conn:
        st.insert_job(conn, {
            **{k: body[k] for k in ("project", "job", "argv", "idempotency_key", "fingerprint",
                                    "base_commit", "client", "branch")},
            "job_id": job_id, "state": JobState.FINISHED, "outcome": "passed",
            "created_at": now, "started_at": now, "finished_at": now + 1, "duration_s": 1.0,
            "timeout_min": 30,
            **({"keep_files": ["report/"]} if keep else {})})
    return job_id


def pack(staging, job_id, data=b"kept files"):
    (files.folder(staging) / f"{job_id}.tar.gz").write_bytes(data)


def answer(store, staging, order, now, code=0, freed=1000):
    reply = api.handle(store, staging, request("order_done", order_id=order["order_id"],
                                               exit_code=code, output="done", freed=freed), now)
    assert reply.type is MessageType.ORDER_DONE_OK, reply.body


def retire_orders(reply):
    return [o for o in reply.body.get("orders", []) if o["action"] == "retire"]


def started(store, staging, order, now, worker="build-1"):
    """The worker's first `current` for an order: it has it and starts."""
    return api.handle(store, staging, request(
        "retire", action="current", worker=worker, project=order["project"],
        generation=order["generation"], order_id=order["order_id"]), now).body["current"]


def test_a_retired_project_is_a_record_and_leaves_the_project_list(store, staging):
    finished(store)
    finished(store, project="example-api")
    row = retire(store, staging, why="drill done", by={"agent": "claude"})
    assert row["project"] == "example-app" and row["why"] == "drill done"
    assert row["origin"] == "owner" and row["ended_at"] is None and row["jobs"] == 1
    listed = api.handle(store, staging, request("projects"), 101.0).body["projects"]
    assert [p["project"] for p in listed] == ["example-api"]
    every = api.handle(store, staging, request("projects", retired="all"), 101.0).body["projects"]
    assert {p["project"]: p["retired"] for p in every} == {"example-app": True,
                                                           "example-api": False}
    body = ask(store, staging, 102.0, action="list").body
    assert body["retired"] == ["example-app"] and "retire" in body["features"]
    again = ask(store, staging, 103.0, action="retire", project="example-app")
    assert again.type is MessageType.ERROR and again.body["error_code"] == "retire.already"


def test_reads_never_bring_it_back_and_unretire_does(store, staging):
    finished(store)
    retire(store, staging)
    for kind in ("queue", "projects", "history", "stats", "usage"):
        api.handle(store, staging, request(kind), 101.0)
    ask(store, staging, 101.0, action="preview", project="example-app")
    assert ask(store, staging, 102.0, action="list").body["retired"] == ["example-app"]
    back = ask(store, staging, 103.0, action="back", project="example-app").body["retirement"]
    assert back["ended_how"] == "hand" and back["ended_at"] == 103.0
    assert ask(store, staging, 104.0, action="list").body["retired"] == []
    assert ask(store, staging, 104.0, action="back", project="example-app").body[
        "retirement"] is None


def test_refused_while_a_job_waits_the_project_is_paused_or_kept(store, staging):
    queued(store, staging, now=10.0)
    reply = ask(store, staging, 11.0, action="retire", project="example-app")
    assert reply.body["error_code"] == "retire.blocked" and "is waiting" in reply.body["message"]
    finished(store, project="example-api")
    api.handle(store, staging, request("project_pause", action="pause",
                                       projects=["example-api"]), 12.0)
    reply = ask(store, staging, 13.0, action="retire", project="example-api")
    assert reply.body["error_code"] == "retire.blocked" and "paused" in reply.body["message"]
    api.handle(store, staging, request("project_pause", action="resume",
                                       projects=["example-api"]), 14.0)
    api.handle(store, staging, request("storage_keep", project="example-api"), 15.0)
    reply = ask(store, staging, 16.0, action="retire", project="example-api")
    assert reply.body["error_code"] == "retire.blocked" and "the pin" in reply.body["message"]
    preview = ask(store, staging, 17.0, action="preview", project="example-api").body
    assert preview["blockers"] and preview["stays"]["images"] is True
    assert ask(store, staging, 18.0, action="retire", project="no-such").body[
        "error_code"] == "request.not_found"


def test_a_new_job_brings_it_back_cold_and_cancels_what_has_not_started(store, staging):
    claim(store, staging, "build-1", 1.0)
    claim(store, staging, "build-2", 1.0)
    finished(store)
    generation = retire(store, staging)["id"]
    reply = api.handle(store, staging, request("submit", **submit_body()), 200.0)
    assert reply.body["brought_back"] == {"project": "example-app", "retired_at": 100.0,
                                          "generation": generation, "starts_cold": True}
    rows = ask(store, staging, 201.0, action="list", ended=True).body["retirements"]
    assert rows[0]["ended_how"] == "job" and rows[0]["ended_job"] == reply.body["job_id"]
    assert {n["state"] for n in rows[0]["nodes"]} == {"cancelled"}
    assert retire_orders(claim(store, staging, "build-1", 202.0)) == []


def test_each_node_cleans_once_and_says_what_it_freed(store, staging):
    claim(store, staging, "build-1", 1.0)
    claim(store, staging, "old-node", 1.0, caps=("node",))  # announces no retire
    finished(store)
    staging.bases_dir.joinpath(staging._base_name("example-app")).write_bytes(b"12345")
    generation = retire(store, staging)["id"]
    assert not staging.bases_dir.joinpath(staging._base_name("example-app")).exists()
    orders = retire_orders(claim(store, staging, "build-1", 101.0))
    assert [(o["project"], o["generation"]) for o in orders] == [("example-app", generation)]
    assert retire_orders(claim(store, staging, "build-1", 102.0)) == []  # once
    assert retire_orders(claim(store, staging, "old-node", 102.0, caps=("node",))) == []
    answer(store, staging, orders[0], 103.0, freed=4096)
    row = ask(store, staging, 104.0, action="list").body["retirements"][0]
    assert {n["node"]: (n["state"], n["freed"]) for n in row["nodes"]} == {
        "build-1": ("done", 4096), "old-node": ("unsupported", None)}
    assert row["freed"] == 4096 + 5 and row["snapshot_bytes"] == 5


def test_a_running_cleanup_holds_the_projects_jobs_off_that_node(store, staging):
    claim(store, staging, "build-1", 1.0, free=0)
    finished(store)
    retire(store, staging)
    orders = retire_orders(claim(store, staging, "build-1", 101.0, free=0))
    assert started(store, staging, orders[0], 101.5) is True
    queued(store, staging, now=102.0)  # brings it back; the removal on build-1 is under way
    with store.read() as conn:
        assert retire_cleanup.busy(conn, "build-1", 103.0) == {"example-app"}
    assert claim(store, staging, "build-1", 103.0).type is MessageType.CLAIM_NONE
    answer(store, staging, orders[0], 104.0)
    assert claim(store, staging, "build-1", 105.0).type is MessageType.CLAIM_OK


def test_a_late_node_never_touches_a_project_brought_back(store, staging):
    """Retired on two nodes, brought back while one is offline, used again when it is back."""
    claim(store, staging, "build-1", 1.0)
    claim(store, staging, "build-2", 1.0)
    finished(store)
    first = retire(store, staging)["id"]
    orders = retire_orders(claim(store, staging, "build-1", 101.0))
    answer(store, staging, orders[0], 102.0)
    job_id = queued(store, staging, now=200.0)  # build-2 was offline all along
    reply = claim(store, staging, "build-2", 300.0)  # back: it gets the job, no old order
    assert reply.type is MessageType.CLAIM_OK and reply.body["job_id"] == job_id
    assert retire_orders(reply) == []
    with store.write() as conn:
        st.transition(conn, st.require_job(conn, job_id), JobState.FINISHED, outcome="passed",
                      finished_at=310.0)
    second = retire(store, staging, now=400.0)["id"]
    orders = retire_orders(claim(store, staging, "build-2", 401.0))
    assert [o["generation"] for o in orders] == [second] and second > first


def test_a_skipped_or_lost_cleanup_is_handed_out_again(store, staging):
    claim(store, staging, "build-1", 1.0)
    finished(store)
    retire(store, staging)
    orders = retire_orders(claim(store, staging, "build-1", 101.0))
    answer(store, staging, orders[0], 102.0, code=retire_cleanup.SKIPPED)
    assert retire_orders(claim(store, staging, "build-1", 103.0)) == []  # not at once
    again = retire_orders(claim(store, staging, "build-1", 102.0 + retire_cleanup.AGAIN_S))
    assert len(again) == 1 and started(store, staging, again[0], 102.5 + retire_cleanup.AGAIN_S)
    late = 103.0 + retire_cleanup.AGAIN_S + retire_cleanup.RETRY_S
    assert retire_orders(claim(store, staging, "build-1", late)) == []  # runs until it answers


def test_kept_files_go_and_their_job_page_says_so(store, staging):
    job_id = finished(store, keep=True)
    pack(staging, job_id)
    preview = ask(store, staging, 99.0, action="preview", project="example-app").body
    assert preview["kept_files"] == {"jobs": 1, "bytes": 10} and preview["needs_code"] is False
    row = retire(store, staging)
    assert row["kept_files"] == {"jobs": 1, "bytes": 10}
    assert job_id not in files.job_ids(staging)
    with store.read() as conn:
        from mulebox.coordinator import retired
        assert retired.files_removed(conn, "example-app", job_id) == 100.0


def test_the_views_leave_a_retired_project_out(store, staging):
    finished(store)
    finished(store, project="example-api")
    retire(store, staging)
    rules = api.handle(store, staging, request("queue_rules"), 101.0).body
    assert rules["projects"] == ["example-api"] and rules["retired"] == ["example-app"]
    stats = api.handle(store, staging, request("stats"), 101.0).body
    assert stats["choices"]["project"] == ["example-api"]
    assert [row["key"] for row in stats["by"]["project"]] == ["example-api"]
    assert stats["total"]["runs"] == 2  # totals stay true
    named = api.handle(store, staging, request("stats", project="example-app"), 101.0).body
    assert [row["key"] for row in named["by"]["project"]] == ["example-app"]
    usage = api.handle(store, staging, request("usage"), 101.0).body
    assert [g["project"] for g in usage["jobs"]] == ["example-api"]
    history = api.handle(store, staging, request("history"), 101.0).body
    assert {j["project"]: j.get("retired", False) for j in history["jobs"]} == {
        "example-app": True, "example-api": False}
    assert history["choices"]["project"] == ["example-api"]
    storage = api.handle(store, staging, request("storage"), 101.0).body
    assert storage["retired"] == ["example-app"]
