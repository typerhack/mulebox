"""A GitHub job's progress from its steps (common/ci_progress.py)."""

from mulebox.common.ci_progress import estimate

USUAL = {"runs": 4, "stages": {"Set up job": 10.0, "Run tests": 80.0, "Complete job": 10.0}}


def row(stage, start, end=None):
    return {"stage": stage, "name": stage, "started_at": start, "finished_at": end}


def test_between_two_steps_the_figure_holds_at_the_steps_done():
    found = estimate(None, USUAL, [row("Set up job", 0, 10), row("Run tests", 10, 90)], None, 91)
    assert (found["pct"], found["whole"], found["step"]) == (90, 90, 3)


def test_a_step_past_its_usual_length_holds_and_never_reaches_100():
    found = estimate(None, USUAL, [row("Set up job", 0, 10), row("Run tests", 10, 90),
                                   row("Complete job", 90)], None, 10_000)
    assert found["pct"] == 99


def test_a_step_no_past_run_had_counts_nothing_of_its_own():
    reading = {"counter": {"runner": "pytest", "done": 50, "total": 100}, "seen": {},
               "runner": "pytest", "announced": None}
    found = estimate(reading, USUAL, [row("Set up job", 0, 10), row("New step", 10)], None, 50)
    assert (found["pct"], found["runner"], found["stage"]) == (10, None, "New step")


def test_too_little_history_counts_steps_and_never_goes_past_the_list():
    found = estimate(None, {"runs": 2, "stages": USUAL["stages"]},
                     [row(f"s{n}", n, n + 1) for n in range(6)] + [row("Post x", 6)], 4, 7)
    assert (found["pct"], found["step"], found["steps"], found["source"]) == (99, 4, 4, "steps")


def test_nothing_tells_without_rows_history_or_a_list():
    assert estimate(None, USUAL, [], 4, 0) is None
    assert estimate(None, None, [row("Set up job", 0)], None, 1) is None


def test_the_runners_own_steps_are_not_counted_against_the_list():
    # as seen on a real run: "Set up runner" ran first, so the 12th listed step read 13 of 13
    rows = [row("Set up runner", 0, 1)] + [row(f"s{n}", n + 1, n + 2) for n in range(11)]
    found = estimate(None, None, rows + [row("Run pnpm check", 12)], 13, 13)
    assert (found["step"], found["steps"], found["pct"]) == (12, 13, 84)
    post = estimate(None, None, rows + [row("Run pnpm check", 12, 20), row("s13", 20, 21),
                                        row("Post Run actions/checkout@v4", 21)], 13, 22)
    assert (post["step"], post["pct"]) == (13, 99)
