"""One job at a time in a branch's folder, in the start estimate (estimate_time.py, M16.13)."""

from mulebox.coordinator import api, groups
from mulebox.coordinator.estimate_choices import choices
from mulebox.coordinator.estimate_parts import Folder, Guess, Light, Slot
from mulebox.coordinator.start_estimate import by_time, starts_on

from .helpers import claimed, queued, request
from .test_estimate import past_run
from .test_start_estimate import NOW, node, nodes_with, row, running, sized, starts


def agent(job_id, branch="main", **extra):
    return row(job_id, branch=branch, **extra)


def held(free_at, job_id="run-1", branch="main", **extra):
    at = None if free_at is None else NOW + free_at
    return {groups.folder_key(agent(job_id, branch)): Folder(job_id, at, **extra)}


def played(nodes, rows, lengths, folders=None, **extra):
    return by_time(nodes, rows, lengths, NOW, folders=folders, **extra)


# Through the coordinator.

def said(store, staging, job_id, now):
    return api.handle(store, staging, request("status", job_id=job_id), now,
                      cluster_slots=2).body["estimate"]


def on_main(store, staging, now, history=True):
    """A job running on `main` since `now`, of 300 s as a rule, and one behind it; 2 slots."""
    for _ in range(3 if history else 0):
        past_run(store, staging, 300.0)
    first = queued(store, staging, now, branch="main")
    claim = request("claim", worker="wrk-a", capabilities=[], free_slots=2, slots=2)
    assert api.handle(store, staging, claim, now, cluster_slots=2).body["job_id"] == first
    return first, queued(store, staging, now, branch="main")


def test_a_free_slot_is_no_start_while_the_branch_runs_a_job(store, staging):
    first, second = on_main(store, staging, 2000.0)
    body = said(store, staging, second, 2010.0)
    assert body == {"start_s": 290, "end_s": 590, "after": first}
    other = queued(store, staging, 2010.0, branch="other")
    assert said(store, staging, other, 2010.0)["start_s"] == 0


def test_a_job_past_its_usual_length_is_named_and_no_boost_promised(store, staging):
    first, second = on_main(store, staging, 2000.0)
    api.handle(store, staging, request("claim", worker="wrk-a", capabilities=[], free_slots=1,
                                       slots=2), 2400.0, cluster_slots=2)
    assert said(store, staging, second, 2400.0) == {"start_s": 0, "end_s": 300, "after": first}


def test_a_branch_whose_job_has_no_usual_length_gives_no_start(store, staging):
    first, second = on_main(store, staging, 2000.0, history=False)
    assert said(store, staging, second, 2010.0) == {"unknown_ahead": [first]}


def test_a_github_run_waits_for_no_folder(store, staging):
    first = claimed(store, staging, branch="main")["job_id"]
    running = [store.get_job(first)]
    run = {**running[0], "kind": "runner", "job_id": "run"}
    assert groups.held_by({**running[0], "job_id": "x"}, groups.folders(running)) == first
    assert groups.held_by(run, groups.folders(running)) is None
    assert groups.folders([run]) == {}


# The line played.

def test_rows_behind_a_locked_one_use_the_slot_meanwhile():
    rows = [agent("mine"), agent("other", "b"), agent("late", "c")]
    got = starts(played([node(free=(0,))], rows, {"mine": 60, "other": 100, "late": 400},
                        held(300)))
    assert got == {"other": (0, 100), "late": (100, 500), "mine": (500, 560)}


def test_a_locked_row_goes_before_a_later_one_that_starts_after_its_folder_is_free():
    rows = [agent("mine"), agent("other", "b"), agent("late", "c")]
    guesses = played([node(free=(0,))], rows, {"mine": 60, "other": 350, "late": 400}, held(300))
    assert starts(guesses) == {"other": (0, 350), "mine": (350, 410), "late": (410, 810)}
    assert guesses["mine"].after is None  # it waited for the slot last


def test_waiting_jobs_of_one_branch_run_one_after_another():
    rows = [agent("a"), agent("b"), agent("c"), agent("d", "b")]
    guesses = played([node(free=(0, 0))], rows, {"a": 100, "b": 100, "c": 100, "d": 50})
    assert starts(guesses) == {"a": (0, 100), "b": (100, 200), "c": (200, 300), "d": (0, 50)}
    assert (guesses["b"].after, guesses["c"].after) == ("a", "b")


def test_the_folder_is_one_on_every_node_and_a_shard_has_its_own():
    nodes = [node("build-1", free=(300,)), node("build-2", free=(0,))]
    got = played(nodes, [agent("a"), agent("s", folder="2-of-2")], {"a": 60, "s": 60}, held(300))
    assert starts(got) == {"a": (300, 360), "s": (0, 60)}


def test_an_unknown_end_is_passed_on_with_its_job_and_keeps_no_slot():
    rows = [agent("a"), agent("b"), agent("c", "b")]
    guesses = played([node(free=(0,))], rows, {"a": 60, "b": 60, "c": 60},
                     held(None, blocker="run-1"))
    assert guesses["a"].unknown_ahead == guesses["b"].unknown_ahead == ["run-1"]
    assert starts(guesses)["c"] == (0, 60)
    guesses = played([node(free=(0, 0))], [agent("a"), agent("b")], {"a": None, "b": 60})
    assert guesses["b"].start is None and guesses["b"].unknown_ahead == ["a"]


def test_a_locked_big_job_keeps_no_room():
    rows = [agent("big", size={"cores": 6.0}), agent("small", "b", size={"cores": 4.0})]
    got = starts(played([sized(free=(0, 0))], rows, {"big": 60, "small": 100}, held(300)))
    assert got == {"small": (0, 100), "big": (300, 360)}


def test_an_upgrade_waits_for_a_locked_row_ahead_of_it():
    rows = [agent("a"), row("up", kind="upgrade", pinned_worker="build-1"), agent("z", "z")]
    got = starts(played([node(free=(0, 0))], rows, {"a": 60, "up": 100, "z": 10}, held(300)))
    assert got == {"a": (300, 360), "up": (360, 460), "z": (460, 470)}
    guesses = played([node(free=(0, 0))], rows, {"a": 60, "up": 100, "z": 10}, held(None))
    assert guesses["up"].start is None and guesses["up"].unknown_ahead == ["run-1"]
    assert guesses["z"].start is None


def test_a_github_run_passes_a_locked_row():
    rows = [agent("a"), row("run", kind="runner", pinned_worker="build-1", branch="main")]
    got = starts(played([node(free=(0,))], rows, {"a": 60, "run": 100}, held(300)))
    assert got == {"run": (0, 100), "a": (300, 360)}


def test_a_light_row_waits_for_its_folder_too_and_holds_it():
    light = Light({"build-1": (NOW, None)}, {"scan": ["build-1"], "lint": ["build-1"]})
    rows = [agent("scan"), agent("lint", "b"), agent("test")]
    guesses = played([node(free=(900,))], rows, {"scan": 60, "lint": 100, "test": 10}, held(300),
                     light=light)
    assert starts(guesses) == {"lint": (0, 100), "scan": (300, 360), "test": (900, 910)}
    guesses = played([node(free=(0,))], [agent("scan"), agent("test")], {"scan": 60, "test": 10},
                     light=light)
    assert starts(guesses) == {"scan": (0, 60), "test": (60, 70)}
    assert light.free == {"build-1": (NOW, None)}  # the caller's own is left alone


def test_a_boost_or_another_node_promises_nothing_the_folder_forbids():
    nodes = [node("build-1", free=(300,)), node("build-2", free=(0,))]
    job, first = agent("me", pinned_worker="build-1"), agent("first", "b", pinned_worker="build-1")
    lengths = {"first": 2000, "me": 60}

    def offered(folders):
        guess = by_time(nodes, [first, job], lengths, NOW, folders=folders)["me"]
        return choices(nodes, job, guess, NOW, folders)
    assert offered({}) == [{"kind": "boost", "start_s": 300},
                           {"kind": "elsewhere", "node": "build-2", "start_s": 0}]
    assert offered(held(700)) == [{"kind": "boost", "start_s": 700}]
    assert offered(held(None)) == [] == offered(held(0, late=True))


def test_a_boosted_locked_row_keeps_the_node_only_from_its_start():
    rows = [agent("b", boost=1), agent("a", "x"), agent("c", "y")]
    got = starts(played([node(free=(0, 0))], rows, {"b": 100, "a": 50, "c": 400}, held(300)))
    assert got == {"a": (0, 50), "c": (0, 400), "b": (300, 400)}


def test_many_rows_on_few_branches_stay_quick():
    import time
    rows = [agent(str(n), f"b{n % 20}") for n in range(200)]
    began = time.perf_counter()
    got = played([node(free=(0, 0))], rows, {r["job_id"]: 60 for r in rows}, held(500, branch="b3"))
    assert all(g.start is not None for g in got.values())
    assert time.perf_counter() - began < 2


def test_a_slot_whose_job_runs_past_its_usual_length_is_not_free_yet(store, staging):
    first, second = on_main(store, staging, 2000.0)
    api.handle(store, staging, request("cancel", job_id=second), 2010.0)
    other = queued(store, staging, 2010.0, branch="other")
    claim = request("claim", worker="wrk-a", capabilities=[], free_slots=1, slots=2)
    api.handle(store, staging, claim, 2400.0, cluster_slots=2)  # `other` runs: 2 of 2 slots
    third = queued(store, staging, 2400.0, branch="third")
    api.handle(store, staging, request("claim", worker="wrk-a", capabilities=[], free_slots=0,
                                       slots=2), 2400.0, cluster_slots=2)
    assert store.get_job(other)["state"] == "starting"
    assert said(store, staging, third, 2400.0)["start_s"] == 0
    assert said(store, staging, third, 2400.0)["late"] == first


def test_a_slot_really_free_is_taken_before_one_past_its_time():
    one = node(free=(0, 0))
    one.slots[0].late = "run-1"
    guesses = played([one], [agent("a"), agent("b", "b"), agent("c", "c")],
                     {"a": 60, "b": 60, "c": 60})
    assert [guesses[j].late for j in "abc"] == [None, "run-1", None]


def test_a_waiting_job_reserves_no_folder():
    """The queue gives a folder to a running job only: of two of one branch, the first that can
    start does, though the other is ahead in line."""
    nodes = [node("build-1", free=(600,)), node("build-2", free=(0,))]
    rows = [agent("a", pinned_worker="build-1"), agent("b")]
    assert starts(played(nodes, rows, {"a": 60, "b": 60})) == {"a": (600, 660), "b": (0, 60)}
    guesses = played(nodes, rows, {"a": 60, "b": 700})
    assert starts(guesses) == {"a": (700, 760), "b": (0, 700)} and guesses["a"].after == "b"


def test_a_claim_s_own_question_asks_no_folder(store, staging):
    _, second = on_main(store, staging, 2000.0)
    assert said(store, staging, second, 2010.0)["start_s"] == 290
    with store.read() as conn:
        assert starts_on(conn, {"wrk-a"}, 2010.0) == {second: 2010.0}


def test_a_long_line_on_one_branch_is_quick():
    import time
    for free in ((0,), (0, 0)):
        rows = [agent(str(n)) for n in range(4000)] + [agent("z", "z")]
        began = time.process_time()
        got = played([node(free=free)], rows, {r["job_id"]: 60 for r in rows}, held(300))
        assert time.process_time() - began < 1
        assert got["3999"].start == NOW + 300 + 3999 * 60 and got["z"].start == NOW


def test_a_slot_beside_an_overdue_boosted_job_is_not_free(monkeypatch):
    nodes = nodes_with(monkeypatch, [running("q", boost=1, started_at=NOW - 900)], placed={"q"})
    guess = played(nodes, [agent("a")], {"a": 60})["a"]
    assert guess.start == NOW and guess.late == "q"
    nodes = nodes_with(monkeypatch, [running("up", kind="upgrade", started_at=NOW - 900)])
    assert played(nodes, [agent("a")], {"a": 60})["a"].late == "up"


def test_a_boost_beside_an_overdue_job_gives_no_figure():
    one, job = node(free=(0,)), agent("me", pinned_worker="build-1")
    one.slots[0].late = "run-1"
    other = node("build-2", free=(0,))
    other.slots[0].late = "run-2"
    guess = Guess(start=NOW + 900)
    assert choices([one, other], job, guess, NOW) == [{"kind": "boost"}]
    one.slots.append(Slot(NOW))
    assert choices([one, other], job, guess, NOW) == [{"kind": "boost", "start_s": 0}]
