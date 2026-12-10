"""`mulebox setup <machine> --queued [--behind]`: an upgrade that waits its turn (M16.5).

The new version goes to the machine at once and the dev machine is free again: on the machine it
is a row in the line (coordinator/upgrades.py, worker/upgrade_wait.py). By default it goes
next, so nothing new starts there and it installs as soon as the running jobs end; `--behind`
lets the jobs already waiting go first. It shows in `mulebox queue` and on the dashboard,
`mulebox status <id>` follows it, and `mulebox cancel <id>` takes it back while it waits.
"""

from __future__ import annotations

import shlex
import tempfile
import time
from pathlib import Path
from typing import Any, NamedTuple

from mulebox.client import actor, setup, setup_rust, sshio, upgrade_rust
from mulebox.common import ssh
from mulebox.common.errors import MuleboxError
from mulebox.version import get_version
from mulebox.common.status import PREPARE, SEND, UPGRADE_STEPS

_TOO_OLD = "invalid choice: 'upgrade-queue'"


class TooOld(setup.SetupError):
    """The machine could not put the upgrade in line: its mulebox, or its coordinator's,
    predates queued upgrades (0.89.0). Nothing was left in line."""


class Queued(NamedTuple):
    job_id: str
    steps: list[dict[str, Any]]  # prepare and send, done here before the row was made (M32.3)


def _step(name: str, started: float, ended: float) -> dict[str, Any]:
    return {"seq": UPGRADE_STEPS.index(name), "stage": name, "started_at": started,
            "finished_at": ended, "exit_code": 0}


def run(target: str, say: setup.Say, behind: bool = False, follow: bool = False) -> Queued:
    """Put the upgrade in line on `target`. `follow`: the caller follows it here (`setup
    --when-idle`, client/setup_follow.py), so the hints to follow it are left out."""
    if not follow:
        say(f"checking the login to {target}")
        setup.check_login(target)
    folder = f".mulebox/tmp/upgrade-{time.strftime('%Y%m%d-%H%M%S')}"
    with tempfile.TemporaryDirectory(prefix="mulebox-setup-") as local:
        began = time.time()
        rust = upgrade_rust.gather(target, get_version(), say,
                                   Path.home() / setup_rust.BIN / "mulebox-link")
        bundle, _ = setup._pack(Path(local), rust)
        packed = time.time()
        unpack = f'mkdir -p "$HOME/{folder}" && tar xzf - -C "$HOME/{folder}"'
        sent = sshio.run_with_file(target, ["sh", "-c", unpack], bundle,
                                   connect_timeout_s=setup.CONNECT_S)
    sshio.check_exit(target, ["tar"], sent.exit_code, sent.stderr)
    script = (f'exec "$HOME/{setup.PROGRAM}" upgrade-queue --bundle "$HOME/{folder}"'
              f'{" --behind" if behind else ""} --client {shlex.quote("setup by " + actor.who_text())}')
    done = ssh.run_remote(target, ["sh", "-c", script], timeout_s=setup.LOGIN_TIMEOUT_S,
                          connect_timeout_s=setup.CONNECT_S, check=False)
    ended = time.time()
    out, err = done.stdout.decode(errors="replace"), done.stderr.decode(errors="replace")
    if done.exit_code != 0:
        if _TOO_OLD in err:
            raise TooOld(f"the mulebox on {target} is older than queued upgrades; "
                         "upgrade it once with --when-idle")
        raise TooOld(f"{target} did not take the upgrade: {err.strip()}")
    try:
        job_id, version, *place = out.split()
    except ValueError:
        raise MuleboxError(f"{target} answered {out!r}") from None
    where = f"#{place[0]} in line" if place else "in line"
    nothing = ("nothing new starts there until it is done" if not behind
               else "the jobs already waiting go first")
    say(f"upgrade to {version} is {where} on {target} as {job_id}; {nothing}")
    if not follow:
        say(f"follow it: mulebox status {job_id}; take it back while it waits: "
            f"mulebox cancel {job_id}")
    return Queued(job_id, [_step(PREPARE, began, packed), _step(SEND, packed, ended)])
