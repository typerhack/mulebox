"""`mulebox remote` from end to end with the real Rust binaries: the dev machine's side, the
node's `remote-gateway` in this process (as the user's own ssh would reach it), the gateway's
store in a temporary folder. Skipped where the binaries are not built (`cargo build`)."""

import base64
import hashlib
import hmac
import json
import os
import stat
import struct
import time
from pathlib import Path

import pytest

from mulebox.client import remote_pair, remote_state
from mulebox.common import ssh
from mulebox.common.config import load_client_config
from mulebox.coordinator import gateway_admin

TARGET = Path(__file__).resolve().parents[2] / "target" / "debug"
BINARIES = [TARGET / "mulebox-gateway", TARGET / "mulebox-link"]
pytestmark = pytest.mark.skipif(not all(os.access(b, os.X_OK) for b in BINARIES),
                                reason="the Rust binaries are not built here")


def totp(secret: str, step_offset: int = 0) -> str:
    """The code an authenticator app shows (RFC 6238), for the step `step_offset` from now."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    counter = struct.pack(">Q", int(time.time()) // 30 + step_offset)
    mac = hmac.new(key, counter, hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".config" / "mulebox" / "client.toml"
    config.parent.mkdir(parents=True)
    config.write_text('coordinator = "build-1"\n')
    monkeypatch.setenv("MULEBOX_CONFIG", str(config))
    monkeypatch.setenv("MULEBOX_LINK_BIN", str(TARGET / "mulebox-link"))
    monkeypatch.setenv("MULEBOX_GATEWAY_BIN", str(TARGET / "mulebox-gateway"))
    monkeypatch.setenv("MULEBOX_GATEWAY_STORE", str(tmp_path / "gateway"))
    monkeypatch.setenv("MULEBOX_ROUTE", "ssh")  # at home, where pairing is done
    monkeypatch.setattr(gateway_admin, "projects_of", lambda device, cfg: ["example-app"])
    seen = {"secret": None, "said": []}

    def run_remote(target, argv, stdin=None, check=True, **_):
        assert target == "build-1" and argv[1:] == ["remote-gateway"]
        env = {**os.environ, "SSH_CONNECTION": "192.168.1.50 50000 192.168.1.10 22"}
        code, reply = gateway_admin.answer(stdin.decode(), None, env)
        return ssh.RemoteResult(code, (json.dumps(reply) + "\n").encode(), b"")

    monkeypatch.setattr(ssh, "run_remote", run_remote)
    shown = remote_pair._show_setup

    def show(begun, say):
        seen["secret"] = begun["secret"]
        shown(begun, say)

    monkeypatch.setattr(remote_pair, "_show_setup", show)
    seen["tmp"] = tmp_path
    return seen


def test_the_first_pairing_sets_up_2fa_at_a_terminal_and_keeps_the_device(world, monkeypatch,
                                                                         capsys):
    monkeypatch.setattr(remote_pair, "interactive", lambda: True)
    kept = remote_pair.pair(load_client_config(), world["said"].append, "alice-laptop", None,
                            lambda: totp(world["secret"]))
    assert kept["device"] == "alice-laptop" and kept["projects"] == ["example-app"]
    assert kept["protected"] is False
    here = world["tmp"] / ".mulebox" / "remote"
    assert stat.S_IMODE(here.stat().st_mode) == 0o700
    for name in ("device.key", "device.crt", "root.crt", "pairing.json", "relay.json"):
        assert stat.S_IMODE((here / name).stat().st_mode) == 0o600, name
    assert not (here / "device.key.new").exists()
    relay = json.loads((here / "relay.json").read_text())
    assert relay["token"].startswith("mbd1_") and relay["url"] is None  # no relay set yet
    assert relay["token"] not in (world["tmp"] / "gateway" / "devices.json").read_text()
    assert "BEGIN CERTIFICATE" in (here / "device.crt").read_text()
    shorts = [line.split(":", 1)[1].strip().split("   ")[0] for line in world["said"][:2]]
    assert shorts[0] == shorts[1] and len(shorts[0]) == 19
    assert any("warning" in line for line in world["said"])
    assert "█" in capsys.readouterr().err  # the QR code, on the terminal
    status = remote_pair.status(load_client_config())
    assert status["paired"] and status["state"] == "trusted"


def test_with_no_person_at_a_terminal_no_secret_is_made_or_shown(world, monkeypatch, capsys):
    monkeypatch.setattr(remote_pair, "interactive", lambda: False)
    with pytest.raises(remote_pair.RemoteError) as refused:
        remote_pair.pair(load_client_config(), world["said"].append, "alice-laptop", "123456",
                         lambda: "")
    assert refused.value.error_code == "remote.code_needed"
    assert world["secret"] is None
    assert not (world["tmp"] / "gateway" / "two_factor.json").exists()
    assert remote_state.read() is None
    assert not (world["tmp"] / ".mulebox" / "remote" / "device.key.new").exists()


def test_another_device_with_a_code_then_list_and_revoke(world, monkeypatch):
    monkeypatch.setattr(remote_pair, "interactive", lambda: True)
    used = []
    remote_pair.pair(load_client_config(), world["said"].append, "alice-desktop", None,
                     lambda: used.append(totp(world["secret"])) or used[-1])
    first_key = (world["tmp"] / ".mulebox" / "remote" / "device.key").read_text()
    monkeypatch.setattr(remote_pair, "interactive", lambda: False)
    with pytest.raises(remote_pair.RemoteError) as wrong:
        remote_pair.pair(load_client_config(), world["said"].append, "alice-laptop",
                         used[-1], lambda: "")  # used already, even a step later
    assert wrong.value.error_code == "remote.code_wrong"
    remote_pair.pair(load_client_config(), world["said"].append, "alice-laptop",
                     totp(world["secret"], 1), lambda: "")
    assert (world["tmp"] / ".mulebox" / "remote" / "device.key").read_text() != first_key
    listed = remote_pair.listing(load_client_config())
    rows = {row["name"]: row for row in listed["devices"]}
    assert rows["alice-laptop"]["here"] and not rows["alice-desktop"]["here"]
    assert listed["two_factor"] == "set"
    remote_pair.revoke(load_client_config(), "alice-laptop", world["said"].append)
    assert remote_state.read() is None
    rows = {row["name"]: row for row in remote_pair.listing(load_client_config())["devices"]}
    assert rows["alice-laptop"]["state"] == "revoked"
    with pytest.raises(remote_pair.RemoteError) as again:
        remote_pair.revoke(load_client_config(), "alice-laptop", world["said"].append)
    assert again.value.error_code == "remote.not_paired"
    audit = (world["tmp"] / "gateway" / "audit.jsonl").read_text()
    assert "192.168.1.50" in audit and "revoked" in audit
