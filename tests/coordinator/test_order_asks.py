"""An agent's suggestion to change the order of nodes, and the owner's answer (order_asks.py)."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import order_asks, principal, setting_asks, setting_changes
from mulebox.coordinator.errors import BadRequest

from .helpers import request
from .test_node_choice import claim
from .test_placement import KEY, LINUX, ask, codes, far_claim, steps  # noqa: F401 - a fixture

AGENT = {"agent": "Claude Code", "machine": "alice-laptop"}
SOONER = steps(("home-1", 30), ("home-2", 30), ("office-1", 60))
SWAPPED = steps(("home-2", 30), ("home-1", 30), ("office-1", 300))


@pytest.fixture
def fleet(store, staging):
    for name in ("home-1", "home-2"):
        claim(store, staging, name, 9.0, caps=LINUX)
    far_claim(store, staging, 9.0)


def suggest(store, staging, given, now=50.0, **more):
    return ask(store, staging, now, **{"action": "suggest", "system": "linux", "steps": given,
                                       "why": "shop waits behind home", "by": AGENT, **more})


def answer(store, staging, action="approve", now=60.0, caller=principal.DASHBOARD, **more):
    return ask(store, staging, now, caller, action=action, system="linux", **more)


def order(store, staging):
    found = ask(store, staging, action="get").body
    return ([(s["node"], s["wait_s"]) for s in found["systems"]["linux"]["steps"]],
            found["suggested"].get("linux"))


def test_a_suggestion_waits_and_changes_nothing(fleet, store, staging):
    reply = suggest(store, staging, SWAPPED)
    assert reply.type is MessageType.PLACEMENT_OK, reply.body
    now, said = order(store, staging)
    assert [n for n, _ in now] == ["home-1", "home-2", "office-1"]
    assert said["state"] == "waiting" and said["code"] is False and said["by"]["agent"] == "Claude Code"
    with store.read() as conn:
        live, = order_asks.live(conn)
    assert [s["node"] for s in live["now"]] == ["home-1", "home-2", "office-1"]


def test_approved_it_is_the_order_and_the_history_says_whose_idea_it_was(fleet, store, staging):
    suggest(store, staging, SWAPPED)
    assert answer(store, staging, at=50.0).type is MessageType.PLACEMENT_OK
    now, said = order(store, staging)
    assert [n for n, _ in now] == ["home-2", "home-1", "office-1"] and said["state"] == "approved"
    with store.read() as conn:
        assert order_asks.live(conn) == []
        change = setting_changes.recent(conn)[0]
    assert change["by"] == "dashboard" and change["asked"]["by"]["agent"] == "Claude Code"


def test_one_that_sends_more_away_takes_the_code_when_approved(fleet, store, staging, codes):
    suggest(store, staging, SOONER)
    assert order(store, staging)[1]["code"] is True
    refused = answer(store, staging)
    assert refused.body["error_code"] == "placement.code_needed"
    assert order(store, staging)[1]["state"] == "waiting" and codes == []
    answer(store, staging, code="123456")
    assert order(store, staging)[0][2] == ("office-1", 60) and len(codes) == 1


def test_where_agents_may_it_applies_at_once_but_never_sends_more_away(fleet, store, staging):
    with store.write() as conn:
        setting_asks.set_option(conn, "allow", "owner", 40.0)
    suggest(store, staging, SWAPPED)
    now, said = order(store, staging)
    assert now[0][0] == "home-2" and said["state"] == "applied"
    suggest(store, staging, steps(("home-2", 30), ("home-1", 30), ("office-1", 60)), now=55.0)
    now, said = order(store, staging)
    assert now[2] == ("office-1", 300) and said["state"] == "waiting"


def test_a_declined_one_is_not_asked_again_for_a_week(fleet, store, staging):
    suggest(store, staging, SWAPPED)
    answer(store, staging, "decline")
    assert order(store, staging)[1]["state"] == "declined"
    assert "declined this change" in suggest(store, staging, SWAPPED, now=70.0).body["message"]
    assert suggest(store, staging, SOONER, now=70.0).type is MessageType.PLACEMENT_OK


def test_an_answer_is_for_the_suggestion_seen_and_the_order_it_was_made_from(fleet, store, staging):
    suggest(store, staging, SWAPPED)
    suggest(store, staging, steps(("home-2", 30), ("home-1", 90), ("office-1", 300)), now=55.0)
    assert "another change was suggested" in answer(store, staging, at=50.0).body["message"]
    ask(store, staging, 56.0, action="set", system="linux", steps=SWAPPED)
    assert order(store, staging)[1]["state"] == "overtaken"
    assert "changed since" in answer(store, staging, at=55.0).body["message"]


def test_only_the_owner_answers(fleet, store, staging):
    suggest(store, staging, SWAPPED)
    with pytest.raises(BadRequest, match="approve"):
        principal.check(store, KEY, request("placement", action="approve", system="linux"))
    principal.check(store, KEY, request("placement"))
    assert answer(store, staging, by=AGENT).body["error_code"] == "node.pick_owner"


@pytest.mark.parametrize("more, words", [({"why": " "}, "say why"), ({"steps": steps(
    ("home-1", 30), ("home-2", 30), ("office-1", 300))}, "already")])
def test_a_suggestion_says_why_and_changes_something(fleet, store, staging, more, words):
    assert words in suggest(store, staging, more.pop("steps", SWAPPED), **more).body["message"]
