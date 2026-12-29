"""What is new in mulebox's rules for agents, per contract schema.

NEWS is what `mulebox contract --new` prints to a session that read an older schema
(session_rules.py): one short sentence each, the new command or the changed rule, for an agent to
act on. Raising contract.SCHEMA needs a line here (tests/client/test_session_rules.py). What the schemas before
62 changed is kept below as comments, as no session remembers having read one.
"""

from __future__ import annotations

NEWS: dict[int, str] = {
    62: "run `mulebox check` attached, once, in the background, and look at nothing until it ends: "
        "its last lines say what failed and what to do next. Details are in `mulebox guide "
        "<topic>`, error codes in `mulebox guide <code>`; the skill need not be loaded.",
    63: "a job downloads while it waits in line, and takes a slot when it is ready. Images come by "
        "themselves; a project whose job downloads anything else names that command as `download:` in "
        "`.mulebox.yml`, so it starts sooner: `mulebox guide downloads`.",
    64: "data a scan or a test downloads again and again (a list of vulnerabilities, a model) is kept fresh "
        "by the node: name it under `data:` in `.mulebox.yml` and read it with `mulebox data path <name>`, "
        "in a job or a GitHub run: `mulebox guide data`.",
    66: "`mulebox off` and `mulebox on` turn mulebox off and on for a whole machine: only when your user asks "
        "for that very thing, never to fix or free something. On `dev.off`, ask your user, or run the project's "
        "checks directly; on `node.off`, only your user can turn that node on",
    67: "a job from away that your user must allow first says so in its first lines, with a question and a "
        "command: read them at once, give your user both as they are, never ask for the code, and let the "
        "command wait: it starts the job once they allow it. `mulebox remote ask` asks before a job is sent.",
    65: "away from home (a command says \"going through the relay\"), run `mulebox doctor` before the first "
        "job: it says what is refused from there and what to ask your user. When an error's fix is your "
        "user's, give them its words; with `--json`, `who` and `ask` in `error` say it in fields: "
        "`mulebox guide away`.",
}
OLDEST = min(NEWS)


def since(schema: int) -> list[str]:
    """The lines newer than `schema`, oldest first."""
    lines = [f"- {number}: {text}" for number, text in sorted(NEWS.items()) if number > schema]
    if schema < OLDEST - 1:
        lines.insert(0, f"- schemas {schema + 1} to {OLDEST - 1}: read `mulebox contract`")
    return lines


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
