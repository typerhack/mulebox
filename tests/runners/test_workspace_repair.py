"""A runner's workspace given back after a run (M16.10): only the run's own containers removed,
and checked gone, before foreign files are given back through the helper container; said in the
run's log, within a budget for the started hook. No test talks to a real Docker daemon."""

import os
import subprocess
import time
from datetime import datetime

import pytest

from mulebox.common.safepath import UnsafePath
from mulebox.runners import workspace_repair
from mulebox.runners.run_window import Window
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
    """`docker` behind the runner seam: containers as (id, working folder, created), `rm` takes
    them away unless told to keep some, every call is kept."""

    def __init__(self, containers=(), missing=False, fail=(), keep=()):
        self.containers = list(containers)
        self.calls = []
        self.missing = missing
        self.fail = set(fail)
        self.keep = set(keep)

    def __call__(self, argv, env, cwd, timeout_s):
        if self.missing:
            raise DockerMissing("the docker command is not installed on this machine")
        args = tuple(argv[1:])
        self.calls.append(args)
        if args[0] in self.fail:
            return subprocess.CompletedProcess([], 1, "", f"{args[0]} failed")
        if args[0] == "ps":
            out = "".join(f"{cid}\t{folder}\t{stamp(t)}\n" for cid, folder, t in self.containers)
            return subprocess.CompletedProcess([], 0, out, "")
        if args[0] == "rm":
            self.containers = [c for c in self.containers
                               if c[0] not in args or c[0] in self.keep]
        return subprocess.CompletedProcess([], 0, "", "")

    def of(self, verb):
        return [c for c in self.calls if c[0] == verb]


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
    daemon = Daemon([("c1", mine, NOW - 300), ("owners", mine, NOW - 86400),
                     ("c2", other, NOW - 300)])
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(
        Foreign(12, ["example-app/example-app/storage"]), Foreign(0)))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, window=RUN,
                  docker=Docker(daemon)) == 12
    assert daemon.of("rm") == [("rm", "--force", "--volumes", "c1")]
    assert [c[0] for c in daemon.containers] == ["owners", "c2"]
    helper = daemon.of("run")
    assert len(helper) == 1 and reclaim.HELPER_IMAGE in helper[0]
    assert f"type=bind,source={work},target={reclaim.MOUNT_AT}" in helper[0]
    assert daemon.calls.index(daemon.of("rm")[0]) < daemon.calls.index(helper[0])
    assert said[0].startswith("left alone 1 container started from this runner's workspace "
                              "outside a run")
    assert said[1].startswith("removed 1 container a run of this runner left")
    assert "12 files are owned by another user (such as example-app/example-app/storage)" \
        in said[2] and "gave 12 files back to the runner's user, no sudo needed" in said[2]


def test_with_no_record_of_a_run_no_container_is_removed(paths, work):
    daemon = Daemon([("c1", str(work), NOW - 300)])
    said = []
    repair(paths, RUNNER, "build-1", said.append, window=None, docker=Docker(daemon))
    assert daemon.of("rm") == [] and "left alone 1 container" in said[0]


@pytest.mark.parametrize("make,why", [
    (lambda w: Daemon([("c1", w, NOW - 300)], keep={"c1"}), "a container of the run"),
    (lambda w: Daemon([("c1", w, NOW - 300)], fail={"rm"}), "a container of the run"),
    (lambda w: Daemon(fail={"ps"}), "Docker does not answer"),
])
def test_files_are_not_given_back_while_a_container_of_the_run_may_write(
        paths, work, monkeypatch, make, why):
    daemon = make(str(work))
    monkeypatch.setattr(workspace_repair, "foreign_files", counts(Foreign(3, ["a"])))
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, window=RUN, docker=Docker(daemon)) == 0
    assert daemon.of("run") == []
    assert f"not given back, as {why}" in said[-1] and "next hook tries again" in said[-1]


def test_a_clean_workspace_says_nothing_and_runs_no_helper(paths, work):
    daemon = Daemon()
    said = []
    assert repair(paths, RUNNER, "build-1", said.append, window=RUN, docker=Docker(daemon)) == 0
    assert said == [] and daemon.of("run") == [] and daemon.of("rm") == []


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
                        lambda docker, paths_, folder, worker, timeout: seen.append(timeout))
    repair(paths, RUNNER, "build-1", print, docker=Docker(Daemon()), budget_s=60)
    assert 50 < seen[0] <= 60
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
