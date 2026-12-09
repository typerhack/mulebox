"""How far a job's tests have come, as its output says (docs/design.md, Progress). Pure.

Fed with the job's redacted output lines, one at a time, and the stage it is in. `reading()`
gives what the worker reports in a heartbeat's `activity.progress`, or None while nothing was
seen; `clean` keeps only known keys and types of one off the wire. The coordinator turns a
reading into a percentage (common/progress.py), as only it knows the job's history.

- `counter`: a runner's own count of the whole run, `{"runner", "done", "total"}`: pytest's
  `[ 45%]` at the end of a line (done 45 of 100), Playwright's `[120/340]` (its line reporter)
  or the number on a list reporter's line against its `Running 340 tests`. Cargo counts one test
  binary at a time, so its `running N tests` lines are summed as they come, as `announced`.
- `seen`: per runner, tests whose own line has come (cargo's `test x ... ok`, pytest's `-v`
  `::test PASSED`, Go's `--- PASS:`, XCTest's `Test Case '...' passed`, Playwright's list
  lines), or a test file's count as it ends (vitest's `✓ a.test.ts (6 tests)`), for comparing
  with the count of the last passing run.
- `runner`: the runner whose line came last, so a gate running two suites is read for the one
  running now.

A reading belongs to its stage: a new stage starts from nothing, so tests counted in `command`
are not carried into `cleanup`. A line is read only for patterns its runner alone prints.
"""

from __future__ import annotations

import re
from typing import Any

from mulebox.common import test_counts

MAX_NAME = 40
MAX_COUNT = 10_000_000
# runners: test_counts.py's names, so a count compares with the last pass's
WHOLE_RUN = ("pytest", "playwright")  # whose counter covers the whole run
SEEN = ("cargo", "pytest", "go", "xctest", "playwright", "vitest")

_PYTEST_PCT = re.compile(r"\S.*\s\[\s?(\d{1,3})%\]\s*$|\[gw\d+\] \[\s?(\d{1,3})%\] ")  # or xdist
_PYTEST_TEST = re.compile(r"::\S+ (PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b")
_PW_LINE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s.*\s\u203a\s")  # not ninja's "[3/40] Building"
_PW_LIST = re.compile(r"^\s*\S{1,2}\s+(\d+)\s+.*\s›\s")  # "  ✓  12 [chromium] › a.spec.ts"
_CARGO_RUN = re.compile(r"^running (\d+) tests?$")
_CARGO_TEST = re.compile(r"^test \S.* \.\.\. (ok|FAILED|ignored)\b")
_XC_TEST = re.compile(r"^Test Case '.+' (passed|failed|skipped)")
# vitest's line for a test file that ended: mark, its project's label if any, the file, the count
_VITEST_FILE = re.compile(r"^\s?[✓×↓❯]\s+(?:\S+\s+)?\S+\.(?:test|spec)\.[cm]?[jt]sx?\s+"
                          r"\((\d+) tests?\b")


class ProgressLines:
    def __init__(self) -> None:
        self._stage: str | None = None
        self._reset()

    def _reset(self) -> None:
        self.counter: dict[str, Any] | None = None
        self.seen: dict[str, int] = {}
        self.runner: str | None = None
        self.announced = 0
        self._pw_total: int | None = None

    def step(self, stage: str | None) -> None:
        """The stage the next lines belong to; a new one forgets the last one's readings."""
        if stage != self._stage:
            self._stage = stage
            self._reset()

    def line(self, raw: str) -> None:
        line = test_counts.plain(raw)
        if match := _PYTEST_PCT.match(line):
            self.counter = {"runner": "pytest", "done": min(100, int(match[1] or match[2])),
                            "total": 100}
            self.runner = "pytest"
        if match := _PW_LINE.match(line):
            self._count("playwright", int(match[1]), int(match[2]))
        elif match := test_counts.PW_START.match(line):
            self._pw_total = int(match[1])
        elif self._pw_total and (match := _PW_LIST.match(line)):
            self._count("playwright", int(match[1]), self._pw_total)
            self._saw("playwright")
        elif match := _CARGO_RUN.match(line):
            self.announced += int(match[1])
        elif _CARGO_TEST.match(line):
            self._saw("cargo")
        elif _PYTEST_TEST.search(line):
            self._saw("pytest")
        elif test_counts.GO_TEST.match(line):
            self._saw("go")
        elif _XC_TEST.match(line):
            self._saw("xctest")
        elif match := _VITEST_FILE.match(line):
            self._saw("vitest", int(match[1]))

    def _count(self, runner: str, done: int, total: int) -> None:
        if 0 < total and 0 <= done <= total:
            known = self.counter if (self.counter or {}).get("runner") == runner else None
            done = max(done, known["done"]) if known and known["total"] == total else done
            self.counter = {"runner": runner, "done": done, "total": total}
            self.runner = runner

    def _saw(self, runner: str, tests: int = 1) -> None:
        self.seen[runner] = self.seen.get(runner, 0) + tests
        self.runner = runner

    def reading(self) -> dict[str, Any] | None:
        if self.counter is None and not self.seen and not self.announced:
            return None
        return {"counter": self.counter, "seen": dict(self.seen), "runner": self.runner,
                "announced": self.announced or None}


def _count(value: Any) -> int | None:
    ok = isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_COUNT
    return value if ok else None


def _name(value: Any) -> str | None:
    return value[:MAX_NAME] if isinstance(value, str) and value else None


def clean(value: Any) -> dict[str, Any] | None:
    """A reading off the wire with only its known keys and types, None when it is not one."""
    if not isinstance(value, dict):
        return None
    counter = value.get("counter")
    if isinstance(counter, dict):
        done, total = _count(counter.get("done")), _count(counter.get("total"))
        name = _name(counter.get("runner"))
        ok = name and done is not None and total and done <= total
        counter = {"runner": name, "done": done, "total": total} if ok else None
    else:
        counter = None
    seen = value.get("seen") if isinstance(value.get("seen"), dict) else {}
    seen = {name[:MAX_NAME]: n for name, value in list(seen.items())[:len(SEEN)]
            if isinstance(name, str) and (n := _count(value))}
    return {"counter": counter, "seen": seen, "runner": _name(value.get("runner")),
            "announced": _count(value.get("announced")) or None}
