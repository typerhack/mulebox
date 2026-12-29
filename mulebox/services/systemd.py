"""mulebox's services as systemd user units (Linux nodes).

The unit files ship in the package (`mulebox/machine/systemd/`) and are copied into
`~/.config/systemd/user/`. All of them are copied; the coordinator, worker and dashboard are
enabled by `install` for the node's roles, the runner template per runner by `mulebox runner add`.
A runner may be in a job when this runs, so its CPU share is set in place, never by a restart.
A runner is the template's instance `mulebox-runner@<name>.service`, which runs
`~/.mulebox/runners/<name>/run.sh`; pausing it is systemd's freezer, boosting its CPU and IO weight.
On a node with slices (M16.14 step 5) the worker may run a listening runner as a system unit in
a slice of its own instead (runners/sliced_services.py); `runner_stop` stops that one too.
"""

from __future__ import annotations

import getpass
import os
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from mulebox.common import command
from mulebox.services.base import MISSING, PREFIX, RUNNING, STOPPED, ServiceError, Say, \
    check_name, check_runner, wanted

RUNNER_TEMPLATE = "mulebox-runner@.service"
RUNNER_WEIGHT = 50  # a runner's, as in its template
SHARE = (f"CPUWeight={RUNNER_WEIGHT}", f"IOWeight={RUNNER_WEIGHT}")
RUNNERS = Path(".mulebox") / "runners"  # the only folder the template runs runners from


def unit(name: str) -> str:
    return f"{PREFIX}{check_name(name)}.service"


def runner_unit(name: str) -> str:
    return f"{PREFIX}runner@{check_runner(name)}.service"


def shipped_units() -> dict[str, bytes]:
    folder = resources.files("mulebox.machine") / "systemd"
    return {entry.name: entry.read_bytes() for entry in folder.iterdir()
            if entry.name.endswith(".service")}


class SystemdServices:
    kind = "systemd"

    def __init__(self, home: Path | None = None, run: command.Runner = command.run,
                 slices: Path | None = None) -> None:
        self.home = home or Path.home()
        self._run = run
        self.slices = slices  # mulebox-slices' socket (manager.py), None: runners never in slices
        self.unit_dir = self.home / ".config" / "systemd" / "user"

    def _systemctl(self, *args: str, check: bool = True):
        done = self._run(["systemctl", "--user", *args])
        if check and done.returncode != 0:
            raise ServiceError(f"`systemctl --user {' '.join(args)}` failed: "
                               f"{(done.stderr or '').strip()}")
        return done

    def install(self, roles: Sequence[str], say: Say) -> None:
        self.unit_dir.mkdir(parents=True, exist_ok=True)
        for name, text in sorted(shipped_units().items()):
            draft = self.unit_dir / f"{name}.new.{os.getpid()}"
            draft.write_bytes(text)
            draft.chmod(0o644)
            draft.replace(self.unit_dir / name)
        self._systemctl("daemon-reload")
        runners = self._systemctl("list-units", "--plain", "--no-legend", f"{PREFIX}runner@*",
                                  check=False).stdout or ""
        for line in runners.splitlines():
            if words := line.split():
                self._systemctl("set-property", "--runtime", words[0], *SHARE, check=False)
        for name in wanted(roles):
            if self.state(name) == RUNNING:
                self._systemctl("enable", "--quiet", unit(name))
                self._systemctl("restart", unit(name))
                say(f"Restarted {unit(name)}.")
            else:
                self._systemctl("enable", "--now", "--quiet", unit(name))
                say(f"Enabled and started {unit(name)}.")

    def restart(self, name: str) -> None:
        self._systemctl("restart", unit(name))

    def stop(self, name: str) -> None:
        self._systemctl("disable", "--now", unit(name))

    def start(self, name: str) -> None:
        self._systemctl("enable", "--now", "--quiet", unit(name))

    def is_on(self, name: str) -> bool:
        if self.state(name) == MISSING:
            return False
        done = self._systemctl("is-enabled", "--quiet", unit(name), check=False)
        return done.returncode == 0 or self.state(name) == RUNNING

    def halt(self, name: str) -> None:
        self._systemctl("stop", unit(name))

    def state(self, name: str) -> str:
        if not (self.unit_dir / unit(name)).is_file():
            return MISSING
        done = self._systemctl("is-active", "--quiet", unit(name), check=False)
        return RUNNING if done.returncode == 0 else STOPPED

    def instance(self, name: str) -> str | None:
        if self.state(name) != RUNNING:
            return None
        shown = self._systemctl("show", "-p", "InvocationID", "--value", unit(name), check=False)
        return (shown.stdout or "").strip() or None

    def logs_argv(self, names: Sequence[str], follow: bool) -> list[str]:
        units = [arg for n in names for arg in ("-u", f"{PREFIX}{check_name(n)}")]
        return ["journalctl", "--user", *units, "-n", "200", *(["-f"] if follow else [])]

    def detach(self, name: str, argv: Sequence[str]) -> None:
        """A transient unit of its own, gone once it ends."""
        if not name.startswith(PREFIX):
            raise ServiceError(f"refusing unit name {name!r}: not a {PREFIX}* unit")
        done = self._run(["systemd-run", "--user", f"--unit={name}", "--collect", "--quiet",
                          *argv])
        if done.returncode != 0:
            raise ServiceError(f"could not start {name}: {(done.stderr or '').strip()}")

    def boot_note(self) -> str | None:
        user = os.environ.get("USER") or getpass.getuser()
        try:
            shown = self._run(["loginctl", "show-user", user, "-p", "Linger"]).stdout or ""
            if shown.strip() != "Linger=no":
                return None
            if self._run(["loginctl", "--no-ask-password", "enable-linger", user]).returncode == 0:
                return None
        except command.CommandError:  # no loginctl: nothing to say
            return None
        return (f"Lingering is off for {user}, so the mulebox services stop when you log out.\n"
                "To keep them running after logout (and start them at boot), run once:\n"
                f"    sudo loginctl enable-linger {user}")

    # --- GitHub runners ---------------------------------------------------------------------

    def runner_check(self, runners: Path) -> None:
        template = self.unit_dir / RUNNER_TEMPLATE
        if not template.is_file():
            raise ServiceError(f"{template} is missing; rerun the mulebox installer")
        expected = Path(os.path.realpath(self.home / RUNNERS))
        if Path(os.path.realpath(runners)) != expected:
            raise ServiceError(f"the runners root is {runners}, but {RUNNER_TEMPLATE} runs "
                               f"runners from {expected}; set roots.runners to {expected} in "
                               "node.toml")

    def runner_start(self, name: str, folder: Path) -> None:
        self._systemctl("daemon-reload")
        self._systemctl("enable", "--now", runner_unit(name))

    def runner_stop(self, name: str) -> None:
        _close_listening(name, self.slices)
        self._systemctl("disable", "--now", runner_unit(name))
        # A runner stopped mid-listen can leave its unit `failed`, which systemd goes on listing.
        self._systemctl("reset-failed", runner_unit(name), check=False)

    def runner_restart(self, name: str) -> None:
        """A runner the worker runs in its slice is stopped there and restarted as its user
        unit; the worker moves it back once it is idle."""
        if self._listening(name):
            _close_listening(name, self.slices)
        self._systemctl("restart", runner_unit(name))

    def runner_enabled(self, name: str) -> bool:
        """Whether the owner has it on (`runner add`, `runner start`), whichever layout runs it."""
        done = self._systemctl("is-enabled", "--quiet", runner_unit(name), check=False)
        return done.returncode == 0

    def runner_on(self, name: str) -> bool:
        return self.runner_enabled(name) or self.runner_state(name) == RUNNING

    def runner_user_active(self, name: str) -> bool:
        return self._systemctl("is-active", "--quiet", runner_unit(name),
                               check=False).returncode == 0

    def runner_halt(self, name: str) -> None:
        """Stop its user unit, left enabled: the worker runs it in its slice meanwhile."""
        self._systemctl("stop", runner_unit(name))
        self._systemctl("reset-failed", runner_unit(name), check=False)

    def runner_resume(self, name: str) -> None:
        self._systemctl("start", runner_unit(name))

    def runner_state(self, name: str) -> str:
        done = self._systemctl("is-active", "--quiet", runner_unit(name), check=False)
        return RUNNING if done.returncode == 0 or self._listening(name) else STOPPED

    def _listening(self, name: str) -> bool:
        """Whether the runner listens in its slice (a system unit, read with no privilege)."""
        if self.slices is None or not self.slices.exists():
            return False
        from mulebox.common.slices_feature import listen_unit

        done = self._run(["systemctl", "show", listen_unit(check_runner(name)),
                          "--property=ActiveState"])
        return done.returncode == 0 and "ActiveState=active" in (done.stdout or "")

    def _running_unit(self, name: str) -> str:
        """The unit a runner's run is in: its `--once` round's while one runs, else its own."""
        try:
            return once_unit(name) if self.once_state(name)[0] else runner_unit(name)
        except ServiceError:
            return runner_unit(name)

    def runner_freeze(self, name: str, on: bool) -> None:
        self._systemctl("freeze" if on else "thaw", self._running_unit(name))

    def runner_boost(self, name: str, on: bool) -> None:
        from mulebox.worker.controls import BOOST_WEIGHT

        weight = BOOST_WEIGHT if on else RUNNER_WEIGHT
        self._systemctl("set-property", "--runtime", self._running_unit(name), f"CPUWeight={weight}",
                        f"IOWeight={weight}")

    def runner_group(self, name: str) -> int | None:
        return None  # its control group is read instead (worker/cgroups.py runner_group)

    # --- A runner's `--once` round (M16.12 step 3) ----------------------------------------

    def once_start(self, name: str, folder: Path) -> None:
        """Run `folder`/run.sh --once as a unit of its own for one round: the runner's share,
        its stop passed on as its service's, no restart and nothing at boot."""
        self._systemctl("reset-failed", once_unit(name), check=False)
        done = self._run(["systemd-run", "--user", "--quiet", f"--unit={once_unit(name)}",
                          f"--working-directory={folder}", "-E", "RUNNER_MANUALLY_TRAP_SIG=1",
                          *(f"--property={p}" for p in (*SHARE, "KillMode=mixed",
                                                        "TimeoutStopSec=5min")),
                          str(folder / "run.sh"), "--once"])
        if done.returncode != 0:
            raise ServiceError(f"could not start {once_unit(name)}: {(done.stderr or '').strip()}")

    def once_state(self, name: str) -> tuple[bool, int | None]:
        """(whether its round runs, the exit status of the last one when known)."""
        done = self._systemctl("show", once_unit(name), "--property=ActiveState,ExecMainStatus")
        fields = dict(line.split("=", 1) for line in (done.stdout or "").splitlines() if "=" in line)
        status = fields.get("ExecMainStatus", "")
        return (fields.get("ActiveState") in ("active", "activating", "deactivating"),
                int(status) if status.isdigit() else None)

    def once_stop(self, name: str) -> None:
        """Stop its round; raises when it still runs after."""
        self._systemctl("stop", once_unit(name), check=False)
        if self.once_state(name)[0]:
            raise ServiceError(f"{once_unit(name)} still runs after a stop")
        self._systemctl("reset-failed", once_unit(name), check=False)


def _close_listening(name: str, path: Path | None) -> None:
    """Close the runner's slot at mulebox-slices, where the worker may run it; nothing when the
    node has no such service. A failure is left to the worker's sweep."""
    from mulebox.worker.slices_client import SlicesClient, SlicesError

    if path is None or not path.exists():
        return
    client = SlicesClient(path)
    try:
        if any(unit.get("slot") == name for unit in client.list()):
            client.close(name)
    except SlicesError:
        pass
    finally:
        client.close_connection()


def once_unit(name: str) -> str:
    return f"{PREFIX}runner-once@{check_runner(name)}.service"
