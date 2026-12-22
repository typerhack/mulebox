"""Every node measured against a job (coordinator/node_measure.py), where the estimate sends it
(estimate_where.py), and the line kept on why it went where it did (job_places.py)."""

import pytest

from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, principal

from .helpers import queued, request
from .test_node_choice import claim, old_job
from .test_node_pick import nodes, waiting
from .test_placement import KEY, LINUX, ask, codes, far_claim, steps  # noqa: F401 - a fixture


def measure(store, staging, now=10.0, **body):
    asked = {"project": "example-app", "job": "check", "argv": ["true"], "needs": ["linux"],
             "branch": "main", **body} if "job_id" not in body and body is not None else body
    reply = ask(store, staging, now=now, action="measure", **asked)
    assert reply.type is MessageType.PLACEMENT_OK, reply.body
    return {n["node"]: n for n in reply.body["nodes"]}


def first(found):
    return [name for name, node in found.items() if node["first"]]


def status(store, staging, job_id, now=30.0):
    return api.handle(store, staging, request("status", job_id=job_id), now).body


def test_a_node_says_what_it_has_with_no_job(store, staging):
    nodes(store, staging)
    reply = ask(store, staging, now=10.0, action="measure").body
    found = {n["node"]: n for n in reply["nodes"]}
    assert found["home-1"]["home"] and not found["office-1"]["home"]
    assert found["office-1"]["projects"] == ["example-app"] and found["home-1"]["free"] == 1
    assert "can_run" not in found["home-1"] and "job" not in reply


def test_against_a_job_each_says_when_and_the_order_picks_home(store, staging):
    nodes(store, staging)
    old_job(store, "home-2", "main", now=2.0)
    found = measure(store, staging)
    assert all(n["can_run"] and n["start_s"] == 0 for n in found.values())
    assert found["home-2"]["warm"] and first(found) == ["home-2"]


@pytest.mark.parametrize("change, node, why", [
    ({"project": "secret-app"}, "office-1", "project secret-app is not on its list"),
    ({"needs": ["linux", "docker"]}, "home-1", "it lacks docker")])
def test_why_a_node_cannot_run_it(store, staging, change, node, why):
    nodes(store, staging)
    found = measure(store, staging, **change)
    assert not found[node]["can_run"] and found[node]["why_not"] == why


@pytest.mark.parametrize("sql, why", [("draining = 1", "paused"), ("last_seen = -500", "offline")])
def test_a_node_that_takes_nothing_now_says_so(store, staging, sql, why):
    nodes(store, staging)
    with store.write() as conn:
        conn.execute(f"UPDATE workers SET {sql} WHERE worker = 'home-1'")
    found = measure(store, staging)["home-1"]
    assert not found["can_run"] and found["why_not"].startswith(why)


def test_with_home_full_for_long_the_far_node_is_first(store, staging):
    for n in range(3):
        old_job(store, "home-1", "main", now=1.0 + n)
        with store.write() as conn:
            conn.execute("INSERT INTO job_steps (job_id, seq, stage, started_at, finished_at) "
                         "VALUES (?, 1, 'command', 1, 1201)", (f"job-old-home-1-{1.0 + n}",))
    queued(store, staging, now=5000.0, branch="main")
    assert claim(store, staging, "home-1", 5001.0, slots=1, caps=LINUX).type is MessageType.CLAIM_OK
    claim(store, staging, "home-1", 5002.0, slots=1, free=0, caps=LINUX)
    far_claim(store, staging, 5002.0)
    found = measure(store, staging, now=5003.0, branch="other")
    assert first(found) == ["office-1"] and found["home-1"]["start_s"] > 600


def test_a_waiting_job_is_measured_at_its_place_and_its_pick_goes_first(store, staging):
    nodes(store, staging)
    job = waiting(store, staging, prefer="office-1")
    found = measure(store, staging, job_id=job)
    assert first(found) == ["office-1"]
    assert status(store, staging, job, 10.0)["estimate"]["node"] == "office-1"


def test_a_job_that_runs_is_not_measured(store, staging):
    nodes(store, staging)
    job = waiting(store, staging)
    claim(store, staging, "home-1", 11.0, caps=LINUX)
    assert ask(store, staging, now=12.0, action="measure", job_id=job).type is MessageType.ERROR


def test_it_says_why_it_went_there(store, staging, codes):  # noqa: F811
    nodes(store, staging)
    job = waiting(store, staging, needs=["linux"])
    claim(store, staging, "home-1", 11.0, caps=LINUX)
    assert status(store, staging, job)["placed"] == {"node": "home-1", "why": "it was free first"}
    ask(store, staging, now=12.0, action="set", system="linux", code="1", caller=principal.OWNER,
        steps=steps(("office-1", 0), ("home-1", 30), ("home-2", 30)))
    job = waiting(store, staging, branch="b")
    assert far_claim(store, staging, 13.0).body["job_id"] == job
    assert status(store, staging, job)["placed"]["why"] == "the first in the order of nodes"


def test_a_job_sent_away_says_what_home_lacked(store, staging):
    claim(store, staging, "home-1", 9.0, caps=LINUX, slots=1)
    far_claim(store, staging, 9.0, caps=[*LINUX, "docker"])
    job = waiting(store, staging, needs=["linux", "docker"])
    assert far_claim(store, staging, 11.0, caps=[*LINUX, "docker"]).type is MessageType.CLAIM_OK
    assert status(store, staging, job)["placed"]["why"] == "no node before it can run it now"


def test_one_node_says_nothing(store, staging):
    claim(store, staging, "home-1", 9.0, caps=LINUX, slots=1)
    job = waiting(store, staging)
    assert "node" not in status(store, staging, job, 10.0)["estimate"]
    claim(store, staging, "home-1", 11.0, caps=LINUX)
    assert "placed" not in status(store, staging, job)


def test_a_job_waits_only_for_nodes_its_project_may_use(store, staging):
    """The far node has docker, but not for this project: that is no reason to wait for it."""
    claim(store, staging, "home-1", 9.0, caps=[*LINUX, "docker"], slots=1)
    far_claim(store, staging, 9.0, caps=[*LINUX, "docker"])
    job = waiting(store, staging, project="secret-app", needs=["linux", "docker"])
    far_claim(store, staging, 100.0, caps=[*LINUX, "docker"])
    assert "home-1" in status(store, staging, job, 100.0)["waiting_for"]


def test_an_agents_key_may_measure(store, staging):
    principal.check(store, KEY, request("placement", action="measure"))
