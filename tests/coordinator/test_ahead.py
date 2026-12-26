"""Downloads while a job waits in line (coordinator/ahead.py)."""

import pytest

from mulebox.coordinator import ahead, line
from mulebox.coordinator import store as st

T = 1_700_000_000.0
NODE = "wrk-a"


def add(conn, name, download="fetch", **more):
    job_id = f"job-{name}"
    st.insert_job(conn, {
        "job_id": job_id, "idempotency_key": name, "kind": "job", "client": "dev", "project": "app",
        "job": "check", "argv": ["true"], "fingerprint": "", "base_commit": "", "branch": name,
        "timeout_min": 30, "state": "queued", "created_at": T, "queued_at": T, "download": download})
    if more:
        st.update_job(conn, job_id, **more)
    return job_id


@pytest.fixture
def conn(store):
    with store.write() as conn:
        yield conn


def give(conn, now=T, limit=2, node=NODE, may=lambda job: True, looks=False, **more):
    return [job["job_id"] for job, look in
            ahead.give(conn, node, line.read(conn, now), limit, may, now, **more) if look is looks]


def ready(conn, node=NODE):
    state = ahead.read(conn)
    return [row["job_id"] for row in line.read(conn, T).rows if not ahead.not_ready(state, node, row)]


def test_two_download_and_a_job_with_nothing_to_download_passes_them(conn):
    a, b, c, d = add(conn, "a"), add(conn, "b"), add(conn, "c", None), add(conn, "d")
    assert give(conn) == [a, b]
    assert ready(conn) == [c]
    assert give(conn, T + 1) == []  # two at a time


def test_a_ready_job_keeps_its_place_and_the_next_ones_download(conn):
    jobs = [add(conn, name) for name in "abcdefg"]
    give(conn)
    for n in range(0, 6, 2):
        ahead.heard(conn, NODE, {}, {jobs[n]: True, jobs[n + 1]: True}, T + n)
        assert give(conn, T + n) == jobs[n + 2:n + 4]
    assert ready(conn) == jobs[:6]  # more are ready than may download at once


def test_the_owner_may_let_them_all_download(conn):
    jobs = [add(conn, name) for name in "abcdefg"]
    assert give(conn, limit=7) == jobs


def test_a_failed_download_is_tried_once_more_then_left_to_its_slot(conn):
    a = add(conn, "a")
    give(conn)
    ahead.heard(conn, NODE, {}, {a: False}, T + 5)
    assert ready(conn) == [] and give(conn, T + 6) == [a]
    ahead.heard(conn, NODE, {}, {a: False}, T + 9)
    assert ready(conn) == [a] and give(conn, T + 10) == []


def test_a_job_that_left_the_line_stops_its_download(conn):
    a, b = add(conn, "a"), add(conn, "b")
    give(conn)
    st.update_job(conn, a, cancel_requested=1)
    assert ahead.heard(conn, NODE, {a: None, b: None}, {}, T + 5) == [a]


def test_a_node_gone_quiet_or_started_again_gives_its_downloads_back(conn):
    a = add(conn, "a")
    give(conn)
    assert give(conn, T + 30, node="wrk-b") == []  # it is going elsewhere
    assert give(conn, T + 61, node="wrk-b") == [a]
    ahead.restarted(conn, "wrk-b")
    assert give(conn, T + 62) == [a]


def test_only_what_this_node_may_run_and_ready_there_only(conn):
    a, b = add(conn, "a"), add(conn, "b")
    assert give(conn, may=lambda job: job["job_id"] != a) == [b]
    ahead.heard(conn, NODE, {}, {b: True}, T + 1)
    assert ready(conn) == [b] and ready(conn, "wrk-b") == []


def test_a_compose_job_may_need_images_and_a_rerun_needs_nothing(conn):
    a = add(conn, "a", None, env={"MULEBOX_COMPOSE_FILES": "compose.yml"})
    row = st.require_job(conn, a)
    assert ahead.needs(row) and not ahead.needs({**row, "reuses": "job-x"})


COMPOSE = {"MULEBOX_COMPOSE_FILES": "compose.yml"}


def test_a_compose_job_is_only_looked_at_while_the_places_are_taken(conn):
    add(conn, "a"), add(conn, "b")
    give(conn)
    c, d, e = (add(conn, name, None, env=COMPOSE) for name in "cde")
    assert give(conn, T + 1, looks=True) == [c, d]  # two at a time
    ahead.heard(conn, NODE, {}, {c: True, d: ahead.MORE}, T + 2)
    assert ready(conn) == [c]  # it lacks nothing; the other waits for its turn
    assert give(conn, T + 3, looks=True) == [e]
    ahead.heard(conn, NODE, {}, {"job-a": True}, T + 4)
    assert give(conn, T + 5) == [d]


def test_a_node_that_downloads_takes_nothing_from_one_that_is_ready(conn):
    a = add(conn, "a")
    give(conn)
    ahead.heard(conn, NODE, {}, {a: True}, T + 1)
    assert give(conn, T + 2, node="wrk-b") == [a]
    assert ready(conn) == [a] and ready(conn, "wrk-b") == []


def test_one_that_still_stops_holds_its_place(conn):
    add(conn, "a"), add(conn, "b")
    assert give(conn, limit=1, ending=1) == []


def test_files_are_read_only_while_the_node_says_it_downloads(conn):
    a = add(conn, "a")
    give(conn)
    row = st.require_job(conn, a)
    assert ahead.fetching(conn, NODE, row, T + 30) and not ahead.fetching(conn, "wrk-b", row, T + 30)
    assert not ahead.fetching(conn, NODE, row, T + 61)
    assert not ahead.fetching(conn, NODE, {**row, "pinned_worker": "wrk-b"}, T + 30)
