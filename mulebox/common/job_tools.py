"""The tools a job's commands start with, as the worker reports them and doctor checks them.

The worker looks up COMMANDS on a job's PATH (worker/tool_path.py) and reports where each is;
`mulebox doctor` reads the words each of a project's commands starts with (`tools_in`) and says
when no node that would run it has one (client/doctor_tools.py).
"""

from __future__ import annotations

import shlex

# What a job's command commonly starts with. A tool given by a pinned toolchain is the
# toolchain's (`GIVEN_BY`), and a command named by its path (`./gradlew`) the project's.
COMMANDS = ("go", "cargo", "rustc", "python3", "python", "uv", "poetry", "pip", "pip3", "node",
            "npm", "npx", "pnpm", "yarn", "bun", "deno", "java", "mvn", "gradle", "gcc", "g++",
            "cc", "c++", "clang", "clang++", "cmake", "make", "ninja", "meson", "dotnet", "ruby",
            "bundle", "rake", "php", "composer", "swift", "zig", "elixir", "mix", "flutter",
            "dart")
GIVEN_BY = {"node": ("node", "npm", "npx", "corepack"), "pnpm": ("pnpm",), "go": ("go", "gofmt"),
            "uv": ("uv", "uvx"), "python": ("python", "python3", "pip", "pip3"),
            "bun": ("bun", "bunx")}
_BETWEEN = {"&&", "||", ";", "|", "&", "(", ")"}
_LEADING = {"env", "exec", "time", "command", "nice", "sudo", "!"}


def tools_in(command: str) -> list[str]:
    """The tools of COMMANDS that `command` runs first in each of its parts (`a && b | c`), once
    each, in order; a variable set before one (`CI=1 go test`) is skipped."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:  # an unclosed quote: the shell will say so
        return []
    found, first = [], True
    for word in words:
        if word in _BETWEEN or set(word) <= set("&|;()"):
            first = True
        elif first and ("=" in word.split("/")[0] and not word.startswith("=")
                        or word in _LEADING):
            continue
        elif first:
            first = False
            if word in COMMANDS and word not in found:
                found.append(word)
    return found
