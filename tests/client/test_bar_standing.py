"""What a bar says of a node that takes no job: paused, turning off, off, and coming back
(client/bar/standing.py), from the coordinator's own reply to the words and the icon."""

import json

import pytest

from mulebox.cli import build_parser
from mulebox.client.bar import menu, status, waybar, words
from mulebox.client.bar.ask import Asker, facts_of
from mulebox.client.bar.status import Tries
from mulebox.common import off_mark

from .bar_cases import ASK, BUSY, FRESH, IDLE, LOST, MIN, NEEDS, NOW, PAUSE, facts, finished, node
from .test_bar_follow import World, ask, home, no_watch  # noqa: F401 - the fixture is used by name

AGENT = {"agent": "Claude Code", "session": "1a2b3c4d5e", "machine": "alice-mac.local", "from": "example-app"}
SINCE = NOW - 20 * MIN  # 13:42
NOTE = {"by": {"person": "alice", "machine": "alice-mac"}, "why": "moving house", "at": SINCE}
MARK = {"state": "off", "since": SINCE, "by": NOTE["by"], "why": "moving house", "node": "build-1"}
GONE = Tries(NOW + MIN, missed=3, error="remote.entry_down", lost=True, why=words.why_lost("remote.entry_down", False))
SEP = "---"


def worker(name="build-1", **more):
    return {"worker": name, "online": True, "slots": 2, "busy": 0, "draining": False, **more}


def told(*workers, off=None, running=(), via="lan", target="build-1", waiting=0):
    """Facts from a node's reply, as the coordinator words it (coordinator/bar.py)."""
    jobs = [{"job_id": f"j-{n}", "project": "example-app", "job": "check", "branch": f"fix-{n}", "kind": "job",
             "state": "running", "worker": where, "started_at": NOW - MIN} for n, where in enumerate(running)]
    jobs += [{"job_id": f"w-{n}", "project": "example-app", "job": "test", "branch": "main", "kind": "job",
              "state": "queued", "estimate": {"start_s": 60}} for n in range(waiting)]
    return facts_of({"jobs": jobs, "off": off}, {"workers": list(workers)}, target=target, via=via, at=NOW, lacks=[])


def icon(found, tries=FRESH, seen=("j-2",)):
    return status.for_icon(status.build(found, set(seen), tries, "build-1"))


def drawn(found, tries=FRESH, now=NOW):
    return menu.rows_of(icon(found, tries), tries, now)


def top(rows):
    texts = [SEP if r["kind"] == "separator" else r["text"] for r in rows]
    return texts[:texts.index(SEP)]


def by_off(name="build-1", **more):
    note = {**NOTE, "why": "mulebox off: moving house", "off": True}
    return worker(name, draining=True, drain_note=note, off=True, **more)


@pytest.mark.parametrize(("found", "look"), [
    (BUSY, None), (IDLE, None),
    (told(worker(draining=True)), "paused"),
    (told(worker(draining=True), worker("mac-1")), None),  # one of several: the dot
    (told(worker(draining=True), worker("mac-1", online=False)), "paused"),  # the last that could
    (told(worker(online=False)), None),
    (facts(needs=[{**PAUSE, "what": "project", "node": None, "project": "example-app"}]), None),
    (NEEDS, None), (facts(needs=[ASK, PAUSE], nodes=[node("mac-1", 1, 0, paused=True)]), None),  # an ask wins
    (told(by_off(), off={**MARK, "state": "turning-off"}), "paused"),
    (told(by_off(), off={**MARK, "state": "turning-on"}), "paused"),
    (told(by_off(online=False), worker("mac-1"), off=MARK), "off"),  # its queue starts nothing anywhere
    (told(by_off("mac-1", online=False), worker()), None),
    (told(by_off("mac-1", online=False)), "off"), (told(by_off("mac-1")), "paused"),
])
def test_what_the_icon_says(found, look):
    said = icon(found)
    assert said["look"] == look
    assert look is None or said["state"] == "needs_you"  # what an older tray draws, as it did


def test_off_wins_over_an_ask_and_a_failure_that_waits():
    found = facts(needs=told(off=MARK).needs + [ASK], off=told(off=MARK).off, finished=[finished("j-9", "a", "b", "failed", 5)])
    assert icon(found)["look"] == "off"
    assert status.build(found, set(), FRESH, "build-1")["look"] == "off"


def test_a_pause_says_the_node_first_and_who_and_why_on_a_line_of_its_own():
    why = "a disk is being replaced"
    found = told(worker(draining=True, drain_note={"by": AGENT, "why": why, "at": SINCE}))
    rows = drawn(found)
    assert top(rows) == ["build-1 paused 20m ago",
                         f"by Claude Code on alice-mac: {why} (session 1a2b3c4d, from example-app)"]
    assert (rows[0]["name"], rows[0]["said"], rows[0]["enabled"], rows[1]["enabled"]) == (
        "build-1", "paused 20m ago", True, False)
    assert words.title(icon(found), NOW) == "build-1 is paused"
    assert top(drawn(told(worker(draining=True)))) == ["build-1 paused"]


def test_turning_off_says_what_it_waits_for():
    going = {**MARK, "state": "turning-off"}
    how = {n: top(drawn(told(by_off(), worker("mac-1"), off=going, running=["build-1"] * n + ["mac-1"])))
           for n in (0, 1, 2)}
    assert [lines[0] for lines in how.values()] == [
        "build-1 is turning off", "build-1 is turning off, waits for 1 job", "build-1 is turning off, waits for 2 jobs"]
    assert how[2][1] == "by alice on alice-mac: moving house" and len(how[2]) == 2
    away = icon(told(worker(draining=True, off=True), off={"state": "turning-off", "since": SINCE, "node": "build-1"},
                     running=["build-1"], via="relay"))
    assert words.title(away, NOW) == "build-1 is turning off, through the relay"  # others' jobs are not known there
    more = next(r for r in drawn(told(by_off(), off=going)) if r["text"] == "More")["rows"]
    assert not any("build-1" in r["text"] for r in more)  # a pause lifted alone would not bring it back


def test_off_says_since_when_by_whom_why_and_the_way_back():
    found = told(by_off(online=False), off=MARK, waiting=2, target="alice@build-1")
    rows = drawn(found)
    assert top(rows) == ["build-1 is off since 13:42", "by alice on alice-mac: moving house",
                         "Turn it on: mulebox on alice@build-1"]
    assert build_parser().parse_args(["on", "alice@build-1"]).node == "alice@build-1"
    assert "2 waiting" in [r["text"] for r in rows]  # and no word of when they start
    board = next(r for r in rows if r.get("role") == "board")
    assert not board["enabled"] and board["text"] == "Open the dashboard: it is off with build-1"
    assert "Idle" not in json.dumps(drawn(told(by_off(online=False), off=MARK)))

    def every(of):
        return [r for one in of for r in (one, *every(one["rows"]))]
    assert not [r for r in every(rows) if r["run"] and r["run"][:2] == ["dashboard", "open"]]
    assert words.title(icon(found), NOW) == "build-1 is off since 13:42"


def test_away_off_is_told_from_a_lost_connection_by_what_was_heard_before():
    heard = told(worker(draining=True, off=True), off={"state": "turning-off", "since": SINCE, "node": "build-1"}, via="relay")
    said = icon(heard, GONE)
    assert (said["state"], said["look"]) == ("unreachable", "off")  # an older tray strikes it through
    rows = drawn(heard, GONE)
    assert top(rows)[:2] == ["build-1 is off since 13:42", "Turn it on at home: mulebox on build-1"]
    assert not any(r["enabled"] for r in rows[:2])
    for found, tries in ((heard, LOST), (told(worker()), GONE), (told(off={**MARK, "state": "turning-on"}), GONE)):
        assert icon(found, tries)["look"] is None
    assert top(drawn(told(worker()), GONE))[1] == GONE.why and "may be turned off" in GONE.why
    assert "It was off then" in top(drawn(told(off=MARK), LOST))


@pytest.mark.parametrize(("found", "tries", "shown", "classes"), [
    (told(worker(draining=True)), FRESH, "‖", ["needs", "paused"]),
    (told(worker(draining=True), running=["build-1"], waiting=1), FRESH, "‖  ● 1 +1", ["needs", "paused"]),
    (told(off=MARK), FRESH, "○ off", ["needs", "off"]), (told(off=MARK), GONE, "○ off", ["unreachable", "off", "old"]),
    (told(off=MARK), LOST, "× 14:02", ["unreachable", "old"])])
def test_waybar(found, tries, shown, classes):
    said = waybar.of(status.build(found, set(), tries, "build-1"), tries, NOW)
    assert (said["text"], said["class"], said["alt"]) == (shown, classes, classes[0])


def test_waybars_tooltip_has_the_way_back_before_failures_not_seen_yet():
    for tries in (FRESH, GONE):
        said = status.build(told(off=MARK), set(), tries, "build-1")
        failed = {"kind": "failed", "what": "job", "id": "j-9", "node": None, "project": "example-app", "by": None,
                  "why": None, "at": NOW, "name": "check"}
        said["needs_you"] = [dict(failed) for _ in range(3)] + said["needs_you"]
        assert waybar._standing_first(said)[0]["off"] == "off", tries


def test_waybars_tooltip_has_the_way_back():
    for tries in (FRESH, GONE):
        tip = waybar.of(status.build(told(off=MARK), set(), tries, "build-1"), tries, NOW)["tooltip"]
        assert tip.startswith("mulebox: build-1 is off since 13:42") and "mulebox on build-1" in tip
        assert "by alice on alice-mac: moving house" in tip


@pytest.mark.parametrize(("found", "starts"), [
    (told(worker(), waiting=2), True), (told(worker(draining=True), worker("mac-1"), waiting=2), True),
    (told(worker(draining=True), waiting=2), False), (told(by_off("mac-1", online=False), waiting=2), False),
    (told(worker(draining=True), worker("mac-1", online=False), waiting=2), False),
    (told(by_off(), worker("mac-1"), off={**MARK, "state": "turning-off"}, waiting=2), False)])
def test_no_start_time_is_said_while_nothing_can_start(found, starts):
    line = next(r for r in drawn(found) if r["text"].startswith("2 waiting"))
    said = [line["said"], *(r["said"] for r in line["rows"])]
    assert len(said) == 3 and (all(said) if starts else not any(said))
    assert ("starts" in json.dumps(line)) is starts and (icon(found)["next_start_s"] is not None) is starts


def test_a_mark_that_cannot_be_read_and_one_without_a_name_still_say_off():
    said = icon(told(worker(), off={"state": "off", "since": None, "by": None, "why": None}))
    assert said["look"] == "off" and words.title(said, NOW) == "build-1 is off"
    assert said["nodes"][0]["off"] == "off"


def test_a_mark_with_no_name_is_of_the_node_that_off_paused_not_of_the_name_it_is_reached_by():
    unnamed = {k: v for k, v in MARK.items() if k != "node"}
    rows = drawn(told(by_off(online=False), off=unnamed, target="pc"))
    assert top(rows) == ["build-1 is off since 13:42", "by alice on alice-mac: moving house",
                         "Turn it on: mulebox on pc"]
    named = drawn(told(by_off(online=False), off=MARK, target="pc"))
    assert named == rows


def test_facts_kept_by_an_earlier_version_have_no_look():
    old = {**IDLE.kept(), "nodes": [{k: v for k, v in n.items() if k != "off"} for n in IDLE.nodes]}
    old.pop("off")
    assert icon(facts(**{k: v for k, v in old.items()}))["look"] is None
    assert icon(facts(needs=[PAUSE], nodes=[{**node("mac-1", 1, 0, paused=True)}]))["look"] == "paused"


def test_the_coordinators_own_code_says_it_with_its_services_stopped(local, client_config):
    """`mulebox off` at work, done, and undone, each heard with the next answer."""
    ask(local, "claim", worker="build-1", capabilities=[], free_slots=2)
    asker = Asker(client_config)
    assert icon(asker.ask())["look"] is None
    mark = {**{k: MARK[k] for k in ("since", "by", "why", "node")}, "v": 1, "was": {}}
    ask(local, "machine", worker="build-1", action="drain", off=True, by=MARK["by"], why="mulebox off: moving house")
    off_mark.write({**mark, "state": "turning-off"})
    said = icon(asker.ask())
    assert (said["look"], [n["off"] for n in said["needs_you"]]) == ("paused", ["turning-off"])
    off_mark.write({**mark, "state": "off"})
    said = icon(asker.ask())
    assert said["look"] == "off" and [n["why"] for n in said["needs_you"]] == ["moving house"]
    off_mark.remove()
    ask(local, "machine", worker="build-1", action="resume", off=True)
    assert icon(asker.ask())["state"] == "idle"


def test_the_feed_prints_a_change_of_it_at_once(tmp_path):
    off = no_watch(told(by_off(online=False), off=MARK))
    world = World(lambda now: off if now < 25 else no_watch(IDLE), until=61).run(tmp_path, with_menu=True)
    looks = [(at, line["look"], line["state"]) for at, line in world.lines]
    assert looks[0][1:] == ("off", "needs_you") and looks[1][1:] == (None, "idle") and looks[1][0] == 30

