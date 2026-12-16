"""`mulebox history`: finished jobs, newest first, with the dashboard History page's filters
(coordinator/history_api.py). In a project it shows that project's jobs unless `--all`.

    mulebox history [--all | --project NAME] [--job NAME] [--result passed|failed|cancelled]
                    [--search TEXT] [--source NAME] [--machine NAME] [--kind KIND]
                    [--period today|yesterday|7d|30d] [--limit N] [--before T] [--json]

`--kind`, what kind of run (coordinator/run_kinds.py, M33.14): gate, related, ordinary, ci,
upgrade, hold, or job (every job an agent or the owner sent). `job` and `ci` are the older
`kind` filter, which every node takes; gate, related and ordinary send it beside `run_kind`,
which narrows it on a node that knows it. With `--period` the first
line says how many jobs finished in it and how they ended, as History's count does.

A node from before these filters leaves `run_kind`, `from` and `to` out unread; its reply then
names no `features` (history_api.FEATURES). Rather than show its rows as if they were filtered,
the command says the node is older and which filters it could not apply, prints no rows and
exits 1; `--json` gives the reply with `not_applied`, those filters.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from mulebox.client.commands import connect, guarded
from mulebox.client.remote import request
from mulebox.client.report import format_duration
from mulebox.common.config import ConfigError, find_project_config, load_project_config
from mulebox.common.protocol import MessageType

# --kind: (the older `kind` filter, `run_kind`)
KINDS = {"job": ("job", None), "ci": ("runner", None), "gate": ("job", "gate"),
         "related": ("job", "related"), "ordinary": ("job", "ordinary"),
         "upgrade": (None, "upgrade"), "hold": (None, "hold")}
PERIODS = {"today": (0, 1), "yesterday": (-1, 0), "7d": (-6, 1), "30d": (-29, 1)}  # days from today
WORDS = {"today": "today", "yesterday": "yesterday", "7d": "in the last 7 days",
         "30d": "in the last 30 days"}
SHORT = {"gate": "full gate", "related": "related", "ordinary": "ordinary", "ci": "CI run",
         "upgrade": "upgrade", "hold": "hold"}


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("history", help="finished jobs, newest first, with filters")
    which = found.add_mutually_exclusive_group()
    which.add_argument("--all", action="store_true", help="every project, not only this one")
    which.add_argument("--project", help="only this project (default: the one here)")
    found.add_argument("--job", help="only this job, such as check")
    found.add_argument("--result", choices=("passed", "failed", "cancelled"))
    found.add_argument("--search", metavar="TEXT", help="part of a project, job or branch name")
    found.add_argument("--source", help="only jobs from this dev machine, or github")
    found.add_argument("--machine", help="only jobs that ran on this node")
    found.add_argument("--kind", choices=sorted(KINDS),
                       help="what kind of run: gate, related, ordinary, ci, upgrade, hold, or "
                            "job for every agent job")
    found.add_argument("--period", choices=tuple(PERIODS),
                       help="only jobs that finished in this period, this machine's days")
    found.add_argument("--limit", type=int, default=20, help="how many (default 20, at most 200)")
    found.add_argument("--before", type=float, metavar="T",
                       help="older than this finished_at: the next_before of the page before")
    found.add_argument("--json", action="store_true", help="the coordinator's reply as JSON")
    found.set_defaults(func=guarded(_history))


def _here() -> str | None:
    try:
        return load_project_config(find_project_config(Path.cwd())).project
    except ConfigError:
        return None


def period(name: str | None, now: float | None = None) -> dict[str, float]:
    """`from` and `to` of a period, at this machine's local midnights."""
    if not name:
        return {}
    today = time.localtime(time.time() if now is None else now)
    first, last = PERIODS[name]

    def midnight(days: int) -> float:  # mktime settles a day past the month's end
        return time.mktime((today.tm_year, today.tm_mon, today.tm_mday + days, 0, 0, 0, 0, 0, -1))
    return {"from": midnight(first), "to": midnight(last)}


def body(args: argparse.Namespace, now: float | None = None) -> dict[str, Any]:
    project = None if args.all else args.project or _here()
    kind, run_kind = KINDS[args.kind] if args.kind else (None, None)
    asked = {"project": project, "job": args.job, "result": args.result, "q": args.search,
             "client": args.source, "worker": args.machine, "kind": kind, "run_kind": run_kind,
             "limit": args.limit, "before": args.before, **period(args.period, now)}
    return {name: value for name, value in asked.items() if value not in (None, "")}


def count_line(counts: dict[str, int], name: str) -> str:
    """History's count: "38 jobs today: 31 passed, 4 failed, 3 other"."""
    total = counts.get("total", 0)
    split = [f"{counts[key]} {key}" for key in ("passed", "failed", "cancelled", "other")
             if counts.get(key)]
    return f"{total} {'job' if total == 1 else 'jobs'} {WORDS[name]}" + (
        f": {', '.join(split)}" if split else "")


def line(job: dict[str, Any]) -> str:
    ended = time.strftime("%Y-%m-%d %H:%M", time.localtime(job.get("finished_at") or 0))
    took = format_duration(job["duration_s"]) if job.get("duration_s") is not None else "-"
    code = job.get("exit_code")
    kind = SHORT.get(job.get("run_kind") or "", "")
    return (f"{job.get('job_id', '')}  {ended}  {job.get('shown_state', ''):<11} "
            f"{'' if code is None else f'exit {code}':<8} {took:>8}  {kind:<9}  "
            f"{job.get('project', '')}/{job.get('job', '')}  {job.get('branch') or ''}")


def not_applied(asked: dict[str, Any], reply: dict[str, Any]) -> list[str]:
    """The filters asked that the node did not say it applies (an older node's reply)."""
    features = reply.get("features") if isinstance(reply.get("features"), list) else []
    wanted = (("run_kind", "run_kind" in asked), ("period", "from" in asked or "to" in asked))
    return [name for name, used in wanted if used and name not in features]


def _older(missing: list[str], args: argparse.Namespace) -> str:
    said = {"run_kind": f"--kind {args.kind}", "period": f"--period {args.period}"}
    return (f"mulebox: the node runs an older mulebox, which cannot apply "
            f"{' or '.join(said[name] for name in missing)}; its rows would not be filtered "
            f"that way, so none are shown. Upgrade the node (`mulebox setup <host>`), or leave "
            f"the filter out.")


def _history(args: argparse.Namespace) -> int:
    asked = body(args)
    reply = connect().call(request(MessageType.HISTORY, **asked)).body
    missing = not_applied(asked, reply)
    if args.json:
        print(json.dumps({**reply, **({"not_applied": missing} if missing else {})},
                         sort_keys=True))
        return 1 if missing else 0
    if missing:
        print(_older(missing, args), file=sys.stderr)
        return 1
    jobs = reply.get("jobs") or []
    if args.period and reply.get("counts") and args.before is None:
        print(count_line(reply["counts"], args.period))
    if not jobs:
        print("No finished job fits these filters.", file=sys.stderr)
        return 0
    for job in jobs:
        print(line(job))
    if reply.get("next_before"):
        print(f"more: mulebox history --before {reply['next_before']} with the same filters",
              file=sys.stderr)
    return 0
