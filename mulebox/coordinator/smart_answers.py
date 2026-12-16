"""What the node answered a smart CI run (M33.14): for History's Kind cell and the job page's
line, "Skipped: passed on the node in job X" or "Ran in full: ...".

CI asks the node from inside a GitHub job (passed.py), and every answer is kept with the run's
address (`gate_answers.run_url`) and the runner row that asked (`asked_by`, gate_answers.py). A
run's address is the same for all its jobs and attempts, and a job of it may run on a runner this
node does not reserve, so the address and the time never say which row asked:
- an answer with `asked_by` goes to that row; one whose question named no row of this node ("")
  goes nowhere;
- an older answer (NULL, from a mulebox that did not name its row) goes to the one runner row of its address
  only when this node ever had exactly one; with two or more nothing is said rather than a guess.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

from mulebox.coordinator import ci_steps, skip_proof


def _marks(n: int) -> str:
    return ", ".join("?" * n)


def for_rows(conn: sqlite3.Connection, rows: Iterable[dict[str, Any]]) -> dict[str, list[dict]]:
    """{job_id: [answer, ...]} for the GitHub runs among `rows`, each answer oldest first:
    `passed`, `why`, `job` (the mulebox job asked about), `job_id` (the run it rests on, or
    None), `asked_at`, `usual_s` (that job's usual length when the yes was given), and for a yes
    `passed_at`, when the run it rests on finished, and `took_s`, how long that run took (M34.8),
    None when not known. Since 1.138 each also has `asked_in` and `skipped`, the step that asked
    and the steps it skipped as ci_steps keys, only where proven (skip_proof.py, M34.8)."""
    urls = sorted({row["run_url"] for row in rows if row.get("kind") == "runner" and row.get("run_url")})
    if not urls:
        return {}
    runs: dict[str, list[str]] = {}
    for run in conn.execute(f"SELECT job_id, run_url FROM jobs WHERE kind = 'runner' "
                            f"AND run_url IN ({_marks(len(urls))})", urls):
        runs.setdefault(run["run_url"], []).append(run["job_id"])
    asked = conn.execute(f"SELECT a.run_url, a.job, a.passed, a.why, a.job_id, a.asked_at, a.usual_s, "
                         f"a.asked_by, j.finished_at AS passed_at, j.duration_s AS took_s "
                         f"FROM gate_answers a "
                         f"LEFT JOIN jobs j ON j.job_id = a.job_id "
                         f"WHERE a.run_url IN ({_marks(len(urls))}) ORDER BY a.seq", urls).fetchall()
    found: dict[str, list[dict]] = {}
    for answer in asked:
        homes = [answer["asked_by"]] if answer["asked_by"] is not None \
            else runs.get(answer["run_url"], [])
        if len(homes) != 1 or not homes[0]:
            continue
        yes = bool(answer["passed"])
        found.setdefault(homes[0], []).append({
            "passed": yes, "why": answer["why"], "job": answer["job"], "job_id": answer["job_id"],
            "asked_at": answer["asked_at"], "usual_s": answer["usual_s"],
            **({"passed_at": answer["passed_at"], "took_s": answer["took_s"]} if yes else {})})
    steps: dict[str, list[dict]] = {}
    if found:
        for row in conn.execute(f"SELECT job_id, {', '.join(ci_steps.COLUMNS)} FROM ci_steps "
                                f"WHERE job_id IN ({_marks(len(found))}) ORDER BY job_id, seq",
                                list(found)):
            steps.setdefault(row["job_id"], []).append(dict(row))
    return {job_id: skip_proof.prove(steps.get(job_id, []), answers)
            for job_id, answers in found.items()}


def mark(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`rows` with `smart` on each GitHub run the node answered; the others as they were."""
    found = for_rows(conn, rows)
    return [{**row, "smart": found[row["job_id"]]} if row.get("job_id") in found else row
            for row in rows]
