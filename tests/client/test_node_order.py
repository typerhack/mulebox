"""`mulebox nodes order`: the words of an order, and how it is shown."""

import pytest

from mulebox.client.commands import UsageError
from mulebox.client.node_order_commands import render, steps_of, suggestion


def test_the_wait_stands_between_two_nodes():
    assert steps_of(["home-1", "45s", "home-2", "5m", "office-1"]) == [
        {"node": "home-1"}, {"node": "home-2", "wait_s": 45},
        {"node": "office-1", "wait_s": 300}]
    assert steps_of(["a", "b"]) == [{"node": "a"}, {"node": "b"}]


@pytest.mark.parametrize("words", [["5m", "a"], ["a", "5m"], ["a", "5m", "1m", "b"]])
def test_a_wait_with_no_node_beside_it_is_refused(words):
    with pytest.raises(UsageError):
        steps_of(words)


def test_it_reads_from_the_top():
    body = {"systems": {"linux": {"chosen": True, "steps": [
        {"node": "home-1", "far": False, "wait_s": 30.0, "online": True},
        {"node": "office-1", "far": True, "wait_s": 300.0, "online": False,
         "projects": ["example-app"]}]}}}
    assert render(body) == [
        "linux jobs (set by you):", "  1. home-1",
        "       when those cannot start it within 5m",
        "  2. office-1  (in another place; runs example-app; offline)"]


@pytest.mark.parametrize("state, said", [("waiting", "waits for your user's answer"),
                                         ("declined", "declined"), ("overtaken", "no longer counts")])
def test_an_agent_reads_what_became_of_its_suggestion(state, said):
    line = suggestion({"suggested": {"linux": {
        "state": state, "why": "shop waits", "by": {"agent": "Claude Code"},
        "steps": [{"node": "home-1", "wait_s": 30.0}, {"node": "office-1", "wait_s": 60.0}]}}}, "linux")
    assert line.startswith('suggested by Claude Code: home-1 1m office-1: "shop waits"; ') and said in line
    assert suggestion({}, "linux") is None
