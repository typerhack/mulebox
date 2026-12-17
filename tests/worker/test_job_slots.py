"""A job with a slot of its own (M16.14): its containers placed in the slot's slice, steered as one,
measured from the slice, announced and swept by the worker."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

from mulebox.common import confined, slices_feature
from mulebox.common.config import NodeConfig
from mulebox.common.ids import new_id, ulid_of
from mulebox.worker import advert, cgroups, isolated, job_meter, runspec
from mulebox.worker.agent_slots import Slotting
from mulebox.worker.compose_file import rewrite
from mulebox.worker.controls import JobControls
from mulebox.worker.executor import RunSpec
from mulebox.worker.ports import PortPool

from .fakes import claim_body

SLOT = "01JFZ8D4X2K3M4N5P6Q7R8S9TV"
PARENT = f"mulebox-{SLOT}.slice"


class Docker:
    pass


def test_a_container_in_a_slot_carries_no_shares_of_its_own():
    assert "--cpu-shares" in confined.run_args(2048)
    placed = confined.run_args(2048, PARENT)
    assert "--cpu-shares" not in placed
    assert placed[placed.index("--cgroup-parent") + 1] == PARENT


def test_an_isolated_jobs_container_and_proxy_go_in_its_slot(paths, tmp_path):
    machine = runspec.Machine("build-1", paths, Docker(), PortPool())
    claim = {**claim_body(["make", "test"]), "needs": ["isolated", "walled"], "env": {},
             "project": "example-app"}
    spec, _ = runspec.build(machine, new_id("job"), claim, tmp_path, tmp_path / "out.log", [],
                            slot=SLOT)
    assert spec.slot == SLOT
    script = spec.argv[2]
    creates = [line for line in script.splitlines() if "docker create" in line]
    assert len(creates) == 2  # the egress proxy and the job's container
    for line in creates:
        assert f"--cgroup-parent {PARENT}" in line and "--cpu-shares" not in line


def test_without_a_slot_an_isolated_job_is_as_before(tmp_path):
    spec = RunSpec("mulebox-job-x", ("bash", "-c", "true"), tmp_path, {}, tmp_path / "l")
    wrapped = isolated.wrap(spec, new_id("job"), "build-1", image="alpine:3", bins=[],
                            read_write=[], read_only=[], uid=1000, gid=1000)
    assert "--cgroup-parent" not in wrapped.argv[2] and "--cpu-shares" in wrapped.argv[2]


def test_every_compose_service_goes_in_the_slot():
    model = {"name": "p", "services": {"api": {"image": "redis:7"}, "db": {"image": "pg"}}}
    labels = {"mulebox.job": "job-" + SLOT, "mulebox.worker": "build-1"}
    placed, _ = rewrite(model, "job-" + SLOT, labels, {}, Path("/jobs/a/src"), parent=PARENT)
    assert {s["cgroup_parent"] for s in placed["services"].values()} == {PARENT}
    plain, _ = rewrite(model, "job-" + SLOT, labels, {}, Path("/jobs/a/src"))
    assert all("cgroup_parent" not in s for s in plain["services"].values())


class Steer:
    def __init__(self) -> None:
        self.log: list[tuple] = []

    def slotted(self, handle):
        return True

    def prioritize(self, handle, on):
        self.log.append(("level", on))

    def freeze(self, handle, on):
        self.log.append(("freeze", on))

    def lines(self, *args):
        raise AssertionError("a slotted job's containers are not looked up")

    def run(self, *args):
        raise AssertionError("nor paused or updated one by one")


def _follow(controls, body, job, steer):
    controls.follow(body, job, steer, steer)
    assert controls.task is None or controls.task.wait(5.0)
    assert controls.task is None or controls.task.error is None, controls.task.error


def test_a_slotted_job_gets_its_level_with_every_reply_and_pauses_whole():
    steer, controls = Steer(), JobControls()
    job = SimpleNamespace(job_id="job-" + SLOT, handle="h")
    _follow(controls, {}, job, steer)  # not boosted: said again all the same
    _follow(controls, {"boost": True}, job, steer)
    _follow(controls, {"paused": True}, job, steer)
    _follow(controls, {}, job, steer)
    assert steer.log == [("level", False), ("level", True), ("level", False), ("freeze", True),
                         ("level", False), ("freeze", False)]


def _tree(root: Path) -> Path:
    slot = root / "mulebox.slice" / PARENT
    (slot / f"mulebox-job-{SLOT}.service").mkdir(parents=True)
    (slot / "docker-inside.scope").mkdir()
    (root / "system.slice" / "docker-outside.scope").mkdir(parents=True)
    (slot / "cpu.stat").write_text("usage_usec 4000000\n")
    (slot / "memory.current").write_text("1000\n")
    (slot / "cpu.pressure").write_text("some avg10=3.50 avg60=0 avg300=0 total=1\n")
    (root / "system.slice" / "docker-outside.scope" / "cpu.stat").write_text("usage_usec 1000000\n")
    return slot


class Listed:
    names: dict[str, str] = {}

    def __init__(self, ids):
        self._ids = ids

    def ids(self):
        return self._ids


def test_a_slotted_job_is_read_from_its_slice(tmp_path, monkeypatch):
    _tree(tmp_path)
    monkeypatch.setattr(cgroups, "ROOT", tmp_path)
    monkeypatch.setattr(cgroups.slot_group, "__defaults__", (tmp_path,))
    monkeypatch.setattr(cgroups.slot_unit_group, "__defaults__", (tmp_path,))
    monkeypatch.setattr(cgroups.container_group, "__defaults__", (tmp_path, None))
    reading = job_meter.read_job("job-" + SLOT, Listed(["inside", "outside"]), SLOT)
    assert reading["unit"] == 4.0 and reading["memory"] == 1000.0 and reading["waiting"] == 3.5
    assert reading["outside"] == 1.0
    assert reading["service:outside"] == 1.0 and "service:inside" not in reading


def test_the_meter_says_how_far_a_boost_reaches():
    meter = job_meter.JobMeter(lambda: {"unit": 1.0, "outside": 2.0})
    meter.update(0.0)
    assert meter.outside == 2 and slices_feature.reach(meter.outside) == "partial"
    assert slices_feature.reach(0) == "full" and slices_feature.reach(None) == "best-effort"


def test_job_groups_include_job_slots_but_not_runners(tmp_path):
    _tree(tmp_path)
    (tmp_path / "mulebox.slice" / "mulebox-runner\\x2dbuild\\x2d1.slice").mkdir()
    assert cgroups.job_unit_groups(tmp_path) == [tmp_path / "mulebox.slice" / PARENT]


NODE = NodeConfig(name="build-1", roots={}, roles=("worker",))


def test_a_worker_with_slices_in_use_offers_job_slices(paths):
    on = slices_feature.report(True, "on", 50, version="1.2.3")
    found = advert.fields(NODE, paths, slices=on)
    assert slices_feature.CAPABILITY in found["capabilities"] and found["slices"] == on
    off = advert.fields(NODE, paths, slices=slices_feature.report(False, "off", 50))
    assert slices_feature.CAPABILITY not in off["capabilities"]


class Executor:
    def __init__(self, opens=True):
        self.slices = SimpleNamespace(usable=lambda node: node.slices)
        self.opens, self.opened, self.closed, self.swept = opens, [], [], []

    def open_slot(self, slot):
        self.opened.append(slot)
        return self.opens

    def close_slot(self, slot):
        self.closed.append(slot)

    def sweep(self, held, runners=None):
        self.swept.append((set(held()), set(runners()) if runners else None))
        return []


class Agent(Slotting):
    def __init__(self, executor, slices=True):
        self.executor = executor
        self.node = dataclasses.replace(NODE, slices=slices)
        self.active, self.finishing = {}, []
        self.kept = SimpleNamespace(jobs={})


def test_a_slot_is_opened_only_with_slices_in_use():
    job = SimpleNamespace(job_id="job-" + SLOT, slot=None, home=None)
    assert Agent(Executor(), slices=False)._open_slot(job) is None
    agent = Agent(Executor())
    assert agent._open_slot(job) == SLOT and job.slot == SLOT
    refused = SimpleNamespace(job_id="job-" + SLOT, slot=None, home=None)
    assert Agent(Executor(opens=False))._open_slot(refused) is None and refused.slot is None


def test_a_reruns_home_slot_closes_with_its_own():
    agent = Agent(Executor())
    home = new_id("job")
    agent._close_slots(SimpleNamespace(slot=SLOT, home=home))
    assert agent.executor.closed == [SLOT, ulid_of(home)]


def test_held_slots_cover_running_finishing_kept_and_homes():
    agent = Agent(Executor())
    running, ending, kept, home = (new_id("job") for _ in range(4))
    agent.active = {running: SimpleNamespace(job_id=running, home=None)}
    agent.finishing = [SimpleNamespace(job_id=ending, home=home)]
    agent.kept.jobs = {kept: SimpleNamespace(job_id=kept, home=kept)}
    assert agent._held_slots() == {ulid_of(x) for x in (running, ending, kept, home)}


def test_a_node_without_slots_reports_them_unavailable():
    agent = Agent(SimpleNamespace(), slices=True)
    assert agent._slices_report()["why"] == "slices are for Linux nodes"


def test_the_sweep_keeps_the_runners_rounds_and_registered_runners(tmp_path):
    import json

    from mulebox.runners import runner_slots

    runners = tmp_path / "runners"
    jit = runners / "build-1-abcdefgh"
    jit.mkdir(parents=True)
    (jit / ".mulebox-jit.json").write_text("{}")
    (jit / runner_slots.SLOT_FILE).write_text(SLOT + "\n")
    (runners / "build-1").mkdir()
    (runners / "build-1" / ".mulebox-runner.json").write_text(json.dumps({"repo": "a/b"}))
    agent = Agent(Executor())
    agent.paths = SimpleNamespace(runners=runners)
    agent.slices = None
    agent._slots_shared_at = agent._slots_swept_at = None
    agent.executor.slices = SimpleNamespace(usable=lambda node: True, version=1,
                                            sync_share=lambda node: None)
    agent._slots_tick(100.0)
    assert agent.executor.swept == [({SLOT}, {"build-1"})]
