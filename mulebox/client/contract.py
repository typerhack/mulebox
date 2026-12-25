"""`mulebox contract`: how to work in this project through mulebox, for an agent to read.

Generated, not written: the facts come from `.mulebox.yml` and from the tables the code
itself uses, so there is no second copy to drift. It reads no network, so it still
answers when the node is down, which is when an agent most needs its rules.
`schema` rises when a key is removed or changes meaning, and when the skill has to teach
something new, because that is how an installed skill finds out it is behind: SKILL.md says
which schema it was written for (tests/test_skill.py ties the two). Adding keys alone is safe.
"""

from __future__ import annotations

from typing import Any

from mulebox.client import report
from mulebox.client.contract_rules import RULES, TESTS, TIME_LIMITS, WAYS_TO_WAIT
from mulebox.client.excludes import BUILTIN_EXCLUDES
from mulebox.common import error_codes, systems
from mulebox.common.config import DEFAULT_LOG_DAYS, ProjectConfig
from mulebox.common.config_jobs import for_job, port_variable
from mulebox.common.status import STAGES

# 2: `project.services` removed; `project.needs` includes what compose implies
# 3: the skill teaches detached jobs and events, and says the schema it was written for
# 4: the skill teaches package caches, stages, `usual` and log retention
# 5: timeout_min is a check-in; the skill teaches check-ins, unattended jobs and exit 76
# 6: a job may have settings; `project.job_settings`
# 7: `job_settings` has `ports`
# 8: `cache-npm`, `cache-pip`, `stage` events, `last_line`, `running_ahead`, activity is the job's own
# 9: no unattended rule: a check_in is a question, `mulebox ok` answers it, a stuck job with no
#    answer stops, results wait for an absent agent, and `check` does not repeat a tested job
# 10: jobs of different branches run at once, one branch waits in line, `branch_busy`
# 11: a job installs its own pinned toolchain
# 12: `project.install`, `mulebox warm`, an `install` stage, and exit 5 when `install` fails
# 13: `take_it_back` is gone: it was `its_result` under a second name
# 14: `mulebox run --in <service>`
# 15: a `toolchain` stage, only when a job installs a pinned one
# 16: `stuck` and `moving` events and `looks` in status: a running job that looks stuck
# 17: a pass proves its tests ran: `tests`, exit 8, `mulebox check --fewer-tests`
# 18: every error has a code and a fix line, also as JSON with --json: `errors`
# 19: a failed compose job is kept for a rerun: `mulebox check --from-stage <stage>`
# 20: files back: `keep:` in .mulebox.yml or `--keep`, and `mulebox fetch <job-id>`
# 21: `mulebox hold <node> -- <cmd>` holds a node for a person; agents only when asked
# 22: commands the skill names, `queue --json`; 23: `history`, --json end objects
# 24: sharded jobs: `shards:` on a job, `--shard`, group ids for wait, status, logs, cancel
# 25: `fresh:` in .mulebox.yml, generated paths every job starts without: `project.fresh`
# 26: pauses say who and why: an agent gives --reason to hold or pause; reasons name who
# 27: remote access pairing: `mulebox remote list|status|revoke` alone, `pair` and 2FA codes only
#     by the user
# 28: the relay on a VPS: `mulebox relay plan|check|status` alone (and `off`), install,
#     uninstall, on, homes and DNS or Cloudflare settings only with the user's yes (docs/relay.md)
# 29: errors from away (M27.6): remote.not_allowed, remote.project_not_allowed, remote.limit,
#     remote.away_off, remote.session_ended, remote.session, remote.entry_down, relay.unreachable,
#     relay.refused; no new command for agents yet (the client's route is M27.7)
# 30: jobs from away run isolated with no home network (M27.8): remote.apple_refused,
#     remote.compose_refused; proxy variables are set in such a job
# 31: away mode from the dev machine (M27.9): `mulebox away status|off` alone, `away on` only
#     with the user's code; remote.relay_switch, remote.vps_unknown
# 32: a running job's progress (M14.21): `progress` in status activity and check-ins, and a
#     `progress` event, with pct, source (counter, tests or stages), text and whole (the whole
#     job's share with stage history, else null); an estimate
# 33: a GitHub job in a slot has progress too (M14.22), in `status`'s activity only: by its
#     steps, with step and steps, source stages, or steps when counted against the job's own
#     list; always an estimate
# 34: projects from away picked by the owner (M27.14): a project off a device's list is refused
#     with remote.code_needed before any upload; one code from the user, `--code <code>` on
#     check or run, adds it once; `mulebox remote projects --json` shows the list
# 35: remote access set up by an agent (M27.15): `mulebox remote setup --json` gives every step
#     with what is left and who does it; remote.no_relay, remote.setup_programs,
#     remote.setup_owner_step (its `owner_line` is for the user), remote.setup_unsigned
# 36: compose jobs from away (M27.8): allowed per project by the user (`mulebox remote projects
#     --compose-on`), then run walled; remote.compose_build, remote.registry_private
# 37: a GitHub run waiting for a slot has `github_clock` (`timeout_min`) in status and queue:
#     GitHub's time limit counts the wait; the agent proposes step-level limits, never edits
#     the workflow unasked (M16.12)
# 38: who may boost (M16.13): a dev machine's key steers only the jobs it sent (job.not_yours);
#     boost, first and up only on the user's confirmation, and a third in a row of one project
#     needs the user's 2FA code (boost.code_needed, `--code -` on stdin); the order rules are the
#     user's: a change needs their code (order.code_needed)
# 39: a waiting job's `estimate` in status, queue and the queued event (M16.13): start_s, end_s,
#     unknown_ahead, choices (boost, elsewhere, github) and likely_cancelled; the agent gives the
#     choices to the user when the start is far, never picks one itself
# 40: a running job's `progress` may be source `count` with `pct` null: tests counted so far
#     with nothing to measure them against (a `mulebox run` command, new each time); say the
#     count, never a percentage (M33.10)
# 41: a job that narrows another (M34.2): `narrows` in job_settings; `mulebox check <job>` runs
#     only the tests a change touches, or the full job when in doubt; never a pass of the full
#     job, no GitHub status, never given back; `scope: related` in status and the result
# 42: trains (M34.3): two or three ready branches merged on the default branch as it is, one
#     full check on the train; a failure sends back the branch it points at, else halves
# 43: smart or standard CI (M34.7): `mulebox gate status` (--json: mode, from, workflow_asks,
#     skips); `gate off` (standard) an agent may run and say so, `gate on` only on the user's yes
# 44: CI's question job is `mulebox-gate`, which starts at once beside full slots; smart CI
#     skips at once (no watch-only phase)
# 45: GitHub runners in `jit` or `once` mode (M16.12): their runs wait in GitHub's queue, where
#     the time limit does not count (`github_waiting` in queue --json, a row in the line once
#     the node names a runner); the agent proposes `runner mode` to the user for a run cancelled
#     for its limit, and never sets a runner's mode itself
# 46: calm verdicts (M33.13): `looks` may be quiet_working (with figure) or quiet_usual (with
#     usual_gap_s, usual_runs), a quiet job that is fine; a check-in carries `looks`; leave it be
# 47: retired projects (M33.4): `mulebox project retire` (preview, `--yes`, `--reason`),
#     `unretire`, `projects --retired`; kept files need the user (retire.code_needed); a submit's
#     `brought_back` says a retired project came back and starts cold
# 48: job slices (M16.14): a running job's activity says `boost_reach` (full, partial with
#     `boost_outside`, best-effort); a boost that seems to do nothing is explained, not retried
# 49: Docker mirrors (M16.17): `mulebox mirrors` (list, add, remove, move, set, clear;
#     `--project` for a project's own list, which goes first; --json) says and changes where jobs
#     pull images from; an agent may change it on the user's word and says what it changed; a
#     job's log says which source served each image; mirrors.invalid
# 50: whether the node reaches the internet (M33.16): `status <id>` has an `internet:` line
#     (--json `internet`, a list of sentences) when its node does not reach it all, and
#     `doctor` checks it; a download or pull failing then is the node's, not the code's
# 51: transfer progress through the relay (M27.21): a snapshot, delta or fetch says its bytes,
#     speed and time left on stderr, `{"event": "transfer", ...}` lines with --json, and the end
#     object's `transfers`; a slow one is moving, not stuck
# 52: `mulebox remote upgrade <version> --code -` (from away only, through the relay; `--node`,
#     `--detach`, `--follow <job>`, --json) has the node upgrade itself to a signed release with
#     one 2FA code, which only the user gives; upgrade.at_home, upgrade.no_answer
# 53: a compose service with `build:` runs from away, built in a walled builder of the job's own;
#     `remote.compose_build` now means the node cannot build walled yet (its rule or probe).
# 54: the order of nodes (M27.11): `mulebox nodes`, `nodes for <job>`, `nodes order` (each --json);
#     an agent picks a node for its own job with why (`--prefer`, `--on`, `nodes pick`) and
#     suggests an order (`nodes suggest`), the user answers; `pick` and `placed` in status --json;
#     node.why_needed, node.project_not_allowed, node.pick_refused, node.pick_owner, placement.code_needed, placement.changed;
#     `machine config --priority` is gone
# 55: light jobs (M16.18): `mulebox light` (list, on, off, add, remove; --json): a job the user
#     named, whose last 5 passed runs each averaged under one core, runs beside a node's slots;
#     `light` (light, code, text) in status and queue says why or why not; an agent proposes one
#     and changes it only on the user's word; light.no_node, light.no_slices, light.any_command,
#     light.not_named, light.changed
# 56: mulebox finds the light jobs itself, on every node that can: `mulebox light` (list, on, off,
#     slot, auto); `add`, `remove` and light.any_command are gone; `light` in status and queue
#     only for a light job
# 57: `mulebox dashboard password --ask "<why>"` (and `--asked`): an agent asks the owner to set the
#     dashboard's password on the page, and never sees it; dashboard.password_* codes
# 58: `mulebox 2fa setup [--on-page]` and `mulebox 2fa status` (`--json`): two-factor codes with no
#     relay, turned on by the user; remote.two_factor_* and remote.setup_key_* codes
# 59: a related run counts the change from the branch's last full run sent from this machine, passed
#     or failed with its tests run (`since` with --json), else from the merge base as before; a full
#     check that failed names the related job to run after the fix (`after_fix` with --json)
# 60: a submit's `same_waiting` (notice kind `same_waiting`): branches that wait with the same job; a
#     train only for branches the agent holds, never another agent's; `mulebox join status` counts them
# 61: the icon in the desktop's bar (`mulebox tray`): an agent installs it when its user asks or says yes
SCHEMA = 61
FULL_GATE = "check"
Contract = dict[str, Any]

COMMANDS = {
    "before_the_first_job": "mulebox doctor",
    "full_gate": "mulebox check",
    "smart_or_standard_ci": "mulebox gate status",
    "one_job": "mulebox check <job>",
    "one_off": "mulebox run -- <cmd> <args...>",
    "one_off_in_a_service": "mulebox run --in <service> -- <cmd> <args...>",
    "one_off_bare": "mulebox run --bare -- <cmd> <args...>",
    "bring_files_back": "mulebox run --take <path> -- <cmd> <args...>",
    "leave_running": "mulebox check --detach",
    "fewer_tests_on_purpose": 'mulebox check --fewer-tests "<why>"',
    "rerun_from_a_stage": "mulebox check --from-stage command",  # or install, setup
    "nodes_for_a_job": "mulebox nodes for <job> --json",
    "node_first": 'mulebox check --prefer <node> --why "<reason>"',
    "on_one_node": 'mulebox check --on <node> --why "<reason>"',
    "one_shard_alone": "mulebox check <job> --shard <name>",
    "fetch_kept_files": "mulebox fetch <job-id>",
    "hold_a_node_when_asked": 'mulebox hold <node> --reason "<why>" -- <cmd>',
    "prepare_ahead": "mulebox warm [job]",
    "follow_it": "mulebox events --job <job-id> --json",
    "its_state": "mulebox status <job-id>",
    "its_result": "mulebox wait <job-id>",
    "answer_a_check_in": "mulebox ok <job-id>",
    "past_results": "mulebox history --json",
    "queue": "mulebox queue --json",
    "nodes": "mulebox machine list",
    "after_a_node_fix": "mulebox machine check <node>",
    "what_jobs_used": "mulebox usage",
    "ask_for_space_once_the_user_agrees": "mulebox storage ask --size <size> --reason <why>",
    "let_go_of_a_hold": "mulebox release <job-id>",
    "set_up_a_project_when_asked": "mulebox init",
    "all_projects": "mulebox projects",
    "read_log": "mulebox logs <job-id>",
    "why_it_failed": "mulebox logs <job-id> --summary",
    "cancel": "mulebox cancel <job-id>",
    "report_a_problem": "mulebox feedback guide",
    "away_mode_state": "mulebox away status --json",
    "skill_status": "mulebox skill status",
    "update_the_skill": "mulebox skill update",
}
THROUGH_MULEBOX = ("builds", "type checks", "lint", "tests")
KEEP_LOCAL = ("git", "search", "reading files", "diffs")
EXIT_CODES = (
    (report.EXIT_USAGE, "config or usage error", "fix .mulebox.yml or the command"),
    (report.EXIT_UNREACHABLE, "node unreachable, or the live view lost it (with a mulebox error "
     "line; a project's own command can exit 3 too)",
     "tell the user; if a job id was printed, get its result with mulebox wait later"),
    (report.EXIT_REMOTE, "the node refused the request",
     "read the message and tell the user"),
    (report.EXIT_NOT_STARTED, "the job could not start, so no project code ran",
     "not a failed check: read the reason in the log; mulebox doctor checks most causes"),
    (report.EXIT_TESTS, "the command passed, but did not prove its tests ran: none ran, or fewer "
     "than the last pass", "read the end line; fix the tests, or give --fewer-tests with why"),
    (report.EXIT_INTERRUPTED, "interrupted on the node", "run it again once"),
    (report.EXIT_STOPPED, "stopped: stuck; it did nothing and nobody answered its question",
     "not a failed check: nothing is known about the code, so find what hangs and run it again"),
    (report.EXIT_TIMED_OUT, "the job hit a hard timeout_min on a node older than 0.37",
     "look for a hang; a current machine has no such limit, it sends check-ins"),
    (report.EXIT_CANCELLED, "cancelled", "nothing to do"),
)
GIT = (
    "git stays local; mulebox never commits, pushes or changes the branch",
    "a job runs on a snapshot of the worktree: tracked and untracked files git does not "
    "ignore, so uncommitted changes are included and nothing needs committing first",
    "a stale warning means files changed while the job ran: run it again",
    "a job has no git history: checks that read it, such as commitlint or a diff against main, "
    "stay local",
)
COMPOSE = (
    "mulebox starts the compose files' containers before setup and removes them, with their "
    "networks and volumes, after every job; never run docker compose up or down yourself",
    "use docker compose exec -T <service> ... in setup and jobs; -T is required, and no -f "
    "or -p: the project is already selected",
    "published ports move: read MULEBOX_PORT_<SERVICE>_<PORT> or use it in env:, never a "
    "port number from a compose file; the address is 127.0.0.1",
    "the node's job_env reaches services; a value the service sets itself wins",
    "services get 65536 open files unless they set ulimits.nofile",
)
CACHES = (
    "needs: [cache-pnpm, cache-composer, cache-npm, cache-pip] turns package caches on; a "
    "container sees a cache only if the compose file mounts ${MULEBOX_CACHE_PNPM}, "
    "${MULEBOX_CACHE_COMPOSER}, ${MULEBOX_CACHE_NPM} or ${MULEBOX_CACHE_PIP}",
    "on a Mac node, cache-spm and cache-cocoapods: CocoaPods uses its cache by itself; pass "
    "-packageCachePath \"$MULEBOX_CACHE_SPM\" to xcodebuild (swift build: --cache-path), and "
    "-derivedDataPath \"$MULEBOX_DERIVED_DATA\", the job's own folder",
    "to replace an external cache volume, mount the cache on the same container path in a "
    "CI-only compose file; external volumes stay refused",
    "mount the pnpm store at the same path as on the machine, or pnpm may recreate node_modules "
    "and install again",
    "a service with a cache runs as root or ${UID}:${GID}",
    "every branch of a project on a machine shares its cache; clearing it is a person's job on "
    "the node: ask, and do not ssh in",
)
JOB_STAGES = (
    f"a job goes through stages: {', '.join(STAGES)}; mulebox status shows steps and usual",
    "usual is what past passed runs took, not progress: never turn it into a percentage",
    "image pull progress is summarised, so a quiet log during a pull is normal",
    f"logs expire after {DEFAULT_LOG_DAYS} days by default; the job and its stages remain",
)
EVENTS = (
    "mulebox events prints one JSON line per state change and no log; it exits when the job "
    "ends, with the job's exit code, and survives a dropped connection",
    "every line has v, event, job_id and state; ignore events and keys you do not know",
    "queued has position, waiting_for, running_ahead (the jobs on the machines now), "
    "branch_busy (the job holding this branch, which it waits for even with a free slot) and "
    "estimate_s (how long this job usually runs, from "
    "its past runs; null when unknown; an estimate, not a promise, and not the time in line) and "
    "estimate, when the node can tell (start_s and end_s, seconds from now, absent when not "
    "known; unknown_ahead, the jobs ahead with no usual length; choices; likely_cancelled); "
    "started has machine; finished has outcome, exit_code and duration_s",
    "finished also has stage, where a job that ended badly failed (null when not known), and "
    "stop_reason when its outcome is stopped; tests, keep and files when the job has them",
    "stage comes as a job enters a stage, with stage, number and started_at",
    "check_in comes every timeout_min of a running job, with elapsed_s, stage, output_idle_s, "
    "last_line (the job's last output, redacted), idle_s, job_cpu_pct, cpu_pct, net_kib_s and "
    "progress; a reading it could not measure is null",
    "progress comes as a running job passes each tenth, with pct, source and text: source "
    "counter is the test runner's own count, tests the tests seen against the last pass, "
    "stages the stages against their usual length, both estimates; source count (status and "
    "check-ins only, never an event) has pct null and done, the tests counted so far with "
    "nothing to measure them against: say the count, never a percentage; none when nothing tells; "
    "a GitHub job's status has it too, by its steps (step of steps): stages against their "
    "usual length, or steps, counted against the steps the job lists, both estimates",
    "stuck comes when a running job starts to look stuck, with verdict (slow, waiting, asking "
    "or stuck), text, stage, last_line and limit_s, and since and quiet_s when nothing moved; "
    "moving comes when it works again; status and a check-in's looks may also be quiet_working "
    "or quiet_usual: quiet, with evidence that it is fine, so leave it running",
    "after finished, read mulebox logs <job-id> --summary if the job failed",
)


def _settings(config: ProjectConfig) -> dict[str, dict[str, Any]]:
    """What a job does differently from the top-level defaults, per job that has any."""
    out: dict[str, dict[str, Any]] = {}
    for name in config.job_options:
        job, _ = for_job(config, name)
        out[name] = {"setup": job.setup, "install": job.install,
                     "compose": bool(job.compose),
                     "ports": [port_variable(port) for port in job.host_ports],
                     "tests": job.tests, "size": job.size, "keep": list(job.keep),
                     "shards": [name for name, _ in config.job_options[name].shards],
                     "narrows": config.job_options[name].narrows}
    return out


def _project(config: ProjectConfig) -> dict[str, Any]:
    return {"name": config.project, "jobs": dict(config.jobs), "full_gate": FULL_GATE,
            "job_settings": _settings(config),
            "setup": config.setup, "install": config.install,
            "toolchain": dict(config.toolchain),
            "needs": systems.with_system(config.all_needs, config.system), "compose": list(config.compose),
            "timeout_min": config.timeout_min,
            "os": config.system, "isolation": config.isolation,
            "fresh": list(config.fresh), "github_status": config.github_status}


def build(config: ProjectConfig | None, version: str) -> Contract:
    """The contract; `project` is None outside a project set up for mulebox."""
    exclude = config.exclude if config else ()
    return {
        "schema": SCHEMA, "mulebox_version": version,
        "project": _project(config) if config else None,
        "commands": dict(COMMANDS),
        "through_mulebox": list(THROUGH_MULEBOX), "keep_local": list(KEEP_LOCAL),
        "events": list(EVENTS), "ways_to_wait": list(WAYS_TO_WAIT),
        "git": list(GIT), "never_uploaded": [*BUILTIN_EXCLUDES, *exclude],
        "compose": list(COMPOSE) if config and config.compose else [],
        "caches": list(CACHES), "stages": list(JOB_STAGES), "time_limits": list(TIME_LIMITS),
        "tests": list(TESTS),
        "exit_codes": [{"code": code, "meaning": meaning, "action": action}
                       for code, meaning, action in EXIT_CODES],
        "errors": [{"code": c.name, "exit": c.exit, "meaning": c.meaning, "fix": c.fix}
                   for c in error_codes.CODES.values()],
        "rules": list(RULES),
    }


def _bullets(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items]


def _setting_text(project: dict[str, Any], name: str) -> str:
    settings = project["job_settings"].get(name)
    if settings is None:
        return ""
    setup = settings["setup"] or "none"
    containers = "" if settings["compose"] or not project["compose"] else ", no containers"
    ports = "".join(f", port ${variable}" for variable in settings["ports"])
    tests = "" if settings["tests"] == "auto" else f", tests: {settings['tests']}"
    asked = settings["size"] or {}
    size = (f", {asked['cores']:g} cores" if "cores" in asked else "") + (
        f", {asked['memory'] / 1e9:g} GB" if "memory" in asked else "")
    keep = f", keeps {', '.join(settings['keep'])}" if settings["keep"] else ""
    split = f", shards {', '.join(settings['shards'])}" if settings.get("shards") else ""
    narrows = (f", only the tests a change touches, never a pass of {settings['narrows']}"
               if settings.get("narrows") else "")
    return f" (setup: {setup}{containers}{ports}{tests}{size}{keep}{split}{narrows})"


def _project_text(project: dict[str, Any] | None) -> list[str]:
    if project is None:
        return ["No .mulebox.yml here: this project is not set up for mulebox yet.",
                "Setup steps: section 2 of https://github.com/typerhack/mulebox/blob/main/docs/agents.md."]
    lines = [f"Project: {project['name']} (check-in every {project['timeout_min']} min)"]
    if project["install"]:
        lines.append(f"Install, only when what it depends on changed: {project['install']}")
    if project["setup"]:
        lines.append(f"Setup before a job, skipped while nothing it depends on changed: "
                     f"{project['setup']}")
    lines += ["", "Jobs:"]
    for name, command in project["jobs"].items():
        run = "mulebox check" if name == FULL_GATE else f"mulebox check {name}"
        lines.append(f"- {run}: {command}{_setting_text(project, name)}")
    if project["needs"]:
        lines += ["", f"Needs a node with: {', '.join(project['needs'])}"]
    if project["compose"]:
        lines += ["", f"Compose files: {', '.join(project['compose'])}"]
    if project["isolation"]:
        lines.append(f"Isolation: {project['isolation']}")
    if project.get("fresh"):
        lines.append(f"Every job starts without (fresh:): {', '.join(project['fresh'])}")
    if project["github_status"]:
        lines.append("github_status: a check on a pushed commit posts its result to GitHub")
    return lines


def render(contract: Contract) -> str:
    """The contract as plain text; `--json` gives the same facts with stable keys."""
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
