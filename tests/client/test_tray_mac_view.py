"""What the macOS menu-bar item shows (mulebox/client/tray_mac/), with no menu bar: view.js run by
node, or by a Mac's osascript; menu.js, which needs AppKit, on a Mac only."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mulebox.client import tray_macos
from mulebox.client.bar import pictures

OSASCRIPT = sys.platform == "darwin"
NOW = 1798120920
MENU = [
    {"kind": "head", "icon": None, "text": "1 running", "enabled": False, "run": None, "rows": []},
    {"kind": "row", "icon": "play", "text": "example-app check", "enabled": True,
     "run": ["dashboard", "open", "--job", "j-7f3a"], "rows": []},
    {"kind": "separator"},
    {"kind": "row", "icon": "pause", "text": "Pause a node", "enabled": True, "run": None,
     "rows": [{"kind": "row", "icon": "server", "text": "build-1", "enabled": True,
               "run": ["machine", "drain", "build-1"], "rows": []}]},
    {"kind": "row", "icon": "rotate-cw", "text": "Refresh", "enabled": True, "run": None,
     "tray": "refresh", "rows": []},
]
SAID = {"schema": 1, "state": "running", "at": NOW, "old": False, "title": "2 running", "label": "2",
        "logo": "b", "menu": MENU}


NATIVE = [name for name in tray_macos.PARTS if name != "app.js"]


def javascript(parts, expression):
    folder = tray_macos.resources.files("mulebox.client").joinpath("tray_mac")
    code = "\n".join(folder.joinpath(name).read_text(encoding="utf-8") for name in parts)
    if OSASCRIPT:
        argv = ["osascript", "-l", "JavaScript", "-"]
        code += f"\nJSON.stringify({expression});\n"
    elif shutil.which("node"):
        argv = ["node", "-"]
        code += f"\nconsole.log(JSON.stringify({expression}));\n"
    else:
        pytest.skip("no JavaScript here: neither osascript nor node")
    done = subprocess.run(argv, input=code, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def shown(now=NOW + 1, **memory):
    m = {"said": SAID, "heard": NOW, "ended": None, "woke": False, "trouble": None, "failed": None,
         **memory}
    return javascript(["view.js"], f"view({json.dumps(m)}, {now})")


def flat(rows):
    return [row for r in rows for row in (r, *flat(r["rows"]))]


def test_fresh_facts_are_drawn_as_the_feed_gave_them():
    v = shown()
    assert (v["state"], v["dim"], v["title"]) == ("running", False, "2 running")
    assert (v["logo"], v["label"]) == ("b", "2")
    assert [r["text"] for r in v["rows"]] == [r.get("text", "") for r in MENU]  # none of its own
    assert v["rows"][1]["run"] == ["dashboard", "open", "--job", "j-7f3a"]
    assert v["rows"][3]["enabled"] and v["rows"][3]["rows"][0]["run"] == ["machine", "drain", "build-1"]


@pytest.mark.parametrize(("state", "upgrade", "icon"), [
    ("running", 3, "upgrade_3"), ("running", 90, "upgrade_7"), ("running", None, "running"),
    ("running", "3", "running"), ("needs_you", 3, "needs_you")])
def test_an_upgrade_is_the_icons_while_it_runs(state, upgrade, icon):
    assert shown(said={**SAID, "state": state, "upgrade": upgrade})["icon"] == icon


@pytest.mark.parametrize(("route", "more", "icon"), [
    ({"via": "relay"}, {}, "running_relay"), ({"via": "relay"}, {"upgrade": 3}, "upgrade_3_relay"),
    ({"via": "relay"}, {"state": "needs_you"}, "needs_you_relay"), ({"via": "lan"}, {}, "running"),
    ({"via": "relay"}, {"state": "unreachable"}, "unreachable"), (None, {}, "running")])
def test_the_relays_mark_is_on_every_state_but_no_connection(route, more, icon):
    said = {**SAID, "route": route, **more}
    assert shown(said=said)["icon"] == icon
    assert shown(said=said, now=NOW + 61, ended=NOW)["icon"] == "unreachable"


@pytest.mark.parametrize(("state", "look", "icon"), [
    ("needs_you", "paused", "paused"), ("needs_you", "off", "off"), ("unreachable", "off", "off"),
    ("unreachable", "paused", "unreachable"), ("needs_you", "asleep", "needs_you"), ("idle", "off", "idle"),
    ("needs_you", None, "needs_you"), ("needs_you", 3, "needs_you")])
def test_a_look_says_more_than_the_state_and_one_not_known_says_nothing(state, look, icon):
    said = {**SAID, "state": state, "look": look}
    assert shown(said=said)["icon"] == icon
    assert shown(said={**said, "route": {"via": "relay"}})["icon"] == (
        icon if state == "unreachable" else f"{icon}_relay")
    assert shown(said=said, now=NOW + 61, ended=NOW)["icon"] == "unreachable"  # its own feed is silent


def test_a_feed_that_just_ended_keeps_the_icon_and_then_gives_up():
    assert shown(now=NOW + 40, ended=NOW)["state"] == "running"
    v = shown(now=NOW + 61, ended=NOW)
    assert (v["state"], v["title"]) == ("unreachable", "mulebox gives no answer")
    assert any(r["text"].startswith("As it was at ") for r in v["rows"])
    assert (v["logo"], v["label"]) == ("b", "")  # the number is not known now
    assert [r["tray"] for r in flat(v["rows"]) if r["enabled"]] == ["refresh"]


def test_a_feed_that_is_alive_and_silent_is_no_answer():
    assert shown(now=NOW + 170)["state"] == "running"
    assert shown(now=NOW + 200)["state"] == "unreachable"


def test_after_sleep_the_old_facts_are_said_as_old_at_once():
    v = shown(now=NOW + 7200, ended=NOW + 7199, woke=True)
    assert (v["dim"], v["title"]) == (True, "Asking the node again")
    assert not any(r["run"] for r in flat(v["rows"]))
    assert shown(now=NOW + 7300, ended=NOW + 7199, woke=True)["state"] == "unreachable"


def test_a_line_printed_from_old_facts_is_not_current_either():
    said = {**SAID, "at": NOW - 3600}
    assert shown(said=said)["title"] == "Asking the node again"
    assert shown(said={**said, "state": "unreachable"})["title"] == "2 running"  # it says so itself


def test_before_the_first_line_and_when_mulebox_is_gone():
    first = shown(said=None, ended=NOW)
    assert (first["dim"], first["title"]) == (True, "Asking the node")
    gone = shown(said=None, ended=NOW, trouble="mulebox does not start from /x")
    assert (gone["state"], gone["dim"]) == ("unreachable", False)
    assert "mulebox does not start from /x" in [r["text"] for r in gone["rows"]]
    assert {"refresh", "hide", "hide-until-login"} == {r["tray"] for r in flat(gone["rows"])} - {None}


def test_a_logo_it_does_not_know_is_the_mule_head_and_a_number_that_is_none_is_no_number():
    for logo in (None, "z", 3, "constructor"):
        v = shown(said={**SAID, "logo": logo, "label": None})
        assert (v["logo"], v["label"]) == ("e", "")
    assert shown(said={"state": "idle", "at": NOW})["logo"] == "e"


def test_a_click_that_did_not_work_is_named():
    assert shown(failed="build-1")["rows"][0]["text"] == "Did not work: build-1"


def test_rows_it_does_not_know_are_plain_and_greyed():
    odd = [{"kind": "meter", "text": "half", "icon": "play", "run": ["x"], "enabled": True},
           {"kind": "row", "text": "a\n b", "run": "rm -rf /", "enabled": True},
           {"kind": "row", "text": "new", "tray": "explode", "enabled": True}, None]
    rows = javascript(["view.js"], f"{json.dumps(odd)}.map(tidy)")
    assert [(r["kind"], r["text"], r["enabled"], r["run"], r["tray"]) for r in rows] == [
        ("row", "half", False, None, None), ("row", "a b", False, None, None),
        ("row", "new", False, None, None), ("row", "", False, None, None)]


def test_lines_that_are_not_the_feed_are_left():
    lines = ["", "Traceback", "[]", '{"state": "later"}', '{"state": "idle", "new": 1}']
    said = javascript(["view.js"], f"{json.dumps(lines)}.map(parse)")
    assert said == [None, None, None, None, {"state": "idle", "new": 1}]


def test_the_waits_grow_and_stop_growing():
    assert javascript(["view.js"], "[0, 1, 5, 99].map(backoff)") == [1, 2, 30, 30]


def test_an_opened_menu_runs_what_the_drawn_object_says_and_nothing_else():
    run = ["status", "--bar", "--seen", "j-1,j-2"]
    ask = ["status", "--bar"]
    said = [{"seen_run": run}, {"seen_run": ask}, {"seen_run": None}, {}, None, {"seen_run": "rm -rf /"},
            {"seen_run": ["cancel", "j-1"]}, {"seen_run": ["status", "--bar", "--seen"]}]
    assert javascript(["view.js"], f"{json.dumps(said)}.map(seenRun)") == [run, ask] + [None] * 6
    app = tray_macos.resources.files("mulebox.client").joinpath("tray_mac/app.js").read_text()
    assert "seenRun(m.said)" in app and '"--seen"' not in app


@pytest.mark.parametrize(("until", "removed", "written", "calls", "said"), [
    ("for-good", True, True, ["remove", "write"], None),
    ("until-login", False, True, ["write"], None),
    ("for-good", False, True, ["remove"], "could not take it out of the login items"),
    ("until-login", True, False, ["write"], "could not write that it is hidden"),
])
def test_hiding_that_did_not_work_is_said(until, removed, written, calls, said):
    found = javascript(["view.js"], f"""(() => {{ const calls = [];
      const why = hideFirst("{until}", () => {{ calls.push("remove"); return {json.dumps(removed)}; }},
                            () => {{ calls.push("write"); return {json.dumps(written)}; }});
      return [calls, why]; }})()""")
    assert found[0] == calls and (found[1] is None if said is None else said in found[1])


def test_every_picture_a_row_may_have_is_there():
    root = Path(__file__).resolve().parents[2]
    assert set(pictures.ALL) == set(javascript(["icons.js"], "Object.keys(PICTURES)"))
    assert set(pictures.ALL) == {file.stem for file in (root / "assets/tray/rows").glob("*.svg")}
    linux = (root / "crates/mulebox-tray/src/icons.rs").read_text(encoding="utf-8")
    assert all(f'    "{name}",\n' in linux for name in pictures.ALL)


def cancels(*ids):
    return [{"kind": "row", "text": "Cancel a job", "enabled": True, "rows": [
        {"kind": "row", "text": f"Cancel {i}", "enabled": True, "gone": f"{i} ended",
         "run": ["cancel", i, "--bar"]} for i in ids]}]


def test_an_open_menu_keeps_each_row_its_job():
    drawn = [{"kind": "row", "text": "a, 2m left", "run": ["open", "a"]},
             {"kind": "row", "text": "3 waiting", "enabled": False}, *cancels("a", "b")]
    after = [{"kind": "row", "text": "2 waiting", "enabled": False}, *cancels("b", "c")]
    def held(rows, running):
        found = javascript(["view.js"], f"held({json.dumps(drawn)}.map(tidy), {json.dumps(rows)}.map(tidy), {json.dumps(running)})")
        return [r["text"] for r in found], [(r["text"], r["enabled"], r["run"]) for r in found[2]["rows"]]
    b = ("Cancel b", True, ["cancel", "b", "--bar"])
    assert held(after, ["b", "c"]) == (["a, 2m left", "2 waiting", "Cancel a job"], [("a ended", False, None), b])
    a = ("Cancel a", True, ["cancel", "a", "--bar"])
    assert held(after, ["a", "b", "c"])[1] == [a, b]  # it runs, it is only not listed
    assert held([], None)[1] == [a, b]


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_a_row_that_does_something_else_is_another_item():
    found = javascript(NATIVE, f"""(() => {{
      ObjC.import('Cocoa');
      const menu = newMenu(), under = () => menu.itemAtIndex(0).submenu;
      fillMenu(menu, {json.dumps(cancels("a", "b"))}.map(tidy), $());
      const [a, sub] = [under().itemAtIndex(0), under()];
      fillMenu(menu, {json.dumps(cancels("b", "c"))}.map(tidy), $());
      return [JSON.parse(a.representedObject.js).run[1], Boolean(sub.isEqual(under())),
              Boolean(a.isEqual(under().itemAtIndex(0))), under().itemAtIndex(0).title.js]; }})()""")
    assert found == ["a", True, False, "Cancel b"]


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_a_native_menu_is_changed_in_place():
    after = [MENU[0], {**MENU[1], "text": "example-app check, 2m"}, *MENU[3:]]
    rows = javascript(NATIVE, f"""(() => {{
      ObjC.import('Cocoa');
      const menu = newMenu(), seen = () => {{ const r = [];
        for (let i = 0; i < menu.numberOfItems; i++) {{ const x = menu.itemAtIndex(i);
          r.push([x.title.js.split("\\t")[0], Boolean(x.isEnabled), Boolean(x.hasSubmenu), Boolean(!x.attributedTitle.isNil() && x.attributedTitle.containsAttachments), Boolean(x.isSeparatorItem)]); }}
        return r; }};
      fillMenu(menu, {json.dumps(MENU)}.map(tidy), $());
      const kept = menu.itemAtIndex(1), one = seen();
      fillMenu(menu, {json.dumps(after)}.map(tidy), $());
      return [one, seen(), Boolean(kept.isEqual(menu.itemAtIndex(1))),
              LETTERS.flatMap((l) => Object.keys(LOGOS[l]).map((s) => Boolean(logoImage(l, s).isTemplate) && Number(logoImage(l, s).representations.count)))];
    }})()""")
    assert rows[0] == [["1 running", False, False, False, False],
                       ["example-app check", True, False, True, False],
                       ["", False, False, False, True],
                       ["Pause a node", True, True, True, False], ["Refresh", True, False, True, False]]
    assert [r[0] for r in rows[1]] == ["1 running", "example-app check, 2m", "Pause a node", "Refresh"]
    assert rows[2] is True and rows[3] == [3] * 135


COLUMNS = {"kind": "row", "icon": "ring-3", "text": "check on main, about 5m left", "name": "check",
           "detail": "main", "said": "about 5m left", "enabled": True, "run": ["open", "check"]}
BOARD = {"kind": "row", "icon": "layout-dashboard", "text": "Open the dashboard", "role": "board",
         "enabled": True, "run": ["dashboard", "open"]}
CANCEL = {**cancels("check", "test")[0], "icon": "circle-stop", "role": "cancel"}
MORE = {"kind": "row", "icon": "ellipsis", "text": "More", "role": "more", "enabled": True, "rows": [
    {"kind": "row", "text": "Turn the icon off", "tray": "hide", "enabled": True}]}
PANEL = [COLUMNS, {"kind": "separator"}, BOARD, CANCEL, MORE]


def laid(rows, opened, plain=False):
    return javascript(["view.js"], f"laid({json.dumps(rows)}.map(tidy), {json.dumps(opened)}, {json.dumps(plain)})")


def test_the_three_are_one_row_of_buttons_with_their_lists_hidden_under_it():
    drawn = laid(PANEL, None)
    assert [r["kind"] for r in drawn] == ["row", "separator", "buttons", "row", "row", "row"]
    assert [t["role"] for t in drawn[2]["tools"]] == ["board", "cancel", "more"]
    assert [r["hidden"] for r in drawn[3:]] == [True] * 3
    for role, hidden in (("cancel", [False, False, True]), ("more", [True, True, False])):
        now = laid(PANEL, role)
        assert [r["hidden"] for r in now[3:]] == hidden
        assert [r["text"] for r in now] == [r["text"] for r in drawn]  # nothing moves


def test_for_a_keyboard_and_from_an_older_feed_they_are_plain_rows():
    assert [r["text"] for r in laid(PANEL, None, plain=True)][2:] == ["Open the dashboard", "Cancel a job", "More"]
    assert [r["text"] for r in laid(MENU, None)] == [r.get("text", "") for r in MENU]


def test_a_part_that_is_no_text_or_a_role_it_does_not_know_is_left():
    odd = {**COLUMNS, "name": 3, "detail": None, "said": ["x"], "role": "constructor"}
    row = javascript(["view.js"], f"tidy({json.dumps(odd)})")
    assert (row["name"], row["detail"], row["said"], row["role"]) == (None, "", "", None)


def test_an_open_menu_keeps_its_buttons_and_its_columns_follow():
    after = [{**COLUMNS, "said": "about 4m left"}, {"kind": "row", "text": "1 waiting"}, BOARD,
             {"kind": "row", "text": "Cancel a job: none", "role": "cancel", "enabled": False}, MORE]
    found = javascript(["view.js"], f"held({json.dumps(PANEL)}.map(tidy), {json.dumps(after)}.map(tidy), [])")
    assert found[0]["said"] == "about 4m left"
    assert [r["role"] for r in found[2:]] == ["board", "cancel", "more"]
    assert [(r["text"], r["enabled"]) for r in found[3]["rows"]] == [("check ended", False), ("test ended", False)]
    none = [after[3], {"kind": "row", "text": "2 waiting"}]  # a fact never takes a button's place
    now = javascript(["view.js"], f"held({json.dumps(none)}.map(tidy), {json.dumps(none[1:])}.map(tidy), [])")
    assert [r["text"] for r in now] == ["Cancel a job: none", "2 waiting"]


def test_the_waiting_list_follows_in_an_open_menu_and_keeps_its_rows():
    job = lambda i, when: {"kind": "row", "icon": "clock", "text": f"{i}, {when}", "run": ["open", i], "enabled": True, "gone": f"{i} gone"}  # noqa: E731
    line = lambda text, *jobs: {"kind": "row", "icon": "clock", "text": text, "enabled": True, "rows": list(jobs)}  # noqa: E731
    before, after = [line("2 waiting", job("a", "5m"), job("b", "9m"))], [line("1 waiting", job("b", "8m"))]
    row, = javascript(["view.js"], f"held({json.dumps(before)}.map(tidy), {json.dumps(after)}.map(tidy), ['a', 'b'])")
    assert row["text"] == "1 waiting" and [(r["text"], r["enabled"]) for r in row["rows"]] == [("a gone", False), ("b, 8m", True)]


RESULT = {**COLUMNS, "icon": "circle-x", "text": "lint on main failed, 2m ago", "name": "lint", "said": "failed, 2m ago",
          "run": ["dashboard", "open", "--job", "j-1"]}
WAITS = {"kind": "row", "icon": "clock", "text": "1 waiting", "enabled": True, "rows": [{**COLUMNS, "icon": "clock"}]}
PAST = {"kind": "row", "icon": "ellipsis", "role": "history", "text": "History", "enabled": True, "rows": [RESULT]}


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_a_click_opens_history_under_its_row_and_the_next_closes_it_however_often_the_feed_speaks():
    found = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      const menu = newMenu(), strip = buttonStrip(() => {{}}), out = [];
      let list = null, ago = 0;
      const draw = () => fillMenu(menu, laid({json.dumps([COLUMNS, WAITS, PAST, *PANEL[1:]])}.map(tidy).map((r) => (r.icon === "history"
        ? {{ ...r, rows: r.rows.map((one) => ({{ ...one, said: `failed, ${{ago}}m ago` }})) }} : r)), list, false), $(), ROW_PT, strip);
      strip.folds = foldRows((row) => {{ list = list === listOf(row) ? null : listOf(row); draw(); }});
      const see = () => {{ const r = [];
        for (let i = 0; i < menu.numberOfItems; i++) {{ const x = menu.itemAtIndex(i), row = x.representedObject.js && JSON.parse(x.representedObject.js);
          if (row && row.icon && !row.role && !row.tray) r.push([row.icon, !x.view.isNil(), Boolean(x.isHidden), Boolean(x.hasSubmenu)]); }}
        return r.slice(0, 5); }};
      draw(); out.push(see());
      for (const key of ["history", "history", "clock", "history"]) {{
        const button = strip.folds.rows[key].button;   // not performClick, as with the small buttons below
        button.target.performSelectorWithObject("press:", button);
        for (let i = 0; i < 3; i++) {{ ago += 1; draw(); }}
        out.push(see());
      }}
      return out; }})()""")
    shows = [[icon for icon, view, hidden, _ in one if not view and not hidden] for one in found]
    assert shows == [["ring-3"], ["ring-3", "circle-x"], ["ring-3"], ["ring-3", "clock"], ["ring-3", "circle-x"]]
    for one in found:
        assert [icon for icon, view, *_ in one if view] == ["clock", "history"]  # each keeps its own row's view
        assert not any(submenu for *_, submenu in one)


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_the_buttons_stay_when_rows_above_them_come_and_go():
    fails = [{**COLUMNS, "text": f"f{i}", "run": ["open", f"f{i}"]} for i in range(3)]
    found = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      const menu = newMenu(), strip = buttonStrip(() => {{}}), out = [];
      for (const rows of {json.dumps([[*fails, *PANEL], PANEL, [fails[0], *PANEL], PANEL[1:], [*fails, *PANEL]])}) {{
        fillMenu(menu, laid(rows.map(tidy), null, false), $(), ROW_PT, strip);
        const holds = [];
        for (let i = 0; i < menu.numberOfItems; i++) if (!menu.itemAtIndex(i).view.isNil()) holds.push(i);
        const on = strip.view.enclosingMenuItem;
        out.push([holds.length, on.isNil() ? -1 : Number(menu.indexOfItem(on)) === holds[0]]);
      }}
      return out; }})()""")
    assert found == [[1, True]] * 5


def test_a_mulebox_that_gives_no_answer_still_has_its_more():
    rows = shown(said=None, ended=NOW - 100)["rows"]
    assert [r["role"] for r in rows if r["role"]] == ["more"]


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_the_columns_fit_with_the_branch_cut_in_the_middle():
    long = {**COLUMNS, "detail": "feat/a-very-long-name-of-a-branch-for-login"}
    whole, short = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      return {json.dumps([COLUMNS, long])}.map(tidy).map((r) => {{ const t = title(r, ROW_PT);
        return [t.line.string.js, t.whole, Number(t.line.size.width) <= ROW_PT + 1]; }}); }})()""")
    assert whole[0].startswith("check  main\tabout 5m left") and whole[1:] == [True, True]
    assert "feat/" in short[0] and "…" in short[0] and "login\tabout" in short[0]
    assert short[1:] == [False, True]


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_the_buttons_go_with_the_menu_that_is_drawn_and_are_pressed():
    greyed = {**CANCEL, "text": "Cancel a job: none", "enabled": False, "rows": []}
    found = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      const menu = newMenu(), hits = [], strip = buttonStrip((row) => hits.push(row.role));
      fillMenu(menu, laid({json.dumps([MORE])}.map(tidy), null, false), $(), ROW_PT, strip);
      const first = menu.itemAtIndex(0);
      fillMenu(menu, laid({json.dumps([COLUMNS, BOARD, greyed, MORE])}.map(tidy), "more", false), $(), ROW_PT, strip);
      const of = (role) => strip.buttons[role].button;
      // Not performClick, which does nothing on a Mac with nobody at its screen, such as GitHub's.
      for (const role of ROLES) if (of(role).isEnabled) of(role).target.performSelectorWithObject("press:", of(role));
      return [first.view.isNil(), Boolean(menu.itemAtIndex(1).view.isEqual(strip.view)), hits,
              ROLES.map((r) => of(r).toolTip.js), ROLES.map((r) => Boolean(of(r).isEnabled)),
              Boolean(menu.itemAtIndex(2).isHidden)]; }})()""")
    assert found == [True, True, ["board", "more"], ["Open the dashboard", "Cancel a job: none", "More"],
                     [True, False, True], False]


def _bright(colour):
    parts = [int(colour[at:at + 2], 16) / 255 for at in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_the_pictures_hold_on_the_greys_a_see_through_menu_becomes():
    inks = javascript(NATIVE, "INKS")
    for ground, greys in (("dark", ("#1e1e1e", "#3d3d3d", "#5c5c5c")), ("light", ("#f5f5f5", "#d1d1d1"))):
        for name, colour in inks[ground].items():
            for grey in greys:
                low, high = sorted((_bright(colour), _bright(grey)))
                assert (high + 0.05) / (low + 0.05) >= 3, (ground, name, grey)


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_a_menu_that_turns_dark_draws_its_pictures_again():
    found = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      const look = (name) => lookedAt($.NSAppearance.appearanceNamed(name)), menu = newMenu();
      const draw = () => {{ fillMenu(menu, {json.dumps([COLUMNS])}.map(tidy), $()); return menu.itemAtIndex(0).representedObject.js; }};
      const first = [look($.NSAppearanceNameAqua), draw()], same = [look($.NSAppearanceNameAqua), draw()];
      const dark = [look($.NSAppearanceNameDarkAqua), draw()];
      return [first[0], same[0], first[1] === same[1], dark[0], dark[1] === same[1]]; }})()""")
    assert found == [False, False, True, True, False]


@pytest.mark.skipif(not OSASCRIPT, reason="AppKit is on a Mac only")
def test_macos_lists_the_icon_with_the_logo(tmp_path):
    from mulebox.client import tray_login_item
    starter = tmp_path / "mulebox"
    tray_login_item.write(starter)
    given = javascript(NATIVE, f"""(() => {{ ObjC.import('Cocoa');
      return LETTERS.flatMap((logo) => Object.keys(TILES).map((look) =>
        givePicture({json.dumps(str(starter))}, logo, look))); }})()""")
    assert given == [True] * 20
    assert tray_login_item.is_there(starter)   # the picture is beside the file's content
    assert "com.apple.ResourceFork" in subprocess.run(["xattr", starter], capture_output=True, text=True).stdout


def test_the_tile_has_the_design_systems_colours():
    tiles = javascript(["program.js"], "TILES")
    tokens = (Path(__file__).parents[2] / "docs/design-system/tokens.css").read_text().lower()
    assert all(colour in tokens for look in ("dark", "light") for colour in tiles[look].values())


@pytest.mark.parametrize(("theme", "style", "look"), [
    (None, "Dark", "light"), ("RegularDark", None, "dark"), ("RegularAutomatic", "Dark", "dark"),
    ("RegularAutomatic", None, "light"), ("ClearDark", None, "clear dark"),
    ("ClearAutomatic", None, "clear light"), ("TintedLight", "Dark", "clear light"),
    ("SomethingNew", "Dark", "light")])
def test_the_tile_follows_macoss_icon_style(theme, style, look):
    assert javascript(["program.js"], f"tileOf({json.dumps(theme)}, {json.dumps(style)})") == look
