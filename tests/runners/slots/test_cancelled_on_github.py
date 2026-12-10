"""A GitHub run cancelled on GitHub (M16.10): the runner's diary says so, the completed hook
releases the slot with it, and `mulebox status` names GitHub and the time it waited here."""

import io
import time

import pytest

from mulebox.client import job_commands
from mulebox.common.protocol import MessageType
from mulebox.coordinator import store as st
from mulebox.runners import hooks, reservation_file
from mulebox.worker.link import request

from .conftest import RUNNER
from .helpers import Clock


def test_a_run_cancelled_on_github_says_so_in_its_status(gh_env, link, paths, store):
    clock = Clock()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=io.StringIO()) == 0
    job_id = reservation_file.read(paths, RUNNER)
    diag = paths.runners / RUNNER / "_diag"
    diag.mkdir()
    stamp = "[2026-12-10 09:30:00Z INFO StepsRunner]"
    (diag / "Worker_20261210-090000-utc.log").write_text("\n".join([
        f"{stamp} Processing step: DisplayName='Backend tests'",
        f"{stamp} Job cancellation request received",
        f"{stamp} Step result: Cancelled",
        f"{stamp} Current state: job state = 'Canceled'"]))
    assert hooks.completed(gh_env, link, paths, out=io.StringIO()) == 0
    with store.write() as conn:  # as if it had waited 21 minutes of a 30-minute run
        job = st.require_job(conn, job_id)
        st.update_job(conn, job_id, created_at=job["finished_at"] - 1800,
                      started_at=job["finished_at"] - 540)
    body = link.call(request(MessageType.STATUS, job_id=job_id)).body
    assert body["cancelled_by"] == "github" and round(body["waited_s"]) == 1260
    assert body["ci_result"]["outcome"] == "cancelled"
    line = job_commands._status_line(job_id, body)
    assert line.startswith(f"job {job_id} cancelled on GitHub after 30m 00s, 21m 00s of it "
                           "waiting here")


def test_a_run_that_passed_names_no_canceller(gh_env, link, paths, store):
    clock = Clock()
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    hooks.completed({**gh_env, "GITHUB_JOB_STATUS": "success"}, link, paths, out=io.StringIO())
    body = link.call(request(MessageType.STATUS, job_id=job_id)).body
    assert "cancelled_by" not in body and "waited_s" not in body


def test_cancelling_a_github_run_in_a_slot_says_only_github_can_stop_it(gh_env, link, paths,
                                                                        store):
    from mulebox.common.cancel_lines import cancel_reply_line

    clock = Clock()
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    body = link.call(request(MessageType.CANCEL, job_id=job_id)).body
    assert body["was"] == "running" and body["kind"] == "runner"
    assert "which mulebox cannot stop" in cancel_reply_line(job_id, body)


def test_a_release_after_a_long_repair_ends_the_run_when_it_ended(gh_env, link, paths, store):
    clock = Clock()
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    with store.write() as conn:  # granted 100 s ago
        st.update_job(conn, job_id, created_at=time.time() - 400, started_at=time.time() - 100)
    link.call(request(MessageType.RELEASE, job_id=job_id, outcome="cancelled", ended_s_ago=60))
    job = store.get_job(job_id)
    assert 35 <= job["duration_s"] <= 45  # 100 s since the grant, less the 60 s of repair


@pytest.mark.parametrize("ago", [-5, 0, "60", True, 10_000])
def test_an_odd_ended_s_ago_is_ignored(gh_env, link, paths, store, ago):
    clock = Clock()
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    before = time.time()
    link.call(request(MessageType.RELEASE, job_id=job_id, outcome="passed", ended_s_ago=ago))
    assert store.get_job(job_id)["finished_at"] >= before


def test_the_end_is_never_before_the_run_began(gh_env, link, paths, store):
    clock = Clock()
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    link.call(request(MessageType.RELEASE, job_id=job_id, outcome="passed", ended_s_ago=600))
    job = store.get_job(job_id)
    assert job["finished_at"] == job["started_at"] and job["duration_s"] == 0
