"""Where the node's CPU went, and how much a job waited for a core (M16.14), over cgroup and /proc
files in a temporary tree; nothing here reads the real machine."""

import logging

from mulebox.worker import activity, cgroup_leaves, cgroups, cpu_split, job_meter
from mulebox.worker.activity import MachineMeter
from mulebox.worker.cpu_split import CpuSplit
from mulebox.worker.job_meter import SAMPLE_S, JobMeter

PRESSURE = "some avg10=3.25 avg60=1.00 avg300=0.50 total=123\nfull avg10=1.00 avg60=0 avg300=0 total=9\n"


def group(root, name, usec):
    path = root / name
    path.mkdir(parents=True, exist_ok=True)
    (path / "cpu.stat").write_text(f"usage_usec {usec}\nuser_usec 0\nsystem_usec 0\n")
    return path


def tree(tmp_path):
    root = tmp_path / "cg"
    root.mkdir()
    (root / "cgroup.controllers").write_text("cpu io memory pids\n")
    return root


def stat(proc, user, system, iowait=0, irq=0, softirq=0, steal=0, idle=1000):
    proc.mkdir(exist_ok=True)
    (proc / "stat").write_text(f"cpu  {user} 0 {system} {idle} {iowait} {irq} {softirq} {steal} 0 0\n"
                               "cpu0 1 0 1 1 0 0 0 0 0 0\n")


def pressure(path, avg):
    path.mkdir(parents=True, exist_ok=True)
    (path / "cpu.pressure").write_text(f"some avg10={avg} avg60=0 avg300=0 total=1\n")


def test_waiting_is_the_some_avg10_of_cpu_pressure(tmp_path):
    (tmp_path / "cpu.pressure").write_text(PRESSURE)
    assert cgroups.cpu_waiting_pct(tmp_path) == 3.25
    assert cgroups.cpu_waiting_pct(tmp_path / "gone") is None
    (tmp_path / "cpu.pressure").write_text("full avg10=1.00\n")
    assert cgroups.cpu_waiting_pct(tmp_path) is None


def test_a_job_waits_as_much_as_its_part_that_waited_most(tmp_path):
    unit, box = tmp_path / "unit", tmp_path / "box"
    pressure(unit, "0.50")
    pressure(box, "42.00")
    assert cgroups.waiting_pct([unit, box]) == 42.0
    assert cgroups.waiting_pct([]) is None


def test_a_part_not_read_or_not_found_leaves_the_wait_unknown(tmp_path):
    unit = tmp_path / "unit"
    pressure(unit, "0.00")  # calm, while a starved container goes unread
    assert cgroups.waiting_pct([unit, tmp_path / "gone"]) is None
    assert cgroups.waiting_pct([unit, None]) is None


def test_the_meter_keeps_the_last_wait_and_forgets_it_with_a_failed_read():
    readings = iter(({"unit": 0.0, "waiting": 5.0}, {"unit": 1.0, "waiting": 0.5}, None))
    meter = JobMeter(lambda: next(readings))
    meter.update(0.0)
    assert meter.cpu_waiting_pct == 5.0
    meter.update(SAMPLE_S)
    assert meter.cpu_waiting_pct == 0.5
    assert meter.cpu_pct == 10.0  # the gauge is never summed as CPU
    meter.update(2 * SAMPLE_S)
    assert meter.cpu_waiting_pct is None


def test_read_job_gives_the_wait_of_its_unit(tmp_path, monkeypatch):
    unit = group(tmp_path, "unit.service", 1_000_000)
    (unit / "cpu.pressure").write_text(PRESSURE)
    monkeypatch.setattr(cgroups, "unit_group", lambda name: unit)
    assert job_meter.read_job("job-1", None)["waiting"] == 3.25


def test_the_split_names_kinds_top_groups_and_the_busiest_leaves(tmp_path):
    proc, root = tmp_path / "proc", tree(tmp_path)
    stat(proc, 0, 0)
    for name in ("user.slice", "user.slice/user-1000.slice/app.slice/desk.service",
                 "system.slice", "system.slice/docker-abc.scope", "system.slice/docker.service",
                 "init.scope"):
        group(root, name, 0)
    split = CpuSplit(proc, root)
    split.update(100.0)
    assert split.value is None  # the first reading has nothing to compare
    # 30 s later: 234 core-seconds of tasks, 6 of iowait, 9 of softirq (USER_HZ 100)
    stat(proc, 18000, 5400, iowait=600, softirq=900)
    group(root, "system.slice", 198_000_000)
    group(root, "system.slice/docker-abc.scope", 180_000_000)
    group(root, "system.slice/docker.service", 18_000_000)
    group(root, "user.slice", 33_000_000)
    group(root, "user.slice/user-1000.slice/app.slice/desk.service", 33_000_000)
    group(root, "init.scope", 300_000)
    split.update(130.0)
    found = split.value
    assert found["span_s"] == 30.0
    assert found["kinds"] == {"user": 6.0, "nice": 0.0, "system": 1.8, "iowait": 0.2, "irq": 0.0,
                              "softirq": 0.3, "steal": 0.0}
    assert found["busy"] == 8.3
    assert found["groups"] == {"init.scope": 0.01, "system.slice": 6.6, "user.slice": 1.1}
    assert found["outside"] == 0.09  # 7.8 of tasks, 7.71 in the top groups
    assert found["busiest"] == [
        {"group": "system.slice/docker-abc.scope", "cores": 6.0},
        {"group": "user.slice/user-1000.slice/app.slice/desk.service", "cores": 1.1},
        {"group": "system.slice/docker.service", "cores": 0.6}]
    assert (found["busiest_span_s"], found["busiest_partial"]) == (30.0, False)
    assert "system.slice/docker.service 0.60" in cpu_split.line(found)


def test_the_leaves_are_walked_less_often_than_the_top_groups(tmp_path):
    proc, root = tmp_path / "proc", tree(tmp_path)
    stat(proc, 0, 0)
    group(root, "system.slice", 0)
    walks = []
    split = CpuSplit(proc, root, leaves=lambda r: walks.append(1) or ({}, False))
    for second in range(0, 61, 10):
        split.update(float(second))
    assert len(walks) == 3  # at 0, 30 and 60 s, while the top groups were read every 10 s


def test_cgroup_v1_or_a_top_group_unread_gives_no_split(tmp_path):
    proc, root = tmp_path / "proc", tmp_path / "v1"
    stat(proc, 0, 0)
    group(root, "cpu,cpuacct", 0)  # cgroup v1: no cgroup.controllers at the root
    split = CpuSplit(proc, root)
    split.update(0.0)
    split.update(10.0)
    assert split.value is None
    root = tree(tmp_path)
    group(root, "system.slice", 0)
    (root / "user.slice").mkdir()  # no cpu.stat: its time would land in `outside`
    split = CpuSplit(proc, root)
    split.update(0.0)
    split.update(10.0)
    assert split.value is None


def test_no_proc_stat_is_no_split(tmp_path):
    split = CpuSplit(tmp_path / "none", tree(tmp_path))
    split.update(1.0)
    split.update(20.0)
    assert split.value is None


def test_the_leaf_walk_goes_breadth_first_and_says_when_it_was_cut(tmp_path):
    root = tree(tmp_path)
    group(root, "system.slice/a.service", 1_000_000)
    group(root, "user.slice/user-1000.slice/deep.service", 2_000_000)
    leaves, cut = cgroup_leaves.walk(root)
    assert (leaves, cut) == ({"system.slice/a.service": 1.0,
                              "user.slice/user-1000.slice/deep.service": 2.0}, False)
    leaves, cut = cgroup_leaves.walk(root, max_groups=3)  # the root and the two top slices
    assert (leaves, cut) == ({}, True)
    ticks = iter((0.0, 0.0, 1.0))
    assert cgroup_leaves.walk(root, max_s=0.5, clock=lambda: next(ticks))[1] is True


def test_a_long_gap_with_no_job_starts_the_split_again(tmp_path):
    proc, root = tmp_path / "proc", tree(tmp_path)
    stat(proc, 0, 0)
    group(root, "system.slice", 0)
    split = CpuSplit(proc, root)
    split.update(0.0)
    split.update(10.0)
    assert split.value is not None
    split.update(4000.0)
    assert split.value is None


def test_the_machine_meter_carries_and_logs_the_split(tmp_path, caplog):
    proc, root = tmp_path / "proc", tree(tmp_path)
    stat(proc, 0, 0)
    group(root, "system.slice", 0)
    counters = iter(((0.0, 0), (SAMPLE_S, 0)))
    machine = MachineMeter(lambda: next(counters), CpuSplit(proc, root))
    machine.update(0.0)
    stat(proc, 500, 0)
    group(root, "system.slice", 5_000_000)
    with caplog.at_level(logging.INFO, logger="mulebox.worker.activity"):
        machine.update(SAMPLE_S)
    got = activity.report(machine, JobMeter(), 0.0, 0.0, "command", None, SAMPLE_S)
    assert got["cpu_split"]["groups"] == {"system.slice": 0.5}
    assert got["cpu_waiting_pct"] is None
    assert "cpu split over 10 s" in caplog.text


def test_a_meter_given_its_own_counters_reads_no_split():
    assert MachineMeter(lambda: None).split is None
    got = activity.report(MachineMeter(lambda: None), JobMeter(), 0.0, 0.0, "command", None, 1.0)
    assert got["cpu_split"] is None
