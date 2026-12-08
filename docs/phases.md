# Roadmap (phases)

Single source of truth for what is open; the record of what is done is [phases-done.md](phases-done.md). Design: [design.md](design.md).

How to use it:
- "What is open?" -> the first unfinished phase and its open tasks.
- Mark `[~]` when started, `[x]` only when the "done when" check passed (add the date).
- This file holds open work only, so it stays small (agents load it every session). When a task
  is done, move its full text to [phases-done.md](phases-done.md), under its milestone, and leave
  one line here: `- [x] <id> <short title> (<date>, <version>)`. When a milestone's last task is
  done, move the milestone there and list it under "Finished milestones".
- Every finished task is a change: bump [../VERSION](../VERSION) and log it in
  [../PROJECT_LOG.md](../PROJECT_LOG.md) (rules in [../AGENTS.md](../AGENTS.md)).
- New ideas go to "Parking lot", not into the current phase.
- Status: `[ ]` open, `[~]` in progress, `[x]` done, `[-]` dropped (say why).

## Finished milestones
Each in full in [phases-done.md](phases-done.md).
- M0: Project setup (done 2026-11-03, 0.1.0)
- M1: Core queue, one machine, terminal only (done 2026-11-03, 0.5.2)
- M3: GitHub Actions runners (done 2026-11-04, 0.6.5)
- M4: Docker Compose projects (done 2026-11-04, 0.23.0)
- M5: More machines (done 2026-11-13, 1.17.18)
- M7: Agents (done 2026-11-14, 1.17.24)
- M8: Agents at work (done 2026-11-14, 1.17.24)
- M9: Faster and clearer jobs (done 2026-11-06, 0.62.2)
- M10: Reports from real projects (done 2026-11-05, 0.53.1)
- M11: Time limits, decided by the user (done 2026-11-06, 0.64.1)
- M12: Per-job settings (done 2026-11-06, 0.62.2)
- M15: Managed environments (done 2026-11-06, 0.64.1)
- M18: Jobs that respect the agent's time (done 2026-11-07)
- M20: Issues filed by agents (done 2026-11-10, 0.84.2)
- M21: macOS nodes (done 2026-11-14, 1.20.3)
- M22: Apple platform builds (done 2026-11-14, 1.20.2)
- M24: Answers an agent can trust (done 2026-12-03, 1.59.0)
- M25: Several nodes (done 2026-11-25, 1.40.1)
- M26: Agents read everything (done 2026-12-01, 1.55.1)

## M2: Web dashboard
- [x] M2.1 Shared status/event model (also used by the terminal view) (2026-11-04, 0.7.0)
- [x] M2.2 aiohttp server: queue, live log over SSE, history (2026-11-04, 0.7.0)
- [x] M2.3 Resource graphs (CPU per core, memory, disk, Docker) (2026-11-04, 0.7.0)
- [~] M2.4 Access modes `local` (SSH tunnel) and `lan` (password, firewall range; HTTPS
      optional since 0.9.0, user's choice). `local` done 2026-11-04 (0.7.0). `lan` built
      2026-11-04 (0.8.0, plain HTTP 0.9.0): on a real machine, sign-in, live events, session
      end and sign-out work in real Chrome; outside addresses are stopped by the firewall
      and by the app's own check; the tunnel still works. The password is optional since
      0.14.0, off on the author's machine. Open: a reboot and a Wi-Fi drop with `lan` on. Not a
      priority, the user's call on 2026-11-06. Phone-size view: see M2.7.
- [x] M2.5 Optional cancel button with its own protection (2026-11-06, 0.64.1)
- [x] M2.6 Machines panel: every worker, online or offline, free slots (2026-11-04, 0.10.0)
- [x] M2.7 Monitor redesign: boxed live view with meters and graphs, one theme, icon switch (2026-11-06, 0.55.2)
- [x] M2.8 Jobs box redesign: tabs and the queue by machine (2026-11-06, 0.55.2)

## M6: Open-source readiness
- [x] M6.1 License (2026-11-04, 0.25.2)
- [~] M6.2 User docs: install, configure a project, agent rules snippet, troubleshooting. Written
      2026-11-05 (0.52.1). Run 2026-11-07 (0.75.3): a fresh agent with the docs and skill alone, a
      blank Ubuntu machine and a blank laptop, got a Python project passing through `mulebox check`,
      after one request to a person (ssh key, git and python3-venv, linger). It found init's check
      for plain Python broken and the from-nothing steps scattered; both fixed. Open: a stranger.
- [x] M6.3 Repository CI for mulebox itself (2026-11-05, 0.52.1)
- [~] M6.4 Security review; scan history for personal data before going public. Reviewed
      2026-11-05 (0.52.0): 7 fixes, the worst being fork pull requests on self-hosted runners, with a
      security model in docs/install.md. All 143 commits and local branches scanned: no secrets or
      addresses. History rewritten and pushed the same day: project names, author line and time zone
      are gone. 2026-11-11 (0.106.4): all 286 commits scanned again; history rewritten once more, as
      later commits carried the time zone again and two tests a project's name (commits are now made
      in UTC); this repository's own runner unregistered. `mulebox runner register` refuses a public
      repository since 0.101.0. Open: a real fork pull request on GitHub, and asking approval for
      outside contributors' workflows, which GitHub allows only once the repository is public.
- [x] M6.5 1.0.0 release, declared by the user (2026-11-11, 1.0.0)
- [x] M6.6 Signed release tags (2026-12-01, 1.54.5)
- [ ] M6.7 Problems and their fixes, for agents first (the user's ask, 2026-12-07, after an agent
      could not post feedback and neither it nor the user could tell why). troubleshooting.md
      sorted by task (setup, jobs, the node, remote access, feedback), each entry: what you see,
      in the words an agent would search for; why; the command that confirms it; the fix, and
      whether it needs the user. A generated docs/errors.md with every error code and its fix,
      from error_codes.py, with a test that fails when a code has no entry. The skill points to
      both when something fails with no code, before any work-around, and to feedback when
      nothing fits. From then on, every bug found in real use adds or updates an entry in the
      same commit as its fix (AGENTS.md). Done when: a fresh agent, given a node with a setting
      that blocks one command, finds the cause and the fix from the docs and the skill alone.
- [ ] M6.8 A release page a person can read (the user's ask, 2026-12-07): binaries.yml writes the
      release's notes with a table of which file is for which machine, in plain words (a Mac
      with Apple silicon, an Intel Mac, Linux on Intel or AMD, Linux on ARM; the Linux files are
      static and run on every distribution), how to check a file (`gh attestation verify`, the
      signed manifest), and that most people install with `uv tool install mulebox` and let
      `mulebox setup` fetch the rest. The file names stay, as setup downloads them by name. A doc
      on building every program from source (`cargo build --release --locked`) and where to
      put each. Packages (.deb, .rpm, an install script) stay in M28.2. Done when: on the next
      release's page a person picks the right file without knowing what a target triple is.

## M13: Second reports from real projects
Fixes from the second project tests (2026-11-04).
- [x] M13.1 `mulebox doctor` reads Compose's `!reset` and `!override` tags (2026-11-07, 0.72.0)
- [x] M13.2 Images out of reach on the network count as never started (exit 5) (2026-11-05, 0.43.0)
- [x] M13.11 A cache that starts empty says so in the job's log, as that job downloads everything (2026-11-05, 0.53.1)
- [x] M13.15 mulebox runs its own tests through itself (2026-11-05, 0.51.1)
- [x] M13.14 Dashboard: a job's stages as a waterfall, with what is usual as a tick, live while it runs (2026-11-05)
- [x] M13.12 Browsers stay in the shared folder (2026-11-05, 0.49.2)
- [x] M13.13 A failure summary that reads as a network failure says so, as a hint (2026-11-05, 0.53.1)
- [x] M13.10 Docs: a cold cache and slow connections (2026-11-05, 0.48.2)
- [x] M13.9 `needs: [cache-npm]`, for npm projects (2026-11-06, 0.62.2)
- [~] M13.8 `mulebox doctor` says whether the machine can connect to the registries of a project's
      images. A warning, as images it has still work. Built 2026-11-05 (0.47.0): on a build machine
      one registry reached, one unknown host warned. Open: with the VPN really down.
- [x] M13.7 A queued job names the jobs on the machines (`running_ahead`) (2026-11-05, 0.46.0)
- [x] M13.6 A check-in and `status` give the job's last output line, redacted, so `command` does not hide which step is on (2026-11-05, 0.45.0)
- [x] M13.5 `mulebox events` has a `stage` event as a job enters each stage (2026-11-05, 0.44.0)
- [x] M13.4 `usual` counts only runs before the job (2026-11-05, 0.43.2)
- [x] M13.3 The notice for `env:` entries a job goes without reads for one entry and for more (2026-11-05, 0.40.9)

## M14: Dashboard, from real use
Decided by the user on 2026-11-05: the Jobs box comes before more project adoption.
- [x] M14.12 Design system: [design-system.md](design-system.md) with its tokens and specimen
- [x] M14.13 A GitHub run's card and row with the three dots, like an agent job's (2026-11-11, 0.100.2)
- [x] M14.1 Jobs box redesign, in the design system (M14.12) (2026-11-10, 0.98.0)
- [x] M14.10 Dashboard front end in React with Vite (2026-11-10, 0.99.0)
- [x] M14.11 Job minutes (2026-11-10, 0.93.0)
- [x] M14.2 Network use per machine on the dashboard, as jobs download a lot, counting Wi-Fi and a VPN tunnel once (2026-11-10, 0.85.0)
- [x] M14.14 Node settings window (2026-11-13, 1.16.3)
- [x] M14.6 Where a job came from and how long it usually takes, on its card (2026-11-07, 0.69.2)
- [x] M14.7 A CI job's page shows its steps live, with their output (2026-11-07, 0.69.2)
- [x] M14.8 GitHub jobs with their real result, from the runner's own diary (2026-11-10)
- [x] M14.9 Out-of-step strip: dev machine, skill or worker on another mulebox (2026-11-09, 0.83.1)
- [x] M14.3 Steer jobs and machines (2026-11-10, 0.90.2)

- [x] M14.15 Queue order settings on the dashboard (2026-11-13, 1.17.4)
- [x] M14.16 Holds on the dashboard (2026-12-01, 1.54.1)
- [x] M14.17 Kept files on the dashboard (2026-12-01, 1.54.1)
- [x] M14.18 Logo and tab icon (2026-12-01, 1.57.2)

- [~] M14.19 A fresh start each day (the user's ask, 2026-12-06): the first time the coordinator's
      node is switched on in a day, the finished jobs in the Jobs box and `mulebox queue` start
      empty; a later boot the same day keeps the day's, a node up since before midnight keeps the
      last 20 (design.md, A fresh start each day). Built 2026-12-06 (1.60.0), with tests. Done
      when: on the deployed dashboard and through `mulebox queue`, after the node's first boot of
      a day, yesterday's jobs are gone from Recent, Passed and Failed and stay in History, and a
      job that finishes then shows.

- [x] M14.20 Pauses say who and why (2026-12-06, 1.65.1)

- [ ] M14.21 Progress a job can show (the user's ask, 2026-12-07: the time a job usually takes says
      little of how far it is). While a job runs, a percentage from the best signal its output
      gives, named with it so an estimate never looks exact: the runner's own counter where it
      prints one (pytest's `[ 45%]`, Playwright's `[120/340]`, cargo's `running N tests` and its
      lines); else the tests seen so far against the count of the last passing run of that job
      (common/test_counts.py's runners, as they print a line per test or file); else, for builds
      and installs, the stage it is in against the usual length of each stage (the waterfall,
      M13.14). Shown in `status`, `wait` and the check-ins, `--json` and the contract (so agents
      see it), and on the job's card and page. Done when: on the real node, a pytest gate, a
      cargo test and a build each show a progress that moves, in the CLI and on the dashboard,
      and a project with no counter falls back to stages without a wrong percentage.

- [x] M14.4 The live job page tells a quiet job from a dead page (2026-11-06, 0.65.0)
- [x] M14.5 A job's page says how it went and goes back to the queue when it ends (2026-11-06, 0.66.0)

## M16: Smaller ideas from real use
- [x] M16.1 `mulebox warm`: prepare a project's caches and images ahead of a job (2026-11-06, 0.64.1)
- [~] M16.2 Disk warning on a machine, with a confirmed cleanup. Built 2026-11-06 (0.64.1): the worker reports
      its fullest disk (schema 10), and under 10 GB `doctor` and every command from a project warn and
      name `mulebox project clean`, which lists first and removes with `--yes`. Seen reported by the real
      worker; the warning itself only in tests, as filling a real disk is not a drill. Open: a machine
      really low on disk.
- [x] M16.3 Deploy when idle: an upgrade waits until no job is running (2026-11-06, 0.64.1)
- [-] M16.4 Reuse a passed result: moved to M18.3, the user wants it now (dropped)
- [x] M16.5 An upgrade as an entry in the waiting list (2026-11-10, 0.89.0)
- [ ] M16.6 A restart that waits for running jobs (the user's ask, 2026-12-07, waiting by hand
      for a job before restarting the coordinator): `mulebox service restart --when-idle`, like
      `setup --when-idle` (M16.3, M16.5): an entry in the waiting list and a notice on the
      dashboard ("restart waiting for 1 job"), new jobs held, the restart once the running ones
      end, then the queue goes on. The docs say what a plain restart does to a running job.
      Done when: on the real node, a restart asked with a job running waits for it, shows on
      the dashboard and in `mulebox queue`, and the queued job then runs.

## M17: Easy for anyone
Decided by the user on 2026-11-06, after M18: heavy work leaves the laptop, and anyone can set
mulebox up easily. Today that takes a clone, a venv, ssh config, a hand-edited node.toml and
toolchains installed by hand. Done for all of it when: M6.2, a stranger, passes.
- [~] M17.1 `mulebox init` writes `.mulebox.yml` from a project's files, checked by the real config
      reader. Built 2026-11-06 (0.55.0): on copies of the manifests of 24 real repositories it
      wrote 18, also for parts in `api/` and `web/`; the 6 it refused have nothing it can run on
      Linux. Run 2026-11-06 (0.61.1): what it wrote for a small npm and a small Python project
      passed as real jobs on a real machine, with no edits. Open: a real project of a stranger's,
      which M6.2 covers.
      Fixed 2026-11-07 (0.72.0), from issue #1 of a Laravel project in Docker: init takes CI's compose
      files and Node version, and runs Composer and the tests in the service built from that folder;
      on that project's own files it wrote what its agent had written by hand.
- [x] M17.2 `mulebox setup <host>`: one command installs a node (2026-11-06, 0.62.1)
- [x] M17.3 A job's pinned node and pnpm install themselves on the machine the first time (2026-11-06, 0.61.0)
- [~] M17.4 The client installs in one line, with no clone: from PyPI, `uv tool install mulebox`
      (uv brings its own Python) or `pipx install mulebox`, the user's choice on 2026-11-11. The
      binaries of 2026-11-06 (0.62.0) were dropped in 1.1.0: macOS kills an unsigned binary a browser
      downloaded, there is no Apple Developer ID, and mulebox is a Python project. Built 2026-11-11
      (1.1.0): the release workflow publishes to PyPI by trusted publishing; a wheel built the same
      way held the dashboard, passed `twine check` and ran under `uv tool install` with uv's own
      Python. Released 2026-11-11: 1.1.1, the first on PyPI, published by the workflow; from PyPI,
      `uv tool install` and pipx each installed it in empty folders on the Mac, and `mulebox setup`
      from the uv copy upgraded the real build machine. Done when: a project's job runs from a
      PyPI install on a clean laptop (M6.2's stranger covers it).
- [x] M17.5 Clean-machine run: a fresh Linux machine and a fresh project, docs only, all failures fixed (2026-11-06, 0.62.1)

## M19: Agent trials
From `docs/agent-trial.md` on real projects, 2026-11-06. First trial: all steps ran and the agent would
use mulebox, adding about 15 s to a 3 min 14 s gate. The second project stopped at its first gate, on M19.13; its rerun on 0.66.3 passed all but a
browser download blocked for the machine's network location.
- [x] M19.1 The failure summary keeps every failed part of a gate (2026-11-06, 0.66.1)
- [x] M19.13 A container's own user can read what a project mounts (2026-11-06, 0.66.3)
- [x] M19.14 `check` does not give back a failure from an older mulebox (2026-11-07, 0.67.1)
- [~] M19.2 `mulebox init` in a git worktree names the project after the repository. Built (0.66.5), with a
      real git worktree in a test. Open: an agent using it.
- [x] M19.3 A repeat answered from an earlier result does not print "submitted" and a dashboard link (2026-11-07, 0.66.8)
- [x] M19.4 `doctor` does not say a machine offers a toolchain it has yet to install (2026-11-07, 0.66.8)
- [x] M19.5 Installing a pinned toolchain retries a lost network, and its error says network, not "switch versions" (2026-11-07, 0.67.1)
- [x] M19.6 A run hurt by an outage kept out of `usual` (2026-11-07, 0.67.1)
- [x] M19.7 A short way to run one test in a compose project, instead of `mulebox run --` and a long `docker compose exec` (2026-11-07, 0.66.10)
- [x] M19.8 `mulebox queue` says why a job waits, as `status` does (2026-11-07, 0.67.1)
- [x] M19.10 A rerun of the second agent trial (2026-11-07)
- [x] M19.11 No alarming `pull access denied` for an image the job then builds itself (2026-11-07, 0.67.1)
- [x] M19.12 `mulebox feedback draft` keeps a whole title (a cut one was seen again) (2026-11-07, 0.66.8)
- [x] M19.9 Collapse `Downloading ...: x MB/y MB` in the log (2026-11-07, 0.67.1)

## M23: Safer and fairer jobs
Decided by the user on 2026-11-12, to start after M21 and M22 (macOS nodes, Apple builds). Ideas taken
from other self-hosted runner tools and made to serve agent jobs first, not only CI. Ranked by benefit
to the core; 1, 2 and 5 first. Each needs a design note in design.md before it is built.
- [x] M23.1 Isolation per project (2026-11-14, 1.20.0)
- [x] M23.2 Job sizes (`cores`, `memory`) in place of fixed slots (2026-11-25, 1.38.1)
- [x] M23.3 Order rules beside moving by hand (2026-11-14, 1.17.22)
- [x] M23.4 Node priority levels (preferred, normal, fallback) (2026-11-13, 1.17.18)
- [x] M23.5 A failing node rests, and checks its own health (2026-11-25, 1.42.1)
- [x] M23.6 Fresh CI runners: a one-job isolated runner per run, with a fork guard (2026-11-12, 1.13.8)
- [x] M23.7 Upgrades on trial: a service that stops within a minute of an upgrade gets the earlier version back by itself (2026-11-26, 1.49.1)
- [x] M23.8 Usage against size (2026-11-25, 1.38.2)
- [x] M23.9 Config reload: an edited `node.toml` applies to the next job with no service restart (2026-11-13, 1.16.3)
- [x] M23.10 Reserve a slot for yourself (`mulebox hold`) (2026-11-26, 1.50.2)
- [x] M23.11 CI package caches without the slow download (2026-11-25, 1.40.0)
- [ ] M23.12 Sudden power loss (the user's ask, 2026-11-16: power cuts at the node's place are
      common). Every drill so far rebooted cleanly, so the worker could report its job as it stopped;
      a cut gives it no such chance. What a node must do when the power comes back by itself (the
      BIOS's "restore on AC power loss"): services up unattended, the job that was running
      `interrupted` (exit 75, not replayed) and its waiting dev machine told so, the queue and the
      store intact (SQLite after a cut mid-write), half-made job and branch folders, simulators,
      containers, networks and runner reservations found and removed, queued jobs run. Done when:
      the user cuts the node's power with a job running, one queued and a CI run holding a slot,
      and after the power returns all of the above holds with nothing left behind.
      Built 2026-11-26 (1.47.0), with tests (design.md, Sudden power loss): the store with
      `synchronous = FULL`; the worker tells a power cut from a kill by the boot it last ran in and
      forgets remembered setups after one; a branch folder git cannot use is made again; files
      written in place sync their folder; an upgrade builds a venv of its own and swaps it in with one
      rename (the user's choice), keeping the one before. Open: the user's power cut on the node.

## M27: Remote access through a relay (the user's ask, 2026-12-06)
Using mulebox away from home, through a relay on a VPS the owner has. Decided by the user after two
reviews by Sol and Fable: SSH stays on the LAN and is never carried through the relay, as that would
put a shell on the home machine, and so the home network, on the internet. Remote access speaks
mulebox's own messages, end to end between the dev machine and the coordinator, so the relay (and
a CDN in front of it) only moves bytes it can neither read nor forge. Security first, speed second;
effort is no reason to leave anything out. Settings below are defaults the owner can change.
Done when, for all of it: from a network away from home, on the real node through a real relay,
`check`, `--detach` and `wait`, `logs`, `cancel` and `fetch` work; the relay sees only ciphertext; a
revoked device is cut off mid-stream; the relay switched off answers 404; and an agent uses it all
from the skill alone.
- [x] M27.1 Design note: design.md, Remote access through a relay (2026-12-06, 1.60.5)
- [~] M27.2 Hardening that comes first, LAN included: caps on unpacked upload size, file count and
      manifest size (no decompression bomb in the delta or manifest); identity taken from the
      authenticated key, never from a message's body (today a worker names itself in `claim`); a
      default-deny list of messages per role; a worker downloads only the snapshot of a job it
      claimed. Counting uploads, queued jobs and watch streams per caller moved to M27.6: on the
      LAN there is one caller, the owner, with a shell; only a device can be counted.
      Built 2026-12-06 (1.61.0), with tests on the real coordinator code: common/unpack_limits.py
      (8 GiB, 500,000 entries, a 64 MiB list) in the manifest, the delta rebuild and every
      extraction; coordinator/principal.py, checked before any handler; worker key lines name
      their worker (`ssh-gate --worker <name>`), and the coordinator's service names old lines at
      its start. Done when: on the real node with a second worker, its jobs run as before after
      the upgrade, its key line got its name, and a request from it speaking for the other node or
      downloading a job it does not hold is refused.
      Run 2026-12-06 (1.61.0) on the real node, deployed with its trial passed and a first job
      passing: a worker key line written the old way got `--worker drill-a` when the coordinator's
      service restarted; through that key a queue read was answered, while a claim speaking for
      drill-b, a heartbeat and a download of a job the node itself ran, a client request and a shell
      were each refused with `worker.key_refused` and nothing written. The keys were taken off
      (authorized_keys back to its checksum) and no drill worker reached the store. Open: a real
      second worker running jobs on 1.61.0 (the node has none now; the next Mac node run covers it).
- [x] M27.3 Inner TLS 1.3 with mutual certificates (2026-12-06, 1.63.1)
- [x] M27.4 Pairing on the LAN only, with 2FA by an authenticator app (2026-12-06, 1.68.1)
- [~] M27.5 The relay: `mulebox relay serve` on the VPS, its own system user, listening on
      localhost behind the VPS's web server. It stores admission tokens and live connections only,
      admits one coordinator per home, limits connections, bytes and handshakes per token, and logs
      no payload. `mulebox relay install` writes its service and web server block: a subdomain of its
      own, 404 for everything but a valid connection (also while the relay is stopped, where the
      web server would answer 502). Off by default.
      Built 2026-12-06 (1.69.0), with tests: crates/mulebox-relay (protocol `mulebox-relay-1`,
      rendezvous and splice, the inner mulebox-tls handshake end to end through it in its tests,
      revocation mid-stream), and mulebox/relay/ for nginx or Caddy, behind Cloudflare or not, or
      under sslip.io: `plan` (read-only, every change with its files), `install` (exactly the plan,
      idempotent, all put back on a failed step), `check` (from outside and on the VPS),
      `uninstall`, `on`, `off`, `home`, `cloudflare-ips`; docs/relay.md, for an agent to follow.
      Both sites seen in real nginx 1.28 and Caddy 2 in containers: 404 for every path, for the
      relay stopped and for its own 404, its 429 passed, the upgrade passed, a body over 1 KB
      refused. Done when: on the owner's VPS, behind Cloudflare, `plan` then `install` pass, a second
      install changes nothing, `mulebox relay check m.example.com --vps <vps>` passes with the relay
      on, the relay off answers 404, and `uninstall` leaves the web server's other sites as they
      were.
      Run 2026-12-06 (1.69.1) on the owner's VPS (nginx with one site, behind Cloudflare, its
      origin certificate already covering the name): `plan` then `install` passed, the owner's site
      answering as before and every address of the name 404 with the relay off; `relay check` from
      the dev machine passed every check with the relay on, a request through the public name
      reaching the relay with the client's address. Found there and fixed 1.69.1: `plan` stopped on
      a private key only root reads. Open: a second install as root changing nothing, and
      `uninstall` (on a throwaway name, not the owner's relay).
- [ ] M27.13 The relay as a Docker image (the user's ask, 2026-12-06): a small image of the relay
      published with each release (GitHub's container registry, signed and with build provenance
      like the binaries), and `mulebox relay install --docker` running it in place of the system
      user and service: no shell in the image, a read-only root, its own user, no capabilities,
      bound to the loopback, its state in one volume. The web server's block stays as today, as
      the relay still sits behind nginx or Caddy. Plan, check and uninstall the same. Done when: on
      a real VPS, install with `--docker`, the check passes, and uninstall leaves no container,
      image, volume or file of it.
- [x] M27.6 The coordinator's gateway (2026-12-07, 1.71.2)
- [~] M27.7 The client's route: SSH on the LAN when the node answers there, else the relay. A small
      background process holds the session so a warm command costs one round trip. Two
      connections, control and bulk, so a cancel or heartbeat never waits behind an upload;
      transfers in 4 MB chunks that resume after a drop, 256 KB frames, compression before
      encryption; heartbeats every 20 s.
      Part 1 built 2026-12-07 (1.72.0): the route (client/route.py, common/relay_call.py), every
      job command through `mulebox-link call` when the node does not answer at home, with tests
      and the real client through the real link, relay, gateway and coordinator end to end. The
      held session built 2026-12-07 (1.73.0): `mulebox-link hold`, started by `call`, end to end
      with a revoke through it. Two connections are met by it, as each call has a session of its
      own; heartbeats every 20 s. Snapshots that resume after a drop built 2026-12-07 (1.75.0).
      Deltas and downloads that resume built 2026-12-07 (1.77.0), end to end through the real
      link, relay, gateway and node; compression of frames decided against (design.md,
      Compression: what is large is gzip already, and compressing inside TLS leaks). Run
      2026-12-07 (1.77.1) from a phone's hotspot through the real relay and gateway: `check` (a
      delta of 79.6 KB, the relay adding about 8 s), `--detach`, `logs`, `wait`, `cancel` and
      `fetch` worked; a fetch cut on purpose resumed and its file matched the node's sha256.
      Found there: the suite run on the node cut the remote entry (fixed 1.77.2); a long
      download over the hotspot lost its session each minute, the gateway taking a busy session
      for a silent one, a link ended by a signal not counted as a drop, a killed fetch's folder
      left behind, and `fetch` from away now limited to the device that sent the job (the
      user's choice, after Sol's review), all fixed 1.77.4. Open: a long fetch over a slow link
      seen keeping its session; reading beside writing in the session loops, so liveness is
      only what the other side sends (Sol: a write taken is the buffers' word, not the
      peer's; today a relay that drains could keep a session past its device for as long as
      the request's output lasts, nothing more).
- [~] M27.8 Remote jobs always run isolated in a container, whatever `.mulebox.yml` says, with no
      access to the home network.
      Built 2026-12-08 (1.78.0), with tests: a device's jobs get the needs `isolated` and
      `walled` (coordinator/away_jobs.py); a walled job's network is `--internal`, its one way
      out mulebox's egress proxy (worker/walled.py, egress_proxy.py), public IPv4 only; Apple
      and compose jobs from away refused at submit. Seen on the node's real Docker with the
      worker's own script: PyPI and git over HTTPS out, router and node refused, no direct route.
      Open: a job sent through the relay seen walled on the deployed node, with M27.9's check
      (one code for both, the user's choice 2026-12-08). Compose jobs from away, staged (the
      user's choice 2026-12-08, after Sol's and Fable's reviews; design.md, Remote jobs): 1. an
      isolated compose job reads nothing of the node outside it (done 1.78.1); 2. walled service
      networks (internal, no node address, the proxy for services, `NO_PROXY` with every service
      name, registry hosts checked as public before a pull) and a per-project permission "compose
      from away", off by default, confirmed once with a 2FA code, removed with none; projects
      without `build:` then run from away; 3. a walled BuildKit builder (rootless, on the job's
      internal network, its only way out the proxy), then `build:` projects too. Done when, for
      compose: a Laravel-style project (its own Dockerfile with apt and composer, a database)
      passes from away, and from a service the router and the node are refused.
- [~] M27.9 Away mode: off by default. `mulebox away on --for 12h` (at most 7 days) switches two
      locks together: the relay on the VPS (over SSH to the VPS) and the coordinator's gateway; both
      end by themselves. From outside, only if the owner allowed it, and then with a 2FA code.
      Agents may do whatever lowers exposure alone (away off, relay off, revoke a device, end
      sessions, every status as `--json`); whatever raises it they ask the user for
      (`mulebox away ask`, like `mulebox storage ask`), confirmed by a code or on the dashboard
      at home, and recorded in the settings history. Error codes with fixes, the contract and the
      skill. No password and no command to remember for the relay (the user's ask, 2026-12-07,
      after the first run from away needed `sudo "$(command -v mulebox)" relay on|off` typed by
      hand on the VPS): `mulebox relay install` writes a sudo rule on the VPS for the owner's
      user, for exactly `mulebox relay on`, `relay off` and `relay status` (no other argument),
      checked with `visudo -c` and removed by uninstall, so `mulebox away on|off` runs them over
      SSH with `sudo -n`. The relay on alone opens nothing (the gateway's away mode, with its
      code, is the lock), and off only lowers exposure. Done when: from the dev machine at home,
      `mulebox away on --for 1h` with one code makes a device reach the node through the relay,
      `mulebox away off` closes both, and no password was typed.
      Built 2026-12-08 (1.79.0), with tests: `mulebox away on|off|status` (client/away.py), the
      gateway's lock first with the code, then the relay with its end time
      (`mulebox-relay ... until`, which stops it by itself); the sudo rule names programs root
      owns (`systemctl start|stop`, the relay's `until`), not `mulebox relay on`, which lives in
      the owner's home (design.md, Away mode). Each switch in the settings history. Left for
      M27.10, with the dashboard: `mulebox away ask` confirmed there, and turning on from outside
      (today a code at home is the one way; an agent asks its user for it). Open: the done-when
      on the real node and VPS, with M27.8's check of a walled job through the relay.
- [ ] M27.10 A Remote access page on the dashboard: devices with revoke, trust lengths, away mode
      and its limits, whether it may be turned on from outside, limits per device, the audit log
      and the settings history. Mockups to pick from first.
- [ ] M27.11 The owner's own nodes elsewhere as workers through the relay: each with its own
      certificate, bound to the jobs it claimed, a list of projects it may run, and no `[job_env]`
      secrets unless allowed.
- [x] M27.12 A key of mulebox's own on the dev machine (2026-12-06, 1.65.0)
- [ ] M27.14 Projects from away, picked by the owner (the user's decisions, 2026-12-07; design.md,
      Decided, 3). At pairing, or later with its own command, mulebox lists the node's projects
      (newest first, with when each last ran and from where) and the owner ticks the ones this
      device may use from away: a checklist at a terminal, or the agent proposes a list with
      `--json` and the owner confirms; one 2FA code confirms the whole list. A project not on it,
      such as one started on vacation, is added from away with one code (the agent asks the user
      for it once, `remote.code_needed`); once on the list it never asks again. Removing a
      project needs no code. Done when: on the real node a device paired with two picked projects
      runs one of them through the relay with no code, a third project is refused until one code
      adds it, and its next job asks none.
- [ ] M27.15 Setup an agent can drive (the user's ask, 2026-12-07): `mulebox remote setup` does
      every step that needs no root itself and writes the rest into one script for the owner, run
      with one `sudo` line, where the owner types the relay's home token once; the agent never
      sees a password or the token. It asks whether a relay is already set up and, if so, only
      its domain (such as `m.example.com`), else points to `mulebox relay plan`. Every step says
      what it found and what is left, with `--json`, error codes and fixes, so an agent runs it
      to the end. Done when: from a node with mulebox and no gateway, an agent following the
      skill gets remote access working with the owner running one sudo line and giving one code.
- [ ] M27.16 README and docs for remote access (the user's ask, 2026-12-07): the README's features,
      commands and screenshots brought up to date, with how to set up a relay and pair a dev
      machine in a few steps; docs/relay.md and install.md read end to end as one path. After
      M27.7, so it shows the commands as used.
- [x] M27.17 The gateway upgrades with no password (2026-12-07, 1.76.2)
- [ ] M27.18 Signing a release downloads almost nothing (the user's ask, 2026-12-07, after
      signing 1.76.0 took most of an hour on a network slow to GitHub's files): binaries.yml also
      attests each plain binary and publishes its SHA-256; tools/sign_release.py fetches only the
      attestation bundles by digest (`gh attestation verify --bundle`), pinned as today, and signs
      the manifest from those digests, never downloading a binary. Done when: a release is
      signed with under 1 MB downloaded, and a digest with no attestation of this workflow, tag
      and commit is refused.
- [ ] M27.19 `relay install` on an installed relay says what fits (found 2026-12-07, upgrading
      the owner's relay from 1.69.1 to 1.77.5): its last lines still say "next: `mulebox relay
      home add <home>` gives your coordinator's token", which on a relay with a home would make a
      new token and cut the coordinator off. With homes already there it names them and says the
      relay kept them; with none, as today. relay.md gains a short "Upgrading the relay" (the
      install's options are in /etc/mulebox-relay/installed.json, the certificate under
      /etc/mulebox-relay/tls/, read by root). Done when: a second install on a relay with a home
      says nothing of `home add`, and relay.md's upgrade steps are the ones used.
Left out: hole punching (it opens a way into the home network and fails on filtered networks),
the dashboard served from the VPS (a hacked VPS could serve its own page), other people's
workers. A phone app later needs its code from somewhere other than the relay.

## M28: mulebox in Rust, piece by piece, to 2.0 (the user's decision, 2026-12-06)
Rust from the relay and gateway (M27) on, then the rest of mulebox moved over one part at a time,
slowly; 2.0.0 when no Python is left at running time, declared by the user. Why: memory-safe TLS
on what faces the internet, a CLI that starts in milliseconds (Python takes about 0.2 s a command,
measured 2026-12-06), less memory on nodes, one binary to install, more caught before it runs.
Every step ships on its own: old and new parts speak the same versioned messages
(common/protocol.py), and a part moves only once it gives the same output, `--json` and exit codes
as the one it replaces. AGENTS.md's rules (file size, one job per module, tests) hold for Rust too.
- [x] M28.1 Rust in the repository: workspace, CI on four machines, release builds (2026-12-06, 1.62.1)
- [~] M28.2 Installs with no Apple signing: Homebrew through a tap of mulebox's own, an APT
      repository signed with a key of its own (`.deb` by cargo-deb), PyPI wheels holding the binary
      (maturin, as uv and ruff ship), a shell installer; `mulebox setup` sends a node the binary for
      its system and chip. A binary installed by Homebrew, pip, cargo or curl carries no quarantine
      mark, so macOS runs it. The tap: `typerhack/homebrew-tap` (AGENTS.md rule 6), made by the
      user when this starts, its formula pushed by each release.
      No Homebrew tap before 2.0 (the user's decision, 2026-12-06).
      Built 2026-12-06 (1.68.0), the part remote access needs: on a tag, binaries.yml puts every
      binary and its SHA-256 file on the tag's GitHub release; `mulebox setup <node>` puts
      `mulebox-gateway` for the node's system and chip in its `~/.mulebox/bin/` and `mulebox-link`
      in the dev machine's, downloaded for the exact version over https and checked against its
      SHA-256 before use, built with cargo from a checkout with no release, else said as missing
      while setup goes on (design.md, Installing the Rust programs). A file Python writes carries
      no quarantine mark, so macOS runs it. With tests on a stand-in release, cargo and ssh.
      Done when: after the next release, `mulebox setup` from a released mulebox puts both
      programs in place on the real node and the dev machine, each printing that version, and
      the sudo step installs the gateway from `~/.mulebox/bin/`.
- [ ] M28.3 The client CLI, command by command, each checked against the Python one.
- [ ] M28.4 The coordinator.
- [ ] M28.5 The worker.
- [ ] M28.6 The dashboard's server (the React app stays).
- [ ] M28.7 2.0.0, when the user declares it.

## M29: The LAN on mulebox's own protocol (the user's decision, 2026-12-06)
After M27 works away from home, beside M28.4 (the Rust coordinator). Asked of Sol and Fable; all
three agreed: partly. Daily mulebox traffic on the LAN (dev machines and workers) moves from SSH
to the remote path's own protocol: TLS 1.3 straight over TCP (no WebSocket, which exists only to
pass web servers and CDNs), with the same certificates, `X25519MLKEM768`, messages, allow lists,
audit and revocation. The gain is narrower authority, not encryption: OpenSSH already negotiates
a post-quantum hybrid on the LAN. SSH stays for good for setup, install, upgrades, pairing, root
rotation, recovery and the owner's own use; at home it remains the root of trust.
- [ ] M29.1 Design note: a LAN listener on the gateway, bound to the LAN only, the certificate
      required before any message is read, under the gateway's user, apart from away mode; the
      LAN device role (M27.12); jobs of a restricted device isolated, with a stronger trust
      policy for Mac builds, which cannot be; never a silent fallback to SSH when a certificate
      is refused.
- [ ] M29.2 The listener and the client's route: opt-in first, then the default once proven.
- [ ] M29.3 Workers on certificates (with M27.11), their checks of principal.py kept.

## M30: A private network instead of a relay (open, the user's ask, 2026-12-06)
Not built. Tailscale, or Headscale run by the owner, as a second way to reach home from away:
the dev machine and the coordinator's node on one private WireGuard network, with mulebox's
gateway, certificates, 2FA and allow lists of M27 kept as they are (only the way the bytes travel
changes, so the gateway still checks every device). Gains: no VPS or domain, direct paths through
NAT where the network allows, no CDN in the path. Costs: an agent of the network on both machines,
a coordination server that knows the machines and their addresses (Tailscale's, or the owner's
own Headscale), a route into the home network that the relay never opens (so ACLs limited to the
gateway's port are a must), and a fallback through relays (DERP) the owner does not run.
- [ ] M30.1 Design note: the gateway listening on the private network's address only, ACLs to
      its port, the same messages and audit; when to pick it over the relay.

## Parking lot
- Remote access: M27. Waking a node after a power cut or a shutdown: "restore on AC power loss"
  in its BIOS first; then an ESP32 with a W5500 Ethernet module on a short cable straight to the
  node's wired port (Wake-on-LAN; Wi-Fi cards rarely wake), on Wi-Fi to the VPS, pinging the node
  through the cable to tell whether it is on; a PC817 on the power-button pins if a frozen node must
  be restarted. The power loss itself: M23.12.
- From similar tools (2026-11-12), weighed and left for later:
  - Signed results (macserve): a signed record of commit, files, toolchain, exit code and test counts.
    Little use on a LAN; again only if M24.6 makes results count outside it.
  - Fixed recipes for Apple jobs (macserve): mulebox writes the `xcodebuild` line from fields in the
    project file, so a Mac job runs no shell from the repository. M23.1 isolates untrusted code better.
  - Rules per machine on what it may run (remote-dev), such as build and test only, or some projects
    only. When someone with mixed machines asks.
  - Files a job changed, back as a checked patch (gatehaul `gen`). Formatters and generators belong on
    the dev machine; the one case is Playwright screenshot updates, which must be made on Linux to
    match CI. When a project hits it.
  - Dropped: a Claude Code Stop hook that holds a turn until a pass; mulebox serves every agent, and a
    hook is the user's own to write (the user's call).
- Dashboard facts the mockup shows that no API gives yet: job folders of other machines and log line
  times (M14.10, 2026-11-10). Memory used by jobs, swap and Docker's disk use came in 0.103.0, a CI
  step's length and result in 0.102.0, both seen on the deployed dashboard in Edge on 2026-11-11.
- Overhead (M2.3): back to 0.60% of a core and 46 MB over 60 s with the page open (2026-11-11, 0.103.1),
  from about 2% and 72 MB, after the queue's finished jobs got an index (0.101.2).
- `mulebox init` on a laptop with no node, for a project that names no Node version anywhere, writes a file with no node pinned; on a machine with none
  of its own the job ends with `npm: command not found`. Found 2026-11-06.
- Resumable browser downloads: Playwright restarts from zero. Would need a mirror of its own
  (`PLAYWRIGHT_DOWNLOAD_HOST`); worth it only if a first download keeps failing after M13.12.
- Project registry, if real adoption finds something that belongs neither in `.mulebox.yml`
  nor in the job history (reasoning: docs/design.md, Projects)
- MCP wrapper over the client commands
- Windows workers (macOS: M21)
