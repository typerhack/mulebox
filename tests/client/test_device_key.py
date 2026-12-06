"""This dev machine's device key (M27.12): its config, the ssh it makes, and `mulebox device`."""

import os
import shlex
import stat
from dataclasses import replace

import pytest

from mulebox.client import device_key, setup
from mulebox.client.remote import Remote, request
from mulebox.common import device_config, device_ssh, ssh
from mulebox.common.config import ClientConfig, load_client_config
from mulebox.common.config_reader import ConfigError
from mulebox.common.protocol import MessageType

JOB = "job-01JC3X0000000000000000ABCD"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".config" / "mulebox" / "client.toml"
    config.parent.mkdir(parents=True)
    config.write_text('coordinator = "build-1"\n')
    monkeypatch.setenv("MULEBOX_CONFIG", str(config))
    device_ssh._sharing.cache_clear()
    yield tmp_path
    device_ssh._sharing.cache_clear()


def test_a_config_with_no_device_file_reads_as_before(home):
    config = load_client_config()
    assert config == ClientConfig(coordinator="build-1")
    assert device_ssh.options(config.device_key, "build-1") == []
    assert Remote(config).options == []


def test_client_toml_stays_as_an_older_mulebox_reads_it(home):
    key = home / ".mulebox" / "keys" / "device"
    key.parent.mkdir(parents=True)
    key.write_text("private")
    device_config.write(home / ".config" / "mulebox" / "client.toml", "alice-laptop")
    assert (home / ".config" / "mulebox" / "client.toml").read_text() == 'coordinator = "build-1"\n'
    config = load_client_config()
    assert (config.device_key, config.device_name) == (str(key), "alice-laptop")


def test_a_device_file_whose_key_is_gone_says_so(home):
    device_config.write(home / ".config" / "mulebox" / "client.toml", "alice-laptop")
    with pytest.raises(ConfigError, match="mulebox device add"):
        load_client_config()


def test_device_calls_offer_only_the_key_and_never_the_users_shared_connection(home, monkeypatch):
    monkeypatch.setattr(device_ssh.ssh_mux, "socket_refused", lambda path: False)
    monkeypatch.setattr(device_ssh, "SOCKET_MAX", 1000)  # pytest's folders are long
    monkeypatch.setattr(device_ssh.ssh_mux, "settings", lambda binary, target: {
        "hostname": "192.168.1.50", "port": "22", "user": "alice", "proxycommand": "none",
        "identityfile": "~/.ssh/id_ed25519", "controlmaster": "auto"})
    device_ssh._reach.cache_clear()
    options = device_ssh.options("/k/device", "build-1")
    assert options[:4] == ["-i", "/k/device", "-o", "IdentitiesOnly=yes"]
    # no config file: its IdentityFile would log in with the user's key once this one is refused
    assert options[options.index("-F") + 1] == "none"
    kept = [o for o in options if "=" in o and o.split("=")[0] in device_ssh._KEPT]
    assert kept == ["hostname=192.168.1.50", "port=22", "user=alice"]
    assert not any("identityfile" in o.lower() for o in options)
    path = next(o for o in options if o.startswith("ControlPath="))
    assert path == f"ControlPath={home}/.mulebox/keys/cm-%C"
    assert stat.S_IMODE(os.stat(home / ".mulebox" / "keys").st_mode) == 0o700
    assert device_ssh.tunnel("/k/device", "build-1")[:6] == ssh.key_options("/k/device")
    assert "ControlPath" not in " ".join(device_ssh.tunnel("/k/device", "build-1"))


def test_where_no_socket_can_be_made_each_device_call_connects_alone(home, monkeypatch):
    monkeypatch.setattr(device_ssh.ssh_mux, "socket_refused", lambda path: True)
    assert device_ssh.options("/k/device", "build-1")[-4:] == ["-o", "ControlMaster=no",
                                                    "-o", "ControlPath=none"]


def test_a_home_too_long_for_a_socket_connects_alone(tmp_path, monkeypatch):
    long_home = tmp_path / ("h" * 80)
    long_home.mkdir()
    monkeypatch.setenv("HOME", str(long_home))
    monkeypatch.setattr(device_ssh.ssh_mux, "socket_refused", lambda path: False)
    device_ssh._sharing.cache_clear()
    try:
        assert "ControlPath=none" in device_ssh.options("/k/device", "build-1")
    finally:
        device_ssh._sharing.cache_clear()


def test_the_tunnels_own_connection_wins_over_any_shared_one():
    argv = ssh.tunnel_argv("build-1", 8090, 8091, options=["-i", "/k/device"])
    assert argv[argv.index("-i") + 1] == "/k/device"
    assert "ControlPath=none" in argv and argv[-1] == "build-1"


def test_requests_go_over_the_device_key_and_owner_ones_over_the_users_login(
        fake, client_config, home):
    with_key = replace(client_config, device_key="/k/device", device_name="alice-laptop")
    fake.scenario()
    Remote(with_key).call(request(MessageType.STATUS, job_id=JOB))
    argv = fake.argv()
    assert argv[argv.index("-i") + 1] == "/k/device" and "IdentitiesOnly=yes" in argv
    fake.scenario()
    Remote(with_key, owner=True).call(request(MessageType.STATUS, job_id=JOB))
    assert "-i" not in fake.argv()


class Node:
    """The node's `mulebox authorize-device`, as the user's own ssh would reach it."""

    def __init__(self, fail_version=False):
        self.calls, self.lines, self.fail_version = [], {}, fail_version

    def run_remote(self, target, argv, stdin=None, check=True, options=(), **_):
        self.calls.append((list(argv), list(options)))
        words = argv[1:]
        if words[0] == "version":
            if self.fail_version:
                raise ssh.SSHUnavailable("Permission denied (publickey)")
            return ssh.RemoteResult(0, b"1.64.0\n", b"")
        if words[0] == "authorize-device" and "--remove" in words:
            self.lines.pop(words[1], None)
        elif words[0] == "authorize-device" and "--list" in words:
            return ssh.RemoteResult(0, b'[{"name": "alice-laptop", "key_type": "ssh-ed25519", '
                                       b'"fingerprint": "SHA256:x", "port": 8090}]', b"")
        elif words[0] == "authorize-device":
            self.lines[words[1]] = stdin.decode()
        return ssh.RemoteResult(0, b"", b"")


@pytest.fixture
def node(monkeypatch):
    found = Node()
    monkeypatch.setattr(ssh, "run_remote", found.run_remote)
    monkeypatch.setattr(device_key.dev_machine, "name", lambda: "alice-laptop")
    return found


def test_add_makes_the_key_once_and_uses_it_after_the_node_took_it(home, node):
    said = []
    assert device_key.add(load_client_config(), said.append) == "alice-laptop"
    key = home / ".mulebox" / "keys" / "device"
    assert stat.S_IMODE(os.stat(key).st_mode) == 0o600
    assert node.lines["alice-laptop"].startswith("ssh-ed25519 ")
    authorize, version = node.calls[0], node.calls[1]
    assert authorize == ([".mulebox/bin/mulebox", "authorize-device", "alice-laptop"], [])
    assert version[1][:2] == ["-i", str(key)]  # proved through the gate
    config = load_client_config()
    assert (config.device_key, config.device_name) == (str(key), "alice-laptop")
    before = key.read_bytes()
    device_key.add(config, said.append)  # again: the same key, the same line
    assert key.read_bytes() == before and list(node.lines) == ["alice-laptop"]
    assert sum("made mulebox's own key" in line for line in said) == 1


def test_add_changes_nothing_here_when_the_key_does_not_work(home, node):
    node.fail_version = True
    with pytest.raises(device_key.DeviceError, match="nothing changed"):
        device_key.add(load_client_config(), lambda line: None)
    assert node.lines == {} and load_client_config().device_key is None


def test_remove_takes_the_line_off_and_goes_back_to_the_users_login(home, node):
    device_key.add(load_client_config(), lambda line: None)
    device_key.remove(load_client_config(), lambda line: None)
    assert node.lines == {} and load_client_config().device_key is None
    assert (home / ".mulebox" / "keys" / "device").exists()  # kept for the next add


def test_listing_marks_this_dev_machine(home, node):
    device_key.add(load_client_config(), lambda line: None)
    [row] = device_key.listing(load_client_config())
    assert row["name"] == "alice-laptop" and row["here"] is True


def test_setup_adds_the_key_and_goes_on_without_it_when_it_fails(home, node, monkeypatch):
    said = []
    node.fail_version = True
    setup.use_device_key(said.append)
    assert any("no device key" in line for line in said)
    node.fail_version = False
    setup.use_device_key(said.append)
    assert load_client_config().device_name == "alice-laptop"


def test_the_default_name_fits_a_key_line(monkeypatch):
    monkeypatch.setattr(device_key.dev_machine, "name", lambda: "Alice's Mac Book")
    assert device_key.default_name() == "Alice-s-Mac-Book"
    assert shlex.quote(device_key.default_name()) == device_key.default_name()
