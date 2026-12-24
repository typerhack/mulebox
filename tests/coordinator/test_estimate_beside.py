"""Light places beside upgrades and boosts, cores an overdue job still holds, and many sizes, in the
start estimate played by time (estimate_time.py, M16.13)."""

import time

import pytest

from mulebox.coordinator.estimate_choices import choices
from mulebox.coordinator.estimate_parts import Guess, Light
from mulebox.coordinator.start_estimate import by_time

from .test_estimate_folder import agent
from .test_start_estimate import NOW, node, nodes_with, row, running, sized, starts

UP = row("up", kind="upgrade", pinned_worker="build-1")


def light(free=0, by=None, rows=("scan",)):
    return Light({"build-1": (None if free is None else NOW + free, by)},
                 {job: ["build-1"] for job in rows})


def played(nodes, rows, lengths, place):
    return by_time(nodes, rows, lengths, NOW, light=place)


def test_an_upgrade_waits_for_the_job_in_the_light_place():
    got = played([node(free=(0, 0))], [UP], {"up": 100}, light(300, "run-1"))
    assert starts(got) == {"up": (300, 400)}
    got = played([node(free=(0, 0))], [UP], {"up": 100}, light(None, "run-1"))
    assert got["up"].start is None and got["up"].unknown_ahead == ["run-1"]
    got = played([node(free=(0, 0))], [UP], {"up": 100}, light(0, "run-1"))
    assert starts(got) == {"up": (0, 100)} and got["up"].late == "run-1"


def test_a_light_job_does_not_start_during_an_upgrade():
    got = played([node(free=(0, 0))], [UP, agent("scan")], {"up": 100, "scan": 60}, light())
    assert starts(got) == {"up": (0, 100), "scan": (100, 160)}


@pytest.mark.parametrize("kind", ["upgrade", "job"])
def test_a_light_job_waits_for_an_upgrade_or_boost_running_now(monkeypatch, kind):
    nodes = nodes_with(monkeypatch, [running("big", kind=kind, boost=int(kind == "job"),
                                             started_at=NOW - 500)])
    assert starts(played(nodes, [agent("scan")], {"scan": 60}, light())) == {"scan": (100, 160)}


def test_a_light_job_does_not_start_beside_a_boosted_one():
    rows = [agent("fast", "b", boost=1), agent("scan")]
    got = played([node(free=(0, 0))], rows, {"fast": 100, "scan": 60}, light())
    assert starts(got) == {"fast": (0, 100), "scan": (100, 160)}
    rows = [agent("scan", boost=1), agent("next", "b")]  # boosted in the light place itself
    got = played([node(free=(0, 0))], rows, {"scan": 100, "next": 60}, light())
    assert starts(got) == {"scan": (0, 100), "next": (100, 160)}


def test_a_light_job_behind_an_overdue_one_takes_a_free_slot_or_says_late():
    got = played([node(free=(0,))], [agent("scan")], {"scan": 60}, light(0, "run-1"))
    assert starts(got) == {"scan": (0, 60)} and got["scan"].late is None
    got = played([node(free=(900,))], [agent("scan")], {"scan": 60}, light(0, "run-1"))
    assert starts(got) == {"scan": (0, 60)} and got["scan"].late == "run-1"


def test_an_overdue_job_still_holds_its_cores():
    """All 8 cores are an overdue job's: the empty slot beside it is no start yet."""
    one = sized(free=(0, 0), sizes=({"cores": 8.0}, None))
    one.slots[0].late = "run-1"
    rows = [agent("a"), agent("b", "b")]
    got = by_time([one], rows, {"a": 60, "b": 60}, NOW)
    assert [(got[j].start - NOW, got[j].late) for j in "ab"] == [(0, "run-1"), (0, "run-1")]
    one.slots[0].size = {"cores": 2.0}  # room beside it: the empty slot is a start now
    assert by_time([one], rows[:1], {"a": 60}, NOW)["a"].late is None


def test_an_overdue_job_s_cores_give_no_choice_a_figure():
    one = sized(free=(0, 0), sizes=({"cores": 8.0}, None))
    one.slots[0].late = "run-1"
    guess, job = Guess(start=NOW + 900), agent("me", pinned_worker="build-1")
    assert choices([one], job, guess, NOW) == [{"kind": "boost"}]
    away = agent("me", pinned_worker="build-9")
    assert choices([one], away, guess, NOW) == []


@pytest.mark.parametrize("count", [2000])
def test_a_long_line_of_different_sizes_is_quick(count):
    rows = [agent(str(n), f"b{n}", size={"cores": 1 + n / count}) for n in range(count)]
    began = time.perf_counter()
    got = by_time([sized(free=(0, 0))], rows, {r["job_id"]: 60 for r in rows}, NOW)
    assert time.perf_counter() - began < 1
    assert got[str(count - 1)].start is not None
