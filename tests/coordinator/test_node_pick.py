"""A node picked for one job (coordinator/node_pick.py): who may, what it does to where the job
goes, and what it never does."""

import pytest

from mulebox.common.ids import new_id
from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, code_check, principal
from mulebox.coordinator.errors import BadRequest

from .helpers import queued, request, submit_body
from .test_node_choice import claim
from .test_placement import FAR, KEY, LINUX, ask, codes, far_claim  # noqa: F401 - a fixture

AGENT = {"agent": "Claude Code", "machine": "alice-laptop"}
OTHER = principal.lan_device("bob-laptop", "sha256:dd")


def nodes(store, staging, now=9.0, **free):
    for name in ("home-1", "home-2"):
        claim(store, staging, name, now, caps=LINUX, free=free.get(name.replace("-", "_"), 1), slots=1)
    far_claim(store, staging, now)


def submit(store, staging, now=10.0, caller=KEY, **body):
    return api.handle(store, staging, request("submit", **submit_body(**body)), now, caller=caller)


def pick(store, staging, job_id, action="pick", now=20.0, caller=KEY, **body):
    return api.handle(store, staging, request("node_pick", job_id=job_id, action=action, **body),
                      now, caller=caller)


def waiting(store, staging, **body):
    """A job of KEY's in line, with a pick of its own if any."""
    reply = submit(store, staging, **body)
    assert reply.type is MessageType.SUBMIT_OK, reply.body
    with store.write() as conn:
        conn.execute("UPDATE jobs SET state = 'queued', queued_at = 10 WHERE job_id = ?",
                     (reply.body["job_id"],))
    return reply.body["job_id"]


def shown(store, staging, job_id):
    return api.handle(store, staging, request("status", job_id=job_id), 30.0).body


def test_the_preferred_node_goes_first_whatever_the_order_says(store, staging):
    nodes(store, staging)
    job = waiting(store, staging, prefer="office-1", why="needs Safari 18", by=AGENT)
    for home in ("home-1", "home-2"):
        assert claim(store, staging, home, 11.0, caps=LINUX).type is MessageType.CLAIM_NONE
    got = far_claim(store, staging, 12.0)
    assert got.type is MessageType.CLAIM_OK and got.body["job_id"] == job
    kept = shown(store, staging, job)["pick"]
    assert (kept["node"], kept["why"], kept["by"]["agent"], kept["only"]) == (
        "office-1", "needs Safari 18", "Claude Code", False)


def test_a_preferred_node_that_cannot_start_it_in_time_loses_it_for_good(store, staging):
    nodes(store, staging)
    queued(store, staging, now=9.0, branch="busy", on="home-2")
    assert claim(store, staging, "home-2", 9.5, caps=LINUX, slots=1).type is MessageType.CLAIM_OK
    waiting(store, staging, prefer="home-2", why="warm cache", by=AGENT, branch="x")
    for now in range(20, 320, 50):
        claim(store, staging, "home-2", float(now), caps=LINUX, slots=1, free=0)
        assert claim(store, staging, "home-1", float(now), caps=LINUX).type is MessageType.CLAIM_NONE
    claim(store, staging, "home-2", 320.0, caps=LINUX, slots=1, free=0)
    assert claim(store, staging, "home-1", 321.0, caps=LINUX).type is MessageType.CLAIM_OK


def test_an_agent_says_why_and_a_person_need_not(store, staging):
    nodes(store, staging)
    for mark in ("on", "prefer"):
        refused = submit(store, staging, by=AGENT, **{mark: "home-1"})
        assert refused.body["error_code"] == "node.why_needed"
    assert submit(store, staging, by={"machine": "alice-laptop"}, prefer="home-1").body["prefer"] == "home-1"


@pytest.mark.parametrize("body, code", [
    ({"prefer": "nobody"}, "node.unknown"),
    ({"prefer": "office-1", "project": "secret-app"}, "remote.project_not_allowed"),
    ({"on": "office-1", "project": "secret-app"}, "remote.project_not_allowed"),
    ({"prefer": "home-1", "needs": ["xcode"]}, "job.no_node")])
def test_a_node_that_could_never_run_it_is_refused(store, staging, body, code):
    nodes(store, staging)
    assert submit(store, staging, **body).body["error_code"] == code


def test_a_waiting_job_is_given_another_node_and_back(store, staging):
    nodes(store, staging)
    job = waiting(store, staging)
    assert pick(store, staging, job, on="home-2", why="a drill", by=AGENT).body["pick"]["only"]
    assert claim(store, staging, "home-1", 21.0, caps=LINUX).type is MessageType.CLAIM_NONE
    assert not pick(store, staging, job, prefer="home-1").body["pick"]["only"]
    assert far_claim(store, staging, 21.5).type is MessageType.CLAIM_NONE
    assert "pick" not in pick(store, staging, job, "order").body
    assert far_claim(store, staging, 22.0).type is MessageType.CLAIM_NONE


def test_only_a_waiting_job_of_its_own(store, staging):
    nodes(store, staging)
    job = waiting(store, staging)
    assert pick(store, staging, job, caller=OTHER, prefer="home-1").body["error_code"] == "job.not_yours"
    assert claim(store, staging, "home-1", 21.0, caps=LINUX).type is MessageType.CLAIM_OK
    assert pick(store, staging, job, prefer="home-2").type is MessageType.ERROR


def test_a_refused_pick_changes_nothing(store, staging):
    nodes(store, staging)
    job = waiting(store, staging, project="secret-app", prefer="home-1")
    assert pick(store, staging, job, prefer="office-1").type is MessageType.ERROR
    assert shown(store, staging, job)["pick"]["node"] == "home-1"


def level(store, staging, caller=principal.OWNER, **body):
    return ask(store, staging, action="agents", caller=caller, **body)


def test_with_ask_the_job_goes_by_the_order_until_the_owner_answers(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    job = waiting(store, staging, on="office-1", why="needs Safari 18", by=AGENT)
    assert shown(store, staging, job)["pick"]["state"] == "waiting"
    assert far_claim(store, staging, 11.0).type is MessageType.CLAIM_NONE  # home could start it
    with pytest.raises(BadRequest, match="approve"):  # not the key an agent uses
        principal.check(store, KEY, request("node_pick", job_id=job, action="approve"))
    assert pick(store, staging, job, "approve", caller=principal.OWNER).body["pick"]["state"] == "in_force"
    assert claim(store, staging, "home-1", 21.0, caps=LINUX).type is MessageType.CLAIM_NONE
    assert far_claim(store, staging, 22.0).type is MessageType.CLAIM_OK


def test_a_declined_pick_leaves_the_order(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    job = waiting(store, staging, prefer="home-2", why="warm cache", by=AGENT)
    assert pick(store, staging, job, "decline", caller=principal.OWNER).body["pick"]["state"] == "declined"
    assert claim(store, staging, "home-1", 21.0, caps=LINUX, slots=1).type is MessageType.CLAIM_OK


@pytest.mark.parametrize("rule", [{"level": "never"}, {"never": ["office-1"]}])
def test_the_owner_may_allow_no_pick_or_not_that_node(store, staging, rule):
    nodes(store, staging)
    level(store, staging, **rule)
    refused = submit(store, staging, prefer="office-1", why="faster", by=AGENT)
    assert refused.body["error_code"] == "node.pick_refused"
    assert submit(store, staging, prefer="office-1").type is MessageType.SUBMIT_OK  # a person


def test_letting_agents_pick_more_takes_the_code_once_a_node_is_elsewhere(store, staging, codes):  # noqa: F811
    claim(store, staging, "home-1", 9.0, caps=LINUX)
    level(store, staging, level="never")
    refused = level(store, staging, caller=KEY, level="allow")  # an agent's key, never by itself
    assert refused.body["error_code"] == "placement.code_needed"
    assert level(store, staging, level="allow").type is MessageType.PLACEMENT_OK  # all at home
    far_claim(store, staging, 9.0)
    assert level(store, staging, level="ask", never=["office-1"]).type is MessageType.PLACEMENT_OK
    for looser in ({"level": "allow"}, {"never": []}):
        assert level(store, staging, **looser).body["error_code"] == "placement.code_needed"
    done = level(store, staging, level="allow", code="123456")
    assert done.body["agents"] == {"level": "allow", "never": ["office-1"]} and len(codes) == 1


def test_a_code_covers_only_the_change_it_was_given_for(store, staging, monkeypatch):
    nodes(store, staging)
    level(store, staging, level="ask")
    monkeypatch.setattr(code_check, "confirm", lambda *_, **__: level(store, staging, level="never"))
    assert level(store, staging, level="allow", code="1").body["error_code"] == "placement.changed"
    assert ask(store, staging).body["agents"]["level"] == "never"


def test_a_repeat_with_the_same_key_keeps_its_answer(store, staging):
    nodes(store, staging)
    body = submit_body(prefer="home-1")
    for _ in range(2):
        reply = api.handle(store, staging, request("submit", **body), 10.0, caller=KEY)
        assert reply.body["prefer"] == "home-1"


def test_its_wait_counts_once_however_busy_the_other_node_is(store, staging):
    """home-1 takes other jobs meanwhile; past 5 minutes the job is home-1's next."""
    nodes(store, staging)
    queued(store, staging, now=9.0, branch="busy", on="home-2")
    assert claim(store, staging, "home-2", 9.5, caps=LINUX, slots=1).type is MessageType.CLAIM_OK
    mine = waiting(store, staging, prefer="home-2", branch="x")
    for n in range(5):
        queued(store, staging, now=11.0 + n, branch=f"b{n}")
    got = []
    for now in range(20, 420, 100):
        claim(store, staging, "home-2", float(now), caps=LINUX, slots=1, free=0)
        got.append(claim(store, staging, "home-1", float(now), caps=LINUX).body["job_id"])
        with store.write() as conn:
            conn.execute("UPDATE jobs SET state = 'finished' WHERE worker = 'home-1'")
    assert got.index(mine) == 3


def test_a_paused_preferred_node_is_not_waited_for(store, staging):
    nodes(store, staging)
    with store.write() as conn:
        conn.execute("UPDATE workers SET draining = 1 WHERE worker = 'home-2'")
    waiting(store, staging, prefer="home-2")
    assert claim(store, staging, "home-1", 11.0, caps=LINUX).type is MessageType.CLAIM_OK


def test_an_agent_never_answers_a_pick(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    job = waiting(store, staging, prefer="home-2", why="warm cache", by=AGENT)
    refused = pick(store, staging, job, "approve", caller=principal.OWNER, by=AGENT)
    assert refused.body["error_code"] == "node.pick_owner"


def test_a_pick_that_waits_takes_the_place_of_the_one_before(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    job = waiting(store, staging, on="home-2")
    pick(store, staging, job, prefer="office-1", why="Safari", by=AGENT)
    pick(store, staging, job, "decline", caller=principal.OWNER)
    assert claim(store, staging, "home-1", 21.0, caps=LINUX).type is MessageType.CLAIM_OK


def test_an_answer_is_for_the_pick_that_was_seen(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    job = waiting(store, staging, prefer="home-2", why="warm cache", by=AGENT)
    seen = shown(store, staging, job)["pick"]["at"]
    pick(store, staging, job, now=25.0, prefer="office-1", why="Safari", by=AGENT)
    late = pick(store, staging, job, "approve", caller=principal.OWNER, at=seen)
    assert late.type is MessageType.ERROR and "another node was picked" in late.body["message"]
    assert shown(store, staging, job)["pick"]["state"] == "waiting"
    assert pick(store, staging, job, "approve", caller=principal.OWNER,
                at=25.0).body["pick"]["state"] == "in_force"


def test_a_group_is_answered_at_once(store, staging):
    nodes(store, staging)
    level(store, staging, level="ask")
    group = new_id("grp")
    jobs = [waiting(store, staging, prefer="home-2", why="warm", by=AGENT, group=group,
                    folder=f"s{n}", job=f"check:s{n}") for n in range(2)]
    assert pick(store, staging, group, "approve", caller=principal.OWNER).body["pick"]["state"] == "in_force"
    assert {shown(store, staging, job)["pick"]["state"] for job in jobs} == {"in_force"}


def test_an_earlier_result_says_no_pick(store, staging):
    nodes(store, staging)
    waiting(store, staging, reuse=True)
    again = submit(store, staging, reuse=True, prefer="home-1")
    assert "already" in again.body and again.body["prefer"] == "home-1" and "pick" not in again.body
