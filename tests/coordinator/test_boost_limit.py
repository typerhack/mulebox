"""How many boosts a node runs at once, the owner's to set (M16.16, coordinator/boosts.py)."""

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api

from .helpers import queued, request
from .test_job_control import act, job


def claim(store, staging, now, boosts=2, slots=3, free=1):
    return api.handle(store, staging, request(
        "claim", worker="wrk-a", capabilities=["node", "docker"], free_slots=free,
        settings={"slots": slots, "priority": "normal", "boosts": boosts}), now, cluster_slots=10)


def started(store, staging, now, **kw):
    reply = claim(store, staging, now, **kw)
    assert reply.type is MessageType.CLAIM_OK, reply.body
    return reply.body["job_id"]


def test_under_the_limit_two_boosts_run_and_neither_is_taken(store, staging):
    first = queued(store, staging, now=1.0)
    claim(store, staging, 1.5, free=0)  # the node reports its settings first
    assert started(store, staging, 2.0) == first
    act(store, staging, first, "boost")
    second = queued(store, staging, now=3.0)
    act(store, staging, second, "boost")  # waiting: goes first, boosted
    assert started(store, staging, 4.0) == second  # starts beside the running boost
    assert job(store, first)["boost"] and job(store, second)["boost"]


def test_beside_a_boost_a_plain_job_waits(store, staging):
    first = queued(store, staging, now=1.0)
    claim(store, staging, 1.5, free=0)
    started(store, staging, 2.0)
    act(store, staging, first, "boost")
    queued(store, staging, now=3.0)
    assert claim(store, staging, 4.0).type is MessageType.CLAIM_NONE


def test_at_the_limit_a_third_waits_and_boosting_a_running_one_takes_the_oldest(store, staging):
    claim(store, staging, 0.5, free=0)
    ids = []
    for n in range(3):
        ids.append(queued(store, staging, now=1.0 + n))
    started(store, staging, 5.0)
    started(store, staging, 5.1, free=1)
    act(store, staging, ids[0], "boost")
    act(store, staging, ids[1], "boost")
    act(store, staging, ids[2], "boost")  # waiting, at the limit of 2
    assert claim(store, staging, 6.0).type is MessageType.CLAIM_NONE


def test_set_back_to_one_the_second_boost_takes_over(store, staging):
    claim(store, staging, 0.5, boosts=1, free=0)
    first, second = queued(store, staging, now=1.0), queued(store, staging, now=2.0)
    started(store, staging, 3.0, boosts=1)
    started(store, staging, 3.1, boosts=1)
    act(store, staging, first, "boost")
    assert act(store, staging, second, "boost")["boost_taken_from"] == [first]


def test_boosts_over_slots_are_refused(store, staging):
    claim(store, staging, 0.5, boosts=1, slots=2, free=0)
    reply = api.handle(store, staging, request("node_settings", worker="wrk-a",
                                               boosts=3), 1.0)
    assert reply.type is MessageType.ERROR and "at most its slots" in reply.body["message"]
