"""The icon on a node's own desktop (M31.7): the real commands against the real coordinator code,
with no client.toml and no ssh."""

import json
import sys
from pathlib import Path

import pytest

import mulebox
from mulebox import cli
from mulebox.client import dev_machine, node_here, route
from mulebox.client.bar import commands as bar_commands
from mulebox.client.bar import page
from mulebox.client.remote import Remote, request
from mulebox.common import ssh_mux
from mulebox.common.protocol import MessageType

NODE = """name = "build-1"
roles = [{roles}]
slots = 2
{more}
[roots]
jobs = "{home}/.mulebox/jobs"
cache = "{home}/.mulebox/cache"
staging = "{home}/.mulebox/staging"
runners = "{home}/.mulebox/runners"
projects = "{home}/.mulebox/projects"
[dashboard]
port = 8123
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def node(home, roles='"coordinator", "worker"', more=""):
    path = home / ".config" / "mulebox" / "node.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(NODE.format(roles=roles, more=more, home=home))
    for name in ("jobs", "cache", "staging", "runners", "projects"):
        (home / ".mulebox" / name).mkdir(parents=True, exist_ok=True)
    program = home / ".mulebox" / "bin" / "mulebox"
    program.parent.mkdir(parents=True, exist_ok=True)
    code = Path(mulebox.__file__).parent.parent
    program.write_text(f'#!/bin/sh\nPYTHONPATH="{code}" exec "{sys.executable}" -m mulebox "$@"\n')
    program.chmod(0o755)


def bar(capsys):
    assert cli.main(["status", "--bar", "--menu"]) == 0
    return json.loads(capsys.readouterr().out)


def rows(said):
    return [row["text"] for top in said["menu"] for row in [top, *top["rows"]]]


def test_the_coordinators_own_machine_asks_itself(home, capsys):
    node(home)
    said = bar(capsys)
    assert (said["state"], said["route"]["here"], said["coordinator"]) == (
        "idle", "coordinator", "build-1")
    assert "Open the dashboard" in rows(said)
    assert cli.main(["project", "pause", "example-app"]) == 0
    capsys.readouterr()
    said = bar(capsys)
    assert said["state"] == "needs_you"
    assert cli.main(["project", "resume", "example-app"]) == 0
    capsys.readouterr()
    assert bar(capsys)["state"] == "idle"


def test_a_node_is_not_listed_as_a_dev_machine(home, monkeypatch):
    node(home)
    monkeypatch.setattr(dev_machine, "said", lambda: pytest.fail("said to be a dev machine"))
    remote = Remote(node_here.client_config())
    assert remote.call(request(MessageType.QUEUE, limit=0)).type is MessageType.QUEUE_OK


def test_a_worker_asks_with_its_own_key_and_steers_nothing(home, capsys):
    node(home, '"worker"', f'coordinator = "alice@192.168.1.50"\ncoordinator_key = "{home}/key"')
    config = node_here.client_config()
    remote = Remote(config)
    assert remote.route is route.SSH and f"{home}/key" in remote.options
    assert [*ssh_mux.OWN_CONNECTION] == remote.options[:len(ssh_mux.OWN_CONNECTION)]
    for argv in (["project", "pause", "example-app"], ["machine", "drain", "build-1"]):
        assert cli.main(argv) != 0
    assert "a node steers nothing" in capsys.readouterr().err
    keep = bar_commands.Keep(config.coordinator)
    said = bar_commands.Bar(bar_commands.Asker(config), keep, with_menu=True, here=config.here)
    from .bar_cases import facts
    said.heard(facts())
    texts = rows(said.said()[0])
    assert "Pause or resume: from a dev machine" in texts
    assert not any("ancel" in text for text in texts)


def test_a_client_config_comes_first_and_a_node_elsewhere_is_refused(home):
    node(home, '"worker"', "relay = true")
    with pytest.raises(node_here.NotFromHere, match="only its own jobs"):
        node_here.client_config()
    (home / ".config/mulebox/client.toml").write_text('coordinator = "bob@192.168.1.51"\n')
    assert node_here.client_config().here is None


def test_neither_is_as_before(home, capsys):
    assert cli.main(["status", "--bar"]) != 0
    assert "client.toml" in capsys.readouterr().err


def test_a_click_opens_the_nodes_own_port_and_never_a_tunnel(home, monkeypatch, capsys):
    node(home)
    monkeypatch.setattr(page.tunnel, "open_dashboard", lambda *a, **k: pytest.fail("a tunnel"))
    opened = []
    config = node_here.client_config()
    assert page.open_page(config, "j-1", 8090, 8090, sys.stderr, opener=opened.append,
                          probe=lambda url: url.endswith(":8123")) == 0
    assert len(opened) == 1 and opened[0].startswith("http://127.0.0.1:8123")
    assert opened[0].endswith("j-1")
    with pytest.raises(page.PageError, match="service status"):
        page.open_page(config, None, 8090, 8090, sys.stderr, probe=lambda url: False)
