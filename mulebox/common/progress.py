"""How far a running job has come, from the best signal there is (docs/design.md, Progress).

Pure: the worker's reading of the output (common/progress_lines.py), the counts of the last
passing run of the same job, the usual length of each stage (coordinator/usual.py) and the job's
stage rows in; one dict out, or None when nothing tells. In order:

1. `counter`: the runner's own count of the whole run, pytest's `[ 45%]` or Playwright's
   `[120/340]`. Exact for that runner; another suite in the same gate is not in it.
2. `tests`: the tests of the runner running now whose own line has come, against the count of
   that runner in the last passing run of the job. Cargo counts one test binary at a time, so
   its run is read this way when there is a last pass.
3. `counter` for cargo with no last pass: its tests so far against those its binaries announced
   so far, which grows as each binary starts.
4. `stages`: the stages done and the time in the current one, each at most its usual length,
   against the usual length of every stage, from at least usual.MIN_RUNS passed runs.

5. `count`, asked for with `count=True`: the tests of the runner running now whose own line has
   come, with nothing to measure them against (no counter, no last pass of the same job and
   command, too short a history), as a `mulebox run` command is new each time. `pct` is None:
   the count is said, never a percentage (M33.10).

With stage history (as 4.) the result also has `whole`, the whole job's percentage: the stages
done at their usual lengths, and the current stage at its usual length times the figure found
for it, so a test counter of the command stage says where the whole job is. The dashboard shows
it (docs/design.md, Progress); `pct` stays the figure of the source named. None without history.

No signal gives None, never a guess: a job with no counter, no last pass and too short a history
shows no percentage. An estimate never says 100 while the job runs, and its `text` names what it
was counted from, so it does not read as exact.
"""

from __future__ import annotations

from typing import Any

from mulebox.common.status import number

MIN_RUNS = 3  # as coordinator/usual.py: fewer say too little
MOST = 99  # while it runs, an estimate is never done
NAMES = {"pytest": "pytest", "playwright": "Playwright", "cargo": "cargo", "go": "go test",
         "xctest": "XCTest", "vitest": "vitest", "phpunit": "PHPUnit",
         "dots": "the runner's dots"}
SOURCES = ("counter", "tests", "stages", "count")


def _pct(done: float, total: float, most: int = MOST) -> int:
    return max(0, min(most, int(done * 100 // total)))


def _name(runner: str | None) -> str:
    return NAMES.get(runner or "", runner or "its runner")


def _counter(reading: dict[str, Any]) -> dict[str, Any] | None:
    counter = reading.get("counter")
    if not isinstance(counter, dict) or not counter.get("total"):
        return None
    if counter.get("runner") in ("cargo", None) or reading.get("runner") not in (
            None, counter["runner"]):
        return None  # cargo's is per binary (3.); another suite has started since
    runner, done, total = counter.get("runner"), counter["done"], counter["total"]
    pct = _pct(done, total, most=100)
    counted = "" if runner == "pytest" else f", {done} of {total} tests"
    return {"pct": pct, "source": "counter", "runner": runner, "done": done, "total": total,
            "text": f"{pct}% ({_name(runner)}'s own counter{counted})"}


def _tests(reading: dict[str, Any], last: dict[str, Any]) -> dict[str, Any] | None:
    runner = reading.get("runner")
    seen = (reading.get("seen") or {}).get(runner)
    known = last.get(runner) if isinstance(last.get(runner), dict) else None
    if not seen or known is None:
        return None
    total = sum(n for n in (known.get("ran"), known.get("skipped")) if isinstance(n, int))
    if total <= 0:
        return None
    pct = _pct(seen, total)
    return {"pct": pct, "source": "tests", "runner": runner, "done": seen, "total": total,
            "text": f"about {pct}% ({_name(runner)}: {seen} tests so far of the {total} "
                    "its last pass ran)"}


def _announced(reading: dict[str, Any]) -> dict[str, Any] | None:
    seen, total = (reading.get("seen") or {}).get("cargo"), reading.get("announced")
    if reading.get("runner") != "cargo" or not seen or not total:
        return None
    pct = _pct(min(seen, total), total)
    return {"pct": pct, "source": "counter", "runner": "cargo", "done": seen, "total": total,
            "text": f"{pct}% (cargo: {seen} of the {total} tests its test binaries announced "
                    "so far; more may follow)"}


def _lengths(usual: dict[str, Any] | None, rows: list[dict[str, Any]]) -> dict[str, float]:
    """The usual length of each stage, empty without enough history or a stage running."""
    if not usual or (usual.get("runs") or 0) < MIN_RUNS or not rows:
        return {}
    if rows[-1].get("finished_at") is not None:
        return {}
    return {stage: n for stage, value in (usual.get("stages") or {}).items()
            if (n := number(value)) is not None and n > 0}


def _behind(lengths: dict[str, float], rows: list[dict[str, Any]]) -> float:
    """The usual seconds of the stages a job has left behind."""
    current = rows[-1].get("stage")
    passed = {row.get("stage") for row in rows[:-1]} - {current}
    return sum(lengths.get(stage, 0.0) for stage in passed)


def _stages(usual: dict[str, Any] | None, rows: list[dict[str, Any]],
            now: float) -> dict[str, Any] | None:
    lengths = _lengths(usual, rows)
    total = sum(lengths.values())
    if total <= 0:
        return None
    current, started = rows[-1].get("stage"), number(rows[-1].get("started_at"))
    done = _behind(lengths, rows)
    if started is not None:
        done += min(max(0.0, now - started), lengths.get(current, 0.0))
    pct = _pct(done, total)
    return {"pct": pct, "source": "stages", "runner": None, "stage": current,
            "runs": usual["runs"],
            "text": f"about {pct}% (by stage, in {current}, against the usual length of each "
                    f"stage over {usual['runs']} runs)"}


def _count(reading: dict[str, Any]) -> dict[str, Any] | None:
    runner = reading.get("runner")
    seen = (reading.get("seen") or {}).get(runner)
    if not runner or not isinstance(seen, int) or seen <= 0:
        return None
    if runner == "dots":  # a dot is a test that passed (common/progress_lines.py)
        return {"pct": None, "source": "count", "runner": runner, "done": seen, "total": None,
                "text": f"about {seen} tests passed so far (counted from the runner's dots; "
                        "nothing earlier to measure against, so no percentage)"}
    return {"pct": None, "source": "count", "runner": runner, "done": seen, "total": None,
            "text": f"{seen} tests so far ({_name(runner)}; nothing earlier to measure "
                    "against, so no percentage)"}


def estimate(reading: dict[str, Any] | None, last: dict[str, Any] | None,
             usual: dict[str, Any] | None, rows: list[dict[str, Any]],
             now: float, count: bool = False) -> dict[str, Any] | None:
    """The progress of a running job, or None. `reading` is progress_lines.clean's, `last` the
    `runners` counts of the job's last passing run (common/test_counts.py), `usual` usual.py's.
    `count`: with nothing else, the tests counted so far, with no percentage (5.)."""
    reading = reading or {}
    for found in (_counter(reading), _tests(reading, last or {}), _announced(reading),
                  _stages(usual, rows, now)):
        if found is not None:
            return {**found, "whole": _whole(found, usual, rows)}
    found = _count(reading) if count else None
    return {**found, "whole": None} if found is not None else None


def _whole(found: dict[str, Any], usual: dict[str, Any] | None,
           rows: list[dict[str, Any]]) -> int | None:
    """The whole job's percentage, from the figure found for the stage it is in."""
    if found["source"] == "stages":
        return found["pct"]
    lengths = _lengths(usual, rows)
    total, here = sum(lengths.values()), lengths.get(rows[-1].get("stage") if rows else "")
    if total <= 0 or here is None:
        return None
    return _pct(_behind(lengths, rows) + here * found["pct"] / 100, total)
