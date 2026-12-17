"""The executor of jobs in slots of their own, against a fake service, systemctl and cgroup tree."""

from __future__ import annotations

import os
import signal
import subprocess
from pathlib import Path

import pytest

from mulebox.worker import slice_exec
from mulebox.worker.executor import ExecutorError, RunSpec
from mulebox.worker.slice_exec import SliceExecutor, SliceHandle, end_group, job_slots
from mulebox.worker.slices_client import SlicesError, SlicesUnavailable

SLOT = "01JFZ8D4X2K3M4N5P6Q7R8S9TV"
OTHER = "01JFZ8D4X2K3M4N5P6Q7R8S9TW"


class FakeClient:
    path = Path("/run/mulebox-slices/socket")

    def __init__(self, units=None) -> None:
        self.calls: list[tuple] = []
        self.units = units or []
        self.fail: Exception | None = None
        self.env: bytes | None = None

    def _call(self, *args):
        self.calls.append(args)
        if self.fail is not None:
            raise self.fail
        return {"unit": f"mulebox-job-{args[1]}.service"} if args[0] == "start" else {}

    def open(self, slot, level="normal"):
        return self._call("open", slot, level)

    def start(self, slot, kind, argv, cwd, runtime_s, files):
        self.env = os.read(files[0], 1 << 20)
        return self._call("start", slot, kind, list(argv), cwd, runtime_s)

    def level(self, slot, boosted):
        return self._call("level", slot, boosted)

    def freeze(self, slot, on):
        return self._call("freeze", slot, on)

    def close(self, slot):
        return self._call("close", slot)

    def list(self):
        self._call("list")
        return self.units


class FakeState:
    def __init__(self, client) -> None:
        self.client, self.lost_with = client, []

    def lost(self, exc):
        self.lost_with.append(exc)


class FakeFallback:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args)) or (
            ["mulebox-job-job-" + OTHER] if name == "list_orphans" else "handle")


def _memfd(data: bytes) -> int:
    read, write = os.pipe()  # stands in for the memfd on any system
    os.write(write, data)
    os.close(write)
    return read


def make(tmp_path, units=None, show="LoadState=loaded\nActiveState=active\n"):
    client = FakeClient(units)
    runs: list[list[str]] = []

    def runner(argv):
        runs.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, show, "")

    ex = SliceExecutor(FakeFallback(), FakeState(client), runner=runner, memfd=_memfd,
                       environ=lambda env: {"HOME": "/home/alice", **env}, cgroup_root=tmp_path)
    return ex, client, runs


def spec(tmp_path, slot=SLOT, **kw) -> RunSpec:
    return RunSpec(name="mulebox-job-job-" + SLOT, argv=("bash", "-c", "echo $HOME 100%"),
                   cwd=tmp_path, env={"TOKEN": "s3cret", "PATH": "/usr/bin"},
                   log_path=tmp_path / "out.log", slot=slot, **kw)


def test_a_job_with_a_slot_starts_through_the_service(tmp_path):
    ex, client, _ = make(tmp_path)
    handle = ex.start(spec(tmp_path, timeout_s=90.5))
    assert handle == SliceHandle(f"mulebox-job-{SLOT}", SLOT)
    start = client.calls[0]
    assert start == ("start", SLOT, "job", ["bash", "-c", "echo $HOME 100%"], str(tmp_path), 91)
    assert b"TOKEN=s3cret\0" in client.env and b"HOME=/home/alice\0" in client.env
    assert "s3cret" not in repr(start)  # never in the command or any property
    assert (tmp_path / "out.log").exists()  # opened by the worker for append


def test_a_job_without_a_slot_runs_as_before(tmp_path):
    ex, client, _ = make(tmp_path)
    assert ex.start(spec(tmp_path, slot=None)) == "handle"
    assert ex.fallback.calls[0][0] == "start" and not client.calls
    assert not ex.slotted("handle")


def test_a_refused_start_is_an_executor_error(tmp_path):
    ex, client, _ = make(tmp_path)
    client.fail = SlicesError("no", "slices.systemd", "slices.systemd")
    with pytest.raises(ExecutorError, match="mulebox-slices could not start"):
        ex.start(spec(tmp_path))
    assert ex.slices.lost_with


def test_poll_reads_the_system_unit(tmp_path):
    ex, _, runs = make(tmp_path, show="LoadState=loaded\nActiveState=failed\nResult=exit-code\n"
                                      "ExecMainCode=1\nExecMainStatus=3\n")
    handle = SliceHandle(f"mulebox-job-{SLOT}", SLOT)
    assert ex.poll(handle) == 3 and not ex.timed_out(handle)
    assert runs[0][:3] == ["systemctl", "show", f"mulebox-job-{SLOT}.service"]
    assert "--user" not in runs[0]


def test_a_unit_gone_after_exit_0_passed(tmp_path):
    ex, _, _ = make(tmp_path, show="LoadState=not-found\nActiveState=inactive\n")
    assert ex.poll(SliceHandle(f"mulebox-job-{SLOT}", SLOT)) == 0


def test_freeze_and_level_steer_the_whole_slot(tmp_path):
    ex, client, _ = make(tmp_path)
    handle = SliceHandle(f"mulebox-job-{SLOT}", SLOT)
    ex.freeze(handle, True)
    ex.prioritize(handle, True)
    ex.prioritize(handle, False)
    assert client.calls == [("freeze", SLOT, True), ("level", SLOT, True), ("level", SLOT, False)]
    assert ex.slotted(handle)


def test_stop_signals_the_units_processes_and_leaves_the_slice(tmp_path, monkeypatch):
    ex, client, _ = make(tmp_path)
    group = tmp_path / "mulebox.slice" / f"mulebox-{SLOT}.slice" / f"mulebox-job-{SLOT}.service"
    group.mkdir(parents=True)
    (group / "cgroup.procs").write_text("4242\n")
    sent = []

    def kill(pid, sig):
        sent.append((pid, sig))
        (group / "cgroup.procs").write_text("")  # it ends at once

    monkeypatch.setattr(slice_exec.os, "kill", kill)
    handle = SliceHandle(f"mulebox-job-{SLOT}", SLOT)
    ex.stop(handle)
    assert sent == [(4242, signal.SIGTERM)] and handle.exit_code == 143
    assert not client.calls  # the slice and its containers stay for the cleanup


def test_a_process_that_cannot_be_stopped_closes_the_slot(tmp_path, monkeypatch):
    group = tmp_path / "g"
    group.mkdir()
    (group / "cgroup.procs").write_text("1\n")
    assert not end_group(group, grace_s=0.0, kill=lambda pid, sig: None)
    ex, client, _ = make(tmp_path)
    monkeypatch.setattr(slice_exec, "end_group", lambda group: False)
    ex.stop(SliceHandle(f"mulebox-job-{SLOT}", SLOT))
    assert ("close", SLOT) in client.calls


UNITS = [{"unit": f"mulebox-{SLOT}.slice", "slot": SLOT},
         {"unit": f"mulebox-job-{SLOT}.service", "slot": SLOT},
         {"unit": f"mulebox-{OTHER}.slice", "slot": OTHER},
         {"unit": f"mulebox-run-{OTHER}.service", "slot": OTHER},  # a round's: step 5's
         {"unit": "mulebox-runner\\x2dbuild\\x2d1.slice", "slot": "build-1"}]


def test_job_slots_leave_runners_alone():
    assert job_slots(UNITS) == [SLOT]


def test_the_sweep_closes_slots_no_job_or_round_holds(tmp_path):
    ex, client, _ = make(tmp_path, UNITS)
    assert ex.sweep(lambda: {SLOT, OTHER}) == []
    assert ex.sweep(lambda: {OTHER}) == [SLOT]
    assert ("close", SLOT) in client.calls and ("close", OTHER) not in client.calls


def test_the_sweep_closes_a_round_no_longer_held(tmp_path):
    ex, client, _ = make(tmp_path, UNITS)
    assert ex.sweep(lambda: {SLOT}) == [OTHER]


def test_the_sweep_keeps_a_registered_runners_slice(tmp_path):
    ex, client, _ = make(tmp_path, UNITS)
    held = lambda: {SLOT, OTHER}  # noqa: E731
    assert ex.sweep(held, lambda: {"build-1"}) == []
    assert ex.sweep(held) == []  # runners not known: their slices left alone
    assert ex.sweep(held, lambda: set()) == ["build-1"]  # its runner is gone


def test_orphans_at_start_are_the_user_units_and_every_job_slot(tmp_path):
    ex, client, _ = make(tmp_path, UNITS)
    orphans = ex.list_orphans()
    assert orphans == ["mulebox-job-job-" + OTHER, f"mulebox-job-{SLOT}"]
    ex.kill(f"mulebox-job-{SLOT}")
    ex.kill("mulebox-job-job-" + OTHER)
    assert ("close", SLOT) in client.calls
    assert ("kill", "mulebox-job-job-" + OTHER) in ex.fallback.calls


def test_no_service_at_start_leaves_the_user_units(tmp_path):
    ex, client, _ = make(tmp_path)
    client.fail = SlicesUnavailable("gone")
    assert ex.list_orphans() == ["mulebox-job-job-" + OTHER]


def test_a_slot_that_cannot_open_runs_the_job_as_before(tmp_path):
    ex, client, _ = make(tmp_path)
    assert ex.open_slot(SLOT)
    client.fail = SlicesError("full", "slices.too_many", "slices.too_many")
    assert not ex.open_slot(SLOT)
    ex.close_slot(SLOT)  # logged, not raised: the sweep tries again


def test_runtime_is_whole_seconds_within_the_services_limit():
    assert slice_exec.runtime_s(None) is None
    assert slice_exec.runtime_s(0.2) == 1
    assert slice_exec.runtime_s(10 ** 9) == 7 * 24 * 3600
