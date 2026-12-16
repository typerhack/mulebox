"""`mulebox passed` inside an isolated runner's container (M34.4; design.md, Asking from an
isolated runner).

The helper the node puts in the place's `hooks` folder (runners/gate_helper.py) runs this, from
a copy of mulebox's own `client` and `common`, so the question is the one a host runner asks:
the same walk over the checkout's files, excludes and recipe (passed_commands.question). Only
the way to the node differs: the container has no link, so the request goes to the round's own
`io` folder as `passed-<n>.json` (written whole, then linked into place) and the answer is read back from
`passed-<n>.answer.json` (runners/place_gate.py). No answer within 30 s, a job the node did not
let in as `mulebox-gate`, or a fifth question is a no. As on a host it exits 0 whatever
happened, so CI runs as before on any doubt.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from mulebox.client import passed_commands
from mulebox.common import gate_files
from mulebox.common.errors import MuleboxError


class NoAnswer(MuleboxError):
    """The node gave no answer through the round's folder: said as the no's reason, never as
    an error of its own."""


def io_dir() -> Path:
    return Path(os.environ.get("MULEBOX_GATE_IO") or gate_files.IO_MOUNT)


def admitted(folder: Path) -> bool:
    """Whether the node said, in its answer to the started hook, that it answers questions."""
    try:
        said = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(said, dict) and said.get(gate_files.ADMITTED) is True


def _put_question(folder: Path, body: dict[str, Any]) -> int:
    """Write the question under the first free number; the number. Linked into place, never
    renamed over: two asking at once never take the same number."""
    temp = folder / f".passed-{secrets.token_hex(4)}.tmp"
    temp.write_text(json.dumps(body), encoding="utf-8")
    try:
        for n in range(1, gate_files.QUESTIONS + 1):
            try:
                os.link(temp, folder / gate_files.question_name(n))
                return n
            except FileExistsError:
                continue
    finally:
        temp.unlink()
    raise NoAnswer(f"this job asked {gate_files.QUESTIONS} questions already")


def file_call(folder: Path, wait_s: float = gate_files.WAIT_S,
              sleep: Any = time.sleep, clock: Any = time.monotonic) -> passed_commands.Call:
    """A `call` for passed_commands.ask that goes through `folder`."""

    def call(body: dict[str, Any]) -> dict[str, Any]:
        if not admitted(folder):
            raise NoAnswer(f"this job was not let in as {gate_files.GATE_JOB!r}, the only job "
                           "a sealed runner answers")
        n = _put_question(folder, body)
        deadline = clock() + wait_s
        while clock() < deadline:
            try:
                found = json.loads((folder / gate_files.answer_name(n)).read_text(
                    encoding="utf-8"))
            except (OSError, ValueError):
                sleep(0.2)
                continue
            if isinstance(found, dict):
                return found
            raise NoAnswer("the node's answer is not one JSON object")
        raise NoAnswer(f"no answer in {gate_files.WAIT_S:.0f} s")

    return call


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="mulebox", description=(
        "mulebox in an isolated runner: only `passed`, for CI's mulebox-gate job"))
    sub = parser.add_subparsers(dest="command", required=True)
    found = sub.add_parser("passed", help="did exactly this checkout's files pass the full job?")
    found.add_argument("job", nargs="?", default="check")
    found.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    answer = passed_commands.answer_here(args.job, file_call(io_dir()))
    return passed_commands.report(answer, args.job, args.json)
