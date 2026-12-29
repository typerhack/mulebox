# The dashboard

Live, in the browser: the line of jobs with each machine's lane, every job's stages and log as
they happen, and controls to pause, freeze, boost, reorder or cancel. It has a dark and a light
theme and follows the system's by default. Its logo is a mule's
head; Settings, Logo has four others, and the pick is for every browser and bar icon. It is the owner's: through the ssh tunnel
it needs no sign-in, and its controls are not gated.

- **Settings**: every setting is in one window, opened by the gear in the header: the queue's
  Order, each node's settings (Nodes), each node's disk rules (Storage), Retiring, GitHub CI, Light jobs, Fresh data, Docker
  mirrors, Agents, Password, 2FA, Bar icon, Logo, and This browser (theme, meters, the CPU box's view). The open category unfolds its parts,
  with a line per node, each saying its state in words; one search finds a setting by its words
  across all of them. One Save sends what changed, each to where it is kept, and says where a
  change lands (a node takes it on its next job); what is set for this browser applies at once.
  The buttons where settings used to be (Order and GitHub CI on the Jobs box, a node's settings
  button on Machines, Settings on the Storage page's cleanup line) open the window at that place.
- **Light jobs** (in Settings): the jobs mulebox runs beside the slots because they hardly use a
  node, the ones it still measures and the ones that need a slot, each with what its last runs
  used. It decides by itself; a switch makes a job always take a slot, or takes a node's light
  place away. "Light job settings" in a light job's three dots opens it there
  ([how it is judged](features.md#light-jobs)).
- **Fresh data** (in Settings): what projects keep [fresh on each node](features.md#downloads), such as a
  scanner's list of vulnerabilities: each copy's age against the oldest its project allows, its last failure and
  when the node fetches it next. Fetch now gets it at once; a switch stops an entry on every node.
- **Bar icon** (in Settings): mulebox's icon in each machine's [desktop bar](desktop-bar.md), a row a
  machine: shown, hidden or not installed, with the one command to run there or to give your agent.
  The node that serves the page has switches in place of a command.
- **Docker mirrors** (in Settings): every node's list and each project's own stand under the
  category. A list shows exactly the order a job tries: a project's own sources on top, then what
  is left of every node's, locked. Drag a source by its handle (or Space and the arrows on it),
  or use its three dots; the Add field checks an address as you type, as the node does. A change
  waits for Save; removing Docker Hub (`docker.io`) from every node's list asks first. Each list
  shows its changes with who made them: you on the dashboard, an agent, or mulebox in a terminal.

- **Top panels**: CPU over the last 5 minutes with a meter per core, or a compact view of the
  busiest cores; memory with what jobs use and swap; disk with Docker's share; network in and out;
  every machine with its slots; press "What it offers" for every label a job can ask for, grouped
  by what it is for, with a button to copy them. From
  three machines on each is three short lines, and the box keeps its height.
- **Jobs**: tabs for Queue, Failed, Passed and Recent, with live counts. After the node's first
  boot of a day they start empty; older jobs are in History. Each waiting row shows its kind (as in
  History), when it should start ("Starts in about"), its usual time and why
  it stands where it does. A GitHub run likely to pass its time limit says so, and a row's three
  dots say what would start it sooner. One that downloads before it takes a slot says how much has
  come and how fast; where the tool gives no amount, what it printed last and how long ago. When a running job ends, its card's
  turning ring closes into the passed, failed or cancelled icon and its card says the result and
  time, then holds a moment (5 s, a failure 8 s, a cancel 4 s; longer while the pointer or the
  focus is on it, and only while the page is in view) before it leaves its lane. The tab that
  lists it carries its icon until that tab is opened, for a person who looked away.
- **A job's page**: a line under its title naming its kind and what that means for it ("Full gate
  for main.", "Related, for check.", a smart CI run's "skipped" with the job its skip rested on and
  the time saved; on a CI run's Steps the node's answer under the step that asked, and "Skipped:
  passed on the node" on each step the node can show it skipped); its stages as a waterfall with where each usually ends, its log as it happens,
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
  and a button per node opening its settings: slots, dev mode, boosts at once, downloads at once, room kept for you and the
  least free space; its disk rules are in Settings, Storage), Storage, History (a table of finished jobs with a Kind column: Full gate, Related, Ordinary, CI
  run with what the node answered a smart CI run and the time a skip saved, Upgrade; a period, Today to Last 30 days or two
  dates, with its count; search and filters you can share as a link), Statistics
  (job minutes today, by day and since the first job, by kind, project, source and machine; also
  `mulebox stats`; its Docker images tab says what each source of images gave: how much, how fast, and what it could not serve) and Usage (every job and GitHub run keeps its peak cores, its busiest 10 s, and
  memory, with the stage they came in; the page shows each job's usual and highest peak of cores and memory on its node's
  scale, and the size that fits every run; also `mulebox usage`).
- **Pauses**: "Pause all machines" under Queue actions, or one node's own button. The running jobs finish and nothing
  new starts, GitHub runs included, until you resume; the button reads "Paused" (or "1 of 2 paused") meanwhile.
- **Holds**: a node held for someone shows who holds it and for how long, with its slots hatched
  and Release in its menu.
- **Light and dark** themes and two meter styles, remembered per browser, and a layout that works
  on a phone. On a slow line its empty boxes show at once, and a browser keeps the page's script until an upgrade changes it. Light on the node: about 0.6% of one core and 46 MB with a page open.

| | |
| --- | --- |
| ![The queue in the light theme](images/queue-light.png) | ![A running job: its stages as a waterfall beside its live log](images/job-dark.png) |
| The queue, light theme | A running job: stages and live log |
| ![A GitHub Actions run on a mulebox runner, with its steps](images/ci-run-light.png) | ![Every machine with its state, load, slots and what it offers](images/machines-dark.png) |
| A GitHub Actions run, step by step | Every machine at a glance |
| ![History with search and filters](images/history-light.png) | ![How long jobs ran, today and since the first job, split into mulebox jobs and GitHub Actions, with filters for type, project, source and machine](images/statistics-dark.png) |
| History, searchable | Job minutes today and since the first job, filtered by type, project, source and machine |
| ![Statistics on Docker images: each source in the order it is asked, with how much came from it, images served, speed, and what it passed on](images/statistics-images-light.png) | |
| What Docker Hub and each mirror gave | |
| ![The Settings window on Nodes, build-1: slots, dev mode and boosts, each setting with mulebox's suggestion beside yours, the categories down the left with one line per node](images/node-settings-dark.png) | ![The Settings window on Order's Rules, in Custom mode: the rules strongest first with their switches, Order's parts unfolded on the left with the levels set for projects, a branch and GitHub runs](images/order-light.png) |
| A node's slots and dev mode, with the suggestion | The order of the line: a mode, switches and levels |
| ![Holds: build-1 held whole by one dev machine with jobs waiting for it, build-2 with one slot held beside a running job, and a hold waiting in line](images/holds-dark.png) | ![A finished job's Files panel: each keep entry, what was left out and why, when the files go, Download all and the fetch command](images/files-light.png) |
| A node held for someone, and jobs waiting for it | The files a job kept, with a download |
| ![Running jobs and GitHub runs with their download meters: a known total, an open track and a stalled download](images/downloads-dark.png) | ![Running jobs on two machines: one working, a slow download, one waiting on purpose, one asking for input and one that looks stuck](images/stuck-dark.png) |
| Download meters, and one that stalled | A quiet job judged on its evidence |
| ![The Usage page: per node, each job's usual and highest peak of cores and memory as bars, and the size that fits every run](images/usage-dark.png) | ![The Settings window on Nodes, build-1: Room for you, with the cores and memory kept for the owner and what jobs with a size share](images/owner-room-light.png) |
| What jobs really use, and the size that fits | Room kept for you on a node that is also your PC |
| ![The queue with its start estimates: two running jobs, waiting rows with when each should start, a CI run likely to pass GitHub's limit with Boost beside it, and one whose start is not known](images/starts-light.png) | ![The panel of what build-1 offers: its labels under Runs, Package caches, Toolchains, Keeping jobs apart and mulebox's own, with Copy the labels](images/offers-dark.png) |
| When each waiting job should start | What a machine offers, label by label |
| ![Settings on Light jobs: each node's light place with its switch, and the jobs that run beside the slots with what their last runs used](images/light-jobs-light.png) | ![Settings on Docker mirrors, every node's list: Docker Hub, then a mirror, with a field to add another and who changed the list](images/mirrors-dark.png) |
| Light jobs, found by mulebox itself | Where Docker images come from, in order |
| ![Settings on Where jobs go: the nodes in the order they are tried, how long a job waits before the next may take it, and what agents may pick](images/where-jobs-go-light.png) | ![The Remote access page: the relay with its switch, dev machines away and nodes in other places as lines into the relay and home, and the paired devices](images/remote-dark.png) |
| Which node a job goes to first | Remote access, and what moves through it |
| ![Settings on Bar icon: build-1, which serves the page, with switches for its icon and notifications; build-2 hidden and mac-1 not installed, each with the command to run there](images/bar-icon-light.png) | ![mulebox's panel in GNOME's top bar: running jobs, the waiting list, History, the list to cancel from and what needs you, dark and light](images/bar-panel.png) |
| The bar icon of every machine | The queue from your desktop's bar |

A running job that has gone quiet is judged on its evidence: its output, its own CPU, what its
processes read and write, its services and its downloads. Its card says which it is: a slow
download, waiting on purpose, asking for input it will never get, or stuck. A quiet job that is
fine says so on the same line, in ink: "Quiet, still working" with what of its own moves, or
"Quiet, as usual" when its passed runs were as quiet in that stage; its Output row then keeps its
ink. A line of a test runner's dots is never shown as the Output line: the card counts them as
tests passed so far. A boosted job whose tasks hardly wait for a core says "Boosted, using
what it asks", with how much they waited in the last 10 s, so a low CPU figure is not read as a
boost that does nothing; `mulebox status` says the same. The size the Usage page
suggests can go into `.mulebox.yml` as `size: {cores: 4, memory: 6GB}`; room for you is set in the
Room for you panel of a node's settings (Settings, Nodes) or with `mulebox machine config`.
On a Linux node with the mulebox-slices service (install.md, Job slices), the Job slices panel
there turns slices on, so a boost reaches a job's containers too, and sets how much all jobs
together weigh against your own session (50 of its 100 by default).

A related run (`mulebox check related`, only the tests a change reaches) is marked "Related, for
check" while it runs or waits, and ends as "Related passed", "Related failed" or "No test reached",
never the green of a pass: it is not a pass of the gate. A full run of the job CI asks about is
marked "Full gate" throughout; its pass is the one that counts. A job's page says so in a sentence
under its name.

| | |
| --- | --- |
| ![Waiting jobs that download before they take a slot: images with their amount and speed, a browser with what has come so far, a step that gives no amount with its last output, one downloaded and ready, one waiting for its turn](images/waiting-downloads-dark.png) | ![Settings on Fresh data: by project, each copy's age against the oldest allowed, a failed fetch with its reason, one switched off and one being fetched, with Fetch now](images/fresh-data-light.png) |
| Downloads while jobs wait, so the slots are for work | Data kept fresh between jobs |

## Notices in one place

Warnings, agents' requests, pauses, holds, a machine on another mulebox version and Storage's
questions are in one notices panel, opened from a mark in the header that shows how many there are
and the worst level. The panel groups them as Stops work, To answer, To know and Done lately, each
with its action: Check now, Approve, Keep it or Clean it, Resume (asked twice), Release, Copy the
command. A pause or hold says who made it (the agent and its session, the dev machine, the
project), why, since when and when it ends by itself. A notice you hide comes back the next day,
or sooner if it gets worse. Toasts say what just happened: an answer given, a pause lifted, a boost
that moved to another job.

![The notices panel open: under Stops work, build-2 resting with its fix and Check now; under To answer, example-docs idle for 16 days with Keep it and Clean it; under To know, example-app paused by Claude Code with its reason, dev machine and end time. Behind it, resting node in the Machines box](images/notices-light.png)

What stops work comes first in the panel, and the mark takes its colour: a resting node, a node
under its free-space reserve, a whole-node stop such as an upgrade, the last node paused, or every
node offline. No notice is drawn above the page, so nothing moves the page down.

| | |
| --- | --- |
| ![The notices panel: under Stops work, every node is stopped for an upgrade, by alice on alice-mac, with when it began and when it ends by itself 15 minutes later; running jobs finish and nothing new starts](images/pauses-light.png) | ![The notices panel: under Stops work, build-1 rests and takes no job, as the disk of its cache folder is under its min_free, with the commands that free space, Check now and Open Storage; the jobs waiting for it say build-1 is resting](images/resting-dark.png) |
| A whole-node stop, with who and until when | A node that rests, with its fix |

A node checks itself: free space, its folders, `git`, the job runner, Docker and Xcode. While a
check fails it rests and takes no job, or holds back only Docker or Xcode jobs; its line says so
with the node's own fix and Check now, and a waiting job says which node holds it. The least free
space is a node's setting, under Settings, Nodes, where its line says whether its checks pass.

## Whether the node reaches the internet

A small mark in the header, beside the notices mark, says whether the nodes reach the internet.
While they do it is one quiet cloud. When no node does, it turns red and says "No internet" (with
since when on a wide screen); when a node reaches only some of what jobs need, or one of several
nodes has none, amber, naming what is out or the node. A node checks by itself every 30 s,
lightly and beside its jobs, that Docker Hub, PyPI, npm, GitHub and the first of its Docker
mirrors answer; it takes two failed checks in a row to turn red, so it does so within a minute
and never for one lost packet. When the page has not heard from the node for 90 s the mark is a
dashed circle: not known, never shown as connected. Press the mark for each host, what it is for,
how it answered and when, and Check now. No internet is also a notice under Stops work, and when
it is back a toast and a line under Done lately say how long it was out.

## Remote access

The page behind the mark left of the internet cloud, at home. [Away from home](away.md) says how to set
remote access up; this is what you see of it.

![Remote access on the node's dashboard: the relay with how long it is on and its switch, the route from each machine through the relay to home, what moves now, and the paired devices](images/remote-dark.png)

The mark says how things stand on every page:

- **a grey, crossed-out relay icon**: remote access is off;
- **grey, "Connecting"**: it is on and the relay does not answer yet;
- **"Away until 21:30"** or **"Always connected"**: on and connected;
- **"2 relays on"**: [several](away.md#more-than-one-relay), in amber when one is out of reach;
- **amber, "Relay unreachable"**: the fix is under Notices.

On a phone the mark is its icon alone.

The page, from the top:

- **Your relay, with a switch.** On for a time or until you turn it off, with your code; off at once, with
  none. The relay on the VPS is started from a dev machine, as the node has no way into the VPS
  ([Always connected, and the relay's switch](away.md#always-connected-and-the-relays-switch)).
- **The route.** Each dev machine away and each node in another place has a line into the relay, with beads
  on it only while bytes move. One line leads home.
- **Active now**: what moves through the relay at this moment.
- **Tabs**: Devices, with what each may do and Revoke; Device history; Settings, the limits; the Audit log;
  and Settings history.

A job or an upgrade asked from away has the relay icon on its card, with the machine in its tooltip.

Some of it waits for you under Notices:

- **To answer**: a question from a machine away, and the alarm that somebody used the
  [decoy](relay.md#a-decoy) on a relay's VPS.
- **To know**: what you allowed from away, with Take back; a pairing that ends soon; a relay that is no longer
  watched for a break-in.

![The notices panel: under To answer, somebody used the decoy token of two relays' VPSes, with when, from which address and what to do](images/relay-alarm-light.png)

Away from home, `mulebox dashboard open` serves the page from your dev machine, with a [Remote access page of
its own](away.md#the-dashboard-from-away): what this machine may do, and the relay's switch.

## When there is nothing to show

When the page has no queue to show, it says why, and gives the one step that helps: the node is updating, mulebox is
turned off there, the relay is off, this machine is no longer paired. Where two reasons are possible it
names both. A page that has a queue keeps it on screen and says that it is not connected. An address
or a job that does not exist, and too many wrong passwords, have a page of their own too.

![A dashboard opened away from home while the relay is off: what is off, that jobs go on, and Start the relay](images/relay-off-light.png)

## Storage and space

The Storage page shows, per node, what mulebox holds on its disk and what happens to each part: the
disk as one ruler with the free-space reserve at its end, every project and its branch folders
with size, last job and when each goes on its own, package caches, toolchains, runners, and
Docker's totals. A folder's path can be copied, a project or branch marked to keep, and a clean
lists what it removes before anything goes. One line says whether the automatic cleanup is on,
what the last one removed and what mulebox holds against the space it may use; Run now says first
how much it removes and slims. The cleanup history lists every cleanup with why it ran, each folder
it removed and why, what it freed in Docker, the free space before and after, and any error. A
project with no job for two weeks is asked about, in the notices panel and at the top of Storage:
Keep it or Clean it. The rules are a node's settings, under Storage in the Settings window,
with one line that says what the values on screen would do before they are saved. All of them:
[install.md, Disk use](install.md#disk-use).

| | |
| --- | --- |
| ![The Storage page on its Projects tab: a node's disk as one ruler with its reserve, the automatic cleanup and what it last did, then every project and its branch folders with what happens to each](images/storage-dark.png) | ![The Settings window on Storage, build-1: the space mulebox may use beside the disk floor, when unused folders go, the latest folder, cleaning up on its own, cleaning Docker too, and idle projects](images/storage-settings-light.png) |
| What mulebox holds on a node, and what goes when | A node's disk settings, with what they would do |

From 80% of the space mulebox may use on a node (20 GB by default), every command an agent runs
tells it to ask you for more. With your yes it sends `mulebox storage ask --size 30GB --reason
"..."`, and the request shows under To answer within seconds: Approve, Review or Decline. Review
shows the agent's reason, who asked, and a bar of what mulebox holds, the limit now and what the
yes would add, with a sentence that follows another value as you change it, including whether the
disk would stay above its floor. Several requests for one node get one answer. The agent hears the
answer in its next command, and while a request waits it is told not to ask again.

Whether a request needs your yes is your choice, under Agents in the Settings window (or `mulebox
agents ask|allow`): Ask me first, as installed, or Allow, and record it, which applies a request
at once and tells you in the notices panel, with Undo. Every change of a node's setting, asked by
an agent or made by you in the Settings window or with `mulebox machine config`, goes into the
settings history on the Storage page and `mulebox storage changes`: the old and new value, who
asked and why, who confirmed, when the node took it, and Undo for a node's latest change.

When a node falls under its reserve and the rules have nothing left to remove, it stops work
under the notices mark, and you decide what goes:

| | |
| --- | --- |
| ![The notices panel: under Stops work, build-1 has 46.0 GB free, 3.0 GB under its reserve of 49.0 GB; the cleanup has nothing left to remove on its own and mulebox can free up to 3.1 GB if you say so, with Review what goes](images/low-space-light.png) | ![The review window: what could go next, oldest first, four of six ticked to free 1.7 GB, which still leaves the node 1.3 GB under its reserve, with Remove and Not now](images/storage-review-dark.png) |
| A node under its reserve | What could go, for you to decide |
| ![The review window for an agent's request: its reason, who asked, the space bar with what the yes adds and the 80% mark, and Approve, Another value and Decline](images/ask-review-dark.png) | ![The Settings window on Agents: Ask me first or Allow, and record it, with what each does](images/agents-light.png) |
| An agent's request, with the space bar | Whether agents must ask |
| ![The settings history: changes applied without asking, approved at another value, declined with a note, the Agents option and a change by hand, each with who asked and who confirmed](images/settings-history-light.png) | ![The cleanup history: each cleanup with why it ran, the folders it removed and why, what Docker freed, the free space before and after, and an error](images/storage-history-light.png) |
| Every setting change, with who asked and who confirmed | Every cleanup, and what it freed |

### Retired projects

A project you no longer watch (an example, a drill, finished work) can be retired: it leaves the
everyday views (Usage, Storage's lists, Statistics, Settings under Order, the filters and pickers) and
its space is freed on every node: its branch folders and repository, its own package caches, its
kept files and its last snapshot. Its job history and logs stay, and so do its Docker images. The Retire button (an archive icon) is on each project's row on Storage and Usage, beside
Keep it and Clean it on an idle project's question, and above History when it is filtered to one
project; it lists what goes on each node and what stays, warns when kept files would go (they
cannot be made again), says what stops it (a job of the project in the line or running), and takes
an optional reason. A node that is offline frees the space when it is back; a node on an older
mulebox keeps its files, and the row says so.

Storage's Retired tab lists the projects retired now, with who retired them (you, an agent with
`mulebox project retire`, or mulebox by itself), when and why, what each node freed, a link to
their jobs in History and Bring back. The Retired page (`#/retired`) lists every retirement, the
ended ones too, with how each ended: brought back by hand, or by a new job, which brings a project
back by itself and starts it cold. A retired project's jobs stay in History, marked Retired, and a
job's page says when its kept files went with the project.

A project can also retire by itself after 15, 30 or 60 days with no job, set under Retiring in the
Settings window (off as installed); projects with kept files are left out unless you include them,
and a project you keep never retires by itself. Three days before, a notice under To know names the
project and when, with Keep it, which starts its count again.

## Proof that tests ran

A finished job shows how many tests it ran. A pass with fewer tests than the last pass, or none, is
a failure, said in words under its name; a drop the agent allowed shows the agent's reason. The
job's page says what happened and what to do, with each runner beside the last pass, and underlines
the runners' own summary lines in the log.

| | |
| --- | --- |
| ![Finished jobs with their test counts: fewer tests than the last pass, a runner that ran none, a drop allowed with the agent's reason, and a job that requires a summary and printed none](images/tests-light.png) | ![A job that failed on fewer tests: a banner with the command to allow it, the Tests panel per runner and the underlined summary lines in its log](images/tests-job-dark.png) |
| Test counts on finished jobs | Fewer tests than the last pass, per runner |

## Many cores, a phone, and the design system

A machine with many cores can show its busiest cores and one line for the rest (compact view,
left). On a phone the page stacks into one column (right).

<p>
  <img src="images/cpu-compact-light.png" alt="The CPU box in its compact view on a 32-core machine" width="68%">
  <img src="images/phone-dark.png" alt="The dashboard at phone width" width="28%">
</p>

Every screen is built on one small design system, Gauge: its tokens, components and rules are in
[design-system.md](design-system.md), with a reference page you can open in a browser
([specimen.html](design-system/specimen.html)).

![The Gauge design system's reference page](images/design-system-light.png)

All pictures come from made-up data (`tools/screenshots.py`).

## Open it from your phone, with a password

By default the dashboard opens only through an ssh tunnel from the dev machine
(`mulebox dashboard open`), so it needs no password. Away from home the same command opens it through
the relay ([away.md](away.md)). To open it from any device on your network,
turn on `lan` mode on the coordinator node; the page then asks for a password:

<p>
  <img src="images/sign-in-light.png" alt="The sign-in page, light theme" width="48%">
  <img src="images/sign-in-dark.png" alt="The sign-in page, dark theme" width="48%">
</p>

1. In `~/.config/mulebox/node.toml` on the node, under `[dashboard]`, set who may connect and the
   node's own address: `lan_range = "192.168.1.0/24"` and `lan_address = "192.168.1.50"`.
2. On the node: `mulebox dashboard password` (asks twice, at least 10 characters), then
   `mulebox dashboard firewall > firewall.sh`, read it, and `sudo sh firewall.sh`.
3. Set `mode = "lan"` under `[dashboard]` and `mulebox service restart dashboard`.
4. Open `http://192.168.1.50:8090` (the node's address) on any device in that range.

A sign-in ends after 7 days unused, and after 30 days at most; an upgrade or restart keeps it. The ssh tunnel never asks. It is plain HTTP unless you
turn on HTTPS, and a network you trust can go without the password (`lan_password = false`). It
can also be read-only (`controls = false`).

From then on the password is under Settings, Password: set, change or remove it, or sign every other
browser out. It applies at once, with no restart. Setting the first one there takes the six-digit
code from your authenticator app ([Two-factor codes](install.md#two-factor-codes)), so nobody else on your
network can lock you out; the secret behind the code is on the node and in
the app on your phone, not on the dev machine. Without 2FA, use the command on the node. An agent can ask you to set
one: you get a notice and type it yourself.

| | |
| --- | --- |
| ![Settings on Password with one set: three browsers signed in, and Change, Sign out everywhere and Remove, each with its own button](images/password-light.png) | ![Settings on Password with none set, opened from an agent's ask: who asked and why, the new password twice and the code from the authenticator app](images/password-ask-dark.png) |
| The password, changed or removed at once | An agent asked; you type it |

All of it, step by step:
[Dashboard on the LAN](install.md#dashboard-on-the-lan).
