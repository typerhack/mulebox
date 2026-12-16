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
- [x] M6.7 Problems and their fixes, for agents first (2026-12-09, 1.88.0)
- [x] M6.8 A release page a person can read (2026-12-09, 1.87.1)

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

- [x] M14.19 A fresh start each day (2026-12-13, 1.119.4)

- [x] M14.20 Pauses say who and why (2026-12-06, 1.65.1)

- [x] M14.21 Progress a job can show (2026-12-08, 1.83.1)

- [x] M14.22 Progress for CI runs (2026-12-08, 1.82.2)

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
- [x] M16.6 A restart that waits for running jobs (2026-12-09, 1.85.1)
- [x] M16.7 Jobs find every tool the owner has (2026-12-09, 1.88.1)
- [x] M16.8 More managed toolchains: Go, Python with uv, bun (2026-12-09, 1.91.1)
- [~] M16.9 One boost per node among running jobs (the user's decisions, 2026-12-09). Today any
      number of running jobs on a node can be boosted (coordinator/job_control.py), but boosted jobs
      on one node share it equally, so two boosts are none. Decided: on a node, only one running job
      is boosted; boosting another running job there takes the boost over, the first going back to
      normal, and the answer (CLI, dashboard, `--json`) says which job lost it. Waiting jobs stay as
      they are: any number may be boosted, each going first, and they run one by one (a node running
      a boosted job takes no new one, so a boosted waiting job never starts beside another boosted
      job). GitHub runs follow the same rule. Done when: on the real node, with two jobs running,
      boosting one then the other leaves only the second boosted, in `mulebox queue` and on the
      dashboard in Edge, and a run's runner the same.
      Built 2026-12-10, with tests: coordinator/job_control.py takes the boost from the other
      running jobs on the node (`boost_taken_from` in the reply), the CLI says so and the job
      controls take `--json`, the dashboard's API and job page pass it on. Open: the done-when.
      Run 2026-12-12 (1.109.3) on the real node with two CPU-bound drill jobs on two branches:
      the first boosted rose from 3.6 to 4.8 cores; boosting the second answered that the first
      was "back to normal", `mulebox queue` showed only the second boosted, the dashboard marked
      only its card, and the shares followed. Open: a GitHub run, which only the owner may boost
      (an agent's key is refused, `job.not_yours`, as M16.13 decided). Seen 2026-12-12 (1.109.5):
      the owner boosted a waiting clinic CI run, and mulebox's own boosted CI run started 3 s
      after it, two boosts running on the node: a GitHub run's grant never asked whether a
      boosted job ran there. Fixed 1.109.8. Open: a running GitHub run boosted by the owner while
      another job runs.
- [x] M16.10 A runner's workspace given back after every run (2026-12-12, 1.109.3)
- [x] M16.16 How many boosts run at once, the owner's to set (2026-12-13, 1.122.2)
- [x] M16.11 Order modes for the line (2026-12-12, 1.109.8)
- [~] M16.12 A GitHub run's clock starts when there is room (Sol's idea, the user's yes,
      2026-12-10): GitHub's `timeout-minutes` counts from when a runner accepts the job, so the
      wait in mulebox's line counts against it (M16.10's cancelled run waited 21 of its 30
      minutes). The node's runner takes a job from GitHub only once the line can start it, so the
      wait is GitHub's queue, which does not count. Needs a design note first (fresh one-job
      runners of M23.6, the reservation hook, several runners, what GitHub shows while it waits,
      GitHub's own limit on a queued job). Done when: on the real node, with the line full, a
      CI run of a 30-minute limit waits longer than that and then runs to the end.
      Design note 2026-12-10 (design.md, A run's clock starts when there is room): one-job
      runners made only with room, a standby while a slot is free (deleted from GitHub before
      the slot goes to anything else) and a waiting row per queued GitHub job, read by polling.
      Open: the owner's answers (host runners as one-job runners, the poll), the trials the note
      lists, then the build.
      Decided 2026-12-10 (the user, after Fable's and Sol's opinions on repositories the owner is
      not admin of, such as a client's): first the workflow side, for every repository: while a
      run waits its status says GitHub's clock is running; `init` and `doctor` flag a job on the
      node's runner with a tight job-level `timeout-minutes`; the skill has the project's agent
      propose step-level limits (a step's timer starts when it runs) and never change the
      workflow unasked; a troubleshooting entry. Then a trial on the node, with a throwaway
      repository, of Fable's no-admin way (the registered runner started with `--once` only when
      the line has room; deprecated by GitHub, a runner offline 14 days is removed): that a job
      offered to a busy or just stopped runner goes back to GitHub's queue quickly, and that a
      short connection resets the 14 days. The design note's one-job runners and standby only
      for repositories the owner is admin of, later and opt-in. Poll every 10 s.
      The workflow side built 2026-12-10, with tests (design.md, First, the workflow side): the
      hook's line in the run's log and `github:` in `status` and `queue` (`github_clock`, the
      run's own limit when the hook can read it from an earlier checkout), `doctor` and `init`
      warnings, the skill, a troubleshooting entry. Open: seen on the real node with a run
      waiting behind a full line; then the `--once` trial.
      Seen 2026-12-12 (1.109.3) on the real node: a drill run waiting behind a full line said
      "github: GitHub's time limit counts this wait: timeout-minutes 2 for this job" in `queue`
      and `status`. Found there: the figure starts when the hook reserves, about 20 s after
      GitHub started the clock; and a run of timeout-minutes 2 that waited in the started hook
      was cancelled by GitHub only 7m 13s after it was sent.
      The `--once` trial run 2026-12-12 (1.109.11 to 1.109.13) on the real node with the drill
      repository's registered runner, its service stopped: a run sent with no runner up waited `queued` in
      GitHub's own queue (12 minutes once); `run.sh --once` listened within 20 s, took the waiting
      job 14 s later, ran it through mulebox's hooks and exited 0, the service not restarting it.
      Stopped while listening (SIGTERM) it exited 143 and lost nothing; killed with -9 while
      listening, GitHub still showed it online for about a minute but never gave it the job sent
      then, marked it offline, and the job waited in its queue until the next `--once` took it.
      Not seen: GitHub's 14-day removal of an offline runner and whether a short connection
      resets it (GitHub's documentation says it does; 14 days is no drill). Open: the build.
      Build design 2026-12-15 (design.md, The `--once` build): a `--once` unit started only for a
      slot granted to a waiting row polled from GitHub's queue, Sol's review taken in. Open:
      Fable's opinion, the owner's answers, then the build in five steps.
      Build design 2026-12-15 (1.122.9; design.md, The `--once` build), with Sol's and Fable's
      reviews; decided by the owner the same day: opt-in per runner first, no standby, a 7-day
      keep-alive, the runner's version pinned with a tested ceiling. Changed the same day after Fable's and
      Astra's opinions on what GitHub supports: three runner modes, `jit` (admin repositories),
      `once` (opt-in, where the owner is only a developer), `listen` (today's, the default and
      fallback). Step 1 built 1.123.0 (the poll and waiting rows, watch only), seen 2026-12-15 on
      the node: with the drill runner in `once` and busy, a second run showed in `mulebox queue`
      under "Waiting in GitHub's queue" within 20 s and left when the runner took it. Step 2,
      `jit`, built 1.124.0 (Sol's review fixed 1.124.2), seen 2026-12-15 on the node: with the
      node held, a drill run of `timeout-minutes: 1` waited 2m 13s in GitHub's queue (created
      11:03:42, started 11:05:55), got a just-in-time runner 3 s after the hold ended, ran and
      passed; the runner (2.339.0, no self-update) ended, its folder and unit gone 90 s later.
      Step 3, `once`, built 1.125.0 (Sol's review 1.125.1, Astra's 1.125.2), not yet seen on
      the node (it lost power). Docs and the website 1.125.3: docs/github-runners.md, a guide page
      on the site, troubleshooting entries. The skill and contract 45, 1.125.4. Open: `once` on the
      node (after one full gate); the done-when (a 30-minute limit on the real node).
- [x] M16.15 A run cancelled on GitHub while it waits leaves the line (2026-12-12, 1.109.8)
- [~] M16.13 When a waiting job starts, and what would change it (the user's ask, 2026-12-10).
      Today a waiting job says its place, the jobs ahead and how long it usually runs
      (`estimate_s`), not when it will start. Every waiting job gets a start and an end estimate
      ("starts in about 18m, done in about 25m") in `status`, `queue`, `--json` and on the
      dashboard, from what is left of the running jobs and the usual times of those ahead, slot by
      slot, under the order mode of M16.11; a job ahead with no history said so, never guessed.
      With it the choices and what each would change: a boost ("starts in about 6m"), another node
      that offers what the job needs ("pc-2 is free now"), for a GitHub job GitHub's own runners;
      the skill has the agent give them to the user when the wait is long, never choose one
      itself. A GitHub run whose start plus usual length passes its time limit is said likely to be
      cancelled (with M16.10 and M16.12).
      Who may boost, decided by the user 2026-12-10 after Fable's and Sol's opinions: an agent
      asks the user first, naming the job and what the boost would change, and boosts (or moves
      first) only on the user's confirmation of that question (yes, agree, go ahead, or the
      like); silence, an earlier yes to something else or its own judgment is no confirmation.
      The skill says so. Two boosts in a row of one project's jobs go as asked; the third in a row needs
      the user's 2FA code (`--code`, one use, as M27.14; a project job that ran with no boost
      starts the count again), and its answer asks the agent to offer the user a higher level for
      the project instead (the Order rules' project levels, -3 to 3), which the user sets. An
      agent alone may cancel, pause and resume its own jobs and give up its own boost; another's
      job, GitHub runs included, is the user's. Whose a job is comes from the key that sent it,
      never from the message. The error code names what is needed (`boost.code_needed`).
      Who may boost built 2026-12-10, with tests (design.md, Who may boost): coordinator/
      steer_rules.py, job_marks.py (a job's sender and lift, no new schema version), the
      gateway's `confirm` request with its own count of wrong codes (code_check.py), `--code -`
      on `boost|first|up`, the order rules a change of which from a key needs the code (the
      user's decision), `job.not_yours`, `boost.code_needed`, `order.code_needed`, the skill
      (contract 38); Sol's three reviews fixed, a key's jobs stamped with its fingerprint. The
      dashboard stays the owner's and unguarded (the owner's decision), every steering kept with
      its origin (steer_log.py). Open: the start estimate (after M16.11), the done-when.
      The start estimate built 2026-12-12 (1.110.0), with tests (design.md, When a waiting job
      starts): coordinator/start_estimate.py plays the line forward slot by slot; `estimate` in
      `status`, `queue` and the queued event, said as `estimate:` and `faster:` lines; the skill
      (contract 39). Open: the dashboard (options to pick from first), the done-when.
      Mockups 2026-12-13 (1.117.2): design-system/m16/start-estimate.html, Fable's pick A (a
      "Starts in about" column).
      Seen 2026-12-12 (1.110.0) on the real node with 2 running and 5 waiting: the first two
      started 54 s and 62 s before their estimates; the next two 6 minutes early, as both jobs
      ahead were cancelled by their agent at 4 minutes of a usual 9. A fresh agent with the skill
      alone sent a job into that line, gave the user the start (not known, the job ahead named)
      and the boost with what it would change, and asked before boosting. It found the skill
      silent on an unknown start (fixed 1.110.1). Open: the dashboard.
      Picked 2026-12-15 (the user): A, Fable's (a "Starts in about" column). Built 2026-12-15
      (1.127.0), with tests: the estimate on the dashboard's rows as times, the column, the
      warning, the choices in the three dots and on the job's page; seen in Edge against the dev
      server's `starts` scene at 1432 and on a phone. Open: the done-when.
      Seen 2026-12-12: a waiting run's estimate said "starts now" while job sizes kept it out
      (a 5-core job left 3 cores, a default job needs a slot's share of 4): the estimate plays
      slots, not sizes. Fixed 1.112.1: sizes played (estimate_room.py).
      Done when: on the real node, with the line full, a waiting job's estimate is within a fair
      margin of when it really started, an agent following the skill offers the choices, and a
      boost asked by an agent needs what was decided.

## M17: Easy for anyone
Decided by the user on 2026-11-06, after M18: heavy work leaves the laptop, and anyone can set
mulebox up easily. Today that takes a clone, a venv, ssh config, a hand-edited node.toml and
toolchains installed by hand. Done for all of it when: M6.2, a stranger, passes.
- [ ] M16.14 A boost that seems to do nothing (the user, 2026-12-11). A GitHub run of
      clinic-manager-suite was boosted from the dashboard at 01:35 near its end, in its last step;
      its card showed 0.4 cores while a miu agent job beside it used 5.8. Both were running and
      the owner boosted to have the run finish sooner. Not known: whether that step asked little
      (the run's peak, 6.1 cores, was in an earlier step) or was starved; nothing kept tells them
      apart, so the drill below settles it. Found, to check: the
      runner's service is a user unit (user@1000.service, app-mulebox-runner.slice, CPUWeight 50
      as read after the run), while job and run containers sit in Docker's system.slice, and
      cgroup v2 weighs only siblings: a boost raised inside the user's slice may not reach past
      it, and an agent job's containers run at Docker's default shares beside its own unit's
      weight of 50. Fix: measure on the node whether a boosted run's host processes and
      containers win against another job's containers under load (a drill of two CPU-bound jobs,
      2 minutes); if not, put boosted work where weights compete (the runner's service and
      containers in one slice mulebox owns, or a job's containers in its unit's slice with
      `--cgroup-parent`); and the card says "boosted, using what it asks" when a boosted job is
      not short of CPU. Done when: on the real node, of two CPU-bound jobs the boosted one gets
      most of the cores, a GitHub run included, and the card says why a boosted job uses little.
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
- [x] M19.2 `mulebox init` in a git worktree names the project after the repository (2026-12-12, 1.109.13)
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
- [x] M23.13 A trial's rollback over a newer store (2026-12-12, 1.109.13)
- [ ] M23.14 A checkout that fetches only what changed (the owner, 2026-12-13). Every CI job on a
      node's runner starts empty, for safety, so `actions/checkout` downloads the repository again
      each time; on a slow line (26 KB/s through the node's VPN, seen 2026-12-13) a checkout took
      over 10 minutes and a test job reached its time limit before any test ran. The node keeps one
      copy of each repository in a folder of mulebox's own, kept up to date, and a new job starts
      from it (git's `--reference` or alternates, offered to checkout through the runner's hook or
      a cache it reads), fetching only what changed. Each run still gets its own clean workspace; a
      job never writes the shared copy, nor reads another repository's. To decide in the design: how
      checkout is pointed at the copy without editing the project's workflow, private repositories'
      credentials, the space it takes and when it is pruned. Done when: on the real node, with the
      line slowed, a CI run's checkout of a repository it has seen takes seconds and fetches only the
      new commits, and its tests run as before.
      Design note 2026-12-15 (design.md, A checkout that fetches only what changed): options and
      Sol's and Fable's opinions (Fable found mounting only the objects saves nothing).
      Decided 2026-12-15 (the owner): every recommendation of the note, B as Fable corrects it
      (the whole bare copy mounted read-only, the job's commit under a ref). Open: the trial on
      the drill repository's isolated runner, the build, the done-when.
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
      Seen 2026-12-13 (1.110.2 on the node) after a real power cut at about 05:35 UTC, the power
      back hours later: the services came up unattended; the two jobs running at the cut (a
      check and a CI run) ended `interrupted` and were not run again, and the next jobs ran; no
      job container was left. Found: an interrupted job's elapsed time counts the whole outage
      ("interrupted in 2h 02m" for a job that ran about 10 s); fixed 1.130.4, such a job ends
      when its worker was last heard. Not seen: a queued job and a
      waiting dev machine at the cut (none were), the store after a cut mid-write.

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
      a private key only root reads. Drilled 2026-12-09 (1.95.0) in a throwaway Ubuntu 24.04
      with systemd and nginx serving a site of its own: a second install as root changed no file;
      `uninstall` left every nginx file as it was and the other site answering. Found there and
      fixed 1.95.5: a second install with the plan's own `--expect` always refused. Open: the
      same on the owner's VPS.
- [~] M27.13 The relay as a Docker image (the user's ask, 2026-12-06): a small image of the relay
      published with each release (GitHub's container registry, signed and with build provenance
      like the binaries), and `mulebox relay install --docker` running it in place of the system
      user and service: no shell in the image, a read-only root, its own user, no capabilities,
      bound to the loopback, its state in one volume. The web server's block stays as today, as
      the relay still sits behind nginx or Caddy. Plan, check and uninstall the same. Done when: on
      a real VPS, install with `--docker`, the check passes, and uninstall leaves no container,
      image, volume or file of it.
      Built 2026-12-09 (1.96.0), with tests: binaries.yml's image job (from the attested musl
      binaries, attested in the registry, its digest in a file on the release), `relay plan|install
      --docker` (relay/docker.py, docker_plan.py) with a thin systemd service around `docker run
      --rm` on the VPS's network (the relay keeps to the loopback; no port published), homes and
      away mode's end through the image on the volume. Seen on a Mac's Docker with v1.95.0's
      released binary in the image and install's exact flags behind a throwaway nginx: the 404s,
      a home's real token answered 101, no shell, uid 65532, a read-only root, no capabilities,
      the homes kept across a new container, away mode's end stopping it with exit 0. Released
      in 1.96.2, its image public with the repository (pulled with no login, 2026-12-10). Open: the
      done-when on a real VPS (with `uninstall --purge`, as plain uninstall keeps the homes' volume).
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
      Seen 2026-12-08 (1.79.1) through the real relay on the deployed node, with M27.9's run: a
      job from away walled, the router and the node refused by the proxy and directly. Compose jobs from away, staged (the
      user's choice 2026-12-08, after Sol's and Fable's reviews; design.md, Remote jobs): 1. an
      isolated compose job reads nothing of the node outside it (done 1.78.1); 2. walled service
      networks (internal, no node address, the proxy for services, `NO_PROXY` with every service
      name, registry hosts checked as public before a pull) and a per-project permission "compose
      from away", off by default, confirmed once with a 2FA code, removed with none; projects
      without `build:` then run from away; 3. a walled BuildKit builder (rootless, on the job's
      internal network, its only way out the proxy), then `build:` projects too. Done when, for
      compose: a Laravel-style project (its own Dockerfile with apt and composer, a database)
      passes from away, and from a service the router and the node are refused.
      Stage 2 built 2026-12-09 (1.94.0), with tests: the permission per device and project in the
      gateway (`mulebox remote projects --compose-on`, one code; off with none), compose jobs
      from away then walled on workers offering `walled-compose` (compose_walled.py).
      Seen 2026-12-09 (1.95.0) on the real node with real Docker, the walls asked for from home
      (`needs: [isolated, walled, walled-compose]`): the job reached its service by name directly
      and PyPI through the proxy; the router and the node refused directly and by the proxy; the
      service itself could not reach the router; nothing left behind. Open: the same through the
      relay with the owner's permission, and stage 3.
- [x] M27.9 Away mode from the dev machine, both locks with one command (2026-12-08, 1.79.1)
- [ ] M27.10 A Remote access page on the dashboard: devices with revoke, trust lengths, away mode
      and its limits, whether it may be turned on from outside, limits per device, the audit log
      and the settings history. Mockups to pick from first.
      Connectivity in the same mockups (the user's ask, 2026-12-09, after reviews by Fable and
      Sol): a mark in the header on every page for the route (away mode on until when, relay
      connected, connecting, unreachable, or status unknown when stale; off shown as nothing or
      as "LAN only", both mocked), opening the page; on the page, "Active now", one row per
      transfer through the relay (device, uploading a snapshot, fetching files, following a log,
      bytes of the whole when known, "connected, idle"), and the relay's state kept apart from
      "VPS not checked"; job cards marked "Submitted via relay" with the device; strip lines
      for away on with the relay unreachable, a device's trust ending soon, away mode ending
      during a transfer. The node reports first what it lacks: transfers in progress with bytes,
      totals and their job, and a job's origin kept, not read from `walled`. Never on the
      sign-in page or `/healthz`: the relay's name, devices and away times tell a LAN attacker
      when the owner is out.
      Picked 2026-12-09 from design-system/remote-access-mockup.html: page B (the route drawn on
      top, Active now under it, then tabs for Devices, Settings, Audit log and Settings history)
      and header mark 1 (words in the bar: "Away until 21:30", "Relay unreachable"), both
      Fable's picks. Open: whether off shows as nothing or "LAN only", and the page's door when it
      shows as nothing (the three dots, or a link on Machines).
- [ ] M27.21 Transfer progress through the relay (the user's ask, 2026-12-09): a snapshot or delta
      sent to the node and files fetched back show their progress where the owner and the agent
      look: the CLI (bytes of the whole, speed, time left, a resumed chunk said so; `--json`
      progress events for agents), the job's card while it uploads ("sending 12 of 40 MB") and
      M27.10's Active now. Needs the gateway to report bytes per transfer (M27.10 lists it).
      Done when: from away, through the real relay, a large `check` and `fetch` each show their
      progress in the terminal and on the dashboard, and a drop mid-way shows the resume.
- [ ] M27.11 The owner's own nodes elsewhere as workers through the relay: each with its own
      certificate, bound to the jobs it claimed, a list of projects it may run, and no `[job_env]`
      secrets unless allowed.
- [x] M27.12 A key of mulebox's own on the dev machine (2026-12-06, 1.65.0)
- [~] M27.14 Projects from away, picked by the owner (the user's decisions, 2026-12-07; design.md,
      Decided, 3). At pairing, or later with its own command, mulebox lists the node's projects
      (newest first, with when each last ran and from where) and the owner ticks the ones this
      device may use from away: a checklist at a terminal, or the agent proposes a list with
      `--json` and the owner confirms; one 2FA code confirms the whole list. A project not on it,
      such as one started on vacation, is added from away with one code (the agent asks the user
      for it once, `remote.code_needed`); once on the list it never asks again. Removing a
      project needs no code. Done when: on the real node a device paired with two picked projects
      runs one of them through the relay with no code, a third project is refused until one code
      adds it, and its next job asks none.
      Built 2026-12-09 (1.92.0), with tests (Rust, the client and the real programs end to end):
      the gateway's `projects` request (adding asks the code, taking off none), `mulebox remote
      projects` with the node's projects newest first and a checklist at a terminal, and from
      away a submit off the list refused before any upload, or with `--code` the project added
      once, the code never reaching the node. Open: the done-when on the real node.
- [~] M27.15 Setup an agent can drive (the user's ask, 2026-12-07): `mulebox remote setup` does
      every step that needs no root itself and writes the rest into one script for the owner, run
      with one `sudo` line, where the owner types the relay's home token once; the agent never
      sees a password or the token. It asks whether a relay is already set up and, if so, only
      its domain (such as `m.example.com`), else points to `mulebox relay plan`. Every step says
      what it found and what is left, with `--json`, error codes and fixes, so an agent runs it
      to the end. Done when: from a node with mulebox and no gateway, an agent following the
      skill gets remote access working with the owner running one sudo line and giving one code.
      Built 2026-12-09 (1.93.0), with tests: `mulebox remote setup` (remote_setup*.py), every step
      with what it found and what is left (`--json`), the root steps as one checked script and
      one sudo line, then the entry and pairing with `--code`. Its line run in a throwaway Ubuntu
      container with systemd as a fresh node: every root step done, a second run changing
      nothing, a changed script or gateway refused. Found there and fixed: the relay's token
      prompt turned echo off after printing (a token typed at once was shown), and the service's
      state needs no D-Bus. Open: the done-when, on the real node with the owner.
- [~] M27.16 README and docs for remote access (the user's ask, 2026-12-07): the README's features,
      commands and screenshots brought up to date, with how to set up a relay and pair a dev
      machine in a few steps; docs/relay.md and install.md read end to end as one path. After
      M27.7, so it shows the commands as used.
      Written 2026-12-09 (1.91.3): the README's "Away from home", the toolchain lines, relay.md
      handing over to install.md's steps. The README's screenshots stay: remote access has no
      dashboard page yet (M27.10), and its pictures come with it. Open: a person or agent
      following the path from the README to a working relay (M27.15's run covers it).
- [x] M27.17 The gateway upgrades with no password (2026-12-07, 1.76.2)
- [x] M27.18 Signing a release downloads almost nothing (2026-12-09, 1.84.1)
- [x] M27.19 `relay install` on an installed relay says what fits (2026-12-08, 1.79.4)
- [ ] M27.20 Upgrading the node from away (the user's ask, 2026-12-09). Today a device from away
      may not upgrade a node (`upgrade` and setup are the owner's, over ssh at home). A paired device
      asks, with one 2FA code, for the node to upgrade to a version; the relay carries only that
      request and the answers, never a file. The node fetches the release itself (PyPI and the
      GitHub release), installs only one whose manifest the owner signed and never one older than
      it runs, upgrades when idle as `setup --when-idle` does (programs and the gateway included),
      keeps the 60 s trial that puts the version before back, and reports each step and the end
      through the tracked upgrade of M32, which the device follows (`mulebox remote upgrade
      <version> --code`, `--detach`). No ssh and no shell from away. Needs a design note first
      (who may ask, what the node may fetch from where, the upgrader's rights, a node that does
      not come back). Done when: from a network away from home, through the real relay, the node
      upgrades to a signed release, the device sees each step and "upgraded", a downgrade or an
      unsigned version is refused, and a trial that fails leaves the version before running.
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
- [x] M28.2 Installs with no Apple signing, the part remote access needs (2026-12-09, 1.91.2)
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

## M32: An upgrade you can watch (the user's ask, 2026-12-09; next)
Seen on the real dashboard during `setup pc --when-idle` to 1.95.0: the strip said every node was
stopped for an upgrade, but the queue showed no upgrade row (only `setup --queued` has ever made
one; `--when-idle` is a bare drain since 0.63.0), and while it installed the page showed nothing.
Asked of Fable and Sol; both agreed: every upgrade one tracked job, whichever way it was sent. The
strip keeps the effect and who and why; the row shows the progress; no sentence in both.
- [x] M32.1 Design note and mockups, the user's pick (2026-12-10, 1.96.10)
- [x] M32.2 One tracked upgrade for `--when-idle` and `--queued` (2026-12-10, 1.97.3)
- [x] M32.3 Steps reported as they happen (2026-12-10, 1.98.1)
- [x] M32.4 The usual time of an upgrade, per node (2026-12-10, 1.99.0)
- [x] M32.6 The gateway inside the row; a stopped waiter still reported (2026-12-10, 1.101.3)
- [x] M32.7 A stopped setup takes its first job back (2026-12-10, 1.99.4)
- [~] M32.5 The page across the restart: Done when: in Edge, a page left open through a real
      upgrade never shows an empty Jobs box and ends on "Upgraded to X", after the version and
      health are checked. Built 2026-12-10, with tests (design.md, An upgrade you can watch, The
      page across the restart): the last queue kept and carried across the reload, the card as
      last heard, "Upgraded to X" after the page's own check. Seen in Edge against the dev
      server's `upgrade` and `upgraded` scenes, and on the real node 2026-12-10 (1.106.0): a page
      left open ended on "Upgraded to 1.106.0" after its own check (not watched throughout), the server stopped and started on a new version.
      Sol's second review fixed 2026-12-10, with tests: late answers (a build check, `/healthz`,
      a stream snapshot older than HTTP's) never undo newer ones; the machine list read while
      checking, plain words after 3 minutes; the followed upgrade carried across the reload.
      Run 2026-12-12 (1.109.3): a page left open through the real upgrade to 1.109.3 held its
      rows in every sample, came back on 1.109.3 with the queue as last heard, and ended on
      "Upgraded to 1.109.3. Checked after the upgrade: daniel-ubuntu answers as 1.109.3 and is
      up." Open: about 25 s before the reload were not sampled (the probe's samples went with the
      page); next time the samples are kept in localStorage.
      Run 2026-12-12 (1.109.5), samples kept in localStorage every 300 ms: the Jobs box held its
      rows up to the server's stop, said "Not connected. Showing what the page last heard" while
      it was down, came back on 1.109.5 with the queue, and ended on "Upgraded to 1.109.5". The
      gap: the page's own reload took about 50 s (08:43:23 to 08:44:16), unsampled as the probe
      went with the old page; nothing empty was seen on either side.

## M34: One full gate per change set (the owner's decision, 2026-12-12; next)
Every change ran its full suite two or three times (the agent's checks, a pre-commit job, then CI
on the same node); CI was about half the node's running time. The owner's workflow: agents test
only what they changed while coding; ready branches go on a train with one full gate; GitHub CI
asks the node whether exactly those files passed and skips what that gate covers. Asked of Fable,
Astra and Sol. Design: design.md, One full gate per change set.
- [x] M34.1 A pass that can be trusted (2026-12-13, 1.112.0)
- [x] M34.2 Testing only what changed (2026-12-13, 1.119.3)
- [~] M34.3 Trains in the skill: building a train of two or three ready branches, one full gate on
      the code as it will land, finding the branch to fix (halving when unclear). Done when: an
      agent following the skill alone runs a train of two real branches to a pass.
      Written 2026-12-13 (1.114.2): the skill's "Several ready branches" and a contract rule
      (schema 42). Open: the agent trial with two real branches.
- [x] M34.4 CI asks the node (2026-12-16, 1.130.7)
- [x] M34.5 Skipping turned on (2026-12-16, 1.130.5)
- [x] M34.7 Smart or standard (2026-12-16, 1.130.8)
- [~] M34.6 Time saved in Statistics: CI runs not run at their usual length, related runs beside
      the full runs they replaced (an estimate). Done when: the deployed dashboard shows both for a
      week of real use.
      Mockups 2026-12-16 (1.130.9): design-system/m34/time-saved.html, options A to C, Fable's
      pick A (a band of its own under the job minutes, two tiles by project). Picked 2026-12-16
      (the user): A. Built 2026-12-16 (1.131.0), with tests: coordinator/time_saved.py, the band
      and `mulebox stats`; seen in Edge against the dev server at 1432 and 390, dark and light.
      Open: the done-when (a week of real use on the deployed dashboard).
- [ ] M34.8 Why a CI step was skipped (the owner, 2026-12-16): a GitHub run that skipped its tests
      because the node said they had already passed shows those steps on its page only as
      "Skipped", without why, so smart CI is invisible where it saves time. The run's page (and
      its card or row) says it: "Skipped: passed on the node in job X", with a link to that job,
      and a step skipped for another reason stays as today. Fable's opinion and mockups first.
      Done when: on the deployed dashboard in Edge, a real smart-CI run's skipped steps say they
      passed on the node and link to the job that passed.

## M33: A tidier dashboard (the user's asks, 2026-12-09)
From real use. Each UI task starts with Fable's opinion and mockups to pick from (CLAUDE.md, UI
work); M33.4 also asks Astra.
- [x] M33.1 Usual time on a waiting row (2026-12-12, 1.109.3)
- [x] M33.2 The Order window, redesigned, with the order choice (2026-12-12, 1.109.3)
- [x] M33.3 The Storage page in parts (2026-12-12, 1.109.3)
- [ ] M33.4 Retired projects: a project the owner no longer watches (examples, drills, finished
      work) keeps its record but leaves the everyday views: Usage, Storage's lists, Statistics,
      the Order window, the filters and pickers. Retired by the owner or an agent (`mulebox
      project retire`, from the dashboard), or by itself after a time without jobs the owner sets
      (such as 15 or 30 days; off by default); a new job brings it back by itself. A Retired page
      lists them, with when and why, and brings one back. Retiring frees its space (the user's
      decision, 2026-12-09): its branch folders, its own caches and images and its kept files go,
      the job history and logs stay; the Retired page says what was freed, and a project brought
      back starts cold. To decide in the design: what counts as its own (a cache shared with
      another project stays), what agents see.
      Fable's and Sol's opinions first.
      The owner on the mockups (2026-12-13, design-system/m33/retired.html): no view of its own
      for retired projects; not one option but a mix of them: a Retired tab on Storage, a Retire
      button in front of a project's rows on Usage (and wherever a project is listed, such as
      History), the confirmation and the automatic retiring as drawn. To build after M33.11, so
      its settings land there. Done when: on the deployed dashboard the example and drill
      projects are retired, gone from Usage, Storage and the Order window, their space freed and
      listed on the Retired page, and a job from one brings it back.
      Mockups 2026-12-13 (1.117.2): design-system/m33/retired.html, Fable's pick A (a part of
      Storage). Decided 2026-12-13 (the owner): agents may retire projects too (`mulebox
      project retire`). Picked 2026-12-15 (the user): A, Fable's design, and also a page of its own
      for retired projects, where the owner sees the history of the ones retired long ago and
      brings one back (the actions stay where A puts them too). Astra's opinion 2026-12-16 (in
      place of Sol, the owner's rule): retiring is a decision that can be undone, the cleanup
      of its own files is not; refused while a job of it runs, waits or is paused anywhere, or a
      hold or pin keeps it; cleanup tracked per node, an offline node's pending, and a project
      brought back is never touched by a late cleanup (a generation per retirement); automatic
      retiring last, from the last job on any node, with three days' warning. Decided the same
      day (the owner): images stay for now (mulebox cannot yet prove an image is one project's
      own); an agent retires alone when all that goes can be made again, and asks the owner
      first when kept files would go. Built 2026-12-16 (1.135.0), with tests (design.md, Retired
      projects): two reviews by Astra fixed; seen in Edge against the dev server's `retired`
      scene. Open: the done-when.
- [ ] M33.5 Drag to reorder the waiting list (the user's ask, 2026-12-09): a waiting row is dragged
      to its place in its machine's line, beside First, Up and Down in the three dots, with the
      usual times of M33.1 shown while it moves. Same rules as moving by hand (only waiting jobs
      move, a moved job is marked "moved by hand"); usable by keyboard too, and on a phone a
      handle in place of the whole row. Fable's opinion and mockups first. Done when: on the
      deployed dashboard in Edge a job dragged from fifth to first runs next, and `mulebox queue`
      shows the same order.
      Mockups 2026-12-13 (1.116.1): design-system/m33/drag-order.html, options A to C, Fable's
      pick A (a handle, a gap and start times while held). Picked 2026-12-15 (the user): A. Built
      2026-12-15 (1.128.0), with tests: the handle, the held row where it lands, the starts it
      would change (the node's own estimate, asked as the row moves), the boosted rows' limit,
      the keyboard, the arrows' moves on the drop; seen in Edge against the dev server's `starts`
      scene, by pointer and by keyboard. Open: the done-when.
- [~] M33.6 Notices in one place (the user's ask, 2026-12-09): today every warning and upgrade notice
      (out of step, pauses, storage asks, holds) is a strip under the header, stacking as they grow.
      In their place something like a notification center: a mark in the header with a count and
      the worst level, a panel listing each notice with its action, toasts for what just happened,
      and only what blocks work kept in sight; dismissed notices come back if they still hold.
      Fable's opinion and mockups first; the M27.10 header mark is designed with it. Done when:
      the user picked one, and on the deployed dashboard every notice of today's strip is in the
      new place with its action.
      A boost that moved (M16.9) said there too: today only the job page names the job that lost
      it, and a boost from the three dots shows nothing but the queue redrawn.
      Storage's questions too (the user's ask, 2026-12-10): today a number on the Storage tab
      (such as 1, an idle project with no job for 14 days, "Clean it?") leads to a page that
      never says what it counts; the question sits in the middle of the Projects list, said only
      as "1 suggestion" in small grey text. Seen as bad UI. Ask Fable whether these questions
      move into the notification center (with their action: clean it, keep it), stay on Storage
      in M33.3's overview, or both, and how the tab's number leads to them. Done when, also: on
      the deployed dashboard a person who sees the number reaches the question and answers it
      in one or two clicks, with no hunting.
      Picked 2026-12-11 from design-system/m33/notices.html, all Fable's picks: 1, a panel from a
      mark in the header, one line kept in sight for what stops work; 2, two marks in the header
      (notices, and remote access's route mark of M27.10); 3, Storage's questions both in the
      center under "To answer" and as the first block of Storage's Overview, one question that
      leaves both once answered in either.
      Built 2026-12-11, with tests (design-system.md, Notices in one place; web/src/features/notices/):
      the three strips are gone; the header has the notices mark (count, worst level, a quiet
      bell when nothing waits) and its panel with every notice and its action under Stops work,
      To answer, To know and Done lately; one line above the top row only for what stops work (a
      resting node, a node under its reserve, a whole-node stop, the last node paused, every node
      offline); toasts for an answer, a lifted pause and a boost that moved (`boost_taken_from`,
      from the three dots and the job page); a hidden notice back the next day or when it gets
      worse. Storage's questions are M33.3's `StorageQuestion`, from the same list, under To
      answer. The route mark of M27.10 is built and placed, absent until the node reports a
      route. Seen in Edge against the dev server's `notices` scene at 1432 wide and at 390.
      Sol's review fixed 2026-12-11, with tests: a confirmation never carried from one pause to
      the next, one answer per request however the panel is closed, a resting node not counted
      as able, an undone answer's toast gone, the badge counting requests, a new pause not
      hidden by an old one, tabs not overwriting each other's hidden notices, Escape from
      anywhere, no sideways scroll at 320.
      Seen 2026-12-12 (1.109.3) on the deployed dashboard in Edge: the out-of-step notice with
      "Copy the command"; a drill job's pause arriving live with who, why and since when, its
      Resume asking first (an agent paused it), then the toast "Resumed. The job starts when a
      slot is free." Found: the panel says "2 need you" over notices under "To know". Open: a
      Storage question, a hold and the line kept in sight, on the deployed dashboard. A hold seen
      2026-12-12 (1.109.5) under To know, with its reason, who (Claude Code, the session, the
      dev machine), since when and Release. Open: a Storage question and the line kept in sight.
      Changed 2026-12-13 (1.118.2, the owner: every notice moved the page down, even a pause):
      no line above the top row any more; what stops work is under Stops work in the panel and
      colours the mark. Open: the README's pictures of the old line, retaken after the deploy.
      Storage's questions stay in both places (the owner, 2026-12-13); the header's count now
      scrolls Storage to them (1.118.3). The Order window again (the owner, 2026-12-13: B is
      today's window in a modal, A more organized): Fable and Astra both say one window sorted
      into categories; design-system/m33/order-2.html. Picked 2026-12-13: D, Fable's (categories
      down the left: Order, Rules, Projects, Branches, GitHub runs; one search in the head).
      Built 2026-12-13 (1.119.0), with tests (design-system.md, Queue order), seen in the dev
      server at 1432 and on a phone, dark and light. Seen on the deployed dashboard (1.119.2) with
      the node's own rules. Its button moved to the Jobs box's tab row, one in place of one per
      line (the owner's ask, 2026-12-13; 1.119.3).
- [x] M33.7 A waterfall's time axis says each time once (2026-12-10, 1.98.3)
- [x] M33.8 Two layout bugs from the first look at 1.109.0 (2026-12-12, 1.109.6)
- [x] M33.11 One place for settings (2026-12-16, 1.133.1)
- [x] M33.12 Related or full, on the card (2026-12-16, 1.132.0)
- [ ] M33.14 What kind of run, in History and on the job page (the owner, 2026-12-16: "currently I
      cannot understand how it is going"). History gets a Kind column and filter: Full gate,
      Related, Ordinary, CI run (with smart CI what the node answered: skipped, passed on the node
      in job X, or ran in full), Upgrade; and a time filter (Today, Yesterday, Last 7 days, Last
      30 days, a custom range) with the count for the period. The job page's head names its kind
      the same way, with a link to the job a smart-CI run relied on (with M34.8). Fable's mockups
      first (design-system/m33/run-kinds.html). Done when: on the deployed dashboard in Edge the
      owner follows a day of smart CI from History alone.
      Picked 2026-12-16 (the owner): A, Fable's (a Kind column, a row of periods with the count,
      the kind in a line under the job page's title). The column heads must line up with the
      cells, as one grid (the mockup's did not). The owner the same day: the Jobs box's waiting
      list gets the Kind column too, in place of the inline mark. Built 2026-12-16 (1.137.0),
      with tests: the kind of every run, the smart answer on the row that asked (schema 48), the
      periods with their counts, the Kind columns in History and the waiting list on one grid,
      the job page's line, `mulebox history --kind --period`; Astra's review fixed; seen in Edge
      against the dev server's `kinds` scene. Open: the done-when.
- [ ] M33.15 A card shows how its job ended before it leaves (the owner, 2026-12-16): when a
      running job ends, the turning ring by its title becomes the passed or failed icon with a
      short reveal, and the card holds a moment, with its result and time, before it leaves the
      lane, so the owner sees what happened; with reduced motion the icon swaps without animation.
      Adds one thing that moves by itself to the design system's motion rules (the owner's ask).
      Fable's mockups first (design-system/m33/job-ends.html). Done when: on the deployed
      dashboard in Edge a real job's card is seen passing and another failing this way.
- [ ] M33.15 A card shows how its job ended before it leaves (the owner, 2026-12-16): when a
      running job ends, the turning ring by its title becomes the passed or failed icon with a
      short reveal, and the card holds a moment, with its result and time, before it leaves the
      lane, so the owner sees what happened; with reduced motion the icon swaps without animation.
      Adds one thing that moves by itself to the design system's motion rules (the owner's ask).
      Mockups: design-system/m33/job-ends.html. Picked 2026-12-16 (the owner): A, the ring
      closes into the result's colour and its mark draws itself; the card holds (5 s, a failure
      8 s, a cancel 4 s) and then gives its place back (C, Fable's pick, too much). Built
      2026-12-16 (1.136.0), with tests: the hold, its pauses, the tab marks, Astra's review
      fixed; seen in Edge against the dev server's `ends` scene. Done when: on the deployed
      dashboard in Edge a real job's card is seen passing and another failing this way.
- [ ] M33.13 A quiet job that is working says so (the owner, 2026-12-16). Some stages use no cores
      and print a line only every minute or two, so a card looks dead and feels stuck though the
      job works; "Looks stuck" has no counterpart. After 30 s of quiet, with evidence only: what of
      the job's own moves (its CPU, its containers' traffic, its reads and writes: "Quiet, still
      working: reading and writing 3.1 MB/s"), or that this quiet is usual for the stage from 3 or
      more passed runs (a new figure per stage, the longest gap between lines: "Quiet 1m 10s.
      Usual here: up to 2m 30s between lines"); "Looks stuck" then follows that usual gap. A
      runner's progress dots (PHPUnit, Pest, pytest) counted as tests passed so far. Never a bare
      "Working"; nothing while output is fresh, a progress bar shows, evidence is missing or
      another verdict applies; the same words in `status` and `--json`. Fable's and Astra's
      opinions taken (2026-12-16); mockups of both places (the card's foot with the verdicts, or a
      line under Output) first. Done when: on the deployed dashboard in Edge a real quiet stage
      says why it is fine, and a really stuck job still says "Looks stuck".
      Mockups 2026-12-16 (1.133.5): design-system/m33/quiet-working.html, Fable's pick 1. Picked
      the same day (the owner): 1, a verdict on the card's foot ("Quiet, as usual", "Quiet, still
      working"). And a line of a runner's progress dots is never shown as the Output line (the
      owner: not wanted at all); the card says what the dots mean instead ("About 120 tests
      passed so far"). Built 2026-12-16 (1.134.0), with tests: both
      verdicts, the stuck limit following the usual gap, the dots, Astra's review fixed; seen in
      Edge against the dev server's `quiet` scene. Open: the done-when.
- [ ] M33.9 A running card that looks dead (the user, 2026-12-12). A clinic-manager-suite `guards`
      job (plain shell tests in its own unit, boosted from the dashboard) ran its command with
      output every second, while its card showed only "Running 3m 35s of usually 5m" and "Cores
      0.0": no stage, no sign of output, no progress (one past run, too few for an estimate).
      `mulebox status` had it all: "stage command, last output 1s ago, job CPU 0% of a core",
      and the last line. The tests really use little CPU; the card just never says the job is
      alive. Fix: when a card has no progress to show, it says the stage and when output last
      came (with the last line, redacted, as `status` gives it), and a job using almost no CPU
      while it writes reads as working, not stalled (with M16.14's "boosted, using what it
      asks"). Fable's opinion and mockups first. Done when: on the deployed dashboard in Edge, a
      running job with no progress estimate and little CPU shows its stage and recent output.
      Mockups 2026-12-13 (1.116.1): design-system/m33/live-card.html, options A to C, Fable's
      pick A (an Output row). Picked 2026-12-15 (the user): A. Built 2026-12-15 (1.126.0), with
      tests: `last_line` and `output_at` in the card's `doing`, the Output row and the boosted
      line, seen in Edge against the dev server's `looks` scene at 1432 and on a phone, dark and
      light. Open: the done-when.
- [~] M33.10 No progress for a `mulebox run` command (the user, 2026-12-12). A miu `run` job (a
      vitest command through `mulebox run --`) ran 5 minutes with no Progress row on its card and
      no `progress` in `status`, while the miu `test` job beside it said "about 5% (vitest: 466
      tests so far of the 7997 its last pass ran)". Why: vitest prints no counter of its own, so
      a percentage needs the last pass of the same job and the same argv (coordinator/progress.py
      `last_counts`) or 3 passed runs of it for stages (usual.py, also by argv); every `run` is a
      new command, so neither exists, and common/progress.py gives None. The worker still counts
      the vitest lines, but with no total nothing is shown, so the card reads as no signal at all.
      Fix: with tests counted and no total, say the count ("466 tests so far, nothing earlier to
      measure against") on the card, the job page, `status` and `--json`, never as a percentage;
      to decide in the design whether a `run` may borrow a total (the same runner and the same test
      paths in an earlier run of the project). Done when: on the real node a `mulebox run` of a
      vitest command shows its count moving in the CLI and on the dashboard in Edge, with no
      percentage, and a `run` repeated after a pass shows one.
      Built 2026-12-13 (1.113.0), with tests: progress source `count` (`pct` null) in `status`,
      the check-ins and `--json`, never an event; the card's line with no bar, the job page's
      panel "counted, no total"; contract 40. Decided: no borrowed total for now (another `run`
      of the same runner may run other tests). Open: the done-when.
- [ ] M31.1 Design note and mockups to pick from: the icon's states, the menu, what is left out,
      the JSON's schema and versions. Done when: the user picked one.
- [ ] M31.2 `mulebox status --bar` (`--follow`, `--waybar`), with a queue-wide `watch` on the
      coordinator, announced as a feature, and polling with backoff against an older node; names
      escaped for every desktop's markup. Done when: on Omarchy a Waybar module from the docs shows
      a job start, fail and a node go offline within 5 s, at home and through the relay, and a
      revoked device shows unreachable.
- [ ] M31.3 `mulebox-tray` for StatusNotifierItem desktops, installed as a user service by `mulebox
      tray install`; `doctor` says when GNOME lacks the AppIndicator extension. Done when: on
      Ubuntu's GNOME, KDE and Fedora's GNOME with the extension, the icon follows a real job, and
      "open the dashboard" and "latest failure" open the right page; it survives suspend and resume.
- [ ] M31.4 The macOS menu-bar item, installed with no Apple Developer ID (M28.2's path). Done
      when: on a clean Mac it installs from the docs with no Gatekeeper refusal and starts at login.
- [ ] M31.5 Notifications, off by default: failures and asks only, one per job. Done when: one
      failed job gives one notification whose click opens its page.

## Parking lot
- Sized and unsized jobs together (seen 2026-12-12): a job naming no size counts as one slot's
  share (8 cores / 2 slots = 4), so beside a job sized 5 cores nothing unsized fits and the second
  slot sits idle. Perhaps an unsized job takes what is left; the owner's call.
- Packages, left from M28.2 (whose done-when covered what remote access needs): an APT
  repository signed with a key of mulebox's own (`.deb` by cargo-deb), PyPI wheels holding the
  binary (maturin), a shell installer. Homebrew only after 2.0 (the user's decision).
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
