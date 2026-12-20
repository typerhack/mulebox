"""Where the node's jobs pull images from (coordinator/image_sources.py, M16.17)."""

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import image_sources, principal
from mulebox.coordinator.context import Request
from mulebox.coordinator.errors import BadRequest

from .helpers import claimed
from .test_attendance import T0, call


def mirrors(store, staging, **body):
    reply = call(store, staging, "mirrors", T0 + 50, **body)
    assert reply.type is MessageType.MIRRORS_OK, reply.body
    return reply.body


def test_docker_hub_alone_until_changed_and_then_in_the_owner_s_order(store, staging):
    assert mirrors(store, staging)["node"] == ["docker.io"]
    mirrors(store, staging, action="add", source="m1.example.com", by={"agent": "Claude Code"})
    found = mirrors(store, staging, action="add", source="https://M2.example.com", at=1)
    assert found["node"] == ["m2.example.com", "docker.io", "m1.example.com"]
    found = mirrors(store, staging, action="move", source="docker.io", at=1)
    assert found["node"] == ["docker.io", "m2.example.com", "m1.example.com"]
    found = mirrors(store, staging, action="remove", source="m2.example.com")
    assert found["node"] == ["docker.io", "m1.example.com"] and found["node_set"]
    assert found["changes"][-1]["by"] == {"agent": "Claude Code"}
    assert mirrors(store, staging, action="clear")["node"] == ["docker.io"]


def test_a_project_s_own_list_goes_first(store, staging):
    mirrors(store, staging, action="set", sources=["docker.io", "node.example.com"])
    found = mirrors(store, staging, project="example-app", action="add",
                    source="billing.example.com")
    assert found["own"] == ["billing.example.com"]
    assert found["order"] == ["billing.example.com", "docker.io", "node.example.com"]
    found = mirrors(store, staging, project="example-app", action="clear")
    assert found["own"] is None and found["order"] == ["docker.io", "node.example.com"]


def test_what_is_not_a_source_or_a_change_is_refused(store, staging):
    for body in ({"action": "add", "source": "http://m.example.com"},
                 {"action": "remove", "source": "docker.io"},  # the last source
                 {"action": "remove", "source": "m.example.com"},  # not there
                 {"action": "add", "source": "docker.io"},  # there already
                 {"action": "maybe"}):
        assert call(store, staging, "mirrors", T0, **body).type is MessageType.ERROR, body
    assert mirrors(store, staging)["node"] == ["docker.io"]


def test_a_claimed_job_carries_its_order_only_when_there_is_a_mirror(store, staging):
    assert "image_sources" not in claimed(store, staging, T0)
    mirrors(store, staging, action="add", source="m.example.com")
    assert claimed(store, staging, T0 + 1)["image_sources"] == ["docker.io", "m.example.com"]


def test_an_agent_on_a_dev_machine_may_change_every_node_s_list(store, staging):
    device = principal.lan_device("alice-dev", "key-1")
    msg = Message(MessageType.MIRRORS, "r", {"action": "add", "source": "m.example.com"})
    found = image_sources.handle(Request(store, staging, msg, T0, caller=device)).body
    assert found["node"] == ["docker.io", "m.example.com"]
    assert found["changes"][0]["origin"].startswith("device")
    principal.check(store, device, msg)  # a lan device's key may send it
    away = principal.device("phone", frozenset({"example-app"}), 5)
    with pytest.raises(BadRequest):
        principal.check(store, away, msg)  # a device from away may not


def test_the_error_is_mirrors_invalid(store, staging):
    msg = Message(MessageType.MIRRORS, "r", {"action": "add", "source": "nope"})
    with pytest.raises(BadRequest) as raised:
        image_sources.handle(Request(store, staging, msg, T0))
    assert raised.value.error_code == "mirrors.invalid"


def test_a_change_made_from_an_old_list_is_refused_not_written_over(store, staging):
    mirrors(store, staging, action="add", source="m1.example.com", by={"agent": "Claude Code"})
    reply = call(store, staging, "mirrors", T0 + 60, action="set", base=["docker.io"],
                 sources=["docker.io", "m2.example.com"])
    assert reply.type is MessageType.ERROR and reply.body["code"] == "conflict"
    assert "changed meanwhile by Claude Code" in reply.body["message"]
    assert mirrors(store, staging)["node"] == ["docker.io", "m1.example.com"]
    found = mirrors(store, staging, action="set", base=["docker.io", "m1.example.com"],
                    sources=["m1.example.com", "docker.io"])
    assert found["node"] == ["m1.example.com", "docker.io"]
    found = mirrors(store, staging, project="example-app", action="set", base=[],
                    sources=["m3.example.com"])
    assert found["own"] == ["m3.example.com"]


@pytest.mark.parametrize("name", ["   ", " example-app"])
def test_a_project_name_with_blanks_around_it_is_refused(store, staging, name):
    reply = call(store, staging, "mirrors", T0 + 60, project=name, action="clear")
    assert reply.type is MessageType.ERROR and reply.body["code"] == "bad_request"
