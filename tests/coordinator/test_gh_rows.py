"""coordinator/gh_rows.py: slots for GitHub jobs a `jit` runner takes once there is room (M16.12)."""

from mulebox.common.protocol import JobState, MessageType
from mulebox.coordinator import api, leases
from mulebox.coordinator import store as st

from .helpers import request

T0 = 1_797_000_000.0
REPO = "example-org/example-app"
RUNNER = "build-1-example-app"


def gh(gh_job_id, runner=RUNNER, created="2026-12-15T08:00:00Z"):
    return {"repo": REPO, "gh_job_id": gh_job_id, "run_id": 7, "attempt": 1, "name": "test",
            "workflow": "ci", "branch": "main", "created_at": created, "labels": [],
            "actor": "alice", **({"runner": runner} if runner else {})}


def call(store, staging, type_, now=T0, slots=1, **body):
    return api.handle(store, staging, request(type_, **body), now, cluster_slots=slots)


def report(store, staging, jobs, now=T0, slots=1):
    reply = call(store, staging, "gh_queue", now=now, slots=slots, worker="build-1", jobs=jobs)
    assert reply.type is MessageType.GH_QUEUE_OK, reply.body
    return reply.body


def rows(store):
    with store.read() as conn:
        return st.select_jobs(conn, "idempotency_key LIKE 'ghq-%'")




def test_grant_reply_and_features(store, staging):
    body = report(store, staging, [gh(70)])
    assert body["features"] == ["github-queue", "github-grants"]
    [grant] = body["grants"]
    assert grant["runner"] == RUNNER and grant["repo"] == REPO
    [row] = rows(store)
    assert row["state"] == JobState.RUNNING and row["job_id"] == grant["job_id"]


def test_a_job_with_no_jit_runner_gets_no_row(store, staging):
    assert report(store, staging, [gh(70, runner=None)])["grants"] == []
    assert rows(store) == []


def test_a_full_line_keeps_the_second_waiting_and_the_first_granted_again(store, staging):
    first = report(store, staging, [gh(70), gh(71)])["grants"]
    assert len(first) == 1
    again = report(store, staging, [gh(70), gh(71)], now=T0 + 10)["grants"]
    assert again == first  # a worker that missed the reply gets it again
    assert sorted(r["state"] for r in rows(store)) == ["queued", "running"]


def test_a_job_gone_from_github_s_queue_leaves_without_a_trace(store, staging):
    report(store, staging, [gh(70), gh(71)])
    report(store, staging, [gh(70)], now=T0 + 10)
    report(store, staging, [gh(70)], now=T0 + 20)
    assert [r["state"] for r in rows(store)] == ["running"]


def test_the_run_binds_to_its_slot_and_the_job_it_was_made_for_gets_a_new_row(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    reply = call(store, staging, "reserve", worker="build-1", repository=REPO, job="build",
                 run_id="8", run_attempt="1", runner=RUNNER + "-abcd1234", grant=grant["job_id"])
    assert reply.body == {"job_id": grant["job_id"], "state": "running"}
    with store.read() as conn:
        bound = st.require_job(conn, grant["job_id"])
    assert (bound["job"], bound["runner"]) == ("build", RUNNER + "-abcd1234")
    assert not bound["idempotency_key"].startswith("ghq-")
    assert call(store, staging, "acquire", job_id=grant["job_id"]).body["state"] == "running"
    report(store, staging, [gh(70)], now=T0 + 10, slots=2)  # 70 still waits: GitHub gave it 71
    assert [r["state"] for r in rows(store)] == ["running"]
    assert len(rows(store)) == 1 and rows(store)[0]["job_id"] != grant["job_id"]


def test_a_slot_given_back_unused_is_dropped(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    reply = call(store, staging, "release", job_id=grant["job_id"], outcome="cancelled")
    assert reply.body["state"] == "finished"
    with store.read() as conn:
        assert st.select_jobs(conn, "job_id = ?", (grant["job_id"],)) == []


def test_a_slot_whose_node_stopped_reporting_is_dropped(store, staging):
    report(store, staging, [gh(70)])
    leases.expire(store, T0 + leases.WORKER_LEASE_S + 1)
    assert rows(store) == []


def test_waiting_rows_are_no_runner_s_to_watch(store, staging):
    report(store, staging, [gh(70)])
    assert call(store, staging, "runner_jobs", worker="build-1").body["jobs"] == []


def test_a_grant_of_another_repository_is_refused(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    reply = call(store, staging, "reserve", worker="build-1", repository="example-org/other",
                 job="build", run_id="8", run_attempt="1", runner="r", grant=grant["job_id"])
    assert reply.type is MessageType.ERROR


def bind(store, staging, grant_id):
    return call(store, staging, "reserve", worker="build-1", repository=REPO, job="build",
                run_id="8", run_attempt="1", runner=RUNNER + "-abcd1234", grant=grant_id)


def test_a_retried_bind_gets_its_row_again(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    first, again = bind(store, staging, grant["job_id"]), bind(store, staging, grant["job_id"])
    assert first.body == again.body == {"job_id": grant["job_id"], "state": "running"}


def test_a_row_of_a_node_that_went_away_moves_to_one_that_reports_it(store, staging):
    call(store, staging, "gh_queue", worker="build-2", jobs=[gh(70, runner="build-2-app")],
         slots=0)  # build-2: no room; its row waits
    later = T0 + 61  # build-2 silent past gh_waiting.STALE_S
    [grant] = report(store, staging, [gh(70)], now=later)["grants"]
    [row] = rows(store)
    assert (row["pinned_worker"], row["runner"], row["job_id"]) == ("build-1", RUNNER, grant["job_id"])


def test_a_grant_the_node_does_not_hold_is_not_renewed(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    body = call(store, staging, "gh_queue", now=T0 + 10, worker="build-1", jobs=[gh(70)],
                held=[]).body
    assert body["grants"] == []
    leases.expire(store, T0 + leases.WORKER_LEASE_S + 1)
    assert rows(store) == []
    assert grant["job_id"]


def test_a_held_grant_is_renewed(store, staging):
    [grant] = report(store, staging, [gh(70)])["grants"]
    call(store, staging, "gh_queue", now=T0 + 100, worker="build-1", jobs=[gh(70)],
         held=[grant["job_id"]])
    leases.expire(store, T0 + leases.WORKER_LEASE_S + 1)
    assert [r["job_id"] for r in rows(store)] == [grant["job_id"]]


def test_a_coordinator_restart_drops_an_unused_slot(store, staging):
    from mulebox.coordinator import recovery

    report(store, staging, [gh(70)])
    assert recovery.recover(store, T0 + leases.WORKER_LEASE_S + 1) == []
    assert rows(store) == []


def test_the_grant_carries_the_slot_s_size(store, staging):
    [grant] = report(store, staging, [{**gh(70), "size": {"cores": 1}}], slots=2)["grants"]
    assert grant["size"] == {"cores": 1}


def test_one_slot_per_runner_at_a_time_even_with_room(store, staging):
    body = report(store, staging, [gh(70), gh(71)], slots=2)
    assert len(body["grants"]) == 1  # the second waits for the runner's first
    call(store, staging, "release", job_id=body["grants"][0]["job_id"], outcome="cancelled",
         slots=2)
    report(store, staging, [gh(71)], now=T0 + 10, slots=2)
    report(store, staging, [gh(71)], now=T0 + 20, slots=2)
    assert len(report(store, staging, [gh(71)], now=T0 + 30, slots=2)["grants"]) == 1


def test_a_row_whose_runner_names_no_job_now_is_not_granted(store, staging):
    report(store, staging, [gh(70), gh(71)], slots=2)  # 70 granted, 71 waits for the runner
    [first] = [r for r in rows(store) if r["state"] == "running"]
    call(store, staging, "release", job_id=first["job_id"], outcome="cancelled", slots=2)
    body = report(store, staging, [gh(71, runner=None)], now=T0 + 10, slots=2)
    assert body["grants"] == []  # the runner rests: nothing named
