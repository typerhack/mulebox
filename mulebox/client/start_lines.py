"""A waiting job's start estimate in words, for `status` and `queue` (coordinator/start_estimate.py,
M16.13): when it starts and ends, who ahead has no usual length, and what would bring it forward.
Nothing when the coordinator sent no estimate (an older one, or a job not waiting)."""

from __future__ import annotations

from typing import Any

from mulebox.common.status import number


def _about(seconds: float) -> str:
    """To the minute: an estimate is never as exact as its seconds would say."""
    if seconds < 60:
        return "under a minute"
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"about {hours}h {minutes}m" if hours else f"about {minutes}m"


def estimate_lines(body: dict[str, Any]) -> list[str]:
    """`estimate: starts in about 18m, done in about 25m`, then the choices when the wait is far."""
    found = body.get("estimate")
    if body.get("state") != "queued" or not isinstance(found, dict):
        return []
    start, end = number(found.get("start_s")), number(found.get("end_s"))
    where = f" on {found['node']}" if found.get("node") else ""  # with several nodes
    if found.get("none") == "paused":
        return []
    if start is None:
        ahead = [str(j)[-6:] for j in found.get("unknown_ahead") or []]
        why = (f"{', '.join(ahead)} ahead {'has' if len(ahead) == 1 else 'have'} no usual length yet"
               if ahead else str(found.get("none") or "not known"))
        out = [f"estimate: start not known: {why}"]
    else:
        when = "starts now" if start < 30 else f"starts in {_about(start)}"
        if found.get("after"):  # one job at a time in a branch's folder, whatever slot is free
            ends = f"{str(found['after'])[-6:]} on its branch ends"
            when = f"starts as soon as {ends}" if start < 30 else f"{when}, when {ends}"
        elif found.get("late") and start < 30:
            when = f"starts as soon as {str(found['late'])[-6:]} ends, past its usual length"
        done = f", done in {_about(end)}" if end is not None else ", its own length not known yet"
        if end is not None and start < 30 and (found.get("after") or found.get("late")):
            done = f", done {_about(end - start)} later"
        out = [f"estimate: {when}{where}{done}"]
    out += [f"faster: {text}" for text in choice_texts(found.get("choices") or [])]
    if found.get("likely_cancelled"):
        out.append("github: likely cancelled by GitHub: its estimated end passes its "
                   "timeout-minutes")
    return out


def choice_texts(choices: list[Any]) -> list[str]:
    """Each choice in words; the user picks, never the agent (the skill)."""
    out = []
    for choice in choices:
        if not isinstance(choice, dict):
            continue
        kind, start = choice.get("kind"), number(choice.get("start_s"))
        if kind == "boost" and start is None:
            out.append("boosted, it would go first (ask your user first)")
        elif kind == "boost":
            when = "now" if start < 30 else f"in {_about(start)}"
            out.append(f"boosted, it would start {when} (ask your user first)")
        elif kind == "elsewhere" and choice.get("node"):
            out.append(f"{choice['node']} is free now (send it there with --on {choice['node']})")
        elif kind == "github":
            out.append("GitHub's own runners, by the workflow's runs-on (the project's choice)")
    return out
