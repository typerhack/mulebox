"""`mulebox remote` on the dev machine against a stand-in gateway: what it checks itself, what it
keeps, and how it turns the node's refusals into codes."""

import json
from dataclasses import replace

import pytest

from mulebox import cli
from mulebox.client import remote_pair, remote_state
from mulebox.client.route import Route
from mulebox.common import ssh
from mulebox.common.config import load_client_config

MADE = {"algorithm": "ed25519", "public_key": "ab" * 32, "fingerprint": "sha256:" + "1" * 64,
        "short": "1111 1111 1111 1111"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".config" / "mulebox" / "client.toml"
    config.parent.mkdir(parents=True)
    config.write_text('coordinator = "build-1"\n')
    monkeypatch.setenv("MULEBOX_CONFIG", str(config))

    def make_key():
        (remote_state.folder() / remote_state.NEW_KEY).write_text("new private key")
        return dict(MADE)

    monkeypatch.setattr(remote_pair, "make_key", make_key)
    monkeypatch.setattr(remote_pair, "interactive", lambda: False)
    return tmp_path


class Gateway:
    """The node's `remote-gateway`, as the user's own ssh reaches it."""

    def __init__(self, replies):
        self.replies, self.asked = list(replies), []

    def run_remote(self, target, argv, stdin=None, check=True, **_):
        self.asked.append(json.loads(stdin))
        reply = self.replies.pop(0)
        if isinstance(reply, ssh.RemoteResult):
            return reply
        return ssh.RemoteResult(0 if reply.get("ok") else 1, json.dumps(reply).encode(), b"")


def begun(**extra):
    return {"ok": True, "pairing": "p1", "device": "alice-laptop", "needs": "code",
            "fingerprint": MADE["fingerprint"], "short": MADE["short"],
            "gateway_short": "2222 2222 2222 2222", "protected": True, **extra}


def finished():
    return {"ok": True, "device": "alice-laptop", "fingerprint": MADE["fingerprint"],
            "certificate": "CERT", "root_certificate": "ROOT", "root": "sha256:r",
            "gateway_pin": "sha256:g", "projects": ["example-app"], "paired_at": 1,
            "trust_ends": 2, "unused_days": 30, "total_days": 90}


def test_pairing_with_a_code_keeps_the_new_key_and_the_pin(home, monkeypatch):
    gateway = Gateway([begun(), finished()])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    said = []
    kept = remote_pair.pair(load_client_config(), said.append, "alice-laptop", "123456", str)
    begin, finish = gateway.asked
    assert begin["command"] == "pair_begin" and begin["setup_ok"] is False
    assert begin["public_key"] == MADE["public_key"] and "private" not in json.dumps(begin)
    assert finish == {"command": "pair_finish", "pairing": "p1", "code": "123456"}
    assert kept["gateway_pin"] == "sha256:g" and kept["protected"] is True
    here = home / ".mulebox" / "remote"
    assert (here / "device.key").read_text() == "new private key"
    assert not (here / "device.key.new").exists()
    assert not any("warning" in line for line in said)


def test_a_key_changed_on_the_way_pairs_nothing(home, monkeypatch):
    other = begun(fingerprint="sha256:" + "9" * 64)
    gateway = Gateway([other])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    with pytest.raises(remote_pair.RemoteError) as refused:
        remote_pair.pair(load_client_config(), lambda line: None, "alice-laptop", "123456", str)
    assert refused.value.error_code == "remote.device_invalid"
    assert len(gateway.asked) == 1 and remote_state.read() is None
    assert not (home / ".mulebox" / "remote" / "device.key.new").exists()


def test_at_a_terminal_a_wrong_code_may_be_typed_again(home, monkeypatch):
    monkeypatch.setattr(remote_pair, "interactive", lambda: True)
    wrong = {"ok": False, "error": "remote.code_wrong", "message": "that code is wrong"}
    gateway = Gateway([begun(), wrong, finished()])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    codes = iter(["000000", "123456"])
    said = []
    remote_pair.pair(load_client_config(), said.append, None, None, lambda: next(codes))
    assert [a.get("code") for a in gateway.asked[1:]] == ["000000", "123456"]
    assert any("try again" in line for line in said)


def test_without_a_person_or_a_code_nothing_is_asked_of_the_gateway_twice(home, monkeypatch):
    gateway = Gateway([begun()])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    with pytest.raises(remote_pair.RemoteError) as refused:
        remote_pair.pair(load_client_config(), lambda line: None, "alice-laptop", None, str)
    assert refused.value.error_code == "remote.code_needed"
    assert len(gateway.asked) == 1


def test_an_unprotected_gateway_is_named_as_such(home, monkeypatch):
    gateway = Gateway([begun(protected=False), finished()])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    said = []
    remote_pair.pair(load_client_config(), said.append, "alice-laptop", "123456", str)
    assert any("warning" in line and "install.md" in line for line in said)


@pytest.mark.parametrize("answer, code", [
    (ssh.RemoteResult(2, b"", b"mulebox: error: argument <command>: invalid choice: "
                               b"'remote-gateway'"), "node.too_old"),
    (ssh.RemoteResult(1, b"Traceback", b""), "node.protocol"),
    ({"ok": False, "error": "remote.no_such_code", "message": "x"}, "node.refused"),
    ({"ok": False, "error": "remote.revoked", "message": "x"}, "remote.revoked"),
])
def test_the_nodes_answers_become_codes(home, monkeypatch, answer, code):
    monkeypatch.setattr(ssh, "run_remote", Gateway([answer]).run_remote)
    with pytest.raises(remote_pair.RemoteError) as refused:
        remote_pair.ask(load_client_config(), {"command": "list"})
    assert refused.value.error_code == code


def test_status_through_the_relay_asks_the_node_what_this_device_may_do(home, monkeypatch, capsys):
    (remote_state.folder() / remote_state.PAIRING).write_text(json.dumps(
        {"device": "alice-laptop", "node": "build-1", "projects": ["old"], "trust_ends": 2}))

    class Away:
        def __init__(self, config):
            self.route = Route(link="/bin/link")

        def call(self, message):
            return replace(message, body={"away": {"projects": ["shop"], "compose": ["shop"]}})

    monkeypatch.setattr(remote_pair, "Remote", Away)
    assert cli.main(["remote", "status"]) == 0
    said = capsys.readouterr()
    assert "projects: shop" in said.out and "compose jobs from away: shop" in said.out
    assert "through the relay" in said.err


def test_status_with_no_pairing_asks_nothing(home, monkeypatch):
    monkeypatch.setattr(ssh, "run_remote", Gateway([]).run_remote)
    assert remote_pair.status(load_client_config()) == {"paired": False}


def test_revoking_another_device_keeps_this_ones_pairing(home, monkeypatch):
    gateway = Gateway([begun(), finished(),
                       {"ok": True, "device": "alice-desktop", "fingerprint": "sha256:other"}])
    monkeypatch.setattr(ssh, "run_remote", gateway.run_remote)
    remote_pair.pair(load_client_config(), lambda line: None, "alice-laptop", "123456", str)
    remote_pair.revoke(load_client_config(), "alice-desktop", lambda line: None)
    assert remote_state.read()["device"] == "alice-laptop"


def test_the_commands_print_text_and_json(home, monkeypatch, capsys):
    from mulebox import cli

    listed = {"ok": True, "two_factor": "set", "protected": True, "devices": [
        {"name": "alice-laptop", "state": "trusted", "trust_ends": 1_800_000_000,
         "short": "1111 1111 1111 1111", "fingerprint": MADE["fingerprint"]}]}
    monkeypatch.setattr(ssh, "run_remote", Gateway([listed, listed]).run_remote)
    assert cli.main(["remote", "list", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["devices"][0]["name"] == "alice-laptop" and "ok" not in out
    assert cli.main(["remote", "list"]) == 0
    assert "alice-laptop" in capsys.readouterr().out
    assert cli.main(["remote", "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"paired": False}


def test_a_refusal_prints_its_code_and_fix(home, monkeypatch, capsys):
    from mulebox import cli

    refused = {"ok": False, "error": "remote.not_paired", "message": "no paired device"}
    monkeypatch.setattr(ssh, "run_remote", Gateway([refused]).run_remote)
    assert cli.main(["remote", "revoke", "alice-desktop", "--json"]) == 4
    said = capsys.readouterr()
    assert "[remote.not_paired]" in said.err and "fix:" in said.err
    assert json.loads(said.out)["error"]["code"] == "remote.not_paired"
