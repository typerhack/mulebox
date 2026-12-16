"""`mulebox passed [job]`: did exactly the files of this checkout pass the full job? (M34.4,
design.md, CI asks the node.)

Made for GitHub CI's first job on the node's runner: it fingerprints the checkout the git way
(checkout_tree.py), takes the job's recipe from the committed `.mulebox.yml` as `check` would
send it, and asks the node (coordinator/passed.py). It says yes or no with the reason, writes
`passed=true|false` to `$GITHUB_OUTPUT` when GitHub gives one, and exits 0 either way: a no, a
doubt or an error means CI runs as before, never a failed job. `--json` prints the answer.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mulebox.client import checkout_tree
from mulebox.client.commands import connect, guarded, project_here
from mulebox.client.guard import UsageError
from mulebox.client.job_body import job_env, job_request
from mulebox.client.remote import request
from mulebox.common import run_keys
from mulebox.common.config import ProjectConfig, client_config_path, node_config_path
from mulebox.common.config_jobs import for_job
from mulebox.common.errors import MuleboxError
from mulebox.common.protocol import MessageType


def register(sub: argparse._SubParsersAction) -> None:
    found = sub.add_parser("passed", help="did exactly this checkout's files pass the full job "
                                          "on the node? (for CI; always exits 0)")
    found.add_argument("job", nargs="?", default="check", help="the job (default: check)")
    found.add_argument("--json", action="store_true", help="the answer as JSON")
    found.set_defaults(func=guarded(_passed))


def question(project: ProjectConfig, name: str, root: Path) -> tuple[dict[str, Any] | None, str]:
    """(the body to ask with, or None and why the answer is no without asking)."""
    files = checkout_tree.files_of(root, project.exclude, project.ignore_changes)
    if not files.commit:
        return None, "the checkout is not exactly its commit (a file changed or is untracked)"
    if files.left_out:
        return None, f"the commit has {files.left_out} files a job would not get (excludes)"
    job, _ = for_job(project, name)
    _, argv = job_request(job, name)
    return {"project": project.project, "job": name, "argv": argv, "tree": files.tree,
            "setup": job.setup, "install": job.install, "toolchain": dict(job.toolchain),
            "env": job_env(job), "tests": {"mode": job.tests},
            **({"run_url": url} if (url := _run_url()) else {})}, ""


def _run_url() -> str | None:
    server, repo, run = (os.environ.get(k) for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY",
                                                       "GITHUB_RUN_ID"))
    return f"{server}/{repo}/actions/runs/{run}" if server and repo and run else None


def link() -> Any:
    """The coordinator: the client's on a dev machine; on a node with no client config (a CI job
    on its runner), the node's own link, as the runner's hooks use (a worker may ask PASSED)."""
    if client_config_path().exists() or not node_config_path().exists():
        return connect()
    from mulebox.common.config import load_node_config
    from mulebox.worker.commands import open_link
    from mulebox.worker.paths import NodePaths

    node = load_node_config(None)
    return open_link(node, NodePaths.from_config(node.roots))


Call = Callable[[dict[str, Any]], dict[str, Any]]


def call_node(body: dict[str, Any]) -> dict[str, Any]:
    """Ask through a link (a host runner, a dev machine), naming the runner's reservation when
    GitHub's values say which job this is (M33.14). A sealed runner asks through its round's
    `io` folder instead (passed_sealed.py), and the node names its reservation there."""
    key = run_keys.of_env(os.environ)
    return link().call(request(MessageType.PASSED, **body,
                               **({"reservation": key} if key else {}))).body


def ask(project: ProjectConfig, name: str, root: Path, call: Call | None = None) -> dict[str, Any]:
    body, why = question(project, name, root)
    if body is None:
        return {"passed": False, "why": why, "job_id": None}
    try:
        found = (call or call_node)(body)
    except MuleboxError as exc:
        return {"passed": False, "why": f"the node could not answer ({exc})", "job_id": None}
    return {"passed": found.get("passed") is True, "why": str(found.get("why") or ""),
            "job_id": found.get("job_id")}


def answer_here(job: str, call: Call | None = None) -> dict[str, Any]:
    """The answer for the checkout here; any error before or while asking is a no, so CI runs
    as before and never fails or skips on it."""
    try:
        project, root = project_here()
        options = project.job_options.get(job)
        if job not in project.jobs or (options is not None and options.narrows):
            raise UsageError(f"no full job {job!r} in .mulebox.yml")
        return ask(project, job, root, call)
    except (MuleboxError, OSError, ValueError) as exc:
        return {"passed": False, "why": f"could not ask ({exc})", "job_id": None}


def _passed(args: argparse.Namespace) -> int:
    return report(answer_here(args.job), args.job, args.json)


def report(found: dict[str, Any], job: str, as_json: bool) -> int:
    """`passed=true|false` to `$GITHUB_OUTPUT`, the answer to the terminal; always 0."""
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as out:
            out.write(f"passed={'true' if found['passed'] else 'false'}\n")
    if as_json:
        print(json.dumps(found, sort_keys=True))
    else:
        verdict = "yes" if found["passed"] else "no"
        rests = f" (job {found['job_id']})" if found["passed"] and found["job_id"] else ""
        sys.stderr.write(f"mulebox: passed {job}: {verdict}, {found['why']}{rests}\n")
    return 0
