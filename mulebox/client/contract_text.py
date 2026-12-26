"""The text of `mulebox contract` (the facts: contract.py). Three lengths, as every line an agent
reads is carried along for the rest of its session (design.md, What mulebox costs an agent):
`render` by default, `render_project` for `--project`, `render_full` for `--full`."""

from __future__ import annotations

from typing import Any

from mulebox.client import guide
from mulebox.client.contract import FULL_GATE, Contract
from mulebox.client.excludes import BUILTIN_EXCLUDES

SNAPSHOT = ("A job runs on a snapshot of your files, uncommitted ones included and without git "
            "history; nothing needs committing first.")
# Each of contract.EXIT_CODES in a word or two; what to do is in the rules and the job's last lines.
EXIT_WORDS = {2: "usage or config", 3: "node unreachable", 4: "refused by the node",
              5: "could not start", 8: "its tests did not show they ran", 75: "interrupted",
              76: "stopped: stuck", 124: "timed out", 130: "cancelled"}


def _bullets(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items]


def _setting_text(project: dict[str, Any], name: str) -> str:
    settings = project["job_settings"].get(name)
    if settings is None:
        return ""
    own = settings["setup"] != project["setup"]  # the project's own is said once, above the jobs
    setup = f", setup: {settings['setup'] or 'none'}" if own else ""
    containers = "" if settings["compose"] or not project["compose"] else ", no containers"
    if settings.get("download") != project.get("download"):
        setup += f", download: {settings['download'] or 'none'}"
    ports = "".join(f", port ${variable}" for variable in settings["ports"])
    tests = "" if settings["tests"] == "auto" else f", tests: {settings['tests']}"
    asked = settings["size"] or {}
    size = (f", {asked['cores']:g} cores" if "cores" in asked else "") + (
        f", {asked['memory'] / 1e9:g} GB" if "memory" in asked else "")
    keep = f", keeps {', '.join(settings['keep'])}" if settings["keep"] else ""
    split = f", shards {', '.join(settings['shards'])}" if settings.get("shards") else ""
    narrows = (f", only the tests a change touches, never a pass of {settings['narrows']}"
               if settings.get("narrows") else "")
    said = f"{setup}{containers}{ports}{tests}{size}{keep}{split}{narrows}".removeprefix(", ")
    return f" ({said})" if said else ""


def _project_text(project: dict[str, Any] | None) -> list[str]:
    if project is None:
        return ["No .mulebox.yml here: this project is not set up for mulebox yet.",
                "Setup steps: section 2 of https://github.com/typerhack/mulebox/blob/main/docs/agents.md."]
    lines = [f"Project: {project['name']} (check-in every {project['timeout_min']} min)"]
    if project.get("download"):
        lines.append(f"Download, while a job waits in line: {project['download']}")
    if project.get("data"):
        lines.append(f"Kept fresh on the node, a script asks `mulebox data path <name>`: {', '.join(project['data'])}")
    if project["install"]:
        lines.append(f"Install, only when what it depends on changed: {project['install']}")
    if project["setup"]:
        lines.append(f"Setup before a job, skipped while nothing it depends on changed: "
                     f"{project['setup']}")
    if not project.get("download"):
        lines.append("No `download:` step. If a job downloads packages, browsers or data in its own "
                     "command, name that command there, so it is done while the job waits in line: "
                     "`mulebox guide downloads`")
    lines += ["", "Jobs:"]
    for name, command in project["jobs"].items():
        run = "mulebox check" if name == FULL_GATE else f"mulebox check {name}"
        lines.append(f"- {run}: {command}{_setting_text(project, name)}")
    if project["needs"]:
        lines += ["", f"Needs a node with: {', '.join(project['needs'])}"]
    if project["compose"]:
        lines += ["", f"Compose files: {', '.join(project['compose'])} (mulebox starts and "
                  "removes their containers; never run docker compose up or down)"]
    if project["isolation"]:
        lines.append(f"Isolation: {project['isolation']}")
    if project.get("fresh"):
        lines.append(f"Every job starts without (fresh:): {', '.join(project['fresh'])}")
    if project["github_status"]:
        lines.append("github_status: a check on a pushed commit posts its result to GitHub")
    return lines


def _exit_codes(contract: Contract) -> str:
    named = [f"{e['code']} {EXIT_WORDS[e['code']]}" for e in contract["exit_codes"]]
    return f"Exit codes: the job's own, or mulebox's: {', '.join(named)}."


def render_project(contract: Contract) -> str:
    """What is this project's own (`--project`): all that an agent with the skill still needs."""
    lines = [f"mulebox {contract['mulebox_version']} contract, schema {contract['schema']}", "",
             *_project_text(contract["project"]), ""]
    if own := contract["never_uploaded"][len(BUILTIN_EXCLUDES):]:
        lines.append(f"Never uploaded, beside secret files: {', '.join(own)}")
    lines += [SNAPSHOT, _exit_codes(contract)]
    return "\n".join(lines) + "\n"


def render(contract: Contract) -> str:
    """What `mulebox contract` prints: this project's facts and every rule an agent needs before
    it acts, enough with no skill loaded. The rules are SKILL.md's own sections (guide.py), so
    there is one text of them."""
    return (f"{render_project(contract)}\n{guide.rules()}\n"
            "Every fact, event, rule and error code: `mulebox contract --full`.\n")


def render_full(contract: Contract) -> str:
    """Every fact as plain text (`--full`); `--json` gives the same with stable keys."""
    lines = [f"mulebox {contract['mulebox_version']} contract, schema {contract['schema']}", "",
             *_project_text(contract["project"]), "", "Commands:"]
    lines += [f"- {name.replace('_', ' ')}: {text}" for name, text in contract["commands"].items()]
    lines += ["", "Ways to wait:", *_bullets(contract["ways_to_wait"]),
              "", "Events:", *_bullets(contract["events"]),
              "", f"Through mulebox: {', '.join(contract['through_mulebox'])}",
              f"Keep local: {', '.join(contract['keep_local'])}", "", "Git:",
              *_bullets(contract["git"]),
              *(["", "Containers:", *_bullets(contract["compose"])] if contract["compose"] else []),
              "", "Package caches:", *_bullets(contract["caches"]),
              "", "Stages:", *_bullets(contract["stages"]),
              "", "Time limits:", *_bullets(contract["time_limits"]),
              "", "Tests:", *_bullets(contract["tests"]),
              "", "Never uploaded:",
              ", ".join(contract["never_uploaded"]), "",
              "Exit codes (otherwise the job's own code):"]
    lines += [f"- {e['code']}: {e['meaning']}. {e['action']}." for e in contract["exit_codes"]]
    lines += ["", "Errors (`mulebox: error [code]: ...`, then `mulebox: fix: ...`; do the fix):"]
    lines += [f"- {e['code']} (exit {e['exit']}): {e['meaning']}." for e in contract["errors"]]
    lines += ["", "Rules:", *_bullets(contract["rules"])]
    return "\n".join(lines) + "\n"
