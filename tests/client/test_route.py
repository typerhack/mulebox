"""Which way a request reaches the coordinator (client/route.py)."""

from __future__ import annotations

import json
import socket

import pytest

from mulebox.client import route
from mulebox.common import ssh
from mulebox.common.relay_call import RelayRefused


@pytest.fixture
def home(tmp_path):
    folder = route.remote_dir(tmp_path)
    folder.mkdir(parents=True)
    (folder / "pairing.json").write_text(json.dumps({"node": "build-1"}))
    (folder / "relay.json").write_text("{}")
    link = tmp_path / ".mulebox" / "bin" / "mulebox-link"
    link.parent.mkdir(parents=True)
    link.write_text("#!/bin/sh\n")
    link.chmod(0o755)
    return tmp_path


@pytest.fixture(autouse=True)
def fresh_probe():
    route.answers_at_home.cache_clear()
    yield
    route.answers_at_home.cache_clear()


def _settings(monkeypatch, **found):
    monkeypatch.setattr(route.ssh_mux, "settings", lambda binary, target: found)


def test_an_owners_command_that_did_not_reach_home_says_it_works_only_there(home, monkeypatch):
    lost = ssh.SSHUnavailable("cannot reach build-1")
    assert route.home_only(lost, "build-1") is lost  # not paired: nothing more is known
    monkeypatch.setattr(route, "paired_with", lambda target: True)
    said = route.home_only(lost, "build-1")
    assert said.error_code == "node.unreachable" and "only at home" in said.fix


def test_not_paired_is_ssh_as_before(tmp_path):
    assert route.choose("build-1", {}, tmp_path) is route.SSH


def test_paired_with_another_node_is_ssh(home):
    assert route.choose("build-2", {}, home) is route.SSH


def test_a_node_that_answers_at_home_is_reached_over_ssh(home, monkeypatch):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    try:
        _settings(monkeypatch, hostname="127.0.0.1", port=str(listener.getsockname()[1]))
        assert route.choose("build-1", {}, home) is route.SSH
    finally:
        listener.close()


def test_a_node_that_does_not_answer_is_reached_through_the_relay(home, monkeypatch, capsys):
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens there now
    _settings(monkeypatch, hostname="127.0.0.1", port=str(port))
    chosen = route.choose("build-1", {}, home)
    assert chosen.relay and chosen.link.endswith("mulebox-link")
    assert "going through the relay" in capsys.readouterr().err


def test_a_jump_host_is_left_to_ssh(home, monkeypatch):
    _settings(monkeypatch, hostname="10.255.255.1", port="22", proxyjump="bastion")
    assert route.choose("build-1", {}, home) is route.SSH


def test_the_route_can_be_forced(home, tmp_path):
    assert route.choose("build-1", {"MULEBOX_ROUTE": "ssh"}, home) is route.SSH
    assert route.choose("build-1", {"MULEBOX_ROUTE": "relay"}, home).relay
    with pytest.raises(RelayRefused) as refused:
        route.choose("build-1", {"MULEBOX_ROUTE": "relay"}, tmp_path / "elsewhere")
    assert refused.value.error_code == "remote.not_paired"
    with pytest.raises(RelayRefused) as refused:
        route.choose("build-1", {"MULEBOX_ROUTE": "sometimes"}, home)
    assert refused.value.error_code == "usage.invalid"


def test_through_the_relay_only_the_streams_open_from_away():
    relay = route.Route("/bin/mulebox-link")
    assert relay.command(["mulebox", "rpc"]) == ["/bin/mulebox-link", "call", "rpc"]
    assert relay.command(["mulebox", "rpc-upload", "job-1", "ab"]) == [
        "/bin/mulebox-link", "call", "rpc-upload", "job-1", "ab"]
    assert route.SSH.command(["mulebox", "rpc"]) is None
    for argv in (["mulebox", "version"], ["mulebox", "project-home", "list"],
                 ["mulebox", "remote-gateway"], ["mulebox"]):
        with pytest.raises(RelayRefused) as refused:
            relay.command(argv)
        assert refused.value.error_code == "remote.not_allowed"


def test_the_links_own_failure_becomes_its_code(tmp_path):
    link = tmp_path / "mulebox-link"
    link.write_text("#!/bin/sh\ncat >/dev/null\necho 'mulebox-link: the relay answered 404: "
                    "away mode off on the node [remote.away_off]' >&2\nexit 3\n")
    link.chmod(0o755)
    command = route.Route(str(link)).command(["mulebox", "rpc"])
    with pytest.raises(ssh.SSHUnavailable) as away:
        ssh.run_remote("build-1", ["mulebox", "rpc"], stdin=b"{}\n", check=False,
                       command=command)
    assert away.value.error_code == "remote.away_off"
    assert "through the relay" in str(away.value)


def test_the_nodes_own_answer_passes_as_over_ssh(tmp_path):
    link = tmp_path / "mulebox-link"
    link.write_text("#!/bin/sh\ncat >/dev/null\necho '{\"reply\": 1}'\n"
                    "echo 'mulebox: error something' >&2\nexit 4\n")
    link.chmod(0o755)
    command = route.Route(str(link)).command(["mulebox", "rpc"])
    result = ssh.run_remote("build-1", ["mulebox", "rpc"], stdin=b"{}\n", check=False,
                            command=command)
    assert result.exit_code == 4 and result.stdout.startswith(b'{"reply"')


def test_a_relay_that_fails_before_sending_gives_way_to_home(monkeypatch, capsys):
    chosen = route.Route("/bin/mulebox-link", auto=True)
    monkeypatch.setattr(route, "_probe", lambda target, timeout_s: True)
    assert route.retry_at_home(chosen, "build-1", "remote.away_off")
    assert "answers at home after all" in capsys.readouterr().err
    # Not after something may have reached the node, nor for a relay the user asked for.
    assert not route.retry_at_home(chosen, "build-1", "remote.session")
    assert not route.retry_at_home(route.Route("/bin/mulebox-link"), "build-1", "remote.away_off")
    monkeypatch.setattr(route, "_probe", lambda target, timeout_s: False)
    assert not route.retry_at_home(chosen, "build-1", "relay.unreachable")


def test_a_call_the_relay_failed_is_sent_again_over_ssh(monkeypatch):
    from mulebox.client.remote import Remote, request
    from mulebox.common.config import ClientConfig
    from mulebox.common.protocol import MessageType, encode

    remote = Remote(ClientConfig(coordinator="build-1"), owner=True)
    remote.route = route.Route("/bin/mulebox-link", auto=True)
    monkeypatch.setattr(route, "_probe", lambda target, timeout_s: True)
    sent = []

    def run_remote(target, argv, *, command=None, **_):
        sent.append(command)
        if command:
            raise ssh.SSHUnavailable("through the relay: off", error_code="remote.away_off")
        msg = request(MessageType.QUEUE)
        reply = encode(type(msg)(v=msg.v, type=MessageType.QUEUE_OK, request_id=_req(argv, _),
                                 body={"jobs": []}))
        return ssh.RemoteResult(0, reply, b"")

    def _req(argv, kw):
        import json as _json
        return _json.loads(kw["stdin"])["request_id"]

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    reply = remote.call(request(MessageType.QUEUE))
    assert reply.body == {"jobs": []}
    assert sent[0][:2] == ["/bin/mulebox-link", "call"] and sent[1] is None
    assert not remote.route.relay


def test_after_a_drop_the_way_that_answers_now_is_taken(home, monkeypatch):
    """The network changed under a command that waits: relay to home, home to relay."""
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv(route.ENV, raising=False)
    answers = {"build-1": True}
    monkeypatch.setattr(route, "_probe", lambda target, timeout_s: answers[target])
    assert route.choose("build-1") is route.SSH
    answers["build-1"] = False
    away = route.again(route.SSH, "build-1")
    assert away.relay
    answers["build-1"] = True
    assert route.again(away, "build-1") is route.SSH
    monkeypatch.setenv(route.ENV, "relay")
    assert route.again(away, "build-1") is away  # forced: left as it is
    assert route.again(route.HERE, "build-1") is route.HERE
