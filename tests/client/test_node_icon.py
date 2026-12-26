"""The icon in a node's own desktop, put there by `mulebox setup` (M31.7)."""

import os
import subprocess

import pytest

from mulebox.client import node_icon, setup_rust, tray_desktop, tray_linux
from mulebox.common import command


@pytest.fixture
def node(monkeypatch):
    ran, state = [], {"found": "new"}

    def on_node(target, script):
        ran.append(script)
        return state["found"] if script == node_icon._LOOK else ""

    monkeypatch.setattr(setup_rust, "on_node", on_node)
    monkeypatch.setattr(setup_rust, "for_node", lambda *a, **k: ["mulebox-tray"])
    return ran, state


def test_a_node_with_a_desktop_gets_it_and_its_owner_is_told_how_to_take_it_away(node):
    said = []
    assert node_icon.bring("build-1", said.append, "9.9.9") == ["mulebox-tray"]
    assert node[0][-1].endswith("tray install")
    assert "Turn the icon off" in said[0] and "mulebox tray uninstall" in said[0]


@pytest.mark.parametrize("found", ["none", "refused", ""])
def test_no_desktop_or_an_icon_its_owner_removed_is_left_alone(node, found):
    node[1]["found"] = found
    assert node_icon.bring("build-1", pytest.fail, "9.9.9") == [] and len(node[0]) == 1


def test_one_there_comes_along_and_runs_the_new_program(node):
    node[1].update(found="installed")
    node_icon.bring("build-1", pytest.fail, "9.9.9")
    assert "tray refresh && systemctl --user try-restart" in node[0][-1]


def test_one_there_starts_again_with_the_new_mulebox_when_no_new_program_came(node, monkeypatch):
    node[1].update(found="installed")
    monkeypatch.setattr(setup_rust, "for_node", lambda *a, **k: [])
    assert node_icon.bring("build-1", pytest.fail, "9.9.9") == []
    assert node[0][-1] == "systemctl --user try-restart mulebox-tray.service"


def test_what_the_node_is_asked_is_read_by_a_real_shell(tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    for name, text in (("uname", "echo Linux"), ("systemctl", "echo $DESKTOP")):
        (fake / name).write_text(f"#!/bin/sh\n{text}\n")
        (fake / name).chmod(0o755)

    def look(desktop="LANG=C"):
        env = {"HOME": str(tmp_path), "PATH": f"{fake}{os.pathsep}/usr/bin:/bin", "DESKTOP": desktop}
        return subprocess.run(["sh", "-c", node_icon._LOOK], env=env, capture_output=True,
                              text=True, check=True).stdout.strip()

    assert look() == "none"
    assert look("XDG_CURRENT_DESKTOP=ubuntu:GNOME") == "new"
    refused = tmp_path / tray_desktop.NOT_WANTED
    refused.parent.mkdir(parents=True)
    refused.touch()
    assert look("XDG_CURRENT_DESKTOP=KDE") == "refused"
    unit = tmp_path / ".config/systemd/user" / tray_linux.UNIT
    unit.parent.mkdir(parents=True)
    unit.touch()
    assert look("XDG_CURRENT_DESKTOP=KDE") == "installed"


def test_removing_it_on_a_node_is_remembered_until_it_is_installed_again(tmp_path, monkeypatch):
    monkeypatch.setattr(tray_linux.node_here, "client_config", lambda: None)
    def refuse(argv):  # nothing here is for the machine the suite runs on
        raise command.CommandError(argv[0])
    icon = tray_linux.Tray(home=tmp_path, run=refuse, mulebox=["mulebox"], say=lambda _: None)
    monkeypatch.setattr(icon, "status", dict)
    for name in ("need_systemd", "put_program", "write_unit", "start"):
        monkeypatch.setattr(icon, name, lambda: {})
    config = tmp_path / ".config/mulebox"
    config.mkdir(parents=True)
    for name in ("node.toml", "client.toml"):  # also where jobs are sent from
        (config / name).touch()
    icon.uninstall()
    assert (tmp_path / tray_desktop.NOT_WANTED).is_file()
    icon.install()
    assert not (tmp_path / tray_desktop.NOT_WANTED).exists()
