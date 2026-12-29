"""One step after another, each said as it is done. One that fails is said and the rest still go on;
the command then ends with an error that names them all, and running it again does what is left."""

from __future__ import annotations

from collections.abc import Callable

from mulebox.common.errors import MuleboxError

Say = Callable[[str], None]


class PowerError(MuleboxError):
    """A part of mulebox could not be stopped or started."""

    error_code = "power.failed"


class Steps:
    def __init__(self, say: Say) -> None:
        self.say, self.failed = say, []

    def do(self, what: str, work: Callable[[], object], said: str | None) -> bool:
        """`said` once `work` is done, nothing for None; `what` is its name when it fails."""
        try:
            work()
        except (MuleboxError, OSError) as exc:
            self.say(f"{what}: failed: {exc}")
            self.failed.append(what)
            return False
        if said:
            self.say(said)
        return True

    def end(self, left: str) -> None:
        if self.failed:
            raise PowerError(f"{', '.join(self.failed)} failed (see above); {left}")
