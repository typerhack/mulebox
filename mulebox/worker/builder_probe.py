"""Whether walled builds work on this node, proven before `walled-build` is offered (design.md,
Compose from away, stage 3; M27.8).

The rule's file alone proves neither that AppArmor loaded it nor that the sandbox starts, so the
worker starts the builder itself, with the exact options a job's has (builder_options.py), on no
network, and builds from a context inside it a RUN line that must print: about 2 s, beside the
loop (background.py), once the worker can wall a compose job, then again every 6 hours, as Docker
or the builder's image may have changed. On a kernel that restricts user namespaces and has no
rule, nothing is tried: it could not pass, and the image would be pulled for nothing. The image
is pulled by the node's engine from Docker Hub, as a job's are, the first time only.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from mulebox.common import apparmor_rule, isolation
from mulebox.common.log import get_logger
from mulebox.worker import background, builder_options

LOG = get_logger("worker.builder_probe")
AGAIN_S = 6 * 3600.0
NAME = "mulebox-builder-probe"
MARK = "mulebox-sandbox-ok"
_SCRIPT = ("set -e; mkdir -p /tmp/p/lib; cp /bin/busybox /tmp/p/; cp /lib/ld-musl-*.so.1 /tmp/p/lib/;"
           " printf 'FROM scratch\\nCOPY . /\\nRUN [\"/busybox\", \"echo\", \"" + MARK + "\"]\\n'"
           " > /tmp/p/Dockerfile; buildctl build --progress plain --frontend dockerfile.v0"
           " --local context=/tmp/p --local dockerfile=/tmp/p 2>&1")
Run = Callable[[Sequence[str], float], tuple[int, str]]


def _run(argv: Sequence[str], timeout_s: float) -> tuple[int, str]:
    try:
        done = subprocess.run(list(argv), capture_output=True, text=True, timeout=timeout_s,
                              check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    return done.returncode, done.stdout + done.stderr


@dataclass
class Result:
    ok: bool
    why: str


def probe(run: Run = _run, restricted: bool | None = None) -> Result:
    """Start the builder as a job would, build a RUN line, remove it all."""
    needs_rule = apparmor_rule.restricted() if restricted is None else restricted
    if needs_rule and not apparmor_rule.installed():
        return Result(False, "the kernel restricts user namespaces and the builder rule is not "
                             "installed (mulebox setup prints the line)")
    if run(["docker", "image", "inspect", builder_options.IMAGE], 30)[0] != 0:
        code, out = run(["docker", "pull", "--quiet", builder_options.IMAGE], 1800)
        if code != 0:
            return Result(False, f"the builder's image could not be pulled: {out.strip()[-200:]}")
    run(["docker", "rm", "--force", "--volumes", NAME], 30)
    empty = Path("/dev/null")
    argv = [*builder_options.run_args(NAME, "none", [], empty, restricted=needs_rule),
            builder_options.IMAGE]
    try:
        code, out = run(argv, 60)
        if code != 0:
            return Result(False, f"the builder did not start: {out.strip()[-200:]}")
        for _ in range(40):
            if run(["docker", "exec", NAME, "buildctl", "debug", "workers"], 10)[0] == 0:
                break
            time.sleep(0.25)
        code, out = run(["docker", "exec", NAME, "sh", "-c", _SCRIPT], 120)
        if MARK not in out:
            lines = [line for line in out.splitlines() if "error" in line.lower()]
            return Result(False, f"the builder's sandbox did not start: "
                                 f"{(lines or [out.strip()])[-1][-200:]}")
        return Result(True, "a RUN line ran in the builder's sandbox")
    finally:
        run(["docker", "rm", "--force", "--volumes", NAME], 30)


class Watch:
    """The probe's last result, asked for beside the loop."""

    def __init__(self, ask: Callable[[], Result] = probe, enabled: bool = False) -> None:
        self._ask = ask
        self.enabled = enabled  # by the worker's service alone (commands.py), never by a test
        self._task: background.Task | None = None
        self._result: Result | None = None
        self._at = 0.0

    def _work(self) -> None:
        self._result = self._ask()
        LOG.info("walled builds %s: %s", "work" if self._result.ok else "do not work",
                 self._result.why)

    def offered(self, offers: Sequence[str], now: float | None = None) -> list[str]:
        """`walled-build` when a compose job can be walled here and the probe passed."""
        if not self.enabled or isolation.WALLED_COMPOSE not in offers:
            return []
        now = time.monotonic() if now is None else now
        running = self._task is not None and not self._task.done
        if not running and (self._task is None or now - self._at >= AGAIN_S):
            self._at = now
            self._task = background.start_thread(self._work)
        return [isolation.WALLED_BUILD] if self._result and self._result.ok else []

    @property
    def result(self) -> Result | None:
        return self._result


WATCH = Watch()


def works() -> bool:
    """Whether the last probe passed, so a walled job's `build:` is made here."""
    return bool(WATCH.result and WATCH.result.ok)
