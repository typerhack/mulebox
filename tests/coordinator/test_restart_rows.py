"""A restart that waits for running jobs (coordinator/upgrades.py, M16.6)."""

import pytest

from mulebox.coordinator import api, pauses

from .helpers import claimed, queued, request
from .test_upgrades import ask, claim, end, line_up


def restart(store, staging, names=("worker",), now=3.0, **extra):
    return ask(store, staging, now, action="queue", worker="wrk-a", restart=list(names), **extra)


def test_it_waits_for_the_running_job_holds_the_line_and_then_restarts(store, staging):
    running = claimed(store, staging, now=1.0)["job_id"]
    waiting = queued(store, staging, now=2.0)
    made = restart(store, staging, ("coordinator", "worker"))
    assert made["restart"] == ["coordinator", "worker"] and made["position"] == 1
    assert claim(store) is None  # nothing new starts on this machine
    seen = ask(store, staging, 4.0, action="look", job_id=made["job_id"])
    assert seen["state"] == "queued" and seen["running"] == [
        {"job_id": running, "project": "example-app", "job": "check"}]
    assert "restarts coordinator, worker once the jobs running on wrk-a end" in seen["waiting_for"]
    assert ask(store, staging, 5.0, action="turn", job_id=made["job_id"])["go"] is False
    end(store, running)
    assert ask(store, staging, 5.0, action="turn", job_id=made["job_id"])["go"] is True
    assert claim(store) is None  # restarting: still nothing new
    done = ask(store, staging, action="done", job_id=made["job_id"], passed=True,
               log="restarted worker: running\n")
    assert done["outcome"] == "passed"
    assert ask(store, staging, action="look", job_id=made["job_id"])["outcome"] == "passed"
    assert claim(store)["job_id"] == waiting  # the line goes on


@pytest.mark.parametrize("names", [[], ["worker", "worker"], ["gateway"], "worker", None])
def test_only_mulebox_own_services_are_restarted(store, staging, names):
    with pytest.raises(Exception, match="field 'restart'"):
        ask(store, staging, action="queue", worker="wrk-a", restart=names)


def test_one_restart_or_upgrade_at_a_time(store, staging):
    made = restart(store, staging)
    with pytest.raises(Exception, match=f"a restart of worker on wrk-a is already in line "
                                        f"\\({made['job_id']}\\)"):
        line_up(store, staging)


def test_a_job_behind_it_and_the_pauses_say_it_is_a_restart(store, staging):
    claimed(store, staging, now=1.0)
    made = restart(store, staging)
    waiting = queued(store, staging, now=4.0)
    body = api.handle(store, staging, request("status", job_id=waiting), 5.0).body
    assert body["waiting_for"] == f"a restart of worker on wrk-a is ahead of it ({made['job_id']})"
    with store.read() as conn:
        found = [p for p in pauses.active(conn, 5.0) if p.get("job_id") == made["job_id"]]
    assert len(found) == 1 and found[0]["kind"] == "restart"
    assert found[0]["why"] == "restart of worker" and found[0]["jobs"] == 1


def test_a_restart_under_way_is_not_cancelled_one_waiting_is(store, staging):
    waits = restart(store, staging)["job_id"]
    reply = api.handle(store, staging, request("cancel", job_id=waits), 4.0)
    assert reply.type == "status_ok" and reply.body["outcome"] == "cancelled"
    going = restart(store, staging, now=5.0)["job_id"]
    assert ask(store, staging, 6.0, action="turn", job_id=going)["go"] is True
    reply = api.handle(store, staging, request("cancel", job_id=going), 7.0)
    assert reply.type == "error" and "a restart of worker on wrk-a" in reply.body["message"]


def test_a_restart_lost_mid_way_holds_its_machine_minutes_not_half_an_hour(store, staging):
    from mulebox.coordinator import store as st
    from mulebox.coordinator.upgrades import INSTALL_LEASE_S, RESTART_LEASE_S

    made = restart(store, staging)["job_id"]
    ask(store, staging, 10.0, action="turn", job_id=made)
    upgrade = line_up(store, staging, worker="wrk-b", now=11.0)["job_id"]
    ask(store, staging, 12.0, action="turn", job_id=upgrade)
    with store.read() as conn:
        assert st.require_job(conn, made)["worker_lease_until"] == 10.0 + RESTART_LEASE_S
        assert st.require_job(conn, upgrade)["worker_lease_until"] == 12.0 + INSTALL_LEASE_S
