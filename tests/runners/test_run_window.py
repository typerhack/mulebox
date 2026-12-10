"""When a runner's run began and ended (M16.10), and which of its `_work` containers are the
run's: created inside that window, never the owner's own stack from before or after."""

import json
import time
from datetime import datetime

import pytest

from mulebox.runners import layout, run_window
from mulebox.runners.run_window import SLACK_S, Window
from mulebox.worker.docker import Docker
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


def test_a_run_is_recorded_from_its_start_to_its_end(paths):
    assert run_window.begin(paths, RUNNER, 1000.0) is None  # no run before it
    assert run_window.read(paths, RUNNER) == Window(1000.0)
    assert run_window.end(paths, RUNNER, 1600.0) == Window(1000.0, 1600.0)
    assert run_window.end(paths, RUNNER, 1700.0) is None  # ended once
    assert run_window.begin(paths, RUNNER, 2000.0) == Window(1000.0, 1600.0)
    record = json.loads((paths.runners / RUNNER / run_window.FILE).read_text())
    assert record == {"started_at": 2000.0}


def test_an_isolated_runner_and_a_bad_record_keep_nothing(paths):
    place = paths.runners / "place-1"
    place.mkdir()
    layout.write_meta(paths, place, {"isolated": True})
    assert run_window.begin(paths, "place-1", 1000.0) is None
    assert not (place / run_window.FILE).exists()
    (paths.runners / RUNNER / run_window.FILE).write_text("{not json")
    assert run_window.read(paths, RUNNER) is None
    assert run_window.end(paths, RUNNER, 1.0) is None


def test_a_window_holds_with_slack_and_an_open_one_ends_now():
    run = Window(1000.0, 1600.0)
    assert run.holds(1000.0 - SLACK_S, 0) and run.holds(1600.0 + SLACK_S, 0)
    assert not run.holds(990.0, 0) and not run.holds(1610.0, 0)
    assert Window(1000.0).holds(1700.0, now=1800.0)
    assert not Window(1000.0).holds(1900.0, now=1800.0)


def test_dockers_created_at_reads_with_its_zone():
    t = time.time() // 1
    text = datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d %H:%M:%S %z %Z")
    assert run_window.created_at(text) == t
    assert run_window.created_at("2026-12-10 16:27:51 +0100 CET") == 1796916471.0
    assert run_window.created_at("yesterday") is None


def test_containers_sorts_the_runs_from_the_others(paths):
    work = str(paths.runners / RUNNER / "_work" / "a" / "a")

    def at(t):
        return datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%d %H:%M:%S %z %Z")

    lines = [f"run\t{work}\t{at(1300)}", f"owner\t{work}\t{at(100)}",
             f"odd\t{work}\tnot a time", f"elsewhere\t/srv/app\t{at(1300)}"]

    def daemon(argv, env, cwd, timeout_s):
        import subprocess
        return subprocess.CompletedProcess([], 0, "\n".join(lines) + "\n", "")

    found = run_window.containers(Docker(daemon), paths.runners, RUNNER, Window(1000, 1600), 0)
    assert found.ids == ["run"] and found.others == 2
    none = run_window.containers(Docker(daemon), paths.runners, RUNNER, None, 0)
    assert none.ids == [] and none.others == 3
