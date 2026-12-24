"""The quick place's limits, from Sol's review of M16.11 (coordinator/quick_place.py,
quick_lane.py, line_rules.py, usual.py)."""

import json

from mulebox.common.protocol import Outcome
from mulebox.coordinator import light_state, health, line, line_rules, quick_lane, quick_place, queue

from .helpers import queued
from .test_line import rules
from .test_node_hold import hold, turn
from .test_quick_lane import T, full_node, history, load, report, runner_history, why
from .test_reservations import call, reserve

GB = 10**9
CAPS = ["node", "docker"]


def place_claim(store, now, worker="wrk-a", **extra):
    """A claim of a node of two slots, both taken, asking for its quick place."""
    return queue.claim(store, worker, CAPS, 0, 10, now=now, place=True, slots=2, **extra)


def finish(store, job_id, now):
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'passed', finished_at = ? "
                     "WHERE job_id = ?", (now, job_id))


def test_a_node_with_a_hold_offers_no_place(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    queue.claim(store, "wrk-a", CAPS, 1, 10, now=T)  # the node, idle
    made = hold(store, staging, now=T + 1).body
    assert turn(store, staging, made["job_id"], T + 1)["go"]
    queued(store, staging, now=T + 2, job="scan")
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 3, place=True) is None


def test_a_hold_waits_for_the_job_in_the_place(store, staging):
    running, waiting, scan = full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 3)["job_id"] == scan
    finish(store, running, T + 4)
    finish(store, waiting, T + 4)  # nothing else in line or in a slot: only the quick job
    made = hold(store, staging, now=T + 5).body
    assert not turn(store, staging, made["job_id"], T + 5)["go"]


def test_a_retried_job_is_not_left_in_its_old_place(store, staging):
    _, _, scan = full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 3)["job_id"] == scan
    with store.write() as conn:  # the node could not set it up: back in line (health.py)
        job = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (scan,)).fetchone()
        assert health.retry(conn, dict(job), {"node_fault": "no disk"}, Outcome.FAILED, None)
    again = queue.claim(store, "wrk-b", CAPS, 1, 10, now=T + 4, version="99.0.0")
    assert again["job_id"] == scan and "place" not in again
    with store.read() as conn:
        assert quick_lane.places(conn) == {}
        assert queue.active_on(conn, "wrk-b") == 1


def test_no_place_while_room_is_kept_for_a_big_job(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    running = queued(store, staging, now=T, job="build")
    assert queue.claim(store, "wrk-a", CAPS, 2, 10, now=T, load=load(), slots=2)["job_id"] == running
    queued(store, staging, now=T + 1, job="big", size={"cores": 4}, project="example-big")
    queued(store, staging, now=T + 2, job="scan")
    rules(store, staging, now=T, mode="quick", projects={"example-big": 1})
    # A slot is free but kept for the big job: neither it nor the place takes the quick job.
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 3, place=True, slots=2,
                       load=load()) is None
    # Both slots taken: the place stays shut too, its room kept for the big job.
    assert place_claim(store, T + 4, load=load()) is None


def test_no_place_without_the_memory_for_it(store, staging):
    full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 3, load=load(available=GB)) is None
    with store.write() as conn:  # a job someone said always takes a slot
        light_state.save_choices(conn, [], [("example-app", "scan", "job", "")], {})
    assert place_claim(store, T + 4, load=load()) is None
    with store.write() as conn:
        light_state.save_choices(conn, [], [], {})
    assert place_claim(store, T + 5, load=load())["place"] == "quick"


def test_a_github_run_takes_no_place_beside_a_boosted_job(store, staging):
    from .test_quick_lane import runner_history
    runner_history(store, staging, [4, 5, 6])
    long = queued(store, staging, now=T, job="build")
    assert queue.claim(store, "build-1", CAPS, 1, 1, now=T)["job_id"] == long
    with store.write() as conn:
        conn.execute("UPDATE jobs SET boost = 1 WHERE job_id = ?", (long,))
    slot = reserve(store, staging, now=T + 1, run_id="live")
    rules(store, staging, now=T, mode="quick")
    assert call(store, staging, "acquire", now=T + 2, job_id=slot, slots=1).body["state"] == "queued"


def test_a_quick_run_the_place_cannot_hold_does_not_block_a_job_behind_it(store, staging):
    from .test_quick_lane import runner_history
    runner_history(store, staging, [4, 5, 6])
    history(store, staging, "scan", [5, 5, 5])
    long = queued(store, staging, now=T, job="build")
    assert queue.claim(store, "build-1", CAPS, 1, 10, now=T, load=load())["job_id"] == long
    slot = reserve(store, staging, now=T + 1, run_id="wide", worker="build-1")
    with store.write() as conn:  # within a slot's share, more than the node has free now
        conn.execute("UPDATE jobs SET size = ? WHERE job_id = ?",
                     (json.dumps({"memory": 6 * GB}), slot))
    scan = queued(store, staging, now=T + 2, job="scan", size={"memory": "1GB"})
    rules(store, staging, now=T, mode="quick")
    taken = place_claim(store, T + 3, worker="build-1", load=load(available=4 * GB))
    assert taken["job_id"] == scan


def test_a_long_job_sent_to_another_node_is_not_marked_passed(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    other = queued(store, staging, now=T, job="build")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET pinned_worker = 'wrk-b' WHERE job_id = ?", (other,))
    scan = queued(store, staging, now=T + 1, job="scan")
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 2)["job_id"] == scan
    assert why(store, staging, other, T + 3)[1]["passed"] is False


def test_a_reset_by_an_older_coordinator_is_not_undone_by_the_mode_left_behind(store, staging):
    rules(store, staging, now=T, mode="quick", projects={"example-app": 1})
    with store.write() as conn:  # an older coordinator, put back, resets: it knows one key
        conn.execute("DELETE FROM meta WHERE key = 'line_rules'")
    with store.read() as conn:
        assert line_rules.read(conn).mode == "arrival"
    rules(store, staging, now=T, mode="quick", projects={"example-app": 1})
    with store.write() as conn:  # an older coordinator changes a level: its own text
        older = {name: line_rules.Rules().as_dict()[name] for name in line_rules.BASE_FIELDS}
        conn.execute("UPDATE meta SET value = ? WHERE key = 'line_rules'",
                     (json.dumps({**older, "projects": {"example-app": 2}}),))
    with store.read() as conn:
        found = line_rules.read(conn)
    assert found.mode == "arrival" and found.projects == {"example-app": 2}


def test_any_write_by_an_older_coordinator_leaves_the_mode_unread(store, staging):
    rules(store, staging, now=T, mode="quick", projects={"example-app": 1})
    with store.write() as conn:  # read and written back as it was: the stamp holds
        text = conn.execute("SELECT value FROM meta WHERE key = 'line_rules'").fetchone()[0]
        conn.execute("UPDATE meta SET value = ? WHERE key = 'line_rules'", (text,))
    with store.read() as conn:
        assert line_rules.read(conn).mode == "quick"
    with store.write() as conn:  # the same rules as an older coordinator writes them
        older = {name: line_rules.Rules().as_dict()[name] for name in line_rules.BASE_FIELDS}
        conn.execute("UPDATE meta SET value = ? WHERE key = 'line_rules'",
                     (json.dumps({**older, "projects": {"example-app": 1}}),))
    with store.read() as conn:
        found = line_rules.read(conn)
    assert found.mode == "arrival" and found.projects == {"example-app": 1}


def test_a_fast_run_of_one_workflow_does_not_make_another_workflows_run_quick(store, staging):
    for n in range(3):
        job_id = reserve(store, staging, now=100.0 + n * 100, run_id=f"ci{n}", workflow="CI")
        call(store, staging, "acquire", now=100.0 + n * 100, job_id=job_id, slots=10)
        call(store, staging, "release", now=105.0 + n * 100, job_id=job_id, outcome="passed")
    nightly = reserve(store, staging, now=T, run_id="n1", workflow="Nightly")
    ci = reserve(store, staging, now=T + 1, run_id="c1", workflow="CI")
    rules(store, staging, now=T, mode="quick")
    with store.read() as conn:
        order = line.read(conn, T + 2)
        rows = {row["job_id"]: row for row in order.rows}
        assert order.quick(rows[ci]) and not order.quick(rows[nightly])


def test_the_job_in_the_place_counts_for_a_later_start(store, staging):
    running, waiting, scan = full_node(store, staging)
    rules(store, staging, now=T, mode="quick", projects={"example-big": 1})
    assert place_claim(store, T + 3)["job_id"] == scan  # a slot's share, 8 GB
    finish(store, running, T + 4)
    finish(store, waiting, T + 4)
    queued(store, staging, now=T + 5, job="big", size={"memory": "16GB"}, project="example-big")
    # Both slots free, but 8 GB of the 16 are the quick job's while it runs.
    assert queue.claim(store, "wrk-a", CAPS, 2, 10, now=T + 6, slots=2) is None


def test_the_memory_report_counts_what_started_since_and_none_means_no_place(store, staging):
    running, waiting, scan = full_node(store, staging)  # reported at T + 0.5
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 1, slots=2)["job_id"] == waiting
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 2) is None  # 12 GB then, 8 of them the job started since
    report(store, "wrk-a", T + 3)
    assert place_claim(store, T + 4)["job_id"] == scan
    queue.claim(store, "wrk-b", CAPS, 0, 10, now=T + 5, slots=2)  # a node that reports nothing
    queued(store, staging, now=T + 6, job="scan")
    with store.read() as conn:
        assert quick_place.spot(conn, "wrk-b", set(CAPS), set()).memory is None
    assert place_claim(store, T + 7, worker="wrk-b") is None


def huge(store, job_id):
    with store.write() as conn:  # more than this node could ever give (another node could)
        conn.execute("UPDATE jobs SET size = ? WHERE job_id = ?",
                     (json.dumps({"cores": 64}), job_id))


def test_a_row_the_node_can_never_hold_keeps_no_room_and_gets_no_pass_mark(store, staging):
    running, waiting, scan = full_node(store, staging)
    huge(store, waiting)
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 3)["job_id"] == scan
    assert why(store, staging, waiting, T + 4)[1]["passed"] is False
    finish(store, scan, T + 4)
    again = queued(store, staging, now=T + 5, job="scan")
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 6, slots=2)["job_id"] == again
    assert why(store, staging, waiting, T + 7)[1]["passed"] is False


def test_a_github_run_of_no_named_workflow_is_never_quick(store, staging):
    runner_history(store, staging, [4, 5, 6], workflow=None)
    slot = reserve(store, staging, now=T, run_id="unnamed")
    rules(store, staging, now=T, mode="quick")
    reason, facts = why(store, staging, slot, T + 1)
    assert facts["quick"] is False and facts["workflow_unknown"] is True
    assert reason.startswith("not quick: its runner names no workflow")


def test_a_paused_quick_run_does_not_keep_the_place_from_a_job_behind_it(store, staging):
    runner_history(store, staging, [4, 5, 6])
    running, waiting, scan = full_node(store, staging, worker="build-1")
    slot = reserve(store, staging, now=T + 1.5, run_id="paused", workflow="CI")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET paused = 1 WHERE job_id = ?", (slot,))
    rules(store, staging, now=T, mode="quick")
    assert place_claim(store, T + 3, worker="build-1")["job_id"] == scan


def test_an_upgrade_behind_long_jobs_is_passed_once_then_goes_first(store, staging):
    from .test_upgrades import line_up
    history(store, staging, "scan", [5, 5, 5])
    queue.claim(store, "wrk-a", CAPS, 0, 10, now=T)  # the node, known
    upgrade = line_up(store, staging, now=T, first=False)["job_id"]
    scan = queued(store, staging, now=T + 1, job="scan")
    rules(store, staging, now=T, mode="quick", aging_min=0)
    assert queue.claim(store, "wrk-a", CAPS, 2, 10, now=T + 2)["job_id"] == scan
    later = queued(store, staging, now=T + 3, job="scan")
    with store.read() as conn:
        assert [row["job_id"] for row in line.read(conn, T + 4).rows] == [upgrade, later]
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 5) is None  # its turn, not later's


def test_a_repeated_reading_is_dated_when_it_was_taken(store, staging):
    """A worker gives the same reading again for 2 s: a job started after it was taken is not
    in it, whenever it is sent."""
    from mulebox.coordinator import api, workers
    from .helpers import request
    running, waiting, scan = full_node(store, staging)  # reported at T + 0.5
    assert queue.claim(store, "wrk-a", CAPS, 1, 10, now=T + 1, slots=2)["job_id"] == waiting
    rules(store, staging, now=T, mode="quick")
    old = {**load(), "age_s": 1.5}  # taken at T + 0.5, sent at T + 2
    reply = api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=CAPS, free_slots=0, slots=2, quick_place=True,
        load=old), T + 2, cluster_slots=10)
    assert reply.type == "claim_none"  # 8 GB of the 12 are the job started at T + 1
    with store.read() as conn:
        assert workers.get(conn, "wrk-a")["load"]["reported_at"] == T + 0.5
    fresh = api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=CAPS, free_slots=0, slots=2, quick_place=True,
        load=load()), T + 3, cluster_slots=10)
    assert fresh.body["job_id"] == scan


def test_a_worker_that_gives_no_age_gets_no_place(store, staging):
    from mulebox.coordinator import workers
    full_node(store, staging)
    rules(store, staging, now=T, mode="quick")
    with store.write() as conn:
        workers.touch(conn, "wrk-a", T + 2, {k: v for k, v in load().items() if k != "age_s"})
    assert queue.claim(store, "wrk-a", CAPS, 0, 10, now=T + 3, place=True, slots=2) is None


def test_storing_the_rules_keeps_the_order_branch_patterns_were_set_in(store, staging):
    rules(store, staging, now=T, branches={"release/?": 2, "release/*": 1})
    rules(store, staging, now=T, mode="quick", quick_limit_s=30)  # another write
    with store.read() as conn:
        found = line_rules.read(conn)
        assert list(found.branches) == ["release/?", "release/*"]
        assert line._branch(found, "release/x") == ("release/?", 2)


def test_a_run_is_not_held_back_by_a_job_too_big_for_its_node(store, staging):
    runner_history(store, staging, [4, 5, 6])
    running, waiting, scan = full_node(store, staging, worker="build-1")
    with store.write() as conn:  # only another node could ever run it
        conn.execute("UPDATE jobs SET size = ? WHERE job_id = ?",
                     (json.dumps({"cores": 64}), waiting))
        conn.execute("UPDATE jobs SET state = 'finished', outcome = 'passed' WHERE job_id = ?",
                     (scan,))
    slot = reserve(store, staging, now=T + 3, run_id="ci", workflow="CI")
    assert call(store, staging, "acquire", now=T + 4, job_id=slot, slots=2).body["state"] == "running"


def test_a_job_sent_to_a_dev_node_marks_no_job_the_node_would_not_take(store, staging):
    history(store, staging, "scan", [5, 5, 5])
    other = queued(store, staging, now=T, job="build")
    mine = queued(store, staging, now=T + 1, job="scan")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET pinned_worker = 'wrk-dev' WHERE job_id = ?", (mine,))
    rules(store, staging, now=T, mode="quick")
    assert queue.claim(store, "wrk-dev", CAPS, 1, 10, now=T + 2, dev=True)["job_id"] == mine
    assert why(store, staging, other, T + 3)[1]["passed"] is False
