"""A runner's workspace given back after a run (M16.10): only the run's own containers removed,
and checked gone, before foreign files are given back through the helper container; said in the
run's log, within a budget for the started hook. No test talks to a real Docker daemon."""

import json
import os
import subprocess
import time
from datetime import datetime

import pytest

from mulebox.common.safepath import UnsafePath
from mulebox.runners import run_window, workspace_repair
from mulebox.runners.run_window import Record, Window
from mulebox.runners.workspace_repair import Foreign, foreign_files, repair
from mulebox.worker import reclaim
from mulebox.worker.docker import Docker, DockerMissing
from mulebox.worker.paths import NodePaths

RUNNER = "build-1-example-app"
ROOT_KEYS = ("jobs", "cache", "staging", "runners")
NOW = time.time()
RUN = Window(NOW - 600, NOW - 5)


def stamp(t):
    return datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d %H:%M:%S %z %Z")


@pytest.fixture
def paths(tmp_path):
    roots = {}
    for key in ROOT_KEYS:
        (tmp_path / "roots" / key).mkdir(parents=True)
        roots[key] = str(tmp_path / "roots" / key)
    return NodePaths.from_config(roots)


@pytest.fixture
def work(paths):
    folder = paths.runners / RUNNER / "_work" / "example-app" / "example-app"
    (folder / "storage" / "logs").mkdir(parents=True)
    (folder / "storage" / "logs" / "test.log").write_text("x")
    return paths.runners / RUNNER / "_work"


class Daemon:
    """`docker` behind the runner seam: containers as (id, working folder, created[, env]), `rm`
    takes them away unless told to keep some, helpers of an earlier hook as names; every call is
    kept, with its time limit."""

    def __init__(self, containers=(), missing=False, fail=(), keep=(), helpers=()):
        self.containers = [tuple(c) + ((),) * (4 - len(c)) for c in containers]
        self.calls, self.timeouts = [], []
        self.missing = missing
        self.fail = set(fail)
        self.keep = set(keep)
        self.helpers = list(helpers)

    def __call__(self, argv, env, cwd, timeout_s):
        if self.missing:
            raise DockerMissing("the docker command is not installed on this machine")
        args = tuple(argv[1:])
        self.calls.append(args)
        self.timeouts.append(timeout_s)
        if args[0] in self.fail:
            return subprocess.CompletedProcess([], 1, "", f"{args[0]} failed")
        if args[0] == "ps" and f"label={reclaim.LABEL_RUNNER}={RUNNER}" in args:
            return subprocess.CompletedProcess([], 0, "".join(f"{h}\n" for h in self.helpers), "")
        if args[0] == "ps" and any(a.startswith("name=^") for a in args):
            name = [a for a in args if a.startswith("name=^")][0][6:-1]
            return subprocess.CompletedProcess([], 0, "x\n" if name in self.helpers else "", "")
        if args[0] == "ps":
            out = "".join(f"{c[0]}\t{c[1]}\t{stamp(c[2])}\t{c[0]}-1\texample-app\tdb\n"
                          for c in self.containers)
            return subprocess.CompletedProcess([], 0, out, "")
        if args[0] == "inspect":
            envs = {c[0]: list(c[3]) for c in self.containers}
            if args[3] not in envs:
                return subprocess.CompletedProcess([], 1, "", "No such container")
            return subprocess.CompletedProcess([], 0, json.dumps(envs[args[3]]) + "\n", "")
        if args[0] == "rm":
            self.helpers = [h for h in self.helpers if h not in args]
            self.containers = [c for c in self.containers
                               if c[0] not in args or c[0] in self.keep]
        return subprocess.CompletedProcess([], 0, "", "")

    def of(self, verb):
        return [c for c in self.calls if c[0] == verb]


def ran(paths, *windows, current=None):
    """The runner's record, as the hooks leave it."""
    run_window._write(paths, RUNNER, Record(current, tuple(windows)))


def counts(*found):
    """foreign_files answering each count in turn."""
    answers = iter(found)
    return lambda work, uid, deadline=None: next(answers)


def test_foreign_files_counts_entries_another_user_owns_never_through_a_link(work, tmp_path):
    outside = tmp_path / "outside"
    (outside / "deep").mkdir(parents=True)
    (work / "link").symlink_to(outside)
    os.link(work / "example-app" / "example-app" / "storage" / "logs" / "test.log",
            tmp_path / "other-name")
    assert foreign_files(work, os.getuid()).count == 0
    other = foreign_files(work, os.getuid() + 1)
    # example-app, example-app/example-app, storage, logs, test.log and the link itself
    assert other.count == 6 and other.linked == 1 and other.whole
    assert len(other.examples) == workspace_repair.EXAMPLES
    assert foreign_files(work, os.getuid() + 1, deadline=time.monotonic() - 1).whole is False


def test_only_the_runs_containers_go_and_only_then_are_files_given_back(paths, work,
                                                                       monkeypatch):
    mine = str(work / "example-app" / "example-app")
    other = str(paths.runners / "build-1-other" / "_work" / "x")
    ran(paths, RUN)
    daemon = Daemon([("c1", mine, NOW - 300), ("owners", mine, NOW - 86400),
                     ("queued", mine, RUN.start - 30), ("c2", other, NOW - 300)])
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(
        Foreign(12, ["example-app/example-app/storage"]), Foreign(0)))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 12
    assert daemon.of("rm") == [("rm", "--force", "--volumes", "c1")]
    assert [c[0] for c in daemon.containers] == ["owners", "queued", "c2"]
    helper = daemon.of("run")
    assert len(helper) == 1 and reclaim.HELPER_IMAGE in helper[0]
    assert f"type=bind,source={work},target={reclaim.MOUNT_AT}" in helper[0]
    assert f"{reclaim.LABEL_RUNNER}={RUNNER}" in helper[0]
    assert daemon.calls.index(daemon.of("rm")[0]) < daemon.calls.index(helper[0])
    assert said[0].startswith("left alone 2 containers started from this runner's workspace "
                              "outside a run")
    assert said[1] == ("removed the 1 container a run of this runner left, with their anonymous "
                       "volumes, before checking its files: c1-1 (project example-app, "
                       "service db)")
    assert "12 files are owned by another user (such as example-app/example-app/storage)" \
        in said[2] and "gave 12 files back to the runner's user, no sudo needed" in said[2]
    assert run_window.read(paths, RUNNER) == Record()  # its containers proven gone: forgotten


def test_with_no_record_of_a_run_no_container_is_removed(paths, work):
    daemon = Daemon([("c1", str(work), NOW - 300)])
    said = []
    repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon))
    assert daemon.of("rm") == [] and "left alone 1 container" in said[0]


def test_a_container_naming_another_run_is_left_and_one_naming_this_run_goes(paths, work):
    ran(paths, Window(RUN.start, RUN.end, "4242"))
    daemon = Daemon([("theirs", str(work), NOW - 300, ["GITHUB_RUN_ID=9999"]),
                     ("ours", str(work), NOW - 300, ["GITHUB_RUN_ID=4242"])])
    said = []
    repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon))
    assert daemon.of("rm") == [("rm", "--force", "--volumes", "ours")]


@pytest.mark.parametrize("make,why", [
    (lambda w: Daemon([("c1", w, NOW - 300)], keep={"c1"}), "a container of the run"),
    (lambda w: Daemon([("c1", w, NOW - 300)], fail={"rm"}), "a container of the run"),
    (lambda w: Daemon([("c1", w, NOW - 300)], fail={"inspect"}), "a container that may be"),
])
def test_files_are_not_given_back_while_a_container_of_the_run_may_write(
        paths, work, monkeypatch, make, why):
    ran(paths, RUN)
    daemon = make(str(work))
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(3, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 0
    assert daemon.of("run") == []
    assert f"not given back, as {why}" in said[-1] and "next hook tries again" in said[-1]
    assert run_window.read(paths, RUNNER).pending == (RUN,)  # kept for the next hook


def test_a_run_whose_removal_failed_twice_is_still_known_to_the_next_runs(paths, work,
                                                                        monkeypatch):
    """The next started hook records its own run; the one before stays until proven clean."""
    ran(paths, RUN)
    stuck = Daemon([("c1", str(work), NOW - 300)], fail={"rm"})
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(
        Foreign(1, ["a"]), Foreign(1, ["a"]), Foreign(1, ["a"]), Foreign(0)))
    repair(paths, RUNNER, "build-1", print, docker=Docker(stuck))
    run_window.begin(paths, RUNNER, NOW, "4243")  # the next run starts
    run_window.end(paths, RUNNER, NOW + 1)
    repair(paths, RUNNER, "build-1", print, docker=Docker(stuck))
    assert run_window.read(paths, RUNNER).pending[0] == RUN
    said = []
    assert repair(paths, RUNNER, "build-1", said.append,
                  docker=Docker(Daemon([("c1", str(work), NOW - 300)]))) == 1
    assert "removed the 1 container" in said[0]
    assert run_window.read(paths, RUNNER) == Record()


def test_a_doubtful_container_after_a_crash_is_named_kept_and_holds_the_files(paths, work,
                                                                             monkeypatch):
    crashed = Window(NOW - 3000, NOW - 2900, until=NOW - 10)
    ran(paths, crashed)
    daemon = Daemon([("gap", str(work), NOW - 1000)])
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(3, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 0
    assert daemon.of("rm") == [] and daemon.of("run") == []
    assert "gap-1 (project example-app, service db)" in said[0]
    assert "docker rm --force --volumes <name>" in said[0]
    assert "a container that may be the run's is still there" in said[-1]
    assert run_window.read(paths, RUNNER).pending == (crashed,)


def test_a_clean_workspace_says_nothing_and_runs_no_helper(paths, work):
    ran(paths, RUN)
    daemon = Daemon()
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 0
    assert said == [] and daemon.of("run") == [] and daemon.of("rm") == []


def test_a_helper_an_earlier_hook_left_is_removed_first(paths, work):
    daemon = Daemon(helpers=["mulebox-reclaim-job-1"])
    repair(paths, RUNNER, "build-1", print, docker=Docker(daemon))
    assert daemon.calls[0][:2] == ("ps", "--all")
    assert ("rm", "--force", "mulebox-reclaim-job-1") in daemon.calls


def test_a_helper_that_cannot_be_proven_gone_stops_the_repair(paths, work, monkeypatch):
    monkeypatch.setattr(reclaim.time, "sleep", lambda s: None)
    daemon = Daemon(helpers=["mulebox-reclaim-job-1"], fail={"rm"})
    with pytest.raises(reclaim.HelperStayed):
        repair(paths, RUNNER, "build-1", print, docker=Docker(daemon), budget_s=0.05)
    assert daemon.of("run") == []


def test_one_deadline_bounds_every_call_and_count(paths, work, monkeypatch):
    ran(paths, RUN)
    deadlines = []

    def count(work_, uid, deadline=None):
        deadlines.append(deadline)
        return Foreign(1, ["a"]) if len(deadlines) == 1 else Foreign(0)

    monkeypatch.setattr(workspace_repair, "foreign_files", count)
    daemon = Daemon([("c1", str(work), NOW - 300)])
    repair(paths, RUNNER, "build-1", print, docker=Docker(daemon), budget_s=30)
    assert len(deadlines) == 2 and all(d is not None for d in deadlines)
    assert all(t <= 30 for t in daemon.timeouts)
    late, said = Daemon([("c1", str(work), NOW - 300)]), []
    repair(paths, RUNNER, "build-1", said.append, docker=Docker(late), budget_s=0)
    assert late.calls == [] and said[0].startswith("WARNING: Docker does not answer")


def test_hard_linked_and_stubborn_files_are_said(paths, work, monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(
        Foreign(5, ["a"], linked=0), Foreign(3, ["a"], linked=2)))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(Daemon())) == 2
    assert "2 files with more than one name kept their owner" in said[-1]
    assert said[-1].endswith("; 1 file could not be given back")


def test_a_failed_helper_is_said_and_never_raised(paths, work, monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))
    said = []
    daemon = Daemon(fail={"run"})
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 0
    assert "giving them back failed" in said[-1] and "next hook tries again" in said[-1]


def test_the_started_hooks_budget_leaves_the_helper_to_the_completed_hook(paths, work,
                                                                         monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))
    said, daemon = [], Daemon()
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon),
                  budget_s=workspace_repair.MIN_HELPER_S - 1) == 0
    assert daemon.of("run") == [] and "the job-completed hook does it" in said[-1]


def test_the_helper_gets_what_is_left_of_the_budget(paths, work, monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(
        Foreign(1, ["a"]), Foreign(0), Foreign(1, ["a"]), Foreign(0)))
    seen = []
    monkeypatch.setattr(reclaim, "reclaim_runner_dir",
                        lambda docker, paths_, folder, worker, timeout, **kw: seen.append(timeout))
    repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon()), budget_s=60)
    assert 40 < seen[0] <= 60 - workspace_repair.GONE_RESERVE_S
    repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon()))  # completed: no budget
    assert seen[1] == reclaim.TIMEOUT_S


def test_no_docker_says_what_to_do(paths, work, monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append,
                  docker=Docker(Daemon(missing=True))) == 0
    assert "no Docker here" in said[-1] and "EACCES" in said[-1]


def test_an_isolated_runner_or_a_bad_name_is_left_alone(paths):
    daemon = Daemon()
    (paths.runners / "place-1").mkdir()
    assert repair(paths, "place-1", "build-1", print, docker=Docker(daemon)) == 0
    assert daemon.calls == []
    with pytest.raises(UnsafePath):
        repair(paths, "../etc", "build-1", print, docker=Docker(daemon))


def test_a_workspace_that_is_a_link_is_never_followed(paths, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (paths.runners / RUNNER).mkdir()
    (paths.runners / RUNNER / "_work").symlink_to(tmp_path / "elsewhere")
    daemon = Daemon()
    assert repair(paths, RUNNER, "build-1", print, docker=Docker(daemon)) == 0
    assert daemon.calls == []


def test_a_helper_not_proven_gone_is_remembered_until_it_is(paths, work, monkeypatch):
    """Docker that cannot list proves nothing: the recorded helper must be seen gone first."""
    monkeypatch.setattr(reclaim.time, "sleep", lambda s: None)
    run_window.helper_left(paths, RUNNER, "mulebox-reclaim-job-1")
    with pytest.raises(reclaim.HelperStayed):
        repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon(fail={"ps", "rm"})),
               budget_s=0.05)
    assert run_window.read(paths, RUNNER).helper == "mulebox-reclaim-job-1"
    repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon()))
    assert run_window.read(paths, RUNNER).helper is None


def test_a_helper_that_timed_out_and_stayed_is_remembered(paths, work, monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))

    def stays(*a, named=None, **k):
        named("mulebox-reclaim-job-2")  # kept before it starts
        raise reclaim.HelperStayed("mulebox-reclaim-job-2")

    monkeypatch.setattr(reclaim, "reclaim_runner_dir", stays)
    with pytest.raises(reclaim.HelperStayed):
        repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon()))
    assert run_window.read(paths, RUNNER).helper == "mulebox-reclaim-job-2"


def test_with_no_helper_named_docker_down_is_a_warning_and_the_run_goes_on(paths, work,
                                                                           monkeypatch):
    """A helper's name is kept before it starts, so with none named none can be running."""
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append,
                  docker=Docker(Daemon(fail={"ps", "rm"})), budget_s=5) == 0
    assert said[0].startswith("WARNING: Docker does not answer")
    assert "not given back, as Docker does not answer in time" in said[-1]


def test_a_helper_named_while_docker_is_down_stops_the_repair(paths, work, monkeypatch):
    monkeypatch.setattr(reclaim.time, "sleep", lambda s: None)
    run_window.helper_left(paths, RUNNER, "mulebox-reclaim-job-7")
    with pytest.raises(reclaim.HelperStayed) as raised:
        repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon(fail={"ps", "rm"})),
               budget_s=0.05)
    assert raised.value.name == "mulebox-reclaim-job-7"
    assert run_window.read(paths, RUNNER).helper == "mulebox-reclaim-job-7"


def test_a_name_kept_by_a_hook_killed_before_its_helper_started_is_proven_absent(paths, work):
    run_window.helper_left(paths, RUNNER, "mulebox-reclaim-job-8")  # never started
    daemon = Daemon()
    repair(paths, RUNNER, "build-1", print, docker=Docker(daemon))
    assert ("rm", "--force", "mulebox-reclaim-job-8") in daemon.calls
    assert run_window.read(paths, RUNNER).helper is None


def test_the_helpers_name_is_kept_before_it_starts_and_cleared_after(paths, work,
                                                                    monkeypatch):
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"]),
                                                                  Foreign(0)))
    seen = []

    class Watching(Daemon):
        def __call__(self, argv, env, cwd, timeout_s):
            if argv[1] == "run":
                seen.append(run_window.read(paths, RUNNER).helper)
            return super().__call__(argv, env, cwd, timeout_s)

    daemon = Watching()
    assert repair(paths, RUNNER, "build-1", print, docker=Docker(daemon)) == 1
    helper = daemon.of("run")[0]
    assert seen == [helper[helper.index("--name") + 1]]
    assert run_window.read(paths, RUNNER).helper is None


class Spawning(Daemon):
    """A daemon where removing the run's containers brings another up (a restart policy)."""

    def __init__(self, *a, spawn=(), **k):
        super().__init__(*a, **k)
        self.spawn = list(spawn)

    def __call__(self, argv, env, cwd, timeout_s):
        done = super().__call__(argv, env, cwd, timeout_s)
        if argv[1] == "rm" and self.spawn:
            self.containers.append(tuple(self.spawn.pop()) + ((),) * 1)
        return done


@pytest.mark.parametrize("spawned,why", [
    (("new", NOW - 100), "a container of the run that wrote them"),  # the run's, by time
    (("late", NOW + 3), "may be the run's"),  # doubtful after a crashed run
])
def test_removal_is_judged_by_the_whole_new_listing(paths, work, monkeypatch, spawned, why):
    crashed = Window(NOW - 600, NOW - 100, until=NOW + 60)
    ran(paths, crashed)
    daemon = Spawning([("c1", str(work), NOW - 300)], spawn=[(spawned[0], str(work), spawned[1])])
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(1, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, docker=Docker(daemon)) == 0
    assert daemon.of("run") == [] and why in said[-1]
    assert spawned[0] in " ".join(said)
    assert run_window.read(paths, RUNNER).pending == (crashed,)
