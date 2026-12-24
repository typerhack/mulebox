"""A runner job's CPU, from its service's control group and its compose containers."""

import os
import time
from pathlib import Path

from mulebox.runners import darwin_runner_meter, runner_meter
from mulebox.runners.runner_meter import CiContainers, RunnerMeter, runner_containers
from mulebox.worker import cgroups

ROOT = Path("/home/alice/.mulebox/runners")


def test_cpu_is_unknown_first_then_the_share_of_a_core_since_the_last_reading():
    used = iter([{"runner": 10.0}, {"runner": 13.0}, None])
    meter = RunnerMeter(read=lambda runner: next(used))
    assert meter.cpu_pct("job-1", "build-1-app", 100.0) is None  # nothing to compare yet
    assert meter.cpu_pct("job-1", "build-1-app", 110.0) == 30.0
    assert meter.cpu_pct("job-1", "build-1-app", 120.0) is None  # unreadable: unknown, not 0


def test_the_wait_for_a_core_is_kept_per_run_and_never_summed_as_cpu():
    used = iter([{"runner": 10.0, runner_meter.WAITING: 50.0},
                 {"runner": 11.0, runner_meter.WAITING: 2.0}, {"runner": 12.0}])
    meter = RunnerMeter(read=lambda runner: next(used))
    meter.cpu_pct("job-1", "build-1-app", 0.0)
    assert meter.waiting_pct("job-1") == 50.0
    assert meter.cpu_pct("job-1", "build-1-app", 10.0) == 10.0
    assert meter.waiting_pct("job-1") == 2.0
    meter.cpu_pct("job-1", "build-1-app", 20.0)
    assert meter.waiting_pct("job-1") is None  # an older reading is not carried on
    meter.forget(set())
    assert meter.waiting_pct("job-1") is None


def test_containers_count_from_their_second_reading_and_a_gone_one_adds_nothing():
    used = iter([{"runner": 10.0, "db": 100.0},
                 {"runner": 11.0, "db": 160.0, "api": 500.0},  # api just seen: not yet counted
                 {"runner": 12.0, "api": 520.0}])  # db removed
    meter = RunnerMeter(read=lambda runner: next(used))
    assert meter.cpu_pct("job-1", "build-1-app", 0.0) is None
    assert meter.cpu_pct("job-1", "build-1-app", 10.0) == 610.0
    assert meter.cpu_pct("job-1", "build-1-app", 20.0) == 210.0


def test_an_isolated_runners_own_traffic_is_a_rate_and_never_cpu():
    used = iter([{"runner": 10.0, runner_meter.NET: 5_000.0},
                 {"runner": 11.0, runner_meter.NET: 6_005_000.0}, {"runner": 12.0}])
    meter = RunnerMeter(read=lambda runner: next(used))
    meter.cpu_pct("job-1", "ci", 0.0)
    assert meter.net_bytes_s("job-1") is None  # nothing to compare yet
    assert meter.cpu_pct("job-1", "ci", 10.0) == 10.0
    assert meter.net_bytes_s("job-1") == 600_000.0
    meter.cpu_pct("job-1", "ci", 20.0)
    assert meter.net_bytes_s("job-1") is None  # a service runner: the node's network


def test_a_runners_containers_are_those_started_inside_its_work_folder():
    lines = [f"aaa\t{ROOT}/build-1-app/_work/app/app",
             f"bbb\t{ROOT}/build-1-app/_work/app/app/infra",
             f"ccc\t{ROOT}/build-1-other/_work/other/other",
             f"ddd\t{ROOT}/build-1-app/mulebox-hooks",  # not a job's folder
             f"eee\t{ROOT}/build-1-app/_work/../../../../elsewhere",
             "fff\t/home/alice/projects/app",  # started by hand
             "ggg\t", "\t/x"]  # plain `docker run`, and a malformed line
    assert runner_containers(lines, ROOT) == {"build-1-app": ["aaa", "bbb"],
                                              "build-1-other": ["ccc"]}


def test_the_last_known_containers_are_kept_while_docker_is_late(monkeypatch):
    class Docker:
        def lines(self, *args):
            assert "--format" in args
            return [f"aaa\t{ROOT}/build-1-app/_work/app/app"]

    containers = CiContainers(ROOT, Docker())
    answers = iter([None, {"build-1-app": ["aaa"]}, None])
    monkeypatch.setattr(containers._polled, "value", lambda: next(answers))
    containers.refresh()
    assert containers.of("build-1-app") == []
    containers.refresh()
    containers.refresh()  # late: the last answer stays
    assert containers.of("build-1-app") == ["aaa"]


def test_a_reading_adds_the_containers_to_the_runner_service(tmp_path, monkeypatch):
    groups = {"runner": tmp_path / "runner", "aaa": tmp_path / "aaa"}
    monkeypatch.setattr(runner_meter.cgroups, "runner_group", lambda runner: groups["runner"])
    monkeypatch.setattr(runner_meter.cgroups, "container_group", lambda c, **_: groups.get(c))
    monkeypatch.setattr(runner_meter.cgroups, "cpu_seconds",
                        lambda group: {groups["runner"]: 2.0, groups["aaa"]: 7.5}[group])

    class Known:
        def of(self, runner):
            return ["aaa", "gone"]

    assert runner_meter.runner_reading("build-1-app", Known()) == {"runner": 2.0, "aaa": 7.5}


def test_a_runner_service_is_found_in_its_template_slice(tmp_path, monkeypatch):
    monkeypatch.setattr(cgroups.os, "getuid", lambda: 1000)
    apps = tmp_path / "user.slice/user-1000.slice/user@1000.service/app.slice"
    group = apps / "app-mulebox\\x2drunner.slice" / "mulebox-runner@build-1-app.service"
    group.mkdir(parents=True)
    (group / "cpu.stat").write_text("usage_usec 2500000\nuser_usec 1\n")
    assert cgroups.runner_group("build-1-app", tmp_path) == group
    assert cgroups.cpu_seconds(group) == 2.5
    assert cgroups.runner_group("build-1-other", tmp_path) is None


def test_an_isolated_runner_is_read_from_its_container(tmp_path, monkeypatch):
    from mulebox.runners import darwin_runner_meter, runner_meter

    (tmp_path / "ci").mkdir()
    (tmp_path / "ci" / ".mulebox-place").write_text("mulebox-place-ci-abcd1234\n")
    asked = []

    class Docker:
        def run(self, *args):
            asked.append(args)
            return "f00d\n"

    groups = {"f00d": tmp_path / "group"}
    monkeypatch.setattr(runner_meter.cgroups, "runner_group", lambda runner: None)
    monkeypatch.setattr(runner_meter.cgroups, "container_group", lambda cid, **_: groups.get(cid))
    monkeypatch.setattr(runner_meter.cgroups, "cpu_seconds", lambda group: 12.5)
    places = runner_meter.PlaceGroups(tmp_path, Docker())
    assert runner_meter.runner_reading("ci", None, places) == {"runner": 12.5}
    assert runner_meter.runner_reading("ci", None, places) == {"runner": 12.5}
    assert len(asked) == 1  # the id is asked once per container
    assert runner_meter.runner_reading("other", None, places) is None
def test_on_a_mac_the_runner_is_its_agents_process_group_and_its_containers():
    class Services:
        def runner_group(self, runner):
            return 500 if runner == "r1" else None

    class Known:
        def of(self, runner):
            return []

    table = [(500, 500, 2.0, 1024), (501, 500, 3.0, 1024), (600, 600, 9.0, 1)]
    read = darwin_runner_meter.DarwinRunnerReading(Known(), Services(), lambda: table)
    first = read("r1")
    for _ in range(100):  # the engine is asked beside the loop: wait for its first answer
        if first is not None:
            break
        time.sleep(0.02)
        first = read("r1")
    assert first == {"unit:500": 2.0, "unit:501": 3.0, "memory": 2048.0}
    assert read("r2") is None  # no agent running: unknown
    mac = RunnerMeter.for_platform(Known(), Services(), platform="darwin")
    assert isinstance(mac.read, darwin_runner_meter.DarwinRunnerReading)
    assert not isinstance(RunnerMeter.for_platform(Known(), Services(), "linux").read,
                          darwin_runner_meter.DarwinRunnerReading)


def test_on_a_mac_launchd_is_asked_for_the_group_once_while_it_lives():
    asked = []

    class Services:
        def runner_group(self, runner):
            asked.append(runner)
            return os.getpgrp()  # a group that is alive: this test's own

    class Known:
        def of(self, runner):
            return []

    read = darwin_runner_meter.DarwinRunnerReading(Known(), Services(), lambda: [])
    for _ in range(3):
        read("r1")
    assert asked == ["r1"]


def test_the_meter_keeps_a_runs_peaks_with_its_step():
    from mulebox.runners.runner_meter import MEMORY, RunnerMeter

    used = iter([{"runner": 0.0, MEMORY: 100.0}, {"runner": 30.0, MEMORY: 400.0}])
    meter = RunnerMeter(read=lambda runner: next(used))
    assert meter.cpu_pct("job-a", "r1", 0.0, "Set up job") is None
    assert meter.cpu_pct("job-a", "r1", 10.0, "Run tests") == 300.0  # memory is not CPU
    assert meter.usage("job-a") == {"peak_cores": 3.0, "peak_cores_stage": "Run tests",
                                    "peak_memory": 400, "peak_memory_stage": "Run tests",
                                    "cpu_s": 30.0, "samples": 2, "cpu_samples": 1}
    meter.forget(set())
    assert meter.usage("job-a") is None


def test_a_build_a_run_starts_between_two_rounds_is_kept_with_its_peaks(tmp_path):
    from mulebox.worker import unseen_work
    from mulebox.worker.build_usage import BuildUsage
    from mulebox.worker.run_usage import RunUsage

    group, proc = tmp_path / "group", tmp_path / "proc"
    (proc / "9").mkdir(parents=True)
    group.mkdir()
    (group / "cgroup.procs").write_text("")
    meter = RunnerMeter(read=lambda runner: {"runner": 1.0, runner_meter.MEMORY: 5.0},
                        group=lambda runner: group)
    meter.cpu_pct("job-1", "build-1-app", 0.0)
    assert meter.usage("job-1")["unseen"] == []
    meter._watches["job-1"]._proc = proc
    meter._watches["job-1"].builds = BuildUsage(tmp_path / "none", proc)  # not to be measured
    meter._watches["job-1"].runs = RunUsage(lambda: [], root=tmp_path / "none")
    (proc / "9" / "cmdline").write_bytes(b"docker\0build\0.\0")
    (group / "cgroup.procs").write_text("9\n")
    assert meter.look() is True and meter.look() is False  # new once
    assert meter.usage("job-1")["unseen"] == [unseen_work.BUILD]
    meter.forget(set())
    assert meter._watches == {}


def test_a_run_nobody_watches_says_nothing_of_it():
    meter = RunnerMeter(read=lambda runner: {"runner": 1.0, runner_meter.MEMORY: 5.0})
    meter.cpu_pct("job-1", "build-1-app", 0.0)
    meter.look()
    assert "unseen" not in meter.usage("job-1")
