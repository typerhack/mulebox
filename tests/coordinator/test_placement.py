"""The order of nodes per system (coordinator/placement.py): who takes a job, when it leaves home,
and which changes take the owner's code."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, code_check, placement, principal, workers
from mulebox.coordinator.placement import Order, Step, loosens, resolve

from .helpers import queued, request
from .test_node_choice import claim, old_job

FAR = principal.far_worker("office-1", frozenset({"example-app"}), "sha256:aa")
KEY = principal.lan_device("alice-laptop", "sha256:bb")
LINUX = ["linux", "node"]


def row(name, priority="normal", caps=("linux",)):
    return {"worker": name, "capabilities": list(caps), "settings": {"priority": priority}}


def names(order):
    return [s.worker for s in order.steps]


def far_claim(store, staging, now, caller=FAR, free=2, caps=LINUX):
    return api.handle(store, staging, request(
        "claim", worker=caller.name, capabilities=caps, free_slots=free,
        settings={"slots": 2, "priority": "preferred", "dev": False}), now, caller=caller)


def ask(store, staging, now=50.0, caller=KEY, **body):
    return api.handle(store, staging, request("placement", **body), now, caller=caller)


def steps(*given):
    return [{"node": n, "wait_s": w} for n, w in given]


@pytest.fixture
def codes(monkeypatch):
    taken = []
    monkeypatch.setattr(code_check, "confirm", lambda code, what, by, asker="": taken.append(what))
    return taken


def test_with_none_set_it_is_made_from_the_priorities_home_first():
    rows = [row("office-1", "preferred"), row("b"), row("a", "fallback"), row("c", "preferred"),
            row("mac-1", caps=("macos",))]
    order = resolve("linux", rows, {"office-1"}, None)
    assert names(order) == ["c", "b", "a", "office-1"] and not order.chosen
    assert order.step("office-1").wait_s == 300 and order.step("b").wait_s == 30
    assert names(resolve("macos", rows, {"office-1"}, None)) == ["mac-1"]


def test_a_new_node_has_its_place_and_a_gone_one_is_passed_over():
    kept = [("office-1", 300.0, True), ("gone", 5.0, False), ("b", 60.0, False)]
    rows = [row("office-1"), row("office-2"), row("b"), row("new")]
    order = resolve("linux", rows, {"office-1", "office-2"}, kept)
    assert names(order) == ["office-1", "b", "new", "office-2"] and order.chosen


def test_a_job_stays_home_while_home_can_start_it_soon(store, staging):
    claim(store, staging, "home-1", 10.0, slots=1, free=1, caps=LINUX)
    queued(store, staging, now=11.0)
    assert far_claim(store, staging, 12.0).type is MessageType.CLAIM_NONE
    assert claim(store, staging, "home-1", 13.0, slots=1, caps=LINUX).type is MessageType.CLAIM_OK


@pytest.mark.parametrize("length, goes", [(120, False), (1200, True)])
def test_with_home_full_its_estimate_decides(store, staging, length, goes):
    """The running job's usual length says when home is free: in 2 minutes, or in 20."""
    for n in range(3):
        old_job(store, "home-1", "main", now=1.0 + n)
        with store.write() as conn:
            conn.execute("INSERT INTO job_steps (job_id, seq, stage, started_at, finished_at) "
                         "VALUES (?, 1, 'command', 1, ?)", (f"job-old-home-1-{1.0 + n}", 1 + length))
    queued(store, staging, now=5000.0, branch="main")
    assert claim(store, staging, "home-1", 5001.0, slots=1, caps=LINUX).type is MessageType.CLAIM_OK
    queued(store, staging, now=5002.0, branch="other")
    claim(store, staging, "home-1", 5003.0, slots=1, free=0, caps=LINUX)
    reply = far_claim(store, staging, 5004.0)
    assert (reply.type is MessageType.CLAIM_OK) is goes


def test_with_home_full_for_a_time_not_known_it_goes_after_the_wait(store, staging):
    queued(store, staging, now=10.0, branch="main")
    claim(store, staging, "home-1", 11.0, slots=1, caps=LINUX)
    queued(store, staging, now=12.0, branch="other")
    for now in (20.0, 200.0, 311.0):
        claim(store, staging, "home-1", now, slots=1, free=0, caps=LINUX)
        assert far_claim(store, staging, now).type is MessageType.CLAIM_NONE, now
    claim(store, staging, "home-1", 312.0, slots=1, free=0, caps=LINUX)
    assert far_claim(store, staging, 313.0).type is MessageType.CLAIM_OK


@pytest.mark.parametrize("needs, caps", [(["xcode"], ["macos", "xcode"]),
                                         (["docker"], ["linux", "docker"])])
def test_what_no_home_node_can_run_goes_at_once(store, staging, needs, caps):
    claim(store, staging, "home-1", 10.0, slots=1, caps=LINUX)
    far_claim(store, staging, 10.0, caps=caps)
    queued(store, staging, now=11.0, needs=needs)
    assert far_claim(store, staging, 12.0, caps=caps).type is MessageType.CLAIM_OK


def test_a_home_node_that_is_gone_or_drained_keeps_nothing_home(store, staging):
    claim(store, staging, "home-1", 10.0, slots=1, caps=LINUX)
    queued(store, staging, now=1000.0)
    assert far_claim(store, staging, 1001.0).type is MessageType.CLAIM_OK


def test_the_owners_order_puts_a_far_node_first_only_for_its_projects(store, staging, codes):
    claim(store, staging, "home-1", 49.0, slots=2, caps=LINUX)
    far_claim(store, staging, 49.0)
    order = steps(("office-1", 0), ("home-1", 30))
    refused = ask(store, staging, action="set", system="linux", steps=order)
    assert refused.body["error_code"] == "placement.code_needed" and not codes
    done = ask(store, staging, action="set", system="linux", steps=order, code="123456")
    assert done.body["systems"]["linux"]["chosen"] and "office-1" in codes[0]
    queued(store, staging, now=51.0, project="other-app")
    assert claim(store, staging, "home-1", 52.0, caps=LINUX).type is MessageType.CLAIM_OK
    queued(store, staging, now=53.0, project="example-app")
    assert claim(store, staging, "home-1", 54.0, caps=LINUX).type is MessageType.CLAIM_NONE
    assert far_claim(store, staging, 55.0).type is MessageType.CLAIM_OK


def test_home_nodes_are_put_in_order_with_no_code(store, staging, codes):
    for name in ("home-1", "home-2"):
        claim(store, staging, name, 10.0, caps=LINUX)
    done = ask(store, staging, action="set", system="linux",
               steps=steps(("home-2", 0), ("home-1", 60)))
    assert [s["node"] for s in done.body["systems"]["linux"]["steps"]] == ["home-2", "home-1"]
    queued(store, staging, now=11.0)
    assert claim(store, staging, "home-1", 12.0, caps=LINUX).type is MessageType.CLAIM_NONE
    for now, kind in ((71.0, MessageType.CLAIM_NONE), (73.0, MessageType.CLAIM_OK)):
        # home-2 stays free and never asks (an upgrade ahead of it there, say): its 60 s, no more
        with store.write() as conn:
            conn.execute("UPDATE workers SET last_seen = ? WHERE worker = 'home-2'", (now,))
        assert claim(store, staging, "home-1", now, caps=LINUX).type is kind
    back = ask(store, staging, action="reset", system="linux")
    assert not back.body["systems"]["linux"]["chosen"] and not codes
    with store.read() as conn:
        kept = conn.execute("SELECT how, by FROM setting_changes").fetchall()
    assert [tuple(r) for r in kept] == [("placement", "device alice-laptop")] * 2


def made(*given):
    return Order("linux", tuple(Step(n, w, n.startswith("office")) for n, w in given), True)


BASE = made(("home-1", 0), ("home-2", 30), ("office-1", 300))


@pytest.mark.parametrize("new, code", [
    (made(("home-2", 0), ("home-1", 90), ("office-1", 300)), False),
    (made(("home-1", 0), ("home-2", 30), ("office-1", 900)), False),
    (made(("home-1", 0), ("home-2", 30), ("office-1", 60)), True),
    (made(("home-1", 0), ("office-1", 300), ("home-2", 30)), True)])
def test_what_sends_more_away_from_home(new, code):
    assert bool(loosens(BASE, new)) is code


def test_a_home_node_behind_a_far_one_waiting_longer_sends_more_away_too():
    old = made(("office-1", 300), ("home-1", 30))
    assert loosens(old, made(("office-1", 300), ("home-1", 600))) == ["office-1"]
    assert not loosens(old, made(("home-1", 30), ("office-1", 300)))


@pytest.mark.parametrize("body", [
    {"action": "set", "system": "linux", "steps": []},
    {"action": "set", "system": "linux", "steps": steps(("nobody", 1))},
    {"action": "set", "system": "linux", "steps": steps(("home-1", 1), ("home-1", 1))},
    {"action": "set", "system": "linux", "steps": steps(("home-1", placement.MAX_WAIT_S + 1))},
    {"action": "set", "system": "windows", "steps": steps(("home-1", 1))}, {"action": "drop"}])
def test_a_bad_order_changes_nothing(store, staging, body):
    claim(store, staging, "home-1", 10.0, caps=LINUX)
    assert ask(store, staging, **body).type is MessageType.ERROR
    assert not ask(store, staging).body["systems"]["linux"]["chosen"]


def silent(store, now, *names):
    with store.write() as conn:
        for name in names:
            conn.execute("UPDATE workers SET last_seen = ? WHERE worker = ?", (now, name))


def test_a_look_from_another_place_changes_nothing_between_home_nodes(store, staging):
    """home-2 holds the branch; home-1 still leaves the job to it after a far node saw it wait."""
    for n, name in enumerate(("home-1", "home-2")):
        claim(store, staging, name, 9.0, slots=1, free=0, caps=LINUX)
        old_job(store, name, "main", now=5.0 + n)
    mine = queued(store, staging, now=13.0, branch="main")
    assert far_claim(store, staging, 14.0).type is MessageType.CLAIM_NONE
    with store.read() as conn:
        assert conn.execute("SELECT deferred_at FROM jobs WHERE job_id = ?",
                            (mine,)).fetchone()[0] is None
    silent(store, 40.0, "home-2")
    assert claim(store, staging, "home-1", 40.0, slots=1, caps=LINUX).type is MessageType.CLAIM_NONE


def test_the_wait_starts_again_for_a_job_that_was_not_on_offer(store, staging):
    """Paused for minutes, or left between home nodes long ago: home is free, so it stays."""
    claim(store, staging, "home-1", 10.0, slots=1, caps=LINUX)
    mine = queued(store, staging, now=11.0)
    assert far_claim(store, staging, 12.0).type is MessageType.CLAIM_NONE
    with store.write() as conn:
        conn.execute("UPDATE jobs SET deferred_at = 12 WHERE job_id = ?", (mine,))
    silent(store, 400.0, "home-1")
    assert far_claim(store, staging, 400.0).type is MessageType.CLAIM_NONE


@pytest.mark.parametrize("paused", [False, True])
def test_a_short_silence_at_home_sends_nothing_away_but_a_paused_node_is_not_waited_for(
        store, staging, paused):
    claim(store, staging, "home-1", 10.0, slots=1, caps=LINUX)
    queued(store, staging, now=11.0)
    if paused:
        with store.write() as conn:
            conn.execute("UPDATE workers SET draining = 1, last_seen = 60")
    assert (far_claim(store, staging, 60.0).type is MessageType.CLAIM_OK) is paused


def test_a_home_node_that_comes_back_in_another_place_loses_its_place(store, staging, codes):
    claim(store, staging, "home-1", 49.0, caps=LINUX)
    claim(store, staging, "office-1", 49.0, caps=LINUX)
    done = ask(store, staging, action="set", system="linux",
               steps=steps(("office-1", 0), ("home-1", 30)))
    assert done.type is MessageType.PLACEMENT_OK and not codes
    with store.write() as conn:
        workers.forget(conn, "office-1")
    far_claim(store, staging, 60.0)
    found = ask(store, staging, now=61.0).body["systems"]["linux"]["steps"]
    assert [(s["node"], s["wait_s"]) for s in found] == [("home-1", 30.0), ("office-1", 300.0)]


def test_a_wait_not_written_stays_as_it_is(store, staging, codes):
    for name in ("home-1", "home-2"):
        claim(store, staging, name, 49.0, caps=LINUX)
    far_claim(store, staging, 49.0)
    ask(store, staging, action="set", system="linux",
        steps=steps(("home-1", 0), ("home-2", 45), ("office-1", 900)))
    done = ask(store, staging, action="set", system="linux",
               steps=[{"node": n} for n in ("home-2", "home-1", "office-1")])
    assert [s["wait_s"] for s in done.body["systems"]["linux"]["steps"]] == [45, 30, 900]
    assert not codes


def test_an_order_tightened_while_the_code_was_checked_is_not_loosened(store, staging, monkeypatch):
    """The code covered office-1 alone; meanwhile office-2 was put behind home."""
    second = principal.far_worker("office-2", frozenset({"example-app"}), "sha256:cc")
    claim(store, staging, "home-1", 49.0, caps=LINUX)
    far_claim(store, staging, 49.0)
    far_claim(store, staging, 49.0, caller=second)
    first = [("office-2", 300.0, True), ("home-1", 30.0, False), ("office-1", 300.0, True)]

    def put(kept):
        with store.write() as conn:
            placement.save(conn, "linux", kept, "owner", 49.0)
    put(first)
    monkeypatch.setattr(code_check, "confirm", lambda *_, **__: put([first[1], first[0], first[2]]))
    refused = ask(store, staging, action="set", system="linux", code="123456",
                  steps=steps(("office-2", 0), ("office-1", 300), ("home-1", 30)))
    assert refused.body["error_code"] == "placement.changed"
    now = ask(store, staging).body["systems"]["linux"]["steps"]
    assert [s["node"] for s in now] == ["home-1", "office-2", "office-1"]


def test_an_order_kept_before_nodes_had_a_kind_is_read(store, staging):
    claim(store, staging, "home-1", 49.0, caps=LINUX)
    far_claim(store, staging, 49.0)
    with store.write() as conn:
        conn.execute("INSERT INTO placement (system, steps, by, at) VALUES ('linux', ?, 'owner', 1)",
                     ('[["office-1", 30.0], ["home-1", 45.0]]',))
    found = ask(store, staging).body["systems"]["linux"]["steps"]
    assert [(s["node"], s["wait_s"]) for s in found] == [("home-1", 45.0), ("office-1", 300.0)]


def test_a_change_made_from_an_order_that_changed_since_is_refused(store, staging, codes):
    for name in ("home-1", "home-2"):
        claim(store, staging, name, 10.0, caps=LINUX)
    base = [["home-1", 30], ["home-2", 30]]
    swap = steps(("home-2", 0), ("home-1", 60))
    assert ask(store, staging, action="set", system="linux", steps=swap,
               base=base).type is MessageType.PLACEMENT_OK
    for late in ({"action": "set", "steps": steps(("home-1", 0), ("home-2", 5))},
                 {"action": "reset"}):
        refused = ask(store, staging, system="linux", base=base, **late)
        assert refused.body["error_code"] == "placement.changed"
    was = {"level": "allow", "never": []}
    assert ask(store, staging, action="agents", level="ask", base=was
               ).type is MessageType.PLACEMENT_OK
    late = ask(store, staging, action="agents", level="never", base=was)
    assert late.body["error_code"] == "placement.changed"
