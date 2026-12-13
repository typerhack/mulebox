"""A running job's progress from the best signal there is, named, and none from none."""

from mulebox.common.progress import estimate

USUAL = {"runs": 5, "job_s": 100.0,
         "stages": {"prepare": 10.0, "install": 40.0, "command": 50.0}}


def rows(*stages, now=1000.0):
    out = []
    for n, (stage, started) in enumerate(stages):
        finished = stages[n + 1][1] if n + 1 < len(stages) else None
        out.append({"seq": n, "stage": stage, "started_at": started, "finished_at": finished})
    return out


def test_a_counter_comes_first_and_says_whose_it_is():
    reading = {"counter": {"runner": "pytest", "done": 45, "total": 100}, "seen": {},
               "runner": "pytest"}
    got = estimate(reading, {"pytest": {"ran": 900, "skipped": 0}}, USUAL, rows(("command", 0)), 5)
    assert got["pct"] == 45 and got["source"] == "counter"
    assert got["text"] == "45% (pytest's own counter)"


def test_playwright_counter_names_its_count():
    reading = {"counter": {"runner": "playwright", "done": 120, "total": 340}, "seen": {},
               "runner": "playwright"}
    assert estimate(reading, None, None, [], 0)["text"] == (
        "35% (Playwright's own counter, 120 of 340 tests)")


def test_tests_seen_against_the_last_pass():
    reading = {"counter": None, "seen": {"cargo": 136}, "runner": "cargo", "announced": 150}
    got = estimate(reading, {"cargo": {"ran": 330, "skipped": 10}}, None, [], 0)
    assert got["source"] == "tests" and got["pct"] == 40 and got["total"] == 340
    assert got["text"].startswith("about 40% (cargo: 136 tests so far of the 340")


def test_an_estimate_never_says_done_while_it_runs():
    reading = {"counter": None, "seen": {"cargo": 400}, "runner": "cargo"}
    assert estimate(reading, {"cargo": {"ran": 340, "skipped": 0}}, None, [], 0)["pct"] == 99


def test_a_counter_of_a_suite_that_ended_gives_way_to_the_one_running_now():
    reading = {"counter": {"runner": "pytest", "done": 100, "total": 100}, "seen": {"cargo": 10},
               "runner": "cargo", "announced": 40}
    got = estimate(reading, None, None, [], 0)
    assert got["runner"] == "cargo" and got["pct"] == 25 and "announced so far" in got["text"]


def test_stages_against_their_usual_lengths():
    # prepare (10) done, install for 20 s of its usual 40: 30 of 100
    got = estimate(None, None, USUAL, rows(("prepare", 0.0), ("install", 10.0)), 30.0)
    assert got == {"pct": 30, "source": "stages", "runner": None, "stage": "install", "runs": 5, "whole": 30,
                   "text": "about 30% (by stage, in install, against the usual length of each "
                           "stage over 5 runs)"}
    # a stage past its usual length holds at its end
    assert estimate(None, None, USUAL, rows(("prepare", 0.0), ("install", 10.0)), 500.0)["pct"] == 50


def test_nothing_to_go_by_gives_nothing():
    assert estimate(None, None, None, rows(("command", 0.0)), 5.0) is None
    assert estimate(None, None, {**USUAL, "runs": 2}, rows(("command", 0.0)), 5.0) is None
    assert estimate({"counter": None, "seen": {"go": 3}, "runner": "go"}, {}, None, [], 0) is None
    finished = [{"seq": 0, "stage": "command", "started_at": 0.0, "finished_at": 9.0}]
    assert estimate(None, None, USUAL, finished, 10.0) is None


def test_whole_job_adds_the_stages_done_to_the_counter_of_the_stage_running():
    reading = {"counter": {"runner": "pytest", "done": 40, "total": 100}, "seen": {},
               "runner": "pytest"}
    got = estimate(reading, None, USUAL, rows(("prepare", 0), ("install", 10), ("command", 50)), 70)
    assert got["pct"] == 40 and got["whole"] == 70  # 10 + 40 + 50 * 0.4 of 100


def test_whole_job_is_the_stage_figure_itself_by_stage_and_none_without_history():
    got = estimate(None, None, USUAL, rows(("prepare", 0), ("install", 10)), 30)
    assert got["source"] == "stages" and got["whole"] == got["pct"]
    reading = {"counter": {"runner": "pytest", "done": 40, "total": 100}, "seen": {},
               "runner": "pytest"}
    assert estimate(reading, None, None, rows(("command", 0)), 5)["whole"] is None
    assert estimate(reading, None, USUAL, rows(("setup", 0)), 5)["whole"] is None


def test_a_count_with_nothing_to_measure_against_is_said_without_a_percentage():
    """M33.10: a `mulebox run` of vitest has no counter, no last pass and no stage history."""
    reading = {"counter": None, "seen": {"vitest": 466}, "runner": "vitest"}
    assert estimate(reading, {}, None, rows(("command", 0.0)), 5.0) is None  # not asked
    got = estimate(reading, {}, None, rows(("command", 0.0)), 5.0, count=True)
    assert got == {"pct": None, "source": "count", "runner": "vitest", "done": 466,
                   "total": None, "whole": None,
                   "text": "466 tests so far (vitest; nothing earlier to measure against, so no "
                           "percentage)"}


def test_a_count_gives_way_to_any_measure():
    reading = {"counter": None, "seen": {"vitest": 466}, "runner": "vitest"}
    last = {"vitest": {"ran": 7997, "skipped": 0}}
    assert estimate(reading, last, None, [], 0, count=True)["source"] == "tests"
    staged = estimate(reading, {}, USUAL, rows(("prepare", 0.0), ("command", 10.0)), 30.0,
                      count=True)
    assert staged["source"] == "stages"
    assert estimate({"counter": None, "seen": {}, "runner": None}, {}, None, [], 0,
                    count=True) is None
