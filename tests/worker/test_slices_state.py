"""Whether jobs go in slots, said once when they cannot, and the machine report's `slices`."""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from mulebox.common.config import NodeConfig
from mulebox.worker.slices_client import SlicesError, SlicesUnavailable
from mulebox.worker.slices_state import RECHECK_S, SliceState

NODE = NodeConfig(name="build-1", roots={}, roles=("worker",))
ON = dataclasses.replace(NODE, slices=True, slice_weight=70)


class FakeClient:
    path = Path("/run/mulebox-slices/socket")

    def __init__(self, hello=None, error=None) -> None:
        self.hellos, self.shares = 0, []
        self.answer = hello or {"version": "1.2.3", "protocols": [1]}
        self.error = error

    def hello(self):
        self.hellos += 1
        if self.error is not None:
            raise self.error
        return self.answer

    def share(self, weight):
        self.shares.append(weight)
        return {}


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_used_when_on_and_protocol_1_is_spoken():
    state = SliceState(FakeClient())
    assert state.usable(ON)
    assert state.report(ON) == {"setting": True, "state": "on", "why": None,
                                "version": "1.2.3", "weight": 70}


def test_off_in_node_toml_is_off_but_an_installed_service_is_named():
    state = SliceState(FakeClient())
    assert not state.usable(NODE)
    assert state.report(NODE) == {"setting": False, "state": "off", "why": None,
                                  "version": "1.2.3", "weight": 50}


def test_no_service_is_said_once_and_asked_again_later(caplog):
    clock = Clock()
    client = FakeClient(error=SlicesUnavailable("gone"))
    state = SliceState(client, clock)
    with caplog.at_level(logging.WARNING, logger="mulebox.worker.slices"):
        assert not state.usable(ON) and not state.usable(ON)
    assert caplog.text.count("not used: no service at /run/mulebox-slices/socket") == 1
    assert state.report(ON)["state"] == "unavailable"
    assert state.report(ON)["why"] == "no service at /run/mulebox-slices/socket"
    assert client.hellos == 1
    client.error, clock.now = None, RECHECK_S
    assert state.usable(ON) and client.hellos == 2


def test_no_protocol_in_common_and_a_refused_user():
    old = SliceState(FakeClient(hello={"version": "9.0.0", "protocols": [2]}))
    assert not old.usable(ON) and old.report(ON)["why"] == "protocol 1 not offered"
    refused = SliceState(FakeClient(error=SlicesError("no", "slices.not_owner",
                                                      "slices.not_owner")))
    assert not refused.usable(ON) and refused.report(ON)["why"] == "the service refused this user"


def test_a_lost_service_is_asked_again_before_use():
    clock = Clock()
    client = FakeClient()
    state = SliceState(client, clock)
    assert state.usable(ON)
    state.lost(SlicesUnavailable("gone"))
    assert not state.usable(ON)


def test_the_weight_is_set_once_and_again_when_it_changes():
    client = FakeClient()
    state = SliceState(client)
    state.sync_share(ON)
    state.sync_share(ON)
    state.sync_share(dataclasses.replace(ON, slice_weight=100))
    assert client.shares == [70, 100]
    state.sync_share(NODE)  # off: nothing set
    assert client.shares == [70, 100]


def test_a_node_with_no_service_client_is_not_linux():
    state = SliceState(None)
    assert not state.usable(ON)
    assert state.report(ON)["why"] == "slices are for Linux nodes"
    assert state.report(NODE)["state"] == "off"
