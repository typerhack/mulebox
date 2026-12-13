# mulebox

Send your AI coding agents' builds and tests to the Linux and Mac machines on your network.

Agents (Claude Code, Codex, and others) edit code on your dev machine. Builds, type checks, linting
and test suites are slow, hot and noisy, and several agents running them at once can freeze the
dev machine. With mulebox, an agent types `mulebox check` instead. The job waits its turn in **one
line** shared by every project and agent, runs on a node, and the agent gets the
output and the exit code as if the command had run locally.

![The mulebox dashboard: CPU, memory, disk and machines on top; below, the Jobs box by machine: a job no machine fits, three running on build-1 with their cores and progress, one waiting for build-2 while it is offline, and the jobs that the next free machine takes](docs/images/queue-dark.png)

Status: **1.x, in daily use on a real node** (version in [VERSION](VERSION)). The
commands, `.mulebox.yml` and the config files are stable: a change that breaks them needs 2.0.
What is open is in the [roadmap](docs/phases.md).

## Why mulebox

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
  ([For coding agents](#for-coding-agents))
- **One line for agents and CI.** GitHub Actions runners wait for a slot in the same line as your
  agents' jobs, so a node never runs more than it has room for.
  ([GitHub Actions](#github-actions-on-the-same-machines))
- **You see and steer everything.** A live dashboard has logs, resource graphs, stages as a
  waterfall, how far a running job is, a CI run's steps as they happen, download progress, job
  minutes, and one panel for every notice. From it or the CLI you can freeze, boost, move or
  cancel a job, pause a machine, set a node's slots, and pick the order of the line.
  ([The dashboard](#the-dashboard), [You steer](#you-steer))
- **A pass you can require on GitHub.** `check` can post its result as a commit status on the
  pushed commit, so a pull request shows it. ([For agents](#for-agents))
- **Upgrades you can watch.** An upgrade waits its turn as one row in the line, with its steps, so
  no running job is cut short, and goes back by itself if it fails. ([You steer](#you-steer))

## Install

You need a Linux machine with systemd, git and Python 3.12 or newer, which your dev machine reaches
over ssh with a key, at an address that does not change (below). A Mac can be a node too, beside Linux
nodes or alone ([A Mac as a node](docs/install.md#a-mac-as-a-node)).

### Give every machine a fixed address

mulebox remembers each node by its address: the dev machine, every other node and the LAN dashboard
reach it there. A router that hands out addresses by DHCP may give a machine a new one after a
reboot, a lost Wi-Fi connection or a router restart; then the dev machine cannot reach it (exit 3),
other machines show it offline, and nothing runs. So before `mulebox setup`, make each address
permanent: reserve it on your router (a DHCP reservation, static lease or fixed IP, picked by the
machine's MAC address), set a static address on the machine outside the router's range, or use a
name every machine can always resolve, such as a VPN that keeps each device's address.

Check after a reboot that `ssh <node> true` still works. If an address did change, put the new one
in `~/.ssh/config` (or `coordinator` in the dev machine's `client.toml`) and in `coordinator` in
`node.toml` on every other machine, then `mulebox service restart worker` there.

### Let your coding agent install it

Give your agent (Claude Code, Codex, or another) this prompt, with your node's ssh name:

```text
Install mulebox for me and set up this project to use it. Read
https://raw.githubusercontent.com/typerhack/mulebox/main/docs/getting-started.md and follow it
in order. My node is <node> (I reach it with `ssh <node>`). Ask me, in one message, only
for the steps that need a password or sudo, then finish the rest yourself and show me a passing
`mulebox check`.
```

The page is written for this: it says which steps need you (copying an ssh key, installing
`python3-venv` with sudo) and which the agent can do alone.

### Or by hand

On the dev machine:

```sh
uv tool install mulebox        # or, with Python 3.12 or newer: pipx install mulebox
mulebox setup <node>           # installs mulebox on your node, then runs a first job
```

mulebox is on [PyPI](https://pypi.org/project/mulebox/). uv brings its own Python, so the dev machine
needs none; to get uv: `brew install uv`, or `curl -LsSf https://astral.sh/uv/install.sh | sh`.

`<node>` is your node as you reach it with ssh, named as you like: a name from your
`~/.ssh/config`, such as `mulebox setup homelab`, or `user@address`, such as
`mulebox setup alice@192.168.1.50`. The dashboard shows the machine under its own hostname.

`setup` stops with what to install when the node lacks Python 3.12 or newer or, on Ubuntu, its
venv module (`python3-venv`). Then, in any project that is a git repository with at least one
commit:

```sh
mulebox init                   # writes .mulebox.yml from the project's own files
mulebox doctor                 # checks the file and the node, uploads nothing
mulebox check                  # runs the project's checks on the node
mulebox dashboard open         # the dashboard in your browser, through an ssh tunnel
```

If `init` finds nothing it can run, it says why: name the command yourself with
`mulebox init --check "<your test command>"`, or write `.mulebox.yml` by hand
([agents.md](docs/agents.md), section 2, has the format). A job runs on Linux unless it says
otherwise: with only Mac nodes, add `os: macos` (or `os: any`) to `.mulebox.yml`.

To upgrade later: `uv tool upgrade mulebox` (or `pipx upgrade mulebox`), then
`mulebox setup <node>`. From a clone, and the details: [install.md](docs/install.md#2-install-on-the-dev-machine). The whole
path from nothing to a passing project, in order: [getting-started.md](docs/getting-started.md).

## How it works

Two kinds of machine:

- the **dev machine**: where you and your agents edit code: a laptop, a desktop or another Linux PC. It runs only the
  `mulebox` command, which talks to the nodes over ssh at home, or through your relay away
  from home.
- **nodes**: the Linux machines and Macs that run the jobs. Each runs a
  **worker**, which runs jobs. One node is also the **coordinator**: it holds the line of jobs
  and their history, and serves the dashboard.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img src="docs/images/architecture-light.svg" width="760" alt="The dev machine sends a job over ssh to node 1, the coordinator, which holds the line of jobs and the dashboard; nodes 2 and 3 are workers that get a job when they ask for one over ssh">
</picture>
</p>

- The dev machine only ever talks to the coordinator. It does not know how many nodes there are,
  so adding one changes nothing for agents or projects.
- Workers ask the coordinator for work. A job goes to a node with a free slot that has what the
  job needs (Docker, Playwright, a toolchain, Xcode). Of the free ones, a `preferred` node goes
  before a `fallback` one, then the node that ran the branch's last job, as it holds the branch's
  folder and installed dependencies, then the node with more free slots; none waits longer than
  30 s for a better one. `--on <node>` sends a job to one node alone. A job runs only on a node
  of its project's system, Linux or macOS (`os:` in `.mulebox.yml`). A node in dev mode, being
  set up or tried out, takes only jobs sent to it with `--on`. A job may declare its size
  (`size: {cores: 4, memory: 6GB}`); a node then fits as many jobs as its cores and memory hold,
  less what it keeps for its owner, and keeps room for a big job so small ones cannot starve it.
  A job with no size counts as one slot. A worker reaches the coordinator
  with a key that can do nothing but worker requests.
- The dashboard runs only on the coordinator. Workers send their CPU, memory and network readings
  with every heartbeat, so one page shows every node.
- One node is enough to start: it is both coordinator and worker. A second joins with
  `mulebox setup <second-node> --worker-of <first-node>`. A node can be drained, resumed and removed
  (`mulebox machine`). Run so far with a Linux node and a Mac node side by side.

## For coding agents

mulebox ships a skill for Claude Code, [SKILL.md](mulebox/client/skill/SKILL.md), that teaches an
agent to send its work through mulebox in any project. You do not install it yourself:

```sh
mulebox setup <node>           # installs the skill in every Claude config folder, updates old copies
mulebox skill status           # each copy against this mulebox's skill
mulebox skill update           # bring them up to date by hand
```

The skill is part of mulebox, so the newest skill comes with the newest mulebox:
`uv tool upgrade mulebox` (or `pipx upgrade mulebox`), then `mulebox setup <node>` upgrades the
node and the skill together. An agent whose skill is out of date is told so by mulebox itself and
updates it. Details: [install.md](docs/install.md#skill-for-coding-agents).

Agents without skills can read [docs/agents.md](docs/agents.md): everyday use, setting a project
up (`.mulebox.yml`, the agent rule), and moving GitHub Actions to mulebox runners. Point an agent
at it: "read mulebox's docs/agents.md and set this project up".

The skill also says what an agent may decide alone. It sends, follows, pauses and cancels its own
jobs. It boosts a job or moves it first only after you confirm that very question, and when a wait
is long it gives you the choices to bring it forward and never picks one itself
([Who may steer](#you-steer)).

## Security

mulebox is for one owner and the projects that owner trusts. A job runs as the node's user, with
Docker, so it is not a sandbox: read the [security model](docs/install.md#security-model) before
pointing it at a machine that holds anything else. Day to day, mulebox reaches a node with a key of its own
that gives no shell; only setup, upgrades and owner settings use your own ssh login. That key steers
only the jobs its dev machine sent; the order rules and a third lift in a row ask your 2FA code. A plain GitHub runner takes private repositories
only; a public one needs an isolated runner, a fresh confined container per job
([why](#github-actions-on-the-same-machines)). Remote access is off until you turn away mode on: a
dev machine is paired at home with a 2FA code, the relay on your VPS sees only ciphertext, and a
device from away runs and reads only its own projects' jobs ([Away from home](#away-from-home)).

## The dashboard

Live, in the browser: the line of jobs with each machine's lane, every job's stages and log as
they happen, and controls to pause, freeze, boost, reorder or cancel. It has a dark and a light
theme and follows the system's by default. Its mark is a mule's shoe drawn as a gauge; three
other marks can be picked on its Logo page, per browser. It is the owner's: through the ssh tunnel
it needs no sign-in, and its controls are not gated.

- **Top panels**: CPU over the last 5 minutes with a meter per core, or a compact view of the
  busiest cores; memory with what jobs use and swap; disk with Docker's share; network in and out;
  every machine with its slots and what it offers.
- **Jobs**: tabs for Queue, Failed, Passed and Recent, with live counts. After the node's first
  boot of a day they start empty; older jobs are in History. Each waiting row shows its usual time
  and why it stands where it does.
- **A job's page**: its stages as a waterfall with where each usually ends, its log as it happens,
  a note when it is quiet but still working, its tests per runner, its peaks of cores and memory
  under the stage they came in, and the files it kept, with a download.
- **Progress**: a running job's card has one bar and its percentage, solid when the test runner
  counts itself and soft, "about 61%", when it is an estimate from past runs, with a line naming
  where the figure comes from. Its page shows the stages as steps above the bar (each step's times
  on hover or focus) and a Stage times table on demand. A job with nothing to go by shows no bar
  rather than a wrong one.
- **Download meters** on a job's or a CI run's card: bytes, total and speed, and a warning when no
  bytes arrive for a while.
- **Pages**: Machines (every node with its state, load, network, slots, version and last contact,
  and a settings window per node for its slots, priority, dev mode, room kept for you, disk rules
  and health checks), Storage, History (search and filters you can share as a link), Statistics
  (job minutes today, by day and since the first job, by kind, project, source and machine; also
  `mulebox stats`) and Usage (every job and GitHub run keeps its peak cores, its busiest 10 s, and
  memory, with the stage they came in; the page shows each job's usual and highest peak of cores and memory on its node's
  scale, and the size that fits every run; also `mulebox usage`).
- **Holds**: a node held for someone shows who holds it and for how long, with its slots hatched
  and Release in its menu.
- **Light and dark** themes and two meter styles, remembered per browser, and a layout that works
  on a phone. Light on the node: about 0.6% of one core and 46 MB with a page open.

| | |
| --- | --- |
| ![The queue in the light theme](docs/images/queue-light.png) | ![A running job: its stages as a waterfall beside its live log](docs/images/job-dark.png) |
| The queue, light theme | A running job: stages and live log |
| ![A GitHub Actions run on a mulebox runner, with its steps](docs/images/ci-run-light.png) | ![Every machine with its state, load, slots and what it offers](docs/images/machines-dark.png) |
| A GitHub Actions run, step by step | Every machine at a glance |
| ![History with search and filters](docs/images/history-light.png) | ![How long jobs ran, today and since the first job, split into mulebox jobs and GitHub Actions, with filters for type, project, source and machine](docs/images/statistics-dark.png) |
| History, searchable | Job minutes today and since the first job, filtered by type, project, source and machine |
| ![A node's settings, Jobs tab: slots, priority, dev mode and what the node reports, each setting with mulebox's suggestion beside yours](docs/images/node-settings-dark.png) | ![The Order window in Custom mode: Arrival, Quick jobs first and Custom at the top, the switches strongest first on the left, levels for projects, a branch and a workflow on the right](docs/images/order-light.png) |
| A node's slots, priority and dev mode, with the suggestion | The order of the line: a mode, switches and levels |
| ![Holds: build-1 held whole by one dev machine with jobs waiting for it, build-2 with one slot held beside a running job, and a hold waiting in line](docs/images/holds-dark.png) | ![A finished job's Files panel: each keep entry, what was left out and why, when the files go, Download all and the fetch command](docs/images/files-light.png) |
| A node held for someone, and jobs waiting for it | The files a job kept, with a download |
| ![Running jobs and GitHub runs with their download meters: a known total, an open track and a stalled download](docs/images/downloads-dark.png) | ![Running jobs on two machines: one working, a slow download, one waiting on purpose, one asking for input and one that looks stuck](docs/images/stuck-dark.png) |
| Download meters, and one that stalled | A quiet job judged on its evidence |
| ![The Usage page: per node, each job's usual and highest peak of cores and memory as bars, and the size that fits every run](docs/images/usage-dark.png) | ![A node's settings window: Room for you, with the cores and memory kept for the owner and what jobs with a size share](docs/images/owner-room-light.png) |
| What jobs really use, and the size that fits | Room kept for you on a node that is also your PC |

A running job that has gone quiet is judged on its evidence: its output, its own CPU, what its
processes read and write, its services and its downloads. Its card says which it is: a slow
download, waiting on purpose, asking for input it will never get, or stuck. The size the Usage page
suggests can go into `.mulebox.yml` as `size: {cores: 4, memory: 6GB}`; room for you is set in the
Room for you panel of a node's settings window or with `mulebox machine config`.

### Notices in one place

Warnings, agents' requests, pauses, holds, a machine on another mulebox version and Storage's
questions are in one notices panel, opened from a mark in the header that shows how many there are
and the worst level. The panel groups them as Stops work, To answer, To know and Done lately, each
with its action: Check now, Approve, Keep it or Clean it, Resume (asked twice), Release, Copy the
command. A pause or hold says who made it (the agent and its session, the dev machine, the
project), why, since when and when it ends by itself. A notice you hide comes back the next day,
or sooner if it gets worse. Toasts say what just happened: an answer given, a pause lifted, a boost
that moved to another job.

![The notices panel open: under Stops work, build-2 resting with its fix and Check now; under To answer, example-docs idle for 16 days with Keep it and Clean it; under To know, example-app paused by Claude Code with its reason, dev machine and end time. Behind it, the line kept in sight for the resting node](docs/images/notices-light.png)

What stops work comes first in the panel, and the mark takes its colour: a resting node, a node
under its free-space reserve, a whole-node stop such as an upgrade, the last node paused, or every
node offline. No notice is drawn above the page, so nothing moves the page down.

| | |
| --- | --- |
| ![The line kept in sight: every node is stopped for an upgrade, by alice on alice-mac, with when it began and when it ends by itself 15 minutes later; running jobs finish and nothing new starts](docs/images/pauses-light.png) | ![The line kept in sight: build-1 rests and takes no job, as the disk of its cache folder is under its min_free, with the commands that free space, Check now and Open Storage; the jobs waiting for it say build-1 is resting](docs/images/resting-dark.png) |
| A whole-node stop, with who and until when | A node that rests, with its fix |

A node checks itself: free space, its folders, `git`, the job runner, Docker and Xcode. While a
check fails it rests and takes no job, or holds back only Docker or Xcode jobs; its line says so
with the node's own fix and Check now, a waiting job says which node holds it, and the Health tab
of the node's settings window lists every check and sets the least free space.

![The Health tab of a node's settings: resting since a time, each check passing or failing with its fix, and the least free space](docs/images/health-tab-light.png)

### Storage and space

The Storage page shows, per node, what mulebox holds on its disk and what happens to each part: the
disk as one ruler with the free-space reserve at its end, every project and its branch folders
with size, last job and when each goes on its own, package caches, toolchains, runners, and
Docker's totals. A folder's path can be copied, a project or branch marked to keep, and a clean
lists what it removes before anything goes. One line says whether the automatic cleanup is on,
what the last one removed and what mulebox holds against the space it may use; Run now says first
how much it removes and slims. The cleanup history lists every cleanup with why it ran, each folder
it removed and why, what it freed in Docker, the free space before and after, and any error. A
project with no job for two weeks is asked about, in the notices panel and at the top of Storage:
Keep it or Clean it. The rules are a node's settings, in the Storage tab of its settings window,
with one line that says what the values on screen would do before they are saved. All of them:
[install.md, Disk use](docs/install.md#disk-use).

| | |
| --- | --- |
| ![The Storage page on its Projects tab: a node's disk as one ruler with its reserve, the automatic cleanup and what it last did, then every project and its branch folders with what happens to each](docs/images/storage-dark.png) | ![The Storage tab of a node's settings: the space mulebox may use beside the disk floor, when unused folders go, the latest folder, cleaning up on its own, cleaning Docker too, and idle projects](docs/images/storage-settings-light.png) |
| What mulebox holds on a node, and what goes when | A node's disk settings, with what they would do |

From 80% of the space mulebox may use on a node (20 GB by default), every command an agent runs
tells it to ask you for more. With your yes it sends `mulebox storage ask --size 30GB --reason
"..."`, and the request shows under To answer within seconds: Approve, Review or Decline. Review
shows the agent's reason, who asked, and a bar of what mulebox holds, the limit now and what the
yes would add, with a sentence that follows another value as you change it, including whether the
disk would stay above its floor. Several requests for one node get one answer. The agent hears the
answer in its next command, and while a request waits it is told not to ask again.

Whether a request needs your yes is your choice, in the Agents window in the header (or `mulebox
agents ask|allow`): Ask me first, as installed, or Allow, and record it, which applies a request
at once and tells you in the notices panel, with Undo. Every change of a node's setting, asked by
an agent or made by you in the settings window or with `mulebox machine config`, goes into the
settings history on the Storage page and `mulebox storage changes`: the old and new value, who
asked and why, who confirmed, when the node took it, and Undo for a node's latest change.

When a node falls under its reserve and the rules have nothing left to remove, it stops work
under the notices mark, and you decide what goes:

| | |
| --- | --- |
| ![The line kept in sight: build-1 has 46.0 GB free, 3.0 GB under its reserve of 49.0 GB; the cleanup has nothing left to remove on its own and mulebox can free up to 3.1 GB if you say so, with Review what goes](docs/images/low-space-light.png) | ![The review window: what could go next, oldest first, four of six ticked to free 1.7 GB, which still leaves the node 1.3 GB under its reserve, with Remove and Not now](docs/images/storage-review-dark.png) |
| A node under its reserve | What could go, for you to decide |
| ![The review window for an agent's request: its reason, who asked, the space bar with what the yes adds and the 80% mark, and Approve, Another value and Decline](docs/images/ask-review-dark.png) | ![The Agents window: Ask me first or Allow, and record it, with what each does](docs/images/agents-light.png) |
| An agent's request, with the space bar | Whether agents must ask |
| ![The settings history: changes applied without asking, approved at another value, declined with a note, the Agents option and a change by hand, each with who asked and who confirmed](docs/images/settings-history-light.png) | ![The cleanup history: each cleanup with why it ran, the folders it removed and why, what Docker freed, the free space before and after, and an error](docs/images/storage-history-light.png) |
| Every setting change, with who asked and who confirmed | Every cleanup, and what it freed |

### Proof that tests ran

A finished job shows how many tests it ran. A pass with fewer tests than the last pass, or none, is
a failure, said in words under its name; a drop the agent allowed shows the agent's reason. The
job's page says what happened and what to do, with each runner beside the last pass, and underlines
the runners' own summary lines in the log.

| | |
| --- | --- |
| ![Finished jobs with their test counts: fewer tests than the last pass, a runner that ran none, a drop allowed with the agent's reason, and a job that requires a summary and printed none](docs/images/tests-light.png) | ![A job that failed on fewer tests: a banner with the command to allow it, the Tests panel per runner and the underlined summary lines in its log](docs/images/tests-job-dark.png) |
| Test counts on finished jobs | Fewer tests than the last pass, per runner |

### Many cores, a phone, and the design system

A machine with many cores can show its busiest cores and one line for the rest (compact view,
left). On a phone the page stacks into one column (right).

<p>
  <img src="docs/images/cpu-compact-light.png" alt="The CPU box in its compact view on a 32-core machine" width="68%">
  <img src="docs/images/phone-dark.png" alt="The dashboard at phone width" width="28%">
</p>

Every screen is built on one small design system, Gauge: its tokens, components and rules are in
[design-system.md](docs/design-system.md), with a reference page you can open in a browser
([specimen.html](docs/design-system/specimen.html)).

![The Gauge design system's reference page](docs/images/design-system-light.png)

All pictures come from made-up data (`tools/screenshots.py`).

### Open it from your phone, with a password

By default the dashboard opens only through an ssh tunnel from the dev machine
(`mulebox dashboard open`), so it needs no password. To open it from any device on your network,
turn on `lan` mode on the coordinator node; the page then asks for a password:

<p>
  <img src="docs/images/sign-in-light.png" alt="The sign-in page, light theme" width="48%">
  <img src="docs/images/sign-in-dark.png" alt="The sign-in page, dark theme" width="48%">
</p>

1. In `~/.config/mulebox/node.toml` on the node, under `[dashboard]`, set who may connect and the
   node's own address: `lan_range = "192.168.1.0/24"` and `lan_address = "192.168.1.50"`.
2. On the node: `mulebox dashboard password` (asks twice, at least 10 characters), then
   `mulebox dashboard firewall > firewall.sh`, read it, and `sudo sh firewall.sh`.
3. Set `mode = "lan"` under `[dashboard]` and `mulebox service restart dashboard`.
4. Open `http://192.168.1.50:8090` (the node's address) on any device in that range.

A sign-in lasts 24 hours; restarting the dashboard signs everyone out. It is plain HTTP unless you
turn on HTTPS, and a network you trust can go without the password (`lan_password = false`). It
can also be read-only (`controls = false`). All of it, step by step:
[Dashboard on the LAN](docs/install.md#dashboard-on-the-lan).

## Features

### For agents

- **One command, the same answer.** `mulebox check` runs the project's checks on a node and gives
  back the output and exit code a local run would, with your files as they are now, committed or
  not. If you change files while it runs, the result says it is stale.
- **Every job has an id.** Send it with `--detach`, keep working or end the session, and come back:
  `mulebox wait <id>` gives the output and exit code, `status <id>` where it stands, `logs <id>` its
  log. A job runs to its end even when its agent went away, and the agent's next command tells it the
  result, once.
- **Three ways to wait**: follow the job, be pinged when it ends (`mulebox events --job <id>`), or
  check back later.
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
  choices to you and never picks one itself. Not yet on the dashboard.
- **No duplicate work.** On exactly the same files, `check` joins the job already running or gives its
  result from the last 24 hours, failures included (not a cancelled or stopped job). `--again`
  forces a run.
- **Failures read fast.** A failed job ends with a short summary of the error and the stage it failed
  in (`logs <id> --summary`), with a hint when the failure reads like a lost network.
- **Every error says how to fix it.** Each error mulebox gives, on the dev machine or the node, has a
  stable code and a `fix:` line with the command that fixes it, also as JSON with `--json`; a job that
  could not start ends its log the same way. The codes are listed in [docs/errors.md](docs/errors.md).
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
  The Claude Code skill teaches it the rest; `mulebox setup` installs it, and an agent whose skill is
  out of date is told so and updates it.
- **A result on the pull request.** With `github_status: true` in `.mulebox.yml`, `check` on an
  exact pushed commit posts its result as the commit status `mulebox/<job>`, through the dev
  machine's own `gh`, so it can be a required check. Nothing on GitHub reaches in to the node.
- **Problems reported safely.** `mulebox feedback draft` writes a GitHub issue with the job's ids,
  stages and log lines, scrubbed of addresses, names and secrets; `post` files it once you read it.

### Fast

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

### Real projects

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
  ([Apple builds](docs/install.md#apple-builds-on-a-mac-node)).
- **Isolated jobs**, for code you have not read: `isolation: container` in `.mulebox.yml` runs
  each job in a fresh, confined container with no ssh key, `gh` login, mulebox config or other
  project in sight, and no Docker socket. Its compose services still work, through a narrow door
  that lets the job reach only its own containers. A node's owner can make it the floor for every
  job there (`isolation = "container"` in `node.toml`), which a project cannot lower
  ([design](docs/design.md#isolation-per-job-m231-decided-by-the-user-2026-11-14)).
- **`mulebox run -- <cmd>`** runs any command on the node; `--in <service>` runs it in a compose
  service, `--take <path>` brings a changed file, such as a lockfile, back to the dev machine.

### GitHub Actions on the same machines

- **Runners for your private repositories** (`mulebox runner register --repo <owner>/<repo>`), with
  their own labels. A CI job waits for a slot in the same line as the agents, so the node never runs
  more than its slots. It needs admin rights on the repository, as GitHub lets only admins attach a
  runner, and `gh auth login` as that account on the dev machine
  ([what a runner needs](docs/install.md#github-runners)).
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
- **Shared caches**: a runner can download through the project's package caches (`runner caches`).
- **Sized runs**: a runner's run can count as the cores and memory it uses (`runner size`).
- **On the node you pick**: give a node's runner a label of its own and name it in `runs-on:`, so a
  workflow goes to that node, such as a Mac for an iOS build ([GitHub runners](docs/install.md#github-runners)).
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
is in [install.md](docs/install.md#github-runners).

### You steer

From the CLI or the dashboard:

- **A job**: pause a waiting one (it keeps its place), freeze a running one with its containers and
  resume it where it stopped, move it to the front, up, down or to the end, cancel it.
- **A boost**: the machine's CPU and disk go to the job first. One running job per node is boosted:
  boosting another running job there takes the boost over, and the answer says which job lost it
  (`boost_taken_from` in `--json`, a toast on the dashboard). A node running a boosted job takes no
  new job, GitHub runs included. Any number of waiting jobs may be boosted; each goes first, and
  they run one by one.
- **Who may steer.** The dashboard and your own ssh login are yours and steer everything. A dev
  machine's key, which agents use all day, steers only the jobs it sent; another's job, GitHub runs
  included, is yours (`job.not_yours`). An agent boosts a job or moves it first only after you
  confirm that question. Two lifts (`boost`, `first`, `up`) of one project's jobs in a row go as
  asked; the third needs your 2FA code (`boost.code_needed`), which you type at your terminal
  (`--code -` reads it from stdin), and its answer suggests a higher level for the project instead.
  Changing the order rules from a key needs the code too (`order.code_needed`).
- **The order of the line**, in the dashboard's Order window or with `mulebox queue rules --mode`:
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

  ![Quick jobs first on build-1: four slots busy and example-app's scan in the quick place beside them; two waiting rows in the quick lane, usually 12s and 38s; one passed once by a quick job, whose next free slot is its; one not quick, as it took 9m once in its last 20 runs; and one with no usual length yet](docs/images/quick-dark.png)

- **A machine**: pause (drain) it so it finishes what runs and takes nothing new, resume it, or remove
  it. Set its slots and priority from the dashboard or `mulebox machine config`, beside a
  suggestion from its cores and memory; the change reaches its `node.toml` and counts from the
  next job, with no restart. A `preferred` node takes jobs first, a `fallback` one only when the
  others are full. Dev mode keeps a node you are trying out away from your projects' jobs. Keep
  cores and memory for yourself on a node that is also your PC: jobs that declare a size share
  only the rest.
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

  ![An upgrade as a row in build-1's line: mulebox upgrade to 9.9.9 with its steps Prepare, Send and Install done, Restart services running, the 60 s trial and Programs to come, as a waterfall with where each step usually ends; the two jobs waiting say they start once the upgrade of build-1 is done](docs/images/upgrade-light.png)

- **Clean up**: `mulebox projects` shows each project's folder and size; `project clean` removes old
  branch folders, `project reset` a whole project, on every node. Each node also cleans up on
  its own: the folder of a branch your dev machines no longer have goes at once, one unused for
  12 hours is slimmed (its installed packages and build output go, its files stay), one unused
  for 7 days goes, Docker's unused build cache and the images its jobs no longer use too, and
  past the space it may use (20 GB by default, yours to change) the oldest are slimmed, then
  removed. From 80% of it agents are told to ask you for more ([Storage and space](#storage-and-space)).
  All of it is your setting; `mulebox storage` shows what it holds and what goes when, `--history`
  every cleanup and what it removed, `storage clean` runs one now (`--no-docker` leaves Docker),
  `project keep` keeps a folder.

### Machines and safety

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
- **On your own machines**: jobs travel over ssh to machines you own, or through a relay on your
  own VPS; no cloud service, no port open to the internet.
- **A key of its own**: `mulebox setup` gives the dev machine a key for mulebox alone, limited on
  the node to mulebox's own requests and the dashboard's port: no shell, no other port, no owner
  settings. Your own ssh key and config stay as they are and are used only for setup, upgrades
  and owner changes. Taking the key's line off cuts that dev machine off (`mulebox device remove`).
- **Private by default**: files that look like secrets are never uploaded, and logs are scrubbed of
  secrets before they are stored or shown.
- **Stays in its folders**: mulebox writes and deletes only inside its own roots on a node, checked
  for links and mounts. Jobs run under systemd with limits on Linux, in a process group of their
  own on a Mac, and nothing is left behind.
- **Old logs go by themselves** after 30 days; job records stay.

## Away from home

At home your dev machine reaches the node over ssh. Away, the same commands go through a relay on
a VPS you already have, by themselves, when the node does not answer at home. The relay only
joins connections and moves bytes it cannot read: every message is encrypted end to end between
your dev machine and the node, with keys made at pairing. SSH never leaves your network, and
nothing listens for the internet at home: the node connects out to the relay, and only while you
have away mode on.

Once, in this order ([install.md, Remote access, in order](docs/install.md#remote-access-in-order)
has every step, with who does it):

1. **The relay, on your VPS**, behind the nginx or Caddy already there. `mulebox relay plan`
   shows every change first; `mulebox relay install` makes them, and puts all back if a step
   fails; `mulebox relay check m.example.com --vps vps-1` checks it from outside. Then a home
   token for your node, shown once: `sudo "$(command -v mulebox)" relay home add home`. An agent can follow
   [relay.md](docs/relay.md) from nothing; the sudo steps and DNS are yours.
2. **The node's gateway.** `mulebox setup <node>` puts it in place; one sudo step gives it a user
   of its own and the 2FA secret for your authenticator app, and another its service with the
   relay's address and the home token.
3. **Pair each dev machine, at home**: `mulebox remote pair`, with a code from your authenticator
   app. Pairing goes over the ssh you already trust, never through the relay.

Or let your agent run `mulebox remote setup` for steps 2 and 3: it does what needs no root, puts
the rest into one sudo line for you to run on the node (where you type the relay's token and scan
the 2FA code), then pairs with one code from your app.

Then, each time you leave:

```sh
mulebox away on --for 12h --vps vps-1   # at home, with a 2FA code: the gateway and the relay on
mulebox check                           # away: as at home, through the relay
mulebox away off                        # back home, or whenever in doubt; no code
```

What holds from away:

- **Your own jobs, nothing more.** On a paired dev machine, `check`, `run`, `wait`, `status`,
  `logs`, `cancel` and `fetch` reach the node through the relay with nothing to change, and the
  queue and history of its own projects can be read; uploads and downloads go on after a dropped
  connection. `fetch` brings only the files of jobs that device sent. Steering the line, holds,
  settings and the owner's commands stay at home.
- **Projects you picked.** A device uses from away only the projects on its list (`mulebox remote
  projects`); adding one asks your 2FA code once, taking one off asks none.
- **Walled jobs.** A job sent from away always runs in a container of its own, walled off from your
  home network: its only way out is a proxy of mulebox's that reaches public addresses, never your
  LAN, router or the node's own services. A compose job runs from away walled the same way,
  services included, for projects you allow (`mulebox remote projects --compose-on`, with a code);
  Apple jobs and services that build their image stay at home.
- **Paired at home only**, over the SSH it already trusts, never through the relay, with a 2FA code
  from your authenticator app. The trust root and the 2FA secret live on the node under a user of
  their own, out of jobs' reach. A device's trust ends after 30 days unused or 90 in all, and
  `mulebox remote revoke` ends it at once, mid-stream too.
- **A relay that reads nothing**: it only joins connections and moves bytes wrapped in mulebox's
  own mutual TLS, which it cannot read or change; it keeps no payload, is off until you switch it
  on, and answers 404 to everything else ([docs/relay.md](docs/relay.md)).
- **A gateway that dials out**: on the node, the gateway runs as its own user and connects out to
  the relay only while away mode is on; nothing listens for the internet. Each request is checked
  against the device's certificate and written to an audit log, within limits you set
  (`mulebox remote-gateway limits` on the node).

## Commands

Every command has its own help: `mulebox --help` lists them, `mulebox <command> --help` explains
one. `<node>` is a node's ssh name, `<id>` a job's id, which every job gets and every
command prints. The ones you and your agents use:

**Run jobs**, from a project folder:

| Command | What it does |
| --- | --- |
| `mulebox init` | write `.mulebox.yml` from the project's own files |
| `mulebox check [job]` | run a job from `.mulebox.yml` (default `check`) on a node; exits with its exit code. `--detach` returns at once with the id, `--again` runs even on files already tested, `--on <node>` on that node alone, `--fewer-tests "<why>"` lets a pass with fewer tests count, `--from-stage <stage>` reruns a failed compose job in its kept containers, `--keep <path>` brings files it made back for `mulebox fetch`, `--shard <name>` runs one shard of a sharded job |
| `mulebox run -- <cmd>` | run any command there, once; `--in <service>` runs it in a compose service, `--bare` without setup and containers, `--take <path>` brings a file it made back |
| `mulebox hold <node> [-- <cmd>]` | hold a node for yourself: it waits in line, then no job starts there until your command ends or Ctrl-C; `--slots N` for part of it, `--for 30m`, `--next` to go first, `--reason` |
| `mulebox release <id>` | let go of a hold |
| `mulebox fetch <id>` | bring the files a job kept (`keep:`, `--keep <path>`) into `.mulebox/files/<id>/` |
| `mulebox warm` | get toolchains, images, caches and installs ready ahead of a job |
| `mulebox doctor` | check the project and the node before sending anything; changes nothing |
| `mulebox contract` | how this project works through mulebox, written for agents |

**Follow jobs**:

| Command | What it does |
| --- | --- |
| `mulebox queue` | what is running, waiting and recently finished, why a job waits, its place and its start estimate; `--watch` full screen, `--json` |
| `mulebox status <id>` | one job's state, stage, progress, last line and usual length; when waiting, its place, start estimate and what would bring it forward |
| `mulebox wait <id>` | wait for a job and end with its result and exit code, as `check` would |
| `mulebox events --job <id>` | a job's changes of state as lines, for agents that want to be pinged |
| `mulebox logs <id>` | a job's log; `--summary` gives only the failure summary |
| `mulebox ok <id>` | answer a long job's question: all is well, let it go on |
| `mulebox projects` | every project that has run, with its folder and size on the node |
| `mulebox stats` | how long jobs ran, today, by day and in total |
| `mulebox history` | finished jobs, newest first: this project's unless `--all`, with `--result`, `--job`, `--search` and `--json` |
| `mulebox usage` | the peak cores and memory each job really used, and a size that fits it |

**Steer the line**:

| Command | What it does |
| --- | --- |
| `mulebox cancel <id>` | cancel a job |
| `mulebox pause <id>`, `resume <id>` | hold a waiting job, or freeze a running one, and let it go again |
| `mulebox first`, `up`, `down`, `last <id>` | move a waiting job in line; `--code` for a third lift in a row from a dev machine's key |
| `mulebox boost <id>`, `normal <id>` | give a job the machine first (one running job per node), and end that; `--code` as above, `--json` |
| `mulebox queue rules` | show or set the order of the line: `--mode arrival\|quick\|custom`, levels, aging, fair turns, shortest first, the quick switches; `--code` from a dev machine's key |
| `mulebox project pause`, `resume`, `paused` | hold all of a project's jobs and CI runs for a while; `--reason` says why (required for an agent), and `paused` shows who |
| `mulebox project priority <project> [level]` | a project's level in line: low, normal, high or -3 to 3 |
| `mulebox project clean`, `reset` | remove old branch folders, or a project's whole folder, on every node |
| `mulebox project keep <project>` | keep a project's folders, or a branch's, from the automatic cleanup |
| `mulebox storage` | what mulebox holds on each node, and what goes when; `--history` every cleanup, `clean` runs one now |
| `mulebox storage ask --size 30GB --reason "..."` | an agent, with your yes: more space for mulebox on a node |
| `mulebox storage requests`, `approve`, `decline` | answer agents' requests (`--size` for another value, `--note` for the agent) |
| `mulebox storage changes`, `undo <id>` | every setting change with who asked and who confirmed; undo the latest |
| `mulebox agents ask\|allow` | whether an agent's request waits for your yes or applies at once, recorded |

**Machines and setup**:

| Command | What it does |
| --- | --- |
| `mulebox setup <node>` | install or upgrade mulebox on a node from the dev machine; `--when-idle` waits for running jobs, `--queued` waits its turn in line (`--behind` behind the jobs waiting), `--now` stops them, `--worker-of <coordinator>` adds a worker, `--dev` in dev mode |
| `mulebox machine list`, `drain`, `resume`, `remove`, `check` | every node, online or not, resting with the fix; stop one taking jobs, bring it back, forget it; run its health checks now |
| `mulebox machine config <node>` | a node's slots, priority, dev mode, room kept for its owner and disk settings, applied from its next job |
| `mulebox service status`, `restart`, `logs` | on a node: mulebox's own services, systemd or launchd |
| `mulebox device add`, `list`, `remove` | mulebox's own key on this dev machine, made by `setup`; `remove` cuts it off |
| `mulebox dashboard open` | the dashboard in your browser, through an ssh tunnel |
| `mulebox dashboard password`, `firewall`, `cert` | on the node: sign-in, firewall and HTTPS for `lan` mode |
| `mulebox runner register`, `unregister` | add or remove a GitHub Actions runner; `--isolated` for a fresh container per job |
| `mulebox runner caches`, `size` | let a runner use a project's package caches; the cores and memory its run counts as |
| `mulebox skill install`, `update`, `status` | the agent skill in your Claude config folders |
| `mulebox feedback draft`, `post` | report a problem as a GitHub issue, scrubbed of private data first |
| `mulebox version` | this mulebox's version |

**Remote access** ([Away from home](#away-from-home)):

| Command | What it does |
| --- | --- |
| `mulebox remote setup` | at home: remote access set up step by step, the root steps as one sudo line for you, then pairing |
| `mulebox remote pair`, `list`, `status`, `revoke` | pair this dev machine at home for remote access, with your authenticator app; see and revoke paired devices |
| `mulebox remote projects` | the projects a device may use from away; adding one asks your code, `--compose-on` allows its compose jobs |
| `mulebox away on`, `off`, `status` | at home, from the dev machine: remote access on for a time (the node's gateway and the relay together, with your 2FA code), off at once (no code), and where it stands |
| `mulebox remote-gateway away on`, `off`, `status`, `limits` | on the node: the gateway's lock alone, and the limits per device; turning it on or raising a limit asks your 2FA code |
| `mulebox relay plan`, `install`, `check`, `uninstall` | on your VPS: every change before it is made, then the relay behind its nginx or Caddy; check it end to end ([docs/relay.md](docs/relay.md)) |
| `mulebox relay on`, `off`, `status`, `home` | on your VPS: switch the relay by hand, see who is connected, add a home's token |

The rest of `mulebox --help` (`rpc`, `worker`, `coordinator`, `runner-hook` and others) is what
mulebox runs on the nodes itself; you do not call those.

## Documentation

| Page | For |
| --- | --- |
| [getting-started.md](docs/getting-started.md) | the first install and the first project, in order |
| [install.md](docs/install.md) | node, dev machine, upgrades, more nodes, GitHub runners, the dashboard, disk use, pairing and the gateway for remote access |
| [relay.md](docs/relay.md) | remote access: the relay on your VPS, step by step |
| [agents.md](docs/agents.md) | everyday commands, every `.mulebox.yml` field, the agent rule |
| [errors.md](docs/errors.md) | every error code, with its fix |
| [troubleshooting.md](docs/troubleshooting.md) | what an error means and what to do |
| [design.md](docs/design.md) | how it works and why |
| [design-system.md](docs/design-system.md) | the dashboard's look: tokens, components, rules |
| [phases.md](docs/phases.md) | the roadmap: what is open |
| [phases-done.md](docs/phases-done.md) | the roadmap's finished work, in full |
| [releasing.md](docs/releasing.md) | CI and releases, for maintainers |

## Development

Requires Python 3.12 or newer, and Node.js 22 with npm for the dashboard's front end (`web/`,
[web/README.md](web/README.md)): from a checkout, `mulebox setup` builds it and stops without npm,
and the dashboard shows no page until it is built.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/mulebox --version
.venv/bin/python -m pytest              # includes the file-size check
.venv/bin/python -m pytest -n auto      # same, in parallel (about 5x faster)
.venv/bin/python tools/check_line_counts.py
(cd web && npm ci && npm run build)    # the dashboard's page, into mulebox/dashboard/app/
.venv/bin/python tools/screenshots.py   # the README's pictures, from the dashboard's stand-in data
```

After a VERSION bump, rerun the `pip install -e` step: the installed metadata keeps the old
version until then and the version test fails.

CI and the release process: [docs/releasing.md](docs/releasing.md). Rules for contributors and
agents: [AGENTS.md](AGENTS.md). Every change bumps [VERSION](VERSION) and adds an entry to
[PROJECT_LOG.md](PROJECT_LOG.md).

## License

[MIT](LICENSE).
