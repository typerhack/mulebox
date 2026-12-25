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
    found = javascript(["logos.js", "icons.js", "view.js", "menu.js"], f"""(() => {{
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
    rows = javascript(["logos.js", "icons.js", "view.js", "menu.js"], f"""(() => {{
      ObjC.import('Cocoa');
      const menu = newMenu(), seen = () => {{ const r = [];
        for (let i = 0; i < menu.numberOfItems; i++) {{ const x = menu.itemAtIndex(i);
          r.push([x.title.js, Boolean(x.isEnabled), Boolean(x.hasSubmenu), Boolean(x.image.js && x.image.isTemplate), Boolean(x.isSeparatorItem)]); }}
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
    assert rows[2] is True and rows[3] == [3] * 60
