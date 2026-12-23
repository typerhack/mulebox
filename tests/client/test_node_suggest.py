"""`mulebox nodes suggest`, and its answer with `nodes approve|decline <system>`, against the real
coordinator code."""

import pytest

from mulebox import cli
from mulebox.client import actor, node_order_commands
from mulebox.client.remote import CoordinatorError
from mulebox.common.protocol import MessageType
from mulebox.coordinator import api, principal
from tests.coordinator.conftest import root_map, staging, store  # noqa: F401 - fixtures
from tests.coordinator.test_node_choice import claim
from tests.coordinator.test_placement import KEY


@pytest.fixture
def run(store, staging, monkeypatch, capsys):  # noqa: F811
    for name in ("home-1", "home-2"):
        claim(store, staging, name, 9.0)

    class Remote:
        def __init__(self, caller):
            self.caller = caller

        def call(self, msg):
            principal.check(store, self.caller, msg)
            reply = api.handle(store, staging, msg, 50.0, caller=self.caller)
            if reply.type is MessageType.ERROR:
                raise CoordinatorError(reply.body["message"], reply.body["code"],
                                       error_code=reply.body.get("error_code"))
            return reply

    monkeypatch.setattr(node_order_commands, "connect",
                        lambda owner=False: Remote(principal.OWNER if owner else KEY))

    def go(*words, agent=None):
        monkeypatch.setattr(actor, "who", lambda: {"agent": agent} if agent else {"person": "alice"})
        code = cli.main(["nodes", *words])
        return code, capsys.readouterr()
    return go


def test_an_agent_suggests_and_the_owner_approves(run):
    code, said = run("suggest", "linux", "home-2", "1m", "home-1", "--why", "warm caches",
                     agent="Claude Code")
    assert code == 0 and 'suggested by Claude Code: home-2 1m home-1: "warm caches"' in said.out
    assert run("approve", "linux", agent="Claude Code")[0] != 0
    code, said = run("approve", "linux")
    assert code == 0 and "1. home-2" in said.out and "approved, in force" in said.out
    assert run("decline", "linux")[0] != 0  # nothing waits any more
