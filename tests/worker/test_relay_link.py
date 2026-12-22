"""The worker's link through the relay, with a stand-in for `mulebox-link`; the real one, relay and
gateway are in tests/coordinator/test_far_node_e2e.py."""

import stat
import threading
import time

import pytest

from mulebox.common import config, relay_call
from mulebox.common.protocol import Message, MessageType, encode
from mulebox.worker import relay_link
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


def left(tmp_path):
    folder = tmp_path / "staging" / "relay"
    return list(folder.iterdir()) if folder.exists() else []


def test_a_job_that_ended_stops_its_download(made, tmp_path):
    link, errors = made("printf half; exec sleep 30\n"), []
    ahead = link.expect("job-1")
    load = link._loads["job-1"]

    def run():
        try:
            ahead()
        except LinkError as exc:
            errors.append(exc)
    thread = threading.Thread(target=run)
    thread.start()
    while load.proc is None:
        time.sleep(0.01)
    link.drop("job-1")
    thread.join(5)
    assert errors and not thread.is_alive() and not left(tmp_path)


def test_a_job_that_ended_before_its_download_began_downloads_nothing(made, tmp_path):
    """Cancelled while its toolchain installed; claimed again, it downloads as any other."""
    link = made(f"echo x >> {tmp_path}/runs; printf snapshot\n")
    ahead = link.expect("job-1")
    link.drop("job-1")
    again = link.expect("job-1")
    with pytest.raises(LinkError, match="not wanted"):
        ahead()
    assert not (tmp_path / "runs").exists() and not left(tmp_path)
    again()
    link.fetch_snapshot("job-1", tmp_path / "got")
    assert (tmp_path / "got").read_bytes() == b"snapshot"
    assert (tmp_path / "runs").read_text() == "x\n", "downloaded once"


@pytest.mark.parametrize("words, kind", [
    ("sends too much [remote.limit]", relay_call.RelayRefused),
    ("no relay [relay.unreachable]", LinkError)])
def test_a_refused_upload_ends_and_a_lost_line_is_tried_again(made, tmp_path, monkeypatch, words,
                                                              kind):
    monkeypatch.setattr(relay_link, "REFUSED_FOR_S", 1.5)
    monkeypatch.setattr(relay_link, "REFUSED_WAIT_S", 1.6)
    link = made(f'echo x >> {tmp_path}/runs; cat >/dev/null; echo "mulebox-link: {words}" >&2; '
                "exit 3\n")
    (tmp_path / "pack").write_bytes(b"files")
    with pytest.raises(kind) as raised:
        link.upload_files("job-1", tmp_path / "pack", "a" * 64)
    assert isinstance(raised.value, LinkError) is (kind is LinkError)
    assert len((tmp_path / "runs").read_text().split()) == (1 if kind is LinkError else 2)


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
    fake_link.expect = lambda job_id: lambda: go.wait(20)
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
