# Installing mulebox

New here? [getting-started.md](getting-started.md) gives the order; this page has the details.

mulebox has two sides:

- **Node** (Linux with systemd, Ubuntu first; for macOS, see [A Mac as a node](#a-mac-as-a-node)): runs
  the coordinator (the queue) and a worker (runs the jobs) as user services, on one machine, for
  one user. More nodes join as workers of that coordinator (section "More machines").
- **Dev machine** (macOS or Linux): the `mulebox` client that agents call. It reaches the build
  machine over ssh.

Examples below use the node `build-1` and the user `alice`.

## Requirements

Node:

- Linux with systemd; `systemctl --user` must work for the user (log in over ssh or a
  desktop session; `su` does not start a user manager).
- git. On Ubuntu/Debian: `sudo apt-get install git`.
- Python 3.12 or newer with `venv` support. On Ubuntu/Debian: `sudo apt-get install
  python3-venv`; a fresh Ubuntu does not have it.
- Network access to PyPI for mulebox's dependencies.
- An address that does not change: reserve it on your router (DHCP reservation) or set a static
  one. The dev machine, other machines and the LAN dashboard reach it there, and a new address after a
  reboot or reconnect makes it unreachable. Details and how to recover:
  [Give every machine a fixed address](setup.md#give-every-machine-a-fixed-address).

Dev machine:

- mulebox (section 2), and ssh access to the node with a key
  (an entry in `~/.ssh/config` such as `Host build-1` keeps commands short). Log in once by
  hand so the machine's host key is known: mulebox's ssh never prompts, so a key with a
  passphrase must be in your ssh agent.

## 1. Install on the node

With mulebox on the dev machine (section 2), one command:

```sh
mulebox setup build-1      # or alice@192.168.1.50
```

It checks the login, installs mulebox on the machine, finds out whether Docker works there and
fills `capabilities` if that list is empty, puts mulebox's Rust programs for remote access in
place on the node and here (Pairing a dev machine, The binaries; a missing one is said, and the
rest goes on), writes `~/.config/mulebox/client.toml` if you have none, and runs a first job
through the real queue; when every node is paused, it leaves that job out and says who paused
them, as the job would wait for a resume. Each step that fails says what to do. Run it
again at any time, also to upgrade: `node.toml` is kept, and it stops if jobs are running unless
you add `--queued` (below), `--when-idle`, which waits for them while new jobs wait in line, or
`--now`.

To install by hand instead, copy `install.sh`, `venv.sh` and `node.toml.example` from
`mulebox/machine/` and a wheel into one folder on the node, and run
`bash install.sh mulebox-<version>-py3-none-any.whl`.

What the installer does (it never uses sudo, and deletes only its own older venvs, keeping the
one before for the trial):

| Step | Result |
| --- | --- |
| Checks | Linux with `systemctl --user`, or macOS; git, Python >= 3.12, a working `python3 -m venv` |
| venv | `~/.mulebox/venv`, a link to the venv in use in `~/.mulebox/venvs/`; each install makes a new one beside it (a copy, or a new venv when Python changed) and swaps the link at once, so a power cut mid-upgrade leaves the old mulebox or the new one; the one before stays, older ones go |
| Command | `~/.mulebox/bin/mulebox` (symlink into the venv), and `~/.local/bin/mulebox` so plain `mulebox` works in a login shell; a real file of that name is left alone. A command given to ssh (`ssh build-1 '...'`) runs in no login shell, so there it is `~/.mulebox/bin/mulebox` |
| Node config | `~/.config/mulebox/node.toml`, written once from the template, then validated |
| Roots | `~/.mulebox/{jobs,projects,cache,staging,runners}`, mode 750 |
| Services | `mulebox service install`: on Linux `~/.config/systemd/user/mulebox-coordinator.service`, `mulebox-dashboard.service` and `mulebox-worker.service`, enabled and started for the node's roles, `mulebox-runner@.service` copied only; on a Mac launchd agents (below) |
| Linger | Linux: prints how to enable it if it is off |

Set `MULEBOX_PYTHON=python3.12` (or another interpreter) before running the installer to
use a Python other than `python3`.

### Keep the services running after logout

Without lingering, systemd stops user services when your last session ends. The installer turns
it on if the machine allows that without a password. If it says it could not, run this once:

```sh
sudo loginctl enable-linger alice
```

### A Mac as a node

A Mac runs the services, jobs and GitHub runners like a Linux node ([roadmap](phases-done.md),
M21 and M22). `mulebox setup` installs it the same way, with these differences:

- Python 3.12 or newer, such as `brew install python@3.13` (the Mac's own `python3` is older), and
  git (`xcode-select --install`). The installer looks in Homebrew's folders, which an ssh login
  does not put on `PATH`.
- The services are launchd agents, `~/Library/LaunchAgents/mulebox-<name>.plist`, written only
  for the node's roles, with their output in `~/Library/Logs/mulebox/<name>.log`.
- Docker Desktop's `docker` is in `/usr/local/bin`, which an ssh login does not have on `PATH`
  either; setup looks for it with the `PATH` the services get, so it finds what a job will find.
- macOS lets a program reach the local network only once a person allows it (Privacy & Security,
  Local Network), and for a launchd agent it asks about the agent's program, Homebrew's Python,
  without ever showing the question: the worker's ssh to the coordinator failed with `No route to
  host`. So a service starts `ssh` as its own responsible process (`common/disclaim.py`), as
  Terminal does for its shell; Apple's `ssh` needs no permission. A job's own processes are still
  the agent's, so a job that reaches another machine on the local network (the internet is not
  asked about) may be refused the same way; not seen yet.
- They start when the user logs in, not at boot. For a node that comes back by itself after a
  restart, turn on automatic login for that user (System Settings, Users & Groups); FileVault
  must be off for that. With nobody logged in on the screen, setup starts them in the user's
  background session (`user/<uid>`) instead; whether they outlive the ssh login there has not been
  seen on a real Mac yet.
- A job is a process group rather than a systemd unit. Cancel, time limits and Pause work on the
  whole group; a process that starts a session of its own leaves it and is not stopped with it.
  A worker that restarts finds the groups an earlier one left (`<staging>/job-groups/`) and
  stops them, as on Linux, when the group's first process is still the one recorded. Leftovers
  of a job whose main process ended while no worker ran are left alone: a group id is reused,
  so nothing proves they are the job's. A job's command starts only once its record is written.
- Jobs run under `nice -n 5`, so the Mac's own use comes first, as a unit's lower CPU weight
  does on Linux. Boost raises a job's containers only: macOS lets only root raise a process's
  priority again.
- The machine's CPU per core, memory, swap and network come from macOS itself (the kernel's
  core counters, `vm_stat`, `vm.swapusage`, the `en*` interfaces in `netstat`). A job's own CPU
  and memory are its process group's, from `ps`; its containers' come from the Docker engine's
  API (of the `docker context` in use), as they run in a virtual machine the Mac cannot look into.
  The time of exited processes counts once their parent reaps them (`ps -S`), so a build of many
  short compiler runs shows its CPU.
- Pinned toolchains are the macOS builds (`node-v<ver>-darwin-arm64`). Compose jobs need Docker
  Desktop, OrbStack or Colima; their containers run Linux in a virtual machine.
- Xcode is a toolchain a project pins, `toolchain: {xcode: "16.2"}`, but mulebox does not install
  it: put each version the node needs in `/Applications` (`Xcode.app`, `Xcode-16.2.app`). The
  worker finds every `/Applications/Xcode*.app` and the one `xcode-select -p` points into, and
  reports their versions, SDKs and available simulator runtimes, read again every 5 minutes, which
  `mulebox doctor` lists. A job gets `DEVELOPER_DIR` of its pinned Xcode, so `xcodebuild`, `xcrun`
  and `swift` use it whatever `xcode-select` says; a version the node lacks exits 5 with the
  versions it has (`16.2` and `16.2.0` are one). A project that pins one runs only on a Mac with
  an Xcode (capability `xcode`).
- Simulators: a job with `needs: [simulator]`, or a pinned runtime (`toolchain: {simulator:
  "iOS 18.2"}`), gets one of its own, made by its script's first lines (`xcrun simctl create
  mulebox-<job id>`, with the newest Xcode unless it pins one), its id in `$MULEBOX_SIMULATOR`.
  It is of a runtime that Xcode can use; without a pin, the newest iOS runtime's newest iPhone
  (the highest model number). It is removed by that name on every
  outcome, and a worker that starts removes every `mulebox-job-...` simulator an earlier one left,
  through `simctl` only; no other simulator is touched. Runtimes are installed by a person, in
  Xcode (Settings, Components) or with `xcodebuild -downloadPlatform iOS`; a Mac with one offers
  the capability `simulator`. They live in the user's own device set, the one Xcode shows.
- Every job on a Mac gets `$MULEBOX_DERIVED_DATA`, a DerivedData folder in its own job folder,
  removed with it; a project passes it to `xcodebuild -derivedDataPath`. `needs: [cache-spm]`
  keeps Swift packages per project (`$MULEBOX_CACHE_SPM`, passed as `-packageCachePath`), and
  `cache-cocoapods` CocoaPods' downloads and spec index (`CP_CACHE_DIR`, `CP_HOME_DIR`).
- GitHub runners work as on Linux (`mulebox runner add` or `register`), with the macOS runner
  (`actions-runner-osx-arm64` or `osx-x64`). Each is a launchd agent, `mulebox-runner-<name>`,
  with its output in `~/Library/Logs/mulebox/runner-<name>.log`, under `nice -n 5` like a job. Pause
  stops the agent's process group; boost raises only the run's containers. Whether a run is alive
  is read from `ps`. A removed runner's agent definition stays, disabled, in
  `~/Library/LaunchAgents`; delete the file by hand if you like.
- An outgoing firewall that asks about each program, such as LuLu or Little Snitch, holds a new
  runner's `Runner.Listener` (in `~/.mulebox/runners/<name>/bin/`) until it is allowed, so
  `runner add` stops at the runner's "# Authentication" after 300 s with nothing sent. Allow that
  program for the runner's folder, then add the runner again.

#### Apple builds on a Mac node

To build and test for macOS, iOS, watchOS, tvOS or visionOS, a person prepares the Mac once,
logged in as the node's user (each step needs an Apple account or an administrator, so mulebox
does none of them):

1. Install each Xcode the projects pin, in `/Applications` (`Xcode.app`, `Xcode-16.2.app`).
2. Accept each one's license and finish its first launch, or `xcodebuild` stops and asks. For
   each, with its own folder (these commands use the Xcode `xcode-select` points to, which can
   be the Command Line Tools):
   `export DEVELOPER_DIR=/Applications/Xcode-16.2.app/Contents/Developer`, then
   `sudo -E xcodebuild -license accept` and `xcodebuild -runFirstLaunch`.
3. Install the simulator runtimes the projects test on: Xcode, Settings, Components, or
   `xcodebuild -downloadPlatform iOS` (with `DEVELOPER_DIR` of the Xcode that is to use it).
4. For CocoaPods projects, `brew install cocoapods`, so `pod` is on the job's `PATH`.

Within 5 minutes the worker reports the Xcodes and runtimes, and `mulebox doctor` from a dev
machine lists them. In a project, `mulebox init` writes the job: for an `.xcworkspace` or
`.xcodeproj`, `xcodebuild test` of its shared scheme (a scheme only on one person's Mac is not in
the checkout: share it in Xcode, Product, Scheme, Manage Schemes), in a simulator of the job's own
when a target builds for a device platform, else on the Mac; for a `Package.swift` alone, `swift
test`. It pins the Xcode the dev machine selects. Simulator tests need no signing, so the job
passes `CODE_SIGNING_ALLOWED=NO`; signing for a device or the App Store stays with a person.

### Node config

`~/.config/mulebox/node.toml` (template: [mulebox/machine/node.toml.example](../mulebox/machine/node.toml.example)):

- `name`: the short hostname by default.
- `roles`: `["coordinator", "worker"]`. The installer starts only the services of
  the roles listed here.
- `roots`: the only folders mulebox writes to and deletes in. They must be separate,
  absolute, and not a system folder or your home folder itself. `projects` is optional: left
  out, as in a `node.toml` from before 0.56.0, it is `projects` beside `jobs`.
- `slots`: jobs at the same time, 2 in a new install (1 if left out). Two heavy jobs
  share the machine's CPU and memory, so 1 suits a small machine. A job with a fixed port of its
  own needs `ports:` to run beside another; compose ports are moved already. `mulebox machine
  config <name>` shows a suggestion from the machine's cores and memory (about 4 cores and 6 GB a
  job) and changes it from the dev machine; see "Settings from the dev machine" below.
- `priority`: from before 1.168, when nodes were ranked by it. It is still read, as the order until
  you set one ([Where jobs go](#where-jobs-go)); do not add it to a new file.
- `isolation`: `"none"` (if left out) or `"container"`, the floor for every job on this node.
  With `"container"` each job runs in a fresh confined container of its own, also one whose
  `.mulebox.yml` says nothing, so code nobody has read cannot reach this user's keys, logins or
  other projects (docs/agents.md, `isolation:`; docs/design.md, Isolation per job). It needs a
  Linux node with `docker` in `capabilities`. A project that writes `isolation: none` is refused
  where every node has the floor, and says why. It applies from the next job, no restart.
- `capabilities`: see [interfaces.md](interfaces.md). A project's `needs` must be
  in `capabilities` of some worker, or its jobs are refused with that message. Add `docker`
  on a machine with Docker Engine and Compose v2 whose user is in the `docker` group, to
  run `compose:` projects. mulebox fetches one small helper image
  the first time, and never removes images.
- `mulebox setup` adds `docker` by itself to an empty list; a list you wrote is left alone.
- Add `playwright` for browser tests, once this has run on the machine, which needs root:
  `sudo npx playwright install-deps chromium` (node comes from any install, for example a
  mulebox toolchain). Browsers themselves are fetched by jobs into
  `<cache>/playwright`, once per version, and are kept, each some hundreds of MB, until you
  remove them. On a slow network, the first job with a new Playwright version takes minutes.
- Package caches need no setting: a project asks for one, such as `cache-pnpm` or `cache-pip`,
  in `needs`, and they live in `<cache>/packages/<project>/`. Nothing removes them by itself.
  `mulebox cache list` shows their size, and `mulebox cache clear <project>` removes them,
  with no job of that project running. What sharing means: [agents.md](agents.md), 2a-1.
- Tools: a job finds what you find in a shell on the node, whatever the language. The worker
  reads the `PATH` an interactive login shell of its user gets (your `~/.profile`, and
  `~/.bashrc` or `~/.zshrc`, where Go's, rustup's, uv's and nvm's installers write), again
  every 5 minutes, so a tool you install shows up in jobs by itself. A job's `PATH` is
  `job_path`, then that shell's, then the service's own, then the usual tool folders that exist
  (`~/.local/bin`, `~/.cargo/bin`, `/usr/local/go/bin`, `~/go/bin`, `~/.bun/bin`, ...), each
  folder once and absolute ones only; pinned toolchains still come before all of it. Each worker
  reports the tools it finds, and `mulebox doctor` warns when a project's commands start with
  one no node has.
- `job_path`: folders to put first, for a tool your shell does not find either, or to pick one
  of two, such as `job_path = ["/opt/tools/bin"]`. `~/` is the service user's home; each entry
  is an absolute folder. It applies from the next job, with
  no restart. It reaches jobs run on the machine itself, not isolated jobs, which have their
  image's tools, nor GitHub runner jobs. Like `[job_env]` it stays a hand edit on the machine.
  Installing Rust for jobs, with no sudo: `curl --proto '=https' --tlsv1.2 -Sf https://sh.rustup.rs
  | sh -s -- -y --profile minimal`, then `job_path = ["~/.cargo/bin"]`; rustup picks the version a project's
  `rust-toolchain.toml` pins.
- `[job_env]`: environment for every job on this machine, for what the machine needs and a
  project should not have to know, such as a setting for a slow network. A project's `env:`
  overrides a value and can add to it with `${NAME}`. Names follow the rules of `env:`. It
  reaches commands of mulebox jobs and every service of a `compose:` project, where what a
  service sets itself wins. It replaces an `ENV` of the same name in an image, since mulebox
  cannot see that one. It does not reach a `RUN` line of an image build or GitHub runner
  jobs. Not for secrets: it ends up in job processes and in the job's compose file. As a
  safety net, a value whose name says it is a secret (`NPM_TOKEN`, `DB_PASSWORD`) is redacted
  from job logs wherever it appears.
- `[retention]`: `log_days` (default 30) is how long a job's log is kept after the job ended,
  and `step_days` (default 365, at least `log_days`) how long its stage rows are; `files_days`
  (default 7, at most `log_days`) how long the files a job kept for `mulebox fetch` are. The
  coordinator service removes what is older, once an hour and when it starts, from
  `<staging>/logs/` and `<staging>/files/` and nowhere else. A finished job's row stays for good.
- `[limits]`: when a stuck job stops, on the coordinator's machine, read when the coordinator
  service starts. `unattended_idle_min` (default 15) is the longest a job must show no output, CPU
  or network, with its question unanswered for a `timeout_min`, to count as stuck;
  `unattended_max_hours` (default 24) is the same for a job that cannot be measured. A working job
  has no limit, and GitHub runner jobs are not affected. The names date from before 0.55.0.
  `stuck_after_min` (default 2) is how long a running job may do nothing before it is said to
  look stuck, with its evidence; it stops nothing, and a project can set more in `.mulebox.yml`
  (design.md, A job that looks stuck).
  What counts as activity: [agents.md](agents.md), 1a. Upgrade workers and the coordinator
  together: an older worker keeps `timeout_min` as a hard limit (exit 124).
- `dashboard`: `mode = "local"` serves the web dashboard on this machine's 127.0.0.1 only;
  `"off"` turns it off; `"lan"` also serves it to your network, see "Dashboard on the LAN"
  below. Contract: [interfaces-m2.md](interfaces-m2.md).

The installer never overwrites this file. `slots`, `priority`, `dev`, `boosts`, `downloads`, `slices`,
`slice_weight`, `keep_cores`, `keep_memory`, `capabilities`, `isolation`, `[storage]` and `job_path` apply without a restart
(worker/live_config.py): the worker reads the file again within 2 s of a change and counts them
from its next job,
and a file that does not read leaves the old values (the worker's log says why). For anything
else, check it and restart:

```sh
~/.mulebox/venv/bin/python -c 'from mulebox.common.config import load_node_config; print(load_node_config())'
mulebox service restart coordinator worker dashboard
```

`mulebox service` drives mulebox's own services the same way on Linux (systemd) and on a Mac
(launchd): `install`, `restart <name>...`, `stop <name>...` (and keep them stopped), `status`, and
`logs [-f] <name>...`.

### Restarting the services

What a plain `mulebox service restart` does to work under way:

- `worker`: its running jobs stop as `interrupted` (exit 75) and are never run again; a dev
  machine waiting on one prints that. GitHub runs in a container of their own keep running.
- `coordinator`: running jobs go on, as their worker keeps them; while it is down, a new job,
  `status` or `queue` gets no answer, and a dev machine waiting on a job reconnects for 4 minutes.
- `dashboard`: nothing; an open page reconnects.

To restart once the jobs running on this node end, on the node:

```sh
mulebox service restart --when-idle worker            # follows it; Ctrl-C leaves it to run
mulebox service restart --when-idle --detach coordinator worker
```

The restart goes first in line, like an upgrade sent with `mulebox setup --queued`: nothing new
starts on the node while it waits, the dashboard says "A restart of build-1 waits for 1 job", and
`mulebox queue` lists it. When the running jobs end it restarts the services in the order given,
from a process of its own, so a closed terminal or ssh session does not stop it, and then the
line goes on. `mulebox cancel <id>` takes it back while it waits. It needs the coordinator at
1.85.0 or later.

### Turn mulebox off and on

To spare a machine's resources for a while, turn off all of mulebox on it, and later on again:

```sh
mulebox off                         # this machine, whatever it is: a dev machine, a node or both
mulebox off build-1                 # a node, from a dev machine at home (over your ssh login)
mulebox status                      # on or off, since when, by whom, and what still runs here
mulebox on                          # or: mulebox on build-1
```

It stays off, also over a restart, until `mulebox on`, which starts exactly what was on before: a
runner or a dashboard you had stopped yourself stays stopped, and a node you had paused stays paused.
Both can be typed twice; if a step fails, it says which, and the same command again does the rest.

- **On a node**: it takes no new job, waits for the running ones and says how each ended, then stops
  the worker, the GitHub runners, the dashboard, the coordinator and the icon. A runner with no GitHub run
  stops at once, so it takes none meanwhile. Ctrl-C while it waits leaves mulebox on.
  `--now` does not wait: those jobs end `interrupted` and are not run again.
- **What waits**: jobs in line stay there and start after `mulebox on`. A new one is refused with
  `node.off`; `mulebox queue`, `logs`, `status`, `history`, `fetch` and `cancel` still answer at home. From
  away nothing answers. GitHub runs that wait for its runners stay queued on GitHub, which cancels one after 24 hours.
  An upgrade in line keeps its place and installs after `mulebox on`.
- **With several nodes**: turn off a node that only works, and its jobs go to the others. Turn off the one
  with the queue, and no node gets a new job; what runs on the others ends as usual. A GitHub run that a runner on another
  node takes then waits in its first step, where GitHub's time limit counts the wait.
- **On a dev machine**: the icon goes, with its start at login, and so do the session through the relay
  and the dashboard from away. `check`, `run`, `warm`, `hold`, `setup` and `dashboard open` are refused
  with `dev.off`; the commands that only read still work.
- **What stays**: `mulebox-slices` and `mulebox-gateway`, where you installed them. They belong to root, use a
  few MB and hold nothing for a job. Remote access stays as it is; `mulebox away off` closes it.

An upgrade never turns a machine on: `mulebox setup`, `mulebox service install` and `restart`, and adding or
changing a runner are refused while it is off, and while `mulebox off` or `on` is at work. Turn it on first.

The dashboard (`mulebox-dashboard`) is installed and started with the coordinator. It reads
the queue's database read-only; what it changes (steering a job, a node's settings, an answer
to an agent's request) it asks the coordinator to do, as the CLI does.

## 2. Install on the dev machine

mulebox is on [PyPI](https://pypi.org/project/mulebox/). Install it with one of these; the node
always needs its own Python 3.12 or newer, and `mulebox setup` installs mulebox there.

**With uv**, if you have uv, or no Python 3.12 or newer on the dev machine: uv fetches a Python of its
own for mulebox and leaves the system's alone.

```sh
brew install uv                                      # or: curl -LsSf https://astral.sh/uv/install.sh | sh
uv tool install mulebox
```

**With pipx**, if the dev machine has Python 3.12 or newer and pipx (`brew install pipx`, or
`sudo apt install pipx` on Ubuntu):

```sh
pipx install mulebox
```

Both put `mulebox` in `~/.local/bin`; if the shell does not find it, `uv tool update-shell` or
`pipx ensurepath` adds that folder to your `PATH`. The package carries the dashboard's built
front end, so the dev machine needs no Node.js.

**By hand**, from a clone. Give it a folder of its own: plain `pip install --user` is refused by
most current Python installs, Homebrew's and Ubuntu's among them
(`externally-managed-environment`).

```sh
python3 -m venv ~/.mulebox-client
~/.mulebox-client/bin/python -m pip install -e .   # editable: setup builds web/ from the clone
mkdir -p ~/.local/bin
ln -s ~/.mulebox-client/bin/mulebox ~/.local/bin/mulebox    # needs ~/.local/bin on your PATH
```

A clone holds the dashboard's front end as source (`web/`), so installing from one needs Node.js
22 and `npm` on the dev machine: `mulebox setup` builds the front end before it installs a machine, and
stops with what to install when the build is missing or out of date and `npm` is not there. The
package from PyPI already carries the build.

Then run `mulebox setup` (section 1). It writes `~/.config/mulebox/client.toml`; to change it later, the template is
[mulebox/machine/client.toml.example](../mulebox/machine/client.toml.example):

```toml
coordinator = "build-1"                  # ssh target: Host alias or alice@192.168.1.50
remote_bin = "~/.mulebox/bin/mulebox"
connect_timeout_s = 10
```

`$MULEBOX_CONFIG` can name another file.

`mulebox setup` also makes a key of mulebox's own for this dev machine, `~/.mulebox/keys/device`,
and puts it on the node; from then on mulebox's requests use that key, which gives no shell
([Security model](#security-model)). It writes `device.toml` beside client.toml (a file of its
own, so an older mulebox still reads client.toml). On a dev machine set up before 1.65.0:

```sh
mulebox device add          # make the key, put it on the node, use it; --name to name it
mulebox device list         # the device keys on the node
mulebox device remove       # take this dev machine's off; mulebox uses your own login again
```

Each of these, setup and upgrades log in with your own ssh key, as before.

### mulebox in the macOS menu bar

Optional, and off until you ask for it: the queue's state as an icon in the Mac's menu bar, without
opening the dashboard.

```sh
mulebox tray on          # put it there, now and at each login
mulebox tray off         # take it away: nothing of it runs until you turn it on again
mulebox tray status
mulebox tray count on    # how many jobs run beside every machine's icon, when more than one
mulebox tray uninstall   # take it away with every file of it
```

The icon is the logo picked in the dashboard's settings, and its shape is the state: faint when nothing
runs or waits, solid while anything does, with a
dot when something needs you (an agent's ask, a pause of one node among several), with two bars when no node is left that
starts a job, faint with a power switch's sign while mulebox is off there, faint and struck through when the node does not answer. A click opens [a short menu](desktop-bar.md#the-icon-and-its-menu),
whose rows stay in place while it is open. "More" in it turns the icon off, for good or until you log in again; `mulebox tray on` brings it back.

It installs no program: macOS's own `osascript` runs a script that comes with mulebox, so there is
nothing to build or to allow. The first time, macOS says that "mulebox" can run in the background. System
Settings > General > Login Items & Extensions lists it as `mulebox`, with the logo in the icon style picked for the Mac, and its
switch there turns the icon off too; `mulebox tray status` says when it is off there. After `mulebox tray off` or
`uninstall` macOS takes the entry off its list by itself, within about a minute. Its files are in `~/.mulebox/tray/`, its log is
`~/Library/Logs/mulebox/tray.log`. `mulebox tray autostart off` keeps it from starting at login.
There are no notifications on a Mac yet, only [on Linux](desktop-bar-linux.md#notifications).
Run `mulebox tray install` again if you move `mulebox` to
another folder. After an upgrade `mulebox setup` brings the icon up to date, and otherwise it does so itself
the next time it starts or the Mac wakes.

Next: [set up a project](getting-started.md#2-decide-where-the-projects-tools-come-from).

## Toolchains

A project pins `node` and `pnpm` versions under `toolchain:` in its `.mulebox.yml`. Each version
installs itself the first time a job needs it, and is shared by every project. Node is verified
against the official checksums; pnpm needs a node, so pin both. To get one ready ahead of a job:

```sh
ssh build-1 '~/.mulebox/bin/mulebox toolchain install node 22.22.3'
ssh build-1 '~/.mulebox/bin/mulebox toolchain list'
```

`mulebox toolchain` runs on the node only. From the dev machine, `mulebox doctor` in a
project says which versions the machine has. They live in `<cache>/toolchains/`. A job whose
version will not install does not start: it exits 5 with the reason and what is there.

## GitHub runners

A node can host self-hosted GitHub Actions runners, one user service each
(`mulebox-runner@<name>.service`; the installer copies the template but enables nothing; on a
Mac a launchd agent, see [A Mac as a node](#a-mac-as-a-node)).
A runner gets the same CPU and disk share as a mulebox job (`CPUWeight=50`), so CI and
agents' jobs share the machine evenly and both give way to its own use.
Each GitHub job then waits for a mulebox build slot, so runner jobs and agent jobs share one
queue.

**What a runner needs on GitHub.** GitHub lets only an admin of a repository attach a runner to
it, whatever tool does it. So you need admin rights on the repository, and on the dev machine the
GitHub CLI signed in as that account:

```sh
gh auth login                                                     # once, as the repository's admin
gh api repos/example-org/example-app --jq .permissions.admin      # must print true
```

`register` uses that sign-in once, to get a registration token that lasts an hour; the runner keeps
its own credentials from then on. Without admin rights on someone else's repository you cannot
attach a runner to it, but `mulebox check` needs no GitHub access at all, and on your own fork you
are the admin.

From the dev machine:

```sh
mulebox runner register --repo example-org/example-app            # labels: mulebox
mulebox runner register --repo example-org/example-app --labels mulebox,gpu --name build-1-app
mulebox runner unregister --repo example-org/example-app
```

`register` gets a short-lived registration token with `gh api`, then runs
`mulebox runner add` on the coordinator over ssh with the token on stdin. On the node
itself, pipe the token in (or paste it at the hidden prompt):

```sh
gh api -X POST repos/example-org/example-app/actions/runners/registration-token --jq .token \
  | ~/.mulebox/bin/mulebox runner add --repo example-org/example-app --actors alice
~/.mulebox/bin/mulebox runner list
~/.mulebox/bin/mulebox runner remove build-1-example-app    # removal token on stdin
```

`runner add` downloads the latest `actions/runner` release for linux-x64 or linux-arm64
(osx-arm64 or osx-x64 on a Mac),
checks its SHA-256 against the release notes, unpacks it into
`~/.mulebox/runners/<name>/` (default name `<node>-<repo>`), registers it with
`config.sh`, sets the job hooks in the runner's `.env` and starts the service. The token is
never put on a command line or in a log. On Linux `roots.runners` must stay `~/.mulebox/runners`
(the unit template runs runners from there). In workflows, use
`runs-on: [self-hosted, mulebox]`.

**Which node runs a CI job.** GitHub picks the runner, by the labels in `runs-on:`; mulebox then
holds a slot on that runner's node, in the same line as agent jobs. With a runner on several
nodes and the same labels, any of them may take a run. To send a workflow or a job to one node,
give that node's runner a label of its own and name it:

```sh
# on build-2 itself (`register` reaches the coordinator's node only)
gh api -X POST repos/example-org/example-app/actions/runners/registration-token --jq .token \
  | ~/.mulebox/bin/mulebox runner add --repo example-org/example-app --actors alice \
      --labels mulebox,build-2
```

```yaml
jobs:
  e2e:
    runs-on: [self-hosted, mulebox, build-2]   # this node only
  unit:
    runs-on: [self-hosted, mulebox]            # any node with a runner
```

**One cache for the gate and CI.** A project's mulebox jobs download through its package caches;
a runner downloads through its own, so a package the gate already has can still fail to download
in CI. On the node, point a runner at the project's caches (the name in `.mulebox.yml`):

```sh
~/.mulebox/bin/mulebox runner caches build-1-example-app --project example-app   # all of them
~/.mulebox/bin/mulebox runner caches build-1-example-app --project example-app --only cache-npm
~/.mulebox/bin/mulebox runner caches build-1-example-app --off
```

**A runner's size.** A GitHub run counts as one of its node's slots. When the projects there
declare sizes, give a runner the size of its usual run (`mulebox usage --kind ci` shows it), so a
run starts only where it fits and sized jobs leave it room; it counts from the next run:

```sh
~/.mulebox/bin/mulebox runner size build-1-example-app --cores 6 --memory 8GB
~/.mulebox/bin/mulebox runner size build-1-example-app --off
mulebox runner register --repo alice/example-app --cores 6 --memory 8GB   # at registration
```

**How a runner takes GitHub's jobs.** GitHub's time limit (`timeout-minutes`) counts from when a
runner accepts a job, so a run that then waits for a slot uses its limit up. `mulebox runner mode
<runner> listen|jit|once` sets the way (in full, with how to pick:
[How GitHub runners work](github-runners.md)):

- `listen`, the default, is today's: the runner listens to GitHub all the time, and a run waits
  for a slot in its hook, where its limit counts.
- `jit`, for a repository whose admin the node's `gh` is: the runner's service is stopped, its
  queued jobs stand in mulebox's line where GitHub put them, and once the line has room for one
  the node makes a just-in-time runner for it (a folder beside the runner, its programs
  hard-linked). GitHub gives that runner one job and removes it after; one given no job in 90 s
  is deleted. The run waits in GitHub's queue, where its limit does not count.
- `once`, for a repository whose admin you are not (no just-in-time runners there): the runner's
  service is stopped too, and once the line has room for one of its jobs the node runs the
  runner itself for one job (`run.sh --once`). A round given no job in 90 s is stopped. GitHub
  warns `--once` is going away: if a round fails before any job, the runner goes back to
  `listen` and the worker's log says why. Linux nodes only for now, and runners no newer than
  2.339.0, the newest tried.

Their queued jobs show in `mulebox queue` under "Waiting in GitHub's queue". A runner takes one
job at a time in either mode. Before you go back to a mulebox older than 1.124.0 (`jit`) or
1.125.0 (`once`), set the runner to `listen` again.

```sh
~/.mulebox/bin/mulebox runner mode build-1-example-app jit
```

`runner caches` sets `npm_config_cache`, `pnpm_config_store_dir`, `COMPOSER_CACHE_DIR`, `PIP_CACHE_DIR` and
`MULEBOX_CACHE_<TOOL>` (for a workflow's compose file) in the runner's `.env` and restarts its
service; a runner with a job running is refused. CI then writes into the cache the gate reads,
so do it only for a runner of a private repository whose pull requests you trust.

**Only your own runs.** Every runner's job-started hook first checks where the job came from, and
fails it before anything of it runs (no step, no container, no Docker build) when it is:

- a pull request from a fork, or a follow-on (`workflow_run`) run of one;
- started by a comment on a pull request, as its workflow may build that pull request;
- started, or re-run, by an account the runner was not registered for. `register` records the
  account `gh` is signed in as; name others with `--actors alice,dependabot[bot]`. A runner added
  before 1.3.0 has no accounts and gets the other checks only; to add them, `mulebox runner
  unregister` it and `register` it again.

A failed hook alone would not be enough: GitHub's runner goes on to every later step whose `if:`
still holds, such as `if: always()`. So on a refusal the hook also kills the runner's job process,
and GitHub marks the job failed with none of its steps run. The check is the hook's first step,
before mulebox reads its config, and it fails closed: a runner with no readable
`.mulebox-runner.json` refuses every job, the hook script kills the job when mulebox fails in any
other way, and a job whose process cannot be found is held in the hook until GitHub cancels it.
Runners added before 1.3.0 have the older hook script without that last step: register them again. A workflow cannot change what the hook
reads either: GitHub's runner gives the hook GitHub's own data about the run, never the workflow's
`env:`. Keep forks' pull requests on GitHub's machines in the
workflow too (see [docs/agents.md](agents.md)), so a contributor's CI still runs and is not refused.

**Public repositories: isolated runners only.** On a public repository anyone can open a pull
request, and its workflow file comes from that pull request, so it can ask for your runner whatever
your own workflow says. A plain runner runs as the node's user, so `mulebox runner register`
refuses a public repository; one that turns public later keeps its runner until you unregister it.
For a public repository, register an isolated runner, which runs every job in a fresh, confined
container:

```sh
mulebox runner register --isolated --repo example-org/example-app --labels mulebox-ci --count 2
~/.mulebox/bin/mulebox runner add --isolated --repo example-org/example-app --actors alice  # on the node
```

It needs Docker on the node, and the node's own `gh` signed in as an admin of the repository
(`gh auth login` there; `gh api repos/example-org/example-app --jq .permissions.admin` prints
`true`): for each job the node asks GitHub for a one-job runner, which only an admin may make. No
token is sent from the dev machine, and the container never sees the node's sign-in. What a job
gets:

- a fresh container from GitHub's runner image with git, curl and shellcheck added, built once per
  runner release on the node (the first `add` takes a few minutes; then a job starts in about
  10 s), removed when the job ends. The node asks GitHub for the newest runner release at most
  once a day and keeps the answer, and uses the last one it knows while GitHub does not answer.
  On a new runner release the image is built once for every isolated runner, and they wait for
  it: its base can take over an hour on a slow line. To skip that wait, pull the base on a faster
  machine and load it on the node: `docker save --platform linux/amd64
  ghcr.io/actions/actions-runner:<version> | ssh <node> docker load`;
- no folder of the node but the copy of its repository below, no Docker socket, no capabilities, `no-new-privileges` (so `sudo` in a
  workflow fails), limits on memory (three quarters of the node's) and processes, half the CPU
  weight of the node's own processes, and a network of its own;
- one volume per runner for `/opt/hostedtoolcache`, so setup-python and setup-node download a
  version once. npm's and pip's download caches live in it too (`npm_config_cache` and
  `PIP_CACHE_DIR`), so a job installs packages from the node rather than from GitHub's cache
  storage; leave `cache:` of setup-node and setup-python off on these runners (mulebox's own
  ci.yml sets it only on GitHub's machines). Only runs the guard let in write to it.
- the node's copy of the repository, read-only, so `actions/checkout` fetches only what changed
  since the node last fetched; the worker makes it in the background after `add`, and until then
  jobs check out as before ([A checkout that fetches only what changed](github-runners.md#a-checkout-that-fetches-only-what-changed-isolated-runners)).

`--count 2` runs two jobs at once, as two places, `build-1-example-app` and `build-1-example-app-2`, each with its
own container, slot and tool cache (so each downloads a new Python or Node once). Without it the
jobs of a run go one after another. Register again with a larger count to grow it; the places it
has keep their caches. Each job still takes a build slot, so the node never runs more than it
has.

A worker restart, such as an upgrade, leaves a job's container running, and the restarted worker
takes it over, so a deploy does not strand a CI job; an idle container goes only once GitHub has
deleted its one-job runner.

The guard above runs on the node before the job's first step, on what the container's hook hands
over; a refused job's container is killed with it. The slot is reserved as for any runner, and
pause, boost and cancel work from the dashboard. `runner list` shows it as `isolated`, and `runner
remove` (no token) removes its containers, its leftover one-job runner on GitHub, its tool volume
and its folder, and with the repository's last isolated runner its checkout copy.

What it does not cover: the container shares the node's kernel, and can reach the internet and,
unless the firewall says otherwise, the machines on your network (mulebox's LAN mode closes the
dashboard to it). A job that needs Docker itself, `services:` or `container:`, cannot run there;
keep such jobs on GitHub's machines. A job can write its own diary in the container, so the
result the dashboard shows for it is the job's word; GitHub's is the real one.
What a job can reach: [Security model](#security-model).

## More machines

One machine runs the coordinator; any number of others can be workers of it. Set the first one
up as above, then, from the dev machine, with `ssh <host> true` working for both:

```sh
mulebox setup build-2 --worker-of build-1
```

It makes a key on `build-2` (`~/.config/mulebox/coordinator_key`), adds it to `build-1`'s
`~/.ssh/authorized_keys` for mulebox requests only, installs mulebox on `build-2` with a
`node.toml` that names `build-1` as its coordinator and runs no coordinator or dashboard, and
waits until `build-1` lists it online. `build-2` reaches `build-1` at the address this dev machine
uses (`ssh -G build-1`); if it needs another one, add `--coordinator-address alice@192.168.1.50`.
The first time, `build-2` trusts `build-1`'s host key as it finds it.

Add `--dev` for a node you are setting up or trying out: it takes no project's jobs until you
end dev mode, only those sent to it with `--on` (`mulebox check --on build-2`) and its own
runners' (design.md, Which node runs a job). End it with `mulebox machine config build-2 --dev off`
or from its settings window on the dashboard. The coordinator's own node cannot be in dev mode.

A job runs only on a node of its project's system: Linux unless it needs `xcode` or `simulator`.
A project that runs the same on both says `os: any` in `.mulebox.yml` (`os: macos` or `linux` to
say it outright).

Run it again to upgrade `build-2`; running jobs there stop it unless `--now`. The client keeps
talking to `build-1` only. A new node.toml written by the installer carries:

```toml
roles = ["worker"]
coordinator = "ssh://alice@192.168.1.50:22"
coordinator_key = "/home/alice/.config/mulebox/coordinator_key"
```

### A machine that rests

Each node checks itself at its start, every 5 minutes, and at once when a job could not start
(docs/design.md, A node that rests): free space on its disk, its folders, `git`, systemd's user
manager on Linux, Docker where it offers Docker, Xcode where it offers Xcode. While a check fails
it takes no job and `mulebox machine list` shows it `resting`, with what is wrong and the fix
under the table; a waiting job's reason says the same. With only Docker or Xcode down, it still
takes the jobs that need neither (`no docker`). A job that could not start because of it goes
back in line once, for another node or for this one when it is well. After a fix,
`mulebox machine check <name>` lets it take jobs at once rather than at its next minute.

Free space: from under 10% free on its disk (or 10 GB on a small disk) agents are told to tell you,
and the node cleans up by its own rules; under `min_free` (5 GB unless set,
`mulebox machine config <name> --min-free 8GB`) it rests until there is room again.

### Draining, removing and moving machines

```sh
mulebox machine list               # every machine: online, offline, draining or resting, slots
mulebox machine check build-2      # run its health checks now, and show what fails with the fix
mulebox machine drain build-2      # finish its jobs, take no new ones; --wait until they end
mulebox machine resume build-2     # take jobs again
mulebox machine remove build-2     # forget a stopped machine and take its key off
```

A drained machine starts no GitHub run either (from 1.204.5): a run for one of its runners waits
until the machine is resumed, and says why. For a runner in `jit` or `once` mode the run waits on GitHub, where its
time limit does not count yet; one in `listen` mode or isolated has taken the run already, so the limit counts. The runners stay registered, so
remove them too (`mulebox runner remove` there) before taking the machine away. To take one away:

1. `mulebox machine drain build-2 --wait`.
2. On `build-2`: `mulebox service stop worker`.
3. `mulebox machine remove build-2`. It is refused while the machine is online or has jobs.

A removed machine whose worker starts again joins again with its next claim, unless its key is
gone, as it is after `remove` for a machine set up with `--worker-of`.

Moving the coordinator to another machine is done by hand, as it holds the queue's history:

1. On the old one, wait for no running job (`mulebox machine drain <name> --wait` for each), then
   `mulebox service stop coordinator dashboard worker`.
2. Copy `~/.mulebox/staging` (the store, logs and snapshots) to the same path on the new one, with
   the services stopped there, after `mulebox setup <new>` installed it.
3. Start the new one's services, point the dev machine's `client.toml` `coordinator` at it, and run
   `mulebox setup <worker> --worker-of <new>` for each other machine, which writes their key on
   the new coordinator. A kept worker `node.toml` still names the old one: edit `coordinator`
   there, or remove that file before setup writes a new one.

Each machine's CPU and memory show on the dashboard and in `mulebox machine list`, as its worker
reports them. `machine list` also shows each machine's network in and out, over its physical
interfaces only (Wi-Fi, Ethernet): a VPN tunnel's traffic also crosses Wi-Fi, and a container's
crosses a bridge, so counting those would count the same bytes twice.
`mulebox project clean` and `reset` reach every online node's folders, each node's answer under
its name (design.md, Project folders).

### Disk use

Each node cleans up on its own, every hour (design.md, Disk use and cleanup on its own):
- the folder of a branch your dev machines no longer have goes at once;
- a branch folder with no job for 12 hours is slimmed: what git ignores in it (installed
  packages, build output such as `.next`) goes and its files stay, so its next job installs again;
- a branch folder with no job for 7 days goes, but each project's latest stays;
- Docker's unused build cache, and the images mulebox's jobs pulled and no longer use, go too;
  your own images and every volume stay;
- space for mulebox, 20 GB by default (`max_size`, yours to change, or off): past it the oldest
  folders are slimmed, then removed; from 80% of it every command an agent runs tells it to ask
  you for more;
- the disk floor, 10% (`keep_free`), counts only when the disk is nearly full for another reason.

All of it is the node's settings. It never removes a folder a job runs in, or what you keep:

```sh
mulebox storage                                   # each node: disk, mulebox's folders, what goes when
mulebox project keep example-app --branch main    # no automatic rule removes it; --off ends it
mulebox machine config build-2 --keep-free 20%    # or 50GB; --unused-days 3, --idle-days 30
mulebox machine config build-2 --keep-latest off  # the latest folder goes after unused-days too
mulebox machine config build-2 --slim-hours 24    # slim idle folders later; 0 never slims
mulebox machine config build-2 --max-size 40GB    # space for mulebox; agents told from 80% of it
mulebox storage requests                          # agents' requests for more space that wait
mulebox storage approve --node build-2            # yes, at the size asked; --size 25GB for another
mulebox storage decline --node build-2 --note "clean the old schemes first"
mulebox storage changes                           # every setting change: who asked, why, who confirmed
mulebox storage undo chg-0123456789ab             # back to the value before that change
mulebox agents allow                              # apply agents' requests at once, recorded; `ask` waits
mulebox machine config build-2 --auto-clean off   # it only says what would go; --docker-clean off
mulebox storage --history                         # every cleanup: what it removed, why, what it freed
mulebox storage clean                             # the cleanup now; --node build-2, --no-docker
```

From 80% of the space, an agent asks you, and with your yes sends `mulebox storage ask`. Its
request shows on the dashboard in the notices panel (the mark in the header, under To answer),
on every page, with Approve, Review and Decline; the answer reaches the agent in its next
command. With `mulebox agents allow` (or Settings, Agents on the dashboard) a request is applied
at once, and the notices panel tells you, with Undo. Every change, asked or made by hand, is in the settings history on the
Storage page and in `mulebox storage changes`.

When a node is still short of space after its sweep, or a project had no job for `idle_days`,
`mulebox storage` and the dashboard say so and give the `project reset` to run: that choice
stays yours.

### Settings from the dev machine

```sh
mulebox machine config build-2                    # slots, the suggestion, what waits
mulebox machine config build-2 --slots 3          # --wait: return once it is in force
mulebox machine config build-2 --dev on           # only jobs sent with --on; off ends it
mulebox machine config build-2 --slices on --slice-weight 50   # job slices (below)
mulebox machine config build-2 --keep-cores 2 --keep-memory 4GB   # room kept for its owner
mulebox machine config build-2 --cancel           # drop a change that has not applied yet
```

The dashboard has the same settings in Settings, Nodes, one entry a machine (its disk rules under Storage)
(`/api/machines/<name>/settings`, with its controls on). The change waits on the coordinator
until the machine writes it into its own `node.toml`, within seconds while it is online, or when it
is back; there is no restart, and it counts from the next job. Fewer slots than jobs running stops
no job: the machine takes no new one until it is under the new count. `keep_cores` and
`keep_memory` (0 by default) are kept for whoever uses the machine: jobs that declare a `size:`
share only what is left (docs/design.md, Job sizes); jobs that declare none count as one slot
each. Only `slots`, `dev`, `boosts`, `downloads` (waiting jobs that download at once, 2; docs/design.md, Downloads while a job waits in line), `slices`, `slice_weight`, `keep_cores`, `keep_memory` and the disk settings (`keep_free`, `unused_days`, `keep_latest`, `idle_days`, `auto_clean`,
`docker_clean`, `max_size`, `slim_hours`, `min_free`), `keep_failed_min` (how long a failed compose job's containers stay for `mulebox check --from-stage`, 15 minutes, 0 for none) and `keep_files_max` (the most a job may keep for `mulebox fetch`, 200MB) can be changed this way: `capabilities` say what the machine really has, and `[job_env]` and `job_path` reach
every job's processes, so they stay hand edits on the machine. A machine on a mulebox older than
this cannot take a change: upgrade it first.

### Job slices (Linux, opt-in)

A boost raises a job's weight against the other jobs. Without slices it reaches the job's own
processes, but its containers sit in Docker's `system.slice`, where a weight set beside the job
counts for little (docs/design.md, A boost that reaches every part of a job). With slices, each job
runs in a slice of its own under `mulebox.slice`, its containers with it, and a boost raises that
one slice. It needs a Linux node with systemd and cgroup v2, and a small root service,
`mulebox-slices`, installed once:

```sh
mulebox setup build-1                  # brings the node's programs to this version first
mulebox setup build-1 --slices         # each step: what it found, what is left (--json)
```

The steps that need root come back as one line for the node's owner, run once at the node's
terminal; it checks the service's binary and the upgrader against the release's signed manifest
before it installs anything, and changes only what differs, so it can run again. Then run
`mulebox setup build-1 --slices` again: it finds the service running and turns `slices` on.
Later versions of the service come with `mulebox setup`, through the same upgrader as the
gateway's, with no password. A version with no signed release cannot install it.

```sh
mulebox machine slices status build-1  # on, off, or on but unavailable and why
mulebox machine slices off build-1     # new jobs go back to today's layout; on turns it back
mulebox machine config build-1 --slice-weight 100   # all jobs against your own session (100)
```

`slice_weight`, 50 by default, is the weight of all jobs together against the owner's own session
(`user.slice`, 100): at 50 jobs yield to a desktop in use; 100 suits a node with no desktop. Both
settings are also in the dashboard's node settings. A node without the service keeps today's
layout whatever its settings say; `mulebox machine slices status` says why. To remove it, as root:
`systemctl disable --now mulebox-slices`, then delete `/etc/systemd/system/mulebox-slices.service`,
`/etc/systemd/system/mulebox.slice`, `/etc/mulebox/slices.toml`, `/usr/local/sbin/mulebox-slices`
and `/usr/local/lib/mulebox-slices/`, and `systemctl daemon-reload`.

## Two-factor codes

Some actions ask for a six-digit code from an authenticator app on your phone (any TOTP app): the
dashboard's first password, a third boost in a row, pairing a dev machine, turning away mode on. No
relay is needed for them, and nothing is set up on the dev machine: the secret lives on the node
that runs the queue, under a system user of its own that jobs cannot read, and on your phone.

Turn it on in one of two ways. Both start on the dev machine, at your own terminal, and ask your
sudo password for the node once:

```
mulebox 2fa setup              # shows the QR code in the terminal and asks the app's first code
mulebox 2fa setup --on-page    # shows a one-time key: type it on the dashboard, in Settings, 2FA,
                               # which then shows the QR code and asks the first code
mulebox 2fa status             # whether it is on
```

- The one sudo step makes the system user `mulebox-gateway`, its folder, the gateway program
  (checked against the signed release), its upgrader and one sudo rule. It installs no service.
- **The one-time key** proves the person on the page is the one who ran sudo on the node, so
  nobody passing an open dashboard, and no job, can turn 2FA on with a phone of theirs. It works for
  15 minutes and one setup; five wrong keys end it. Run the command again for a new one.
- The dashboard is plain HTTP unless you set up HTTPS, so the secret crosses your network once
  when the page shows it. On a network you do not trust, use the terminal.
- Run by an agent, or with no terminal, the command only puts the files in place and changes
  nothing: it prints the one sudo line for you to run on the node.
- **Remote access later** finds the same secret: `mulebox remote setup` keeps it, and the entry in
  your app goes on working. If `mulebox remote setup` came first, 2FA is on already.
- **A new or lost phone**: on the node, forget the old secret, then run `mulebox 2fa setup` again:
  `sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway reset-2fa`
- The queue's node must run Linux. On a Mac the dashboard's password is set on the node.

## Remote access, in order

[away.md](away.md) is the short path, with what works from away and what stays at home. This section is every
step on its own, once, in this order. An agent may run every read-only step and check alone, and shows the
user the rest.

| # | Step | Where | Who |
| --- | --- | --- | --- |
| 1 | The relay: plan, install, DNS and the check ([relay.md](relay.md), sections 1 to 6) | the VPS | plan and check: an agent; install (sudo), DNS and Cloudflare: the owner |
| 2 | The line for the node: `sudo mulebox relay home add home` ([relay.md](relay.md), section 7), shown once; keep the whole line | the VPS | the owner |
| 3 | `mulebox setup <node>` at the current version, which puts `mulebox-gateway` and `mulebox-link` in place (The binaries, below) | the dev machine | anyone |
| 4 | The gateway's own user and 2FA: the sudo step in [The gateway's own user](#pairing-a-dev-machine-for-remote-access), its last line at the node's own terminal with the authenticator app | the node | the owner |
| 5 | The gateway's upgrader, once ([The gateway upgrades itself](#the-gateway-upgrades-itself)) | the node | the owner (one sudo line) |
| 6 | The gateway's service, and the relay's address with the line of step 2 ([The gateway's service](#the-gateways-service-remote-access-from-away)) | the node | the owner (sudo) |
| 7 | Pair each dev machine: `mulebox remote pair` ([Pairing](#pairing-a-dev-machine-for-remote-access)) | the dev machine, at home | the owner (a 2FA code) |
| 8 | Start the relay: `mulebox away on --vps vps-1`. The node is always connected since step 6, so this asks no code | the dev machine, at home | the owner |

Then there is nothing to change: away from home, job commands go through the relay by themselves. When in
doubt, `mulebox away off`, from anywhere and with no code.

**Or let `mulebox remote setup` drive steps 3 to 7** (after the relay, steps 1 and 2): run at
home on the dev machine, by you or your agent, it looks at every step and says what it found and
what is left (`--json` for an agent). It asks once whether a relay is set up and its name
(`--relay m.example.com`), or points to `mulebox relay plan`. Every step that needs root goes into
one script it puts on the node, with one line for you to run at the node's own terminal:

```
sudo sh -c 'set -e; t=$(mktemp); ... sha256sum -c --quiet; sh "$t"'
```

That line checks the script against the SHA-256 the dev machine computed, and the script checks
the gateway and its upgrader against the release's signed manifest, so a job that changed a file
in your home folder gets nothing run as root. The script makes the gateway's user, store and sudo
rule, installs the gateway and its upgrader, makes the entry folder, asks you for the line of
step 2 (typed or pasted, never shown), starts the gateway's service, and sets up 2FA with the QR code. Each
part does only what is missing, so the line can run again. Then `mulebox remote setup` again
restarts the coordinator so it opens its remote entry, and `--code <code>` pairs this dev machine
with one code from your app. It ends with `ready`, or the one step left and who does it. Step 8 is yours.

Steps 6 and 7 must come in this order: a device gets the relay's address and its own relay token
at pairing, so one paired before step 6 pairs again. At home, `mulebox away status --json` and
`mulebox remote status --json` say where things stand.

### A node in another place

A machine of yours that is not on the home network, such as one at an office, can take jobs through
the same relay. It runs only the projects you pick, gets none of the home node's `[job_env]`, and
needs 1.167.0 or later on the coordinator's node, the relay's VPS and this dev machine. At home, on a
dev machine that reaches both the coordinator's node and the new one over ssh:

```sh
mulebox remote nodes on                                # a code; stays on until `nodes off`
mulebox remote add-node office-1 --projects example-app  # another code; run it again to upgrade
mulebox remote projects --device office-1 --add other-app  # a code
mulebox remote revoke office-1                         # refused from then on, no code
```

`--dev` starts it in dev mode, where it takes only jobs sent with `--on`. It keeps its certificate by
itself; unused for 30 days, it is added again. Unless you order the nodes otherwise ([Where jobs go](#where-jobs-go)), it
takes a job your nodes at home could run only when they cannot start it within 5 minutes, and one that only it can run at once.

### Where jobs go

`mulebox nodes order` shows, per system, which node a job goes to first. To set it, name the nodes
from the top with the wait before the next one between them:

```sh
mulebox nodes order linux home-1 30s home-2 5m office-1
mulebox nodes order linux --reset     # back to the order mulebox makes itself: home first
```

A change that sends more source code away from home asks a code from your authenticator app.

`mulebox nodes` lists every node, and `mulebox nodes for check` measures each against a job: can it
run there, about when, and which one your order gives it.

One job can go somewhere else: `mulebox check --prefer office-1 --why "needs Safari 18"` tries that
node first, `--on office-1` uses that node alone, and `mulebox nodes pick <job> <node>` moves a job
that still waits. Agents may do this for their own jobs when they say why. To change that:

```sh
mulebox nodes agents ask                    # a pick waits for `mulebox nodes approve <job>`
mulebox nodes agents never                  # jobs always go by the order
mulebox nodes agents --never-pick office-1  # no agent picks this one
```

An agent may also suggest a change to the order. It waits on the dashboard, under To answer, or for
you at the terminal; one that sends more source away from home asks your 2FA code:

```sh
mulebox nodes suggest linux home-1 1m office-1 --why "shop waits behind home every morning"
mulebox nodes approve linux             # or: mulebox nodes decline linux
```

## Pairing a dev machine for remote access

Remote access (docs/design.md, Remote access through a relay; roadmap M27) lets a dev machine use
mulebox away from home through a relay on a VPS. It starts with pairing, which happens **at home
only**: `mulebox remote pair` runs on the dev machine and talks to the node over the SSH it
already trusts on the LAN (your own login, as `mulebox setup` does). The gateway's side lives on
the coordinator's node, never on the relay or the VPS, which takes no part in pairing and never
sees a key, a certificate or a code. Pairing alone opens nothing from away: that takes the relay
([relay.md](relay.md)), the gateway's service below (The gateway's service), and away mode on.

What it does, in order:

1. On the dev machine, `mulebox-link` makes a new device key in `~/.mulebox/remote/` (mode 0700,
   the key 0600). Its private half never leaves that file.
2. The public half goes to the node's gateway, which makes mulebox's own trust root the first
   time, and answers with the key's fingerprint as it received it and its own key's. Both are
   printed (`3f2a 91bc 0d4e 77a1`): the first two lines must match, and mulebox compares the
   whole fingerprint itself and stops if they differ.
3. The 2FA secret was set up once before, by `mulebox 2fa setup` (Two-factor codes, above) or the
   last line of the sudo step below (`mulebox-gateway ... init`, at the node's terminal): it showed a QR code for an
   authenticator app (any TOTP app), with its secret for an app that cannot scan, and kept the
   secret only once the app's first code came back. This is one 2FA secret for you, the owner,
   for all your devices: one entry in the app. Until it is set up, the node refuses every
   pairing (`remote.two_factor_unset`), so nothing running as the node's user, a job included,
   can set 2FA up before you do.
4. Type the code the app shows. The gateway signs the device's certificate, and the dev machine
   keeps it, the root and the gateway's key (pinned) in `~/.mulebox/remote/`.
5. The device may use from away the projects it has run at home before; the pairing is in the
   gateway's audit log. `mulebox remote projects` changes that list (Projects from away, below).

```
mulebox remote pair            # at home, at a terminal; --name to name it, --code to give a code
mulebox remote status          # this dev machine's pairing and when its trust ends
mulebox remote list            # every paired device, its state and trust (--json for both)
mulebox remote revoke <name>   # refuse a device from now on: no code needed
mulebox remote projects        # the projects this device may use from away: tick them
```

- **Projects from away**: you pick which of the node's projects each device may use from away.
  `mulebox remote projects` lists them newest first, with when each last ran and from which
  machine, and at a terminal you type the numbers of the ones to allow; `--add <project>`,
  `--remove <project>` and `--set a,b` do the same in one line, `--device <name>` for another
  device, and `--json` gives the list to an agent, which may propose a `--set` for you to confirm.
  A list that adds a project asks one code from your app; taking projects off asks none. Away,
  a job of a project not on the list is refused before anything is uploaded
  (`remote.code_needed`): the same command with `--code <code>` adds it, once, and it never
  asks again. Every change is in the gateway's audit log.
- **The Remote access page from away**: `mulebox dashboard open` on a dev machine away from home has a Remote access page
  of that machine's own: its projects and compose permissions, trust, limits, sessions and its last 100 lines of the audit log. With one code each it
  adds a project, allows a project's compose jobs, or revokes another dev machine; with none it takes them back,
  revokes this machine or shuts the lock (both cut it off until you are home). The rest stays at home: pairing, 2FA,
  higher limits, opening the lock, the relay, nodes in other places and other machines' projects. The gateway on the node
  answers and checks all of it itself, so the node's gateway must be new enough; an older one is said so on the page.

- **Another dev machine** pairs the same way; it asks a code from the same app, as pairing a
  device raises exposure. A code works once, for its 30 seconds (and one step either side, for
  clocks a few seconds apart). Five wrong codes lock codes out for 15 minutes; codes from away are
  counted for each device apart, twice as long at each lock-out in a row, up to a day, and never lock out home. Every wrong code
  and lock-out is in the audit log.
- **Trust lengths**: a device stays trusted while it is used, until 30 days unused or 90 days
  after pairing, whichever comes first. Then pair it again at home, which gives it a new key.
- **Revoking** (a lost or stolen dev machine) takes effect at once and needs no code; the
  revoked device stays in the list, so its jobs keep their name. An agent may revoke, list and
  read the status alone; pairing and any 2FA code need you.
- **Lost phone or a broken 2FA**: being at home is the recovery. On the node, as the gateway's
  user, `sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway
  reset-2fa` forgets the secret, and the `init` line of the sudo step below, run again at the
  node's terminal, sets up a new one; pairing does not. Paired devices stay paired. Neither step
  is reachable over mulebox's own requests, so a job on the node cannot reset or set up your
  2FA. `init` run while 2FA is set up changes nothing.

**The binaries.** Pairing uses two of mulebox's Rust programs: `mulebox-link` on the dev machine
and `mulebox-gateway` on the node. `mulebox setup <host>` installs both, each built for its
machine's system and chip (Linux or macOS, x86 or ARM): `mulebox-gateway` into the node's
`~/.mulebox/bin/` and `mulebox-link` into the dev machine's. Every node, a worker alone too, also
gets `mulebox-link` (since 1.158.0): with it a node checks a signed release itself, before it
upgrades from one (design.md, Upgrading the node from away). It downloads them over https from
the GitHub release of its own exact version (github.com/typerhack/mulebox, release `v<version>`),
checks each against the SHA-256 published beside it, and uses none that fails the check; one
already there at that version is kept. Every release's binaries also carry GitHub's signed record
of how they were built, which `gh attestation verify <file> --repo typerhack/mulebox` checks. A
mulebox with no release yet, run from a checkout ahead of the last tag, builds them with cargo
instead, for the targets its Rust can build (its own machine's, or one added with `rustup target
add` and a linker for it); otherwise setup says what is missing and how to get it, and sets up
everything else, as only remote access needs them. `MULEBOX_LINK_BIN` and `MULEBOX_GATEWAY_BIN`
name another place for either.

**The gateway's own user (one sudo step on the node).** The trust root, the gateway's key and the
2FA secret must not be readable by jobs, which run as the node's user. So they live in
`/var/lib/mulebox-gateway`, owned by a system user of their own, and the node's user may run the
gateway's one request as that user, and nothing else. Once, on the coordinator's node, as the
node's user (here `alice`), after `mulebox setup` put `mulebox-gateway` in `~/.mulebox/bin/`:

```
sudo useradd --system --user-group --home-dir /var/lib/mulebox-gateway --shell /usr/sbin/nologin mulebox-gateway
sudo install -d -o mulebox-gateway -g mulebox-gateway -m 700 /var/lib/mulebox-gateway
sudo install -o root -g root -m 755 ~/.mulebox/bin/mulebox-gateway /usr/local/bin/mulebox-gateway
echo 'alice ALL=(mulebox-gateway) NOPASSWD: /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway request' \
  | sudo tee /etc/sudoers.d/mulebox-gateway
sudo chmod 440 /etc/sudoers.d/mulebox-gateway && sudo visudo -cf /etc/sudoers.d/mulebox-gateway
sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway init --label "$(hostname)"
```

The last line sets up 2FA, at the node's own terminal (it refuses to run without one, so the
secret never lands in a log): it makes mulebox's trust root and your 2FA secret, shows the secret
as a QR code and as text, and asks the code your authenticator app then shows; with no right code
in three tries it keeps nothing, and you run it again. `--label` is how the app names the entry.

The binary is root's, so the node's user cannot swap it for another program run as the gateway's
user, and the rule allows that exact command line only. `mulebox setup` upgrades the copy in
`~/.mulebox/bin/` itself, and the one root runs through the gateway's upgrader (below), once that
is installed. Without that folder, the gateway keeps its store under the
node's own user, in `~/.mulebox/gateway`, with the binary from `~/.mulebox/bin/` or the PATH: for
trying pairing out only, as a job could read the keys there, and there the first `mulebox remote
pair` at a terminal sets 2FA up itself, as no init step runs. `mulebox remote pair` and `list`
then say "not protected". A store tried out that way should not be moved: remove
`~/.mulebox/gateway` and pair again once the folder above exists.

### The gateway upgrades itself

After the step above, an upgrade of the gateway's service needs no password and no person:
`mulebox setup <host>` does it, on every release, also when an agent runs it. It works through
`mulebox-gateway-upgrade`, a small root program that installs only a release the maintainer
signed (docs/design.md, Upgrading the gateway with no password):

1. `mulebox setup` downloads the release's signed manifest and checks its signature on the dev
   machine (`mulebox-link verify-release`), then puts the manifest, its signature, the gateway
   and the upgrader in the node user's `~/.mulebox/upgrade/`.
2. It runs `sudo -n /usr/local/sbin/mulebox-gateway-upgrade`, which checks it all again as root:
   the signature with the keys compiled into it, a version newer than the one installed, each
   binary's SHA-256. It installs the gateway into `/usr/local/lib/mulebox-gateway/<version>/`,
   switches `/usr/local/bin/mulebox-gateway` to it, restarts the service and watches it for 30
   s; a service that stops or crashes gets the version before back. Then it upgrades itself.

The upgrader is installed once. The first `mulebox setup` that finds it missing prints the line,
for the owner to run on the node, here for `alice`:

```sh
sudo sh -c 'set -e; t=$(mktemp); cp /home/alice/.mulebox/upgrade/mulebox-gateway-upgrade "$t"; echo "<sha256>  $t" | sha256sum -c --quiet; install -o root -g root -m 755 "$t" /usr/local/sbin/mulebox-gateway-upgrade; rm -f "$t"; /usr/local/sbin/mulebox-gateway-upgrade --setup alice'
```

The SHA-256 in it comes from the signed manifest, checked on the dev machine, so the one sudo
never installs a file a job changed. `--setup` writes `/etc/mulebox/gateway-upgrade.conf` and one
sudoers rule, checked by `visudo` before it is put in place, that lets `alice` run the upgrader
with no argument only. Run `mulebox setup <host>` again: it upgrades the service. Its last line
says what happened: `upgraded`, `already` (nothing to do), `refused` (not signed, not newer, not
for this machine) or `failed` (the version before back in place). Going back to an older version
is refused: that needs the owner's own `sudo install`, as above.

A release whose manifest is not signed yet (the maintainer signs each after CI built it) leaves
the service at its version, and setup says so; run it again later.

### Upgrading the node from away

Away from home, with remote access on, a paired dev machine asks the node to upgrade itself:

```sh
mulebox remote upgrade 1.161.4 --code -     # the code from your authenticator app, on stdin
```

The relay carries the request and its progress only. The gateway first asks the node whether it
can take that version (a node that announces `upgrade-release-v1`, a version newer than the one it
runs), so no code is spent on one that cannot; then it checks the code, writes the device, node
and version in its audit log, and passes the request on without the code. The node downloads that
exact release from GitHub itself, checks its manifest with its own `mulebox-link verify-release`,
then the version, the wheel, the dependency lock and the gateway's files against the signed
digests, and goes in line first, as `mulebox setup --when-idle` does: it waits for running jobs,
installs, keeps the 60 s trial that puts the version before back (the store too, when the new
version changes it), and upgrades the gateway through its upgrader. The command follows each step
through the restart and ends with `upgraded`; `--detach` returns at once and `--follow <job>`
comes back to it; `--node <name>` picks a node when there are several.

| What you see | What it means |
| --- | --- |
| `upgrade.not_newer` | the node runs that version or a newer one; a downgrade is the owner's, at home |
| `upgrade.not_signed` | the release has no signed manifest yet; nothing was installed; ask again once it is signed |
| `upgrade.check_failed` | a signature, version or digest did not match; nothing was installed; never retried, as it may be an attack |
| `upgrade.unsupported` | the node or its gateway is older than upgrades from away: upgrade once at home with `mulebox setup` |
| `upgrade.no_answer` | the node was silent longer than an install takes: the outcome is not known yet, never failed; `--follow <job>` later |
| `upgrade.at_home` | the request went over ssh, not the relay: at home, `mulebox setup <node> --when-idle` |

### The gateway's service (remote access from away)

With the relay installed ([relay.md](relay.md)) and the sudo step above done, the gateway runs as
a service of its own, as the `mulebox-gateway` user. While remote access is on it holds one
connection out to the relay (nothing listens on the node), takes each paired device's connection
through it, checks the device's certificate against its table on every request, and passes what
is open from away (docs/design.md, The gateway as built) to the coordinator's remote entry: a
socket in `/var/lib/mulebox-remote`, which the coordinator's own service holds. It needs neither
the node user's shell nor its SSH key. Once more on the coordinator's node, as its user (`alice`
here), with the relay's address and the whole line that `mulebox relay home add` gave on the VPS:

```
sudo install -d -o alice -g mulebox-gateway -m 2750 /var/lib/mulebox-remote
~/.mulebox/bin/mulebox service restart coordinator
sudo -u mulebox-gateway /usr/local/bin/mulebox-gateway --store /var/lib/mulebox-gateway relay set --url wss://m.example.com
/usr/local/bin/mulebox-gateway systemd-unit | sudo tee /etc/systemd/system/mulebox-gateway.service
sudo systemctl daemon-reload && sudo systemctl enable --now mulebox-gateway
```

- The first line makes the entry's folder: yours, readable by the gateway's group only, so no
  other user of the node reaches the coordinator through it. The coordinator's service starts
  its entry there when it starts, hence the restart. (`~/.mulebox/bin/mulebox` by its full path,
  as a shell over ssh that runs one command may not have it on its PATH.)
- `relay set` asks for the line of `relay home add` at the terminal, with nothing shown as you type (or
  reads it from stdin). It is never on a command line, in a log or in an answer, and lives only in the
  gateway's store (`relay.json`, mode 0600).
- The first `relay set` turns remote access on, always connected; `--for-a-time` after the address leaves
  it off until `mulebox away on`. A gateway that had a relay keeps what it had.
- Set the relay **before pairing**: a device gets the relay's address and a relay token of its own at
  pairing, and keeps them in `~/.mulebox/remote/relay.json`; the node keeps only the token's hash. A
  device paired before the relay was set, or before 1.70.0, pairs again.
- The node's dashboard sets a relay too, with your code: Remote access, **Add a relay**. The line is typed
  there only over HTTPS or through `mulebox dashboard open`, where nobody on the network can read it. A page
  over plain HTTP says so in place of the field.
- For later: `relay add --name studio --url wss://relay.example.net` adds [another
  relay](away.md#more-than-one-relay), and `relay decoy` takes the hash of the [decoy](relay.md#a-decoy) on
  the VPS of a relay set before there was one (`--name studio` for another than the first). Neither asks a
  code, as the gateway's user holds the store itself; the dashboard always does.
- The unit runs the gateway with a read-only system, no home folders, and write access to its
  store and the entry's folder only. `journalctl -u mulebox-gateway` shows what it does; no
  request's content and no token is logged.

**Away mode** is the gateway's lock. It stays open until you turn it off (always connected), or ends by
itself at its time. `mulebox away`, on the dev machine at home, switches it and the relay together:

```
mulebox away on --vps vps-1             # the VPS's ssh name, given once; starts the relay. On a node
                                        # that is not always connected: 12 hours, with your code
mulebox away on --for 3h                # for a time, 7 days at most; ends always connected too
mulebox away on --always                # until you turn it off, after restarts too
mulebox away status                     # on or off, until when, the relay, and whether the
                                        # gateway reached it (--json)
mulebox away off                        # both off now, no code (the relay stays on
                                        # for nodes in other places, if you let them in)
```

The relay's VPS needs `relay install` of 1.79.0 or later, which writes the sudo rule that lets it switch
with no password ([relay.md](relay.md), section 7).

`away on` turns the gateway's lock on first (a wrong code changes nothing on the VPS), then gives
the relay the same end time and starts it; a relay that will not start turns the gateway off
again. Both end by themselves at that time, but the relay runs on while nodes in
other places are let in. Each switch is in the dashboard's settings history.
`on` and `status` reach the node over your own ssh, so they work at home only. From away, `away
off` still stops the relay, which ends every remote session at once, and passes (exit 0, `"gateway":
"not reached"` in `--json`): it says the node's lock could not be reached, and that it ends at its time or
with `away off` at home. A relay it could not stop then, or whose VPS this machine was not told, is an error
(`remote.relay_switch`) that names it and the command that stops it. To start the relay from away, `mulebox dashboard open --relay`. The gateway's lock alone, on the node:

```
mulebox remote-gateway away on --for 12h   # 12h if left out, 7 days at most; --always until turned off
mulebox remote-gateway away status         # on or off, until when, and the relay connection
mulebox remote-gateway away off
mulebox remote-gateway limits              # per device: sessions, uploads at once,
                                           # watch streams, queued jobs (--uploads 3 ...)
```

Turning away mode on, and raising any limit, asks a code from your authenticator app (or takes
`--code <code>`), as anything running as the node's user, a job included, may send the gateway's
requests through the sudo rule above: without your code, only what lowers exposure goes through
(`away off`, `away status`, lower limits, revoking a device). Wrong codes at home count with pairing's:
five lock codes for 15 minutes; those from away count for the device that sent them. These switch the gateway's lock only. Every request from away is written to
`/var/lib/mulebox-gateway/requests.jsonl`: when, the device, the message, the project, the
snapshot's digest and the outcome, never its content; past 16 MiB its older half goes. Revoking a device (`mulebox remote revoke
<name>`) closes its open sessions within a second and takes its relay token off the relay.

**Using it from away.** Nothing changes in how you work: on a paired dev machine, a command whose
node does not answer at home (its ssh port, tried for 2 s, and again for 3 s if the relay then fails before sending anything) goes through the relay, and says so
on stderr.
From away a device runs, follows, cancels and fetches its own jobs (`check`, `run`, `wait`,
`status`, `logs`, `events`, `ok`, `cancel`, `fetch`) and reads `queue`, `history`, `projects` and
the machines, filtered to its projects; moving, pausing or boosting a job, `hold`, project and
queue settings, `stats`, `usage` and `storage` work at home only (`remote.not_allowed`), as do
the owner's commands (setup, `machine`, `remote-gateway`). A dropped connection
does not start a transfer again: an upload or `mulebox fetch` goes on from where it stopped,
up to six drops. One session is kept warm between commands (`MULEBOX_LINK_HOLD=0` turns that
off). A device fetches only the files of jobs it sent itself.
A job sent from away always runs isolated, in a container of its own (Isolation per job), and
walled off from the home network: its only way out is a proxy of mulebox's that reaches public
addresses only, never the node, its LAN, the router or a VPN's private range. mulebox points the
job at it (`HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY` and their lower-case forms), which git over
HTTPS, curl, pip, uv, npm, pnpm, cargo and Go read; git over ssh, a database on the LAN and tools
that ignore those variables (Java's, for one) do not get out, and the job's log ends with what the
proxy refused. It takes a Linux node with Docker on mulebox 1.78.0 or later. A job that cannot run
that way is refused before anything is uploaded: an Apple job (`remote.apple_refused`, a Mac has
no container), and a compose job unless you allowed that project's compose jobs for that device
(`remote.compose_refused`). `mulebox remote projects --compose-on <project>` allows it at home, with one
code from your app (`--compose-off` takes it back, with none); the project must be on the device's
list too (`--add <project>` first, its own code: the two are refused together); from away the Remote access page of `mulebox dashboard open` does the same,
and a refused job gives you a question with a link to answer it ([away.md](away.md)). Such a job runs walled too, on a
node with mulebox 1.94.0 or later: its services on internal networks of the job's with no address
of the node, their way out the same proxy, the services reaching each other directly. Its images
come only from registries at public addresses (`remote.registry_private`), and one on the host's
network or mapping a name to the node is refused. A service that builds its image (`build:`) is
built in a builder of the job's own, walled the same way, on a node with mulebox 1.162.0 or later
([Builds from away](#builds-from-away)).

### Builds from away

A compose service with `build:`, sent from away, is not built by the node's Docker, whose builds
run on the node's network. Each job from away that builds starts a builder of its own (BuildKit's
rootless image, pinned by digest) on the job's walled network: its RUN lines reach only public
addresses, through the same proxy as the job, and nothing of your LAN, router or the node; the
image it gives back is checked before the node loads it (one image, with exactly the name mulebox
gave it), and the builder is removed with everything it held. Each RUN line runs in a sandbox of
its own inside the builder, which needs, for that container alone: mulebox's own seccomp profile
in place of Docker's, `/proc` paths Docker hides shown, the SETUID and SETGID capabilities kept,
and, on a kernel that restricts unprivileged user namespaces (Ubuntu 23.10 and later), an AppArmor
rule. The builder runs as a user with no capability on the node; it does reach more of the kernel
than a job's own container (design.md, Compose from away, stage 3).

The AppArmor rule, `/etc/apparmor.d/mulebox-builder`, lets only a container started under that
name make user namespaces, and confines nothing else: the shape Ubuntu ships for buildah, podman
and rootlesskit. It needs root once. `mulebox remote setup`'s script installs it on a new node;
on a node set up before, `mulebox setup <node>` prints the line for the owner, here as it is:

```sh
sudo sh -c 'printf %s '"'"'abi <abi/4.0>,
include <tunables/global>

profile mulebox-builder flags=(unconfined) {
  userns,
}
'"'"' > /etc/apparmor.d/mulebox-builder && apparmor_parser -r /etc/apparmor.d/mulebox-builder && echo '"'"'mulebox: the builder rule is loaded'"'"''
```

The worker offers builds from away (`walled-build`) only once it has proven them itself: when it
starts, and every 6 hours, it starts the builder with a job's exact options, on no network, and
builds a RUN line that must print (about 2 s; the builder's image is pulled once, about 80 MB).
`mulebox doctor` says for each node whether it builds walled. Each build from away starts cold,
with no layer cache from earlier jobs. To take the rule away: `sudo apparmor_parser -R
/etc/apparmor.d/mulebox-builder && sudo rm /etc/apparmor.d/mulebox-builder`.

**Why Apple jobs are refused from away.** A job from away is walled off because a stolen dev
machine, or a copied key, could send one from anywhere. On Linux, Docker gives that wall: a fresh
container on a network that cannot reach the home. A Mac cannot do the same for an Apple build:
there are no macOS containers, and Xcode and the simulators need the real Mac. An Apple job
therefore runs directly on the Mac as the node's user, with its files, its keychain and the home
network all in reach; allowing that from away would turn a stolen device into a door into your
home. So Apple jobs run at home only (docs/design.md, Remote jobs: "Apple jobs from away:
refused, as a Mac gives no container"). The relay would carry them like any other; it is the
job, not the connection, that cannot be walled off.
`MULEBOX_ROUTE=ssh` or `MULEBOX_ROUTE=relay` forces one way.

**Speed from away.** A job's files come back from the node over the node's own upload, which at
home is often the slowest part of the line: on a node measured at about 7 KB/s up, a 3 MB `fetch`
took 7 minutes while its job ran in 6 s. A `fetch` that only trickles is still working (it ends a
stream after 2 minutes with no byte, and resumes); what the relay adds to a `check` is a few
seconds. `keep:` only what you need back.

## A relay on a VPS

Remote access goes through a relay on a VPS you already have, behind the web server already
serving its ports 80 and 443. [relay.md](relay.md) is the whole procedure, written so an agent can
follow it: what to ask the user, `mulebox relay plan` (read-only: every change, with the full text
of every file), `mulebox relay install` (the owner's yes; all put back if a step fails),
`mulebox relay check` (DNS, HTTPS, the 404s, and the relay's own side), DNS and Cloudflare's
settings, upgrading it, and undo for nginx and for Caddy.

## Security model

mulebox is for one owner and the projects that owner trusts. It is not a sandbox.

- Everyone who can `ssh` to a node can already run anything there, so the client commands
  have no accounts or permissions of their own.
- A job runs as the machine's normal user, in that user's systemd session, with Docker. A job,
  and any package a job installs, can read that user's files, including ssh keys, `node.toml`,
  the runners' credentials and the logs of other projects, and can change the coordinator's data
  and mulebox itself. Docker access makes that root in all but name.
- So a machine used as a desktop shares all of that with every job. A dedicated user keeps the
  desktop's files out of reach only without the `docker` group, and mulebox's Docker jobs need
  that group. For a real boundary, use a machine that holds nothing else, or set
  `isolation = "container"` in node.toml: each job then runs in a confined container with no
  Docker socket, home folder or keys (docs/design.md, Isolation per job).
- A worker on another machine reaches the coordinator with a key of its own. Its line in
  `authorized_keys` has `restrict` (no forwarding, no terminal) and a forced command,
  `mulebox ssh-gate --worker <name>`, which runs only `mulebox rpc`, `rpc-download <job>` and
  `rpc-upload-files <job>`, and over `rpc` only a worker's requests: claims, job reports, logs and
  runner slots. The gate knows which worker the key is, so it acts only as that worker: it claims
  and reports as itself, and reads the snapshot of a job only while that job is its own. So that
  key cannot open a shell, submit work or speak for another worker, but it can take jobs. A job on
  the worker can read that key, like everything else of its user. Lines from before 1.61.0 get the
  worker's name when the coordinator's service starts.
- A dev machine reaches the coordinator with a key of mulebox's own too, once `mulebox setup`
  (or `mulebox device add`) made it: `~/.mulebox/keys/device`, whose line has `restrict`, a
  forced command, `mulebox ssh-gate --device <name>`, and forwarding to the dashboard's port only.
  It runs mulebox's requests, uploads and kept files of its own jobs, and the dashboard's tunnel,
  and is refused a shell, any other port and the owner's requests (node settings, draining or
  removing a node, answering a request for space, upgrades). Those, setup and `mulebox runner`
  keep using your own ssh login, which stays on the dev machine, so an agent there can still use
  it: the device key keeps the shell key out of the requests made all day, and a dev machine
  that holds only a device key is limited for real. `mulebox device list` shows the device keys
  on the node, `mulebox device remove [name]` takes one off, which cuts that dev machine off at
  its next connection (docs/design.md, A key of mulebox's own).
- Pairing for remote access happens at home over that same trusted SSH, never through the relay.
  The gateway's keys and the owner's 2FA secret live under a system user of their own on the
  coordinator's node, out of jobs' reach (Pairing a dev machine, above). A job on the node, as
  the node's user, can still ask the gateway what the owner's login can, but pairing a device
  needs a code from the owner's app once 2FA is set up, and 2FA can be set up only while there
  is none: before the first pairing, or after a reset, which needs `sudo`. So pair the first
  device right after the sudo step, and `mulebox remote list` shows every device paired. A device's trust ends after 30 days unused or 90 in all, and
  `mulebox remote revoke` ends it at once.
- The compose checks stop a CI file's assumptions from reaching past the job, not an attacker.
- Redaction is a safety net built on patterns and on `[job_env]` values with a secret-looking
  name. Keep real secrets out of jobs: a value printed in another form is not found.
- With `mode = "lan"` and `lan_tls` off, the password and the session travel in the clear. With
  `lan_password = false`, every device in `lan_range` can read all queues and job logs, CI output
  from the machine's GitHub runners included.

## Upgrade

With remote access, the relay's VPS goes first: [Upgrade a setup you have](away.md#upgrade-a-setup-you-have)
has the whole order.

Update the dev machine's own client to the newest release on PyPI, with the tool that installed it
(`uv tool upgrade mulebox` or `pipx upgrade mulebox`; from a clone, `git pull` and the same
`pip install .`), then send the same version to the machine:

```sh
mulebox setup build-1
```

A machine turned off with `mulebox off` is not upgraded: turn it on first (`mulebox on build-1`).

The installer puts the wheel into a new venv beside the one in use, swaps it in with one rename
(docs/design.md, Sudden power loss), updates the unit files and restarts the services. A running job is interrupted by the restart (state `interrupted`,
never replayed), so `mulebox setup` stops if a job is running. `--when-idle` waits instead: the upgrade becomes a row in the machine's line, first, exactly as
with `--queued` below, and the dev machine follows it, saying where it stands, until it has
installed; then setup goes on as usual. The machine installs it itself, so a dev machine that
dies or is closed mid-way stops nothing, and Ctrl-C takes the upgrade back while it waits (once
installing, it goes on). A machine whose mulebox is older than 0.89 has no line for upgrades: it
is held back with a drain instead, as before. `--now` upgrades at once. `node.toml` is kept.

`mulebox setup <machine> --queued` does what `--when-idle` does without keeping the dev machine: the
new version goes to the machine and becomes a row in its line, "mulebox upgrade to X", and the
command returns. Nothing new starts on that machine (jobs and CI runs wait), the running jobs
end, it installs, and the line goes on. With `--behind` the jobs already waiting go first. It
shows in `mulebox queue` and on the dashboard; `mulebox status <id>` follows it, `mulebox logs
<id>` has the installer's output, and while it waits it can be moved like a job or taken back
with `mulebox cancel <id>`. Once installing it cannot be cancelled. It does not run the first
job `setup` runs otherwise. If its waiter goes away (a reboot), the row goes after 90 s and the
machine runs jobs again.
Upgrade the coordinator and every worker together: a worker's stage rows and toolchain
reports, and detached jobs, need both to be new. `mulebox doctor` shows the versions.
An upgrade is on trial for its first minute (docs/design.md, Upgrades on trial): every service
must keep running and the worker must reach its coordinator. If not, or if any step fails once
the new venv is in use, the installer puts the version before back, restarts its services, and
exits 1 with the reason: `mulebox: the upgrade did not hold: the worker service restarted
(it crashed, or was restarted) 7 s after the upgrade`, then that the upgrade was undone and
the version before runs again. The services' logs (`mulebox service logs`) show what the new version did.
`MULEBOX_TRIAL_S` sets the length in seconds, for the installer's environment.
When the Python minor version changed, the new venv is built afresh rather than copied. Venvs
past the one in use and the one before it are removed from `~/.mulebox/venvs/`; older
`~/.mulebox/tmp/venv-old-*` folders from before 1.47 are safe to delete.

## Power cuts

A node comes back from a power cut on its own once two things are set: in its firmware (BIOS or
UEFI), "restore on AC power loss" (or "power on after power failure") set to on, and on Linux
`loginctl enable-linger <user>`, so the user services start at boot with nobody logged in. A Mac
node needs "Start up automatically after a power failure" in its energy settings and its user
logged in automatically.

After the cut, the job that was running ends `interrupted` (exit 75) and is not run again; queued
jobs run; leftovers are removed before the node takes a job; each branch runs its `setup` once
more, as what it wrote may not have reached the disk. An upgrade cut short leaves the old version
working. What is checked and why: docs/design.md, Sudden power loss.

## Uninstall (manual)

There is no uninstall script on purpose: removing files is your decision. On the node:

```sh
mulebox service stop worker coordinator dashboard
# Linux:
rm ~/.config/systemd/user/mulebox-*.service   # after removing every runner
systemctl --user daemon-reload
# macOS:
rm ~/Library/LaunchAgents/mulebox-*.plist
```

Then remove `~/.mulebox/` (venv, roots with job folders, caches, queue database and logs)
and `~/.config/mulebox/` yourself once you no longer need them. Disable lingering if you
enabled it only for mulebox: `sudo loginctl disable-linger alice`. On the dev machine, remove
`~/.config/mulebox/client.toml` and uninstall the client package.

## Checking Docker on a machine

`tools/drill_compose.py` starts a small `compose:` project on a real Docker daemon, checks
that what mulebox generates ends up labelled, private to the job and reachable by service
name, and removes it with the worker's teardown. It pulls nothing but needs `redis:7-alpine`,
or `--image` with `redis-cli` in it, and removes only what carries the labels of a job id it
made up. Run it from the dev machine:

```sh
ssh build-1 '~/.mulebox/venv/bin/python - --real-docker' < tools/drill_compose.py
```

## Troubleshooting

See [troubleshooting.md](troubleshooting.md).

## Using the dashboard

From the dev machine:

```sh
mulebox dashboard open                 # opens the browser; Ctrl-C closes the tunnel
mulebox dashboard open --no-browser    # only prints the URL
mulebox dashboard open --port 8091     # if local port 8090 is taken
```

If `[dashboard] port` was changed in `node.toml`, pass the same value as `--remote-port`.
Nothing but the SSH connection is exposed: the page is reached only through the tunnel.

Away from home, on a paired dev machine, the same command serves the page from that machine itself, on 127.0.0.1, and
returns at once; `--no-browser` then prints an address that is good once, for a minute. What it shows: [away.md](away.md).

### Steering jobs and machines

The dashboard is the owner's, on your own network, and steers any job. From a dev machine its
key steers only the jobs it sent (`job.not_yours` for another's, GitHub runs included); an agent
boosts or moves a job first only on the user's yes, and a third such lift in a row of one
project needs the owner's 2FA code (`boost.code_needed`), typed at their terminal:

```sh
mulebox pause <job-id>      # a waiting job keeps its place and does not start;
                            # a running one is frozen where it is, its containers too
mulebox resume <job-id>     # goes on where it stopped
mulebox first <job-id>      # a waiting job goes to the front of the line
mulebox up <job-id>         # one place ahead (down: one back)
mulebox last <job-id>       # to the end of the line
mulebox boost <job-id>      # the job gets the machine's CPU and disk first, and the
                            # machine starts no job without a boost until it ends; past
                            # its `boosts` (1 unless you set it), this takes the boost
                            # from another running there, and says which
mulebox normal <job-id>     # ends the boost; the job keeps its place in line
mulebox machine pause <name>    # the same as `machine drain`: no new jobs there
mulebox project pause <name>... [--minutes 60]  # none of these projects' jobs or CI runs
                                # starts; the rest go on; ends by itself
mulebox project resume <name>...   # and `mulebox project paused` lists them
mulebox machine resume <name>
mulebox project retire <name>      # what retiring would free and keep; --yes retires it
mulebox project unretire <name>    # back in every list; a new job of it does this by itself
mulebox projects --retired         # each retirement and each node's cleanup; --all lists both
```

A retired project (docs/design.md, Retired projects) leaves Usage, Statistics, Storage's lists,
Settings, Order and `mulebox projects`; its history and logs stay, and History marks its jobs.
Its files go on every node: branch folders (the newest too), its repository copy, its package
caches and job folders, and on the coordinator its last snapshot and the kept files of its jobs.
Docker images, the shared browsers and toolchains stay. A node that is offline cleans up when it
is back; one on a mulebox older than this shows `unsupported` and keeps its files until it is
upgraded, then cleans up with its first contact while the project is still retired. Retiring is refused while a job of the project waits,
runs or is paused, the project is paused or you keep it (the pin). Its next job brings it back
and starts cold. An agent may retire a project alone when all that goes can be made again; when
kept files would go it needs your code (`--code -`) or the dashboard. On the dashboard: Storage's
Retired tab, a project's Retire action, and the settings window's Retiring, where a project with
no job for 15, 30 or 60 days retires by itself (off unless you set it; three days' notice first).

Every pause says who made it and why (docs/design.md, Pauses say who and why). `--reason` is
required when an agent pauses a job, a project or a machine, or holds a node; a person may leave
it out. mulebox finds the agent and its session itself (`AI_AGENT`, `CLAUDE_CODE_SESSION_ID`,
`CODEX_THREAD_ID`, or `MULEBOX_AGENT` for an agent that sets none of these), with the dev
machine and the project the command was run from; `--by` names someone it cannot find. A waiting
job's reason, `mulebox project paused`, `mulebox machine list` and the dashboard's notices
panel show them, whole-node stops first: an upgrade waiting for its turn (`setup --queued` or
`--when-idle`), and a hold. A pause from the dashboard is
recorded as the dashboard, with the viewer's address.

The order of the line has rules of its own, first come first served until you set one
(docs/design.md, Order of the line). They live on the coordinator, not in a project's
`.mulebox.yml`, so a project cannot raise itself:

Three order modes are presets over those rules: `arrival` (the default, first come first served,
with the levels you set), `quick` (Quick jobs first: a job that always finishes in under a minute,
known from at least 3 past runs, goes ahead of long ones, each long one passed once only, and each
node has one extra place beside its full slots for one such job at a time), and `custom` (the
switches below as you set them).

```sh
mulebox queue rules                     # show them
mulebox queue rules --mode quick        # quick jobs first (arrival: back to the default)
mulebox queue rules --quick-limit 30    # quick means its longest recent run is under 30 s
mulebox queue rules --quick-place off   # the lane alone, no extra place beside full slots
mulebox project priority example-app high      # low, normal, high or -3..3
mulebox queue rules --branch main=1     # a branch (or 'release/*') goes ahead
mulebox queue rules --github 1          # GitHub runs ahead of agent jobs
mulebox queue rules --workflow CI=1     # runs of one workflow (its `name:`) ahead
mulebox queue rules --fair-turns on     # projects take turns: a burst does not hold back one job
mulebox queue rules --shortest-first on # among equals, what usually takes least goes first
mulebox queue rules --quick-lane on     # custom mode: the quick lane among the other switches
mulebox queue rules --aging 30          # every 30 min in line adds a level (0: off)
mulebox queue rules --reset             # back to first come, first served
```

Moves by hand still come first, and move only the job you move: `mulebox up <job>` puts it just
ahead of the job it passed, and it keeps that place when a rule changes; the other jobs go on in
the rules' order. While a rule is on, or for a moved job, `mulebox queue` and `mulebox status` say
why each waiting job is where it is (`place:`). A workflow level needs the runner's hook from
mulebox 1.16.1 or later on the node, which sends the workflow's name. A switch turned on while
the mode is `arrival` (or `quick`) moves it to `custom`, so it works. The quick place takes agent
jobs only on a node whose worker knows it (as new as the coordinator); GitHub runs use it on any.

A paused job is not asked whether it is stuck, and resuming it answers what was asked meanwhile.
A paused job still holds its slot and its memory. While a boosted job runs, its node starts no
job without a boost, a GitHub run's included; a node boosts as many running jobs at once as its
`boosts` setting (1 unless you change it), and boosting one more takes the boost from the oldest
(the answer names the job that lost it). Each of these commands takes
`--json`: one object at the end with the job's `state`, `position`, `paused` and `boost`, and
`boost_taken_from` when a boost moved from another running job.

## Skill for coding agents

The package ships a skill that teaches a coding agent to work through mulebox in any project.
It is short on purpose: `mulebox contract` has the project's jobs, and `mulebox guide <topic>`
everything else. You can read it in
[mulebox/client/skill/SKILL.md](../mulebox/client/skill/SKILL.md).

A project whose AGENTS.md or CLAUDE.md has [the mulebox rule](agents.md#agent-rule) needs no skill
loaded: `mulebox contract` prints the same rules, and a running session is told when they change
(`mulebox contract --new`). So a rule that says to load the skill in every session can go.

For Claude Code, `mulebox setup` installs it for all your projects: into every Claude config
folder on the dev machine that has no copy yet, and it updates the copies that are out of date.
`mulebox setup <host> --no-skill` installs none (out-of-date copies are still updated). By hand:

```sh
mulebox skill install    # into every Claude config folder that exists here
mulebox skill status     # your mulebox, the latest release, and each copy's version; changes nothing
mulebox skill update     # replace out-of-date copies, after upgrading mulebox
```

`status` reads like this, and says what to run for anything that is behind:

```text
this mulebox: 1.55.3 (installed with uv)
latest release: 1.55.3, the one you have
skill in ~/.claude: 1.55.3, the same as this mulebox: up to date
skill in ~/.claude-work: from mulebox 1.54.6, out of date. Run `mulebox skill update`, or ask your agent to update the mulebox skill (it then has this mulebox's, 1.55.3)
```

The latest release is asked of PyPI, only by this command, with nothing of yours in the request;
offline, it says it could not tell. Each copy mulebox writes ends with a line naming the version
that wrote it; a copy from before 1.55.3 reads "from a mulebox before 1.55.3".

These cover `~/.claude`, `~/.claude-work` and the folder `CLAUDE_CONFIG_DIR` names, those that
exist; `--config-dir <folder>` names one instead, and may repeat. `update` replaces hand edits
in a copy, and leaves alone a skill folder that is a link.

The skill moves with mulebox, so its version is always the dev machine's mulebox: there is no
separate download, and the newest skill is the newest mulebox's. Upgrading goes: upgrade mulebox
on the dev machine (`uv tool upgrade mulebox` or `pipx upgrade mulebox`), then `mulebox setup <host>` installs that
same version on the node and, at its end, updates the out-of-date skill copies on the
dev machine. A copy
that is still old, after an upgrade without `setup`, is caught by the session: the skill tells
the agent to run `mulebox contract` first, which says on stderr when an installed copy differs
from this mulebox's; the agent then runs `mulebox skill update`, reads the skill again if it uses
it, and tells you. `mulebox doctor` reports it too. Copies from before 0.82.0 lack that last step, but still
run the contract first, so the agent sees the notice.

The dashboard shows the same, for every dev machine that sent a job in the last two weeks: its
notices panel names a dev machine on another mulebox than the node, a dev machine whose skill
is out of date, and a worker on another mulebox than the coordinator, each with its fix.

Agents without skills can read [agents.md](agents.md) instead.

## Dashboard on the LAN

`lan` mode lets other devices, such as a phone, open the dashboard directly at
`http://<address>:8090`, the same port as on the machine itself, with a password unless you turn it off (below). The tunnel above
keeps working. Reserve the
machine's address on your router first, so that it stays the same.

This is plain HTTP: the password and everything on the page cross your network
unencrypted, and browsers mark the page "Not secure". That is fine on a network where you
trust everyone. On an office or shared network, use the tunnel, or HTTPS (below).

On the node, add to `[dashboard]` in `node.toml`, leaving `mode` as it is for now:

```toml
lan_range = "192.168.1.0/24"   # who may connect; must be a private network
lan_address = "192.168.1.50"   # this machine, inside lan_range
```

Then:

```sh
mulebox dashboard password                     # asks twice; at least 10 characters
mulebox dashboard firewall > firewall.sh       # read it, then:
sudo sh firewall.sh
```

Now set `mode = "lan"` and run `mulebox service restart dashboard`. If a step is
missing, the service stops and says which: see `mulebox service logs dashboard`.

The firewall script adds one nftables table that only affects the dashboard's port, and a root unit,
`mulebox-dashboard-firewall`, that loads it at boot. If the port changes, run the two
firewall lines again. It leaves ufw, Docker, VPN clients and
SSH alone, and it is the only step that needs root. To remove it:

```sh
sudo systemctl disable --now mulebox-dashboard-firewall
sudo rm /etc/systemd/system/mulebox-dashboard-firewall.service
sudo rm /etc/mulebox/dashboard-firewall.nft
```

**Optional: HTTPS.** Set `lan_tls = true`, run `mulebox dashboard cert` and restart. To
avoid a browser warning on every visit, trust the certificate on each device: copy
`~/.config/mulebox/dashboard/cert.pem` there and compare its SHA-256 fingerprint with the
one the command printed.

- macOS: open it in Keychain Access, then set Trust to Always Trust.
- iPhone: install the profile, then turn it on in Settings > General > About > Certificate
  Trust Settings.
- Android: Settings > Security > More security settings > Install from device storage > CA
  certificate. The exact path differs by phone.

The device treats it as a certificate authority, the only kind phones fully trust, but it
is limited to this one address and cannot vouch for any other site. It lasts 825 days;
replace it with `mulebox dashboard cert --force`, then trust the new one on each device.
Trusting it on a phone has not been tried yet.

**Buttons.** A job's page has Cancel, Pause or Resume, To front, Up, Down, To end and Boost,
each waiting job in the Queue tab has the same four arrows, and each machine in
the Machines box has Pause or Resume, through the tunnel and at the LAN address alike (see
[Steering jobs and machines](#steering-jobs-and-machines)). To have a page that only shows, set
`controls = false` under `[dashboard]` and restart.

**The password.** Change it, remove it or sign every other browser out under Settings, Password on
the dashboard; it applies at once. Changing and removing take the password in use or a code from
your authenticator app. `mulebox dashboard password` on the node does the same when it is
forgotten, and `--remove` turns it off; neither needs a restart. A sign-in ends
after 7 days unused and after 30 days at most; an upgrade or a restart keeps it.

**Optional: no password.** On a network where you trust everyone, set `lan_password = false` and
restart; the first `mulebox dashboard password` is then not needed. The page opens directly for any
device in `lan_range`, and it still shows your job logs, so leave the password on anywhere else.
To add one later, use Settings, Password (it takes your code: Two-factor codes, above) or the command on the node. The
last change wins: a password set there holds until you edit `lan_password` again.
