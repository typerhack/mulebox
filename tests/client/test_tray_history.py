"""History uses ordinary menu rows even with an older Mac icon."""

import json

from .bar_cases import AWAY, BUSY, MIN, facts, finished
from .test_bar_menu import rows, under
from .test_tray_mac_view import javascript


def history(found):
    return next(r for r in rows(found) if r.get("role") == "history")["rows"]


def test_history_filters_before_capping_and_keeps_each_page():
    jobs = [finished(f"j-{i}", "example-app", "test", state, i * MIN)
            for i, state in enumerate(["cancelled", "passed", "failed"] + ["passed"] * 4)]
    results = history(facts(finished=jobs))
    assert [r["run"] for r in results] == [["dashboard", "open", "--job", f"j-{i}"] for i in range(1, 6)]
    assert [r["icon"] for r in results[:2]] == ["circle-check", "circle-x"]
    assert results[1]["said"] == "failed, 2m ago"
    assert all(r["enabled"] for r in results)
    assert under(rows(facts(finished=[])), "History") == ["No results yet"]
    assert history(AWAY) and all(r["enabled"] and r["run"] for r in history(AWAY))  # served here (M27.22)


def test_history_never_runs_an_option_and_does_not_invent_an_end_time():
    job = finished("--bad", "example-app", "test", "passed", MIN)
    result, = history(facts(finished=[{**job, "finished_at": None}]))
    assert not result["enabled"] and not result["run"]
    assert result["said"] == "passed, end time unknown"


def test_mac_keeps_waiting_and_history_separate_even_when_the_feed_changes_order():
    found = rows(BUSY)
    lists = javascript(["view.js"], f"""(() => {{
      const rows = {json.dumps(found)}.map(tidy);
      return laid(held(rows, rows.slice().reverse(), []), null, false)
        .filter(r => r.rows.length).map(r => [r.text, r.rows[0].run]);
    }})()""")
    assert lists == [[r["text"], r["rows"][0]["run"]] for r in found if r.get("role") in (None, "history") and r["rows"]]


def test_history_has_no_retry_picture_and_is_separate_from_the_buttons():
    found = rows(BUSY)
    drawn = javascript(["view.js"], f"laid({json.dumps(found)}.map(tidy), null, false)")
    i = next(i for i, r in enumerate(drawn) if r["text"] == "History")
    assert next(r for r in found if r["text"] == "History")["icon"] == "ellipsis"
    assert drawn[i]["icon"] == "history"
    after = [r["kind"] for r in drawn[i:]]
    assert drawn[i-1]["kind"] == "separator" and after[:after.index("buttons")] == ["fold", *["row"] * 3, "separator"]
    assert all(r["hidden"] for r in drawn[i+1:i+4])
