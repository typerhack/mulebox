"""A run that leaves the line while it waits (M16.15): GitHub cancels it, which only the
runner's diary says, or its hook is gone and the runner's next job finds its reservation."""

import io

from mulebox.common.protocol import JobState, MessageType, Outcome
from mulebox.coordinator import store as st
from mulebox.runners import cancel_watch, hooks, layout, reservation_file
from mulebox.worker.link import request

from .conftest import RUNNER
from .helpers import Clock, agent_job, finish_agent_job

STAMP = "[2026-12-12 07:54:39Z INFO Worker]"
CANCEL = f"{STAMP} Cancellation/Shutdown message received.\n"
DIARY = "Worker_20261212-075245-utc.log"


def _diary(paths, text=""):
    diag = paths.runners / RUNNER / "_diag"
    diag.mkdir(parents=True, exist_ok=True)
    path = diag / DIARY
    path.write_text(text)
    return path


def _append(path, text):
    with path.open("a") as fh:
        fh.write(text)


def _started(gh_env, link, paths, clock, **env):
    out = io.StringIO()
    code = hooks.started({**gh_env, **env}, "build-1", link, paths, clock=clock,
                         sleep=clock.sleep, out=out)
    return code, out.getvalue()


def test_a_run_cancelled_on_github_while_it_waits_leaves_the_line(gh_env, link, paths, store,
                                                                 local):
    agent_job(link, *local)  # the only slot is taken
    diary = _diary(paths, f"{STAMP} Job message received.\n")

    def cancel(clock):
        if clock.sleeps == 3:
            _append(diary, CANCEL)

    code, out = _started(gh_env, link, paths, Clock(on_sleep=cancel))
    assert code == layout.CANCELLED_EXIT and "mulebox: error [hook.cancelled]: GitHub cancelled the run" in out
    assert reservation_file.read(paths, RUNNER) is None
    with store.read() as conn:
        (job,) = st.select_jobs(conn, "kind = 'runner'")
    assert job["state"] == JobState.FINISHED and job["outcome"] == Outcome.CANCELLED


def test_a_cancel_written_before_the_hook_began_counts(gh_env, link, paths, store, local):
    agent_job(link, *local)
    _diary(paths, CANCEL)  # cancelled during the job's setup, before its hook ran
    code, out = _started(gh_env, link, paths, Clock())
    assert code == layout.CANCELLED_EXIT and "[hook.cancelled]" in out


def test_an_earlier_jobs_diary_is_never_read(gh_env, link, paths, local):
    busy = agent_job(link, *local)
    older = _diary(paths, CANCEL)  # the job before, its own diary
    older.rename(older.with_name("Worker_20261212-070000-utc.log"))
    _diary(paths, f"{STAMP} Job message received.\n")  # this job's

    def free(clock):
        if clock.sleeps == 5:
            finish_agent_job(link, busy)

    code, out = _started(gh_env, link, paths, Clock(on_sleep=free))
    assert code == 0 and "build slot granted" in out


def test_the_next_run_on_a_runner_ends_the_reservation_an_earlier_one_left(gh_env, link, paths,
                                                                          store):
    earlier = link.call(request(
        MessageType.RESERVE, worker="build-1", repository="example-org/example-app", job="test",
        run_id="4141", run_attempt="1", runner=RUNNER, branch="main")).body["job_id"]
    reservation_file.write(paths, RUNNER, earlier)  # its hook was killed, its run cancelled
    code, out = _started(gh_env, link, paths, Clock())
    assert code == 0 and f"an earlier run's reservation on this runner ({earlier}) left" in out
    assert store.get_job(earlier)["outcome"] == Outcome.INTERRUPTED
    assert reservation_file.read(paths, RUNNER) != earlier


def test_a_retried_hook_keeps_its_own_reservation(gh_env, link, paths, store):
    assert _started(gh_env, link, paths, Clock())[0] == 0
    job_id = reservation_file.read(paths, RUNNER)
    code, out = _started(gh_env, link, paths, Clock())
    assert code == 0 and "left the line" not in out
    assert store.get_job(job_id)["state"] == JobState.RUNNING


def test_the_watch_reads_a_diary_written_after_it_began_and_a_line_cut_in_two(paths):
    runner = paths.runners / RUNNER
    runner.mkdir(parents=True)
    watch = cancel_watch.CancelWatch(runner)  # no diary yet: the first one is the job's
    assert not watch.cancelled()
    diary = _diary(paths, f"{STAMP} Job message received.\n{STAMP} Cancellation/Shut")
    assert not watch.cancelled()
    _append(diary, "down message received.\n")
    assert watch.cancelled()


def test_the_watch_never_follows_a_link(paths, tmp_path):
    runner = paths.runners / RUNNER
    (runner / "_diag").mkdir(parents=True)
    elsewhere = tmp_path / "elsewhere.log"
    elsewhere.write_text("")
    (runner / "_diag" / DIARY).symlink_to(elsewhere)
    watch = cancel_watch.CancelWatch(runner)
    _append(elsewhere, CANCEL)
    assert not watch.cancelled()


def test_a_slot_granted_to_a_cancelled_run_goes_back(gh_env, link, paths, store):
    _diary(paths, CANCEL)  # the slot is free, but GitHub has already cancelled the run
    code, out = _started(gh_env, link, paths, Clock())
    assert code == layout.CANCELLED_EXIT and "[hook.cancelled]" in out and "build slot granted" not in out
    with store.read() as conn:
        (job,) = st.select_jobs(conn, "kind = 'runner'")
    assert job["state"] == JobState.FINISHED and job["outcome"] == Outcome.CANCELLED


def test_a_lost_link_while_ending_the_earlier_reservation_is_retried(gh_env, link, paths, store):
    from mulebox.worker.link import LinkError

    earlier = link.call(request(
        MessageType.RESERVE, worker="build-1", repository="example-org/example-app", job="test",
        run_id="4141", run_attempt="1", runner=RUNNER, branch="main")).body["job_id"]
    reservation_file.write(paths, RUNNER, earlier)

    class DropsOneRelease:
        dropped = False

        def call(self, msg):
            if msg.type is MessageType.RELEASE and not self.dropped:
                self.dropped = True
                raise LinkError("unreachable (test)")
            return link.call(msg)

    clock = Clock()
    out = io.StringIO()
    code = hooks.started(gh_env, "build-1", DropsOneRelease(), paths, clock=clock,
                         sleep=clock.sleep, out=out)
    assert code == 0 and store.get_job(earlier)["outcome"] == Outcome.INTERRUPTED


def test_a_cancel_past_the_first_megabyte_is_found_in_one_look(paths):
    runner = paths.runners / RUNNER
    _diary(paths, "x" * (cancel_watch.CHUNK + 10) + "\n" + CANCEL)
    assert cancel_watch.CancelWatch(runner).cancelled()


def test_giving_up_keeps_a_file_that_still_names_an_earlier_job(gh_env, paths, store, link):
    reservation_file.write(paths, RUNNER, "job-01AAAAAAAAAAAAAAAAAAAAAAAA")
    from mulebox.runners import hook_leave

    mine = link.call(request(
        MessageType.RESERVE, worker="build-1", repository="example-org/example-app", job="test",
        run_id="4343", run_attempt="1", runner=RUNNER, branch="main")).body["job_id"]
    hook_leave.let_go(link, paths, RUNNER, mine, Outcome.CANCELLED)
    assert reservation_file.read(paths, RUNNER) == "job-01AAAAAAAAAAAAAAAAAAAAAAAA"


def test_the_job_s_own_text_never_passes_for_a_cancel(paths):
    """The diary holds the job's message and scripts: a cancel there must not let it end."""
    runner = paths.runners / RUNNER
    _diary(paths, "".join([
        f'{STAMP} Job message:\n  "displayName": "Cancellation/Shutdown message received.",\n',
        'echo "Cancellation/Shutdown message received."\n',
        "Cancellation/Shutdown message received.\n",
        f"{STAMP} Cancellation/Shutdown message received. Not quite\n",
        f'  "script": "{STAMP} Cancellation/Shutdown message received."\n',
        "x" * (cancel_watch.LINE_MAX + 5) + CANCEL,  # inside one overlong line of the job's
    ]))
    assert not cancel_watch.CancelWatch(runner).cancelled()


def test_an_overlong_line_cut_between_looks_is_skipped_to_its_end(paths):
    runner = paths.runners / RUNNER
    diary = _diary(paths, "x" * (cancel_watch.LINE_MAX + 5))
    watch = cancel_watch.CancelWatch(runner)
    assert not watch.cancelled()
    _append(diary, CANCEL.rstrip("\n"))
    assert not watch.cancelled()
    _append(diary, "\n" + CANCEL)
    assert watch.cancelled()
