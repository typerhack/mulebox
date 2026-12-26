"""mulebox's own panel in GNOME (tray_gnome.py and tray_gnome/): put there, turned on once, taken away. The panel
itself runs in the Shell alone; here only what it must agree on with the rest."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from mulebox.client import tray_desktop, tray_gnome
from mulebox.client.tray_commands import status_lines

from .test_tray import GNOME, KDE, Login, make  # noqa: F401 - the fixture is used by name

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "mulebox/client/tray_gnome"


@pytest.fixture(autouse=True)
def no_desktop_here(monkeypatch):
    monkeypatch.delenv(tray_desktop.VARIABLE, raising=False)


def test_it_comes_with_the_icon_on_gnome_and_waits_for_a_login(make, tmp_path):  # noqa: F811
    login = Login(GNOME)
    state = make(login).install()
    folder = tmp_path / tray_gnome.PLACE
    assert sorted(p.name for p in folder.iterdir()) == sorted(tray_gnome.FILES)
    assert login.extensions == str(["other@example.com", tray_gnome.UUID])
    assert state["tips"] == [tray_gnome.LOGIN] and not state["notes"] and state["panel"] is False
    login.panel = {"panel": True}
    state = make(login).status()
    assert state["tips"] == [] and "running, in mulebox's own panel" in status_lines(state)


def test_no_other_desktop_gets_it(make, tmp_path):  # noqa: F811
    login = Login(KDE)
    assert make(login).install()["panel"] is False
    assert not (tmp_path / tray_gnome.PLACE).exists() and "gsettings" not in str(login.calls)


def test_turned_off_by_the_owner_it_stays_off_through_an_upgrade(make, tmp_path):  # noqa: F811
    login = Login(GNOME)
    make(login).install()
    login.extensions = "@as []"
    (tmp_path / tray_gnome.PLACE / "rows.js").write_text("an older one")
    assert make(login).refresh() and login.extensions == "@as []"
    assert make(login).status()["tips"] == []  # nor is the owner asked about it
    assert (tmp_path / tray_gnome.PLACE / "rows.js").read_text() == (SOURCE / "rows.js").read_text()


def test_taken_away_it_leaves_the_owners_other_extensions(make, tmp_path):  # noqa: F811
    login = Login(GNOME)
    make(login).install()
    state = make(login).uninstall()
    assert login.extensions == str(["other@example.com"]) and not (tmp_path / tray_gnome.PLACE).exists()
    assert str(tmp_path / tray_gnome.PLACE) in state["removed"]


def test_what_is_the_owners_is_left_alone(make, tmp_path):  # noqa: F811
    login, folder = Login(GNOME), tmp_path / tray_gnome.PLACE
    make(login).install()
    (folder / "notes.txt").write_text("mine")
    make(login).uninstall()
    assert [p.name for p in folder.iterdir()] == ["notes.txt"]
    (folder / "notes.txt").unlink()
    folder.rmdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    folder.symlink_to(elsewhere)
    assert make(login).install()["running"]  # with the plain menu
    make(login).uninstall()
    assert folder.is_symlink() and list(elsewhere.iterdir()) == []


@pytest.mark.parametrize("said", ["", "not a list", "{'a': 1}"])
def test_a_list_it_cannot_read_is_not_written(make, said):  # noqa: F811
    login = Login(GNOME)
    login.extensions = said
    make(login).install()
    assert login.extensions == said


def test_its_colours_are_the_design_systems():
    tokens = (ROOT / "docs/design-system/tokens.css").read_text().lower()
    used = set(re.findall(r"#[0-9a-f]{6}\b", (SOURCE / "stylesheet.css").read_text().lower()))
    assert used and not {colour for colour in used if colour not in tokens}


def test_it_and_the_icons_program_speak_of_the_same_things():
    rust = "\n".join(p.read_text() for p in (ROOT / "crates/mulebox-tray/src").rglob("*.rs"))
    names = re.findall(r"= '((?:io\.|/io/)[^']+)'", (SOURCE / "extension.js").read_text())
    assert len(names) == 4 and all(f'"{name}"' in rust for name in names)
    assert json.loads((SOURCE / "metadata.json").read_text())["uuid"] == tray_gnome.UUID
    assert sorted(p.name for p in SOURCE.iterdir()) == sorted(tray_gnome.FILES)


@pytest.mark.skipif(not shutil.which("node"), reason="no node here")
@pytest.mark.parametrize("name", [n for n in tray_gnome.FILES if n.endswith(".js")])
def test_its_script_can_be_read(name):
    text = (SOURCE / name).read_text()
    done = subprocess.run(["node", "--check", "--input-type=module", "-"], input=text, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_waiting_and_history_each_open_their_own_list():
    from .test_tray_mac_view import javascript

    source = (SOURCE / "rows.js").read_text()
    code = """(() => {
    const Clutter = {ActorAlign: {}}, Pango = {EllipsizeMode: {}};
    class Widget {
        constructor() { this.actor = {}; this.clutter_text = {}; this.children = []; }
        connect() {}
        add_child() {}
        addMenuItem(item) { this.children.push(item); }
        removeAll() {}
    }
    class Separator extends Widget {}
    const St = {Label: Widget, Icon: Widget, BoxLayout: Widget};
    const PopupMenu = {PopupBaseMenuItem: Widget, PopupMenuSection: Widget, PopupSeparatorMenuItem: Separator};
    """ + source[source.index("const LINE"):].replace("export class", "class") + """
    const panel = Object.create(Rows.prototype);
    panel._menu = new Widget();
    panel._hint = {hide() {}};
    panel._button = () => new Widget();
    panel._make([{id: 1, role: '', rows: [{id: 2, rows: []}]},
                 {id: 3, role: 'history', rows: [{id: 4, rows: []}]},
                 {id: 5, separator: true, rows: []}, {id: 6, role: 'board', rows: []}]);
    const states = [];
    for (const id of [1, 3, 3]) {
        panel._items.get(id).item.activate();
        states.push([...panel._lists.values()].map(list => list.actor.visible));
    }
    return [states, panel._menu.children.map(item => item instanceof Separator)];
    })()"""
    states, separators = javascript([], code)
    assert states == [[True, False], [False, True], [False, False]]
    assert separators == [False, False, False, False, True, False]
