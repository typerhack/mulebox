"""The worker's link through the relay, with a stand-in for `mulebox-link`; the real one, relay and
gateway are in tests/coordinator/test_far_node_e2e.py."""

import stat
import threading
import time

import pytest

from mulebox.common import config
from mulebox.common.protocol import Message, MessageType, encode
from mulebox.worker.agent import Agent
from mulebox.worker.executor import SubprocessExecutor
from mulebox.worker.link import LinkError, request
from mulebox.worker.relay_link import CLAIM_EVERY_S, Pace, RelayLink

from .fakes import claim_body


@pytest.fixture
def made(tmp_path):
    def make(script):
        program = tmp_path / "mulebox-link"
        program.write_text("#!/bin/sh\n" + script)
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
        return RelayLink(tmp_path / "far", tmp_path / "staging", str(program))
    return make


def test_a_call_and_an_error_reply_come_back_as_messages(made, tmp_path):
    reply = tmp_path / "reply"
    reply.write_bytes(encode(Message(MessageType.CLAIM_NONE, "req-1", {})))
    link = made(f'echo "$@" > {tmp_path}/said; cat > /dev/null; cat {reply}; exit 4\n')
    assert link.call(request(MessageType.STATUS, job_id="job-1")).type is MessageType.CLAIM_NONE
    assert (tmp_path / "said").read_text().split() == ["call", "--dir", str(tmp_path / "far"),
                                                       "rpc"]


def test_the_links_own_refusal_keeps_its_code(made):
    link = made('cat >/dev/null; echo "mulebox-link: switched off [remote.nodes_off]" >&2; exit 3\n')
    with pytest.raises(LinkError, match="switched off") as refused:
        link.call(request(MessageType.STATUS, job_id="job-1"))
    assert refused.value.error_code == "remote.nodes_off"


def test_a_snapshot_is_whole_or_an_error_and_leaves_nothing(made, tmp_path):
    made("printf snapshot\n").fetch_snapshot("job-1", tmp_path / "got")
    assert (tmp_path / "got").read_bytes() == b"snapshot"
    with pytest.raises(LinkError):
        made("printf half; exit 3\n").fetch_snapshot("job-2", tmp_path / "half")
    assert not (tmp_path / "half").exists()


def test_a_job_that_ended_stops_its_download(made, tmp_path):
    link, errors = made("printf half; exec sleep 30\n"), []

    def load():
        try:
            link.ahead("job-1")
        except LinkError as exc:
            errors.append(exc)
    thread = threading.Thread(target=load)
    thread.start()
    while not link._loading:
        time.sleep(0.01)
    link.drop("job-1")
    thread.join(5)
    assert errors and not thread.is_alive() and not list((tmp_path / "staging/relay").iterdir())


def test_the_worker_asks_seldom_and_at_once_when_a_job_ended():
    class Far:
        far = True
    pace = Pace(Far())
    assert pace.due("claim", 100, CLAIM_EVERY_S, (0, 0))
    assert not pace.due("claim", 101, CLAIM_EVERY_S, (0, 0))
    assert pace.due("claim", 101, CLAIM_EVERY_S, (1, 0)), "what it runs changed"
    assert pace.due("claim", 107, CLAIM_EVERY_S, (1, 0))
    assert Pace(object()).due("claim", 0, CLAIM_EVERY_S) and Pace(object()).due("claim", 0, 5)


def test_a_slow_snapshot_never_holds_up_the_heartbeats(node, fake_link, paths):
    """The lease is 120 s: a download over a home line takes longer than that."""
    go = threading.Event()
    fake_link.far, fake_link.drop = True, lambda job_id: None
    fake_link.ahead = lambda job_id: go.wait(20)
    now = [1_000_000.0]
    agent = Agent(node, fake_link, SubprocessExecutor(grace_s=0.5), paths, clock=lambda: now[0])
    fake_link.claims.append(claim_body(["true"]))
    agent.step()
    assert agent.active
    for _ in range(3):
        now[0] += 60
        started = time.monotonic()
        agent.step()
        assert time.monotonic() - started < 5
    assert agent.active and len([m for m in fake_link.sent
                                 if m.type is MessageType.HEARTBEAT]) >= 3
    go.set()
    end = time.monotonic() + 20
    while agent.active and time.monotonic() < end:
        now[0] += 3
        agent.step()
        time.sleep(0.05)
    assert not agent.active


def test_node_toml_takes_the_relay_in_place_of_a_coordinator(tmp_path):
    roots = "\n".join(f'{n} = "/srv/{n}"' for n in ("jobs", "cache", "staging", "runners"))
    path = tmp_path / "node.toml"

    def load(extra, roles='["worker"]'):
        path.write_text(f'name = "office-1"\nroles = {roles}\n{extra}\n[roots]\n{roots}\n')
        return config.load_node_config(path)
    assert load("relay = true").relay
    for extra, roles in (('relay = true\ncoordinator = "build-1"', '["worker"]'),
                         ("relay = true", '["coordinator", "worker"]'), ("", '["worker"]')):
        with pytest.raises(config.ConfigError):
            load(extra, roles)
