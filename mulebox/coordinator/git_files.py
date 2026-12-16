"""What a job's files are, the git way, as the dev machine said (client/git_tree.py, M34.1).

On the wire: `tree` and `left_out` always from a client that knows them, `commit` only when the
files are exactly that commit.

Kept on the job: `git_commit`, the commit the files sent are exactly ("" when they are not),
`git_tree`, those files told the git way, and `left_out`, the commit's entries not sent. A client
too old to say leaves all three NULL, and its pass is never taken for a commit's. A related
run's `scope` (M34.2) is read here too, as it says what the files ran for.
"""

from __future__ import annotations

import re
from typing import Any

from mulebox.common import related_jobs
from mulebox.coordinator import validate as v
from mulebox.coordinator.errors import BadRequest

_HEX = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
_TREE = re.compile(r"[0-9a-f]{64}")
MAX_LEFT_OUT = 10_000_000


def scope(body: dict[str, Any]) -> dict[str, Any]:
    """`scope` of a submit: `related` for a run of only the tests a change touches (M34.2),
    with `narrows`, the full job it stands in for (M34.6; null from an older client)."""
    said = v.text(body, "scope", None)
    if said is not None and said != related_jobs.SCOPE:
        raise BadRequest(f"scope must be {related_jobs.SCOPE!r}")
    narrows = v.text(body, "narrows", None) if said else None
    if narrows is not None and len(narrows) > 200:
        raise BadRequest("narrows must be a job name")
    return {"scope": said, "narrows": narrows}


def echo(job: dict[str, Any]) -> dict[str, Any]:
    """`scope` in the submit reply: the client sends a narrowed job only to a node that keeps
    it apart (client/related_run.py)."""
    return {"scope": job["scope"]} if job.get("scope") else {}


def asked(body: dict[str, Any]) -> dict[str, Any]:
    commit, tree = v.text(body, "commit", None), v.text(body, "tree", None)
    if commit and not _HEX.fullmatch(commit):
        raise BadRequest("commit must be a git object id")
    if tree is not None and not _TREE.fullmatch(tree):
        raise BadRequest("tree must be a sha256")
    return {"git_commit": (commit or "") if tree is not None else None, "git_tree": tree,
            "left_out": v.integer(body, "left_out", None, 0, MAX_LEFT_OUT)
            if tree is not None else None}
