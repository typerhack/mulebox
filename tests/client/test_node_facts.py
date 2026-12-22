"""`mulebox nodes`, in words."""

from mulebox.client.node_facts import line

NODE = {"node": "home-1", "system": "linux", "home": True, "online": True, "free": 1, "slots": 2}


def test_a_node_without_a_job():
    assert line(NODE, False) == "home-1: linux, at home, 1 of 2 slots free"
    assert line({**NODE, "home": False, "projects": ["example-app"], "online": False}, False) == (
        "home-1: linux, in another place, offline, runs example-app")


def test_a_node_against_a_job():
    able = {**NODE, "can_run": True, "start_s": 240, "usual_s": 90.0, "warm": True, "first": True}
    assert line(able, True) == ("home-1: linux, at home, starts in about 4m 00s, usually takes 1m 30s "
                                "there, the branch's folder is there  <- by the order")
    assert line({**NODE, "can_run": False, "why_not": "offline", "first": False}, True) == (
        "home-1: linux, at home; cannot run it now: offline")
