"""`mulebox status` with no job: this machine, and a dev machine's node, whatever does not answer."""

import json
import time

import pytest

from mulebox.common.errors import MuleboxError
from mulebox.power import status
from mulebox.power.processes import Process

from .test_node_off import Far

KEYS = {"machine", "services", "runners", "icon", "processes", "memory", "queue", "unreachable", "remote"}


class Node:
    """`Remote` as far as it is asked here."""

    def __init__(self, body, relay=False) -> None:
        self.body, self.route = body, type("Route", (), {"relay": relay})()

    def call(self, msg):
        assert msg.body["bar"] and msg.body["away"]
        return type("Reply", (), {"body": self.body})()


@pytest.fixture
def answers(monkeypatch):
    def set_(body, **how):
        def connect(config):
            assert config.connect_timeout_s <= status.CONNECT_S
            if isinstance(body, Exception):
                raise body
            return Node(body, **how)
        monkeypatch.setattr("mulebox.client.remote.Remote", connect)
    return set_


def body(**more):
    return {"jobs": [{"job_id": "job-1", "state": "running"}, {"job_id": "job-2", "state": "queued"},
                     {"job_id": "job-3", "state": "queued"}],
            "bar": {"version": "1.2.3", "workers": [
                {"worker": "build-1", "online": True, "draining": False, "busy": 1, "slots": 2}]}, **more}


def test_a_node_says_what_runs_with_its_memory_on_and_off(home, typed):
    home.node()
    home.runner("app-1")
    home.running()
    home.waits()
    home.listed = [Process(3, 1, 40_000_000, "worker"), Process(4, 0, 2_000_000, "mulebox-slices")]
    code, out, _ = typed("status")
    assert code == 0 and "on build-1 (node with the queue): on" in out
    assert "services: coordinator running, dashboard running, worker running" in out
    assert "GitHub runners: app-1 running" in out and "about 40.0 MB of memory" in out
    assert "the queue, on this machine: 1 running, 1 waiting" in out
    typed("off", "--now", "--reason", "moving house")
    code, out, _ = typed("status")
    assert code == 0 and 'off since' in out and 'by alice' in out and '"moving house"' in out
    assert "turn it on: mulebox on" in out and "worker stopped" in out


def test_json_has_one_shape_on_a_dev_machine_and_a_node(home, typed, answers):
    home.dev()
    answers(body())
    said = json.loads(typed("status", "--json")[1])
    assert set(said) == KEYS and said["machine"]["state"] == "on" and said["machine"]["since"] is None
    assert said["machine"]["roles"] == ["dev"] and said["services"] == {}
    assert {k: said["queue"][k] for k in ("reached", "node", "running", "waiting", "off")} == {
        "reached": "home", "node": "build-1", "running": 1, "waiting": 2, "off": None}
    home.node()
    said = json.loads(typed("status", "--json")[1])
    assert set(said) == KEYS and said["machine"]["roles"] == ["dev", "coordinator", "worker"]
    assert said["queue"]["reached"] == "here"


def test_a_dev_machine_says_that_its_node_is_off(home, typed, answers):
    home.dev()
    answers(body(off={"state": "off", "since": 1000.0, "by": {"person": "bob"}, "why": "a new disk"}))
    code, out, _ = typed("status")
    assert code == 0 and "node build-1: mulebox is off since" in out and "2 waiting" in out


def test_a_node_out_of_reach_is_an_answer_not_an_error(home, typed, answers):
    home.dev()
    answers(MuleboxError("cannot connect to build-1"))
    code, out, err = typed("status")
    assert (code, err) == (0, "") and "the queue: not reached: cannot connect to build-1" in out


def test_it_never_waits_longer_than_its_limit(home, typed, monkeypatch):
    home.dev()
    monkeypatch.setattr(status, "WAIT_S", 0.05)
    monkeypatch.setattr(status, "asked", lambda config: time.sleep(5))
    began = time.monotonic()
    code, out, _ = typed("status")
    assert code == 0 and "gave no answer" in out and time.monotonic() - began < 2


AN_HOUR = time.time() + 3600
SOON = time.strftime("%H:%M", time.localtime(AN_HOUR))


@pytest.mark.parametrize("bar, said", [
    ({"away_until": AN_HOUR}, f"on until {SOON}"),  # an older node: the end alone
    ({"away_open": True, "away_until": AN_HOUR}, f"on until {SOON}"),
    ({"away_open": True, "away_until": None}, "on until it is turned off"),
    ({"away_open": False, "away_until": None}, "off"), ({"away_until": None}, "off"), ({}, "not known")],
    ids=["older-node", "until", "no-end", "shut", "shut-older", "silent"])  # a name with the minute in it differs
def test_the_relay_and_away_mode_are_said_once_set_up(home, typed, answers, monkeypatch, bar, said):
    home.dev()
    monkeypatch.setattr("mulebox.client.remote_state.read", lambda: {"device": "alice-mac"})
    monkeypatch.setattr("mulebox.client.relays.vps", lambda given, relay: "vps")
    monkeypatch.setattr("mulebox.client.away.relay_state", lambda vps, run=None: "on")
    found = body()
    found["bar"].update(bar)
    answers(found, relay=True)
    _, out, _ = typed("status")
    assert "reached through the relay" in out and f"away mode: {said}" in out and "relay: on" in out


def test_a_job_and_the_bar_keep_their_own_way(home, typed):
    home.dev()
    code, _, err = typed("status", "--follow")
    assert code == 2 and "--follow" in err and "--bar" in err


def test_a_worker_whose_coordinator_never_answers_is_told_in_time_too(home, typed, monkeypatch):
    home.node('["worker"]', 'coordinator = "pc"')
    slow = type("Slow", (), {"call": lambda self, msg: time.sleep(5) or Far({}).call(msg)})
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: slow())
    monkeypatch.setattr(status, "WAIT_S", 0.3)
    real = home.manager.state
    monkeypatch.setattr(home.manager, "state", lambda name: time.sleep(5) if name == "worker" else real(name))
    monkeypatch.setattr("mulebox.power.processes.listing", lambda *a, **k: time.sleep(5))
    began = time.monotonic()
    code, out, _ = typed("status")
    assert code == 0 and time.monotonic() - began < 2
    assert "could not be asked for the queue" in out and "services: worker unknown" in out
    assert "running here: not known" in out


def test_a_worker_says_that_the_node_with_the_queue_is_off(home, typed, monkeypatch):
    home.node('["worker"]', 'coordinator = "pc"')
    mark = {"state": "off", "since": 1000.0, "by": {"person": "bob"}, "why": "a new disk", "node": "pc"}
    monkeypatch.setattr("mulebox.worker.commands.open_link", lambda node, paths: Far({"queue": {"jobs": [], "off": mark}}))
    assert "node pc: mulebox is off since" in typed("status")[1]
    assert json.loads(typed("status", "--json")[1])["queue"]["off"] == mark
