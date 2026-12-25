"""An agent's session hears of rules it has not read (client/session_rules.py), end to end."""

import fcntl
import json
import os
import stat
import threading

import pytest

from mulebox import cli
from mulebox.client import contract, contract_news, session_rules
from mulebox.common import upgrade

HOUR = 3600.0
ME = {"CLAUDE_CODE_SESSION_ID": "session-1"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(session_rules, "_node_version", None)
    return tmp_path / "home"


@pytest.fixture
def agent(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session-1")


@pytest.fixture
def newer(monkeypatch):
    """mulebox is upgraded while the session runs: the next schema, with its line."""
    def upgrade_it():
        schema = contract.SCHEMA + 1
        monkeypatch.setitem(contract_news.NEWS, schema, "a new thing to use")
        monkeypatch.setattr(contract, "SCHEMA", schema)
    return upgrade_it


def file(home):
    return home / ".mulebox" / "sessions.json"


def said(now=0.0, env=ME):
    class Err(list):
        write = list.append

        def flush(self):
            pass
    err = Err()
    session_rules.tell(err, env, now)
    return "".join(err)


def test_every_schema_from_here_on_has_its_line():
    """Raising contract.SCHEMA: say in contract_news.NEWS what an agent does differently now."""
    assert sorted(contract_news.NEWS) == list(range(contract_news.OLDEST, contract.SCHEMA + 1))
    assert all(20 < len(text) < 400 and "\n" not in text for text in contract_news.NEWS.values())


def test_a_session_that_never_read_the_contract_is_told_once(fake, in_project, agent, capsys):
    fake.scenario(log=["ok\n"])
    assert cli.main(["check"]) == 0
    assert capsys.readouterr().err.splitlines()[-1] == "mulebox: " + session_rules.FIRST
    assert cli.main(["check"]) == 0
    assert "mulebox contract" not in capsys.readouterr().err


def test_a_change_of_schema_between_two_commands_of_one_session(fake, in_project, agent, newer,
                                                                capsys):
    fake.scenario(log=["ok\n"])
    assert cli.main(["contract"]) == 0
    assert cli.main(["check"]) == 0
    assert "rules" not in capsys.readouterr().err  # read, and nothing newer
    newer()
    assert cli.main(["check", "--json"]) == 0
    captured = capsys.readouterr()
    assert session_rules.CHANGED in captured.err
    assert json.loads(captured.out)["exit"] == 0  # stdout stays the one object
    assert cli.main(["check"]) == 0
    assert session_rules.CHANGED not in capsys.readouterr().err  # not at each command
    assert cli.main(["contract", "--new"]) == 0
    out = capsys.readouterr().out
    assert f"- {contract.SCHEMA}: a new thing to use" in out and len(out.splitlines()) == 2
    assert cli.main(["contract", "--new"]) == 0
    assert "nothing new since" in capsys.readouterr().out


def test_unread_rules_are_said_again_only_after_a_while(newer):
    session_rules.was_read(ME, 0.0)
    newer()
    assert session_rules.CHANGED in said(10.0)
    assert said(60.0) == ""
    assert session_rules.CHANGED in said(10.0 + session_rules.AGAIN_S)


def test_a_newer_schema_is_said_at_once_though_an_older_one_was_just_said(newer):
    session_rules.was_read(ME, 0.0)
    newer()
    assert said(1.0)
    newer()
    assert session_rules.CHANGED in said(2.0)


def test_new_with_nothing_read_is_the_whole_contract_and_since_picks_a_schema(
        in_project, agent, capsys):
    assert cli.main(["contract", "--new"]) == 0
    assert "## Never" in capsys.readouterr().out
    assert cli.main(["contract", "--new", "--since", str(contract_news.OLDEST - 1)]) == 0
    assert f"- {contract_news.OLDEST}: " in capsys.readouterr().out
    assert cli.main(["contract", "--new", "--since", "50"]) == 0
    assert f"schemas 51 to {contract_news.OLDEST - 1}" in capsys.readouterr().out
    assert cli.main(["contract", "--since", "50"]) == 2


def test_a_since_that_may_leave_some_out_is_not_a_reading(in_project, agent, capsys):
    assert cli.main(["contract", "--new", "--since", str(contract.SCHEMA)]) == 0
    assert session_rules.last_read() is None
    assert cli.main(["contract"]) == 0
    assert cli.main(["contract", "--new", "--since", "50"]) == 0
    assert session_rules.last_read() == contract.SCHEMA


def test_a_person_hears_nothing_and_leaves_no_file(fake, in_project, home, capsys):
    fake.scenario(log=["ok\n"])
    session_rules.saw_node("999.0.0")
    assert cli.main(["check"]) == 0 and cli.main(["contract"]) == 0
    assert "mulebox contract" not in capsys.readouterr().err
    assert not file(home).exists()


def test_an_older_mulebox_than_the_nodes_is_for_the_user_once_per_version(monkeypatch):
    session_rules.was_read(ME, 0.0)
    session_rules.saw_node("999.0.0")
    line = said(1.0)
    assert "tell your user" in line and "999.0.0" in line and upgrade.command() in line
    assert said(HOUR * 5) == ""
    session_rules.saw_node("999.1.0")
    assert "999.1.0" in said(HOUR * 6)
    session_rules.saw_node("0.0.1")
    assert said(HOUR * 7) == ""  # newer than the node: `mulebox doctor` says that


def test_the_real_node_says_its_version(local, in_project, agent, monkeypatch, capsys):
    monkeypatch.setattr(session_rules, "get_version", lambda: "0.1.0")
    assert cli.main(["check", "--detach"]) == 0
    assert "this mulebox (0.1.0) is older than the node's" in capsys.readouterr().err


def test_old_sessions_are_dropped(home):
    session_rules.was_read({"CODEX_THREAD_ID": "old"}, 0.0)
    session_rules.was_read(ME, session_rules.KEEP_S + 1)
    assert list(json.loads(file(home).read_text())) == ["session-1"]
    assert stat.S_IMODE(os.stat(file(home).parent).st_mode) == 0o700


@pytest.mark.parametrize("text", ["", "{", "[]", '{"session-1": 3}', '{"session-1": {"at": "x"}}'])
def test_a_broken_file_costs_nothing(home, text):
    file(home).parent.mkdir(parents=True)
    file(home).write_text(text)
    assert session_rules.last_read(ME) is None
    assert session_rules.FIRST in said(1.0)


def test_a_folder_that_cannot_be_written_or_a_held_lock_is_silent(home):
    home.mkdir()
    (home / ".mulebox").write_text("a file, not a folder")
    assert said(1.0) == ""
    (home / ".mulebox").unlink()
    session_rules.was_read({"CODEX_THREAD_ID": "other"}, 0.0)
    with open(file(home).with_suffix(".lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert said(1.0) == ""
    assert session_rules.FIRST in said(1.0)


def test_several_agents_at_once_lose_no_ones_reading(monkeypatch):
    monkeypatch.setattr(session_rules, "LOCK_TRIES", 500)
    envs = [{"CODEX_THREAD_ID": f"s-{n}"} for n in range(12)]
    threads = [threading.Thread(target=session_rules.was_read, args=(env, 1.0)) for env in envs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(session_rules.last_read(env) == contract.SCHEMA for env in envs)
