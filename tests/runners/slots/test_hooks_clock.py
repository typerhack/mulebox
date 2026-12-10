"""A GitHub run waiting for a slot says GitHub's clock is running (M16.12): in its log, in
`status` and in `queue`, with its own limit when the hook could read it."""

import io

from mulebox.client import queue_view, report
from mulebox.common.protocol import JobState, MessageType
from mulebox.coordinator import run_limits
from mulebox.runners import hooks, job_timeout, reservation_file
from mulebox.worker.link import request

from .conftest import RUNNER
from .helpers import Clock, agent_job, finish_agent_job


def wait_then_run(gh_env, link, paths, local, limit, monkeypatch):
    monkeypatch.setattr(job_timeout, "read", lambda env, paths: limit)
    busy = agent_job(link, *local)
    seen = {}

    def look(clock):
        if clock.sleeps == 1:
            job_id = reservation_file.read(paths, RUNNER)
            seen["status"] = link.call(request(MessageType.STATUS, job_id=job_id)).body
            seen["queue"] = link.call(request(MessageType.QUEUE, limit=10)).body["jobs"]
        if clock.sleeps == 40:
            finish_agent_job(link, busy)

    clock = Clock(on_sleep=look)
    out = io.StringIO()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=out) == 0
    return out.getvalue(), seen


def test_the_runs_log_and_views_say_its_limit(gh_env, link, paths, local, store, monkeypatch):
    out, seen = wait_then_run(gh_env, link, paths, local, 30, monkeypatch)
    said = [line for line in out.splitlines() if "GitHub's time limit" in line]
    assert said == ["mulebox: GitHub's time limit counts this wait: timeout-minutes 30 for this "
                    "job, as it runs from when this runner took the job; limits on steps do not "
                    "count the wait"]  # once, not with every position
    assert seen["status"]["github_clock"] == {"timeout_min": 30}
    row = next(job for job in seen["queue"] if job["kind"] == "runner")
    assert row["github_clock"] == {"timeout_min": 30}
    lines = report.clock_lines({**seen["status"], "created_at": 100.0}, 160.0)
    assert lines == ["github: GitHub's time limit counts this wait: timeout-minutes 30 for this "
                     "job, 1m 00s of it waited so far"]
    table = queue_view.render_table(seen["queue"], row["created_at"] + 90, width=200)
    assert "  github: GitHub's time limit counts this wait: timeout-minutes 30 for this job, " \
           "1m 30s of it waited so far" in table
    job = store.get_job(reservation_file.read(paths, RUNNER))
    assert job["state"] == JobState.RUNNING
    with store.read() as conn:
        assert run_limits.of(conn, job["job_id"]) == 30
    status = link.call(request(MessageType.STATUS, job_id=job["job_id"])).body
    assert "github_clock" not in status and report.clock_lines(status, 0.0) == []


def test_an_unknown_limit_is_said_in_general(gh_env, link, paths, local, store, monkeypatch):
    out, seen = wait_then_run(gh_env, link, paths, local, None, monkeypatch)
    assert ("mulebox: GitHub's time limit counts this wait: the job's timeout-minutes (360 "
            "unless its workflow sets one)") in out
    assert seen["status"]["github_clock"] == {"timeout_min": None}
    assert report.clock_lines(seen["status"], 0.0)[0].endswith("(360 unless its workflow sets one)")


def test_a_slot_at_once_says_nothing_of_the_clock(gh_env, link, paths, monkeypatch):
    monkeypatch.setattr(job_timeout, "read", lambda env, paths: 30)
    out = io.StringIO()
    clock = Clock()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=out) == 0
    assert "GitHub's time limit" not in out.getvalue()


def test_a_limit_that_does_not_fit_is_left_unknown(link, store):
    for value in (0, -5, True, "30", 10**9):
        reply = link.call(request(
            MessageType.RESERVE, worker="build-1", repository="example-org/example-app",
            job="test", run_id="1", run_attempt="1", runner=RUNNER, github_timeout_min=value,
            idempotency_key=f"gh-{value!r}"))
        assert reply.type is MessageType.SUBMIT_OK, reply.body
        with store.read() as conn:
            assert run_limits.of(conn, reply.body["job_id"]) is None


def test_the_store_keeps_its_version_so_the_version_before_still_opens_it(store):
    """A table and no schema bump (run_limits.py): an upgrade that goes back by itself still
    finds a store its coordinator opens."""
    with store.read() as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(jobs)")}
    assert "github_timeout_min" not in columns


def test_an_isolated_runs_own_log_says_the_clock_while_it_waits(tmp_path):
    """The container's hook prints its one waiting line itself, so the clock is in it even if
    GitHub ends the run before the node answers (place_hook.py)."""
    import subprocess
    import sys

    from mulebox.runners import place_hook
    # Only the wait: what follows a missing answer kills the job's runner process.
    script = place_hook.STARTED_PY.split("if not isinstance(answer, dict):")[0]
    script = (script.replace(place_hook.IO_MOUNT, str(tmp_path))
              .replace(f"+ {place_hook.WAIT_S}", "+ 1.5"))
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin"}, timeout=30, check=False)
    assert ("mulebox: waiting for the node's answer; GitHub's time limit counts this wait: the "
            "job's timeout-minutes (360 unless its workflow sets one)") in done.stdout
