"""Notifications from a tray (M31.5): off until asked for, one per failure or ask, never twice."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from mulebox import cli
from mulebox.client import tray, tray_linux
from mulebox.client.bar import commands, notices
from mulebox.client.bar.follow import Bar
from mulebox.client.bar.keep import Keep
from mulebox.services.base import ServiceError

from .bar_cases import ASK, NOW, PAUSE, facts, finished


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def bar():
    keep = Keep("build-1")
    keep.mark_ids([])  # not the first run, whose failures count as seen
    made = Bar(None, keep, with_menu=True, clock=lambda: NOW)
    made.asker = type("Asker", (), {"target": "build-1"})()
    return made


def failed(n, branch="main"):
    return finished(f"j-{n}", "example-app", "check", "failed", 100 - n, 1, branch=f"{branch}-{n}")


def told(bar, **changed):
    bar.heard(facts(**changed))
    return bar.said()[0]["notices"]


def test_nothing_is_told_until_the_owner_asks_for_it(bar):
    assert told(bar, finished=[failed(1)]) == []
    notices.switch(True)
    assert len(told(bar, finished=[failed(1)])) == 1
    notices.switch(False)
    assert told(bar, finished=[failed(1)]) == []


def test_a_failure_is_one_notice_that_opens_its_page_and_is_told_once(bar, monkeypatch, capsys):
    notices.switch(True)
    (one,) = told(bar, finished=[failed(1)])
    assert one["title"] == "check on main-1 failed, exit 1"
    assert one["text"] == "Click to open its page"
    assert one["run"] == ["dashboard", "open", "--job", "j-1"]
    assert one["seen_run"] == ["status", "--bar", "--seen", "j-1"]
    before = bar.said()[1]
    config = type("Config", (), {"coordinator": "build-1", "here": None})()
    monkeypatch.setattr(commands.node_here, "client_config", lambda: config)
    assert cli.main(one["told_run"]) == 0 and capsys.readouterr().out == ""
    assert told(bar, finished=[failed(1)]) == []
    assert bar.said()[1] != before  # so the feed prints again
    assert bar.said()[0]["state"] == "needs_you"  # told is not seen


def test_an_ask_is_told_and_a_pause_or_a_seen_failure_is_not(bar):
    notices.switch(True)
    bar.keep.mark_ids(["j-1"])
    (one,) = told(bar, finished=[failed(1)], needs=[ASK, PAUSE])
    assert one["title"].startswith("An agent in example-app asks for more space")
    assert one["run"] == ["dashboard", "open", "--direct"] and one["seen_run"] is None
    bar.keep.mark_told(one["ids"])
    assert len(told(bar, finished=[], needs=[{**ASK, "at": NOW}])) == 1  # asked anew


def test_many_at_once_are_one(bar):
    notices.switch(True)
    (one,) = told(bar, finished=[failed(n) for n in range(1, 6)], needs=[ASK])
    assert one["title"] == "mulebox needs you: 5 failures and 1 ask"
    assert one["text"].startswith("The newest: check on main-")
    assert len(one["ids"]) == 6
    bar.keep.mark_told(one["ids"])
    assert told(bar, finished=[failed(n) for n in range(1, 6)], needs=[ASK]) == []


def test_old_facts_tell_nothing_and_away_an_ask_opens_nothing(bar):
    notices.switch(True)
    failure, ask = told(bar, finished=[failed(1)], needs=[ASK], via="relay")
    assert failure["run"][:3] == ["dashboard", "open", "--job"] and failure["seen_run"]
    assert ask["run"] is None and ask["text"] == "Answer it at home"
    bar.missed = 1
    assert bar.said()[0]["notices"] == []


def test_what_waits_when_they_are_turned_on_is_not_news(bar, home, monkeypatch):
    bar.heard(facts(finished=[failed(1)], needs=[ASK]))
    config = type("Config", (), {"coordinator": "build-1", "here": None})()
    monkeypatch.setattr(tray_linux.node_here, "client_config", lambda: config)
    icon = tray_linux.Tray(home=home, mulebox=["mulebox"])
    with pytest.raises(ServiceError) as refused:
        icon.notify(True)
    assert refused.value.error_code == "tray.not_installed"
    monkeypatch.setattr(icon, "need_installed", lambda: None)
    monkeypatch.setattr(icon, "status", lambda: {"notify": notices.wanted(home)})
    monkeypatch.setattr(tray, "part", lambda: icon)
    assert cli.main(["tray", "notify", "on", "--json"]) == 0
    assert told(bar, finished=[failed(1)], needs=[ASK]) == []
    assert len(told(bar, finished=[failed(1), failed(2)], needs=[ASK])) == 1
    assert cli.main(["tray", "notify", "off"]) == 0 and not notices.wanted()


def test_a_mac_says_it_cannot(monkeypatch):
    from mulebox.client import tray_macos
    monkeypatch.setattr(tray, "part", lambda: tray_macos)
    with pytest.raises(ServiceError) as refused:
        tray.notify(True)
    assert refused.value.error_code == "tray.unsupported"
    assert json.dumps(notices.wanted()) == "false"


def test_a_cancels_answer_is_told_once_and_said_in_the_menu_for_a_while(bar):
    bar.heard(facts())
    bar.keep.write_answer("j-7", "Cancelled check on main", NOW)
    assert bar.others()  # so a feed that runs prints it
    found = bar.said()[0]
    (one,) = found["notices"]  # they are off: this answers a click
    assert one["title"] == "Cancelled check on main" and one["run"] is None
    assert found["menu"][0]["text"] == "Cancelled check on main"
    bar.keep.mark_told(one["ids"])
    assert bar.said()[0]["notices"] == []
    bar.clock = lambda: NOW + 121
    assert bar.said()[0]["menu"][0]["text"] != "Cancelled check on main"


def test_a_failure_seen_as_the_menu_opened_is_not_gone_from_it(bar):
    bar.heard(facts(finished=[failed(1)]))
    row, before = bar.said()[0]["menu"][0], bar.said()[1]
    bar.keep.mark_ids(["j-1"])
    found, key = bar.said()
    assert found["state"] == "running" and found["menu"][0]["text"] == row["text"] and key != before
    bar.clock = lambda: NOW + 301
    assert "failed" not in bar.said()[0]["menu"][0]["text"]


def test_two_told_at_once_lose_neither(home):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: Keep("build-1").mark_told([f"j-{n}"]), range(60)))
    assert len(Keep("build-1").told()) == 60
