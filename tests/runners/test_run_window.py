"""A runner's runs (M16.10): recorded from the slot's grant to the completed hook, kept until
their containers are proven gone, and a crashed run closed at the next hook's start, at its
last sign, never left open over the idle time after it."""

import json
import os

import pytest

from mulebox.runners import layout, run_window
from mulebox.runners.run_window import SLACK_S, Record, Window
from mulebox.worker.paths import NodePaths

RUNNER = "build-1-example-app"


@pytest.fixture
def paths(tmp_path):
    roots = {}
    for key in ("jobs", "cache", "staging", "runners"):
        (tmp_path / "roots" / key).mkdir(parents=True)
        roots[key] = str(tmp_path / "roots" / key)
    found = NodePaths.from_config(roots)
    (found.runners / RUNNER).mkdir()
    return found


def test_runs_are_kept_until_their_containers_are_proven_gone(paths):
    run_window.begin(paths, RUNNER, 1000.0, "4242")
    assert run_window.read(paths, RUNNER) == Record(Window(1000.0, run_id="4242"))
    first = run_window.end(paths, RUNNER, 1600.0)
    assert first == Window(1000.0, 1600.0, "4242")
    assert run_window.end(paths, RUNNER, 1700.0) is None  # ended once
    run_window.begin(paths, RUNNER, 2000.0, "4243")  # the next run keeps the one not cleared
    second = run_window.end(paths, RUNNER, 2600.0)
    assert run_window.read(paths, RUNNER).pending == (first, second)
    run_window.cleared(paths, RUNNER, (first,))
    assert run_window.read(paths, RUNNER) == Record(None, (second,))
    record = json.loads((paths.runners / RUNNER / run_window.FILE).read_text())
    assert record == {"current": None, "pending": [
        {"started_at": 2000.0, "ended_at": 2600.0, "run_id": "4243"}]}


def test_a_crashed_run_closes_at_its_start_with_no_sign_of_it(paths):
    run_window.begin(paths, RUNNER, 1000.0, "4242")  # its completed hook never ran
    closed = run_window.close_open(paths, RUNNER, 5000.0)
    assert closed == Window(1000.0, 1000.0, "4242", until=5000.0)
    assert run_window.read(paths, RUNNER) == Record(None, (closed,))
    assert run_window.close_open(paths, RUNNER, 6000.0) is None
    assert closed.holds(1000.0, 0) and not closed.holds(1500.0, 0)
    assert closed.reaches(1500.0, 0) and not closed.reaches(5000.0 + SLACK_S + 1, 0)


def test_a_crashed_run_ends_at_the_last_write_to_its_diary(paths):
    diag = paths.runners / RUNNER / "_diag"
    diag.mkdir()
    for name, at in (("Worker_20261210-100000-utc.log", 900.0),  # an older run's
                     ("Worker_20261210-110000-utc.log", 1300.0),  # the crashed run's
                     ("Worker_20261210-120000-utc.log", 4990.0)):  # the current job's own
        (diag / name).write_text("x")
        os.utime(diag / name, (at, at))
    run_window.begin(paths, RUNNER, 1000.0)
    assert run_window.close_open(paths, RUNNER, 5000.0) == Window(1000.0, 1300.0, until=5000.0)


def test_a_record_of_the_format_before_is_read(paths):
    path = paths.runners / RUNNER / run_window.FILE
    path.write_text('{"started_at": 1000.0, "ended_at": 1600.0}\n')
    assert run_window.read(paths, RUNNER) == Record(None, (Window(1000.0, 1600.0),))
    path.write_text('{"started_at": 1000.0}\n')
    assert run_window.read(paths, RUNNER) == Record(Window(1000.0))


def test_an_isolated_runner_and_a_bad_record_keep_nothing(paths):
    place = paths.runners / "place-1"
    place.mkdir()
    layout.write_meta(paths, place, {"isolated": True})
    run_window.begin(paths, "place-1", 1000.0)
    assert not (place / run_window.FILE).exists()
    (paths.runners / RUNNER / run_window.FILE).write_text("{not json")
    assert run_window.read(paths, RUNNER) == Record()
    assert run_window.end(paths, RUNNER, 1.0) is None


def test_no_run_is_dropped_while_its_containers_are_not_proven_gone(paths):
    for n in range(40):
        run_window.begin(paths, RUNNER, 1000.0 * n)
        run_window.end(paths, RUNNER, 1000.0 * n + 10)
    pending = run_window.read(paths, RUNNER).pending
    assert len(pending) == 40 and pending[0].start == 0.0


def test_a_window_holds_with_slack_and_an_open_one_ends_now():
    run = Window(1000.0, 1600.0)
    assert run.holds(1000.0 - SLACK_S, 0) and run.holds(1600.0 + SLACK_S, 0)
    assert not run.holds(990.0, 0) and not run.holds(1610.0, 0)
    assert Window(1000.0).holds(1700.0, now=1800.0)
    assert not Window(1000.0).holds(1900.0, now=1800.0)
