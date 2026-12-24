"""The start estimate (M16.13): the line played forward slot by slot."""

from mulebox.coordinator.start_estimate import Guess, Node, Slot, choices, likely_cancelled, play

NOW = 1000.0


def node(name="build-1", free=(), busy=(), offers=("linux",), dev=False):
    """A node with slots free at `free` (seconds from now) and slots of unknown end `busy`."""
    slots = [Slot(NOW + at) for at in free] + [Slot(None, job) for job in busy]
    return Node(name, frozenset(offers), slots, dev)


def row(job_id, kind="job", needs=("linux",), **extra):
    return {"job_id": job_id, "kind": kind, "needs": list(needs), "project": "example-app",
            "created_at": NOW, "branch": f"b-{job_id}", **extra}


def starts(guesses):
    return {k: (None if g.start is None else g.start - NOW,
                None if g.end is None else g.end - NOW) for k, g in guesses.items()}


def test_rows_take_the_first_slot_to_come_free_in_line_order():
    nodes = [node(free=(300, 600))]
    rows = [row("a"), row("b"), row("c")]
    got = starts(play(nodes, rows, {"a": 120, "b": 60, "c": 30}, NOW))
    assert got == {"a": (300, 420), "b": (420, 480), "c": (480, 510)}


def test_a_row_with_no_history_hides_the_start_of_those_after_it():
    nodes = [node(free=(0,))]
    guesses = play(nodes, [row("a"), row("b")], {"a": None, "b": 60}, NOW)
    assert starts(guesses) == {"a": (0, None), "b": (None, None)}
    assert guesses["b"].unknown_ahead == ["a"]


def test_a_running_job_of_unknown_length_is_named():
    guesses = play([node(busy=("run-1",))], [row("a")], {"a": 60}, NOW)
    assert guesses["a"].start is None and guesses["a"].unknown_ahead == ["run-1"]


def test_a_known_slot_is_taken_before_an_unknown_one():
    nodes = [node(free=(900,), busy=("run-1",))]
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW)) == {"a": (900, 960)}


def test_a_run_and_a_job_sent_on_a_node_wait_for_that_node_only():
    nodes = [node("build-1", free=(600,)), node("build-2", free=(0,))]
    rows = [row("run", kind="runner", pinned_worker="build-1"), row("on", pinned_worker="build-1"),
            row("any")]
    got = starts(play(nodes, rows, {"run": 60, "on": 60, "any": 60}, NOW))
    assert got == {"run": (600, 660), "on": (660, 720), "any": (0, 60)}


def test_needs_and_dev_nodes_decide_where_a_job_may_go():
    nodes = [node("mac", free=(0,), offers=("macos",)), node("dev", free=(0,), dev=True),
             node("pc", free=(300,))]
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW)) == {"a": (300, 360)}
    assert play(nodes, [row("x", needs=("windows",))], {"x": 1}, NOW)["x"].why_none


def test_a_paused_job_gets_no_estimate_and_takes_no_slot():
    rows = [row("p", paused=1), row("a")]
    guesses = play([node(free=(0,))], rows, {"p": 600, "a": 60}, NOW)
    assert guesses["p"].why_none == "paused" and starts(guesses)["a"] == (0, 60)


def test_an_upgrade_waits_for_the_whole_node_and_holds_it():
    nodes = [node(free=(100, 400))]
    rows = [row("up", kind="upgrade", pinned_worker="build-1"), row("a")]
    assert starts(play(nodes, rows, {"up": 120, "a": 60}, NOW)) == {"up": (400, 520),
                                                                     "a": (520, 580)}


def test_a_boosted_row_keeps_the_node_to_itself():
    nodes = [node(free=(0, 0))]
    rows = [row("b", boost=1), row("a")]
    assert starts(play(nodes, rows, {"b": 300, "a": 60}, NOW)) == {"b": (0, 300), "a": (300, 360)}


def test_choices_say_what_a_boost_or_another_node_would_give():
    nodes = [node("build-1", free=(600,)), node("build-2", free=(0,))]
    rows = [row("first", pinned_worker="build-1"), row("me", pinned_worker="build-1")]
    lengths = {"first": 1200, "me": 60}
    guess = play(nodes, rows, lengths, NOW)["me"]
    assert guess.start - NOW == 1800
    got = choices(nodes, rows[1], guess, NOW)
    assert got == [{"kind": "boost", "start_s": 600},
                   {"kind": "elsewhere", "node": "build-2", "start_s": 0}]


def test_a_github_run_is_offered_github_and_warned_past_its_limit():
    run = row("run", kind="runner", pinned_worker="build-1", github_timeout_min=20)
    guess = Guess(start=NOW + 1000, end=NOW + 1300)
    assert likely_cancelled(run, guess)
    assert not likely_cancelled(run, Guess(start=NOW, end=NOW + 60))
    assert not likely_cancelled({**run, "github_timeout_min": None}, guess)
    assert {"kind": "github"} in choices([node()], run, guess, NOW)


def test_the_body_counts_from_now_and_names_at_most_three():
    guess = Guess(start=None, unknown_ahead=["a", "b", "c", "d"])
    assert guess.body(NOW) == {"unknown_ahead": ["a", "b", "c"]}
    assert Guess(start=NOW - 5, end=NOW + 59.6).body(NOW) == {"start_s": 0, "end_s": 60}


def test_a_paused_project_s_github_run_takes_no_slot():
    nodes = [node(free=(0,))]
    rows = [row("run", kind="runner", pinned_worker="build-1"), row("a")]
    guesses = play(nodes, rows, {"run": 600, "a": 60}, NOW, paused={"example-app"})
    assert guesses["run"].why_none == "paused" and guesses["a"].why_none == "paused"
    other = [row("run", kind="runner", pinned_worker="build-1"), row("a", project="other")]
    got = play(nodes, other, {"run": 600, "a": 60}, NOW, paused={"example-app"})
    assert starts(got)["a"] == (0, 60)


def test_a_job_pinned_to_a_node_that_lacks_what_it_needs_finds_no_node():
    guesses = play([node(free=(0,))], [row("mac", needs=("macos",), pinned_worker="build-1"),
                                      row("a")], {"mac": 60, "a": 60}, NOW)
    assert guesses["mac"].why_none and starts(guesses)["a"] == (0, 60)


def test_a_hold_waiting_in_line_is_left_out():
    guesses = play([node(free=(0,))], [row("h", kind="hold", pinned_worker="build-1"), row("a")],
                   {"h": None, "a": 60}, NOW)
    assert "h" not in guesses and starts(guesses)["a"] == (0, 60)


def test_boosted_start_is_quick_on_a_long_line():
    import time
    nodes = [node(free=(1000,))]
    rows = [row(str(i)) for i in range(2000)]
    lengths = {r["job_id"]: 60 for r in rows}
    guesses = play(nodes, rows, lengths, NOW)
    started = time.perf_counter()
    for r in rows:
        choices(nodes, r, guesses[r["job_id"]], NOW)
    assert time.perf_counter() - started < 0.5


def nodes_with(monkeypatch, active, placed=()):
    """read_nodes on one online node of 4 slots running `active`."""
    from mulebox.coordinator import start_estimate as se
    monkeypatch.setattr(se.st, "select_jobs", lambda *a: active)
    monkeypatch.setattr(se.beside, "placed", lambda conn: set(placed))
    monkeypatch.setattr(se.usual, "lengths", lambda conn, rows: {
        r["job_id"]: 600 for r in rows if r["kind"] in ("job", "upgrade")})
    monkeypatch.setattr(se.workers, "listing", lambda conn: [
        {"worker": "build-1", "slots": 4}])
    monkeypatch.setattr(se.workers, "is_online", lambda row, now: True)
    monkeypatch.setattr(se.workers, "is_dev", lambda row: False)
    monkeypatch.setattr(se.health, "resting", lambda row: False)
    monkeypatch.setattr(se.health, "offers", lambda row: {"linux"})
    monkeypatch.setattr(se.far_nodes, "allowed", lambda conn: {})
    monkeypatch.setattr(se.placement, "orders", lambda *a: {})
    return se.read_nodes(None, NOW, 4)


def running(job_id, kind="job", **extra):
    return {"job_id": job_id, "kind": kind, "worker": "build-1",
            **{"started_at": NOW, **extra}}


def test_a_hold_of_the_whole_node_leaves_no_slot(monkeypatch):
    nodes = nodes_with(monkeypatch, [running("h", kind="hold", hold_slots=0)])
    guesses = play(nodes, [row("a")], {"a": 60}, NOW)
    assert guesses["a"].start is None and guesses["a"].unknown_ahead == ["h"]


def test_a_hold_of_two_slots_leaves_two(monkeypatch):
    nodes = nodes_with(monkeypatch, [running("h", kind="hold", hold_slots=2)])
    got = starts(play(nodes, [row("a"), row("b"), row("c")], {"a": 60, "b": 60, "c": 60}, NOW))
    assert got["a"] == (0, 60) and got["b"] == (0, 60) and got["c"] == (60, 120)


def test_an_upgrade_installing_takes_the_whole_node(monkeypatch):
    nodes = nodes_with(monkeypatch, [running("up", kind="upgrade")])
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW))["a"] == (600, 660)


def test_a_boosted_job_in_the_quick_place_still_keeps_the_node(monkeypatch):
    nodes = nodes_with(monkeypatch, [running("q", boost=1)], placed={"q"})
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW))["a"] == (600, 660)


def test_a_failing_estimate_leaves_the_reply_without_it(monkeypatch):
    from mulebox.coordinator import start_estimate as se

    def broken(*args, **kwargs):
        raise KeyError("job-1")
    monkeypatch.setattr(se, "estimates", broken)
    monkeypatch.setattr(se.holds, "held", lambda conn, now: set())
    monkeypatch.setattr(se.project_pause, "paused", lambda conn, now: [])
    order = type("Line", (), {"rows": [row("a")]})()
    assert se.for_line(None, order, NOW, 4) == {}


def sized(free=(), sizes=(), cores=8.0, memory=16e9, slots=2):
    """A node of known size (8 cores, 2 slots: a slot's share is 4 cores) with slots free at
    `free`, each held by a job of the size in `sizes` until then."""
    from mulebox.common.job_size import Budget
    held = [Slot(NOW + at, size=size) for at, size in zip(free, sizes or [None] * len(free))]
    return Node("build-1", frozenset(("linux",)), held, budget=Budget(cores, memory, slots))


def test_a_free_slot_with_too_few_cores_left_waits_for_the_big_job():
    """Seen 2026-12-12: a 5-core job left 3 cores, an unsized job needs a slot's share of 4."""
    nodes = [sized(free=(600, 0), sizes=({"cores": 5.0}, None))]
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW)) == {"a": (600, 660)}


def test_a_small_job_starts_beside_a_big_one_when_it_fits():
    nodes = [sized(free=(600, 0), sizes=({"cores": 5.0}, None))]
    rows = [row("a", size={"cores": 2.0})]
    assert starts(play(nodes, rows, {"a": 60}, NOW)) == {"a": (0, 60)}


def test_a_row_behind_one_kept_waiting_for_room_does_not_start_first():
    """The node keeps its room for the first job that does not fit (sizes.py): no backfill."""
    nodes = [sized(free=(600, 0), sizes=({"cores": 5.0}, None))]
    rows = [row("big", size={"cores": 6.0}), row("small", size={"cores": 1.0})]
    got = starts(play(nodes, rows, {"big": 120, "small": 30}, NOW))
    assert got == {"big": (600, 720), "small": (600, 630)}


def test_a_placed_row_holds_its_size():
    nodes = [sized(free=(0, 0))]
    rows = [row("big", size={"cores": 7.0}), row("next")]
    got = starts(play(nodes, rows, {"big": 300, "next": 60}, NOW))
    assert got == {"big": (0, 300), "next": (300, 360)}


def test_a_node_of_unknown_size_plays_slots_only():
    nodes = [node(free=(600, 0))]
    nodes[0].slots[0].size = {"cores": 5.0}
    assert starts(play(nodes, [row("a")], {"a": 60}, NOW)) == {"a": (0, 60)}


def test_a_row_of_unknown_start_keeps_the_room_behind_it():
    """Sol's review: the node keeps its room for the 4-core job, so the small one waits too."""
    from mulebox.common.job_size import Budget
    held = [Slot(None, "run-1", size={"cores": 5.0}), Slot(NOW), Slot(NOW)]
    nodes = [Node("build-1", frozenset(("linux",)), held, budget=Budget(8.0, 16e9, 3))]
    rows = [row("four", size={"cores": 4.0}), row("small", size={"cores": 0.1})]
    guesses = play(nodes, rows, {"four": 60, "small": 30}, NOW)
    assert guesses["four"].start is None and guesses["four"].unknown_ahead == ["run-1"]
    assert guesses["small"].start is None and guesses["small"].unknown_ahead == ["four"]


def test_a_row_never_placed_on_a_node_it_cannot_fit_on():
    """Sol's review: a 6-core row on an idle 4-core node and a busy 8-core one."""
    from mulebox.common.job_size import Budget
    small = Node("small", frozenset(("linux",)), [Slot(NOW)], budget=Budget(4.0, 16e9, 1))
    big = Node("big", frozenset(("linux",)), [Slot(None, "run-1")], budget=Budget(8.0, 16e9, 1))
    rows = [row("six", size={"cores": 6.0}), row("after", size={"cores": 1.0})]
    guesses = play([small, big], rows, {"six": 60, "after": 30}, NOW)
    assert guesses["six"].start is None and guesses["six"].unknown_ahead == ["run-1"]
    assert starts(guesses)["after"] == (0, 30)


def test_a_job_is_played_at_home_unless_home_is_late_or_cannot_run_it():
    far = node("office-1", free=(0,))
    far.projects = frozenset({"example-app"})
    rows = [{**row("a"), "project": "example-app"}, {**row("b"), "project": "other-app"}]
    guesses = play([node("build-1", free=(300,)), far], rows, {"a": 60, "b": 60}, NOW)
    assert starts(guesses) == {"a": (300, 360), "b": (360, 420)}
    guesses = play([node("build-1", free=(900,)), far], rows, {"a": 60, "b": 60}, NOW)
    assert starts(guesses) == {"a": (0, 60), "b": (900, 960)} and guesses["a"].node == "office-1"
    guesses = play([far], rows, {"a": 60, "b": 60}, NOW)
    assert starts(guesses)["a"] == (0, 60) and guesses["b"].why_none


def test_a_home_node_out_for_long_is_not_waited_for():
    home, far = node("build-1"), node("office-1", free=(0,))
    home.slots, far.projects = [Slot(None)], frozenset({"example-app"})
    rows = [{**row("a"), "project": "example-app"}]
    assert starts(play([home, far], rows, {"a": 60}, NOW)) == {"a": (300, 360)}  # home's 5 minutes
    home.out = True
    assert starts(play([home, far], rows, {"a": 60}, NOW)) == {"a": (0, 60)}
