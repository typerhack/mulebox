"""Which of a runner's `_work` containers are a run's (M16.10): its own environment first, then
its creation time; doubtful after a crashed run; only GitHub's two variables read."""

import json
import subprocess
import time
from datetime import datetime

from mulebox.common.deadline import Deadline
from mulebox.runners import run_containers
from mulebox.runners.run_containers import Container, created_at
from mulebox.runners.run_window import Window
from mulebox.worker.docker import Docker

RUNNER = "build-1-example-app"
ROOT = "/srv/runners"
WORK = f"{ROOT}/{RUNNER}/_work/example-app/example-app"


def at(t):
    return datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d %H:%M:%S %z %Z")


def daemon_of(rows, envs=None, seen=None):
    """rows: (id, folder, created); envs: id -> list of `NAME=value`."""
    def daemon(argv, env, cwd, timeout_s):
        if seen is not None:
            seen.append((argv[1], timeout_s))
        if argv[1] == "ps":
            out = "".join(f"{cid}\t{folder}\t{when}\t{cid}-name\texample-app\tdb\n"
                          for cid, folder, when in rows)
            return subprocess.CompletedProcess([], 0, out, "")
        if argv[1] == "inspect":
            cid = argv[4]
            if envs is None or cid not in envs and "gone" in cid:
                return subprocess.CompletedProcess([], 1, "", "No such container")
            return subprocess.CompletedProcess([], 0, json.dumps(envs.get(cid, [])) + "\n", "")
        raise AssertionError(argv)
    return daemon


def found(rows, windows, envs=(), now=0.0):
    envs = dict(envs) if envs is not None else None
    return run_containers.containers(Docker(daemon_of(rows, envs)), ROOT, RUNNER,
                                     tuple(windows), now)


def test_dockers_created_at_reads_with_its_zone():
    t = time.time() // 1
    assert created_at(at(t)) == t
    assert created_at("2026-12-10 16:27:51 +0100 CET") == 1796916471.0
    assert created_at("yesterday") is None


def test_the_time_decides_with_no_word_from_the_container():
    rows = [("run", WORK, at(1300)), ("queued", WORK, at(990)), ("owner", WORK, at(100)),
            ("odd", WORK, "not a time"), ("elsewhere", "/srv/app", at(1300))]
    result = found(rows, [Window(1000, 1600)])
    assert [c.id for c in result.ids] == ["run"] and result.others == 3
    assert result.doubtful == []
    none = found(rows, [])
    assert none.ids == [] and none.others == 4


def test_after_a_crash_a_container_after_its_last_sign_is_doubtful():
    crashed = Window(1000, 1100, until=5000)
    rows = [("before", WORK, at(1050)), ("gap", WORK, at(3000)), ("after", WORK, at(6000))]
    result = found(rows, [crashed])
    assert [c.id for c in result.ids] == ["before"]
    assert [c.id for c in result.doubtful] == ["gap"] and result.others == 1


def test_the_containers_own_environment_decides_first():
    run = Window(1000, 1600, run_id="4242")
    crashed = Window(2000, 2000, run_id="4250", until=5000)
    rows = [("other-run", WORK, at(1300)), ("this-run", WORK, at(1300)),
            ("other-runner", WORK, at(1300)), ("late-but-ours", WORK, at(3000)),
            ("no-record", WORK, at(1300))]
    envs = {"other-run": ["GITHUB_RUN_ID=9999", "DB_PASSWORD=x"],
            "this-run": ["GITHUB_RUN_ID=4242", "RUNNER_NAME=" + RUNNER],
            "other-runner": ["RUNNER_NAME=build-1-other"],
            "late-but-ours": ["GITHUB_RUN_ID=4250"]}
    result = found(rows, [run, crashed], envs)
    assert sorted(c.id for c in result.ids) == ["late-but-ours", "no-record", "this-run"]
    assert result.doubtful == [] and result.others == 2


def test_each_container_is_asked_alone_and_one_that_cannot_answer_is_doubtful():
    """One gone between the listing and its inspect never costs another its evidence."""
    rows = [("gone", WORK, at(1300)), ("other-runner", WORK, at(1300)), ("run", WORK, at(1300))]
    envs = {"other-runner": ["RUNNER_NAME=build-1-other"], "run": []}
    result = found(rows, [Window(1000, 1600, run_id="4242")], envs)
    assert [c.id for c in result.ids] == ["run"]
    assert [c.id for c in result.doubtful] == ["gone"] and result.others == 1
    failing = found([("run", WORK, at(1300))], [Window(1000, 1600)], envs=None)
    assert failing.ids == [] and [c.id for c in failing.doubtful] == ["run"]


def test_a_container_outside_every_run_is_not_asked():
    seen = []
    run_containers.containers(Docker(daemon_of([("owner", WORK, at(100))], {}, seen)), ROOT,
                              RUNNER, (Window(1000, 1600),), 0)
    assert [verb for verb, _ in seen] == ["ps"]


def test_no_call_starts_once_the_deadline_has_passed():
    import pytest

    from mulebox.worker.docker import DockerError
    seen = []
    with pytest.raises(DockerError):
        run_containers.containers(Docker(daemon_of([], {}, seen)), ROOT, RUNNER,
                                  (Window(1000, 1600),), 0, Deadline(0))
    assert seen == []


def test_every_call_keeps_within_the_deadline():
    seen = []
    run_containers.containers(Docker(daemon_of([("run", WORK, at(1300))], {}, seen)), ROOT,
                              RUNNER, (Window(1000, 1600),), 0, Deadline(5))
    assert [verb for verb, _ in seen] == ["ps", "inspect"]
    assert all(timeout <= 5 for _, timeout in seen)


def test_names_are_said_with_their_compose_project_and_service():
    many = [Container(f"id{n}", f"app-db-{n}", "example-app", "db") for n in range(12)]
    said = run_containers.names(many)
    assert said.startswith("app-db-0 (project example-app, service db), app-db-1")
    assert said.endswith(" and 2 more")
    assert Container("0123456789abcdef").said() == "0123456789ab"
