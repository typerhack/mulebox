"""docs/errors.md, made from the table of error codes (common/error_codes.py; roadmap M6.7).

    python -m mulebox.common.error_docs > docs/errors.md

One page an agent can search by the code mulebox printed: what it means, the fix, and whether
the fix is the agent's or needs the user. tests/common/test_error_codes.py fails when the page
is not what this writes, so a new code cannot ship without its entry.
"""

from __future__ import annotations

import re

from mulebox.common.error_codes import CODES, Code

# The areas, by the code's first word, in the order the page gives them.
AREAS = {
    "config": "Configuration", "usage": "Using a command", "project": "The project's folder",
    "node": "Reaching the node", "request": "What the node refused", "job": "Jobs",
    "setup": "Setting up a node", "feedback": "Feedback", "start": "A job that could not start",
    "toolchain": "A job that could not start", "compose": "A job that could not start",
    "docker": "A job that could not start", "images": "A job that could not start",
    "install": "A job that could not start", "xcode": "A job that could not start",
    "simulator": "A job that could not start", "download": "A job that could not start",
    "service": "The node's services", "worker": "The worker", "device": "This dev machine's key",
    "remote": "Remote access (from away)", "relay": "The relay", "dashboard": "The dashboard",
    "runner": "GitHub runners", "github": "GitHub runners", "hook": "GitHub runners",
    "mulebox": "A fault in mulebox",
}
# A fix that names the user or the owner is theirs; one that names them after a first step is
# the agent's first (run it again, `mulebox doctor`), then theirs.
_USERS = re.compile(r"\b(your user|the user|the owner|a person)\b", re.I)
_THEIRS = re.compile(r"(for the owner|for your user|ask your user|the user|a person)\b", re.I)

HEAD = """# Error codes

Generated from `mulebox/common/error_codes.py` by `python -m mulebox.common.error_docs`: do not
edit by hand. `mulebox guide <code>` explains one with no network, `mulebox contract --full` lists all.

mulebox prints an error as `mulebox: error [<code>]: <what happened>`, then `mulebox: fix:
<what to do>`; with `--json`, `{"error": {"code", "message", "fix", "exit"}}`. The fix it prints
may be closer than the default below, so do that one first. **Who** says whether the fix is
yours, the user's (tell them, with the code and the message), or yours first and then theirs if
it does not help. An error with no code:
[troubleshooting.md](troubleshooting.md), by the words you see.
"""


def area(code: Code) -> str:
    word = code.name.split(".", 1)[0]
    return AREAS.get(word, word.capitalize())


def who(code: Code) -> str:
    if _THEIRS.match(code.fix):
        return "the user"
    return "you, then the user" if _USERS.search(code.fix) else "you"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render() -> str:
    sections: dict[str, list[Code]] = {}
    for code in CODES.values():
        sections.setdefault(area(code), []).append(code)
    out = [HEAD]
    for title, codes in sections.items():
        out.append(f"\n## {title}\n\n| Code | Exit | What it means | Fix | Who |\n"
                   "| --- | --- | --- | --- | --- |\n")
        out.extend(f"| `{c.name}` | {c.exit} | {_cell(c.meaning)} | {_cell(c.fix)} | {who(c)} |\n"
                   for c in codes)
    return "".join(out)


if __name__ == "__main__":
    print(render(), end="")
