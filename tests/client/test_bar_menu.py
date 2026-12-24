"""The menu's rows, word for word as the picked mockup has them (M31.2)."""

import json

import pytest

from mulebox.cli import build_parser
from mulebox.client.bar import menu, status, text, waybar
from mulebox.client.bar.ask import facts_of
from mulebox.client.bar.status import Tries

from .bar_cases import (AWAY, BUSY, CHECK, FRESH, IDLE, LOST, MIN, MINE, NEEDS, NOW, PAUSE, facts,
                        finished, node, running)

SEEN = {"j-2"}
SEP = "---"
ACTIONS = ["Open the dashboard", "Open the latest failure", "Pause a node >", "Refresh",
           "Updated 14:02", SEP, "Hide the icon >"]


def rows(found, tries=FRESH, now=NOW, seen=SEEN):
    return menu.rows_of(status.build(found, seen, tries, "alice@build-1"), tries, now)


def words(found, tries=FRESH, now=NOW, seen=SEEN):
    return [SEP if r["kind"] == "separator" else r["text"] + (" >" if r["rows"] else "")
            for r in rows(found, tries, now, seen)]


def test_busy():
    assert words(BUSY) == [
        "2 running, 3 waiting", "Running", "example-app check, 4m of about 9m, on build-1",
        "example-api test, 1m of about 3m, on build-1", "3 waiting, the next starts in about 5m",
        SEP, "From this dev machine", "example-app lint passed, 12m ago",
        "example-app check failed, 1h ago", "example-api test passed, 2h ago", SEP,
        "build-1: 2 of 2 slots busy", "mac-1: free", "At home, over SSH", SEP, *ACTIONS]


def test_idle():
    assert words(IDLE) == [
        "Idle", "Nothing is running or waiting", SEP, "From this dev machine",
        "example-app lint passed, 12m ago", "example-app check failed, 1h ago", SEP,
        "build-1: free, 2 slots", "mac-1: free", "At home, over SSH", SEP, *ACTIONS]


def test_needs_you():
    found = words(NEEDS)
    assert found[:8] == [
        "Needs you: 1 failure, 1 ask, 1 pause", "example-app check failed 3m ago, exit 1",
        "An agent in example-app asks for more space on build-1, 30GB",
        "mac-1 paused by alice 20m ago: macOS update", SEP, "Running",
        "example-api test, 1m of about 3m, on build-1", "Nothing waiting"]
    assert "build-1: 1 of 2 slots busy" in found and "mac-1: paused" in found
    assert "Resume mac-1, or pause a node >" in found


def test_unreachable_says_every_fact_as_old():
    now = NOW + 9 * MIN
    found = rows(BUSY, LOST, now)
    assert words(BUSY, LOST, now) == [
        "build-1 does not answer", "Tried at home and through the relay", SEP,
        "As it was at 14:02, 9m ago", "2 were running, 3 waiting",
        "example-app lint passed at 13:50", "example-app check failed at 13:02",
        "example-api test passed at 12:02", SEP, "Open the dashboard",
        "Open the latest failure: no answer", "Pause or resume: no answer", "Try again now",
        "Last tried 14:11, next in 30s", SEP, "Hide the icon >"]
    assert not any(r["enabled"] or r["run"] for r in found[:9])


def test_away():
    assert words(AWAY) == [
        "1 running, 1 waiting", "Your projects from away: example-app, example-api", "Running",
        "example-app check, 4m of about 9m, on build-1", "1 waiting, starts in about 6m", SEP,
        "From this dev machine", "example-app lint passed, 12m ago",
        "example-app check failed, 1h ago", SEP, "build-1: answers",
        "Away, through the relay until 21:30", SEP, "Open the dashboard: only at home",
        "Open the latest failure: only at home", "Pause or resume: only at home", "Refresh",
        "Updated 14:02, through the relay", SEP, "Hide the icon >"]
    assert all(r["run"] is None for r in rows(AWAY))  # nothing there can run


def test_missed_once_keeps_the_state_and_stops_the_counting():
    said = status.build(BUSY, SEEN, Tries(NOW + 30, missed=1), "build-1")
    assert said["state"] == "running" and said["old"]
    found = words(BUSY, Tries(NOW + 30, missed=1), NOW + 10 * MIN)
    assert "example-app check, 4m of about 9m, on build-1" in found
    assert "Updated 14:02, 10m ago; trying again" in found


def test_after_a_sleep_the_facts_are_old_at_once():
    said = status.build(BUSY, SEEN, Tries(NOW, suspect=True), "build-1")
    assert said["old"] and said["state"] == "running"


@pytest.mark.parametrize("missed, state", [(0, "needs_you"), (2, "needs_you"),
                                           (3, "unreachable")])
def test_unreachable_wins_over_a_waiting_failure_after_three(missed, state):
    assert status.build(BUSY, set(), Tries(NOW, missed=missed), "build-1")["state"] == state


def test_no_facts_at_all_is_unreachable_with_nothing_known():
    said = status.build(None, set(), Tries(NOW, missed=1), "build-1")
    assert said["state"] == "unreachable" and said["at"] is None and said["old"]
    assert said["counts"] == {"running": None, "waiting": None, "needs_you": None}
    assert json.dumps(menu.rows_of(said, Tries(NOW, missed=1), NOW))


def test_the_schema_has_every_key_the_note_names():
    said = status.build(BUSY, SEEN, FRESH, "build-1")
    assert {"schema", "mulebox", "node_version", "state", "at", "tried_at", "old", "route",
            "counts", "needs_you", "running", "next_start_s", "mine", "nodes", "dashboard",
            "lacks"} <= set(said)
    assert said["schema"] == 1 and set(said["route"]) >= {"via", "away_until", "scope"}
    assert set(said["running"][0]) == {"job_id", "project", "job", "branch", "node", "started_at",
                                       "usual_s", "mine"}
    assert {"job_id", "project", "job", "outcome", "finished_at", "seen"} <= set(said["mine"][0])
    assert set(said["nodes"][0]) == {"name", "id", "online", "slots", "busy", "paused"}
    need = status.build(NEEDS, set(), FRESH, "build-1")["needs_you"]
    assert [n["kind"] for n in need] == ["failed", "ask", "paused"]
    assert need[0]["job_id"] == "j-9" and need[2]["node"] == "mac-1"


def test_lists_are_capped_and_the_rest_opens_the_dashboard():
    many = [running(f"j-{n}", "example-app", f"job{n}", 1, None) for n in range(5)]
    found = rows(facts(running=many, nodes=[node(f"build-{n}", 1, 0) for n in range(9)]))
    more = [r for r in found if r["text"].startswith("and ")]
    assert [r["text"] for r in more] == ["and 2 more", "and 5 more"]
    assert all(r["run"] == ["dashboard", "open", "--direct"] for r in more)


def test_every_click_is_a_command_that_exists():
    paused = {**PAUSE, "what": "project", "node": None, "project": "example-app",
              "id": "example-app"}
    todo = [r for found in (BUSY, IDLE, NEEDS, facts(needs=[paused]))
            for r in rows(found, seen=set())]
    runs = []
    while todo:
        r = todo.pop()
        todo += r["rows"]
        runs += [r["run"]] if r["run"] else []
    assert ["dashboard", "open", "--job", "j-7"] in runs
    assert ["machine", "resume", "mac-1"] in runs and ["project", "resume", "example-app"] in runs
    for run in runs:
        assert callable(build_parser().parse_args(run).func)


NASTY = "a\nb\x1b[31m\u202e<b>&" + "x" * 500


def test_a_name_can_neither_add_a_row_nor_turn_the_text_nor_be_an_option():
    assert text.clean("a\n b\t\u202ec\u2028d\x00") == "a b c d"
    assert len(text.clean(NASTY)) <= text.NAME
    assert text.argument("--yes") is None and text.argument("a b") is None
    found = facts(running=[{**CHECK, "job_id": "--port=1"}], nodes=[node("-x", 1, 0)])
    runs = [r["run"] for r in rows(found) if r["run"]]
    assert not any("--port=1" in run or "-x" in run for run in runs)


def seen_run(found, tries=FRESH, seen=SEEN, pending=None):
    return menu.seen_run(status.build(found, seen, tries, "build-1", pending))


def test_opening_the_menu_marks_only_the_failures_drawn_in_it():
    assert seen_run(BUSY) is None and seen_run(IDLE) is None
    assert seen_run(NEEDS) == ["status", "--bar", "--seen", "j-9"]
    five = [finished(f"j-{n}", "example-app", f"job{n}", "failed", n * MIN, 1) for n in range(5)]
    assert seen_run(facts(finished=five), seen=set()) == ["status", "--bar", "--seen", "j-0,j-1,j-2"]
    # with no answer the menu draws no needs, only the last results
    assert seen_run(facts(finished=MINE), LOST, set(), five) == ["status", "--bar", "--seen", "j-2"]
    assert menu.seen_run(status.build(None, set(), FRESH, "build-1")) is None
    assert build_parser().parse_args(seen_run(NEEDS)).seen == "j-9"


def test_a_failure_older_than_the_last_results_is_still_said_and_opened():
    old = finished("j-old", "example-app", "check", "failed", 3 * MIN, 1)
    passed = [finished(f"p-{n}", "example-api", "test", "passed", n) for n in range(20)]
    said = status.build(facts(finished=passed), set(), FRESH, "build-1", [old])
    texts = {r["text"]: r["run"] for r in menu.rows_of(said, FRESH, NOW)}
    page = ["dashboard", "open", "--job", "j-old"]
    assert said["state"] == "needs_you"
    assert texts["example-app check failed 3m ago, exit 1"] == page
    assert texts["Open the latest failure"] == page


def test_a_long_name_is_cut_for_the_eye_and_whole_in_the_command():
    long = "build-" + "x" * 60
    rest = {"workers": [{"worker": long, "online": True, "slots": 1},
                        {"worker": long + "2", "online": True, "slots": 1, "draining": True}],
            "projects_paused": [{"project": "app-" + "y" * 60}]}
    found = facts_of({"jobs": [{"job_id": "j-" + "z" * 60, "state": "running", "kind": "job"}]},
                     rest, target="build-1", via="lan", at=NOW, lacks=[])
    todo, runs, texts = rows(found), [], []
    while todo:
        r = todo.pop()
        todo += r["rows"]
        runs.append(r["run"])
        texts.append(r["text"])
    assert ["machine", "resume", long + "2"] in runs
    assert ["project", "resume", "app-" + "y" * 60] in runs
    assert ["dashboard", "open", "--job", "j-" + "z" * 60] in runs
    assert any(run and run[:3] == ["machine", "drain", long] for run in runs)
    assert not any(long in text for text in texts)


def way(found, tries=FRESH, now=NOW, seen=SEEN):
    return waybar.of(status.build(found, seen, tries, "build-1"), tries, now)


@pytest.mark.parametrize("found, tries, seen, shown, classes", [
    (IDLE, FRESH, SEEN, "○", ["idle"]),
    (BUSY, FRESH, SEEN, "● 2 +3", ["running"]),
    (facts(running=[CHECK], waiting=0), FRESH, set(), "! 1  ● 1", ["needs"]),
    (BUSY, LOST, SEEN, "× 14:02", ["unreachable", "old"]),
    (AWAY, FRESH, SEEN, "● 1 +1 ⇄", ["running", "away"]),
])
def test_waybar_marks_and_counts(found, tries, seen, shown, classes):
    said = way(found, tries, NOW, seen)
    assert (said["text"], said["class"], said["alt"]) == (shown, classes, classes[0])


def test_waybar_tooltips_say_the_facts():
    busy = way(BUSY)["tooltip"]
    assert busy.startswith("mulebox: 2 running, 3 waiting\n\nrunning  example-app check  4m")
    assert "build-1  2 of 2 slots busy" in busy and "at home, over SSH    updated 14:02" in busy
    needs = way(NEEDS, seen=set())["tooltip"]
    assert needs.endswith("click: open the latest failure")
    lost = way(BUSY, LOST, NOW + 9 * MIN)["tooltip"]
    assert "last tried 14:11, next in 30s\n\nas it was at 14:02, 9m ago\n2 were running" in lost
    assert "passed  example-app lint" in lost


def test_only_waybar_is_escaped():
    odd = [finished("j-1", "a<b>", "x&y", "passed", MIN), *MINE[1:]]
    assert "a&lt;b&gt; x&amp;y" in way(facts(finished=odd))["tooltip"]
    assert "a<b> x&y passed, 1m ago" in words(facts(finished=odd))
