"""Where GitHub runs meet their slots (M16.14 step 5): the boost of an isolated round, the reading
of a run in a slot, the isolated container's slice, a `--once` round's end, the CLI's manager and
the worker's wiring."""

from __future__ import annotations

import subprocess

from mulebox.runners import once_host, place_container, runner_meter, runner_slots
from mulebox.runners.runner_controls import RunnerControls, RunnerUnit
from mulebox.runners.runner_slices import runner_slots_for
from mulebox.services.base import RUNNING, STOPPED
from mulebox.services.systemd import SystemdServices
from mulebox.worker.slices_state import SliceState

from .slices_fakes import SLOT, runner_slots as make_slots
from .test_once_host import NAME, Link, Services, folder  # noqa: F401 - the fixture


class Docker:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def run(self, *args):
        self.calls.append(args)
        return ""


def _settle(controls):
    for held, *_ in controls.held.values():
        assert held.task is None or held.task.wait(5.0)
        assert held.task is None or held.task.error is None, held.task.error


def test_an_isolated_round_in_a_slot_is_boosted_by_its_level_alone():
    slots, state, _ = make_slots()
    docker = Docker()
    controls = RunnerControls(RunnerUnit(object()), docker, lambda runner: [],
                              place=lambda runner: "mulebox-place-ci-abcd1234",
                              slot=lambda runner: SLOT, slots=slots)
    controls.follow([{"job_id": "job-1", "state": "running", "runner": "ci", "boost": True}])
    _settle(controls)
    assert ("level", SLOT, True) in state.client.calls and docker.calls == []
    state.client.missing.add(SLOT)  # the round ended and closed its slot
    controls.follow([])  # set back to normal: no error for a slot that is gone
    assert ("level", SLOT, False) in state.client.calls and controls.held == {}
    assert state.lost_with == []


def test_an_isolated_round_without_a_slot_gets_shares_as_before():
    docker = Docker()
    controls = RunnerControls(RunnerUnit(object()), docker, lambda runner: [],
                              place=lambda runner: "mulebox-place-ci-abcd1234",
                              slot=lambda runner: None, slots=None)
    controls.follow([{"job_id": "job-1", "state": "running", "runner": "ci", "boost": True}])
    _settle(controls)
    assert docker.calls[0][:2] == ("update", "--cpu-shares")


def test_a_host_run_in_a_slot_is_read_from_its_slice_with_containers_outside(tmp_path,
                                                                             monkeypatch):
    groups = {"slot": tmp_path / "slot", "aaa": tmp_path / "aaa"}
    monkeypatch.setattr(runner_meter.cgroups, "runner_group", lambda runner: None)
    monkeypatch.setattr(runner_meter.cgroups, "container_group", lambda c, **_: groups.get(c))
    monkeypatch.setattr(runner_meter.cgroups, "cpu_seconds",
                        lambda group: {groups["slot"]: 3.0, groups["aaa"]: 1.0}[group])

    class Known:
        def of(self, runner):
            return ["aaa"]

    reading = runner_meter.runner_reading("build-1", Known(),
                                          slots=lambda runner: groups["slot"])
    assert reading == {"runner": 3.0, "aaa": 1.0, runner_meter.OUTSIDE: 1.0}
    meter = runner_meter.RunnerMeter(read=lambda runner: reading)
    meter.cpu_pct("job-1", "build-1", 1.0)
    assert meter.outside("job-1") == 1
    meter.forget(set())
    assert meter.outside("job-1") is None


def test_a_run_not_in_a_slot_has_no_reach_reading():
    meter = runner_meter.RunnerMeter(read=lambda runner: {"runner": 1.0})
    meter.cpu_pct("job-1", "build-1", 1.0)
    assert meter.outside("job-1") is None


def test_an_isolated_container_goes_in_its_rounds_slice(tmp_path):
    argv = place_container.run_argv("c", "ci", "img", hooks_dir=tmp_path, io_dir=tmp_path,
                                    diag_dir=tmp_path, parent=f"mulebox-{SLOT}.slice")
    at = argv.index("--cgroup-parent")
    assert argv[at + 1] == f"mulebox-{SLOT}.slice" and "--cpu-shares" not in argv
    before = place_container.run_argv("c", "ci", "img", hooks_dir=tmp_path, io_dir=tmp_path,
                                      diag_dir=tmp_path)
    assert "--cgroup-parent" not in before and "--cpu-shares" in before


def test_a_once_round_that_ended_gives_back_its_slot(paths, folder):  # noqa: F811
    class Sliced(Services):
        def round_done(self, name):
            self.calls.append(("round_done", name))

    services, link = Sliced(), Link()
    once_host.start(paths, services, NAME, "job-1", clock=lambda: 100.0)
    services.active, services.status = False, 0
    once_host.tend(paths, services, link, clock=lambda: 110.0)
    assert ("round_done", NAME) in services.calls


def test_the_cli_manager_sees_a_runner_listening_in_its_slice(tmp_path):
    socket = tmp_path / "socket"
    asked = []

    def run(argv):
        asked.append(argv)
        if argv[1] == "--user":
            return subprocess.CompletedProcess(argv, 3, "", "")  # its user unit: inactive
        return subprocess.CompletedProcess(argv, 0, "ActiveState=active\n", "")

    services = SystemdServices(home=tmp_path, run=run, slices=socket)
    assert services.runner_state("build-1") == STOPPED  # no service on this node
    socket.touch()
    assert services.runner_state("build-1") == RUNNING
    assert ["systemctl", "show", "mulebox-listen-build\\x2d1.service",
            "--property=ActiveState"] in asked


def test_runners_take_slots_only_with_systemd_and_a_service(paths):
    class Exec:
        slices = SliceState(object())  # type: ignore[arg-type]

    class Systemd:
        kind = "systemd"

    class Launchd:
        kind = "launchd"

    def node():
        return None

    assert runner_slots_for(Exec(), Systemd(), node) is not None
    assert runner_slots_for(Exec(), Launchd(), node) is None
    assert runner_slots_for(object(), Systemd(), node) is None
    mac = Exec()
    mac.slices = SliceState(None)
    assert runner_slots_for(mac, Systemd(), node) is None
    assert runner_slots.held(paths) == set()
