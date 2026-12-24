"""The node answers a sealed `mulebox-gate` job's questions (M34.4; design.md, Asking from an
isolated runner).

The container cannot reach the node; its `mulebox passed` (client/passed_sealed.py) writes the
ordinary `passed` request to the round's own `io` folder. The node answers only:
- a round whose job the node let in as `mulebox-gate`, by the `GITHUB_JOB` the started hook
  handed over before any step ran, kept in the node's memory (place.py), never read again from
  the folder the job can rewrite;
- after a handover only when the worker just before left word that the job had no answer yet, so
  no step of it could have rewritten that request (place_handover.py); a worker that stops answers
  nothing more, and a job already let in by an earlier worker gets no answer;
- a question about the place's own project, the one the owner named for its caches (`mulebox
  runner caches <name> --project <project>`, `caches_of` in its metadata); a runner with none
  answers no, saying that command;
- read without following a link, never blocking on a FIFO, a regular file of at most 64 KiB,
  JSON of a bounded depth holding the request's fields and no others.
At most 4 question files a round, counted as they are read, valid or not, one at a time. The
request goes through the node's own link, as a host runner's question does, and the coordinator
checks and records it (coordinator/passed.py). The answer file holds only `passed` and why.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.common import gate_files, safefile
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.protocol import MessageType
from mulebox.runners import layout
from mulebox.worker.link import CoordinatorLink, request
from mulebox.worker.paths import NodePaths

LOG = get_logger("runners.place_gate")
POLL_S = 0.5
MAX_DEPTH = 4


def asks(request_env: dict[str, str]) -> bool:
    """Whether a job let in with these values may ask (the node then says so in its answer)."""
    return request_env.get("GITHUB_JOB") == gate_files.GATE_JOB


def _too_deep(value: Any) -> bool:
    """Whether `value` nests deeper than MAX_DEPTH, looked at without recursion."""
    level = [(value, 0)]
    while level:
        item, depth = level.pop()
        if isinstance(item, (dict, list)):
            if depth >= MAX_DEPTH:
                return True
            level += [(child, depth + 1) for child in
                      (item.values() if isinstance(item, dict) else item)]
    return False


def read_question(io_dir: Path, n: int, paths: NodePaths) -> dict[str, Any] | str | None:
    """The question, why it is refused, or None while there is no such file."""
    try:
        data = safefile.read_bytes(io_dir / gate_files.question_name(n), paths.roots,
                                   gate_files.QUESTION_BYTES)
    except (MuleboxError, OSError):
        return "the question is not a regular file"
    if data is None:
        return None
    if len(data) > gate_files.QUESTION_BYTES:
        return f"the question is over {gate_files.QUESTION_BYTES // 1024} KiB"
    try:
        body = json.loads(data)
    except (ValueError, RecursionError):
        return "the question is not JSON"
    if not isinstance(body, dict) or _too_deep(body):
        return "the question is not a `passed` request"
    if not body.keys() <= gate_files.FIELDS or not {"project", "job", "argv", "tree"} <= body.keys():
        return "the question holds fields a `passed` request does not"
    return body


def answer_of(question: dict[str, Any] | str, project: str | None, place: str,
              link: CoordinatorLink, reservation: str | None = None) -> dict[str, Any]:
    """The answer for the job; the node names the round's reservation (`reservation`) itself,
    so the coordinator knows which row asked (M33.14): never a value the job wrote."""
    if isinstance(question, str):
        return {"passed": False, "why": question}
    if not project:
        return {"passed": False, "why": (
            f"the runner names no project; the owner sets one with `mulebox runner caches "
            f"{place} --project <project>`")}
    if question["project"] != project:
        return {"passed": False, "why": f"this runner answers only for project {project}"}
    try:
        reply = link.call(request(MessageType.PASSED, **question,
                                  **({"reservation": reservation} if reservation else {})))
    except MuleboxError as exc:
        return {"passed": False, "why": f"the node could not answer ({exc})"}
    if reply.type is MessageType.ERROR:
        return {"passed": False, "why": f"the node refused: {reply.body.get('message')}"}
    return {"passed": reply.body.get("passed") is True, "why": str(reply.body.get("why") or "")}


def serve(io_dir: Path, *, meta: dict[str, Any], place: str, link: CoordinatorLink,
          paths: NodePaths, ended: Callable[[], bool],
          wait: Callable[[float], Any], reservation: str | None = None) -> int:
    """Answer the round's questions until it ended (`ended`) or 4 were read; how many were.
    `wait(seconds)` pauses between looks (the round's own end event)."""
    project = meta.get("caches_of") if isinstance(meta.get("caches_of"), str) else None
    seen: set[int] = set()
    while not ended() and len(seen) < gate_files.QUESTIONS:
        for n in range(1, gate_files.QUESTIONS + 1):
            if n in seen or ended():
                continue
            question = read_question(io_dir, n, paths)
            if question is None:
                continue
            seen.add(n)
            found = answer_of(question, project, place, link, reservation)
            if ended():
                return len(seen)  # a handed over or ended round answers nothing more
            try:
                layout.write_file(paths, io_dir / gate_files.answer_name(n), json.dumps(found),
                                  0o644)
            except (MuleboxError, OSError) as exc:
                LOG.warning("isolated runner %s: could not answer question %d: %s", place, n, exc)
        wait(POLL_S)
    return len(seen)
