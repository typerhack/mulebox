"""Order modes and the quick lane (coordinator/line_rules.py, quick_lane.py; M16.11)."""

import json

import pytest

from mulebox.coordinator import api, line, queue

from .helpers import queued, request
from .test_line import arrival, order, rules
from .test_usual import run

T = 5000.0  # after every past run


def history(store, staging, job, lengths, project="example-app"):
    for seconds in lengths:
        run(store, staging, [("command", seconds)], project=project, job=job)


def why(store, staging, job_id, now=T):
    body = api.handle(store, staging, request("status", job_id=job_id), now).body
    return body.get("place_reason"), body.get("order") or {}


@pytest.fixture
def line_of_four(store, staging):
    history(store, staging, "scan", [5, 5, 6])
    history(store, staging, "build", [300, 540, 400])
    history(store, staging, "two", [5, 5])
    ids = {name: queued(store, staging, now=T + n, job=name)
           for n, name in enumerate(("build", "new", "two", "scan"))}
    return ids


def test_arrival_is_the_default_and_keeps_the_line_as_it_was(store, staging, line_of_four):
    body = api.handle(store, staging, request("queue_rules"), T).body
    assert body["rules"]["mode"] == "arrival" and body["modes"] == ["arrival", "quick", "custom"]
    assert order(store, T) == arrival(store) == list(line_of_four.values())
    assert why(store, staging, line_of_four["scan"]) == (None, {})


def test_quick_jobs_first_puts_a_quick_job_ahead_and_says_why_in_words(store, staging,
                                                                         line_of_four):
    ids = line_of_four
    body = rules(store, staging, now=T, mode="quick")
    assert body["in_force"]["quick_lane"] is True and body["rules"]["quick_lane"] is False
    assert order(store, T) == [ids["scan"], ids["build"], ids["new"], ids["two"]]
    reason, facts = why(store, staging, ids["scan"])
    assert reason == "quick lane: usually 5s; then by arrival"
    assert facts["quick"] is True and facts["usual_s"] == 5.0 and facts["runs"] == 3
    assert why(store, staging, ids["build"])[0] == (
        "not quick: took 9m once in its last 3 runs; then by arrival")
    assert why(store, staging, ids["new"])[0] == "no usual length yet; then by arrival"
    assert why(store, staging, ids["two"])[0] == (
        "not quick yet: 2 past runs, the lane needs 3; then by arrival")
    assert "score" not in json.dumps(facts)


def test_a_long_job_is_passed_once_then_has_the_next_slot(store, staging, line_of_four):
    ids = line_of_four
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-a", ["node", "docker"], 1, 10, now=T + 10)["job_id"] == ids["scan"]
    again = queued(store, staging, now=T + 11, job="scan")  # another quick one, later
    assert order(store, T + 12) == [ids["build"], ids["new"], ids["two"], again]
    assert why(store, staging, ids["build"], T + 12)[0] == (
        "a quick job took a slot ahead of it once; the next free slot is its; then by arrival")
    assert why(store, staging, ids["build"], T + 12)[1]["passed"] is True
    assert queue.claim(store, "wrk-a", ["node", "docker"], 1, 10, now=T + 13)["job_id"] == ids["build"]


def test_only_long_jobs_the_node_could_have_run_are_marked_passed(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    docker = queued(store, staging, now=T, job="build", needs=["docker"])
    scan = queued(store, staging, now=T + 1, job="scan")
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-b", ["node"], 1, 10, now=T + 2)["job_id"] == scan
    assert why(store, staging, docker, T + 3)[1].get("passed") is False


def test_aging_still_lifts_a_long_job_that_waited(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    long = queued(store, staging, now=T, job="build")
    rules(store, staging, now=T, mode="quick", aging_min=30)
    scan = queued(store, staging, now=T + 31 * 60, job="scan")
    assert order(store, T + 31 * 60) == [long, scan]


def test_a_job_once_slow_or_over_the_limit_is_not_quick(store, staging):
    history(store, staging, "scan", [5, 5, 50])
    first = queued(store, staging, now=T, job="other")
    scan = queued(store, staging, now=T + 1, job="scan")
    rules(store, staging, now=T, mode="quick", quick_limit_s=30)
    assert order(store, T) == [first, scan]
    assert why(store, staging, scan)[0].startswith("not quick: took 50s once in its last 3 runs")


GB = 10**9


def load(available=12 * GB):
    return {"cores": 4, "memory": {"total": 16 * GB, "available": available, "used": GB},
            "age_s": 0.0}


def report(store, worker, now, available=12 * GB):
    """The node's heartbeat with its memory, after what it started (workers.touch)."""
    from mulebox.coordinator import workers
    with store.write() as conn:
        workers.touch(conn, worker, now, load(available))


def full_node(store, staging, worker="wrk-a"):
    """`worker`, of two slots and 16 GB, runs one long job and has no slot free (as it says);
    a long and a quick job wait."""
    history(store, staging, "scan", [5, 5, 5])
    running = queued(store, staging, now=T, job="build")
    assert queue.claim(store, worker, ["node", "docker"], 1, 10, now=T, slots=2,
                       load=load())["job_id"] == running
    report(store, worker, T + 0.5)
    return running, queued(store, staging, now=T + 1, job="build"), queued(
        store, staging, now=T + 2, job="scan")


def test_the_quick_place_takes_one_quick_job_beside_full_slots(store, staging):
    _, long, scan = full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-a", ["node", "docker"], 0, 10, now=T + 3) is None  # not asked
    reply = api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=["node", "docker"], free_slots=0, slots=2,
        quick_place=True), T + 4, cluster_slots=10)
    assert reply.type == "claim_ok" and reply.body["job_id"] == scan
    assert reply.body["place"] == "quick" and reply.body["quick_place"] is True
    with store.read() as conn:
        assert queue.active_count(conn) == 1 and queue.active_on(conn, "wrk-a") == 1
        assert queue.active_on(conn, "wrk-a", beside=True) == 2
    second = queued(store, staging, now=T + 5, job="scan")
    assert queue.claim(store, "wrk-a", ["node", "docker"], 0, 10, now=T + 6,
                       place=True) is None  # one quick job at a time
    assert second and long


def test_the_quick_place_is_shut_in_arrival_mode_and_takes_no_long_job(store, staging):
    full_node(store, staging)
    reply = api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=["node", "docker"], free_slots=0, quick_place=True),
        T + 4, cluster_slots=10)
    assert reply.type == "claim_none" and "quick_place" not in reply.body
    rules(store, staging, now=T, mode="quick", quick_place=False)
    assert queue.claim(store, "wrk-a", ["node", "docker"], 0, 10, now=T + 5, place=True) is None


def test_a_job_in_the_quick_place_holds_no_slot_but_counts_for_later_starts(store, staging):
    from mulebox.coordinator import sizes
    _, _, scan = full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-a", ["node", "docker"], 0, 10, now=T + 4, slots=2,
                       place=True)["job_id"] == scan
    with store.read() as conn:
        assert len(sizes.running(conn, "wrk-a", beside=False)) == 1
        assert len(sizes.running(conn, "wrk-a")) == 2


def runner_history(store, staging, lengths, workflow="CI"):
    from .test_reservations import call, reserve
    for n, seconds in enumerate(lengths):
        job_id = reserve(store, staging, now=100.0 + n * 100, run_id=f"h{n}", workflow=workflow)
        call(store, staging, "acquire", now=100.0 + n * 100, job_id=job_id, slots=10)
        call(store, staging, "release", now=100.0 + n * 100 + seconds, job_id=job_id,
             outcome="passed")


def test_a_quick_github_run_takes_the_quick_place_through_its_grant(store, staging):
    from .test_reservations import call, reserve
    runner_history(store, staging, [4, 5, 6])
    full_node(store, staging, worker="build-1")
    assert queue.claim(store, "build-1", ["node", "docker"], 1, 10, now=T + 2.5, slots=2)
    report(store, "build-1", T + 2.6)  # both slots taken
    slot = reserve(store, staging, now=T + 3, run_id="live", workflow="CI")
    assert call(store, staging, "acquire", now=T + 4, job_id=slot, slots=1).body["state"] == "queued"
    rules(store, staging, now=T, mode="quick")
    granted = call(store, staging, "acquire", now=T + 5, job_id=slot, slots=1).body
    assert granted["state"] == "running"
    with store.read() as conn:
        assert queue.active_on(conn, "build-1") == 2
        assert queue.active_on(conn, "build-1", beside=True) == 3


def test_modes_are_stored_apart_so_an_older_coordinator_reads_its_rules(store, staging):
    rules(store, staging, now=T, mode="quick", projects={"example-app": 1})
    with store.read() as conn:
        stored = {row["key"]: json.loads(row["value"]) for row in conn.execute(
            "SELECT key, value FROM meta WHERE key IN ('line_rules', 'line_mode')")}
    assert "mode" not in stored["line_rules"] and stored["line_mode"]["mode"] == "quick"
    reply = api.handle(store, staging, request("queue_rules", action="reset"), T)
    assert reply.body["rules"]["mode"] == "arrival"
    with store.read() as conn:
        assert not conn.execute("SELECT 1 FROM meta WHERE key LIKE 'line_%'").fetchall()


@pytest.mark.parametrize("stored, mode", [
    ({"shortest_first": True}, "custom"), ({"fair_turns": True}, "custom"),
    ({"projects": {"example-app": 1}}, "arrival"), ({}, "arrival")])
def test_a_store_from_before_the_modes_reads_as_it_ordered(store, staging, stored, mode):
    with store.write() as conn:
        conn.execute("INSERT INTO meta (key, value) VALUES ('line_rules', ?)", (json.dumps(stored),))
    assert api.handle(store, staging, request("queue_rules"), T).body["rules"]["mode"] == mode


def test_a_switch_turned_on_with_no_mode_means_custom(store, staging):
    assert rules(store, staging, now=T, shortest_first=True)["rules"]["mode"] == "custom"
    rules(store, staging, now=T, mode="quick")
    body = rules(store, staging, now=T, fair_turns=True)
    assert body["rules"]["mode"] == "custom" and body["rules"]["quick_lane"] is True
    assert body["in_force"]["fair_turns"] and body["in_force"]["quick_lane"]
    assert rules(store, staging, now=T, mode="arrival")["in_force"]["fair_turns"] is False


@pytest.mark.parametrize("change, problem", [
    ({"mode": "smart"}, "mode"), ({"quick_limit_s": 5}, "quick_limit_s"),
    ({"quick_lane": "yes"}, "quick_lane"), ({"quick_place": 1}, "quick_place")])
def test_bad_mode_settings_are_refused(store, staging, change, problem):
    reply = api.handle(store, staging, request("queue_rules", action="set", rules=change), T)
    assert reply.body["code"] == "bad_request" and problem in reply.body["message"]


def test_the_line_reads_the_lane_in_a_fixed_number_of_queries(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    for n in range(30):
        queued(store, staging, now=T + n, job="scan" if n % 2 else f"job{n}")
    rules(store, staging, now=T, mode="quick")
    with store.read() as conn:
        seen = []
        conn.set_trace_callback(seen.append)
        line.read(conn, T + 40)
        conn.set_trace_callback(None)
    assert len(seen) < 20
