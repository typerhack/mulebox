"""`mulebox contract`: how to work in this project through mulebox, for an agent to read.

Generated, not written: the facts come from `.mulebox.yml` and from the tables the code
itself uses, so there is no second copy to drift. It reads no network, so it still
answers when the node is down, which is when an agent most needs its rules.
`schema` rises when a key is removed or changes meaning, and when agents have to know something
new: an installed skill finds out that way that it is behind (SKILL.md says which schema it was
written for), and a session that it read older rules (session_rules.py). Each rise gets its line in
contract_news.py; tests/test_skill.py ties the three. Adding keys alone is safe. This module holds
all the facts, as `--json` gives them; contract_text.py is the text, short unless `--full`.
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

SCHEMA = 67  # what each number changed: contract_news.py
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
    "more_by_topic": "mulebox guide",
    "what_is_new_in_the_rules": "mulebox contract --new",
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
                     "download": job.download,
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
            "download": config.download,
            "data": [one.name for one in config.data],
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
        "errors": [{"code": c.name, "exit": c.exit, "meaning": c.meaning, "fix": c.fix,
                    "who": error_codes.who(c.fix)}
                   for c in error_codes.CODES.values()],
        "rules": list(RULES),
    }
