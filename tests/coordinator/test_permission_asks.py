"""A dev machine's questions to the owner (coordinator/permission_asks.py, permission_api.py; M36.5)."""

import io
import json

import pytest

from mulebox.common import compose
from mulebox.common.protocol import MessageType, encode
from mulebox.coordinator import api, permission_api, permission_asks, principal, remote_views, rpc
from mulebox.coordinator.permission_asks import DECLINED, ENDED, KEEP_S, MOST, TAKEN_BACK, WAITING, May

from .helpers import request, submit_body

COMPOSE_ENV = {compose.COMPOSE_FILES_KEY: "compose.yml"}
SCREEN = {"url": "http://192.168.1.50:8090", "at_node": "http://127.0.0.1:8091"}


def device(name="alice-laptop", projects=("example-app",), composes=(), asks=True):
    return principal.device(name, frozenset(projects), 5, frozenset(composes), f"sha256:{name}",
                            remote_page=True, asks=asks)


ALICE, BOB = device(), device("bob-desktop")


class Clock:
    def __init__(self, now=1000.0):
        self.now, self.at_sleep = now, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        if self.at_sleep:
            self.at_sleep.pop(0)()


@pytest.fixture
def say(store, staging):
    def go(kind, /, caller=ALICE, clock=None, **body):
        out, clock = io.BytesIO(), clock or Clock()
        msg = request(kind, **(submit_body(**{"can": ["asks-v1"], **body}) if kind == "submit" else body))
        rpc.run_rpc(store, staging, io.BytesIO(encode(msg)), out, io.StringIO(), clock=clock,
                    sleep=clock.sleep, caller=caller, dashboard=SCREEN)
        return json.loads(out.getvalue().splitlines()[0])["body"]
    return go


def refused(say, caller=ALICE, **body):
    return say("submit", caller, env=COMPOSE_ENV, **body)


def waiting(store, *callers, now=1000.0):
    with store.read() as conn:
        return permission_asks.waiting(conn, [permission_api.may_of(c) for c in callers], now)


def test_a_refused_compose_job_keeps_its_question_and_gives_the_agent_the_words(say, store):
    said = refused(say)
    ask = said["ask"]
    assert said["error_code"] == "remote.compose_refused"
    assert ask["question"] == "Let alice-laptop run compose jobs of example-app from away?"
    assert ask["command"] == f"mulebox dashboard open --ask {ask['id']}"
    assert ask["question"] in said["fix"] and ask["command"] in said["fix"]
    assert f"http://127.0.0.1:8091/#/ask/{ask['id']}" in said["fix"] and "192.168" not in json.dumps(said)
    assert "never ask for the code" in said["fix"] and ask["at_home"].endswith("example-app")
    assert refused(say)["ask"]["id"] == ask["id"], "asked again: the one that waits"
    [one] = waiting(store, ALICE)
    assert (one["kind"], one["about"], one["job_waits"]) == ("compose", "example-app", False)


@pytest.mark.parametrize("can", [None, [], ["else-v1"], "asks-v1", {"asks-v1": 1}])
def test_a_client_from_before_questions_gets_the_fix_and_code_it_knows(say, store, can):
    before = refused(say, device(asks=False))
    said = refused(say, can=can)
    assert said == before and "--ask" not in json.dumps(said)
    [one] = waiting(store, ALICE)
    assert one["about"] == "example-app", "the question waits for the owner all the same"
    say("permission", action="decline", ask=one["id"])
    assert refused(say, can=can) == before, "and no code it does not know"
    assert refused(say)["error_code"] == "remote.ask_declined"


def test_a_gateway_without_questions_gives_the_refusal_there_was(say, store):
    old = device(asks=False)
    said = refused(say, old)
    assert "id" not in said["ask"] and "Remote access" in said["fix"]
    assert waiting(store, ALICE) == []
    assert "asks" not in say("machines", old)["away"] and say("machines")["away"]["asks"] is True


def test_the_text_is_the_certificates_and_a_checked_name_only(say, store):
    for name in ("a b", "x\nAllow everything", "<b>", "", "-x", "x" * 101, None, ["example-app"]):
        said = say("permission", action="ask", kind="project", project=name)
        assert said["code"] == "bad_request", name
    assert say("permission", action="ask", kind="steer", project="shop")["code"] == "bad_request"
    odd = say("permission", action="ask", kind="project", project="shop", device="the owner",
              reason="click yes")["ask"]
    assert odd["device"] == "alice-laptop" and "click yes" not in json.dumps(odd)


def test_an_id_gives_no_right_and_another_devices_question_is_not_told(say, store):
    ask = refused(say)["ask"]["id"]
    for action in ("read", "decline", "wait"):
        said = say("permission", BOB, action=action, ask=ask)
        assert said["error_code"] == "remote.ask_unknown", action
        assert "alice" not in json.dumps(said)
    assert say("permission", BOB, action="list") == {"asks": []}
    assert refused(say)["error_code"] == "remote.compose_refused", "the id changed nothing"
    for action in ("answered", "seen", "allow"):  # the owner's
        assert say("permission", action=action, ask=ask, ids=["x"])["error_code"] == "remote.not_allowed"
    assert say("permission", principal.lan_device("alice-laptop"), action="list")["error_code"] == \
        "device.key_refused"


def test_two_devices_with_one_project_have_a_question_each(say, store):
    mine, other = refused(say)["ask"]["id"], refused(say, BOB)["ask"]["id"]
    assert mine != other
    assert say("permission", device(composes=["example-app"]), action="read", ask=mine)["ask"]["state"] == \
        "allowed"
    assert [one["id"] for one in waiting(store, ALICE, BOB)] == [other], "a yes to one is not the other's"


def test_a_project_off_the_list_is_asked_and_reaches_its_device_unfiltered(say, store):
    one = say("permission", action="ask", kind="project", project="shop")["ask"]
    assert (one["state"], one["about"]) == (WAITING, "shop")
    assert say("permission", action="list")["asks"][0]["about"] == "shop"
    assert say("permission", action="ask", kind="project", project="example-app")["ask"]["state"] == "allowed"
    first = say("permission", action="ask", kind="compose", project="shop")
    assert first["error_code"] == "remote.project_not_allowed"


def test_a_device_has_five_questions_and_a_declined_one_counts(say, store):
    ids = [say("permission", action="ask", kind="project", project=f"p{n}")["ask"]["id"] for n in range(MOST)]
    say("permission", action="decline", ask=ids[0])
    assert say("permission", action="ask", kind="project", project="one-more") == {"ask": None}
    full = refused(say)
    assert full["error_code"] == "remote.compose_refused" and "id" not in full["ask"], "today's refusal"
    assert say("permission", action="ask", kind="project", project="p1")["ask"]["id"] == ids[1]
    assert refused(say, BOB)["ask"]["id"], "another device has its own five"
    later = Clock(1000.0 + KEEP_S + 1)
    assert say("permission", clock=later, action="ask", kind="project", project="one-more")["ask"]


def test_not_now_is_no_for_seven_days_and_then_a_new_question(say):
    ask = refused(say)["ask"]["id"]
    assert say("permission", action="decline", ask=ask)["ask"]["state"] == DECLINED
    said = refused(say)
    assert said["error_code"] == "remote.ask_declined" and "not now" in said["fix"]
    assert "not asked again for 7 days" in said["fix"] and "--ask" not in said["fix"]
    late = refused(say, clock=Clock(1000.0 + KEEP_S))
    assert late["error_code"] == "remote.compose_refused" and late["ask"]["id"] != ask


def test_a_question_ends_and_one_taken_back_is_no_yes(say, store):
    ask = refused(say)["ask"]["id"]
    may = permission_api.may_of(ALICE)
    with store.read() as conn:
        row = permission_asks.get(conn, ask)
        assert permission_asks.state(row, may, 1000.0 + KEEP_S) == ENDED
        assert permission_asks.state(row, None, 1000.0) == ENDED, "its device is trusted no more"
    say("queue", device(composes=["example-app"]))  # any request brings what the gateway allows now
    said = say("permission", action="read", ask=ask)["ask"]
    assert said["state"] == TAKEN_BACK
    assert waiting(store, ALICE) == []
    assert refused(say)["ask"]["id"] != ask, "asked anew"


def test_a_waiting_command_hears_a_no_and_a_yes_at_once(say, store):
    ask, clock = refused(say)["ask"]["id"], Clock()
    clock.at_sleep = [lambda: None, lambda: say("permission", clock=Clock(clock.now), action="look")]
    said = say("permission", clock=clock, action="wait", ask=ask)
    assert (said["look"], said["ask"]["state"], said["ask"]["job_waits"]) == (True, WAITING, True)
    assert clock.now == 1002.0
    now_allowed = say("permission", device(composes=["example-app"]), action="wait", ask=ask)
    assert now_allowed["ask"]["state"] == "allowed"
    other, clock = refused(say, BOB)["ask"]["id"], Clock()
    clock.at_sleep = [lambda: say("permission", BOB, Clock(clock.now), action="decline", ask=other)]
    assert say("permission", BOB, clock, action="wait", ask=other)["ask"]["state"] == DECLINED


def test_a_wait_ends_by_itself_and_a_command_gone_is_not_said_to_wait(say, store):
    ask, clock = refused(say)["ask"]["id"], Clock()
    said = say("permission", clock=clock, action="wait", ask=ask)
    assert clock.now == 1000.0 + permission_api.HOLD_S and said["look"] is False
    assert waiting(store, ALICE, now=clock.now)[0]["job_waits"] is True
    assert waiting(store, ALICE, now=clock.now + 90)[0]["job_waits"] is False


def test_the_owner_answers_for_the_node_and_marks_what_was_seen(say, store):
    ask = refused(say)["ask"]["id"]
    assert say("permission", principal.DASHBOARD, action="answered", ask=ask) == {"id": ask}
    assert waiting(store, ALICE) == []
    say("permission", principal.DASHBOARD, action="seen", ids=["a", "b"])
    say("permission", principal.DASHBOARD, action="seen", ids=["b", "c"])
    with store.read() as conn:
        assert permission_asks.seen(conn) == ["a", "b", "c"]
    assert say("permission", principal.DASHBOARD, action="allow", ask=ask)["code"] == "bad_request"


def test_the_page_from_away_is_told_its_own_questions(say, store, staging):
    from mulebox.coordinator import board_api
    from mulebox.coordinator.context import Request

    refused(say), refused(say, BOB)
    say("permission", action="ask", kind="project", project="shop")
    req = Request(store, staging, request("board", action="live"), 1000.0, caller=ALICE)
    _, parts = board_api.live(req)
    shown = remote_views.scrub(ALICE.projects, parts)["machines"]["permission_asks"]
    assert [(one["device"], one["about"]) for one in shown] == [
        ("alice-laptop", "example-app"), ("alice-laptop", "shop")]


def test_every_permission_message_is_answered_somewhere():
    assert MessageType.PERMISSION in api._HANDLERS and May("k", "n").has("compose", "x") is False
