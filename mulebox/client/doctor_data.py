"""`mulebox doctor` on data a project fetches in every run (design.md, Data a project keeps fresh).

A scanner downloads its list of vulnerabilities once the one it has is old, inside the job or the CI run
that happens to come then. Where a job's command or a workflow names such a scanner and `data:`
does not, doctor says so. A guess from names, so a warning, never a failure."""

from __future__ import annotations

import re
from pathlib import Path

from mulebox.client.doctor import OK, WARN, Finding
from mulebox.client.init_ci import workflow_files
from mulebox.common.config import ProjectConfig

TOPIC = "data"
SCANNERS = ("trivy", "grype", "freshclam")


def findings(project: ProjectConfig, root: Path) -> list[Finding]:
    found = [Finding(OK, TOPIC, f"the node keeps {one.name} fresh for runs that ask "
                     f"`mulebox data path {one.name}`") for one in project.data]
    known = " ".join(f"{one.name} {one.fetch}" for one in project.data).lower()
    places = [(f"job {name}", str(command)) for name, command in project.jobs.items()]
    places += [(str(path), text) for path, text in workflow_files(root)]
    for tool in SCANNERS:
        where = [place for place, text in places if re.search(rf"\b{tool}\b", _code(text), re.I)]
        if where and tool not in known:
            found.append(Finding(WARN, TOPIC, f"{tool} ({', '.join(where)}) downloads its data in whichever run "
                                 "finds it old; the node can keep it fresh between runs: `mulebox guide data`"))
    return found


def _code(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
