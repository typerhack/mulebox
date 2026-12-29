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
      in UTC); this repository's own runner unregistered. Rewritten again 2026-12-23 (1.175.1), for a
      node's name in two docs, release tags included (releasing.md). `mulebox runner register` refuses a public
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
- [x] M16.9 One boost per node among running jobs (2026-12-17, 1.145.0)
- [x] M16.10 A runner's workspace given back after every run (2026-12-12, 1.109.3)
- [x] M16.16 How many boosts run at once, the owner's to set (2026-12-13, 1.122.2)
- [x] M16.11 Order modes for the line (2026-12-12, 1.109.8)
- [~] M16.17 Docker mirrors, in the owner's order (the owner's ask, 2026-12-19: some projects
      need images from a mirror when Docker Hub is slow or out of reach). One list
      for every node and, optionally, one per project, which goes first (the owner, 2026-12-19:
      "one big docker mirror for all the mulebox nodes, but each project could use its own");
      Docker Hub alone until changed. The owner and an agent change them (the owner: agents must
      be able to edit it too); every change kept with who made it. Design: design.md, Docker
      mirrors. Done when: on the real node, with a mirror first in a project's list, a compose
      project with a `build:` pulls its images and `FROM` images from it, its log naming the
      source, and the dashboard shows and reorders both lists.
      Built 2026-12-19 (1.148.0), with tests: the lists on the coordinator
      (coordinator/image_sources.py, schema 51), `mulebox mirrors` with `--project` and `--json`
      (contract 49, the skill), a claimed job's `image_sources`, its images, `FROM` images and an
      isolated job's image pulled down its order in its script (worker/image_pull.py,
      dockerfile_from.py). Run 2026-12-20 (1.148.1) on the real node: a scratch compose project
      with `mirror.gcr.io` first in its own list, a service's `busybox:1.37` and a build's `FROM
      alpine:3.21` both missing on the node; its log said `image busybox:1.37 from mirror.gcr.io`
      and the same for alpine, both kept their own names, and the job passed in 38 s; list,
      project and images removed after. Mockups 2026-12-20 (1.148.3): design-system/m16/
      mirrors.html, options A to C, Fable's pick B (one list at a time under the category).
      Picked 2026-12-20 (the owner): B; a change waits for the window's Save like every other
      setting; removing `docker.io` from every node's list asks first. Not in `.mulebox.yml` (the
      owner, after Fable's and Astra's opinions: a mirror is a fact of the owner's network, and a
      cloned repository must not choose where a node's images come from); agents keep `mulebox
      mirrors add --project`, which the skill names more plainly for a slow or failing pull.
      Built 2026-12-20 (1.149.0), with tests: a Docker mirrors category in Settings
      (web/src/features/mirrors/; every node's list and each project's own under it, one list as
      a job's order, drag and keyboard reorder, the three dots, Add checked as the node checks,
      Remove this list, each list's changes), `GET|POST /api/mirrors` (dashboard/mirrors_api.py,
      the `mirrors` request, made by the owner on the dashboard), the skill's line; seen in Edge
      against the dev server at desktop and phone width, dark and light. Deployed 2026-12-20
      (1.150.2): on the real dashboard in Edge the category shows every node's list (Docker Hub
      alone) and refuses an `http://` address as typed. Open: the done-when (a project's mirror
      serving a compose project, both lists shown and reordered on the deployed dashboard).
      Seen 2026-12-24 on the real node: both parts of the page are there, but no real project has a
      mirror of its own yet, and the only changes ever were the drill's.
      Drilled 2026-12-27 (1.204.0) by a subagent with mulebox's own help alone: it put two mirrors the owner named after Docker Hub
      in every node's list, and both served images with Docker Hub's own digests. Found: with images downloaded in line the
      job's log no longer named the source, and a pull that failed on the network ended as a failed check; both fixed 1.204.2.
      Open: the source seen in a job's log again, and the lists reordered on the deployed dashboard.
- [x] M16.12 A GitHub run's clock starts when there is room (2026-12-16, 1.139.0)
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
      Measured 2026-12-24 on the real node: a branch's folder holds one job at a time, which the
      estimate did not play, and a job past its usual length counted as gone. Fixed 1.186.0: played by
      time with the queue's own rule, `after` and `late` name the job waited for, never "now" for
      them. A replay of 4 days: behind a job of the same branch the median error 148 s before, 75 s
      after, starts over 2 minutes late 50 before, 10 after (fewer of them get a start); no claim
      changed. Open, with the done-when: an agent seen offering the choices on a real long wait.
      Done when: on the real node, with the line full, a waiting job's estimate is within a fair
      margin of when it really started, an agent following the skill offers the choices, and a
      boost asked by an agent needs what was decided.
- [x] M16.18 A light place beside the slots (2026-12-24, 1.177.1)
- [~] M16.19 Light jobs found by mulebox itself (the owner, 2026-12-24: users give everything to
      agents, so the light place is on by default and no one names jobs). Built 2026-12-24
      (1.178.0), with tests: every node that can has the place, the last 5 passed runs decide, a
      person only makes exceptions. Done when: on the real node, a job nobody named runs beside
      full slots once its runs are measured, and a real GitHub run does too.
      Seen 2026-12-24 (1.178.0) on the real node: a scratch job nobody named, with 5 measured runs,
      ran beside two slots full of other projects' jobs and passed. Of the real jobs none is light
      yet: most average over one core, and those Docker builds for cannot be measured. Open: a real
      GitHub run.
      Checked 2026-12-24: still none; one project's CI check now counts as light, so its next run
      should go there. All its measured runs were ones where smart CI skipped the tests: a run in full
      would start light and have to be moved to a slot.
- [~] M16.22 Downloads while a job waits in line (the owner, 2026-12-26: two jobs downloading over a slow line held
      both slots for 50 minutes, nine waiting). Design: design.md, Downloads while a job waits in line. Two at a time by
      default, a setting; a ready job, or one with nothing to download, passes those still downloading. Images by
      themselves, and a project's own `download:` step; the contract tells agents to name it. A first design (a quiet
      job gives up its slot) was built and rejected by the owner the same day, never merged. Kept from it: apt's
      downloads on the card and `mulebox guide downloads`. Done when: on the real node with both slots busy and four
      jobs in line, two download at a time, a job with nothing to download starts past them, and a ready job starts
      without downloading again in its slot.
      Built 2026-12-26 (1.200.0), with tests; Astra's review fixed; seen in the browser against the dev server.
      Seen 2026-12-26 on the real node with real jobs in both slots: two downloaded, the third waited its turn and
      began when the first was ready; ready ones held a slot 0.3 s and downloaded nothing again; with a slot free a
      job with nothing to download and one with its image there started past two still downloading, 3 s after they were
      sent. Open: a real project's `download:` step, and the rows on the deployed dashboard.
- [~] M16.23 Data a project keeps fresh (the owner, 2026-12-26). A security scanner's list of vulnerabilities was on the node, yet every CI
      run downloaded it again once it was a day old, over a slow line, for 10 minutes, and failed when that broke. mulebox handles it, not a timer
      made by hand on the node: a project names such data in `.mulebox.yml`, and its agent writes it there (the skill and `doctor` say when): the
      command that fetches it, how often, and how old it may get. The node fetches it by itself between jobs, never in a slot or in a CI run, one
      at a time for all jobs, beside the copy in use, which it replaces only when whole; after a failure the old copy stays and it tries again. Jobs and
      the project's GitHub runs read the copy with its age, and are told when it is too old. Settings shows each with its age, last result and size,
      and can fetch it now or switch it off. A retired project's stop at once and their files go with the rest of its data (the owner, the same
      day), so they are kept in a folder of the project's own on the node, never in a Docker volume a script made, which mulebox cannot prove
      is the project's; a project with no job for some weeks stops too, and starts again with its next job. Design note first. Done when: on the real
      node a project's scanner list is fetched on time with no job running, a CI run scans with it and downloads nothing, a fetch cut
      off leaves the old copy in use, and retiring a scratch project stops its fetches and removes its files.
      Built 2026-12-26 (1.203.0), with tests (design.md, Data a project keeps fresh), and the Settings view (1.204.0; picked the same
      day: A of design-system/m16/data-fresh.html), seen against the dev server. Drilled 2026-12-27 on the real node (1.204.0) with a
      scratch project: the first run fetched, the next read the copy and downloaded nothing, Fetch now and the switch worked from the
      deployed dashboard, a fetch killed half-way left the old copy in use and said so, and a reset removed the files. Open: a fetch
      when due with no job running, a real CI run reading a copy, retiring a project with data, isolated runners, and the
      progress of a fetch (the owner, the same day): how much has come, and of how much when the tool says so.
- [~] M16.24 A pause holds GitHub runs too (the owner, 2026-12-27: a new card came up after "Pause all machines"). The page promises "No
      new job starts", but a paused machine still starts a waiting GitHub run once one of its slots is free. Seen on the real node: paused at
      14:10:12, two jobs then ended, and a CI job that had waited since 13:45 started at 14:10:19 and ran for 2 minutes; no job of an agent
      started during either pause that day. Cause: `try_grant` (coordinator/reservations.py) asks whether the machine is paused only for the
      places beside the slots, never for a free slot, and docs/install.md says that a drained machine still runs its GitHub runners.
      A run already given to a runner waits, and is told that the machine is paused; GitHub's own time limit counts that wait, so the page
      says so. Built 2026-12-27 (1.204.5), with tests; the runners stay registered while paused. Seen the same day on the real node: paused
      with both slots free, a CI job waited 71 s, `queue` naming who paused and how to resume, and it started about a second before the resume
      was confirmed. Open: its card seen on the dashboard. Done when: on the
      real node, paused with a GitHub run waiting and a slot coming free, the run starts only after the resume, and its card says why it waits.
- [~] M16.25 How far a waiting job's download is, also with Docker mirrors (the owner, 2026-12-28: two rows said "Downloading" for minutes
      with no amount; after M33.19). Two causes, both seen that day on the real node. With a mirror in the list an image comes by
      `docker pull --quiet` (worker/image_pull.py), which prints nothing: one had pulled a PHP image for 5 minutes with an empty log. So its
      row and a running job's card have no figures, and a pull of over 30 minutes is taken for dead and stopped (`SILENT_S`). And a
      project's `download:` step whose tool prints no amount, as Trivy without a terminal, shows nothing at all. Fix: the
      pull counted by layers, with or without a mirror; a tool that says nothing gets a line that says so, with its last
      output and since when. Done when: on the real node, an image from a mirror shows its amount and speed in line and on a running card,
      and a silent step's row says that it goes on.
      A third cause found: a waiting row's download did not count as a change of the queue, so an open page never moved it. Built
      2026-12-28 (1.207.0), with tests. The new pull run on the real node the same day: a mirror that refused (403), then
      Docker Hub with its amount in the log, an unknown host told as the network, nothing left. Open: the done-when.
- [x] M16.20 Docker's builds measured (2026-12-24, 1.180.1)
- [x] M16.21 Plain `docker run` measured (2026-12-24, 1.181.2)

## M17: Easy for anyone
Decided by the user on 2026-11-06, after M18: heavy work leaves the laptop, and anyone can set
mulebox up easily. Today that takes a clone, a venv, ssh config, a hand-edited node.toml and
toolchains installed by hand. Done for all of it when: M6.2, a stranger, passes.
- [x] M16.14 A boost that reaches every part of a job (2026-12-19, 1.147.3)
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
- [~] M23.15 Isolated runners stay up while their new image builds (seen 2026-12-17). When GitHub
      released runner 2.339.1, every isolated runner went offline until its new image was built,
      though the 2.339.0 image was on the node; the three runners each built the same image at
      once, each pulling the same base over the node's slow line, first refused (ghcr.io not
      resolved), then stopped by the 30-minute limit, and tried again the same way, so mulebox's
      own CI waited over an hour. Fix: one build per image at a time, shared by every runner that
      needs it, with no time limit while it moves (a stall limit instead); runners keep taking jobs
      with the image they have until the new one is ready (GitHub accepts the older runner for a
      while). Done when: on the real node, a new runner version builds once in the background
      while the isolated runners keep running jobs on the old image, then move over.
      Built 2026-12-17 (1.144.0), with tests: one build per image in the worker, which the other
      places wait for; the base pulled alone, only when missing, with 6 hours; the build without
      `--pull`, so a base on the node (or loaded with `docker load`, the troubleshooting entry)
      serves with the registry out of reach. Not built: rounds on the old image meanwhile, as
      GitHub tells an older runner to update itself and each fresh container would download the
      new runner again for every job. Done when, so: on the real node a new runner release
      builds once, the base pulled once, and the runners come back on it.
- [x] M23.14 A checkout that fetches only what changed (2026-12-17, 1.144.0)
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
      Seen 2026-12-22 (1.162.4) after a short real power cut with two jobs running: the services up
      unattended within 45 s of the boot, both jobs `interrupted` and not run
      again, the store passing SQLite's check, no container of a job left, the next job run. Still
      not seen: a queued job, a CI run holding a slot and a waiting dev machine at the cut.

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
      M27.11's stand-in node, before its LAN is cut, can serve as that second worker.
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
      Seen 2026-12-20 (1.150.5) through the real relay: a fetch of 3 MB over the node's line
      at about 7 KB/s (its own upload, measured apart) kept its session for 7 minutes and
      matched the node's sha256.
      The liveness point built 2026-12-24 (1.184.5), with tests: only what the other side sends keeps a
      session, reading goes on beside every write, a revoke stops a running request during a write too,
      nothing starts for a device already revoked, and a paused reader keeps its session. Four reviews
      by Astra fixed. Open: the same on the real relay, after the next release puts it on the gateway.
- [x] M27.8 Remote jobs always run isolated, walled, compose and its builds too (2026-12-21, 1.162.1)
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
      Fable's picks. Decided 2026-12-20 (the owner): away mode off shows as nothing in the
      header, and the page opens from the header's mark alone, shown while the relay is in use
      (changed the same day by the owner, 1.154.1: a Settings entry as the door was bad UX).
      Changed 2026-12-21 (the owner): with away mode off the mark stays as a quiet icon alone
      (`route-off` since 1.161.4, no box, no word; the relay's icon in every state, the owner's
      pick, so off, connecting and connected each look different), so the page's settings, audit log and settings history
      are reachable when away mode is not in use; built 1.161.2, seen in Edge against the dev
      server's `remote-off` scene. The node already reports transfers with bytes and a job's origin
      (`transfer`, `via_relay`, M27.21).
      Part 1 built 2026-12-20 (1.154.0), with tests: `GET /api/remote`, `POST
      /api/remote/revoke|away-off` (dashboard/remote_api.py, through gateway_admin's request
      line), the machines panel's `route` feeding the header's mark (remote_route.py); the page
      at `#/remote` (web/src/features/remote/): the route, Active now, Devices with revoke,
      Settings (read only) and Settings history; seen in Edge
      against the dev server's `remote` scenes.
      Part 2 built 2026-12-20 (1.155.0), with tests: the gateway's `audit` request (both logs,
      newest first, in pages), `compose` in its device rows, what each device holds in
      status.json; the Audit log tab, the limits and a device's projects and compose permission
      changed from the page with the owner's code where the gateway asks one, "following a log"
      in Active now. The audit log names each request in words, not `rpc` (1.155.1), seen on
      the deployed dashboard. Away mode is turned on only from a dev machine (`mulebox away on`), as it
      switches the relay on the VPS too, which the node cannot reach. Open: the done-when on
      the deployed dashboard.
      Seen 2026-12-24 on the deployed dashboard with away mode off: the route, devices, settings, audit
      log and settings history all with real rows. Raw names in the audit log fixed 1.184.6. Open: Active
      now with a transfer, and the header's mark, both with away mode on.
- [x] M27.21 Transfer progress through the relay (2026-12-20, 1.153.4)
- [x] M27.11 The owner's own nodes elsewhere as workers through the relay (2026-12-23, 1.175.6)
- [x] M27.12 A key of mulebox's own on the dev machine (2026-12-06, 1.65.0)
- [x] M27.14 Projects from away, picked by the owner (2026-12-20, 1.150.6)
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
- [x] M27.20 Upgrading the node from away (2026-12-21, 1.161.5)
- [~] M27.22 The dashboard from away (the owner's ask, 2026-12-25): a click on the icon, or `mulebox dashboard open`, opens the
      dashboard away from home as at home. Design: design.md, The dashboard from away. Decided 2026-12-26 (the owner): a stream, never
      polling; cancel only the jobs sent from that machine; `--web-server other` for a VPS with neither nginx nor Caddy; no way to
      the dashboard on a domain of one's own. Done when: from a network away from home, a click on the icon opens the dashboard with the
      live queue, and at home it opens as today.
      Built 2026-12-26 (1.202.0), with tests, one of them through the real relay, gateway and link. Open: the done-when, after a signed release on
      the node and the relay (from 1.202.0 the relay takes 16 connections of a device); `--web-server other` on a real VPS.
- [x] M27.23 Docs, wiki, website and pictures brought up to date (2026-12-28, 1.211.1)
- [x] M27.24 Pushed, not asked (2026-12-28, 1.210.0)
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
- [x] M28.8 macOS binaries built on Linux (2026-12-20, 1.150.6)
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
      "Upgraded to 1.109.3. Checked after the upgrade: build-1 answers as 1.109.3 and is
      up." Open: about 25 s before the reload were not sampled (the probe's samples went with the
      page); next time the samples are kept in localStorage.
      Run 2026-12-12 (1.109.5), samples kept in localStorage every 300 ms: the Jobs box held its
      rows up to the server's stop, said "Not connected. Showing what the page last heard" while
      it was down, came back on 1.109.5 with the queue, and ended on "Upgraded to 1.109.5". The
      gap: the page's own reload took about 50 s (08:43:23 to 08:44:16), unsampled as the probe
      went with the old page; nothing empty was seen on either side.
      Checked 2026-12-24: the page says "Upgraded to X" for 15 minutes to anyone, so only a page
      watched through an upgrade proves it, the probe put back right after the page's own reload.

## M36: The relay, controlled from anywhere (the owner's asks, 2026-12-29; next)
From real use: with a phone alone, on a trip, there is no way to stop the relay, and turning it on takes an ssh to the VPS
or a dev machine at home. Decided by the owner the same day; each part's design is a section of design.md before it is built, and
each screen has mockups to pick from.
- [~] M36.1 `sudo mulebox` works on the VPS by itself: `relay install` links mulebox at `/usr/local/bin/mulebox`, where sudo
      looks, never over another program there; `plan` lists it and `uninstall` takes away only its own. `mulebox relay on --for 3h`:
      the relay stops by itself, with no `--for` as today. Docs and messages say `sudo mulebox`. Done when: on the owner's VPS, after an
      upgrade, `sudo mulebox relay on --for 5m` starts it, `relay status` says until when, and it stops by itself.
      Built 2026-12-29 (1.212.0), with tests. Released the same day (1.221.14): `sudo mulebox relay install` run as written on the owner's VPS, `relay check` from outside passed. Open: the timed
      start there.
- [~] M36.2 On from the dashboard, and always connected. The Remote access page turns remote access on: the relay the
      coordinator has or a new one, how long (3h, 5h, a time of one's own, until turned off), the 2FA code; a step that fails says
      which one and leaves nothing half on. "Always connected": the node stays connected to the relay until the owner turns it off, and a dev
      machine goes on trying the LAN first. The default for a new relay setup; an existing one asks the code once. Done when: on the deployed
      dashboard both are turned on and off, a wrong code and a relay that is off are each said plainly, and after a restart
      of the node it connects again by itself.
      Built 2026-12-29 (1.218.0), with tests (design.md, Always connected, and on from the dashboard), for one relay. Open: the done-when, after the gateway
      and the relay are upgraded.
- [-] M36.3 A page on the VPS for the phone, to stop and start the relay: dropped (the owner, 2026-12-29, after its mockups were accepted the same day):
      everything is controlled from the dev machine, and the relay only passes sealed messages. With only a phone at hand the relay is stopped over
      ssh, or by the time given to it.
- [~] M36.4 Several relays in one coordinator, with no central server: each with its own name, token, time and switch; each node and dev machine uses
      the one the owner picks, with another as an optional backup; no relay knows of or trusts another. Done when: two dev machines
      reach one coordinator through two relays, one relay stopped leaves the other's connections alone, and a backup takes over.
      Built 2026-12-29 (1.219.0), with tests, one of them with two real relays, a gateway and a link (design.md, Several relays). Open: the done-when, on
      two real VPSes.
- [~] M36.5 A permission asked for where the person is (the owner, 2026-12-29, on first real use: "super bad UI UX"). An agent away from home was
      refused a compose job (`remote.compose_refused`); its fix named a command that only works at home, the dashboard opened on the dev
      machine leaves the setting out without saying where it is, and on the node it hides behind a small arrow in a list of some 90
      projects. The refusal gives the agent the exact words for its user: what is asked, why, and a link that opens that one question, with
      a field for the code and one button. The node keeps the ask, so its dashboard shows it under To answer; the away dashboard says what it leaves
      out and where that is. The Remote access page is designed anew around it: devices, what each may do, a search. `doctor` and `mulebox remote status`
      work from away and say what is allowed before a job is refused. Done when: from away, an agent that is refused gives its user a
      link or a question that the user answers in under a minute with no hunting, and the job then runs.
      Built 2026-12-29 (1.217.0), with tests (design.md, A permission asked for where the person is). Open: the done-when, through the real relay.
- [~] M36.6 A network that changes or drops under a job (the owner, 2026-12-29). Seen in one hour of real use through the relay: 13 sessions
      refused as one connection of the gateway to the relay was reset and never tried again (the dev machine got a 503); a command that
      waits kept the way it began with, so after a change of network it knocked at the old one for 4 minutes and gave up; and a project's check
      refused away from home as one service shares another's network (`network_mode: service:db`), which is inside the walls. Built the same
      day, with tests: the accept connection tried up to 4 times within 8 s; after a drop the way is chosen anew, LAN first; a service may
      share the network of another one of its own job. Open: a dead session is noticed after 60 s, still; a warning in `doctor` for
      what the walls refuse. Astra's review of the walls found no way out. Done when: on the real node, a job watched through a change from the relay to the LAN and back
      goes on with its log and result, and that project's check runs from away.
- [~] M36.7 Error screens in the dashboards (the owner, 2026-12-29), in Astra's approved design, "The courier" (design-system/m36/errors.html): a page that
      does not exist, something broke, too many wrong codes, the relay off or the node not reachable, updating, and a page that has closed. Drawn for the
      relay's address first; the owner decided the same day that it keeps the web server's plain 404, so that nobody learns that mulebox is
      there. Done when: on the deployed dashboard and on the dev machine's own, each is seen, dark and light, at desktop and phone width.
      Built 2026-12-29 (1.216.0), with tests, seen in headless Edge against real servers and the stand-in, dark and light, at both widths. mulebox has no
      state of maintenance with a time, so that screen is not built; its design is kept for later (the owner, 2026-12-29). Open: the done-when.
- [-] M36.8 Node settings from the relay's page: dropped the day it was asked (the owner, 2026-12-29). The relay only passes sealed messages
      between a dev machine and the node, holds no key and never makes a command; a page on the VPS that changes the node would break that. In its place
      M36.10. A phone could later get a page served by the node itself, the VPS passing only ciphertext; not planned.
- [~] M36.10 The Remote access page from a dev machine away from home (the owner, 2026-12-29: "I pretty much will be using that dashboard
      via my Mac"). The dashboard opened from away leaves the page out today, though it comes from the node, encrypted end to end. It shows it, with a 2FA code
      for whatever gives more access. The controlling dashboard lives on the dev machine, never on the relay (the owner, the same day): its own process also
      starts and stops the relay over the ssh key `mulebox away` uses, and opens with that offer while the relay is off. Done when: from the owner's Mac away from home, a project's compose permission is given and taken back on that page.
      The page built 2026-12-29 (1.215.0), with tests, seen in headless Edge against the stand-in API only. Open: the done-when. The error
      screens (M36.7), the notice at the node (M36.5) and the relay switch (M36.2) are built since.
- [~] M36.9 Refusals an agent can act on (the owner, 2026-12-29: "you need to turn this on before I can handle this"). Every error that
      needs a person says what is off, who turns it on, exactly where, from which place that works, and what to do after; the contract tells an agent
      before it sends what does not work from away; `doctor` warns of what the walls refuse. Done when: a fresh agent away from
      home, with the contract alone, meets each such refusal and gives its user the right next step.
- [~] M36.11 `mulebox off` and `mulebox on` (the owner, 2026-12-29, to spare a machine's resources): one command that stops all of mulebox on this
      dev machine or on a node, and one that brings it back as it was. Off stays off after a restart. On a node it lets running jobs end first unless told
      not to, and says what waits; whoever sends a job meanwhile is told that the node is off, by whom and how to turn it on, never "unreachable".
      Design note first. Done when: on the real node and on a dev machine, off leaves no process of mulebox's, also after a restart, and on brings
      back all that ran before, the runners included.
      Built 2026-12-29 (1.214.0), with tests (design.md, Turning mulebox off). mulebox-gateway and mulebox-slices stay, as they are root's and hold about
      6 MB together. Drilled the same day on the real node (1.220.6 to 1.220.7), three times: `off` waited for the running jobs, then stopped the worker, the
      dashboard, the coordinator, the icon and five runners, a job sent meanwhile was refused, and `on` brought all of it back and the next job passed. Found there and
      fixed: idle isolated runners taken for busy ones, an end with an error on a slice already gone, `on` held up by the icon's program (1.220.6, 1.220.7), a kept
      failed job's containers left running (1.220.8). The icon shows paused and off (1.221.0). Open: a restart while off, a dev machine turned off.
- [~] M36.13 An alarm for a relay's VPS (design.md, A decoy on the VPS): a token that lies only there, and a notice at home when somebody uses it. Built
      2026-12-29 (1.220.0), with tests. Done when: on a real VPS, as a program and in Docker, the token shown from another machine gives one notice on the
      deployed dashboard and lets nobody in, and the relay that was there before gets its alarm with the connection staying up.
- [~] M36.12 Docs, wiki, website and pictures brought up to date, before the release (the owner, 2026-12-29): README, install, commands, relay, away, dashboard and
      troubleshooting read end to end as one path; the wiki and the website's tour; new pictures of the Remote access page at home and on a dev machine, the
      relay's switch, a permission question, the error screens, `mulebox --help` and `mulebox status`; `mulebox off` and `on`; the skill and its guide. Every command
      in them run as written. Done when: all of it is checked against the version to be released, and the website and wiki show it after.
      Written 2026-12-29 (1.220.5); every command in the changed pages checked against the code. Released 2026-12-29 (1.221.14): the upgrade steps run on the real VPS, node and dev machine, the website
      seen with the new pages. Open: the steps from away.

## M34: One full gate per change set (the owner's decision, 2026-12-12; next)
Every change ran its full suite two or three times (the agent's checks, a pre-commit job, then CI
on the same node); CI was about half the node's running time. The owner's workflow: agents test
only what they changed while coding; ready branches go on a train with one full gate; GitHub CI
asks the node whether exactly those files passed and skips what that gate covers. Asked of Fable,
Astra and Sol. Design: design.md, One full gate per change set.
- [x] M34.1 A pass that can be trusted (2026-12-13, 1.112.0)
- [x] M34.2 Testing only what changed (2026-12-13, 1.119.3)
- [x] M34.3 Trains in the skill (2026-12-16, 1.139.0)
- [x] M34.4 CI asks the node (2026-12-16, 1.130.7)
- [x] M34.5 Skipping turned on (2026-12-16, 1.130.5)
- [x] M34.7 Smart or standard (2026-12-16, 1.130.8)
- [x] M34.6 Time saved in Statistics (2026-12-24, 1.184.4)
- [~] M34.8 Why a CI step was skipped (the owner, 2026-12-16): a GitHub run that skipped its tests
      because the node said they had already passed shows those steps on its page only as
      "Skipped", without why, so smart CI is invisible where it saves time. The run's page (and
      its card or row) says it: "Skipped: passed on the node in job X", with a link to that job,
      and a step skipped for another reason stays as today. Fable's opinion and mockups first.
      Done when (reworded by the owner 2026-12-17, as mulebox's own CI skips a whole job, not
      steps): on the deployed dashboard in Edge, a real smart-CI run shows the node's yes with a
      link to the job that passed; a skipped step says "Skipped: passed on the node", a skipped
      whole job the yes on the asking job's card.
      Mockups 2026-12-16 (design-system/m34/skipped-why.html). Picked the same day (the owner): C,
      the answer under the step that asked, and the card's 1, a line among its facts; both Fable's.
      Built 2026-12-16 (1.138.0), with tests: the node proves which steps an answer skipped from the
      runner's diary (schema 49), the page, card and History say only what was proven; two reviews
      by Astra fixed; seen in Edge against the dev server's `skipped` scene at phone width. Open:
      the done-when.
      Seen 2026-12-24 on the deployed dashboard: the yes with its link on the run's page and in History,
      but no step ever proven, as real conditions have a second term. Fixed 1.185.0, with tests: the
      diary's own record of a condition's values proves which term skipped the step (57 of 150 past
      yes answers would be, 91 have no step that reads the answer). Open: a real run after the deploy.
- [~] M34.9 The same test on several branches run once (the owner, 2026-12-24, seen with many agents on
      one project: their branches wait in line with mostly the same test, "just waste of time and
      resources"). Trains (M34.3) help one agent holding all the branches; separate agents never hear of
      each other. On by default, with a switch in Settings like smart CI's (the owner, 2026-12-24).
      Design and a replay of 4 weeks of real jobs (210 node hours): design.md, One run for several
      branches. Joining all that waits would have cost 1.6 node hours and 79 hours of waiting, as a
      failed joined run is run again branch by branch; two at a time, both likely to pass, saved 0.8
      hours; the ceiling was 3.4. Branches with the same job wait together in about 1 run of 10, and of
      25 real pairs of one project 14 conflicted. With a longer line it pays (one slot: 4 to 5 hours).
      In steps:
      1. The node counts, silently, how often branches wait with the same job, would merge and would
         all have passed, and tells an agent at submit that others wait with the same job. Merges
         nothing. Done when: an agent on the real node was told so, and the counts of two weeks are read.
         Built 2026-12-25 (1.189.0), with tests: `mulebox join status`; whether two would merge is not
         counted, only whether they changed a file in common. Open: the done-when (counts from the deploy on).
      2. If those are good: joining by itself, pairs first, with the switch. Done when: on the real
         node, branches of separate agents waiting with the same job get one run and each its own true
         answer, and a failing branch does not take the other with it.
      For the owner to decide before step 2: whether a joined pass exits 0 (picked in the note: yes, said
      plainly, `own_pass: false`; Astra: no), and how a job is known to be safe to join (picked: by
      itself, from test results seen and no sign of a deploy, `join: false` as the exception; Astra:
      only jobs a person marked).
- [~] M34.10 Why agents run the full check where the related tests would do (found by M34.9's replay,
      2026-12-24). Found 2026-12-25 from 12 days on the real node and 30 days of merged changes: agents do
      test narrowly, but by naming test files in `mulebox run` (about 360 such runs in two projects);
      related runs fell back to the full job for 47% and 55% of changes, and once a branch touched such a
      path, every time after; one project ran 62 of 209 full checks within 30 minutes of a failed one.
      Fixed 1.188.0, with tests (design.md, Testing only what changed): the change is counted from the
      branch's last full run, a failed full check names the related job, the skill says fix, related, then
      full once. The project whose rules never named `mulebox check related` does now (seen 2026-12-25). Done
      when: a week after the fix shows the related runs up and the full checks down.
- [~] M34.11 What mulebox costs an agent, under 5% of a session (the owner, 2026-12-25: Claude Code's usage
      page showed 21% for the skill). Measured over 24 h of a real account: about 7% was mulebox's (the skill's
      text up to 3.75%, requests that only asked it something 1.9%, its commands' output 1.45%); the page charges a
      skill with every request of the turn it was loaded in, and two projects' rules had every session load it, so that
      agents hear of new features. Built 2026-12-25 (1.192.0), with tests (design.md, What mulebox costs an
      agent): a skill of 7 KB, `mulebox guide`, a contract that is enough without the skill, and each session told by the CLI
      what changed; Astra's four findings fixed. Released 2026-12-25 (1.196.3), and the owner told, with
      the lines for their projects. Seen that day: a real session was told to run the contract, once, in
      its first job command after the upgrade, and read past it, so a project's own rules must say it too. Done when: a real session is told of changed rules after an upgrade, and a day of that account
      measures under 5%.

- [x] M34.12 Tests and CI under five minutes (2026-12-27, 1.204.1)

## M33: A tidier dashboard (the user's asks, 2026-12-09)
From real use. Each UI task starts with Fable's opinion and mockups to pick from (CLAUDE.md, UI
work); M33.4 also asks Astra.
- [x] M33.1 Usual time on a waiting row (2026-12-12, 1.109.3)
- [x] M33.2 The Order window, redesigned, with the order choice (2026-12-12, 1.109.3)
- [x] M33.3 The Storage page in parts (2026-12-12, 1.109.3)
- [x] M33.4 Retired projects (2026-12-16, 1.137.1)
- [x] M33.5 Drag to reorder the waiting list (2026-12-22, 1.162.5)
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
      Seen 2026-12-22 on the deployed dashboard: a real Storage question under To answer, one click
      from the header, with Keep it, Clean it and Retire it. Open: the owner answering it there.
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
- [x] M33.15 A card shows how its job ended before it leaves (2026-12-22, 1.162.5)
- [~] M33.16 Whether the node reaches the internet, in the header (the owner's ask, 2026-12-20).
      A small mark in the header on every page: an icon of a connection when the node reaches
      the internet, of a broken one, in red, when it does not, with since when and what was
      tried on hover or click; status unknown when the node's report is stale, never shown as
      connected. The node checks it itself, lightly and in the background (no job slowed), and
      says it in `status` and `--json` too. Designed with M27.10's route mark and M33.6's notices
      mark, so the header holds them without crowding; a loss of the internet also a notice.
      Fable's opinion and mockups first (frontend-design skill, the design system). Done when: on
      the deployed dashboard in Edge the mark turns red within a minute of the node losing the
      internet and back when it returns.
      Mockups 2026-12-20 (1.148.3): design-system/m33/internet.html, options A to C, Fable's pick
      A (a mark of its own: a quiet cloud, red words when there is no internet, amber when partly).
      Picked 2026-12-20 (the owner): A, Fable's.
      Built 2026-12-20 (1.150.0), with tests (design.md, Whether the node reaches the internet):
      the worker's check every 30 s beside its loop, a TLS handshake with Docker Hub, PyPI, npm,
      GitHub and the node's first mirror, out after two failed rounds (worker/internet.py),
      `internet` in claims and heartbeats (common/internet.py), kept in `workers.internet`
      (schema 52), stale after 90 s; the mark, its panel and Check now, the notices and the toast
      when it is back (web/src/features/internet/); `status`, `machine list` and `doctor`. Seen
      in Edge against the dev server (`/api/dev/internet`, dev/internet.ts) at 1432 and 390, dark
      and light. Astra's review fixed the same day. Deployed 2026-12-20 (1.150.2): on the real
      dashboard in Edge the quiet cloud, its panel with the node's four hosts each answering in
      under a second, and Check now answered by a new round within 8 s; `doctor` says "reaches
      the internet". Open: the done-when (the node really losing the internet).
      Seen 2026-12-22 on the deployed dashboard: the mark turned amber, "Partly", during a short
      network fault and went quiet again after. Open: the done-when (no internet at all).
- [~] M33.17 The Machines box keeps its size with several nodes (the owner, 2026-12-23, seen with two
      nodes): each node lists everything it offers, over 20 labels, so a second node stretches the
      box and the whole top row with it. The box stays as tall as its neighbours however many nodes
      there are: a compact row per node, what it offers behind a click, the list scrolling inside the
      box, or the like. Fable's opinion and mockups first, with 1, 2, 5 and 12 nodes; the owner likes
      the top panels as they are, so with one node little changes. Done when: the owner picked one,
      and on the deployed dashboard in Edge the top row is as tall with two nodes as with one, on a
      phone too.
      Mockups 2026-12-24 (1.180.3): design-system/m33/machines-box.html, options A to C, Fable's pick
      A (full rows for one and two nodes with the labels behind a click, three short lines a node
      from three on). Picked 2026-12-24 (the owner): A, with one machine's
      labels as five plain headings. Built 2026-12-24 (1.181.0), with tests; seen in Edge against the
      dev server: the row 494 px with 1, 2, 5 and 12 machines, also at 900 and 1150 px wide, dark and
      light, and on a phone at 390 px. Deployed
      2026-12-24: on the real dashboard in Edge with its one node, the row 494 px, the headings and the
      panel with all 23 labels. Changed 2026-12-24 (1.183.2, the owner: the headings said the panel
      twice): one line, "What it offers, 23 labels", for one or two machines. Open: the done-when with two real nodes.
- [~] M33.18 Progress for Playwright's dots (the owner, 2026-12-26, a `security` job that showed none). Its `dot` reporter,
      the default in CI, prints one `·` a test, and the test server's log goes on in the same line
      (`···[WebServer] {...}`), so no line was dots alone and none was counted, though the log said `Running 53 tests` and had 53 dots.
      Done when: on the real node such a job's card shows its count while it runs.
      Built 2026-12-26 (1.201.1), with tests; the log of that job read again counts 3 to 53 of 53. Open: the done-when.
- [x] M33.19 The dashboard opens fast on a slow line (2026-12-28, 1.205.0)
- [x] M33.20 What each Docker mirror gave, in Statistics (2026-12-28, 1.211.0)
- [x] M33.13 A quiet job that is working says so (2026-12-22, 1.162.5)
- [x] M33.9 A running card that looks dead (2026-12-22, 1.162.5)
- [x] M33.10 No progress for a `mulebox run` command (2026-12-22, 1.162.5)

## M35: The dashboard's password, from the dashboard (the owner's ask, 2026-12-22; after M27.11)
mulebox already has an optional password for `lan` mode, set only by `mulebox dashboard password`
on the node and a restart. Asked of Fable and Astra; both: keep it optional, make it easy to
manage, no 2FA at sign-in, no passkeys (they need HTTPS and a real host name). Picked by the owner.
- [x] M35.1 The dashboard's password, from Settings (2026-12-28, 1.182.0)
- [x] M35.3 2FA without a relay, seen in Settings (2026-12-24, 1.184.1)
- [x] M35.2 Docs, website and pictures brought up to date (2026-12-24, 1.182.1)

## M31: mulebox in the desktop's bar (the user's idea, 2026-12-09)
After M27, beside M28.3 (the Rust client). Asked of Fable and Sol; both agreed: a small,
optional piece. The queue's state on the dev machine without opening the dashboard: an icon in the
GNOME top bar, KDE's or Xfce's tray, a Waybar or Omarchy module, the macOS menu bar. One command
gives the data, over the route mulebox already has (SSH at home, the relay away), and each desktop
gets the thinnest piece that shows it: no new port, no secret outside the CLI, no GNOME Shell
extension of mulebox's own (its API breaks each release; the AppIndicator extension instead).
It shows idle, running, needs you (a failure since last seen, an agent's ask, a pause) and
unreachable, with counts, the last results of this device's jobs, the nodes, and the route (LAN or
relay, away mode until when); old facts shown as old, never as a failure, and connectivity kept
apart from a job's result. It acts only to open the dashboard or the latest failure, refresh, and
pause or resume; logs, graphs, cancel, queue order, pairing, settings and away mode stay in the
dashboard and CLI. Away, "open the dashboard" says why it cannot (the dashboard is never served
through the relay).
- [x] M31.1 Design note and mockups, the user's pick (2026-12-24, 1.184.3)
- [~] M31.2 `mulebox status --bar` (`--follow`, `--waybar`), with a queue-wide `watch` on the
      coordinator, announced as a feature, the menu's rows (`--menu`), and polling with backoff against an older node; names
      escaped for every desktop's markup. Done when: on Omarchy a Waybar module from the docs shows
      a job start, fail and a node go offline within 5 s, at home and through the relay, and a
      revoked device shows unreachable.
      Built 2026-12-25 (1.187.0), with tests (client/bar/, coordinator/bar.py, queue_watch.py;
      docs/desktop-bar.md): against the real node on an older version it showed the running jobs and
      last results in 3.5 to 5 s, by asking. Through the relay it keeps asking, as a held stream would
      take one of a device's 8 sessions. Two reviews by Astra fixed. Open: the done-when, the stream on
      the real node, the "Start at login" row of the mockup.
- [~] M31.3 `mulebox-tray` for StatusNotifierItem desktops, installed as a user service by `mulebox
      tray install`; `doctor` says when GNOME lacks the AppIndicator extension. Done when: on
      Ubuntu's GNOME, KDE and Fedora's GNOME with the extension, the icon follows a real job, and
      "open the dashboard" and "latest failure" open the right page; it survives suspend and resume.
      Built 2026-12-25 (1.187.0), with tests (crates/mulebox-tray, client/tray*.py; `mulebox tray
      install|uninstall|show|hide|status|autostart`; docs/desktop-bar-linux.md): an earlier build of
      the program seen on Xfce 4.20 in a container, all four icons, the menu, a panel that goes and
      comes back. Open: the done-when (the install, GNOME, KDE, Wayland, the real feed: not tried).
- [~] M31.4 The macOS menu-bar item, installed with no Apple Developer ID (M28.2's path). Done
      when: on a clean Mac it installs from the docs with no Gatekeeper refusal and starts at login.
      Built 2026-12-25 (1.187.0), with tests: a script for macOS's own `osascript` in the package
      (client/tray_mac/), so nothing to build, sign or download; Astra agreed for now, Swift if macOS
      drops it. Seen on a Mac by hand with a made-up feed: the four icons, light and dark, the menu
      changing while open, the unreachable state and recovery. Open: the done-when (the LaunchAgent for
      real, the real feed, sleep, another Mac).
- [~] M31.5 Notifications, off by default: failures and asks only, one per job. Done when: one
      failed job gives one notification whose click opens its page.
      Built 2026-12-25 (1.190.0), with tests, for Linux: `mulebox tray notify on|off`. The owner the same
      day: Linux now, the Mac later, as macOS lets a script send none that can be clicked (design.md).
      Drilled the same day in a container with a real notification service (dunst) and a made-up feed: shown
      once though the feed said it again and again, a click ran the job's page and marked it seen. Open: the
      done-when on a real Linux desktop with a real job; the Mac, with a real program there.
- [~] M31.6 The icon in Settings (the owner, 2026-12-24: nothing on the settings page handles it).
      `mulebox tray` in a terminal is the only way today. The dashboard is served by the node and cannot
      install a program on the dev machine that looks at it, so the page can show which machines have
      the icon, on, hidden or off, and give the one command to copy, or leave a wish that the machine's
      own mulebox carries out; which of them is the design's first question. Fable's opinion and
      mockups first. Done when: the owner turns the icon on, hides it and brings it back starting from
      Settings, for a Mac and a Linux dev machine.
      The owner, 2026-12-25: a machine with no icon says so in Settings, with the command to run or "ask your
      agent to install it"; the page shows each machine's icon as on, hidden or not installed.
      Picked 2026-12-25 (the owner): A of design-system/m31/settings-icon.html, Fable's (a row a machine). Built the
      same day (1.193.0), with tests, with one logo for every browser and icon kept on the node; Astra's four
      findings fixed; seen in Edge against the dev server. Open: the done-when.
- [x] M31.7 The icon on the node's own desktop (2026-12-25, 1.196.3)
- [x] M31.8 A better menu for the icon (2026-12-28, 1.208.0)
- [x] M31.9 The Mac menu opens under its icon (2026-12-28, 1.200.2)
- [x] M31.10 Idle says idle, and a short history (2026-12-28, 1.208.0)
- [x] M31.11 The Mac icon under mulebox's own name (2026-12-26, 1.201.0)
- [~] M31.12 The icon shows when this dev machine is not connected to the coordinator (the owner, 2026-12-26; after M33.19). The icon has a look
      for "unreachable" (M31.1), yet the owner does not see from it that the connection is gone. First find when it shows and when it does not (a node
      slow to answer, asleep, away from home with away mode off). Then the icon itself says it soon after, apart from idle and from a failure, the
      menu says since when and why, and both clear by themselves when it is back. Done when: on the owner's Mac and on a Linux
      desktop, cutting the connection shows in the icon within a minute, and its return clears it.
      Cause: three tries had to fail, 30 s apart, after a stream quiet for 75 s, so a cut took about 4 minutes to show. Built
      2026-12-28 (1.206.0), with tests (design.md, `unreachable`): 45 s without a word. Drilled the same day on a Mac with the real
      node, the feed's own ssh frozen: shown after 46 s with since when and why, cleared 11 s after its return. Open: the
      icon itself, on the owner's Mac (they turned it off on 2026-12-27) and on a Linux desktop.
- [~] M31.13 The icon shows the relay (the owner, 2026-12-28): at home and through the relay looked the same. Built the same day (1.209.0),
      with tests: a small chevron at the lower left while the node answers through the relay, a line under History, the
      tooltip. Done when: on the owner's Mac, with away mode on and away from home, the icon has the mark, and at home it goes.
      Released 2026-12-28 (1.209.0), on the dev machine, the node and the relay. Open, put off by the owner the same day: one try from
      a phone's hotspot (`mulebox away on` first, `away off` after), which also covers M27.22's click on "Open the dashboard".

## Parking lot
- Maintenance screens, with and without a time (design-system/m36/maintenance.html, maintenance-until.html): approved by the owner and kept,
  unused, for a state that needs them. Updating has its own screen, built in M36.7.
- Different people's muleboxes linked, one using another's nodes (the owner's idea, 2026-12-29): code of one would run on the
  other's machine, so it needs a design of its own; M36.4 is built so that it does not stand in the way.
- Left from M27.24, what still asks again and again: an open job's page away from home, terminal commands that wait (`hold`,
  `setup`, `machine drain`), and a node in another place asking for work every 5 s.
- Builds from away with a layer cache of the project's own (M27.8 stage 3 starts each cold), and a
  service's own images pulled through the walled builder too, rather than by the node's engine
  after a check of their registry.
- `mulebox remote upgrade --repair` (M27.20's design): run only the gateway step again, from the
  same signed release, when it failed or was left out; not built, as no such failure was seen.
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
