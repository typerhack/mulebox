"""How far a job's tests have come, as its output says (docs/design.md, Progress). Pure.

Fed with the job's redacted output lines, one at a time, and the stage it is in. `reading()`
gives what the worker reports in a heartbeat's `activity.progress`, or None while nothing was
seen; `clean` keeps only known keys and types of one off the wire. The coordinator turns a
reading into a percentage (common/progress.py), as only it knows the job's history.

- `counter`: a runner's own count of the whole run, `{"runner", "done", "total"}`: pytest's
  `[ 45%]` at the end of a line (done 45 of 100), Playwright's `[120/340]` (its line reporter)
  or the number on a list reporter's line against its `Running 340 tests`, or the characters of
  its dot reporter (CI's default), also with a server's log going on after them. Cargo counts one test
  binary at a time, so its `running N tests` lines are summed as they come, as `announced`.
- `seen`: per runner, tests whose own line has come (cargo's `test x ... ok`, pytest's `-v`
  `::test PASSED`, Go's `--- PASS:`, XCTest's `Test Case '...' passed`, Playwright's list
  lines), or a test file's count as it ends (vitest's `✓ a.test.ts (6 tests)`), for comparing
  with the count of the last passing run. A line of a runner's progress characters alone
  (`progress_only`: PHPUnit's, Pest's or pytest's dots, a character per test) adds its dots, the
  tests that passed: `phpunit` when it ends in PHPUnit's count (`  63 / 120 ( 52%)`, also its
  `counter`), `pytest` when it ends in its percentage, else `dots`. With no count of its own, a
  line is read so only while a runner is known to run (its banner came, or a reading of its) and
  with at least MIN_DOTS characters, so a shell's `...` or `END.` stays plain output. `line`
  says whether the line was one: such a line is never shown as a job's last line (M33.13).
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
SEEN = ("cargo", "pytest", "go", "xctest", "playwright", "vitest", "phpunit", "dots")

_PYTEST_PCT = re.compile(r"\S.*\s\[\s?(\d{1,3})%\]\s*$|\[gw\d+\] \[\s?(\d{1,3})%\] ")  # or xdist
_PYTEST_TEST = re.compile(r"::\S+ (PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b")
_PW_LINE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s.*\s\u203a\s")  # not ninja's "[3/40] Building"
_PW_LIST = re.compile(r"^\s*\S{1,2}\s+(\d+)\s+.*\s›\s")  # "  ✓  12 [chromium] › a.spec.ts"
# Playwright's dot reporter, a character per test that ended: passed, skipped, flaky, failed, timed
# out; a "×" is a try that runs again. What the test server logs goes on in the same line.
_PW_DOTS = re.compile(r"^(?:[·°±×]|[FT]+(?=[·°±×]|\[WebServer\]|$))+")
_CARGO_RUN = re.compile(r"^running (\d+) tests?$")
_CARGO_TEST = re.compile(r"^test \S.* \.\.\. (ok|FAILED|ignored)\b")
_XC_TEST = re.compile(r"^Test Case '.+' (passed|failed|skipped)")
# vitest's line for a test file that ended: mark, its project's label if any, the file, the count
_VITEST_FILE = re.compile(r"^\s?[✓×↓❯]\s+(?:\S+\s+)?\S+\.(?:test|spec)\.[cm]?[jt]sx?\s+"
                          r"\((\d+) tests?\b")
# a runner's progress characters alone, one per test (PHPUnit and Pest: . F E W S R I D N !;
# pytest: . F E s x X), perhaps with PHPUnit's count or pytest's percentage at the end
_DOTS = re.compile(r"^\s*([.FEWSRIDNsxX!]+)\s*"
                   r"(?:(\d+)\s*/\s*(\d+)\s*\(\s*\d{1,3}%\)|(\[\s?\d{1,3}%\]))?\s*$")
MIN_DOTS = 5  # with no count of the runner's own, a shorter run ("...", "END.") is plain output
# a test runner starting: PHPUnit's banner, Pest's, pytest's session line
_RUNNER_START = re.compile(r"^(?:PHPUnit \d+\.\d+|\s*Pest(?:PHP)?\b|=+ test session starts =+$)")


def _dots(line: str, known: bool) -> re.Match[str] | None:
    """The line as a test runner's progress characters, None when it may be anything else. One
    ending in the runner's own count is; a bare run of them only while a runner is known to run
    (`known`), with at least MIN_DOTS of them and a dot among them."""
    match = _DOTS.match(line)
    if match is None:
        return None
    if match[2] or match[4]:
        return match
    chars = match[1]
    return match if known and len(chars) >= MIN_DOTS and "." in chars else None


def progress_only(raw: str, known: bool) -> bool:
    """Whether a line is only a runner's progress characters, never a job's last line. `known`:
    a test runner is known to run (its banner or a reading of its came)."""
    return _dots(test_counts.plain(raw), known) is not None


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
        self._pw_ended = 0  # by the dot reporter's characters
        self._started = False  # a test runner's banner came

    def step(self, stage: str | None) -> None:
        """The stage the next lines belong to; a new one forgets the last one's readings."""
        if stage != self._stage:
            self._stage = stage
            self._reset()

    @property
    def known(self) -> bool:
        """Whether a test runner is known to run in this stage."""
        return self._started or self.runner is not None

    def line(self, raw: str) -> bool:
        """Read one line; True when it is only a runner's progress characters (never shown)."""
        line = test_counts.plain(raw)
        if _RUNNER_START.match(line):
            self._started = True
        if match := _PYTEST_PCT.match(line):
            self.counter = {"runner": "pytest", "done": min(100, int(match[1] or match[2])),
                            "total": 100}
            self.runner = "pytest"
        if match := _dots(line, self.known):
            self._dot_line(match)
            return True
        if match := _PW_LINE.match(line):
            self._count("playwright", int(match[1]), int(match[2]))
        elif match := test_counts.PW_START.match(line):
            self._pw_total, self._pw_ended = int(match[1]), 0
        elif self._pw_total and (match := _PW_DOTS.match(line)):
            self._pw_ended += len(match[0]) - match[0].count("×")
            self._count("playwright", self._pw_ended, self._pw_total)
            if passed := match[0].count("·") + match[0].count("±"):
                self._saw("playwright", passed)
            return match[0] == line.strip()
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
        return False

    def _dot_line(self, match: re.Match[str]) -> None:
        """PHPUnit's line ends in its count of the whole run, pytest's in its percentage (its
        counter, read above); Pest's compact dots have none."""
        runner = "phpunit" if match[2] else "pytest" if match[4] else "dots"
        if match[2]:
            self._count(runner, int(match[2]), int(match[3]))
        self._saw(runner, match[1].count("."))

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
