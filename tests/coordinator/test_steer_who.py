"""Who moved or boosted a waiting row, and boosted rows ahead of moves by hand (line_why.py,
steer_log.last_moves; the owner's decisions of 2026-12-12)."""

from mulebox.coordinator import api, line
from mulebox.coordinator import store as st
from mulebox.coordinator.principal import DASHBOARD

from .helpers import queued, request

AGENT = {"agent": "Claude Code", "session": "7f3a91c2", "machine": "alice-mac"}


def control(store, staging, job_id, action, now=1000.0, caller=None, **body):
    kw = {"caller": caller} if caller else {}
    reply = api.handle(store, staging, request("job_control", job_id=job_id, action=action, **body),
                       now, **kw)
    assert reply.type == "status_ok", reply.body
    return reply.body


def status(store, staging, job_id, now=1001.0):
    return api.handle(store, staging, request("status", job_id=job_id), now).body


def order(store, now=1001.0):
    with store.read() as conn:
        return [row["job_id"] for row in line.read(conn, now).rows]


def test_a_boost_an_agent_asked_for_says_so(store, staging):
    queued(store, staging, now=1.0)
    job = queued(store, staging, now=2.0)
    control(store, staging, job, "boost", by=AGENT)
    body = status(store, staging, job)
    assert body["place_reason"] == "boosted by Claude Code, goes first"
    assert body["order"]["moved"] == {"side": "front", "job_id": None, "in_line": True,
                                      "by": "agent", "agent": "Claude Code", "boost": True}
    with store.read() as conn:
        assert st.require_job(conn, job)["boost"] == 1


def test_a_move_on_the_dashboard_and_one_by_hand_say_where_they_came_from(store, staging):
    first = queued(store, staging, now=1.0)
    second = queued(store, staging, now=2.0)
    third = queued(store, staging, now=3.0)
    control(store, staging, third, "first", caller=DASHBOARD)
    control(store, staging, first, "last")  # the owner at a terminal, no agent
    assert status(store, staging, third)["place_reason"] == "moved to the front on the dashboard"
    assert status(store, staging, third)["order"]["moved"]["by"] == "dashboard"
    assert status(store, staging, first)["place_reason"] == f"moved by hand, just behind {second}"
    assert status(store, staging, first)["order"]["moved"]["by"] == "hand"


def test_a_waiting_boosted_job_stays_ahead_of_one_moved_to_the_front_after_it(store, staging):
    a = queued(store, staging, now=1.0)
    boosted = queued(store, staging, now=2.0)
    later = queued(store, staging, now=3.0)
    control(store, staging, boosted, "boost", by=AGENT)
    control(store, staging, later, "first", caller=DASHBOARD)  # the latest move, yet behind it
    assert order(store) == [boosted, later, a]
    control(store, staging, boosted, "normal")  # no longer boosted: the latest move leads again
    assert order(store) == [later, boosted, a]
