"""What a bar keeps on this dev machine, in `~/.mulebox/bar/` (only its owner may read it):

- `last.json`: the last facts and how many tries were missed since, so a command run once still
  knows them when the node does not answer, and two bars at once (a tray and Waybar) agree.
- `seen.json`: the failed jobs whose menu was opened. The node never learns it. Failures that were
  there before the first run count as seen: a new icon does not start by shouting about last week.

- `pending.json`: the failures not seen yet. The node says only the last results, so a failure older
  than those would be forgotten unread. One leaves when it is seen, or when the same job of the
  same project and branch passed after it; the newest MAX_PENDING are kept. Every bar adds what it
  hears, so of two that write at once the loser's entry comes back with the next facts.

- `told.json`: what a notification was shown for (notices.py).
- `answer.json`: how the last job cancelled from the bar went (cancel.py), said for a moment.

Everything is per coordinator. A file that cannot be read or written is as if it were not there.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
from collections.abc import Iterator
from dataclasses import fields
from pathlib import Path
from typing import Any

from mulebox.client.bar.ask import Facts
from mulebox.common import private_file, status

MAX_SEEN, MAX_PENDING = 200, 20
_WHOLE = {"job_id", "project", "job", "outcome", "finished_at"}  # what a job's row must have


def folder() -> Path:
    return Path.home() / ".mulebox" / "bar"


def failed(job: dict[str, Any]) -> bool:
    return job.get("outcome") in (*status.ENDED_BADLY, status.STOPPED)


def _ended(job: dict[str, Any]) -> float:
    return status.number(job.get("finished_at")) or 0.0


def unseen(jobs: list[dict[str, Any]], seen: set[str]) -> list[dict[str, Any]]:
    """The failures among `jobs` not seen, newest first; one that passed since is no news."""
    def what(job: dict[str, Any]) -> Any:
        return job.get("same") or (job.get("project"), job.get("job"), job.get("branch"))
    passed: dict[Any, float] = {}
    for job in jobs:
        if job.get("outcome") == "passed":
            passed[what(job)] = max(_ended(job), passed.get(what(job), 0.0))
    found = {job["job_id"]: job for job in jobs if failed(job) and job["job_id"]
             and job["job_id"] not in seen and passed.get(what(job), -1.0) < _ended(job)}
    return sorted(found.values(), key=_ended, reverse=True)[:MAX_PENDING]


class Keep:
    def __init__(self, target: str, where: Path | None = None) -> None:
        self.target, self.where = target, where or folder()

    def _read(self, name: str) -> dict[str, Any] | None:
        try:
            found = json.loads((self.where / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return found if isinstance(found, dict) and found.get("target") == self.target else None

    def _write(self, name: str, body: dict[str, Any]) -> bool:
        text = json.dumps({**body, "target": self.target}) + "\n"
        for _ in range(3):  # another bar writing the same file at the same moment
            try:
                self.where.mkdir(mode=0o700, parents=True, exist_ok=True)
                private_file.write(self.where / name, text)
                return True
            except OSError:
                continue
        return False

    def stamp(self) -> tuple[int, ...]:
        """Changes when another process wrote one of these files."""
        out = []
        for name in ("seen.json", "last.json", "answer.json"):
            try:
                out.append(os.stat(self.where / name).st_mtime_ns)
            except OSError:
                out.append(0)
        return tuple(out)

    def last(self) -> tuple[Facts | None, int, float | None]:
        """The last facts, the tries missed since, and when the last try was."""
        found = self._read("last.json") or {}
        misses, tried = found.get("misses"), status.number(found.get("tried_at"))
        known = {f.name for f in fields(Facts)}
        try:
            body = found.get("facts")
            facts = Facts(**{k: v for k, v in body.items() if k in known}) if body else None
        except (AttributeError, TypeError):  # another version's file
            facts = None
        return facts, misses if isinstance(misses, int) else 0, tried

    def write_last(self, facts: Facts | None, misses: int, tried_at: float) -> None:
        self._write("last.json", {"facts": facts.kept() if facts else None, "misses": misses,
                                  "tried_at": tried_at})

    def seen(self, facts: Facts | None) -> set[str]:
        """The failures seen; at the first run with facts, those there now become so."""
        found = self._read("seen.json")
        if found is None:
            return self.mark_seen(facts) if facts is not None else set()
        ids = found.get("ids")
        return {i for i in ids if isinstance(i, str)} if isinstance(ids, list) else set()

    def _waiting(self) -> list[dict[str, Any]]:
        jobs = (self._read("pending.json") or {}).get("jobs")
        return [job for job in jobs if isinstance(job, dict) and _WHOLE <= job.keys()] if isinstance(
            jobs, list) else []

    def pending(self, facts: Facts | None) -> list[dict[str, Any]]:
        """The failures nobody saw, newest first, those of `facts` kept from now on."""
        seen, before = self.seen(facts), self._waiting()
        now = unseen([*before, *(facts.finished if facts else [])], seen)
        if now != before:
            self._write("pending.json", {"jobs": now})
        return now

    def mark_seen(self, facts: Facts | None) -> set[str]:
        """Every failure in `facts`, and every one that waited, is seen now."""
        return self.mark_ids([job["job_id"] for job in [*(facts.finished if facts else []),
                                                        *self._waiting()] if failed(job)])

    def mark_ids(self, ids: list[str]) -> set[str]:
        """These failures are seen, and no other: one that came since, nobody saw."""
        return self._add("seen.json", ids)

    def told(self) -> set[str]:
        ids = (self._read("told.json") or {}).get("ids")
        return {i for i in ids if isinstance(i, str)} if isinstance(ids, list) else set()

    def mark_told(self, ids: list[str]) -> set[str]:
        return self._add("told.json", ids)

    def answer(self) -> dict[str, Any]:
        """`{"id", "text", "at"}`, empty when nothing was cancelled from here yet."""
        found = self._read("answer.json") or {}
        whole = all(isinstance(found.get(key), str) for key in ("id", "text"))
        return found if whole and status.number(found.get("at")) is not None else {}

    def write_answer(self, job_id: str, text: str, at: float) -> bool:
        return self._write("answer.json", {"id": f"cancel-{job_id}-{int(at)}", "text": text, "at": at})

    def _add(self, name: str, ids: list[str]) -> set[str]:
        with self._alone():
            before = (self._read(name) or {}).get("ids")
            ids = list(dict.fromkeys(ids))
            ids += [i for i in before if i not in ids] if isinstance(before, list) else []
            self._write(name, {"ids": ids[:MAX_SEEN]})
        return set(ids)

    @contextlib.contextmanager
    def _alone(self) -> Iterator[None]:
        """One at a time: a tray runs a command per notification, and none may undo another's."""
        try:
            self.where.mkdir(mode=0o700, parents=True, exist_ok=True)
            held = os.open(self.where / "lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        except OSError:
            yield
            return
        try:
            with contextlib.suppress(OSError):  # a file system with no locks
                fcntl.flock(held, fcntl.LOCK_EX)
            yield
        finally:
            os.close(held)
