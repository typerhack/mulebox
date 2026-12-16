"""A quiet job that is working says so (docs/design.md, A quiet job that is working; M33.13).

Some stages use no cores and print a line only every minute or two, so "no output" alone reads as
stuck though the job works. After QUIET_AFTER_S without output, and only with evidence, a running
job gets one of two calm verdicts beside the ones of common/stuck.py:

- `quiet_working` ("Quiet, still working"): one of the job's own signals moved within EVIDENCE_S,
  as the worker reports it (`moved`, worker/job_meter.py): its CPU, its reads and writes, its
  compose services' CPU or traffic. Never the machine's CPU or network, never a living process
  alone. Evidence older than a few missed samples has expired.
- `quiet_usual` ("Quiet, as usual"): the quiet is within the longest quiet between lines this
  stage had in MIN_RUNS or more passed runs of the same job and command (coordinator/usual.py
  `gaps`). The same history moves "Looks stuck" for that stage to STUCK_TIMES that quiet when
  that is longer than the node's limit (`stuck_limit`), so the two never contradict.

Each carries `holds_until`, the coordinator's time its evidence ends: EVIDENCE_S after the move
for `quiet_working`, the end of the usual quiet for `quiet_usual`. A page that hears nothing new
drops the verdict then, so it never outlives its evidence (web/src/lib/looks.ts).

Nothing while the output is fresh, a progress bar or a download shows, evidence is missing or
another verdict applies; stuck.py asks here only for a job it would call working. There is never
a bare "Working".
"""

from __future__ import annotations

from typing import Any

from mulebox.common.units import duration, rate

QUIET_AFTER_S = 30.0
EVIDENCE_S = 30.0  # a worker samples a job every 10 s (job_meter.SAMPLE_S): three missed samples
STUCK_TIMES = 2  # a stage quiet for twice its usual longest quiet looks stuck
MIN_RUNS = 3  # as coordinator/usual.py
FINE = ("quiet_usual", "quiet_working")
MAX_NAME = 64


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def usual_gap(typical: dict[str, Any] | None, stage: str | None) -> dict[str, Any] | None:
    """`{"max_s", "runs"}` of the stage from usual.py's `gaps`, None without enough history."""
    gaps = (typical or {}).get("gaps")
    gap = gaps.get(stage) if isinstance(gaps, dict) and stage else None
    if not isinstance(gap, dict):
        return None
    longest, runs = _number(gap.get("max_s")), _number(gap.get("runs"))
    if longest is None or longest <= 0 or runs is None or runs < MIN_RUNS:
        return None
    return {"max_s": longest, "runs": int(runs)}


def stuck_limit(limit_s: float, gap: dict[str, Any] | None) -> float:
    """How long a stage may do nothing before it looks stuck: the node's (or project's) limit,
    or twice the stage's usual longest quiet when that is longer. History never lowers it."""
    return max(limit_s, STUCK_TIMES * gap["max_s"]) if gap else limit_s


def _who(moved: dict[str, Any]) -> str:
    name = moved.get("service")
    return f"its {name[:MAX_NAME]} service is" if isinstance(name, str) and name else \
        "its services are"


def mover_text(moved: Any) -> str | None:
    """The one figure of what moved, in words; None for a report this cannot read."""
    if not isinstance(moved, dict):
        return None
    signal = moved.get("signal")
    cores, kib_s = _number(moved.get("cores")), _number(moved.get("kib_s"))
    if signal == "io" and kib_s is not None:
        return f"reading and writing {rate(kib_s * 1024)}"
    if signal == "cpu" and cores is not None:
        return f"using {cores:.1f} cores" if cores >= 0.1 else "using a little CPU"
    if signal == "service":
        return f"{_who(moved)} busy"
    if signal == "traffic":
        return f"{_who(moved)} moving data"
    return None


def _fresh(report: dict[str, Any], age: float) -> tuple[str, float] | None:
    """What moved in words, and how many seconds ago, while that is evidence."""
    moved = report.get("moved")
    ago = _number(moved.get("ago_s")) if isinstance(moved, dict) else None
    if ago is None or ago + age > EVIDENCE_S:
        return None
    text = mover_text(moved)
    return (text, ago + age) if text else None


def calm(report: dict[str, Any], age: float, stage: str | None, gap: dict[str, Any] | None,
         progress: dict[str, Any] | None, now: float) -> dict[str, Any] | None:
    """A calm verdict for a job stuck.py would call working, or None when nothing says why its
    quiet is fine. `age` is how old the report is; `progress` is coordinator/progress.py's."""
    told = _number(report.get("output_idle_s"))
    if told is None or told + age < QUIET_AFTER_S:
        return None
    if isinstance(report.get("download"), dict):
        return None  # its download meter says what it does
    if isinstance(progress, dict) and _number(progress.get("pct")) is not None:
        return None  # its progress bar does
    quiet = told + age
    times = {"since": round(now - quiet, 1), "quiet_s": round(quiet, 1)}
    fresh = _fresh(report, age)
    if fresh:
        figure, ago = fresh
        return {"verdict": "quiet_working", "figure": figure, **times,
                "holds_until": round(now - ago + EVIDENCE_S, 1),
                "text": f"Quiet, still working: no output for {duration(quiet)}, and {figure}."}
    if gap and quiet <= gap["max_s"]:
        where = f" in stage {stage}" if stage else ""
        return {"verdict": "quiet_usual", "usual_gap_s": gap["max_s"], "usual_runs": gap["runs"],
                **times, "holds_until": round(now - quiet + gap["max_s"], 1), "text": f"Quiet, as usual: no output for {duration(quiet)}; up to "
                f"{duration(gap['max_s'])} between lines is usual{where}, from its last "
                f"{gap['runs']} passed runs."}
    return None
