"""An upgrade whose waiter stopped before it reported (worker/upgrade_left.py, M32.6)."""

import json
import subprocess
import sys

import pytest

from mulebox.worker import upgrade_left

NOW = 10_000.0


@pytest.fixture
def reports(monkeypatch):
    said, removed = [], []
    monkeypatch.setattr(upgrade_left, "report", lambda program, *args: said.append(args) or 0)
    monkeypatch.setattr(upgrade_left.safepath, "remove_tree", lambda path, roots: removed.append(path))
    return said, removed


def bundle(tmp_path, name="upgrade-1", job_id="job-1", result=None, turn=True, open_at=None):
    folder = tmp_path / name
    folder.mkdir(parents=True)
    (folder / upgrade_left.WHO).write_text(json.dumps({"job_id": job_id}))
    (folder / upgrade_left.LOCK).touch()
    if turn:
        upgrade_left.took_turn(folder)
    if open_at is not None:
        book = upgrade_left.upgrade_steps.StepLog(folder, clock=lambda: open_at)
        book.mark("gateway", "start")
    if result is not None:
        upgrade_left.keep_result(folder, result)
    return folder


def settle(folder):
    return upgrade_left.settle(folder, "mulebox", None, NOW)


def test_a_running_waiter_or_its_programs_are_left_alone(tmp_path, reports):
    folder = tmp_path / "upgrade-1"
    folder.mkdir()
    lock = upgrade_left.hold(folder, "job-1")  # held here: this process is the waiter
    upgrade_left.took_turn(folder)
    script = ("from pathlib import Path; from mulebox.worker import upgrade_left; "
              f"print(upgrade_left.settle(Path({str(folder)!r}), 'mulebox', None, 0.0))")
    try:
        seen = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                              check=True)
        assert seen.stdout.strip() == "busy"
    finally:
        lock.close()


def test_a_kept_result_is_reported_and_the_bundle_goes(tmp_path, reports):
    folder = bundle(tmp_path, result=True)
    assert settle(folder) == "reported"
    assert reports == ([("job-1", folder, True)], [folder])


def test_an_install_with_no_result_is_reported_failed(tmp_path, reports):
    folder = bundle(tmp_path, open_at=NOW - upgrade_left.OPEN_STEP_S - 1)
    assert settle(folder) == "reported" and reports[0] == [("job-1", folder, False)]


def test_a_step_that_may_still_run_waits(tmp_path, reports):
    folder = bundle(tmp_path, result=True, open_at=NOW - 30)  # the gateway's upgrader, under sudo
    assert settle(folder) == "a step still runs" and reports == ([], [])


def test_before_its_turn_the_bundle_simply_goes(tmp_path, reports):
    folder = bundle(tmp_path, turn=False)
    assert settle(folder) == "removed before its turn" and reports == ([], [folder])


def test_old_and_refused_bundles_are_left_alone(tmp_path, reports):
    old = tmp_path / "upgrade-0"
    old.mkdir()  # a waiter before 1.100.0: no waiter.json
    (old / upgrade_left.LOCK).touch()
    refused = bundle(tmp_path, result=True)
    upgrade_left.refused(refused)
    assert settle(old) == settle(refused) == "left alone" and reports == ([], [])


def test_a_refused_report_is_marked(tmp_path, monkeypatch):
    folder = bundle(tmp_path, result=True)
    monkeypatch.setattr(upgrade_left.subprocess, "run",
                        lambda *a, **kw: subprocess.CompletedProcess(a, upgrade_left.REFUSED_EXIT))
    assert settle(folder) == "refused" and (folder / upgrade_left.REFUSED).exists()


def test_the_watcher_looks_once_a_minute(tmp_path, reports):
    bundle(tmp_path, result=True)
    watcher = upgrade_left.Watcher(tmp_path, roots=None, program="mulebox")
    watcher.tick(100.0)
    watcher.thread.join(5)
    first = watcher.thread
    watcher.tick(130.0)
    assert watcher.thread is first and len(reports[0]) == 1
