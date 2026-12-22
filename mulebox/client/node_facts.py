"""`mulebox nodes`: every node, and with a job every node measured against it (coordinator/
node_measure.py), for whoever picks the job's node.

    mulebox nodes [--json]             every node: its system, home or not, free slots
    mulebox nodes for <job> [--json]   ... against a job of this project, or one that waits (its
                                       id): can it run there, when, is the branch's folder there,
                                       and which node the order gives it
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from mulebox.client import gitinfo
from mulebox.client.commands import _named_job, connect, guarded
from mulebox.client.job_body import job_env, job_request
from mulebox.client.remote import request
from mulebox.common import units
from mulebox.common.config_jobs import for_job
from mulebox.common.protocol import MessageType


def add(nodes: argparse.ArgumentParser, actions: Any) -> None:
    nodes.add_argument("--json", action="store_true", help="stable keys for tools")
    nodes.set_defaults(func=guarded(_nodes), job=None)
    measured = actions.add_parser("for", help="every node measured against one job")
    measured.add_argument("job", help="a job of this project, or the id of one that waits")
    measured.add_argument("--json", action="store_true", help="stable keys for tools")
    measured.set_defaults(func=guarded(_nodes))


def fields(job: str | None) -> dict[str, Any]:
    """What the job needs, as `mulebox check` would send it, with no snapshot."""
    if job is None:
        return {}
    if job.startswith("job-"):
        return {"job_id": job}
    project, root = _named_job(job)
    name, argv = job_request(project, job)
    project, _ = for_job(project, job, None)
    return {"project": project.project, "job": name, "argv": argv, "needs": list(project.all_needs),
            "env": job_env(project), "branch": gitinfo.branch(root),
            **({"os": project.system} if project.system else {}),
            **({"size": project.size} if project.size else {})}


def line(node: dict[str, Any], for_a_job: bool) -> str:
    facts = [node["system"], "at home" if node["home"] else "in another place"]
    if not for_a_job:
        facts.append(f"{node['free']} of {node.get('slots') or '?'} slots free" if node["online"]
                     else "offline")
        if not node["home"]:
            facts.append("runs " + (", ".join(node.get("projects") or []) or "no project yet"))
        return f"{node['node']}: {', '.join(facts)}"
    if not node["can_run"]:
        return f"{node['node']}: {', '.join(facts)}; cannot run it now: {node['why_not']}"
    if node.get("only_on"):
        facts.append(f"in dev mode, only with --on {node['node']}")
    start = node.get("start_s")
    facts.append("start not known" if start is None else "starts now" if start < 30
                 else f"starts in about {units.duration(start)}")
    if node.get("usual_s"):
        facts.append(f"usually takes {units.duration(node['usual_s'])} there")
    if node.get("warm"):
        facts.append("the branch's folder is there")
    return f"{node['node']}: {', '.join(facts)}" + ("  <- by the order" if node["first"] else "")


def _nodes(args: argparse.Namespace) -> int:
    body = connect().call(request(MessageType.PLACEMENT, action="measure",
                                  **fields(args.job))).body
    found = body["nodes"]
    if args.json:
        print(json.dumps({k: body[k] for k in ("nodes", "job", "systems", "agents") if k in body},
                         indent=2, sort_keys=True))
    else:
        print("\n".join(line(node, "job" in body) for node in found) or "no node is known yet")
    return 0
