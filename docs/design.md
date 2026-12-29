# mulebox design

Status: implemented up to the open tasks in [phases.md](phases.md). Version: see [../VERSION](../VERSION).

## Problem

AI coding agents work in many git worktrees at once. Each runs builds, type checks, lint
and test suites on the dev machine it lives on. Several at once overheat the dev machine, stall video
and the browser, and can crash applications. Hosted CI is slow and has minute quotas.
Most people have, or can cheaply get, an idle Linux machine on the same network.

## Goals

- Agents keep editing locally; every heavy job runs on nodes on the LAN.
- One queue for all projects and all sources (agents, the user, GitHub Actions).
- Results identical in meaning to running locally: same command, exit code, output.
- Safe by default: jobs never touch anything outside mulebox's own folders.
- Easy to grow: add or replace nodes without changing agents or projects.
- Simple to operate for one person; no cloud services, no inbound internet access.

Non-goals (for now): multi-tenant use, internet-facing access, automatic failover,
scheduling by machine speed or job weight, an MCP server (a thin wrapper may come later).

## Roles

| Role | Runs on | Does |
| --- | --- | --- |
| client | the dev machine | `mulebox check`, `mulebox queue`, terminal live view, snapshot upload |
| coordinator | one always-on machine | queue, leases, history, staging of inputs, web dashboard |
| worker | each node | claims jobs, prepares workspaces, runs and supervises jobs, cleanup |

Phase 1 runs coordinator and worker on the same machine, as separate components that talk
through the worker protocol, so more workers later are configuration, not a rewrite.

## Connections

- Client to coordinator, and worker to coordinator: SSH to a fixed executable, structured
  JSON on stdin (`ssh -T build-1 ~/.mulebox/bin/mulebox rpc`). No shell-built commands, no
  interpolated paths. One transport for everything.
- Coordinator internals: a local Unix socket between the CLI and the daemon.
- Dashboard: HTTP(S) served on the coordinator machine (see Dashboard).
- GitHub runners connect outbound to GitHub; nothing needs inbound internet access.
- Away from home (M27): mulebox's own messages through a relay on a VPS, end to end
  under inner TLS 1.3, never SSH; see Remote access through a relay.
- SQLite stays local to the coordinator and is never shared over the network.

## Job lifecycle

States: `uploading -> queued -> starting -> running -> cleaning -> finished`
(`finished` carries `passed | failed | cancelled | timed_out | interrupted`).

1. **Snapshot**: the client copies the worktree to coordinator staging: tracked and
   untracked files plus a deletion list, never following symlinks, always excluding
   `.secret/`, `.env*` (but not a template tracked in git, such as `.env.example`), `secrets/`,
   `.npmrc`, keys, and anything the project config adds.
   The job is queued only when the upload is complete and fingerprinted.
   Over 1 MiB, only what changed goes: the client sends a list of file hashes, the coordinator
   compares it with the project's last snapshot and asks for the difference, rebuilds the whole
   snapshot, and queues the job only if the result matches the list. Any trouble sends the whole
   snapshot, so a saving never fails a job. One snapshot per project stays in `<staging>/bases`.
2. **Queue**: one line, oldest first unless the owner set order rules (Order of the line,
   below). Assignment is atomic: the first job in line a free worker can run. The owner can steer it (`mulebox pause|resume|first|up|down|last|boost|normal`, or the
   dashboard): a waiting job moves to the front, one place up or down, or to the end (only the moved
   job is pinned, next to another job's place; Order of the line), a paused one keeps its place and does not start,
   and a machine running a `boost`ed job takes no job that is not boosted (coordinator/boosts.py).
   How many boosts at once is the node's `boosts` setting (M16.9, M16.16; node settings on the
   dashboard, `mulebox machine config --boosts`), 1 by default and at most its slots, as boosted
   jobs share a machine equally between themselves: boosting a running job, or a GitHub run's
   runner (one boost, as it holds one slot), past the limit takes the boost from the oldest other
   running there, and the answer names it (`boost_taken_from`). Waiting jobs may all be boosted:
   each goes first, and starts beside the running boosts while they are under the limit, a slot
   and its size permitting. The start estimate still plays one boost a node, keeping the node to
   a boosted job. A whole
   project can be paused for a while (`mulebox project pause`, coordinator/project_pause.py), and
   an upgrade can wait in the line like a job (`mulebox setup <machine> --queued`,
   coordinator/upgrades.py): nothing behind it starts on its machine until it has installed.
   Cluster-wide and per-worker slot limits, both default 1 and 2 in the installed `node.toml`.
   Jobs of different branches run at once; a job whose branch is busy waits for it, and younger
   jobs of other branches may pass it (`branch_busy` says so).
3. **Project folder**: the worker fetches and verifies the snapshot, then makes the branch's
   git worktree hold it: `projects/<project>/trees/<branch>/`, one repository per project.
   Only files that differ are written, so timestamps stay and build tools stay incremental.
   Ignored files (`node_modules`, `vendor`, `.venv`, build output) stay, so an install has
   nothing to do; anything else a job left goes, so a job sees what a clean checkout would.
   `setup` is skipped when its text, the toolchain, the env and the lockfiles are unchanged and
   nothing it may have made was lost. A compose job always runs it: its containers are new.
   One job at a time per project and branch; a second one waits, even with a free slot.
   Inputs never change during a job. `jobs/<project>/<job-id>/` holds only the job's own
   scratch files (its log, generated compose file).
4. **Run**: as a transient systemd unit with a runtime limit, `KillMode=control-group`,
   CPU and IO weights. A `compose:` project starts first, in that unit, under a Compose
   project name and labels unique to the job (see Docker Compose projects).
5. **Clean**: stop the unit, remove the job's labelled Docker resources, hand back files
   containers left as root in the project folder, remove the job folder through the path-safety
   module. The slot is free only after cleanup succeeded.
6. **Report**: job id, content fingerprint, base commit, command, toolchain versions, exit
   code, duration, log. If local files changed since submission, the client marks the
   result stale.

## Leases and failure handling

- Client lease: renewed by a client following a job every 20 s, on the coordinator's clock. It
  says a client is there and stops nothing: a job goes on when its client goes away (agent killed,
  dev machine asleep, Wi-Fi gone), and its result waits. Ctrl-C and `mulebox cancel` stop a job.
- Worker lease: renewed by the worker while it executes; separate from the client lease.
- Idempotent submit (client-chosen key): a lost reply never creates a duplicate job.
- Restart: the coordinator reconciles stored jobs; the worker, before it claims anything,
  stops orphan units and removes leftover job folders and Docker resources found by label.
  Interrupted jobs are marked, never replayed automatically.
- Coordinator down: no new submissions or assignments; running jobs continue until their
  worker lease expires, then stop and clean. A job is never reassigned just because its
  worker vanished.
- Client disconnected after submit: the outcome is "unknown"; reconnect by job id.
- Node unreachable: the client fails fast with a clear message and never falls
  back to running locally on its own.

### Sudden power loss (M23.12, 2026-11-26)

Power cuts are common at some nodes' places, and a cut gives the worker no chance to report its
job. A node comes back by itself once the power does (its BIOS's "restore on AC power loss"), and
what it does then rests on the restart rules above, with these on top:

- **The services** are user services that start at boot (systemd with linger, launchd at login).
- **The store** is SQLite in WAL mode with `synchronous = FULL`: a commit the coordinator answered
  is on disk, so a submitted job or a result it took is never lost to a cut (NORMAL could roll
  the last ones back).
- **Jobs that ran** are `interrupted` (exit 75), never replayed: the coordinator's start marks
  every active job whose worker lease ran out, and the worker's first claim after its start
  marks the rest of its agent jobs. A dev machine still waiting reconnects for 4 minutes and then
  prints its result; one that gave up gets it from `mulebox wait`. Queued jobs keep their place
  and run.
- **What jobs left** goes before the worker claims: orphan units, job folders, containers,
  networks and volumes found by label (also ones Docker restarted at boot by a `restart:` policy),
  job simulators on a Mac, and the containers of failed jobs kept for a rerun (M24.2).
- **A GitHub run's slot** is released 60 s after its runner's job process is gone (supervision);
  GitHub fails the run itself once the runner is lost.
- **Remembered setups.** A branch's note that its `setup` or `install` ran can reach the disk while
  what they wrote did not. The worker writes the boot it runs in to `<staging>/worker-state/boot`
  at its start and removes it on a clean stop; found at the next start with another boot in it,
  the node went down under the worker, and every remembered `setup` and `install` is forgotten, so
  each branch's next job runs them again. A worker killed within one boot loses nothing on disk
  and forgets nothing. (Linux's `boot_id`, a Mac's `kern.boottime`.)
- **A branch folder git cannot use** (an empty object, a torn index after a cut) is made again:
  first that branch's worktree, then, if git still fails, the whole project folder. The job's log
  says so, and setup runs again. A project's folder is a cache, so nothing is lost.
- **Files mulebox writes in place** (node.toml, reservations, records) are written to a temporary
  file, synced, renamed, and the folder synced, so a cut leaves the old file or the new one.
- **An upgrade** builds a venv of its own under `~/.mulebox/venvs/` (a copy of the one in use, or a
  new one when Python changed), installs into it, syncs, and swaps the `~/.mulebox/venv` link with
  one rename. A cut before the rename leaves the old mulebox, after it the new one; never half of
  each. The venv in use and the one before it stay (an upgrade on trial, M23.7, can go back to it);
  older ones of the installer's own are removed. A venv from before 1.47 is moved into `venvs/`
  once, the one moment of an upgrade a cut could leave no venv; `mulebox setup` again mends it.

Not covered: a disk that itself breaks, and a store damaged beyond SQLite's journal; those need the
backup a person keeps.

### Upgrades on trial (M23.7, 2026-11-26)

An upgrade that breaks the node goes back by itself, so a node far away is never left without a
working mulebox. It builds on the venv swap above: the venv before the upgrade stays on disk.

- **The trial.** Once the installer has restarted the services, the new `mulebox service trial`
  watches them for 60 s (`MULEBOX_TRIAL_S`). Every service the node's roles run must keep running
  as the same run: systemd's invocation id, launchd's pid, so a crash its manager restarts counts
  as a stop. A worker must also reach its coordinator once, with the new version, after the
  restart (the worker writes `<staging>/worker-state/contact` after its first reply that is no
  error): a worker that runs but cannot talk does not pass.
- **Going back.** From the venv swap on, any failure, a failed trial, or a new version too broken
  to run its trial at all, swaps the link back to the venv before with one rename and runs that
  version's own `mulebox service install`, so its services and unit files come back too. The
  installer then exits 1, saying why and that the version before runs again; `mulebox setup`
  fails with that output, and a queued upgrade is reported failed with it in its log.
- **The store.** The new version may have migrated the store before its trial failed. The
  store says the lowest schema version that may still use it (`readable_from`, migrate.py), so
  the version put back opens it as the newer one left it, with every job sent during the trial,
  and the newer one finds nothing to redo when it comes back (M23.13). A schema step that only
  adds a column with a default, or a table, keeps that floor; one an older mulebox would misread
  raises it, and a version under it refuses the store as before. Versions before 1.109.13 know no
  floor and refuse any newer store. Since 1.157.0 such a jump keeps the store first: when the new
  version's floor is above the store's schema, the installer stops the coordinator (still enabled
  at boot), copies the store with SQLite's backup beside it, after checking the disk has twice its
  size free, and a failed trial puts that copy back before the version before starts; the copy
  goes once the trial passed (services/store_copy.py, `mulebox service store-copy`, always run by
  the new version's mulebox). A job sent during that trial is then gone, and asking for it says
  so (coordinator/went_back.py) rather than "no job" alone.
- **Only upgrades.** A first install has nothing to go back to, and a new worker's coordinator may
  not know it yet, so it has no trial.
- **Jobs.** A queued upgrade holds the line through its trial, so no job starts under a version
  that may go back. A plain `mulebox setup` (no running job) holds nothing: a job claimed during
  the trial is interrupted by a roll-back's restart (exit 75, as for any restart).
- **Not covered.** A coordinator that is down for its own reasons makes a worker-only node's
  upgrade go back (its worker cannot reach it); the message says so, and the next upgrade tries
  again. A fault that shows after the first minute is not caught.

### Holding a node (M23.10, the user's decisions, 2026-11-26)

A person sometimes needs a node to themselves: a benchmark, a look at a flaky test by hand, a
build of their own over ssh. A hold waits in the same line as jobs, so no job starts under it,
and ends by itself if it is forgotten.

- **Two forms.** `mulebox hold <node> -- <cmd>` waits for the node, runs `<cmd>` on the dev
  machine (such as `ssh build-1 ./bench.sh`) and lets go when it ends, with its exit code.
  `mulebox hold <node>` alone holds until Ctrl-C, or `mulebox release <id>` from anywhere.
- **How much.** The whole node by default: nothing else starts there, jobs nor GitHub runs.
  `--slots N` takes N of its slots, and the rest keep running jobs. Slots only: cores and
  memory of sized jobs are not held.
- **In line.** A hold arrives like a job, behind the jobs already waiting, under the order
  rules; `--next` puts it first, as an upgrade goes. Its turn comes when enough of its node's
  slots are free and nothing ahead of it could start there. Jobs that could run elsewhere go
  elsewhere meanwhile.
- **Ending.** Ctrl-C, the command's end, `mulebox release`, or `mulebox cancel`. The dev machine
  renews it every 30 s; 2 minutes without that (a closed lid, a lost link) end it, waiting or
  held. A held node goes back after `--for` (2 h by default, at most 24 h) whatever happens,
  and the dev machine is told.
- **A row like the others.** A hold is a row of kind `hold`, pinned to its node, with no
  snapshot and nothing run by the worker: `mulebox queue` and `status` show it with its holder
  and how much it takes, and an upgrade waits for it. A worker restart does not end it.
- **On the dashboard** (M14.16, the user's pick of design-system/holds/: option A with B's slot
  boxes). While it waits, a hold is a row in its node's line with the sentence above and the
  same move arrows as a job; once it has the node, a card where the running jobs sit, with its
  holder, how much it takes, the time used of `--for` and the time left. Release is in its
  three dots and asks once more, "Keep hold" first; it sends the same `release` as
  `mulebox release`. The Machines box draws held slots hatched, apart from busy and free ones.
  A hold whose dev machine has been quiet for a minute says so, and when it ends
  (interfaces-m2.md, Jobs box and Controls).
- **Not built.** A macOS VM held on a Mac node, as mulebox runs no VMs.

## Order of the line (M23.3, M24.4, 2026-11-13)

The user asked for settings that order the line beside moving jobs by hand. One line stays: agent
jobs, GitHub runs' slots and waiting upgrades, in one order (`coordinator/line.py`), which
`queue.claim`, a GitHub run's grant, an upgrade's turn, positions and moves all read.

**Precedence.** Each step only breaks the ties of the one before:

1. **Moves by hand** (`mulebox first|up|down|last`, the dashboard's arrows) pin only the moved
   row; see below.
2. **Levels from the rules**, higher first, added up per row:
   - `projects`: a level per project, -3 to 3 (low -1, normal 0, high 1), for agent jobs and a
     repository's GitHub runs alike (`owner__repo` is a project name).
   - `branches`: a level per branch name or pattern (`main`, `release/*`). The exact name wins,
     else the longest pattern that matches.
   - `github`: a level for every GitHub run's slot against agent jobs.
   - `workflows`: a level per GitHub workflow, by its `name:` exactly as GitHub gives it in
     `GITHUB_WORKFLOW` (such as `CI` or `Nightly build`). The runner's job-started hook sends it with
     `reserve`, and the slot keeps it (`jobs.workflow`, schema 22). A run from a hook older than
     1.17.1 has none and takes no workflow level.
   - `aging_min` (default 30): every that many minutes in line add one level, so a low project
     or a long job is never held back for good. An upgrade takes aging only.
3. **Fair turns** (`fair_turns`, off by default): among rows of one level, the k-th waiting row
   of a project gets turn k plus what that project already runs, and turns go first. So one
   project's burst of ten jobs does not hold back another project's single job, and a project with
   two jobs running waits behind one with none. Of rows on the same turn, the project that last
   started a job longer ago goes first, one that never started any first of all: when a burst's
   job ends its project runs nothing for a moment, and arrival alone gave it back the slot it had
   just left, each time (seen on the node, 2026-11-14).
4. **Shortest first** (`shortest_first`, off by default): among rows of one level and turn, the
   one whose `usual` length (usual.py: an agent job's median passed run, a GitHub run's median
   held slot) is shorter goes first. A row with no history counts as the line's average, the
   median of the known lengths of the rows in line; with none known, arrival decides. It comes
   after fair turns, so short jobs of one project cannot take every turn.
5. **Arrival**: `queued_at`, then `seq`. (A row moved by hand before 1.17.1 may still carry a
   `priority`, which goes first, higher first, as it did then; nothing writes one any more, and a
   move leaves it, so a row others are pinned to keeps its place.)

**The user's decisions (2026-11-13).** Aging is 30 minutes by default and only counts once another
rule is on (as built in 1.17.0). A move by hand pins only the moved job, so a later rule change
still applies to the rest (1.17.0 wrote the whole visible order into every waiting job, which froze
the line). Under shortest first a job with no past runs counts as the line's median, not after the
known jobs. A workflow rule is wanted, so the hook sends the workflow's name.

**Moves pin one row.** A move puts the row in the gap it asks for and pins it there, in the moved
row only (`pin_side`, `pin_job`, `pin_order`; coordinator/line_moves.py):

- `first`: `front`, ahead of everything the rules order, the latest such move first.
- `up`, `down`, `last`: `before` the row right after the gap, or, at the end of the line, `after`
  the row right before it. If that neighbour is pinned itself, the moved row joins it at the same
  place, just ahead of or behind it (`pin_order`). Between two rows of one place it takes the
  middle of their `pin_order`s; when floating point has none left (about 50 moves back and forth
  in one place), the rows of that place are numbered 0, 1, 2 again in the same write.

A pin is to the other row's place by the rules, not to wherever that row is shown: the line is
built from the rows nobody moved, in the rules' order, with each pinned row set just ahead of or
behind the place of its row. When that row is moved too, or has left the line (it started, or was
cancelled), its place by the rules still holds and the pinned row stays in it; a pin to a row no
longer in the store is dropped and the row goes by the rules again. So in a first-come line `up`
passes one job and stays ahead of it, `down` lets one pass, `last` goes behind the last row and
ahead of jobs sent later, and when the row it went behind starts first it simply keeps that place.
A GitHub run's slot and a waiting upgrade move the same way; a queued upgrade is pinned `front`
unless sent with `--behind`, and `boost` on a waiting job pins it `front` too.

**Defaults keep today's line exactly.** With no project, branch, GitHub or workflow level, fair
turns and shortest first off, and no row moved, `line.read` takes the SQL order of arrival
(`priority DESC, queued_at, seq`), as the line was before. Aging alone cannot change that order (an
older row has always waited longer), so its default of 30 minutes only counts once another rule is
on. A test holds the two equal for mixed lines.

**Cost.** `queue.claim` reads the line inside its `BEGIN IMMEDIATE`, so the read must not grow with
the history. It takes a fixed number of queries however long the line is: the queued rows, the
rules, the rows that left the line but still hold a pinned row's place, what each project runs, and
the usual lengths of every row at once (`usual.lengths`, one query per kind, each row still counting
only the runs before it). That query looks up each project, job, command and place in time once,
and each lookup walks the history index back from its place and stops at the 20 runs it counts, so
a project with 1000 passed runs costs what one with 20 does (1.17.1 read them all). 1.17.0 asked the history once per row; 6000 waiting jobs took 4.4 s
inside the claim, holding back every other write. One request reads the line once and hands it on,
to the waiting reasons and the upgrade checks too.

**Where the settings live.** In the coordinator's store, `meta` key `line_rules`, one JSON value
like the project pauses and holds, read in the same `BEGIN IMMEDIATE` transaction that starts a job,
so the claim stays atomic. A move's pin is in the moved row's own columns. Set by the owner from any
dev machine (`mulebox queue rules`, `mulebox project priority <project> <level>`) or from the
dashboard, both sending `queue_rules`. Never in a project's `.mulebox.yml`: a project must not be
able to raise itself above the others, and an agent can edit that file.

**On the dashboard (M14.15).** One Order button, at the end of the Jobs box's tab row while the
queue is shown (since 1.119.3; before, every waiting line's heading had one); its window lists
the rules in the order of precedence above, with their switches, and the levels (High, Normal, Low;
another stored number is shown as it is). The page edits a copy and sends only what differs on Save
(`web/src/lib/order.ts`, `changeOf`); Reset sends `{reset: true}` after asking twice. A waiting row
shows a short reason built from `order` (`placeOf`), with `place_reason` in full as its tooltip and
on the job's page. With the controls off the panel is read-only.

**Every project keeps its level row (the user, 2026-11-13).** The node never forgets a project: one
last used two years ago can still be given a level. The panel only says which are in use. Projects
with a job or a GitHub run in the last seven days (or one waiting now) come first, under "Active in
the last 7 days", by name, each with its runs and how long ago the last one was; the rest follow
under "Other projects", the latest run first, with the day of that run, and one with a level that
never sent a job last. Every one of the rest is always shown, with no button to open more (the
user's call, 2026-11-13), so no project and no set level is ever out of sight. Both groups are one list, so a project whose use changes while the panel is open keeps its
row, and the focus stays on its choice. A project with a job waiting has a row even before the
rules are read again. The facts come with the rules (`project_activity`, `line_rules.project_activity`): one pass
over the job history per read, 7 ms on 20000 jobs.

**Explainable.** While any rule is on, every waiting row says why it is where it is: `place_reason`
(such as `project example-app +1; waited 30m or more +1; turn 2 of example-app; then by arrival`)
and `order` (`by_hand`, `level`, `levels` with the rule each came from, `turn`, `usual_s`,
`counted_as_s` for a row with no usual length, and `moved` for a pinned row), in `status`, `queue`
and the dashboard, beside `waiting_for` and `running_ahead`, which still say why a job has not
started. A moved row says so with no rule on too (`moved to the front by hand`, `moved by hand, just
ahead of <job>`, or `... which has left the line, so in its place`), and says who moved it, from
its last move in the steering log (steer_log.py): `by Claude Code` when an agent asked (every
job control carries the client's `by`, as a pause does), `on the dashboard`, or `by hand` for a
person at a terminal; `order.moved.by` is `agent` (with `agent`), `dashboard` or `hand`, and the
dashboard draws the agent's icon or the hand. A boosted row says `boosted by ..., goes first`
(`order.moved.boost`), and an upgrade sent to go first is mulebox's own (`by: system`), never a
hand. A waiting boosted job leads the rows moved to the front, whatever moved later, so no move
by hand passes it (the owner's decision, 2026-12-12, after a boosted job was passed three
times): `first` puts a job just behind the boosted ones, and as the first row that may run
keeps its room on its node (sizes.py), nothing behind it starts there either, GitHub runs
included (reservations.ahead). Aging is said in whole steps,
not minutes, so a reason changes only when the order behind it can: the dashboard redraws on a
changed reason, not every minute. With every rule at its default and nothing moved there is nothing
to say beyond arrival, and the fields are absent.

### Order modes and the quick lane (M16.11, decided 2026-12-10)

Seen on the node: a GitHub scan of 5 s waited minutes to hours behind long jobs, and as GitHub's
`timeout-minutes` counts that wait, runs were cancelled. Decided after Fable's and Sol's opinions:
no second ordering engine. The owner picks one of three **order modes**, presets over the rules
above, read by the same `line.read` in the same precedence:

| Mode (`mode`) | What is in force |
| --- | --- |
| `arrival` (default) | moves by hand and the levels (project, branch, GitHub, workflow, aging); fair turns, shortest first and the quick lane off whatever is stored. With no level set this is today's line exactly, and the test that holds it stays. |
| `quick` (Quick jobs first) | the same, plus the quick lane and the quick place; fair turns and shortest first off. |
| `custom` | every switch as the owner set it (`fair_turns`, `shortest_first`, `quick_lane`). |

Levels apply in every mode: they say whose work matters, a mode only how equals are ordered. The
stored switches are kept whatever the mode, so going back to Custom finds them as they were
(`Rules.effective()` gives what is in force; the reply's `rules` gives what is stored).

**Older parts.** The mode and the lane's settings (`mode`, `quick_lane`, `quick_limit_s`,
`quick_place`) are stored apart from the rules (`meta` key `line_mode`), so a coordinator put back
by a failed upgrade trial still reads `line_rules` as it did, and its line is the one it had. A
store with no `line_mode` reads as `custom` when fair turns or shortest first is on, else
`arrival`: nothing changes at the upgrade. A change from an older client or a page from before the Order window
of M33.2 that turns on a switch without naming a mode moves `arrival` to `custom` (the owner asked for that
switch to work), and `quick` to `custom` with the lane kept on. A new client asks the coordinator
first and sends a mode only when the reply lists `modes`, else says the node is older. The mode's
record carries a stamp of the `line_rules` text it was written beside (`rules_stamp`), which this
coordinator writes with its fields in name order (the branch patterns inside kept in the order
they were set, as a tie between two of one length goes to the first) and an older one in field
order: an older coordinator
that resets the rules, or writes them at all, even back as they were, leaves the stamp stale, and
the mode is then not read, so the next upgrade does not bring back a Quick mode the owner reset
(from Sol's reviews).

**On the dashboard** (M33.1, M33.2; the user's picks of 2026-12-10, design-system.md, Queue
order). The Order window has the choice across its top and saves it as `mode`; a switch changed
under Arrival or Quick jobs first goes out as `mode: custom` with the switches that were in force,
so the line the owner saw is the line that is saved: a switch the viewer set, those copied from
the choice included, is theirs by name, sent whole with the save and never replaced by what
another viewer stores meanwhile (state/order.ts, `touched`). Undo of that move takes back all of
it while no other switch was changed since, else only the switch that caused it. The window's count of quick jobs ("2 of the
5 jobs waiting now are quick") is made on the page from `quick_now` in the dashboard's
`/api/queue/rules` (quick_lane.py, `preview`: each waiting job's runs and the longest of its
recent ones), under the limit as typed, so it moves before a save; the coordinator's own reply
(`queue_rules_ok`) is unchanged. A running row says `place: "quick"` and its machine
`quick_place`, read from the same record the coordinator keeps (`quick_lane.places`): `busy`
while a job runs there, whatever the order is by then, and that job is left out of the machine's
free slots, as the coordinator's own counts do; `free` only with the place in force on a node
whose free memory can be told (`sizes.memory_known`), as the coordinator starts nothing in the
place of a worker that gives no dated memory reading; else null, and a waiting row says "runs
beside others" only when a machine it may run on has a place. The ladder in the window follows the order the coordinator applies
(by hand, levels and aging, the quick lane, fair turns, shortest first, arrival), and aging stays
a switch in every choice, as levels and aging hold in every mode. The quick place's own switch
(`quick_place`) has no control on the page: with it off the window says so and names
`mulebox queue rules --quick-place on`.

**The quick lane** (precedence step 2b, after the levels and before fair turns, so a high project's
long job still goes first and aging still lifts a long job that waited):

- A GitHub run whose runner's hook names no workflow (older than 1.17.1) is never quick: the runs
  of every workflow of its repository and job would count as one.
- A row is **quick** when it has at least 3 past passed runs (`usual.MIN_RUNS`) and the longest
  of its recent ones (the last 20, as `usual` counts them; an agent job's whole run with the same
  command, a GitHub run's held slot of the same repository, job and workflow) is under `quick_limit_s`, 60 s by default (10 to 600). Never a row with no history,
  nor one with fewer runs, nor an upgrade or a hold. The longest, not the median, so a scan that
  once took 9 minutes is not let ahead as if it were quick.
- Quick rows go ahead of the long rows of their level. **A long row is passed once:** when a quick
  row starts in a slot that a long row ahead of it by the rest of the precedence could have taken
  on that node (its needs met, not paused, not pinned elsewhere, not too big for it ever; or an
  upgrade of that node sent `--behind`, or a hold there), that long row is marked passed
  (`meta` key `quick_lane`, `passed`), and from then on it goes ahead of the quick rows of its
  level: the next free slot is its. The mark goes when the row leaves the line. So a long job is
  delayed by the lane at most once, by a job that usually takes under a minute; aging stays.
- Reasons in words, no scores: `quick lane: usually 5s`; on a long row `not quick: took 9m once in
  its last 20 runs`, `no usual length yet` (with fewer than 3 runs, `not quick yet: 2 past runs,
  the lane needs 3`; for a run with no workflow name `not quick: its runner names no workflow (a
  hook older than 1.17.1)`, with `workflow_unknown` in `order`), and once passed `a quick job took a slot ahead of it once; the next free
  slot is its`. `order` gains `quick`, `passed`, `runs` and `limit_s`, with `usual_s` and
  `longest_s` when known. A length under 100 s is said to the second.

**The quick place** (the user's pick: beside, not only ahead). While the lane is in force and
`quick_place` is on (the default), each node has one extra place, beside its slots, for one quick
job at a time, so a 5 s scan does not wait behind full slots:

- It opens only when the node's own slots are all taken, a hold's among them; a free slot held
  back by the cluster's limit opens nothing. Never on a node with a hold (the owner's machine
  stays theirs, and a hold waits for the place's job as for any other), nor beside a boosted job.
- It never takes room kept for a big job: while the first row in line the node could run (one
  it could ever hold; a job too big for it is left to another node) is one beyond a slot's share,
  its room is kept and the place stays shut; with a free slot, the claim stops at that job as
  before (Job sizes). A job in the place holds no slot, but once it runs its size counts for every
  later start on the node (`sizes.running`), so a job started after it never commits memory it
  uses.
- It takes a quick row with no size or one within a slot's share (a small job) that the node's
  really free memory holds: `available` in its last report, dated when the worker took it
(`reported_at`: the coordinator's time less the reading's `age_s`, as a worker repeats a reading
for up to 2 s; a worker that gives no age gets no place),
  less what it keeps for its owner and what each job started since that report may take (its
  size, or a slot's share). A node that reports no memory, or a report with no time, opens no
  place. A job with no size counts as a slot's share, so a node of one slot rarely opens it. A
  paused GitHub run, or one of a paused or held project, is passed over. The first
  such quick row in line that the node may run takes it: a GitHub run's slot through its grant,
  an agent job through the worker's claim; a row the place cannot hold does not block the next.
  A run's grant does not wait for an agent job ahead in the lane, as a worker older than the place
  never asks for it. Draining, a pause, an upgrade waiting and the node's own choice (leave it to a
  free node) hold as for a slot. The cost is a node running one small job more than its slots,
  for under a minute.
- Who holds it is kept in `meta` key `quick_lane` (`places`, node to job and the time that
  attempt started), so no schema change: a job there that ended, or was put back in line and
  started again (health.py's retry), no longer holds it. Slot counts (`queue.active_count`,
  `active_on`, `sizes.running`) leave it out; an upgrade and a hold still wait for it.
- Agent jobs need the worker's part: the coordinator announces the place in its claim replies
  (`quick_place: true`), and only then does a worker of this version claim with no free slot,
  with `quick_place: true`; the job comes with `place: "quick"`, and the worker counts it apart
  from its slots. An older worker never asks, so its node gets the place for GitHub runs only; an
  older coordinator never announces, so a newer worker claims as before. A worker resting or on
  trial does not ask.

**Checked against real use before it is any default.** Arrival stays the default for a new
install; Quick jobs first is the owner's choice, set with `mulebox queue rules --mode quick` or
the dashboard (its Order window shows the mode with M33.2; until then it keeps working with the
switches it knows). The bound a long job keeps: passed at most once per quick job's start in a
slot ahead of it, then first among its level; plus aging, as before.

## Time limits

No job has a time limit, and a job never stops because nobody is watching it. mulebox asks, and
the agent decides. The rules are in `coordinator/attendance.py`; agents read them in
[agents.md](agents.md), 1a.

- **A check-in is a question.** Every `timeout_min` a running job asks if all is well. The agent
  answers `mulebox ok` or `mulebox cancel`.
- **A job that is working finishes**, answered or not, however long it takes, with its agent gone
  or not. Its result waits for the agent (`coordinator/reuse.py`), so it need not retest.
- **A stuck job stops.** That takes both a question unanswered for one more `timeout_min` and no
  activity of the job's own for that long, or `unattended_idle_min` (15) if that is shorter. It shows `stopped: stuck`, exit 76, which never
  reads as a failed check.
- **Not knowing is not idle.** A job that cannot be measured stops only after
  `unattended_max_hours`, with its question unanswered, so nothing holds a slot for ever.
- **A queued job is never stopped.**
- **mulebox cannot interrupt an agent.** A question reaches it through `events`, or at its next
  command in the project. That is why the answer window is long and a working job does not need
  an answer at all.
- GitHub runner reservations are outside all this: GitHub owns those jobs.
- The limits are `[limits]` in the coordinator's `node.toml`. The service writes them to `meta`
  when it starts, so `mulebox rpc` processes and the read-only dashboard share them.

Until 0.55.0 a job was stopped for having nobody watching it: `unattended`, with limits of 15
minutes and 24 hours. Real use showed that wasted working jobs, so it went.

## A job that looks stuck (M24.8, agreed 2026-11-15)

Time limits stop a stuck job only after a question has gone unanswered for a `timeout_min`, so at
the earliest an hour in with the default. Until then an agent that follows a hung job sees nothing
wrong, waits, or gives up and runs it again. This tells it early, and tells the owner on the
dashboard. It is a judgement with its evidence, and stops nothing: the rules above are unchanged.

- **Evidence, not a timer** (the user's ask). A job is judged on everything mulebox can see of it:
  its output, its own CPU, the bytes its own processes read and write (`/proc/<pid>/io`, so a
  download at a few KB/s and near-zero CPU still counts as working), its services' CPU and traffic,
  and what its log says: download progress (common/download_watch.py) and the last lines.
- **What it says.** One verdict per running job, with what it is based on:
  - `working`: something moved in the last `stuck_after_min` (2). Nothing is shown.
  - `slow`: the only thing that moved is a download below 50 KB/s, as its log says, or the job's
    own reading and writing below 100 KB/s (a download is both read and written) for that long. A
    warning, not a stuck job: "downloading slowly, 12 KB/s, 41 MB of 300 MB".
  - `waiting`: nothing moved, and its last line says it waits on purpose (a retry with a delay,
    "waiting for", a sleep). Said as it is, with the line.
  - `asking`: nothing moved, and its last line reads as a question for input (`[y/N]`,
    `Password:`, `Press any key`). Jobs get no input, so it will not go on: stuck, with the line.
  - `stuck`: nothing moved and the log gives no reason. With how long, the stage and the last line.
- **Not knowing is not stuck.** A job whose activity cannot be read (the `images` stage, its
  containers not known yet) is never `stuck`, nor is a paused, queued or cancelled one, or a
  GitHub run. On a Mac node a job's own I/O is not read (no per-process counters there), so only
  CPU, services, output and the log count, as the hint says.
- **Once per spell.** A verdict is told when it starts, and `working` again when the job moves, so
  an agent can go back to waiting.
- **Where.** `mulebox status` shows the verdict, its evidence, and the two ways on: `mulebox logs
  <id>` to look, `mulebox cancel <id>` to stop it. `mulebox events` gets a `stuck` event (`verdict`,
  `text`, `stage`, `last_line`, `limit_s`, and `since` and `quiet_s` when nothing moved) and `moving`. `wait` and an attached `check`
  print the same line on stderr, once per spell. The contract and the skill say what to do: read
  the last lines, then cancel or keep waiting, and never send the same job again while it runs.
  The dashboard shows it as a line across the running card's foot (icon, short label, its one
  figure), which opens to the sentence, the log and Cancel, and as a strip on the job's page:
  option B of design-system/stuck/, the user's pick.
- **How fast.** The worker samples every 10 s and reports with every heartbeat (3 s), so a
  verdict comes within about 15 s after the limit.
- **The limit.** `stuck_after_min` in `[limits]` of the coordinator's node.toml, written to `meta`
  like the others. A project whose jobs are quiet for long on purpose sets `stuck_after_min:` in
  `.mulebox.yml`, per job or for all; it can raise the node's limit, never lower it.
- **Containers the job starts itself** count as its own when they came from its project folder
  (worker/own_containers.py): Compose ran inside it, or they mount something of it, or they share
  the Compose project of one that did. One job at a time runs in that folder.
- **What Docker does elsewhere** for the job counts too: its builds, and the containers of a `docker
  run` that mounts nothing of the folder (Job usage, Builds and Runs). Where that cannot be measured
  only their output counts, and a job can read as `stuck`; the verdict shows its evidence.

## A quiet job that is working (M33.13, the owner's pick 2026-12-16)

Some stages use no cores and print a line only every minute or two, so a card reads as dead and
"Looks stuck" had no counterpart. Two calm verdicts join those above (common/quiet_verdicts.py),
told only with evidence and never as a bare "Working":

- `quiet_working`, "Quiet, still working": no output for 30 s or more, and one of the job's own
  signals moved within the last 30 s (three missed samples): its CPU, its reads and writes, its
  compose services' CPU or traffic. The worker says which moved last, with its figure (`moved`,
  worker/job_meter.py): "reading and writing 3.1 MB/s", "using 0.3 cores", "its db service is
  busy". Never the machine's CPU or network, never a process that is merely alive.
- `quiet_usual`, "Quiet, as usual": no output for 30 s or more, within the longest quiet between
  lines this stage had in 3 or more passed runs of the same job and command. The worker keeps a
  stage's longest quiet with its row (`job_steps.max_gap_s`, schema 46); usual.py gives the
  longest of the runs that told it as `gaps`. With it, the stage looks stuck only at twice that
  quiet when that is longer than the node's limit (history never lowers a limit), so the two
  verdicts never contradict. Without history, today's limit stays.
- **Nothing** while output is fresh, a progress bar or a download shows, another verdict applies,
  the job is paused or cancelling, or for a GitHub run. The words are the coordinator's, so
  `status`, check-ins, `--json` and the dashboard say the same and an agent does not cancel a
  healthy job; a watch stream never tells a calm verdict, and `moving` ends a spell into one.
- **Evidence first, on the page too.** A container seen for the first time brings its whole past
  in its counters, so it is no evidence until its second reading. Each calm verdict carries
  `holds_until`, when its evidence ends (30 s after the move, or the end of the usual quiet); the
  dashboard drops it then, and while it does not hear the node, so it never outlives its evidence.
- **A runner's dots.** A line made only of a test runner's progress characters (PHPUnit's, Pest's
  or pytest's dots) is output but never a job's last line. It is read so when it ends in the
  runner's own count (PHPUnit's `63 / 120 ( 52%)`, pytest's `[ 45%]`), or, with none, while a
  runner is known to run in that stage (its banner, or a reading of its) and with at least 5 such
  characters, so a shell's `...` or `END.` stays a line. The worker counts its dots as tests that
  passed (common/progress_lines.py; PHPUnit's count and pytest's percentage are counters too).
  While only dots come, it sends no last line at all, so the line before them never takes their
  age: the card shows the count line, "About 120 tests passed so far", and no Output row; the
  output's age, for quiet and stuck, still counts the dots.

## Proof that tests ran (M24.1, agreed 2026-11-15)

A command that exits 0 says nothing about how many tests ran. A renamed folder, a filter left in,
a config that no longer finds the tests, or tests an agent deleted all still pass. mulebox counts
the tests a job ran and holds a pass to that count. The user's answers of 2026-11-15:

- **Automatic, with an opt-out.** When a job passes, the coordinator reads its stored log for
  the summaries test runners print (common/test_counts.py): pytest, vitest, jest, Go's `-v`
  lines, cargo, PHPUnit and Pest, Playwright, mocha, and `swift test` and `xcodebuild test`.
  Counted per runner: tests that ran (passed and failed) and those skipped. A job that prints no
  summary is not checked. `tests: false` on a job (or for all) turns it off, for a lint or a
  build; `tests: required` also fails a pass with no summary at all, for a script that can
  silently run nothing.
- **Zero fails.** A pass in which a runner ran no test (all skipped, nothing collected) fails.
- **Fewer fails.** A pass with fewer tests than the last pass of the same job, for any runner
  that pass had, fails. Compared with the same branch, else, on a branch's first pass, with the
  default branch (the dev machine sends it, `origin/HEAD`, else `main`). `mulebox run` is only
  held to zero: its command changes from run to run.
- **A drop on purpose is said.** `mulebox check --fewer-tests "<reason>"` lets one run pass with
  fewer tests; the reason is kept with the job and shown in `status`, the history and the
  dashboard. The skill tells agents to use it only when they removed tests on purpose, and to
  say so to the user.
- **Its own exit code, 8**, outcome `failed`, with what was counted and what it was compared
  with in the result, the failure summary, `status` and `events`. It is the project's doing, so
  it is a failure and not a "could not start". The command's own exit code is kept beside it.
- **Every count kept** with the job (`jobs.tests`, JSON), passes and failures alike, so the
  history shows how a suite grew. A result given back for the same files carries its counts.
- **Not covered:** GitHub runs (GitHub has their output), and a runner mulebox does not know
  (it prints nothing it can read, so it is not checked, as with `tests: false`). A test report
  file (JUnit XML) can be added later if such a runner turns up.
- **Dashboard:** counts on a finished job's row and page, option B of design-system/tests/, the
  user's pick (1.35.0; interfaces-m2.md): a quiet number, a line in words when the count failed
  the job or a drop was allowed, and on the page a strip and a Tests panel.

## One job across slots (M24.5, the user's decisions, 2026-12-01)

A long test suite holds one slot while others sit free. With shards, a job is split into named
groups that run side by side, on free slots of one node or on several nodes, and come back as
one result. The user's decisions: named groups, a folder of its own per extra shard on a node,
and every shard run to its end when one fails. The rest is proposed here and built as written.

- **Declared per job.** `shards:` in a job's mapping, a name for each group and its command,
  which takes the place of `run`:

  ```yaml
  jobs:
    test:
      shards:
        unit: pytest tests/unit
        api: pytest tests/api
        e2e: npx playwright test
  ```

  Names are 1 to 20 lowercase letters, digits and `-`; 2 to 16 shards. Everything else of the
  job (setup, install, compose, ports, size, tests, keep, stuck_after_min) is each shard's.
  `mulebox run` has no shards: it is one command.
- **Each shard is a job.** The dev machine sends one job per shard, named `<job>:<shard>`
  (`test:unit`), with the job's own `group` id (`grp-...`) and its `shard` name. So each shard
  waits in the line, is moved, paused, cancelled and sized like any job, the order rules see
  them as a burst of one project, and a shard's own history serves the rest unchanged: `usual`
  per shard and test counts held to the same shard's last pass. A group is never answered from
  an earlier result (1.55.0, from Sol's review): a reused job would keep its old group id, so
  the new group would miss it in `wait`, `cancel` and `fetch`. The coordinator ignores `reuse`
  on a submit with a group, for clients that still send it.
- **One shard alone.** `check <job> --shard <name>` runs a shard as a group of one in the same
  folder the group gives it, so a `--from-stage` rerun reads the files its kept containers mount.
- **What the dev machine sees.** A shard's notices (its place in line, a check-in, a stuck
  warning, a lost connection) are printed as they come, named after the shard; its log is held
  and printed in one block when it ends. The group's exit code is judged from the shards'
  results, not their numbers, so a command that itself exits 5 or 8 still counts as its own
  failure. Against a coordinator older than groups, `--detach` prints the jobs' ids, as there
  is no group to come back to.
- **One upload.** The first shard uploads the snapshot as a job does, and it becomes the
  project's base; the others go through the delta path (Job lifecycle), which finds every file
  in that base and sends next to nothing. No new field, so an older coordinator works the same.
- **A folder per extra shard.** On a node, the first shard in the file's order uses the
  branch's folder; any other uses `trees/<branch>@<shard>` beside it, kept, slimmed and removed
  with its branch like the branch's own (Disk use and cleanup on its own). The one-job-per-branch
  rule becomes one job per folder, so the shards of a branch run at once on one node, while a
  plain job of that branch still waits for the first shard's folder. A worker older than this
  knows no shard folders, so the coordinator gives it the first shard only.
- **Every shard runs to its end.** A failed shard stops nothing; Ctrl-C and `mulebox cancel
  <group>` stop all of them. The group's outcome is the worst of its shards: failed (the first
  failed shard's exit code, in the file's order) over test proof (8), timed out (124), stuck
  (76), interrupted (75), could not start (5), cancelled (130); all passed gives 0.
- **What the agent sees.** `check` follows every shard; it prints one line as each shard
  starts and ends (`shard api passed in 1m 02s, 1 of 3 left`), and each shard's log in one
  block as that shard ends, under a heading, so logs do not interleave. At the end: a line per
  shard with its outcome, time and test count, the summed counts, then the summary of each
  failed shard. `--json` gives one end object with `shards` (name, job id, outcome, exit code,
  duration, tests, summary). `--detach` prints the group id; `wait`, `status`, `logs` and
  `cancel` take a group id as well as a job id. `mulebox check test --shard api` runs one shard
  alone, as a plain job named `test:api`, for working on one failure.
- **Placement.** Shards are ordinary jobs, so a node takes as many as it has free slots and
  room, and `--on` sends them all to one node. No shard waits for the others to start: a group
  that gets one slot runs its shards one after another, which costs nothing over a plain job.
- **Not with shards (v1).** `--take`, `--from-stage` and `warm`: refused with a message;
  `mulebox check test --shard <name>` covers each case for one shard. `github_status` posts one
  status for the group, from its outcome. Kept files are each shard's: `mulebox fetch <group>`
  puts each in `.mulebox/files/<group>/<shard>/`.
- **Dashboard.** Shards show as jobs named `test:unit`, with no change. A group's own view
  (one card for its shards) follows from mockups.
- **Older parts.** A client older than this sends no shards. A coordinator older than this
  ignores `group` and `shard`, so the shards of one branch wait for each other's folder and run
  one after another: the client sees no `group` echoed and says so once. A worker: above.

## Results an agent need not repeat

A job is the same job when the project, the job's name, the exact files, uncommitted changes
included (`fingerprint`), and argv, setup, install, toolchain, env and the test policy are the same. `mulebox check` on the
same job gets the result of the last 24 hours (a failure only from the mulebox running now), or joins it if it is queued or running, and `--again`
forces a run. Only a job that really ran counts, in full: not a pass let through with
`--fewer-tests`, nor a `--from-stage` rerun. The latest run with a verdict decides, so a pass is
never given back past a later failure of the same files, even one from an older mulebox, which
runs again instead (M34.1). A finished job whose result reached nobody is told once, at the
project's next command (`jobs.told_at`).

## Agent contract

`mulebox contract` tells an agent how a project builds, tests and uses git through mulebox.
It is generated from `.mulebox.yml` and from the tables the code itself uses, so there is
no file to keep in step, and it needs no network, so its rules are readable when the build
machine is down. Text by default; `--json` has stable keys and a `schema` number, raised
when a key is removed or changes meaning, and when the skill has to teach something new.
Exit 0 outside a project; a broken `.mulebox.yml` exits 2 rather than hiding the mistake.

The skill ships in the package and says which schema it was written for, so an agent finds out
that its copy is behind and runs `mulebox skill update`.

## What mulebox costs an agent (the owner's ask, 2026-12-25)

Why. An agent's session sends everything it has read again with each request. Measured on a real
account over 24 hours (39 million weighted tokens, 243,000 tokens of context on average), mulebox was
about 7% of it: the skill's text 3.75% (44 KB, about 11,500 tokens, given back after every
compaction), requests that only asked mulebox something 1.9% (mostly `status` while a `wait` ran,
and sleep loops), and what 235 commands printed 1.45% (a `queue` or a `status` about 1,000 tokens
each, a `contract` about 2,000). A run took three requests, `check --detach`, `wait`, `status`, where
one does. The owner's limit: under 5% for all of it.

- **Rules before acting, once.** SKILL.md (8 KB at most, a test holds it) has the steps, the
  prohibitions, the one way to run and what a result means. `mulebox contract` prints those same
  sections, read from that file, after the project's facts. So a project whose own rules say to run
  the contract needs no skill loaded; Claude Code counts every request of a turn to a loaded skill.
- **The rest when it comes up.** `mulebox guide <topic>`, one file a topic (6 KB at most) in
  `mulebox/client/skill/guide/`, printed with no network; `mulebox guide <code>` explains an error
  code. `mulebox contract --full` and `--json` keep every fact.
- **One way to run**: `mulebox check`, attached, in the background. Its last lines answer alone:
  the result, the tests, the failures, the stage, an earlier result given back (with why it
  failed), and what next. No line suggests a second request.
- **Less when nobody watches.** `queue` and `status` not on a terminal leave out finished jobs, stage
  rows, usage and the dashboard's address (`--full` has them), and `check` its progress lines.
- **A session hears what is new by itself** (client/session_rules.py). Agents loaded the skill in
  every session because running ones kept old habits after an upgrade. The dev machine now keeps,
  per agent session (client/actor.py), the contract schema it last read, in
  `~/.mulebox/sessions.json` (30 days). A job command ends with one line on stderr when the session
  never read the contract, once, or read an older schema, again after 30 minutes if it still did
  not. `mulebox contract --new` prints a line per schema since (client/contract_news.py; a test
  fails when the schema rises without one). The line comes last, as an agent reads the end of a
  job's output, and never on stdout. A person has no session and hears nothing.
- **An older mulebox than the node's** is said the same way, for the user, with the upgrade command:
  the node says its version (`node_version`) with a submit's reply and a project's news.
- **A subagent** has its parent's session id, and `CLAUDE_CODE_CHILD_SESSION` is 1 in every command
  Claude Code runs, so the two cannot be told apart. The project's rule tells it to read the
  contract itself.

## Agent feedback

`mulebox feedback draft` turns what mulebox could not handle into a GitHub issue draft, and
`mulebox feedback post <file>` sends it. mulebox will be public, and the projects using it
may be private, so:

- **Two steps.** `draft` only prints; nothing leaves the machine. An agent shows the draft
  to its user and posts only with their approval. `post` is off until `feedback_repo` is set. Every
  project posts, a client's too (1.74.0 dropped `feedback_off`, which refused some projects
  outright): the names that would identify it are refused in the text instead.
- **Enough to trace.** A draft holds the summary, the mulebox version, the operating system
  and, for every job id given, the id, its result, stages and the mulebox that ran it, plus log
  lines picked by pattern or from the end when asked. Job ids identify nobody and are how the
  people running mulebox look a job up. Never a project, branch or machine name.
- **Scrubbed.** Secrets, then every name known locally and from the coordinator, including
  other projects' (also inside longer words such as an env name), then home folders, email and
  IP addresses, user@host targets and links (`common/anonymize.py`). Kept, as they identify
  nobody: loopback addresses, links to public package registries and toolchain sites, and
  `package@version`. Private code and business text cannot be recognised: the procedure
  (`mulebox feedback guide`, client/feedback_guide.py) has the agent read the draft for them.
- **Checked again.** `post` refuses a file the scrub would still change, so what was
  reviewed is what is sent, and details added by hand are caught when they match a rule. The
  refusal names each line and the kind of thing found, never the value.
- **One skill.** The procedure is printed by the CLI, not a second skill: the `mulebox` skill
  is already loaded when something goes wrong, and the guide cannot fall behind the tool.
- **Logs on request only.** The scrub cannot recognise a private file name or line of code
  it has no name for, so `--log` is a choice, and reading the draft is a real step.
- **No screenshots.** They cannot be scrubbed, and `gh issue create` cannot attach them.

## Results on GitHub (M24.6, 2026-11-12)

A pass on a node counts on GitHub too, as a commit status, so a pull request shows it and branch
protection can require it. Opt-in per project, `github_status: true` in `.mulebox.yml`
(`client/github_status.py`):
- **Only on a pushed commit, exactly.** Before the job is sent, the dev machine checks that the
  worktree is clean (no change, no untracked file) and that a remote-tracking branch holds HEAD.
  After the job, the status goes only if the snapshot itself was exactly that commit's files (A
  pass that can be trusted, M34.1): a file changed or a commit made between the question and the
  snapshot posts nothing, and `check` says so. Anything else posts nothing and says why.
- **From the dev machine, not the node.** Its own `gh` posts `repos/{owner}/{repo}/statuses/<sha>`
  after the job ends, so the node holds no GitHub token and nothing reaches in to it.
- **One status per job**, context `mulebox/<job>`: `success` on exit 0, `error` when the job gave no
  verdict (could not start, cancelled, interrupted, stopped, mulebox's own errors), else `failure`.
  A result given back for the same files (Results an agent need not repeat) is posted the same way.
- **Not with `--detach`**: nothing is left on the dev machine to post at the end. Posting from a later
  `mulebox wait` was left out for now: `wait` does not know the commit.
- A commit status, not a check run: check runs can only be made by a GitHub App, which mulebox
  does not have. Who set the status is the account `gh` is signed in as.

## One full gate per change set (M34, the owner's decision 2026-12-12)

Why. On the real node, every change ran its full suite two or three times: the agent's `mulebox
check` (sometimes several), a pre-commit job, then GitHub CI on the same node through mulebox's
runners. In the week to 2026-12-12, CI took about 3,000 of the node's 5,900 running minutes, and
at least 300 minutes of it repeated a check an agent had already passed on the same commit (a
floor: an agent usually checks before committing, so most repeats do not match by commit).
mulebox itself became the bottleneck, with 30-50 minute waits for 7 agents on one node.

The owner's workflow, for every project that turns it on (asked of Fable, Astra and Sol; all
agreed it is safe on the conditions below):
1. While coding, an agent runs only the tests its change touches. It never reports that as a
   pass.
2. Ready branches (two or three to start with, as one bad branch costs a whole gate) are merged
   into one train branch, committed, and get one full `mulebox check`, on the code as it will land
   on main. A failure points at the branch to fix or drop; when it does not (two branches that
   pass alone can fail together), the train is split in half until it does.
3. The train is pushed. GitHub CI's first job asks mulebox, on the node, whether exactly these
   files already passed the full gate. Yes: the CI jobs equal to that gate are skipped. No, or any
   doubt or error: CI runs as before.

### A pass that can be trusted
- Bound to the files that ran: while the archive is written (client/snapshot.py), each file's git
  blob id is computed beside its sha256 (client/git_tree.py), and the entries (path, executable bit
  or link, blob id, `ignore_changes` paths included) are compared with the tree of the commit read
  before the snapshot, through the same excludes. The job keeps `commit` (that commit, or "" when
  any file differs, is untracked or is missing), `tree` (the sha256 over `path NUL git mode NUL
  blob id` lines, `ignore_changes` left out, so a checkout with another umask gives the same) and
  `left_out` (the commit's entries not sent: tracked files the excludes leave out, links pointing
  outside, submodules), in `jobs.git_commit`, `git_tree` and `left_out` (schema 41), and in
  `status` and the result as `commit`, `tree`, `left_out`. A GitHub status goes only to the
  commit the snapshot was exactly. Built 1.112.0.
- Bound to the recipe: command, install, setup, toolchain, env and test policy, from the committed
  `.mulebox.yml` (`reuse.earlier` matches all six since 1.112.0).
- Never from a partial run: a `--fewer-tests` pass is not given back to an ordinary submit, nor a
  `--from-stage` rerun (`reuse.earlier`, built 1.112.0); a lone shard never counts (M34.4), and a
  failure recorded for the same files answers "no". At most 24 hours old.
- Any doubt (a tracked file left out, an unreadable entry, a filter such as LFS) means "not a
  pass", never a guess.

### Testing only what changed
The dev machine works out the change: the files that differ from the merge base with the default
branch, uncommitted and untracked files included, through the same excludes. The node cannot: its
git history holds only mulebox's own job commits. The project names the command that selects
tests; mulebox never reads an import graph:

```yaml
jobs:
  check: pnpm check
  related:
    narrows: check
    run: pnpm -s exec vitest related --run {files}
    full_when: [vitest.config.*, tests/setup/**, migrations/**]
    base: develop   # optional
```

`mulebox check related` fills `{files}` with the changed paths. It runs the full `narrows` job
instead, saying why, when a path matches `full_when` or mulebox's own list (lockfiles, package
manifests, `.mulebox.yml`, compose files, tsconfig), when a file was deleted, when the list is
longer than about 300 files, or when there is no merge base. An empty selection runs nothing and
says so. The run is marked `scope: related`: it posts no GitHub status, is never reused, never
sets the test-count baseline, and has its own line in Statistics. Against a node that does not
announce the feature, the client runs the full job, never a narrowed one under its name.

Built 1.114.0 (common/related_jobs.py, client/related.py, client/related_run.py): `jobs.scope`
(schema 42), echoed in the submit reply, which is the announcement: a node that does not echo it
has the job cancelled before its upload and the full job runs. A related run is not held to the
full job's test count. Since 1.120.1 a related run whose runner ran none ends passed with the
verdict `unreached` (no test reaches the changed files, its end line says so), as a change to a
migration, a `.md` or a `.css` reaches no test and is no failure; an ordinary job that ran none
still fails, vitest's `No test files found` and `No affected test files found` read as none ran. Renames count as deletes; Dockerfiles and toolchain
pins join mulebox's own list. The Statistics line comes with M34.6.

Since 1.120.0, from a project whose pull requests target another branch (a real report: every
related run there fell back to the full job, as the branch differed from the default one in 145
files, its lockfiles among them): `base:` on the related job names the branch the change is
counted from (`origin/<base>`, else a local branch of that name; a branch name only, never an
option to git). And a `package.json` or npm lockfile (`package-lock.json`, `npm-shrinkwrap.json`)
that differs from the merge base only in its `version` (the lockfile's own entry under `packages`
too) is left out of the change (client/version_bump.py), as most projects bump it on every pull
request and it reaches no test; any other change to the file still runs the full job.

Since 1.188.0 the change is counted from the branch's last full run (M34.10). In 12 days one project ran 209
full checks, 62 of them within 30 minutes of a failed one, and 9 related runs in the same weeks. The reason: of 30 days of
merged changes, 47% (another project: 55%) touch a path that can reach every test, and counted from the
merge base such a path sent every later related run of that branch to the full job. Now the dev machine
keeps, per job and branch, what each full run of a narrowed job sent: paths, modes and git object ids, no
content, the newest three, 30 days at most, in `~/.mulebox/full-runs` (client/full_runs.py). The dev
machine, as about half the full checks run on files that are no commit and the node keeps no list
of them. `check related` asks the node how those runs ended and takes the newest that passed, or failed
after some of its tests ran; the files that differ from it go through the rules above
(`related.since_run`), `ignore_changes` left out. With no such run it counts from the merge base. It
says which: `3 changed files since the full check job-..., which failed`. Counted from a failed run it
runs what the fix reaches, not each test that failed, and it is still never a pass of the full job. A
full check that failed on its tests ends with the related job to run after the fix.

### CI asks the node
A small first job in the project's workflow runs on the node's runner and runs `mulebox passed
<job>`: it fingerprints the checkout the git way (content and executable bit, as above), asks the
coordinator, and answers yes only for a full, verified pass of the same files and recipe. It never
waits for a slot: the coordinator gives it the quick place from its first run (today the quick
lane needs three past runs under a minute, the quick order mode, and no boost, hold or pause on
the node). The heavy jobs that equal the gate are skipped by a job-level condition; a final job
confirms that either a verified pass or the full run succeeded, as GitHub counts a skipped job as
passed. Jobs the gate does not cover (migrations against a real database, another OS, end-to-end,
deploy) always run. A pull request checks out the train merged with today's main, so a moved main
gives other files and the answer "no". With the node off nothing runs, as today, since the
runners are the node's.

Built 1.115.0 (coordinator/passed.py, gate_answers.py, client/checkout_tree.py,
passed_commands.py): `mulebox passed [job]` fingerprints the checkout by the snapshot's own walk
(so excludes and links left out match), says no without asking when the checkout is not exactly
its commit or the commit has files a job would not get, and asks with the recipe `check` would
send. The node answers yes only for the latest-finished run of the same tree and recipe, full
and verified (no related, from-stage, fewer-tests or shard run; `left_out` 0 from a client that
said), within 24 hours; each answer is kept in `gate_answers` (schema 43) with the run's URL. The
command writes `passed=true|false` to `$GITHUB_OUTPUT` and exits 0 whatever the answer. Allowed
to the owner, LAN devices and workers (a CI job on the node's runner); not from away.

History and the job page say what the node answered a run (M33.14, coordinator/smart_answers.py).
A run's jobs and attempts share one URL, and a job of the run may run on a runner this node does
not reserve, so neither the URL nor the time says which row asked. The question names the
reservation key of the job that asks (common/run_keys.py): a host runner's `mulebox passed` from
GitHub's own values, an isolated runner's from the node itself, which adds the round's key after
reading the question (the job cannot name one). The coordinator keeps, as `gate_answers.asked_by`,
the row of that key when it is a runner of the same URL holding its slot now (on the asking
worker, when a worker asks), else "" and the answer is shown nowhere. An answer from an older
mulebox, which named no key, is shown only when this node ever had exactly one runner row of its
URL; with two or more nothing is said rather than a guess.

Found 2026-12-15 on the node with the drill repository's real pull request: the job could not
find `mulebox` (the runner's PATH is the one it was configured with) and, once found, asked
through a dev machine's client config, which a node lacks. Fixed 1.122.5: the started hook, once
the job is let in, adds `~/.mulebox/bin` to `$GITHUB_PATH` (the runner hands hooks the job's
file commands), and `passed` asks through the node's own link (worker/commands.py `open_link`,
the worker role being allowed `passed`) when there is no client config. The workflow's heavy job
takes `!cancelled()`, so a gate job that fails still runs it. An isolated runner's container has
no mulebox and no way to the node: its question goes through the place's own channel (Asking
from an isolated runner, below).

The question job is recognised by its id, `mulebox-gate` (the owner's decision, 2026-12-13;
coordinator/gate_job.py): its run's slot takes its node's quick place from its first run,
whatever the order mode and however many jobs wait, unless the node drains, holds slots or
installs an upgrade, or the place is taken.

No watch-only phase (the owner's decision, 2026-12-13): smart CI skips at once. The node's
default and each project's own setting (Smart or standard, below) decide; a project's own wins,
either way. docs/agents.md, CI asks the node, has the workflow jobs (the question, the heavy
job's condition, a last confirming job); mulebox never edits a workflow, and `mulebox gate
status` says whether the workflow asks.

### Why a CI step was skipped (M34.8, the owner's pick 2026-12-16)
Picture: design-system/m34/skipped-why.html, option C, card variant 1 and History's time saved.
A run's page puts each of the node's answers under the step that asked it (what was asked, what
the node said with the job, when it passed and how long it took, and what followed), each step
an answer skipped says "Skipped: passed on the node" with its usual time, the card of a run whose
answer skipped steps says "Tests skipped: passed on the node in job X", and History's Took cell
adds "saved about 6m" (the full job's usual length at the yes, `usual_s`).

Rule: nothing is claimed that is not proven; when unsure, a plain "Skipped" and no "So". Astra's
review (2026-12-16) moved the proof from the page to the node, so the job page, the card,
History and the job's line say the same thing, and the log carries nothing new.

What the runner writes, seen in its diaries on the node (2026-12-12 and 2026-12-15): the job's
message first, whose `steps` array gives each step's `contextName` (its `id:`) and a script
step's text; each step's `if:` as written (`Evaluating: <expression>`, then `Expanded:` with its
values, `Result:`), `Skipping step due to condition evaluation.` for a step skipped on it, and,
as a step that ran ends, a telemetry block with its `stage`, `stepId` (the GUID the job's
message gives the step as `id`) and `stepContextName`. The worker keeps with each step row
(runners/ci_steps.py, ci_plan.py, ci_telemetry.py, live_log.py) its `step_id`, only from a block
at stage `Main` whose `stepId` is a top-level step of that name (a composite action's inner steps
have GUIDs the message does not list), `asks` (its script runs `mulebox passed` as a command,
shell comments left out), the `condition` it was skipped on, never the expanded values, and
`skipped_on`, below; a condition over 2000 characters keeps its start and end. A message of any other shape is unknown,
never an error. The coordinator keeps them in `ci_steps`
(schema 49, `skipped_on` 53; an older worker sends none, an older coordinator ignores them).

The proof (coordinator/skip_proof.py), from the skipped step:
- its condition is `&&` terms (no `||`), exactly one of them `steps.<id>.outputs.passed !=
  'true'` or `== 'false'` (either side). `!steps.<id>.outputs.passed` does not count: the output
  is the text "true" or "false", both true;
- that term alone was false. Real workflows have further terms, such as
  `steps.scope.outputs.docs_only != 'true'`, and the text cannot say which of them skipped the
  step (so for the first 57 real skips nothing was said). The diary can: `Expanded:` is the same
  condition with the values the runner used, `(true && ('false' != 'true') && ('true' !=
  'true'))`, and a term after the first false one stays an expression, as it was never read. The
  worker compares the two (common/ci_condition.py) and sends `skipped_on`, the `<id>`, only when
  the answer's term was false on `'true'` and every other term had its values and was true:
  `true`, `!false`, or two quoted texts compared. Anything else is unknown: a number, a value of
  several lines, a secret's `***`. It must also have been true on a no: with another term that
  reads the answer or its step, or `steps` in a way that is not plainly another step's, nothing
  is claimed. When the values do not show it the worker sends "", and the coordinator claims
  nothing. Only from an older worker, which sends no word, may the text prove it: every other
  term is `success()`, `!cancelled()`, `!failure()` or `always()`;
- a value is anyone's text (a branch's name, a step's output), so it never passes for a line of
  the diary (runners/ci_evaluated.py): the patterns hold to the line's own start, and a value of
  several lines is taken whole, to the line that closes its quote. A condition longer or deeper
  than GitHub takes (21,000 characters, 50 brackets) is refused before it is read;
- exactly one earlier step has that `<id>`, and it ran (not skipped) while the node got the
  question (`asked_at` within its times, to the diary's second); the last answer in its window
  (its output is its last) was yes; that step is the answer's `asked_in`;
- without `skipped_on`, no step anywhere before the skipped one failed or was cancelled (a step
  that asks on `always()` after a failure proves nothing: `success()` alone skipped what
  follows). With it, the values have shown that `success()` held.

An answer with nothing proven is placed only on the one step in its window, not the runner's own
Set up, Post or Complete steps, whose script runs `mulebox passed`; names and times alone never
place it, and it stands above the list (also when the log has no steps yet).

Each answer then has `asked_in` and `skipped`, steps named by `name` and `started_at` (the
diary's second): the page keeps only the last 1 MiB of a log, where a name's place among
namesakes shifts, but a step's start does not. Two steps of one name in one second are named by
neither. "So" is said only with proven skips:
the steps and the time saved. A no, and a yes with nothing proven, have no "So": what a
workflow does with the answer elsewhere is not known here. The documented workflow's gate job
of its own (docs/agents.md) is such a yes: GitHub skips the heavy job, which never comes to the
node, and saying so would need GitHub's own list of the run's jobs, which mulebox does not read
yet. The card then says "The node said these files passed in job X", History's Kind cell "The
node said yes: passed in job X", and no time saved is shown. A no says only what the node said
("The node said no: the node had no pass of these files"), never that the steps then ran.

### Asking from an isolated runner (M34.4, design note 2026-12-15)
Why. A repository whose CI runs on isolated runners (design.md, Runners for public repositories:
one sealed container per GitHub job), mulebox's own among them, cannot ask today. The question
job runs `mulebox passed`, which needs the mulebox client and a way to the coordinator. The
container has neither, on purpose: it holds code from a pull request. It gets only the place's
`hooks` folder (read-only), its round's own `io` and `_diag` folders and a tool cache volume, no
Docker socket, no capability and no key; its network is a bridge of its own, kept from the
node's dashboard by the firewall LAN mode sets (place_container.py). On the drill repository the
question worked because that runner was a host runner, not a sealed one. The owner's ask
(2026-12-15): let a sealed job ask this one question, without weakening the seal.

What a lying container could win. Little that it does not have already. The guard (guard.py)
lets into a sealed runner no pull request from a fork, and a public repository's runner admits
only its registered accounts; a person who can push a branch can already edit the workflow in
the pull request to skip the tests. So the answer is advisory: it decides whether CI's heavy job
runs, as the workflow file does, and is never proof of anything outside that run. It must be
right for honest jobs; it need not be proof against the container. What the channel must
guarantee is the rest: the question is about this repository's project only, does nothing but
ask, cannot block or flood the node, and reads nothing of other projects.

The options:
- A. The place's own file channel (recommended). Every round already has its own `io-<id>`
  folder, which the started hook uses to ask the guard and wait for its slot (place_bridge.py).
  The question goes the same way. Nothing new listens anywhere, and the folder belongs to this
  round only.
- B. A small endpoint on the `mulebox-isolated` network that only answers the question. Rejected:
  a new listener reachable by pull request code, for no gain over A.
- C. The node's link (a worker key) inside the container. Rejected: a key in untrusted code
  speaks for the node.
- D. The node works the answer out by itself from GitHub, through the API's tree of the commit
  the job checks out, with no word from the container. Not now: it needs a token able to read the
  repository (not every owner has one, see M16.12's `once`), GitHub truncates trees over 100,000
  entries, and the answer is advisory anyway. A later hardening if sealed runners are ever opened
  to people without push access.

A, in detail (Astra's review taken in: the container computes the question with mulebox's own
code, so the answer is the one a host runner gets, and the node only checks and forwards it):
1. The node writes into the place's `hooks` folder, read-only to the container, a small helper:
   mulebox's own package with the pure-Python dependencies the question needs, and a `bin/mulebox`
   that knows one command, `passed`. It is rebuilt from the node's own mulebox at each start, as
   the hook scripts are, so it is never a second copy of the code; the image check proves it
   imports under the container's `python3` (a version too old answers no, saying so).
2. The started hook, once the job is let in, adds the helper's `bin` to `$GITHUB_PATH`, as the
   host hook adds `~/.mulebox/bin` (1.122.5), so the workflow step `mulebox passed <job>` is the
   same on host and sealed runners.
3. In the container, `mulebox passed <job>` does what it does on a host (checkout_tree.py,
   passed_commands.py): the snapshot's own walk over the real files and their bytes (so LFS,
   filters, line endings and modes count as there), the excludes, `left_out` (tracked files left
   out, links pointing outside, submodules, which say no), `ignore_changes`, the recipe from the
   project's config (`load_project_config`, `for_job`, `job_request`, `job_env`; a narrowing job
   refused). Only the last step differs: instead of a link, it writes the ordinary `passed`
   request to `io/passed-<n>.json` (atomically) and waits up to 30 s for its answer. The commit
   is the one checked out, as on a host; no rule about `GITHUB_SHA`.
4. The node's side of the round (place_bridge.py) answers only:
   - in a round whose job was admitted as `mulebox-gate` (the `GITHUB_JOB` the started hook
     handed over before any step ran), kept with every other admission fact in node-only state,
     never re-read from the `io` folder, which the job can rewrite after admission;
   - after a handover (place_handover.py), only when the worker before left word that the job had no
     answer yet (After an upgrade, below); before 1.184.4 a round taken over answered no question;
   - for the place's project: the mapping from runner to project name the owner already sets
     for a runner's package caches (`mulebox runner caches <name> --project <project>`, kept in
     the runner's metadata), as runner metadata holds the repository, such as
     `example/example-app`, while the agents' records use the project's name. The question's
     `project` must equal it, else no; a runner with no project named answers no, saying that
     command;
   - read through common/safefile.py: non-blocking, a regular file only, never through a link,
     `limit + 1` bytes read so an overflow is seen, JSON of a bounded depth and size, the fields
     the `passed` request has and no others;
   - then it sends that request through the node's own link, as a host runner's question goes,
     with the round's reservation key added by the node (M33.14), and records the answer in
     `gate_answers` as today (nothing for a project set to standard).
5. The answer file, written atomically, holds only `passed` and the reason, nothing of other
   runs. The script writes `passed=true|false` to `$GITHUB_OUTPUT` and exits 0 whatever
   happened: any doubt or timeout is "no", and CI runs as before.

Caps, per round: 4 question files looked at, counted as they are read whether valid or not (an
invalid one is answered no once and never read again), 64 KiB a question, one at a time, and 30 s
of the node's time each. Questions are read only while the round's container runs; the `io`
folder goes with the round.

The quick place (gate_job.py) works the same on a sealed runner, as its slot comes through the
same reservation as a host runner's (place_bridge.handle calls hooks.started): to be seen on the
node, not assumed.

Done when (M34.4's own, on mulebox itself): mulebox's workflow has the question job and the
heavy job's condition; on a real pull request after a full `mulebox check` of the branch, the
question answers yes in seconds on a sealed runner, the heavy job is skipped and the pull request
is green; after main moves with a change that alters the merged files, it answers no and the
heavy job runs. And, with tests: a question for another project answers no; a FIFO, a link or an
oversized question file is refused without blocking; a fifth file gets no answer; a question in
a round not admitted as `mulebox-gate`, or let in before a handover, gets no answer; the helper's answer
equals a host checkout's for the same files, LFS, a link outside and an excluded tracked file
among them.

Built 1.130.0, with tests: common/gate_files.py (names and limits of the channel),
runners/gate_helper.py (the helper, rebuilt only when mulebox's files or version change; 210
files, about 1.2 MB, PyYAML's Python part with no compiled module), client/passed_sealed.py (the
container's side; passed_commands.ask takes the way to the node as a `call`), runners/
place_gate.py (the node's side, served from the round's decide thread, now
place_bridge.decide), common/safefile.read_bytes (`limit + 1` bytes, non-blocking). The runner
image's python3 is 3.12.3 (Ubuntu 24.04, runner 2.339.0), as mulebox needs. `mulebox runner
caches` on an isolated runner names the project only (its containers get no cache folder). The
helper's answer was checked against a host checkout's for a clean commit (yes) and for a link
outside plus an excluded tracked file (the same no); LFS is the same walk and was not drilled.

After an upgrade (1.184.4). The first build answered nothing in a round taken over, because the
next worker reads `io/request.json` again, and a job already let in can write to `io`: it could
delete `answer.json`, claim to be `mulebox-gate` and be let in as that. But the common case is
another one: `--when-idle` holds the slots, a gate job asks meanwhile and waits, the worker is
replaced, and the job, let in by the new one, was told nothing, so CI ran in full (17 runs of
mulebox's own in five days; one had come to an idle container 23 minutes after the upgrade, kept
because GitHub had not confirmed the delete of its runner). So a worker that leaves a container
whose job it has not answered says so: it writes `unanswered <container>` in `.mulebox-round`, in
the place's folder, which no container sees. The next worker reads that word before its own round
takes its place. While it holds, no step has run and the request is the hook's own, as in a round
never handed over, so the job may ask. The word is good for the very next worker only: every
mulebox since 1.4.0 overwrites `.mulebox-round` as its round starts and removes it as it ends, so
after an upgrade, a rollback to an older mulebox and another upgrade, where the older one may have
let the job in, nothing is left to trust. With no word (that case, a job answered, a worker killed)
there are no questions, as before. The questions' other checks (this place's project only, its own
`io`, 4 files, the coordinator's comparison of the files) are the same. A gate job let in just
before the worker stops, its question not yet answered, still gets a no after 30 s: only an upgrade
with no `--when-idle` can do that, as a gate job holds a slot. Not chosen: replacing the waiting
container, as GitHub has already given its runner the job and would not give it to another.

### Smart or standard, the owner's switch (the owner's decision, 2026-12-12)
Smart CI is the default, and standard CI (today's behaviour) is one switch away: a default for
every project in node settings on the dashboard, and per project on the dashboard or with
`mulebox gate on|off` (a project's own setting wins). The switch lives on the node, not in the
workflow: a project set to standard gets "no" to every question, so every CI job runs and nothing
is recorded, at once, with no workflow edit, commit or push. As mulebox never edits a workflow,
"default smart" means `init` and the skill offer the question step when a project is set up, and
an agent offers it once for a project already set up; the switch decides from then on. Testing
only what changed has the same switch: on by default for agents while coding, off per project for
one that wants its full suite every time.

Agents read and use the switch too. `mulebox gate status` (and `--json`, and a line in `mulebox
contract`) says whether the project is smart or standard, why (its own setting or the node's
default), whether the workflow has the question step, and what smart CI skips there. The skill
explains it in a few lines: what smart CI does, that a related run is never a pass, that the train's
full gate is what CI trusts. An agent may switch its project to standard on its own (more is
checked, never less) and says so to the user; switching to smart, or adding the question step,
it does only on the user's yes, as with a boost. Every switch is kept with who made it (agent,
dashboard, terminal), as steering is.

Built 1.116.0 for the node and the terminal (coordinator/gate_mode.py, client/gate_commands.py):
the node keeps a default (`project` "") and a setting per project, with every switch and who
made it (`gate_mode_changes`, schema 44); `passed` answers no for a standard project and records
nothing; `mulebox gate status|on|off|clear [--default] [--json]` says the mode, where it comes
from, whether a workflow under `.github/workflows` runs `mulebox passed`, and what smart CI skips
there. A related run reads the mode first and runs the full job for a
standard project; a node that cannot answer leaves related runs on. Contract 43 and the skill
say who may switch. Not yet: the dashboard's switch, in node settings and per project.

### Time saved
Statistics gain a line apart from job minutes: "CI runs not run: N, about X at their usual
length", counted only from runs GitHub reports skipped after a "yes", at that job's usual length
on the node. Waits avoided are not counted. Related runs show their own minutes beside an
estimate of the full runs they replaced, marked as an estimate.

Built 1.131.0 (coordinator/time_saved.py; on the page, option A of
design-system/m34/time-saved.html): a band under the job minutes, after a rule, with two tiles by
project, and the same lines in `mulebox stats`. Settled in the build: a yes is trusted as a skip
(the node does not ask GitHub afterwards), counted once per GitHub run and job, at the usual
length of the node job that passed, kept on the answer when it is given (`gate_answers.usual_s`),
so old days do not move (an answer from before 1.131.0 kept none and takes the usual length
today); a yes with no usual length at all is counted with no time. A related run names
the full job it stands in for (`jobs.narrows`, sent by the client); the estimate is that job's
usual length today, and a related run from an older client, or whose full job has no history, gets
none. Only the Project filter applies. The two are never summed, nor added to job minutes.

Not built: a merge queue in mulebox (trains are the project's branch), any import-graph logic,
caching results per file, skipping lint or types, small jobs slipping in beside a big one.

### One run for several branches (joined runs, design note 2026-12-25)

Only the first step is built (below): counting, and a word at submit. The owner's wish: many agents work on one project at once, each on its own branch, and
each sends the same test. When several of them wait with the same job, mulebox joins them itself:
one run on the branches merged together, and each agent gets its answer. **Decided by the owner
(2026-12-25): on by default, with a switch like smart CI's.** A train (above) is one agent holding
several finished branches; a joined run is made by the node, from branches whose agents do not know
of each other, and lands nothing.

#### What it would have saved
Four weeks of the real node were replayed (28 days to 2026-12-24, 2 slots, about 2,600 runs of named
jobs; three projects, A, B and C, hold nearly all of them). Read from the store, nothing run.

- **How often.** Grouping each job once, at the moment one of them really started, other branches of
  its project waited with the same job 105 times (about 260 runs, 1 in 10). In 54 of the 105 every
  member passed on its own.
- **By job.** A's full check: 33 groups, 9 all passed (it passes 71% of its runs, about 7 minutes).
  A's second job: 53 groups, 30 all passed (79%, 3 minutes). C's check: 11 groups, 9 all passed
  (89%, 3 minutes). B's jobs: 3 groups in four weeks, as its branches seldom wait together.
- **What agents wait behind.** Of the hours a running job stood beside a waiting agent job, 12% were
  the same job of another branch. The rest were other projects (35%), other jobs of the same project
  (28%) and GitHub runs (25%). Joining cannot touch those.

The policies, replayed on two slots with each run's real result and length. A joined run takes as
long as its slowest member; it passes only when all its members did; after a failure each runs alone.
Agents' jobs used 210 node hours and waited 132 h in the replay (188 h in truth: it leaves out
upgrades, pauses and job sizes).

| Policy | Joined runs (failed) | Node time saved | Agents' waiting saved | Answers over 5 min later |
| --- | --- | --- | --- | --- |
| Perfect foresight (the ceiling, not buildable) | 48 (0) | 3.4 h | 21 h | 0 |
| All that wait | 97 (45) | -1.6 h | -79 h | 278 |
| At most 4, each alone after a failure | 103 (47) | -2.0 h | -86 h | 286 |
| At most 4, split in halves after a failure | 126 (60) | -2.8 h | -128 h | 313 |
| Wait up to 5 min to gather, then all | 176 (67) | 0.7 h | -313 h | 954 |
| At most 4, each likely to pass (over 80%) | 39 (10) | 0.3 h | -12 h | 102 |
| At most 4, each likely to pass (over 85%) | 31 (4) | 0.9 h | 0 h | 25 |
| Two at most, each likely to pass (over 85%) | 31 (4) | 0.8 h | -1 h | 27 |
| At most 4, each likely to pass (over 90%) | 16 (3) | 0.3 h | -2 h | 25 |

- **Joining all that wait loses.** Two runs that each pass 71% of the time pass together about half
  the time, if their failures have nothing to do with each other, and a failed joined run is paid for on
  top of the runs that follow. For two jobs of one length a pair saves node time only when it passes
  more than half the time, before any delay is counted. A job that often fails loses (A's full check
  lost under every rule tried); a short job gains little; a job of some minutes that nearly always
  passes is the one that gains.
- **Waiting to gather loses most**, as every job then pays the wait and few find a partner.
- **The waiting column is fragile.** One day with 20 jobs in line makes most of it: 48 extra node
  minutes there became 65 h of waiting. If a failed joined run stopped at its first failure, "all
  that wait" would still lose 0.7 h and 40 h.
- **The 85% was picked after seeing the results.** It saves about 0.5 h in the first two weeks and 0.3 h
  in the last two, waiting about even in both; 80% and 90% are worse. So: about even, an experiment
  to be measured, never a promised saving. Allowing four in place of two changed nothing at 85%.
- **Not seen in a replay**: branches that only fail together, a failure one branch hides for another,
  and how long a merged run really takes.
- **Only telling agents** cannot be read from the store. The guess is that 1 in 10 follows, 1 in 4 at
  best: each agent holds only its own branch, often uncommitted. In the nine days since the skill
  explains trains, one job came from a branch named as a train. With no regard for how likely each is to pass, that too loses
  0.3 h to 0.9 h.
- **Merge conflicts** the store cannot tell (it keeps hashes, not files). For C the commits the
  jobs started from were merged apart, in git alone, over all its history: of 25 different pairs that
  had really waited together, 14 met in code, 7 only in the version and log files every change
  touches, and 4 merged. Joining only branches that share no changed file would leave 3 of the 25.
  Uncommitted work is not in that count. The table assumes every merge works, so its savings are too
  high.
- **A busier node changes the answer.** With the same jobs on one slot, the line never empties and
  joining pairs over 70% saves 4 to 5 node hours and hundreds of hours of waiting. Joining pays
  where the line is long, and does little where a slot is usually near.

So the rule is strict, never makes a job wait for a partner, and counts its own failures.

#### What is joined, and when
The coordinator decides as a slot frees. Nothing waits to be joined. The first job in line that may
start is the leader, and **one** other waiting job joins it when all of this holds. (Two at first: with
two it is simple to say what happened. Three or four once this node's own figures show a gain.)

- **The same work**: project, job name, command, setup, install, toolchain, env, `needs`, size and
  test policy, as a repeat is recognised today (`reuse.earlier`), the same time limits, and another branch.
- **A named job** of `.mulebox.yml`, in full. Never `mulebox run`, a related run, a shard, `--from-stage`,
  `--fewer-tests`, `--take`, `--again`, `--alone`, `--on <node>`, or files that were in a joined run before.
- **Proven to be a test**: see Side effects.
- **Likely to pass**: each member's own chance is 85% or more, from the job's last 20 runs that ended
  passed or failed, weighed towards those of a branch in the same position (its last run passed, or
  failed, or it has none). Under 10 such runs nothing is joined.
- **Files that merge** (next part), and a merged snapshot that is ready.
- **Neither paused nor boosted**, and its branch has no job running.

The joined run takes the leader's place and one slot. The member further back is answered sooner. The
leader, and every job behind it, pays when the joined run fails: they wait for its length once more.
That is the price of the rule, so a job is in at most one joined run for its files, and after a
failure the leader goes back to its own place and the other member to its own, not to the front.
Nothing starts ahead of a job whose room is kept (Job sizes), as for any other start.

**It watches itself.** When 3 of a project's last 10 joined runs of a job failed, that job is not
joined for 7 days, and `mulebox join status` says so. Failures are counted, not savings: what the members
would have taken alone is never known, only estimated.

#### How the files are merged
On the coordinator's node, before the claim, from the snapshots it already holds. The worker gets one
ordinary snapshot, so no worker needs an upgrade.

- **What the dev machine adds.** The node has no history of the project, so a new client sends with
  its snapshot: the merge base with the default branch (`related.py` finds it already; `base:` holds
  here too); for each path that differs from it, the blob id it had there, or that it was not there;
  the old text of those files that still exist now; the ids of the branch's own commits since; and the last
  500 commit ids of the default branch before the merge base. All of it goes through the snapshot's
  excludes. The old text of a deleted file is never sent, as a deleted file may be a secret taken out. It
  is kept like the snapshot, for this job only, and removed with it. Over 5 MB of old text, or without a
  merge base, none is sent and the job runs alone.
- **Against which base.** The older of the two merge bases, which must be the other's own or be in its
  list of default-branch commits. If the two branches share a commit of their own (one was built on the
  other), they are not joined: the default branch is then the wrong base, and a change one of them
  took back could return.
- **File by file**, uncommitted and untracked files included, as the snapshots hold them. Call the
  member with the older base X and the other Y. A path X did not change is taken from Y, whose files hold
  the newer default branch too. For a path X did change, Y's own list is not enough, as the default branch may
  have changed it since: the blob id of Y's file is compared with the one X says the base had. Equal
  means Y never touched it, and X's is taken; the same change on both is taken once; anything else was
  changed on both sides and is merged as text, three ways, against the old text X sent. That is `git
  merge-file` on three plain files, with no repository around it, no system or user git config and no
  attributes, so no hook, filter or merge driver of a project can run.
- **What counts as a conflict**: overlapping text, a binary, link or executable bit changed on both
  sides, deleted here and changed there (a rename is that), a file where the other has a folder, and
  any lockfile, package manifest or `.mulebox.yml` both changed, as a clean text merge of those can
  still be wrong. Then both run alone. Paths under `ignore_changes` changed on both sides are no
  conflict: the leader's copy is taken, as the project says they never need a run and `tree` leaves
  them out today too, and the answer names them.
- **In a folder of its own**: under the staging root, through the path-safety module, with the unpack
  limits of any snapshot, removed when the run ends and at the coordinator's start. On the
  node, the run has the project folder `trees/@joined`, kept warm between joined runs like a branch's;
  one joined run per project at a time. Nothing is written to any member's branch folder, and no
  branch or commit is made anywhere.
- **Made ahead, checked again at the claim.** The merge is prepared in the background once two such jobs
  wait. The claim, in its one write transaction, then reads everything again: both still waiting with the
  same snapshots, not paused, boosted, cancelled or moved to another node, their branches free, the switch
  still on. It takes both and makes one attempt with one lease, or starts the leader alone.

The joined run is a row of its own that lists its members; a member keeps its own row, id, place and
log command, marked as answered through that run.

#### What each agent is told
While it runs, in `check`, `events` and `status`:

    mulebox: joined with fix-cache, which waits with the same job: one run for both

**It passed**: exit code 0, and the end line never says "check passed" alone:

    mulebox: check passed joined with fix-cache, in 6m 40s (212 tests ran)
      this says the two together pass, not this branch alone; before you land it alone: mulebox check --alone

`--json` has the outcome `passed`, `exit` 0 and `joined`: `run` (its id), `with` (the other's branch, job
id and commit), `own_pass: false` and `ignored_from`. A job that could have been joined and was not has
`joined: null` and `not_joined`, the reason.

Exit 0 is the owner's to confirm. For it: the command did pass, on files that hold all of the agent's
change, and any other number reads as a failure to every script and agent. Against it (Astra): `mulebox
check && git push` goes on with a branch that may fail alone. Smart CI then says no and CI runs in
full, so it is caught there, in a project whose CI runs that job. A project with no such CI should land
nothing without `--alone`, which the end line and the skill say.

**It failed**: no agent gets a failure from it. Each member goes back to its own place and runs alone,
and only that run gives its result and exit code:

    mulebox: the joined run failed (3 tests); that does not say whose change it is. Yours now runs alone, 2nd in line

`mulebox logs <job>` shows its own run; the joined log stays readable by the run's id.

- **Alone, not split.** With two there is nothing to split; with more, halves lost more than running each
  alone in the replay.
- **Whose failure** is said only by the runs alone. If one fails alone, its agent gets that failure as
  today. If both pass alone, each is told once: "together these branches failed, each alone passed: they
  may not go together, or a test is flaky", with the failed tests' names, and nobody is blamed. If one
  fails alone, that too may be a flaky test, so it reads as any failure does today, with no word about the
  other branch. In the four weeks 29 sets of files both passed and failed, so this will happen
  without a real clash.
- **A joined run that never started** (exit 5), got stuck (76) or lost tests (8) counts as failed here:
  each member runs alone. A crash is told apart (below).

#### What a joined pass is worth
It proves one thing: these files together pass this job. A branch can fail alone and pass joined, when
another member brings the fix or a newer default branch, so it is not the branch's own pass:

- A member's row says that a joined run answered it, and **every place that takes a pass as proof leaves
  such a row out**: `mulebox passed` and smart CI (which say "passed only joined with ..."), a repeat
  (`reuse.earlier`), the test-count baseline, the `usual` length, the pass chance above, a GitHub status.
  One shared test for it, so none is forgotten.
- A repeat may attach to a job still in line (`reuse.earlier`). When the one who asks cannot take a joined
  answer (`--alone`, an older client, the final check below), it attaches only to a job marked to run
  alone, or marks a waiting one so.
- **Still sound:** the merged files have a `tree` of their own (M34.1). When every member was exactly
  a commit with nothing left out, the joined run is a full pass of that tree, worked out from the merged
  snapshot that really ran and held to every rule of a pass that can be trusted. If those branches land
  together and CI checks out exactly those files, smart CI may answer yes, naming the joined run.
- **The final check is left alone.** A clean, committed job of a project with `github_status: true`,
  or whose CI asked about this job in the last 30 days, is not joined: a pass of its own spares a whole
  CI run, which is worth more than the join.
- Tests: the joined run must run at least as many as the last pass of each member's branch and of
  the default branch, else it failed. That is a check on lost tests, not a proof.

#### Side effects
A job that deploys, publishes or writes to a shared database must never be joined: it would ship a mix
nobody wrote. mulebox cannot see what a script does, so these signs only rule jobs out; none proves a job
harmless:

- Its last 5 passed runs did not all print a test runner's summary (test_counts.py). A deploy, build or
  lint job prints none and is never joined.
- Its name or command holds `deploy`, `publish`, `release`, `push`, `upload`, `migrate`, `seed` or `sync`.
- It names `keep:` files. A report or screenshot of the mix would be taken for the branch's own.
- `join: false` on the job in `.mulebox.yml`, the project's own exception. There is no `join: true`:
  nothing forces a job past these rules.

What is left is a test script that also ships something under a harmless name (`pytest && ./finish.sh`).
Such a job already does it today from every unfinished branch, each time an agent checks; joined, it
would do it from a mix. The skill has an agent that sets up or changes a job look for that and set
`join: false`. Astra would join only jobs a person marked as safe; that gives up "decides by
itself", so it is weighed and left to the owner.

#### Everything else a job can do
- **Cancel.** A waiting member leaves. While the joined run runs, a cancel ends that agent's job
  (130) and the run goes on for the other; when both cancel, it stops.
- **Boost, first, priority.** A boosted job runs alone. Boosting a member of a running joined run
  boosts that run, and the answer says so; it counts as one boost of that member's project. Order
  rules and moves by hand decide who leads and nothing else.
- **Pause.** A paused job, or one of a paused project, is not joined. A pause does not stop what runs.
- **Time.** Check-ins and the stuck question go to every member; one "it is fine" is enough, a
  "stop it" is a cancel by that agent alone.
- **Isolation.** The same `needs` means the same isolation. Only jobs sent from home with the owner's
  own access are joined, never one from a device or from away: its agent would read the other's
  log. Nor does a joined run go to a far node.
- **Compose projects** work as today: the run has its own Compose project name, volumes and ports.
- **Several nodes.** One node takes the joined run, and it must be one both members could run on. If
  another node has a free slot for a waiting job, that job goes there and is not joined.
- **A crash or power cut** ends the joined run and both members `interrupted` (75), as any job today:
  "run it again once", and that run is alone. Putting them back in line by themselves could run a job
  twice, or the same crashing pair for ever.
- **Counting.** Node minutes count the joined run once. Waits and history keep each member's row, its
  length shown as the joined run's.

**Older parts.** A client says in its submit that it understands joined answers; one that does not is
never joined, as it would print a plain "passed". A new client on an older node sees no `join` in the
reply and works as today. While a joined run runs, its members are stored as running under its lease, so a coordinator put back by a failed upgrade never
starts them a second time: their lease ends and they are `interrupted`.

#### The switch, like smart CI's
On by default. A default for every project and each project's own setting, which wins, kept on the node
and in force at once, with no edit to the project (the way of `gate_mode.py`, in tables of its own).

- **Dashboard**: Settings, a "Joined runs" category: every project's default (Joined or Separate) and
  each project's own (Default, Joined, Separate), with the recent switches and who made them.
- **CLI**: `mulebox join status|on|off|clear [--default] [--json]`; `status` says the setting, where
  it comes from, which jobs qualify and, for the others, why not. A line in `mulebox contract` too.
- **Who**: every project's default is the owner's alone (`join.owner_only`). An agent may switch its
  own project off by itself (more is run, never less) and tells the user; on only on the user's yes.
  Every switch is kept with who made it and from where, as `gate_mode_changes` does.
- **Switched off**: waiting jobs start alone from the next free slot. A joined run already
  running goes on and answers its members, as stopping it would throw their time away; if it fails,
  they run alone as always. **Switched on**: jobs already waiting may be joined from the next start.
- **For one run**: `mulebox check --alone`. It is also how an agent gets its branch's own pass.

#### What the skill says
In a few lines: a run may be joined by itself; "passed joined with ..." is reported in those words,
naming the others, never as "this branch passed"; before landing the branch alone, `mulebox check
--alone` or CI's full run; a failed joined run is no failure, wait for the run alone; never merge or
touch another agent's branch because of a joined run; when all passed alone but failed together, tell
the user which branches. And that a job which ships anything takes `join: false`.

#### What the dashboard shows
One card for the joined run, "check, 2 branches", its branches listed, each opening its own job. In the
waiting list a member says it may be joined only once it is. In History the kind "Joined" beside Full
gate and Related, on the run and on each member. A member's page says which run answered it, with whom,
and that this is not its own pass; after a failure, that it now runs alone. In Statistics, beside the
time saved: joined runs, how many failed, and node time saved less spent, never the saving alone.
Mockups come first.

#### The first step: count, and say that others wait
Smaller, useful alone, and it merges nothing for anyone.

- **Counted in silence**, per project and job, at each start: whether another branch waited with the same
  work, whether both were likely to pass, whether both then did. The client sends its merge base and
  changed paths, so the node also counts how many would merge, and how many with no shared file. `mulebox
  join status` shows it. This is what decides between two, four and none, on this node's own jobs.
- **Said at submit**, when jobs of other branches wait with the same work and all are likely to pass
  (`same_waiting` in the reply: branch, job id, agent, how long it has waited):

      mulebox: fix-cache waits with the same check
        if you hold both branches and both are ready, one train checks them together (the skill, Several ready branches)

  An agent that holds only its own branch does nothing with it. The replay says not to expect much
  from this line; it costs one query and tells a person who watches why the line is long.

Built 1.189.0 (coordinator/same_work.py, schema 54, `mulebox join status`). As a job starts, every job of
another branch that waits with the same work is kept as a pair with it, each job in one group, with
whether both were likely to pass; how both ended is read from the jobs. Counted so: pairs, not groups.
**Not counted: how many would merge.** The node has both branches' files but not the text they started
from, so it counts pairs with no changed file in common, from the paths the dev machine now sends
(`changed`, kept only while the job waits), and no more. `same_waiting` names the dev machine, as the
node does not know which agent sent a job. A device that is away is told of no other branch.

Then, in order: joined runs for two, with the switch, the skill and `--alone`; the dashboard's card; more
than two, only if the counts ask for it.

Done when: on the real node, two agents on two branches of one project send the same check into a full
line and one run answers both in the words above; two branches that conflict run alone and say why; a
joined run with one bad branch ends with that branch alone failed; `mulebox passed` says no for a member
and yes for the two landed together; and switching the project off is seen at the next start.

## Projects

There is no project registry. What a project needs lives in its `.mulebox.yml`, and which
projects exist is already in the job history, so a registry would be a second copy of both.
`mulebox projects` lists what the coordinator has seen, worked out from its jobs. The cost:
a project appears only after its first job, and nothing can be stored about one. Add a
table only when real adoption shows something that belongs in neither place. Retiring a project
is such a thing, kept as a record of its own, never as a project table (Retired projects).

## Job minutes

`mulebox stats` and the dashboard's Statistics page (`/api/stats`) answer how long jobs ran, from
one module, `coordinator/stats.py`, so the two never disagree. The measure is wall time on a
machine, added up: two jobs side by side for ten minutes count twenty. It is not CPU time and
not time saved. Agent jobs count from their start to the end of their command, GitHub runs
from the slot granted to its release; upgrades are not jobs. A run still going counts to now
and is also given apart, a run that ended with no length (most often interrupted) is counted
as unknown, never as zero, and frozen time is in it, as the store keeps that a job is paused,
not when. A run is cut at a range's edges, so a job across midnight counts on both days. The
caller sends the ranges in epoch seconds: only it knows its own midnight and summer time.
Filters and breakdowns: project, job, source (`client`: a dev machine or `github`), machine and
kind. Job rows are kept for ever, so the totals since the first job stay exact.

## Project config: `.mulebox.yml`

```yaml
project: example-app
needs: [node]            # capabilities a worker must have (e.g. docker)
toolchain:
  node: 22.22.3
  pnpm: 11.22.0
setup: pnpm install --frozen-lockfile
compose: [docker-compose.yml, docker-compose.ci.yml]  # containers for the job; implies docker
jobs:
  check: pnpm check
  test: pnpm exec vitest run
timeout_min: 20
exclude: [reports/]      # added to the built-in secret excludes
fresh: [.next/types]     # generated paths every job starts without (Paths that start fresh)
```

Toolchains are pinned per project with explicit paths; workers keep package caches,
container images and browsers warm between jobs.
Xcode is pinned the same way (`xcode: "16.2"`), on a Mac node only, but never installed by a job:
the worker reports the Xcodes it has, and the job gets the pinned one's `DEVELOPER_DIR`
(worker/xcode.py). A simulator runtime is found the same way (`simulator: "iOS 18.2"`), and a job
that asks for one gets a simulator of its own (worker/simulator.py): its script makes it, so a
slow CoreSimulator holds up that job only and a cancel stops it; the cleanup removes it by its name
on every outcome, as it tears down a compose job's containers, and a worker that starts removes
any an earlier one left. Only simulators named `mulebox-job-...` are ever removed, through `simctl`,
as the device set is the user's own, shared with Xcode.

## Docker Compose projects

`compose:` must run the project's real files, written for a throwaway CI runner, on a
machine that also does other work. So the worker does not run them as they are:

- **One file per job.** `docker compose config` merges the project's files, every published
  port is moved, and the result is written beside the checkout. The job sees only that
  file, through `COMPOSE_FILE` and `COMPOSE_PROJECT_NAME`, so plain
  `docker compose exec -T api ...` works from any folder and reaches only this job.
- **Ports always move**, even when the wanted one is free: to 127.0.0.1, on a port from a
  private range checked for its own protocol (tcp or udp; `sctp` is refused), named by `MULEBOX_PORT_<SERVICE>_<PORT>`. Keeping a free port would pass on a
  quiet day and fail on a busy one. Project code must read the variable.
- **The machine's `job_env` goes into services.** What a machine needs (a timeout for a slow
  network, say) is needed where installs run, and that is often a container. It is added to
  the generated file; a service's own value wins, so it cannot change what a project set.
- **Containers start first**, before `setup`, inside the job's unit, with `up --wait`. Setup
  can then use them, as CI does, and the timeout, cancel and log redaction need no special
  case. The cost: `setup` cannot produce something an image build needs.
- **Teardown is the worker's**, after the unit ends, by label, on
  every outcome, beside the worker's loop, so a stuck Docker daemon cannot cost another
  job its lease. Containers are not in the unit's control group, so nothing else stops
  them. Pulled images stay; build layers stay in Docker's build cache. A built image gets
  a tag of this job only, and only that tag is removed, by name and without force.
- **Refused, not repaired:** what would reach past the job (see `worker/compose_policy.py`).
  `up` is the first thing a job runs, and environment names that would put project code or
  other files before it are refused (`common/env_rules.py`), on the worker too.
- **The boundary.** That policy stops a CI file's assumptions from reaching past the job. It
  does not contain a hostile project. A job can run any command, including `docker run
  --privileged` in a job line, and Docker access is root-equivalent. Run only projects you
  trust on a node.

## Browser tests

Browsers run on the worker, not in a container: that is how a project's own Playwright
setup works, and it reaches `compose:` containers through their loopback ports. A worker
offers `playwright` once a person has installed the system libraries, which takes root, so
mulebox cannot do it. `needs: [playwright]` sets `PLAYWRIGHT_BROWSERS_PATH` to one folder in
the cache root, shared by all jobs, so a version is fetched once. The job asks for its
browser itself, which keeps it matched to the project's lockfile, and mulebox has no list
of browser versions to maintain. mulebox never deletes from that folder, and it turns off
Playwright's own cleanup there (`PLAYWRIGHT_SKIP_BROWSER_GC`): that removes any browser whose
project folder is gone, and a job's checkout always is, so each job deleted the last one's
browsers. Versions therefore add up until a person removes them. A download that drops still
restarts from zero, up to 5 times: Playwright does not resume, so a slow link can lose a whole
job to it, but only until one job has fetched that version.

## Job stages

A job's log says what happened, but not what took the time, and the first real jobs needed
that answer: 18 minutes on images, then two installs. The worker records one row per stage in
the coordinator's store; a log stays a file. The stages of the script are marked in its own
output, which keeps them in order with what they printed, needs no trap a project could
replace, and adds no process. `environment` is a stage of its own for what mulebox provides,
apart from a project's `setup` and commands: the direction is that a job declares what it
needs and mulebox prepares it. A report never holds up a job, and its rows are not a
source of truth for how a job ended. That stays `outcome` on the job.

The rows also give what is usual for a project and job: the median of its last passed runs, leaving
out any that lost a connection while fetching images or packages,
per stage and as a whole. `usual` itself says what past runs took and leaves it there: a cold
cache or a new image changes what a stage takes. A running job's progress (below) uses it only
as the last resort, and says so.

`install` is the stage for what fills a project's folder. It is the one part of a compose job that
can be reused, as what it makes outlives the job's containers, so it has its own state beside
`setup`'s and depends on the compose files too. `setup` keeps running in every compose job, since
it may load a database into containers that are new each time. An `install` that fails counts as a
job that never ran, exit 5: an agent should not go looking for a bug in code that did not run.
It stays inside the job and its slot. Moving it outside would run more work than the machine's
`slots` allow, with a job's containers already up.

### Rerun from the failed stage (M24.2, the user's decisions, 2026-11-26)

A branch's folder already outlives its jobs, and `setup` and `install` are skipped when nothing
they depend on changed. What a failure throws away is the compose project: its containers are
torn down on every outcome, so a one-line fix to a failed test pays for `images`, `services` and
`setup` again (a database loaded, a cache warmed). The user's decisions: the slot is freed while
the containers are kept, 15 minutes as a node setting, a rerun only on request, and a full run
with a note when the skipped stages would not hold any more.

- **What is kept.** A compose job that failed or timed out in `install`, `setup` or its command
  (not one that could not start, a cancel, an interruption or a stuck stop, and not one whose
  containers never came up) keeps its Compose project, its network, its ports, its generated
  compose file and its job folder (worker/kept.py). Its branch's folder stays as it always does.
  Built (1.46.0), two cases keep nothing yet: a pass the coordinator turned into exit 8 by its
  test counts (the worker saw a pass and cleaned up), and an isolated job, whose door and port
  forward are made for one container. A job with no `compose:` keeps nothing: it has nothing
  slow to keep, as its branch's folder outlives it anyway.
- **How long.** `keep_failed_min` in node.toml, 15 by default, set from afar like the node's
  other settings (`mulebox machine config --keep-failed-min N`; 0 keeps nothing). Kept things go
  earlier when the branch's next job starts without `--from-stage`, when `mulebox project reset`
  or `clean` reaches the branch, when the node needs the room for a job in line, and on a worker
  restart: the startup sweep removes them like any leftover, as a rerun is a saving, never a
  promise. Teardown is the one every job has, by the kept job's labels. Kept jobs live in the
  worker's memory only.
- **No slot, but room.** The slot is free once the job's result is in, so other jobs run. The
  kept containers' memory, as the job's meter last read it, counts as used on the node until
  they go, so a sized job does not start on top of them (Job sizes). A node keeps at most one
  failed job per slot; a further one removes the oldest kept. The coordinator knows what is kept
  where from the result (`kept`) and from each claim and heartbeat, which replace the list in
  `workers.kept` (schema 35; coordinator/kept.py), and the room it holds.
- **Only on request.** A plain `mulebox check` always starts clean, since a failed run may have
  left a database in a state its tests did not expect. `mulebox check --from-stage <stage>` (and
  `mulebox run --from-stage`) asks for a rerun; `<stage>` is `install`, `setup` or `command`, the
  stages that run with the containers up. It implies `--again`: the same files may fail by
  chance, and asking is the agent's choice. The failure summary of a kept job ends with the
  command, ready to copy, and how long it is kept.
- **Which job it reruns.** The client asks for the last kept job of the same project, job name
  and branch; there is no id to pass. The rerun goes to that node alone (as `--on`) and waits for
  it there, with the branch's line as for any job. The new job takes the kept resources over:
  their labels are its, so its own teardown removes them, and it may be kept again if it fails.
- **What a rerun does.** `toolchain`, `prepare` and `environment` run as always: the new files
  go into the branch's folder (only those that differ), and the job's env is built again with
  the kept ports. `images` and `services` are skipped, the containers are checked to be up (`docker
  ps`), and the job goes on from the asked stage. A rerun does not count towards `usual`.
- **When it cannot.** The kept containers go and the job runs from the start, with a line in its
  log and in the client's reply saying why, when: nothing is kept (expired, removed, or kept on a
  node that is now offline); the compose files, a Dockerfile they build, a lockfile, the `setup`
  or `install` text, the toolchain or the env changed; a kept container is not running any more.
  Other changed files reach the containers only through the project's own mounts, as in any
  compose job; docs/agents.md says so, as a service built with the code copied in sees the old
  code in a rerun.
- **The result.** A rerun's result counts as a result of its files, like any job, and `status`,
  the summary and the dashboard name what it reused and from which job. Two things wait for a
  clean run: `github_status` posts nothing for a rerun's pass, since a required check should come
  from a fresh start, and a rerun is not given back to a later plain `check` as its result.
- **Where it shows.** The failure summary (how long, and the rerun command), `mulebox status`
  of the failed job (`kept_on`, `kept_until`), the agent contract and the skill.
  `mulebox machine list` and the dashboard follow, from mockups: a kept failure's row and the
  room it holds.
- **Older parts.** A client older than this sends no `from_stage`; a coordinator older than this
  refuses the field, and the client then says the node cannot rerun and runs the job clean. A
  worker older than this keeps nothing, so every rerun falls back to a full run with its note.

### Files back (M24.3, the user's decisions, 2026-11-26)

A job can name files to keep, such as a coverage report, Playwright's report, screenshots and
traces, or a build, and an agent brings them to the dev machine when it wants them.

- **What.** `keep:` in `.mulebox.yml`, a list of paths relative to the file's folder, at the top
  level for every job or in a job's mapping, which then replaces it; `--keep <path>` on `check`
  and `run` adds to it. An entry is a file, a folder (all of it), or a pattern with `*` and `**`,
  such as `test-results/**/*.png`. At most 20 entries, each checked as `--take` paths are: relative,
  inside the project.
- **When.** On every outcome (passed, failed, cancelled, timed out), once the job's command has
  started; a job that never reached its command keeps nothing. They are read from the branch's
  folder after the cleanup, so files a container wrote are the worker's own by then, and before
  the result, so the next job of the branch has not yet changed them.
- **What is read.** Plain files inside the folder, reached with no symlink. Symlinks, files that
  cannot be read and paths that match nothing are named in the job's log and in the result, not
  followed.
- **Only this job's.** A branch's folder outlives its jobs, so a file a `keep:` entry matches
  counts only if it was written or changed since the job started (2 s of slack); one an earlier
  run left is named as left out, "from an earlier run" (1.55.1, found in an agent trial).
- **How much.** `keep_files_max` (200 MB, a node setting, changed from afar like the others), on the
  files' own size. Past it, files go in smallest first until it is full, and the rest are named as
  left out, so a report keeps its many small files over one big trace.
- **How they travel.** The worker packs them into one tar.gz in `<staging>/files-out/`, sends it
  once to the coordinator, checked by its sha256 (`rpc-upload-files`, which a worker key may run,
  streamed like a snapshot), and removes its copy; a lost link sends it again before the result.
  A leftover pack is removed at the worker's next start.
- **Where they stay.** On the coordinator, `<staging>/files/<job_id>.tar.gz`, for `files_days`
  (7, in `[retention]` beside `log_days`, at most `log_days`), then removed by the same sweep as
  logs, through safepath. The job row has what was kept (`files`: count, bytes, left out), schema 36.
- **Fetching.** `mulebox fetch <job>` downloads the pack (`rpc-download-files`), checks it, and
  unpacks it into `.mulebox/files/<job>/` in the project, through the same safe unpacking as a
  snapshot (no absolute paths, no `..`, no links out). mulebox makes `.mulebox/` with its own
  `.gitignore` (`*`), so git ignores it, and snapshots never send `.mulebox/`. `-o <dir>` puts them
  in `<dir>/<job>/`; fetching again replaces that job's folder, never more. Not fetched by itself: the end of a job
  that kept files says how many and the command, in `check`, `wait`, `status` and the failure
  summary.
- **On the dashboard** (M14.17, the user's pick of design-system/files/: option B's panel with
  A's row hint). A finished row has a paperclip and the count. The job's page has a Files
  panel beside Stages and Tests: a row per `keep:` entry with what it gave or why nothing, the
  files left out past the cap by name, until when the pack stays (`files_days`), the command,
  and one download of the whole pack, `GET /api/jobs/<id>/files.tar.gz`, served read-only from
  the staging folder with no symlink followed. The worker reports totals, not a count per
  entry, so the panel shows none it was not given (interfaces-m2.md, Jobs box).
- **Not now.** Files of a GitHub run (GitHub's own artifacts do that), and looking at single
  files in the browser.

## Project folders

Everything lives at `<projects>/<project>/`: `repo.git`, `trees/<branch>-<hash>/` and
`state/`. `mulebox projects` shows each folder and its size, counted as `du` counts it (a file
hard-linked into several `node_modules`, as pnpm does, once; one walk of the folder). All of
it can be made again by a job, so removing it costs time, not data.

- `mulebox project clean` removes branch folders with no job for 14 days (`--days`), keeping each
  project's newest.
- `mulebox project reset <project>` removes the whole folder and the project's last snapshot, or
  one branch's with `--branch`, and the package caches with `--caches`. Use it when a job only
  fails or only passes because of what an earlier job left in an ignored folder.
- Both only list what would go until `--yes`, and both reach every online node: the dev machine
  asks the coordinator (`project_order`), which keeps one order per online node
  (`coordinator/project_orders.py`, table `project_orders`, schema 24). Each worker gets its
  orders with its next claim or heartbeat reply, runs them in a thread of its own
  (`worker/orders.py`, the removal itself in `worker/project_work.py`) and answers `order_done`
  with what it printed; the dev machine prints each node's answer under its name. A node that
  is offline is named and keeps its folders; one that gave no answer in 5 minutes counts as
  lost (it may run a mulebox older than 1.22.0), and the command then exits 1. A coordinator
  older than 1.22.0 does not know the request, and the old path runs on its own machine only.
- `reset --yes` holds the project (`coordinator/holds.py`, a row in `meta` that `claim` reads in
  its own transaction) on every node until each answered: refused while one of its jobs runs
  anywhere, and no job of it starts meanwhile; a hold ends by itself after 15 minutes. With the
  last answer the coordinator's last snapshot of the project goes too.
- `clean` takes no hold: a node skips the branch folders it runs a job in now, and claims no
  job while an order runs. The branch history it needs goes in the order.

### Paths that start fresh (the user's ask, 2026-12-03)

Keeping what git ignores in a branch's folder is what makes a repeat job fast, but some of it is
output a tool generated from the code, and a tool does not always remove what it generated for
code that is gone. Seen in a real Next.js 16 project: `.next/types` and `.next/dev/types` kept
the types of an earlier state of the branch, and the type check failed on code that no longer
existed. The fix then was `mulebox project reset --branch`, by hand, after a false failure.

- `fresh:` in `.mulebox.yml` names such paths, files or folders relative to the folder with
  `.mulebox.yml`, with no patterns, at most 20 (`common/fresh_paths.py`). Everything else stays.
- The worker removes each one there is before the job's files go in (`project_home.start_fresh`,
  through safepath, never through a link), so a tracked file among them comes back from the
  snapshot; files a container's root made are made the worker's first, as for any folder. The
  job's log names what went. `setup` is not run again for it: list only what a build makes
  again, not what `setup` installs.
- The list travels in the job's `env` under `MULEBOX_FRESH_PATHS`, as the compose files do, so
  the coordinator's store has no new column. A worker older than 1.59.0 would refuse that name,
  so such a job needs `fresh-v1`, which every newer worker reports by itself; with only older
  nodes the job is refused at once with "upgrade the node".
- `mulebox init` writes `fresh: [.next/types, .next/dev/types]` for a project that depends on
  Next.js (`web/.next/types` for one in `web/`).

### Disk use and cleanup on its own (the user's decisions, 2026-11-14)

Found on the real node: 63 GB in 144 branch folders after 10 days, as every pull request and test
branch keeps a whole folder with its installed dependencies and nothing removed them until
someone ran `project clean`. So each node now keeps its own disk in check, and the user sets how
(a node setting each, Node settings below; changed from afar like `slots`):

| Setting in node.toml | Default | Meaning |
| --- | --- | --- |
| `keep_free` | `"10%"` | the disk floor: free space mulebox leaves on the disk of its folders, a share of it (1 to 90%) or a size (`"50GB"`); it counts only when the disk is nearly full for another reason |
| `unused_days` | 7 | a branch folder with no job for this long is removed on its own |
| `keep_latest` | true | each project's latest folder stays however old, so the next job after a break is still quick |
| `slim_hours` | 12 | a branch folder with no job for this long loses what git ignores in it (installed packages, build output), its files stay; 0 never (1.29.0) |
| `idle_days` | 14 | a project with no job for this long gets a suggestion to clean its latest folder, never a removal |
| `auto_clean` | true | the sweep removes on its own; off, it only says what would go, and removes when the user runs it (`mulebox storage clean`, the dashboard's Run now) |
| `docker_clean` | true | Docker's unused build cache, dangling images and the images mulebox's jobs pulled and no job used since go too (below) |
| `max_size` | `"20GB"` | space for mulebox: the most it may hold on the node, everything it keeps; past it the oldest folders are slimmed, then the oldest that may go removed, never a running, kept or latest one; from 80% of it every command from a project tells the agent to ask its user for more; `"off"` for no limit and no warning (1.30.0; `"off"` before) |

- **Last use** of a folder is the time of its last job on this node: every job commits in its
  folder, so git's log of the folder's branch (`repo.git/logs/refs/heads/tree-<folder>`) has it,
  for folders from before this too. Per node, not the coordinator's history, as a branch run
  lately on another node may have sat unused here.
- **Gone branches** (1.26.0, the user's ask: most folders were of branches merged and deleted
  long before 7 days passed): every job carries the dev machine's own branches (`refs/heads`,
  not remote-tracking names, which outlive a branch deleted on GitHub until pruned); the
  coordinator keeps the newest list per project and dev machine (`project_branches`, schema 26)
  and sends each node the branches no dev machine has any more (`storage_gone`). A branch is
  gone only when every dev machine that ran a job on it has sent a list since that job and no
  recent list has it, so a dev machine on an older mulebox, which sends none, never has its
  branches judged. Its folders go at the next sweep, latest or not; the latest mark moves to the
  newest folder of a live branch.
- **The sweep** runs on each worker (`worker/storage_sweep.py`, the rules in
  `worker/storage_rules.py`): a minute after the worker starts, then an hour after the last, and
  within a minute when free space falls under `keep_free` (at most every 10 minutes for that). It removes branch folders unused for `unused_days` through the same removal
  as `project clean` (`project_disk.py`, safepath), and never: a folder a job runs in now, a
  project's latest with `keep_latest`, or anything the user marked to keep. The node claims no
  job while it removes, as with a project order.
- **Keep marks**: `mulebox project keep <project> [--branch <b>]` (`--off` to drop it), on the
  dashboard too. Kept on the coordinator (`storage_keeps`, schema 25) and sent to every worker
  with each claim or heartbeat reply, so they hold on every node.
- **When that is not enough**, free space under `keep_free` after the sweep, mulebox removes no
  more on its own: the node reports what it could remove next and how much that frees (latest
  and kept folders, oldest first), the dashboard shows it, and the user decides. Idle projects
  are shown the same way, as a suggestion.
- **What mulebox holds** on each node: the worker measures its folders in the sweep's own thread,
  each sweep (one walk over all of them, a file hard-linked in
  several counted once; never on a page load), with the disk's size and free space, and sends
  it with its next claim or heartbeat: per project its branch folders (size, last job, and what
  will happen to each), its package caches, toolchains and browsers, GitHub runners, logs and
  snapshots, Docker's own totals (`docker system df`), and where each part is on the node (`paths`, for the dashboard's "copy path"). The coordinator keeps the last report
  per node (`workers.storage`) for `mulebox storage` and the dashboard's `/api/storage`.
- **Slim folders** (1.29.0, the user's ask, M25.9: most of a folder is what its jobs installed
  and built, 277 MB of a 364 MB folder of one project, `.next` 27 GB of another's 35 GB, and most
  branches get no job again): a folder with no job for `slim_hours` (12; 0 never) loses what git
  ignores in it (`git ls-files --others --ignored --directory`), through safepath, and keeps the
  checkout and its git history (`worker/slim.py`). Never the latest, a kept or a running folder,
  and only a `stays` one: a folder that goes anyway is removed, not slimmed. Slimming forgets the
  folder's `setup` and `install`, so its next job runs them again, and leaves a mark,
  `state/<folder>.slim`, which that job's `prepare` takes away. Before it runs, the report says
  what it frees (`frees`): the bytes of files whose every hard link is inside what goes
  (`common/tree_size.freed`), so a pnpm `node_modules`, linked from its store, counts as little.
  The cost: a branch's next job after a day installs again from the package caches, and a build
  starts without its own cache (`.next/cache`).
- **What goes now is said as it is** (1.28.0, the user's ask: the page said 6.5 GB would go
  within a day while a cleanup would have removed 17 GB of gone branches, as the branch list had
  come after the last measurement): between sweeps the worker makes the plan again on its last
  measurement when the gone branches or keep marks change, and every 15 minutes (last jobs
  and free space read again; a folder made or used by a job since is measured alone, the rest
  keep their measured size), and sends the new report. It carries
  `measured_at` and `next_sweep`, and the dashboard and `mulebox storage` say "Run now removes N
  branch folders, X GB; the next cleanup does in M minutes".
- **Docker** (1.26.0, `docker_clean`): a job's own images, containers, networks and volumes go
  with its cleanup already. The sweep also removes build cache unused for `unused_days` (`builder
  prune --filter until=`, which goes by the cache's last use) and dangling images older than
  that. On the containerd image store an image's age counts from when the node stored it, not
  from its `Created` date, which a build with cached steps keeps from its first build; a CI step
  that runs `docker build` with no tag leaves one such image per run, its layers shared, so they
  take little room and go once a week old. Docker keeps no time of last use for an image, and between jobs every base image a
  project pulls is "unused" by Docker's count, so the worker notes the images each compose job's
  services pull when it starts (`worker/image_use.py`); an image no job used for `unused_days`,
  and no container uses, is removed by name (`worker/docker_prune.py`). An image mulebox never
  noted is the owner's and stays; volumes stay; `image prune --all` and `system prune` stay
  refused in `worker/docker.py`.
- **History**: each sweep's record, why it ran (`start`, `hourly`, `low`, `now`), the folders it
  removed with the reason (`gone`, `unused`, `size`), what Docker freed, free space before and
  after and any error, goes with the report and is kept per node (`storage_sweeps`, the newest
  1000), for `mulebox storage --history` and the dashboard, so a cleanup that does the wrong
  thing can be seen and fixed.
- **Space for mulebox** (1.30.0, the user's call: three settings, the free space to keep, a size
  limit and a warning size, were one idea): `max_size` is the one limit, 20 GB by default, and
  `keep_free` the disk's floor beside it, in one panel. From 80% of `max_size` (`WARN_SHARE`)
  every command from a project adds a notice for the agent to ask its user for more space
  (`heavy_nodes`, client/attention.py); past it the sweep trims, slimming the oldest folders first
  and removing only when that is not enough. `warn_size`, a setting from 1.26 to 1.29, is gone:
  a node.toml that has it still reads, the coordinator refuses it from afar, and a node's report
  carries the worked-out size under that name for coordinators older than 1.30.
- An older worker sends no report and sweeps nothing; the dashboard says to upgrade it. An older
  coordinator ignores the report and sends no keep marks.

### Agents asking for more space (the user's decisions, 2026-11-15)

From 80% of a node's `max_size` every command from a project tells the agent to ask its user for
more. Five projects at once may need more than 20 GB, and the user should not have to find the
setting: the agent asks for them, and every change is recorded.

- **The request**: with its user's yes, the agent runs `mulebox storage ask --size 30GB --reason
  "..."` (`--node` when there are several). The coordinator keeps it in `setting_asks` (schema
  27) with the project, the dev machine, the job and the reason (coordinator/setting_asks.py).
  Only `max_size` can be asked for, and only more than the node has.
- **Who confirms is the owner's choice**, the Agents option (`mulebox agents ask|allow`, the
  Agents window): "Ask me first", as installed, keeps a request waiting for the owner's answer;
  "Allow, and record it" applies it at once (many owners trust their agents). Either way it is in
  the settings history.
- **The answer**, among the dashboard's notices, under "To answer" (first a strip under the
  header, option A of the mockups in design-system/approvals/, the user's pick; in the notices
  panel since M33.6): Approve, Decline with an optional note, or another
  value; or `mulebox storage approve|decline`. Several requests for one setting of one node get
  one answer, offered at the largest value asked. A yes goes to the node as the owner's own
  change would (node_settings.change), on its next check-in.
- **The agent hears the answer** in its next command from that project (`space_answers`, once);
  while a request waits, the notice says so and not to ask again, and for 7 days after a decline
  it says the owner declined, with the note.
- **The settings history** (`setting_changes`, the newest 2000): every change of a node's
  setting, by the owner in the settings window or with `mulebox machine config`, an answered
  request, one applied without asking, an undo, and a change of the Agents option itself, so a
  later change with no confirmer is explained. Each has the old and new value, who asked and
  why, who confirmed (the dashboard has no sign-in, so "the dashboard, from <address>", or the
  command and dev machine), and when the node took it. A change can be undone while it is the
  node's latest of that setting, once; undoing a raise mulebox has filled leaves the node over
  its limit until the cleanup catches up.
- **What it does not do**: the commands have no sign-in either, so "Ask me first" keeps an
  honest agent waiting for its user, not a rogue one; the skill tells agents never to answer a
  request. A worker needs no change: the answer reaches it as any setting from afar.

### Retired projects (M33.4, the owner's decisions, 2026-12-16)

A project nobody watches any more (an example, a drill, finished work) leaves the everyday views
and gives its space back, and keeps its record. Retiring is a decision that can be undone; the
cleanup of its files is not.

- **A record of its own.** `retirements` (schema 47, `coordinator/retired.py`): one row per
  retirement, its id the generation, with the project, why, who (`by`, as the client said) and
  the origin (`dashboard`, `owner`, `device <name>`, or `auto`), when, and, once it ends, when
  and how it was brought back (by hand, or `job <id>`). The project list is still worked out from
  the jobs; a project is retired while it has a row with no end. Ordinary reads never end one.
- **Bringing back.** `mulebox project unretire`, the dashboard's Bring back, or any new job or
  GitHub run of it: `store.insert_job` ends the retirement in the transaction that adds the job,
  and the submit's answer carries `brought_back`, which the client says ("it starts cold").
- **Refused while anything holds it** (`retire_checks.py`), checked in the same write
  transaction that takes the retirement: a job of it that is not finished (waiting, paused,
  uploading, running, a GitHub run's reservation), a paused project, a `reset` holding it, a
  keep mark (the pin on Storage). Names are compared case-folded: on a case-insensitive disk (a
  Mac's) `Example` and `example` share their folders, so a project is refused while another
  whose name differs only in case has a job not finished or a cleanup under way, and a job of
  that other name sent later calls the cleanup off. A twin with only history is no reason:
  retiring one frees the shared folders for both, and the preview names the twins. The error is `retire.blocked` and names what holds it.
- **What goes**, on each node (`worker/retire.py`, reusing `project_disk.remove_project` and
  `caches.clear`, so every removal goes through safepath inside the node's roots): the project
  home (every branch folder, the newest too, the repository mirror and its state), its own
  package caches and its job folders. On the coordinator: its last snapshot (the upload base)
  and the kept files (`keep:` packs) of its jobs, listed in the record so their job pages say
  "removed when the project was retired". Which packs go is decided once, inside the write that
  takes the retirement, and the coordinator's removals are made there before it commits: no job
  of the project can be sent meanwhile, so a project brought back at once never loses a snapshot
  or files of its own, and a pack that appeared after a first look still needs the code. Only
  what was really removed is recorded and counted as freed; what could not go stays in the
  record (`left_here`, with its reason), shown on the Retired views and tried again by the
  hourly tidy while the project is retired (`retire_here.py`). **What stays**: job history, logs, measurements, its
  settings (order level, smart CI, keep marks), the shared browsers and toolchains, and Docker
  images (the owner, 2026-12-16: mulebox cannot prove an image is one project's own; the
  preview and the Retired views say so). What is not known to be its own stays.
- **Cleanup per node, with a generation.** `retire_cleanups` (schema 47) holds one row per
  retirement and node: `pending`, `running` (handed out), `done` (with bytes freed), `failed`,
  or `cancelled` (brought back first), and `handed` (sent, not started: shown pending, holding
  nothing, as a reply can be lost; the worker's first `current` for that order starts it, and
  one not started within a minute goes out again under a new order id). A worker that announces the capability `project-retire`
  (`common/retire_feature.py`) gets its order with its next claim or heartbeat as a project
  order (`action: retire`, with the generation), and answers `order_done` with `freed`. An
  offline node's row stays `pending` until it is back; a node that does not announce the feature
  is shown `unsupported` and is never counted as freed, and gets the order once an upgrade makes
  it announce the feature, while the project is still retired. Bringing back cancels every `pending`
  row of the generation in the same transaction, so a node that comes back later gets no order;
  a `running` row holds the project's jobs off that node (`queue.claim`) until it answers,
  however long that takes, once the worker started it; only a node that restarted (its first claim says so: it runs none of
  the orders it held) or one offline past its heartbeat's timeout gives the row back. The worker
  checks again before it removes anything (no job of the project on it, and it takes no job while
  an order runs, orders.py), and right before each removal asks whether its order is still the
  one in force (`retire`, action `current`, the one action a worker's key may send): a project
  brought back meanwhile keeps what is left, and the order answers as skipped, recorded
  `cancelled`.
- **Who.** The owner (dashboard, ssh) retires and brings back freely. A dev machine's key
  (an agent) may retire alone when all that goes can be made again; when kept files would go,
  `retire.code_needed` stops it and names them, and the owner confirms on the dashboard, or
  runs the command with `--code` (code_check.py, as the order rules). Bringing back is free to
  all. Each change is kept in `steer_log` under the target `project:<name>` with its origin.
- **Views.** Retired projects leave Usage, Statistics' breakdown and pickers, Storage's
  ordinary lists, the Order window and `mulebox projects` (`--retired` lists them, `--all`
  both). History keeps every job, marked retired. Storage's totals stay true; its Retired tab and
  the `/retired` page list every retirement with what each node freed, what was kept and which
  nodes are pending: every one in force always, past ones 200 a page (`next_before`), with
  totals of every retirement from the node (`totals`), never only of the pages read. The time
  saved on Statistics leaves a retired project's rows out too; its totals stay. The project's order level is kept, hidden while it is retired.
- **By itself** (`retire_auto.py`, built last). Off by default; the owner sets 15, 30 or 60 days
  in the settings window (Retiring), counted from the project's last finished job on any node.
  A project with kept files is skipped, and never named as next, unless the owner's setting
  includes them; a kept (pinned) project never retires by itself. Three days before, a notice
  under "To know" with "Keep it", which restarts the clock (`retire_keep:<project>` in meta);
  every project warned is shown, none hidden by a cap. A warning holds only for the idle spell
  and the period it was given under: a new finished job, a Keep it, or any change of the
  period (turning it off too) clears it, and a fresh three-day warning is needed. The coordinator's hourly
  tidy checks everything again inside the retirement's own write (the rule still on, no Keep it
  since the warning, the kept files allowed) and retires with origin `auto`.
- **Versions.** The message `retire` is new; an older coordinator refuses it (its reader does not
  know the type, or its list of requests lacks it), and the client says the node is too old. An older worker ignores nothing it does not get: orders go only to
  workers that announce `project-retire`.

## Package caches

A new project folder, a lockfile change or a compose job's fresh containers still mean an
install, and on a slow network that is most of a job's time, and a project's `external` cache volume cannot be used because it would cross jobs and projects. A
project can ask for a cache with `needs: [cache-pnpm]` or `cache-composer`: one folder per
project and tool, `<cache>/packages/<project>/<tool>`.

- **Opt-in**, because sharing changes what a job can affect, and only a project's owner can
  weigh that for it.
- **Per project, not per machine.** Sharing across projects would save more disk and more
  downloads, but a folder that every project reads is where a mistake in one reaches the
  rest. The price is a copy of a package per project.
- **`needs`, not a new field.** A worker reports the names by itself, so an older worker
  cannot claim such a job and silently run it without a cache, and no client or wire change
  is needed.
- **The project mounts it.** mulebox does not add mounts to services: only the project knows
  which service installs and where. The policy lets a writable bind through only if it
  resolves into a folder of this job's caches; external volumes stay refused.
- **The job's log names each cache it used**, and `mulebox cache clear` on the machine is the
  way out. Nothing evicts: there is no safe guess at what is stale, and mulebox never deletes
  what it was not asked to.
- `packages/` holds downloads only. A later install step run by mulebox, keyed on lockfile,
  toolchain and image, would keep its results in a folder of its own beside it, read
  downloads from here, and leave this layout as it is.

## Client commands

```text
mulebox doctor               check the project, the machine and the skill; uploads nothing
mulebox check [job]          run a job from .mulebox.yml (default: check)
mulebox check --detach       the same, left running; prints the job id
mulebox events --job <id>    a job's state changes as lines, no log; --json for tools
mulebox status <id>          one job's current state
mulebox wait <id>            the result of a job, as `check` would have given it
mulebox run -- <cmd...>      run an ad-hoc command (for example one test file)
mulebox queue [--watch]      list running/waiting/recent jobs; full-screen live view
mulebox logs <id>            show a job's log
mulebox cancel <id>          cancel a job
```

While waiting, `check` shows its queue position and, once a job has passed at least 3 times,
how long it usually runs, labelled as an estimate (the median of its last 20 passed runs with
the same command, from the same stage rows as `usual`). That is not the time in line: nothing here knows how long the jobs ahead
will take. At position 2 or later, or for a job that usually takes 5 minutes or more, it
suggests `--detach`. While running, the live log. Ctrl-C cancels.

Recommended agent rule for each project: run builds, type checks, lint and tests with
`mulebox check` / `mulebox run`; keep only git, search, reading and diffs local.

### Errors with a code and a fix (M24.7, the user's decisions, 2026-11-26)

An agent that meets an error should not have to guess what to do next. Every error mulebox
prints carries a stable code and a fix:

```text
mulebox: error [node.unreachable]: pc did not answer in 10 s; the job was not run
mulebox: fix: mulebox doctor (or ask your user to check that the node is on)
```

- **Codes are dotted words**, `area.what` (`config.invalid`, `node.unreachable`, `job.not_found`),
  readable without a lookup (the user's pick over numbers). One table, `common/error_codes.py`,
  holds each code with its exit code, its meaning and its default fix; docs/errors.md (by area,
  with whose fix it is, common/error_docs.py) and `mulebox contract` (`errors`) are made from it,
  and a test ties every code raised in the code to the table and fails when errors.md is not
  what the table makes. A released code is never renamed or reused; a new case gets a new code.
- **Every error has a fix.** A `MuleboxError` names its code and, where the place that raises it
  knows better, its own fix (`fix=`); otherwise its class's code and that code's default fix
  apply. A fix is a command where one exists, else what to do in words, and never empty: an
  error mulebox did not expect is `mulebox.internal`, fixed by `mulebox feedback guide`.
- **Exit codes stay as they are.** A code refines an exit code (2, 3, 4, 5), never replaces it, so
  scripts that read exit codes keep working.
- **Refusals from the node carry theirs.** An `error` reply keeps its wire `code` (`not_found`,
  `bad_request`, `conflict`, `no_worker`, `too_large`, `internal`) for older clients and adds
  `error_code` and `fix`. A reply from an older coordinator has neither: the client maps the
  wire code to a code of its own (`node.refused` and others) with its default fix.
- **With `--json`, on stdout too** (the user's pick): a command given `--json` that fails prints
  `{"error": {"code", "message", "fix", "exit", "who"}}` on stdout, where its tool already reads, and
  the plain lines on stderr as always. `who` is `you`, `the user`, or `you, then the user`
  (common/error_code.py).
- **A fix that needs a person is passed on word for word** (the owner, 2026-12-29: an agent was refused
  a compose job from away, and its user hunted for the setting). It says what is off, who turns it on,
  where exactly, from which place that works, and what to do after. For what a device may do from away
  the coordinator names the project, the device and the dashboard's address on the node's own screen
  (from its node.toml; never its LAN address, which a device away does not read), and the same as
  fields in `ask`, which an older client leaves out (common/away_allow.py). `mulebox doctor`, away from
  home, says the same before a job is sent, with what the walls refuse in the compose files
  (client/doctor_away.py, compose_check.py).
- **First the dev machine and the node's replies** (the user's pick, built 1.44.0): every client
  command, and every refusal the coordinator sends back. **Then the node** (1.45.0, the user's
  ask): its own commands (`rpc`, `coordinator serve`, `worker`, `toolchain`, `service`,
  `runner`, `dashboard`), all through common/error_report.py; the runner hooks and the guard, in
  the job's log on GitHub; and a job that could not start (exit 5), whose last word in its log
  names the code and the fix (common/start_note.py), so the summary an agent reads has both:

  ```text
  mulebox: the job could not start: [toolchain.failed] node 99.0.0 does not exist ...
  mulebox: fix: pin a version the node has (the log lists them), or check that the version exists
  ```

  The worker's own service log (journal, launchd) keeps plain lines: its warnings already say
  what to do, and a node's health checks (A node that rests) carry their fixes.
- **Not errors:** a job's own result (a failed check, exit 8, 75, 76) keeps its summary and
  the what-to-do of the contract's exit codes. Messages are redacted as before.

## Dashboard

- A separate read-only process beside the coordinator (its controls are the one exception, and
  their writes go through `mulebox rpc`): aiohttp serving static files, canvas
  graphs. One Server-Sent Events stream for queue changes and metrics, one per open job
  log; both resume by event id after drops. Contract: [interfaces-m2.md](interfaces-m2.md).
- Shows: every machine with whether it is online, its free slots, capabilities, what it
  runs and a small CPU and memory reading, as each worker reports it with its claims and
  heartbeats (M5.3); the queue by machine (one lane per
  machine with what runs and what waits for it; jobs several machines could take in one
  shared list, jobs no machine fits marked stuck), failed, passed and recent jobs behind
  tabs, live log, history, and CPU per core, memory, disk and Docker containers for the
  machine the dashboard runs on. For another machine, CPU per core, memory and its fullest
  disk over the last 5 minutes, from what its worker sends with its claims and heartbeats,
  kept by the dashboard process (no Docker count or overhead there).
- Look: the design system, [design-system.md](design-system.md) (Gauge, chosen 2026-11-10).
- The front end is React (M14.10), in `web/` at the repository root: React 19, Vite, TypeScript,
  Tailwind CSS locked to the design system's tokens (its own palette and scales are switched
  off, and a lint step fails on a value typed into a class name), Radix primitives for menus
  and tooltips, Lucide icons, Geist bundled. No state library: the one event stream feeds
  small stores read with `useSyncExternalStore`, and the routes are hashes. It is built to
  static files in `mulebox/dashboard/app/` at release time and by `mulebox setup` on the
  dev machine, so a node never needs Node.js and the install stays one command. Next.js was
  weighed and left out: it would need Node and a second server on every machine.
- With no build in the package, `/` answers 503 with how to get one, and the API keeps
  working.
- The sign-in page of `lan` mode is part of the build too (`web/login.html`). Only it, its
  stylesheet, the fonts, the tab icons and `theme.js` (its one script, which applies the browser's
  theme and logo) are open without a session.
- Layout: a live monitor in boxes that fills the window, machine load first and the jobs
  box below, one theme over the whole page, and a system, light or dark switch remembered
  per browser. System is the default; the sign-in page takes the one this browser picked (theme.js).
- Honest about the queue: a waiting job is not assigned until a worker claims it, so the
  lanes only ever say where a job can go, never where it will.
- What a running job does, on its card: its stage in words (a CI job's GitHub step) and a meter
  of the cores the job alone uses, which pulses only at half a core or more, so the busy job
  stands out. An agent job is read from its unit and containers, a CI job from its runner's
  service and the Compose containers started from the runner's work folder (a plain
  `docker run` of a workflow says nothing of where it came from and is not counted). What it is
  downloading, how far and how fast, is a reading of its own (Downloads, below).
- Low overhead: metrics sampled once and shared (CPU/memory every 2 s, Docker every 5 s,
  disk space every 30 s), bounded buffers, slow viewers dropped rather than slowing jobs.
- Access modes: `local` (bound to 127.0.0.1, opened through an SSH tunnel by
  `mulebox dashboard open`) or `lan`, which keeps that and adds a direct address (password
  login, firewall limited to the configured LAN range). `lan` is plain HTTP by default:
  on a trusted home network a browser warning about a self-signed certificate costs more
  than encryption gives. `lan_tls` turns on HTTPS for networks that need it, and
  the password is optional (below). Never
  internet-facing: `lan_range` must be a private network.
- Logs are redacted before they are stored or streamed, rendered as text, never HTML; no
  environment variables or full container inspect output. A job's `setup` line is redacted the
  same way before the dashboard shows it, as the command is.
- The page can steer the queue: cancel, pause, resume, move in line and boost a job, and pause a
  machine. A GitHub run's slot moves in line, or is boosted (it goes first, and is boosted once it runs;
  since 1.96.3), while it waits; once it runs it can be frozen and
  boosted like a job (its runner's service and containers), and cancelled, by asking GitHub. mulebox is for its owner's own network, so these are on wherever the page opens, as
  the same commands are from any dev machine with ssh to the machine (decided by the user on
  2026-11-10; before 0.87.0 cancelling needed a sign-in on the `lan` address and was off by
  default). Each sends what the CLI sends, by the same `mulebox rpc`, so the dashboard process
  never holds a writable store. Protection against other pages: interfaces-m2.md, Controls.

### The dashboard's password, from the dashboard (M35.1, the owner's picks, 2026-12-24)

The password of `lan` mode stays optional and off the owner's mind until wanted, but setting one
took the node's command line and a restart. Now it is a category of Settings, applied at once.
- **First one: the owner's 2FA code.** With no password the page is open to the whole LAN, so
  without proof a passer-by could set one and lock the owner out. A node with no code set up
  names `mulebox dashboard password` instead. Changing or removing takes the current password or
  the code. The code is checked by the gateway like every other (Who may boost), and wrong
  current passwords count with the sign-in page's wrong tries.
- **At once.** Every other sign-in ends, open live streams too; the browser that made the change
  stays in. The command line does the same to a running dashboard. One change at a time, by a
  lock on the files, and a change allowed against a password that was replaced meanwhile is
  refused. Files that cannot be read close the page, never open it.
- **The last word wins.** `lan_password` in `node.toml` is where a node starts; a later choice on
  the page holds until that line is edited.
- **Agents ask, the owner types.** `mulebox dashboard password --ask "<why>"` puts a notice on the
  page and gives a link to the form; the agent reads back only what was done. The settings
  history says set, changed or removed, never the password.
- **A sign-in lasts 7 days unused, 30 at most** (the owner's pick, 2026-12-24, after Astra's and
  Fable's opinions; 24 hours in memory before, so every upgrade signed everyone out). The 30 days
  are the ceiling for a cookie read off plain HTTP. Kept as hashes in a private file bound to the
  password. A job runs as the same user and could add a sign-in there, but it can already write the
  file that turns the password off: only isolation keeps an untrusted job from both. No setting and
  no "keep me signed in": one good default. An open page's own requests are no use of it.
- **Left out**: 2FA at sign-in, and passkeys, which need HTTPS and a real host name. The SSH
  tunnel never asks: it already takes the owner's key. Forgotten: the command on the node.

### 2FA without a relay (M35.3, the owner's picks, 2026-12-24)

2FA lives with the gateway program on the coordinator's node, in a store of its own user (2FA, asked
once); the relay never sees it. Yet only `mulebox remote setup`, which wants a relay, led there. Two
ways now, for the same one secret; a relay set up later finds it and keeps it.
- **One sudo step in both.** The gateway's user, store and sudo rule, with no relay, service or
  entry folder: without them any job could read the secret. The dev machine makes the script and
  checks the gateway against the signed release, as `remote setup` does; the dashboard never gives
  a sudo line of its own, as a job could change what it says.
- **In the terminal**: `mulebox 2fa setup` runs that step on the node over ssh at the owner's
  terminal, which shows the QR code and asks the first code. For an agent, with no terminal, it
  prints the line for the owner.
- **On the page**: `mulebox 2fa setup --on-page` ends with a one-time key in place of the QR code.
  Typed in Settings, 2FA, it lets the page show the QR code and the secret as text, and ask the
  first code. The key works for one setup, for 15 minutes, five wrong ones end it, and only its
  hash is kept; without it a request for the secret is refused, whoever asks. Typed again
  after a reload it shows the same secret, which the dashboard never logs or keeps. On plain HTTP a listener on the network could read
  it: the page says so before showing it, and names the terminal way.
- **What Settings says**: on since when, off with both ways, or a node that cannot (a Mac); a
  gateway too old says so when the key is typed. Turning it off or making a new secret stays at the node's terminal
  (`reset-2fa`), so a passer-by on an open dashboard cannot.
- **Upgrades**: such a node has the gateway's program and no service. `mulebox setup` upgrades it all
  the same, and the upgrader skips the restart where the service was never installed.

### A fresh start each day (the user's ask, 2026-12-06)

The queue keeps the last 20 finished jobs, for the Recent, Passed and Failed tabs and for
`mulebox queue`. On a new day those were yesterday's, which belong to History. So the first time
the coordinator's node is switched on in a day, the finished list starts empty, and only jobs
that finish that day show. A second boot the same day keeps the day's jobs, and a node up since
before midnight had no fresh start, so it shows the last 20 as before. One rule covers all three:
when the node booted today (its local day), only jobs finished today show, at most 20
(`coordinator/fresh_day.py`, from the boot time in `common/boot.py`). Another node's boot does
not count. A failure from the evening before leaves the Failed tab too (the user's choice); it
stays in History, and an agent's result waits for it as before (M18.2). The queue request takes
it only when asked (`fresh_day`), as a person's view: a feedback draft's scrub still reads every
name. The dashboard and `mulebox queue` say "today" when it applies.

### Downloads (the user's ask, 2026-11-13)

A node behind a slow VPN restores GitHub's cache at 0.6 MB/s, and a step doing that sits at no
CPU for minutes, which looks hung. So a running job's card and `mulebox status` say what is
downloading, how much of how much, how fast, and whether it waits on the network or has stalled,
so the slowness reads as the network's, not the node's. One reading per job, `download` in the
heartbeat's `activity` (`common/download_watch.py`), made where the job runs and sent with the
heartbeats that already go (every 3 s for an agent job, 10 s for a CI run): no poll of its own.

- What is downloading comes from the job's own output, the lines tools print anyway
  (`common/download_lines.py`): GitHub's cache restore (`Received <done> of <total>`), a tool
  into the runner's tool cache, pnpm, pip and uv, apt (also in a `docker build` whose plain output is in the log), Playwright's browsers, and image layers
  (pullnoise.py). A CI run's lines are read from the runner's pages with the times it stamped
  on them; they reach the node in blocks of about 4 KB, so on a slow link the figures trail,
  and the reading says how old they are rather than calling a quiet minute a stall.
- How fast the bytes move now is measured where it can be the job's own: an isolated runner's
  container has a network of its own. An agent job's unit and a plain runner share the node's
  network, which a desktop and the VPN keep busy, so its traffic is shown as the machine's and
  never decides anything, like the machine's readings in Time limits.
- Waiting on the network: something is downloading and the job's CPU is under a tenth of a core.
  An isolated runner's own traffic with an idle CPU counts as a download with no line to name it.
- Stalled: no byte for 60 s. Any byte counts, in the job's own traffic where measured or in
  the printed figures, so a slow line is slow, never stalled. Playwright prints every tenth, so
  its lines alone call a stall only past twice the longest gap seen between them, and nothing
  before the first. pip prints a file's size and nothing after, and apt nothing while a file comes, so
  their stall is unknown, never guessed. A download ends at its total, at its own end line (a named one ends only its
  download), or for images when every layer has its data, before the extraction.
- A line that only looks like progress, with figures out of reach, is no reading: the parser
  never raises on output.
- A download belongs to its stage or step. Not read: git's `Receiving objects`, curl and wget
  meters (they redraw one line, which a log without a terminal does not keep), Gradle and Maven.

**What comes back in every run** (2026-12-26). What a job installs with apt in its own container, or
in a build step it refreshes on purpose, is downloaded again each time. mulebox cannot keep it from
outside: an apt cache on the node was weighed and left, as a proxy can be put into the containers
Compose starts but not into a `docker build` a job runs itself, where 57% of the time apt took over
seven weeks went (6,474 of 11,432 s), and the project that had the rest fixed it in its own script
the same day. So a job whose apt downloads took 2 minutes says so once in its log
(worker/fetch_note.py) and names `mulebox guide downloads`: an image with the packages, a cache mount
in the Dockerfile, or the project's package cache.

### Progress (M14.21, the user's ask, 2026-12-07)

The time a job usually takes says little of how far it is. So while a job runs, `status`, the
check-ins, a `progress` event and the dashboard give a percentage from the best signal its
output gives, named with its source so an estimate never reads as exact, and none at all when
nothing tells, rather than a wrong one:

1. `counter`: the test runner's own count of the whole run: pytest's `[ 45%]` at the end of a
   line (xdist's `[gw1] [ 45%]` too), Playwright's `[120/340]`, the number on its list lines or the
   characters of its dot reporter, one a test, against `Running 340 tests`. Only the runner whose line came last counts, so a gate running
   pytest and then cargo is not shown at pytest's 100%.
2. `tests`: that runner's tests whose own line has come (cargo's `test x ... ok`, pytest `-v`,
   `go test -v`, XCTest, Playwright's list; vitest's line for each test file as it ends, with its
   count) against its count in the last passing run of the same
   job and command (`jobs.tests`, Proof that tests ran). Cargo counts one test binary at a time,
   so it is read this way whenever there is a last pass.
3. Cargo with no last pass: its tests so far against those its binaries announced so far, said
   as such, as a binary still to start adds more.
4. `stages`: the stages done and the time in the current one, each at most its usual length,
   against the usual length of every stage, from at least 3 passed runs. A stage past its usual
   length holds there.
5. `count` (M33.10, 1.113.0): with none of the above, the tests of the runner running now whose
   line has come, with `pct` null and no `total`: "466 tests so far (vitest; nothing earlier to
   measure against, so no percentage)". A `mulebox run` command is new each time, so it has no
   last pass of the same command and no stage history; the count shows it is alive and moving.
   In `status`, the check-ins and on the dashboard (the card's line under no bar, the job page's
   Progress panel "counted, no total"), never a `progress` event, as there is no tenth to pass.
   Decided against for now: borrowing a total from another `run` of the project, as the same
   runner with other paths or filters runs other tests, and a wrong total reads as exact.

An estimate never says 100% while the job runs. The worker reads the lines, redacted, as they
reach the log (`common/progress_lines.py`) and sends the reading in the heartbeat's `activity`,
the path `last_line` and `download` already take: no message or poll of its own, and a reading
belongs to its stage, so tests counted in `command` say nothing in `cleanup`. The coordinator,
which alone knows the history, turns it into the figure (`common/progress.py`,
`coordinator/progress.py`). A worker before 1.80 sends no reading, so its jobs get the stages
alone; a client before 1.80 ignores the key. A `watch` stream sends a `progress` notice as the
figure passes each tenth or changes source, which `wait`, `check` and `events` print.

With stage history (4.'s rule) the figure also has `whole`, the whole job's percentage: the
stages done at their usual lengths, plus the current stage's usual length times the figure found
for it. `pct` stays the figure of its source, so `wait` keeps saying "45% (pytest's own
counter)"; the dashboard shows `whole` where it has one (the owner's pick, 2026-12-08, mockup
docs/design-system/progress/combined.html, option 3). A card has a Progress row under Cores: one
plain bar, solid for a runner's own count and soft with an outline for an estimate, the number
("about 61%"), and a line naming where it came from. A running job's page has a Progress panel:
the big figure, the job's stages as even steps above one plain bar, the first at its start and
the last at its end, each step's times on pointing or focus, and "Stage times", closed, opening
the table of every stage, what it took and what is usual. On a narrow screen the table stands in
for the steps.

**CI runs** (M14.22, the owner's ask, 2026-12-08). A GitHub job in a mulebox slot has its own
steps, not mulebox's stages. The worker reads them from the runner's diary as they start and end,
with the diary's times, and sends them as rows (`runners/ci_steps.py`); the coordinator keeps
them in a table of their own, `ci_steps`, because everything that reads `job_steps` (the card's
stage, the stuck verdict, the failed stage, the waterfall, `stage` events) means mulebox's
stages by it. A name can repeat (two `Run actions/checkout`): each is a row of its own, and its
usual length is that of the same name at the same place among its namesakes in past runs, not
the sum, so the first one done counts as done; the place is kept apart from the name, so a step
really named "Build (2)" is not taken for a second "Build". The figure
(`common/ci_progress.py`) is always an estimate of the whole job, `whole` equal to `pct`: with
3 passed runs of the same repository and job, source `stages`, the steps done and the time in the
current one against the usual length of each step, a test runner's own counter in the step's
output placing it inside that step (it trails, as the runner hands output over in blocks of about
4 KB); with fewer, source `steps`, the steps done of the steps the job's message lists, which
leaves out the runner's set-up and post steps and so is rough ("about 40% (step 4 of 10)");
else none. Both carry `step` and `steps`. The card has the same Progress row; the job's page
puts the figure and the bar at the top of its Steps panel, which already lists every step with
its times, and each step's usual length is in its time's tooltip. `status --json` of a GitHub job
carries it in `activity.progress`; a GitHub job has no check-ins or `progress` events.

## Multiple machines

- Workers declare capabilities (`slots`, `docker`, `arch`, toolchains) and claim the
  first compatible job in line (Order of the line). Which free node takes a job is below,
  Which node runs a job. No speed scores or weights yet.
- A job whose `needs` no known worker offers is refused at submit, with what to change. A
  queued job whose capable workers are all offline stays queued and says so.
- Add a machine: `mulebox setup <worker> --worker-of <coordinator>` (docs/install.md, More
  machines). The worker gets a key of its own, which the coordinator lets run `mulebox rpc` and
  `rpc-download` only, and over `rpc` only a worker's requests (`coordinator/worker_keys.py`),
  each as itself and only about jobs it holds (`coordinator/principal.py`, M27.2).
  It registers with its first claim, with its slots, capabilities and toolchains. There is no
  warm-up step: toolchains install themselves on a first job (M17.3), and `mulebox warm` fills a
  project's caches on whichever machine takes it.
- The cluster holds as many jobs at once as its online workers have slots, and never fewer than
  the coordinator machine's own `slots` (`workers.cluster_limit`); each worker keeps to its own.
- Replace a machine: `mulebox machine drain` (finishes current work, takes no new jobs; a
  `workers.draining` column, schema 15), stop it, then `mulebox machine remove`, refused while
  it is online or has jobs, as its next claim would bring it back. A drain holds its GitHub runs too
  (the owner, 2026-12-27, M16.24; before 1.204.5 one still started in a free slot): the run waits in
  line until the resume and says why, on GitHub's side for a runner in `jit` or `once` mode (M16.12), in its
  hook, with GitHub's time limit counting, for one in `listen` mode or isolated. The runners stay registered.
  Moving the coordinator is a documented manual step (docs/install.md).

### Which node runs a job (the user's ask, 2026-11-14)

Nodes ask for work and the coordinator never assigns it, so the project never chooses a node
and nothing has to know which nodes are idle: a free node asks within seconds. When a node asks,
it gets the first job in line it can run (needs, a free slot, its branch not busy), unless
another node that is free right now should have it (`coordinator/node_choice.py`):

1. **Priority** (M23.4, Node settings): a node ranked above that offers the job's needs, for
   `GRACE_S` (30 s).
2. **The branch's node:** on the same level, the node that ran the branch's last job, for
   `HOLD_S` (10 s). Its project folder already holds the branch and its set-up dependencies
   (Project folders), so a job there sends only what changed and skips `setup`; on another node
   the branch starts from nothing. Read from the job history, no new state.
3. **Room:** else, on the same level, a node with more free slots than the asking one, for
   `HOLD_S`. A tie takes the job at once. Free slots, not CPU readings: a slot is what a node
   promises a job, and a reading moves with every job's own phases.

Each wait counts from the first time a node left the job (`jobs.deferred_at`, schema 23), not
from its arrival as before 1.21.0, so a job that waited behind a busy line still gets its
preferred node, and a node that can never take it (an upgrade ahead of it, a GitHub slot) holds
it up at most that long. The waits are short as the preferred node is free and asks every few
seconds.

**`--on <node>`** (`check`, `run`, `warm`): the job is for that node alone, in `pinned_worker`
as a runner slot is, so none of the above applies and no other node takes it, however long it
waits. Refused at submit for a name no node has or a node without the job's needs. A result
counts as already tested (Results an agent need not repeat) only if it ran on that node. The
coordinator echoes `on`, and a client whose coordinator does not cancels the job, as one older
than this would run it anywhere. GitHub runs choose their node through their runner's labels
(docs/install.md, Which node runs a CI job).

**The system** (M25.6, 1.23.0): a job runs only on a node of the system its project was set up
for. Found 2026-11-14: a Mac node took a Linux project's jobs and one failed, as its
`node_modules` held x86-64 packages from the Linux node and the Mac's Docker is arm64. Each
worker offers `linux` or `macos` as a capability (`common/systems.py`), and the coordinator adds
that need to every job at submit (`needs.required`): `macos` for a job that needs `xcode` or
`simulator`, else `linux`, or what `.mulebox.yml` says in `os:`; `os: any` adds none, for a
project that runs the same on both. The coordinator adds it, not the client, so a client of any
version gets the rule, and an older coordinator ignores the field. A worker older than 1.23
offers no system and is read as `macos` if it offers `xcode` or `simulator`, else `linux`, so a
mixed cluster keeps running. The chip (`arm64`, `x86_64`) is not part of it: Docker images and
toolchains differ by chip too, but a node's own folders are set up on that node, and the
failure seen came from moving between systems, not between chips of one.

**Dev mode** (1.23.0, the user's ask, 2026-11-14): a node being set up or tried out takes no
project's jobs by accident. With `dev = true` in its `node.toml` a node claims only jobs pinned
to it, `--on` and its own runners' slots and upgrades; no other node waits for it (above); a job
only such a node could run waits with the reason and the fix. Set by `mulebox setup --dev` for a
new node, or from afar like `slots` (Node settings, below), where asking for it counts at once,
before the node has written it. The coordinator's own node can never be in dev mode: every job
goes through it, so `node.toml` refuses it there and a change from afar is refused.

### A node that rests (M23.5, the user's decisions, 2026-11-25)

A node that cannot set a job up fails every job it takes with exit 5, while a healthy node
beside it could have run them; with one node, each agent learns the fault only from its own
failed job. Seen: Docker Desktop not found by the service (1.17.16), ssh blocked by macOS's Local
Network privacy (1.17.17), a full disk (M16.2). mulebox is a tool for agents, so a rest is
never only a refusal: it says what is wrong and what the agent can do about it.

- **The node checks itself and takes no job while a check fails.** Checks, each with a short
  time limit (`worker/health.py`): the disk of its roots has at least `min_free` (5 GB, a node
  setting, set from afar); the roots can be written; `git` runs; the
  executor answers (systemd's user manager, where jobs run as its units; process groups, as on
  macOS, need nothing outside the worker); Docker
  answers (`docker info`), only on a node that offers `docker`; Xcode answers
  (`xcodebuild -version`), only on a node that offers `xcode`. Toolchains are not run: they
  install themselves per job (M17.3), and a broken one fails only the jobs that pin it.
- **Disk: a warning long before the floor.** The user is warned when a node's disk has under
  10% free, or 10 GB on a small disk, whichever is more (the worker reports its disk's size beside
  its free space): in the dashboard's strip and in every agent command from a project, as M16.2's
  10 GB warning did. The node's own cleanup (Disk use and cleanup on its own) runs at once when
  free space falls under 10%, and again just before a rest for disk, so `min_free` is reached
  only when cleanup could not help.
- **When.** At the worker's start, every 5 minutes while it is up, at once after any job
  failed to start, and at once when its `min_free` changes (1.42.1). A failing check is tried
  again every minute until it passes.
- **One part down is not the whole node.** A failing Docker or Xcode check withholds only that
  capability: the node still takes jobs that do not need it. Disk, roots, git and executor
  stop all claims. This is the rest.
- **The worker decides, the coordinator shows.** A resting worker claims with no free slot (and
  its real `slots`), so it stays seen and gets its settings and orders, and takes nothing. It leaves a
  withheld capability out of what it claims with, so no coordinator, old or new, gives it such a
  job. It reports `health` (each failing check, its message and since when) with every claim and
  heartbeat; the coordinator keeps it in `workers.health` (schema 33). A withheld capability
  still counts at submit, so a job is not refused for a passing fault: it waits, and its reason
  says "build-1 is resting: Docker does not answer (since 10:42)" with the fix. A worker older
  than this reports nothing and reads as healthy.
- **A failed start goes back in line once.** When a job could not start and the check right after
  it fails, the fault is the node's, not the job's: the job is queued again (a new attempt, a
  line in its log) for any node to take, at most once, then exit 5 as today. Its log goes on
  where the first try's ended (`log_offset` in the claim), so it goes only to a worker of 1.41 or
  later. Not a state a worker may ask for: only the coordinator puts a job back, for this reason. When the check
  passes, the failure is the job's own (a refused compose file, a version that does not exist, an
  image not found), and exit 5 stands.
- **A streak with no failed check.** Some faults no check sees. Three jobs of two or more projects
  in a row that could not start on a node, within 15 minutes, rest it for 10 minutes; then it
  takes one job at a time, and a job that starts its command ends the streak (one that fails
  again rests it again). One project failing three times is that project's.
- **Help for the agent.** Every failing check carries a fix in plain words and, where there is
  one, the command: "start Docker Desktop on build-1, or ask your user to", "free space on
  build-1: `mulebox storage clean`", "turn linger on: `loginctl enable-linger alice`". The agent
  sees it in `check`, `wait`, `status` and `events` while its job waits, and in the exit 5
  summary when a retried job could not start again. What it can do itself is named first: send
  the job elsewhere with `--on <node>` when another node offers its needs, or run `mulebox
  machine check <node>`, which runs the node's checks now and reports them, so after a fix the
  node takes jobs at once rather than at its next minute.
- **GitHub runners go on.** A resting node's runners still get their slots: GitHub has already
  given the run to that runner, so a refused slot would leave the CI run hanging. A pause is the
  owner's word and does hold them (M16.24).
  With the `container` floor every job runs in Docker, so there Docker down rests the whole node.
- **Where it shows.** `mulebox machine list` (state `resting` and the reason), `mulebox doctor`,
  a waiting job's reason in `status`, `queue` and `events`. The coordinator's own node may rest:
  it still coordinates, it only runs no job.
- **On the dashboard** (the user's pick of design-system/resting/, 2026-11-25: Fable's mix). The
  notices say each problem once, on every page, in the node's own words with its
  fix, since when, Check now and, for disk, Open Storage: a node that rests stops work, so it is
  the one red line kept above the panels; one that only holds back Docker or Xcode, and a disk
  under 10% free (or 10 GB) long before, are amber notices behind the header's mark (M33.6;
  first all lines of a strip above the panels). The Machines box shows the state's icon (a bed for resting) and a triangle beside a node
  that holds something back; the Machines page a second row under such a node, always open, and
  its withheld tags struck out; a waiting job says in a few words which node holds it, leading to
  the strip, and "back in line once" when its node could not set it up. The node's settings
  window has a Health tab: every check it runs with what it found, and `min_free`.

## A key of mulebox's own (M27.12, the user's decision, 2026-12-06)

Before this, every mulebox command on a dev machine went over the user's own ssh login, a key
that gives a shell on the node. Now `mulebox setup` (or `mulebox device add` on a setup that
exists) makes a key for mulebox alone, `~/.mulebox/keys/device` (ed25519, 0600, made once and
never overwritten), and adds it to the node's authorized_keys as one line, as worker keys are
written (`coordinator/device_keys.py`, sharing `coordinator/authorized_keys.py` with
`worker_keys.py`):

    command="<home>/.mulebox/bin/mulebox ssh-gate --device <name>",restrict,port-forwarding,permitopen="127.0.0.1:<port>",permitopen="localhost:<port>",permitlisten="127.0.0.1:1" ssh-ed25519 AAAA... mulebox-device:<name>

- **The name** is the dev machine's host name, as its jobs already carry it in `client`
  (`--name` sets another). The gate names the caller from the line, never from a message: a
  device's `submit` and `hold` get its name as `client`, and so does its `dev_machine` word
  (`principal.stamp`).
- **The gate** (`coordinator/device_gate.py`) runs only `mulebox rpc`, the three upload steps
  and `rpc-download-files` of a job, `mulebox version` and `mulebox project-home list --json`
  (`mulebox projects`, read only); a shell, any other command or argument is refused with
  `device.key_refused`, exit 2. Uploads and kept files go only for a job this device sent.
- **The dashboard's tunnel** stays on the device key, allowed to the dashboard's port and nothing
  else (`permitopen`, the port from the node's node.toml when the line is written). The other
  choice, keeping the tunnel on the user's own key, would leave a shell key in daily use for
  something a narrower key can do. `permitlisten` names port 1, which no user may bind, so the
  key opens no port on the node (`-R`): authorized_keys has no word for none. `restrict` keeps
  off a terminal and agent and X11 forwarding. A changed dashboard port needs `mulebox device
  add` again, which rewrites the line.
- **On the dev machine** `device.toml` beside client.toml names the key and the device
  (`common/device_config.py`). It is a file of its own because client.toml refuses unknown keys,
  so an older mulebox on the same dev machine still reads its config (and uses the user's login).
  Without the file nothing changes. With it, mulebox's ssh calls offer only that key
  (`-i`, `IdentitiesOnly=yes`), read no ssh config (`-F none`, with the node's address, port,
  user, proxy and known hosts taken from `ssh -G` once), and share a connection of their own at
  `~/.mulebox/keys/cm-%C` (`common/device_ssh.py`). Both close a way back to the shell key: an
  `IdentityFile` in the user's config is offered after the device key, so with the device's line
  taken off ssh logged in with the user's key instead (seen on the real node, fixed before release),
  and a user's `ControlMaster` would carry the request over the user's open connection.
- **The owner's requests** (draining, resuming or removing a node, changing node settings,
  answering a space request, `mulebox agents`) keep going over the user's own login
  (`connect(owner=True)`), as do setup, upgrades and `mulebox runner`: the device key cannot send
  them. This does not keep an agent on the dev machine from the owner's commands, as the user's
  key is still there; it keeps the shell key out of the requests made all day, and makes a dev
  machine that holds only a device key a real limit (the start of M29's LAN role).
- **Removing** a device's line (`mulebox device remove [name]`, or by hand on the node) cuts it
  off at its next connection; the dev machine's own `device.toml` goes with it when it is its
  own key, and mulebox then uses the user's login again. `mulebox device list` shows every
  device key on the node with its fingerprint.

What a device key may send, by message (`principal.LAN_DEVICE_MESSAGES`, default deny):

| Message | Device key | Why |
| --- | --- | --- |
| `submit`, `status`, `watch`, `logs`, `cancel`, `job_ok`, `take`, `group`, `heartbeat` (client lease only) | yes | an agent's jobs |
| `queue`, `history`, `projects`, `machines`, `stats`, `usage`, `storage`, `reach` | yes | reads; `reach` is `mulebox doctor` |
| `job_control`, `hold`, `queue_rules`, `project_pause`, `project_order`, `storage_keep` | yes | the line's and the projects' controls the CLI offers; folders only inside mulebox's roots; `job_control`, `cancel` and letting go of a hold only on jobs it sent; `queue_rules` read, a change only with the user's code (Who may boost) |
| `asks` | `read` and `ask` | never answer an ask or set `mulebox agents` |
| `machine` | `check` | not `drain`, `resume`, `remove` |
| `node_settings` | read only | no change of any setting |
| `drain`, `upgrade` | no | setup and upgrades, the owner's |
| `claim`, `job_update`, `log_chunk`, `steps`, `result`, `reserve`, `acquire`, `release`, `runner_jobs`, `taken`, `order_done` | no | a worker's or a runner hook's |
| replies, `error`, `upload_done`, `claim_none` | no | not requests |

## Who may boost (M16.13, the user's decisions, 2026-12-10)

Boosting a job, or moving it first, puts it ahead of everyone else's; an agent that does it on
its own judgment, again and again, takes the node from the owner. Decided by the user after
Fable's and Sol's opinions; built in coordinator/steer_rules.py.

- **An agent asks first.** The skill has the agent ask the user, naming the job and what the
  boost would change, and run `boost`, `first` or `up` only on the user's confirmation of that
  question (yes, agree, go ahead or the like); silence, an earlier yes to something else or the
  agent's own judgment is no confirmation. This is a rule the agent follows: mulebox cannot see a
  conversation.
- **Its own jobs only.** A dev machine's key may cancel, pause, resume, move back and end the
  boost of the jobs it sent, and let go of its own holds; another's job, a GitHub run included,
  is the user's (`job.not_yours`). Boosting its running job is refused while another's job holds
  the boost on that node, as the boost would be taken from that job. Whose a job is comes from
  the key that sent it, kept at submit as the job's `sender` (job_marks.py): the key's
  fingerprint, which the gate reads from the key's own authorized_keys line (the one line with
  `ssh-gate --device <name>`, the command sshd ran for that key; device_keys.fingerprint_of), or
  from away the certificate's fingerprint the gateway names. The line itself is as before, so an
  upgrade that goes back by itself leaves every device key working. The name is for display: a
  new key given an old name is another, and the same key given a new name is the same. Never
  from the message and not from `client`: a job the owner sent through their own login is no
  key's. Jobs with no sender (sent before this, or through a key whose fingerprint is not known,
  such as two lines of one name) are the user's.
- **Two in a row, then a code.** A lift (`boost`, `first`, `up`) is counted per project: the
  coordinator marks a job lifted the first time a lift changes it (`job_marks.lifted_at`), and
  counts the project's lifted jobs since one of its jobs (or GitHub runs) last ran to its end
  with none: passed, or failed with any exit but 5 (it never started); a job cancelled,
  interrupted or stopped at its time limit, even just after a node claimed it, resets nothing.
  Two go as asked; the third is refused with `boost.code_needed` unless the user's 2FA code
  comes with it (one use). The code is the user's to type: the skill has the agent ask the user
  to run the command at their terminal, where the CLI asks for it unshown, never for the code in
  the chat (`--code -` reads one from stdin for scripts), and its fix offers a higher level for the project (the Order rules' -3 to
  3), which the user sets. Lifting a job already lifted counts nothing new; every lift counts,
  the owner's too, but only a key's is held to it. The count and the write are checked again in
  one transaction, so two lifts sent at once cannot both pass as the second. Everything else that
  could refuse (whose the job is, its state, a move it cannot make, another's boost, a lift that
  would change nothing) is checked before the gateway is asked, so a code is not spent on a
  refusal. The gateway is too slow to ask inside the write, so a job that changes in that second
  (a node claims it, or the job ahead goes so the lift would change nothing) is checked again
  there and refused, saying the code was used up and the lift not done. A lift after a code is
  stamped at its write (the request's time plus the gateway's), so a job of the project that
  ended meanwhile does not hide it from the count.
- **The order rules are the owner's** (the user's decision, 2026-12-10). A key reads them;
  setting or resetting them (`queue_rules`, such as `mulebox project priority`) needs the same
  code (`order.code_needed`, checked once the change is found valid), or is done on the
  dashboard. So the higher level a refused lift offers is the user's to set.
- **Announced.** A coordinator with these rules says `features: ["steer-rules"]` in its
  `job_control` and `queue_rules` replies. Before a lift or a change of the order rules a newer
  CLI reads them (`queue_rules` get); an older node, which counts no lift and takes no code (or
  refuses the read, being older than the order rules), is said before the request goes, and
  gets no code (`node_rules: false` in `--json`).
- **No new schema version.** The two marks are a table of their own, `job_marks`, made with IF
  NOT EXISTS beside the others, not columns of `jobs`: an older mulebox ignores the table, so the
  version before an upgrade still opens the store when the upgrade goes back by itself (Upgrades
  on trial); a new version would be refused by it (migrate.SchemaTooNew).
- **Where the code is checked.** The 2FA secret lives only with the gateway (2FA, asked once).
  The coordinator sends it a `confirm` request the way `mulebox remote-gateway` does (sudo to the
  gateway's user, gateway_admin.py): the gateway takes the code once, whatever it was for (the
  step used is the secret's), counts a wrong one per key (`steer key <fingerprint>`, the `asker` the
  coordinator names), apart from pairing's `home`, so a key that guesses locks out only its own
  confirmations (the 5th wrong one, for 15 minutes), never another device's, pairing or away
  mode, and writes
  `confirmed` with what it was for in its audit log. The coordinator never reads the secret.
  Codes are taken only from the gateway's own store: in the store for trying remote access out,
  under the node's user, a job could read the secret, so a code there proves nothing and is
  refused (`remote.two_factor_unset`). A node without remote access set up has no 2FA: there a
  third lift in a row from a key is done by the owner, on the dashboard. An older gateway does
  not know `confirm` and is said too old (`node.too_old`).

What mulebox cannot tell: the owner's own `mulebox boost` at a terminal and an agent's are the
same command, through the same key, on the same dev machine. So the rules hold every request
through a dev machine's key (`lan-device` at home; from away `job_control` is refused, and
`cancel` keeps to the jobs the device sent), which is what the CLI uses
all day, the owner typing included (at a terminal the CLI asks the code itself), and none from
the owner's side: the dashboard, which reaches the coordinator on the node, and the owner's ssh
login (`connect(owner=True)`, and every dev machine with no key of mulebox's own). That second
path is the limit of the rule: an agent on a dev machine that holds the user's shell key can reach
the coordinator as the owner, as A key of mulebox's own says, and a dev machine set up before
1.65 with no device key goes as the owner for everything. A dev machine whose agents should be
held to it gets a key (`mulebox device add`).

The dashboard is the owner's and unguarded (the owner's decision, 2026-12-10, after Sol's
review). It stays sign-in free and acts as the owner, and any program on a dev machine can reach
it: through the device key's tunnel, and on the LAN address where it listens there. So these rules
bind the agents that follow the skill and requests through a key; they do not stop a program that
drives the page. What the page does is at least kept, with its origin: the dashboard runs
`mulebox rpc --from-dashboard` (a key's gate cannot add the flag), and every `pause`, `resume`,
`first`, `up`, `down`, `last`, `boost`, `normal`, `cancel` and hold release that changed something
is a row of `steer_log` (job, action, origin `dashboard`, `owner`, or `device <name>`, when),
shown by `mulebox status` and its `--json` (`steered`); a change of the order rules or a level is
a row too, with what was asked, in the `history` of `queue_rules` replies and the last line of
`mulebox queue rules`. Like `job_marks`, a table of its own with no new schema version.

## When a waiting job starts (M16.13, the user's ask, 2026-12-10)

A waiting job said its place, the jobs ahead and how long it usually runs, never when it would
start. Now every waiting row gets a start and an end estimate ("starts in about 18m, done in about
25m"), and what would change it. Built in coordinator/start_estimate.py (the line is played in
estimate_time.py), read by `status`, `queue`, `--json` and the dashboard.

- **Slot by slot.** The line is played forward on each node as the coordinator would grant it:
  each slot is free when its running job is due to end (its start plus its usual length, or now
  when it is past it); each waiting row, in line order (the order mode and its rules, line.py),
  takes the first slot to come free on a node that could run it (`line.runnable_on`; a GitHub run
  or a job sent `--on` only on its own node), and holds it for its usual length. A node running a
  boosted job takes nothing until that job ends; a waiting upgrade takes the whole node for its
  usual length. The figures are rounded to the minute and said "about".
- **Never guessed.** A row with no usual length (fewer runs than `usual.MIN_RUNS`, or none) gets
  no end, and every row that could only start after it gets no start: their answer says which job
  ahead has no history (`unknown_ahead`), as the order rules say "no usual length yet". A paused
  job, or one of a paused or held project, gets none, as it starts only when resumed.
- **Sizes.** On a node that reported its cores and memory, a row starts at the first time a slot
  is free and its size fits beside what still runs there then, a job with no size counted as a
  slot's share (estimate_room.py, since 1.112.1). As the node keeps its room for the first job
  that does not fit yet, no row behind it starts there first.
- **One job in a branch's folder** (since 2026-12-24). A project's folder for a branch holds one
  agent job at a time, on any node, in a slot or beside them; a shard has a folder of its own, and
  a GitHub run takes none. One rule says so (`groups.held_by`) for the claim, a GitHub run's grant,
  `branch_busy` and the estimate. A waiting row whose folder is held starts when that job, running
  or ahead in line, is due to end, or later when no slot is free then. Meanwhile it keeps no
  slot and no room, so rows behind it start first, as the claim passes it over; an upgrade behind
  it waits for it. With no known end for the job in the folder there is no start, and
  `unknown_ahead` names that job. When that job's end is what the row waits for last, `after` names
  it: past its usual length `start_s` stays 0 until it ends, so the CLI says "starts as soon as
  X on its branch ends" and the page "when free", never "now". A waiting row reserves no folder, as
  the claim gives one to a running job only: of two jobs of one branch, the one that can start first
  does. So this is played by time (estimate_time.py), the line gone through again at each moment
  something ends. A boost lets go of no folder: its start is never before
  the job in it is due to end, and none is offered when nobody knows that; nor is another node.
- **A job past its usual length** may end at any moment, so its slot counts as free now, but no job
  starts in it yet. A row that gets such a slot, with no other free, has `start_s` 0 and `late`,
  that job, and the CLI says "starts as soon as X ends, past its usual length"; the page as above. A
  boost that would get such a slot is offered with no figure (`boost` without `start_s`): it goes
  first. It holds its cores and memory too: a row that fits in an empty slot only once it ends says
  `late`, not now.
- **What a claim asks is apart.** When a job left to other nodes would start there (node_choice.py)
  is played by slots and sizes in line order (`estimate_play.play`), without folders, late jobs or
  light places, so no change to what people are told moves a claim.
- **The light place** (light_place.py) is played with the line: a light row takes it when it
  comes free before a slot would, and holds its folder like any other. As in the claim, none
  starts there during an upgrade, behind one that waits, or while a boosted job runs on the node; an
  upgrade waits for the job in it, also when the place was switched off since.
- **Left out, said so.** The quick place for a waiting row, the cluster's limit and holds that wait
  in line are not played: an estimate is about, never a promise. A slot of a node that
  is offline, paused or resting counts as never free.
- **What would change it.** `choices`, each with the start it would give: `boost` (moved ahead of
  every waiting row that is not boosted, as job_control.py does; for an agent the skill says to ask
  the user first, Who may boost), `elsewhere` (another online node that offers what the job needs
  and has a slot free now, for a job sent `--on` a node), and for a GitHub run `github` (GitHub's
  own runners, by the workflow's `runs-on`, which the project's agent proposes and never changes
  unasked). The skill has the agent give them to the user when the start is far (15 minutes or
  more), never pick one itself.
- **GitHub's limit.** A GitHub run whose estimated end passes its time limit, counted from when
  GitHub started its clock (views.github_clock, M16.12), is said likely to be cancelled
  (`likely_cancelled`).
- **The wire.** `estimate` on a queued job in `status` and `queue` replies: `start_s` and `end_s`
  (seconds from the reply's `now`, absent when not known), `after` (the job in its folder whose end
  it waits for), `late` (the job past its usual length whose slot it waits for), `unknown_ahead` (job ids, at most 3),
  `choices` (`kind`, `start_s`, `node` for `elsewhere`) and `likely_cancelled`. An older client
  ignores it; an older coordinator sends none, and the client says nothing.

## A boost that reaches every part of a job (M16.14, decided 2026-12-16)

Why. A boost sets a weight, and cgroup v2 weighs a group only against its siblings. A job's
parts sit in different places: an agent job's own processes in a user unit
(`user.slice/user-<uid>.slice/user@<uid>.service/app.slice/mulebox-job-<id>.service`, CPUWeight
50, worker/systemd.py), a GitHub run's in its runner's user unit (`.../app.slice/
app-mulebox\x2drunner.slice/mulebox-runner@<name>.service`, services/systemd.py), and every
container (an isolated job, Compose services, a runner's workflow containers) in Docker's
`system.slice/docker-<id>.scope`, isolated ones with `--cpu-shares 512` (cpu.weight 20,
common/confined.py). A boost raises the unit to 10000 (worker/systemd.py, services/systemd.py)
and the containers' shares (worker/controls.py, runners/runner_controls.py), each inside its own
parent. Where two jobs meet is the top: `user.slice` and `system.slice`, both cpu.weight 100, so a
boost there changes nothing.

Measured 2026-12-16 on the real node (cgroup v2, Docker's `systemd` cgroup driver): a GitHub run
burning every core on the host, boosted from the dashboard, got 2.7 then 2.3 of 8 cores, while an
isolated agent job burning every core in its container, not boosted, got 3.8 then 4.9. Also, a job
with ten containers has ten weights in `system.slice`, and an agent job's boost never reached its
Compose services at all. And the isolated job, alone on the node, read 6.0 cores as job CPU while
the machine read 7.8 (Usage, below).

So every job goes in a slice of its own under one slice of mulebox's, made by a small root service
installed once. Not polkit: a rule letting the owner's user start system units cannot check a
unit's properties, and a transient unit with `User=root` would be root for anyone who can reach it.

### The layout
- `mulebox.slice`, a unit file of mulebox's (`/etc/systemd/system/mulebox.slice`), a sibling of
  `user.slice` and `system.slice`. Its CPUWeight and IOWeight are a node setting (`slice_weight`,
  node settings on the dashboard and `mulebox machine config`), 50 by default, so all jobs
  together yield to the owner's own session as a job unit does today; 100 suits a node with no
  desktop.
- One slice per job under it, `mulebox-<ULID>.slice` (the job id's ULID, 26 characters with no
  dash; systemd reads every dash in a slice's name as a level, so `job-` is left out). It holds
  the job's host unit and its containers.
- Weights in a job's slice are 100 normal and 10000 boosted (cpu.weight and io.weight). A boost
  raises that one slice: under load the boosted job wins its siblings, idle cores still go to
  whoever wants them, and a job of ten containers weighs as one job. A container placed there gets
  no `--cpu-shares`; the slice carries the job's weight.
- IOWeight acts only where the disk's scheduler honours it (BFQ, or io.cost); not in the done-when.

### The service
`mulebox-slices`, a Rust program (`crates/mulebox-slices`, no `unsafe`, in lockstep with VERSION),
in `/usr/local/lib/mulebox-slices/<version>/` behind `/usr/local/sbin/mulebox-slices`.
- **Units.** `mulebox-slices.service`, a system unit, which binds its socket itself (step 2). The service runs
  as root with no capability beyond what systemd asks of a caller that manages units (step 0 says
  which), `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome=yes`,
  `RestrictAddressFamilies=AF_UNIX`, a system call filter. It opens no file of the owner's and runs
  nothing itself, never a shell: it only asks systemd, over D-Bus (zbus, if `cargo deny` passes
  it), to start, set, freeze and stop units in `mulebox.slice`.
- **Configuration.** `/etc/mulebox/slices.toml`, root's, written at install: the owner's uid (the
  one identity every unit runs as) and the protocol versions. No request changes it.
- **Who may call.** `/run/mulebox-slices/socket`, the owner's, mode 0600, and the peer's uid by
  `SO_PEERCRED`: the owner's only. Nothing finer: a job already runs as the owner, who is in
  Docker's group, and can rewrite the worker itself, so telling the worker from a job of the same
  uid would protect nothing. Instead any caller of the owner's uid gets only what the fixed
  properties below allow: units that run as the owner in `mulebox.slice`, and their weights.
- **Requests.** One JSON object a line, at most 1 MiB, `v` in each. Answers `{"ok": true, ...}` or
  `{"ok": false, "code": "slices.<name>", "message": ...}`. A slot is a job's or a round's ULID
  (`[0-9A-HJKMNP-TV-Z]{26}`) or a listening runner's name.
  - `hello`: its version, protocol versions, features, the owner's uid.
  - `open {slot, level}`: makes the slot's slice with the level's weights; at most 64 open.
  - `start {slot, kind, argv, cwd, runtime_s}`, with three files passed by `SCM_RIGHTS`: the job's
    environment, its stdout and its stderr. A transient system service named by the service from
    `kind` (`mulebox-job-<slot>.service`, `mulebox-run-<slot>.service` for a runner's round,
    `mulebox-listen-<name>.service` for a listening runner), `Slice=` the slot's, and fixed
    properties: `User=` and `Group=` the owner's (systemd adds their groups),
    `KillMode=control-group`, `TimeoutStopSec=10s`, stdout and stderr the passed files, so root
    never opens a path of the owner's (`StandardOutput=append:` would).
  - `level {slot, level}`: `normal` or `boosted`; `share {weight}`: `mulebox.slice`'s, 10 to 100.
    No other number crosses the socket.
  - `freeze {slot, on}` (pause, as today), `close {slot}` (stops the slot's units and its slice,
    and resets a failed unit once the worker read it), `list`.
- **No secret in a unit's properties.** A system unit's `Environment=` and `ExecStart=` are
  readable by every local user over D-Bus (`systemctl show`); a user unit's only by the owner. So
  no unit has an `Environment=`: the worker writes the job's environment to a sealed memfd passed
  as the unit's stdin, and `argv` begins with mulebox's launcher (`mulebox-slices exec-env`, from
  the same root-owned folder), which reads it, puts `/dev/null` on stdin and runs the rest. `argv`
  carries only the launcher, the job's script path and mulebox's own words, never a value of
  `[job_env]`. Other local users can still see unit names, the working folder's path and the
  command's path. Checked: `argv` non-empty, no NUL, at most 256 KiB; the environment at most 512
  names (as worker/systemd.py checks them) and 512 KiB, by the launcher before it runs anything;
  `cwd` absolute with no `..`, entered by systemd as the owner (step 0 confirms); `runtime_s` 1 s
  to 7 days or none.
- **Audit.** One journal line (`SYSLOG_IDENTIFIER=mulebox-slices`) per request that changed
  something or was refused: the peer's pid, the request, slot, unit, outcome, code. Never an
  `argv` past its first word, nor anything of the environment.
- **Absent or older.** The worker asks `hello` at its start and after a lost connection. No
  socket, a refused uid, or no protocol in common: today's layout, said once in the worker's log,
  in `doctor` and in node settings. A newer service speaks the versions before it for a while
  (Versions); a feature is used only when `hello` names it.

### Placing each kind of job
- **An agent job's host unit.** A third executor beside systemd.py and darwin_exec.py
  (worker/slice_exec.py, the same interface): `open`, then `start` with its `out.log` opened by
  the worker. Its state is read with `systemctl show` at the system level, which needs no
  privilege; `freeze` and `close` go through the service.
- **What a job unit lacks.** A system unit with `User=` has no login session: no
  `XDG_RUNTIME_DIR`, no session bus, so no credential helpers that use it and no `systemctl
  --user`. Step 0 lists what today's user unit gives a job (`systemd-run --user env`) and checks
  that jobs still find every tool the owner has (M16.7, tool_path.py); what the worker can pass in
  (such as `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` while the owner's manager runs) goes in
  the environment, and docs/troubleshooting.md says what does not.
- **An isolated job's container.** `docker create --cgroup-parent mulebox-<slot>.slice` in
  isolated.py, with confined.py's options but `--cpu-shares`. Docker makes its scope there.
- **Compose services.** The model compose_file.py makes for the job gives every service
  `cgroup_parent: mulebox-<slot>.slice`; a service's own `cgroup_parent` is replaced, said in the
  log. An image built by `build:` runs in Docker's builder, outside the slice: not boosted and not
  counted, as today.
- **A listening runner.** A system unit, `mulebox-listen-<name>.service`, in a permanent slice of
  its own, `mulebox-runner-<name>.slice` (the name systemd-escaped, so a dash in it adds no
  level), in place of the user unit `mulebox-runner@<name>`; the worker starts it at its own start
  when it is not running. It runs one job at a time, so while a run goes the whole slice is
  boosted, and set back when it ends. No process moves.
- **`jit` and `once` rounds** (jit_host.py, once_host.py) start with `open` and `start` (`kind`
  run) in a slice of the round's own; the worker keeps which job a round serves.
- **An isolated runner's place** (place_container.py) is made before GitHub gives it a job, so
  each round gets a slice of its own at creation, mapped to its job once the bridge reserves.
- **A host runner's workflow containers** (`container:`, `services:`, Compose from a step) are made
  by the runner's own Docker calls, with no place for mulebox to name a parent. They stay where
  Docker puts them, boosted by their shares as today, and the run's activity says `boost_reach`
  `partial` with how many containers are outside. A job's own `docker run` with no label is
  outside the same way.
- **A macOS node** has no cgroups: its boost stays what it is (darwin_exec.py, the containers'
  shares), `boost_reach` `best-effort`.

### Boost and unboost
The coordinator decides as today: M16.9's one boost per node, M16.16's `boosts` setting, a GitHub
run one boost, equal weights between boosts (coordinator/boosts.py, job_control.py). Only the
worker's means change: JobControls (worker/controls.py) sends `level` for a job with a slot, and
docker update and set-property only for one without. Every round sets each slot to the level the
coordinator says, so a reply missed, or a level changed by anything else, is put right at the
next. A worker with slots announces the capability `job-slices` (as `project-retire`,
common/retire_feature.py), and a running job's activity says `boost_reach`: `full`, `partial`
(with `outside`, a count) or `best-effort`.

**Others yield** (1.145.0, seen on the node 2026-12-17). Weights alone fell short: with two jobs
each burning every core, the boosted slice at 10000 against 100 got 1.9 to 3.4 times the other's
cores, as the kernel balances weights per CPU and a job that starts many processes has them
placed without regard to weight. So while any slot is boosted, the service gives every other
slot systemd's idle CPU weight (`CPUWeight=idle`, `cpu.idle`) and the lowest I/O weight; in the
direct test the other job fell from 1.2 to 0.3 to 0.9 cores against about 5. The service keeps
which slots are boosted in memory, the one state of its own: the worker sends every slot's level
each round, so a restarted service has it back within one, and an older worker needs no change.
The owner's own session (`user.slice`, about 1.3 cores on the node) still comes first, by
mulebox.slice's weight, so a boosted job gets about 5 of 8 cores there, not 8.

**Others capped while it waits** (1.146.0, the owner's choice after drill 2). The idle weight
runs a slot only on time no other wants, but a job that never sleeps fills every gap a boosted
job leaves while it starts short processes: a boosted `date` loop got 2.7 cores against 3.8 for a
yielding busy loop, waiting for a core 44% of the time. So on each `level` the service reads the
boosted slices' `cpu.pressure` (`some avg10`) and the node's idle cores (`/proc/stat`, over at
least 2 s): from a wait of 10% (common/boost_use.py's figure) every yielding slot is also capped
to one core (`CPUQuotaPerSecUSec`, the slice's `cpu.max`); the cap lifts once the boosted one
waits under 10% with a core idle, or the boost ends, and nothing read never caps
(crates/mulebox-slices press.rs, linux/gauge.rs, service/weighing.rs). The decision is the
service's, from the kernel, so no worker or protocol changes: `level` answers `capped`, and
`hello` names the feature `press`. A yielding job the idle weight already keeps under a core
loses nothing to the cap.

### Cleanup, a crash, a power cut, going back
- **A job's end.** The worker reads the result, removes the job's containers by label as today,
  then `close`s the slot.
- **A worker crash.** The next worker reads the units under `mulebox.slice` from systemd and
  closes those of jobs and rounds it no longer holds, as cleaner.py sweeps orphan units today.
- **A power cut** (Sudden power loss). Transient units live in `/run`: none survive a boot. A
  container Docker restarts at boot by a `restart:` policy brings its slice back at the default
  weight; the label cleanup removes it as today, and the sweep the empty slice.
- **Upgrades.** The service ships in the signed release manifest and is installed and upgraded by
  `mulebox-gateway-upgrade` (Upgrading the gateway with no password), which learns its second
  program: verified from the same manifest, forward only, switched back by itself if the service
  is not steady 30 s after its restart. An upgrade on trial (M23.7) goes back as today.
- **Off.** `mulebox machine slices off` sets `slices = false` (node.toml, M23.9): new jobs and
  rounds take today's layout, and listening runners go back to their user units when idle. A
  downgrade to a version from before slices: turn them off first, as setup reminds.

### Installed once, opt-in
`mulebox setup <node> --slices` (and `mulebox machine slices on|off|status`) does what needs no
root and writes the rest as one script with one sudo line, as remote setup does
(client/remote_setup_script.py): the binary checked against the manifest's SHA-256, the units,
`mulebox.slice`, the configuration, the socket enabled. Each step looks first, so the line runs
again safely. A node without it keeps today's weights.

### Usage: job CPU that adds up
The isolated job's 6.0 cores against the machine's 7.8 is not explained by the code alone. What
the code shows:
- The machine's figure (activity.py, proc.busy_seconds) counts iowait, irq, softirq and steal as
  busy and everything on the node besides the job: its desktop, dockerd, the worker. A container
  at cpu.weight 20 in `system.slice` yields at once to anything in `user.slice` that wants CPU.
- Work done for a container outside its scope is never charged to it: dockerd and
  containerd-shim carrying its output (an attached `docker start -a`, and Docker's json-file log
  of the same lines), kernel threads.
- The job's figure (job_meter.py) sums the unit and each container listed by a `docker ps` asked
  beside the loop: a list late under load gives no reading and forgets the last one, and a
  container counts only from its second reading. These lose spans; they do not lower a figure.
So step 1 measures before it fixes: each round, beside the job's figure, the node's CPU split by
its top groups (`cpu.stat` of `user.slice`, `system.slice`, `mulebox.slice`, `init.scope`, and
what `/proc/stat` has beyond them), in the worker's log and in its machine report
(`cpu_split`), which names where the 1.8 cores went. The fix follows what it shows: for example
`--log-driver none` on an isolated job's container, whose output already reaches the job's log
through the attached client. With slices, the job's CPU is one counter, the job slice's
`cpu.stat`, made at the job's start, so it counts every part from the first second, needs no
container list, and is read in the same instant as the machine's.

### The card: "Boosted, using what it asks"
A boosted job using little looks like a boost that failed. Whether it is short of CPU is read,
not guessed: the pressure of its group (`cpu.pressure`, `some avg10`: the share of time any of its
tasks waited for a core), of the job slice, or of today's unit and containers without one.
Reported in the activity as `cpu_waiting_pct`. Under 10 %, the card's boosted line (M33.9) says
"Boosted, using what it asks"; with partial reach, "Boosted; 2 containers out of its reach"; on a
Mac nothing new. `mulebox status` says the same words, `--json` carries the fields. Works on
today's layout too, so it ships first. The card is built with the frontend-design skill loaded,
in the design system.

### Steps, each shipped on its own, with tests
0. **Trial on the node, by hand** (throwaway units, cleaned after): a transient slice under
   `mulebox.slice` with weights (or one made by naming it, its weights set at runtime, if this
   systemd refuses a transient slice); a system service `User=` the owner in it with stdin, stdout
   and stderr passed as files; a container with `--cgroup-parent`; the capability systemd asks of
   the service; `WorkingDirectory` entered as the owner; what such a unit lacks against today's
   user unit (no session, no `XDG_RUNTIME_DIR`, no session bus, credential helpers, `systemctl
   --user`) and that a job there still finds every tool the owner has (M16.7); two burners, one
   slice at 10000. And the node's CPU split while an isolated job burns alone.
1. **Usage and the card**: the split, the cause fixed, `cpu_waiting_pct`, the card's line and
   `status`, on today's layout. Unit tests over cgroup files in a temporary tree, the dashboard's
   tests, `npm run lint`.
   Built 2026-12-16, with tests: worker/cpu_split.py (each machine sample: /proc/stat's kinds,
   the top groups, all read or no split, and task time outside them; every 30 s the 8 busiest
   leaf groups, walked breadth-first within 600 groups and 50 ms, cgroup_leaves.py, marked
   partial when cut; cgroup v2 only; in `status`'s activity as `cpu_split`, for agent jobs and
   GitHub runs, and in the worker's log once a minute), `cpu_waiting_pct` (cgroups.py
   `waiting_pct`, the most of the unit's and the containers' `some avg10`, unknown when any
   part is; for agent jobs and GitHub runs), common/boost_use.py and the card's line (web/src/lib/output.ts), with the
   cores-free reading kept for a worker that does not send the wait. The cause of 6.0 against 7.8
   is not fixed: the code shows no cap and nothing that lowers the job's figure (no `--cpus`, no
   CPU quota; the meter's gaps lose spans, they do not shrink one), and of the candidates only a
   reading tells them apart: iowait (which activity.py's machine figure counts as busy, the
   dashboard's per-core figure does not), irq and softirq (a VPN's traffic), dockerd and
   containerd-shim carrying the job's output (`system.slice/docker.service`,
   `containerd.service`), or the desktop in `user.slice` winning against a container at weight
   20. The next drill reads `mulebox status <job> --json` (`activity.cpu_split`) or the
   worker's log while an isolated job burns alone, and the fix follows what it names
   (`--log-driver none` if dockerd's share is the gap).
2. **The service** (`crates/mulebox-slices`): protocol v1, the uid check, the slot cap, the fixed
   properties, the launcher, the audit; Rust tests of every refusal (another uid, a bad slot, a
   level or weight not allowed, an `argv` too long, an environment too large) against a fake
   systemd, and a test that no unit it makes has an `Environment=`; `cargo deny` for zbus.
   Built 2026-12-16, with tests: crates/mulebox-slices (protocol.rs, service/, unit.rs,
   names.rs, audit.rs, launcher.rs; linux/ for the socket, the seals and D-Bus). Decided while
   building:
   - Requests name their kind in `op`. Stateless: what is open is what systemd has loaded
     (`ListUnitsByPatterns` on mulebox's names), so a restarted or upgraded service knows the
     slots at once and the cap of 64 counts loaded slots' slices.
   - No socket unit: the service binds `/run/mulebox-slices/socket` itself (`RuntimeDirectory`),
     then gives it to the owner with mode 0600; bound by root with the default umask, nobody else
     can connect before. Socket activation would need a descriptor taken by number, which no
     crate gives without `unsafe` of its own or a dependency for it.
   - A runner's slice is `mulebox-runner\x2d<name>.slice`, `runner-` escaped with the name, so it
     is one level under `mulebox.slice` beside the jobs' slices; `mulebox-runner-<name>.slice`
     would put every runner in one `mulebox-runner.slice` weighing as one job. A slot that reads as
     a ULID is one; any other runner name may not hold a job or a round.
   - The service puts the launcher first itself (`<its own path> exec-env -- <argv...>`), so a
     unit always starts with it. The command goes as `ExecStartEx` with `no-env-expand`: systemd
     expands no `$`, so the worker stops doubling them for these units (step 4). Step 3's
     container trial confirms this systemd reads it.
   - The environment's memfd holds `NAME=value` entries each ended by a NUL, as
     `/proc/<pid>/environ`. The service reads only its size and seals from the descriptor
     (`fstat`, `F_GET_SEALS`: write, grow and shrink sealed, at most 512 KiB); the launcher reads
     it from its start, checks names and counts, puts `/dev/null` on stdin and runs the command
     with the entries over the unit's own environment. Exit 127 when it cannot.
   - `close` stops the slot's service (a failed one has its result forgotten) and then its slice;
     a stop is asynchronous, so the worker's sweep closes whatever is still listed.
   - `/etc/mulebox/slices.toml` holds `owner_uid`, `owner_gid` and `protocols`, read by a strict
     parser of those keys only; root as the owner is refused.
   - The audit line goes to the service's stderr (`audit {...}`), into the journal under the
     unit's `SyslogIdentifier=mulebox-slices` (step 3). Refusals are coded `slices.*`
     (error.rs); the worker's words for them and errors.md come with step 4.
   - zbus 6.6 with its `tokio` feature and no runtime of its own, on a one-thread Tokio runtime,
     and rustix 1.1 for the peer's credentials, the files passed and the seals: both Linux only,
     both through `cargo deny`. Not yet in a release: binaries.yml, the signed manifest's
     programs (tools/sign_release.py) and the release notes take the binary with step 3.
   After Astra's security review the same day:
   - Job units keep `NoNewPrivileges` off, the owner's decision (it breaks `sudo apt-get` in host
     workflows and setuid helpers such as Chromium's sandbox, which today's job units allow). The
     rest is fixed by what is left out: no `AmbientCapabilities`, no `CapabilityBoundingSet`, no
     `SupplementaryGroups` (the owner's groups come from `User=`); a test holds a unit's
     properties to an allowlist.
   - The three files by an allowlist (files.rs), read from each descriptor: the environment a
     memfd with every seal (write, grow, shrink and the seals), checked before its size; stdout
     and stderr a regular file or a pipe opened for writing, never a directory, socket or device.
     Else `slices.bad_fd`, audited.
   - Bounds: 16 connections (their places given back by a guard on every path, a panic
     included; a thread that cannot be made refuses its connection); a request line must end
     within 10 s of its first byte, a connection idle 10 minutes is closed; 20 requests a second a
     connection (`slices.rate_limited`); systemd asked one request at a time, at most 4 waiting
     (`slices.busy`). A request is read field by field with no tree of values, its command at most
     256 KiB in 4096 words, so one connection holds about 3 MiB at most.
   - The command reaches the program literally: no `$` expansion (`no-env-expand`), and systemd
     resolves no `%` specifier in a command set over D-Bus (it escapes them in the transient
     unit's file); `cwd` may hold no `%` at all. Step 3's container trial checks both on a real
     systemd, after a `daemon-reload` too; if `%` is expanded there, `start` refuses it in `argv`.
   - The socket's folder must be root's and no symlink (made 0700 if missing), then the owner's
     group's, mode 0750; the socket made under umask 0177, then given to the owner, mode checked.
     The service binds before it connects to D-Bus, and will not start otherwise.
   - The launcher starts from an empty environment: exactly the memfd's entries, nothing of the
     unit's (`HOME`, `USER`, `PATH` come from the worker, step 4); it refuses to run as root or
     with real and effective ids that differ.
   - Audit lines also for connections refused, transport failures and limits, at most 20 a
     second; those past it are counted and said in the next line (`{"suppressed": K}`).
3. **Install and upgrade**: the sudo line, `machine slices`, the upgrader's second program,
   `doctor`, the `slice_weight` setting; tried in a throwaway Ubuntu container with systemd, as
   M27.15's line was.
   Built 2026-12-17, the Rust and release half, with tests:
   - `mulebox-slices systemd-unit`, `slice-unit --weight <10..100>` and `config --uid <uid>
     --gid <gid>` print the service's unit, `mulebox.slice` and `slices.toml` (install.rs), so
     the root script writes them from the binary and formats nothing in shell. A weight out of
     range or root as the owner exits 2. The unit is the one tried on systemd 255 in an Ubuntu
     24.04 container: `CapabilityBoundingSet=CAP_CHOWN` alone is enough, and no
     `SystemCallFilter=~@privileged`, which killed the service with SIGSYS there.
   - `mulebox-gateway-upgrade` keeps two programs (layout.rs `Program`: name, lib folder, link,
     unit). Each has its own lock, `state.json` and version folders in its lib folder
     (program.rs). A program is upgraded when its link exists; a node with only slices, or only
     the gateway, is upgraded in that one, and with neither the run is refused. A state with
     `"previous": null`, as the install writes it, reads.
   - Every installed program is checked before anything changes: older than its own version
     refuses the whole run, and each binary's SHA-256 against the one signed manifest. A program
     the release does not have for this target is left as it is, and said; a release with none of
     the installed programs is refused. A program not installed needs nothing staged.
   - Order: the gateway, then the slices service, each watched 30 s after its restart. Each goes
     back alone: the slices service not steady is switched back while an upgraded gateway stays,
     and the other way round. The run then fails (exit 1) and says what each became; the next run
     finds the one that held already done and tries the other again. The upgrader replaces itself
     only when no program failed.
   - The last line names each program: `upgraded: mulebox-gateway 1.140.0 -> 1.141.0;
     mulebox-slices already 1.141.0`; `already` only when nothing changed.
   - binaries.yml builds, tries and packs `mulebox-slices` for the two Linux targets only (18
     archives); tools/sign_release.py expects it in Linux statements only (`LINUX_ONLY`), and the
     release notes name it.
   Built 2026-12-17, the client half, with tests: `mulebox setup <host> --slices`
   (client/slices_setup.py, slices_script.py, slices_commands.py) looks at each step (systemd and
   cgroup v2, this version's `mulebox-slices` in `~/.mulebox/bin/`, which `mulebox setup` now puts
   on every Linux node, the binary, the configuration, the units, the service and its socket),
   writes what needs root into one checked script with one sudo line (remote setup's line,
   naming its own script), and once the service runs turns `slices` on. `slices` and
   `slice_weight` are settings from afar (`machine config --slices --slice-weight`, the dashboard's
   Job slices panel, live from the next job). `mulebox machine slices status|on|off` reads what
   the worker reports (step 4's `slices` in the machine list). setup's upgrade, and an upgrade in
   line (upgrade_rust.py, worker/upgrade_gateway.py), stage each program the node has. The script
   was run as root twice in an Ubuntu 24.04 container with systemd, with binaries built from this
   tree: the first run installed everything and the upgrader, the second changed nothing, a changed
   script was refused before it ran, and the installed service served the trial client. Not seen
   yet: the upgrader upgrading the service on a real systemd, which needs a signed release after
   the first that has it. `doctor` says nothing of slices: `machine slices status` does.
4. **Agent jobs**: slice_exec.py, isolated and Compose placement, `level`, the sweep, the
   capability and `boost_reach`, the fallback; new error codes regenerate errors.md.
   Built 2026-12-17, with tests (a fake service on a Unix socket for the client): worker/
   slices_client.py (one connection under a lock, an answer within 10 s, a lost connection made
   again once, no second try after a timeout), slices_env.py (the job's environment and its
   sealed memfd), slices_state.py (whether slots are used, the fallback said once a reason),
   slice_exec.py (the executor), agent_slots.py (open, close, the sweep, the report), and
   common/slices_feature.py. Decided while building:
   - The executor on Linux is always `SliceExecutor`, wrapping today's: a job takes a slot when
     `slices = true` and `hello` names protocol 1, decided per job before its spec is made, as
     its containers must be named into the slot's slice; `open` is sent then, so the slice
     exists before any container starts. `RunSpec.slot` says which executor runs it. A slot that
     cannot open runs the job as before, logged; slices turned on or off apply from the next job.
   - The memfd holds the worker's own environment (a user unit's: HOME, USER, LANG, PATH,
     XDG_RUNTIME_DIR, the session bus) less what systemd gives its unit alone (INVOCATION_ID,
     NOTIFY_SOCKET, LISTEN_*, WATCHDOG_* and the like), the account's HOME, USER, LOGNAME and
     SHELL where missing, XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS when `/run/user/<uid>`
     has them, then the job's own values (`[job_env]`, PATH with the tool path). The command
     goes as it is, no `$` doubled.
   - A stop signals the unit's processes itself (they run as the owner): SIGTERM, SIGKILL after
     10 s. `close` would also stop the slice, and with it the job's containers, which the
     cleanup removes by label as today and a kept job keeps. Only processes it cannot signal (a
     `sudo`) leave it to `close`. The slot is closed after the cleanup, with a rerun's home's;
     a failed unit stays loaded until then, so its result is read first.
   - A boost sends `level` with every reply, boosted or not, and a pause freezes the slice:
     no container is paused or updated one by one. Containers in a slot get no `--cpu-shares`.
   - The sweep lists the service's units at the worker's start (every slot holding a job's unit
     then is a crash's) and every minute, closing slots no running, finishing or kept job (nor a
     rerun's home) holds; step 5 adds the runners' rounds and listeners.
   - A Compose project's own `cgroup_parent` never reaches the rewrite: compose_policy.py
     refuses it, so there is nothing to replace.
   - `boost_outside` counts the job's containers found outside its slice: labelled ones, and
     those it started itself from its folder (worker/own_containers.py), which Docker puts in its
     own place. A `docker run` that mounts nothing of the folder is outside and unseen.
   - The machine report's `slices` (with every claim, kept in `workers.slices`, schema 50,
     passed unchanged in `machines_ok`): `{"setting": bool, "state": "on" | "off" |
     "unavailable", "why": str | null, "version": str | null, "weight": int}`, `why` plain words
     when unavailable ("no service at /run/mulebox-slices/socket", "protocol 1 not offered",
     "the service refused this user", "slices are for Linux nodes"), `version` the service's from
     `hello` (asked also while slices are off), `weight` node.toml's `slice_weight`. `share`
     sets that weight once slices work and again when it changes or the service came back.
   - The service's refusals keep their own code where the owner can act (`slices.not_owner`,
     `protocol`, `too_many`, `systemd`, `busy`, `no_slot`); any other is `slices.refused`, the
     service's code in the message; no service is `slices.unavailable`.
   Not yet seen on a real node: the done-when, a container placed by `--cgroup-parent` under
   Docker's systemd driver in a slice the service made, and a job's tools found from the memfd's
   environment.
5. **GitHub runs**: listening runners as system units in their own slices, `jit` and `once`
   rounds, isolated places, partial reach on the card.
   Built 2026-12-17, with tests (a fake service and systemctl): runners/runner_slices.py (what a
   runner's unit needs of the service: slots in use, open, `start` through slice_exec.py's
   `start_unit`, level, freeze, a system unit's state), runner_slots.py (which slot a run is in,
   read from its folder, so a worker restart loses nothing), sliced_services.py (the worker's
   service manager on a node with slices, wrapping the user-unit one; the CLI's stays as it was).
   - A runner's unit gets what the template gave it: `RUNNER_MANUALLY_TRAP_SIG=1`, its folder as
     working folder, its output in `.mulebox-unit.log` there (the service passes only files the
     worker opened; the journal had it before). It stops in the service's 10 s, not the
     template's 5 minutes, and has no `Restart=`: the worker starts it again.
   - A `jit` runner and a `--once` round run as `mulebox-run-<ULID>.service` in the slot of the
     grant they serve, named in `.mulebox-slot` in the folder before the slot is opened (for a
     round it counts only while the round's file names that grant). `jit` runners give it back
     with `runner_stop`, a round when once_host.py finds it ended (`round_done`) or stops it. A
     slot that cannot open, or slots not in use, runs the round as before.
   - A listening runner its owner has on (its user unit enabled) is moved by the worker, every
     30 s and at its start, only while idle (no reservation, no `Runner.Worker`): slots usable,
     its user unit stopped, left enabled, and `mulebox-listen-<name>.service` started in
     `mulebox-runner\x2d<name>.slice`; `slices` off in node.toml, back. A system unit that
     stopped is started again; with the service gone a running one is left alone and a stopped
     runner listens in its user unit, so it never sits idle. After a reboot the user unit starts
     first and is moved again when idle. The CLI's `runner stop` and `restart` close that slot
     through the service, and `runner list` reads the system unit (with no privilege).
   - A boost or pause of a run in a slot is `level` or `freeze` of that slot (a round's, or the
     listener's whole slice), set back at the run's end, where a slot already closed is no
     error. A host runner's workflow containers stay where Docker puts them and get shares as
     before; the run's activity says `boost_reach` `partial` with `boost_outside` their count
     (`full` when there are none), and `best-effort` for a run in no slot.
   - An isolated round opens a slot of a new ULID before its container is made (`docker run
     --cgroup-parent`, in place of `--cpu-shares`), named in the place's folder, closed after
     the container is removed; a container handed over to the next worker keeps it. Its boost is
     the slot's level alone, `boost_reach` `full`.
   - runner_meter.py reads a host run in a slot from the slot's slice (its containers beside it
     as before), and an isolated container from its scope in the round's slice.
   - The sweep closes slots no job and no runner's round holds, and listening runners' slices
     whose runner is no longer registered, never a registered one's. At the worker's start it
     closes only slots holding a job's unit: an isolated round's container outlives a worker.
   - macOS and nodes without the service are unchanged: the wrapper is made only for systemd
     runners and a Linux executor with slices.
   Not yet seen on a real node: a listener moved while idle and a run boosted in its slice, a
   `jit` and a `--once` round in their slots, an isolated container under `--cgroup-parent`,
   GitHub's runner stopped within the service's 10 s.
6. **Docs**: docs/github-runners.md and install.md, troubleshooting entries (a boost that seems to
   do nothing: the slices with `systemd-cgls`; what a job unit lacks), the skill's words for
   `boost_reach`.
   Built 2026-12-17 (1.143.0): troubleshooting's "A boosted job seems to get no more CPU than
   before" and "A job in a slice lacks something it had before slices", features.md's Job
   slices, the skill's words for `boost_reach` (contract 48); github-runners.md and install.md
   came with steps 3 and 5.

### Done when
On the real node with slices on, each part about 2 minutes:
Reworded 2026-12-17 (the owner): relative targets, as the owner's own session takes about 1.3
cores before any job (Others yield, above).
1. Two CPU-bound agent jobs, one isolated (every core in its container) and one on the host:
   the boosted one gets at least 3 times the other's cores, and the most of any job, within 30
   s, whichever it is; boosting the other moves them within a round (M16.9).
2. A GitHub run burning on the host, on a listening runner and on a `jit` one, boosted, against
   an unboosted isolated job: the run gets at least 3 times the job's cores.
3. The boosted job goes quiet (a `sleep`): the other takes what it left (all but the owner's
   session) within 20 s.
4. A boosted job using one core says "Boosted, using what it asks" on its card in Edge and in
   `mulebox status`.
5. An isolated job alone: its job CPU within 0.3 cores of what the node's split gives it.
6. `systemctl show` of a job's unit, as another local user, shows none of its `[job_env]` values.
7. After the drills, and after a worker killed with `kill -9` mid-job and started again, no
   `mulebox-*` unit or slice of an ended job is left, and the store shows the job `interrupted`.
Drilled 2026-12-17 on 1.145.0 (the service upgraded by the gateway's upgrader, no sudo line):
1 passed with busy loops: the boosted job 5.2 to 6.3 cores against 0.3 to 1.4, the other moved
within 10 s; with jobs that start a process on every turn (a `date` loop) 5.0 against 1.4. 3
passed: the boosted job ended and the other took 6.1 to 6.4 cores within 5 s. 4 passed: "Boosted,
using what it asks: never waited for a core" on the card in Edge and in `status`. 5 passed: an
isolated job alone read 6.1 to 6.6 cores, the node's split giving mulebox.slice 5.9 to 6.6. 7
passed: the worker killed mid-job came back in 95 s (its stop waits out 90 s for the isolated
runners' `docker run`), took the runners' containers over, removed the job's network and folder,
closed its slot, and the job read `interrupted`. 2 failed: a run on the listening runner burning
with a `date` loop, boosted by the owner, got 3.0 cores against 3.5 for a yielding job of busy
loops, and waited for a core 40% of the time; the same pair as agent jobs gave 2.7 against 3.8,
the boosted one waiting 44%. So `cpu.idle` does not hold back a job that never sleeps against
one that starts short processes; the owner chose to cap the others while it waits (Others capped
while it waits, above, 1.146.0).
Drilled 2026-12-17 on 1.146.0: 2 passed, a run on the listening runner (the `date` loop), boosted
by the owner from the dashboard, got 5.1 to 5.4 cores against 1.0 for an isolated job of busy
loops; the same pair as agent jobs 5.1 to 5.4 against 1.0. 3 passed again with the cap: the other
job held at 1.0 while the boosted one burned, and took 6.2 to 6.5 cores about 17 s after it went
quiet. Drilled 2026-12-19 on 1.147.1: a run on a `jit` runner, boosted by the owner from the
dashboard, got 5.5 then 6.3 cores against 1.5 then 0.5 for an isolated job of busy loops, held
to one core. Found there: a `jit` round in a slot never wrote the file that says its runner
ended, as its wrapper wrote it only when the service started again, and a unit in a slot is
not restarted; its folder, slot and grant stayed. Since 1.147.3 the wrapper writes it as the
runner ends, and the worker counts a round whose service is gone, with no job process, as
ended (a reboot's, or an older wrapper's).

### Weighed and left out
A first version of this note, after two reviews by Astra, held a boundary between the worker and
jobs of the same uid (the peer's cgroup, `ptrace_scope`, `InaccessiblePaths`), generations with
leases and claims, quotas, a version floor, moving a listening runner's run into a scope by pid,
and `NoNewPrivileges` on job units. All dropped. Fable: a job already runs as the owner, in
Docker's group, and can rewrite the worker, so telling them apart protects nothing; what keeps a
caller harmless is what the service will do, not who asks. Astra: give each listening runner a
permanent slice of its own and boost the whole slice while its run goes, so no process moves.
`NoNewPrivileges` would break `sudo apt-get` in host workflows and setuid helpers such as
Chromium's sandbox, and today's job units do not set it.

### Decided by the owner (2026-12-16)
- Kept: `mulebox.slice` with one slice per job; `--cgroup-parent` for isolated and Compose jobs;
  a boost raises that one slice; step 1 as written; the socket service with files passed, the
  sealed-memfd launcher and fixed unit properties (no `Environment=`); the peer's uid as the only
  caller check; the audit line; opt-in install; crash cleanup by the worker reading systemd.
- Dropped: what Weighed and left out names. An upgrade on trial (M23.7) goes back as today.
- Listening runners: a system unit each, in a permanent slice of its own, boosted whole while its
  run goes. `jit` and `once` rounds and isolated places: a slice per round. A host runner's own
  workflow containers: partial reach, said on the card.
- `mulebox.slice`'s weight: a node setting, 50 by default; 100 suits a node with no desktop.
- Jobs keep running as the owner; an identity of their own is a later task of its own.
- Step 0 also checks what a system unit with `User=` lacks against today's user unit, and that
  jobs still find every tool the owner has (M16.7).

## Node settings (M23.9, M23.4, the user's ask, 2026-11-13)

mulebox suggests how a node is set up and does that by default, and the owner decides: a node
with 2 slots may serve its owner better with 3. So a node's settings can be read and changed from
the dev machine (`mulebox machine config`) and from the dashboard, with no hand edit and no
restart.
- **What can be changed from afar: `slots`, `priority` and `dev`** (the user's decision,
  2026-11-13, `dev` 2026-11-14; the rest is shown read-only). Both only change how much work a
  node takes and when; a wrong value slows the queue and is undone the same way. Left out:
  `capabilities`, which say what the machine really has (Docker, Playwright's system packages),
  so a wrong one fails jobs, and `mulebox setup` finds them; `[job_env]`, which reaches every job's
  processes, so writing it from a page with no sign-in would let anyone on the network run code
  on every node (`PATH`, `NODE_OPTIONS`, `LD_PRELOAD`); and roots, roles, the coordinator and the
  dashboard, which need the services restarted.
- **The truth stays in each node's `node.toml`.** The coordinator holds only a requested change,
  `workers.wanted` (schema 21), and what the worker last reported, `workers.settings`. A worker on
  another machine cannot be written by the coordinator, and should not be: it reaches the
  coordinator, never the other way round. So the change travels back on what the worker already
  asks: a claim's or heartbeat's reply carries `node_settings` while a change waits, the worker
  writes it into its own `node.toml` (only the value on each setting's line, its key bare or
  quoted, its comment and every other line kept; read and written through safefile, so a symlink
  is refused and the file is replaced whole, never half written; a file over 1 MiB is refused,
  never cut), checks the result with the same reader the service uses, and reports what it now
  has with its next claim or heartbeat, which clears the request. A worker that cannot write it
  reports why, and the request stays with that reason until the owner changes or drops it. A
  machine that is offline gets it when it comes back. A worker older than this never reports
  settings, so a change for it is refused with "upgrade it first" rather than left waiting.
- **The next job, no restart (M23.9).** The worker reads its `slots` before every claim, so a new
  value counts from the next claim. Running jobs keep their slot: a lower value than what runs
  only stops new claims until enough jobs end, it never stops a job. A hand edit of `node.toml`
  applies the same way: the worker looks at the file's time every 2 s and takes `slots`,
  `priority`, `capabilities` and `job_path` from it live; a file that does not read is logged and the old
  values stay; other changed fields are logged as needing `mulebox service restart worker`.
- **A suggestion beside the value.** From the cores and memory the worker last reported: about 4
  cores and 6 GB a job, at least 1, `max(1, min(cores // 4, memory_gb // 6))` with memory in
  decimal GB like every size shown (8 cores and 16 GiB, 17.2 GB, give 2, today's default; 16 and
  32 GiB, 34.4 GB, give 4). It is shown next to the current value with its
  reason (the formula is the user's decision, 2026-11-13), and never applied by itself: the owner's value stays until the owner changes it. From
  afar slots go from 1 to 64; a hand edit may set more, as a big machine may want it.
- **Node priority (M23.4).** `priority = "preferred" | "normal" | "fallback"` in `node.toml`,
  `normal` when left out (the names and the 30 s wait below are the user's decision, 2026-11-13). A node takes a job only when no node ranked above it could take that job
  now: online, not paused, not running a boosted job, with a free slot and the job's `needs`. So
  the spare machine is `preferred`, the owner's desktop `normal`, a Mac `fallback`, and the
  desktop runs jobs only while the spare one is full. Within a level the order is as before:
  whoever claims first. The rule is per job, so a job only the lower node can run is not held
  back. A job left waiting 30 s in spite of a free better node (one that cannot claim it for a
  reason of its own, such as an upgrade or a GitHub slot ahead of it on that node) goes to the
  next node, so a ranked node can never leave a job stranded; the 30 s count from the first time
  it was left (Which node runs a job, above). Runner reservations are pinned to their machine
  and do not use it.

## Tools on the node (M16.7, the user's ask, 2026-12-09)

A job finds what the owner finds in a shell on the node, whatever the language. Before this, a
job had the service's `PATH` and node.toml's `job_path`; every installer that writes to a shell
profile (Go's guide, rustup, uv, nvm, sdkman, bun, deno) gave `command not found` until the
owner added its folder by hand, one language at a time, and an agent could do nothing but ask.

- The worker reads the `PATH` of its user's interactive login shell (`$SHELL -li`), as at an ssh
  prompt, since many installers write to `~/.bashrc` past its "not interactive" line; a login
  shell alone if that fails. Every profile is the owner's own, run as the worker's own user;
  stdin is empty, there is no terminal, each try has 5 s, and only what follows a mark counts,
  read through `env`, so a profile that prints, or fish, reads the same.
- It is read at start, every 5 minutes and when `job_path` changes: half a second each, and a
  tool installed while the worker runs shows up by itself.
- A job's `PATH`: `job_path` (the owner's word), the shell's, the service's own, then the usual
  tool folders that exist (for a profile that cannot be read). Each folder once, absolute only:
  a relative entry would be looked up in the job's folder, among the project's files. Pinned
  toolchains still come first, so a project's pinned node wins over nvm's.
- The worker looks up the tools a job's command commonly starts with (common/job_tools.py) on
  that `PATH` and reports where each is with its claims (`commands`, store schema 40);
  `mulebox doctor` reads the first word of each part of a project's commands and warns, before
  any upload, of one no node that would run it on the node itself has. A warning only: the
  project's own `install` may put it there. Isolated and compose jobs are not judged, as their
  image has the tools.
- M16.8, more toolchains a job installs, pinned per project as node and pnpm are, so an agent
  adds a language with no sudo. Go first (1.89.0): the official build from dl.google.com,
  checked against the SHA-256 published beside it, unpacked under `<cache>/toolchains/go/`; a
  job pinning it runs with `GOTOOLCHAIN=local`, so a newer `go` line in go.mod fails with Go's
  own message instead of a Go downloaded behind the pin. `mulebox init` pins go.mod's
  `toolchain goX.Y.Z`, else an exact `go X.Y.Z`. A toolchain added after node and pnpm is
  announced (common/toolchain_names.py): a worker that installs it offers `toolchain-go`, and a
  project pinning it needs that, so an older worker never claims the job only to fail it.
  Python next (1.90.0): uv is a toolchain (its GitHub release, checked against the `.sha256`
  beside it; on Linux the static build), and python is installed by the newest uv toolchain
  (`uv python install`, which checks the download against the SHA-256 built into uv), so a
  project pinning python pins uv too. The Python goes to one store that never moves, as pip's
  scripts name their own folder; the version's folder is a link to its install, not to `bin`
  alone, as a venv looks for the standard library beside the `bin` it was made from. A job
  pinning python runs with `UV_PYTHON` naming it and `UV_PYTHON_DOWNLOADS=never`. init pins an
  exact `.python-version`, with this computer's uv. Then bun (1.91.0): the zip of bun's GitHub
  release for the machine (musl where the C library is, `baseline` on an x64 CPU without AVX2,
  as bun's own installer picks), checked against the release's SHASUMS256.txt and unpacked by
  archive.extract_zip, which makes the checks a tar gets and writes plain files only, never a
  link; `bunx` links to `bun`. init knows bun's lockfiles and `packageManager: bun@x.y.z`.

## Job usage (M23.8, the user's decisions, 2026-11-25)

Slots are a guess: 2 on a node with 8 cores and 16 GB, whatever its jobs need. Job sizes (M23.2)
replace the guess with what each job declares, and the numbers must come from measurements, not
from another guess. So every job and every GitHub run keeps what it really used.

- **What is kept, per run.** The highest number of cores it used (`peak_cores`), the most memory
  it held (`peak_memory`, bytes), the stage each happened in, its CPU seconds in all (`cpu_s`, so
  the average is `cpu_s` over its run time) and how many readings it is based on (`samples`).
  Agent jobs and GitHub runs alike (the user's decision): CI runs hold slots too, so M23.2 sizes
  them as well.
- **What counts as the job.** The same as for its activity (worker/job_meter.py): its own
  processes (its unit on Linux, its process group on a Mac), its compose services, found by
  label, and the containers its command started itself from its project folder
  (worker/own_containers.py, since 1.162.8: a load test ran nine of its own at 2 cores while its
  card and `mulebox usage` read 0.1); for a GitHub run, the runner's service or its isolated place, and the containers whose
  Compose folder is in the runner's `_work` (runners/runner_meter.py). Docker's builds
  count while the job has one running (below). So do the containers it started
  with a plain `docker run` (Runs, below).
- **Builds** (M16.20, 1.179.0; worker/build_usage.py). A build's `RUN` steps run in groups of their
  own beside Docker's service (`system.slice/system.slice:docker:<id>`, seen on the real node), its
  unpacking and copying in `docker.service` and `containerd.service`, and nothing there names the
  job. So from the first look that finds a build's client in the job to the first without one,
  everything `system.slice` used counts for the job, less what the other services and containers
  in it used. The slice's own total keeps what ended steps used, so a short step is not lost.
  Never too little but for the half second before the client is found, and too much only while
  another job builds or pulls at that moment: each then counts both. Rather too much than a heavy
  job taken for light. Memory is what the steps hold. It is read only while a build runs. Not
  measured, so still said as unseen: a build sent to another Docker (`--context`, `--host`,
  `DOCKER_HOST`), rootless Docker, the cgroupfs driver, a Mac.
- **Runs** (M16.21, 1.180.0; worker/run_usage.py). A `docker run` that mounts nothing of the job's
  folder, and any of a GitHub run, makes a container nothing ties to the job. But it appears while
  the docker client that asked for it lives: on the real node 0.7 s after the command, the client
  of a `-d` ending 0.2 s later. So a container that is new since the look before the client was
  first seen is looked up in one `docker ps`; it is the job's when it runs the client's image and
  no label or mount says it is counted elsewhere (a Compose project alone does not: an image Compose
  built hands that label to every plain `docker run` of it, seen on a real CI run; the number
  Compose gives each container it makes does, since 1.181.2). It then counts from its start to its end, client
  or not. Two jobs starting the same image at the same moment both count both. Still said as
  unseen: a `docker create`, a `--cgroup-parent` or another Docker, a client there before the first
  look, one whose container is not among the new ones or that lived over 4 looks with none, and more than 5 in a run whose container was
  never seen (each lived less than a look, about half a second). Not noticed at all: a `docker run -d`
  whose client came and went between two looks.
- **What was not counted is said** (M16.18, 1.176.0). Work on every core out of sight reads as a job
  that sleeps, so the worker looks for the docker client among the processes of the job's own control
  groups (worker/unseen_work.py), every half second (a GitHub run too since 1.181.2: at a second, a
  `docker run -d` was missed in 2 of 4 tries on a real node and its container counted nowhere):
  a build's client, or the `docker-buildx` process Compose starts for one, stays while it runs (at
  least 0.8 s even for a build of one copied file, seen on the real node). What it saw goes with the
  peaks as `unseen`: `[]` when the run was watched and nothing was seen, `["docker build"]`,
  `["docker run"]` or both, and no key at all from a worker older than this or on a Mac. Only `[]`
  makes a run's figures the whole of it. A running card and the job's page say "Not fully
  measured" with what was seen, `mulebox usage` names the jobs whose figures are too low. Docker's own
  records were weighed and left out: its events are few and name no client, and its build
  history is one list for every project. Not seen: a client that came and went between two looks
  (`docker run -d`), and a program that talks to Docker without its commands.
- **Cores** are the job's CPU seconds over each 10 s reading, so a peak is the busiest 10 s, not
  a spike of a few milliseconds: a size is about what a job keeps busy, and a short spike shares
  well. A run shorter than two readings has no cores and says so, never 0.
- **Memory** is the working set, the same as the dashboard's "used by jobs": `memory.current`
  less the page cache the kernel can drop at once (`inactive_file`), for the unit and each
  container, summed at each reading; on a Mac, the resident memory of the group's processes plus
  the engine's figure for each container. The kernel's own `memory.peak` was weighed and left
  out: it counts page cache, so a build reading many files would look many GB larger than it is.
  A peak between two readings can be missed; 10 s is short beside what a size is for.
- **Where it travels.** The worker keeps the running peaks for each job and sends them as
  `usage` with every heartbeat and with the result, the GitHub supervisor with each of its
  heartbeats. The coordinator keeps the last one in `jobs.usage` (schema 30), so a job cut short
  keeps what was measured until then. A worker older than this sends none: its runs read "not
  measured", never 0.
- **`mulebox usage`**: for each project and job (a GitHub run's job is its workflow job), over its
  last 20 passed runs: how many, the median and the highest peak of cores and of memory, and the
  size that would have fitted every one of them, the highest peaks rounded up (cores to a whole
  core, memory to 0.5 GB). Filters `--project`, `--job`, `--machine`, `--kind job|runner`,
  `--runs N`, and `--json`. Failed and cancelled runs are left out of the figures, as a failure can
  end early and look small; `--all` takes them in. `mulebox usage <job-id>` gives one run's numbers
  and the stages of its peaks, and `mulebox status <id>` a line of them.
- **The dashboard** shows it too, now (the user's decision), from `/api/usage`: a Usage page,
  every job as a range on its node, and on a job's page each peak under the stage it happened
  in (the user's picks of design-system/usage/, 2026-11-25: the page of option A, one run as in
  option B; interfaces-m2.md, Usage page).
- **Nothing acts on it yet.** It is read only; M23.2 decides what sizes do with it.

## Job sizes (M23.2, built 1.38.0)

Fixed slots treat a lint run and a full browser suite alike. With sizes, a job says what it needs,
and a node fits as many jobs as its cores and memory hold. Placement only and room for the owner
were the user's decisions (2026-11-25); the rest was proposed and built as written, except that a
runner's size can also be set after it is registered (`mulebox runner size`).

- **A size per job**: `size: {cores: 4, memory: 6GB}` in `.mulebox.yml`, for all jobs or per job;
  either part may be left out (common/job_size.py). A job with none counts as one of today's
  slots (the node's budget over its `slots`), and a part left out as that share, so nothing
  changes for a project until it declares sizes. `mulebox usage` gives the size that fits (Job
  usage, above); `mulebox doctor` warns, once 3 runs were measured, when a job used more than it
  asks or asks for over twice what it used (client/doctor_sizes.py).
- **A budget per node**: its cores and memory, less what it keeps for its owner (`keep_cores`,
  `keep_memory` in node.toml, 0 by default, set from afar like `slots` with `mulebox machine
  config --keep-cores 2 --keep-memory 4GB`), for a node that is also someone's PC. `slots` stays
  as the most jobs at once, so a node of many small jobs still has a cap.
- **Placement, not limits**: a size decides where and when a job starts; it does not cap the
  job (no CPU quota, no memory limit). A job that uses more than it said slows its neighbours,
  and `mulebox usage` shows it. Hard limits would turn a wrong size into a failed job.
- **No starving the big job**: when the first job in line that a node could run does not fit in
  what is free there, the node keeps that room for it: it starts no job behind it until it fits
  (coordinator/sizes.py, queue.py). A job too big for one node ever is passed over there, for a
  bigger node. A job bigger than every node's budget is refused at submit (exit 4), with each
  node's budget. A job that a node with a free slot cannot take for its size says so in
  `waiting_for`: "waiting for room: it needs 6 cores; build-1 has 2 cores and 14.0 GB free", and
  a job behind it that would fit names the job the room is kept for.
- **GitHub runs**: a runner holds a size of its own (`runner register|add --cores --memory`, or
  `mulebox runner size <runner>` later), kept in its `.mulebox-runner.json` and sent by the
  job-started hook with each reservation, the slot share when not given, as the runner does not
  know the run's size before it starts. A reservation is granted only when its size fits; while
  it waits first in line its node starts no job behind it, so its room is kept the same way.
- **Older nodes and clients**: a node that does not report its cores and memory keeps counting
  slots only. A coordinator older than 1.38 ignores a job's `size`; a client older than 1.38
  sends none, so its jobs count as one slot.

## GitHub Actions

- Register a repository's runner on every eligible worker with shared labels
  (`self-hosted, Linux, X64, mulebox`); GitHub picks the machine.
- The runner's job-started hook reserves a slot pinned to that worker and blocks until it
  is granted; the job-completed hook releases it. Hooks get their own timeout and the
  worker supervises runner jobs, because a completion hook is skipped on crashes.
- One admission queue shared with agent jobs; no custom GitHub scheduler.
- A reservation's log is the runner job's steps as they start and each step's output once the
  runner writes it to its own files (in 4 KB blocks or at the step's end), read, never changed, by
  the worker. The last step's output can come up to a minute after the slot is released.
  GitHub keeps the whole log. The result is GitHub's too, but GitHub does not hand it to the
  completed hook, so the hook reads it from the runner's own diary: passed, failed or
  cancelled, the first failed step and GitHub's message on it.
- **The workspace is given back after every run** (M16.10, `runners/workspace_repair.py`). A
  workflow's Compose containers bind-mount the checkout in the runner's `_work` and often write
  there as root; the workflow's own last step usually removes those files, but a run cancelled
  on GitHub never gets to it, and the runner's user cannot remove them, so every later checkout
  of that runner failed with EACCES until someone used sudo. So the completed hook, before it
  releases the slot and whatever the result, and the started hook, once the slot is granted and
  before the checkout, within 60 s (GitHub's time limit is running; what it leaves, the completed
  hook does):
  1. remove the runs' containers, running or stopped, with their anonymous volumes, each named
     in the log. A container is a run's when Compose started it from that runner's `_work`
     (its working-folder label) and either its own environment says so (a workflow that passes
     `GITHUB_RUN_ID` into it: that run's, recorded; another run's, or `RUNNER_NAME` of another
     runner, never) or, with no such word, it was created while the run went on: from the
     moment its slot was granted (the wait in mulebox's line and the started hook's own repair
     left out, so the owner's stack started while a run waits is not taken for the run's) to
     the completed hook's start (`runners/run_containers.py`). The runs are kept in
     `<runner>/.mulebox-run` (`runners/run_window.py`) until a repair proved none of their
     containers left, so a removal that failed twice is never forgotten. A run whose completed
     hook never ran (a crash) is closed at the next started hook's start, ending at the last
     write to its runner diary; a container created after that and before the next run is
     doubtful: never removed, named, and it holds back the files until the owner removes it or
     it goes. A container from there outside every run (the owner's own stack, or from before
     the record) is never removed, only said. Each container a run's window reaches is asked
     for its environment on its own; one that cannot answer (gone in between, Docker failing)
     is doubtful, never removed. No run is ever forgotten while its containers are not proven
     gone, however many there are. Then list again, and judge by that whole listing: if a
     run's container is there (one that stayed, or a new one), or a doubtful one, or Docker does
     not answer, nothing is given back (it would write as root again) and the next hook tries
     again. A limit no evidence lifts: a stack the owner starts from a runner's checkout while
     a run of it goes on, from a Compose file that passes neither variable, is taken for the
     run's and removed with its anonymous volumes; owners should not start stacks from a
     runner's `_work`;
  2. count the entries under `_work` the runner's user does not own;
  3. if any, give them back through the pinned throwaway container a job folder gets
     (worker/reclaim.py: no network, a read-only root, only the chown capabilities, the mount
     proven a real folder inside the runners root), and count again. Only folders and entries
     with one link are changed: a file with another name (a hard link) can be a file outside
     the mount, so it keeps its owner, and its folder, given back, still lets it be removed.
     The helper has a name and a label with its runner; on a timeout it is removed by its name
     and waited for until gone, and a later hook first removes any helper of its runner an
     earlier one left. The helper's name is written into `.mulebox-run` before it is started
     (a failed write starts nothing) and cleared once it ended or was proven gone, so the record
     is the proof: a hook killed anywhere in between leaves the name, and the next hook must see
     that helper gone (or never there) before anything else. A named helper not proven gone may
     still be changing owners: the started hook then waits for it until its 60 s are used, and
     if it is still not proven gone releases its slot and fails the job (exit 1, said loudly;
     the hook script then kills Runner.Worker, so no completed hook comes) rather than let the
     checkout run beside it; the completed hook says so and the next hook waits again. With no
     helper named, none can be running, as none is started unrecorded: Docker not answering is
     then a WARNING line and the run goes on (its files are not given back this time). The
     label lookup stays as extra evidence when Docker answers.

  The started hook's 60 s, never more than its own time limit has left, are one deadline for
  every docker call, retry and count (common/deadline.py): no docker call starts once it has
  passed, and the file counts check it before each entry; the helper gets what is left less
  10 s, kept to remove it on a timeout.
  Each step is said in the run's log. Nothing is deleted, no sudo is used, a failure never
  fails the run, and an isolated runner has no `_work` on the node.
- **GitHub's clock includes mulebox's line.** A reservation is made as the runner accepts the
  job, which is when a workflow's `timeout-minutes` starts counting, so a run that waited 21
  minutes for a slot has 9 left of a 30-minute limit. A run whose diary says it was cancelled
  shows in `mulebox status` as "cancelled on GitHub after 30m 00s, 21m 00s of it waiting here"
  (`cancelled_by: github` and `waited_s` in the reply and `--json`; common/cancel_lines.py).
  The run's end is when its completed hook began, not the release after the repair: the release
  carries `ended_s_ago`, and the coordinator ends the reservation that much earlier (never before
  it began; an older coordinator ignores it). The minute in which the runner log's last lines
  are still taken counts from the release itself, kept in the finished reservation's
  `worker_lease_until`, so a long repair never eats it. Cancelling a waiting job of any kind
  says it never started (`was` and `kind` in the cancel reply). `mulebox cancel` on a GitHub run in a slot only
  marks it: nothing stops its runner, so it says to cancel the run on GitHub, as the dashboard's
  cancel does (runners/cancel_run.py).

### Runners for public repositories (M23.6, the user's ask, 2026-11-12)

On a public repository anyone can open a pull request, and GitHub runs the workflow file from it,
so a stranger can name the runner and run anything on the node. Two layers, the first for every
runner, the second for public repositories:

1. **The guard** (built, 1.3.0, `runners/guard.py`). The job-started hook's first step refuses a
   fork's pull request, a follow-on run of one, a run with no readable event, and, on a runner
   registered with accounts, a run any other account started or re-ran. Read in
   actions/runner (`JobExtension.cs`, `JobHookProvider.cs`, `GitHubContext.cs`): the hook runs
   after the job's actions are downloaded, before Docker actions are built, before `container:`
   and `services:` start and before any step; its environment is built empty and filled from the
   `github` context's allowlist, so a workflow's `env:` cannot fake the actor or the event path.
   A failed hook does not end the job, though: the runner goes on to every step whose `if:` holds,
   `if: always()` included (`StepsRunner.cs`; found by Sol's review). So a refusal kills the
   runner's `Runner.Worker` while the hook still runs inside it. A comment on a pull request is
   refused too, as the event does not say where that pull request came from. The fork rules are
   runner-up's (github.com/kunchenguid/runner-up).
2. **A fresh container per job** (built, 1.4.0, `runners/place*.py`, `runners/jit.py`). The guard
   can be wrong, and an allowed run can still pull in a bad dependency, so on a public repository
   no job runs as the node's user. An isolated runner is a folder whose `.mulebox-runner.json`
   says `isolated`; the worker keeps a thread for each (`place_keeper.py`), which loops:
   - A one-job runner from GitHub (`generate-jitconfig`), made with the node's own `gh` signed in
     as the repository's admin: GitHub lets only an admin make a runner. A token file was weighed
     and left out, as the node's `gh` already is that admin (the user's call). Its configuration
     goes to the container on stdin, so neither `ps` nor `docker inspect` shows it; one never given
     a job is deleted when its container stops.
   - The container, from GitHub's runner image with git, curl, shellcheck and archivers, built once
     per runner release (`place_image.py`), so a job starts in about 10 s. Removed when it ends.
     One build per release in the worker, which every place waits for; the base pulled alone,
     only when missing, with hours to finish, and the build without `--pull`, so a base already
     on the node serves while the registry is out of reach (roadmap M23.15).
   - Confined (`place_container.py`): no folder of the node but the runner's `hooks` (read-only),
     `io` and `_diag`, no Docker socket, all capabilities dropped, `no-new-privileges`, the image's
     own user, limits on memory and processes, half the CPU weight, a network of its own. One tool
     cache volume per runner, written only by runs the guard let in. The project's package caches
     are not mounted: the node's caches are its own jobs', and a read-only mount was left for later.
   - The slot (`place_hook.py`, `place_bridge.py`): the container's job-started hook writes the
     job's GitHub values and its event to `io` and waits. The node reads them before any step (no
     symlink, a size limit, GitHub's names only), runs the guard and reserves the slot under the
     runner's own name, so supervision, the dashboard and release work as for a host runner. A
     refusal kills `Runner.Worker` inside the container, as on the host. Pause and boost act on the
     container (`docker pause`, CPU shares) in place of a service.
   - Worker restarts (`place_handover.py`, 1.13.7): a deploy restarts the worker, and its stop
     used to remove every container, also one whose one-job runner GitHub had just given a job,
     which then hung for about 10 minutes and could not be cancelled. Two ways out were weighed:
     upgrades that wait for busy places, and containers that outlive the worker. Waiting cannot
     close the gap, as GitHub can hand a runner a job at any moment, also between the check and
     the restart, so the containers outlive it. On stop, a container is kept if its job has asked
     or GitHub refuses to delete its one-job runner (it does once it has given it a job); only a
     runner GitHub has deleted can never get a job, so only then does its container go. The
     container runs with `--sig-proxy=false`, so the stop signal the worker's `docker` client
     gets does not reach it, and Docker removes it when it ends; that client then ignores
     SIGTERM, so the worker kills it itself (1.13.8), or it holds the stop for systemd's 90 s. The next worker finds it by its
     `.mulebox-place`, follows it, answers its job if nothing has (the reservation key is the
     job's own, so asking again finds the same reservation; a gate job may then ask, After an
     upgrade in Asking from an isolated runner), and ends the round as usual;
     while Docker cannot say whether the container runs, it counts as running: the worker asks
     again and removes nothing, and one that stops meanwhile leaves it to the next;
     supervision keeps the slot meanwhile. A worker stopped for good leaves such a job waiting for
     an answer (up to 6 h); `mulebox runner remove` removes it.
   - Left over: the container shares the node's kernel, and can reach the node's network beyond
     what the firewall closes. A job that needs Docker itself cannot run in it. A job can write its
     own diary in `_diag`, so the result mulebox shows for it is the job's word.

### A run's clock starts when there is room (M16.12, design note 2026-12-10)

Sol's idea, the user's yes (2026-12-10). Seen on the real node: a run with `timeout-minutes: 30`
waited 21 minutes in mulebox's line and was then cancelled by GitHub (M16.10). The aim: a run waits
in GitHub's queue, where its time limit does not count, and its runner takes it only once the line
can start it.

**What GitHub does** (docs.github.com, Workflow syntax, Limits, Self-hosted runners reference;
actions/runner's source):

- `timeout-minutes` is "the maximum number of minutes to let a job run before GitHub automatically
  cancels it" (default 360). GitHub's service keeps that clock, not the runner: the runner's code
  has no job timeout of its own and only obeys the cancel message GitHub sends. The job runs from
  the moment a runner acquires it, so everything after that counts: the job-started hook, and so
  today's wait for a slot in it (`runners/hooks.py`, up to `MULEBOX_HOOK_TIMEOUT_MIN`, 120). The
  21 minutes of M16.10 are that.
- A queued job waits "until a runner comes online" whose labels and group match, at most 24 hours
  ("a job can be in the queue for 24 hours before it is automatically cancelled"; no increase).
  The whole run is limited to 35 days, waits included. A job's own run time on a self-hosted
  runner is limited to 5 days.
- A runner given a job that does not pick it up within 60 s has it queued again for another.
- No setting lets an online runner decline a job: it takes whatever GitHub assigns it, and a
  failed job-started hook does not even end the job (Runners for public repositories, above). The
  only way to not take a job is to have no runner online for it.
- "In certain cases, GitHub cannot guarantee that jobs are not assigned to persistent runners while
  they are shut down"; GitHub's advice for runners that come and go is one-job runners (ephemeral,
  or just-in-time from `generate-jitconfig`, which isolated runners already use, `runners/jit.py`).
- A one-job runner GitHub agreed to delete can never get a job; once it has one, GitHub refuses
  the delete (seen and relied on in `place_handover.py`). That refusal is the one atomic "did it
  take a job or not" GitHub offers, and the design below is built on it.
- Queued jobs can be read through the API (`actions/runs?status=queued|in_progress`, then each
  run's `jobs`: status, `labels`, `created_at`, `workflow_name`, `head_branch`). Webhooks
  (`workflow_job`) are GitHub's preferred way, but they need an address GitHub can reach, which a
  home node is not. A conditional request answered 304 does not count against the rate limit.

**Options weighed.**

1. **Today's: wait in the hook.** Simple, the line orders GitHub runs with agent jobs, positions
   show in GitHub's log. The wait counts against `timeout-minutes`. Kept as the fallback only.
2. **Stop a persistent runner's service when the line is full, start it when there is room.**
   Refused: GitHub says a shut-down persistent runner may still be assigned a job, and the service
   stopped while a job was just handed to it ends that job. After a job, the runner listens again
   at once, before mulebox could stop it, and takes the next one.
3. **Labels taken off and put back** (`actions/runners/{id}/labels`) on a persistent runner. The
   same race as 2 with an API call each time; no gain.
4. **A runner only while there is room: one-job runners made on demand** (proposed, two parts):
   - **Standby.** While a node has a free slot and nothing in the line waits for it, the node keeps
     a one-job runner online for it (at most one per free slot, below), as an isolated place does today; a run then starts
     as fast as now. When the slot is wanted by anything else (an agent job claimed, a row ahead),
     the worker first deletes the standby runner from GitHub: deleted, the slot is free and the
     claim goes on; refused, GitHub has just given it a job, which then holds the slot. So a job
     is never taken without room, and the line's claim never races GitHub.
   - **Waiting rows.** While no standby can take it, a queued GitHub job would be invisible to
     mulebox and could wait behind a steady stream of agent jobs for good, with no level, aging,
     position or estimate (M16.11, M16.13). So the worker polls the queued jobs of its runners'
     repositories through the node's `gh` (every 10 s, conditional requests), and the coordinator
     keeps one waiting row per queued GitHub job (keyed by GitHub's job id, deduplicated across
     nodes, `queued_at` GitHub's `created_at`), ordered by the rules like every row: project,
     `github` and workflow levels, aging, fair turns, the quick lane of M16.11 (its usual length
     is known before it starts, which today's reservations lack), moves by hand. Only jobs whose
     `runs-on` labels a runner on that node has get a row. When a row is granted on a node, the
     worker makes a one-job runner for that repository and holds the slot for it; the runner's
     hook then finds its grant already given (`reserve` with the runner's name binds it; `acquire`
     answers at once). The runner may be handed another queued job of the same repository than
     the row's; the hook reports the job it got, and the rows are swapped, as any job of one
     repository and labels fits the same runner. A row whose job is no longer queued at the next
     poll (cancelled on GitHub, taken by a runner elsewhere) leaves the line; a runner granted for
     it and given nothing within 2 minutes is deleted and the room given back.
   Costs: a run starts up to a poll interval plus a runner's start later when the node is busy
   (about 10 to 20 s; none while a standby waits). API use: two list calls per repository each
   10 s, mostly 304s, plus one per queued run. Host runners become one-job runners too, so
   `mulebox runner add` needs the node's `gh` signed in as the repository's admin, as `--isolated`
   does today; the registration token flow goes. A runner made per job adds a registration per
   run (GitHub allows 1500 per 5 minutes per repository).
5. **GitHub's runner scale sets** (the API behind Actions Runner Controller, and its standalone
   Scale Set Client in Go): a listener told of available jobs that makes runners itself, with no
   polling. Weighed and left: it is a Go module beside mulebox's code, workflows must name the
   scale set in `runs-on`, and whether acquiring a job there starts its clock is not documented.
   Worth a look if polling proves too slow or too costly.

**What GitHub shows while a run waits.** The job stays "Queued", "Waiting for a runner to pick up
this job...", with no place in mulebox's line (today the hook's log prints it). The place, the
reason and the estimate are on the dashboard's row and in `mulebox queue`, which say "waiting in
GitHub's queue" so a queued run on GitHub is not read as broken. A run that would pass 24 hours in
the queue is cancelled by GitHub; its row says so as the 24 hours near (M16.13), and the owner can
move it first. A node paused, upgrading or offline leaves its runs queued on GitHub, with no clock
running, where today they would wait in a hook until it timed out.

**Several runners and repositories.** One poll per repository per node, rows deduplicated by
GitHub's job id at the coordinator, so a repository with runners on two nodes gets one row, which
the first node with room takes. Standbys are never more than a node's free slots, as two standbys
on one slot could each be given a job in the same second; a node with three repositories and one
free slot keeps one, for the repository that ran most recently, and the others' runs come in
through their rows, one poll later.

**What stays.** The guard runs in the hook as now, so a fork's run is refused there (it gets a row
and a runner like any other; leaving it queued for 24 hours would be worse). Supervision, release,
the diary, pause and boost act on the runner as today. The hook's own wait stays for a race the
design cannot close (a reservation granted, then a hold or upgrade put ahead of it before the job
reached the hook) and for older workers. The coordinator announces the waiting rows as a feature;
a worker older than it keeps today's runners and hook wait, and an older coordinator gets no polls.

**Recommendation.** Option 4, both parts, built as one: standbys alone would starve GitHub runs on a
busy node and lose the line's rules for them; waiting rows alone would add the poll's delay to
every run on an idle node.

**Questions for the owner.**
- Host runners as one-job runners, needing the node's `gh` signed in as each repository's admin
  (as isolated runners already do), or kept persistent with today's wait counting against the
  clock.
- A poll each 10 s per repository through the node's `gh` (mostly free 304s), against a longer
  interval and a slower start on a busy node.

**To try on the real node first.**
- The clock: a run of `timeout-minutes: 2` queued 5 minutes with no runner online, then given a
  one-job runner, runs to its end.
- A one-job runner deleted while idle never gets a job; one given a job cannot be deleted (again
  for a host runner, not only a container).
- The poll: a queued job's labels, `workflow_name` and `created_at`; a second job of a running run
  (`needs:`) seen queued; a 304 on an unchanged list; a run cancelled while queued gone at the next
  poll.
- With two jobs of one repository queued and one runner made, one runs and the other stays queued.
- Time from queued to the first step on an idle node with a standby, and on a busy node once room
  comes.

**First, the workflow side (decided 2026-12-10, built the same day).** For every repository, admin or
not, before any runner changes: mulebox says that the clock runs and helps the owner set limits
the wait cannot use up.

- While a run waits in the hook, the run's log on GitHub says once that GitHub's time limit counts
  the wait, and `mulebox status` and `mulebox queue` say it on a `github:` line (`github_clock` in
  `--json`, with how long it has waited). One wording, `common/gh_clock.py`.
- The limit is named when the hook can read it reliably (`runners/job_timeout.py`): the run's
  workflow file (`GITHUB_WORKFLOW_REF`) at the commit GitHub took it from (`GITHUB_WORKFLOW_SHA`),
  found in this runner's own earlier checkout (`<runner>/_work/<repo>/<repo>`; a second job of
  the run, a rerun, a matrix leg), never in a folder the job names. Its `.git` must be a folder
  of its own with no alternates; `git cat-file` runs with no system or global config, no replace
  refs, no lazy fetch and every GIT_* of the caller dropped, its size asked first and read up to
  256 KB, killed after 5 s; a `.git` with `commondir` or a link among its objects or refs is
  refused. An isolated runner's run is
  not read at all: its container's own waiting line on GitHub, and `status` and `queue`, say the
  clock in general words. The hook runs before the run's own checkout, so the
  first run of a commit is said in general words ("360 unless its workflow sets one"). Whatever
  goes wrong in the lookup or the YAML gives no limit, never a failed reservation. Sent with
  `reserve` as `github_timeout_min`, never a reason to refuse one, and kept in a table of its own
  (`run_limits`), not a new column, so the store keeps its schema version and a version an
  upgrade goes back to still opens it.
- `mulebox doctor` and `mulebox init` read `.github/workflows/` (regular files of at most 256 KB,
  no links; a SafeLoader that refuses aliases, whose expansion is unbounded) and warn of a
  job whose `runs-on` names `self-hosted` or `mulebox` with a job-level `timeout-minutes` under
  GitHub's 360: put limits on the steps (a step's clock starts when it runs) and leave the job's
  at the default, or set it to cover the wait (the runner's `MULEBOX_HOOK_TIMEOUT_MIN`, 120
  minutes unless set) plus the run. A runner's own
  extra labels are not known from the project's files, so `self-hosted` stands for them. Always
  a warning: the run may never wait, and the workflow is the user's.
- The skill has the project's agent propose that change to the user when a run was cancelled by
  its limit or the warning shows, and never change the workflow unasked.

Next, a trial on the node with a throwaway repository of the no-admin way (the runner started
with `--once` only when the line has room); the one-job runners and standby above only for
repositories the owner is admin of, later and opt-in.

#### The `--once` build (design 2026-12-15)

For host runners, the owner admin of the repository or not (decided 2026-12-10, the trial passed
2026-12-12). A runner listens to GitHub only while the line has granted it a slot, so a run
waits in GitHub's queue, where `timeout-minutes` does not count.

**1. Who runs the runner.** A runner in this mode has no persistent service. Its unit
`mulebox-runner@<name>` is disabled, and a second template, `mulebox-runner-once@<name>`
(the same folder, CPU and IO weights, freezer and boost, `ExecStart=run.sh --once`,
`Restart=no`), is started by the worker for one round and ends with `run.sh`. The worker never
starts it on its own judgment: only for a slot the coordinator granted to that runner (below).
A per-runner setting, `mulebox runner mode <name> queue|listen` (`listen`: today's persistent
service and hook wait), kept in `.mulebox-runner.json`; isolated runners keep their own places.

**When the line has room for repository R.** Never decided by the worker: the coordinator
grants a slot as it grants any row, so every rule already holds (a free slot and the size the
run asks, rows ahead taken first, holds, pauses, drains, upgrades, boosts, order modes, the quick
lane). What it grants is a waiting row for one of R's queued GitHub jobs (3). A granted slot is
held by that row; no agent job can claim it, so the runner never listens while the slot is
wanted elsewhere, and the claim race of a free-slot standby never arises.

**2. Stopping a runner that listens.** One case only: a granted runner given no job within 3
minutes (the job was cancelled, or a runner elsewhere took it). The worker stops it only while
no `Runner.Worker` runs under it and the hook has not written its reservation file, then sends
SIGTERM (exit 143 while listening loses nothing, seen 2026-12-12). The slot is held until the
listener has exited, and given back only if no job started under it; a job that started keeps it.
No check proves that no assignment arrives in the second before the signal, so that window
stays: to try on the node first, a job sent to a `--once` runner and SIGTERM inside that second
(whether the job fails or goes back to GitHub's queue). A grant is a lasting state with its
listener's process id, renewed by the worker each round like a reservation, and found again
after a worker restart; a second start for one grant is refused. Supervision's rule of 60 s
without `Runner.Worker` does not apply to a grant that listens.

**3. Waiting rows.** Every 10 s the worker reads, for each repository of its `queue` runners,
the queued and in-progress runs (`actions/runs?status=...`) and the jobs of each
(`runs/<id>/jobs?filter=latest`), through the node's `gh` (read access is enough), each with
`If-None-Match`, so an unchanged list is a 304 that GitHub does not count. A job counts when it
is `queued` and its labels are all among one of the node's runners' labels. The worker sends the
whole list each time (`gh_queue`: repository, GitHub job id, run id and attempt, job name,
workflow, branch, `created_at`, labels, the actor); the coordinator keeps one waiting row per
GitHub job id (a reservation row, `kind = 'runner'`, state `queued`, marked in a table of its
own, `gh_waiting`, so the store keeps its schema version), `queued_at` GitHub's `created_at`.
A job missing from two of a node's lists in a row leaves that node's report, and the row
leaves the line when no node reports it; a node silent for 60 s takes only its own report. Two nodes with runners of R report the same job id: one row, eligible on both, granted to
the first with room.

A granted row: the worker writes the grant's job id into the runner's folder
(`.mulebox-grant`) and starts the `--once` unit. Its hook sends `reserve` with `grant`, and the
coordinator binds the run to the granted row (`acquire` answers at once). The hook has no
GitHub job id; it binds by the grant file and reports the run id, attempt and job name, which
the coordinator matches to the waiting rows. The guard runs first as today, with its kill of
`Runner.Worker`, so a fork's run is refused there and its grant taken back. The runner may be
handed another queued job of R than the row's: the run's own requirements (size, labels) are
checked again, and if they fit the slot the two rows swap identities in one transaction, keeping
their places; if not, the run waits in the hook as today. A swap means queue order between jobs
of one repository is not strict. The hook's own wait stays for what this cannot close (a hold put ahead between the grant
and the hook) and for runners in `listen` mode.

API use per repository: 2 list calls each 10 s, mostly 304s, and one per run with queued jobs.
Pages are followed to the end; a partial failure keeps the last whole list. Polls of all
repositories share one budget, and stop while the token is near its limit
(`X-RateLimit-Remaining` under 500, or a secondary limit's `Retry-After`), said with the reason
on the rows and in `doctor`; the runner never falls back to listening on its own, which would
break the promise of the clock. Labels are matched without case.

**4. Fourteen days.** GitHub removes a self-hosted runner that has not connected for 14 days
(1 day for an ephemeral one). A repository with no CI for a week would lose its runner. So a
runner that has not connected for 7 days (counted from its last successful listen) gets a
keep-alive round: a granted row of its own, only
when the line is empty, for 60 s, then stopped as in 2; if a job comes in that minute it runs, as
the slot is its own. A `--once` that fails to register (`runner was removed`) marks the runner
`removed by GitHub` in `runner list` and `doctor`, with the fix (`mulebox runner add` again).

**5. What else.** Isolated runners are unchanged (their own one-job runners, M23.6). The
coordinator announces `github-queue` in its reply to `gh_queue`; a worker that gets no
announcement keeps `listen` mode, and an older worker never polls. `mulebox queue`, `status` and
the dashboard's row say `waiting in GitHub's queue; its time limit does not count this wait`,
with GitHub's 24 hours: from 20 hours the row says when GitHub will cancel it. The start
estimate (M16.13) plays waiting rows like reservations, their usual length from the same
repository and job.

**6. Build, in steps that ship alone.**
1. Trials on the node with the drill repository: SIGTERM in the second after assignment; a 304
   through `gh api -i`; a second job of a running run (`needs:`) seen queued; labels matched.
2. The poll and the rows, watch only: rows shown as waiting in GitHub's queue, never granted;
   runners unchanged. Tests with recorded API answers.
3. Grants: the `--once` template, the grant file, `reserve` with `grant`, swaps, the 3-minute
   stop; `runner mode`; opt-in per runner.
4. The keep-alive and `removed by GitHub`.
5. Docs, the skill, troubleshooting; the done-when; then the owner's call on the default.

Done when (phases.md): on the real node, with the line full, a CI run of a 30-minute limit waits
longer than that and then runs to the end.

**Decided by the owner (2026-12-15), as both reviewers recommended:** opt-in per runner until
the done-when passes, then the default; no standby; the keep-alive, a 60 s listen after 7 days
with none, only while the line is empty; the runner's version pinned with a tested ceiling, and
`doctor` warning before GitHub's minimum version passes it. Fable's points (who asks for a row's
grant and pins it, a slot granted for the repository rather than one row, binding with no row,
the runner's own update round, rollback, launchd, job id with attempt, 60 to 90 s for a runner
given no job, no lasting process ids, checking that a 304 is free) go into step 3's design.

**Changed by the owner the same day (2026-12-15), after a check of what GitHub supports and
opinions of Fable and Astra.** `--once` still works but prints that it "is going to be deprecated
in the future, please consider using '--ephemeral'" (no date; runner 2.339.0's `--help` no longer
lists it), and GitHub's docs say it "cannot guarantee" a persistent runner is not handed a job
while it shuts down. GitHub's supported one-job runners (`--ephemeral`, just-in-time) need a new
registration per job, which only a repository admin can get (or, in an organization, a token
with the organization permission "Self-hosted runners: write"). The owner is admin of some
repositories and only a developer on a client's (a personal account, so no organization route).
So one grant mechanism with three runner modes, per runner:
- `jit`: a just-in-time runner made by mulebox on the grant (runners/jit.py, as isolated runners
  do), where the node's `gh` is admin. GitHub's recommended way; a runner deleted before it got a
  job never gets one, so no stop race, no version pin and no keep-alive. Preferred wherever it
  works.
- `once`: `run.sh --once` on the grant, for a repository where the owner is only a developer; no
  ask to its admin. Opt-in while GitHub keeps it, with the version ceiling and the keep-alive
  above. A start that fails (GitHub dropped it, or removed the runner) falls back to `listen` and
  says so; a developer's node cannot list runners (that needs admin), so it learns of a removal
  only from a failed start.
- `listen`: today's persistent runner and the hook's wait, the default until the done-when
  passes, and the fallback.
Both reviewers: no scale sets (preview, the same admin rights, when their clock starts is not
documented); no GitHub feature lets a non-admin's runner take jobs only when ready. A lasting way
for a client's repository if `--once` goes: in an organization, a runner group limited to the
repository and a token with "Self-hosted runners: write" only (Fable); on a personal account only
an app with repository "Administration" (Astra), which can also delete the repository, so asked
of a client only if they are at ease with it. GitHub refuses runners not updated within 63 days
of a newer release (not 30), sooner for a critical security update. The 14-day removal of offline
runners is not in GitHub's docs as read on 2026-12-15: to be seen before the keep-alive relies on
it. Build order: the poll and waiting rows (watch only), then `jit` on an admin repository, then
`once`.
Tried 2026-12-15 with the node's `gh`: a conditional request (`If-None-Match` with the list's
ETag) on a repository's queued runs answered 304 three times with the rate limit's remaining count
unchanged, so an unchanged poll is free, as Fable asked to check.

Built 1.123.0, step 1, watch only (runners/gh_poll.py, gh_watch.py, runner_mode.py,
coordinator/gh_waiting.py, gh_queue.py, client/github_waiting_lines.py): `mulebox runner mode`
keeps `listen|jit|once` in `.mulebox-runner.json` (an older worker ignores it, so a rolled-back
worker keeps the runner listening); the worker polls each repository of its `jit` and `once`
runners every 10 s and sends `gh_queue`; the coordinator keeps the rows in `gh_waiting` and shows
them in `queue_ok`'s `github_waiting` and in `mulebox queue` ("Waiting in GitHub's queue: its
time limit does not count this wait", from 20 hours when GitHub cancels it). Nothing is granted
and the runners listen as before; the dashboard's rows come with step 3's grants.

**Step 2, `jit` (built 1.124.0), with Fable's points answered.** Who grants and pins: the
coordinator, when a worker's `gh_queue` names for a job the `jit` runner it fits
(coordinator/gh_rows.py); the job gets a queued reservation row pinned to the first node that
reports it, `queued_at` GitHub's `created_at`, so it stands where GitHub put it, and
`reservations.try_grant` decides as for any row, every rule of the line kept. The reply names
the granted rows, again each time until the run binds, so a lost reply loses nothing. A slot for
the repository, not one job: the node makes a just-in-time runner for the grant
(runners/jit_host.py), whose hook sends `reserve` with `grant` (from its `.mulebox-jit.json`);
the run binds to the granted row whatever job GitHub gave it, and the row takes the run's names
and key, so the job it was made for gets a new row if it still waits. A row never bound leaves
without a trace: its job left GitHub's queue, its runner got no job in 90 s (deleted on GitHub
first, so it never gets one) or its node stopped reporting (its lease, 120 s). Waiting rows are
not in `runner_jobs`, so supervision never takes them for a dead runner. The runner: a folder
beside the runner (`<runner>-<8 letters>`, skipped by every listing of runners), GitHub's programs
hard-linked (no space, and never written in place), its `.env`, hooks and guard as the runner's,
started through the runner's own service unit with a `run.sh` of mulebox's that passes the
configuration once and, after the runner ended, says so and sleeps until the worker stops the
unit, so `Restart=always` and launchd's `KeepAlive` never start it again, and a reboot finds
nothing to run. The folder alone says its state (no lasting process ids): it goes 90 s after the
runner ended, once its last log lines were read. `runner mode <r> jit` asks `gh` whether it is an
admin first and stops the runner's own service; `listen` starts it again. Rollback: an older
worker makes no just-in-time runner, so `listen` comes before going back (install.md). Not done:
the runner's own update round (a just-in-time runner of an old version may update itself as it
starts; to see on the node), launchd seen. Sol's review the same day, fixed before release: a retried bind gets its row again; a
row whose node went away moves to a node that reports its job, and any node's report drops rows
of jobs no node reports; only slots the worker says it holds (`held`) are renewed, and a grant
for a runner no longer in `jit` is given back at once; a coordinator restart drops an unused slot
as the lease does; a runner that ended is removed even with a reservation file left by a crash;
the slot's size, not the runner's later one, goes into its runner.

**Step 3, `once` (built 1.125.0).** The same grants. On one, the worker runs the runner's own
registration once (`run.sh --once`) in its own folder, as a transient systemd unit
(`mulebox-runner-once@<runner>`, the runner's CPU and IO share, its stop passed on, no restart,
nothing at boot), so supervision and the live log see the run as any other. The round's grant is
kept in the folder (`.mulebox-once.json`) for the hook; a grant file counts only for a runner in
`jit` or `once` mode, so one left behind never binds a run of a runner listening again. The
coordinator grants one slot per runner at a time (a granted slot not yet bound, or a run under
the runner's name), as a `--once` round takes one job. A round given no job in 90 s is stopped
with SIGTERM (exit 143 while listening loses nothing, seen 2026-12-12) and its slot given back.
A round that ended before any job with another status (GitHub dropped `--once`, removed the
runner, refused its version) puts the runner back in `listen`, its service started, said in
the worker's log; so does a round that could not start. Runners newer than 2.339.0, the newest
tried, are refused `once` and keep listening (once_host.TESTED_MAX, raised after a trial).
systemd only for now; launchd later. Not built yet: the 7-day keep-alive and `removed by
GitHub` (design step 4), as GitHub's docs as read do not confirm the 14-day removal. Sol's review the same day, fixed before release: a round counts as
having taken a job only by a reservation file naming its own grant (one a crash left names an
older one) or a job process; a grant for a runner whose last round is still being ended waits
(`held`, tried again) and never falls back; the round's state is read first, so an ended round
is always ended; a stop that fails keeps the slot; pause, boost and the CPU reading follow the
round's unit while one runs. The second before a stop stays open, as written above. Astra's review after: a round whose state cannot be read is kept, never
ended; a row moved to another node takes that node's runner size; a queued row is granted only
while its runner names its job in the report, so a runner resting after a failure gets nothing;
jobs that fit two runners are spread over them.

**7. Questions for the owner.**
- Default: `queue` for a new host runner, or opt-in. Recommended: opt-in until the done-when
  passes, then the default, existing runners switched by `runner mode`.
- A listening standby on an idle node (starts a run about 30 s sooner, brings back the claim
  race). Recommended: not now; measure the delay first.
- The keep-alive each 7 days. Recommended: yes, with a warning when a runner's rows keep waiting.
- Pin the runner's version while `--once` is used, as GitHub's runner warns it will be
  deprecated. Recommended: yes; `doctor` warns when a newer runner drops it.

**Opinions.**
- Sol (gpt-6.1-sol, 2026-12-15): sound in direction, experimental until its gaps close.
  `--once` keeps a persistent registration, which GitHub's runner warns will be deprecated: pin
  and test the runner versions. The stop race stays open whatever is checked: hold the slot until
  the listener exits and any job it took is accounted for (taken into 2). Grants need lasting
  states, renewal, recovery after a restart and fencing against a second start; supervision's
  60 s rule conflicts with a 3-minute listen (taken into 2). The swap needs a precise, atomic
  rule and a check of the run's real requirements (taken into 3). Labels without case, runner
  groups, pagination, partial failures, a node's own report expiring alone; the hook lacks the
  GitHub job id, so say how it binds (taken into 3). One budget for requests, secondary limits,
  and never a silent fallback to listening (taken into 3). Keep the guard's kill and take a
  refused run's grant back. Announce the capability before disabling a service; fence older
  workers and rollbacks. On the questions: opt-in until the done-when; no standby; the keep-alive
  each 7 days counted from the last connection, with a warning when a runner starves.
- Fable (2026-12-15): sound in direction (granting only to a row the coordinator ordered removes
  the claim race), with changes. Missing: who asks for a waiting row's grant and when it is pinned
  to a node (today a grant comes only from a hook's `acquire`, pinned at `reserve`), in one
  transaction so two nodes never both listen; a swap is the normal case, as GitHub hands any
  queued job of the repository to the runner, so grant "a slot for the repository at the place of
  its first row" and let the hook's run take its own row or the oldest that fits; a job queued
  after the last poll must bind with no row; a size that does not fit, falling back to the hook's
  wait, says so on the row; a round the runner spends updating itself is a retry, not "no job";
  pin the runner's version with a tested ceiling, as GitHub refuses runners about 30 days old; a
  worker rolled back (M23.7) must not leave a runner with no unit (keep the mode where an older
  worker ignores it safely, or enable the persistent unit again); Mac nodes use launchd; key rows
  on job id and attempt, as a rerun's job ids differ. The stop race is acceptable if tried; stop a
  runner given no job after 60 to 90 s rather than 3 minutes, sooner when its row is gone from two
  polls. Overbuilt: lasting grant states with process ids, where the unit's own state says whether
  a listener runs; the step after the first real use only then. Rate limit: check that a 304
  through `gh api` is free for this token (10 repositories would be 7,200 calls an hour
  otherwise), poll only repositories with a recent run, back off when idle. On the questions: 1
  opt-in until the done-when, then the default; 2 no standby; 3 the keep-alive yes, after 7 days
  idle only, 60 s; 4 pin, `doctor` warning before GitHub's minimum version passes it.

### A checkout that fetches only what changed (M23.14, design note 2026-12-15)

Why. On 2026-12-13, over the node's VPN line at about 26 KB/s, `actions/checkout` took about 8
minutes in each job of mulebox's own CI, and a test job reached its time limit before any test
ran. Those jobs ran on isolated runners: a fresh container per job (Runners for public
repositories, above), so every checkout starts empty and downloads a depth-1 copy, 12.5 MB for
mulebox, and the three jobs of one run download it three times. Host runners keep
`_work/<repo>/<repo>/.git` between runs (seen on the node: 42 MB and 381 MB for two projects), so
their checkout already fetches only new objects; they gain only on a runner's first run.

What checkout does (read in actions/checkout, `git-source-provider.ts` and
`git-directory-helper.ts`):
- A folder holding `.git` whose `origin` is exactly `https://github.com/<owner>/<repo>` is kept:
  `checkout --detach`, its branches deleted, `clean -ffdx`, `reset --hard HEAD`. Any failure there,
  an unborn HEAD included, deletes the folder's contents and starts fresh.
- Otherwise `git init`, `remote add origin`, then `git -c protocol.version=2 fetch --no-tags
  --depth=1 origin +<sha>:refs/remotes/origin/<branch>`.
- Its git commands get the step's whole environment.

Measured on a dev machine with mulebox's own history: a depth-1 fetch into an empty repository
received 12.5 MB (1,631 objects). With git alternates pointing at a bare copy 30 commits behind,
338 KB (228 objects); with the copy already holding the commit, nothing. The same through
`GIT_ALTERNATE_OBJECT_DIRECTORIES` on an empty, freshly made repository, and with the copy
read-only. At 26 KB/s that is 8 minutes against 13 seconds, or none. A copy that is missing does
not fail the fetch, but every git command then prints `error: unable to normalize alternate
object path`.

#### The copy
One bare copy per repository on the node, `<runners>/_mirrors/<owner>/<repo>.git`, never shallow:
- Fetched only by the node: no token for a public repository; for a private one, the node's `gh`,
  already the repository's admin for its one-job runners. The token never enters a container and
  is never written in the copy's configuration.
- The node fetches the job's commit into it as soon as the bridge reads the job's request
  (place_bridge.py), beside the slot wait and with a time limit, so the job's own fetch finds
  everything there. Fetches into one copy are one at a time; git's automatic gc and maintenance
  are off in it.
- Only that repository's runners get it, read-only, chosen from the runner's own metadata on the
  node after the guard, never from a path or URL the container sends. A job can read the copy's
  whole history, as its token can read the repository; a copy is never shared between
  repositories.
- Packs are removed or replaced only when no container of that repository runs, an idle one or
  one kept across a worker restart included (place_handover.py), as a running job borrows them.
- Removed with the repository's last runner; its size listed in Storage.
- Any failure (no copy yet, a fetch over its time limit, a broken copy) means a normal checkout,
  said in one line of the hook's output, never a failed job.

#### How checkout is pointed at it, without editing the workflow
- **A, a seeded folder.** The job-started hook inside the container makes
  `$GITHUB_WORKSPACE/<repo>` a repository with checkout's exact `origin`, an
  `objects/info/alternates` line to the copy, and a detached HEAD at the copy's tip with its files,
  so checkout takes the path that keeps a folder. More to get right (a path the workflow may
  change, files written for nothing), and if checkout still decides to start fresh, the
  alternates line goes with the folder and the checkout is the slow one of today.
- **B, the environment.** The container starts with the copy's object store mounted read-only at
  `/mulebox-mirror` and `GIT_ALTERNATE_OBJECT_DIRECTORIES=/mulebox-mirror` set, only when the copy
  exists. Checkout makes its repository as usual and fetches only what is missing. No hook
  change. The variable reaches every git command of every step: a clone of another repository
  then sends this one's commits to GitHub as haves, harmless but worth knowing. The mount and the
  variable are fixed when the container starts, before GitHub gives it a job, so a repository's
  first job, before any copy exists, goes without (or the copy is made empty when the runner is
  made).
- **C, a git server on the node** with `url.insteadOf` in the container: dropped. It opens the
  node to the isolated network, which is kept off it, and checkout's token header is scoped to
  github.com.
- Host runners stay as they are.

#### Opinions
- **Sol** (gpt-6.1-sol, 2026-12-15): B for a trial; it keeps checkout's own path and avoids A's
  extra checkout and its dependence on checkout's cleanup; A as a fallback if B's reach into every
  step is not acceptable. Mount only the object store, read-only; serialize updates; never delete
  packs under a borrowing container; a non-shallow copy, its shallow file never shared; no
  `safe.directory=*`. A trial must show checkout getting the variable, cold, stale and warm
  copies saving total traffic and time (the node's own fetch counted), pull request merge refs,
  force pushes and unrelated clones working, writes and other repositories refused, and every
  failure falling back without eating the job's time limit.
- **Fable** (2026-12-15): B, but not as written above. Tried with git 2.56.1 on mulebox's
  history and checkout's exact fetch line: with the copy's `objects` as the alternate, a copy 30
  commits behind cut 12.9 MB to 1.1 MB and a copy holding the commit to nothing; the same objects
  at a path not ending in `/objects`, with no refs beside them, saved nothing. The saving comes
  from the copy's refs (git lists them in the folder above an alternate named `objects` and sends
  them as haves), so mounting only the object store saves nothing. Its fixes: mount the whole bare
  copy read-only and point the variable at `/mulebox-mirror/objects`; keep the node's fetch of the
  job's commit under a ref (such as `refs/mulebox/<sha>`, pruned later), or the warm case sends no
  have; measure received bytes in the real container, as git may refuse the copy's refs to a user
  that does not own it (dubious ownership) and lose the saving silently. Missing in the note: the
  node's fetch only after the guard passes (the sha checked as hex, the URL from the runner's
  metadata, `transfer.fsckObjects` on, no prompts); the slot's answer waiting for that fetch up to
  a limit and the fetch killed at it, so two downloads never share the slow line; a history
  rewrite leaves old objects in the copy for every later job, so a reset command or a rebuild when
  idle; LFS and submodules gain nothing; packs arriving mid-fetch are safe (git needs the `.idx`,
  renamed last). On the questions: 1 B mounted as above; 2 make the copy with the runner; 3 leave
  host runners; 4 yes, with the reset, the copy readable only by the container's user or group.

#### Decided by the owner (2026-12-15): every recommendation below
B as Fable corrects it, the copy made with the runner, host runners left, private repositories
fetched with the node's `gh` and a reset for rewritten history. Next: the trial on the drill
repository's isolated runner, then the build.

1. A or B. Recommended: B as Fable corrects it (the whole bare copy mounted read-only, the
   variable at its `objects`, the job's commit kept under a ref), after a trial on the node with
   the drill repository's isolated runner.
2. A repository's first job, before a copy exists: go without, or make the copy when the runner
   is made. Recommended: make it when the runner is made (one full download, on the node's time,
   not a job's).
3. Host runners: leave them, or give their first run the copy too. Recommended: leave them; their
   checkout already fetches only what changed.
4. Private repositories: the node's `gh` fetches the copy. Recommended: yes, as it already makes
   their one-job runners; a repository whose admin the owner is not (a client's) gets no copy
   until asked.

#### Built (2026-12-16)
As decided, B as Fable corrects it; the trial on the node the same day (phases.md, M23.14)
confirmed each figure the note relied on. Modules in runners/: mirror.py (the copy: make, the
job's fetch and its check, refs, retire and sweep), mirror_lock.py (its two locks),
mirror_git.py (git with no prompt, no user config, a group killed at its limit or on a cancel,
the token only in its environment), mirror_mount.py (the container's mount and label, the
sweep), mirror_use.py (the job's fetch and its line), mirror_keeper.py (the worker makes
copies), commands_mirror.py (`mulebox runner mirror list|reset`); place.py, place_bridge.py,
place_hook.py, place_container.py, place_manage.py and storage_scan.py use them. Astra's review
the same day fixed 1.

Decided while building:
- **Made by the worker, not by `runner add`.** "Made with the runner" became: the worker's
  place keeper starts a background make for every isolated runner's repository that has no
  copy, within its 10-second sync. `runner add` stays quick, the download is on the node's
  time, a runner made before this version gets a copy after the upgrade, and a failed make is
  tried again (10 minutes, an hour, then every 6 hours). The copy is fetched with every branch
  (`+refs/heads/*:refs/heads/*`, `--no-tags`), so the haves a checkout sends start broad. Just
  before a new copy is put in place the keeper asks again whether an isolated runner of the
  repository is still on the node, under the copy's `use` lock, so a runner removed during the
  first download leaves no copy behind.
- **Two locks per copy** (mirror_lock.py, files beside it). `fetch`, exclusive: one git writes
  at a time, a make included; its descriptor is handed to git, so the lock lasts as long as git
  and its helpers do, also when the worker that started them is gone. `use`: shared while a
  container starts (from reading the generation until the container runs, at most 60 s, after
  which a container not running is removed), exclusive to retire a copy or put one in place. So
  a container's label always names the copy Docker really mounted.
- **Replaced whole, never changed in place.** A copy is only ever added to (fetches; gc off;
  pruning old job refs removes refs, never objects; a half-written pack of a killed fetch is
  removed under the fetch lock). A reset renames it to `.retired-<repo>.git-<generation>`; the
  bind mount of a running container follows the folder, not the name, so a job keeps what it
  started with. Each container carries its copy's generation as the label `mulebox.mirror`,
  and a retired copy is removed only when no container (`docker ps --all`, so idle and
  handed-over ones count) carries it: by the next round of a place of that repository, by the
  keeper every 5 minutes, or by the reset itself. The retired copies are listed before
  Docker's labels are read, and only those listed may go, so one retired in between waits for
  the next sweep. So "removed only when no container runs" needed no wait for an idle node: a
  place always has an idle container waiting for GitHub, and the old copy simply outlives it.
  Docker that does not answer removes nothing.
- **The rebuild is the reset.** `mulebox runner mirror reset <runner>` retires the copy and the
  worker makes a new one at once; jobs between check out as before.
- **The job's fetch.** After the guard passes, a thread fetches `GITHUB_SHA` (checked as 40
  lower-case hex; the URL from the runner's metadata) into the copy the container mounts, only
  if that is still the current generation (checked again under the lock). The token of a
  private repository is asked for inside the fetch, after the lock. The ref is
  `refs/mulebox/<ms>-<sha>`, named by when it was written; a commit the copy had already gets a
  new one, and beyond 50 the oldest written go, never the one just written. Fetched or had, the
  commit's whole tree is then read from the copy (`git rev-list --objects --missing=error -n 1`):
  a copy holding the commit without a blob under it is broken, retired, and made again.
- **The wait is short.** The fetch runs beside the slot wait, up to 10 minutes from its start;
  once the slot is granted the answer waits for it at most 45 s more, then stops it (git
  killed as a group; a token not yet asked for never asked), so the job's own checkout never
  shares the line with it and a short job's time limit is not spent waiting. git also gives up
  a fetch that moves under 1 KB/s for a minute. The hook prints its line before the slot's.
- **A copy known broken is turned off for the job.** When the copy holds the commit without
  all under it (`BrokenCopy`), or was renewed after the container started, the answer says
  `copy_off`, and the hook writes `GIT_ALTERNATE_OBJECT_DIRECTORIES=/tmp/mulebox-no-copy/objects`
  (an empty folder it makes; git uses it with no warning) to `$GITHUB_ENV`: checkout then
  downloads everything, as before. A fetch that failed, ran out of time or was stopped after the
  slot keeps the copy on (the owner, 2026-12-16): the copy is as it was before the fetch, git's
  alternates supply only objects it really has, and checkout fetches the rest, so the partial
  saving stays. A container started with no copy gets no
  fetch (it has no mount, and its own checkout would share the line).
- **No symlink followed.** Every folder of a copy is reached through safepath (no symlink below
  the runners root), the locks opened through a descriptor of the owner folder.
- **Permissions.** The copy is made with `--shared=0644`, so the container's user reads it;
  the folders above it stay the node user's own (0750), as a bind mount needs no way through
  them. No `safe.directory`: alternates do not check ownership (trial).
- **Storage.** The copies are `checkout_copies` among a report's shared parts, apart from
  `runners` (which no longer counts them); the dashboard adds them to "GitHub runners" in the
  ruler and lists "Checkout copies" under Caches and tools. An older node sends no such key.
- **No new error code**: nothing the copy does fails a command a user runs, but the reset's
  usage (`runner.usage`); its own failures are `runner.failed` in the worker's log.

## Isolation per job (M23.1, decided by the user 2026-11-14)

Today a job runs under systemd as the node's user. Code an agent wrote, or a package it pulled in,
can read what that user can: `~/.ssh`, the `gh` login, the coordinator's key, other projects'
folders, and it can use Docker, which is root on the node. Safety above says so: mulebox is not a
sandbox. This is a proposal to make it one, as a choice, for nodes that run code their owner has
not read.

**Levels.** `isolation:` names how far a job is kept from the node:

| Level | A job runs | Keeps it from | Costs |
| --- | --- | --- | --- |
| `none` (today) | as the node's user, under systemd | other jobs' files, by convention only | nothing |
| `container` | in a fresh container per job | the node's home, keys, other projects, Docker itself | about 1 s to start; no Docker in the job (below) |
| `vm` (later) | in a throwaway virtual machine | also the node's kernel | a VM image to keep; 10 to 30 s to start; memory set aside per job |

`vm` is named so the field has room for it; it is not part of this step.

**Who decides.** The node's owner carries the risk, so the node sets a floor and a project can
only ask for more: `isolation = "container"` in node.toml makes every job there run isolated,
whatever `.mulebox.yml` says; `isolation: container` in `.mulebox.yml` asks for it on a node whose
floor is `none`. A node that cannot give a level (a Mac, below; a node with no Docker) does not
claim a job that asks for it, through its capabilities, as with `needs:`. Proposed default floor:
`none`, so nothing changes for anyone until they ask.

**The container.** Built like an isolated runner's place (`runners/place_container.py`), so the
confinement is one piece of code:

- Mounts: the job's branch tree (read-write), its own package caches (read-write, as today), the
  node's toolchain folder (read-only), the browser folder for `needs: [playwright]` (read-only).
  Nothing else of the node: no home, no `~/.mulebox` beyond these, no Docker socket.
- The node's user id (`--user`), so files the job writes are the worker's to clean, with no
  `reclaim`; all capabilities dropped, `no-new-privileges`, a read-only root file system with a
  `tmpfs` for `/tmp`, `HOME` inside the job folder. Limits on memory and processes; CPU weight as
  today, so Boost and Freeze (`docker pause`) work as they do for a runner's place.
- The image: a mulebox job image, built once per node from Ubuntu with git, a compiler and the
  usual build tools, matching the node's own system so toolchains it installed (M17.3) run in
  it. A project may name its own (`image:`), then bringing its own toolchains.
- Network: one network per job. It reaches the internet and the job's own compose services; it
  does not reach the node's own services on 127.0.0.1 (dashboard, a database the owner runs).
  The node's LAN stays as reachable as the firewall leaves it, as for a runner's place.
- What a job is told and measured stays the same: `env:`, `job_env`, ports, check-ins, activity
  (the container's CPU through the engine, `worker/docker_stats.py`), cancel and time limits.

**Compose jobs, the hard part.** Today a job line runs `docker compose exec -T api ...` with the
node's Docker. Inside the container there is no Docker, and giving it the socket would undo
everything above. Three ways were weighed:

1. **The socket mounted in.** Refused: Docker access is root on the node.
2. **The worker runs Compose, the job gets a narrow door (proposed).** The worker brings the
   job's services up as well as down (today `up` runs inside the job's unit, teardown is already
   the worker's), under the same policy (`worker/compose_policy.py`), which already refuses what
   reaches past the job. The
   container joins the services' network, so `db:5432` works by name. For job lines that use
   `docker compose exec`, the container gets a socket from a small mulebox proxy that answers
   only `exec`, `logs`, `ps` and `inspect`, and `start`, `stop` and `restart`, each only for a
   container with this job's labels, and a listing shows only those; anything that would make a container, an image or a volume
   (`run`, `create`, `build`, `pull`, `cp`) is refused with a message. Images stay in the node's
   cache, so no extra download over a slow link. The cost is the proxy itself: code that must
   read Docker's API exactly, and tests against a real engine.
3. **A Docker engine of the job's own** (Docker-in-Docker, or Sysbox so it needs no privileged
   container). Any job line works, `docker build` and Testcontainers too, and nothing of the
   node's engine is reachable. But every job starts with an empty image cache, so every image is
   pulled again (minutes per job on a node behind a slow VPN), unless a registry mirror is kept
   on the node, and Sysbox must be installed by the owner with root.

Proposed: way 2, with way 3 left for a project that builds images or uses Testcontainers, which
then runs at `none` on a node that allows it. A job line that needs more than the proxy allows
fails with a message naming the call, not a hang.

**Mac nodes.** An Xcode build needs macOS, and macOS runs no macOS containers, so a Mac node offers
no `container` level for Apple jobs: it claims none that asks for it. A Linux-container job on a
Mac (Docker Desktop) could get it later. The macOS route is `vm` (Apple's Virtualization
framework), a step of its own.

**Left as it is.** A container shares the node's kernel, so a kernel bug is a way out; `vm` is
for that. Compose services run images the project chose, contained by the policy, not by this
step. A package cache is still a channel between jobs of one project, on purpose.

**Built:** part 1, 1.18.0: `isolation:` and `image:` in `.mulebox.yml` (common/isolation.py,
the need `isolated` a Linux worker with Docker offers by itself), the container
(worker/isolated.py, mulebox's image in worker/job_image.py, the confinement shared with a
runner's place in common/confined.py). The job's unit runs `docker run`, so cancel, time limits
and the log stay the unit's; the container and its network carry the job's labels, so the
teardown of compose jobs removes them, and pause and boost reach it. The project's git
repository is mounted too, as the branch tree is a worktree of it. A compose job asking for it
is refused until part 2.

Fixed in 1.78.0, after Sol's review of M27.8: the project's repository reaches the container
read-only, and the worker's git in a branch's folder names its git directory from the
repository's own records (`workspace.tree_git`), as a job could rewrite the folder's `.git` or
the repository's config to set `core.fsmonitor` or a filter, which the worker's next git command
would have run on the node. A job with no compose services gets its values on the node only
renamed (`MULEBOX_CARRIED_<NAME>`, back under their names inside the container), as the node's
bash and `docker` start it and would honour `LD_PRELOAD` or `DOCKER_CONFIG`; a compose job's door
runs in an isolated Python. A job in the container can no longer commit or fetch into the
repository; reading it works.

Fixed in 1.78.1, after Sol's and Fable's reviews of compose from away: an isolated compose job's
model reads nothing of the node outside the job (`worker/compose_strict.py`): bind mounts,
read-only too (a service could mount `~/.ssh` and the job read it), `env_file:`, `secrets:`,
`configs:`, and a build's context, Dockerfile and extra contexts must be inside the checkout or
the job's caches, after links are followed; `/etc/localtime` and `/etc/timezone` read-only are
the exceptions. `docker compose config` runs for it with only what the Docker CLI needs of the
worker's environment, so `${VAR}` reads nothing else. The door refuses start and restart of a
container that mounts a folder below the job's folder or a cache: the job could put a link in
its place, and Docker follows it at each start (seen on the node: a restart mounted the folder
the link led to). A service that mounts the project's folder itself still restarts.

Part 2, 1.19.0: compose jobs. The job's unit runs, on the node, the lines mulebox writes for a
compose job (`up --wait` and the report of the services' logs on failure), then makes the
container with `docker create`, joins it to every network of the job's Compose project, and
starts it attached (`docker start --attach`), so the services answer by name. The door
(worker/docker_door.py, its rules in worker/door_rules.py) runs in the unit beside it, on a
socket under the jobs root, mounted as the container's `DOCKER_HOST`, with the node's `docker`
command and Compose plugin read-only; it takes one request per connection, passes on only what
door_rules.py names for containers carrying the job's label, records the execs it made, and
refuses the rest, saying so in the log. `localhost:$MULEBOX_PORT_...`, which the docs tell
projects to use, is forwarded inside the container to each service's own port
(worker/port_forward.py, run by the image's Python; TCP only). The mounted `docker` command is
the node's, linked against its system, so in a project's own image of another system `docker
compose exec` may not run, and with no Python there the ports are reached by service name.

Part 3, 1.20.0: the floor. `isolation = "container"` in node.toml makes the worker add the need
`isolated` to every job it claims (worker/job.py, `floored`), so a job whose project says
nothing runs isolated there; it applies from the next claim, like `slots`. Every worker offers
the need `unisolated` by itself unless its floor is `container`, and an explicit `isolation:
none` in `.mulebox.yml` asks for it, so such a job is never claimed by an isolated node, and with
none left the coordinator refuses it at submit and names the floor (coordinator/needs.py). A
project that leaves the field out takes its node's floor. A node older than 1.20.0 offers no
`unisolated`, so a project that writes `isolation: none` needs its nodes upgraded.

**Decided by the user (2026-11-14):** the default floor is `none`; compose jobs take way 2, the
worker running Compose and a narrow proxy; the job image is mulebox's own, and a project may name
its own `image:`; a project cannot ask for less than its node's floor: such a job is refused and
says why.

## Remote access through a relay (M27, the user's decisions, 2026-12-06)

Decided by the user on 2026-12-06, after two reviews by Sol and Fable: the direction, the
encryption, 2FA, away mode and Rust, then the seven points under Decided, at the end.

**What it is for.** Using mulebox away from home: `check`, `--detach` and `wait`, `logs`,
`cancel`, `fetch` and the rest of an agent's job commands, from any network, with the nodes at
home behind NAT on a changing address. Through a relay on a VPS the owner already has, on port
443, as the networks the owner works from may let little else through.

**What it is not.** Not SSH through the relay: that would put a login to the home machine, and
from it the home network, on the internet, and the stolen key of any device would be a shell. The
LAN keeps SSH exactly as today (Connections, above). Not a coordinator or a node on the VPS: a
coordinator there could make the home node run any code. Not a public dashboard.

### The pieces

```
dev machine                       VPS                         node at home (coordinator)
mulebox (Python CLI)                                          mulebox-gateway (Rust, own user)
  -> mulebox-link (Rust)  ==wss==> mulebox-relay (Rust) <==wss== dials out, holds the link
     holds the sessions     inner     routes ciphertext            -> remote entry (Python,
                            TLS 1.3   between paired ends             node user) -> the same
                            end to end                                handlers `mulebox rpc` uses
```

- **mulebox-relay**, on the VPS: only joins a device's connection to its home's coordinator
  connection and moves bytes between them. It can read nothing and forge nothing (below).
- **mulebox-gateway**, on the coordinator's node, a service under a system user of its own: dials
  out to the relay while away mode is on, ends the inner TLS, knows the paired devices, checks
  every request against its allowlist and limits, holds the private keys and the 2FA secrets
  where no job can read them.
- **The remote entry**, a small part of the coordinator in Python, as the node's user: a Unix
  socket only the gateway's user may open (a folder of mode 0750 with the gateway's group). It
  takes a request with the device's identity attached, checks the allowlist again, and calls the
  handlers `mulebox rpc` calls today, so a job sent from away is the same job as one sent at home.
  Two checks, in two languages and two users: a mistake in one is not enough.
- **mulebox-link**, on the dev machine: holds the sessions to the relay, so a command does not pay
  for handshakes (Speed, below). The Python CLI talks to it over a Unix socket in `~/.mulebox/run`
  (mode 0600) with the same message lines it sends over SSH today: for the CLI, the relay is one
  more way to send a line.

All three Rust parts use rustls and tokio (M28). The protocol is mulebox's versioned messages
(common/protocol.py) and the upload, delta and download streams of `mulebox rpc-*`, nothing new.

### Who could attack, and what they get

| Attacker | Gets | Closed by |
| --- | --- | --- |
| The VPS's owner, or anyone who breaks into it | who connects when, from where, how much; can cut or delay traffic | inner TLS end to end: no message read, changed or made up; padding of small frames |
| The CDN in front of the VPS (if proxied) | the same as the VPS: it ends the outer TLS | the same: the inner TLS never ends there |
| Someone who finds the relay | a 404 | admission tokens, 404 for everything else, the relay off unless away mode is on |
| A stolen dev machine, or its device key | job rights of that device until it is revoked, within its projects | remote jobs in a container with no home network; 2FA for what raises exposure; revoke from home, from another device, or by stopping the relay; trust runs out |
| A stolen phone (the 2FA app) | nothing alone | the device key is also needed |
| A hostile remote worker (M27.11) | the source and `env` of the jobs it runs; it can fake their results | its own certificate bound to the jobs it claimed; a list of projects it may run; no `[job_env]` secrets unless allowed |
| A job on the coordinator's node | today, the node user's files | the gateway's keys and secrets under another user |

### Encryption

Two layers. The **outer** one is ordinary HTTPS to the relay's address (`wss://`); a CDN may end
it, so it protects nothing beyond the hop. The **inner** one is TLS 1.3, carried in binary
WebSocket frames, from mulebox-link to mulebox-gateway; the relay sees only its records.

- **A private trust root of mulebox's own**, made on the coordinator at the first pairing and
  kept by the gateway. It signs a certificate for each device and each remote node. No public
  certificate authority is involved, and nothing about it is on the VPS.
- **Pinned keys**: a device checks the gateway's public key, not a name; the gateway checks that a
  device's certificate is from its own root and that the device is in its devices table and not
  revoked, on every connection and every request.
- **Keys**: Ed25519 by default; ECDSA P-256 where a key lives in hardware (below). Every
  certificate and pairing record names its algorithm, so a later move to post-quantum signatures
  is a re-pairing, not a redesign (Post-quantum, below).
- **Settings fixed, not negotiated**: TLS 1.3 only; ChaCha20-Poly1305 or AES-GCM; ALPN
  `mulebox-remote/1`, which also names the protocol's version, so there is nothing to downgrade
  to. No early data (0-RTT), no session tickets or resumption: every connection is a full
  handshake with fresh keys, so a key stolen later opens no recorded traffic. Keys renewed within
  a session every hour (TLS KeyUpdate), and a full new handshake at least daily.
- **Replay**: TLS orders and authenticates every record. Across a reconnect, a request that
  changes something carries an idempotency key, as `submit` already does; `cancel`, `job_ok` and
  the rest get one too, scoped to the device and bound to the request's content.
- **Hardware keys, optional**: where a device has a Secure Enclave, a TPM or a security key, the
  device key may be made there (P-256), so it cannot be copied off the machine. Never required:
  many machines have none, and 2FA covers them.

### Post-quantum (the user's decision, 2026-12-06)

The threat that matters now is **record now, decrypt later**: whoever is on the path (the VPS's
host, a CDN) keeps today's ciphertext and opens it once a quantum computer can break today's key
exchange. That would give them a project's code, logs and output years from now. Signatures are
a lesser worry: a signature only has to hold at the moment of the handshake, and a future
quantum computer cannot go back and log in to a past session.

- **Key exchange, hybrid and required**: the inner TLS offers and accepts only `X25519MLKEM768`
  (X25519 and ML-KEM-768 together, safe while either holds), and refuses a handshake without it.
  Both ends are mulebox's own, so nothing older must be served. It costs about 2 KB more per
  handshake. rustls has it with its aws-lc-rs provider (AWS's audited, FIPS-validated library, C
  and assembly behind a Rust interface); `ring`, the pure-Rust provider, has no ML-KEM.
- **Signatures, classical for now, ready to move**: Ed25519 (or P-256 in hardware) until ML-DSA is
  settled in rustls. Each certificate names its algorithm; device certificates last at most 90
  days; the trust root can be rotated from the first version (a new root, devices paired again
  at home, the old root refused), as the root is the one long-lived key.
- **2FA** is TOTP, an HMAC, which a quantum computer barely weakens: unchanged.
- **SSH on the LAN**: OpenSSH offers a post-quantum hybrid since 9.0 (`sntrup761x25519`) and
  prefers one since 10.0 (`mlkem768x25519`). A client's own settings can still put a classical
  one first: macOS's `/etc/ssh/crypto.conf` lists `ecdh-sha2-nistp256` ahead of them, so a Mac
  agreed on it with a node that offered both (seen 2026-12-06). mulebox does not change the
  user's ssh settings (the user's choice): `mulebox doctor` opens one connection with `-v`,
  reads what was agreed (`client/ssh_kex.py`), and warns with the `KexAlgorithms` line to add.
- **The relay's outer TLS** is the web server's and the CDN's, and carries only inner ciphertext:
  not required to be post-quantum.

### Pairing, at home only

A device is paired over the SSH it already trusts on the LAN, so the relay is never part of it and
cannot swap a key:

1. `mulebox remote pair` on the dev machine, at home. mulebox-link makes the device's key itself;
   the private part never leaves the machine.
2. The public key goes to the coordinator over SSH (`mulebox rpc`), with the device's name.
3. The gateway signs a certificate for it and sends back the certificate, its own public key and
   the relay's address and admission token, over the same SSH.
4. Both sides show the same short fingerprint.
5. 2FA was set up before the first pairing, by the one-time sudo step on the node, which shows a
   QR code at the node's terminal for an authenticator app and keeps the secret once the app's
   first code came back (Pairing as built, Setting up); a pairing asks a code of that app. One
   2FA secret per owner, shared by their devices: one entry in the app.
6. The device's projects are set: those it has run at home before (a new one later needs a 2FA
   code), and the pairing is in the audit log.

Lost phone or a broken 2FA: pair again at home. Being at home with SSH is the recovery, as it is
the root of trust.

### 2FA, asked once

A time-based code from an authenticator app (TOTP, RFC 6238), checked by the gateway, never by
the relay: the code travels inside the inner TLS.

- **Asked once**, when a device is paired. The device then stays trusted while it is used: its
  trust runs out after 30 days unused, or 90 days in all, after which it is paired again at
  home. Daily work never asks.
- **Asked again only for what raises exposure**: away mode on from outside, pairing another
  device, giving a device more projects, raising a limit or a trust length, allowing away mode
  from outside, changing 2FA itself. And for a third boost in a row of one project's jobs from
  a dev machine's key at home (Who may boost; from away `job_control` is refused anyway).
- **Wrong codes**: 5, then the device is locked out of codes for 15 minutes, recorded.
- A code works once and for its 30 s window; an agent the user gives one to gets that one action.

### Pairing as built (M27.4, 2026-12-06)

The details the sections above left open, decided while building it:

- **Where it runs.** The gateway's service does not exist yet (M27.6), so its pairing core is a
  binary, `mulebox-gateway --store <dir> request` (crates/mulebox-gateway): one JSON request on
  stdin, one reply on stdout, the same lines its socket will take later. The dev machine sends
  them over the user's own SSH as `mulebox remote-gateway` (coordinator/gateway_admin.py), which
  adds who asked (the SSH client's address, for the audit log) and, at pairing, the projects the
  device's name has sent jobs of (Decided, 3); a device key's gate cannot run it. The dev
  machine's side is `mulebox-link key` (crates/mulebox-link), which writes the key and prints only
  its public half, and `mulebox-link qr`, which draws the QR code.
- **The store.** `/var/lib/mulebox-gateway` (mode 0700, the gateway's system user) when it exists,
  run through `sudo -n -u <its owner> /usr/local/bin/mulebox-gateway`, a binary only root may
  change, with a sudoers rule for that one command line; else `~/.mulebox/gateway` under the node's
  user, for trying it out, every reply then saying `protected: false`. The store holds the root
  and the gateway's key with their certificates, `authority.json`, `two_factor.json`,
  `devices.json`, `pending.json` and `audit.jsonl`; every file is written whole (synced, renamed)
  and 0600, a link is never followed, and one request at a time holds the store's lock.
- **Setting up (1.67.0).** The root, the gateway's key (Ed25519, its certificate 90 days) and the
  owner's 2FA secret are made by `mulebox-gateway --store <dir> init [--label <name>]`, the last
  line of the one-time sudo step, run by the owner as the gateway's user (crates/mulebox-gateway,
  setup.rs). It runs only with a terminal on stdin and stdout, so the secret never lands in a log;
  shows the secret as a QR code and as text; and keeps it only once a first code from the app came
  back (three tries, else nothing is kept but the root). That code's step counts as used. Run again
  while 2FA is set up, it changes nothing. The user's decision: the sudo step itself makes the
  secret, so there is never a time in which 2FA is not set up and a pairing could set it.
- **Two requests.** `pair_begin` takes the name, the key's algorithm and bits. In the gateway's own
  store it never makes a secret: with none confirmed it refuses with `remote.two_factor_unset`,
  whose fix is the init line. Only in the store for trying it out, under the node's own user, does
  the gateway get `request --unprotected` (gateway_admin.py adds it there alone; the sudoers rule
  allows the exact `request` line, so a job cannot add it through sudo), and there the first
  pairing makes the root and, while 2FA is not set up, a new secret, returned only when the dev
  machine says a person is at a terminal (`setup_ok`), else `remote.code_needed`, so an agent's
  output never holds it. A job could set 2FA up first there, as it could read the keys anyway:
  the mode is for trying it out, and every reply says `protected: false`. The pairing
  waits 10 minutes (`pending.json`; a new one replaces it). `pair_finish` takes the code; on a
  right one it confirms a new secret, signs the device's certificate for 90 days, and records it.
- **Codes.** RFC 6238 with HMAC-SHA1, 6 digits, 30 s, as every app reads `otpauth://`; the step
  before and after now also count, for clocks a few seconds apart and a code typed as it ends. A
  code works once: no step at or before the last one used is taken again, for any device, as the
  secret is one. Wrong and used codes are counted per asker: at home one count, `home`, for every
  pairing, so a new key per try buys no tries; from away (M27.6) each device's own. The 5th
  locks that asker out for 15 minutes, in which no code is even looked at. Each wrong code and
  lock-out is in the audit log.
- **Trust.** A device's trust ends at the first of: 30 days after it was last used, 90 days after
  it was paired, its certificate's end. `Devices::admit` (for M27.6) refuses a key not paired,
  revoked or past its trust, and marks it used. Pairing a name again revokes the old entry
  ("paired again"); revoked entries stay, so a revoked device's jobs keep their name. A key paired
  under one name is not taken under another.
- **Resetting 2FA** (a lost phone) is `mulebox-gateway --store <dir> reset-2fa`, run as the
  gateway's user on the node: not a request, so neither the dev machine nor a job can send it, and
  the sudoers rule does not allow it. Devices stay paired. The next secret, too, is made only by
  `init`, run again by the owner; pairings are refused until then. The window of 1.66.0, in which
  whoever reached the node's user, a job included, could set 2FA up before the owner's first
  pairing or after a reset, is closed (1.67.0).
- **New error codes** beside those under Errors: `remote.two_factor_unset` (1.67.0),
  `remote.code_locked`, `remote.pairing_expired`,
  `remote.device_invalid`, `remote.request_invalid`, `remote.store`, `remote.internal`,
  `remote.not_installed` (common/error_codes.py).

### What a device may do

Every request carries the identity of the certificate it came over, set by the gateway; a name in
a message's body is never trusted. Since 1.61.0 (M27.2) the same holds for a worker's key on the
LAN: its authorized_keys line names the worker, and the coordinator checks every request against
that name before any handler runs (`coordinator/principal.py`), the lists below included. Each
role has a default-deny list:

| Role | May | May not |
| --- | --- | --- |
| Remote device | `submit`, the upload plan, upload and delta, `status`, `watch`, `logs` and `job_ok` of its projects' jobs, `cancel` of the jobs it sent (since M16.13), `take`, `group`, downloading the files kept by jobs it sent (not those of the owner's other devices, so a device stolen reads only its own; since 1.77.4), and reading `queue`, `history`, `projects`, `machines`, `stats`, `usage`, `storage` (filtered to its projects); `storage ask` | anything that changes a node or the line for others: `machine`, `drain`, `node_settings`, `queue_rules`, `project_order`, `project_pause`, `job_control`, `hold`, `upgrade`, `storage_keep`, answering asks, `reach`, the runner messages, setup and upgrades, a shell |
| Node in another place (`far-worker`, M27.11, since 1.163.0) | the worker messages about jobs (`claim`, `heartbeat`, `job_update`, `log_chunk`, `steps`, `result`, `taken`, `order_done`, `retire` with `current`), as itself, given only jobs of its projects; downloads and kept files only of jobs it claimed | anything else: the runner messages, `queue`, `passed`, `upgrade`, a home node's name |
| LAN device key (M27.12) | the table in A key of mulebox's own: jobs, reads, the line's and the projects' controls, holds, asking for space | the owner's requests, a worker's, a shell, any port but the dashboard's |
| LAN (the user's own SSH login) | everything | nothing: the owner |

Hostile input from a device that did authenticate is still hostile. For everyone, LAN included
(M27.2, built 1.61.0): every archive or file list from elsewhere is counted as it unpacks, entry by
entry before it is read, and refused past 8 GiB or 500,000 entries (a list past 64 MiB), so a small
upload cannot unpack to fill a disk (`common/unpack_limits.py`: the node's manifest and delta
rebuild, the worker's extraction, `mulebox fetch`); a delta is rebuilt before the store's write
lock is taken. Per device (numbers below, with the gateway, M27.6): uploads at once, jobs queued,
watch streams, staging disk. Only a device can be counted that way: on the LAN there is one
caller, the owner, with a shell.

### Remote jobs

A job sent from away runs isolated in a container (Isolation per job, above), whatever
`.mulebox.yml` and the node's floor say, and it does not reach the home network: the node's LAN,
the router, other machines and the node's own services. Today an isolated job reaches the LAN as
far as the firewall leaves it, so this is new: a mulebox egress proxy (Decided, 1). A remote job
that cannot run in a container (an Apple job on a Mac node, which has no `container` level) is
refused at submit.

**Built (M27.8, 1.78.0).** The coordinator (`coordinator/away_jobs.py`, from principal.py) gives
every submit of a `device` the needs `isolated` and `walled` and takes out `unisolated`, so a
project's `isolation: none` does not hold from away; a worker that can isolate offers `walled`
from 1.78.0, so an older one never claims such a job, and with none that can the refusal says to
upgrade a node. Refused at submit, before any upload: a job that runs on macOS
(`remote.apple_refused`) and a compose job (`remote.compose_refused`), as its services and image
builds use the node's engine, whose networks reach the home network; walling them is a later
step. The job's network also has no address of the node on its bridge
(`com.docker.network.bridge.inhibit_ipv4`): an internal network still has one, and through it
a job reached the node's ssh in a drill. `--from-stage` is dropped from away, as what a rerun takes over is a kept compose job
made at home. On the worker (`worker/walled.py`), the job's own network is made `--internal`, so its
container has no route out, and a second network of the job's, with a route out, holds only the
egress proxy (`worker/egress_proxy.py`, the standard library run by mulebox's image, in a
container confined like the job's, 256 MB). The proxy joins the job's network as
`mulebox-egress`, and the job gets `HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY`, their lower-case
forms and `NO_PROXY=localhost,...`; values a project or `job_env` set for those names are not
passed. It takes `CONNECT` and plain `http://` requests, resolves the name itself, IPv4 only, and
connects to the address it checked only when every address of the name is public
(`ipaddress.is_global`, multicast out) and none is the node's own (`hostname -I`), so a name
that answers otherwise a second time gains nothing. Any port of a public address is allowed: the
wall is about the home network, not about what the internet offers. Its decisions are its
container's log; the job's log ends with the destinations it refused. Proxy and networks carry
the job's labels, so the job's teardown removes them. Not covered: the home's own public
address, which reaches only what the router already opens to the internet. Seen on the node
(2026-12-08): PyPI and `git ls-remote` over HTTPS through the proxy; the router, the node's own
address and a name that does not resolve refused, each named at the end of the log; a direct
connection, to the internet or the LAN, with no route; no DNS answer for an outside name inside
the job's network (Docker's resolver there answers container names only); the job's exit code
kept.

**Compose from away, decided by the user (2026-12-08)**, after Sol's and Fable's reviews: the wall
is technical and the owner's word sits on top of it, never in its place. A setting alone, or a
code per job, would let a project's Dockerfile reach the LAN, and a code per job is approved
without reading. In stages: an isolated compose job reads nothing of the node outside it
(1.78.1); then the services on internal networks of the job's with no node address, the proxy
joined to each and named for them, `NO_PROXY` listing every service, registry hosts checked as
public before a pull, and a per-device, per-project permission "compose from away", off by
default, given with one 2FA code (as the project list, M27.14) and taken back with none; projects
without `build:` run from away then; last, builds in a rootless BuildKit builder of the job's on
its internal network, its RUN lines' only way out the proxy, never a privileged builder. The
DOCKER-USER firewall stays out: it needs root and cannot tell an away build from a home one.

**Compose from away, stage 2 as built (1.94.0).** The permission lives in the gateway's devices
table (`compose`, per device, beside its projects; projects.rs, `set_compose`), given with one code
and taken back with none, and reaches the coordinator in the entry's header
(`compose_projects`); away_jobs.py lets a compose job through only for a project on it, adding
the need `walled-compose`, which workers offer from 1.94.0, so an older one never claims it. On the
worker, compose_walled.py rewrites the resolved model: every network `internal` with
`inhibit_ipv4`, the default one declared so a service with none is walled too, every service given
the proxy's variables with `NO_PROXY` naming every service (a project's own values for those names
replaced), and refused: `build:` (`remote.compose_build`), `network_mode` other than `none` or
`service:` with a service of the same job, which is walled itself (`bridge` is the node's own), `pid` or `ipc` of the host or another container, an external network
or another driver, `extra_hosts` to `host-gateway`. Before anything is pulled, every image's
registry must resolve to public addresses only (`remote.registry_private`), as the node's engine
pulls on the node's network. The job's script makes the proxy first, then `up --no-start` creates
the networks, the proxy joins each as `mulebox-egress`, and the services start; the job's own
container (isolated.py) reaches them by name, directly.

**Compose from away, stage 3: builds (M27.8, design 2026-12-21, reviewed by Astra).** A service
with `build:`, sent from away, is built in a builder of the job's own, on the job's walled network,
never in the node's engine, whose builds run on the node's network. Tried on the node first
(Ubuntu 24.04, kernel 7.0, Docker 29 with the containerd image store), with the builder's options
below: its RUN lines fetched Alpine packages and PyPI through the egress proxy; the router and the
node's dashboard were refused by it (403); with the proxy left out there was no route, no DNS
answer from 8.8.8.8 and no IPv6 way out; the image came back with `docker load` and ran.

- **The builder.** BuildKit's rootless image (`moby/buildkit:<version>-rootless`, pinned by
  digest in the code, pulled by the node's engine down the node's mirrors as any image), one
  container per job, `<job>-builder`, with the job's labels (its teardown removes it, `-v` with
  it), in its slot's slice with the job's memory, CPU and process limits, on the job's walled
  network only, its state in an anonymous volume removed with it. It runs as the image's own user
  (1000), adds no capability, mounts nothing of the node but its config file, and has no Docker
  credentials. BuildKit listens on a Unix socket in the builder's own mount namespace only.
- **Its sandboxes.** Each RUN line runs in a sandbox of its own inside the builder: its own user,
  mount and pid namespaces, so it sees neither BuildKit's daemon nor its socket. Not its own
  network: rootless BuildKit runs every RUN line in the builder's network namespace (seen: a RUN
  line has the builder's address), which is the job's walled network, so that is the wall. The
  sandbox needs what a container does not get by default:
  - **seccomp**: mulebox's own profile (`worker/builder_seccomp.json`) in place of Docker's,
    whose rules refuse the namespace calls: everything allowed but the calls a build never needs
    and that are most of the kernel's known holes (module and kexec loading, bpf, io_uring,
    perf_event_open, userfaultfd, ptrace, process_vm_*, open_by_handle_at, the new mount API,
    clock and swap changes, and others); the keyring calls answer "not supported", as runc
    expects. Seen on the node: the sandbox starts, and with `seccomp=unconfined` left out.
  - **`systempaths=unconfined`**: the sandbox mounts a `/proc` of its own, which the kernel
    refuses over Docker's masked paths. Within the builder, `/proc/sys` and the like stay
    read-only, and the builder runs as a user with no capability on the node.
  - **The AppArmor rule**, `/etc/apparmor.d/mulebox-builder`, on a kernel that restricts
    unprivileged user namespaces (`kernel.apparmor_restrict_unprivileged_userns` = 1, Ubuntu
    23.10 and later): a profile by name, attached to nothing but a container started with
    `--security-opt apparmor=mulebox-builder`, that allows user namespaces and confines nothing
    else, the shape Ubuntu ships for buildah, podman and rootlesskit (`flags=(unconfined) {
    userns, }`). Elsewhere the builder keeps Docker's default AppArmor profile.
  - `no-new-privileges` cannot be set: the image maps its users with `newuidmap`, a setuid
    program. BuildKit's mode with no sandbox per RUN line (`--oci-worker-no-process-sandbox`)
    needs none of the above but lets a RUN line see and stop the daemon; left out.
  Said plainly: no root and no capability on the node, but more of the kernel reachable from the
  builder than from a job's own container. A virtual machine per build would be a stronger wall;
  left out for its cost, as the owner's word ("compose from away", per project) already sits on
  top of this one.
- **Installing the rule** needs root once: the script of `mulebox remote setup` on a new node, and
  for a node set up before, `mulebox setup <host>` prints the one line, the profile's text in it,
  so no file on the node that a job could change is installed.
- **Who offers it.** A worker offers `walled-build` only after a probe passed: when it starts, and
  again when Docker, the kernel or the builder's digest changed, it starts the builder with the
  exact options, on no network, and builds from a local context a RUN line that must print
  (about 1.5 s). The rule's file alone proves neither that it is loaded nor that it works. A
  compose job from away whose model builds needs `walled-build` on the worker that claimed it, or
  is refused (`remote.compose_build`), naming the line that installs the rule; `mulebox doctor`
  says whether builds from away work and why not. The permission stays the one of stage 2,
  "compose from away", per device and project: a RUN line runs the project's code as a service
  does, behind the same wall.
- **A build.** The contexts are made into tars by the worker, in Python, before anything starts:
  inside the checkout (compose_policy.py's check), links kept as links and never followed (one
  pointing out of the context stays a dangling link in the builder), a Dockerfile outside the
  context, a device, socket or pipe, or a hard link refused. Before the services start and after
  the proxy, the builder starts and is asked until it answers; each context goes in as its tar,
  with its Dockerfile, target, build args and labels. `HTTP_PROXY`, `HTTPS_PROXY` and their
  lower-case forms point at the proxy by its address on the job's network, as BuildKit gives a RUN
  line public DNS servers in place of Docker's, so the proxy's name does not resolve there (nor
  does any outside name directly: the walled network has no route to a resolver). Base images
  (and a `# syntax=` frontend, and a remote `ADD`) are fetched by the builder through the proxy, so
  only from public addresses; of the node's Docker mirrors, only those with public addresses go
  into the builder's config, in their order. What a build prints goes to the job's log, redacted
  as every line. Refused in such a build, besides what compose_policy.py refuses for every build:
  a remote context, `additional_contexts`, `secrets`, `cache_from`, `extra_hosts`, a `network`
  other than the default, `isolation`, and `platforms` other than the node's own.
- **The image back.** The builder writes the image as a Docker archive to its standard output,
  into a file in the job's own folder (written by the worker, not by the job), at most
  `unpack_limits`' size. Before `docker load` (worker/build_archive.py) the archive must hold only
  regular files and folders, each name once, no absolute or `..` path; `manifest.json` exactly
  one entry, its `RepoTags` exactly mulebox's tag; `index.json`, if present, exactly one
  manifest, of a known media type, with no name annotation but that tag; no nested index; every
  blob it names present, with its digest and size. Anything else is refused, as a RUN line that
  escaped its sandbox into the builder could otherwise hand the node an archive that tags
  `postgres:17` or mulebox's own image, which jobs from home would run. Layer contents are
  unpacked by the node's engine as for any image pulled from a public registry, which stage 2
  already does for a project's own images. The tag is the job's own (compose_file.py), so no job
  from home uses it, and the job's teardown removes it. Then the service gets that image with
  `pull_policy: never`, the builder is removed and the services start as in stage 2.
- **Stage 2, hardened with it** (from the same review): a walled network keeps nothing of the
  project's own `enable_ipv6`, `ipam` or `driver_opts`, as an IPv6 network would put an address of
  the node on its bridge, the door `inhibit_ipv4` closes for IPv4.
- **Not in it.** No layer cache between jobs: each build from away starts cold. A cache of the
  project's own, kept between its jobs from away and never shared with builds from home, is a
  later step (parking lot), once the cold build's cost is seen. The node's engine still pulls a
  service's own images on the node's network after a check that their registry is public, so a
  registry whose name answers otherwise a second time could make the node's engine ask a LAN
  address for an image; pulling those through the builder too is a later step (parking lot).

Seen 2026-12-21 (1.162.0) through the real relay: a Laravel-style project passed from away in
3m 11s, apt and composer through the proxy, the router and the node refused from a RUN line, and
nothing of the builder left after. Done when, for stage 3, as it was: a Laravel-style project (its own Dockerfile with apt and composer, a
database) passes from away through the real relay, its RUN lines reaching packages through the
proxy and refused the router and the node, a malformed archive refused in the tests, and nothing
of the builder left after.

### Away mode, two locks

Off by default. `mulebox away on --for 12h` (at most 7 days) turns on two locks with one switch:

1. **The relay**, on the VPS: started over SSH to the VPS with the owner's own login and a sudo
   rule `relay install` writes (built in 1.79.0, the user's ask of 2026-12-07: no password, no
   command to remember). The rule allows `systemctl start|stop mulebox-relay.service` as root and
   `mulebox-relay --state <its state> until` as the relay's user, the end time on stdin, and
   nothing else: every program in it belongs to root. A rule for `mulebox relay on` itself, as
   first planned, would name a program in the owner's home that the owner's user can change, so
   root for anyone with that user. The relay checks the end time every 5 s and stops cleanly at
   it (systemd leaves it stopped; One switch at a time says how two machines share it); started by hand (`relay on`) it has none, or the one of `--for`. With the relay
   stopped nothing listens behind the web server, so there is nothing to attack.
2. **The coordinator's gateway**: while it is off, the gateway does not dial out at all. This lock
   is the one that counts, as the VPS is the part trusted least.

Both end by themselves at the time given; `mulebox away off` ends them at once, and `mulebox
away status` says what is on and until when, as `--json` too. `away on` turns the gateway's lock on
first, with the code, so a wrong code changes nothing on the VPS, then the relay with the
gateway's end time; a relay that does not start turns the gateway off again. Each switch goes into
the settings history (`how` away) besides the gateway's audit log. Switching on from outside needs the owner
to have allowed it at home, and then a 2FA code; until then away mode can only be switched on at
home (as installed).

### Agents and people

mulebox is for agents first, so every part of this has a command, `--json`, an error code with a
fix, the contract and the skill. What an agent may do alone and what needs a person follows one
rule: lowering exposure is free, raising it needs the person.

| Alone | Needs the person (a 2FA code, or the dashboard at home) |
| --- | --- |
| use remote access while it is on; every status as `--json`; `away off`; `relay off`; revoke a device; end sessions | `away on` from outside; pair a device; more projects for a device; raise a limit or a trust length; allow away mode from outside; change 2FA |

Not built yet (M27.9 built `away on|off|status`, with the code typed by the person or given by
them for that one action): an agent that needs the person asks as for more space (Agents asking
for more space, above): `mulebox away ask --for 8h --why "..."` records the request, and the reply's fix says to ask the
user for a code (`mulebox away on --code <code>`) or to confirm on the dashboard at home. The
settings history records who asked and who confirmed.

Honest about the LAN: an agent at home has SSH to the node, so there the person's step keeps an
honest agent waiting for its user, as "Ask me first" does, and stops no rogue one. From outside it
is a real boundary: a remote device has no shell, only the list above, and the code is on the
user's phone.

### The relay

- `mulebox relay serve`, a service under a system user of its own, listening on localhost behind
  the VPS's web server, nginx or Caddy, whichever already serves its ports 80 and 443; mulebox
  installs no web server. The procedure is docs/relay.md.
- **A subdomain of its own**, answering 404 to everything but a valid connection: a browser, a
  wrong path, a missing or wrong admission token, and the relay stopped (where the web server
  would answer 502 and many sites show an error page, the site maps it to 404). A 403 would say
  something is there.
- **Stores** the homes' token hashes on disk (one file, mode 0600); devices' token hashes, which
  the home's gateway lists, and the live connections in memory only. No payload, no log of one.
  A token admits to the relay only; it gives no right in mulebox.
- **One coordinator per home**: a device's token cannot take the coordinator's place.
- **Limits** per token: connections, bytes per second, handshakes per minute.
- **Never**: end the inner TLS, buffer to disk, admit an unpaired peer, run as root, run inside
  another site's process.
- **Behind a CDN or not**: proxied hides the VPS's address and may pass filters better, but the
  CDN sees all metadata and drops idle WebSockets after about 100 s and on its own restarts;
  DNS-only is faster and leaks less, but shows the address. The client can know both addresses
  and try one, then the other. Which works best is measured on the owner's networks.
- **No domain**: a name under sslip.io made from the VPS's IPv4 address. The name is a
  convenience for getting through networks; security rests on the inner mutual TLS.

### The relay as built (M27.5, 1.69.0)

**Protocol `mulebox-relay-1`**, the relay's own, versioned apart from mulebox
(crates/mulebox-relay, wire.rs). One address, `GET /mulebox/relay`, a WebSocket upgrade with the
subprotocol `mulebox-relay-1` and `Authorization: Bearer <token>`:

- A **home token** (`mbh1_` and 64 hex) alone opens the home's **control** connection, one per
  home (a new one replaces the old, closed 4001). On it the relay sends JSON: `hello` (its
  version, limits, and the address it saw the home from) and `incoming {id, device, from}`; the
  home sends `devices {tokens: [{id, hash}]}`, its paired devices' token hashes (a hash no longer
  listed has its live pairs closed, 4002), and `refuse {id}`.
- A **device token** (`mbd1_`) opens a device's connection: the relay finds its home by the
  hash, tells the home `incoming`, and waits up to `accept_wait_s` (10 s).
- The home answers with an **accept** connection (its token and `Mulebox-Accept: <id>`), and the
  relay **splices** the two: from then on it moves binary messages of at most 256 KB each way,
  unread, until either closes (close codes 1000 and 4000 to 4999 pass through; 4003 when the
  other end went, 4004 idle). Each pair is one connection: the client's control and bulk
  connections (M27.7) are two pairs, so a cancel never waits behind an upload, and nothing is
  multiplexed in the relay.
- **Answers**: 404 to everything invalid, 429 to a valid token past its limits, 503 to a device
  whose home did not accept in time or refused it. The web server turns the relay's 404 and its
  own 502 into its usual 404.

**Installing it** (`mulebox relay`, mulebox/relay/): read-only `plan` first, as an agent sets it
up or tells the user how. It inspects the VPS (system, nginx and Caddy, their config layout, what
listens on 80 and 443, another site serving the name, where the name points in DNS, the
certificate, an earlier install) and lists every change with the full text of every file, and
what stops it, each with a code and fix. `install` makes the same plan again and does exactly
that (`--expect <digest>` refuses a plan that changed; what only root can tell is needed is `maybe` and left out of the digest,
and what it would write or run is in `Plan.covers`, the same for root and the owner; only a plan that says it could not see Let's Encrypt's certificate matches an install with one
and an install without, `Plan.unseen_digest`), changing only what differs, so a second
run changes nothing; a failed step puts back every change in reverse order and checks (and, if it
had reloaded, reloads) the web server again. Every file it writes says so on its first line, and
install and uninstall touch a file of theirs only while that line is there. Both web servers'
sites come from one description (site.py), so they answer alike: for Caddy a file of its own
imported once from the Caddyfile, `caddy validate` before `caddy reload`, `handle_errors` for the
404s, the CDN's header trusted through `remote_ip` matchers on the CDN's ranges (no change to the
global options other sites share); for nginx one server block, `nginx -t` before a reload,
`proxy_intercept_errors`, `set_real_ip_from`. `check` looks from outside (DNS, the outer
certificate, the 404s, the CDN's own errors) and on the VPS (a request through the public name
that the relay must count, with the client's address the web server passed on, which the relay
reports in its status file).


- **nginx's default server.** With no `default_server` on a port, nginx answers every name no site claims with the first server block it loads, in file name order. The relay's file is `zz-mulebox-relay.conf`, so it loads after the owner's sites and never becomes that default (tests/relay/test_paths.py). Caddy has no such fallback: a site answers only its own name.

### The relay as a Docker image (M27.13, the user's ask, 2026-12-06)

`mulebox relay install --docker` runs the relay as an image in place of a system user and a
program (docs/relay.md, In Docker; mulebox/relay/docker.py). The image is the release's static
musl binary on no base image (no shell, no other program), user 65532, built by binaries.yml from
the binaries it attested and attested itself; the release names it by digest in a file install
checks like the binaries, so the VPS runs exactly that image. Decided while building it:

- **A thin systemd service around `docker run --rm`, not Docker's restart policy.** `on`, `off`,
  `status`, `check --here` and the sudo rule behind `mulebox away` stay the same commands, the
  relay stays off after the VPS restarts (Docker's `unless-stopped` would start it again), and
  systemd's `Restart=on-failure` restarts it after a failure but not after away mode's end, which
  exits 0.
- **The VPS's network, not a published port.** The relay refuses any address but the loopback
  (config.rs), and nginx passes the client's address in a header, so sharing the VPS's network
  keeps the same binary, settings and check, publishes nothing, and adds no Docker firewall rule
  (a port published on 127.0.0.1 was reachable from the LAN's neighbours before Docker 28). The
  container is read-only with no capabilities, so it can only listen and write its volume.
- **Homes and away mode through the image.** `home add|list|remove` and `until` run the image on
  the volume with no network, so they work with the relay off, before away mode starts it. For
  `until`, install names the image `mulebox-relay:installed`, so the owner's sudo rule allows one
  fixed `docker run` line; `mulebox away` tries the program's line first, then that one, so the
  dev machine need not know how the VPS runs the relay.

### The gateway as built (M27.6, 1.70.0)

`mulebox-gateway serve` (crates/mulebox-gateway, `serve/`), a systemd service as the
`mulebox-gateway` user (`mulebox-gateway systemd-unit` prints the unit: read-only system, no
home folders, write access to its store and the entry's folder only, no new privileges).

- **Away mode, its lock.** `away.json` in the store: on until a time, 12 h when not given, 60 s
  to 7 days; `away_on`, `away_off` and `away_status` requests, and on the node `mulebox
  remote-gateway away on|off|status` (gateway_admin.py). The service reads its store each second
  and dials the relay only while away mode is on, a relay is set and the store reads; off, it
  closes its control connection and every session (`remote.away_off`). The node's user, jobs
  included, may send any request through the sudo rule, so the gateway itself takes `away_on`,
  and a `limits` change that raises any limit, only with the owner's 2FA code in the request
  (exposure.rs; `remote.code_needed`, wrong codes counted with pairing's under `home`); `away_off`,
  status, lower limits, revoking and `relay_forget` need none. `mulebox away on|off|status`
  (M27.9, 1.79.0) wraps this with the relay's lock and the rules for agents.
- **The relay.** `relay.json` (0600): the relay's address and the home token, set by `mulebox-gateway
  relay set --url <url>`, the token read from the terminal with echo off or from stdin, checked as
  a home token, never printed, logged or answered. Outside TLS to the relay with the web's roots
  (webpki-roots); `ws://` only to a loopback address, for tests.
- **The control connection.** One WebSocket of `mulebox-relay-1`; the relay's hello is checked;
  the paired devices' token hashes are listed at once and again on every change (a revoked or
  expired device leaves the list, so the relay closes its live pairs too); a ping every 20 s, and
  60 s of silence ends it; reconnects from 1 to 60 s with jitter. On an `incoming` it takes a
  session slot for the device the relay names or sends `refuse`, and dials an accept connection.
- **A device's relay token.** Made by the gateway at pairing (`mbd1_` and 64 hex), sent once in
  the pairing's answer with the relay's address, kept by the dev machine in
  `~/.mulebox/remote/relay.json` (0600); the gateway keeps its SHA-256 only (`relay_hash` in
  devices.json). It only lets the device through the relay to this home: the relay cannot use it
  to read or forge anything, as every byte inside is the inner TLS, which it holds no key for. A
  device paired before 1.70.0 has none and pairs again.
- **A session.** The gateway is the TLS server (mulebox-tls: mutual, TLS 1.3, `X25519MLKEM768`
  only, ALPN `mulebox-remote/1`); the device's certificate must chain to the root, be a device
  certificate, and match a device in the table by its key's fingerprint, trusted, not revoked or
  expired, and named as the relay named it. Inside, `mulebox-remote/1` (crates/mulebox-remote,
  frames.rs): frames of a kind byte, a 4-byte length and at most 256 KiB; `open` (a stream of the
  node's and its words), `data`, `end`, `exit`, `err`, `ping`, `pong`, `bye`. One request at a
  time per session, as each `mulebox rpc...` over SSH is one. Each second the session checks its
  device again, and a revoked or expired device, or away mode off, gets a `bye` with its code and
  the connection closed, the coordinator's side of its request with it (seen within 1 s in the
  tests). Traffic keys renewed every hour; a session ends after 24 h (`remote.session_ended`).
  The device is marked used every 10 minutes, which keeps its trust.
- **What passes.** The gateway checks first (`allow.rs`): the streams `rpc`, `rpc-upload`,
  `rpc-upload-plan`, `rpc-upload-delta` and `rpc-download-files`, their words plain; for `rpc`,
  the first line must be a message of the device list. The coordinator checks again, as the
  `device` principal (principal.py, the one list both read, tied by a test): only its projects
  (`remote.project_not_allowed`), its client name from its certificate, files sent only for a
  job it sent, and replies filtered to its projects (remote_views.py). `stats`, `usage` and
  `storage`, in the table above, stay LAN-only until they are filtered by project.
- **The coordinator's remote entry** (coordinator/remote_entry.py): a Unix socket in
  `/var/lib/mulebox-remote` (the node user's, group `mulebox-gateway`, 2750), held by the
  coordinator's service; the peer's user is checked on Linux (the gateway's, or the node user's
  own). One connection per request: a header with the stream, its words, the device's name,
  fingerprint and projects from the gateway's table, and its queued-jobs limit; then the same
  frames. It runs the handlers `mulebox rpc` runs, unchanged, with the socket as their stdin and
  stdout. The gateway needs no shell and no SSH key on the node.
- **Counted per device** (`limits.json`, `mulebox remote-gateway limits`): sessions 12, uploads
  at once 2, 2 GiB per upload as sent (the unpacked size has its node-wide cap, M27.2), watch
  streams 8, queued jobs 20, each with a ceiling. Over one, `remote.limit`; given back when the
  stream ends. Staging disk per device is not counted yet.
- **Audit.** `requests.jsonl` in the store (16 MiB at most, then its newest 8): a session's start, end and refusal, and each
  request: device, message or stream, project, snapshot digest, outcome and error code; never a
  request's content or a token. `status.json`, written every 5 s, is what `away status` shows.
- **The gateway's certificate** is renewed for the same key when 30 days or fewer remain, so its
  pin on the devices holds.
- **Trying it**: `mulebox-link call [--dir <dir>] <stream> [<word>...]` on the dev machine sends
  one request through the relay, stdin to stdout, and exits as the node's command would. The
  client's own route (M27.7) replaces it for everyday use.

### Speed

- **The route**: SSH when the node answers on the LAN, the relay otherwise, decided per command
  in milliseconds; a failed relay never falls back to anything weaker.
- **The route as built** (M27.7, part 1, client/route.py): per process, `MULEBOX_ROUTE` (ssh, relay
  or auto); not paired with that coordinator, ssh; its ssh port answering within 2 s (over the
  1 s after which a lost connection packet is sent again; 0.6 s in 1.72.0 sent a command to a
  relay that was off), or a jump host or proxy command in the ssh config, ssh; else the relay,
  said once on stderr. A relay chosen that way that fails before anything was sent (away mode
  off, out of reach) gives way to ssh if the node answers within 3 s then. Through the
  relay a request runs as `mulebox-link call <stream> <word>...` in place of the ssh command, with
  the same stdin, stdout and exit codes, so every caller is unchanged; only the streams open from
  away (`rpc`, the uploads, `rpc-download-files`) go, anything else is refused before it is sent.
  The link's own failure, its last stderr line `mulebox-link: ... [<code>]`, becomes that code
  (common/relay_call.py), an unreachable one an SSHUnavailable as over ssh.
- **One held session**: mulebox-link keeps the connections to the relay open, so a warm command
  costs one round trip through the VPS (typically 20 to 80 ms more than at home) and no
  handshakes. It stops after 30 minutes unused.
  As built (1.73.0): `mulebox-link call` reaches `mulebox-link hold` on `hold.sock` in
  `~/.mulebox/remote` (the socket 0600), starting it when none answers, in a process group of its
  own; with no socket to use (`MULEBOX_LINK_HOLD=0`, a path past a socket's limit) the call
  connects itself, as before. hold keeps one session warm and at most two idle, each pinged every
  20 s and dropped on anything but a pong, or with a ping unanswered for 10 s; a call takes one
  and the next starts connecting at once. Frames pass through unread but for their kind: an
  `Exit` gives the session back, a `Bye` or a caller gone mid-call drops it. Every write has a
  60 s deadline, so a stalled relay cannot keep a call from hearing a refusal. Both ends read
  beside writing (mulebox-remote, stream.rs), and the gateway takes a session as alive only by
  what its device sends: a write that ends says only that a buffer, or a relay that reads on,
  took it, so counting it kept a gone device's session for as long as the request's output
  lasted. Over a slow link a long download keeps its session by the device's pings every 20 s,
  read also while a frame is on its way (counting writes had stood in for that since 1.77.4,
  when a busy session at 20 KB/s was taken for a silent one). Every link since the first pings
  so, and no message changed. The link hears what the gateway sends the same way, but its upload
  still counts input taken as a sign of life: the gateway then sends only pongs, each behind the
  input in the buffers on the way, on a slow link minutes of it.
  The gateway handles one frame a turn and looks at the store's changes and the clock before
  anything else, so a device that never stops sending cannot put off its revoke. A revoke, away
  mode off or the session's day being over is seen during a write too, and while a request waits
  on the node or a code: it stops at once, before the goodbye, which has a few seconds. The store
  is read again right before a request goes on to the node. A stream with a write cut short is never written
  again; what the gateway said before that, such as why it refused, is still read and told
  first. While the
  reader of a link's output is slow (a paused pager), `call` and `hold` go on pinging and read no
  more than about a frame ahead. A reader that never comes back: once the buffers on the way are
  full the gateway ends the session, as nothing is taken for 60 s; with less output than that it
  stays, pinged like a quiet live view, until the reader or the caller ends or its day is over.
  A new pairing drops
  the idle ones, and a session made with the old one (in a call then, or connecting) is never
  kept. One runs per folder (it holds `hold.lock`); it stops only with no call in progress, and
  within 5 s of its socket's folder going. The gateway reads its store again at every request's `Open`, not the
  snapshot of up to a second before, so a request on a held session just after a revoke or away
  mode off is refused.
- **Two connections**, control and bulk, each with its own inner TLS: a cancel, a status or a
  heartbeat never waits behind an upload, as one TCP connection would make it.
- **Transfers** in 256 KB frames and 4 MB chunks; an upload or download that drops resumes from
  the last chunk the other side confirmed, and the snapshot's checksum is checked at the end as
  today. Deltas stay as they are, so a repeat run sends only what changed.
  As built for a whole snapshot (1.75.0, coordinator/resume.py and client/upload_resume.py):
  through the relay, `rpc-upload-resume <job> <sha256> <size> <offset>` in place of `rpc-upload`.
  The node appends to `.<job>.resume-<sha256>.part` in the uploads folder (synced every 4 MB,
  kept when the stream breaks, removed when the job ends or is cancelled) and replies
  `resume_at` when the offset is not where it stands or the stream ended short; at the full size
  with the right sha256 the file is taken in as `rpc-upload` would. One stream of a job at a
  time and one partial file per job (a new snapshot drops the one before), so a device cannot
  fill the disk; every taker of a job's upload holds a lock in `locks/` (upload_lock.py), so two
  snapshots at once cannot leave the job naming one and holding the other. The gateway holds the
  whole size named to the device's upload limit, as it arrives in several streams. A repeat for a
  job already taken with that snapshot is answered with its status, as its reply may have been
  lost.
  The client sends from 0, and after a drop asks with nothing sent (at the file's end), waiting
  2, 4, 8 ... up to 20 s, six drops at most. A gateway without the stream refuses it before
  anything is sent, and the snapshot goes whole the old way.
  Deltas and downloads as built (1.77.0): a delta through the relay goes as
  `rpc-upload-delta-resume <job> <sha256> <digest> <size> <offset>`, the same partial file and
  lock, rebuilt into the snapshot (delta.py) once all of it is there. A retry to a job past
  uploading is answered with its status once the job took a snapshot (only its own client
  uploads to it), and a job cancelled before any with a conflict; a complete upload that is not taken in is removed, so a retry at its end makes the node do no
  work again for nothing sent. `mulebox fetch`
  through the relay asks `rpc-download-resume <job> <offset>`: one line `{"size", "sha256"}` of
  the pack, then its bytes from `offset`; the client appends, asks again from where its file
  ends after a drop (the same waits, six drops at most), and keeps the file only if its size and
  sha256 are the ones named (client/download_resume.py); a stream with no byte for two minutes
  is ended and counted as a drop. The node keeps the pack's sha256 beside it, so a request
  repeated does not read the whole pack again. The gateway holds a resumed delta's
  whole size to the upload limit as it does a snapshot's (allow.rs, `RESUMES`); a gateway
  without these streams refuses them before anything is sent, and the old ones are used.
- **Transfer progress** (M27.21, part 1, 1.151.0; client/transfer_progress.py): a snapshot, a
  delta and a fetch through the relay say how far they got, as a slow home line can make a 3 MB
  fetch take minutes with nothing on screen. Nothing for the first 2 s; then at a terminal one
  line rewritten in place (bytes of the whole, the share, the speed of the last 20 s, time
  left), elsewhere the same words every 10 s, and a last line with the time it took. With
  `--json`, the lines are `{"event": "transfer", "kind", "state" (moving, resumed, done),
  "bytes", "total", "bytes_s", "left_s", "resumes"}` on stderr, and the end object has
  `transfers`, each with its bytes, seconds and resumes. A resume starts the speed again; the
  words for a drop and where it goes on stay the caller's. An upload counts what the link took
  from a pipe, ahead of the node by the system's socket buffers (up to about 4 MB on macOS, seen
  2026-12-20 on a line of about 5 KB/s up): once all of it is with the link it says "handed to
  the link; the node is still taking it in" rather than a finished 100%. The node's resume
  point decides where a resume starts.
  Part 2, the node's count (1.152.0; coordinator/transfers.py, client/node_count.py): each
  stream through the relay keeps a row in `transfers` (a table of its own, no new schema
  version): job, kind, device, the bytes the node holds (an upload's partial file, so nothing
  still in a buffer on the way) or has written, the whole, when it started and was last
  counted, and its resumes; written at most once a second and at the stream's end. `status` and
  the queue give `transfer` for a job whose transfer moved in the last 30 s or ended in the last
  10 s, and `mulebox status` and `queue` say it in a line. While an upload streams, the client
  asks `status` every 5 s on a call of its own and shows the node's count from then on; a node
  without it answers no `transfer`, and after three such answers the client stops asking and
  keeps the link's count. The job's card and Active now (M27.10) read the same field.
  Part 3, the dashboard (1.153.0; the owner's pick of design-system/m27/transfer-progress.html):
  the rows moved to `relay_transfers` with a `state` (moving; dropped, a stream that ended
  short, which the device takes up from there; done) and `bytes_s`, the node's own speed over
  its last 20 s; a moving or dropped row stays in `transfer` for 10 minutes with `quiet_s`, how
  long no byte came, so a stalled upload stays in sight, a done one for 10 s. `relay_jobs` keeps
  which device sent a job through the relay, given as `via_relay` in `status`, the queue,
  History and the dashboard, so the mark outlives the upload and is never read from `walled`.
  A waiting row says it in a line under its name (A): "Sending", a meter, the bytes of the
  whole, the speed and the time left, a resume; after 30 s with no byte, or dropped, the meter
  turns amber and the line leads with it; "Sent" once all is there. The job's page draws the
  route (C): the device (away), the relay (moves bytes only) and the node (at home), the leg
  between the device and the relay quiet when no byte comes (the node's own link carries the
  call, so the quiet is on the device's side), the meter and one sentence; a finished job's
  fetch draws it reversed. The job's source says "alice-laptop, via relay" with a route icon
  (the icon alone on a running card).
  A fetch is counted where it arrives (1.153.2, seen in the real drill: the node wrote a 1.5 MB
  fetch into the gateway's and the relay's buffers in seconds and said done, while the device had
  4%): while it fetches, the client sends its own count as `seen` (`{kind: download, bytes,
  bytes_s}`) in a `status` request every 5 s and once at the end, an optional field an older node
  ignores; the node keeps it in `relay_seen` (its own device's fetch only, never past the whole)
  and gives it in place of its own count, the fetch moving until the device has all of it.
- **Compression**: what is large is compressed already, before it is sent (snapshots, deltas and
  kept files are tar.gz), and WebSocket's own compression is off. Decided 2026-12-07 (1.77.0)
  not to compress the frames inside the inner TLS as planned: it would win little on what is
  left (requests, replies, log lines), and compressing job output (which a project's code
  writes) together with the rest of a session lets the size of what is sent tell something of
  the rest, the weakness known as CRIME and BREACH.
- **Heartbeats** every 20 s, inside the inner TLS, so the gateway also knows a device is there.

- **The Remote access page** (M27.10, 1.154; page B and header mark 1 of
  design-system/remote-access-mockup.html, the owner's picks): the dashboard reads the gateway
  through the coordinator's own request line to it (coordinator/gateway_admin.py, the one sudo
  rule of the setup), as the dashboard's user may not read the gateway's store; the gateway's
  audit log names "the owner on the dashboard". From the page the owner may do only what lowers
  exposure: revoke a device and switch the gateway's lock of away mode off, neither asking a code.
  Since 1.155 the page also raises a limit, adds a project to a device or lets it run compose
  jobs from away: the code typed on the page goes to the gateway with the request, and the
  gateway alone decides that it is needed (exposure.rs), so a page that forgot to ask changes
  nothing. Turning away mode on stays with `mulebox away on` on a dev machine, as it switches the
  relay on the VPS too, which the node cannot reach. The page opens from the header's mark (the owner, 1.154.1);
  with away mode off the mark is a quiet icon alone, so the settings, audit log and settings
  history stay one click away (the owner, 2026-12-21, 1.161.2, in place of nothing). The node cannot look at the VPS, so the page says "VPS not
  checked" and names `mulebox relay check`. Every route sits behind the dashboard's session.

### Versions

One mulebox version for everything (AGENTS.md), but the machines are upgraded at different times:
a dev machine today, the node next week, the VPS rarely. So what they say to each other carries a
version of its own, apart from mulebox's:

- **The relay's own protocol** (admission and moving bytes) is kept small and versioned by
  itself, so the relay rarely needs an upgrade and does not care which mulebox talks through it.
- **The inner protocol** is named in the TLS handshake (ALPN `mulebox-remote/1`). A change an
  older end cannot read becomes `/2`; for a while both ends offer both, and they settle on the
  newest they share, chosen by the handshake, not by an earlier message an attacker could change.
- **Features are announced, not assumed**: each end says what it supports, as workers name
  `fresh-v1` or `compose-v1` today, so a newer dev machine works with an older node and says
  plainly when something needs an upgrade there.

### Installing the Rust programs (M28.2, part, 1.68.0)

Nobody copies a binary by hand. `mulebox setup <node>` (client/setup_rust.py) puts
`mulebox-gateway` in the node's `~/.mulebox/bin/` and `mulebox-link` in the dev machine's, each
for its machine's system and chip from `uname -s` and `uname -m`: static musl builds for Linux,
and macOS builds, on x86 and ARM, the four targets binaries.yml builds.

- **From the release.** On a tag, binaries.yml publishes every binary as an asset of the GitHub
  release for that tag, `<binary>-<version>-<target>.tar.gz`, with its `.sha256` file, beside the
  build provenance it has had since M28.1. setup downloads the exact version it is (VERSION), over
  https only, redirects included, at most 64 MB, compares the archive with its SHA-256 before it
  opens it, takes out the one plain file of the program's name, and writes it whole (a new file,
  then one rename). A file that fails a check is never written, so never run
  (common/rust_release.py). A program already there that prints this version is kept.
- **The SHA-256 beside the file** proves the download is the file the release holds, not who made
  it: that rests on https to GitHub and on the release workflow. The attestation proves the build;
  setup does not check it, as `gh` is not on every dev machine.
- **No release** (a checkout ahead of the last tag): cargo builds the program from the checkout
  mulebox runs from, `--locked`, for a target its Rust has (client/rust_build.py). A released
  mulebox, installed from PyPI, has no Rust sources and never builds. Else setup says what is
  missing and how to get it, and goes on: only remote access needs these programs.
- **Only the node user's copy.** The copy sudo runs, `/usr/local/bin/mulebox-gateway`, is
  root's, and setup has no root: the sudo step's `install` line copies it from `~/.mulebox/bin/`,
  first and after an upgrade. Replaced by the upgrader below (M27.17).

### Upgrading the gateway with no password (M27.17, the user's ask, 2026-12-07)

The whole tool is to be agent-driven, also on a release, without the owner typing a password
and without a job (code from a repository, running as the node's user) being able to put its
own program in place of the gateway. Asked of Sol and Fable; both agreed on this shape.

- **A root program that only verifies and installs.** `mulebox-gateway-upgrade`, owned by root in
  `/usr/local/sbin/`, with one sudoers rule letting the node's user run it with no argument and
  no password. It makes no network connection, unpacks nothing and never runs the program it
  installs. The node's user downloads and unpacks, as setup does now, into
  `~/.mulebox/upgrade/`: the release's manifest, its signature and the plain binaries. The
  upgrader opens those without following links, copies them into a root-owned folder, and checks
  the copies only, so nothing can change between the check and the install.
- **A signed manifest, not a signed binary.** One per release, `mulebox-<version>-manifest.json`:
  the version, the tag, the source commit, and for every program and target the SHA-256 of the
  plain binary. Its signature is Ed25519 over the exact bytes, with a domain prefix. The upgrader
  takes the version from the manifest, never from an argument or from running the binary, and
  takes only the entry for `mulebox-gateway` and its own target, so a genuine but wrong file (the
  relay's binary, another chip's build, an older gateway) is refused.
- **The key is the maintainer's, never CI's.** CI keeps building and attesting as it does
  (binaries.yml). At release, on the maintainer's machine, where the signed tag is made,
  `tools/sign_release.py` checks the tag's signature, checks each target's attestation pinned
  to this repository, binaries.yml, that tag and its commit, takes the plain binaries' digests
  from that signed statement (no Linux binary is downloaded since 1.84.0; the macOS ones,
  cross-built on Linux since 1.147.0, are downloaded and run there first), writes the manifest and
  signs it with a key that never enters GitHub, then uploads the two files. A stolen CI token or
  a swapped asset then fails on the node. A build poisoned inside CI still passes: only
  reproducible builds would close that.
- **Two public keys** are compiled into the upgrader: the one in use and a spare kept offline by
  the owner. A new key comes in a release signed with the old one, which carries an upgrader
  that knows it. A lost key costs one sudo line, as now.
- **Forward only, with a way back.** The manifest's version must be newer than the one installed
  (kept in a root-owned file, compared as numbers); the same version does nothing, so a job
  cannot make the gateway restart. Each version goes in `/usr/local/lib/mulebox-gateway/<version>/`
  behind the link `/usr/local/bin/mulebox-gateway`, which is switched in one rename; the one before
  is kept. If the service is not running steadily 30 s after the restart, the upgrader switches
  back by itself and says so (as M23.7 does for the other services). Any other downgrade needs
  the owner's password. One upgrade at a time (a lock).
- **The store stays readable by the version before.** A gateway release never changes its store
  so that the previous version cannot read it; a change of format takes two releases. So
  switching back never meets a store it cannot read.
- **It upgrades itself** the same way, from the same manifest, after the gateway, so the password
  never comes back with a new upgrader.
- **Installed once, with one sudo line.** setup verifies the manifest on the dev machine
  (`mulebox-link verify-release`, with the same keys) and prints a line that copies the upgrader
  into a root-owned file, checks it against the SHA-256 from that manifest, installs it, and has it
  write its sudoers rule (checked with `visudo -c`) and its settings (`/etc/mulebox/`: the node
  user's upgrade folder). From then on setup runs `sudo -n mulebox-gateway-upgrade` after it
  stages a release, and an agent never needs a person for a release.
- **As built (1.76.0):** crates/mulebox-release (the upgrader, the maintainer's
  `mulebox-release keygen|sign|verify`, the manifest and signature shared with `mulebox-link
  verify-release`), tools/sign_release.py, client/gateway_upgrade.py (setup's step). Exit codes
  0 upgraded or already, 1 failed (switched back), 2 usage, 4 refused; the last line
  `mulebox-gateway-upgrade: <outcome>: <words>`. Versions in `/usr/local/lib/mulebox-gateway/`
  with `state.json`; the gateway installed by hand before is kept there as `before`.
  From Sol's review: the oldest version it installs is its own (it is upgraded with the gateway),
  so no first run goes back; a `state.json` it cannot read refuses; both binaries are checked
  before anything changes; the state names a version only once its service held, so a run
  stopped half way is done again by the next, and the same version again finishes upgrading
  the upgrader; its output never stops it; switching back always restarts the service. The
  signing tool signs only a release with every program for every target.
  On the dev machine, setup runs the upgrader every time it is installed (the same version again
  only finishes a stopped run), and never offers the one-time line where the node runs a gateway
  newer than its own release, so the upgrader's own version is never below the gateway's.
- **What a job can still do** with the rule: install a newer genuine release than the one there,
  which setup would do anyway. Linux only for now, as the gateway's service is systemd's; the
  relay on a VPS gets the same later.

### Revocation and a stolen device

From fastest: `mulebox relay off` (all remote access ends), `mulebox remote revoke <device>`
from another device or at home (refused at once, its live sessions and streams closed, its
queued jobs listed with a one-step cancel), or wait for its trust to run out. A revoked device's
jobs that already ran stay in history with its name.

### Audit log

Every remote request: when, which device, which message, which project, the snapshot's digest,
allowed or refused and why, and the outcome; never the content. Two files in the gateway's store:
`audit.jsonl` (pairings, revocations, codes and lock-outs, away mode, limits, projects) and
`requests.jsonl` (every session and request from away). The gateway's `audit` request (1.155)
reads the end of both (4 MiB each), merged newest first, each line tagged with its log, 100 to
500 at a time with `before` for earlier ones; the dashboard's Remote access page shows them in its
Audit log tab (M27.10). Every
message, stream and event the gateway can write has plain words there
(web/src/lib/remoteAudit.ts); a test reads the gateway's sources and fails when one has none.

### Numbers (node settings, the owner can change them)

| Setting | Default |
| --- | --- |
| Away mode, when not given / at most | 12 h / 7 days |
| Device trust: unused / in all | 30 days / 90 days |
| Wrong 2FA codes | 5, then 15 minutes |
| Inner session keys renewed | every hour; full handshake at least daily |
| Heartbeat | 20 s |
| Frames / resumable chunks | 256 KB / 4 MB |
| Per device | 2 uploads at once, 20 queued jobs, 2 GB per upload, 8 live views, 12 sessions |
| mulebox-link stops after | 30 minutes unused |

### Errors

New codes, each with its fix (Errors with a code and a fix, above): `remote.away_off` (the fix
says how to ask the user), `remote.not_paired`, `remote.revoked`, `remote.trust_expired` (pair
again at home), `remote.code_needed`, `remote.code_wrong`, `remote.not_allowed` (names the
message and that it is LAN-only), `remote.project_not_allowed`, `relay.unreachable`,
`relay.refused`.

### Upgrading the node from away (M27.20, design note 2026-12-21)

Today an upgrade is the owner's, over ssh at home: the dev machine builds the bundle and sends it.
From away, a paired device asks the node to upgrade to a released version, with one 2FA code, and
the node does the rest itself. The relay carries the request and the answers, never a file; the
device never sends code to run. Reviewed by Astra (2026-12-21); its twelve points are folded in.
Decided by the owner the same day: GitHub only, the dependency lock at home too, and a big jump
goes ahead with the store kept so the trial can always go back.

- **The request.** `mulebox remote upgrade <version> --code -` (`--detach` to not follow,
  `--follow <id>` to come back to one, `--node` below). A device message `upgrade` with action
  `release` and exactly two fields, the version (canonical `MAJOR.MINOR.PATCH`) and the node; any
  other field refuses. The gateway checks the code itself (as for adding a project), binds what it
  confirmed to the device, the node and the version, writes that in its audit log, and only then
  passes the request on without the code. The remote entry (principal.py) allows a device
  `upgrade` with action `release` and no other action; a LAN device key (M27.12) is refused it by
  name, though its list starts from the device's. Before the code is taken, every hop must say it
  can: the gateway, the coordinator and the target node announce `upgrade-release-v1` (Versions,
  above), else the request is refused with what to upgrade once at home, and no code is spent.
  Built 1.160.0 (crates/mulebox-gateway/src/serve/upgrade.rs): the gateway takes `upgrade` with
  `release` (exactly `version`, `node` and `code`) or `follow` (`job_id` alone), and for a release
  first asks the coordinator `release_check`, which makes nothing and answers `upgrade_ok` only
  when the node announces `upgrade-release-v1` and the version is newer; only then is the code
  checked (exposure.rs, counted with every other code), `upgrade_asked` written in the audit log
  with the device, node and version, and the request passed on as `release` with `worker` and
  `version` alone. An older gateway has `upgrade` off its allow list and refuses it
  (`remote.not_allowed`) before any code is read, which is its way of saying it cannot. The
  coordinator stamps the row with the device's name and key, whatever the body says, and allows a
  device `release_check`, `release` and `follow` only.
- **Delivered as a row.** The coordinator makes a durable upgrade row with `source: release`, the
  version and the device's fingerprint, one waiting per node (a second asks answers with the
  first's id). The target node's worker sees the row in its claim loop and starts the waiter for
  it, detached as `upgrade-queue` does; a worker or coordinator restart finds the row again. The
  waiter keeps the row's lease while it fetches, and the row holds no slot until its turn.
  Built 1.159.0: `upgrade` action `release` (coordinator/upgrade_release.py; argv `["upgrade",
  <version>, "release"]`), handed out as `release_upgrades` with claims and heartbeats, the
  waiter `mulebox upgrade-fetch` (worker/upgrade_fetch.py, release_order.py) fetching and
  checking in release_fetch.py, marked as the row's `prepare` step, kept with `renew`, then
  upgrade_wait.proceed as any queued upgrade; a fetch or check that fails ends the row failed
  before its turn, with its error code in the log. A device's row carries its key's fingerprint
  since 1.160.0.
- **What the node fetches, from where.** Only the release of that exact tag on GitHub, over https;
  redirects followed only to GitHub's own asset hosts; each file capped in size (the manifest 64
  KB, an archive 64 MB, the wheel 32 MB) and the whole fetch in time (10 minutes); staging removed
  on any failure. The manifest and its signature, the wheel, and the gateway, its upgrader and
  `mulebox-link` for the node's target. Nothing from PyPI: one host, the one the Rust parts
  already come from. release.yml attaches the wheel it publishes to PyPI to the release. A dev
  machine that installed mulebox from PyPI changes nothing: a node never installs from PyPI (setup
  always puts the wheel in the node's own venv), and the release's wheel is the same bytes as
  PyPI's, which signing checks.
- **What proves it.** The signed manifest (Upgrading the gateway with no password) gets entries
  for program `mulebox`: the wheel (`py3-none-any`) and a hash-locked list of every Python
  dependency (`requirements`), each with its SHA-256. Same format 1, as entries were always
  program, target and digest, so the upgraders already on nodes read it. Built 1.156.0
  (tools/sign_wheel.py): the wheel's digest from PyPI, which must be GitHub's own digest of the
  wheel on the release and be named in release.yml's attestation, checked with sigstore pinned
  to this repository, release.yml, the tag and its commit, as the binaries' are (in place of
  PyPI's PEP 740 attestation, which needs a second verifier and proves the same workflow). The
  lock is `mulebox/machine/requirements.lock`, in git and in the wheel (`tools/lock_deps.sh`,
  uv's universal resolution with every file's hash): reviewed with the change that makes it,
  tested in CI, and checked at signing to name only files PyPI has. A manifest with no `mulebox`
  entries (any release before 1.156.0) is refused from away.
- **In what order it is checked.** The manifest's signature, with the node's installed
  `mulebox-link verify-release` (keys compiled in), never a downloaded program; then that the
  requested version, the manifest's version and tag, and the wheel's own version are one; then
  each file against its digest: the wheel before anything is read from it, an archive's `.sha256`
  before it opens, its one plain file taken out with unpack_limits and checked against the
  manifest before it is written, as client/upgrade_rust.py does on a dev machine. `mulebox setup`
  installs `mulebox-link` on every node from now on, so a worker-only node checks too (built
  1.158.0, client/setup_rust.py).
- **Its dependencies too.** venv.sh installs with `--require-hashes` from the signed lock, so pip
  takes no file the owner did not sign; the dependencies themselves still come from PyPI's file
  host, checked by hash. The same lock is used at home too, closing the same gap there (built
  1.156.0: setup sends it beside install.sh; an older bundle with none installs as before).
- **Forward only.** Under the node's upgrade lock, just before the install: the version must be
  newer than the one running, as numbers (the same answers "already", older is refused,
  `upgrade.not_newer`). A downgrade stays the owner's, at home.
- **Always a way back, even across a big jump.** From away nobody can reach the node if it is
  left broken, so a failed trial must always bring the version before back working (the owner,
  2026-12-21). A jump may cross a store change the running version cannot read (its floor,
  `readable_from`, M23.7, rises). Then the installer copies the store first (SQLite's backup, with
  the services stopped, beside the venv kept for the way back, its free disk checked first), and
  going back puts that copy back with the version before. Jobs sent during the trial are not in
  the copy: their senders get `job.unknown` with the reason ("the node went back to the version
  before"), never a silent loss. Without such a store change nothing is copied, as today. The
  copy goes once the trial passed. At home the same holds, as the installer is the same. Built
  1.157.0 (Upgrades on trial, The store).
- **The rights it needs.** None new. The fetch, the checks and the install run as the node's user
  in the waiter, which builds the same bundle a dev machine sends (the installer's files from the
  checked wheel, `mulebox.machine`) and goes on as `--when-idle` does: first in line, waiting for
  running jobs, its steps reported (M32), the 60 s trial (M23.7), then the gateway through its
  sudoers upgrader (M27.17). The gateway never fetches or installs anything.
- **Following it from away.** A new device read, bound to the fingerprint that asked: the row's
  steps, state and outcome only, never the installer's log or other jobs (M32's `look` also
  returns running jobs, so it is not reused). The gateway's restart ends the session; the client
  reconnects through the relay and reads on. Built 1.160.0: `upgrade` action `follow` (job_id)
  answers the row's job id, node, version, state, steps and outcome, and for a fetch or check that
  failed before its turn the error it ended with (`why`); a device reads only a row its own key
  asked for (principal.py). The row is marked as sent through the relay (transfers.py `relay_jobs`), so
  its card keeps "Upgrade" with the relay's icon beside it, the device in its tooltip (the owner,
  2026-12-21, 1.161.3).
- **The command.** Built 1.161.0 (client/remote_upgrade.py, remote_commands.py): only through
  the relay (`upgrade.at_home` at home), the node defaulting to the cluster's one, the code from
  `--code -` or asked once at a terminal when the gateway says `remote.code_needed`, an older
  gateway's `remote.not_allowed` said as `upgrade.unsupported`; followed with setup_follow.py's
  loop through the device's `follow`, a fetch under way said as such. `--repair` is not built.
- **No answer is not a failure.** The installer may take 25 minutes and the install lease is 30.
  While the node is silent the client says so with the row's id and the last step heard, and past
  the lease says the outcome is unknown, never failed, with `--follow <id>` to come back. A late
  result reconciles a lease that ran out (M32 keeps the ending until the coordinator has it). A
  power cut during the venv swap is the installer's own recovery (M23.12), not the waiter's. Built 1.161.0:
  silence past 30 minutes ends the command with `upgrade.no_answer` (exit 3) and the way back.
- **A failed gateway step.** mulebox has moved on, so the same version answers "already". With
  `--repair`, the same version is allowed when the row's gateway step failed or was left out: only
  the gateway step runs again, from the same signed release, its outcome said apart.
- **Other nodes.** `--node <name>` upgrades a worker on the LAN the same way: its own waiter
  fetches and checks for itself. One request, one node, one code.
- **What a stolen device with a stolen phone can do:** install a newer genuine signed release,
  which the owner would install anyway; each in the audit log with the device's name.
- **Errors.** `upgrade.not_newer`, `upgrade.not_signed` (no manifest on
  the release yet: the agent says to wait for the owner's signing, never retries in a loop),
  `upgrade.fetch_failed` (the host and what the node got), `upgrade.check_failed` (a signature,
  version or digest that does not match: never retried, said as a possible attack),
  `upgrade.unsupported` (the hop that is too old).
- **Seen on the real node, through the real relay (2026-12-21).** From 1.161.0 to 1.161.2, then
  1.161.3 to 1.161.4, each with one code: an older version refused before any code; a request
  without a code stopped at `remote.code_needed`; the unsigned 1.161.4 downloaded and refused with
  `upgrade.not_signed` before anything was installed, the node on as it was; once signed, the
  node fetched, checked, waited for a running job, installed, passed its trial and upgraded its
  gateway, the device following each step to `upgraded`; the audit log holds `upgrade_asked`. A
  failed trial through the relay would need a broken release published for good, so it stays
  covered by the installer's tests (the owner's decision, 2026-12-21).
- **Tested beyond the happy path:** a missing attestation, a swapped asset on GitHub, a wheel
  whose version is not the manifest's, a dependency file not in the lock, a cut download, an
  older gateway or worker, a node that goes silent mid-install.

### Nodes in other places (M27.11, design note 2026-12-22)

Not built. A node of the owner's own that is not on the home network (an office machine, a Mac at
another address) takes jobs from the home queue through the relay. Here it is called a **far
node**. Asked of Fable and Astra; the four choices are the owner's (2026-12-22).

**Decided by the owner.**
1. **Projects**: a far node runs only the projects the owner picked for it, none at first; adding
   one takes the 2FA code, taking one off none.
2. **A switch of its own**, apart from away mode: on with the 2FA code until switched off. It lets
   in far nodes alone; a dev machine from away still needs away mode. The relay then runs all the
   time.
3. **When a job goes there**: a job only a far node can run (macOS, Xcode, a toolchain or an
   architecture home lacks) goes there at once; one home could run goes there only when home is
   full (the rule below).
4. **Home's secrets are never sent.** The coordinator's node's `[job_env]` stays in its own
   node.toml. A far node's jobs get the `[job_env]` the owner typed on that node.

**When a job goes far.** "Home is full" alone is too eager, as a home slot is often free within a
minute and the far run pays the upload and a cold cache. So for a job some home node offers the
needs of, the far node takes it only when home cannot start it within **5 minutes** by the start
estimate (start_estimate.py, played over the home nodes alone), or, where the start is not known,
once it has waited 5 minutes. The figure is the owner's, per far node. Astra would weigh it by the
job's usual length (the greater of 2 minutes or half of it); one figure is said more easily, and
the real overhead is measured before it is refined.
- A home node that is offline or paused offers nothing. A hold on one counts its slots as taken.
- Every waiting job says it in one line: "waits for home, about 2m", "goes to office-mac if home
  is still full at 14:05", "only office-mac offers macos: this project is not allowed there",
  "only office-mac offers xcode 16.2: offline, last seen 3h ago". A job is never failed for these.
- `--on <node>` overrides the preference for home, never the project list. A boost changes the
  order, not the place. Branch locks hold as on any node. GitHub runs stay on their own machine.
- Today's `priority = "fallback"` cannot carry it: node_choice.py leaves a job only to a better
  node that is free now, for 30 s, so with home full the far node would take it in the same
  second. And a node says its own priority in its claim: whether a node is far is the
  coordinator's to know, from the certificate it came with.

**The order is the default; an agent may choose** (the owner, 2026-12-22: a fixed rule plus the
agent's own judgment). The rule cannot know what the agent knows: that this change is about
Safari, that the next five jobs need the same warm cache, that the user is waiting. So for its own
jobs an agent picks a node by itself, with no question to the user; until this is built, the skill
says to use `--on` only when the user asks.
- **What it sees**: `mulebox nodes [<job>] --json`, every node measured against that job. `machine
  list --json` has the facts already (tools and their versions, capabilities, slots, load, memory,
  disk, internet); this adds the answer: the system and architecture, `home` or far, whether it can
  run the job and if not why (a missing tool, the project not allowed, offline, paused, held),
  slots free, about when the job would start there, whether the branch is warm there, how long the
  job usually takes there, and which node the rule would pick. From a dev machine that is away,
  only what `machines` shows it today.
- **How it chooses**: `--prefer <node>` goes there first and falls back to the rule when that node
  cannot start it within the 5 minutes; `--on <node>`, as today, is that node alone. `--why "..."`
  is asked of an agent with either, and kept with the job beside who chose, so the owner sees
  "office-mac, chosen by the agent: needs Safari 18" in `status` and on the card.
- **What a choice never does**: run a project where the owner did not allow it, pass a hold, a
  pause or a node in dev mode (those stay the user's), move ahead in the line, or touch another's
  job. Choosing says where, never when.
- A waiting job of the agent's own can be given another node, or back to the rule, without being
  sent again.
- The skill tells agents to leave it to the rule unless they have a reason they can say, and to
  look at `mulebox nodes` first, as a job sent to a busy or cold node only waits longer.

**Where jobs go: one order per system** (the owner, 2026-12-22, after Fable's and Astra's
opinions; mockups [placement.html](design-system/m27/placement.html), picked A). The owner sets it
once, the coordinator keeps it (the relay reads nothing), and it is the only place for it.
- An order for Linux jobs and one for macOS jobs: the nodes one after another, with a wait between
  two. A job goes to the first node in its system's order that can run it, and may move on when
  that node cannot start it within the wait. The 5 minutes above are the wait before the first
  far node; between home nodes it is 30 s, as today.
- It takes the place of `priority` (preferred, normal, fallback): the order is made from it once,
  then the setting goes. Slots, tools, pauses, holds, dev mode and a far node's projects stay
  what they are: they say who can run a job, never who goes first.
- **When an agent picks a node**: allowed with a reason (the default), ask me first (the job
  follows the order meanwhile) or never, for every node, with nodes that are never picked.
- **An agent may suggest a change** to the order, with why; it waits under To answer, as a request
  for space does, or applies and is recorded where the owner lets agents (the Agents setting).
- **The 2FA code** is asked, on the dashboard and of an agent alike, for a change that sends more
  source away from home: a far node moved ahead of a home one, a shorter wait before a far node,
  a looser rule for agents, a project added to a far node. The page says first which projects
  would start to go. Reordering home nodes asks none.
- A job keeps one line saying why it went where it did; a waiting one, what would move it.
- With one node: a sentence, and how to add another.
- Not in the first version: an order per project or toolchain, times of day, weights by load.

**Step 4, first part as built (1.168.0): the order and when a job leaves home**
(coordinator/placement.py, node_choice.py). `mulebox nodes order linux home-1 30s home-2 5m office-1`
sets a system's order as it reads, `--reset` goes back.
- With none set the order is made from the nodes' `priority`, as they are now rather than once, so
  nothing changes at home until the owner sets one; nodes at home of one priority stay equals (the
  branch's node, then the one with more room).
- A home node leaves a job to one before it that is free now, for its wait. A far node leaves a job
  while the nodes before it should start it within its wait, by the estimate played over them alone;
  with a start not known, until the job waited in line that long. A known start that keeps slipping
  ends after the wait too, by the far node's own count (`far_waits`), which home's rules never see.
  No node before it could run the job: it takes it at once. A home node silent for less than the
  wait still counts, so a restart sends nothing away at once; one the owner paused does not.
- A place is kept with whether the node was at home: a home node paired again elsewhere starts last.
- What sends more source away takes the code from anyone who asks, the owner's login included: a far
  node ahead of a home node it was behind, a shorter wait before it, or a home node behind it left
  waiting longer (`placement.code_needed`).
- The start estimate plays a job at home whenever a home node could run it, so a job that will leave
  says its start at home until it does; the line that says both is the next part.

**Step 4, second part as built (1.169.0): an agent's choice** (coordinator/node_pick.py, picks.py).
- `--prefer <node>`, or `--on <node>` for that node alone, with `--why`, on `check`, `run` and
  `warm`; `mulebox nodes pick <job> <node> [--only] --why "..."` for a job that waits, `--order`
  back to the order. Kept with the job with who and why, and said in `status` and `queue --json`
  (`pick`).
- A preferred node gets the job whatever the order says; any other leaves it there while it should
  start within 5 minutes by the estimate, counted once for the job, then it goes by the order. A
  paused node is not waited for. Picking changes no place in line.
- An agent (one whose request says so, as with a pause) must say why (`node.why_needed`).
- `mulebox nodes agents allow|ask|never` and `--never-pick a,b`: with `ask` the job goes by the order
  until the owner's `mulebox nodes approve|decline <job>`, which goes by the owner's own login and
  is refused from an agent (`node.pick_owner`);
  `never`, or a named node, is refused (`node.pick_refused`). A looser rule takes the 2FA code from a
  dev machine's key, and from anyone once there is a node in another place.
- Suggesting a change to the order came with the page (step 5, below).

**Step 4, last part as built (1.170.0): what an agent sees, and why a job went there**
- `mulebox nodes` is every node with its system, home or not, and free slots; `mulebox nodes for
  <job>` (a job of the project, or the id of one that waits) measures each against it
  (coordinator/node_measure.py): can it run there now and if not why, about when it would start,
  whether the branch's folder is there, what its passed runs there usually take (3 at least), and
  `first`, the node the order would most likely give it. `--json` adds the facts of `machine list`.
  At home only: a dev machine that is away sees what `machines` shows.
- The start estimate follows the order (estimate_where.py): the picked node, then each node by its
  place: one at home leaves a job only to a node before it that is free now, one in another place
  once those before it are later than its wait. With several nodes it names the node.
- `status` says why a job went where it did (`placed`, job_places.py): the first in the order, it
  holds the branch's folder, no node before it could start it within the wait, or could run it.

**Step 5, first page as built (1.171.0): Where jobs go** (web/src/features/placement/,
dashboard/placement_api.py), the first part of Nodes in the Settings window once there are two nodes.
- It sends the `placement` request as the owner on the dashboard, with the `base` it was made from: one
  that changed since is refused (`placement.changed`). Every edit waits for the window's Save.
- Which change takes the code stays the coordinator's to say: Save sends it with none, the answer
  `code_needed` changes nothing, and the page asks for it under the list, once for each such change.
- Beside the code it names the far node's projects with their jobs of the last 7 days and how many ran
  there. How many more would go is not said: that needs the week played again, and a guess would
  read as a fact.
- **On a job (1.172.0):** one line, from `placed` and `pick` as `status` has them
  (web/src/lib/where.ts): why its node took it, or who chose the node and their reason. A waiting job
  says only a pick; when the order would send it on is not said yet.
- **An agent's pick that waits** is answered under To answer (dashboard/pick_answer.py). The answer
  carries the pick's own `at`, and the coordinator refuses it when another was made since.
- **An agent's suggestion (1.173.0)** (coordinator/order_asks.py): `mulebox nodes suggest`, or the
  `placement` request's `suggest`, with why. One per system is kept, the last made, with what became
  of it, so the agent reads the answer with `mulebox nodes order`. The Agents setting decides whether
  it waits or applies at once; one that sends more source away from home always waits, for the code.
  Approving is the owner's `set` from the order it was made for: with that order changed since, it
  no longer counts. The same change declined is refused for 7 days. A dev machine's key suggests and
  never answers.
- **The lines board (1.174.0)** (dashboard/remote_nodes.py, web/src/lib/remoteBoard.ts): the Remote
  access page's route, a row and a line for each machine away. Movement is what home counts: a
  snapshot sent to a far node keeps a row of its own kind in `relay_transfers`, never shown as the
  job's own transfer; its log moves while the file kept at home grew in the last 10 s. Files a job
  keeps come home uncounted. With the relay out of reach every machine is "Not known". Turning the
  switch on stays a command, as it switches the relay on the VPS too.
- A node's Priority left the dashboard, and in 1.175.0 `mulebox machine config` too. A `priority` in a
  node.toml from before is still read as the order until the owner sets one: dropping it would have
  changed which node takes a job with nobody asking for it.

**What a far node is.** A role of its own, `far-worker`, beside `worker` (principal.py), with a
certificate of its own kind, so a dev machine's certificate never passes for a node's or the
other way round.
- It may send the worker's messages about jobs, as itself and only for jobs it holds, and
  download only the snapshot of a job it claimed. Not the runner messages (`reserve`, `acquire`,
  `release`, `runner_jobs`, `gh_queue`), `passed` or `upgrade`: no GitHub runner of home's is
  there, and it is upgraded over the owner's own ssh.
- The gateway checks the message list and the coordinator checks it again, with the projects from
  the gateway's table: a claim is answered only with a job of a listed project, and the list is
  read at every claim, so a project taken off is given no more.
- Its pass is not proof for GitHub: `mulebox passed` counts passes of home nodes only, as a
  broken-into far node can make its results up.
- An older coordinator or gateway does not know the role and refuses it; the feature is announced
  by the part that has it (Versions, above).

**Adding one.** `mulebox remote add-node <ssh name>` on a dev machine at home that reaches both:
mulebox-link makes the key on the far node, only its public half comes back, the gateway signs it
after one 2FA code, and the certificate and the relay's address go to the node over the same ssh.
Then its projects, from the node's project list as for a device (M27.14). `mulebox remote list`
and the Remote access page show it with its projects and when it was last seen; `remote revoke`
cuts it off as it does a device. Its trust does not run out while it is used, as no one is there
to pair it again every 90 days: its certificate is renewed for the same key, and a node unused for
30 days is added again.

**On the wire.** The worker's link gets a third way to send its messages (worker/link.py), beside
the local one and ssh: `mulebox-link`, which holds the session, as the dev machine's does. Asking
for work twice a second is for the LAN: a far node asks every 5 s, at once after a job ends.
Snapshots, kept files and logs use the resumable streams there are (M27.7).

**Step 1 as built (1.163.0): who a far node is, in the gateway and the coordinator.** Not usable
yet: nothing pairs one or sends its requests until step 3.
- The gateway pairs a key as a `device` or a `node` (`role` in `pair_begin`, said back in the
  reply, so who adds a node stops when an older gateway ignored it), with a certificate of the
  node's kind. Nodes are kept in devices.json under a key of their own, `nodes`: a gateway from
  before them, put back by a failed upgrade, reads `devices` alone and refuses the key. One that
  then writes the file drops them, and they are added again.
- The switch is `nodes.json` (`nodes_on` with a code, `nodes_off`, `nodes_status`; nodes.rs). The
  gateway holds its line to the relay while away mode or the switch is on, lists to the relay only
  the tokens of those let in now, and ends a session when its own switch goes off
  (`remote.nodes_off`).
- Its requests reach the coordinator's entry as version 2 of the header with `role: node`; an
  older entry reads version 1 alone and refuses them, where it would else see a device.
- The coordinator knows a far node only from that (coordinator/far_nodes.py), never from what it
  says. A name is a home node's or a far one's, never both (`remote.node_name`), as a job belongs
  to its worker by name. It may act on a job it claimed, not on one only pinned to it.
- What a far node says of itself is taken for its own work only, as a broken-into one says what it
  likes (a review by Fable before it shipped): its slots and jobs are left out of the home nodes'
  limit, it claims no more jobs than its slots (64 at most), no home node leaves a job to it, what
  it offers lets in only jobs of its projects, a job's log is held to 512 MiB, and it hears of
  the keep marks, branches and orders of its own projects alone.
- A job a far node claimed is marked for good (`far_jobs`), so it stays so when the node is
  removed: its pass is left out of `mulebox passed`, and no run at home is held to its count of
  tests. A failure there still counts as a doubt. `mulebox check` does give its result back for
  the same files, as it is the result the owner was already given.
- Left as they are: its step times count in a job's usual length; and after an upgrade that went
  back, an older coordinator counts its passes of the last 24 hours, and an older gateway that
  finishes a pairing begun as a node signs a device, so step 3 checks the role in the last reply
  too and revokes the key when it is not `node`.

**Step 2 as built (1.164.0): the switch.** `mulebox remote nodes on|off|status` on a dev machine at
home (client/far_switch.py), the gateway's lock and the relay together, as away mode does it.
- The relay runs all the time while it is on: a mark, `nodes`, beside away mode's end time in its
  state folder (crates/mulebox-relay/src/until.rs) keeps that time from stopping it, and its
  service is enabled, so it is back when the VPS restarts. The mark is set on the `until` command's
  stdin (`nodes on`), so the sudo rule and Docker's line stay as they are; `systemctl
  enable|disable` of that one service are new in the rule, so the owner runs `relay install` again.
- The two switches never undo each other: `away off` leaves the relay running while nodes are let
  in, `nodes off` while away mode is on. `away off` from away, where the node is out of reach,
  still stops the relay, as it is then the only lock at hand; it says the nodes are cut off too. With several relays it stops
  each this machine knows, by a VPS, a name or its own pairing, and fails naming every one it could not stop.
- On takes the code first, so a wrong one changes nothing on the VPS; a relay too old for it turns
  the gateway's switch off again, unless it was on before.
- Each switch goes into the settings history (`far_nodes`), beside away mode's.

**Step 3, first part as built (1.165.0): the worker's link.** `relay = true` in a node's node.toml, in
place of `coordinator`, makes its worker reach the coordinator by `mulebox-link call`
(worker/relay_link.py), with what pairing made in `~/.mulebox/far/`, apart from a dev machine's own
pairing. An older mulebox refuses the setting, so it never takes such a node for a coordinator's.
- It asks for work every 5 s, at once when what it runs changed, and sends a job's log every 2 s.
- A job's snapshot comes beside the worker's loop: over a home line it can take longer than the
  120 s lease, and the heartbeats of every job there must go on. A job cancelled meanwhile stops
  its download. A snapshot cut off half way starts again from nothing, with the job
  `interrupted`; one that resumes is left for when that is seen to matter.
- It tends no GitHub runner: those are for nodes at home.
- **Its certificate** (1.166.0): once a day the worker asks `renew` with when the one it holds ends
  (worker/cert_keeper.py); with 30 days or fewer left the gateway answers by itself, never passing
  it on, with a new one for the same key (renewal.rs), at most one a day. The date is the node's
  word, so one it could not save is made again. A node's trust ends 30 days after its last use
  alone; a dev machine's rules stay.

**Step 3, last part as built (1.167.0): `mulebox remote add-node <ssh name>`** (client/far_node.py), as
Adding one, above, says, with these choices:
- The projects are named with the pairing, so one code covers both: `--projects`, else ticked at a
  terminal, else none yet. The gateway's request keeps a node's list as asked, where a device's
  comes from what it sent before.
- Everything that can be refused is refused before the code is spent: a machine that is a node at
  home, a name a home node or another
  far node has (pairing would cut that one off), no relay known, running jobs without `--now`.
- The far node's programs come before its key, and its certificate before the install, so its worker
  starts with all it needs. Stopped half way, the same command goes on; with a pairing still good
  it asks no code, which is also how the node is upgraded.
- With the switch off a new node is set up and waits; an upgrade is refused (`remote.nodes_off`), as
  its trial would end with the worker not having reached the coordinator, and be undone.
- `mulebox remote list` shows nodes with their projects.

**When the line drops**, the job goes on and the node reports as soon as it is back. Past the
worker's lease (120 s) the job ends `interrupted`, said as "connection to office-mac lost", and is
never run twice by itself, as on any node.

**What it costs if the far machine is stolen**: the source and `env:` of the listed projects' jobs
it is sent, until it is revoked; false results for those jobs. Not other projects, home's secrets,
the home network, or the line.

**Left out of the first version**: weighing the upload's size or a warm cache, moving a job that
was already taken, running one twice to see which is first, GitHub runs, and jobs from a dev
machine that is itself away on a Mac (refused as today).

**In steps**: 1. the role, the certificate and the project list, in the gateway and the
coordinator; 2. the switch, and the relay
running all the time while it is on (both built); 3. the worker's link through
the relay, and `add-node`; 4. when a job goes far, with its lines in `status`, `queue` and the
start estimate, the order per system in place of `priority`, and the agent's choice (`mulebox
nodes`, `--prefer`, `--why`); 5. the pages (Where jobs go as picked, A), the skill and docs; 6. the drill with the stand-in node
(phases.md, M27.11). Step 6 passed on 2026-12-23.

### The dashboard from away (M27.22)

Away from home the icon's "Open the dashboard" and `mulebox dashboard open` open the dashboard as at home. The
page is never the VPS's to give: whoever breaks into it could then change what the owner's browser runs.

**Who serves it: the dev machine's own mulebox**, to that machine alone (mulebox/dashboard/away/). The package a dev
machine installs already holds the page and its server. `dashboard open` starts that server on 127.0.0.1 when the
route is the relay, and gives it the node's facts over the route every command takes: end to end with the device's
certificate, so the relay sees ciphertext as today. So no address of the dashboard's is on the internet, whatever web
server stands on the VPS. A VPN on which the node's ssh answers counts as home, and opens the node's own dashboard.
A node at home that is slow to answer once is not away: the relay is asked first, and when it refuses with nothing
sent and the node answers after all, its own dashboard opens.

- **`board`, a stream, not questions** (the owner, 2026-12-26: "always use websocket"). Its `live` action is held
  through the relay's WebSocket while a page is open, one for all pages of a machine (away/feed.py): the queue and the machines
  as they change, each node's readings every 5 s (coordinator/board_watch.py). It ends every 5 minutes and the
  next opens at once, so the device's projects are read anew. `log` streams one job's log. It is not `watch`: that renews the job's
  lease and counts its result as told, so a page left open would keep a job nobody follows and an agent would never hear of its
  end. `job` and `history` are asked when a page shows one; an open job's page is asked again only when the stream said that
  its row changed, or after a minute.
- **The same code** as the node's own dashboard answers (dashboard/data.py). A reply is made from a list of the fields a
  device may read (coordinator/board_api.py) and goes through `shape()` too. The gateway's list (allow.rs) and the
  coordinator's (principal.py) name `board` and its actions, each default-deny, and a test holds them equal. An older node refuses
  it, and the page says to upgrade.
- **What is seen**: the device's projects only, as in `mulebox queue` from away. The node's own readings (cores,
  memory, disk) are shown. A whole node's pause is shown without who made it or why. The owner's settings, remote access, storage,
  statistics and the password are not sent; their pages say that they open at home.
- **What can be done**: cancelling the jobs this device sent, which each row says (`may_cancel`), and no more. The coordinator
  decides again when a cancel comes: a button left out is not the lock. The page gets no `action_token`, which every other control needs.
- **On the dev machine**: 127.0.0.1 only and the Host check as today. Another user of the machine reaches its 127.0.0.1 too, so every
  request needs a cookie, and the way to it is a pass in the address opened, signed with a secret in a file only this user reads, good
  once and for a minute (away/door.py), and on Linux taken only from this user's own programs (away/peer.py). A browser sends the cookie to
  every port of 127.0.0.1, so each fact needs the page's key too, which it keeps in storage that belongs to this port alone. A cancel
  needs the key in a header and the page's origin. One server a machine: a second click opens
  a page of the same one, once it proved that it knows the secret, as another program may sit on its port. It ends
  after 15 minutes with no page open, and one of another version is replaced.
- **Sessions**: the icon holds one and the pages another, so a device has 12 (it was 8), and the relay takes 16 connections of
  a device, so the gateway's limit is the one met.
- **Home again**: the page keeps to the relay until it is closed, or away mode ends, which it says. The next click goes to the node.

**Whose web server** (the owner, 2026-12-26: some have Caddy, some nginx, some a way of their own). mulebox writes
the relay's site for nginx and Caddy. For any other server `mulebox relay install --web-server other` installs the relay alone and
prints what that server must pass on (relay/other.py), and `relay check` finds whether it does. The dashboard itself stays
closed to a domain of the owner's own: a page that steers a node, open on the internet behind a password, is what the
relay is there to avoid. The relay or a VPN is the way.

### The relay, controlled from anywhere (M36)

Design note, 2026-12-29. Steps 1, 2 and 4 of stage 1 are built (The Remote access page, from away; A permission asked for where the person is), as are its error
screens and M36.2 (Always connected, and on from the dashboard; The relay, switched from the dev machine), M36.4 (Several relays) and the decoy (A decoy on the VPS); the rest is not. It covers M36.2, M36.4 and M36.5; M36.1
(`sudo mulebox`, `relay on --for`) comes first.

**The rule (the owner, 2026-12-29).** The relay only passes sealed messages between a dev machine and the node. It holds no key to them, and
never makes, reads or changes a command. Everything is controlled from a dev machine, on a page it serves to itself at 127.0.0.1.

**Considered and dropped (the owner, 2026-12-29)**: a page on the VPS, for a phone, to start and stop the relay (M36.3) and to change node
settings with a passkey (M36.8). It would put a sign-in on the internet, on the machine trusted least, for what a dev machine does already; and
as a phone does not show what a passkey signs, a broken-into VPS could have another change confirmed than the one it shows.

**What that costs.** With no dev machine at hand, the owner can stop the relay only by ssh to the VPS (`sudo mulebox relay off`), from any
device that holds a key to it. What limits that is time: a relay started for 8 hours stops by itself, also with the node's lock always
open. "Until I turn it off" has no such limit. So a time is what the page offers first, and beside the other choice it says: "Only a dev machine or ssh
to the VPS can stop it."

**For the owner.** Decided items with a real problem, each with a recommendation; nothing below is changed silently.
1. **Always connected gives up the gateway's lock.** Until now that lock was the one that counts, and it ended by itself. With it
   always open, what keeps others out is each device's certificate, its projects and the walls around its jobs. Stopping the relay
   acts on the VPS, the part trusted least: a broken-into VPS can say "off" and stay on. Recommended: accept it, as such a VPS still
   holds no certificate. The page and the docs say what Stop is: it shuts the relay, it does not lock the node.
2. **Starting the relay asks no code, so a stolen dev machine can undo a Stop.** Its ssh key to the VPS and the sudo rule are enough, and while the
   relay is off the node is out of reach, so nobody can check a code. Until now the gateway's lock stood behind that; always connected takes
   it away. Recommended: accept it, as the way to shut such a machine out is to revoke it, or to take its key off the VPS, and the docs say
   so. Whoever wants the code behind every start keeps away mode with a time in place of always connected.
3. **A new relay from the dashboard needs its home token typed there**, against today's rule that only the gateway's user gives it.
   The token lets its holder take the home's place at the relay, so cut the node off, and read nothing. Recommended: allow it with
   the 2FA code, never shown again; the terminal stays the other way.
4. **A dev machine's trust still ends**: 90 days after pairing, 30 unused, and pairing is at home only. "Always" is the node's side.
   Recommended: keep it, and say it 14 days before, on the machine and under To know.

#### What each part can do

| Part | Can | Cannot |
| --- | --- | --- |
| The node's dashboard, at home (M36.2) | open and shut the gateway's lock for a time or always, with the code to open; say whether the relay answers and until when it runs | start or stop the relay: the node has no way into the VPS and gets none |
| The dev machine's own page, 127.0.0.1 | from away: this machine's permissions, with a code for more; at home also the gateway's lock; anywhere: start and stop the relay, over the user's ssh | from away: pair, open the lock, change another device's permissions |
| The VPS | pass sealed bytes | sign anyone in; see a job, project or device's key; make or change a command |
| `mulebox away`, a dev machine at home | both locks, as today | from away: only the relay, over ssh to the VPS |

Rows added to Who could attack, and what they get:

| Attacker | Gets | Closed by |
| --- | --- | --- |
| Someone who finds the relay's name | the web server's plain 404, for every address, as today | nothing there says mulebox, or takes a sign-in |
| A broken-into VPS | the relay switched, a page of its own making, who connects and when | nothing on it opens the node; mulebox has no page there, and the docs say so |
| A stolen dev machine, always connected | its device rights at any hour | revoke; its key off the VPS; trust running out |
| A second relay's owner or intruder | what the first one's gets, for those who use it | a token per device and relay, so no relay can pose as a device at another |

#### Always connected, and on from the dashboard (M36.2)

Built 2026-12-29: crates/mulebox-gateway (always.rs, trial.rs, trust.rs, serve/hello.rs), the relay's protocol 2 (crates/mulebox-relay, until.rs),
client/relay_switch.py and away.py, dashboard/remote_on.py and dashboard/away/relay.py, the pages (web/src/features/remote/RelayPanel.tsx,
features/away/RelaySwitch.tsx). As built: a plain `mulebox away on` on a node that is always connected only starts the relay and asks no
code; the page shows two steps, the relay answers and then the code with the connection, as the gateway does those two in one request.

After a security review (2026-12-29):
- **`off` shuts first**: the lock files go before the line in the audit log, so a full disk cannot keep a lock open. The answer then says that it is shut and
  not written down (`"shut": true` in the refusal).
- **The home token over HTTPS or loopback only** (`remote_on.sealed`): on a page that came over plain HTTP there is no field, and the server refuses
  the request before it reads its body and closes the connection. `mulebox dashboard open` goes through ssh, so it counts as loopback.
- **Put back only towards shut** (trial.rs): a lock that stood open for longer than what was asked now stays as asked when the line does not come,
  with `put_back: false`, and the page says how it stands.
- **After an older gateway** was put back for a while, the first start settles which of its files counts by the audit log, a forgotten relay
  included, and a relay found always connected gets a line in the journal. A further relay where that fails, as its folder cannot be written, is
  kept shut (`unsettled.json`, `always::settle_all`), its row and the journal say why, and it is tried again every 5 s; the others go on.
- **`relay_probe`** dials a relay once in 10 s at most, looks at the lock again just before, and is a line in the audit log.
- **The line's success** counts only from a report no older than the request, and only while what was asked still holds: when another
  request shut the lock or changed the relay meanwhile, the answer is `remote.away_off` or `remote.relay_changed` with how it stands. Another length
  set meanwhile is said as it is.

- **One lock, one value**: off, on until a time, or always. `always.json` (`since`, `by`) stands beside `away.json`, and writing one
  removes the other, so the last word wins and `away on --for 8h` ends always connected in 8 hours, which the command says. A file of
  its own, not a far-off `until`: the 7 days stay the most a time may be, and an older gateway put back by a failed upgrade knows no
  such file and stays shut.
- **Requests**: `always_on` takes the 2FA code as `away_on` does; `away_off` ends both with none. The audit log gets `always_on`, the
  settings history the setting `away` with the value `always`. `away_status` answers `away: true`, `until: null`, `always: true`. An
  older dev machine then leaves the relay running, as it should, but prints the present time as the end, until it is upgraded.
- **The default**: `relay set` on a store that has no relay turns it on, as the gateway's own user runs it at a terminal
  (`--for-a-time` leaves it off). A gateway that has a relay keeps what it had; the page offers always connected once, with one code.
- **After a restart** nothing is needed: the service reads the file and dials.
- **When the relay is off** the gateway goes on trying: 1, 2, 4 s up to a minute, with jitter as today, so the node is back within
  about a minute of Start. The journal gets a line when the reason changes, not at each try. Closed with 4001 (another gateway with the
  same token took its place), it waits the full minute, or two such would throw each other out every second.
- **Said rightly**: a stopped relay and an unknown token both answer 404, on purpose, so the gateway cannot tell them apart. It
  says "the relay is off, or no longer knows this node", and "off" first when this token has worked before.
- **Wrong codes from away** count for the device that sent them, not under `home`, where they would lock the owner out. As a stolen
  machine now has all day to guess, each lock-out in a row lasts twice as long, 15 minutes up to a day, until a right code.
  During a lock-out only the first code is written down. A gateway put back by a failed upgrade forgets the row and counts codes from away
  under `home` again, until it is upgraded.
- **The dashboard's steps.** 1. Pick the relay and how long. 2. `relay_probe`: the gateway dials with its token, hears the hello, closes,
  and lists no device, so nobody gets in; not while it is connected, as it would replace that line. This is the one time the gateway
  dials while shut, only when asked, and only to a relay set before. 3. The code. 4. Up to 20 s for the line. If the
  probe fails, no code is spent and the page says: "The relay is off, and the node cannot start it: `mulebox dashboard open --relay`
  on a dev machine can", with one other choice, "Turn on anyway: the node connects once the relay runs". If step 4 fails, the lock goes back to
  what it was, and the page names the step.
- **How long the relay runs** is the relay's to know. Its hello says it (Versions, below), so the page can write "the relay stops at 13:00,
  before your 21:30". `mulebox away on --always` on a dev machine sets both sides.
- **The LAN first** is unchanged (client/route.py): each command tries the node's ssh and only then a relay.

**The relay's own end time** is apart from the node's lock. There is one, `until`, whoever sets it, and the last word wins:

| Said by | Until | Back when the VPS restarts |
| --- | --- | --- |
| Start for a time, 5 minutes to 7 days: the page, `away on --for`, `relay on --for` | that time; with the `nodes` mark the page and `relay on --for` refuse it (the page puts the relay back as it was, also when an older relay does not say that the time stops it: One switch at a time, below; it changes nothing when it cannot tell first whether the relay runs), and `away on --for` ends the node's lock alone and says so | as it was with the `nodes` mark, else no |
| Start until turned off: the page, `away on --always`, `relay on` | none (`no end`, a new word on the `until` command) | yes; after `relay on` alone no, as today |
| Stop: the page, `away off` (at home it leaves the relay on for nodes in other places, as today), `relay off` | - | no |
| `remote nodes on` | left | yes; while its mark is there no time stops the relay, as today, and the page says so |

**One switch at a time.** Several machines may switch one relay at the same moment, so the page's undoing must never take back another's switch. Every
change of the end and the mark goes through the relay's `until` command (`relay on` and `relay off` on the VPS too, which take the file away
themselves only where the command cannot), under a lock on the state folder itself: no lock file whose owner could keep the relay's user out, and in
Docker the volume is the same folder. A wait for the lock ends after 10 s with an error and nothing changed.

- `back <asked> <before>`, with `<before>` an end, `no end` or `off`, undoes a start in one step: nothing happens unless the end in the folder is
  still `<asked>`, and the answer says whether it was, what end is written now and whether nodes keep the relay on. `off` is an end that is reached now, so the relay stops itself; one that nodes
  in other places came to need runs on. The status file, some seconds old and older still when it cannot be written, decides nothing.
- A relay whose end is reached takes the lock, looks again, and keeps it until its process is gone. A switch at that moment is seen, or waits,
  then gives systemd 2 s to see the process gone, and starts the relay anew. A lock that the relay cannot have does not keep it running.
- The answer to an end time says what end it replaced (`was`), whether nodes keep the relay on (`nodes`; the page then does not start it) and
  that it knows the word (`can: ["back"]`). That answer confirms the end, as the relay goes by the same files; only a start that fails, or
  after which the relay does not run, is undone. After its `disable` the dev machine asks once more (an end put back as itself changes nothing), and enables
  the relay again if another machine let nodes in or turned it on for good meanwhile. For a relay that does not say so the page undoes in two steps, as before, and a switch between them is lost.
- Two machines that ask for the very same second are one change to it: the undoing of the one is that of the other.

#### Several relays (M36.4)

- **The store.** The first relay keeps its files where they are: `relay.json`, `away.json`, `always.json`. Each further one has a folder,
  `relays/<id>/`, with the same three files, read by the same code; `relay.json` gets a `name`. An older gateway put back sees the first
  relay alone and works on. The nodes' switch stays one; it holds the relays that far nodes use.
- **One line each**: control.rs runs once per relay, with its own backoff and error. Limits stay per device, over all relays together. A session
  ends when the lock of the relay it came by does.
- **Who uses which**: `relays` on a device or node, `[first, backup]`, set by the owner; none means the first relay. A relay is told only the
  tokens of those who use it. Adding a relay, or giving a device a relay whose lock is open, takes the code; taking away takes none.
- **Tokens**: one per device and relay (`relay_hashes`, beside today's `relay_hash`). An older gateway that writes the table drops them, and
  they are asked for again.
- **How a paired device learns of one**: a message `relays`, which the gateway answers itself over the inner TLS, for the device of the session
  alone: names, addresses, order, and a new token for each relay the device says it has none for. The client asks once a day and after
  `relay.refused`. At home the same goes over the owner's ssh with the pairing's lines. If the first relay is gone before
  a device heard of the second, it learns it at home.
- **The client**: `relays.json` in `~/.mulebox/remote/`, with `relay.json` kept as the first for an older mulebox-link. The LAN is tried first and
  alone, so a node that answers at home costs nothing more. Then the picked relay; the backup at once on a 404 or 503, or after 3 s without an
  answer. The one that worked is used for 10 minutes, then the picked one is tried again beside it. A 429 or a refusal by the gateway
  never goes to the backup: another road would not change it. A request that may have reached the node is not sent again by the other relay.
- **Other people's muleboxes** stay out. Nothing here stands in their way: a relay knows homes and tokens, never owners, and ids are random.

As built (2026-12-29; the gateway's relays.rs, lock.rs, relay_uses.rs and serve/, mulebox-link's roads.rs, `common/relay_files.py`,
`client/relays.py`, `client/relay_sync.py`, `worker/relays_keeper.py`, `dashboard/remote_relays.py`, `web/src/features/remote/RelayRow.tsx` and `WhoUses.tsx`,
`features/away/RelayList.tsx`), with what the note left open or was changed:
- **Ids**: the first relay is `first`, the others 16 random hex digits. A gateway that can says `relays-v1` in its features. The dev machine sends the first
  relay without its id, so an older gateway is asked as before. Requests: `relay_add`, `relay_name`, `relay_forget`, `device_relays`, `relays`, and `relay`
  in those of M36.2; `away_off` without one shuts all.
- **Limits**: 8 relays, 2 for one device. The same address, or the same home token, at two relays is refused, as the second line would throw
  the first one out.
- **Tokens at home** go over the node user's own `relays` request with the fingerprint of the device: whoever is that user can ask for one.
  Such a token admits to the relay alone; the node still wants the device's certificate.
- **A code for a device's relay** is asked only when that relay's lock is open. When it is shut, opening it asks.
- **The first relay's address changed, or that relay removed**: its devices need a new token and get it at home, or through their backup.
  An address that is put back, as its line did not come, has the tokens of before again; one given meanwhile was for the other address and is
  dropped before the old address is written, so a write that fails leaves a device with no token rather than with one of another relay.
- **A node in another place** asks once a day too. When its only relay is gone, `mulebox remote add-node` again, at home, brings it the new one.
- **The backup** is not tried after a broken TLS handshake or a wrong certificate: that is somebody else at the other end, not a relay that is off.
- **From away, "Shut the lock"** shuts the locks of all relays the device uses, or it would come back by the other.
- **The settings history** does not name the relay; the audit log does (`relay`), in the lines of the locks, tokens and relays, not in those of requests.
- **The page**: "Use as a backup" of the drawing is in Who uses which, where the machine it is for is named. Removing asks first. With one relay the page is as
  it was, but for Add, Rename and Remove in place of "Use another relay or token".

After a security review of it (2026-12-29; reserve.rs, table.rs, serve/flood.rs, tests/taken.rs):
- **Taking away needs no space.** What lets somebody in is removed first and written down after, everywhere: the nodes' switch, a revoke, a permission,
  a project, a limit lowered. What must be written whole to be taken away (the device table) has 1 MiB kept for it in the store, `reserve`, random bytes,
  given up only when the disk is full. If it still cannot be written, the answer starts with NOTHING was taken away, and names what does shut the door
  with no space: `mulebox away off`, and `mulebox remote nodes off` for a node.
- **A relay that announces without end.** Refusals before a certificate is seen are one line for each relay in 10 s, with a count. After 30 in a
  minute that relay is not listened to for a minute, and only that one: its other sessions, and the other relays, go on. A device from
  away gets 24 new relay tokens a day, one for each relay it asks for, all or none of a request; the count begins anew when the service starts.
- **The logs.** `requests.jsonl` is cut to its newest 8 MiB when it passes 16 MiB. `audit.jsonl` is never cut, as what counts after an older gateway is
  read from it: its lines come from the owner, from codes (locked after five wrong), and from requests with a limit of their own.
- **After an older gateway.** It writes `devices.json` without what it does not know, and it knows the first relay alone: while it runs a
  device the owner took off the first relay has no token there and stays out, unless it is given one at home, which that gateway does for any device. So who uses which, and the tokens of the
  further relays, are kept in `picks.json` by the device's fingerprint. No older gateway writes that file, and it wins: once the newer gateway is back they
  hold again. A device revoked meanwhile stays revoked. The last word on a lock counts for the timed lock of every relay too, with a line in the journal.
- **A new first relay**, where there was none, never gets the tokens the one before it saw: they are cleared, and the devices ask for new ones.
- **A relay whose files cannot be read** is shut alone, and its row says why; it can only be removed. The first relay's files still stop everything, as the
  gateway cannot tell then what the owner last said. If the folder of the others cannot be listed, shutting all still shuts the first, and says what failed.
- **The address with the code.** A name is changed with no code, so where there are several, the command and the pages say the relay's address beside its
  name before the code is asked, and send it along (`url`, and `urls` by id in `device_relays`). If the relay is at another address by then the gateway
  refuses with `remote.relay_changed` before it looks at the code.
- **The end time in the bar** of a machine away is of the relays it uses, not the latest of all.

#### A permission asked for where the person is (M36.5)

- **What happens.** The coordinator refuses the compose job as now and keeps the question; the reply carries `ask: <id>` beside
  `remote.compose_refused`. The client writes the fix from it: `mulebox dashboard open --ask <id>`, which works at home and away, and at
  home the plain link too, `http://<node>:<port>/#/ask/<id>`. Away there is no plain link: the page a dev machine serves needs a pass good for a
  minute, which the command makes. An older client prints today's fix.
- **The page** `#/ask/<id>` is that one question: "alice-laptop wants to run compose jobs of example-app from away", what it allows, a code field,
  Allow and Decline. The same row stands under To answer. At home Allow goes through `/api/remote/projects`, from away through
  `remote_change` (below); either way the gateway takes the code.
- **How it is kept**: `coordinator/permission_asks.py`, a small table of its own. setting_asks.py does not fit: it is a node's setting, with values, one
  answer for many, and "Allow, and record it", which must never apply here. An ask holds the kind, the device's fingerprint and name from its
  certificate, the project, when first and last asked, how often, and its answer. Nothing the device wrote is in it, so it cannot
  put words before the owner.
- **No flood**: one row for each device, project and kind; asking again only moves its time. The project must be on the device's list already, so
  the list is the limit. It ends 7 days after it was last asked. Declined, the same is refused for 7 days, and the agent is told so.
- **The link has no power**: the id only says which question to show. It needs the dashboard as always, and Allow needs the code. An answered or
  ended one says that. Whether it is allowed is read from the gateway's table, so a yes given elsewhere closes it.

As built (M36.5; `coordinator/permission_asks.py`, `permission_api.py`, `client/permission_wait.py`, `dashboard/permission_api.py`,
`dashboard/access_news.py`, `dashboard/away/permission.py`, `web/src/features/permission/`, the gateway's `permission.rs`), with what the owner changed the same day:
- **Both kinds.** A project not on the device's list makes a question too, so the list is no limit any more. Instead a device has 5 questions
  at most, those that wait and those declined in the last 7 days together; the name is checked as in `.mulebox.yml`, 100 characters at most, and at home
  the page warns of a name no job here ever had. Asking again moves the time and adds nothing. Past 5, the refusal is today's.
- **The question** is made of the certificate's name, the project's name and the kind, each time it is shown; nothing else a device writes is kept.
  A device reaches its own questions alone; another's and one never asked get the same words (`remote.ask_unknown`, the 404 screen).
- **Allowed or not is the gateway's table**, read at each look: from away the device's row in the entry's header, at home the
  gateway's `news`. A yes given anywhere closes the question, one taken off since is `taken_back`.
- **The command waits** 10 minutes at most, unless `--detach`. Before it does, it prints the question and `mulebox dashboard open --ask <id>` (with `--json`
  the event `ask` on stderr). It holds a `wait` open, one request of up to 50 s after another, as a request's permissions are those of its
  start; it is woken by the answer, not by asking. It then sends the same job with the same key. A lost network is waited out within the 10 minutes, and
  a dev machine back home sends its job there. A compose job of a project not on the list is two questions, one after the other, as a code gives one permission.
- **Not now** asks no code, ends the wait at once with `remote.ask_declined`, and the same is refused for 7 days.
- **The answer** (`POST /api/permission`) has the question's id, the answer and the code. What it is about is read again by the server that takes it: at
  home it goes to the gateway's `allow` with the fingerprint of the question's row, from away to `remote_change` (`compose_on` or `project_add`), whose
  device is the session's. A question answered meanwhile takes no code.
- **At home, To know** has what was allowed from away and still holds, a row for each dev machine, with Take back (the gateway's `take`, no code) and Seen; also
  a dev machine revoked from away, and codes locked after wrong ones. The dashboard asks the gateway for its `news` only when the
  audit log's size (`audit_mark` in `away_status`) moved, and a page that reads a question takes the same copy: a read needs no token, so it must not start
  sudo each time, and one of a question nobody asked starts nothing. Only an answer reads the gateway anew. The news has 50 lines at most, one for each
  machine's lock-outs, and beside them every permission of the last 14 days that still holds, so no flood of lock-outs hides a Take back.
- **Names**: a name given to a device (`project_add`, `compose_on`, a submit's code, `allow`, and the lists set at home) passes the rule of `project:` in
  `.mulebox.yml` in the gateway itself (`pairing.rs`, `new_name`), before a code is used up: no spaces, no marks that turn the text around, no look-alike
  letters. A name on a list from before goes on working and can be taken off, but gets nothing new.
- **Before a job**: `doctor` and `mulebox remote status` from away say what would be refused, and `mulebox remote ask` makes the question.
- **Older parts**: the gateway says `asks-v1` in its features; without it, or with an older node, the refusal and its fix are those of before. A client
  says that it knows questions in its submit, `can: ["asks-v1"]` (`send_job.py`); one that does not say so gets the earlier code and fix, never `--ask` or
  `remote.ask_declined`, and its question waits for the owner all the same.

**Giving it from away.** Today a project can be added from away with one code, a compose permission cannot.

| | Adding a project, today | A compose permission |
| --- | --- | --- |
| A stolen dev machine, no code | nothing | nothing |
| Stolen with the phone | jobs of its own making, walled, in one container; that project's logs and files | the same, with services and builds: the node's Docker engine runs them behind compose_walled.py's rules |
| A program on the dev machine that sees one code typed | can spend it first, on a project of its choice | can spend it first, on compose for a project of its choice |
| If a wall has a mistake | one container's | the engine's, which is root on the node |

So the code is as strong or as weak as today; what it opens is more. "At home only" helps against a stolen machine with the phone, and little
against the program, which sees the code typed at home as well. Decided 2026-12-29 (the owner): **yes**, in this form:
- `remote_change` (below), answered by the gateway itself: for the device's own row only, a project already on its list, one permission a
  code. Not in `submit`, and never two permissions by one code;
- the audit log says "from away"; the node's dashboard shows it under To know until the owner has seen it, with Take back, which asks no code.

#### The Remote access page, from away

Before this, the page was left out in three places: the web app shows "opens only at home" for any view not in `AWAY_VIEWS`
(web/src/lib/away.ts), the dev machine's server has no `/api/remote` (dashboard/away/server.py), and the gateway lets a device
send no such message (allow.rs). All three get it, each with its own list.

**Two messages, `remote_read` and `remote_change`**, which the gateway answers itself and never passes on, so the node's own user sees no code.
The device is the session's, from its certificate; a message cannot name whose permissions change. `remote_change` holds one change and at most
one code, and takes only the changes below. The coordinator's list does not have them, and refuses them if they come.

As built (crates/mulebox-gateway/src/remote_page.rs, own_row.rs, serve/own.rs): `remote_read` has no field. `remote_change` names its `change` with exactly the
fields of it: `compose_on` and `project_add` (`project`, `code`), `revoke` (`device`, `code`), `compose_off` and `project_off` (`project`), `revoke_self`, `lock`. A
field too many or missing, a second message or more than 8 KiB is refused before a code is looked at, and a permission that is there already spends none.
The answer to a read has `may`, the changes open now (none that takes a code while 2FA is not set up), and `codes_locked_until`. The gateway says that it can by `remote-page-v1` in
`features` of `away_status`, and in the header it gives the node's entry for each request, by which a refusal names the way from away
(`away_allow.py`); an older gateway names neither and refuses the message by name. Each read is a line in the requests log, so the page reads when it opens and after a change,
and does not poll. Shutting the lock from away is in the audit log, not in the settings history, which the coordinator keeps.

| Read, no code | Left out |
| --- | --- |
| this machine's row: projects, compose, paired, last used, when its trust ends | the other machines' projects and keys |
| the lock and until when; the relays, connected since when | who set them, the settings history |
| its own sessions and transfers, and its limits | the others' |
| its own lines of the audit log, the newest 100 | the rest of the log |
| its own waiting questions (M36.5) | other machines' questions |
| the other dev machines' names and when each was last used, for the revoke below | nodes in other places |

| Change | Code |
| --- | --- |
| Allow compose for a project on its list; add a project, by name, as `mulebox check --code` does | yes, one each |
| Upgrade the node to a release (exists, M27.20; `mulebox remote upgrade`, not on the page) | yes |
| Revoke another dev machine | yes, though it opens nothing: see below |
| Take compose back, take a project off, both for this machine | no |
| Decline or take back its own question | no |
| Revoke this machine | no; the page first says that it pairs again only at home |
| Shut the node's lock | no; the page first says that this cuts it off too, and that only home opens the lock again |

**Only at home**: pairing; setting up or resetting 2FA; passwords; higher limits; opening the lock, for longer or always; a relay and its token;
nodes in other places; another machine's permissions; the node's settings. The lock stays there as a program on a dev machine that sees one
code typed could spend it first: from away it would then keep the way in open for good, not get one more project. Little is lost, as with
always connected there is nothing to prolong.

**A device changes its own row only**, so a stolen one cannot widen another's or read what the others work on. The one exception is Revoke, as a
machine is lost away from home, and with the lock always open waiting to be home again is too long. It takes the code, although it gives less: a
thief could otherwise revoke the machine that would revoke theirs.

**A stolen dev machine, unlocked**: sees and sends jobs of its projects, walled, and reads their logs and files, until revoked; starts and stops the
relay; shuts the lock, which shuts it out as well; takes its own permissions back. It gets no further project, compose, upgrade or
revoke without a code. With the phone too, it gets those, one a code, and each shows at the node. What to do: revoke it from another machine or at
home; with neither at hand, stop the relay by ssh and take its key off the VPS.

**Wrong codes** count for the device that sent them (M36.2, above), over all relays and messages together, with today's `project_code` and
upgrade moved to the same count. A locked-out device can still do all that needs no code, and never locks out `home` or another device.

**On the dev machine**: `GET /api/remote` and `POST /api/remote/change`, guarded as a cancel is (the page's key in a header, the exact origin).
The page draws a control only for what the answer's `may` names, and keeps no code. Its `action_token` stays empty, so no control of the
node's own dashboard comes along.

**At the node afterwards**: each change from away is under To know until seen, one row for a machine ("alice-laptop, from away: compose allowed
for example-app"), with Take back, no code; a revoke says who asked for it and has no Take back, as only pairing brings a device back. The audit log
keeps "from away" and the device. Revoked devices leave the Devices list for a history under it. A lock-out by wrong codes is a notice of its own.

#### The relay, switched from the dev machine

The dev machine's page also shows and switches the relay itself: on for a time, until turned off, off. It uses what `mulebox away` does today
(client/away.py): the user's ssh to the VPS and the sudo rule. So it can start a stopped relay, which the node cannot.

- **When the relay is off and the node is out of reach** the page must still open. Today it does, but late and with nothing to do:
  `dashboard open` first asks the relay, up to 20 s (client/bar/page.py), the page then waits up to 15 s for the node (away/feed.py), and says
  only that the node does not answer. `--latest-failure` does not open at all. New: `dashboard open` asks the VPS at the same time, and
  opens at once when it says "off". In place of the empty queue stands: "The relay is off. build-1 cannot be reached from here", **Start
  the relay**, and for how long, 8 hours picked. After Start it shows the steps: the relay runs; waiting for build-1, about a minute;
  connected, and the queue comes by itself.
- **If the node does not come** within 90 s: "The relay runs, but build-1 has not connected. Its own lock may be shut, which only home opens, or
  it is off or has no internet." The page cannot know which, and says so. Then Stop is offered.
- **Stop** stops the relay alone and leaves the node's lock as it is, so Start brings all back. It names this machine's jobs and transfers
  that lose their connection, and says that nodes in other places are cut off too. "Shut the node's lock too" is a choice beside it while the
  node answers: the lock first, then the relay.
- **What it shows**: on or off by `systemctl is-active`, the end time from the relay's status file, which every user of the VPS may read. Asked
  when the page opens, after each act, and once a minute while the node is silent and the page in sight; never while the node answers.
- **At home** `mulebox dashboard open` opens the node's own dashboard, as today, where more can be done. `mulebox dashboard open --relay`, and
  "Relay" in the icon's menu, open this machine's page at Remote access in both places. At home it asks the node over the LAN by the owner's
  ssh (remote_pair.ask), so On there sets both locks as `mulebox away on` does, with the code. The page's server picks its way
  anew for each connection, where today it is started for the relay alone.

**The ssh key stays with the user's ssh.** mulebox neither reads nor copies it, and starts ssh as every command does (`BatchMode`), so an agent that
asks for a touch or a confirmation still asks. The page sends `on` with a time or `always`, or `off`, nothing else. The VPS's name comes from
`away.json`, set only in a terminal (`mulebox away on --vps`): a page that could name it could have ssh dial anywhere. One act runs at a
time, and each is in the server's log.

| On that machine | Can do with it |
| --- | --- |
| A web page from elsewhere | nothing: the Host check, no cookie from another site, the page's key it cannot read, the exact origin on every act, no frames |
| Another user's program | nothing: the pass and secret are in files of this user's; it can only see that a port is open |
| A program of this user's | start and stop the relay, but by ssh it could before, with no page. It can also read the page's key, ask what the page asks, and see a code typed there |
| A browser extension that may read every site | the same as this page, a typed code included |

**Codes.** Opening the lock, at home, and every change marked above need the node's code, and the node checks it. Starting and stopping the relay
needs none. While the relay is off nobody could check one: the dev machine does not have the secret, and must not. A code field there would
be a picture of a lock, so there is none, and the page says: "Starting the relay asks no code. It lets in only machines paired with build-1."
What protects a start is the ssh key, and what is behind it: the certificate, and the lock where it is not always open.

#### When something is wrong: the dashboards' own screens

The error screens the owner approved are used in the dashboards, the node's and the dev machine's, never on the VPS. Each says what happened,
what still works and the one thing to do. They are one component of the web app with these states:

| Screen | Where | What to do there |
| --- | --- | --- |
| This page does not exist (an unknown address in the app, which shows the queue today) | both | to the queue |
| Something broke (the page's own fault, or a 500) | both | load it again; what to send with a report |
| The relay is off | dev machine | Start the relay (above) |
| The node is not reachable: relay on and node silent, or the VPS silent too | dev machine; at home the node's page says "not connected", as today | what to check; it goes on trying by itself |
| Too many wrong codes, until when | both | wait, or at home; what needs no code still works |
| Updating | both, while the node upgrades itself | nothing; the page comes back by itself (M32.5) |
| This page has closed | dev machine | `mulebox dashboard open` |

A lost connection never covers a queue that was already shown: that stays, marked as old, as today. "This page has closed" is made by the server
itself, with no script of its own, as the app cannot load without the cookie.

As built (M36.7): the app's screens are `web/src/features/screens/`, their causes `web/src/lib/causes.ts`; the servers' own are made by the same
components at build time and sent by `mulebox/dashboard/screens.py` ([interfaces-m2.md](interfaces-m2.md), Screens). There are more
causes than the table has, each by its error code: the relay refused, mulebox not running on the node, this machine revoked, never paired or its trust run
out, a node too old. "Too many wrong codes" as a whole screen is the sign-in's; where a code is asked on a page with data, the
lock is said beside the field, as before. "Off" is `mulebox off`'s mark, seen only in the short time that a dashboard still runs under it.
**Maintenance with a time is not built**: nothing in mulebox closes a page until a set time.

**Relay off, or node not reachable?** The relay's 404 cannot tell: a stopped relay, a node not connected and a token not listed all get it. So
the dev machine's server asks the VPS over ssh whether the relay runs (`away.relay_state`, no sudo). Where the VPS is not known or does
not answer, the screen says "build-1 cannot be reached through the relay" and both reasons, never a guess.

#### A decoy on the VPS

**The relay's address stays as it is**: the web server's own plain 404 for everything, the relay stopped or a wrong token included, so nobody learns
that mulebox is there. mulebox puts no page of its own on the VPS, for errors, maintenance or an update.

**A decoy token** (built). `relay install` makes a device token that no device has and puts it where an intruder looks: `device-backup.json`
in `/var/lib/mulebox-relay`, or in the volume of a relay in Docker, root's alone (mulebox/relay/decoy.py). The gateway keeps its hash beside
the home token and lists it to that relay as it lists a device's (crates/mulebox-gateway/src/decoy.rs, serve/decoys.rs). No program of mulebox's shows
that token, so whoever does most likely took it from the VPS, or holds a copy of its disk. The relay announces it as it does any device; the gateway turns it away before any TLS and the
dashboard has a notice under To answer: when, how often, from which address, and what to do. The relay needed no change.
- **One line for both.** `relay home add` gives the home token and, after another `_`, the hash. Where that line is taken (`relay set`, `relay add`,
  Add a relay) nothing else is asked. A plain home token is taken as before. A gateway older than this refuses the long line, and the VPS says so.
- **A relay installed before.** `relay install` again makes the file and says the hash, each time it runs. The owner gives it once: the relay's three
  dots, Watch for a break-in, or `relay decoy` at the node's terminal. A hash is no secret, but as a request it always takes the 2FA code, the first and the
  same one again too: a job on the node or anybody on the LAN could else set a false one, which silences the alarm while the page says that it
  is on, or raises it. No code: `relay decoy` at the node's terminal, by the gateway's user, who holds the store itself; and the one line, whose
  own code covers it. Until then nothing is said of it but in that menu.
- **One a home.** A relay takes a hash from one home only, and closes the line of the second that lists it, so the file has a token for each home. A
  gateway whose line is closed that way leaves its decoy out until its next start: the alarm never costs the connection. The page then has a notice under To know (`refused`). So has
  a relay whose device list is so long that the decoy would take it over the 64 KiB a relay reads: it is left out before it is sent. `relay
  home remove` drops the home's token with it: its gateway may still list that hash, and the relay would refuse it from the next home.
- **No device.** It is in no table: not in a list, not counted, not to be paired, named or revoked. The relay is told it is called `.backup`, which
  no device can be, as names never begin with a dot. A new home token or address, or a relay removed, takes the hash with it.
- **It gives nothing away.** Without a login on the VPS there is nothing to see: the file is on no address and in no page, only root reads it, and any
  other token gets the same plain 404. Whoever shows the decoy gets the 503 any device gets that the node turns away, and had root there already.
  The plan names the file, never the token, which is made as it is written and is in no log, answer or command.
- **A relay that makes uses up** fills nothing: a number in one small file, written once in 5 seconds at most; a line in the audit log and the journal at
  once, then a minute apart and ever more rarely, down to one an hour, until no use came for an hour. What it says for an address is kept only when it is one.
- **Seen** puts the notice away until the next use. It names the decoy the notice was about (`generation`, a random id made each time a
  decoy is set, the same one again after its relay was removed too, and kept over restarts and the same settings sent again), so one that is late puts nothing of a new decoy's away; without it, as from a page loaded before an upgrade, the gateway refuses and says to load
  the page again. The service writes the uses and the request what was seen of them, each a file of its own, so a use
  between the two is never lost; both outlast a restart. It takes no code, so a job could say it too: the relay's row therefore keeps the number of
  all uses and the last one, whatever was marked seen. The count is never taken for less than what was seen, so an older file of uses put back,
  or a new one, hides none that come after.
- **Gone without a word.** A home token given alone, or an older gateway that writes `relay.json` without what it does not know, takes the hash
  away. The service therefore keeps the address of each relay it watches in a file no older gateway writes or removes (`decoy-watched.json`).
  Where that stands without a hash the page says so under To know (`lost`), and so does `relay set`. Another address is another relay, and a
  relay removed takes the file with it.
- **Root in the relay's folder.** The folder is the relay's user's, so mulebox's root writes there as if that user were hostile (relay/apply.py,
  decoy.py): a new file, its mode set through the open file and not by its path, then renamed; read only through a descriptor that follows no
  link, and only when it is a plain file of root's that nobody else reads; and after a failed install nothing is put back that was not read so.
- **Its limits**: it works only while the relay runs and the node is connected; mulebox's code is public, so a careful intruder knows it and
  leaves it alone, or keeps the relay from telling. Silence proves nothing, and the docs say so. It never locks anything by itself, or
  whoever holds the VPS could shut the owner out with it.

#### Versions

- **The relay's protocol.** `ToHome` refuses unknown fields, so a field added to `hello` would cut off every gateway in use. The end time and a list
  of `features` therefore come with `mulebox-relay-2`, whose readers pass over what they do not know. A gateway offers `mulebox-relay-2,
  mulebox-relay-1`; an older relay already picks 1 out of such a list, and an older gateway offers 1. With 1, "until" is "not known".
- **The relay's words**: an older relay refuses `no end`, and the client says to run `relay install`.
- **The gateway** names `remote-page-v1`, `always-v1` and `relays-v1` in `away_status`, and to a device in the answers to `remote_read` and `relays`. An
  older one refuses these messages by name, before any code is read (allow.rs), and the page says what to upgrade. That is why a compose
  permission is not a field of `submit`: an older gateway strips only `project_code`, and would pass the code on to the node.

#### The order to build in

Each step ships alone, after M36.1, with its docs and its part of the skill.

| Step | Done when | Tests |
| --- | --- | --- |
| **Stage 1: the dev machine's dashboard and the permission links** | | |
| 1. The gateway's `remote_read` and `remote_change`; wrong codes per device | from a phone's hotspot a device reads its own row and allows compose with one code | another device's row; a project off the list; two changes in one; a used code; a lock-out leaves `home` alone and grows; nothing of it reaches the node's user |
| 2. The dev machine's routes and the page from away | on the real page from away, compose allowed and taken back, and another machine revoked | no key, wrong origin; an older gateway said plainly; no code in a log; what `may` does not name is not drawn |
| 3. The error screens in both dashboards | each seen on the real pages; with the relay off the dev machine's page says so, not "not reachable" | each state from what the server answers; the 404 with the relay on, off, and the VPS silent; a queue already shown stays; the closed page with no script |
| 4. The question, its page and link, at home and away (M36.5); the notice at the node | a refused job's command opens the question, one code lets the next run through, and home shows it with Take back | one row for many tries; expiry; decline; an unknown id; no text of the device's |
| **Stage 2: remote access from the dashboard** | | |
| 5. Always connected: gateway, `away on --always`, `no end`, the 404 said rightly | after a restart of the node, and of the relay, the line is back within about a minute | the last word wins; an older store reader stays shut; backoff; 4001; each row of the end-time table |
| 6. The relay switched from the dev machine's page | from away, with the relay off, `dashboard open` opens at once, Start brings the queue, Stop ends it | the VPS silent, no VPS known, no sudo rule, a node that never comes; no key, wrong origin; a host in the body refused; two acts at once |
| 7. `mulebox-relay-2`, the probe, the node's dashboard (M36.2) | turned on and off on the deployed dashboard; a wrong code and a stopped relay said plainly | old and new relay and gateway in all four pairs; a failed step puts the lock back |
| 8. Several relays in the gateway and dashboard | two relays connected at once, one stopped and the other's sessions going on | an older gateway on the new store; tokens told only where used; a lock ends its own sessions |
| 9. Devices learn relays, the client's backup (M36.4) | two dev machines by two relays; the backup takes over | the LAN answering means no relay is dialled; 404, 503, silence, 429; no request sent twice |
| **Stage 3: the VPS** | | |
| 10. The decoy token | the token tried from elsewhere gives one notice at home | it never gets a session; many tries, one notice; a gateway with none set; every other address and token still the plain 404, byte for byte |

Step 6 comes right after always connected: before that a started relay finds the node's lock shut, unless a timed away mode still runs, and only
home opens it, so it would mostly start a relay to which nobody comes. Until then the "relay is off" screen of step 3 names the commands to
run, and step 6 puts the button there.

### Left out

Hole punching (it makes a way into the home network and fails on filtered networks); the
dashboard served from the VPS (a broken-into VPS could serve its own page; the dev machine serves it instead: above); setup and a shell
from away (upgrades from away: M27.20, above); other people's workers. A phone app later must get its code from somewhere
other than the relay.

### Decided (the user, 2026-12-06: all seven as proposed)

1. **No home network for remote jobs**, how: (a) a mulebox egress proxy: the job's network has no
   route out except a small proxy that resolves names itself and refuses private, link-local and
   the node's own addresses; no root, and it can log where jobs connect, but only HTTP(S) and git
   over HTTPS get out; or (b) firewall rules per job network (Docker's `DOCKER-USER` chain): any
   protocol, but root, set once at `mulebox remote setup`, and harder on a Mac. Decided: (a).
2. **The gateway's own system user** needs root once on the coordinator's node to make it.
   Decided: yes, at `mulebox remote setup`. The other way, an isolation floor of `container` for
   every job on that node, LAN jobs too, protects the keys without root but changes every job.
3. **Which projects a device may use**: those it has run at home before, set at pairing;
   a new one needs a 2FA code. Refined by the user on 2026-12-07 (M27.14): the owner picks them
   from the node's projects, in a checklist at a terminal or through their agent, confirmed with
   one 2FA code; a project not on the list, a new one started away included, is added with one
   code from away; a project on the list never asks a code again.
   Built (M27.14, 1.92.0): the gateway's `projects` request reads or sets a device's list
   (projects.rs), a list that adds asking the code; the coordinator adds the node's projects,
   newest first with when and from where (`node_projects`). From away the gateway reads a
   submit's project before anything reaches the node: one not on the list is refused with
   `remote.code_needed`, and with `project_code` in the submit (`mulebox check --code`) the code
   is checked, the project added, and the code taken off the line, so the node never sees it.
   Wrong codes count with pairing's, so one lock-out covers both.

**Setup an agent can drive (M27.15, 1.93.0).** `mulebox remote setup` on the dev machine looks at
every step of Remote access, in order (install.md) over the owner's ssh, as the node's user: the
programs, the relay (from outside, as `relay check` does), the root steps, the entry, the pairing.
The root steps become one script in the node user's `~/.mulebox/upgrade/` with the release's
gateway and upgrader, and one line: the line copies the script into a file of root's and checks
its SHA-256, computed on the dev machine, before running it; the script checks both programs
against the signed manifest, verified on the dev machine (as the upgrader's one-time line does).
So a job, which runs as the node's user and could change the staged files, gets nothing run as
root. The home token is typed into `relay set` and 2FA set up at the terminal; neither passes
through the agent. Each part looks first and does only what is missing. Seen in a throwaway
Ubuntu 24.04 container with systemd, as a fresh node, with the 1.91.0 release's programs: the
line did every part (exit 0), a second run changed no file, and a changed script or gateway
was refused with nothing run or installed and no temporary file left.
4. **2FA secret**: one per owner (one entry in the app), not one per device.
5. **The dashboard from away**: none at first; since M27.22 served by the dev machine to itself (above),
   never by the VPS.
6. **Apple jobs from away**: refused, as a Mac gives no container.
7. **A coordinator on a Mac**: later; M27 targets a Linux coordinator first.

### Done when

On the real node through a real relay, from a network away from home: `check` of a passing and a
failing job, `--detach` and `wait`, `logs`, `cancel` and `fetch` work; a remote job ran in a
container and could not reach the home network; a capture on the VPS shows only ciphertext; a
revoked device is cut off in the middle of a log stream; the relay switched off and a wrong token
both answer 404; away mode ends by itself; and an agent does it all from the skill alone.

## An upgrade you can watch (M32, the user's ask, 2026-12-09)

During `setup pc --when-idle` to 1.95.0 the strip said every node was stopped, the queue showed
no upgrade (only `--queued` makes a row; `--when-idle` has been a bare drain since 0.63.0), and
while it installed the page showed nothing. On 1.96.2 the node stayed held about 2.5 min after
its worker restarted (the Rust programs, the gateway and the client config come after the
restart), and the owner took it for stuck. Asked of Fable and Sol; both agreed: every upgrade is
one tracked row, whichever way it was sent. The page follows the owner's pick, option A of
design-system/upgrade-row-mockup.html (the steps as a waterfall on the card).

- **One row, one installer, on the node.** Both ways send the bundle and put it in line
  through the node's waiter, as `--queued` does today (coordinator/upgrades.py,
  worker/upgrade_wait.py): the installer always runs on the node, under a driver that outlives
  the dev machine and the restart. `--queued` then goes; `--when-idle` stays and follows the row,
  printing its steps and the installer's output as they come, and ends with its exit code. So a
  dev machine that dies mid-way stops nothing, and the drain is used only against a node whose
  mulebox predates queued upgrades. (Sol's review, 2026-12-10: an installer run over ssh from the
  dev machine leaves no one on the node who knows how it ended.) Both stand first in line by
  default, name the jobs they wait for, and can be cancelled until their install starts.
- **Leases.** The waiter asks for its turn every few seconds; a waiting row not asked for in
  TURN_LEASE_S is let go, and `turn` refuses a row past its lease rather than reviving it. Once
  installing, the row is the waiter's until it reports, and recovery after a coordinator restart
  keeps an installing upgrade for its INSTALL_LEASE_S rather than ending it.
- **The ending is never lost.** The waiter writes the installer's result to the node before
  reporting it, and retries `done` until the coordinator acknowledges it; `done` for a row
  already ended the same way answers as before, so a reply lost in a restart is harmless.
- **The same things installed.** The wheel and the services as today; the node's offers found
  by the waiter after the trial while the row still holds the node, so a worker restart for a new
  offer stops no job (built 1.97.0); then the gateway, as a step of the row,
  through its own signed and privileged upgrader (client/gateway_upgrade.py). The gateway
  comes after the trial, so its failure does not undo mulebox: the row ends upgraded, with the
  gateway's failure and its fix said, and a node without the privileged upgrader says the step
  was left out. The gateway's release files are fetched and checked on the dev machine before
  the row exists (client/upgrade_rust.py, built 1.100.0: the signed manifest checked by
  `mulebox-link verify-release`, the gateway and the upgrader against its SHA-256) and travel in
  the bundle's `rust/` folder; the waiter puts the gateway in `~/.mulebox/bin/`, stages the rest
  as setup does and runs the upgrader with `sudo -n`, which checks every byte again
  (worker/upgrade_gateway.py). With no signed release, no gateway service or no upgrader yet,
  the row has no gateway step and setup upgrades the gateway after the row, as before, saying
  the owner's one-time line where it is missing; setup's own run of the upgrader after a row
  that did it only answers "already". So the time held is install, restart, trial and gateway. The dev machine's own `mulebox-link`, client config and first job come after the row
  has ended: they hold no node.
- **Steps.** prepare and send happen on the dev machine before the row exists, so they show in
  its terminal and reach the row as finished steps once it is made. On the node: install,
  restart services, the 60 s trial (only when there is a version to go back to) and programs
  (what the new version offers, found while the row holds the node). The installer marks where
  each starts and ends (`mulebox step: <name> start|end`, only when the waiter sets
  `MULEBOX_STEPS`, so a plain `setup` prints none). The waiter writes each mark to
  `steps.jsonl` beside the bundle (each line synced, worker/upgrade_steps.py) and sends the steps
  so far as `upgrade` action `step`; a send that fails is not retried, as the new version's
  `upgrade-report` sends the whole file again before `done`. The coordinator keeps them in
  `job_steps`, the table of a job's stages (built 1.98.0, in place of a table of their own: no
  schema bump), one row a step keyed by the step's place in `UPGRADE_STEPS`, so a step said again
  replaces itself and never counts twice. Steps are refused once the row has ended. Only the
  node the row is pinned to, or the dev machine that sent it, may send its steps; never a remote
  device (principal.py checks the row as it does for `upgrade`). The gateway is a step after
  the trial when the bundle carries it (built 1.100.0); a gateway step that fails is said on its
  row, and the upgrade itself has passed.
- **The restart.** Before the installer stops the services, the waiter sends the restart step
  as started. The queue's fingerprint includes each upgrade's last step, so the page hears it.
  A page that loses the coordinator while an upgrade card is installing, whether or not it heard
  the restart, keeps the last card, says "restarting, this page reconnects by itself", lets only
  the clock run, and draws no bar or step it has not heard. A worker-only node's upgrade does not
  restart the coordinator, and its card simply goes on.
- **The page across the restart** (M32.5, built 2026-12-10). While the page hears nothing, the
  Jobs box keeps the queue it last heard and says "Not connected", with the time it last heard
  (any event, the server's beats included). An upgrade card of the dashboard's own node says
  "Restarting mulebox, this page reconnects by itself": its bars and steps are drawn at that time,
  its marks stop turning, and only its clock runs (lib/restart.ts). Past four usual restarts of the
  node, and never sooner than two minutes, it says how long there has been no word, with Try now,
  which opens the stream again at once. On a reopening the page reads `/healthz`; a new version, or
  a new build under the same version (the module `/` names, read only after a loss), reloads the
  page, as before not under an open window. The reload carries the queue, its age, the time last
  heard and the scroll position in the tab's sessionStorage (lib/carry.ts, two minutes at most), so
  the new page starts on the last queue rather than an empty box, at the same place and route. A
  page started with nothing carried asks `/api/queue` and `/api/machines` over HTTP at once rather
  than waiting for the stream, and says it is loading the queue meanwhile; a stream snapshot older
  than the one HTTP gave (by the server's `now`) is dropped, so the queue never moves backward. So the first upgrade
  into this version may still show that for a moment: the page open before it reloads the old
  way and carries nothing. A page just reloaded skips its first build check, so it never reloads
  twice in a row; later checks are made as usual, and one whose `/healthz` or `/` fails is tried
  again 5 s later. Each reopening starts its own build check: a late answer to an older one neither
  ends nor decides it. `/healthz` answers are kept in the order asked, a late one never replacing a
  later one. The carry also holds the ended upgrade the page follows, which the queue may
  no longer send. A browser that refuses sessionStorage only loses the carry.
- **Said by the page.** Once the row has ended, a line at the top of the Jobs box, whichever tab
  is open, says how: "Upgraded to X" only after the page itself read the node's answer after the
  row ended, and once the machine list has come, so no node is checked against another's answer.
  The dashboard's own node from `/healthz`, asked after the row ended (stamped when asked, not
  when answered) with `ok` true, read again every 5 s until then, with the machine list over HTTP, as a
  heartbeat moves `last_seen` but sends no event. Another node from the version it reported,
  online: the new version counts from the start of its install, as it may be reported
  just before the row ends and a heartbeat sends no new event; any other answer only once
  reported after the end. Until then it says it is checking; past 3 minutes it says plainly the
  node has not answered as X, with what it last answered, and goes on asking; a node that answers as another version, a failed row ("Not upgraded") and one let go
  at its limit ("Lost contact") each said apart (lib/upgradeEnd.ts). Shown for 15 minutes,
  dismissed per tab; the upgrade it follows is kept by the page, as the queue sends only the
  last 20 finished jobs. In the finished lists an upgrade's word is Upgraded, Not upgraded or Lost
  contact in place of passed, failed or interrupted. Undone is not told from failed yet: the
  coordinator keeps no ending beside the state.
- **Endings.** Upgraded, undone, or lost contact, kept as the row's ending beside its state, so
  older readers still see passed or failed. Upgraded is said only once the node answers with the
  new version and its health check passed, checked by the waiter after the trial; until then the
  card says "Upgrading". Undone comes from the trial's roll-back (M23.7) and keeps the step, the
  service that stopped and the version put back. Lost contact is a lease that ran out, and keeps
  the step last heard.
- **Usual time.** Per node, from that node's last 10 passed upgrades that reported their steps
  (coordinator/upgrade_usual.py, built 1.99.0): the median of each step and of the node's part
  as a whole, from its first step to its last, said with how many it comes from ("usually about
  1m 28s here, from 3 upgrades", once in the terminal as it starts installing, and under the
  card's steps with a tick where each usually ends). Waiting is kept apart, as it depends on the
  jobs ahead, and so are prepare and send, which depend on the dev machine. With none, the card
  and the terminal say so and draw no tick. Never a percentage or a time left.
- **Strip and row.** The strip keeps what the upgrade does to the node, who sent it and why, and
  its safety limit as a clock time called a limit, never a countdown. The row and card carry the
  progress. No sentence is in both.
- **Compatible.** A coordinator before steps refuses the `step` action as unknown; the waiter
  and the dev machine take that as no and go on, and the row ends with the plain `done` as
  before. An older waiter sends no steps: its row shows waiting and installing as before, with
  no waterfall. So the first upgrade to 1.98.0 runs the old waiter and shows only prepare and
  send; the next one shows every step.
- **A waiter that stops.** The waiter holds a lock on its bundle's `waiter.lock` while it runs
  and hands it to the installer and the programs it starts, so the lock is free only once all of
  them have ended (the kernel lets go of it however a process ends). It names its row in
  `waiter.json`, marks its turn in `turn`, and keeps the trial's verdict in `result.json`
  (synced) as soon as it is known, so a waiter stopping in the gateway or programs step after a
  passed trial is still reported passed (worker/upgrade_left.py, built 1.100.0). Once a minute
  the worker takes each bundle's lock and, holding it, settles it: before its turn the bundle
  goes (the row's lease ends the row); a step still open that started less than 4 minutes ago
  waits, as the gateway's upgrader runs under sudo, which closes the lock it was handed;
  otherwise the node's own `upgrade-report` says the result kept, or failed for an install with
  none, and the bundle goes once the coordinator has it, while the lock is still held. A report
  the coordinator refuses (the row's lease has run out) is marked and the bundle kept for a
  person to read. Bundles of waiters before 1.100.0 have no `waiter.json` and are left alone.
- **Staging the gateway.** Each file is written under a name made with `mkstemp` (never
  opened, so no planted link is followed) and renamed into place, and a link at any folder
  under the home on the way is refused. The root upgrader checks every byte against the signed
  manifest again, so the waiter's writes are never trusted on their own.
- **Older coordinators.** One before 1.100.0 refuses a batch of steps holding `gateway`; the
  waiter then says the batch again without it.
- **Not covered.** A coordinator that does not come back: the page keeps its last card and says
  how long it has heard nothing; the node keeps the steps and the result for the next look.

## Pauses say who and why (the user's ask, 2026-12-06)

An agent stopped the whole node to upgrade it (`setup --when-idle`) and the owner saw nothing: no
sign of the stop, of who made it, or why work did not start. A pause now always says who and why.

- **What counts as a pause**, whole-node stops first: a drain of every node for an upgrade, an
  upgrade waiting in line, a hold on a node; then a node draining, a paused project, a paused
  job. `coordinator/pauses.py` lists every one in force, also with nothing waiting behind it.
- **Who**, found by the client itself (`client/actor.py`): the agent from its own environment
  (`AI_AGENT`, a shared convention; `CLAUDE_CODE_SESSION_ID`; Codex's `CODEX_THREAD_ID`;
  `MULEBOX_AGENT` for others) and its session, the dev machine, and the project it was run
  from. No token or other variable is read; every field is kept short and plain. `--by` names
  someone it cannot find. The dashboard records itself and the viewer's address.
- **Why**: `--reason`, required for an agent (its pause holds up the owner's other work),
  optional for a person. An upgrade's reason is its version.
- **Kept** as a note beside the pause in `meta` (`coordinator/pause_notes.py`), so no schema
  change; the note goes with its pause. A repeated drain (`machine drain --wait`, setup renewing
  its drain while it waits) keeps the first note. An older client's pause reads "by someone".
- **Shown**: a waiting job's reason, `mulebox project paused` (`--json`), `machine list`, and
  on the dashboard a notice per pause on every page (in the notices panel since M33.6; a
  whole-node stop, or the pause of the last node that takes jobs, is under Stops work) and
  the full sentence on a waiting row (docs/design-system/pauses/, the owner's pick of Fable's
  option A with B's rows).
- **Compatible**: the queued upgrade carries who in its `client` field, which every node already
  takes; the other notes are extra request fields an older coordinator ignores.

## Turning mulebox off (M36.11, the owner's ask, 2026-12-28)

One command that spares a machine all of mulebox's resources, one that brings it back, one that says
how it stands: `mulebox off [node]`, `mulebox on [node]`, `mulebox status`. In `mulebox/power/`.

- **The mark.** `~/.mulebox/off.json` (common/off_mark.py), one for a machine, from the start of `off` until
  `on` has brought everything back: since when, by whom, why, and `was`, what was on. `was` is written once,
  before anything stops; a second `off` stops what it still finds and never changes the list. Its states
  `turning-off` and `turning-on` count as off, so a run that broke half-way is never taken for on.
  One that cannot be read says off too, and a second `off` keeps it known that the list is lost; `on` then
  starts the services the node's roles need, lifts the pause if `off` made one, and says that runners and
  the icon are the owner's to start. The file and its folder are synced, written and removed alike.
- **While there is a mark, nothing begins**, whoever was told what: the worker claims no job and fetches no
  data, no upgrade gets its turn, and what starts a service or a runner looks for the mark under the lock
  that `off` and `on` hold themselves (`off_mark.changing`). `on` removes it last of all.
- **On is what the owner has on**: enabled or running, so a service that crashed comes back and one its
  owner stopped does not. On a Mac `bootout` alone comes back at the next login; `stop` disables the
  agent as well, and `start` undoes both. So an agent installed and not disabled is on there, loaded or not.
  `on` waits until each service and runner is seen running; one that is enabled and down is started again.
- **Order.** The node's pause, the wait, the worker, the runners, the slices they left, the dashboard, the
  coordinator, then the icon and what a dev machine keeps. `on` brings the icon back last, once the node takes jobs. The containers of a
  failed job kept for a rerun go with the worker, also one whose removal had failed and waited for its next try. Until the first stop, Ctrl-C, a closed
  terminal or a dropped ssh undoes everything; from then on they are ignored, as half stopped is worse,
  and so is output that no one can read any more. An undo that cannot lift the pause keeps the mark and
  says that the node takes no job. An upgrade that installs now refuses `off`, also with `--now`: the queue
  names one that has its turn, and an installer at work is looked for among the processes before the mark
  and again after it, so either `off` sees the installer or the installer sees the mark.
- **GitHub runs** are waited for by what runs here, never by the queue alone: a runner's process, GitHub's
  `Runner.Worker` inside an isolated runner's container (which is up while it only stands by, too; the worker ends those
  as soon as it sees the mark), its reservation, a just-in-time runner until it is through. What cannot be looked at counts as
  not known, and only `--now` goes on. Once the worker is stopped, each isolated runner's containers are looked for
  by their label, whatever the worker wrote down, and must be seen gone, or the step failed; the slot of the run
  it cut is then released as interrupted, as the stopped worker no longer can. A runner that listens and has no run is stopped at once, as it could
  take one during the wait. A run that a runner of this node took just before gets its slot past the line
  (`off.leaving`), else both would wait for ever.
- **The pause is the node's own** (`machine` with `off: true`): a worker's key may send it for itself alone;
  it never replaces its owner's pause and lifts only its own; an owner's pause meanwhile takes it over, and
  stays. The mark says `paused` before the coordinator is asked, so one whose answer was lost is lifted
  too, and a second `off` asks again. Where the coordinator cannot be told (out
  of reach, older, or a node in another place, whose key may only fetch jobs) the mark says `untold`, and
  what runs is what the worker itself writes down (worker/agent_off.py).
- **The queue's machine.** Requests are answered by a process of their own over ssh, service or not, so a job
  sent to a coordinator that is off would be taken and never run. `coordinator/off.py` refuses what
  would only wait (a submit, a hold, an upgrade) with `node.off` and gives no node a job, nor a hold that waits its turn; reads, `cancel` and the
  results of other nodes' jobs go on. A GitHub run on another node is refused its slot too, and its hook
  waits and asks again, as for a coordinator out of reach (a hook before this version fails the GitHub
  job). From away the entry is the coordinator's service, which is gone, so
  all is `remote.entry_down`, whose fix names `mulebox on`. Until then, and while another node is off, a device from
  away hears that mulebox is off and since when, never by whom or why, in replies and refusals alike (remote_views.py).
- **A dev machine** ends only what is proven mulebox's and this user's: the held session by its socket, which it
  watches; the page from away by its own secret; `dashboard open` by what Ctrl-C sends, only when it runs
  this installation's own program and still does at that moment. A command that
  follows a job is named and left, as its result would be lost. Reads through the relay hold no
  session while it is off.
- **Upgrades are refused**, before anything is built or changed (client/setup.py, install.sh, `service install`,
  `restart`). The other choice, upgrading and leaving it off, would skip the first minute's trial
  that proves an upgrade.
- **Root's services stay**: `mulebox-slices` and `mulebox-gateway` need a password and use a few MB. Away mode
  stays as its owner set it, and `off` says so.
- **From a dev machine** the same command runs there over the owner's ssh, with who asked (`--told`), never
  through the relay: what could turn a home node off from outside is not worth its risk. It holds the
  far side's stdin open; closed, the far side stops waiting.
- **`status` with no job** gives an answer within 14 s whatever does not reply, on a node as on a dev machine: all
  parts are asked at once under one deadline, and one that is late shows as unknown. Exit 0: a node out of reach is
  a fact, not an error. Its `--json` is described in power/status.py; keys are added, never changed.

## Docker mirrors (M16.17, the owner's ask, 2026-12-19)

Some projects need their images from a mirror when Docker Hub is slow or out of reach from the
node. The owner keeps one list for every node, and a project may have its own (the owner's
words: "one big docker mirror for all the mulebox nodes, but each project could use its own").

**Why not Docker's own setting.** `registry-mirrors` in Docker's `daemon.json` covers Docker
Hub only, always tries the mirrors before Hub (never Hub first), applies to every project alike,
and lives in a root-owned file mulebox never writes (AGENTS.md, rule 7). So mulebox pulls a
job's images itself, in the order kept on the coordinator.

**The lists.** On the coordinator, beside the gate mode (coordinator/image_sources.py, schema
51): one list for every node (`project` ""), Docker Hub alone (`docker.io`) until someone changes
it, and optionally one per project. A source is `docker.io` or a mirror's `host[:port][/path]`,
https only, at most 10, each once (common/image_sources.py). A job's order is its project's list,
then the node's entries the project's does not name: a project that wants Docker Hub before its
own mirror names `docker.io` first. Kept on the coordinator, not in `.mulebox.yml`, so one place
holds both, the dashboard and agents edit them alike, and a project changes mirrors with no
commit.

**Who.** The owner from the dashboard or the CLI, and an agent on a dev machine (its LAN device
key), the owner's decision: agents must be able to change it too. A device from away may not
(principal.py). Every change is kept with who made it and from where (`image_source_changes`).
The skill has an agent change it on the user's word, or after proposing it for a failing pull.

**How it reaches a job.** A claimed job carries `image_sources`, its order, only when that is not
Docker Hub alone; a worker before 1.148.0 ignores it and pulls as before, and a coordinator
before it sends none. No protocol version: an added field, as the design's rule for features.

**The pull.** Lines at the start of the job's script (worker/image_pull.py), so the time is the
job's, in its log, and a cancel stops it: for each image the job will need and the node lacks,
`docker pull` from each source in turn; a mirror's copy is tagged with the name the job used and
its mirror name taken off, so Compose and builds find it on the node and ask no registry. One
line in the log says where each came from; an image no source has fails the job there, naming
the sources tried. Two jobs pulling one image at once each tag it, and a tag or untag finding the
other's done is no error. With Docker Hub alone there are no lines: nothing changes for a node
without mirrors.

Images downloaded while the job waits in line are pulled the same way, by the download's own script;
its lines on where each came from are kept and written into the job's log when it starts. A pull that
no source could serve while one was out of reach ends the job as never started (exit 5,
`images.unreachable`), unless Docker Hub itself said there is no such image, which the project must fix.

**What is pulled this way.** A compose job's service images (those it does not build); the
`FROM` images of its builds, read from each Dockerfile inside the checkout (never outside it, nor
a remote context) or `dockerfile_inline`, with `ARG` defaults and `build.args`, stages and
`scratch` left out, nothing after a `target` (worker/dockerfile_from.py), as BuildKit in Docker
uses an image the node has for `FROM` without asking a registry (seen with the runner image,
M23.15); an isolated job's project image, and the base of mulebox's own job image when it is
built. A job sent from away pulls only from mirrors whose every address is public, as for the
registries it names (compose_walled.py); one left out is said in its log.

**What is not.** An image of another registry (`ghcr.io/...`): a mirror of Docker Hub does not
serve it. An image pinned by digest: a mirror's copy cannot be named as it, so it comes from
Docker Hub (and the digest is what makes a pin safe anyway). Pulls a job's own command makes
(`docker pull`, `docker run` in a script) and those of a GitHub workflow (`container:`,
`services:`): mulebox does not see them. The isolated runners' base image (GitHub's registry). A
mirror that needs a login uses the node's own `docker login`; mulebox keeps no registry secret.

**Trust.** A mirror serves what it likes for a tag, as Docker Hub does; the owner chooses the
mirrors. A project that must have exactly one image pins its digest, which no mirror can bend.

**The dashboard.** A category of the Settings window (the owner's pick B of
design-system/m16/mirrors.html): every node's list and each project's own, drag to reorder, add
by address and remove, a change on Save, through the same request. A change from the dashboard
carries `base`, the list it was made from, and the coordinator refuses it when the list changed
since (an agent's or a terminal's change meanwhile), so it is never overwritten unseen; the CLI
sends none and changes the list as it is.

**What each source gave (M33.20).** The script prints a mark before and after each try (worker/image_pull.py); the
node's log reader takes the marks out, and from what Docker said between them reads the bytes of the layers and why a try
failed: the source did not have the image, was out of reach (a rate limit counts as that), refused, or something else
(worker/pull_tally.py). A mark names its job, so a log that another job prints counts nothing. The tries of a download in line go to its job. A job's result carries them (`pulls`), and the
coordinator keeps one row a try (coordinator/image_tries.py, schema 58). `mulebox stats` and the Docker images tab of
Statistics (the owner's pick A of design-system/m33/mirror-stats.html, in a tab of its own) give each source in the order
asked: how much, images served, speed, and what it passed on. The amounts are a lower bound, as Compose does not print a
layer's last piece, and the time includes unpacking. Not counted: with Docker Hub alone nothing (images are then not
tried one by one), images of other registries, GitHub runs, and a download in line whose job never started.

## The light place (M16.18)

Some jobs hold a slot for many minutes and use almost no cores (shell tests, a scan, a script that
waits), so heavy jobs wait while the node idles. The owner's design: the slots for jobs that need
cores, the quick place for jobs of seconds, and one light place for jobs that use less than one
core, however long they take. The two places stay apart, or an 8-minute light job would shut the
quick ones out.

**Who decides.** mulebox does, by itself, on every node that can have the place (the owner,
2026-12-24: users give everything to agents, so nobody should have to name a job; before 1.178.0
the place was off and the owner named jobs). A person only makes exceptions: a node without the
place, or a job that always takes a slot, an agent job by project and name, a GitHub job by its
workflow too. Light is a job whose last 5
passed runs with the same command were each measured whole (common/usage.py, `whole`) and each
averaged under 1 core over the time measured (coordinator/light_runs.py). The average, not the
busiest 10 s: judged by its peaks no real job was light (replayed 2026-12-24), while runs of 7 to
25 minutes at 0.04 to 0.7 cores held slots with others waiting. A run where Docker worked
out of sight is never light: asleep to the meter, it may keep every core busy.

**The place** (coordinator/light_place.py). One job per node, beside its slots, tried before them,
so a slot a light job does not need stays free. In every order mode, in line order among the light
rows. The most its last runs held must fit in the node's really free memory, and that much is kept
from sized jobs while it runs; its cores count for nothing. Not on a node with a hold, beside a
boosted job, while room is kept there for a big job, on a node without job slices, or for a job
that is itself boosted (it gets a slot and the cores). Not on a node in another place. An upgrade
and a hold wait for it like for any job.

**A run that turns heavy** is never stopped. With each heartbeat its CPU time is held against what
one core would give over its usual length (at least a minute): past that no average can come out
light, so it leaves the place and counts as a slot from then on, as does one Docker is seen
working for. The node may then be one over its slots until a job ends; nothing new starts
meanwhile, in no place either, and the light place stays its own until it ends. A GitHub run whose
meter started again (its supervisor restarted) keeps what it had used. The worker goes on counting it beside its slots, so the coordinator takes it off the
free slots the worker names (`turned`), and offers the place to no other until it ended.

**What is kept.** Two values in `meta` (coordinator/light_state.py): the choices with the last 20
changes and who made each (`light_exceptions`), and who is in a place. No schema change: a coordinator put back by a
failed upgrade reads its store as before and simply has no light place.

**Messages.** `light` reads and changes the choices (coordinator/light_api.py; `mulebox light`, the
dashboard's Settings). A coordinator with the place on says `light_place: true` in a claim's and a
heartbeat's reply; the worker then claims with `light_place: true` also when its slots are full
(worker/agent_place.py), and a job given there comes with `place: light`. An older worker never
asks and an older coordinator never offers. A GitHub run needs no part of the worker's: its grant
takes the place. `light` (`light`, `code`, `text`) on a light job says that it runs there, what it
waits for, or why it counts as a slot after all (coordinator/light_words.py), and a waiting light job's start estimate
is when the place comes free, as it holds no slot (coordinator/estimate_light.py).

## Downloads while a job waits in line (M16.22, the owner's ask, 2026-12-26)

On 2026-12-26 two jobs held both slots of the real node for 50 minutes while each only downloaded over a slow
line, with nine jobs waiting. The owner's design: a job downloads while it waits in line and takes a slot
when it is ready, so a slot is for work.

**The rules (the owner's).**
- As many jobs work as the node has slots. A download never takes one, and no job leaves its slot to download.
- Two jobs of a node's line download at a time, the first in line that need it. The owner can change the number
  (`downloads`, a node setting). It counts only what downloads now: a job that is done is ready, keeps its
  place, and the next one starts to download, however many are ready.
- A free slot goes to the first job in line that is ready. A job with nothing to download is ready at once, and
  passes the ones ahead of it that still download; those keep their place in line.
- With a slot free and nothing else ready, a job still downloading goes on until it is done, then starts.

**What is downloaded ahead.**
1. By itself: the images of the job's compose project that the node lacks, and the `FROM` images of its builds, from
   the job's sources (Docker mirrors). Nothing is built, created or started.
2. The project's own step: `download:` in `.mulebox.yml`, top level or on a job, one command such as
   `bash scripts/browser-libraries.sh`. mulebox cannot see a download inside a job's command, and those were the
   50 minutes. It runs with at most one core, with the job's files in a folder of its own, its package caches
   and environment, and no services; what it leaves in the caches is what the job finds. It must be safe to run
   twice. In the slot it runs once more before `install`, only when it did not pass ahead.

Decided against: any project command run early without being named (it may start services or work); starting the
job's script and freezing it when it begins to work (its containers and connections do not freeze with it);
a job that leaves its slot while it is quiet (built as 1.199.0 on a branch, never merged: only one of two
downloading jobs could leave, and more jobs than slots could work at once).

**A compose job may lack nothing.** The node must read its files to know. While the download places are taken it
looks at two more jobs at a time, first in line first: one with every image is ready at once, one that lacks some
waits for its turn. A `download:` step cannot be looked at, only run, so such a job always takes a turn.

**How far it is.** Images are counted as they come, from Docker Hub or a mirror: Compose pulls them in both cases, as
`docker pull` gives no amounts without a terminal (M16.25). A project's own step counts when its tool prints
amounts mulebox knows; one that does not says that it goes on, what it printed last and how long ago. The row on an
open page moves in steps, as a running card's download does.

**When it goes wrong.** A download that fails, prints nothing for 5 minutes while the node receives next to nothing, or
prints nothing for 30 minutes whatever the node receives, is tried once more; after that the
job is ready as it is, and the download runs in its slot as before, where its error is the job's own. Cancel
stops it; a pause or a hold on the project stops it and it starts again later. A worker or coordinator that
restarts forgets what was downloading and asks again: images already there cost nothing. None starts while the
node's disk is low.

**Isolated jobs** (sent from away, `isolation:`, or a node where every job is isolated) are ready at once too: nothing of
theirs runs outside their container, so they download in their slot. On a Mac the one-core cap does not hold, as
macOS has none. The step's failure in the slot ends nothing: what follows fetches what it lacks itself.

**GitHub runs** are ready at once: GitHub gives a run's steps only when it starts, so nothing can be fetched ahead.
Kept packages help there (`mulebox guide downloads`).

**Where it is kept.** The job stays `queued`; `meta` holds, per job and node, the state (`checking`, `downloading`,
`ready`, `failed`), since when and the tries (coordinator/ahead.py), and the step itself is `jobs.download` (schema 56). A claim skips a job that downloads. The worker asks for
downloads in a message of its own, beside its loop, and only after a claim's reply offered them; an older worker or
coordinator never does, and its jobs download in their slot as before. The node uses the job's own folder and a unit
`mulebox-job-<id>-ahead` (worker/agent_ahead.py), gone before the job is ready; a restart finds and stops both. Ready is said of one node; another node with a
free slot may take the job and download there.

**What is seen.** The line says "downloading, moves to a slot when ready" with how much of how much, or "ready". The
start of a job that downloads is said as "when ready", as nobody knows when a download ends. The
contract and `mulebox guide downloads` tell agents to name the step (the owner, 2026-12-26), and a job whose log
shows a download of 2 minutes or more in its slot says so there, naming `download:`.

## Data a project keeps fresh (M16.23, the owner's ask, 2026-12-26)

A security scanner's list of vulnerabilities was on the node, and still a CI run downloaded it each time it was a
day old, over a slow line, for 10 minutes, and failed when that broke. The scanner fetches when it finds its list
old, so some run always pays. The owner: mulebox handles it, by the project's own settings, written there by
its agent; no timer made by hand on a node; and retiring the project retires this too.

**The setting.** `data:` of `.mulebox.yml` (common/data_config.py): per name a `fetch` command that writes into
`$MULEBOX_DATA_DIR`, `every`, and `max_age`, 4 times `every` by default. A download that must happen before one job
is `download:`; packages of a lockfile are a package cache; this is for what changes by itself.

**How the node hears of it.** `mulebox data path <name>`, which a job's script or a GitHub run asks in its
checkout, reads the setting there and registers it, then prints the newest copy's folder. So nothing goes
through the queue or the coordinator, a CI run and a job work the same, and only what runs really use is fetched. The first run
has no copy and fetches it there, as does one whose copy is over `max_age`; if that fails it exits 1 rather than hand out
old data, as a scan passing on an old list is worse than a red one.

**Where it lies.** `<cache>/packages/<project>/data/<name>@<hash of the command>/` (worker/data_store.py): the
setting, when a run last asked, the last failure and whole copies. The schedule is these files, so whatever removes
the project's caches ends it: retiring it, `project reset --caches`, `cache clear`. Storage counts it with
the project's caches. The hash gives a changed command a copy of its own, so a corrected one never serves what
the wrong one fetched, and two branches with different ones do not undo each other. What no run asked for in
14 days goes, in 2 days once another command took its name. A retired project whose GitHub runs go on asks again, and
is then kept fresh again until they stop.

**A fetch** (worker/data_fetch.py) writes into an empty folder, which becomes the newest copy with one rename after the
command passed, wrote something, and its files are on the disk. A failed one, one cut off and a power cut leave the copy
before in use. A copy stays 4 hours after a newer one came, so a run still reading it is not disturbed; `every` is an
hour at least, which bounds how many there are. After a failure the next try is
10 minutes later, then twice that, at most 2 hours. A lock per entry: a second asker waits and takes the first's copy.

**When** (worker/agent_data.py). One at a time on a node, in a unit of its own with one core, no slot, when no job or
GitHub run is on it; an hour past its time it runs beside them, as a busy node may never be quiet. At most 2 hours;
30 minutes inside a run. Not while the node rests or removes folders, and an order that removes a project's files stops
a running fetch first.

**Safety.** The command comes from the project and runs on the node as its user, as the project's jobs and GitHub
runs there already do. Isolated jobs and runners, those sent from away among them, cannot name one: they reach neither the
node's `mulebox` nor this folder, only the caches of single tools inside it. A node where every job is isolated
fetches nothing. The command gets the node's `job_env` and no secret of a run.

**What the owner sees and does.** A node says what it keeps with every claim and heartbeat (`fresh_data`,
common/fresh_data.py), and the coordinator keeps the last word on the worker's row, so a node that is away shows as last
heard; the dashboard gets it with the machines it hears of anyway. Two things are the owner's (the `data` request,
coordinator/fresh_data.py). Fetch now goes to one node, once, beside its jobs, and is dropped if the node does not take it in 2
minutes. The switch turns a project's name off on every node: no node fetches it by itself, the copy serves until it is
too old, and then a run that asks fetches it itself. It comes with every reply, a worker starts no fetch before it has heard it, a change is
kept in the settings history, and retiring the project takes it away. The command and its times stay the project's. Both are in Settings, Fresh data
(web/src/features/fresh/): by project, each entry with a line per node.

A run that fetches says every 30 s that it goes on, as a quiet download otherwise reads as a stuck job (seen 2026-12-26,
Trivy, which also gives up after 5 minutes by itself: the guide's examples give it `--timeout 1h`).

**Not built.** Isolated runners reading a copy.

## Pushed, not asked (M27.24, the owner's ask, 2026-12-26)

The queue, the machines and the graphs came on one open stream; everything else a page showed it asked for
again and again: an open job every 5 s, another machine's graphs every 2 s, Settings nine questions and one
more per node every 5 s, Statistics, Usage and Storage each minute. Now a page asks once, by saying what it
shows, and is told on the stream it has open anyway. A second stream per view was not chosen: over plain HTTP a browser opens
six connections to a host, in all its tabs together.

**How.** `/api/events` begins with `hello`, whose key names that one stream. The page sends the key with the
addresses it shows (`POST /api/watched`) when they change, and none while it is hidden. The server
(dashboard/watched.py) reads each address by the handler of its own GET, at the pace pages asked at before, on the node
itself, and sends the answer (`told`) only when it changed. So an answer has one shape and one place in the code, a
view keeps its way of reading it (web/src/lib/watched.ts hands `getJson` what was told), and a read costs the
node no more than a question did. Of a graph only the new readings go. A running job's times move, so it is told at each read.

**What may be watched** is a fixed list of read-only addresses. The key gives nothing by itself: the request passes the same
address range and sign-in as every other, and a sign-in that ends stops the reads and closes the stream.

**What the page read by itself.** The server tells only what changed since it last told, so it must know when the page has
something else: after a change the page made, a read of its own (also one begun while the stream was away that ends late), or new
readings of a graph it has not got, the page names the address in `again`, and is told it whole, changed or not. After a read that
failed it does so for all it shows, 5 s apart at most. A viewer too slow for its stream has its reads stopped.

**When there is no such stream** (a page served by the dev machine away from home, or a stream that is lost) a view
asks as before. Told nothing 5 s after it opened, a view asks once.

**Still asked.** With several nodes the Usage page reads each node's part when its summary changed; `/healthz` each minute only while the stream is away or an upgrade is being checked; GitHub every 10 s, as
it cannot reach a node at home.

## Whether the node reaches the internet (M33.16, the owner's ask, 2026-12-20)

Jobs download a lot (images, packages, browsers); when the node loses the internet they fail in
ways that look like the project's fault. The node says whether it reaches the internet, in the
dashboard's header on every page, in `mulebox status`, `machine list` and `doctor`.

**The check.** The worker itself, beside its loop (worker/internet.py, on background.py's
threads), so no job waits for it: every 30 s a TLS handshake with each host jobs depend on, all
at once, each within one deadline of 5 s for the name lookup, every address and the handshake
together (worker/internet_probe.py). The lookup has no timeout of its own, so each probe runs on
a daemon thread and the round waits for none past the deadline: a probe still going counts as no
answer, and nothing holds up the loop or the worker's shutdown. The hosts: `registry-1.docker.io` (Docker Hub), `pypi.org`,
`registry.npmjs.org`, `github.com`, and the first mirror of the node's Docker mirrors when it
has one (M16.17), which the coordinator names in its replies (`probe_mirror`). A handshake rather
than a bare connection, as a captive portal or a broken proxy accepts connections it cannot
finish; rather than an HTTPS request, as it needs no path that a registry may move, and costs a
few kilobytes a round. Seen from a dev machine: about 0.5 s a round, a name that does not resolve
answered at once, a silent address after the 5 s.

**Without flapping.** A host turns out only after two failed rounds in a row, since the first
failure, and back after one answer; so one lost packet never says "no internet". After a round
in which a host failed the next comes 10 s later, not 30, so a loss right after a good round
shows within about 40 s, never past a minute. A round that broke counts for nothing: the last
report keeps its own time and turns stale rather than reading as fresh. A partial outage keeps
its start while it stays partial, though the host that failed first comes back. The node's state: connected (every host answers), out (none does),
partly (some do: Docker Hub out with GitHub fine is the case mirrors exist for), unknown (no
answer yet). Check now on the dashboard is an ask of its own (`check-internet`, handed to the
worker once as `internet_check`, kept per worker like the health checks' ask), as a health round
can withhold capabilities or start a cleanup; `mulebox machine check` starts a round too. The
report's `answers` counts asks answered by a round that started after them, and `boot` tells a
worker started again, so the page takes neither a round already under way nor a restart for the
answer.

**The report.** `internet` beside `health` in every claim and heartbeat (common/internet.py), so
it stays fresh while the node is busy and claims nothing; absent before the first round. The
coordinator keeps the last on the worker's row (`workers.internet`, schema 52) and reads one
older than 90 s as unknown, never as connected (a stuck check, a node gone quiet). A worker
before 1.150 sends nothing: unknown; a claim or a job's heartbeat without the field drops what
was kept, so a worker put back to an older version under the same name leaves no old report (a
runner supervisor's heartbeat, which never carries it, changes nothing). A coordinator before it ignores the field and sends no
`probe_mirror`, so its workers check the four hosts. No protocol version: added fields, as the
rule for features says.

**Several nodes.** The header's mark sums the online nodes: red only when every online node is
known to reach nothing (a node not known may reach it), amber for anything between, naming the node when it is one; an offline node is not counted, as
Machines already says it is offline. The design: design-system.md, the header's marks.

**What it is not.** Not a speed test, and not a check of a project's own registries (`mulebox
doctor` tries those, M13.8). It says nothing about the dev machine's own connection, or the
relay's (the route mark, M27.10).

## mulebox in the desktop's bar (M31, design note 2026-12-24)

The queue's state on the dev machine without opening the dashboard: an icon in the macOS menu
bar and in a Linux tray, a text module for Waybar. Optional, off until asked for. One command,
`mulebox status --bar`, gives the facts over the route the CLI already has (SSH at home, the relay
away); each desktop gets the thinnest piece that shows them. No new port, no secret outside the
CLI. Mockups: design-system/m31/bar.html.
Picked 2026-12-24 (the owner): Fable's, icon B (the head itself is the state), menu A (one flat
native menu) and Waybar A (marks and counts), with the smaller points as drawn: "pause" pauses a
node, unreachable wins over a waiting failure, opening the menu marks its failures seen (until 1.208.0), and the
filled head means anyone's jobs. The icon and the menu were drawn again on 2026-12-25 after the owner
used them (option B of design-system/m31/tray-2.html): below.

**States, and which wins.** The icon shows one; the menu says the rest. First that holds:

1. `unreachable`: no word from the node, at home or through the relay, for 45 seconds, and a try that failed
   (M31.12; before 1.206.0 three tries in a row, which took about 4 minutes). A shorter break, such as a restart of
   the node's service, changes nothing. After a sleep it is three tries, about 10 seconds. Not a failure of a job. The last facts are kept and shown as old ("As it was at 14:02").
2. `needs_you`: a job sent from this dev machine failed since it was last seen, an agent's ask
   waits for the owner, or a node or project is paused.
3. `running`: at least one job is running or waiting, whoever sent it.
4. `idle`: nothing is running or waiting.

Old facts are shown as old, never as a failure: a missed refresh keeps the icon and
say so at the top of the menu; the needs-you mark is never used for a lost connection. The icon
does not spin, pulse or blink; a change is one swap.

**The icon** is the logo picked in the dashboard's settings (`logo` in the object, a to e; the mule head
where none is known), so the browser's tab and the bar show the same mark. All five say the four states
in one way: idle is the logo faint, running the logo solid, needs you the logo with a dot at its upper
right, unreachable the faint logo struck through. A macOS template image and a Linux symbolic icon have no
colour of their own, only opacity. Faint is half: at the mockup's 0.4 a 16 px logo is lost on a light bar,
at 0.6 it is hard to tell from the solid one. The drawings come from web/src/lib/logos.ts alone: `tools/tray_icons.py`
writes the SVG files of assets/tray/ and client/tray_mac/logos.js, and a test fails when a logo
changed and they were not made again.

**Paused and off** (the owner, 2026-12-29: "should it show that the node is off or on?", "if it is paused should it not
show a pause icon?"; client/bar/standing.py). Two bars in the dot's place, and the faint logo with a power switch's sign there. They
are `look` in the object, beside `state`, which keeps its four words, as a Mac icon from before throws away a line whose state it
does not know. So an older icon draws the dot (from away the struck logo) with the new rows, and a newer icon shows an older feed as before.
- *Paused* only when no node is left that could start a job. One node of several, or a project, keeps the dot, as work goes on.
- *An ask wins over a pause*: an agent stands still until the owner answers, while a pause was meant. The menu has both.
- *Off wins over all* while the node with the queue is off, as its dashboard, where an ask is answered, is off too.
- While `mulebox off` waits, or `mulebox on` is at work, it is `paused`: nothing starts, and the row says which it is.
- *How it is known.* At home the queue is answered over ssh by a process of its own, services or not, and says `off`; the stream
  looks at the mark each second. From away the entry is one of the services: `remote.entry_down` after the node was heard turning
  off is `off`; alone it is `unreachable`, and `why` says that it may be off. A device from away hears neither who nor why.
- *Rows*: the node and how it stands, then who and why, then the way back, each on its own line, so none cuts off another.
  "Resume" is not offered for a node that is off: it would lift the pause and start nothing.
  While nothing can start, no waiting job has a start time, whatever the node reckoned.
- *Drawn and left*: a faint logo with bars (as good as idle at a glance, though jobs may still run), bars at the lower right (they cover
  most of a logo), the logo as an outline (lost at 16 px on two of them), a hollow dot (says nothing by itself).

**The relay has a mark, not a state** (M31.13, the owner's ask, 2026-12-28; Astra's drawing): a small chevron at the lower left, clear of
the dot and the arrow, on every state but `unreachable`, solid also on the faint logo. It is `route.via` of the feed, which is the way the
last answer came, never one being tried: while connecting or changing over the icon stays as it was. There is no look of its own for "the
relay is lost", as then home does not answer either: that is `unreachable`, and `why` says whether away mode is off, the relay
silent or refusing. An older tray leaves the mark out and shows the state as before. The tooltip says "through the relay", the
menu one grey line under History, with until when, so its top stays with what runs.

**How many run** can be a small number beside the icon, "2", "3", "9+" from ten, when more than one job
runs anywhere, and nothing for one job or none. It is off by default (the owner, 2026-12-25) and shows only when
`show_count` in the node's reply is true; missing, null or false is no number. That is decided in one place
(client/bar/words.py): the trays get `label`, ready to draw or empty, and hold no rule of their own. Needs you and unreachable show no
number: there the logo's own state is what matters. The desktop draws it as text: `XAyatanaLabel` in GNOME and others
that know it, the status item's title on macOS. Plasma draws no such label; there it is in the tooltip
and the menu. It is never squeezed into the 16 px logo.

**No progress of jobs in the icon** (the owner, 2026-12-25). An icon that fills up and a ring round it were drawn and
turned down, as one fill cannot say how several jobs do. **An upgrade is the exception** (the owner, the same
day): it runs alone on its node, so one amount says it all. While one runs the logo has an arrow up in the dot's place
and fills from below, faint above, in eighths of its usual time and never whole. `upgrade` in the object, with `--menu`,
is how many eighths, null for none; the state stays `running`, so needs you and unreachable win and an older tray
shows a running icon. The tooltip says "Upgrading build-1 to 1.194.0", its row "upgrade of build-1 to 1.194.0, about 1m left".

**A small picture at a row's end** says how that row's job does (client/bar/pictures.py), beside words that say the
same. The owner first turned these down and, after seeing the plain menu on the node the same day, asked for option B
as drawn, the same on every desktop. An open ring is an estimate from the usual time, in eighths, and never closes; a
filled pie is a count the job reported, full only from a runner's own total; a dashed ring is neither. A clock is
for what waits, a check, a cross or a slash (cancelled, lost) for a result. A node that does not answer has none:
a picture would claim to know.
What a row does has a grey one too, one drawing for one thing (open, cancel, pause, resume, hide), as the owner
asked on 2026-12-25; GNOME draws its own arrow, and no picture, on a row with a submenu. `tools/tray_icons.py` draws them for Linux (assets/tray/rows) and macOS (client/tray_mac/icons.js), and a test holds the
lists together. While a menu is open a picture changes in place, like the words.

**How fresh.** At home a node that announces `queue-watch` streams: the CLI holds one connection, and a
change arrives within a second or two (coordinator/queue_watch.py). Through the relay too, since M27.22.
Against an older node or gateway the CLI asks: every 5 s while anything runs or waits, every 30 s when idle. After a failed try the next comes in 30 s; when the
facts are from before a sleep or an earlier run, the first retries come after 5 s, so they do not
linger. After a sleep, and when `--follow` starts, the facts are said as old at once, before the node is asked
again. Two bars on one dev machine share what they hear, and neither asks sooner for it.

**The panel** (the owner, 2026-12-25, reversing "no GNOME Shell extension of mulebox's own"). A tray's menu
draws rows of text and no more; the owner wanted columns and the three actions as small buttons side by side.
Astra's design, picked: [panel.png](design-system/m31/panel.png), 336 px wide. A window of our own under the icon was tried
first: Wayland lets no program place one, and Ubuntu's tray says no single left click to an icon without a menu.
- *GNOME*: `client/tray_gnome/`, an extension of the Shell that only draws. `mulebox-tray` stays the one that reads the
  feed, holds an open menu's rows and does what a click asks; the panel asks it over the session bus (bus/panel.rs: `Show`,
  `Click`, `Opened`, `Closed`, the signal `Changed`), with the same row numbers as the menu. The panel owns the bus name
  `io.github.typerhack.mulebox.Panel` while it is there. The program then closes the icon's own bus connection, which
  takes the icon out of any tray, and makes it again once the name is gone: a GNOME the panel is not made for, an
  error in it, or the owner turning it off each end in the plain menu, never in nothing.
- *macOS*: the same in the native menu: attributed titles in columns, and one item whose view holds the buttons.
  For VoiceOver, Full Keyboard Access or a menu opened by a key the buttons are plain rows, as no key reaches a view in a menu.
- *KDE, Xfce and the others*: the plain menu.
- A list a button opens is under the buttons, so nothing above moves. A row says its columns in `name`, `detail` and
  `said` beside `text`, and which button it is in `role` (`board`, `cancel`, `more`); a tray that knows none draws `text`.
- `tray install` puts the extension there and turns it on once (tray_gnome.py); GNOME reads a new one at the next
  login only, which `tray status` says. An upgrade brings its files along, drawn from the next login on.

**The menu** is a native one (AppKit, StatusNotifierItem with dbusmenu): rows of plain text, greyed rows,
separators, submenus; no second column, bars or buttons. It is short, as it is opened for one look: today's
state, not a list of everything known. In order:

1. An agent's ask and a pause, when there is one. Never a failure (the owner, 2026-12-28: they filled the top, "and 12
   more", when the menu is opened to see what runs): those are under History, and a failure nobody saw does not
   take the icon either, which goes on saying running or idle (status.for_icon). Waybar and notifications still tell of them.
2. The running jobs, this machine's first, at most 4 and then "and N more". Each says how far it is: "check on
   main, about 5m left" from its usual time; "test on fix-login, 44%, about 2m left" when the job also reports how many
   of its tests are done (never 100% when the total is its last pass's); "lint on main, 40s so far" with no usual time. So
   every row says a time (the owner, 2026-12-25: some said a percentage and others minutes). Then "3 waiting, the next
   starts in about 5m", whose own rows are the waiting jobs in the line's order, at most 8, each with when it starts (the
   owner's ask, the same day), and a node that is offline while something waits. With nothing running or
   waiting the row says "Idle".
   Separators set History apart from the jobs and the action buttons. Its `history` role selects
   the Lucide history clock on Mac and Linux. The feed sends `ellipsis` so older Linux readers
   can still open the list (they disable rows with unfamiliar pictures).
   "History" opens the newest five passes and failures among the results in `mine`, even during a run.
   Each says how long ago it ended. Its `role: "history"` gives it a button of its own in an older GNOME
   panel, separate from its one waiting list. Older Mac icons distinguish it from
   waiting by its picture. On macOS its list and the waiting jobs' open inside the menu, right under their row,
   by a click, and close by the next (tray_mac/folds.js), as on GNOME: as submenus of macOS's own the owner's
   click opened nothing (2026-12-28). For VoiceOver and the keyboard they are still submenus, which do open there.
3. "Open the dashboard", "Cancel a job", "More" (pause or resume a node or project, turn the icon off).

A job is named without its project; the project is added only where two rows would read the same. A job's
row opens its page. Unreachable, the top says "No connection to build-1 since 14:02" and why as far as this
machine can tell (`why`: no network here, away mode off, the relay silent too), and the last facts stay under "As it was then, 9m ago:", all grey and with
nothing of how far a job is, then "Try again". Away from home opening and pausing are greyed with why ("only at
home"): the dashboard is never served through the relay, and a device from away may not steer (principal.py).

There is no row for the state, as the rows say it (`title` has it in words for the tooltip and a screen
reader; old counts with "as it was at 14:02"), none for the nodes, the route or "Updated", and no "Refresh": a menu that opens asks a node that
does not stream by itself. GNOME's extension asks for every row with its picture at the click, so fewer
rows and pictures of four bits a pixel also open sooner. A row's picture is pixels no desktop colours,
and which of light and dark a menu is cannot be asked reliably: so each has one colour with about the
same contrast on both, over 3 to 1: the dashboard's teal for rings and pies, green for passed, red for failed, grey for the rest.

**An open menu holds still.** A job may end between aiming and clicking, and then no other job may be under
the pointer. So while a menu is open its rows keep their place and what they do; only words follow. A Cancel
row whose job ended turns grey, "check on main ended" (the row's `gone`), as does a waiting job that left the list, and what is new waits until the menu
closes (view.js and held.rs, `held`). On macOS an item, and on Linux a dbusmenu number, is one row's for good; a click on a
row that is gone or greyed runs nothing and the menu says so. When the rows themselves change, on Linux all get new
numbers: GNOME's extension moves rows it knows at once and adds new ones later, which drew kept rows out of order. A click
on its way at that moment still does what its row said. A Linux desktop that never says the menu closed is
taken to have closed it after 2 minutes. Two running jobs of one project, name and branch are told apart by their node, else
when they started, else the end of their id.

**Cancel** (the owner, 2026-12-25). "Cancel a job" lists the running jobs shown, and the second click names the
one it stops. It widens nothing: the click runs `mulebox cancel <id> --bar`, the same request as `mulebox
cancel`, and the coordinator decides as always (steer_rules.py). So that the menu offers no more than is
allowed, each running job says `may_cancel` for whoever asked: at home by the rules for that key, from away the device's
own jobs, never for a worker's key, so a worker's icon has no such row, and never for a GitHub run in a
slot or an upgrade, which mulebox cannot stop. An older node says nothing of it
(null): then at home every job is offered and the node refuses what it must. What came of it is said as a
notification (also with notifications off, as it answers a click) and on top of the menu for 2 minutes:
only what the reply proves: "Asked to stop check on main", as a running job ends a moment later, or "Did not
cancel check on main: it was not sent from this machine". When that cannot be kept on the machine, the
command fails and the tray says the click did not work. macOS has
only the menu's row, as below.

**Show and hide.** `mulebox tray install` puts the icon in the bar and starts it at login (a
LaunchAgent, a systemd user service). "Turn the icon off" in the menu, for good or until the next
login; `mulebox tray hide|show|status` from a terminal, `show` being the way back and printed by
`hide`. Hiding changes nothing on the node. `mulebox tray on` and `off` (the owner, 2026-12-25: no icon
of an app not in use, and no install each time) are the two words for all of it: `on` installs or shows, `off` hides for
good and is no error where there is none.

**macOS (M31.4).** The item is a script for macOS's own `osascript` (JavaScript and AppKit,
client/tray_mac/), shipped in the wheel and run by a LaunchAgent (client/tray_macos.py). Weighed
against it: a Swift program can only be built on a Mac, and releases wait for none (M28.8), and it
would be one more download to sign and check; a Rust one needs an Objective-C class of its own,
which takes `unsafe`, and the safe crates (tray-icon with muda 0.22) cannot draw a row's icon as a
template image, tell that the menu opened, or name the icon for VoiceOver. The script needs no
build, no signature and no Gatekeeper, and is the same on both chips; the program macOS runs is
Apple's. Its cost: Apple has not
developed JavaScript for Automation for years, so a macOS that drops it needs the Swift program.
*Its name* (M31.11, 1.201.0; client/tray_login_item.py): macOS names a background item after the file its
LaunchAgent starts, so as `/usr/bin/osascript` it was "osascript" in Login Items and in macOS's message. The agent now starts
`~/.mulebox/tray/mulebox`, two lines of shell that become osascript. Tried on macOS 27.3: an app bundle around
it gives the same name and no picture; `AssociatedBundleIdentifiers` alone changes nothing without a developer's
signature. The list shows the file's own picture, which tray_mac/program.js sets to the picked logo. macOS restyles
apps' pictures but not a file's, so it is drawn in the style of `AppleIconAppearanceTheme`: in colour, or in
greys for clear and tinted (a tint's own colour is not followed). The switch there ends the icon at once; one started by hand after that runs until the next
login only, so `status`, `on` and `doctor` ask macOS (`SMAppService.statusForLegacyURL`, no root, no question) and say so. The
dashboard's Bar icon does not know of that switch. An icon from before is brought along by `mulebox setup`, or by its own feed
as that starts (`refresh_beside`), as `uv tool install` runs nothing.
It keeps no facts of its own, but says when the feed says nothing: after sleep the old rows are
greyed under "As it was at 14:02" until the node answers; 60 s after the feed ended, or 180 s
with no line from a live one, the icon is `unreachable`. So the feed prints at least once a minute.

**Linux.** `mulebox-tray` speaks StatusNotifierItem only, with no code per desktop: Ubuntu's
GNOME, KDE Plasma, Xfce and Cinnamon show it as it is; plain GNOME needs the AppIndicator
extension, which the owner turns on and `tray install` and `doctor` name. With no tray the
program waits for one (it does not fail or restart in a loop) and `tray status` says so. Waybar
needs no tray program: `mulebox status --bar --waybar --follow` prints Waybar's JSON (`text`,
`alt`, `class`, `tooltip`, names escaped for Pango). The feed runs only while there is a tray. A
click that fails, hiding included, is said on top of the menu, as a log alone is not seen; of
lines that came together only the newest is drawn.

**Left out**, for the dashboard and the CLI: logs, graphs, boost and queue order, pairing,
settings, away mode on or off, answering an ask. No window of the tray's own (it cannot be placed
under the icon on Wayland, and would be a second dashboard). Notifications: below.

**`mulebox status --bar`** prints one JSON object (`--follow`: one per line, each time it
changes). Schema 1:

    {"schema": 1, "mulebox": "1.190.0", "node_version": "1.190.0",
     "state": "running", "at": 1798120920, "tried_at": 1798120920, "old": false,
     "route": {"via": "lan", "away_until": null, "scope": "all"},
     "counts": {"running": 2, "waiting": 3, "needs_you": 0},
     "needs_you": [],
     "running": [{"job_id": "j-7f3a", "project": "example-app", "job": "check",
                  "branch": "main", "node": "build-1", "started_at": 1798120680,
                  "usual_s": 540, "mine": true}],
     "waiting": [{"job_id": "j-7f3c", "project": "example-app", "job": "test", "branch": "fix-login",
                  "node": null, "upgrade": false, "start_s": 300, "ahead": null, "mine": true}],
     "next_start_s": 300,
     "mine": [{"job_id": "j-7e11", "project": "example-app", "job": "lint",
               "outcome": "passed", "finished_at": 1798120200, "seen": true}],
     "nodes": [{"name": "build-1", "online": true, "slots": 2, "busy": 2, "paused": false},
               {"name": "mac-1", "online": true, "slots": 1, "busy": 0, "paused": false}],
     "dashboard": "http://192.168.1.50:8090", "lacks": []}

`state` is one of the four above. `at` is when the node last answered and `tried_at` the last
try; `old` is true once they differ by a missed try, and with `state: "unreachable"` every list
is the last one heard. `route.via` is `lan`, `relay` or null; `scope` is `all`, or `projects` from
away, where the node shows a device only its own projects. An entry of `needs_you` has `kind`
(`failed`, `ask`, `paused`), `text`, `at`, and `job_id` or `node` where it has one.

Where each fact comes from today, and what the coordinator cannot yet answer:

- Jobs, counts and `dashboard`: one `queue` request (`queue_ok`: every running and waiting job and
  the last 20 finished, with `project`, `job`, `branch`, `client`, `worker`, the times, `outcome`,
  `paused`, `estimate` for a waiting job). `next_start_s` is the least `estimate` of the waiting,
  and `start_s` in `waiting` (at most 50) each job's own, both counted from `at`, null when not known.
  `ahead` is how its download goes while it waits (M16.22): `state` (`downloading`, `waiting` for its turn,
  `ready`, `failed`) and `percent`; null when it has none or the node is older.
- Nodes: one `machines` request (`online`, `slots`, `draining` with its note, `health`); `busy`
  is counted from the queue's rows by `worker`.
- `mine` and a failure's `needs_you`: `client` is the name the dev machine gave when it sent the
  job, not the key it came through. The coordinator keeps the key's sender (job_marks.py) but puts
  it in no reply; until a row says so itself, `mine` compares `client` with this machine's name.
- `seen` is kept on the dev machine alone, in the CLI's state folder. The node never learns it.
- `usual_s`, and a job's progress: in `status <job>`, not in the queue's rows. The bar asks
  `status` for each running job shown (at most 3), or the rows gain them; null when not known.
- Asks: the `asks` request, read. Pauses: a node's `draining`; a project's pause list is open to a
  dev machine at home only, so from away a paused project is not known and not said.
- `route.away_until`: at home from the gateway (`mulebox away status`); from away an older
  node tells a device nothing of it, so null there.
- From away `dashboard` is null: the node leaves its LAN address out (remote_views.py).

Since M31.2 a node answers all of that in one `queue` with `bar: true` (coordinator/bar.py): each job
says `mine`, from the key that sent it, and `usual_s`; the paused projects and, once a minute,
`away_until` are there from away too, for the device's own projects. Only an older node is asked the
ways above, and `mine` compared by name.

Keys added since the note: `error` (the last miss's error code, null while the node answers), `why` (the same in
words, while `unreachable`), `coordinator` (its name, for "No connection to build-1"), `route.projects` (from away, the projects
shown), `exit_code` and `branch` in `mine`; `project`, and for a failure `job`, `outcome` and
`exit_code`, in `needs_you`; `logo`, the letter (`a` to `e`) of the logo picked for this mulebox, null until one is
picked and from an older node; `show_count`, whether the icon has the number of running jobs beside it, null from
an older node, which means off; in `running`, `may_cancel` (above) and `count`, what the job reported of its
tests (`{"source": "counter" | "tests", "runner": "playwright", "done": 212, "total": 480}`, `counter` with the runner's
own total, `tests` with its last pass's), both null from an older node; `id` in `nodes` and in a pause, the whole name where `name` is cut for the
eye (null when it cannot be a word of a command), which the commands use; `look`, `off` and each node's `off` (Paused and off, above); `seen_run`, `title` and `label`, with `--menu`. With no facts at all, `counts` are null.

**Versions.** An installed icon may still be running when the CLI changes; `schema`
is for others who read the JSON (a Waybar script, a status line). A new key is added without a
new number: a reader ignores keys it does not know and treats a missing or null one as "not
known", never as zero or false. A key removed or changed in meaning gets schema 2, and `--bar
--schema 1` keeps printing the old one for a while. Between a new CLI and an older node, the CLI
fills what the node answers and names the rest in `lacks` (`"watch"`, `"usual"`, `"away_until"`),
each null in the object; an older CLI against a newer node shows what it knows. Neither is an
error, and neither turns the icon to unreachable.

**One place decides what the menu says.** With `--menu` the object also has `menu`, the rows
ready to draw, so the Linux tray, the macOS item and any other reader show the same words and hold
no logic of their own. A row is `{"kind": "head" | "row" | "separator", "icon": null, "text":
"check on main, about 5m left", "enabled": true, "run": ["dashboard", "open",
"--job", "j-7f3a"], "rows": []}`: `icon` is a name of client/bar/pictures.py (`ring-0` to `ring-7`, `pie-0` to `pie-8`, `clock`, `circle-x` and so on) or null; `run` is what a click runs, the
arguments for the same `mulebox`, or null for a fact; `rows` is a submenu; `gone`, on a Cancel row, its words once the job ended. A tray draws a `kind`
it does not know as a plain greyed row, and an `icon` it does not know as none. Two actions are the tray's own and come as
`{"run": null, "tray": "refresh" | "hide" | "hide-until-login"}`. Text that ages ("3m ago") is
printed again each minute under `--follow`, and every 10 s in the first minute of a job with no usual time.

**What opening the menu marks seen.** Beside `menu` the object has `seen_run`: the arguments to run when
this menu opens (`["status", "--bar"]`, which asks a node that does not stream), or null. Until 1.208.0 it also named the failures
drawn in the menu, as seen; a tray still runs that from an older feed, and a notification's click still does. `mulebox status --bar --seen` with no ids, for a Waybar click, marks every
failure last heard. A `--follow` running beside either takes it within a second.

**A failure waits until it is seen.** The node says only the last 20 results, so the dev machine keeps
the failures nobody saw apart (`~/.mulebox/bar/pending.json`, the newest 20) and `needs_you` names
them however many results follow. One leaves when it is seen, or when the same job of the same
project and branch ran again after it and passed: then there is nothing left to look at.

**On a node's own desktop (M31.7).** A node has no client.toml. There the icon's commands, and no others,
take what stands for one from node.toml (client/node_here.py): on the coordinator's machine `mulebox rpc` run
directly, with no ssh, as the owner's login may do there already; on a worker's its coordinator over the
worker's own key, which may read the queue and steer nothing, so pausing is greyed and there is no cancelling, and which may not
hold `queue_watch`, so it asks. A far worker may not read the queue and is refused. `route.here` is `coordinator`,
`worker` or null. A node's icon does not send `dev_machine`, so the dashboard does not list it as one; its worker says
where the icon stands (M31.6, below).
On by default there (the owner, 2026-12-25): `mulebox setup` installs it on a Linux node whose systemd
login names a desktop, says how to take it away, and brings it along on upgrades (client/node_icon.py). One
its owner uninstalled stays away (`~/.config/mulebox/no-tray`). On a dev machine it is asked for, by the
owner or their agent.

**In the dashboard's Settings (M31.6).** The page is served by the node and can switch only that node's own
icon; for any other machine it says where the icon stands and the one command to run there.
- *Where it stands* is read from three small files (common/icon_state.py: the unit or plist, `hidden.json`,
  `notify.json`), with no program started: `on`, `until-login`, `for-good` or `none`, with `os` and, on
  Linux, `notify`. A dev machine says it as `icon` in `dev_machine` (a submit's `client_icon`), and
  `mulebox tray` asks the node one small thing after a change, so the page has it at once. A node with a
  desktop somebody is logged in to, or with the icon installed, sends `icon` with each claim and
  heartbeat (worker/desktop_icon.py; it looks for a desktop every 5 minutes, beside its loop); a server
  and a far node send none and are not listed. Kept in `clients.icon` and `workers.icon` (schema 55). An
  older mulebox says nothing: a dev machine is then "Not known". A bad value counts the same and refuses
  nothing. Dev machines are those heard in the last 14 days, as for the upgrade notices.
- On Linux nothing else took `hidden.json` away once the next login came, so the icon's own feed does
  as it starts (told by its cgroup).
- *The switches* (dashboard/bar_icon_api.py) are guarded as every control is and call what `mulebox tray
  install|show|hide|notify` calls, in the dashboard's process, which is the same user's; a request holds one
  boolean and nothing of it reaches a command. That row is read live, so it also tells an icon whose
  program stopped.
- *The logo* is one for the whole mulebox: under `meta` (coordinator/logo.py), picked on the dashboard alone,
  each pick in the settings history with who. A browser's own pick from before goes on until the node
  has one, then is dropped.
- *The number beside the icon* (the owner, 2026-12-25), how many jobs run when more than one does, is one
  setting for every machine's icon, off by default, kept beside the logo (coordinator/shown.py) and given as
  `show_count` in the bar's reply, so an open icon follows it within seconds. Changed with the switch in Bar
  icon or `mulebox tray count on|off` (client/tray_count.py), at once, by the owner, the dashboard or a dev
  machine's key at home; a device from away and a worker are refused. The settings history keeps who, a key by its own
  name. An older node says it has none.

**Notifications (M31.5)**, Linux only and off until `mulebox tray notify on` (`~/.mulebox/tray/notify.json`,
which the feed reads itself). With `--menu` the object has `notices`, `[]` while they are off or the
facts are old: `{"ids": [], "title": "", "text": "", "run": [], "seen_run": [], "told_run": []}`, one for each
failure not seen and each ask not told yet, or one for all of them when there are more than 3. The tray shows
each over `org.freedesktop.Notifications` and runs its `told_run` (`status --bar --told <ids>`), kept in
`~/.mulebox/bar/told.json`, so a tray that starts again tells nothing twice; a click runs `run`, then
`seen_run`. Not on macOS (the owner, 2026-12-25, after tries on macOS 27.3): macOS takes a
notification from a script run by `osascript`, and from a small app made by `osacompile`, but lists neither as a
sender; asking for permission the modern way ends both. It needs a real program of mulebox's there, for later.

A click must leave nothing behind, so `dashboard open --job <id>`, `--direct` (the front page) and
`--latest-failure` open the node's LAN address where it has one, else a tunnel an earlier click left,
and only else a tunnel of their own.

## Safety

- Configured roots per worker (`jobs/`, `projects/`, `cache/`, `runners/`); the path-safety module
  resolves paths, rejects anything outside the roots, mount points and symlink escapes, and
  deletes with directory-descriptor-anchored operations (no check-then-delete race).
- No secrets leave the dev machine (excludes above); CI values in configs are throwaway.
- Test databases are per job; jobs must not use existing databases on the machine.
- Container ports of `compose:` projects bind to 127.0.0.1, whatever the compose file says.
- Docker access is root-equivalent: running jobs as the machine's normal user is fine for
  a single trusted owner; a dedicated user is optional hygiene, not isolation. mulebox is not
  a sandbox: its checks stop mistakes and a CI file's assumptions, not a hostile project.
  Isolation per job, above, is the way to run code nobody has read.
- Docker cleanup removes only what a listing filtered on one job's exact labels returned.
  `prune` and `system` cannot be run through mulebox at all. Containers, networks and
  volumes of the job go; images stay as cache.
- A package cache is written by one job and read by the next, so it is a channel between
  jobs of one project, on purpose and only if the project asks. It is not one between
  projects: each has its own folder, and compose may mount only its own (see Package caches).
- Log retention removes a finished job's log file through the path-safety module, from the
  logs folder only, and only for a name it found in the job table.
- Root-owned files never need sudo: a throwaway container with no network, a read-only root
  file system and only the capabilities `chown` needs takes one job folder, proven by the
  path-safety module to be inside the jobs root, and gives it back. Deleting stays in
  the path-safety module.

## Code layout

```text
mulebox/
  common/       config.py  protocol.py  ssh.py  ids.py  log.py  safepath.py  redact.py
  client/       snapshot.py  submit.py  tui.py  commands.py
  coordinator/  store.py  queue.py  leases.py  recovery.py  api.py  staging.py
  dashboard/    server.py  pages.py  streams.py  hub.py  events.py  metrics.py  data.py
                app/ (the React build, not in git)
  worker/       agent.py  project_home.py  workspace.py  executor.py  cleaner.py  docker.py
                docker_cleanup.py  reclaim.py  compose_file.py  compose_job.py  ports.py
                toolchains.py
                runner_hooks.py
  cli.py        single entry point: `mulebox <command>`
tests/          mirrors the package layout
crates/         the Rust parts (M28), one Cargo workspace (Cargo.toml at the top)
  mulebox-common/  what they share: the version, read from VERSION when built; hex; QR codes
  mulebox-tls/     the inner TLS: trust root, certificates, fixed settings (M27.3)
  mulebox-gateway/ the gateway on the coordinator's node: pairing, devices, 2FA (M27.4)
  mulebox-link/    the dev machine's side: its device key, the QR code (M27.4)
  mulebox-relay/   the relay on a VPS (M27.5)
```

Rules: one responsibility per module, shared logic only in `common/` (in Rust,
`mulebox-common`), files under ~300 lines (see [../AGENTS.md](../AGENTS.md)).

## Prior measurements (anonymised)

M4 Pro dev machine vs a 2014 4-core/8-thread i7 with 16 GB on 2.4 GHz Wi-Fi, two real projects:

| Workload | Dev machine | Old i7 | GitHub-hosted |
| --- | --- | --- | --- |
| Next.js + pnpm gate (lint, types, build, 5k tests) | 60 s | 208 s | 9-10 min job |
| Laravel + Docker + Playwright CI job | ~2.5 min | 4.5 min | ~10 min job |

Single-threaded tools were 2.2-2.6x slower on the old machine; first runs were dominated by
downloads over Wi-Fi, so warm caches matter more than CPU.
