"""What the relay's commands ask of the VPS: who runs them, what it has, and the programs they
run (systemctl, the web server, useradd, certbot, the relay's own binary). One object, so the
tests give a stand-in."""

from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from mulebox.relay import paths
from mulebox.relay.errors import RelayError

SUDO_FIX = 'run it as root: `sudo "$(command -v mulebox)" relay ...`'


@dataclass
class Done:
    code: int
    out: str = ""
    err: str = ""


@dataclass
class System:
    """The real VPS."""

    layout: paths.Layout = field(default_factory=paths.Layout)

    def is_root(self) -> bool:
        return os.geteuid() == 0

    def kind(self) -> str:
        return platform.system()

    def machine(self) -> str:
        return platform.machine()

    def resolve(self, name: str) -> list[str]:
        """The addresses `name` has in DNS, as this machine's resolver gives them."""
        try:
            infos = socket.getaddrinfo(name, 443, proto=socket.IPPROTO_TCP)
        except OSError:
            return []
        return sorted({str(info[4][0]) for info in infos})

    def own_addresses(self) -> list[str]:
        """This machine's global addresses, from `ip` (none where there is no `ip`)."""
        done = self.run(["ip", "-o", "addr", "show", "scope", "global"], changes=False)
        return [m.split("/")[0] for m in re.findall(r"\binet6? (\S+)", done.out)]

    def has(self, program: str) -> bool:
        return shutil.which(program) is not None or Path("/usr/sbin", program).exists()

    def which(self, program: str) -> str | None:
        return shutil.which(program)

    def has_systemd(self) -> bool:
        return Path("/run/systemd/system").is_dir()

    def run(self, argv: Sequence[str], *, user: str | None = None,
            changes: bool = True) -> Done:
        """Runs `argv` (as `user`, when given). `changes`: whether it changes the machine (the
        test stand-in keeps the two apart)."""
        try:
            done = subprocess.run(list(argv), capture_output=True, text=True, timeout=600,
                                  check=False, stdin=subprocess.DEVNULL, user=user,
                                  group=user)
        except (OSError, subprocess.SubprocessError) as exc:
            return Done(127, err=str(exc))
        return Done(done.returncode, done.stdout, done.stderr)


def require_root(system: System) -> None:
    if not system.is_root():
        raise RelayError("this changes the VPS (a service, a user, the web server) and needs "
                         "root", error_code="relay.not_root", fix=SUDO_FIX)


def has_user(system: System, name: str = paths.USER) -> bool:
    return system.run(["id", "-u", name], changes=False).code == 0
