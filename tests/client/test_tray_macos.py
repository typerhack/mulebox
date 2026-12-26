import json
import os
import platform
import plistlib
import subprocess

import pytest

from mulebox.client import tray_macos as tray
from mulebox.client.tray_commands import status_lines
from mulebox.services.base import ServiceError
from tests.services.test_launchd import FakeLaunchd

GUI = "gui/501/mulebox-tray"
MULEBOX = "/Users/alice/.local/bin/mulebox"


class Mac(FakeLaunchd):
    """launchctl, and what macOS says of the icon's switch in Login Items (1 on, 2 off)."""
    switch, asked = "1", 0

    def __call__(self, argv):
        if argv[0] != "/usr/bin/osascript":
            return super().__call__(argv)
        self.asked += 1
        code = 0 if self.switch else 1
        return subprocess.CompletedProcess(argv, code, f"{self.switch}\n", "")


@pytest.fixture
def mac(tmp_path):
    fake = Mac()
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
        str(folder / "mulebox"), str(folder / "bar.js"), MULEBOX, str(login),
        str(folder / "hidden.json")]
    assert os.access(folder / "mulebox", os.X_OK)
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
    assert not facts["installed"] and not facts["running"] and len(facts["removed"]) == 4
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


def test_an_icon_from_before_it_had_a_name_of_its_own_is_brought_along(mac):
    tray.install(mac, MULEBOX)
    old = plistlib.loads(mac.login_file.read_bytes())
    old["ProgramArguments"] = ["/usr/bin/osascript", "-l", "JavaScript", str(mac.script_file),
                               MULEBOX, str(mac.login_file), str(mac.hidden_file)]
    for path in (mac.login_file, mac._plist(tray.LABEL)):
        path.write_bytes(plistlib.dumps(old))
    mac.program_file.unlink()
    assert tray.status(mac)["program"] == MULEBOX and not tray.status(mac)["current"]
    mac.path = "/usr/bin"   # the bare PATH of an upgrade over ssh
    assert tray.refresh(mac) is True and tray.status(mac)["current"]
    new = plistlib.loads(mac.login_file.read_bytes())
    assert new["ProgramArguments"] == mac.arguments(MULEBOX)
    assert "/custom/bin" in new["EnvironmentVariables"]["PATH"]
    assert mac.fake.loaded == {GUI} and mac.program_file.is_file()


def test_an_upgrade_leaves_an_icon_that_does_not_start_at_login_so(mac):
    tray.install(mac, MULEBOX)
    tray.autostart(False, mac)
    mac.script_file.write_text("old")
    assert tray.refresh(mac) is True and not mac.login_file.exists()


def test_the_picture_of_the_program_survives_an_upgrade(mac):
    tray.install(mac, MULEBOX)
    before = mac.program_file.stat().st_ino   # a new file would have none
    mac.script_file.write_text("old")
    tray.refresh(mac)
    tray.install(mac, MULEBOX)
    assert mac.program_file.stat().st_ino == before


def test_switched_off_in_macos_it_says_where_to_switch_it_on(mac, monkeypatch):
    tray.install(mac, MULEBOX)
    mac.fake.switch = "2"
    facts = tray.status(mac)
    assert facts["autostart"] is False and "Login Items & Extensions" in facts["notes"][0]
    assert "does not start at login" in " ".join(status_lines(facts))
    assert "Login Items" in tray.show(mac, MULEBOX)["notes"][0]   # runs now, not at the next login


@pytest.mark.parametrize("says", ["0", "", "nonsense"])
def test_a_macos_that_says_nothing_of_the_switch_changes_nothing(mac, says):
    tray.install(mac, MULEBOX)
    mac.fake.switch = says
    assert tray.status(mac)["autostart"] and "notes" not in tray.status(mac)


def test_the_feed_of_an_older_icon_brings_it_along_beside_itself(mac, monkeypatch):
    started = []
    monkeypatch.setattr(tray, "_agent", lambda agent: mac)
    monkeypatch.setattr(tray.subprocess, "Popen", lambda argv, **how: started.append((argv, how)))
    tray.refresh_beside()   # not installed
    tray.install(mac, MULEBOX)
    tray.refresh_beside()   # this mulebox's already
    assert started == []
    mac.script_file.write_text("old")
    tray.refresh_beside()
    assert started[0][0] == [MULEBOX, "tray", "refresh"] and started[0][1]["start_new_session"]


@pytest.mark.skipif(platform.system() != "Darwin", reason="osascript is on a Mac only")
def test_the_starter_becomes_osascript_with_its_arguments(tmp_path):
    starter = tmp_path / "mulebox"
    tray.tray_login_item.write(starter)
    (tmp_path / "say.js").write_text("function run(argv) { return argv.join('|'); }")
    done = subprocess.run([starter, tmp_path / "say.js", "a b", "$HOME"], capture_output=True, text=True)
    assert done.stdout.strip() == "a b|$HOME"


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
