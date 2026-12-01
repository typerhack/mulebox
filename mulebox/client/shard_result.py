"""The one result of a sharded job (docs/design.md, One job across slots): its exit code, a line
per shard, the summed test counts, and the failure summary of each shard that did not pass."""

from __future__ import annotations

from typing import Any, TextIO

from mulebox.client import json_end, report, summary, test_lines
from mulebox.client.test_lines import EXIT_TESTS

# Worst first, after a shard's own failing command, which comes before all of them: proof of
# tests, timed out, stuck, interrupted, could not start, cancelled.
_RANKED = (EXIT_TESTS, report.EXIT_TIMED_OUT, report.EXIT_STOPPED, report.EXIT_INTERRUPTED,
           report.EXIT_NOT_STARTED, report.EXIT_CANCELLED)


def own_failure(result: dict[str, Any]) -> bool:
    """Did the shard's own command fail? Told by the result, never by the number: a command may
    exit 5 or 8 itself, which are also mulebox's codes."""
    code = result.get("exit_code")
    return (result.get("outcome") == "failed" and isinstance(code, int) and code != 0
            and not report.stopped(result) and not test_lines.failed_on_tests(result))


def code_of(results: list[dict[str, Any]]) -> int:
    """The group's exit code from its shards' results, in the file's order: the first failing
    command's own code, else the worst of mulebox's codes, else 0."""
    for result in results:
        if own_failure(result):
            return report.exit_code_for(result)
    codes = [report.exit_code_for(result) for result in results]
    return next((code for code in _RANKED if code in codes), 0)


def words(result: dict[str, Any]) -> str:
    """`passed in 1m 02s; 40 tests ran (pytest 40)`, the end of a job's outcome line."""
    line = report.outcome_line("", result)
    return line.removeprefix("job  ")


def tests_ran(results: list[dict[str, Any]]) -> int | None:
    """Tests that ran in all shards, or None when no shard's log showed a runner's summary."""
    counts = [r["tests"]["ran"] for r in results
              if isinstance(r.get("tests"), dict) and isinstance(r["tests"].get("ran"), int)]
    return sum(counts) if counts else None


def finish(group: str, sent: list[Any], err: TextIO) -> int:
    """Print the group's end and record it for --json; the group's exit code."""
    results = [shard.result or {} for shard in sent]
    code = code_of(results)
    ran = tests_ran(results)
    report.status(err, f"group {group}: {'passed' if code == 0 else 'failed'}, exit {code}"
                  + (f"; {ran} tests ran in all" if ran is not None else ""))
    rows = []
    for shard, result in zip(sent, results):
        report.status(err, f"  {shard.name}: {words(result)} ({shard.job_id})")
        rows.append({"name": shard.name, "job_id": shard.job_id, "outcome": result.get("outcome"),
                     "exit_code": report.exit_code_for(result),
                     "duration_s": result.get("duration_s"), "tests": result.get("tests")})
    for shard, result, row in zip(sent, results, rows):
        if summary.wanted(result):
            watcher = getattr(shard, "watcher", None)
            lines = summary.relevant_lines(watcher.tail) if watcher is not None else []
            row["summary"] = summary.render(shard.job_id, result, lines)
            for line in row["summary"]:
                report.status(err, line)
    json_end.record(group=group, outcome="passed" if code == 0 else "failed", shards=rows,
                    tests_ran=ran)
    return code
