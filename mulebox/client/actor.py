"""Who is asking, said with every pause (design.md, Pauses say who and why).

A pause stops other people's work, so the node keeps who made it: the agent and its session when
an agent runs mulebox, the dev machine, and the project it was run from. Agents are known by what
they set in their own environment, never asked to type it: `AI_AGENT` (a shared convention, set
by Claude Code among others), Claude Code's `CLAUDE_CODE_SESSION_ID`, Codex's `CODEX_THREAD_ID`.
`MULEBOX_AGENT` names an agent that sets none of these. Tokens and other variables are never read.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mulebox.client import dev_machine
from mulebox.common.config import ConfigError, find_project_config, load_project_config

_KNOWN = {"claude-code": "Claude Code", "claude": "Claude Code", "codex": "Codex",
          "gemini": "Gemini CLI", "cursor": "Cursor", "copilot": "GitHub Copilot"}
_SESSIONS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID")
_UNSAFE = re.compile(r"[^\w .:@/+-]")
MAX_TEXT = 80


def _clean(text: str | None) -> str | None:
    """Printable, short, one line; None for nothing."""
    text = _UNSAFE.sub("", (text or "").strip())[:MAX_TEXT]
    return text or None


def agent(env: Mapping[str, str]) -> str | None:
    """The agent running this mulebox, by name, or None for a person."""
    if named := _clean(env.get("MULEBOX_AGENT")):
        return named
    raw = (env.get("AI_AGENT") or "").strip().lower()
    if raw:
        base = re.split(r"[_\s/]", raw, maxsplit=1)[0]
        return _KNOWN.get(base) or _clean(base)
    if env.get("CLAUDECODE") == "1":
        return "Claude Code"
    if env.get("CODEX_THREAD_ID") or env.get("CODEX_SANDBOX"):
        return "Codex"
    return None


def session(env: Mapping[str, str]) -> str | None:
    for name in _SESSIONS:
        if value := _clean(env.get(name)):
            return value
    return None


def project_here(cwd: Path) -> str | None:
    """The project this command was run from: its `.mulebox.yml` name, else the folder's."""
    try:
        return load_project_config(find_project_config(cwd)).project
    except (ConfigError, OSError):
        return _clean(cwd.name)


def who(env: Mapping[str, str] | None = None, cwd: Path | None = None,
        by: str | None = None) -> dict[str, Any]:
    """`by` for a request: agent and session (or a name given with `--by`), dev machine, project."""
    env = os.environ if env is None else env
    found = {"agent": _clean(by) or agent(env), "session": session(env),
             "machine": _clean(dev_machine.name()), "from": project_here(cwd or Path.cwd())}
    return {key: value for key, value in found.items() if value}


def who_text(env: Mapping[str, str] | None = None) -> str:
    """Who is asking, in one line, for a field that takes text (an upgrade's `client`)."""
    from mulebox.common import pause_text

    return pause_text.who({"by": who(env)})


def add_arguments(parser: Any) -> None:
    """`--reason` and `--by` on a command that pauses something."""
    parser.add_argument("--reason", help="why, shown to everyone the pause holds up "
                                         "(required when an agent runs it)")
    parser.add_argument("--by", help="who is asking, when mulebox cannot tell "
                                     "(an agent and session are found by themselves)")


def fields(args: Any, what: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """`by` and `why` for a pause request. An agent must say why: its pause holds up the owner's
    other work, and the reason is what they see."""
    from mulebox.client.guard import UsageError  # guard imports the client's commands

    by = who(env, by=getattr(args, "by", None))
    why = (getattr(args, "reason", None) or "").strip()
    if by.get("agent") and not why:
        raise UsageError(f"an agent pausing {what} must say why, as the owner and other agents "
                         f'see it: add --reason "<what for, how long>"')
    return {"by": by, **({"why": why} if why else {})}
