---
name: mulebox
description: Run a project's builds, type checks, lint and tests on a node through mulebox instead of on this dev machine. Use when working in a repository that has a .mulebox.yml, when about to run a build or test command there, when a project's rules mention mulebox, or when asked to set a project up for mulebox.
---

# mulebox

mulebox runs heavy commands on a node (Linux or Mac) through one shared queue. You keep
editing, searching and using git here; builds and tests go through `mulebox`.

## Start here

Run this first, in the project:

    mulebox contract

It prints this project's jobs and commands, what stays local, how git fits in, what is never
uploaded, the exit codes and the rules. It is generated from the project's `.mulebox.yml` and
needs no network. Follow it. It is the source of truth for the project's jobs, commands, exit
codes, error codes and rules; this skill adds how to work with them.

Use `mulebox contract --json` if you want to read it with a tool.

If a project has no `.mulebox.yml` and the user asked you to set it up, `mulebox init` writes a
first version from its files. Read what it prints, and correct that new file. A `.mulebox.yml`
that is already there you change only with the user (below), with one exception: if `mulebox
contract` itself fails with `[config.invalid]`, the file has a mistake, and the message names
the key and what is allowed. Fix that key alone, run the contract again, and tell the user what
you changed.

Remote access (working away from home through a relay) starts with pairing a dev machine. You
may run `mulebox remote list`, `mulebox remote status` (both `--json`) and `mulebox remote revoke
<name>` alone: revoking lowers exposure. Pairing (`mulebox remote pair`, at home, at a terminal,
with the user's authenticator app) and any 2FA code need the user: never ask for a code unless
they want that action, and a code they give you (`--code`) is for that one action. For remote
access (`remote.code_needed`, away mode) the user may give you the code to pass; a code to boost
or to change the order rules they type themselves at their terminal (Steering jobs, below). An error
`remote.code_needed`, `remote.revoked` or `remote.trust_expired` is for the user: tell them.
Away from home, a paired dev machine reaches the node through the relay by itself for the job
commands: run, follow, cancel, fetch (its own jobs' files only) and the queue read (stderr says
"going through the relay"); steering the line, `hold` and the owner's commands work at home only
(`remote.not_allowed`). `remote.session`, `remote.session_ended`, `relay.refused` and
`relay.unreachable` mean: run it again, a transfer goes on where it stopped; `remote.entry_down`
is for the user. A slow upload or fetch through the relay says its bytes, speed and time left on
stderr (`{"event": "transfer", ...}` lines with `--json`): it is moving, so wait, and tell the
user the time left when it is long. Away mode opens it, switched at home from this dev machine: `mulebox away status
--json` and `mulebox away off` you may run alone (off lowers exposure); `mulebox away on [--for
12h]` needs the user's code, so ask only when they want it on, and their code is for that one
action. On the node, `mulebox remote-gateway away off` also lowers exposure; never raise its
`limits`. `remote.relay_switch`, `remote.vps_unknown` and `remote.away_off` are for the user.
To set remote access up, run `mulebox remote setup --json` at home and follow what it leaves:
`remote.no_relay` asks the user whether a relay is set up and its name (`--relay`);
`remote.setup_programs` is yours (`mulebox setup <node>`); `remote.setup_owner_step` shows the
user its `owner_line`, which they run at the node's terminal; `remote.code_needed` asks them one
code for `--code`. Run it again after each, until `ready`.
A project not on this dev machine's list from away is refused with `remote.code_needed` before
any upload: ask the user once for a code, then the same command with `--code <code>` adds the
project, and it never asks again. At home the user picks the list (`mulebox remote projects`;
`--json` shows it, and you may propose a `--set` for them to confirm with their code). `remote.limit` means wait for a job or stream of
this dev machine to end. A job sent from away runs in a container with no home network: it
reaches only public addresses, through a proxy mulebox sets (`HTTPS_PROXY`), so git over ssh and
anything on the LAN fail there; the job's log names what was refused. `remote.apple_refused` and
`remote.registry_private`: run that job at home. A compose service that builds its image is built
walled from away, in a builder on the job's network; `remote.compose_build` means the node cannot
yet (tell the user: `mulebox setup <node>` prints the one sudo line it needs), or run it at home.
`remote.compose_refused`: the user allows a project's compose jobs from away at home (`mulebox
remote projects --compose-on <project>`, one code), or you run it at home.
From away the node can upgrade itself to a signed release: `mulebox remote upgrade <version>
--code -` (the code on stdin; `--node <name>` when there are several nodes, `--detach`, then
`--follow <job>`, `--json`). It needs the user's code, so only on their word naming that version;
never pick a version yourself. It waits for running jobs, and the node's services restart, so
the command says the node is silent a while: that is no failure. `upgrade.no_answer` means the
outcome is not known yet: `--follow <job>` later, never ask again. `upgrade.not_signed`: wait for
the user to sign the release, never in a loop. `upgrade.check_failed`: never retry, tell the user
(it may be an attack). `upgrade.not_newer`, `upgrade.unsupported` and `upgrade.at_home` (at home
the user upgrades with `mulebox setup`) are for the user.

The relay for remote access runs on the user's VPS; docs/relay.md is the procedure, in order, and
install.md's "Remote access, in order" the whole path. You may run `mulebox relay plan` and
`mulebox relay status` on the VPS over ssh, `mulebox relay check <name> --vps <ssh name>` from
here (all read-only, `--json`); to stop the relay, `mulebox away off` from here (no sudo; it says so when the
relay stays on for the user's nodes in other places). `relay
install` (with the plan's `--expect <digest>`), `uninstall`, `on`, `off`, `home` and
`cloudflare-ips` need sudo on the VPS, and DNS records and Cloudflare's settings are the user's:
show the plan, ask, and let them run it or say yes. After install, run the check and report it.

Before a project's first job, or after changing its toolchain, `needs` or compose files, run
`mulebox doctor`.
It uploads nothing, and finds what a job would fail on.

This skill was written for contract schema 61. Keep it current, in every session, before
anything else: if `mulebox contract` says on stderr that the mulebox skill is out of date, or
its first line gives a schema higher than that, run `mulebox skill update`, then read the
SKILL.md it names again, as this session loaded the old text. Tell the user it was updated.

## What to do with it

- **The project has jobs:** run them with the commands the contract lists, instead of the
  project's own build and test commands. Read the job's output as if it ran here; the exit
  code is the job's, or one of the codes the contract explains. One of those means the job
  never started: that is not a failed check, so do not go looking for a bug in the code.
- **It says the project is not set up:** do not set it up unless the user asked. If they
  did, follow section 2 of mulebox's `docs/agents.md`
  (https://github.com/typerhack/mulebox/blob/main/docs/agents.md).
- **`mulebox` is not found, or it cannot reach the node** (exit 3 with a `mulebox: error [...]`
  line, or an `error` object with `--json`; a project's own command can exit 3 too, which is a
  failed check): stop and tell the user. Never fall back to running heavy commands on this
  machine. That rule matters most: it is what keeps the dev machine free. The one exception:
  away from home, the relay's `remote.session`, `remote.session_ended`, `relay.refused` and
  `relay.unreachable` (also exit 3) mean run the same command again once or twice (a transfer
  goes on where it stopped); if it still fails, stop and tell the user.

- **Docker images from a mirror:** `mulebox mirrors` shows where the node's jobs pull images
  from, in order (Docker Hub, `docker.io`, and mirrors). When a job's log shows an image pull
  from Docker Hub failing or crawling, propose a mirror for this project:
  `mulebox mirrors add <mirror> --project` (its list goes first; without `--project`, every
  node's). Change it when the user asks, or once they agreed, and tell the user what you
  changed. Mirrors are kept on the node, never in `.mulebox.yml`. A job's log says which source
  served each image.

- **Light jobs:** nothing to do. A job whose latest passed runs all averaged under one core
  runs beside the node's slots by itself and holds none; `status` says so. `mulebox light` lists what
  each job's runs say. Only when the user wants an exception: `mulebox light slot <job>` (always a
  slot; `--workflow <name>` for a GitHub job; `auto` undoes it) or `mulebox light off <node>`.

- **A job that narrows another** (the contract says `only the tests a change touches`): while
  you code, run it (`mulebox check related`) instead of the full job after each change. It picks
  the tests your changed files reach, or runs the full job when that is safer and says why. Its
  pass is never a pass of the full job: before you say the work passed, run the full job
  (`mulebox check`), and report a related run only as "the related tests passed". One whose end line says no test
  reaches the changed files tested nothing: say so, never "passed". If it always
  runs the full job because the project's pull requests target a branch other than the default,
  set `base: <that branch>` on the related job. Prefer it to naming test files yourself with
  `mulebox run`: you may miss one your change reaches; name files only to look closer at a failing one.
- **After a failed full check:** fix it, run the job that narrows it, and go on until that passes; then
  the full check once. Never the full check after each fix. The related run counts your change from
  the branch's last full check sent from this machine, passed or failed, so a lockfile or migration changed earlier no
  longer makes it run everything. After a failed one it runs what your fix reaches, not every
  test that failed.

## Tests must show they ran

A pass counts only if its log shows its tests ran. mulebox reads the summary line of pytest,
vitest, jest, Pest, PHPUnit, cargo, mocha, Playwright, XCTest, Swift Testing and `go test -v`.
A pass where a runner ran no test, or ran fewer tests than the last pass on the branch (else
the default branch), fails with an exit code of its own (the contract lists it). The end line says how many ran and what it was compared
with.

- That failure is real: a wrong path, a filter that matches nothing, or tests lost by
  mistake. Find why and fix it. Do not work around it.
- If tests were removed on purpose, and only then: `mulebox check --fewer-tests "<why>"`. The
  reason is kept with the job and shown to the user, so write it for them.
- A job that runs no tests (a build, lint) needs nothing: no summary, no check. If it is meant to
  run none but prints a summary, `tests: false` on that job in `.mulebox.yml` turns it off; ask
  the user before setting it. `tests: required` also fails a pass with no summary at all.

## Several ready branches: one full gate for a train

A full check is the node's heaviest work. When two or three branches are ready at once (each one
done, its related runs passed), gate them together instead of one by one, on the code as it
will land:

- Choose: ask the user which branches go (unless whoever gave you the task named them), and follow the project's own git rules for merging and
  pushing; this changes none of them. Two or three to start with: one bad branch costs the
  whole gate.
- Build: start the train from the default branch as it is now, in a git worktree of its own
  when others may use the main checkout: `git fetch`, then `git worktree add -b train/<name>
  ../<repo>-train origin/<default>` (or `git switch -c train/<name> origin/<default>`), naming
  it after its branches (`train/login-fix-cache`), then `git merge --no-ff <branch>` for each. A merge conflict
  is a finding: stop and tell the user which branches meet where.
- Check: run one full `mulebox check` on the train, committed and clean (a related run never counts).
- Passed: report it as the train's pass, naming its branches; land them the way the project
  and the user decide. A train pushed as it was checked lets CI on the node trust that pass; so
  does one squashed into a commit holding the same files. Rebased or edited, it needs its own
  pass. Remove the train's branch and worktree once it has landed.
- Failed: read the failure summary. When it points at one branch's files, that branch goes
  back to work: rebuild the train without it and check again. When it does not (two branches
  that pass alone can fail together), split the train in half and check each half, until the
  branch or the pair is found. Never land a branch whose train did not pass.

A submit may say `waiting with the same job: <branches>`. Only when you hold those branches yourself and
they are ready is that a train; other agents' branches are never yours to merge or touch. Nothing
is joined by itself: your job runs as sent.

## Smart or standard CI

`mulebox gate status` says whether the project's GitHub CI is smart or standard, and why. Smart:
CI's first job asks the node whether exactly its files already passed the full job (`mulebox
passed`), so the heavy jobs equal to that pass can be skipped; a related run is never that pass,
the full check (or a train's) is. Standard: every CI job runs. You may switch to standard on your
own (`mulebox gate off`, more is checked, never less) and tell the user. Switching to smart
(`mulebox gate on`), or adding the question step to a workflow, only on the user's yes; never
edit a workflow unasked. The question job's id is `mulebox-gate` (it then starts at once, beside
full slots); docs/agents.md, CI asks the node, has the jobs to propose.

## Other commands

- `mulebox run -- <cmd>` runs one command, such as a single test file. `--in <service>` runs it
  in a compose service, `--bare` without the project's setup and containers, and `--take <path>`
  copies a file it made back here once the command passed, over the local one (such as a
  lockfile it updated).
- `mulebox queue --json` lists every running and waiting job with its place and why it waits;
  `mulebox status <job-id> --json` is one job; `mulebox history --json` the finished ones, this
  project's unless `--all`, with `--result failed`, `--job <name>` or `--search <branch>`.
- `--json` on `check`, `run`, `wait`, `cancel`, `ok`, `fetch`, `hold` and `logs` sends their
  output, the log too, to stderr, and ends with one JSON object on stdout: `exit`, `notices`
  (each with `kind`, `text` and the coordinator's `data`, such as a result from while you were
  away) and the job's result
  (`outcome`, `exit_code`, `tests`, `files`, `summary`). An error is the error object alone.
- With several nodes, a job goes by the user's order of nodes, and that is right for almost every
  job: pick a node only for a reason you can name. See "Which node a job runs on" below. A node in
  dev mode takes only jobs sent with `--on <node>`: use that when the user asks for it.
- A project runs on the system it was set up for (`os:` in `.mulebox.yml`, `any` for none), so a
  Linux project's job never goes to a Mac node. Change it only with the user.
- A GitHub run on a mulebox runner waits for its slot after GitHub's clock started: its `status`
  and `queue` row has `github_clock` (`timeout_min`, the run's own limit, or null), said as
  `github: GitHub's time limit counts this wait`. When a run was cancelled for its time limit, or
  `doctor` or `init` warns of a workflow job's `timeout-minutes`, propose the fixes to the user:
  the runner in `jit` mode (they are the repository's admin) or `once` (they are not), so the run
  waits in GitHub's queue, where its limit does not count (`mulebox runner mode <runner>
  jit|once` on the node; the node's setting, so theirs to make: never set it yourself); or
  limits on the long steps (a step's `timeout-minutes` starts when it runs) and the job's left at
  GitHub's 360-minute default, or the job's raised to cover the wait. Never change the workflow
  unless they ask. Guide: https://typerhack.github.io/mulebox/github-runners.html
- Runs of a runner in `jit` or `once` mode wait in GitHub's queue: `mulebox queue` lists them under
  `Waiting in GitHub's queue` (`github_waiting` in `--json`: repo, workflow, name, branch,
  `created_at`), and each also has its row in the line, steered like any GitHub run (the user's).
  Such a run never says `github: GitHub's time limit counts this wait`, as the limit does not
  count. GitHub cancels a run queued for 24 hours: from 20 hours the row says when; tell the user.

## The icon in the desktop's bar

`mulebox tray install` puts the queue's state in the bar of the machine it runs on: a Mac's menu bar, or a
Linux desktop's tray. It needs no password and no sudo, so run it yourself when your user asks for the
icon, and offer it once, in a sentence, when you set mulebox up on their dev machine. Then run `mulebox
tray status` and tell them what it says: on a GNOME with no tray it names the extension only they
can turn on. `mulebox tray hide` or "Hide the icon" in its menu takes it away, `show` brings it back,
`uninstall` removes it; on Linux `mulebox tray notify on` adds notifications of failed jobs, only if they
want them. A Linux node with a desktop gets the icon from `mulebox setup` by itself: tell your user so,
with how to take it away, as setup prints it.

## Long jobs

Do not sit blocked on a job that takes minutes, or may wait minutes in line on a shared node.
If your tool moves a long command to the background or stops it after a time limit, an attached
`check` loses its exit code that way: start it detached, and go on working:

    mulebox check --detach

It prints the job id once the job is queued; the job then runs without this session. A project
with `github_status: true` posts no GitHub status for a detached job, nor with `--from-stage`:
when the commit's status matters (a required check), run the attached `mulebox check` as a
background command instead. Follow
it without its log:

    mulebox events --job <job-id> --json

That prints one JSON line per state change and exits when the job ends, with the job's exit
code. In Claude Code, the Monitor tool can follow this command, so each line reaches you as
it happens and you can do other work meanwhile. `mulebox status <job-id>` is a one-time look.

When it has ended, `mulebox logs <job-id> --summary` says why it failed, and `mulebox wait
<job-id>` gives what an attached `mulebox check` would have: the log and the exit code. Old
logs expire on the node; `mulebox logs` says so when one has, and `mulebox status
<job-id>` still has the result.
Cancel a detached job you no longer want. Three ways to wait: follow it (`mulebox events --job
<job-id> --json`), be pinged (`mulebox wait <job-id>` as a background command), or check later
(`mulebox status <job-id>`). A job finishes either way.

A job goes through stages, and `mulebox status <job-id>` shows `steps` and `usual`: what each
stage took and what passed runs usually take. `usual` is a length from the past, not progress,
so never turn it into a percentage yourself. While a job runs, its `activity.progress` (in
`status`, the check-ins and `progress` events) gives one where something tells: `pct`, and
`source`, which says how exact it is: `counter` is the test runner's own count, `tests` and
`stages` are estimates against past runs; `whole`, when there, is the whole job's share, an
estimate. A GitHub job holding a slot (in `mulebox queue`) has one too in its `status`, by its
steps, always an estimate (`source` `stages`, or `steps` with too few past runs). Give your user
its `text` as it is, never a percentage of your own. `source` `count` has `pct` null: the tests
counted so far with nothing to measure them against (a `mulebox run` command is new each time);
say the count, not a percentage. No `progress`
means nothing tells (no runner's count, no last pass, fewer than 3 passed runs); that is no problem. Image pull progress is summarised, so a quiet log during a
pull is normal. Logs expire after 30 days by default; the job and its stages remain.

A queued job that says "waiting for room" is held back by its `size:` in `.mulebox.yml` (the
cores and memory it asked for): it starts once the jobs ahead on the node leave enough. Do not
add or change `size:` unless the user asks; when they do, take it from `mulebox usage`.

## Time limits

No job has a hard time limit while someone watches it. You decide what is stuck.

- Every `timeout_min` of a running job, a `check_in` event in `mulebox events`, and a warning in
  an attached `check` or `wait`, give the elapsed time, the stage, the seconds since its last
  output and that line, the job's CPU, and the machine's CPU and network. `mulebox status <job-id>` shows the same at any
  time. Look at them and decide: let it run, or stop it with `mulebox cancel <job-id>`. A job can
  be busy and silent for minutes, so a quiet log alone proves nothing.
- A running job that has done nothing for 2 minutes (`stuck_after_min`) looks stuck: a `stuck`
  event, a warning in `check` and `wait`, a line in `mulebox status`, each with its evidence.
  `slow` and `waiting` go on by themselves. `asking` (it wants input it will never get) and
  `stuck` do not: read `mulebox logs <job-id>`, then cancel it or keep waiting. Never send the
  same job again while it runs. `moving` says it works again.
- A quiet job that is fine says so, with its evidence, in `mulebox status`, a check-in and
  `--json` (`looks`): `quiet_working` ("Quiet, still working": its own CPU, reads and writes or
  services moved just now) or `quiet_usual` ("Quiet, as usual": its passed runs were as quiet in
  that stage). Leave such a job running; never cancel it for its quiet.
- A job that is working always finishes, whether you are there or not. If you went away, your
  next `mulebox` command in the project prints the result: do not retest.
- Every `timeout_min` a running job asks if all is well. Look at the activity, then answer:
  `mulebox ok <job-id>`, or `mulebox cancel <job-id>`.
- Only a stuck job stops: its question unanswered for one more `timeout_min`, and no activity
  for that long, or 15 minutes if that is shorter. It then shows `stopped: stuck`, with an exit code of its own, which is not a failed
  check: it says nothing about the code.
- `mulebox check` does not repeat itself. On the same files and settings it gives the result of
  the last 24 hours, or joins the same job if it is running. `--again` forces a run. A change
  on the node (a setting, a tool installed) is not one of the files: after one, or to see whether
  a failure is still there, use `--again`, as a result given back says nothing about the node now.
- A compose job that failed in `install`, `setup` or its command keeps its containers on the node
  for a while; its failure summary says how long and gives the command. After a fix,
  `mulebox check --from-stage <stage>` reruns it from there with no new images or services,
  which saves minutes on a database loaded in `setup`. A change to the compose files, a
  Dockerfile, a lockfile, `setup` or `install` runs it from the start, and it says so. Code a
  service copies into its image at build time is the old code in a rerun. A rerun is a quick
  check: finish with a plain `mulebox check` before telling the user a change passes.
- Files a job makes, such as a coverage report or Playwright's report and screenshots, come back
  when named in `keep:` in `.mulebox.yml` or with `--keep <path>`, on every outcome:

      jobs:
        e2e:
          run: npx playwright test
          keep: [playwright-report/, test-results/**/*.png]

  The job's end names the command, `mulebox fetch <job-id>`, which puts them in `.mulebox/files/<job-id>/`
  (git-ignored) and lists what arrived. Only files the job wrote or changed are kept: one left in
  the node's folder by an earlier run is named as left out. They are kept 7 days, up to 200 MB a
  job; past that the smallest go first and the rest are named. Read a failed browser test's screenshots there, not in the log.
- To split a slow suite, give a job `shards:`, a name and a command each, in place of `run:`
  (names: lowercase letters, digits and `-`; 2 to 16 shards):

      jobs:
        check:
          shards:
            unit: pytest tests/unit
            integration: pytest tests/integration
          keep: [report/]

  `mulebox check` runs them side by side on free slots, as jobs named `<job>:<shard>`, and gives
  one result: the first failing shard's own exit code, a line per shard and each failed shard's
  summary. Every shard runs to its end, and a sharded check always runs (it is never answered
  from an earlier result). Each shard's notices (its place in line, a check-in, a stuck warning)
  come as they happen, named after it; its log comes in one block when it ends. `--detach`
  prints a group id (`grp-...`), which `wait`, `status`, `logs` (also `--follow`, `--summary`),
  `cancel` and `fetch` take like a job id; `check --json` or `mulebox wait <group> --json` ends
  with one object: `exit`, `group`, `outcome`, `tests_ran` and `shards`, each with its `name`,
  `job_id`, `outcome`, `exit_code`, `tests` and, when it failed, `summary`. `keep:` applies to every shard, so a shard that makes none of it says it kept nothing:
  that is fine. `fetch` puts each shard's files in `.mulebox/files/<group>/<shard>/`. To work on
  one failing shard: `mulebox check <job> --shard <name>`, which also takes `--from-stage`.
- `mulebox hold <node> --reason "<why>" -- <cmd>` holds a node for a person, so no job starts there, until the
  command ends; with no command, until Ctrl-C or `mulebox release <job-id>`, at most `--for`
  (2 hours by default). Use it only when your user asks for it; `mulebox check` and `mulebox run`
  need no hold.
- A project with `isolation: container` runs its jobs in a confined container: no ssh keys, no
  node config, a read-only root. With `github_status: true`, a `check` on a pushed commit posts
  its result to that commit on GitHub, which others see. Change either only with the user.

## The owner's controls

The queue and the nodes belong to the user. `mulebox machine drain|resume|config` and `mulebox
project pause|resume` are theirs: use them only when asked. A waiting reason or a fix that says
"for the owner:" names one (a paused job, a drained node, a node in dev mode, `mulebox storage
clean`): tell the user what it says, do not run it. When your user does ask you to pause a job, a
project or a node, or to hold one, add `--reason "<what for, how long>"`: it is required for an
agent, and the owner and every other agent see it beside your name and session, which mulebox
finds by itself. A waiting reason names who paused what and why: pass that on.

Steering jobs:
- Your own jobs (sent from this dev machine): you may `cancel`, `pause`, `resume`, `down`,
  `last` and end their boost (`normal`) yourself. Another's job, a GitHub run included, is the
  user's: the node refuses it with `job.not_yours`; tell the user which job and what you would
  change.
- `boost`, `first` and `up` put your job ahead of others. First ask the user, naming the job and
  what it would change (such as "boost job-12 of example-app: it goes first and gets the node to
  itself; job-9 waits"), and run it only when they confirm that question (yes, agree, go ahead or
  the like). Silence, a yes to something else earlier or your own judgment is no confirmation.
- Two such jobs of one project in a row go as asked; the third is refused with
  `boost.code_needed` until a job of the project runs to its end with none. The 2FA code is
  the user's to type, never yours: do not ask for it in the chat. Tell the user which job and
  what it would change, and ask them to run the command themselves at their terminal
  (`mulebox boost <job>`), where mulebox asks for the code without showing it; a code works
  once. Or offer them the higher level for the project that the fix names.
- The line's order mode is the user's: `arrival` (first come, first served), `quick` (a job
  whose runs all took little goes ahead in the quick lane and may start in a node's quick place
  beside the others) or `custom` (their own rules: levels, aging, the quick switches). Under
  `quick` or `custom`, each waiting job's `place:` line (`place_reason`, with `order`, in
  `--json`) says why it stands where it does; pass it on when the user asks why a job waits.
  Under plain `arrival` only a job moved by hand has one: the rest are first come, first
  served.
- The order rules and project levels (`mulebox queue rules`, `mulebox project priority`) are
  the user's: you may read them. Propose a change; the user makes it on the dashboard or runs
  the command at their terminal, which asks their code (`order.code_needed`).
- A node boosts one running job at a time, or as many as its owner set (`boosts`): when a boost
  takes another job's, tell the user which lost it (the command says it; `--json` has `boost_taken_from`).
- A boosted job that seems slow is read, not boosted again: `status` says "Boosted, using what
  it asks" when its tasks hardly wait for a core (it is not short of CPU), and `boost_reach` in
  `--json` says how far the boost reaches: `full` (the whole job, in a slice of its own),
  `partial` (`boost_outside` containers out of its reach) or `best-effort` (a node without job
  slices, or a Mac). Pass `partial` and `best-effort` on to the user when they ask why a boost
  did little; turning slices on is theirs (docs/install.md, Job slices).
- A waiting job says when it should start and end (`estimate:` in `status` and `queue`;
  `estimate` in `--json`, seconds from now): about, never a promise, and "not known" when a job
  ahead has no usual length yet. When the start is 15 minutes or more away, or not known, and
  neither the user nor whoever gave you the task already said to wait, tell the user and give them its `choices` (`faster:` lines), with the start each would give as the
  latest `status` says (the line moves: a start read a minute ago may be stale): boosted, it
  would start sooner (ask first, as above); another node free now (`--prefer <node> --why "..."`, only if they
  agree); for a GitHub run, GitHub's own runners by the workflow's `runs-on`. Never pick one yourself. `likely_cancelled` on a GitHub
  run means GitHub's time limit ends before the run would: say so and propose the fix above.
- These rules bind you because you follow this skill. The dashboard is the user's and has no
  sign-in: never steer jobs or change the order rules through it, by browser or by its API.
  Every steering is kept with where it came from (`steered` in `mulebox status`).

## Which node a job runs on

With one node there is nothing to choose. With several, `mulebox nodes order` shows the user's
order for each system: a job goes to the first node that can run it, and on to the next when that
one cannot start it within the wait written between them. A node in another place gets the
project's source code through the relay, and runs only projects the user allowed there.

- `mulebox nodes for <job>` (or a waiting job's id; `--json`) measures every node against the job:
  can it run there, about when, is the branch's folder there, which one the order gives it. Read
  it before you pick (for a `mulebox run` command, any job of the project). `mulebox machine list`
  shows what each node offers, such as Docker. The `nodes` commands answer at home only.
- For your own job you may pick one: `mulebox check --prefer <node> --why "<reason>"` tries it
  first and falls back to the order, `--on <node>` waits for it alone, for when another node would
  give the wrong answer; both work with `mulebox run` too. `mulebox nodes pick <job>
  <node> --why "..."` moves one that still waits, `--order` puts it back. The reason is required
  (`node.why_needed`) and the user reads it on the job: name what the job needs or gains ("needs
  Safari 18", "home starts it in 20 minutes, office-1 now"), and tell the user you picked. A short
  wait is no reason: the order's node often has the branch's folder ready, which saves more.
- The user may have you ask first: the job then goes by the order until they answer (`node:` in
  `status`). Go on, do not wait for the answer. `node.pick_refused` means they let no agent pick,
  or not that node: use the order, and do not try another way round it.
- When you see the order itself cost time again and again, suggest a change with what you saw:
  `mulebox nodes suggest linux home-1 1m office-1 --why "..."`. It waits for the user, who answers
  on the dashboard; `mulebox nodes order` says what became of it. Suggest once: a declined one is
  refused for a week.
- The order, what agents may pick and every answer are the user's: never run `mulebox nodes
  approve`, `decline` or `agents <level>`, or set the order yourself. What sends more source away
  from home takes their 2FA code (`placement.code_needed`), which they type at their terminal or
  on the dashboard: do not ask for it in the chat.
- `status` says why a job ran where it did (`ran on office-1: ...`): pass it on when asked.

## Package caches and services

`needs: [cache-pnpm, cache-composer, cache-npm, cache-pip]` turns the caches on. Commands on the
machine use them by themselves. A container sees a cache only if the compose file mounts
`${MULEBOX_CACHE_PNPM}`, `${MULEBOX_CACHE_COMPOSER}`, `${MULEBOX_CACHE_NPM}` or
`${MULEBOX_CACHE_PIP}`.

- To replace an external cache volume, mount the cache on the same container path in a CI-only
  compose file. The refusal of external volumes stands.
- Mount the pnpm store at the same path as on the machine, or pnpm may recreate `node_modules`
  and install again.
- A service with a cache runs as root or `${UID}:${GID}`.
- Every branch of a project on a machine shares its cache. Clearing it is a person's job on the
  node: ask, and do not ssh in.
- The node's `job_env` reaches services, and the service's own value wins.
- Services get 65536 open files unless they set `ulimits.nofile`.

## Apple platforms (Mac nodes)

- Pin Xcode in `toolchain:` (`xcode: "16.2"`); the node must have it. A job never installs it.
- `needs: [simulator]` (or a pinned `simulator:` runtime) gives the job a simulator of its own:
  `-destination "id=$MULEBOX_SIMULATOR"`. Never boot, erase, delete or name a simulator yourself.
- Pass `-derivedDataPath "$MULEBOX_DERIVED_DATA"` and, with `cache-spm`, `-packageCachePath
  "$MULEBOX_CACHE_SPM"` to xcodebuild; `cache-cocoapods` works by itself.

`install:` holds a project's dependency install: it runs in the project's image with `docker compose
exec`, is skipped until a lockfile, the compose files or the toolchain change, and if it fails the job
counts as never started, as its code did not run. `mulebox warm [job]` runs a job up to its command, ahead of time.

A job in `.mulebox.yml` can be a mapping with `run`, its own `setup` (or `setup: false`) and
`compose: false`, so a quick job skips containers it does not use, and `ports: [vite]`, which gives
it a free port in `MULEBOX_PORT_VITE` for a process of its own, such as a dev server: never a
fixed number. `mulebox contract` shows these as job settings.

A branch keeps its folder on the node, with what git ignores, between jobs. If a job fails on
code that no longer exists, such as a type check reading Next.js's `.next/types` for a removed
route, an earlier job's generated files are out of date: name them in `fresh:` in `.mulebox.yml`
(`fresh: [.next/types, .next/dev/types]`, paths only, no patterns), and every job starts without
them. Ask the user before you edit `.mulebox.yml`; until then, your branch's folder can be
cleared once: `mulebox project reset <project> --branch <branch>` lists what goes on every node;
tell the user, and with their yes `--yes` removes it.

The coordinator and the workers must be upgraded together. If `mulebox doctor` reports
different versions, tell the user.

## Disk space on the node

- Delete a branch you are done with as usual: its folder on the node goes at the node's next
  cleanup after the next job sent from this repository, which tells mulebox your branches. To
  free it at once, for a branch of yours you are done with: `mulebox project reset <project>
  --branch <branch>` lists what goes; with the user's yes, `--yes` removes it.
- A notice that mulebox holds more than a node warns at is for the user: tell them, in your
  reply, with the size, and ask whether to give it more. Clean nothing on your own. Only with
  their yes: `mulebox storage ask --size <size> --reason "<why, one sentence for them>"`
  (`--node` with several nodes). It waits for their answer on the dashboard, or applies at once
  if they allow agents to; keep working, your next command tells the answer. Ask once: while it
  waits, or after a decline, the notice says so. Never run `mulebox storage approve`, `decline`,
  `undo` or `mulebox agents`: those are the owner's.
- When the user asks you to check mulebox's disk: run `mulebox storage` (what each node holds
  and what goes when) and `mulebox storage --history` (what each cleanup removed and why). Say
  what takes the space and what you would remove. With their go: `mulebox project reset ...
  --yes` for folders, `mulebox project keep ...` for ones to keep, `mulebox storage clean` to
  run the cleanup now, `mulebox storage ask` for more space (above). Report a
  cleanup that removed the wrong thing as a mulebox problem (below).
- The dashboard's password is the user's: never ask for it, choose it or type it. When they want
  one, or the page is open to a network they do not trust: `mulebox dashboard password --ask
  "<why>"` puts the ask on the dashboard and prints a link to the form, where they type it with
  their code. `--asked` says what came of it (set, changed, not now). Ask once.
- Two-factor codes need no relay. When something needs a code and 2FA is off (`mulebox 2fa status
  --json`, or `remote.two_factor_unset`), tell the user what wants it and offer both ways, which
  they run at their own terminal: `mulebox 2fa setup` shows the QR code there, `mulebox 2fa setup
  --on-page` ends in the dashboard's Settings, 2FA. Run by you, it changes nothing and gives the
  one sudo line for them. Never ask for the QR code, its secret or the one-time key.
- A project the user is done with (an example, a drill, finished work) can be retired: it leaves
  the everyday lists and its files on every node go; its history stays, and its next job brings
  it back, starting cold. Only when the user asks: `mulebox project retire <project>` lists what
  goes and what stays, and what holds it now (a waiting or paused job, a pause, the pin); with
  their yes, `--yes --reason "<why>"`. When kept files would go, the node answers
  `retire.code_needed`: tell the user which project and files, and ask them to retire it on the
  dashboard or run the command at their terminal, which asks their code; never ask for the code
  in the chat. `mulebox projects --retired` shows each retirement and each node's cleanup
  (`unsupported`: that node's mulebox is too old, its files stay). A job you send to a retired
  project says it brought it back: tell the user it starts cold. Retiring by itself is the
  user's setting (`retire.owner_only`).

## When something goes wrong

- A job failed: that is a normal result. Read the short failure summary at the end of its
  output first, the full log only if that is not enough, and fix the code.
- A toolchain will not install: a pinned node, pnpm, go, uv, python or bun installs itself on
  first use (only those: `toolchain:` takes them and, on a Mac, xcode and simulator; python needs uv
  pinned too; php and the rest come from the node or a compose service's image), and if that fails the error lists the versions the
  machine has. Use one only if it matches the project; otherwise
  tell the user why it failed.
- A download or image pull fails (timed out, name not found, a registry out of reach): look for
  an `internet:` line in `mulebox status <job-id>` (`internet` with `--json`), or run `mulebox
  doctor`. Such a line says the node reaches no internet, or not all of it, since when and what
  it tried: then the failure is the node's, not the code's. Do not change the code or send the
  job again in a loop; tell the user, and send it again once `doctor` says the node reaches the
  internet. When only Docker Hub is out of reach, propose a mirror (Docker images from a mirror,
  above). No line means nothing is wrong with the node's internet, or nothing is known.
- `command not found` (exit 127) for a tool such as `cargo`, `go` or `uv`, or doctor's `tools`
  warning: a job finds what the owner finds in a shell on the node, so the node lacks it. Do
  not install anything or add a work-around to the project: tell the user to install it on the
  node, or, if it is installed where no shell finds it, to add its folder to `job_path` in
  node.toml (troubleshooting.md, Jobs).
- A job waits in the queue: that is normal too. Other projects and CI share it. If `check`
  suggests detaching, cancel nothing: the suggestion is for the next run. If the reason says a
  node is resting, it names the fault and the fix: tell the user, with another node that offers
  what the job needs if there is one (`--on <node>` only if they agree), and what only they can
  do, and after a fix run `mulebox machine check
  <node>`. A job its node could not set up goes back in line once by itself; not your code.
- mulebox printed an error: it reads `mulebox: error [<code>]: ...` and then `mulebox: fix:
  ...`. Do the fix before anything else, then run the command again; if the fix is for the
  user (the node is off, a node to set up), tell them, with the code. With `--json`, the same
  is on stdout as `{"error": {"code", "message", "fix", "exit"}}`. The contract lists every
  code (`errors`).
- A failure with no code, or a fix that did not help: before any work-around (running it here
  instead, editing the node, installing a tool), search mulebox's docs/troubleshooting.md for
  the words you see. Each entry says why, a command that confirms it, the fix, and whether the
  fix is yours or the user's. docs/errors.md has every code by area, with the same. If nothing
  fits, run `mulebox doctor`, then tell the user (the last point).
- Exit 1 with `[mulebox.internal]` on stderr is a fault in mulebox, not in the project.
- mulebox itself did something wrong (a wrong result, a job that could not start with no clear
  reason, a confusing message): tell the user what happened, with the command, the exit code
  and every job id involved. Copy what mulebox printed now: some notices are in no log. If they
  want it reported, run `mulebox feedback guide` and follow it: it says what evidence to gather,
  how to draft with `mulebox feedback draft`, how to take out private data the scrub cannot
  see, and to post only once the user approves the final file.
