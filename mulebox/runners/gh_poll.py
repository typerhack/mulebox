"""The queued GitHub jobs of a repository, read through the node's `gh` (M16.12, design.md, The
`--once` build, 3. Waiting rows).

Every list is asked with the ETag of its last answer (`If-None-Match`), so an unchanged list is
a 304 that GitHub does not count against the token's limit (seen 2026-12-15). A repository's
queued and in-progress runs are read, then the latest jobs of each; a job counts when it is
`queued` and its labels are all among the runner's (without case). Pages are followed to the end;
a failure anywhere keeps the repository's last whole answer. Polls stop while the token is near
its limit (`X-RateLimit-Remaining` under LOW_REMAINING) or GitHub asks to wait (`Retry-After`).
A limit of a signed-out caller (`X-RateLimit-Limit` under SIGNED_IN_LIMIT, 60 an hour) means `gh`
answered without its token, as at boot before a keyring is unlocked (seen 2026-12-19): polls then
wait SIGNED_OUT_S, not for the hour's reset, as a sign-in brings a fresh limit at once.
`gh` exits 1 on a 304, so the status line is read, never the exit code. Read access is enough.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from mulebox.runners.github import GhRun, GitHubError, run_gh
from mulebox.runners.names import check_repo

LOW_REMAINING = 500
SIGNED_IN_LIMIT = 1000  # a token gets 5,000 or more an hour, a caller with none 60
SIGNED_OUT_S = 60.0
PER_PAGE = 100
MAX_PAGES = 10


class PollPaused(GitHubError):
    """GitHub asked to wait, or the token is near its limit: no poll until `until`."""

    error_code = "runner.poll_paused"

    def __init__(self, message: str, until: float) -> None:
        super().__init__(message)
        self.until = until


@dataclass
class Answer:
    status: int
    headers: dict[str, str]
    body: Any


def parse(text: str) -> Answer:
    """`gh api -i` output: a status line, headers, a blank line, then the JSON body."""
    head, _, rest = text.replace("\r\n", "\n").partition("\n\n")
    lines = head.split("\n")
    parts = lines[0].split()
    if len(parts) < 2 or not parts[1].isdigit():
        raise GitHubError(f"`gh api` gave no HTTP status: {lines[0][:80]!r}")
    headers = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip().lower()] = value.strip()
    body = None
    if rest.strip():
        try:
            body = json.loads(rest)
        except ValueError:
            raise GitHubError("`gh api` answered with no JSON body") from None
    return Answer(int(parts[1]), headers, body)


@dataclass
class Poller:
    run: GhRun = run_gh
    clock: Callable[[], float] = time.time
    etags: dict[str, tuple[str, Any]] = field(default_factory=dict)  # path -> (etag, body)
    paused_until: float = 0.0
    last: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # repo -> its jobs

    def get(self, path: str) -> Any:
        """The body at `path`, from the cache on a 304."""
        cached = self.etags.get(path)
        argv = ["gh", "api", "-i", *(["-H", f"If-None-Match: {cached[0]}"] if cached else []),
                path]
        answer = parse(self.run(argv).stdout or "")
        self._limits(answer)
        if answer.status == 304 and cached:
            return cached[1]
        if answer.status != 200:
            message = (answer.body or {}).get("message") if isinstance(answer.body, dict) else None
            raise GitHubError(f"GitHub answered {answer.status} for {path}: {message or ''}")
        if etag := answer.headers.get("etag"):
            self.etags[path] = (etag, answer.body)
        return answer.body

    def _limits(self, answer: Answer) -> None:
        now = self.clock()
        if retry := answer.headers.get("retry-after", "").strip():
            if retry.isdigit():
                self.paused_until = now + int(retry)
                raise PollPaused(f"GitHub asked to wait {retry} s", self.paused_until)
        remaining = answer.headers.get("x-ratelimit-remaining", "")
        if remaining.isdigit() and int(remaining) < LOW_REMAINING:
            limit = answer.headers.get("x-ratelimit-limit", "")
            if limit.isdigit() and int(limit) < SIGNED_IN_LIMIT:
                self.paused_until = now + SIGNED_OUT_S
                raise PollPaused(f"`gh` answered without its token ({remaining} of {limit} "
                                 "requests left this hour); asked again in a minute. Is the "
                                 "node's `gh` signed in (`gh auth status`)?", self.paused_until)
            reset = answer.headers.get("x-ratelimit-reset", "")
            self.paused_until = float(reset) if reset.isdigit() else now + 600
            raise PollPaused(f"the token has {remaining} requests left this hour",
                             self.paused_until)

    def pages(self, path: str, key: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            body = self.get(f"{path}{'&' if '?' in path else '?'}per_page={PER_PAGE}&page={page}")
            items = (body or {}).get(key) or [] if isinstance(body, dict) else []
            found += [item for item in items if isinstance(item, dict)]
            if len(items) < PER_PAGE:
                break
        return found

    def queued_jobs(self, repo: str, labels: Iterable[str]) -> list[dict[str, Any]]:
        """The queued jobs of `repo` a runner with `labels` could take; the last whole answer
        on a failure, and none while paused (PollPaused)."""
        check_repo(repo)
        if self.clock() < self.paused_until:
            raise PollPaused("polls wait for GitHub's limit", self.paused_until)
        try:
            runs = [run for status in ("queued", "in_progress")
                    for run in self.pages(f"repos/{repo}/actions/runs?status={status}",
                                          "workflow_runs")]
            jobs = [job_row(repo, run, job) for run in runs
                    for job in self.pages(f"repos/{repo}/actions/runs/{run.get('id')}/jobs"
                                          "?filter=latest", "jobs")
                    if job.get("status") == "queued" and fits(job.get("labels"), labels)]
        except PollPaused:
            raise
        except GitHubError:
            return self.last.get(repo, [])
        self.last[repo] = jobs
        return jobs


def fits(wanted: Any, labels: Iterable[str]) -> bool:
    """Every label the job asks for is among the runner's, without case."""
    have = {label.lower() for label in labels}
    return isinstance(wanted, list) and bool(wanted) and all(
        isinstance(w, str) and w.lower() in have for w in wanted)


def job_row(repo: str, run: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    """What the coordinator keeps of a queued job (`gh_queue`)."""
    actor = (run.get("triggering_actor") or run.get("actor") or {}).get("login")
    return {"repo": repo, "gh_job_id": job.get("id"), "run_id": run.get("id"),
            "attempt": job.get("run_attempt") or run.get("run_attempt") or 1,
            "name": str(job.get("name") or "")[:200],
            "workflow": str(run.get("name") or job.get("workflow_name") or "")[:200],
            "branch": str(job.get("head_branch") or run.get("head_branch") or "")[:200],
            "created_at": str(job.get("created_at") or ""),
            "labels": [str(label)[:100] for label in job.get("labels") or []][:20],
            "actor": str(actor or "")[:100]}

