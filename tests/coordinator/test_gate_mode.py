"""Smart or standard CI, the owner's switch (coordinator/gate_mode.py, M34.7)."""

from mulebox.common.protocol import MessageType

from .test_attendance import T0, call
from .test_passed import TREE, ask, ran


def gate(store, staging, **body):
    reply = call(store, staging, "gate", T0 + 50, **body)
    assert reply.type is MessageType.GATE_OK, reply.body
    return reply.body


def test_smart_by_default_and_the_projects_setting_wins(store, staging):
    assert gate(store, staging, project="example-app")["mode"] == "smart"
    assert gate(store, staging, default=True, action="standard")["from"] == "node default"
    assert gate(store, staging, project="example-app")["mode"] == "standard"
    found = gate(store, staging, project="example-app", action="smart",
                 by={"agent": "Claude Code"})
    assert (found["mode"], found["from"]) == ("smart", "project")
    assert found["changes"][0]["by"] == {"agent": "Claude Code"}
    assert gate(store, staging, project="example-app", action="clear")["mode"] == "standard"


def test_standard_answers_no_and_records_nothing(store, staging):
    ran(store, staging)
    assert ask(store, staging)["passed"] is True
    gate(store, staging, project="example-app", action="standard")
    found = ask(store, staging)
    assert found["passed"] is False and "standard CI" in found["why"]
    with store.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM gate_answers").fetchone()[0] == 1


def test_a_wrong_action_is_refused(store, staging):
    assert call(store, staging, "gate", T0, project="example-app",
                action="maybe").type is MessageType.ERROR
    assert call(store, staging, "gate", T0, default=True,
                action="clear").type is MessageType.ERROR


def test_only_the_owner_changes_the_nodes_default(store, staging):
    from mulebox.coordinator import principal
    from mulebox.coordinator.context import Request
    from mulebox.coordinator import gate_mode
    from mulebox.coordinator.errors import BadRequest
    from mulebox.common.protocol import Message
    import pytest
    device = principal.lan_device("alice-dev", "key-1")
    msg = Message(MessageType.GATE, "r", {"default": True, "action": "smart"})
    with pytest.raises(BadRequest) as raised:
        gate_mode.handle(Request(store, staging, msg, T0, caller=device))
    assert raised.value.error_code == "gate.owner_only"
    own = Message(MessageType.GATE, "r", {"project": "example-app", "action": "standard"})
    assert gate_mode.handle(Request(store, staging, own, T0, caller=device)).body["mode"] == "standard"
