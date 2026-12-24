"""The worker's quick place (worker/agent_place.py; coordinator/quick_place.py)."""

from dataclasses import replace

import pytest

from mulebox.common.protocol import MessageType
from mulebox.worker.agent import Agent


@pytest.fixture
def agent(node, fake_link, paths):
    return Agent(replace(node, slots=1), fake_link, None, paths, clock=lambda: 1_000_000.0)


def test_the_place_is_asked_for_only_once_the_coordinator_offers_it(agent):
    agent.active["job-long"] = object()
    assert agent._free_slots() == 0 and not agent._place_free()
    assert "quick_place" not in agent._with_place({"health": {"resting": False}})
    agent._placed({"quick_place": True})
    assert agent._place_free()
    assert agent._with_place({"health": {"resting": False}})["quick_place"] is True
    assert "quick_place" not in agent._with_place({"health": {"resting": True}})


def test_a_job_in_the_place_holds_no_slot_and_the_place_until_its_result(agent):
    agent._placed({"quick_place": True})
    agent.active["job-long"] = object()
    agent._placed({"quick_place": True, "place": "quick", "job_id": "job-quick"})
    agent.active["job-quick"] = object()
    assert agent._free_slots() == 0 and not agent._place_free()
    agent.active.pop("job-quick")  # cleaning up: still in the place until its result is out
    agent.finishing.append(type("Job", (), {"job_id": "job-quick"})())
    assert not agent._place_free()
    agent.finishing.clear()
    assert agent._place_free() and agent._free_slots() == 0


def test_an_older_coordinator_never_offers_it(agent, fake_link):
    agent._placed({})
    agent.active["job-long"] = object()
    assert not agent._place_free()
    assert not fake_link.of_type(MessageType.CLAIM)


def test_the_two_places_hold_one_job_each(agent):
    agent._placed({"quick_place": True, "light_place": True, "place": "light", "job_id": "job-l"})
    agent.active["job-l"] = object()
    assert agent._free_slots() == 1 and agent._place_free()
    asked = agent._with_place({"health": {"resting": False}})
    assert asked["quick_place"] is True and "light_place" not in asked
    agent._placed({"quick_place": True, "light_place": True, "place": "quick", "job_id": "job-q"})
    agent.active["job-q"] = object()
    assert agent._free_slots() == 1 and not agent._place_free()


def test_a_heartbeat_offers_the_light_place_to_a_node_whose_slots_are_full(agent):
    agent.active["job-long"] = object()
    agent._place_heard({"state": "running"})  # an older coordinator
    assert not agent._place_free()
    agent._place_heard({"light_place": True})
    assert agent._place_free()
    agent._place_heard({"light_place": False})
    assert not agent._place_free()
