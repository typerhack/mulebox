"""The PATH a job runs with on the node, and the tools found on it (design.md, Tools on the node).

A job finds what the owner finds in a shell on the node, whatever the language. Installers put
their folder in the login shell's profile (Go's `/usr/local/go/bin`, rustup's `~/.cargo/bin`,
uv's `~/.local/bin`), or past ~/.bashrc's "not interactive" line, which a service never reads.
So the worker reads the PATH its user's interactive login shell gets, as at an ssh prompt, again
every few minutes and when node.toml changes, and a job's PATH is, in order:

1. node.toml's `job_path`, the owner's word;
2. the login shell's PATH;
3. the service's own PATH;
4. the usual tool folders that exist, for a profile that could not be read.

Each folder once, absolute ones only: a relative entry would be looked up in the job's folder,
which holds the project's files. The tools a project's jobs commonly start with
(common/job_tools.py) are looked up on that PATH and reported with each claim (`commands`), so
`mulebox doctor` says before any job that a node lacks one.
"""

from __future__ import annotations

import os
import pwd
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from mulebox.common.job_tools import COMMANDS

REREAD_S = 300.0
TIMEOUT_S = 5.0  # each of the two tries; the worker waits for it
_MARK = "__mulebox_path__"
# Where installers put tools, when no profile tells: tried only if the folder exists.
USUAL = ("~/.local/bin", "~/.cargo/bin", "/usr/local/go/bin", "~/go/bin", "~/.bun/bin",
         "~/.deno/bin", "~/.volta/bin", "~/.dotnet/tools", "/opt/homebrew/bin", "/usr/local/bin")

Run = Callable[[Sequence[str], dict[str, str]], str]


def _run(argv: Sequence[str], env: dict[str, str]) -> str:
    return subprocess.run(list(argv), env=env, capture_output=True, text=True, timeout=TIMEOUT_S,
                          stdin=subprocess.DEVNULL, start_new_session=True, check=False).stdout


def login_path(run: Run = _run, shell: str | None = None) -> list[str] | None:
    """The PATH of this user's login shell, or None when it cannot be read (no shell, a profile
    that hangs or fails). Only what follows the mark counts, so a profile that prints is fine."""
    shell = shell or pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    env = {name: os.environ[name] for name in ("HOME", "USER", "LOGNAME", "LANG")
           if name in os.environ}
    env |= {"SHELL": shell, "PATH": os.defpath, "TERM": "dumb"}
    # Interactive first, as many installers write to ~/.bashrc past its "not interactive" line;
    # then a login shell alone, for an rc file that fails without a terminal.
    for flags in ("-li", "-l"):
        try:  # `echo` and `env` read the same in sh, bash, zsh and fish, unlike "$PATH" in fish
            value = _after_mark(run([shell, flags, "-c", f"echo {_MARK}; exec env"], env))
        except (OSError, subprocess.SubprocessError):
            value = None
        if value:
            return value.split(os.pathsep)
    return None


def _after_mark(out: str) -> str | None:
    lines = out.splitlines()
    if _MARK not in lines:
        return None
    after = lines[len(lines) - lines[::-1].index(_MARK):]
    return next((line[5:] for line in after if line.startswith("PATH=")), None)


def search_path(job_path: Sequence[str], login: Sequence[str] | None, inherited: str,
                home: Path | None = None) -> str:
    """The PATH a job starts from, before its toolchains (the order in this module's note)."""
    home = home or Path.home()
    usual = [str(Path(p.replace("~", str(home), 1))) for p in USUAL]
    usual = [p for p in usual if Path(p).is_dir()]
    parts = [*job_path, *(login or ()), *inherited.split(os.pathsep), *usual]
    return os.pathsep.join(dict.fromkeys(p for p in parts if p and os.path.isabs(p)))


def found(path: str) -> dict[str, str]:
    """The tools of COMMANDS on `path`, with where each is."""
    places = {name: shutil.which(name, path=path) for name in COMMANDS}
    return {name: where for name, where in places.items() if where}


class ToolPath:
    """The worker's job PATH and the tools on it, read again every REREAD_S and whenever
    `job_path` changes, as a tool installed while the worker runs should show up by itself."""

    def __init__(self, clock: Callable[[], float],
                 read: Callable[[], list[str] | None] | None = None,
                 inherited: Callable[[], str] = lambda: os.environ.get("PATH", os.defpath)) -> None:
        self.clock, self.read, self.inherited = clock, read, inherited
        self.read_at: float | None = None
        self.job_path: tuple[str, ...] = ()
        self.path = ""
        self.commands: dict[str, str] = {}

    def current(self, job_path: Sequence[str]) -> str:
        now = self.clock()
        if (self.read_at is None or now - self.read_at >= REREAD_S
                or tuple(job_path) != self.job_path):
            self.read_at, self.job_path = now, tuple(job_path)
            login = self.read() if self.read is not None else login_path()
            self.path = search_path(job_path, login, self.inherited())
            self.commands = found(self.path)
        return self.path
