"""Who is asking (client/actor.py): agents by their own environment, never by a token."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from mulebox.client import actor
from mulebox.client.guard import UsageError


def test_claude_code_is_named_with_its_session():
    env = {"AI_AGENT": "claude-code_2.1", "CLAUDE_CODE_SESSION_ID": "f24d0ec7-1",
           "CLAUDE_CODE_MESSAGING_TOKEN": "secret"}
    found = actor.who(env, Path("/nowhere"))
    assert found["agent"] == "Claude Code" and found["session"] == "f24d0ec7-1"
    assert "secret" not in str(found)


def test_codex_and_a_named_agent_and_a_person():
    assert actor.agent({"CODEX_THREAD_ID": "t-1"}) == "Codex"
    assert actor.agent({"MULEBOX_AGENT": "my-bot run 4", "AI_AGENT": "codex"}) == "my-bot run 4"
    assert actor.agent({}) is None


def test_text_is_kept_short_and_plain():
    assert actor.agent({"MULEBOX_AGENT": "bot\n$(rm -rf /)" + "x" * 200}) == \
        ("botrm -rf /" + "x" * 200)[:actor.MAX_TEXT]


def test_an_agent_must_say_why_a_person_need_not():
    args = SimpleNamespace(reason=None, by=None)
    with pytest.raises(UsageError, match="--reason"):
        actor.fields(args, "project example-app", env={"AI_AGENT": "codex"})
    assert "why" not in actor.fields(args, "project example-app", env={})
    args.reason = "  drill  "
    said = actor.fields(args, "x", env={"AI_AGENT": "codex"})
    assert said["why"] == "drill" and said["by"]["agent"] == "Codex"
