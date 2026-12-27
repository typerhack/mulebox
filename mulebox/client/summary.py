"""The short failure summary an agent reads instead of a huge log.

Pure: `LogTail` keeps the end of a log, `relevant_lines` picks what is worth reading from it
and `render` makes the summary. What is left out:

- everything after the worker's "containers" line: on a failed compose job the log ends with
  the logs of every container, which are rarely the failure and would push it out of view;
- progress: progress bars, download sizes, image layers, compose start-up lines, and text a
  terminal would have overwritten (`\\r`);
- runs of a line that differs only in its numbers, kept once with a count.

A line that reads as the failure stays even above the last lines: see `relevant_lines`.

The stage comes from the result: the coordinator works it out from the job's stage rows
(`common/status.py`, `failed_step`). Without one, from an older worker or a job that left no
rows, the only stage a log can show is a job that never started.
"""

from __future__ import annotations

import re
from typing import Any

from mulebox.client import fetch, report, rerun_lines, test_lines
from mulebox.common.ansi import strip_codes
from mulebox.common.network_errors import LOST
from mulebox.common.status import CONTAINER_LOGS_NOTE, ENDED_BADLY, FIX_NOTE, NOT_STARTED_NOTE

TAIL_BYTES = 256 * 1024  # room for the container logs (50 lines per service) and what precedes
MAX_LINES = 20
MAX_WIDTH = 300
MAX_EARLIER = 6  # the first failures explain the rest; a long list is what the log is for
SKIPPED = "[...]"
HINT_LINES = 6  # a network failure ends the job; one earlier in a log was survived
SIMILAR_RUN = 3  # shorter runs of similar lines stay: they may be different test failures
STAGE_START = "start"
# What next, for a job that ended with no word on the code (no exit code of its own).
NOT_THE_CODE = {
    report.EXIT_NOT_STARTED: "not a failed check, no project code ran. Do the fix below, or tell "
                             "your user when it is theirs",
    report.EXIT_INTERRUPTED: "not a failed check, its node stopped it. Run it again once",
}

_DIGITS = re.compile(r"\d+")
_LAYER_WORDS = ("Pulling fs layer|Pulling|Waiting|Downloading|Verifying Checksum|Extracting|"
                "Pull complete|Download complete|Already exists")
_COMPOSE_WORDS = ("Creating|Created|Starting|Started|Waiting|Healthy|Running|Pulling|Pulled|"
                  "Stopping|Stopped|Removing|Removed|Recreated|Recreate")
_PROGRESS = re.compile("|".join((
    r"\[[=#>.\- ]{4,}\]",  # [=====>    ]
    r"[█▉▊▋▌▍▎▏░▒▓]{2,}",  # bars
    # a test runner's dots, with no F or E among them, and how far it is
    r"^\s*[.sS]{20,}\s*(\d+ / \d+ +\(\s*\d+%\)|\[\s*\d+%\])?\s*$",
    r"^\s*\d{1,3}(\.\d+)?%",  # 45% ...
    r"\b\d+(\.\d+)?\s*[kKMG]?i?B\s*/\s*\d",  # 12MB/40MB
    r"^\s*Progress: resolved\b",  # pnpm
    r"^\s*(Downloading|Extracting|Fetching)\b",
    rf"^[0-9a-f]{{12}}: ({_LAYER_WORDS})\b",  # image layers
    rf"^\W*(Container|Network|Volume|Image) \S+\s+({_COMPOSE_WORDS})\s*$",  # compose up
)))
_FAILURE = re.compile("|".join((
    r"^\s*not ok\b",  # TAP: node --test, prove
    r"^\s*(FAIL|FAILED|ERROR)\b",  # vitest, jest, pytest
    r"^\s*[✖✕×]",  # mocha, vitest
    r"^\s*error(\[|:)",  # cargo, TAP's `error: |-`
    r"\b[A-Z]\w*Error\b:",  # TypeError: ...
    r"\berror TS\d+:",  # tsc
    r":\d+(:\d+)?: (fatal )?error\b",  # gcc, clang, go vet
    r"^\s*\d+:\d+\s+error\b",  # eslint
    r"\bFAILED\b",  # a gate script naming the part that failed
)))
_PART = re.compile(r"\bFAILED\b")  # one such line per failed part, so they outrank the details


class LogTail:
    """The last `keep` characters of a log, fed in pieces."""

    def __init__(self, keep: int = TAIL_BYTES) -> None:
        self.keep = keep
        self.text = ""
        self.cut = False

    def feed(self, text: str) -> None:
        joined = self.text + text
        self.cut = self.cut or len(joined) > self.keep
        self.text = joined[-self.keep:]


def _printable(line: str) -> str:
    return "".join(ch if ch.isprintable() or ch == "\t" else "?" for ch in line)


def _clean(raw: str) -> str:
    """What a terminal would show of one line: the last `\\r` piece, without escapes."""
    shown = strip_codes(raw).rstrip("\r")
    return _printable(shown.rsplit("\r", 1)[-1]).rstrip()


def _before_containers(text: str) -> str:
    """Without the container logs, but with the worker's last word when it stands after them."""
    at = text.find(CONTAINER_LOGS_NOTE)
    if at < 0:
        return text
    tail = text.rstrip().split("\n")[-2:]
    kept = [ln for ln in tail if ln.startswith((NOT_STARTED_NOTE, FIX_NOTE))]
    return text[:at] + "\n".join(kept)


def _collapse(lines: list[str]) -> list[str]:
    """A run of SIMILAR_RUN or more lines alike but for numbers becomes its last line."""
    out: list[str] = []
    index = 0
    while index < len(lines):
        shape = _DIGITS.sub("#", lines[index])
        end = index + 1
        while end < len(lines) and _DIGITS.sub("#", lines[end]) == shape:
            end += 1
        run = lines[index:end]
        out += run if len(run) < SIMILAR_RUN else [f"{run[-1]} (and {len(run) - 1} like it)"]
        index = end
    return out


def _earlier_failures(lines: list[str]) -> list[str]:
    """The lines that read as the failure, with what a `key: |-` header introduces. Past
    MAX_EARLIER, a line naming a failed part goes first, as forty errors in one part must not
    hide another part; then the earliest. In log order."""
    picked: list[int] = []
    for index, line in enumerate(lines):
        if _FAILURE.search(line):
            picked.append(index)
            if line.endswith("|-") and index + 1 < len(lines):
                picked.append(index + 1)
    picked = list(dict.fromkeys(picked))
    picked.sort(key=lambda index: (not _PART.search(lines[index]), index))
    return [lines[index] for index in sorted(picked[:MAX_EARLIER])]


def relevant_lines(tail: LogTail, limit: int = MAX_LINES) -> list[str]:
    """The last `limit` lines worth reading, after any earlier line that reads as the failure.

    A test runner prints its stack and totals after the message, which can push the message
    itself out of the last lines. Oldest first."""
    text = _before_containers(tail.text)
    raw = text.split("\n")
    if tail.cut:
        raw = raw[1:]  # its start is gone
    lines = [_clean(line) for line in raw]
    kept = _collapse([line for line in lines if line and not _PROGRESS.search(line)])
    earlier = _earlier_failures(kept[:-limit])
    shown = [*earlier, SKIPPED, *kept[-limit:]] if earlier else kept[-limit:]
    return [line[:MAX_WIDTH] for line in shown]


def wanted(result: dict[str, Any]) -> bool:
    """Passed and cancelled jobs have nothing to summarize."""
    return result.get("outcome") in ENDED_BADLY and not test_lines.failed_on_tests(result)


def _stage(result: dict[str, Any], lines: list[str]) -> str | None:
    stage = result.get("stage")
    if isinstance(stage, str) and stage:
        return stage
    return STAGE_START if any(ln.startswith(NOT_STARTED_NOTE) for ln in lines) else None


def _network_hint(lines: list[str]) -> list[str]:
    """A hint, not a verdict: the job ran and failed, and only someone reading it can tell why."""
    if any(LOST.search(line) for line in lines[-HINT_LINES:]):
        return ["this reads like a network failure, not a fault in the code: the last lines show "
                "a lost connection or lookup. If so, run it again (add --again)"]
    return []


def render(job_id: str, result: dict[str, Any], lines: list[str]) -> list[str]:
    """The summary as text lines; the exit code is the one this job's commands return."""
    out = [f"failure summary of job {job_id}"]
    stage = _stage(result, lines)
    if stage:
        out.append(f"failed stage: {stage}")
    code = report.exit_code_for(result)
    out.append(f"outcome: {result.get('outcome')}, exit code {code}")
    if result.get("exit_code") is None and code in NOT_THE_CODE:
        out.append(NOT_THE_CODE[code])
    out += rerun_lines.kept_lines(result.get("job"), result)
    out += fetch.kept_lines(job_id, result)
    out += _network_hint(lines)
    if lines:
        out.append(f"last lines of the log, without progress and container logs "
                   f"(full log: mulebox logs {job_id}):")
        out += [f"| {line}" for line in lines]
    else:
        out.append("the log has nothing else to show")
    return out
