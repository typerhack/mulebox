import json
import plistlib

import pytest

from mulebox.client import tray_macos as tray
from mulebox.services.base import ServiceError
from tests.services.test_launchd import FakeLaunchd

GUI = "gui/501/mulebox-tray"
MULEBOX = "/Users/alice/.local/bin/mulebox"


@pytest.fixture
def mac(tmp_path):
    fake = FakeLaunchd()
    agent = tray.TrayAgent(home=tmp_path, run=fake, uid=501, path="/custom/bin",
                           sleep=lambda s: None)
    agent.fake = fake
    return agent


def test_install_loads_the_agent_and_starts_it_at_login(mac, tmp_path):
    facts = tray.install(mac, MULEBOX)
    assert facts == {"desktop": "macos", "installed": True, "running": True, "hidden": None,
                     "hidden_at": None, "autostart": True, "program": MULEBOX, "current": True}
    assert mac.fake.loaded == {GUI}
    login = tmp_path / "Library/LaunchAgents/mulebox-tray.plist"
    plist = plistlib.loads(login.read_bytes())
    folder = tmp_path / ".mulebox/tray"
    assert plist["ProgramArguments"] == [
        "/usr/bin/osascript", "-l", "JavaScript", str(folder / "bar.js"), MULEBOX, str(login),
        str(folder / "hidden.json")]
    assert plist["KeepAlive"] == {"SuccessfulExit": False}  # so "hide" is not started again
    assert plist["EnvironmentVariables"]["MULEBOX_SERVICE"] == "launchd"  # ssh to the LAN
    assert "/opt/homebrew/bin" in plist["EnvironmentVariables"]["PATH"]
    assert (folder / "bar.js").read_text() == tray.script()


def test_a_second_install_starts_it_afresh(mac):
    tray.install(mac, "/old/mulebox")
    assert tray.install(mac, MULEBOX)["program"] == MULEBOX
    assert mac.fake.loaded == {GUI}


def test_with_nobody_at_the_screen_nothing_is_written(tmp_path):
    agent = tray.TrayAgent(home=tmp_path, run=FakeLaunchd(gui=False), uid=501, path="")
    with pytest.raises(ServiceError, match="nobody is logged in"):
        tray.install(agent, MULEBOX)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("until_login", "hidden"), [(True, "until-login"), (False, "for-good")])
def test_hidden_stays_hidden_until_shown(mac, until_login, hidden):
    tray.install(mac, MULEBOX)
    facts = tray.hide(until_login, mac)
    assert (facts["running"], facts["hidden"], facts["autostart"]) == (False, hidden, until_login)
    assert facts["hidden_at"] and facts["installed"] and not mac.fake.loaded
    assert tray.status(mac) == facts
    shown = tray.show(mac, MULEBOX)
    assert (shown["running"], shown["hidden"], shown["autostart"]) == (True, None, True)


def test_hidden_from_its_own_menu_the_agent_is_loaded_and_not_running(mac, monkeypatch):
    tray.install(mac, MULEBOX)
    mac.login_file.unlink()   # what tray_mac/app.js does for "For good", before it exits 0
    mac.hidden_file.write_text(json.dumps({"hidden": "for-good", "at": 1798120920}))
    monkeypatch.setattr(mac, "_loaded", lambda lbl: "\tstate = not running\n")
    facts = tray.status(mac)
    assert (facts["running"], facts["hidden"], facts["hidden_at"]) == (False, "for-good", 1798120920)


def test_autostart_changes_the_next_login_and_not_the_running_icon(mac):
    tray.install(mac, MULEBOX)
    off = tray.autostart(False, mac)
    assert (off["running"], off["autostart"]) == (True, False)
    on = tray.autostart(True, mac)
    assert (on["running"], on["autostart"]) == (True, True)
    assert mac.login_file.read_bytes() == mac._plist(tray.LABEL).read_bytes()


def test_uninstall_leaves_nothing(mac, tmp_path):
    tray.install(mac, MULEBOX)
    facts = tray.uninstall(mac)
    assert not facts["installed"] and not facts["running"] and len(facts["removed"]) == 3
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [] and not mac.fake.loaded
    assert tray.uninstall(mac)["removed"] == []


@pytest.mark.parametrize("call", [tray.show, tray.hide, lambda agent: tray.autostart(True, agent)])
def test_what_needs_an_install_names_it(mac, call):
    with pytest.raises(ServiceError, match="mulebox tray install"):
        call(agent=mac)
    assert not tray.status(mac)["installed"]


def test_an_upgrade_brings_the_new_script_and_keeps_a_hidden_icon_hidden(mac):
    assert tray.refresh(mac) is False   # not installed
    tray.install(mac, MULEBOX)
    assert tray.refresh(mac) is False   # nothing new
    mac.script_file.write_text("old")
    assert not tray.status(mac)["current"]
    assert tray.refresh(mac) is True and tray.status(mac)["current"]
    assert mac.fake.loaded == {GUI}
    tray.hide(False, mac)
    mac.script_file.write_text("old")
    assert tray.refresh(mac) is True
    assert not mac.fake.loaded and tray.status(mac)["hidden"] == "for-good"


def test_the_program_is_the_mulebox_running_now_with_its_link_kept(tmp_path, monkeypatch):
    real, link = tmp_path / "venv-mulebox", tmp_path / "mulebox"
    real.write_text("#!/bin/sh\n")
    real.chmod(0o755)
    link.symlink_to(real)
    monkeypatch.setattr("sys.argv", [str(link)])
    assert tray.program() == str(link)
    monkeypatch.setattr("sys.argv", ["pytest"])
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    with pytest.raises(ServiceError, match="was not found"):
        tray.program()


def test_only_on_a_mac(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")
    with pytest.raises(ServiceError, match="not a Mac"):
        tray.status()
    assert tray.refresh() is False
