"""`mulebox tray` on Linux with a stand-in for systemd, and what the command and `doctor` say."""

import json
import subprocess

import pytest

from mulebox import cli
from mulebox.client import setup_rust, tray, tray_desktop, tray_linux
from mulebox.client.tray_commands import status_lines
from mulebox.common import command
from mulebox.services.base import ServiceError

VERSION = "9.9.9"
UNIT = "mulebox-tray.service"
GNOME, KDE = "ubuntu:GNOME", "KDE"


class Login:
    """systemctl, journalctl and `mulebox-tray probe` of one login."""

    def __init__(self, desktop=KDE, host=True, systemd=True):
        self.desktop, self.host, self.systemd = desktop, host, systemd
        self.enabled = self.active = self.dies = False
        self.refuses = None
        self.extensions, self.gnome, self.panel = "['other@example.com']", "46.0", {}
        self.calls = []

    def __call__(self, argv):
        self.calls.append(argv[2:] if argv[0] == "systemctl" else argv)
        if argv[0] == "journalctl":
            return self._done(0, "mulebox-tray: a line\n")
        if argv[0] == "gsettings":
            return self._gsettings(argv)
        if argv[0] == "gnome-shell":
            return self._done(0, f"GNOME Shell {self.gnome}\n")
        if argv[0] != "systemctl":
            return self._done(0, json.dumps({"bus": True, "watcher": self.host, "host": self.host,
                                             **self.panel}))
        if not self.systemd:
            raise command.CommandError("no systemctl")
        verb = argv[2]
        if verb == self.refuses:
            return self._done(1)
        if verb == "show-environment":
            return self._done(0, f"LANG=C\nXDG_CURRENT_DESKTOP={self.desktop}\n")
        if verb in ("is-active", "is-enabled"):
            return self._done(0 if (self.active if verb == "is-active" else self.enabled) else 3)
        if verb in ("enable", "disable"):
            self.enabled = verb == "enable"
        if verb == "restart":
            self.active = not self.dies
        if verb == "stop" or "--now" in argv and verb == "disable":
            self.active = False
        return self._done(0)

    def _gsettings(self, argv):
        assert argv[2:4] == ["org.gnome.shell", "enabled-extensions"]
        if argv[1] == "set":
            self.extensions = argv[4]
        return self._done(0 if self.extensions else 1, self.extensions or "")

    @staticmethod
    def _done(code, out=""):
        return subprocess.CompletedProcess([], code, out, "")


@pytest.fixture(autouse=True)
def no_desktop_here(monkeypatch):
    monkeypatch.delenv(tray_desktop.VARIABLE, raising=False)


@pytest.fixture
def make(tmp_path, monkeypatch):
    program = f"#!/bin/sh\necho mulebox-tray {VERSION}\n".encode()
    monkeypatch.setattr(setup_rust, "obtain", lambda *a, **k: program)

    def of(login, mulebox=("/home/alice/.local/bin/mulebox",), version=VERSION):
        return tray_linux.Tray(home=tmp_path, run=login, say=lambda _: None, version=version,
                               mulebox=mulebox, sleep=lambda _: None)
    return of


def test_nothing_is_there_until_install_which_starts_it_now_and_at_login(make, tmp_path):
    login = Login()
    icon = make(login)
    assert not icon.status()["installed"]
    state = icon.install()
    assert state["installed"] and state["running"] and state["autostart"] and state["current"]
    assert (state["desktop"], state["tray"], state["notes"]) == (KDE, True, [])
    unit = (tmp_path / ".config/systemd/user" / UNIT).read_text()
    assert f'"{tmp_path}/.mulebox/bin/mulebox-tray" "run" "--icons"' in unit
    assert '"--" "/home/alice/.local/bin/mulebox"' in unit
    assert ["daemon-reload"] in login.calls


def test_a_word_of_the_unit_reaches_the_program_as_it_is(make):
    unit = make(Login(), mulebox=['/opt/a b/100%/$x/"q"', "-m"]).unit()
    assert '"/opt/a b/100%%/$$x/\\"q\\"" "-m"' in unit


def test_hidden_for_good_or_until_login_and_shown_again(make):
    login = Login()
    icon = make(login)
    icon.install()
    state = icon.hide(until_login=True)
    assert (state["hidden"], state["running"], state["autostart"]) == ("until-login", False, True)
    # The next login starts the service: what was hidden no longer is.
    login.active = True
    assert icon.status()["hidden"] is None
    state = icon.hide(until_login=False)
    assert (state["hidden"], state["autostart"]) == ("for-good", False)
    assert state["hidden_at"] > 0
    state = icon.show()
    assert state["running"] and state["autostart"] and state["hidden"] is None


def test_a_program_that_cannot_be_had_leaves_the_one_there_in_use(make, monkeypatch):
    """On 2026-12-29 a node on a version with no release yet did not get its icon back."""
    make(Login()).install()
    monkeypatch.setattr(setup_rust, "obtain", lambda *a, **k: None)
    newer = make(Login(), version="999.0.0")
    assert newer.show()["running"]
    (newer.bin / tray_linux.PROGRAM).unlink()
    with pytest.raises(tray_linux.ServiceError):
        newer.show()


def test_hiding_stops_last_as_the_icons_own_menu_runs_it(make):
    login = Login()
    icon = make(login)
    icon.install()
    login.calls.clear()
    icon.hide(until_login=False)
    changes = [c[0] for c in login.calls if c[0] in ("disable", "stop")]
    assert changes == ["disable", "stop"]


@pytest.mark.parametrize("step", ["disable", "stop"])
def test_a_removal_that_fails_is_said_and_nothing_claims_it_is_hidden(
        make, monkeypatch, capsys, step):
    login = Login()
    icon = make(login)
    icon.install()
    _use(monkeypatch, icon)
    login.refuses = step
    assert cli.main(["tray", "hide"]) == 1
    assert "tray.failed" in capsys.readouterr().err
    assert icon.status()["running"] and not icon.hidden_file.exists()
    if step == "disable":
        assert cli.main(["tray", "uninstall"]) == 1
        assert icon.installed


def test_start_at_login_changes_nothing_now(make):
    icon = make(Login())
    icon.install()
    state = icon.autostart(False)
    assert state["running"] and not state["autostart"]
    assert icon.autostart(True)["autostart"]


def test_uninstall_leaves_no_file(make, tmp_path):
    icon = make(Login())
    icon.install()
    icon.hide(until_login=False)
    state = icon.uninstall()
    assert not state["installed"] and len(state["removed"]) == 3
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    assert icon.uninstall()["removed"] == []


def test_what_is_not_installed_and_a_login_with_no_systemd_are_said(make):
    for act in (lambda i: i.show(), lambda i: i.hide(False), lambda i: i.autostart(True)):
        with pytest.raises(ServiceError) as refused:
            act(make(Login()))
        assert refused.value.error_code == "tray.not_installed"
    with pytest.raises(ServiceError) as refused:
        make(Login(systemd=False)).install()
    assert refused.value.error_code == "tray.no_systemd"


def test_an_upgrade_brings_the_icon_along_and_leaves_a_hidden_one_hidden(make, monkeypatch):
    login = Login()
    make(login).install()
    assert not make(login).refresh()
    newer = b"#!/bin/sh\necho mulebox-tray 9.9.10\n"
    monkeypatch.setattr(setup_rust, "obtain", lambda *a, **k: newer)
    icon = make(login, version="9.9.10")
    assert any("9.9.10" in note for note in icon.status()["notes"])
    login.calls.clear()
    assert icon.refresh() and icon.status()["current"]
    assert ["try-restart", UNIT] in login.calls  # which starts nothing that is stopped
    assert "enable" not in [c[0] for c in login.calls]


def test_a_gnome_with_no_tray_names_the_extension(make):
    login = Login(GNOME, host=False)
    login.gnome = "44.2"  # one the panel is not made for
    state = make(login).install()
    assert "GNOME 44" in state["notes"].pop(0)
    assert "AppIndicator and KStatusNotifierItem Support" in state["notes"][0]
    assert "running, and waiting for a tray" in status_lines(state)
    assert "this desktop has a tray: no (ubuntu:GNOME)" in status_lines(state)


def test_the_desktop_is_told_apart():
    notes = tray_desktop.notes
    assert notes(GNOME, True) == notes(GNOME, None) == []
    assert "Status Tray" in notes("XFCE", False)[0]
    assert "--waybar" in notes(None, False)[0]


def test_status_says_why_it_does_not_run(make):
    login = Login()
    login.dies = True
    lines = status_lines(make(login).install())
    assert lines[0].startswith("stopped") and "  mulebox-tray: a line" in lines


def _use(monkeypatch, icon):
    monkeypatch.setattr(tray, "part", lambda: icon)


def test_the_command_prints_the_state_and_the_way_back(make, monkeypatch, capsys):
    icon = make(Login())
    _use(monkeypatch, icon)
    assert cli.main(["tray", "install"]) == 0
    assert "the icon is in the bar, and starts at login" in capsys.readouterr().out
    assert cli.main(["tray", "hide", "--until-login"]) == 0
    assert "bring it back: mulebox tray on" in capsys.readouterr().out
    assert cli.main(["tray", "status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["hidden"] == "until-login"
    assert cli.main(["tray", "autostart", "off"]) == 0
    assert "does not start at login" in capsys.readouterr().out


def test_on_and_off_are_a_switch_whatever_was_there(make, monkeypatch, capsys):
    _use(monkeypatch, make(Login()))
    assert cli.main(["tray", "off"]) == 0
    assert "there is no icon on this machine" in capsys.readouterr().out
    assert cli.main(["tray", "on"]) == 0
    assert "the icon is in the bar, and starts at login" in capsys.readouterr().out
    for _ in range(2):
        assert cli.main(["tray", "off", "--json"]) == 0
        off = json.loads(capsys.readouterr().out)
        assert (off["running"], off["hidden"], off["autostart"]) == (False, "for-good", False)
    assert cli.main(["tray", "on", "--json"]) == 0
    on = json.loads(capsys.readouterr().out)
    assert (on["running"], on["hidden"], on["autostart"]) == (True, None, True)


def test_doctor_speaks_only_of_an_icon_someone_asked_for(make, monkeypatch):
    login = Login(GNOME, host=False)
    icon = make(login)
    _use(monkeypatch, icon)
    assert tray.doctor_lines() == []
    icon.install()
    ((fine, text),) = tray.doctor_lines()
    assert not fine and "log out and in once" in text  # which needs no tray
    login.host = True
    assert tray.doctor_lines() == [(True, "the icon is in the desktop's bar")]
    icon.hide(until_login=False)
    ((fine, text),) = tray.doctor_lines()
    assert fine and "mulebox tray on" in text


def test_a_system_with_no_bar_of_ours_is_refused_and_left_alone_by_setup(monkeypatch):
    with pytest.raises(ServiceError) as refused:
        tray.part("FreeBSD")
    assert refused.value.error_code == "tray.unsupported"
    monkeypatch.setattr(tray.platform, "system", lambda: "FreeBSD")
    assert tray.refresh() is False and tray.doctor_lines() == []
