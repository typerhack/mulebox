"""The menu's rows, word for word as the picked mockup has them (option B of design-system/m31/
tray-2.html), and Waybar's words."""

import json

import pytest

from mulebox.cli import build_parser
from mulebox.client.bar import menu, pictures, status, text, waybar, words
from mulebox.client.bar.ask import facts_of
from mulebox.client.bar.status import Tries

from .bar_cases import (AWAY, BUSY, CHECK, FRESH, IDLE, LOST, MIN, MINE, NEEDS, NOW, PAUSE, TEST,
                        WAITING, facts, finished, node, running)

SEEN = {"j-2"}
COUNT = TEST["count"]
SEP = "---"
BOARD = "Open the dashboard"
OPEN = ["dashboard", "open", "--direct"]


def said_of(found, tries=FRESH, seen=SEEN, pending=None):
    return status.build(found, seen, tries, "alice@build-1", pending)


def rows(found, tries=FRESH, now=NOW, seen=SEEN, **more):
    return menu.rows_of(status.for_icon(said_of(found, tries, seen)), tries, now, **more)


def lines(found):
    return [SEP if r["kind"] == "separator" else r["text"] + (" >" if r["rows"] else "") for r in found]


def shown(found, tries=FRESH, now=NOW, seen=SEEN, **more):
    return lines(rows(found, tries, now, seen, **more))


def under(found, name):
    return [r["text"] for r in next(r for r in found if r["text"] == name)["rows"]]


def test_busy():
    assert shown(BUSY) == [
        "check on main, about 5m left", "test on fix-login, 44%, about 2m left",
        "3 waiting, the next starts in about 5m >", SEP, "History >", SEP, BOARD, "Cancel a job >", "More >"]
    found = rows(BUSY)
    assert found[0]["run"] == ["dashboard", "open", "--job", "j-7"]
    assert under(found, "Cancel a job") == ["Cancel check on main", "Cancel test on fix-login"]
    assert under(found, "More") == [
        "Pause build-1", "Pause mac-1", "Turn the icon off",
        "Turn it off until I log in again", "Bring it back: mulebox tray on"]


def test_the_waiting_jobs_are_a_list_with_when_each_starts():
    line = next(r for r in rows(BUSY) if r["text"].startswith("3 waiting"))["rows"]
    assert [r["text"] for r in line] == ["check on fix-a, starts in about 5m", "test on fix-b, starts in about 12m",
                                         "lint on fix-c"]
    assert [(r["name"], r["detail"], r["said"]) for r in line][0] == ("check", "fix-a", "in about 5m")
    assert line[0]["run"] == ["dashboard", "open", "--job", "w-1"]
    many = facts(waiting=60, queued=WAITING * 10)
    line = next(r for r in rows(many) if r["text"].startswith("60 waiting"))["rows"]
    assert len(line) == 9 and line[-1]["text"] == "and 52 more"
    away = rows(facts(via="relay"))  # this machine serves the pages itself (dashboard/away)
    assert all(r["run"] for r in next(r for r in away if r["rows"] and not r.get("role"))["rows"])
    none = next(r for r in rows(facts(waiting=12, queued=[])) if r["text"].startswith("12 waiting"))
    assert not none["rows"] and not none["enabled"]  # facts kept by an earlier version


def test_idle_keeps_results_in_history_and_offers_nothing_to_cancel():
    assert shown(IDLE) == ["Idle", SEP, "History >", SEP, BOARD, "More >"]
    assert under(rows(IDLE), "History") == ["lint on main passed, 12m ago", "check on main failed, 1h ago"]


def test_an_ask_and_a_pause_are_on_top_and_a_failure_only_in_history():
    found = shown(NEEDS)
    assert found[:6] == [
        "An agent in example-app asks for more space on build-1, 30GB",
        "mac-1 paused 20m ago", "by alice: macOS update", SEP, "test on fix-login, 44%, about 2m left", SEP]
    assert under(rows(NEEDS), "More")[:2] == ["Resume mac-1", "Pause build-1"]


def test_failures_nobody_saw_neither_fill_the_menu_nor_take_the_icon():
    failures = [finished(f"j-{n}", "example-app", f"job{n}", "failed", n * MIN, 1) for n in range(12)]
    for found, state, first in ((facts(finished=failures), "running", "check on main, about 5m left"),
                                (facts(finished=failures, running=[], waiting=0, queued=[]), "idle", "Idle")):
        said = said_of(found, seen=set())
        icon = status.for_icon(said)
        assert (said["state"], icon["state"], icon["counts"]["needs_you"]) == ("needs_you", state, 0)
        assert not words.title(icon, NOW).startswith("Needs you")
        drawn = rows(found, seen=set())
        assert drawn[0]["text"] == first and not any("failed" in r["text"] for r in drawn)
        assert under(drawn, "History") == [f"job{n} on main failed, {n}m ago" if n else "job0 on main failed, just now"
                                           for n in range(5)]
    assert status.for_icon(said_of(facts(finished=failures), LOST, set()))["state"] == "unreachable"


def test_with_no_answer_the_old_facts_are_grey_and_say_no_progress():
    now = NOW + 9 * MIN
    found = rows(BUSY, LOST, now)
    assert lines(found) == [
        "No connection to build-1 since 14:02", "It does not answer on this network, and away mode is off",
        "As it was then, 9m ago:", "check on main",
        "test on fix-login", "3 waiting", SEP, "Try again", "More >"]
    assert not any(r["enabled"] or r["run"] for r in found[:7])
    assert under(found, "More")[0].startswith("Turn")


def test_away_the_dashboard_opens_and_only_its_own_jobs_may_be_cancelled():
    others = {**TEST, "mine": False, "may_cancel": False}
    found = rows(facts(via="relay", running=[CHECK, others], waiting=0))
    assert lines(found)[-3:] == ["Open the dashboard", "Cancel a job >", "More >"]
    assert under(found, "Cancel a job") == ["Cancel check on main"]
    assert under(found, "More")[0] == "Pause or resume: only at home"
    assert next(r for r in found if r.get("role") == "board")["run"] == ["dashboard", "open", "--direct"]
    assert shown(AWAY)[1] == "1 waiting, starts in about 6m >"


def test_the_relay_is_said_under_history_and_in_the_tooltip():
    away = facts(via="relay")
    drawn = shown(away)
    assert drawn[drawn.index("History >") + 1].startswith("Away, through the relay")
    assert words.title(said_of(away), NOW).endswith(", through the relay")
    assert not any("relay" in text for text in shown(BUSY)) and "relay" not in words.title(said_of(BUSY), NOW)
    assert "relay" not in words.title(said_of(away, LOST), NOW)


def test_only_what_the_node_would_take_can_be_cancelled():
    no = [{**job, "may_cancel": False} for job in (CHECK, TEST)]
    assert "Cancel a job: none of these can be cancelled from here" in shown(facts(running=no))
    older = [{**job, "may_cancel": None} for job in (CHECK, {**TEST, "mine": False})]
    assert len(under(rows(facts(running=older)), "Cancel a job")) == 2  # it refuses by itself
    assert len(under(rows(facts(running=older, via="relay")), "Cancel a job")) == 1
    worker = status.build(BUSY, SEEN, Tries(NOW, here="worker"), "build-1")
    found = menu.rows_of(worker, Tries(NOW, here="worker"), NOW)
    assert not any("ancel" in r["text"] for r in found)
    assert under(found, "More")[0] == "Pause or resume: from a dev machine"


def test_facts_kept_by_an_earlier_version_are_drawn():
    before = [{k: v for k, v in job.items() if k not in ("count", "may_cancel")} for job in (CHECK, TEST)]
    assert shown(facts(running=before))[1] == "test on fix-login, about 2m left"


@pytest.mark.parametrize(("changed", "how"), [
    ({}, "about 5m left"),
    ({"started_at": NOW - 8.8 * MIN}, "under a minute left"),
    ({"started_at": NOW - 11 * MIN}, "11m so far, usually about 9m"),
    ({"usual_s": None}, "4m so far"),
    ({"usual_s": None, "started_at": NOW - 40}, "40s so far"),
    ({"started_at": None}, "starting"),
    ({"count": {"source": "tests", "runner": "cargo", "done": 212, "total": 480}},
     "44%, about 5m left"),
    ({"count": {"source": "counter", "runner": "pytest", "done": 45, "total": 100}}, "45%, about 5m left"),
    ({"count": {"source": "tests", "runner": "cargo", "done": 480, "total": 480}}, "99%, about 5m left"),
    ({"count": COUNT, "usual_s": None}, "44%, 4m so far"), ({"count": COUNT, "started_at": NOW - 11 * MIN}, "44%, 11m so far"),
])
def test_how_far_a_job_is(changed, how):
    assert words.running({**CHECK, **changed}, NOW) == how


@pytest.mark.parametrize(("running", "seen", "tries", "label"), [
    (0, SEEN, FRESH, ""), (1, SEEN, FRESH, ""), (2, SEEN, FRESH, "2"), (9, SEEN, FRESH, "9"),
    (10, SEEN, FRESH, "9+"), (60, SEEN, FRESH, "9+"), (3, set(), FRESH, ""), (3, SEEN, LOST, "")])
def test_the_number_beside_the_icon_is_the_jobs_running_and_gives_way(running, seen, tries, label):
    found = facts(running=[CHECK] * min(running, 50), running_count=running)
    said = said_of(found, tries, seen)
    assert words.label({**said, "show_count": True}) == label
    for off in ({}, {"show_count": None}, {"show_count": False}):  # off until its owner turns it on
        assert words.label({**said, **off}) == ""


def test_a_row_has_a_picture_where_it_says_how_something_is():
    def icons(*of):
        until = [r["text"] for r in rows(*of)].index("Open the dashboard" if of[0] is not BUSY or len(of) == 1
                                                     else "Try again")
        return [r["icon"] for r in rows(*of)[:until] if r["icon"]]
    assert icons(NEEDS)[:2] == ["bot", "pause"]
    assert icons(BUSY) == ["ring-3", "pie-3", "clock", "ellipsis"] and icons(IDLE) == ["ellipsis"]
    assert not icons(BUSY, LOST)  # a picture would claim to know


@pytest.mark.parametrize("of", [(BUSY,), (NEEDS,), (IDLE,), (AWAY,), (BUSY, LOST)])
def test_all_that_can_be_clicked_has_a_picture(of):
    def every(found):
        return [r for row in found for r in (row, *every(row["rows"]))]
    clicks = [r for r in every(rows(*of)) if r["run"] or r.get("tray") or r["rows"]]
    assert clicks and all(r["icon"] in pictures.ALL for r in clicks)


@pytest.mark.parametrize(("changed", "picture"), [
    ({}, "ring-3"), ({"started_at": NOW}, "ring-0"), ({"started_at": NOW + 5}, "ring-0"),
    ({"started_at": NOW - 60 * MIN}, "ring-7"),  # an estimate never reads as done
    ({"usual_s": None}, "circle-dashed"), ({"usual_s": -60}, "circle-dashed"),
    ({"count": {"source": "counter", "done": 3.0, "total": 8}}, "pie-3"),
    ({"count": {"source": "tests", "done": -4, "total": 0}}, "pie-0"), ({"started_at": None}, "circle-dashed"),
    ({"count": {"source": "counter", "runner": "playwright", "done": 480, "total": 480}}, "pie-8"),
    ({"count": {"source": "counter", "runner": "playwright", "done": 0, "total": 480}}, "pie-0"),
    ({"count": {"source": "tests", "runner": "cargo", "done": 500, "total": 480}}, "pie-7")])
def test_the_picture_of_a_running_job(changed, picture):
    assert pictures.running({**CHECK, **changed}, NOW) == picture


@pytest.mark.parametrize(("outcome", "picture"), [
    ("passed", "circle-check"), ("failed", "circle-x"), ("timed_out", "circle-x"),
    ("stopped", "circle-x"), ("cancelled", "circle-slash"), (None, "circle-slash")])
def test_the_picture_of_a_result(outcome, picture):
    assert pictures.result({"outcome": outcome}) == picture


def test_a_project_is_named_only_where_two_jobs_would_read_the_same():
    api = running("j-5", "example-api", "check", 1, None)
    assert shown(facts(running=[CHECK, TEST, api]))[:3] == [
        "check on main, example-app, about 5m left", "test on fix-login, 44%, about 2m left",
        "check on main, example-api, 1m so far"]
    again = running("j-6", "example-app", "check", 1, None)
    assert shown(facts(running=[CHECK, again]))[:2] == [
        "check on main, started 13:58, about 5m left", "check on main, started 14:01, 1m so far"]


def test_no_two_cancel_rows_read_the_same():
    def told(*jobs):
        found = under(rows(facts(running=list(jobs))), "Cancel a job")
        assert len(set(found)) == len(jobs) == len({text[:96] for text in found})  # a Mac's width
        return found
    twin = {**CHECK, "job_id": "job-01MAP5RRY6"}
    assert told(CHECK, {**twin, "node": "mac-1"}) == [
        "Cancel check on main, on build-1", "Cancel check on main, on mac-1"]
    assert told({**CHECK, "job_id": "job-01MAP5TPHX"}, twin) == [
        "Cancel check on main, P5TPHX", "Cancel check on main, P5RRY6"]
    long = {"job": "j" * 40, "branch": "b" * 40, "project": "p" * 40}
    told({**CHECK, **long}, {**twin, **long}, {**CHECK, "job_id": "j-99", **long, "project": "p" * 39 + "q"})


def test_a_cancel_row_says_what_it_becomes_when_its_job_ends():
    cancels = next(r for r in rows(BUSY) if r["text"] == "Cancel a job")["rows"]
    assert [r["gone"] for r in cancels] == ["check on main ended", "test on fix-login ended"]


def test_the_tooltip_says_when_old_counts_are_from():
    assert words.title(said_of(BUSY), NOW) == "2 running, 3 waiting"
    once = said_of(BUSY, Tries(NOW + 30, missed=1))
    assert words.title(once, NOW + 30) == "2 running, 3 waiting, as it was at 14:02"
    assert words.title(said_of(BUSY, LOST), NOW) == "No connection to build-1 since 14:02"

def test_this_machines_jobs_are_first():
    theirs = {**TEST, "mine": False}
    assert shown(facts(running=[theirs, CHECK]))[0].startswith("check on main")


def test_missed_once_keeps_the_state_and_stops_the_counting():
    once = Tries(NOW + 30, missed=1)
    assert said_of(BUSY, once)["state"] == "running" and said_of(BUSY, once)["old"]
    assert shown(BUSY, once, NOW + 10 * MIN)[:2] == [
        "As it was at 14:02, 10m ago; trying again", "check on main, about 5m left"]


def test_after_a_sleep_the_facts_are_old_at_once():
    said = said_of(BUSY, Tries(NOW, suspect=True))
    assert said["old"] and said["state"] == "running"


@pytest.mark.parametrize("missed, state", [(0, "needs_you"), (2, "needs_you"),
                                           (3, "unreachable")])
def test_unreachable_wins_over_a_waiting_failure_after_three(missed, state):
    assert status.build(BUSY, set(), Tries(NOW, missed=missed), "build-1")["state"] == state


def test_no_facts_at_all_is_unreachable_with_nothing_known():
    said = status.build(None, set(), Tries(NOW, missed=1), "build-1")
    assert said["state"] == "unreachable" and said["at"] is None and said["old"]
    assert said["counts"] == {"running": None, "waiting": None, "needs_you": None}
    assert lines(menu.rows_of(said, Tries(NOW, missed=1), NOW)) == [
        "No connection to build-1", SEP, "Try again", "More >"]


def test_the_schema_has_every_key_the_note_names():
    said = said_of(BUSY)
    assert {"schema", "mulebox", "node_version", "state", "at", "tried_at", "old", "route",
            "counts", "needs_you", "running", "waiting", "next_start_s", "mine", "nodes", "dashboard",
            "lacks", "off", "look"} <= set(said)
    assert said["schema"] == 1 and set(said["route"]) >= {"via", "away_until", "scope"}
    assert set(said["running"][0]) == {"job_id", "project", "job", "branch", "node", "started_at",
                                       "usual_s", "mine", "count", "may_cancel"}
    assert {"job_id", "project", "job", "outcome", "finished_at", "seen"} <= set(said["mine"][0])
    assert set(said["nodes"][0]) == {"name", "id", "online", "slots", "busy", "paused", "off"}
    need = status.build(NEEDS, set(), FRESH, "build-1")["needs_you"]
    assert [n["kind"] for n in need] == ["failed", "ask", "paused"]
    assert need[0]["job_id"] == "j-9" and need[2]["node"] == "mac-1"


def test_lists_are_capped_and_the_rest_opens_the_dashboard():
    many = [running(f"j-{n}", "example-app", f"job{n}", 1, None) for n in range(6)]
    needs = [{**PAUSE, "node": f"mac-{n}", "id": f"mac-{n}"} for n in range(5)]
    found = rows(facts(running=many, needs=needs))
    more = [r for r in found if r["text"].startswith("and ")]
    assert [r["text"] for r in more] == ["and 2 more", "and 2 more"]
    assert all(r["run"] == OPEN for r in more)
    assert under(found, "Cancel a job")[-1] == "and 2 more"


def test_a_node_that_is_offline_is_named_only_while_something_waits():
    gone = [node("build-1", 2, 0), node("mac-1", 1, 0, online=False)]
    assert "mac-1 is offline" in shown(facts(nodes=gone))
    assert "mac-1 is offline" not in shown(facts(nodes=gone, waiting=0))


def runs_of(todo):
    return [run for r in todo for run in ([r["run"]] if r["run"] else []) + runs_of(r["rows"])]


def test_every_click_is_a_command_that_exists():
    paused = {**PAUSE, "what": "project", "node": None, "project": "example-app",
              "id": "example-app"}
    runs = [run for found in (BUSY, IDLE, NEEDS, facts(needs=[paused]))
            for run in runs_of(rows(found, seen=set()))]
    assert ["dashboard", "open", "--job", "j-7"] in runs and ["cancel", "j-7", "--bar"] in runs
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


def opening(found, tries=FRESH, streamed=True):
    return menu.opening_run(said_of(found, tries), streamed=streamed)


def test_opening_the_menu_asks_a_node_that_does_not_stream():
    assert opening(BUSY) is None and opening(NEEDS) is None  # it marks no failure seen, as it shows none
    run = opening(BUSY, streamed=False)
    assert run == ["status", "--bar"] and build_parser().parse_args(run).bar
    assert opening(BUSY, LOST, streamed=False) is None  # "Try again" is there


def test_the_answer_to_a_cancel_is_the_first_row():
    assert shown(BUSY, answer="Cancelled lint on main")[:2] == ["Cancelled lint on main", SEP]
    assert shown(BUSY, LOST, answer="Did not cancel lint on main: no answer")[1] == SEP


def test_a_failure_older_than_the_last_results_is_still_said():
    old = finished("j-old", "example-app", "check", "failed", 3 * MIN, 1)
    passed = [finished(f"p-{n}", "example-api", "test", "passed", n) for n in range(20)]
    said = said_of(facts(finished=passed), FRESH, set(), [old])
    assert said["state"] == "needs_you" and said["needs_you"][0]["job_id"] == "j-old"


def test_a_long_name_is_cut_for_the_eye_and_whole_in_the_command():
    long = "build-" + "x" * 60
    rest = {"workers": [{"worker": long, "online": True, "slots": 1},
                        {"worker": long + "2", "online": True, "slots": 1, "draining": True}],
            "projects_paused": [{"project": "app-" + "y" * 60}]}
    found = facts_of({"jobs": [{"job_id": "j-" + "z" * 60, "state": "running", "kind": "job"}]},
                     rest, target="build-1", via="lan", at=NOW, lacks=[])
    runs, texts = runs_of(rows(found)), json.dumps([r["text"] for r in rows(found)])
    assert ["machine", "resume", long + "2"] in runs
    assert ["project", "resume", "app-" + "y" * 60] in runs
    assert ["dashboard", "open", "--job", "j-" + "z" * 60] in runs
    assert any(run and run[:3] == ["machine", "drain", long] for run in runs)
    assert long not in texts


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
    assert busy.startswith("mulebox: 2 running, 3 waiting\n\nrunning  check on main      about 5m left")
    assert "build-1  2 of 2 slots busy" in busy and "at home, over SSH    updated 14:02" in busy
    needs = way(NEEDS, seen=set())["tooltip"]
    assert needs.endswith("click: open the latest failure")
    lost = way(BUSY, LOST, NOW + 9 * MIN)["tooltip"]
    assert "last tried 14:11, next in 30s\n\nas it was at 14:02, 9m ago\n2 were running" in lost
    assert "passed  lint on main" in lost


def test_only_waybar_is_escaped():
    odd = [finished("j-1", "a<b>", "x&y", "passed", MIN), *MINE[1:]]
    assert "x&amp;y on main" in way(facts(finished=odd))["tooltip"]
    quiet = facts(finished=odd, running=[], waiting=0)
    assert "x&y on main passed, 1m ago" in under(rows(quiet), "History")


UPGRADE = {**CHECK, "job_id": "j-20", "project": "mulebox", "job": "upgrade", "branch": "1.194.0",
           "started_at": NOW - 40, "usual_s": 80, "upgrade": True, "may_cancel": False}


def test_an_upgrade_says_so_in_words_and_fills_the_icon():
    said = said_of(facts(running=[UPGRADE], waiting=2), FRESH, SEEN)
    assert words.title(said, NOW) == "Upgrading build-1 to 1.194.0, 2 waiting"
    assert pictures.upgrade(said, NOW) == 4 and pictures.upgrade(said, NOW + 600) == 7
    assert pictures.upgrade({**said, "old": True}, NOW + 600) == 4  # not known since
    assert shown(facts(running=[UPGRADE]))[0] == "upgrade of build-1 to 1.194.0, under a minute left"


@pytest.mark.parametrize(("found", "tries", "seen"), [
    (BUSY, FRESH, SEEN), (IDLE, FRESH, SEEN), (facts(running=[UPGRADE]), LOST, SEEN),
    (facts(running=[UPGRADE]), FRESH, set())])  # a failure not seen matters more
def test_the_icon_fills_for_nothing_else(found, tries, seen):
    assert pictures.upgrade(said_of(found, tries, seen), NOW) is None


def test_an_upgrade_with_no_usual_time_has_only_its_arrow():
    said = said_of(facts(running=[{**UPGRADE, "usual_s": None}]), FRESH, SEEN)
    assert pictures.upgrade(said, NOW) == 0


def test_a_waiting_job_says_how_its_download_goes():
    from mulebox.client.bar import words

    said = {"at": NOW, "next_start_s": None, "counts": {"waiting": 3}, "waiting": [
        {"start_s": None, "ahead": {"state": "downloading", "percent": 45}},
        {"start_s": None, "ahead": {"state": "waiting", "percent": None}},
        {"start_s": 300.0, "ahead": {"state": "ready", "percent": None}}]}
    texts = [words.queued_text(job, said, NOW) for job in said["waiting"]]
    assert texts == ["downloading, 45%", "waits to download", "ready, starts in about 5m"]
    assert words.waiting_text(said, NOW) == "3 waiting, 1 downloading"
    assert words.waiting_parts(said, NOW)["detail"] == "1 downloading"


def test_the_relays_switch_has_a_row_of_its_own_also_with_the_node_out_of_reach():
    relay = {"text": "Relay", "run": ["dashboard", "open", "--relay"], "enabled": True, "icon": "route"}
    for found, tries in ((BUSY, FRESH), (None, Tries(NOW, missed=3))):
        row = next(r for r in menu.rows_of(status.for_icon(said_of(found, tries)), tries, NOW, relay=True)
                   if r["text"] == "Relay")
        assert {key: row[key] for key in relay} == relay
    assert "Relay" not in shown(BUSY)
    here = Tries(NOW, here="coordinator")
    assert "Relay" not in shown(BUSY, here, relay=True), "the node switches no relay"
