"""A question answered on the dev machine's own page, away from home (dashboard/away/permission.py; M36.5)."""

import pytest

from mulebox.client.remote import CoordinatorError
from mulebox.common.protocol import Message, MessageType
from mulebox.common.relay_call import RelayRefused
from mulebox.dashboard.away import door as doors

from .test_server import _from_page as changing
from .test_server import run  # noqa: F401

ASK = "ask-0123456789ab"


class Asks:
    """The node behind the page: one question, and the gateway's answer to a change."""

    def __init__(self, node, kind="compose"):
        self.one = {"id": ASK, "kind": kind, "about": "example-app", "device": "alice-laptop",
                    "state": "waiting", "job_waits": True}
        self.did, self.refuse, self.plain = [], None, node.call
        node.call = self.call

    def call(self, msg):
        body = dict(msg.body)
        if msg.type is MessageType.REMOTE_CHANGE:
            self.did.append(body)
            if self.refuse:
                raise self.refuse
            return Message(MessageType.REMOTE_CHANGE_OK, "r-1", {"change": body["change"], "changed": True, "ends": False})
        if msg.type is not MessageType.PERMISSION:
            return self.plain(msg)
        self.did.append(body)
        if body["action"] == "look":
            return Message(MessageType.PERMISSION_OK, "r-1", {})
        if body["ask"] != ASK:
            raise CoordinatorError("coordinator: there is no such question", "bad_request",
                                   error_code="remote.ask_unknown")
        if body["action"] == "decline":
            self.one["state"] = "declined"
        return Message(MessageType.PERMISSION_OK, "r-1", {"ask": dict(self.one)})


async def answer(client, **body):
    reply = await client.post("/api/permission", json=body, headers=changing(client))
    return reply.status, await reply.json() if "json" in reply.headers["Content-Type"] else await reply.text()


@pytest.mark.parametrize("kind, change", [("compose", "compose_on"), ("project", "project_add")])
def test_a_yes_makes_the_one_change_the_question_is_and_wakes_the_command(run, kind, change):  # noqa: F811
    async def scene(client):
        asks = Asks(client.node, kind)
        read = await client.get("/api/permission", params={"id": ASK})
        assert (await read.json())["state"] == "waiting"
        status, said = await answer(client, id=ASK, answer="allow", code="123456")
        assert (status, said["state"], said["job_waits"]) == (200, "allowed", True)
        assert asks.did[-2:] == [{"change": change, "project": "example-app", "code": "123456"},
                                 {"action": "look"}]
    run(scene)


def test_what_the_page_says_beside_the_id_is_refused_and_another_devices_is_not_found(run):  # noqa: F811
    async def scene(client):
        asks = Asks(client.node)
        for body in ({"id": ASK, "answer": "allow", "code": "123456", "project": "shop"},
                     {"id": ASK, "answer": "allow", "code": "1"}, {"id": ASK, "answer": "maybe"},
                     {"id": ASK, "answer": "not_now", "code": "123456"}):
            assert (await answer(client, **body))[0] == 400
        assert (await answer(client, id="ask-ffffffffffff", answer="allow", code="123456"))[0] == 404
        assert not [did for did in asks.did if "change" in did]
        reply = await client.post("/api/permission", json={"id": ASK, "answer": "not_now"})
        assert reply.status == 403, "only from this page"
    run(scene)


def test_a_wrong_code_allows_nothing_and_not_now_asks_none(run):  # noqa: F811
    async def scene(client):
        asks = Asks(client.node)
        asks.refuse = RelayRefused("through the relay: that code is wrong", error_code="remote.code_wrong")
        status, said = await answer(client, id=ASK, answer="allow", code="000000")
        assert (status, said) == (409, {"error": "remote.code_wrong", "message": "that code is wrong"})
        assert {"action": "look"} not in asks.did
        assert (await answer(client, id=ASK, answer="not_now"))[1]["state"] == "declined"
        changes = len([did for did in asks.did if "change" in did])
        status, said = await answer(client, id=ASK, answer="allow", code="123456")
        assert said["state"] == "declined" and len([d for d in asks.did if "change" in d]) == changes
    run(scene)


def test_the_way_in_leads_to_the_question(run):  # noqa: F811
    async def scene(client):
        for ask, status in ((ASK, 303), ("ask-x", 404)):
            reply = await client.get("/open", params={"pass": doors.new_pass("secret"), "ask": ask},
                                     allow_redirects=False)
            assert reply.status == status
            if status == 303:
                assert reply.headers["Location"].endswith(f"&ask={ASK}")
    run(scene)
