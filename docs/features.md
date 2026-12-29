# Features

Most tools that put your own machines to work run CI. mulebox is built for the agent at your dev
machine, here and now, and it takes your CI along in the same line.

- **Made for agents.** `check` gives the output and exit code a local run would. An agent can send
  a job with `--detach`, come back with `wait`, and answer a long job's check-in with `mulebox ok`.
  The same files do not run twice in a day: a repeat gets the earlier result (`--again` runs
  anyway; a sharded check always runs), and a second agent joins the job already running. A waiting job
  says when it should start. ([For agents](#for-agents))
- **Your working copy, not a push.** Committed or not, the files as they are now go to the node.
  Secrets stay behind, each branch has its own git worktree there, and only changed files are sent.
  ([Fast](#fast))
- **Real projects, not just a command.** Every job gets its own Docker Compose services and ports,
  removed when it ends (files root wrote included; a failed one keeps them 15 minutes for a rerun
  from where it failed). Package caches, Playwright browsers and the
  environment are built once and reused. ([Real projects](#real-projects))
- **Tools an agent can use alone.** `mulebox contract` tells an agent how this project runs. The skill
  keeps itself current. `doctor` checks everything before a job is sent, `init` writes the config,
  `warm` gets a project ready ahead of time, and `feedback` files a scrubbed issue.
  ([For coding agents](how-it-works.md#for-coding-agents))
- **One line for agents and CI.** GitHub Actions runners wait for a slot in the same line as your
  agents' jobs, so a node never runs more than it has room for.
  ([GitHub Actions](#github-actions-on-the-same-machines))
- **You see and steer everything.** A live dashboard has logs, resource graphs, stages as a
  waterfall, how far a running job is, a CI run's steps as they happen, download progress, job
  minutes, and one panel for every notice. From it or the CLI you can freeze, boost, move or
  cancel a job, pause a machine, set a node's slots, and pick the order of the line.
  ([The dashboard](dashboard.md#the-dashboard), [You steer](#you-steer))
- **A pass you can require on GitHub.** `check` can post its result as a commit status on the
  pushed commit, so a pull request shows it. ([For agents](#for-agents))
- **Upgrades you can watch.** An upgrade waits its turn as one row in the line, with its steps, so
  no running job is cut short, and goes back by itself if it fails. ([You steer](#you-steer))

## Related tests

Suppose you edit a price formatter. Your test runner can find the tests that import it.
Define a `related` job in `.mulebox.yml` so `mulebox check related` passes the changed
paths to that runner. For example, a Vitest project could use

```yaml
jobs:
  check: pnpm check
  related:
    narrows: check
    run: pnpm -s exec vitest related --run {files}
    full_when: [vitest.config.*, tests/setup/**]
```

mulebox compares your work with the common ancestor of your branch and the default branch,
including uncommitted and untracked files. A lockfile change, a deletion or a match in
`full_when` runs the full job instead. A related result never counts as a full pass.
See [how mulebox chooses the scope](agents.md#1f-testing-only-what-changed).

## Smart CI

Run `mulebox check` before pushing. Then GitHub Actions can skip the job that repeats
that full gate, while still running independent jobs such as a second operating system.

1. Run `mulebox gate status` to see the mode and whether your workflow asks the node.
   Smart mode is the default. It does not edit your workflow.
2. Follow the [GitHub Actions example](agents.md#1g-ci-asks-the-node) on a self-hosted
   mulebox runner. After checkout, `mulebox passed check` writes the answer to
   `$GITHUB_OUTPUT`. Condition only the equivalent job on that output and require the
   final confirmation job. The command exits zero even when the answer is no.
3. A match requires the same files and committed job recipe, a full pass within 24 hours
   and no later failure for those files. If the merge changes the files or the node
   cannot confirm the pass, CI runs the job.

Use `mulebox gate off` for standard CI. All CI jobs run and related checks run the full job.
Use `mulebox gate on` to restore smart mode.

## For agents

- **One command, the same answer.** `mulebox check` runs the project's checks on a node and gives
  back the output and exit code a local run would, with your files as they are now, committed or
  not. If you change files while it runs, the result says it is stale.
- **Every job has an id.** Send it with `--detach`, keep working or end the session, and come back:
  `mulebox wait <id>` gives the output and exit code, `status <id>` where it stands, `logs <id>` its
  log. A job runs to its end even when its agent went away, and the agent's next command tells it the
  result, once.
- **One request a run.** An agent sends `mulebox check` in the background and reads its last lines:
  the result, the failures and what to do next. Nothing to poll.
- **When it starts, and what would make it sooner.** A waiting job says where it stands, what runs
  ahead of it and why it waits: its branch is busy, no machine has what it needs, a machine is
  paused. `status` and `queue` add when it should start and end, from what is left of the running
  jobs and the usual times of those ahead (`estimate: starts in about 18m, done in about 25m`); a
  job ahead with no usual length yet is named, never guessed. When the start is 15 minutes or more
  away, or not known, `faster:` lines say what would bring it forward: a boost and the start it
  would give, another node free now (`--on <node>`), for a GitHub run GitHub's own runners. A
  GitHub run whose estimated end passes its `timeout-minutes` is said likely to be cancelled. With
  `--json`, `estimate` has `start_s` and `end_s` when they are known, else `unknown_ahead`, and
  `choices` when there are any. The agent gives the
  choices to you and never picks one itself. The
  dashboard shows the same on each waiting row, under "Starts in about".
- **No duplicate work.** On exactly the same files, `check` joins the job already running or gives its
  result from the last 24 hours, failures included (not a cancelled or stopped job). `--again`
  forces a run.
- **Failures read fast.** A failed job ends with a short summary of the error and the stage it failed
  in (`logs <id> --summary`), with a hint when the failure reads like a lost network.
- **Every error says how to fix it.** Each error mulebox gives, on the dev machine or the node, has a
  stable code and a `fix:` line with the command that fixes it, also as JSON with `--json`; a job that
  could not start ends its log the same way. The codes are listed in [docs/errors.md](errors.md).
- **Rerun from where it failed.** A compose job that failed keeps its containers on the node for 15
  minutes; after a fix, `mulebox check --from-stage command` (or `setup`, `install`) runs again
  there with no new images, services or database load. A change to what those depend on runs it from
  the start, and says why.
- **Hold a node.** `mulebox hold build-1 -- ssh build-1 ./bench.sh` waits its turn in the line,
  keeps every job off the node while the command runs, and lets go at its end. It ends by itself
  2 minutes after the dev machine goes quiet, and after 2 hours (`--for`, up to 24 hours).
- **One job across slots.** List `shards:` on a job, a name and a command each, and `mulebox check`
  runs them side by side on free slots and nodes. Every shard runs to its end; you get one result,
  with the first failing shard's exit code and its summary. `--shard <name>` runs one alone.
- **Files back.** Name a coverage report, Playwright's report and screenshots or a build in `keep:`,
  and `mulebox fetch <id>` brings them into `.mulebox/files/<id>/` after the job, passed or failed.
- **A pass proves its tests ran.** mulebox reads the summary of pytest, vitest, jest, Pest, PHPUnit,
  cargo, mocha, Playwright, XCTest, Swift Testing and `go test -v`. A pass where a runner ran no test,
  or fewer than the last pass on the branch (else the default branch), fails with exit 8 and says
  why. Tests removed on purpose: `mulebox check --fewer-tests "<why>"`, and the reason is kept.
  `tests: false` turns it off for a job that runs none.
- **Clear exit codes.** The check's own code on a failure; 5 for a job that could not start (a missing
  tool, an unreachable image, a bad lockfile); 8 for a pass that did not prove its tests ran; 2 for a
  config error, caught before anything is sent; 75 for a job a restart interrupted; 76 for a stuck job
  that was stopped.
- **Long jobs ask, they do not die.** There is no hard time limit. A long job asks its agent if all is
  well, with its last output line; the agent answers `mulebox ok`. Only a job that is really stuck,
  with no answer, stops.
- **A stuck job is said early.** After 2 minutes with nothing moving (a project may allow more), a
  running job is said to look stuck in `status`, `wait` and `events`, with what it last printed, so an
  agent stops waiting on a hung job. A slow download or a job waiting on purpose is told apart.
- **Checked before anything is sent.** `mulebox doctor` checks the config, the node's tools and
  versions, the project's compose files and whether the node reaches the images' registries; it runs
  nothing.
- **Written for agents.** `mulebox contract` tells an agent how this project works through mulebox.
  `mulebox guide <topic>` has the rest, read only when it comes up. A session that read older rules
  is told so by its next command, and `mulebox contract --new` prints what changed. The Claude Code
  skill is for setting a project up; `mulebox setup` installs it, and it is kept up to date.
- **A result on the pull request.** With `github_status: true` in `.mulebox.yml`, `check` on an
  exact pushed commit posts its result as the commit status `mulebox/<job>`, through the dev
  machine's own `gh`, so it can be a required check. Nothing on GitHub reaches in to the node.
- **Problems reported safely.** `mulebox feedback draft` writes a GitHub issue with the job's ids,
  stages and log lines, scrubbed of addresses, names and secrets; `post` files it once you read it.

## Fast

- **Only changes cross the network.** Each project has a folder on the node, with a git worktree per
  branch, and a job sends only the files that changed since the last one.
- **Installs once.** `install` and `setup` run only when the lockfile, manifests or toolchain change,
  and a lost network during an install is tried again.
- **Kept, but never out of date.** What git ignores stays in a branch's folder between jobs, so
  builds stay incremental. Output a tool generates from the code and does not clean up, such as
  Next.js's `.next/types` for a route that is gone, goes before every job when it is listed in
  `fresh:`, so a type check never reads types of code that no longer exists. `mulebox init` lists
  the Next.js ones.
- **Download once, not every job.** Packages for pnpm, npm, Composer and pip are kept in a cache per
  project on the node, so the next job, a fresh container or the project's CI runner installs from
  there instead of the internet (`needs: [cache-pnpm]` in `.mulebox.yml`). On one real project, a
  second job reused all 73 packages and downloaded none; a Composer install ran with the network
  turned off.
- **Toolchains install themselves.** A project pins Node, pnpm, Go, bun, or Python with uv, and the
  first job that needs a version installs it on the node, checked against the official checksums,
  once for every project.
- **Your tools, found.** Anything else you installed on the node, a job finds as you do in a shell
  there, home folders and `~/.bashrc` included; `mulebox doctor` warns before any upload when a
  project's command starts with a tool no node has.
- **Branches side by side.** Different branches run at once; a second job on the same branch waits.
- **Get ready ahead of time.** `mulebox warm` fetches toolchains, images and caches and runs the
  installs, with no command.
- **Quiet logs.** Image download progress is folded into one line, with the bytes on the stage.
- **Downloads you can see.** A package install or a CI cache restore shows its bytes, total and
  speed on the job's card and in `mulebox status`, and a download that stalls says so.
- **How long it usually takes.** Each job and each stage shows its usual length from past passed
  runs, beside the time so far.
- **How far it is.** A running job's progress comes from the best signal there is: the test
  runner's own count (pytest's `[ 45%]`, Playwright's `[120/340]`), else the tests so far against
  the last pass, else its stages against their usual lengths, always named with its source. It is in
  `status`, the check-ins, `wait` and `check` at each tenth, `events` and the dashboard.

## Real projects

- **`mulebox init`** writes `.mulebox.yml` from the project's own files: Node, pnpm, npm, yarn, bun, PHP
  with Composer, Python, Flutter, Go and Rust, pinning the versions they name, also one folder down (`api/`, `web/`), following what the
  project's CI uses.
- **Docker Compose.** Every job gets its own containers, names, networks and host ports (a port in use
  moves), removed when the job ends, files written as root included (a failed job keeps them 15
  minutes for `--from-stage`). Services get 65536 open files and
  the machine's job settings.
- **Browser tests.** Playwright against the job's containers, with browsers kept for the next job.
- **Several jobs per project**, each with its own command, setup, ports and containers or none, and
  `env:` values that build on each other.
- **Apple platforms** on a Mac node: a job pins an Xcode version, gets a simulator of its own,
  removed on every outcome, and caches for SwiftPM and CocoaPods; `init` writes the job for an
  Xcode project or a Swift package
  ([Apple builds](install.md#apple-builds-on-a-mac-node)).
- **Isolated jobs**, for code you have not read: `isolation: container` in `.mulebox.yml` runs
  each job in a fresh, confined container with no ssh key, `gh` login, mulebox config or other
  project in sight, and no Docker socket. Its compose services still work, through a narrow door
  that lets the job reach only its own containers. A node's owner can make it the floor for every
  job there (`isolation = "container"` in `node.toml`), which a project cannot lower
  ([design](design.md#isolation-per-job-m231-decided-by-the-user-2026-11-14)).
- **`mulebox run -- <cmd>`** runs any command on the node; `--in <service>` runs it in a compose
  service, `--take <path>` brings a changed file, such as a lockfile, back to the dev machine.

## Docker mirrors

- **One list for every node.** Where jobs pull Docker images from, in order: Docker Hub
  (`docker.io`) alone until you add a mirror, such as `mirror.example.com`. Put Hub first, a
  mirror first, or leave Hub out where it is out of reach.
- **A project's own.** A project may have a list of its own, which goes before the node's, for
  a mirror only it needs.
- **Changed by you or your agent**, with `mulebox mirrors` (`add`, `remove`, `move`, `set`,
  `clear`, `--project`) or in the dashboard's Settings, Docker mirrors (drag to reorder, add,
  remove, a project's own list; a change waits for Save); every change is kept with who made it.
  Mirrors are not set in `.mulebox.yml`: a project changes them with no commit.
- **Every pull mulebox makes for a job**: a compose project's images, the `FROM` images of its
  builds, an isolated job's image. The job's log says which source served each, and the image
  keeps its own name, so the project's files change nothing. Mirrors serve Docker Hub's images;
  one of another registry comes from where its name says
  ([design](design.md#docker-mirrors-m1617-the-owners-ask-2026-12-19)).
- **What each source gave**: how much was downloaded, images served, speed, and what it could not serve, on the dashboard
  under Statistics, Docker images, and in `mulebox stats`. Counted once a mirror is in the list, for jobs, not GitHub runs.

  ![Statistics on Docker images: each source in the order it is asked, with how much came from it, images served, speed, and what it passed on](images/statistics-images-light.png)

## Downloads

- **Downloads while a job waits.** A job fetches its container images while it is still in line, and takes
  a slot when it is ready, so slots are for work. Two jobs download at a time, or as many as you set; a job
  with nothing to download goes past them. Name any other download in one `download:` line of `.mulebox.yml`
  (`mulebox guide downloads`). The line shows how much has come and how fast, from a mirror too.
- **Data kept fresh.** What a scan or a test needs from the internet, such as a scanner's list of vulnerabilities, is
  fetched by the node between jobs and read by every job and GitHub run there. Your agent names it under `data:`
  in `.mulebox.yml` (`mulebox guide data`); it goes with the project when you retire it.

  ![Waiting jobs that download before they take a slot, each with how much has come and how fast; one ready, one waiting for its turn](images/waiting-downloads-dark.png)

## Light jobs

- **A place beside the slots.** Some jobs run for many minutes and use almost no cores: a script
  that waits, shell tests, a security scan. mulebox finds them by itself and runs them beside a
  node's slots, one at a time, so the slots stay free for the jobs that need them.
- **By what they used.** A job counts as light while each of its last 5 passed runs averaged under
  one core and could be measured whole; short bursts are fine. One that turns heavy while it runs
  goes on and counts as a slot, and takes a slot from the next run on.
- **Agent jobs and GitHub runs**, on Linux nodes with job slices, with nothing to set up. For an
  exception, a job that always takes a slot or a node without the place, use `mulebox light` or
  the dashboard's Settings, Light jobs, which shows what each job's runs say
  ([design](design.md#the-light-place-m1618)).
- **Containers and builds count too**: what a job uses in Docker is added to its own processes, its
  Compose services, a plain `docker run` and the builds Docker does for it alike, so a job that
  only looks idle beside a busy build is not taken for light. `mulebox usage` counts the same way.

  ![Settings, Light jobs: the light place of each node with its switch, two jobs running beside the slots with what their last 5 runs used, and one made to always take a slot](images/light-jobs-light.png)

## GitHub Actions on the same machines

- **Runners for your private repositories** (`mulebox runner register --repo <owner>/<repo>`), with
  their own labels. A CI job waits for a slot in the same line as the agents, so the node never runs
  more than its slots. It needs admin rights on the repository, as GitHub lets only admins attach a
  runner, and `gh auth login` as that account on the dev machine
  ([what a runner needs](install.md#github-runners)).
- **Only your own runs**: a runner refuses a fork's pull request, and a run anyone but you started,
  before any of it runs.
- **CI runs in the dashboard**: each step live, its output as the runner writes it, its length and
  result; passed, failed or cancelled from the runner's own record, with the failed step and GitHub's
  message. A run's CPU counts its containers.
- **Steered like any job**, by you: freeze, boost, move in line, open on GitHub, cancel on GitHub.
- **GitHub's clock while it waits.** GitHub's `timeout-minutes` counts from when a runner accepts
  the job, so the wait in mulebox's line counts against it. `status` and `queue` say so on a
  `github:` line (`github_clock` in `--json`), with the run's own limit when it can be read;
  `init` and `doctor` warn of a tight job-level limit on a job for the node's runner. Step-level
  limits are the way out, as a step's timer starts only when it runs. A run cancelled on GitHub
  while it waits leaves the line within seconds.
- **Waiting where the clock does not run** (`runner mode jit|once`): the run waits in GitHub's own
  queue and gets a runner only once the line has room, so its time limit counts only its work
  ([How GitHub runners work](github-runners.md)).
- **Shared caches**: a runner can download through the project's package caches (`runner caches`).
- **Sized runs**: a runner's run can count as the cores and memory it uses (`runner size`).
- **On the node you pick**: give a node's runner a label of its own and name it in `runs-on:`, so a
  workflow goes to that node, such as a Mac for an iOS build ([GitHub runners](install.md#github-runners)).
- **Public repositories only in a container** (`runner register --isolated`). See below for why.

**Public repositories.** On a public repository anyone can fork it and open a pull request,
and GitHub runs the workflow file from that pull request, not yours. A stranger can write
`runs-on: [self-hosted, mulebox]` and a step such as `curl ... | sh`, and on a plain runner it runs
on your node as your user, with Docker (as good as root there), next to your other projects'
runners. GitHub's own documentation advises against self-hosted runners on public repositories
for this reason. So a plain runner refuses a public repository. An isolated runner
(`mulebox runner register --isolated`) takes it: the guard refuses other people's runs before
anything runs, and every job runs in a fresh container with no folder of the node, no Docker
socket and no privileges, removed when the job ends. It needs Docker on the node and the node's
`gh` signed in as the repository's admin; what it does not cover (a shared kernel, your network)
is in [install.md](install.md#github-runners).

## You steer

From the CLI or the dashboard:

- **A job**: pause a waiting one (it keeps its place), freeze a running one with its containers and
  resume it where it stopped, move it to the front, up, down or to the end, cancel it.
- **A boost**: the machine's CPU and disk go to the job first. One running job per node is boosted
  unless you allow more (`mulebox machine config <node> --boosts 2`): past that number, boosting
  another running job there takes the boost from the oldest, and the answer says which job lost it
  (`boost_taken_from` in `--json`, a toast on the dashboard). A node running a boosted job starts no
  job that is not boosted, GitHub runs included. Any number of waiting jobs may be boosted; each
  goes first, as many at once as the node allows.
- **Job slices** (Linux, opt-in): each job runs in a slice of its own, its host processes and its
  containers together, so a boost reaches all of it, and a job of ten containers weighs as one;
  while a job is boosted, the node's other jobs run only on CPU time it leaves, and at most one
  core each while it still waits for one.
  Installed once with `mulebox setup <node> --slices` (one sudo line for you), switched with
  `mulebox machine slices on|off`; how much all jobs together weigh against your own session is a
  node setting. A boosted job that asks for little says "Boosted, using what it asks", and
  `boost_reach` says how far a boost reaches (install.md, Job slices).
- **Who may steer.** The dashboard and your own ssh login are yours and steer everything. A dev
  machine's key, which agents use all day, steers only the jobs it sent; another's job, GitHub runs
  included, is yours (`job.not_yours`). An agent boosts a job or moves it first only after you
  confirm that question. Two lifts (`boost`, `first`, `up`) of one project's jobs in a row go as
  asked; the third needs your 2FA code (`boost.code_needed`), which you type at your terminal
  (`--code -` reads it from stdin), and its answer suggests a higher level for the project instead.
  Changing the order rules from a key needs the code too (`order.code_needed`).
- **The order of the line**, in the dashboard's Settings, Order, or with `mulebox queue rules --mode`:
  - `arrival`, the default: first come, first served.
  - `quick`, Quick jobs first: a job whose recent runs all finished in under a minute (the limit
    is yours to set) goes ahead in the quick lane, each long job passed once only, and may start
    in a node's quick place, one extra place beside its full slots.
  - `custom`, your own rules: levels from -3 to 3 for a project, a branch (such as `main`), GitHub
    runs or one workflow; aging, so a job that waited long moves up; fair turns, so one project's
    burst does not hold back another's single job; shortest first; and the quick switches.

  Moves by hand still come first. Under rules, each waiting row says why it stands where it
  does (`place:` in `status` and `queue`, `place_reason` in `--json`); under plain arrival order
  only a job moved by hand does.

  ![Quick jobs first on build-1: four slots busy and example-app's scan in the quick place beside them; two waiting rows in the quick lane, usually 12s and 38s; one passed once by a quick job, whose next free slot is its; one not quick, as it took 9m once in its last 20 runs; and one with no usual length yet](images/quick-dark.png)

- **A machine**: pause (drain) it so it finishes what runs and takes nothing new, resume it, or remove
  it. Set its slots from the dashboard or `mulebox machine config`, beside a
  suggestion from its cores and memory; the change reaches its `node.toml` and counts from the
  next job, with no restart. Which node jobs go to first is an order per system, in Settings
  under Nodes or with `mulebox nodes order`. Dev mode keeps a node you are trying out away
  from your projects' jobs. Keep cores and memory for yourself on a node that is also your PC: jobs
  that declare a size share only the rest.
- **A project**: pause all its jobs and CI runs, for a set time or until resumed (`mulebox project
  pause`), or give it a level in line (`mulebox project priority`: low, normal, high or -3 to 3).
- **Every pause says who and why**: a paused job, project or machine, a held node and an upgrade
  waiting in line each name the agent and its session, the dev machine, the project and the
  reason, in the notices panel and in the waiting job's reason. An agent must give `--reason`; a
  person may leave it out. Resume from the panel, asked twice.
- **Everything at once**: the dashboard's Queue actions pause or resume every machine, and freeze or
  resume every running job.
- **Upgrades you can watch**: `mulebox setup <node> --queued` waits its turn like a job, next by
  default or `--behind` the jobs already waiting; `--when-idle` is the same row, followed from the
  terminal until it has installed. Either way it is one tracked row in the line with its steps and
  how long each usually takes on that node, and the jobs waiting say they start once it is done. A
  running job is never cut short unless you say `--now`. A page left open across the restart keeps
  what it last heard and ends on "Upgraded to X" once it has checked the node's version and health.

  ![An upgrade as a row in build-1's line: mulebox upgrade to 9.9.9 with its steps Prepare, Send and Install done, Restart services running, the 60 s trial and Programs to come, as a waterfall with where each step usually ends; the two jobs waiting say they start once the upgrade of build-1 is done](images/upgrade-light.png)

- **The queue in your desktop's bar**: `mulebox tray on` puts an icon in the menu bar of a Mac or
  the tray of a Linux desktop: idle, running, needs you, being upgraded or out of reach. A click shows
  what runs and how far it is, what waits and when it starts, and opens the dashboard or cancels a job; `mulebox tray off` takes it away
  ([mulebox in your desktop's bar](desktop-bar.md)).

  ![The icon's panel on GNOME: running jobs, the waiting list, History, the list to cancel from, what needs you; dark and light](images/bar-panel.png)

- **Clean up**: `mulebox projects` shows each project's folder and size; `project clean` removes old
  branch folders, `project reset` a whole project, on every node. Each node also cleans up on
  its own: the folder of a branch your dev machines no longer have goes at once, one unused for
  12 hours is slimmed (its installed packages and build output go, its files stay), one unused
  for 7 days goes, Docker's unused build cache and the images its jobs no longer use too, and
  past the space it may use (20 GB by default, yours to change) the oldest are slimmed, then
  removed. From 80% of it agents are told to ask you for more ([Storage and space](dashboard.md#storage-and-space)).
  All of it is your setting; `mulebox storage` shows what it holds and what goes when, `--history`
  every cleanup and what it removed, `storage clean` runs one now (`--no-docker` leaves Docker),
  `project keep` keeps a folder.

## Machines and safety

- **One command to set up**: `mulebox setup <node>` installs a node from the dev machine, finds what it
  offers (Docker, Playwright, toolchains), writes the dev machine's config and proves it with a first job.
  It also puts mulebox's Rust programs for remote access in place on both machines, from the
  release of its own version, each checked against its SHA-256.
- **More nodes**: `mulebox setup <node> --worker-of <coordinator>` adds a worker, with a key that can
  only ask for work. Jobs go to a node that has what they need.
- **Linux and macOS**: services run under systemd on Linux and launchd on a Mac, managed the same
  way on both (`mulebox service status|restart|logs`). On a Mac a job runs in a process group of
  its own, found and stopped after a worker restart, and its GitHub runners are launchd agents.
- **Survives restarts**: services come back by themselves after a reboot (on a Mac, once the
  owner logs in, as launchd agents start at login); a running job ends as
  `interrupted` (exit 75) and is not run again by itself, and waiting jobs run.
- **Survives power cuts**: the store writes each answer to disk before giving it, a worker tells a
  cut from a kill and redoes setups that may not have reached the disk, and a branch folder git
  cannot use any more is made again. Set the node's BIOS to "restore on AC power loss".
- **Upgrades that go back by themselves**: each upgrade gets a venv of its own and is on trial for
  60 s; if a service stops or the worker cannot reach its coordinator, the version before comes
  back with its services, and the upgrade says why. The version put back opens the store the newer
  one migrated (since 1.109.13), so the queue stays.
- **Says when the node has no internet**: the node checks every 30 s whether it reaches Docker
  Hub, PyPI, npm and GitHub. The dashboard's header shows a quiet cloud while it does, a red "No
  internet" or an amber "Partly" when it does not, with each host in its panel and Check now;
  `mulebox doctor` and `mulebox status` say it too, so a failed download is not taken for a bug.
- **On your own machines**: jobs travel over ssh to machines you own, or through a relay on your
  own VPS; no cloud service, no port open to the internet.
- **Off and on**: `mulebox off` stops all of mulebox on a machine to spare its resources, after the
  running jobs ended, and it stays off over a restart. `mulebox on` brings back what was on. `mulebox
  status` with no job says what runs on this machine and what it uses
  ([install.md](install.md#turn-mulebox-off-and-on)).
- **A key of its own**: `mulebox setup` gives the dev machine a key for mulebox alone, limited on
  the node to mulebox's own requests and the dashboard's port: no shell, no other port, no owner
  settings. Your own ssh key and config stay as they are and are used only for setup, upgrades
  and owner changes. Taking the key's line off cuts that dev machine off (`mulebox device remove`).
- **A password when you want one**: the dashboard opens through ssh alone until you serve it to your
  network, and there a shared password is set, changed or removed in Settings, at once. The first
  one takes your 2FA code, so nobody on the network can lock you out; an agent can ask you to set
  one, and never sees it ([The dashboard](dashboard.md#open-it-from-your-phone-with-a-password)).
- **Private by default**: files that look like secrets are never uploaded, and logs are scrubbed of
  secrets before they are stored or shown.
- **Stays in its folders**: mulebox writes and deletes only inside its own roots on a node, checked
  for links and mounts. Jobs run under systemd with limits on Linux, in a process group of their
  own on a Mac, and nothing is left behind.
- **Old logs go by themselves** after 30 days; job records stay.

## Away from home

- **The same commands**: when the node does not answer at home, a command goes through the relay by itself,
  and changes back when it does. A network that drops or changes under a command that waits does not
  stop it. ([away.md](away.md))
- **On for good, or for a time**: a node stays connected to the relay until you turn it off, or for the hours
  you say. You turn it on with a 2FA code and off without one.
- **The dashboard comes along**: your dev machine serves it to itself. It shows this machine's projects, and
  what the machine may do from away. When the relay is off, its switch is the first thing you see.
- **Asked, not just refused**: a job from away that you have not allowed becomes one question with a link. You
  type a code, and the job that waited starts.
- **Walled jobs from away, builds included**: a job sent from away runs in a container whose only
  way out is mulebox's proxy to public addresses; a compose project's services are walled the same
  way, for projects you allow, and a service with `build:` is built in a builder of the job's own
  behind the same wall, never by the node's Docker ([install.md](install.md#builds-from-away)).
- **Upgrade the node from away**: `mulebox remote upgrade <version> --code -` asks the node, through
  the relay and with one 2FA code, to upgrade itself to a release; it downloads it from GitHub,
  installs it only when your signature matches and the version is newer, when no job runs, with
  the trial that puts the version before back ([away.md](away.md#upgrade-the-node-from-away)).
- **More than one relay**: a node can have several, each on a VPS of its own, and each machine a backup that takes
  over by itself ([away.md](away.md#more-than-one-relay)).
- **An alarm for the VPS**: a token that none of your machines has lies on the relay's VPS. If anybody uses
  it, your dashboard tells you. No alarm does not mean that nobody was in
  ([relay.md](relay.md#a-decoy)).
