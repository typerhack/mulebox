"""Both runner hooks give the runner's workspace back (M16.10): the started hook once its slot is
granted, with the run before it and a budget, the completed hook before it releases the slot,
with the run that just ended, whatever the job's result; the release says when the run ended."""

import io
import subprocess
import time
from datetime import datetime

from mulebox.common.protocol import JobState, MessageType, Outcome
from mulebox.runners import hooks, reservation_file, run_window, workspace_repair
from mulebox.worker.docker import Docker

from .conftest import RUNNER
from .helpers import Clock


def _recording(store, seen, windows=None):
    def repair(paths, runner, worker, say, *, window=None, docker=None, budget_s=None):
        job_id = reservation_file.read(paths, runner)
        seen.append((runner, worker, store.get_job(job_id)["state"] if job_id else None))
        if windows is not None:
            windows.append((window, budget_s))
        say("checked the workspace")
        return 0
    return repair


class Recorded:
    """A link that keeps every request it passes on."""

    def __init__(self, link):
        self.link, self.sent = link, []

    def call(self, msg):
        self.sent.append(msg)
        return self.link.call(msg)


def test_started_and_completed_each_check_the_workspace_while_the_slot_is_held(
        gh_env, link, paths, store, monkeypatch):
    seen = []
    monkeypatch.setattr(workspace_repair, "repair", _recording(store, seen))
    clock, out = Clock(), io.StringIO()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=out) == 0
    job_id = reservation_file.read(paths, RUNNER)
    done = io.StringIO()
    assert hooks.completed({**gh_env, "GITHUB_JOB_STATUS": "cancelled"}, link, paths, out=done,
                           worker="build-1") == 0
    assert seen == [(RUNNER, "build-1", JobState.RUNNING), (RUNNER, "build-1", JobState.RUNNING)]
    assert out.getvalue().index("build slot granted") < out.getvalue().index("checked the")
    assert done.getvalue().index("checked the") < done.getvalue().index("released")
    assert store.get_job(job_id)["outcome"] == Outcome.CANCELLED


def test_each_hook_hands_on_its_run_and_the_started_one_a_budget(gh_env, link, paths, store,
                                                                  monkeypatch):
    (paths.runners / RUNNER).mkdir(parents=True)
    windows = []
    monkeypatch.setattr(workspace_repair, "repair", _recording(store, [], windows))
    clock = Clock()
    for run in ("4242", "4243"):
        env = {**gh_env, "GITHUB_RUN_ID": run}
        assert hooks.started(env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                             out=io.StringIO()) == 0
        hooks.completed(env, link, paths, out=io.StringIO(), worker="build-1")
    (first, budget), (ended, none), (before, budget_2), (ended_2, _) = windows
    assert first is None and budget == budget_2 == workspace_repair.START_BUDGET_S
    assert none is None and ended.end is not None and ended.start <= ended.end
    assert before == ended  # the next run's start checks the run before it
    assert ended_2.start >= ended.end
    assert run_window.read(paths, RUNNER) == ended_2


def test_the_release_says_how_long_ago_the_run_ended(gh_env, link, paths, store, monkeypatch):
    def slow(*a, **k):
        time.sleep(0.2)  # the repair, after the run ended
        return 0

    clock, recorded = Clock(), Recorded(link)
    hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                  out=io.StringIO())
    job_id = reservation_file.read(paths, RUNNER)
    monkeypatch.setattr(workspace_repair, "repair", slow)
    hooks.completed(gh_env, recorded, paths, out=io.StringIO())
    release = [m for m in recorded.sent if m.type is MessageType.RELEASE][0]
    assert release.body["ended_s_ago"] >= 0.2
    job = store.get_job(job_id)
    assert job["finished_at"] <= time.time() - 0.15


def test_completed_checks_the_workspace_even_with_no_reservation(gh_env, link, paths, store,
                                                                 monkeypatch):
    seen = []
    monkeypatch.setattr(workspace_repair, "repair", _recording(store, seen))
    out = io.StringIO()
    assert hooks.completed(gh_env, link, paths, out=out) == 0
    assert seen == [(RUNNER, "", None)] and "no build slot reservation" in out.getvalue()


def test_a_failing_check_never_fails_the_hook(gh_env, link, paths, store, monkeypatch):
    def broken(*a, **k):
        raise PermissionError("no access (test)")

    monkeypatch.setattr(workspace_repair, "repair", broken)
    clock = Clock()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=io.StringIO()) == 0
    assert hooks.completed(gh_env, link, paths, out=io.StringIO()) == 0


def test_root_files_left_by_a_cancelled_run_are_given_back_in_the_runs_log(
        gh_env, link, paths, store, monkeypatch):
    work = paths.runners / RUNNER / "_work"
    (work / "example-app").mkdir(parents=True)
    calls, containers = [], []

    def daemon(argv, env, cwd, timeout_s):
        args = tuple(argv[1:])
        calls.append(args)
        if args[0] == "ps":
            out = "".join(f"{c}\t{work / 'example-app'}\t{at}\n" for c, at in containers)
            return subprocess.CompletedProcess([], 0, out, "")
        if args[0] == "rm":
            containers[:] = [c for c in containers if c[0] not in args]
        return subprocess.CompletedProcess([], 0, "", "")

    clock = Clock()
    assert hooks.started(gh_env, "build-1", link, paths, clock=clock, sleep=clock.sleep,
                         out=io.StringIO(), docker=Docker(daemon)) == 0  # nothing foreign yet
    created = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z %Z")
    containers.append(("tests", created))  # the run's own, still writing as it was cancelled
    answers = iter([workspace_repair.Foreign(2, ["example-app/vendor"]),
                    workspace_repair.Foreign(0)])
    monkeypatch.setattr(workspace_repair, "foreign_files",
                        lambda w, uid, deadline=None: next(answers))
    out = io.StringIO()
    assert hooks.completed(gh_env, link, paths, out=out, worker="build-1",
                           docker=Docker(daemon)) == 0
    said = out.getvalue()
    assert "removed 1 container a run of this runner left" in said
    assert "mulebox: in this runner's workspace 2 files are owned by another user" in said
    assert "gave 2 files back to the runner's user, no sudo needed" in said
    assert [c[0] for c in calls] == ["ps", "ps", "rm", "ps", "run"]
