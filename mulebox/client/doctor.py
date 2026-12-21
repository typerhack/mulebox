"""What `mulebox doctor` concludes: pure, from the project and what the machine reported.

Findings are `ok`, `warn` (it may still work) or `fail` (a job would not run). A machine that
is too old to report its toolchains is a warning, not a failure: doctor does not know.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from mulebox.client import machine_health
from mulebox.client.skill_install import AHEAD, BEHIND, DIFFERS, MISSING, Copy
from mulebox.common import disk, internet, isolation, systems, upgrade
from mulebox.common.config import FOUND_ON_NODE, SIMULATOR, XCODE, ProjectConfig
from mulebox.common.dashboard_address import place
from mulebox.common.env_rules import unknown_references
from mulebox.common.versions import compare, same_release

OK, WARN, FAIL = "ok", "warn", "fail"
TOPIC_WIDTH = 9
Worker = dict[str, Any]
Facts = dict[str, Any]  # {"version": str | None, "workers": list[Worker] | None}


@dataclass(frozen=True)
class Finding:
    level: str
    topic: str
    text: str


def env_references(project: ProjectConfig) -> list[Finding]:
    """Names in `env:` this file cannot explain. Later entries never get here: they fail to
    load. These may come from the machine's `job_env`; if not, the job cannot start."""
    return [Finding(WARN, "env", f"{key} uses ${{{name}}}, which is no earlier env: entry and no "
                    "mulebox variable; unless the machine's job_env sets it, the job cannot "
                    "start (exit 5)") for key, name in unknown_references(project.env)]


def registries(reached: dict[str, Any]) -> list[Finding]:
    """What the machine could connect to, from a `reach` reply."""
    missing = sorted(host for host, ok in reached.items() if not ok)
    if missing:
        return [Finding(WARN, "registry", f"the node cannot connect to "
                        f"{', '.join(missing)}: a job that must fetch an image from there "
                        "would not start (exit 5). Images it already has still work")]
    return [Finding(OK, "registry", f"the node can connect to {host}")
            for host in sorted(reached)]


def dashboard(facts: Facts) -> list[Finding]:
    """Where the user can watch, if the machine says."""
    found = place(facts.get("dashboard"))
    return [Finding(OK, "dashboard", found)] if found else []


def versions(client: str, facts: Facts) -> list[Finding]:
    """Client against machine, machine against its workers."""
    machine = facts.get("version")
    if not machine:
        return [Finding(WARN, "version", "the node did not say its version")]
    if machine == client:
        out = [Finding(OK, "version", f"client and node both run {client}")]
    else:
        fix = ("upgrade the dev machine: " + upgrade.command() if compare(client, machine) == -1
               else "bring the machine up with `mulebox setup <host>`")
        out = [Finding(WARN, "version", f"client {client}, node {machine}: newer "
                       f"options may be ignored or refused; {fix}")]
    for worker in facts.get("workers") or ():
        reported = worker.get("version")
        if reported and reported != machine:
            out.append(Finding(WARN, "version", f"worker {worker.get('worker')} runs {reported}, "
                               f"its coordinator {machine}; run `mulebox setup` for the "
                               "older one from a dev machine on the newer mulebox"))
    return out


def _needed(project: ProjectConfig) -> list[str]:
    """What the coordinator asks of a node for this project's jobs, the system too."""
    return systems.with_system(project.all_needs, project.system)


def _missing(worker: Worker, project: ProjectConfig) -> list[str]:
    """What this worker lacks and no job can add."""
    offers = set(systems.inferred(worker.get("capabilities") or ()))  # an old one names none
    return [f"capability {need}" for need in _needed(project) if need not in offers]


def _toolchain_gaps(worker: Worker, project: ProjectConfig) -> list[str]:
    """Versions a job would install first; toolchains it does not report are not counted."""
    tools = worker.get("toolchains")
    gaps = []
    for name, version in project.toolchain.items() if tools is not None else ():
        if name in FOUND_ON_NODE:
            continue  # never installed by a job: _node_gaps
        have = tools.get(name) or []
        if version not in have:
            gaps.append(f"{name} {version} (has {', '.join(have) or 'none'})")
    return gaps


_LABEL = {XCODE: "Xcode", SIMULATOR: "the simulator runtime"}


def _node_gaps(worker: Worker, project: ProjectConfig) -> list[str]:
    """A pinned Xcode or simulator runtime this Mac lacks: a job there would exit 5."""
    tools = worker.get("toolchains")
    gaps = []
    for name in FOUND_ON_NODE if tools is not None else ():
        version, have = project.toolchain.get(name), tools.get(name) or []
        if version is not None and not any(same_release(v, version) for v in have):
            gaps.append(f"{_LABEL[name]} {version} ({worker.get('worker')} has "
                        f"{', '.join(have) or 'none'})")
    return gaps


def _wanted(project: ProjectConfig, leaving: Sequence[str] = ()) -> str:
    """What the project needs, without what is only to be installed (`leaving`, as _toolchain_gaps
    words it): a machine does not offer what a first job has yet to fetch."""
    wanted = [*_needed(project), *(f"{n} {v}" for n, v in project.toolchain.items())]
    kept = [item for item in wanted if not any(gap.startswith(f"{item} (") for gap in leaving)]
    return ", ".join(kept) or "nothing special"


def _fix(project: ProjectConfig) -> str:
    mac = (f"; `{XCODE}` and `{SIMULATOR}` are offered by a Mac node with Xcode and a "
           "simulator runtime installed, by themselves"
           if set(FOUND_ON_NODE) & set(_needed(project)) else "")
    system = next((s for s in systems.SYSTEMS if s in _needed(project)), None)
    os_note = (f"; `{system}` is the system its jobs run on, offered by every such node by "
               "itself (`os:` in .mulebox.yml, or `os: any` for either)" if system else "")
    return f"a capability goes into `capabilities` in the machine's node.toml{mac}{os_note}"


def machines(project: ProjectConfig, workers: list[Worker]) -> list[Finding]:
    """Can any machine run this project?"""
    if not workers:
        return [Finding(WARN, "machine", "no node has connected to this coordinator yet, "
                        "so a job would wait; tell the user")]
    gaps = {w.get("worker"): _missing(w, project) for w in workers}
    able = [w for w in workers if not gaps[w.get("worker")]]
    if not able:
        lacking = "; ".join(f"{name} lacks {', '.join(miss)}" for name, miss in gaps.items())
        return [Finding(FAIL, "machine", f"no node can run this project: {lacking}. "
                        f"{_fix(project)}")]
    usable = [w for w in able if w.get("online")]
    to_install = sorted({gap for w in usable for gap in _toolchain_gaps(w, project)})
    if not usable:
        names = ", ".join(str(w.get("worker")) for w in able)
        return [Finding(WARN, "machine", f"only offline machines can run this project: {names}; "
                        "a job would wait for one of them")]
    unsure = [str(w.get("worker")) for w in usable if w.get("toolchains") is None]
    if unsure and project.toolchain:
        return [Finding(WARN, "machine", f"{', '.join(unsure)} did not report its toolchains (its "
                        f"mulebox is older), so {_wanted(project)} is unconfirmed")]
    node_gaps = {str(w.get("worker")): _node_gaps(w, project) for w in usable}
    if all(node_gaps.values()):
        lacking = "; ".join(gap for gaps in node_gaps.values() for gap in gaps)
        return [Finding(FAIL, "machine", f"no online Mac node has all of it: {lacking}; mulebox "
                        "installs neither Xcode nor simulator runtimes, so a job would exit 5. "
                        "Pin one of those, or install it on a Mac node")]
    names = ", ".join(str(w.get("worker")) for w in usable)
    ready = any(not _toolchain_gaps(w, project) for w in usable)
    found = [Finding(OK, "machine", f"{names} offers what this project needs: "
                     f"{_wanted(project, () if ready else to_install)}")]
    if to_install:
        found.append(Finding(OK, "machine", f"{'; '.join(to_install)}: the first job installs it, "
                             "once, which can take minutes"))
    if set(FOUND_ON_NODE) & set(_needed(project)):
        found += _xcodes(w for w in usable if not node_gaps[str(w.get("worker"))])
    return found + _not_taking(usable)


def _not_taking(workers: Iterable[Worker]) -> list[Finding]:
    """A node that can run the project but takes no job now, or only some: draining, dev mode,
    resting or withholding a capability; what it says for itself, and the owner's fix."""
    found = []
    for w in workers:
        name, health = str(w.get("worker")), w.get("health")
        if w.get("draining"):
            found.append(Finding(WARN, "machine", f"{name} is draining and takes no new job; "
                                 f"for the owner: `mulebox machine resume {name}`"))
        elif w.get("dev"):
            found.append(Finding(WARN, "machine", f"{name} is in dev mode and takes only jobs "
                                 f"sent with `--on {name}`"))
        if said := machine_health.state(health):
            lines = " ".join(line.strip() for line in machine_health.problem_lines(name, health))
            found.append(Finding(WARN, "machine", f"{name} is {said}: {lines}".rstrip(": ")))
    return found


def _xcodes(workers: Iterable[Worker]) -> list[Finding]:
    """Each Mac's Xcodes with their SDKs and simulator runtimes, as its worker reports them."""
    found = []
    for w in workers:
        tools = w.get("toolchains") or {}
        if tools.get(XCODE):
            found.append(Finding(OK, "xcode", f"{w.get('worker')}: Xcode "
                                 f"{', '.join(tools[XCODE])}; SDKs "
                                 f"{', '.join(tools.get('xcode-sdk') or ()) or 'none reported'}; "
                                 f"simulators {', '.join(tools.get('simulator') or ()) or 'none'}"))
    return found


def inventory(workers: list[Worker]) -> list[Finding]:
    """Outside a project: what each machine offers, with nothing to compare it to."""
    return [Finding(OK, "machine", f"{w.get('worker')} ({'online' if w.get('online') else 'offline'})"
                    f": {', '.join(w.get('capabilities') or ()) or 'no capabilities'}")
            for w in workers] + _xcodes(workers)


def disks(workers: list[Worker]) -> list[Finding]:
    found = []
    for w in workers:
        total = ((w.get("load") or {}).get("disk") or {}).get("total")
        if w.get("online") and disk.is_low(w.get("disk_free"), total):
            found.append(Finding(WARN, "disk", disk.warning(str(w.get("worker")), w["disk_free"],
                                                            total)))
    return found


def internet_reach(workers: list[Worker]) -> list[Finding]:
    """Whether each online node reaches the internet (M33.16): a warning when it does not, or
    only partly, as jobs that need nothing from outside still run; nothing when not known."""
    found = []
    for w in workers:
        name, report = str(w.get("worker")), w.get("internet")
        if not w.get("online") or not report:
            continue
        if line := internet.sentence(name, report):
            found.append(Finding(WARN, "internet", line))
        elif report.get("state") == internet.CONNECTED:
            found.append(Finding(OK, "internet", f"{name} reaches the internet"))
    return found


def walled_builds(workers: list[Worker]) -> list[Finding]:
    """Whether a compose job from away that builds can run (M27.8): said for an online node that
    walls compose jobs from away, by whether its probe proved its walled builder."""
    found = []
    for w in workers:
        offers, name = w.get("capabilities") or [], str(w.get("worker"))
        if not w.get("online") or isolation.WALLED_COMPOSE not in offers:
            continue
        if isolation.WALLED_BUILD in offers:
            found.append(Finding(OK, "builds from away", f"{name} builds images walled"))
        else:
            found.append(Finding(OK, "builds from away", f"{name} cannot build images walled "
                                 "yet: a compose project with `build:` runs from home only; "
                                 f"`mulebox setup {name}` prints the line its kernel may need, "
                                 "and the worker's log says why its probe failed"))
    return found


def skills(copies: list[Copy], schema: int) -> list[Finding]:
    """The agent skill in each Claude config folder; no folders, nothing to say."""
    if copies and all(copy.state == MISSING for copy in copies):
        return [Finding(OK, "skill", "not installed; `mulebox skill install` adds it")]
    out = []
    for copy in copies:
        if copy.state in (BEHIND, DIFFERS):
            written = f"schema {copy.schema}" if copy.schema else "no schema"
            out.append(Finding(WARN, "skill", f"the copy in {copy.folder} is out of date (written "
                               f"for {written}, current {schema}): run `mulebox skill update`, "
                               "then read the skill again"))
        elif copy.state == AHEAD:
            out.append(Finding(WARN, "skill", f"the copy in {copy.folder} is newer than this "
                               f"mulebox; upgrade mulebox: {upgrade.command()}"))
        elif copy.state != MISSING:
            out.append(Finding(OK, "skill", f"{copy.state} in {copy.folder}"))
    return out


def worst(findings: list[Finding]) -> str:
    levels = {finding.level for finding in findings}
    return FAIL if FAIL in levels else WARN if WARN in levels else OK


def render(findings: list[Finding]) -> str:
    lines = [f"{f.level:<4}  {f.topic:<{TOPIC_WIDTH}} {f.text}" for f in findings]
    return "\n".join(lines) + "\n"


def as_json(findings: list[Finding]) -> dict[str, Any]:
    return {"result": worst(findings), "findings": [asdict(f) for f in findings]}
