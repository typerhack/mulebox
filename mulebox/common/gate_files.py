"""The question channel of an isolated runner's `mulebox-gate` job (M34.4; design.md, Asking
from an isolated runner).

A sealed job has no link to the node. Its `mulebox passed` writes the ordinary `passed` request
to `passed-<n>.json` in the round's own `io` folder and waits for `passed-<n>.answer.json`; the
node reads it there (runners/place_gate.py) and asks through its own link. Both sides take their
names and limits from here: the container's side (client/passed_sealed.py) runs from a copy of
mulebox's `client` and `common` packages (runners/gate_helper.py).
"""

from __future__ import annotations

GATE_JOB = "mulebox-gate"  # the GitHub job id CI's question job has (coordinator/gate_job.py)
HOOKS_MOUNT = "/mulebox-hooks"  # the place's `hooks` folder in the container, read-only
IO_MOUNT = "/mulebox-io"  # the round's own `io` folder in the container
HELPER = "gate"  # the helper's folder in `hooks`; its `bin` goes on the job's PATH
QUESTIONS = 4  # question files a round looks at
QUESTION_BYTES = 64 * 1024
WAIT_S = 30.0  # how long the job waits for an answer; then it is no
ADMITTED = "questions"  # in the hook's answer: the node answers this job's questions
FIELDS = frozenset({"project", "job", "argv", "tree", "setup", "install", "toolchain", "env",
                    "tests", "run_url"})  # the `passed` request's fields, and no others


def question_name(n: int) -> str:
    return f"passed-{n}.json"


def answer_name(n: int) -> str:
    return f"passed-{n}.answer.json"
