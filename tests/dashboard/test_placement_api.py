"""Where jobs go on the dashboard (dashboard/placement_api.py; M27.11, step 5)."""

from mulebox.client.remote import CoordinatorError
from mulebox.coordinator import api, principal
from tests.coordinator.helpers import request

from .conftest import NOW, FakeCanceller
from .test_controls import ask

FAR = principal.far_worker("office-1", frozenset({"example-app", "shop"}), "sha256:aa")
STEPS = [{"node": "home-1", "wait_s": 0}, {"node": "office-1", "wait_s": 60}]
BASE = [["home-1", 30], ["office-1", 300]]


def _get(call):
    async def go(client):
        return await (await client.get("/api/placement")).json()
    return call(go)


def _claim(store, staging, name, caller=principal.OWNER, caps=("linux",)):
    return api.handle(store, staging, request(
        "claim", worker=name, capabilities=list(caps), free_slots=2,
        settings={"slots": 2, "priority": "normal", "dev": False}), NOW - 5, caller=caller)


def test_the_order_of_each_system_with_a_far_nodes_projects_and_their_week(call, store, staging):
    from tests.coordinator.test_retire import finished

    _claim(store, staging, "home-1")
    _claim(store, staging, "office-1", FAR)
    finished(store, project="example-app")
    with store.write() as conn:
        conn.execute("UPDATE jobs SET worker = 'office-1', state = 'finished', finished_at = ?",
                     (NOW - 60,))
    body = _get(call)
    linux = body["systems"]["linux"]
    assert [s["node"] for s in linux["steps"]] == ["home-1", "office-1"] and not linux["chosen"]
    assert linux["steps"][1]["projects"] == ["example-app", "shop"]
    assert body["agents"] == {"level": "allow", "never": []}
    assert body["week"] == {"example-app": {"jobs": 1, "on": {"office-1": 1}},
                            "shop": {"jobs": 0, "on": {}}}


def test_a_change_is_the_placement_request_with_its_base_and_code(lan):
    status, _, asked = ask(lan, "/api/placement", {"system": "linux", "steps": STEPS, "base": BASE,
                                                   "code": "123456"})
    assert status == 200 and asked == [("placement", {"code": "123456", "action": "set",
                                        "system": "linux", "steps": STEPS, "base": BASE})]
    _, _, asked = ask(lan, "/api/placement", {"system": "linux", "steps": None, "base": BASE})
    assert asked[0][1] == {"action": "reset", "system": "linux", "base": BASE}
    was, now = {"level": "allow", "never": []}, {"level": "ask", "never": ["home-2"]}
    _, _, asked = ask(lan, "/api/placement", {"agents": now, "base": was})
    assert asked[0][1] == {"action": "agents", **now, "base": was}


def test_an_answer_to_a_suggestion_names_the_one_seen(lan):
    body = {"answer": "approve", "system": "linux", "at": 50.5}
    status, _, asked = ask(lan, "/api/placement", {**body, "code": "123456"})
    assert status == 200 and asked[0][1] == {"code": "123456", "action": "approve",
                                             "system": "linux", "at": 50.5}
    for bad in ({**body, "answer": "set"}, {"answer": "approve", "system": "linux"},
                {**body, "steps": None, "base": BASE}, {**body, "system": 3}):
        assert ask(lan, "/api/placement", bad)[0] == 400, bad


def test_a_change_that_needs_the_code_says_so_and_changes_nothing(lan):
    fake = FakeCanceller(CoordinatorError("needs the code", "bad_request",
                                          error_code="placement.code_needed"))
    status, answer, _ = ask(lan, "/api/placement", {"system": "linux", "steps": STEPS,
                                                    "base": BASE}, fake=fake)
    assert status == 200 and answer == {"code_needed": "needs the code"}
    fake = FakeCanceller(CoordinatorError("changed meanwhile", "bad_request",
                                          error_code="placement.changed"))
    status, answer, _ = ask(lan, "/api/placement", {"system": "linux", "steps": STEPS,
                                                    "base": BASE}, fake=fake)
    assert status == 409 and "changed meanwhile" in answer


def test_a_body_that_is_no_change_is_refused_before_the_coordinator(lan):
    was = {"level": "allow", "never": []}
    for body in ({}, [], {"system": "linux"}, {"system": "linux", "steps": STEPS},
                 {"system": "linux", "steps": "home-1", "base": BASE}, {"agents": was},
                 {"system": 3, "steps": None, "base": BASE}, {"agents": {"level": "ask"}, "base": was},
                 {"system": "linux", "agents": was, "base": BASE},
                 {"system": "linux", "steps": None, "base": BASE, "code": "12"},
                 {"system": "linux", "steps": None, "base": BASE, "code": 123456}):
        status, _, asked = ask(lan, "/api/placement", body)
        assert status == 400 and asked == [], body
