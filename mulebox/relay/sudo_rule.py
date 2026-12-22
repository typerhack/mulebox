"""The sudo rule `mulebox relay install` writes for the owner (design.md, Away mode, two locks):
`mulebox away on|off` on the dev machine switches the relay over SSH with `sudo -n`, so no
password is typed and no command is remembered on the VPS.

It allows exactly these command lines and nothing else:
- `systemctl start|stop|enable|disable mulebox-relay.service`, as root; `enable` and `disable` are
  for nodes in other places (`mulebox remote nodes on|off`), whose relay is back after the VPS
  restarts;
- `mulebox-relay --state /var/lib/mulebox-relay until`, as the relay's own user, which takes the
  time the relay stops by itself, or `nodes on|off`, on stdin (crates/mulebox-relay/src/until.rs); with the relay in
  Docker, one fixed `docker run` of the installed image on its volume with no network, as root
  (docker.py, `until_argv`), its `,`, `:` and `=` escaped as sudoers reads them.

Each program is one root owns (systemctl, and the relay's binary install puts in
/usr/local/bin), never mulebox itself: the owner's mulebox lives in the owner's home, where the
owner's user could change it, and a rule for it would be root for anyone who has that user. The
relay on alone opens nothing (the gateway's away mode, with its 2FA code, is the lock that
counts), and off only lowers exposure.
"""

from __future__ import annotations

import os
import re

from mulebox.relay import docker, paths
from mulebox.relay.system import System

PATH = "/etc/sudoers.d/mulebox-relay"   # no dot in the name: sudo skips files with one
VISUDO = "visudo"
ACTS = ("start", "stop", "enable", "disable")
USER_NAME = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
SYSTEMCTLS = ("/usr/bin/systemctl", "/bin/systemctl")


def owner(given: str | None, env: dict[str, str] | None = None) -> str | None:
    """Whose rule it is: `--owner`, else the user who ran sudo, else the user running plan; None
    for root, which needs no rule."""
    env = dict(os.environ) if env is None else env
    found = given or env.get("SUDO_USER") or env.get("USER") or env.get("LOGNAME")
    if not found or found == "root":
        return None
    return found


def valid(name: str) -> bool:
    return bool(USER_NAME.fullmatch(name))


def systemctl(system: System) -> str:
    """The full path of systemctl on the VPS, as sudo matches commands by it."""
    for path in SYSTEMCTLS:
        if system.layout.at(path).exists():
            return path
    return SYSTEMCTLS[0]


def text(owner_name: str, systemctl_path: str, docker_path: str | None = None) -> str:
    if not valid(owner_name):
        raise ValueError(f"not a user name: {owner_name!r}")
    unit = paths.SERVICE
    return (f"# mulebox relay: {paths.HEADER}.\n"
            f"# Lets {owner_name} switch the relay with no password (`mulebox away on|off` and "
            "`mulebox remote nodes on|off` from the dev machine), and nothing else.\n"
            f"{owner_name} ALL=(root) NOPASSWD: "
            + ", ".join(f"{systemctl_path} {act} {unit}" for act in ACTS) + "\n"
            + (f"{owner_name} ALL=(root) NOPASSWD: {_line(docker.until_argv(docker_path))}\n"
               if docker_path else
               f"{owner_name} ALL=({paths.USER}) NOPASSWD: {paths.BINARY} --state {paths.STATE} "
               "until\n"))


def _line(argv: list[str]) -> str:
    """A command line as sudoers reads it: `,`, `:`, `=` and `\\` in an argument escaped."""
    return " ".join(re.sub(r"([,:=\\])", r"\\\1", arg) for arg in argv)


def check_argv() -> tuple[str, ...]:
    return (VISUDO, "-cf", PATH)
