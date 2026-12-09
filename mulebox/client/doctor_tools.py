"""`mulebox doctor`: the tools a project's commands start with, against what its nodes have.

A job finds what the node's owner finds in a shell there (worker/tool_path.py), and each worker
reports the tools of common/job_tools.py it found. A tool no node that would run the job has
fails the job with `command not found` (exit 127) once it reaches the node; doctor says it before
any upload. A warning, not a failure: the project's own `install` or `setup` may install it.
Nothing is said of a node that runs every job in a container (the image has the tools), of a
compose project (its services do), or of a worker too old to report.
"""

from __future__ import annotations

from collections.abc import Iterable

from mulebox.common import isolation
from mulebox.common.config import ProjectConfig
from mulebox.common.job_tools import GIVEN_BY, tools_in

from mulebox.client.doctor import WARN, Finding, Worker

AREA = "tools"


def wanted(project: ProjectConfig) -> list[str]:
    """The tools the project's commands start with, less those its pinned toolchains give."""
    given = {tool for name in project.toolchain for tool in GIVEN_BY.get(name, ())}
    commands = [project.setup, project.install, *project.jobs.values()]
    tools = [t for command in commands if command for t in tools_in(command)]
    return [t for t in dict.fromkeys(tools) if t not in given]


def _runs_on_node(project: ProjectConfig, worker: Worker) -> bool:
    """Whether this worker runs the project's jobs on the node itself, not in a container."""
    if project.compose or project.isolation == isolation.CONTAINER:
        return False
    return isolation.UNISOLATED in (worker.get("capabilities") or [])


def findings(project: ProjectConfig, workers: Iterable[Worker]) -> list[Finding]:
    nodes = [w for w in workers if w.get("online") and w.get("commands") is not None
             and _runs_on_node(project, w)]
    found = []
    for tool in wanted(project) if nodes else ():
        lacking = [str(w.get("worker")) for w in nodes if tool not in w["commands"]]
        if not lacking:
            continue
        having = [str(w.get("worker")) for w in nodes if tool in w["commands"]]
        where = (f"; {', '.join(having)} has it, and a job sent there runs" if having else
                 ", so a job that runs it fails with `command not found` (exit 127)")
        found.append(Finding(WARN, AREA, f"`{tool}` is not found on {', '.join(lacking)}{where}, "
                             "unless the project's install or setup puts it there. For the user: "
                             f"install {tool} on the node; if it is installed already, add its "
                             "folder to `job_path` in the node's node.toml "
                             "(troubleshooting.md, Jobs)"))
    return found
