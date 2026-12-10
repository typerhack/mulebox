"""An upgrade's steps kept on the node (worker/upgrade_steps.py, M32.3)."""

import pytest

from mulebox.worker.upgrade_steps import StepLog, parse


@pytest.mark.parametrize("line, expected", [
    ("mulebox step: install start", ("install", "start")),
    ("mulebox step: trial end", ("trial", "end")),
    ("mulebox step: command start", None),  # a job's stage, not an upgrade's
    ("mulebox step: install", None),
    ("installing mulebox step: install start", None),
])
def test_only_the_installers_own_marks_count(line, expected):
    assert parse(line) == expected


def test_the_file_gives_one_row_a_step_and_survives_a_cut_line(tmp_path):
    times = iter([10.0, 40.0, 41.0])
    book = StepLog(tmp_path, clock=lambda: next(times))
    book.mark("install", "start")
    book.mark("install", "end")
    book.mark("restart", "start")
    with (tmp_path / "steps.jsonl").open("a") as out:
        out.write('{"step": "restart", "eve')  # a power cut mid-write
    assert book.rows() == [
        {"seq": 2, "stage": "install", "started_at": 10.0, "finished_at": 40.0, "exit_code": 0},
        {"seq": 3, "stage": "restart", "started_at": 41.0, "finished_at": None, "exit_code": None}]
    assert book.open_step() == "restart"


def test_a_failed_step_has_a_failing_code(tmp_path):
    book = StepLog(tmp_path, clock=lambda: 5.0)
    book.mark("trial", "start")
    book.mark("trial", "end", passed=False)
    assert book.rows()[0]["exit_code"] == 1 and book.open_step() is None
