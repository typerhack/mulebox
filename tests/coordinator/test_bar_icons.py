"""Where each machine's icon stands, as machines say it (coordinator/bar_icons.py, M31.6)."""

import pytest

from mulebox.common.protocol import Message, MessageType
from mulebox.coordinator import bar_icons, principal

from .test_api import T0, call
from .test_health import claim

ON = {"os": "linux", "state": "on", "notify": True}
MAC = {"os": "macos", "state": "for-good", "notify": None}


def says(client="mac-1", **more):
    return {"client": client, "version": "1.192.0", "skill": "current", **more}


def rows(store, now=T0 + 1):
    with store.read() as conn:
        return {row["name"]: row for row in bar_icons.listing(conn, now)}


def test_a_dev_machine_says_it_with_any_request_and_a_change_counts_at_once(store, staging):
    call(store, staging, "queue", now=T0, dev_machine=says(icon=MAC))
    found = rows(store)["mac-1"]
    assert (found["state"], found["os"], found["node"], found["version"]) == (
        "for-good", "macos", False, "1.192.0")
    call(store, staging, "queue", now=T0 + 1, dev_machine=says(icon={**MAC, "state": "on"}))
    assert rows(store)["mac-1"]["state"] == "on"


@pytest.mark.parametrize("icon", [None, "on", {}, {"state": "on"}, {"os": "linux", "state": "lost"},
                                  {"os": ["linux"], "state": "on"}, {"os": "linux", "state": {}}])
def test_an_older_client_or_a_bad_value_is_not_known_and_refuses_nothing(store, staging, icon):
    reply = call(store, staging, "queue", now=T0, dev_machine=says(icon=icon))
    assert reply.type is MessageType.QUEUE_OK
    call(store, staging, "queue", now=T0, dev_machine=says("mac-2"))
    assert {row["state"] for row in rows(store).values()} == {"unknown"} and len(rows(store)) == 2


def test_a_node_with_a_desktop_is_listed_and_a_server_is_not(store, staging):
    claim(store, staging, worker="build-1", icon=ON)
    claim(store, staging, worker="build-2")
    found = rows(store)
    assert list(found) == ["build-1"] and found["build-1"]["notify"] is True and found["build-1"]["node"]
    # A machine that is both is the node; one whose desktop went, or an older worker, drops out.
    call(store, staging, "queue", now=T0, dev_machine=says("build-1", icon=MAC))
    assert rows(store)["build-1"]["state"] == "on"
    claim(store, staging, worker="build-1", icon={"os": "linux", "state": 3})
    assert rows(store)["build-1"]["node"] is False


@pytest.mark.parametrize("who", [principal.worker("build-2"), principal.far_worker("far-1", frozenset())])
def test_a_node_speaks_for_no_dev_machine(who):
    said = principal.stamp(who, Message(
        type=MessageType.QUEUE, request_id="r-1", body={"client": "x", "dev_machine": says(icon=MAC)}))
    assert said.body == {"client": "x"}


def test_a_far_nodes_word_is_not_kept(store, staging):
    claim(store, staging, worker="far-1")
    with store.write() as conn:
        bar_icons.save(conn, "far-1", {"icon": ON}, says=False)
    assert rows(store) == {}
