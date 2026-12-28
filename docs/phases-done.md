# Roadmap: finished work

The full record of every finished or dropped task, moved here from [phases.md](phases.md)
when it closed, word for word. Open work and the rules are in phases.md.

## M0: Project setup  (0.1.0, 2026-11-03)
- [x] M0.1 Repo, README, design, roadmap, versioning and project-log rules
- [x] M0.2 Design reviewed (core, dashboard, multiple machines)

## M1: Core queue, one machine, terminal only  (done 2026-11-03, 0.5.2)
Goal: `mulebox check` from a project worktree runs the job on a build machine through the
queue and returns the same result as running it locally.
- [x] M1.1 Package skeleton: `pyproject.toml`, `mulebox` CLI entry point, pinned deps,
      test runner, line-count check (fails on files over 500 lines, warns over 300).
      Done 2026-11-03 (0.2.0): 7 tests pass on Python 3.13. Not yet run on 3.12, the
      minimum; covered when M1.8 installs on a Linux build machine.
- [x] M1.2 `common/`: config, protocol (versioned JSON), ssh, ids, log, redact. (2026-11-03, 0.3.0)
- [x] M1.3 `common/safepath.py`: roots, symlink and mount checks, descriptor-anchored delete. (2026-11-03, 0.4.0)
      Done when: tests cover escapes, mounts, races and relative paths.
- [x] M1.4 Coordinator: SQLite store, states, atomic claim, leases, idempotent submit,
      restart reconciliation. Done when: concurrency, lease-expiry and restart tests pass.
      Done 2026-11-03 (0.5.0): threads and processes claim at once, no double claims.
- [x] M1.5 Worker: claim loop, workspace from snapshot + local clone, systemd-run executor
      with limits, cleanup. Done when: run, timeout and cancel leave no processes behind.
      Done 2026-11-03 (0.5.1): on a real Ubuntu machine with the systemd executor, run,
      timeout (exit 124), cancel and Ctrl-C leave no units, processes or job folders.
- [x] M1.6 Client: snapshot with secret excludes, upload, submit, wait, stream, exit code,
      Ctrl-C cancel. Done when: a real project passes, and a broken commit fails with the
      same error as locally. Done 2026-11-03 (0.5.2): a real Next.js project's full gate
      passed on a build machine (3 min 42 s); a type error failed with the same tsc
      message and exit code 2 as locally.
- [x] M1.7 `mulebox queue`, `logs`, `cancel`, and the live terminal view. (2026-11-03, 0.5.0)
- [x] M1.8 Install script for a build machine (coordinator + worker, systemd user service).
      Note: Ubuntu does not ship `python3-venv` by default; the script must check for it
      and say how to install it. Run the test suite on the machine's Python (3.12 minimum).
      Done 2026-11-03 (0.5.1): `tools/deploy.sh` installed and upgraded a real machine.
- [x] M1.9 Failure drills: machine unreachable, network drop mid-job, daemon restart
      mid-job, two clients at once. Done 2026-11-03 (0.5.1): unreachable -> exit 3 in the
      connect timeout; dropped connection -> reconnect, job passes; worker restart and hard
      kill -> interrupted (exit 75) in seconds, orphan unit stopped; client killed -> job
      cancelled by lease expiry; two clients -> run one after the other.

## M2: Web dashboard
- [x] M2.1 Shared status/event model (also used by the terminal view) (2026-11-04, 0.7.0)
- [x] M2.2 aiohttp server: queue, live log over SSE, history. Done 2026-11-04 (0.7.0):
      used in a real browser through the tunnel on a real machine; live log, job end,
      history filter and reconnect after a service restart work.
- [x] M2.3 Resource graphs (CPU per core, memory, disk, Docker); measure overhead.
      Done 2026-11-04 (0.7.0): 0.48% of one core (0.06% of a 4C/8T machine) and 44 MB over
      60 s with one viewer and a live log open.
- [x] M2.5 Optional cancel button with its own protection. Built 2026-11-05 (0.53.0): off by default,
      only for a signed-in session on the lan address, through `mulebox rpc` like `mulebox cancel`,
      with Origin and a session token on top of SameSite. In real Edge on localhost with a stand-in
      worker: two-step cancel of a queued and a running job; pages on another port and site changed
      nothing. Done 2026-11-06 (0.64.1): at the
      real LAN address over plain HTTP at 390x844 in headless Edge, a throwaway dashboard with a password
      and two real jobs, one queued and one running, both cancelled in two steps. No cookie gave 401; a
      wrong origin and a missing token gave 403. The session was made in its process, as no password may
      be typed there by an agent; signing in itself was seen in M2.4.
- [x] M2.6 Machines panel: every worker, online or offline, free slots. Live CPU and memory
      per machine is M5.3. Done 2026-11-04 (0.10.0): in real Chrome on a real machine, a job
      showed busy with nothing free for its whole run; a frozen worker showed offline in 14 s
      and came back in 2 s, and its job still passed. Only one real worker so far; more
      than one is covered by tests.
- [x] M2.7 Monitor redesign: boxed live view with meters and graphs, one theme, icon switch.
      Built 2026-11-04 (0.25.0): in real Microsoft Edge the theme switch and its memory, the
      queue, job and history views work, with no sideways scroll in a 390 px frame; the page
      fits without scrolling at 1440x900 and 1280x800 in headless Chrome. Deployed on a real
      machine: a compose job at full load moved the graph and meters live in Edge, with no
      console errors. Done 2026-11-06 (0.55.2): at phone size (390x844, the user's choice over a real
      phone) in Edge on the deployed dashboard, a live job and its question, no sideways scroll.
- [x] M2.8 Jobs box redesign: tabs (Queue, Failed, Passed, Recent, with live counts,
      remembered per browser) and the queue by machine: a lane per machine with what it
      runs and what waits for it, waiting jobs in exactly one place (a lane only when that
      machine is the one place the job can run, else one shared list, else stuck with the
      coordinator's reason). The Machines box stays in the top row and gains a small CPU
      and memory meter per machine, real only for the dashboard's own machine until M5.3
      (the rest read "no live data"). Built 2026-11-04 (0.26.0): in headless Chrome with
      one, three (one offline) and no machines, stuck and pinned jobs, at 1440x900,
      1280x800 and 390 px in both themes, the page fits and nothing scrolls sideways.
      Reviewed 2026-11-05 (0.51.3) in real Edge on a real machine: lanes, tabs, a live job, and no
      sideways scroll at 544 px; 390 px on 2026-11-06 (0.55.2). The redesign itself is M14.1.

## M3: GitHub Actions runners
- [x] M3.1 Runner install per repository on a worker, as a service, with labels (2026-11-03)
- [x] M3.2 Start/complete hooks with pinned slot reservation, timeout, supervision (2026-11-03)
- [x] M3.3 Example workflow snippet; drills for cancelled runs, crashes and reboots
      Done 2026-11-04 (0.6.5). Passed 2026-11-03: overlap (CI waits behind an agent job),
      cancelled run (slot freed in ~20 s), runner killed mid-job (supervision freed the
      slot after 60 s, unit restarted). After that hard kill GitHub kept the old runner
      session for ~3 min; the runner retried and reconnected by itself. Reboot drill on a
      real machine, with an agent job running and a CI job waiting: back in 66 s, services
      up unattended, agent job `interrupted` (exit 75, not replayed), nothing left behind,
      the waiting reservation released after 60 s, the next CI run passed. Not covered:
      sudden power loss (a clean reboot lets the worker report the job as it stops).

## M4: Docker Compose projects
- [x] M4.1 `compose:` services in `.mulebox.yml`; unique project names and labels per job.
      Done 2026-11-04 (0.23.0): on a real machine, two compose files merged, `env:` reached
      compose, `docker compose exec -T` and `setup` worked, ports asked for 6379 and 27017
      (one held by a running database) moved to 127.0.0.1, `depends_on` on a one-shot passed,
      a job needing docker with no capable worker was refused at once. Over the job's own
      network, a real MySQL and Redis stack: a client reached both by name, wrote and read a
      table, and the network was gone afterwards. `tools/drill_compose.py` shows on a real
      daemon that generated files make labelled resources teardown finds. Not run: a real
      Laravel project.
- [x] M4.2 Teardown on every outcome; root-owned file cleanup through safepath.
      Done 2026-11-04 (0.20.0, cleanup beside the loop 0.21.3): on a real machine, passed,
      failed, cancelled (also during `up --wait`), timed out (exit 124 in 1m01s), failed setup,
      a worker hard kill (also during `up --wait`) followed by a restart, and a clean worker
      restart each left no labelled container, network or volume, no job folder and no unit.
      Containers of a killed worker were removed by label on restart. Root-owned files, a 700
      folder, a 000 file and a symlink to /etc/passwd were cleaned with no sudo. Built images
      removed, base images and build cache kept. A database, a GitHub runner and a foreign
      volume stayed untouched. Not covered: sudden power loss; a Docker daemon that really
      hangs (a stand-in in the tests only).
- [x] M4.3 Browser test support (Playwright dependencies on workers). Done 2026-11-04
      (0.23.0): on a real machine offering `playwright`, a job with `needs: [playwright]` got
      the shared browser folder, ran `playwright install --only-shell chromium`, drove real
      Chromium against a container through `MULEBOX_PORT_...`, and left nothing behind. The
      browser was copied into that folder beforehand to spare a large download, so a job
      fetching one itself has not run.

## M5: More machines
- [x] M5.1 Separate worker install; register, capabilities, warm-up. Built 2026-11-07 (0.73.0):
      `mulebox setup <worker> --worker-of <coordinator>`, a worker key limited to worker requests,
      the cluster limit from every online worker's slots; warm-up is the first job's own (design.md).
      Done 2026-11-07 (0.73.1): a blank Ubuntu container on the build machine, set up from the laptop
      in 44 s, was listed online with 2 slots; of three jobs sent at once beside a real CI job, it
      ran two and the build machine one, all passed. Its key got no shell, no port forward and no
      cancel. No Docker on it, so compose did not run there; the user chose a container over a
      second real machine.
- [x] M5.2 Draining and removing workers; moving the coordinator (documented). Built 2026-11-07
      (0.74.0): `mulebox machine list|drain|resume|remove`, schema 15; moving the coordinator in
      docs/install.md. Done 2026-11-07 (0.74.1): the build machine drained, a job sent then waited
      and `status` said every machine for it was draining, the user saw "draining" on the dashboard,
      and after `resume` the job ran and passed. The stopped drill worker of M5.1 was removed; an
      online one was refused. Then a second drill worker was drained, stopped and removed: its key
      was taken off the coordinator and refused from then on.
      Moving the coordinator is written down, not done.
- [x] M5.3 Workers report CPU and memory; the dashboard shows them per machine. Built 2026-11-07
      (0.75.0): with every claim and heartbeat (schema 16), on the dashboard and in `mulebox machine
      list`. Run 2026-11-07 (0.75.0): a second drill worker running busy jobs reported 70% CPU
      beside the build machine's 73% in `mulebox machine list`, from the same stored readings the
      dashboard shows; it was a container, so its numbers were the build machine's own. Open: the
      readings seen on the dashboard in a browser (Edge through the extension showed an error page).
      2026-11-10: Edge reaches the dashboard again, but the dashboard's own machine shows its live
      sample, so this needs a second worker, and a throwaway one could not be built: the build machine
      could not reach the Ubuntu archive.
      Done 2026-11-13 (1.17.18): with the first real Mac node (macOS 27.2, Apple silicon), a worker of the Linux node, its CPU, memory and network
      moved live on the deployed dashboard in real Edge (9 to 10%, 65 to 66%, 31.8 to 15.2 KB/s).

## M6: Open-source readiness
- [x] M6.1 License: MIT, chosen by the user. (2026-11-04, 0.25.2)
- [x] M6.3 Repository CI for mulebox itself; release process (tag on MAJOR releases). Done 2026-11-05
      (0.52.1): passed on GitHub-hosted machines on Python 3.12 and 3.13; docs/releasing.md.
- [x] M6.5 1.0.0 release (only when the user declares it). Declared by the user 2026-11-11 (1.0.0)
      and tagged `v1.0.0`; how the release went is in PROJECT_LOG.md.
- [x] M6.6 Signed release tags (agreed with the user 2026-11-30): every release tag from the next
      release on is signed with an SSH key (`git tag -s`), the key added on GitHub as a signing key,
      and docs/releasing.md says how. PyPI's trusted-publishing attestations already prove where a
      package came from; a signed tag proves who made the release. Done when: the next release's
      tag shows "Verified" on GitHub and `git tag -v` passes against the allowed signers file.
      Set up 2026-12-01 (1.54.2): the key made by the user, added on GitHub as a signing key,
      signing set in this repository's own git config, .github/allowed_signers, docs/releasing.md.
      Done 2026-12-01 (1.54.5): the tag v1.54.4, made in UTC, passed `git tag -v` against the
      allowed signers file and showed verified on GitHub; the release workflow published 1.54.4 to
      PyPI, and `uv tool install mulebox==1.54.4` in an empty folder ran it.
- [x] M6.7 Problems and their fixes, for agents first (the user's ask, 2026-12-07, after an agent
      could not post feedback and neither it nor the user could tell why). troubleshooting.md
      sorted by task (setup, jobs, the node, remote access, feedback), each entry: what you see,
      in the words an agent would search for; why; the command that confirms it; the fix, and
      whether it needs the user. A generated docs/errors.md with every error code and its fix,
      from error_codes.py, with a test that fails when a code has no entry. The skill points to
      both when something fails with no code, before any work-around, and to feedback when
      nothing fits. From then on, every bug found in real use adds or updates an entry in the
      same commit as its fix (AGENTS.md). Done when: a fresh agent, given a node with a setting
      that blocks one command, finds the cause and the fix from the docs and the skill alone.
      Built 2026-12-09 (1.86.0), with tests: troubleshooting.md by task, errors.md generated from
      error_codes.py (common/error_docs.py), the skill and AGENTS.md pointing to both.
      Tried 2026-12-09 with a fresh agent, the skill and docs only, on three real failures with
      no code of their own (cargo not found on the node, npm ETIMEDOUT over a VPN, compose
      `Host is unreachable`): it found the cause, the confirming command, the fix and that each
      is the user's, for all three; its three notes on what misled it fixed the same day. Open:
      the real run, on a node whose node.toml blocks one command (the user's node, their call).
      First real run 2026-12-09 tested nothing: with `job_path` taken out, cargo was still found,
      as the node's service has `~/.cargo/bin` in its own PATH; and plain `check` gave back the
      pass from before the change (the skill now says `--again` after a change on the node).
      Real run 2026-12-09 on the node, nothing changed there: a throwaway Go project failed with
      `go: command not found` (exit 127), Go being in `/usr/local/go/bin`, which neither
      `job_path` nor the service's PATH named. The fresh agent, with the skill and docs alone,
      found the cause, confirmed it over ssh, gave the fix and left it to the user. Its note, that
      the fix showed a `job_path` the node already had, is in 1.88.0's entry. Done 2026-12-09
      (1.88.0). The failure itself led to M16.7: jobs now find such a tool by themselves.
- [x] M6.8 A release page a person can read (the user's ask, 2026-12-07): binaries.yml writes the
      release's notes with a table of which file is for which machine, in plain words (a Mac
      with Apple silicon, an Intel Mac, Linux on Intel or AMD, Linux on ARM; the Linux files are
      static and run on every distribution), how to check a file (`gh attestation verify`, the
      signed manifest), and that most people install with `uv tool install mulebox` and let
      `mulebox setup` fetch the rest. The file names stay, as setup downloads them by name. A doc
      on building every program from source (`cargo build --release --locked`) and where to
      put each. Packages (.deb, .rpm, an install script) stay in M28.2. Done when: on the next
      release's page a person picks the right file without knowing what a target triple is.
      Built 2026-12-09 (1.87.0), with tests: tools/release_notes.py, binaries.yml's notes job,
      docs/building.md. Released as 1.87.0 the same day: its page has the install line, the
      table of machines and programs, the checks and every change since 1.85.1. Done 2026-12-09 (1.87.1).

## M7: Agents
Order agreed with the user on 2026-11-04.
- [x] M7.1 Agent contract: `mulebox contract`, generated from `.mulebox.yml` and the code's
      own tables, so there is one source. Done 2026-11-04 (0.11.0): run through the real CLI
      in a project, outside one and with the build machine unreachable. Drift tests tie it
      to the real commands and to docs/agents.md.
- [x] M7.2 Installable skill: `skills/mulebox/`, installed once system-wide, so any project
      can say "use the mulebox skill". Built 2026-11-04 (0.11.1). Open: the user installs it
      in another session, and an agent uses it in a real project.
      Done 2026-11-14 (1.17.24): installed in both Claude config folders, and loaded by agents in
      another real project's sessions on 2026-11-07, 11-09 and 11-13.
- [x] M7.3 Agent feedback: `mulebox feedback draft` and `post`, redacted first. 2026-11-09 (0.77.0):
      ten real issues were filed by agents in two projects; from them, drafts carry job ids, stages and
      picked log lines, the scrub keeps public values and names what it refuses, and `mulebox feedback
      guide` holds the procedure (issues #10, #11). Built
      2026-11-04 (0.12.0): a real failed job with fake private output left no project,
      branch, identity, address, password or machine name in its draft; `post` sent the
      reviewed file to a stand-in `gh` and refused a tampered one. Screenshots dropped: they
      cannot be scrubbed. Open: the user sets `feedback_repo`, and one real issue is posted.
      Done 2026-11-14 (1.17.24): `feedback_repo` is set, and issues #1 to #11 were posted through
      `mulebox feedback post`, their scrubbed text in place.
- [x] M7.4 Projects: `mulebox projects`, worked out from the job history. A registry was
      dropped: it would hold nothing beyond `.mulebox.yml` and that history, so it would
      only be a second copy. Done 2026-11-04 (0.13.0): run against a real coordinator.

## M8: Agents at work
From real use by agents on 2026-11-04: an agent sat blocked on `mulebox check` for the whole
job, a missing toolchain showed only after submission, and the error offered no alternative.
Marked `[~]` until checked on a real machine.
- [x] M8.1 A missing toolchain error lists the versions the machine has. Tested 2026-11-04 (0.25.4)
      by unit tests only. Done 2026-11-05 (0.53.1): a real job asked for a node version the machine
      lacks: exit 5, stage `environment`, and the log listed the versions it has.
- [x] M8.2 Short failure summary at the end of a failed job, and `mulebox logs <id> --summary`.
      Tested 2026-11-04 (0.26.0) with unit tests and the fake coordinator. The failed stage comes
      from the job's stage rows since 0.35.0, tested with the real coordinator code. 0.52.2 keeps the failure itself in the summary. Done 2026-11-06 (0.62.2): a real failed
      compose job with a noisy Mongo service, the summary came last and showed the line before the failure.
- [x] M8.3 `mulebox doctor`, read-only: validates `.mulebox.yml`, reports toolchains and
      capabilities per machine, warns on a version difference. Workers report toolchains and version
      with every claim (schema 4). Tested 2026-11-04 (0.27.0) with the fake coordinator and the real
      coordinator code. Done 2026-11-05 (0.53.1): against a real machine, toolchains, capabilities,
      compose refusals and a version difference reported correctly.
- [x] M8.4 `mulebox check --detach` and `mulebox wait <id>`. Detached jobs are skipped by the client
      lease sweep (schema 5). Tested 2026-11-04 (0.28.0) with the real client and coordinator code
      through a local stand-in for ssh: survives lease expiry queued and running, `wait` matches an
      attached run in output, summary and exit code. Run 2026-11-05: a running detached job outlived
      its killed clients and the lease, and a later `wait` gave its result. Done 2026-11-06 (0.62.2): a detached job queued behind another with no
      client left ran, and `wait` gave its failure, summary and exit 7. The 5 min lease expiry itself was
      not waited for while queued; M18.1 saw a queued job outlive its client.
- [x] M8.5 `mulebox events --job <id> --json` and `mulebox status <id>`, on the coordinator's
      `watch` stream and the shared status model, open for later `stage` and `check_in` events.
      Tested 2026-11-04 (0.29.0) with the real coordinator code: position changes, machine, outcome,
      exit code, no log text; with the fake: a dropped stream repeats nothing and keeps the final
      line. Done 2026-11-05 (0.53.1): the Monitor tool followed a real compose job through the queue
      to its end, and `events` on a failed job exited with its code.
- [x] M8.6 While queued, `check` prints its position and suggests `--detach` for a long wait. The
      estimate design.md promised did not exist: there is now a labelled one, how long the job
      usually runs, from its past passed runs, and none of the time in line; design.md says so.
      Tested 2026-11-04 (0.30.0) with the fake coordinator and the real store. Done 2026-11-05
      (0.53.1): in a real queue of over 20 jobs, `check` printed its position, the labelled estimate
      and the `--detach` hint. A job at position 1 behind a long job still gets no suggestion.
- [x] M8.10 `mulebox logs`, `logs --summary` and `wait` say when a job's log has expired, so
      an empty answer is not read as an empty log. Tested 2026-11-04 (0.34.0) with the real
      coordinator code; since 0.35.0 a test removes the log with the real retention code.
      Done 2026-11-06 (0.62.2): `logs`, `logs --summary` and `wait` through the
      real CLI against a copy of the machine's history after the real service cleaned it.
- [x] M8.9 `mulebox doctor` runs the worker's compose policy on the project's files before any
      upload, so an external volume fails at once rather than after the queue. Tested
      2026-11-04 (0.33.0) with unit tests and the fake coordinator, and the steps it copies
      from `docker compose config` (profiles, unused resources, relative paths) were read off
      a local Docker client. Open: a real project's compose files. It does not read `include`
      or `extends` files, or values with variables.
      Done 2026-11-07 (0.72.0): on a real Laravel project's four compose files, `doctor` found nothing to
      refuse, and the worker took the same files in real passing jobs.
- [x] M8.8 A job that could not start exits 5, not 1, so it does not read as a failed check. Tested
      2026-11-04 (0.32.0) with unit tests and the real coordinator code. Done 2026-11-05 (0.53.1): a
      job with a missing toolchain and one with a refused compose file each exited 5, with the
      reason in the summary.
- [x] M8.7 Skill versioning: the skill ships in the package (`skills/mulebox/SKILL.md` links
      to it), `mulebox skill install|update|status` over every Claude config folder, the skill
      states its contract schema, `mulebox doctor` reports it, a test ties the two. Tested
      2026-11-04 (0.31.0) with temporary folders only; the wheel holds SKILL.md. Open: the
      user installs it, and an agent notices a behind skill in a real session (see M7.2).
      2026-11-09 (0.82.0): a text change in 0.77.0 went unnoticed by every session, as only the
      schema was compared; now `mulebox contract` reports any copy that differs, the agent
      updates it itself (the user's choice), and `mulebox setup` updates the laptop's copies.
      Done 2026-11-14 (1.17.24): with one word changed in one installed copy, a fresh agent told only
      to use the mulebox skill on a small project saw the notice from `mulebox contract`, ran
      `mulebox skill update` by itself, and its job passed; both copies read current after.

## M9: Faster and clearer jobs  (done 2026-11-06, 0.62.2)
Worked out from the first real jobs on a slow connection (2026-11-04).
- [x] M9.1 Package caches: `needs: [cache-pnpm]`, `[cache-composer]`, one folder per project,
      mounted by the project's own compose file, external volumes still refused. Built 2026-11-04
      (0.35.0). Run 2026-11-05: pnpm showed `reused 73, downloaded 0` on a second job. Done 2026-11-06 (0.62.2): a job in `composer:2` filled the cache, and a
      second installed with vendor removed and `COMPOSER_DISABLE_NETWORK=1`.
- [x] M9.2 `job_env` reaches compose services. Before, it reached only the `docker compose` process;
      a real container showed no `NODE_OPTIONS`. Built 2026-11-04 (0.35.0). Done 2026-11-05
      (0.53.1): a real pnpm install in a container, over a slow connection, saw the machine's
      `NODE_OPTIONS` with none set in the service.
- [x] M9.3 Services get 65536 open files unless they set their own. Built 2026-11-04 (0.35.0). Done 2026-11-06 (0.62.2): a real
      Mongo 8.2 service reported 65536 and took a write.
- [x] M9.4 Job steps: `job_steps` table with a migration, reported by the worker, read through
      `status` and `common/status.py`, shown by `mulebox status`. The failed stage reaches the
      summary and `events`. The dashboard shows them since 0.50.0. Built 2026-11-04 (0.35.0): a
      compose job on a local Docker daemon. Done 2026-11-05 (0.53.1): under systemd, a compose job
      showed its stages live and all seven at the end, and a failed job's summary named the stage.
- [x] M9.5 Usual duration of a project's job and of each stage, in `status` replies. The one source
      now: the queue estimate of M8.6 reads it too. Built 2026-11-04 (0.35.0), with tests. Done
      2026-11-05 (0.53.1): on real history a slow first run left the median alone, and the queue
      estimate reads the same figure.
- [x] M9.6 Image pull progress collapsed in stored and streamed logs, after redaction, with bytes on
      the stage. Built 2026-11-04 (0.35.0): samples from a real Compose 5.6 pull, and a pull through
      the worker on a local Docker daemon. Done 2026-11-05 (0.53.1): a 10 min pull of a 1.49 GB
      image over the slow link left a 17-line log, with 396 MB on the stage.
- [x] M9.7 Log cleanup: logs go after `log_days` (30), stage rows after `step_days` (365), through
      safepath, from the logs folder only. Built 2026-11-04 (0.35.0), with tests in temporary
      roots. Done 2026-11-06 (0.62.2): the real coordinator service on a copy
      of the machine's store and logs, as rule 7 asks: of 274 jobs, 141 logs and 413 stage rows past short
      limits went, job rows and a stray file stayed, and the real logs did not change.

## M10: Reports from real projects
Fixes from the first real project reports (2026-11-04). Tested with unit tests and the real
coordinator code; none of this has run on a build machine yet.
- [x] M10.1 `env:` entries are read in file order: the order travels beside the sorted JSON
      (`env_order`, schema 7). Done 2026-11-05 (0.53.1): in a real job, an entry built on one that
      sorts after it got its value.
- [x] M10.2 A later `env:` reference fails on the client with exit 2, before upload, in `check`,
      `run`, `contract` and `doctor`; `doctor` warns about names only `job_env` could set. Done
      2026-11-05 (0.53.1): `check`, `run` and `contract` exit 2 with no ssh call, `doctor` exits 2,
      and a `job_env` name warns.
- [x] M10.4 The failure summary is the last thing printed, after container logs and the stale
      warning. Tested with the fake remote and a log holding container logs. Done 2026-11-05
      (0.53.1): in a real failed compose job the summary came last, after the container logs and the
      stale warning.
- [x] M10.5 `mulebox feedback draft` keeps a title's punctuation and cuts a long one at a word.
      A cut at `;` could not be reproduced: the old code cut only at 100 characters, wherever
      that fell. (2026-11-04, 0.36.6)
- [x] M10.6 Docs: hardcoded database addresses and `network_mode: service:...`, Playwright
      `--with-deps` in a project's scripts, `COMPOSE_PROJECT_NAME` in CI scripts, and git-based
      checks that stay local. The contract says the last one too. (2026-11-04, 0.36.7)
- [x] M10.3 The contract's database rule is about shared databases: a job's own compose service
      needs no `${MULEBOX_JOB_SLUG}`. (2026-11-04, 0.36.4)

## M11: Time limits, decided by the user
`timeout_min` as a hard limit is gone; rules in docs/design.md, Time limits, and docs/agents.md, 1a.
Tested with unit tests, the real coordinator code and a local stand-in for ssh. Open on all of
it: a real machine.
- [x] M11.1 Check-ins: `check_in` every `timeout_min` in `events`, a warning in `check` and `wait`,
      activity and watcher in `mulebox status`. Built 2026-11-04 (0.37.0). Done 2026-11-05 (0.53.1):
      with `timeout_min: 1`, a detached job gave a `check_in` each minute in `events` and the same
      warning in `wait`, an attached `check` printed them too, and `status` showed activity and the
      watcher.
- [x] M11.2 (the stop rule was replaced by M18.1; the activity readings stay) Activity: output, plus the job's own CPU and its services' traffic from control groups,
      reported with worker heartbeats. Built 2026-11-04 (0.37.0) on the machine's readings; a real
      drill on 2026-11-05 showed a sleeping job could never be idle that way, so 0.43.0 measures the
      job. 2026-11-05 on a real machine: a sleeping job beside idle Redis containers stopped at 20m
      06s and left nothing; a silent job at 100% of a core ran its 23 minutes. Run 2026-11-05: a
      real MySQL, Postgres and Redis stack read 3.2 to 3.6% of a core, under the 10% line, and its
      idle count kept rising; it was cancelled before its stop. Done 2026-11-06 (0.64.1): a job beside idle real MySQL, Postgres and
      Redis, `timeout_min: 1`, stopped at 2m 05s with exit 76, nothing left behind.
- [-] M11.3 Replaced by M18.1 on 2026-11-06. Unattended jobs: `wait` and `events` count as watching, 15 minutes idle and 24 hours
      total as `[limits]`, queued jobs included, `stopped: unattended`, exit 76, schema 8 with
      an upgrade test. Built 2026-11-04 (0.37.0). Open: a job really stopped on a machine,
      with its containers gone, and the 124 path with a worker still on an older version.
- [-] M11.5 Replaced by M18.1 on 2026-11-06. Warnings to the user: warning icon, `unattended` and time left on the job, its machine
      and the Queue tab in the dashboard. Built 2026-11-04 (0.38.0): seen in headless Chrome on
      a seeded local store. Open: a real job on a real machine, in a real browser, and a phone.
- [-] M11.4 Replaced by M18.1 on 2026-11-06. Warnings to the agent: `unattended` event, `status`, `wait`, stderr of any command from
      the project. Built 2026-11-04 (0.37.0). Run 2026-11-05: seen by an agent on a queued job
      through `status`, `events`, `wait` and stderr. Open: a take-back while running, and a real
      stop.
- [x] M11.6 Restarts on a real machine. Done 2026-11-06 (0.62.3): a restart of both services, then a
      real reboot, each with a job running and a detached job queued: the running job gave `interrupted`
      (exit 75, not replayed), the queued job ran to its own exit 7, and nothing was left behind. Back
      over ssh in 93 s with services up and nobody at the machine; the VPN returned by itself. An upgrade
      with a job running is refused (M17.2). Dropped: workers older than 0.37 and 0.40, as none exist
      and nothing is released. Not covered: sudden power loss.

## M12: Per-job settings
- [x] M12.1 A job in `.mulebox.yml` may be a mapping with `run`, `setup` and `compose: false`; plain
      commands keep the top-level defaults. Built 2026-11-04 (0.39.0), client only, no worker or
      store change. Run 2026-11-05: a job ran with no containers and its own `setup`. Done 2026-11-06 (0.62.2): a passing run with its own `setup`.
- [x] M12.2 `ports:` on a job: a free port for a process of the job, `MULEBOX_PORT_<NAME>`, from the
      pool compose ports use. Built 2026-11-04 (0.40.0). Done 2026-11-05 (0.53.1): a real Vite
      server on its `ports:` port, reached by real Chromium.

## M13: Second reports from real projects
Fixes from the second project tests (2026-11-04).
- [x] M13.1 `mulebox doctor` reads Compose's `!reset` and `!override` tags, so the refusal check
      runs for projects using them; before, it gave up with a warning. Built 2026-11-05 (0.40.7):
      the rules read off Compose 5.6, a test against `docker compose config`, and real `doctor`
      runs on such files, one refused, one clean. Open: a real project's compose files.
      Done 2026-11-07 (0.72.0): a real project's compose files with `!reset` and `!override`, read by
      `doctor`, and the same files accepted by the worker in passing jobs.
- [x] M13.2 Images out of reach on the network: the job counts as never started, exit 5, with the
      reason in the log and the summary. A build that fails or an image that does not exist stays
      a failed job. Built 2026-11-05 (0.40.8): error texts from real pulls on a local Docker daemon,
      and a test through the worker with a stand-in `docker`. Done 2026-11-05 (0.43.0): a real job on
      a build machine with an unreachable registry: exit 5, stage `images`, reason in the summary.
- [x] M13.11 A cache that starts empty says so in the job's log, as that job downloads everything.
      Seeding was left out: a cache is one project's, and the machine's default store is shared.
      Built 2026-11-05 (0.49.0), with tests. Done 2026-11-05 (0.53.1): first jobs with pnpm, npm,
      Composer and pip caches said so in the log, and a second pnpm job did not.
- [x] M13.15 mulebox runs its own tests through itself: `.mulebox.yml` in this repository, and
      `needs: [cache-pip]`. Done 2026-11-05 (0.51.1): the full suite ran on a build machine's Python
      3.12 in parallel, in 24 s, also closing the M1.1 note on running there.
- [x] M13.14 Dashboard: a job's stages as a waterfall, with what is usual as a tick, live while it
      runs. Times only, no percentage: a length from past runs is not progress. (2026-11-05, 0.50.0,
      fixed 0.51.2 and 0.51.3 after the review in real Edge)
- [x] M13.12 Browsers stay in the shared folder: Playwright's cleanup removed them after every job.
      Done 2026-11-05 (0.49.2): on a real machine two Playwright versions stayed side by side, and
      a repeat job took 2 s against 9 min with the download.
- [x] M13.13 A failure summary whose last lines read as a network failure says so, as a hint: the
      job still counts as failed, it ran. Pulls are M13.2. Built 2026-11-05 (0.49.1), with tests.
      Done 2026-11-05 (0.53.1): a real pip install lost its connection; the job counted as failed
      with exit 1 and the summary gave the hint. Other package managers not seen.
- [x] M13.10 Docs: a cold cache and slow connections. (2026-11-05, 0.48.2)
- [x] M13.9 `needs: [cache-npm]`, for npm projects. Built 2026-11-05 (0.48.0), with tests. Done 2026-11-06 (0.62.2): with the project folder
      removed, `npm ci --offline` installed from the cache in 203 ms.
- [x] M13.7 A queued job names the jobs on the machines (`running_ahead`) in `status` and `events`,
      as `waiting_for` is only for a job nothing can run. Done 2026-11-05 (0.46.0): seen in a real
      queue on a build machine.
- [x] M13.6 A check-in and `status` give the job's last output line, redacted, so `command` does
      not hide which step is on. Done 2026-11-05 (0.45.0): seen in a real check-in and `status`.
- [x] M13.5 `mulebox events` has a `stage` event as a job enters each stage. Done 2026-11-05 (0.44.0):
      followed a real compose job on a build machine. Stages shorter than a report can be skipped.
- [x] M13.4 `usual` counts only runs before the job, so `status` on an old job says what was usual
      then, and of two middle runs takes the lower, a length a run really had. (2026-11-05, 0.43.2)
- [x] M13.3 The notice for `env:` entries a job goes without reads for one entry and for more.
      (2026-11-05, 0.40.9)

## M14: Dashboard, from real use
Decided by the user on 2026-11-05: the Jobs box comes before more project adoption.
- [x] M14.12 Design system: [design-system.md](design-system.md) with its tokens and specimen. Three
      proposals (Stable, Signal, Gauge) made by a Fable subagent and reviewed by a second model; the
      user picked Gauge on 2026-11-10 (0.94.0). Its open points are listed there, for M14.10.
- [x] M14.13 A GitHub run's card and row with the three dots, like an agent job's (the user's ask,
      2026-11-10): open its page, open on GitHub, Freeze or Resume and Boost or End boost once it runs,
      Cancel on GitHub (`gh run cancel` on the machine). Built 0.95.0, with tests. Done when: on a real
      CI run in Edge, each item does what it says on the machine and on GitHub. Done 2026-11-11
      (0.100.2): a throwaway run on this repository's runner, in real Edge on the deployed dashboard.
      Waiting behind two drill jobs, its row offered its page, GitHub and cancel, and "Open on GitHub"
      opened the run's address (GitHub showed it only to an account with access). Running, Freeze set
      the runner's unit frozen and the card a snowflake, Resume set it running, Boost gave CPU and IO
      weight 10000 and End boost 50 again; from its page, Cancel on GitHub in two steps cancelled the
      run on GitHub and freed the slot. The branch and run were deleted.
- [x] M14.1 Jobs box redesign, in the design system (M14.12). Three mockups were rejected as flooded
      with data; the top row (CPU, memory, disk, machines) stays. 2026-11-10: of three layouts in Gauge
      the user picked "Monitor on top" (design-system/dashboard-mockup.html), with Memory and Disk of
      equal height, and both meter styles, Gauge and Rainbow, for the viewer to choose, Auto by default; for several
      machines "click a row" and a Machines page (design-system.md).
      Done when: it runs on the real dashboard in Edge. Done 2026-11-10 (0.98.0): on the deployed
      dashboard in real Edge, running and waiting side by side (the user's pick of three, with a second
      model's refinements), a waiting row saying which job holds its branch (0.99.0).
- [x] M14.10 Dashboard front end in React with Vite (the user's choice on 2026-11-10, for a modern UI;
      Next.js was weighed and left out: it would need Node and a second server on every machine).
      Built at release time into static files that the existing aiohttp server serves, so no Node
      on build machines and the same one-command install; the `/api` endpoints and the live event
      stream stay as they are. Components on the design system (M14.12) and its tokens.css, for
      example Radix primitives, done together with M14.1 rather than as a separate rewrite. Costs: a Node
      build in the release and CI, a few hundred KB more in the package, browser-side tests.
      Done when: the dashboard runs from the React build on the real machine in Edge, with every
      view and control of today, and its overhead on the machine measured no higher than now
      (about 0.5% of a core and 50 MB, M2.3). Built 2026-11-10 (0.96.0 other machines' readings,
      0.97.0 the app in web/, served at /, the old page at /classic/), with tests.
      Run 2026-11-10 (0.97.0) in real Edge on the deployed dashboard with drill jobs: move up, Freeze and
      Resume (unit frozen, then running), Boost and End boost (weight 10000, then back), machine pause and
      resume (draining, then online), a two-step cancel of a waiting job, Queue actions opened; two slots
      busy on two branches. Overhead with the React page open: 1.95% of a core and 72 MB over 60 s, against
      2.15% and 72 MB with the classic page in the same conditions; the 0.5% and 50 MB above are from M2.3
      and no longer hold for either. 0.98.0: running and waiting side by side, chart colours (user's picks).
      Done 2026-11-10 (0.99.0): the classic page retired (the user's call), the sign-in page in the design
      system, `/` answering 503 with no build; History with live search and filters 0.100.0, seen on real
      data in Edge. Facts the mockup shows with no API data yet are in the parking lot.
- [x] M14.11 Job minutes (the user's ask, 2026-11-10, with a second opinion from another model):
      how long jobs ran, GitHub runs and mulebox's own, today and since the first job, filtered
      and broken down by kind, project, source and machine. Built 0.92.0: `coordinator/stats.py`,
      the `stats` request, `mulebox stats` and `/api/stats`. The page 0.93.0, design A of three
      the user was shown. Done when: the page runs on the real dashboard in Edge and its numbers match
      `mulebox stats` on the real history. Done 2026-11-10 (0.93.0): in real Edge on the deployed
      dashboard, all time 38h 30m in 1104 runs and today 10h 37m in 221, GitHub alone 8h 40m in 183
      and 2h 17m in 38, as `mulebox stats` gave; both themes; nothing past the edge at 390 px.
- [x] M14.2 Network use per machine on the dashboard, as jobs download a lot, counting Wi-Fi and a
      VPN tunnel once. Built 2026-11-10 (0.84.0): workers report in and out over physical interfaces
      only, shown by `mulebox machine list`. Run on the real machine: a 30 MB download read 849 KiB/s
      while Wi-Fi moved 1205 and the VPN tunnel 1098, so the tunnel was not added again. Done 2026-11-10
      (0.85.0): a `net` line under each machine's meters, the user's pick; in real Edge on the deployed
      dashboard it changed live (657 KB/s in, then 166) and fit at 390 px.
- [x] M14.14 Node settings window (the user's ask, 2026-11-13: "a setting modal per node", so
      the owner decides slots while mulebox keeps suggesting and doing the default). The backend
      is M23.9 and M23.4: `GET|POST /api/machines/<name>/settings` (interfaces-m2.md, Node
      settings). UI mockups made for the user to pick from. Done when: the picked window runs on
      the real dashboard in Edge, shows a node's slots and priority with the suggestion, and a
      change made there reaches the node's node.toml and counts from its next job.
      Built 2026-11-13 (1.16.2): option C, "Suggested and yours", in the React dashboard, with
      component tests; seen in headless Edge on made-up data at 390 and 1440 px in both themes.
      Done 2026-11-13 (1.16.3) on the real node from the dashboard in real Edge: the window showed slots 2, normal and
      the suggestion 2 from 8 cores and 15 GB; set to 3 and saved, it read "3 now" within seconds, node.toml read
      `slots = 3` with the worker not restarted, and three drill jobs on three branches ran at once (0 of 3 free),
      each passing in 25 s; set back to 2 while they ran, it showed "3 now, 2 pending" until the node's next check-in,
      then "2 now", and node.toml read `slots = 2` again. The drill's project home was removed.
- [x] M14.6 Where a job came from and how long it usually takes, on its card: GitHub's mark for a CI
      slot, a laptop and the laptop's system for an agent's job, and "usually 4m" beside the time, never a
      time left (the user's choice on 2026-11-07, over an Apple logo). A CI job's page says GitHub has its
      output and shows no empty log. Done 2026-11-07 (0.69.2): in real Edge on the real dashboard, a job
      from this laptop showed the laptop mark and "macOS", a CI slot GitHub's mark and "CI", each with
      "of usually" beside its timer; the CI page linked to GitHub in a new tab.
- [x] M14.7 A CI job's page shows its steps live and each step's output once the runner writes it, read from
      the runner's own files on the machine (the user's choice on 2026-11-07, knowing the runner writes a step's
      output in 4 KB blocks or at its end). Done 2026-11-07 (0.69.2): a real CI run on the machine's runner,
      followed on the dashboard: every step as it started, a quiet step's 10 lines at its end, a busy step's 300
      lines in pieces and to the last one after the slot was released, no step repeated. A step of a second or
      less can be missed; GitHub has it.
- [x] M14.8 GitHub jobs with their real result: passed, failed or cancelled from the runner's own diary,
      the failed step and GitHub's message, in the Failed and Passed tabs; a mark on every finished
      job's state; a CI card's CPU counts the job's Compose containers. Asked by the user on 2026-11-09,
      after a CI backend test step used all 8 cores while its card read 0.0. Built 2026-11-09 (0.76.0):
      the diary reader agreed with the runner's final result on all 124 real runs on the machine.
      Done when: a real CI run that fails and one that passes show on the deployed dashboard in Edge
      with their marks, the failed step, and a CI card's cores during a container-heavy step.
      Seen 2026-11-09: a real passing CI run with its mark in the Passed tab.
      Done 2026-11-10: two real CI runs' backend test step used about 8 cores in its containers while
      the card read 5.6 to 7.4 cores (sampled from the dashboard's own API each few seconds); a run made
      to fail on purpose on a throwaway branch of this repository showed in Edge in the Failed tab with
      its cross, the failed step and GitHub's message. The branch and its runs were deleted.
- [x] M14.9 Out-of-step strip: a laptop on another mulebox than the build machine, a laptop whose skill
      is out of date (warning, amber), a worker on another mulebox than the coordinator (danger, red),
      each with its fix, above the panels, and a mark with the count in the header. A strip over a toast,
      as the state lasts until fixed (the user's choice). Done 2026-11-09 (0.83.1): in real Edge on the
      deployed dashboard, a stale skill copy showed the warning and the mark after one job and went away
      live after `mulebox skill update`; the danger level was drawn in the page by its own code, as no
      real worker was out of step. 0.83.4: a rounded warning triangle, seen in both themes in real Edge on
      the deployed dashboard (strip drawn by its own code). 0.83.7: the mark had scrolled away with the
      page on narrow layouts; the header is now sticky there. Seen 2026-11-10 at 390 px in real Edge on the
      deployed dashboard: scrolled 344 px down the mark stayed in sight, and its click put the strip 8 px
      below the header and focused it (strip drawn by its own code; the real one had been seen that
      morning, with the laptop on 0.83.6 and the machine on 0.83.5).
- [x] M14.3 Steer jobs and machines (the user's ask, 2026-11-10: full control, no sign-in, a LAN tool):
      pause or freeze, resume, move in line (front, up, down, end), boost, cancel, from the CLI, a
      job's page, a dots menu on every card and arrows on every waiting row; pause or resume a
      machine; a header menu for all machines and all jobs at once. Built 0.86.0 to 0.88.1. Seen
      2026-11-10 in real Edge on the deployed dashboard: the menus open on real cards, and Freeze
      froze a real job on the machine (systemd freezer, its output stopped). Done 2026-11-10 (0.90.2),
      in real Edge on the deployed dashboard with drill jobs while the real projects were paused
      (`mulebox project pause`): up, down and to the front reordered the real line; Freeze and Resume
      from a card's menu set the job's unit frozen and running; Boost gave it CPU and IO weight
      10000; Queue actions paused and resumed the machine (draining, then busy), froze both running
      jobs and resumed them; the icons for frozen, boosted and paused showed on cards and rows.
      0.91.0 (the user's ask): a GitHub run's waiting slot moves in line too, and both kinds follow
      one order. Seen 2026-11-10 (0.93.2) in real Edge on the deployed dashboard: with both slots
      held by drill jobs, a real CI run's waiting slot sat at #2 behind a drill job; its up arrow
      put it at #1, and when a slot came free it started ahead of the job that had queued first.

- [x] M14.15 Queue order settings on the dashboard (the user's ask, 2026-11-13): the order rules of
      M23.3 and M24.4 (project levels, branch levels, GitHub runs' level, aging, fair turns, shortest
      first) shown and set from the page, and each waiting row's `place_reason`, on
      `GET|POST /api/queue/rules` (interfaces-m2.md). Mockups to pick from first. Done when: a rule set
      on the deployed dashboard in Edge reorders a real line and the rows say why.
      Built 2026-11-13 (1.17.2): option A of the mockup, an Order button on the line, with the rules'
      precedence shown, workflow levels, Save and Reset, read-only with the controls off; component
      tests, and seen with stand-in data at 390 and 1440 px in both themes in headless Chrome.
      1.17.4, from Sol's review: no edit lost to a save, another viewer's change kept, answers in
      order, a read every 5 s while open, and one panel that stays open when its lane goes.
      Done 2026-11-13 (1.17.4) on the deployed dashboard in the browser at 544 px: with two drill
      projects of two jobs each and both slots busy, one project set to High in the panel and saved
      (Unsaved, then "Saved"); its two jobs moved ahead, their rows saying "ahead: project high",
      the other's "in order of arrival". The rules were reset to the defaults and the drill removed.
      Found there and fixed 1.17.6: after Save the focus dropped to the page, so Escape did nothing.
- [x] M14.16 Holds on the dashboard (the user's ask, 2026-12-01; the hold itself is M23.10): a
      waiting or held node shows the hold, its holder, how much it takes and when it ends, with
      release from the page. Mockups to pick from first. Done when: on the deployed dashboard in
      Edge, a real hold shows waiting and then held, and Release from the page frees the node.
      Mockups 2026-12-01 (1.53.1), design-system/holds/: the user picked A (a row while it waits,
      a card once held, Release in its three dots) with B's hatched slots in the Machines box.
      Built 2026-12-01 (1.54.0), with component and API tests, seen on stand-in data in headless
      Chrome at 1440 and 400 px in both themes.
      Done 2026-12-01 (1.54.1) on the deployed dashboard in the browser: a one-slot hold from the
      dev machine waited as a row, then showed as a card beside a running job with "1 slot held";
      Release in its menu asked first ("Keep hold", "Release now"), freed the slot, and the
      waiting `mulebox hold` ended "let go". Found there and fixed 1.54.1: the card named the
      holder "hold", as the client sent no name.
- [x] M14.17 Kept files on the dashboard (the user's ask, 2026-12-01; the files are M24.3): a job
      that kept files shows them on its page, with a download, and what was left out. Mockups to
      pick from first. Done when: on the deployed dashboard in Edge, a real job's kept files
      download from its page and match what `mulebox fetch` brings.
      Mockups 2026-12-01 (1.53.1), design-system/files/: the user picked B's Files panel, one row per
      `keep:` entry, with A's paperclip and count on finished rows.
      Built 2026-12-01 (1.54.0), with component and API tests, seen on stand-in data in headless
      Chrome at 1440 and 400 px in both themes.
      Done 2026-12-01 (1.54.1) on the deployed dashboard in the browser: a throwaway job keeping
      `report/` and `missing/` showed its Files panel, "3 kept, 2.1 KB", `missing/` with "it
      matches nothing", the expiry and Download all; the route's pack held the same three files
      `mulebox fetch` brought (compared with diff). The project was reset.
- [x] M14.18 Logo and tab icon (the user's ask, 2026-12-01): four marks made by Fable
      (design-system/logo/); the user picked C, Shoe gauge, as the default and kept all four as
      choices, with a Logo page like the mockups to pick one per browser. Built 2026-12-01
      (1.57.0): the mark in the header, tab icons and 180 px PNGs per mark, the Logo page,
      component tests. Done when: the picked mark shows in the header and the tab of the
      deployed dashboard in a real browser, and a pick on the Logo page changes both.
      Done 2026-12-01 (1.57.2): on the deployed dashboard every mark drew in Chrome, and the user
      saw the picked marks on the tab on the dev machine and on the node's own browser. Found
      there: 1.57.0's SVG icons were not well-formed XML (1.57.1), and a browser kept its failed
      icons until its cache was cleared (1.57.2 puts the release in their address).
      1.58.0 (the user's ask, 2026-12-02): the Logo page is a window over the page in view.

- [x] M14.20 Pauses say who and why (the user's ask, 2026-12-06, put first): an agent stopped
      the whole node to upgrade it and the owner saw nothing. Every pause (a drain of every node
      for an upgrade, an upgrade in line, a hold, a draining node, a paused project or job) keeps
      who (the agent and its session, found from its own environment; the dev machine; the
      project), why (`--reason`, required for an agent) and its end; a waiting job's reason,
      `project paused`, `machine list` and the dashboard show them, whole-node stops first. The
      dashboard: Fable's pick of design-system/pauses/, the owner's choice (a strip on every page,
      B's full sentence on waiting rows), and Resume from the page for a project too. Built
      2026-12-06 (1.64.0), with tests (design.md, Pauses say who and why). Done when: on the
      deployed dashboard in Edge, a pause made by an agent shows in the strip with its agent,
      session, dev machine and reason while nothing waits, a job sent then names it, and Resume
      from the page lifts it.
      Done 2026-12-06 (1.65.1) on the deployed dashboard in the browser: an agent's pause of a
      throwaway project showed in the strip with Claude Code, its session, the dev machine, the
      folder, the reason and its end; jobs sent then named it in `mulebox queue`; a queued upgrade
      showed as "setup by Claude Code (session ...)" with "upgrade to 1.65.1"; Resume, asked twice,
      lifted the pause and the strip went. Found there and fixed 1.65.1: the live stream sent no
      pauses, so the strip never showed.

- [x] M14.4 The live job page tells a quiet job from a dead page. Reported 2026-11-06 from a real project
      whose gate prints nothing until it ends. Done 2026-11-06 (0.65.0): in real Edge beside a real job, it
      showed quiet for 45 s with 6.8 cores busy, and a stream cut with no error reopened at its offset in 30 s.
- [x] M14.5 A job's page says how it went, with an icon and a word, goes back to the queue when a
      watched job ends, and tells runs of one job apart. Done 2026-11-06 (0.66.0): in real Edge a real job
      ended and the page went to the queue, which showed the next job; scrolled up in a log, it stayed;
      passed, failed and running each showed their icon and word.
- [x] M14.22 Progress for CI runs (the owner's ask, 2026-12-08): a GitHub job holding a mulebox
      slot gets progress as an agent job does, by its steps: the steps done and the time in the
      current one against the usual length of each step over 3 passed runs of that repository
      and job, else the steps done of those the job lists, else none; always an estimate, on its
      card, at the top of its page's Steps panel, and in `status --json`. Done when: a CI run on
      the real node shows a moving progress on its card and page after 3 passed runs.
      Built 2026-12-08, with tests (design.md, Progress, CI runs): the worker sends the steps
      from the runner's diary, kept in `ci_steps` (schema 39) apart from mulebox's stages.
      Done 2026-12-08 (1.82.2): on the real node, a project's CI run after 3 passed runs read about 17, 22, 27, 32 and 36% through its long check step (step 13 of 19, against each step's usual length over 4 runs), on its card beside an agent job's. The first run, by count, found the runner's own steps counted against the list (fixed 1.82.1).
- [x] M14.21 Progress a job can show (the user's ask, 2026-12-07: the time a job usually takes says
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
      Built 2026-12-08 (1.80.0), with tests (design.md, Progress): the worker's reading of the
      output in the heartbeat's activity, the figure from the coordinator in `status`, check-ins,
      `progress` events and `--json`, contract 32 and the skill. Dashboard built
      2026-12-08 (1.81.0) from the owner's pick (docs/design-system/progress/combined.html, option
      3): a Progress row on cards, steps above one bar with stage times on the job's page, and the
      whole job's share. Done 2026-12-08 (1.83.1) on the real node, in the CLI and on the dashboard: a pytest gate by
      its counter; a build with no counter by stages, 3% to 99%; and cargo test, once Rust was put
      on the node (with node.toml `job_path`, 1.83.0): its first run counted against the tests
      announced so far (94%, 99%, "more may follow"), the next against the 147 of its last pass
      (5% to 68% and on, seen live on the job's page).

- [x] M14.19 A fresh start each day (the user's ask, 2026-12-06): the first time the coordinator's
      node is switched on in a day, the finished jobs in the Jobs box and `mulebox queue` start
      empty; a later boot the same day keeps the day's, a node up since before midnight keeps the
      last 20 (design.md, A fresh start each day). Built 2026-12-06 (1.60.0), with tests. Done
      when: on the deployed dashboard and through `mulebox queue`, after the node's first boot of
      a day, yesterday's jobs are gone from Recent, Passed and Failed and stay in History, and a
      job that finishes then shows.
      Done 2026-12-13 (1.119.3): after the node's first boot of the day (the power back from a
      cut), `mulebox queue` and the dashboard showed only jobs finished since local midnight
      (`fresh_since`), none from the day before, while `mulebox history` still listed them; jobs
      that finished after the boot showed.

## M15: Managed environments
- [x] M15.1 A job declares what it needs; mulebox builds the environment, reuses it until the
      project, lockfile, toolchain or image changes, and reports its failures apart from code
      failures. Built in the job's own image, with network retries, without holding a build slot.
      Open question: secrets for private registries. Done 2026-11-06 (0.64.1): `install:`,
      a stage of its own, run in the job's image. On a real compose project with a committed lock, the
      next job skipped it, a changed compose file ran it, a bad manifest exited 5 with the reason, and a
      lost connection was tried again and recovered. Holding no slot was dropped: it would run more than
      `slots` allows, with the job's containers up (design.md). Secrets for private registries stay
      what they are today: `env:` and the machine's `[job_env]`.
- [x] M15.2 Run pnpm's pre-run dependency check once in the environment stage and turn it off for the
      job's commands, in containers too, as it can trigger a long silent install. Done 2026-11-06 (0.64.1): with
      `verifyDepsBeforeRun: install` set in a project, a job removed `node_modules` and `pnpm run` installed
      nothing, while the same job with the check forced on did. Seen set inside a compose service too. It
      needs an `install` or `setup`, or nothing has settled the packages.

## M16: Smaller ideas from real use
- [x] M16.1 `mulebox warm`: prepare a project's caches and images ahead of a job. Done 2026-11-06 (0.64.1): `mulebox warm`
      ran a real compose project up to its command, and does not count as a run of the job.
- [x] M16.3 Deploy when idle: an upgrade waits until no job is running. Done 2026-11-06 (0.64.1): `mulebox setup pc
      --when-idle` with a job running: the job finished and passed, a job queued meanwhile said why it
      waited and ran after, and the upgrade passed. CI runs wait too (tests).
- [-] M16.4 Reuse a passed result: moved to M18.3, the user wants it now.
- [x] M16.5 An upgrade as an entry in the waiting list (the user's idea, 2026-11-10): sent from the
      laptop and left, it waits its turn like a job, shown in the queue and on the dashboard, then
      applies once the machine's slots are all free, and the line goes on after it. Next in line by
      default (the user: "dont start a new job till update is done"), `--behind` after the jobs
      already waiting. Built 2026-11-10 (0.89.0): `mulebox setup <machine> --queued`, schema
      unchanged, with tests. Done 2026-11-10 (0.89.0): on the real machine the laptop was free in
      1.3 s; with a job running, the upgrade waited at #1 and a job sent after it waited with a slot
      free; when the job ended it installed in 14 s with the installer's output as its log, and a
      real job and a CI run started right after. No bundle or unit was left.
- [x] M16.6 A restart that waits for running jobs (the user's ask, 2026-12-07, waiting by hand
      for a job before restarting the coordinator): `mulebox service restart --when-idle`, like
      `setup --when-idle` (M16.3, M16.5): an entry in the waiting list and a notice on the
      dashboard ("restart waiting for 1 job"), new jobs held, the restart once the running ones
      end, then the queue goes on. The docs say what a plain restart does to a running job.
      Done when: on the real node, a restart asked with a job running waits for it, shows on
      the dashboard and in `mulebox queue`, and the queued job then runs.
      Built 2026-12-09 (1.85.0), with tests: the restart is an upgrade row with `job` "restart"
      (coordinator/upgrades.py), so it holds the line the same way; services/restart_wait.py puts
      it in line, starts a waiter apart that restarts the services on its turn, and follows it
      (`look`, which a worker's key may send); the dashboard's pauses strip says "A restart of
      <node> waits for N jobs". install.md, Restarting the services.
      Done 2026-12-09 (1.85.0 on the real node, busy with two real jobs and six waiting): `mulebox
      service restart --when-idle --detach worker` went first in line; `mulebox queue` and the
      dashboard's strip ("A restart of build-1 waits for 2 jobs") said why; when both jobs
      ended (both passed, neither interrupted) it restarted the worker ("restarted worker:
      running") and the two jobs behind it started at once; no waiter unit was left. 1.85.1 gives
      a restart under way a 5-minute lease in place of an upgrade's 30, from a review.

- [x] M16.7 Jobs find every tool the owner has (the user's ask, 2026-12-09, after a Go job failed
      with `command not found` though Go was installed): the worker reads its user's interactive
      login shell's PATH and the usual tool folders, and reports the tools found; `doctor` warns
      of a command's tool no node has (design.md, Tools on the node). Done when: on the real
      node, with no `job_path` change, a Go project's check passes, and doctor warns of a tool
      the node lacks before any job.
      Built 2026-12-09 (1.88.0), with tests: worker/tool_path.py, common/job_tools.py,
      client/doctor_tools.py, `workers.commands` (store schema 40). Released as 1.88.0 the same
      day and the node upgraded: the Go project that had failed with exit 127 passed (`ok
      example.com/trialgo`) with `job_path` still only `["~/.cargo/bin"]`, Go found through
      `~/.bashrc`; doctor on a project running `zig build test && go vet ./...` warned of `zig`,
      which the node lacks, and not of `go`. Done 2026-12-09 (1.88.1).

- [x] M16.8 More managed toolchains (the user's ask, 2026-12-09): Go, Python with uv, bun and
      others installed by mulebox, pinned per project under `toolchain:` as node and pnpm are,
      so an agent adds a language with no sudo and no user step. Done when: a project pinning
      a Go version the node lacks passes its first check, the install said in its log.
      Go built 2026-12-09 (1.89.0), with tests: worker/toolchain_go.py (dl.google.com, its
      SHA-256), `GOTOOLCHAIN=local`, init pins go.mod's version, the need `toolchain-go`
      (common/toolchain_names.py); a real Go 1.22.5 installed by it on the Mac and ran. Released
      as 1.89.0 and run on the node: a project pinning Go 1.22.5, which the node lacked, passed its
      first check, its log saying "installing go 1.22.5 on this machine", the test printing
      go1.22.5 (the node's own is 1.26.1). Python with uv built (1.90.0), with tests: a real uv
      0.13.13 and Python 3.12.8 installed by it on the Mac, a venv made and pip run from it.
      bun built (1.91.0), with tests: worker/toolchain_bun.py, archive.extract_zip; a real bun
      1.4.5 installed by it on the Mac, bun and bunx run. Released as 1.91.0 and run on the node: a
      project pinning Python 3.12.8 and uv 0.13.13 (the node's own Python is 3.12.3) passed its
      first check, its log saying "installing uv 0.13.13, python 3.12.8", its venv and pip made
      from that Python and its test asserting 3.12.8; a bun project pinning 1.4.5, on a node
      with no bun, passed, its log saying "installing bun 1.4.5" and its test printing bun 1.4.5.
      The toolchains stay in the node's cache for later jobs (go 253 MB, uv 44 MB, python 83 MB,
      bun 103 MB): mulebox has no command to remove one yet. Done 2026-12-09 (1.91.1).
- [x] M16.9 One boost per node among running jobs (the user's decisions, 2026-12-09). Today any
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
      the owner boosted a waiting CI run, and mulebox's own boosted CI run started 3 s
      after it, two boosts running on the node: a GitHub run's grant never asked whether a
      boosted job ran there. Fixed 1.109.8. Open: a running GitHub run boosted by the owner while
      another job runs.
      Done 2026-12-17 (1.145.0) on the real node: with an agent job boosted, a GitHub run waited
      until it ended (a boosted job running took no other); then, with both running, the owner's
      boost of the run from the dashboard answered `boost_taken_from` naming the agent job, and
      `mulebox queue` showed only the run boosted, its slice at the top weight and the job's
      yielding.
- [x] M16.10 A runner's workspace given back after every run (from a project's agent, 2026-12-10).
      Seen on the real node: a GitHub run cancelled on GitHub (the runner's log: "Job cancellation
      request received") left files its compose containers wrote as root in the runner's
      `_work` checkout, as the workflow's own last step, which removes them, never ran; every later
      run of that runner then failed at checkout with EACCES until the owner deleted them with
      sudo. Fix: after every runner job, whatever its result, and before one starts, mulebox finds
      files under the runner's workspace the runner user does not own and gives them back through
      a throwaway container (no sudo), saying what it repaired in the run's log; a cancelled run
      says "cancelled on GitHub" in `mulebox status` (today `cancelled_by` is empty); cancelling a
      waiting job says it never started, in place of "(state finished)"; a troubleshooting entry.
      Found by the project's agent: the cancel was GitHub's `timeout-minutes`, whose clock starts
      when the runner accepts the job, so the 21 minutes it waited in mulebox's queue counted; and
      its own clean-up step ran while the cancelled tests still wrote in their containers. So the
      files are given back only after the run's containers are gone, and again before the next
      run; a run cancelled on GitHub says in `mulebox status` how long of it waited in mulebox's
      queue ("cancelled on GitHub after 30m, 21m of it waiting here"); the troubleshooting entry
      says to set `timeout-minutes` with the queue in mind.
      Done when: on the real node, a run whose containers write root-owned files into the
      checkout is cancelled on GitHub, and the next run of that runner checks out and passes with
      no one using sudo; its status names the time it waited.
      Built 2026-12-10, with tests (design.md, GitHub Actions; runners/workspace_repair.py): both
      job hooks, the completed one before it releases the slot, the started one once granted,
      remove the containers the run started from the runner's `_work` (run_window.py), then
      give its foreign files back through reclaim.py's helper, saying so in the run's log; `mulebox
      status` says
      "cancelled on GitHub after 30m 00s, 21m 00s of it waiting here" (`cancelled_by`,
      `waited_s`); `mulebox cancel` on a waiting job says it never started. Sol's second review
      fixed 2026-12-10, with tests: a run's containers by their own environment first, the run's
      window from its slot's grant, a crashed run closed at its diary's last write (later ones
      doubtful, kept and named), runs kept until their containers are proven gone, one deadline
      for the started hook, a helper not proven gone fails the started hook, the late log's
      minute from the release. Sol's third review fixed the same day: each container asked alone
      (one that cannot answer doubtful), no run dropped unproven, removal judged by the whole new
      listing, a helper's name recorded before it starts (only a named one not proven gone fails
      the started hook; Docker down with none named is a warning), the failed started hook releases
      its slot, no docker call once the deadline passed. Run 2026-12-10 (1.106.0) on the real node
      with a private throwaway repository: a run whose compose container wrote root-owned files
      into the checkout was cancelled by GitHub's limit; its containers were gone and its files
      given back with no sudo, `status` said "cancelled on GitHub after 1m 57s", and the next run
      checked out and passed. Open: the wait in `status`, seen with a run that waited in the line.
      Done 2026-12-12 (1.109.3): on the real node with the drill repository, a run that waited 24 s
      in a full line was cancelled by its 2-minute limit; `mulebox status` said "cancelled on GitHub
      after 1m 40s, 24s of it waiting here for a build slot", the next run checked out and passed
      with no sudo, and cancelling a waiting job said "it never started". The roughly 20 s between
      GitHub starting a run's clock and the hook reserving its place are not counted in either
      figure.
- [x] M16.15 A run cancelled on GitHub while it waits stays first in line (found in a drill,
      2026-12-12, 1.109.3). A drill run cancelled by GitHub at 07:59:39 kept its waiting row;
      the same runner took the next run of its repository at once, and supervision
      (runners/supervise.py) holds a reservation alive while the runner's `Runner.Worker` lives,
      not while that job does. With both slots free, nothing behind the dead row started: real
      jobs of two projects waited about 8 minutes, until the runner went idle and the row was
      released as `interrupted`. Fix: a reservation is that job's, not the runner's: the
      started hook gives up a waiting reservation the runner's folder still names from an
      earlier job, supervision drops a reservation its runner's folder no longer names, and a
      waiting GitHub row whose hook has stopped asking never holds back the jobs behind it; a
      troubleshooting entry. Done when: on the real node, a drill run cancelled on GitHub while
      it waits leaves the line within a minute, also when the runner takes the next run at once,
      and jobs behind it start.
      Built 2026-12-12 (1.109.5), with tests and two reviews by Sol (interfaces-m3.md;
      runners/cancel_watch.py, hook_leave.py; troubleshooting.md): the waiting hook reads GitHub's
      cancel in its job's own diary and releases as cancelled (`hook.cancelled`), the next job's
      hook ends a reservation the last one left. Seen on the real node 2026-12-12 (1.109.5): a
      drill run cancelled on GitHub while it waited left the line 6 s later as cancelled. Found
      there: the hook's script then killed the job's process, so GitHub finished the run and gave
      the runner its next run only after its 5-minute cancel timeout; fixed 1.109.7 (the job let
      end, the hook scripts rewritten at the worker's start). Open: the done-when on 1.109.7,
      with the runner taking the next run at once and a job behind it.
      Done 2026-12-12 (1.109.8) on the real node with the line full: a drill run cancelled on
      GitHub while it waited left the line 11 s later; GitHub finished it 26 s after the cancel,
      and the runner took the next run of its repository at once, that run waiting in the line
      40 s after the cancel. With the row gone nothing behind it is held.
- [x] M16.11 Order modes for the line (the user's ask, 2026-12-10). Seen on the real node: tiny
      jobs, mostly GitHub CI (a scan of 5 s), wait minutes to hours behind long ones, and as
      GitHub's `timeout-minutes` counts the wait in mulebox's line, a crowded line gets runs
      cancelled (M16.10). The line is ordered by arrival by default; `shortest_first` only breaks
      ties. Asked: modes to pick from, such as arrival (today's) and smart (smaller, faster jobs
      first), maybe others; Fable's and Sol's opinions first, then the user's decision, then a
      design note (starvation, jobs with no history, the reason line). With it a redesign of the
      line order's UI, with M33.2 (the Order window): the mode, its settings and why each job
      goes where it does, mockups to pick from first.
      Decided 2026-12-10, after Fable's and Sol's opinions: no second ordering engine; three
      choices over today's rules, Arrival (today's, still the default for a new install), Quick
      jobs first (this node), Custom (the switches as now). Quick jobs first adds a quick lane: a
      job with at least 3 past runs whose longest recent run is under the limit (60 s), never one
      with no history; it passes a long job once, then the long job has the next turn; aging
      stays. And beside, not only ahead (the user's pick): one extra small place per node, for
      one quick job at a time, so a 5 s scan does not wait behind full slots; checked against
      real use on the node before it is any default. Reasons in words ("quick lane: usually 5s"),
      no scores. GitHub's own time limit: M16.12. Done when: on the real node, under the
      mode the user picked, a short CI job waiting behind long ones starts ahead of them, the
      dashboard in Edge and `mulebox queue` say why, and a long job still starts within its
      bound.
      Built 2026-12-10, with tests (backend and CLI; design.md, Order modes and the quick lane):
      `mode` arrival, quick or custom over the rules (line_rules.py, stored apart for older
      coordinators), the quick lane (quick_lane.py, a long job passed once), the quick place
      (quick_place.py, for GitHub runs by their grant and agent jobs by a worker that knows it),
      reasons in words, `mulebox queue rules --mode`. The Order window's UI waits for M33.2.
      The UI built 2026-12-11 with M33.2, with tests: the choice in the Order window, the
      reasons on a waiting row, the job in the quick place and the place on its machine. Open:
      the done-when.
      Seen 2026-12-12 (1.109.3) on the real node under the owner's Custom mode (quick lane and
      quick place on): a quick drill job went ahead of a slow one ("quick lane: usually 3s") and
      the slow one started right after; a quick job on a third branch ran in the quick place
      beside two full slots. Open: the same with a short CI job, stopped by M16.15.
      Done 2026-12-12 (1.109.8) on the real node under the owner's Custom mode, with 2 jobs
      running and 10 waiting, no boost: a short CI run of the drill repository waited as
      "quick lane: usually 4s" in `mulebox queue` and "quick lane: usually 4s, runs beside
      others" on the dashboard in Edge, then started at once in the quick place ("0 of 2 slots
      free, quick place busy") ahead of the 10, and passed in 4 s.
- [x] M16.16 How many boosts run at once, the owner's to set (the user's ask, 2026-12-12): a
      node setting from 1 (today's rule, M16.9) up to the node's slots, so a node of 4 slots may
      run 1 to 4 boosted jobs side by side. In node settings on the dashboard and `mulebox machine
      config`; the boost that takes over another (`boost_taken_from`) applies only past the limit,
      and waiting boosted jobs start while running boosts are under it. To decide in the design:
      the default (1), how boosted jobs share CPU between themselves (equal weights today), and
      what a GitHub run counts. Done when: on the real node set to 2, two boosted jobs run side
      by side, a third waits, and set back to 1 the second boost takes over the first.
      Built 2026-12-13 (1.117.0), with tests (design.md, Queue): coordinator/boosts.py, the
      setting through node.toml, the worker's report and node settings, `--boosts`, the panel
      (seen against the dev server in Chrome). Decided: 1 by default, equal weights between
      boosts, a GitHub run one boost.
      Run 2026-12-13 (1.120.2) on the real node: set to 2, two boosted CPU-bound drill jobs ran
      side by side and a third boosted job waited; set back to 1, boosting another running job
      took the boost over, the answer naming the job that lost it. Drill jobs removed, the node
      back at 1.
- [x] M16.12 A GitHub run's clock starts when there is room (Sol's idea, the user's yes,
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
      Seen 2026-12-16 (1.137.1) on the node: the drill runner in `once`, a quick run waited in
      GitHub's queue ("its time limit does not count this wait") for 30 s, `run.sh --once` took it
      when the line had room, it passed in 12 s and the unit stopped; the runner back in `listen`.
      Open: the done-when, at a quiet time (the owner, 2026-12-16), as it holds the node about 35
      minutes.
      Done 2026-12-16 (1.138.1 on the node): the drill runner in `once`, the node held 33 minutes,
      a run of `timeout-minutes: 30` sent at 18:10:21 waited in GitHub's queue, started at 18:44:24
      when the hold ended and passed at 18:45:02, 34 minutes after it was sent; the runner back in
      `listen` and the drill workflow removed after.
- [x] M16.14 A boost that seems to do nothing (the user, 2026-12-11). A GitHub run of
      example-app was boosted from the dashboard at 01:35 near its end, in its last step;
      its card showed 0.4 cores while a shop agent job beside it used 5.8. Both were running and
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
      not short of CPU. Done when (made relative by the owner 2026-12-17: design.md, A boost
      that reaches every part of a job, Done when): on the real node, of two CPU-bound jobs the boosted one gets
      most of the cores, a GitHub run included, and the card says why a boosted job uses little.
      Drilled 2026-12-16 (1.137.1) on the real node: a GitHub run burning every core on the host,
      boosted from the dashboard, got 2.7 then 2.3 cores while an unboosted isolated job burning
      every core in its container got 3.8 then 4.9 of 8. Read on the node: Docker's systemd driver
      puts containers in system.slice, the runner and job units are in user.slice, both weigh 100,
      so a boost never crosses them. Also: the container job read 6.0 cores of a machine at 7.8
      with nothing else running (container CPU undercounted). Decided the same day (the owner,
      Astra's pick B): a small root service installed once by setup puts each job (its host
      processes, runner and containers) in a slice of its own under mulebox.slice, and a boost
      raises that slice; Linux only, opt-in. Design note written 2026-12-16 (design.md, A boost
      that reaches every part of a job), after two reviews by Astra, then Fable's and Astra's
      opinions on its size; the owner decided a reduced build the same day. Step 1 built (1.139.0):
      the node's CPU split by top group, a job's wait for a core (`cpu_waiting_pct`), the card's
      "Boosted, using what it asks"; Astra's review fixed. Step 2 (the root service,
      crates/mulebox-slices) built, Astra's security review fixed; its tests and pedantic clippy
      passed on Linux 2026-12-17 (1.140.0), in a throwaway container on the node. Step 3 (install
      and upgrade: `mulebox setup <host> --slices`, `machine slices`, the settings, the upgrader's
      second program) built 2026-12-17 (1.141.0), its script tried as root in an Ubuntu container
      with systemd. Step 4 (agent jobs in their slices, boost, sweep, `boost_reach`, the worker's
      `slices` report) built 2026-12-17 (1.142.0). Steps 5 (GitHub runs: listening runners, `jit` and
      `once` rounds and isolated places in slices, the layout switched while idle) and 6 (docs,
      troubleshooting, the skill) built 2026-12-17 (1.143.0). Installed on the real node
      2026-12-17 (1.144.0, the owner's sudo line), slices on: jobs, Compose services and the
      listening runners each in a slice of their own; drill 6 passed (as `nobody`, a job unit's
      `Environment=` empty). Drill 1 found weights alone too weak (the boosted job 1.9 to 3.4
      times the other's cores), so the service makes the others yield during a boost (1.145.0).
      Drilled on 1.145.0 the same day (design.md, A boost that reaches every part of a job, Done
      when): 1, 3, 4, 5, 6 and 7 passed, step 1's "Boosted, using what it asks" seen in Edge and
      `status`. 2 failed: a boosted job that starts a short process on every turn got less than a
      yielding job of busy loops (3.0 against 3.5 for a GitHub run, 2.7 against 3.8 for agent
      jobs), waiting for a core over 40% of the time. The owner chose to cap the others to one
      core while the boosted one waits; built 1.146.0, with tests (the service decides from the
      kernel's pressure, no worker change). Drilled on 1.146.0: 2 passed (a run boosted by the
      owner 5.1 to 5.4 cores against 1.0 for an isolated job), 3 passed again (the cap lifted
      17 s after the boosted job went quiet).
      Drilled 2026-12-19 on 1.147.1: a run on a `jit` runner, boosted by the owner from the
      dashboard, burning every core in its slot, got 5.5 then 6.3 cores against 1.5 then 0.5 for
      an isolated job of busy loops capped to one core. Found there and fixed 1.147.3: a `jit`
      round in a slot never said it had ended (its unit is not restarted), so its folder, slot
      and grant stayed.
- [x] M16.18 A light place beside the slots (the owner's ask, 2026-12-22; after M27.11). Some jobs
      hold a slot for minutes and use almost no cores (shell tests, a script that waits), so others
      wait while the node idles. A node gets one light place beside its slots, as the quick place
      is for jobs of seconds; the two stay apart, or an 8-minute light job would shut the quick
      ones out. Asked of Fable and Astra; decided with both: off until the owner turns it on per
      node; the owner names the jobs, mulebox checks every run (the last 5 passed runs each under
      1 core and 1 GB, wholly measured) and gives a job a slot again when they say otherwise;
      agent jobs on Linux nodes with job slices only, no GitHub runs; in every order mode; not on
      a held node, beside a boost at the limit, while room is kept for a big job, or without
      memory left. A light job that turns heavy is never stopped: it counts as a slot from then on.
      Picked 2026-12-22 (the owner) from design-system/m16/light-place.html, all Fable's: 1 A, a
      "Beside the slots" shelf under the cards; 2 and 5 as drawn; 3, an icon box for each place
      (`rabbit`, `feather`), and the slots too as `cpu` boxes of the same size (the owner's
      change); 4, a Light jobs list in Settings with the jobs that would fit.
      Changed 2026-12-24 (the owner), after the node's history was replayed: with every 10 s under
      1 core no real job was light, while runs of 7 to 25 minutes averaging 0.04 to 0.7 cores held a
      slot with others waiting (the largest a project's GitHub CI: 15 of its 18 runs over a minute in
      45 h averaged under 1 core). So a job is light when its last 5 passed runs, each wholly
      measured, averaged under 1 core each, short bursts allowed; in place of the 1 GB limit, the
      node's really free memory must hold the most those runs held; and GitHub runs the owner names
      count too, by the same rule. Built 2026-12-24 (1.176.0), with tests: what Docker does out of a
      job's sight, said on its card. The place itself and its screens built 2026-12-24 (1.177.0), with
      tests (design.md, The light place). Run 2026-12-24
      (1.177.0) on the real node with a scratch project, both slots busy with other projects' jobs: a
      job named light started beside them 2 s after it was sent and passed; a quick job ran in its own
      place meanwhile; one that used three cores left the place, went on, and with a slot then
      freed the next job in line still waited for it; one that ran `docker build` was refused the
      place, its row saying why; the deployed dashboard showed the shelf, the rows and the boxes as
      picked. Found there: the box read free while the job that had left still shut the place; fixed
      1.177.1. Not seen: a real GitHub run in the place, as none has 5 measured runs yet.
      In order: first, what a job runs unseen: its own containers count since 1.162.8; a `docker
      build` or a `docker run` that mounts nothing of its folder is still unseen, so its card says
      "Not fully measured" in place of a false figure, and it is never light. Then the past weeks'
      line replayed for the waiting it would have saved (at most about 40 minutes a day by the
      figures of 2026-12-22, which had that gap). Then the place. Done when: on the real node, with
      both slots busy, a job named light starts beside them and passes, a quick job still gets its
      own place meanwhile, one that goes over 1 core counts as a slot, and one that builds an image
      is refused the place with why; the deployed dashboard shows each as picked.
- [x] M16.20 Docker's builds measured (the owner's yes, 2026-12-24): a job that builds images could
      never be judged light, nor sized rightly. Built 2026-12-24 (1.179.0), with tests (design.md,
      Job usage, Builds). Done when: on the real node a build of known work reads as that much, and
      a real project's job with a build reads as fully measured.
      Seen 2026-12-24 (1.179.0) on the real node: a build of about 40 CPU seconds in one RUN step
      read as 44.6, with real jobs running beside it, and as fully measured.
      Seen 2026-12-24 (1.180.1): builds Compose starts had been left out until then, as it names
      Docker's default context to its build helper; a real project's check with such a build then
      read as fully measured, 3.0 cores on average. Done 2026-12-24.
- [x] M16.21 Plain `docker run` measured (the owner's yes, 2026-12-24): the last thing that kept a
      real CI job from being judged. Built 2026-12-24 (1.180.0), with tests (design.md, Job usage,
      Runs). Done when: on the real node a detached container of known work reads as that much,
      and a real GitHub run with a `docker run` reads as fully measured.
      Seen 2026-12-24 (1.180.1) on the real node: a job whose first command was a detached container
      of about 40 CPU seconds, then a Compose build of about 10, read as 50.7 and fully measured (on
      1.180.0 neither was: fixed 1.180.1). Two real GitHub runs the same day on 1.180.1 still read as not
      fully measured: an image Compose built hands its project label to a plain `docker run`, taken for
      a stack counted elsewhere, and a `docker run -d` could come and go between two looks a second
      apart; both fixed 1.181.2. Done
      2026-12-24 (1.181.2): a real GitHub run that started its database with `docker run -d` read as
      fully measured, the container taken for the run's own within a second. It was a short run (31 s,
      its tests skipped as already passed on the node); why a 17-minute run of the same workflow
      read otherwise on 1.180.1 was not found.

## M18: Jobs that respect the agent's time
From the user on 2026-11-06. Comes first: mulebox must beat an agent running directly on the machine.
Measured by that comparison on real jobs.
- [x] M18.1 No unattended rule. A check-in is a question, `mulebox ok` answers it, a working job always
      finishes, and only a stuck job with no answer stops. Replaces M11.2 to M11.5. Done 2026-11-06
      (0.55.2): on a real machine, a job's client killed mid-queue and the job finished; `mulebox ok`
      cleared a question; a hung job with `timeout_min: 1` was asked at 1 min and stopped at 2m 04s,
      exit 76, nothing left behind.
- [x] M18.2 Results wait for an agent that went away, and its next command says so, once. Done
      2026-11-06 (0.55.2): a real job, told once by the next command.
- [x] M18.3 `mulebox check` does not repeat a job on the same files: it gives the result or joins the
      running job, and `--again` forces a run. Replaces M16.4. Done 2026-11-06
      (0.55.2): real jobs, a repeat in 0.7 s, a failure kept exit 7, `--again` and a changed file ran,
      and a second agent joined the running job.
- [x] M18.4 Agents choose how to wait: follow, be pinged, or check later. In the docs, the contract
      and the skill 2026-11-06 (0.55.0). Open: an agent using them in a real session.
      Done 2026-11-07: two real projects' agents chose for themselves: one sent 12 of its jobs with
      `--detach`, the other 7, and one used `mulebox warm`.
- [x] M18.5 Project homes in git: one repository per project on the machine, one worktree per
      branch at `~/.mulebox/projects/<project>/`, set up once and kept. A job sends only what changed
      and installs only when the lockfile or setup changes. Measured: worktree add 0.2 s and a
      warm pnpm install 2.1 s on the build machine. Built 2026-11-06 (0.56.0), with tests: one job
      per branch, `setup` skipped when nothing it depends on changed; 0.57.0 sends only changes.
      Done 2026-11-06 (0.57.1): this repository's gate with one changed file took 27.3 s through
      mulebox from the laptop and 25.2 s run directly on the machine. A compose job's own time went
      from 20 s to 2 s, with `npm install` at 323 ms; one changed file of 2001 sent 0.2 KiB of
      7.7 MiB; an older machine got the whole snapshot, and the job passed.
- [x] M18.6 Different branches run at once, two jobs on one branch wait in line. Done 2026-11-06
      (0.59.0, built 0.58.0): a new install has 2 slots. On a real machine with 2, four 12 s jobs on
      three branches took 28 s, the second job of a branch waited and named the first, and two
      compose jobs asking for one host port got their own, served traffic and left nothing. Seen
      in real Edge: both jobs in the lane, 0 of 2 slots free, no console errors.
- [x] M18.7 `mulebox projects` shows each project's folder and size; `project clean` and `project
      reset`. Done 2026-11-06 (0.59.0): on a real machine, sizes and folders listed; `reset` of a
      branch left the others; `reset` while a job ran was refused; a full `reset` went, and the next
      job built it again. `clean --yes` ran in test roots only, as AGENTS.md rule 7 asks; on the real
      machine its dry run listed only what it should.

## M17: Easy for anyone
Decided by the user on 2026-11-06, after M18: heavy work leaves the laptop, and anyone can set
mulebox up easily. Today that takes a clone, a venv, ssh config, a hand-edited node.toml and
toolchains installed by hand. Done for all of it when: M6.2, a stranger, passes.
- [x] M17.2 `mulebox setup <host>`: one command on the laptop installs the build machine, finds what
      it offers (such as Docker), writes the client config, and proves it with a first job.
      Built 2026-11-06 (0.60.0): on a real machine an upgrade and its first job passed, a bad host
      gave advice, running jobs stopped it. Done 2026-11-06 (0.62.1): on a machine with no mulebox
      on it, in M17.5.
- [x] M17.3 A job's pinned node and pnpm install themselves on the machine the first time. Done
      2026-11-06 (0.61.0): on a real machine a job installed node in 48 s while a job on the other
      slot ran in 14 s, the next job started in under 2 s, a cancel took 2 s, a version that does not
      exist exited 5 with the reason, and pnpm installed once it got the machine's `[job_env]`.
- [x] M17.5 Clean-machine run: a fresh Linux machine and a fresh project, docs only, all failures
      fixed. Done 2026-11-06 (0.62.1), with no spare machine, the user's choice: two throwaway
      containers, a blank Ubuntu with systemd and sshd as the build machine, and a laptop with no
      Python running the Linux binary. Found and fixed: jobs need git there, which nothing said.
      Then, from blank, setup named what was missing, and a new project went from `init` to a
      passing check with node installed in 36 s; a repeat, a broken commit (exit 1) and a revert
      all answered correctly. Docker was not on it, so compose did not run from blank.

## M19: Agent trials
From `docs/agent-trial.md` on real projects, 2026-11-06. First trial: all steps ran and the agent would
use mulebox, adding about 15 s to a 3 min 14 s gate. The second project stopped at its first gate, on M19.13; its rerun on 0.66.3 passed all but a
browser download blocked for the machine's network location.
- [x] M19.1 The failure summary keeps every failed part of a gate. Done 2026-11-06 (0.66.1): the real
      failed log of the trial, replayed, showed the type error and both failed parts.
- [x] M19.13 A container's own user can read what a project mounts. Done 2026-11-06 (0.66.3): a real job with
      `mysql:8.4` mounting an init folder started, ran its seed file and read the row back, in 17 s.
- [x] M19.14 `check` does not give back a failure from an older mulebox. Done 2026-11-07 (0.67.1): after a real
      upgrade from 0.66.7, a failure on the same files ran again rather than being given back.
- [x] M19.3 A repeat answered from an earlier result does not print "submitted" and a dashboard link. Done
      2026-11-07 (0.66.8): real repeats of a passed and a failed job on the machine.
- [x] M19.4 `doctor` does not say a machine offers a toolchain it has yet to install. Done 2026-11-07
      (0.66.8): against the real machine with a node version it lacks.
- [x] M19.5 Installing a pinned toolchain retries a lost network, and its error says network, not
      "switch versions". `status` warns when an install's output reads as a lost connection. Done 2026-11-07 (0.67.1):
      on the machine an unknown host took 3 tries and said network, a 404 took one and exit 5, and `status` warned in a
      real job. Not seen: a real outage, which cannot be staged safely.
- [x] M19.6 A way to keep a run hurt by an outage out of `usual`, and `usual` less skewed by one bad run:
      a stage that printed a lost connection while fetching marks its run, which then does not count; one
      bad run left alone was already held off by the median. Done 2026-11-07 (0.67.1): a real job that printed
      a lost connection in `setup` was marked; tests show `usual` skips it.
- [x] M19.7 A short way to run one test in a compose project, instead of `mulebox run --` and a long
      `docker compose exec`: `mulebox run --in <service> -- <cmd>`. Done 2026-11-07 (0.66.10): a real compose job.
- [x] M19.8 `mulebox queue` says why a job waits, as `status` does. Plainer word for `wait`'s "take it back":
      the contract's second name for `its_result` went, and the dashboard names `mulebox ok`. Done 2026-11-07 (0.67.1): a real queue named the job holding the branch.
- [x] M19.10 A rerun of the second trial, past the step where it stopped: small upload, install skipped,
      two branches, `--detach`, and a second gate's time with the images built. All seen in its job history on
      0.66.3: images 16 s against 554 s, install skipped on repeats, two branches at once, 164 s a gate. Open: one
      full `check` with browsers, from the project's own session.
      Done 2026-11-07: the second project's own session ran its gate and its browser job through
      mulebox, real Chromium against the job's containers, passing twice.
- [x] M19.11 No alarming `pull access denied` for an image the job then builds itself. mulebox's own tag
      made Compose try a pull; a built service now has `pull_policy: build`. Done 2026-11-07 (0.67.1): a real job built its image with no such line.
- [x] M19.12 `mulebox feedback draft` keeps a whole title (a cut one was seen again). The cut came at 100
      characters; only GitHub's own limit cuts now. Done 2026-11-07 (0.66.8), through the real CLI.
- [x] M19.9 Collapse `Downloading ...: x MB/y MB` in the log; show pnpm's own install apart in `prepare`: a
      stage `toolchain`, as installing pinned tools was hidden in `prepare` (167 s on one real job). Done
      2026-11-07 (0.67.1): a real job showed `toolchain` 40 s, and the real log of 2224 lines kept one of its 589 download lines.
- [x] M19.2 `mulebox init` in a git worktree names the project after the repository. Built (0.66.5), with a
      real git worktree in a test. Open: an agent using it.
      Done 2026-12-12 (1.109.13): a fresh agent with the skill alone, in a git worktree of a
      throwaway repository, ran `mulebox init`, which named the project after the repository,
      and its check passed on the real node. Found there: the skill sent it to "mulebox's
      docs/agents.md" with no link (given its full address with M16.13's change).

## M20: Issues filed by agents
From the first issues agents filed through `mulebox feedback` (#1 to #11, 2026-11-09). All closed,
each with a report of what was checked.
- [x] M20.1 Drafts with job ids, `--grep`, `-o` and `mulebox feedback guide`; a fairer scrub that
      names what it refuses (#10, #11). 0.77.0, real drafts and the real check.
- [x] M20.2 Quieter env notice; a `compose: false` job skips a docker install (#3, #6, #9). 0.77.1,
      a real compose-free job on the machine.
- [x] M20.3 `mulebox run --bare` (#5), `ignore_changes:` (#2), `mulebox runner caches` (#8),
      `mulebox run --take` (#4). 0.78.0 to 0.81.1; all but runner caches run for real. Runner
      caches 2026-11-10 on this repository's own runner (the user's pick): its restart left the old
      listener running, which took the next job without the settings (fixed 0.84.2); after the fix a
      real CI job had `PIP_CACHE_DIR` on the project's cache and installed from what the gate had filled.
- [x] M20.4 The skill keeps itself current: `mulebox contract` reports a copy that differs, the agent
      runs `mulebox skill update` (the user's choice over a plugin marketplace), `mulebox setup`
      updates the laptop's copies. 0.82.0: setup updated two real copies.

## M21: macOS nodes
Decided by the user on 2026-11-12: a Mac can be a node, a worker, the coordinator or both, beside
Linux nodes, with the architecture unchanged. There is no second Mac, so this is built and tested in
code, and on GitHub's macOS machines in CI; a drill on a real Mac stays open. Each part is reviewed
by Sol before the next starts (the user's ask).
- [x] M21.1 Services: `mulebox service install|restart|stop|status|logs`, systemd on Linux and launchd
      on macOS, one module; install.sh and every message name it, not `systemctl`. Built 2026-11-12
      (1.6.0), with tests for both managers against stand-ins for systemctl and launchctl, and the
      installer's platform check run under the Mac's own bash 3.2. Open: a real Mac, and a real Linux
      upgrade through the new path.
      Run 2026-11-13 (1.17.18) on the first real Mac node (macOS 27.2, Apple silicon), a worker of the Linux node: `mulebox setup <mac> --worker-of
      <node>` installed the launchd agent, and launchd restarted a worker killed with `kill -9`. Found
      there: setup missed Docker Desktop (fixed 1.17.16), and the agent's ssh got `No route to host` from
      macOS's Local Network privacy (fixed 1.17.17, ssh started disclaimed). Open: a Linux upgrade.
      Done 2026-11-14 (1.17.23): the Linux node was upgraded through it (install.sh hands the
      services to `mulebox service install`), as on every upgrade since 1.6.0, and came back
      after a reboot with its services and runners up.
- [x] M21.2 Jobs on macOS: the process-group executor kept across a worker restart (orphans found
      and stopped), freeze and its limits, and what a Mac node cannot do said, not faked. Built
      2026-11-12 (1.7.0): `worker/darwin_exec.py`, jobs under `nice -n 5`, records in
      `<staging>/job-groups/`; pinned Node.js as the macOS build. Tested with real processes on the
      Mac (a group left by an earlier worker found and stopped, a reused group id left alone). Boost
      reaches only containers there, as the docs say. 1.8.1, from Sol's review: a group is stopped
      only while its first process is the recorded one, the command waits for its record, records
      never go through a symlink (`common/safefile.py`), and a frozen job is thawed to take its
      stop. Open: a real job on a Mac node.
      Done 2026-11-13 (1.17.18) on the first real Mac node (macOS 27.2, Apple silicon), a worker of the Linux node: jobs passed; a cancel stopped
      the job's whole group; a `kill -9` of the worker mid-job left the group, which the restarted worker
      found and stopped, the job `interrupted`; no process, record or job folder left. mulebox's own suite
      ran there too: 3192 passed, 3 failed on the service marker reaching jobs (fixed 1.17.18).
- [x] M21.3 Readings on macOS: the machine's CPU per core, memory, swap and network, and a job's own
      CPU and memory, for heartbeats, activity and the dashboard. Built 2026-11-12 (1.8.0):
      `common/host.py` over `/proc` and macOS (`common/darwin_host.py`), a job's group from `ps`
      and its containers from the engine's API (`worker/darwin_jobs.py`, `docker_stats.py`). The
      parsers are tested on a real Mac's output, and the kernel's core counters read on this Mac.
      1.8.2, from Sol's review: exited children's CPU counted (`ps -S`), one `ps` a round, the
      kernel's host port taken once, 32-bit tick counters unwrapped, the engine of the docker
      context in use. Open: the readings of a real Mac node on the dashboard.
      Done 2026-11-13 (1.17.18): the Mac node's readings in `mulebox machine list` and on the dashboard (M5.3).
- [x] M21.4 GitHub runners on macOS: a launchd agent per runner, the macOS runner download, supervision.
      Built 2026-11-12 (1.9.0): runners are services through `mulebox/services/` on both systems
      (`runner_start|stop|restart|state|freeze|boost|group`), on a Mac the agent
      `mulebox-runner-<name>` (`services/launchd_runners.py`); the `osx-<arch>` download and its
      checksum; whether a run is alive from `ps`; its CPU and memory from the agent's process group
      and the engine; pause as SIGSTOP of that group. `runner register` still refuses a public
      repository. Tested against a stand-in launchctl, with pause on real process groups of this
      Mac. 1.9.1, from Sol's review: the dashboard's readings kept apart from the service manager,
      a reused pid never paused, a failed resume retried, `ps` lines matched from their start.
      Done 2026-11-14 (1.20.3): a runner added on the Mac node took a real CI run of a throwaway
      private repository (macOS 27.2.1, arm64, Xcode 27.2), holding a mulebox slot for it, and
      passed. Found there: an outgoing firewall (LuLu) held the new `Runner.Listener` until allowed,
      and mulebox's timeout left that process running (fixed 1.20.3, docs/install.md).
- [x] M21.5 CI runs the suite on macOS too. Built 2026-11-12 (1.9.2): a `macos` job on `macos-15`,
      Python 3.13. Done 2026-11-12 (1.13.5): on main it ran on GitHub's macOS machine; two racy
      tests of stopped process groups failed there first (fixed 1.13.3 and 1.13.5), and it has
      passed on every run since.
Found on the first Mac node (2026-11-13): `mulebox project reset` and `clean` reached only the
coordinator's machine (M25.4). Fixed 2026-11-14: setup read the
worker's service as `stopped` right after starting it (1.17.21); the worker logged "removed 1
simulators" (1.17.20); `mulebox projects` took over 3 minutes and counted hard links again (1.17.22).
Done when, for all of it: a real Mac runs jobs as a node beside a Linux node.

## M22: Apple platform builds
After M21. A Mac node builds and tests for macOS, iOS, watchOS, tvOS and visionOS.
- [x] M22.1 Xcode as a toolchain: the worker reports its Xcode versions, SDKs and simulator runtimes;
      a job pins one (`xcode:`), chosen with `DEVELOPER_DIR`; a missing one exits 5 with what is there.
      Built 2026-11-12 (1.10.0): `worker/xcode.py`, the capability `xcode`, `doctor` fails a pinned
      version no online Mac has. Tested with Xcode bundles made in tests and the JSON shapes of this
      Mac's `xcodebuild` and `simctl`; this Mac's own Xcodes read. Open: a real job on a Mac node.
      Done 2026-11-13 (1.17.18) on the first real Mac node (macOS 27.2, Apple silicon), a worker of the Linux node: `doctor` listed its Xcode 27.2,
      SDKs and iOS 18.3 and 26.0 runtimes; jobs pinning `xcode: '27.2'` passed.
- [x] M22.2 A simulator of its own per job, made before and removed on every outcome. Built
      2026-11-12 (1.11.0): `worker/simulator.py`, `needs: [simulator]` or a pinned runtime,
      `$MULEBOX_SIMULATOR`, removed by name in the cleanup and on a worker's start. Tested with
      simctl's JSON shapes and a stand-in; on this Mac, one throwaway simulator was made by a job's
      script lines from a real scan (iOS 26.0, 0.3 s) and removed by the cleaner's code, none left.
      Open: a real job on a Mac node, with a cancel and a worker killed mid-job.
      Done 2026-11-13 (1.17.18) on the real Mac node: `xcodebuild test` of a Swift package in the job's own
      iOS 26.0 simulator passed, the simulator gone after; a cancel with it booted, and a `kill -9` of the
      worker with it booted (removed by the next worker's start), left none.
- [x] M22.3 DerivedData in the job's folder; caches `cache-spm` and `cache-cocoapods`. Built
      2026-11-12 (1.12.0): `$MULEBOX_DERIVED_DATA` on every Mac job, in its job folder;
      `cache-cocoapods` sets `CP_CACHE_DIR`, `cache-spm` only `$MULEBOX_CACHE_SPM`, as SwiftPM reads
      no setting (passed as `-packageCachePath`). Tested with unit tests. Open: a real Xcode job on a
      Mac node filling and reusing both caches.
      Run 2026-11-13 (1.17.18) on the real Mac node: `cache-spm` filled (6.7 MB, a 3.6 s fetch) and, in a
      fresh branch tree, gave the package back "from cache" in 0.02 s; DerivedData in the job folder, removed
      with it. Done 2026-11-14 (1.20.2): a CocoaPods project's `pod install` filled `cache-cocoapods`
      and its pod's tests passed in the job's simulator; on a fresh branch the pod was copied from
      the cache. Found there: a changed Podfile did not run `setup` again (fixed 1.20.2).
- [x] M22.4 `mulebox init` for Xcode projects and Swift packages; docs for a Mac node. Built
      2026-11-12 (1.13.0): `client/init_apple.py` writes `xcodebuild test` of a workspace's or
      project's shared scheme, in the job's own simulator for a device platform, else on the Mac,
      with `pod install` for a Podfile, or `swift test` for a package, and pins the dev machine's
      selected Xcode; docs/install.md, Apple builds on a Mac node. Tested with project files made in
      tests. Open: a real Xcode project's file run as a job on a Mac node.
      Run 2026-11-13 (1.17.18): `mulebox init` on a new Swift package wrote `swift test`, the selected
      Xcode pinned and `cache-spm`; it passed on the Mac node unedited. Done 2026-11-14 (1.20.1):
      `mulebox init` on an iOS framework project with a shared scheme wrote `xcodebuild test` in the
      job's own simulator; unedited, it passed on the Mac node (26 s), the simulator gone after.

## M23: Safer and fairer jobs
Decided by the user on 2026-11-12, to start after M21 and M22 (macOS nodes, Apple builds). Ideas taken
from other self-hosted runner tools and made to serve agent jobs first, not only CI. Ranked by benefit
to the core; 1, 2 and 5 first. Each needs a design note in design.md before it is built.
- [x] M23.1 Isolation per project: `isolation: container` (later `vm`) runs a job in a fresh
      container or virtual machine, not under systemd as the node's user, so code an agent wrote
      cannot read the node's home folder. The trade-offs of each level written down.
      Design note written 2026-11-14 (1.17.25): design.md, Isolation per job. Proposed: a floor
      in node.toml that a project can raise, not lower; the job in a confined container like an
      isolated runner's; Compose run by the worker, with a proxy that lets a job line only exec
      into, read and restart its own containers. The user took every proposal the same day
      (1.17.26): floor `none` by default, worker and proxy, mulebox's image or the project's, no
      lowering below the floor.
      Part 1 built 2026-11-14 (1.18.0): `isolation: container`, the confined container. Run on the
      node: it saw no ssh key, `gh` login, mulebox config or other project, a read-only root and
      nothing on the node's localhost; node 22.22.3 ran from the read-only toolchain mount, git
      worked, a secret came by name only; mulebox's image built in 3m 29s once, later jobs 12 s;
      a cancel left no container, network, unit or job folder.
      Part 2 built 2026-11-14 (1.19.0, 1.19.1): compose jobs, the door and the port forward. Run on
      the node with real Postgres and Redis: both by name and at `localhost:$MULEBOX_PORT_...`,
      `docker compose exec` (42, PONG), `ps` and `restart` of its own services worked; `docker run`
      and a privileged exec were refused with the reason in the log; a cancel mid-job left no
      container, network, socket or door process.
      Done 2026-11-14 (1.20.0), part 3, the floor: with `isolation = "container"` set in the
      node's node.toml while it ran (no restart), a project that said nothing ran isolated (no
      `~/.mulebox`, no Docker socket, "isolated: runs in a container" in its log), and one with
      `isolation: none` was refused at submit with the reason and the fix. node.toml was put back.
- [x] M23.2 Job sizes in place of fixed slots: a job declares `cores` and `memory`, a node shares
      out its budget, keeps room for its owner (for a node that is also someone's PC), and the
      first big job held back by room keeps it, so small jobs cannot starve it. Covers the parking
      lot's job weights. Built 2026-11-25 (1.38.0), with tests on the real coordinator code:
      `size:` in `.mulebox.yml`, `keep_cores` and `keep_memory`, kept room, refusal at submit,
      runner sizes, `doctor` warnings (design.md, Job sizes). Done when: on the real node, a big
      sized job waits for room while smaller jobs behind it do not start, then runs; a size no node
      can give is refused; `keep_cores` set from afar takes effect on the next claim.
      Done 2026-11-25 (1.38.1) on the real node (8 cores, 2 slots) with a throwaway project: a
      5-core job ran; a second 5-core job waited "for room" with 3 cores free, and a 1-core job
      behind it waited too, with a slot and the cores free; a 64-core job was refused at submit
      (exit 4) with the node's budget; `--keep-cores 2 --keep-memory 2GB` from the dev machine
      reached node.toml with no restart and the free room read 1 core at once. When the first job
      ended, the second started and the small one 0.5 s after it, side by side; all passed. The
      settings were put back and the project removed. Found there and fixed 1.38.1: the small job
      said "the machines are busy"; it now names the job its room is kept for.
- [x] M23.3 Order rules beside moving by hand: shortest first (from `usual`), jobs that waited long
      go ahead, a branch (such as `main`), a workflow or a project first. Built 2026-11-13 (1.17.0):
      `coordinator/line.py` and `line_rules.py` (design.md, Order of the line), project, branch and
      GitHub levels, aging, shortest first, kept in the coordinator's store and set by `mulebox queue
      rules`, `mulebox project priority` and `GET|POST /api/queue/rules`; every waiting job says why
      it is where it is (`place_reason`). Tested with the real coordinator code: the defaults give
      the old order, claims from six processes with every rule on never double-claim. 1.17.1, the
      user's decisions: a move pins only the moved job (the others stay in the rules' order), a job
      with no history counts as the line's median under shortest first, a workflow level (the hook
      sends GITHUB_WORKFLOW, schema 22), and a long line read in a fixed number of queries (6000
      waiting jobs: 4.4 s inside the claim before, 0.2 s after). Open: real jobs on the node with a rule
      on, their order and `place:` in `mulebox queue`, and the settings on the dashboard (M14.15).
      Done 2026-11-14 (1.17.22): on the node, two throwaway projects of two jobs each, one set
      high; `mulebox queue` put its jobs first with `place: project example-order-b +1`, the others
      `then by arrival`, and its first job took the next free slot ahead of one that came earlier.
- [x] M23.4 Node priority levels: a node takes jobs only when the preferred ones are full, such as
      the owner's desktop only when the spare machine is busy, or a Mac as the fallback. Built
      2026-11-13 (1.16.0), with M23.9 (the user's ask for a settings window per node, M14.14):
      `priority = "preferred" | "normal" | "fallback"` in node.toml, also set from afar; a node
      leaves a job to a free node ranked above it that offers what the job needs, for 30 s at
      most (design.md, Node settings), with tests on the real coordinator code. Open: two real
      nodes of different priority, the lower one taking jobs only while the better one is full.
      Done 2026-11-13 (1.17.18): the Mac node `fallback`, the Linux node `normal`, real drill jobs: with a
      slot free on the Linux node it took the job, twice, and the Mac none; with it full the Mac took the
      job in 7 s.
- [x] M23.5 A failing node rests: a node whose jobs keep failing to start (exit 5, a broken Docker)
      takes no job for a while, and others take them. Also before any failure (from macserve,
      2026-11-12): a node checks its own health (Docker answers, toolchains run, disk room) and
      takes no job until the check passes again, and `mulebox machine list` says why.
      Design note 2026-11-25 (1.40.3): design.md, A node that rests, with the user's decisions:
      a job a failing node could not start goes back in line once; a failing Docker or Xcode
      withholds only that capability; a 5 GB floor, with the user warned at 10% free and cleanup
      run first; a streak of failed starts as a backstop; every rest gives the agent its fix.
      Part 1 built 2026-11-25 (1.41.0), with tests on the real worker loop and coordinator code:
      `worker/health.py` and `agent_health.py`, `coordinator/health.py`, schema 33, `min_free`,
      `mulebox machine check`, the 10% warning, the waiting reason with its fix. Done when: on the
      real node, with `min_free` set above its free space from afar, it shows `resting` in
      `mulebox machine list`, a job sent waits with the reason and the fix, and once `min_free` is
      put back, `mulebox machine check` lets it take the job at once. Part 2: the resting state on
      the dashboard, from mockups.
      Run 2026-11-25 (1.41.0) on the real node: `min_free` set to 999 GB from the dev machine, it
      read `resting` in `mulebox machine list` with the free space and the fix; a throwaway job
      waited with the same reason and the fix; the cleanup ran first, by its own rules (one folder
      of a gone branch). With `min_free` back at 5 GB, `mulebox machine check` answered "every
      check passes" and the job passed 3 s later. The project was reset after. Open: part 2.
      Part 2 built 2026-11-25 (1.42.0), the user's pick of design-system/resting/ (Fable's mix:
      the strip of B, the Machines page of A, the Health tab of C), with component tests, and seen
      in Edge on the stand-in (`MULEBOX_MOCK_SCENE=resting`) at 1440 and 400 px: the strip with the
      node's fix and Check now answering, the bed on the box and the lane, the waiting rows, the
      Machines page's second row, the Health tab and `min_free` saved from it. Done when: on the
      deployed dashboard in Edge, with `min_free` set above the node's free space, the strip, the
      box and a waiting job show the rest, and Check now after the fix lets the job run.
      Done 2026-11-25 (1.42.1) on the deployed dashboard in the browser: with `min_free` 999 GB
      the strip read "<node> is resting and takes no job" in red with its fix, the box
      `Resting` and 0 slots free, a throwaway job "resting: low disk"; with 5 GB back, Check now on
      the strip cleared it and the job passed. Found there and fixed 1.42.1: a new `min_free`
      waited for the node's next 5-minute check. The project was reset after.
- [x] M23.6 Fresh CI runners: a one-job runner per run through GitHub's just-in-time registration,
      removed afterwards, so no run's leftovers reach the next. With a fork guard as the runner's
      job-started hook, the private-repositories-only rule can be weighed again. Moved ahead of
      M21 and M22 by the user on 2026-11-12, to run mulebox's own CI on its own runner; a fresh
      container per job, no VM (the user's call). Design: design.md, Runners for public
      repositories. Built 2026-11-12 (1.3.0): the guard, on every runner, with tests. Run
      2026-11-12 on a real runner of a throwaway private repository on the node, with a workflow
      whose last step is `if: always()` and leaves a marker: the user's own runs passed with every
      step; with the runner's accounts set to another name, the same run failed in 3 s with no
      step run and no marker, GitHub showing the refusal as its annotation, nothing left running;
      the runner took the next job normally. The containers built 2026-11-12 (1.4.0), with tests:
      `runner register --isolated`, a fresh confined container per job (install.md). Done 2026-11-12
      (1.4.3): on a throwaway private repository a job ran with no Docker socket, no capabilities,
      `sudo` refused and the dashboard out of reach; a run by another account was refused in 13 s
      with no step run; removal left nothing. mulebox's own CI then passed on its isolated runner,
      4m 28s warm with the three jobs one after another (GitHub's machines: about 1 min, side by
      side); a first run spends minutes downloading each new Python or Node.
      Seen 2026-11-12: a worker restart, such as a deploy, removed every isolated place's
      container, even one whose one-job runner GitHub had just given a job; that job then hung
      until GitHub dropped the runner (about 10 min). Built 2026-11-12 (1.13.7): containers
      outlive a worker restart and the next worker takes them over (design.md, Worker restarts),
      with tests; on the node a container with `--sig-proxy=false` outlived its killed `docker`
      client and was removed by Docker when it ended. Run 2026-11-12: a worker restart during this
      repository's CI, two jobs in isolated runners: both containers left running, taken over by
      the new worker, and a job finished and passed with its slot released as passed; the stop
      took systemd's 90 s, as the `docker` client ignored SIGTERM (fixed 1.13.8). Done 2026-11-12
      (1.13.8): a worker restart during this repository's CI, two jobs running in isolated runners,
      took under a second; both containers were taken over, both jobs passed with their slots
      released as passed, fresh places took the next job, and the run passed.
- [x] M23.7 Upgrades on trial: a service that stops within a minute of an upgrade gets the earlier
      version back by itself. Built 2026-11-26 (1.49.0), with tests (design.md, Upgrades on
      trial): `mulebox service trial` (services/trial.py) after every upgrade, the worker's
      contact (worker/contact.py), and the installer's `roll_back` from the swap on, with real
      venvs in the tests. Done when: on the real node, an upgrade whose worker crashes at start
      goes back to the version before within a minute, its services up, and a good upgrade
      passes its trial.
      Done 2026-11-26 (1.49.1) on the real node: the upgrade to 1.49.0 passed its 60 s trial; then
      a throwaway build whose worker exits at start was sent with `--queued`: its trial said "the
      worker service stopped 7 s after the upgrade", the venv link went back to the 1.49.0 venv,
      the services restarted on it, and the upgrade was reported failed with that log. A real job
      passed right after. The next upgrade removed the crashed build's venv.
- [x] M23.8 Usage against size: `mulebox usage` shows each job's peak cores and memory, so M23.2's
      sizes come from measurements. Built 2026-11-25 (1.36.0), with tests: agent jobs and GitHub
      runs (the user's choice), kept in `jobs.usage` (schema 30), `mulebox usage`, `status` and
      `/api/usage` (design.md, Job usage). The dashboard view from mockups (design-system/usage/),
      the user's ask to have it now. Done when: on the real node, real jobs and a CI run show
      their peaks in `mulebox usage`, a busy job's peak cores match what its card showed, and the
      picked view runs on the deployed dashboard in Edge.
      Done 2026-11-25 (1.38.2): a real CI run on the node read 7.3 cores and 5.0 GB in its
      `Run pnpm check` step, and the Usage page and a job's usage lines ran on the deployed
      dashboard in Edge (1.37.x). This repository's gate on the node, its card's CPU sampled from
      `/api/queue` every 3 s: highest 5.70 cores, and `mulebox usage` gave a peak of 5.7 cores in the
      same stage (command), 853 MB of memory, 3.0 cores on average.
- [x] M23.9 Config reload: an edited `node.toml` applies to the next job with no service restart.
      Built 2026-11-13 (1.16.0): `slots`, `priority` and `capabilities` from a hand edit (the worker
      looks every 2 s) or from afar, `mulebox machine config <name> --slots N --priority P` and
      `GET|POST /api/machines/<name>/settings`: the coordinator holds the change (schema 21), the
      worker writes it into its own node.toml with its next claim or heartbeat and reports it, a
      lower count stops no job, and a suggestion from cores and memory is shown beside the value
      (design.md, Node settings). Tests with the real coordinator, worker and dashboard code and
      real node.toml files in temporary folders. Done 2026-11-13 (1.16.3): on the real node, from the
      dashboard's window (M14.14), slots 2 to 3 and back reached node.toml and counted from the next
      job with no restart; three jobs ran at once. A hand edit of node.toml was not tried on the node.
- [x] M23.10 Reserve a slot for yourself: hold a node, or a macOS VM on a Mac node, for a command or
      session of your own, waiting in the same line so no job starts under you.
      Design note 2026-11-26 (design.md, Holding a node), the user's decisions: the whole node or
      `--slots N`, a command or a session, behind waiting jobs (`--next` first), a 2-minute lease
      and a 2 h cap (`--for`, at most 24 h). Built 2026-11-26 (1.50.0), with tests on the real
      coordinator code: coordinator/node_hold.py (schema 37), held slots counted by the claim,
      GitHub runs and upgrades (queue.held_slots), `mulebox hold` and `mulebox release`
      (client/hold.py), contract schema 21 and the skill. The macOS VM is left out: mulebox runs
      no VMs. Not built: the hold on the dashboard (from mockups). Done when: on the real node,
      a hold waits behind a running job, takes the node when it ends, keeps a job sent meanwhile
      waiting until the held command ends, and a held session whose dev machine is killed ends
      within 2 minutes.
      Done 2026-11-26 (1.50.2) on the real node with a throwaway project: a whole-node hold sent
      while a 25 s job ran waited at #1 and took the node a second after that job ended; a job
      sent meanwhile on another branch waited with a slot free, and started one second after the
      held 20 s command ended and the hold let go. A one-slot session hold, its `mulebox` killed
      with `kill -9`, ended `interrupted` 123 s later. Found there and fixed 1.50.1: options
      after the node were read as the command; a job behind a hold said the machines were busy.
- [x] M23.11 CI package caches without the slow download (the user's ask, 2026-11-12). Each CI job on
      the node fetches its npm (41 MB) and pip (10 MB) cache from GitHub's cache storage. The node
      reaches the internet through a VPN tunnel (0.6 MB/s from GitHub against 10 MB/s on the dev
      machine), and a stalled restore holds `setup-node` or `setup-python` for `actions/cache`'s
      10-minute segment timeout at 0% CPU (seen in four runs that day, ten minutes each). In order:
      `SEGMENT_DOWNLOAD_TIMEOUT_MINS: 1` in ci.yml, so a stall costs a minute; then caches kept on
      the node, a volume per isolated place for npm and pip like its tool cache, with GitHub's cache
      left off on self-hosted runs. The node's traffic keeps the VPN (the user's call, 2026-11-13).
      Done when: a CI run on the node with a cold GitHub connection installs its packages in
      seconds, and no step waits on a cache download. Built 2026-11-13 (1.14.3): the 1-minute
      segment timeout in ci.yml, with a test; open: a real stalled restore giving up in a minute.
      Download progress on cards (the user's ask, 2026-11-13): built 2026-11-13 (1.15.0), the
      reading only (`download` in a job's activity, its card's `doing` and `mulebox status`),
      with tests on lines from the node's real CI runs. The user picked mockup A, a second meter;
      card built 1.15.1, Sol's fixes 1.15.2 and 1.15.3. Seen 2026-11-13 in real Edge on the
      deployed dashboard: a drill job's pip download of a 906 MB wheel showed the open track,
      "864 MB to download" (the dashboard counts in 1024s), the file's name and "542 KB/s, whole
      node"; the job was cancelled and its project home removed. Open: a real slow cache restore
      on a CI run, with its meter filling.
      Built 2026-11-25 (1.40.0): caches kept on the node. An isolated place keeps npm's and pip's
      downloads in its own tool cache volume, and ci.yml uses GitHub's cache only on GitHub's
      machines, with tests.
      Done 2026-11-25 (1.40.0): on the node, a first CI run filled each place's caches (npm 44 MB,
      pip 1 MB), and in the next no setup step waited on a cache (0 to 1 s), pip installed in 2 to
      5 s and npm ci from the node's cache in 29 s, unpacking. With no restore from GitHub on the
      node, the stalled restore and its meter left open above no longer arise there.
- [x] M23.13 A trial's rollback over a newer store (found 2026-12-10 building M16.13): every
      schema bump since M23.7 leaves a coordinator put back by a failed upgrade trial refusing the
      store (`SchemaTooNew`), so the trial meant to keep the node up leaves its coordinator down.
      Fix: keep a copy of the store from before the migration with the version kept for the
      trial, or make a bump an older version can still read (new tables only, an older version
      reading the version it knows), and say which in migrate.py; a test that rolls a migrated
      store back. Until then new data goes in tables an older version ignores (M16.13's
      job_marks). Done when: on the real node, an upgrade that bumps the schema and fails its
      trial leaves the previous version running with the queue intact.
      Built 2026-12-12 (1.109.13), with tests: the store keeps `readable_from`, the lowest schema
      version that may still use it (migrate.READABLE_FROM, a test asks each new version to
      decide it), and a mulebox at or above it opens a newer store as it is (design.md, Upgrades
      on trial, The store). Open: the done-when.
      Done 2026-12-12 (1.109.13) on the real node: a drill build of 1.109.13 with a schema 41
      step (one added column, readable from 40) and a coordinator that stopped 15 s after it
      opened the store, sent as an upgrade in line with 10 jobs in the line: it migrated the
      store to 41, failed its trial, and 1.109.13 came back and served the store at 41, every
      waiting job still there, the two that ran before it passed, and jobs ran again. The
      store was then set back to 40 and the drill's venv and wheel removed.
- [x] M23.14 A checkout that fetches only what changed (the owner, 2026-12-13). Every CI job on a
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
      Trial 2026-12-16 on the node, in the isolated runners' own image as their user, with
      checkout's exact fetch of mulebox: no copy 12.7 MB in 14 s; a copy 30 commits behind 3.3 MB
      in 7.2 s; a copy holding the commit under a ref 0 B in 5.8 s; only the objects mounted 12.7
      MB (no saving, as Fable found); a copy of another owner used (no dubious-ownership refusal);
      a write refused (read-only); the variable with no copy works but prints "unable to normalize
      alternate object path" on every git command, so it is set only when a copy exists. Built
      2026-12-16 (1.139.0), with tests (design.md, its Built part): a copy per repository made by
      the worker, fetched under refs/mulebox, mounted whole and read-only into isolated runner
      places, every failure a normal checkout; two reviews by Astra fixed. Open: the done-when.
      Done 2026-12-17 (1.144.0): on the real node, with the line slow, mulebox's own CI on its
      isolated runners: the gate's hook fetched the new commit into the node's copy in 17 s and
      checkout's fetch took 6 s; the next job found the commit in the copy and fetched in 4 s,
      its 5464 tests passing as before (a checkout without the copy took over 10 minutes).

## M24: Answers an agent can trust
Decided by the user on 2026-11-12, from similar tools read that day (macserve, gatehaul, remote-dev,
crabbox, local-ci). mulebox runs builds, tests and runners only; the agent's own work stays on the dev
machine. Its place after M23 is not settled. Each needs a design note in design.md before it is built.
- [x] M24.1 Proof that tests ran: mulebox reads the job's test report (JUnit XML, or the runner's own
      summary) and counts the tests. A pass with zero tests, or with fewer tests than the last pass on
      the branch, fails with its own exit code and says so, unless the project allows the drop.
      The user's choices 2026-11-15: automatic with `tests: false` and `tests: required`, the same
      branch else the default branch, `--fewer-tests "<why>"`, the dashboard from mockups.
      Built 2026-11-15 (1.34.0): the runners' own summaries (common/test_counts.py: pytest, vitest,
      jest, Pest, PHPUnit, cargo, mocha, Playwright, XCTest, Swift Testing, go test -v), judged at
      the job's end (coordinator/test_proof.py, schema 29), exit 8, contract schema 17 and the
      skill; JUnit later. Tests with the real coordinator and client code. Mockups in
      design-system/tests/. Done when: on the real node a pass with no tests and one with fewer
      fail with exit 8, `--fewer-tests` passes with its reason, and the picked view shows them on
      the deployed dashboard in Edge.
      Dashboard built 2026-11-15 (1.35.0), option B, the user's pick: the count on finished rows, a
      line in words for fewer, none and an allowed drop, a strip and a Tests panel on the job's
      page; with component tests, and seen in headless Chrome on stand-in data at 390 and 1440 px
      in both themes.
      Done 2026-11-15 (1.35.2) on the real node with a throwaway project: 40 tests passed; then 38
      exited 8 ("the last pass on main ran 40 tests"); 38 with `--fewer-tests` and a reason
      passed with it; "no tests ran" exited 8; `status --json` gave verdict, counts and the
      command's exit. On the deployed dashboard in the browser, that exit 8 showed its strip
      with the command and its Tests panel beside the last pass, and this repository's gate its
      count with its summary line underlined. The drill's project was reset on the node.
- [x] M24.2 Rerun from the failed stage: a failed job's folder and containers stay up for a while
      (a limit, then the usual cleanup), and `mulebox check --from-stage <stage>` sends the changes and
      runs again from there, with no new setup and no new `compose up`.
      Design note 2026-11-26 (1.45.3): design.md, Rerun from the failed stage, with the user's
      decisions: the slot is freed and the kept containers' memory counts as used room; kept
      `keep_failed_min` (15) minutes, a node setting; only on request, never automatic; a full run
      with a note when the skipped stages would not hold. Done when: on the real node, a compose
      job that fails, rerun with `--from-stage command` after a code fix, skips `images`,
      `services` and `setup` and passes; a rerun after a compose file change runs in full and
      says why; nothing is left after `keep_failed_min`.
      Built 2026-11-26 (1.46.0), with tests on the real worker loop (job scripts run under a
      stand-in `docker`) and the real coordinator code: worker/kept.py, rerun.py, agent_kept.py;
      coordinator/kept.py, rerun.py, schema 35; `--from-stage` on `check` and `run`, the rerun line
      in the failure summary, `keep_failed_min` (`mulebox machine config --keep-failed-min`),
      contract schema 19 and the skill. Not kept yet: an isolated job, and a pass turned into exit
      8. Not built: kept jobs in `mulebox machine list` and on the dashboard (from mockups).
      Done 2026-11-26 (1.46.1) on the real node with a throwaway project (Redis, a `setup` that
      seeds it after an 8 s sleep): a failed job's summary said its containers were kept 15 min
      and gave the command; after the fix, `--from-stage command` ran only prepare, environment and
      command, read the value the first job's `setup` had seeded, and passed in 1 s (4 s from the
      dev machine, against 11 s for the job). With the compose file changed, the rerun said why
      and ran from the start, and passed. With `keep_failed_min` set to 1 from the dev machine, a
      kept job's container and folder were gone a minute later. The setting was put back to 15 and
      the project reset. Found there and fixed 1.46.1: a waiting rerun said "sent with --on", and
      the rerun line named an `install` the project did not have.
- [x] M24.3 Files back: a job names files or folders to keep (`keep:` in `.mulebox.yml`, such as a
      coverage report, Playwright's report and screenshots, a build), and `mulebox fetch <id>` brings
      them to the dev machine, through safepath on the node, kept as long as the job's log.
      Design note 2026-11-26 (1.47.1): design.md, Files back, with the user's decisions: kept on
      every outcome, `keep_files_max` 200 MB a node setting (smallest first past it), `files_days`
      7, fetched into `.mulebox/files/<job>/`, which git and snapshots leave out. Done when: on the
      real node, a failed job's screenshots folder and a passed job's report come back with
      `mulebox fetch`, a job past the cap names what it left out, and the files are gone after
      `files_days`.
      Built 2026-11-26 (1.48.0), with tests on the real worker loop (real job processes) and the
      real coordinator code: common/keep_files.py, worker/files_out.py and agent_files.py,
      coordinator/files.py (schema 36), client/fetch.py, contract schema 20 and the skill. Not
      built: the files on the dashboard (from mockups).
      Run 2026-11-26 (1.48.1) on the real node with a throwaway project: a job that failed with
      exit 3 kept its two screenshots by a `**/*.png` pattern, named the entry that matched
      nothing, and gave the command; `mulebox fetch` put them in `.mulebox/files/<job>/`, which
      git did not list. A passing job's report came back the same way. With `keep_files_max` set
      to 0.25MB from the dev machine, a job of 400 KB kept its two smaller files and named the
      300 KB one as past the cap, also on fetch. A fetch with the pack gone gave `job.no_files`,
      exit 4, with the fix. Found there and fixed 1.48.1: `-o` to a folder that cannot be made
      gave an internal error. The setting was put back and the project reset.
      Done 2026-11-26 (1.48.2): the node's real retention code, on a copy of its store with a real
      job's pack and its own `files_days`, kept the pack 6 days after the job and removed it at 8;
      the real store and pack were untouched, and the copy was removed.
- [x] M24.4 Fair turns between projects: one project's burst of jobs does not hold back another
      project's single job; the line takes the projects in turn, below moving by hand (M14.3) and the
      order rules (M23.3). Built 2026-11-13 (1.17.0): `fair_turns`, off by default, counting what each
      project already runs (design.md, Order of the line), with tests. Open: a real burst of one
      project beside another project's job on the node, the single job taking the next free slot.
      The first drill, 2026-11-14 (1.17.22), found that it did not: with one slot coming free, the
      burst's project ran nothing each time its job ended, tied the single job and won on arrival,
      twice. Fixed 1.17.23 (the project served longer ago goes first on a tie). Done 2026-11-14
      (1.17.23): a burst of four beside one job of another project, `place: turn 1` against turns
      3 and 4, and the single job took the first slot that came free.
- [x] M24.5 One job across slots: named groups of tests (`shards:`) run side by side on free slots and
      machines, and come back as one result with one exit code and one summary.
      Design note 2026-12-01 (1.52.4): design.md, One job across slots, with the user's decisions:
      named groups, a folder of its own per extra shard on a node, every shard run to its end.
      Done when: on the real node, a job of three shards on one branch runs two at once on its
      two slots, one shard failing on purpose leaves the others to finish, `check` gives one
      result with the failed shard's exit code and summary, and `--detach` then `mulebox wait
      <group>` gives the same.
      Built 2026-12-01 (1.53.0), with tests on the real client and coordinator code through a
      local stand-in for ssh, and the node's folders on real git worktrees.
      Done 2026-12-01 (1.53.0) on the real node with a throwaway project of three shards, one
      failing with exit 3: api and e2e ran at once on the node's two slots, api in its own
      `main-...@api` folder; every shard ran to its end; `check` exited 3 with a line per shard and
      api's summary, and `--detach` then `mulebox wait <group>` gave the same. The project was reset.
- [x] M24.6 A pass on GitHub: a mulebox result on an exact pushed commit reported as a commit status
      or check run, so a PR shows it and it can be a required check, with nothing reaching in to the
      node. Built 2026-11-12 (1.14.0): `github_status: true` in `.mulebox.yml`, a commit status
      `mulebox/<job>` posted by the dev machine's `gh` after `check` (design.md, Results on GitHub),
      with tests. Done when: a real pull request shows the status from a real `check`.
      Done 2026-11-13 (1.17.14): on a throwaway draft pull request of this repository, with
      `github_status: true` on a clean pushed commit, a real `mulebox check` passed on the node
      (3m 54s) and the PR showed `mulebox/check` passed; a job `false` beside it showed
      `mulebox/broken` failed (exit 1) on the same commit. The PR was closed, its branch, CI run,
      worktree and the node's project tree removed.
- [x] M24.7 A fix on every error: every error mulebox gives has a stable code and a `Fix:` line with
      the command that fixes it, in the plain and `--json` output; docs/agents.md lists the codes.
      The user's decisions 2026-11-26 (design.md, Errors with a code and a fix): dotted codes,
      JSON on stdout with `--json`, the dev machine's commands and the node's replies first.
      Built 2026-11-26 (1.44.0): common/error_codes.py (one table, 26 codes), `error_code` and
      `fix` on every MuleboxError and `error` reply, client/errors_out.py, contract `errors`
      (schema 18) and the skill, with tests. Done when: through the real CLI on the real node, a
      missing `.mulebox.yml`, an unknown job id, `--on` an unknown node and a node out of reach
      each print their code and a fix that works, and `--json` gives the same on stdout.
      Done 2026-11-26 (1.44.1) through the real CLI on the real node: a folder with no
      `.mulebox.yml` gave `config.missing` and `mulebox init`, exit 2; an unknown job id
      `job.not_found` and `mulebox queue`, exit 4; `--on` a node that does not exist
      `node.unknown` and `mulebox machine list`, exit 4; a node out of reach `node.unreachable`
      and `mulebox doctor`, exit 3; `status --json` and `projects --json` the same on stdout.
      Found there and fixed 1.44.1: a job id of the wrong shape read `request.invalid` with a
      `--help` fix; it is `job.not_found` now.
- [x] M24.9 The node's errors with a code and a fix too (the user's ask, 2026-11-26: what M24.7
      left for later). Built 2026-11-26 (1.45.0): the node's own commands through
      common/error_report.py, the runner hooks and guard in GitHub's job log, and a job that
      could not start ends its log with `[<code>]` and a `fix:` line (common/start_note.py), kept
      by the summary; 57 codes in all, with tests. Done when: on the real node, a job pinning a
      toolchain that does not exist exits 5 with `[toolchain.failed]` and its fix in the summary,
      and a node command with a broken node.toml prints `node.config` and its fix.
      Done 2026-11-26 (1.45.2) on the real node, upgraded to 1.45.1 once its power was back: a job
      pinning node 99.99.0 exited 5, its log and summary ending `[toolchain.failed]` with the
      versions the node has and its fix; `mulebox toolchain list` with a broken node.toml printed
      `node.config` and its fix, exit 2. The drill's project was reset after.
- [x] M24.10 Generated files that go out of date start fresh (the user's ask, 2026-12-03, from a
      shop report of 2026-11-10: kept `.next/types` of a gone route failed the type check on code
      that no longer existed). Built 2026-12-03 (1.59.0): `fresh:` in `.mulebox.yml`
      (common/fresh_paths.py), removed by the worker before the job's files go in, `fresh-v1`,
      `mulebox init` for Next.js, contract schema 25 and the skill (design.md, Paths that start
      fresh), with tests on the real worker loop. Done when: on the real node, a file an earlier
      job left under a `fresh:` path is gone in the next job, the log says so, and the rest of the
      ignored files stay.
      Done 2026-12-03 (1.59.0) on the real node with a throwaway project: a job wrote
      `.next/types/app/gone/page.ts` and `.next/cache/build`; the next job's log said "started
      without .next/types (fresh:)", the types were gone and the cache was there. The project was
      reset.
- [x] M24.8 A stuck job said as stuck (the user's ask, 2026-11-14): a running job with no output and
      next to no CPU of its own for a while (proposed: 2 minutes) is marked "looks stuck" in
      `mulebox status`, `wait` and `events` (an event of its own), with what it last printed and
      how to look or stop it, so an agent stops waiting on a hung job instead of rerunning it.
      A design note in design.md first. Done when: a real hung job on the node is reported as
      stuck by all three within the limit, and a quiet job that works is not.
      Built 2026-11-15 (1.33.0): judged on evidence, not a timer (the user's ask): output, the
      job's own CPU and the bytes its processes read and write, its services, its download and
      its last line, into `working`, `slow`, `waiting`, `asking` or `stuck` (common/stuck.py;
      design.md, A job that looks stuck). `stuck_after_min` 2 in node.toml, raised per project or
      job in `.mulebox.yml`; `stuck` and `moving` events, `looks` in `status`, contract schema 16;
      on the dashboard, option B of design-system/stuck/ (the user's pick). With tests, and seen in
      Edge on the stand-in data at 1440 and 400 px.
      Done 2026-11-15 (1.33.2) on the real node with a throwaway project: a silent hung job was
      said stuck at 2m 03s in `mulebox status`, as a `stuck` event in `mulebox events` (quiet
      122.6 s) and as a warning in `mulebox wait`; a silent job at a full core stayed `working`;
      a job asking `[y/N]` read `asking` at 2m 24s and showed "Asks for input" on the deployed
      dashboard in Edge; a silent 8 KB/s download read `slow`, not stuck (1.33.1 and 1.33.2 came
      from it). The drill's project was removed from the node.

## M25: Several nodes (the user's ask, 2026-11-14)
How work spreads over several nodes, and what reaches each of them. Design: design.md, Which node
runs a job.
- [x] M25.1 `--on <node>` for `check`, `run` and `warm`: that node alone, refused at once for an
      unknown node or one without the job's needs, a result counts only from that node, and a
      coordinator too old to keep it cancels the job. Built 2026-11-14 (1.21.0), with tests. Done
      when: a real job sent `--on` the Mac waits for it with the Linux node free, and runs there.
      Done 2026-11-14 (1.22.2): with the Mac drained and the Linux node free, a job sent `--on` the
      Mac waited, its reason naming the Mac alone; resumed, the Mac ran it (`uname`: Darwin).
- [x] M25.2 Of free nodes on one level, the branch's node goes first, then the one with more free
      slots, 10 s at most; every wait, priority's too, counts from the first time a node left the
      job (schema 23). Built 2026-11-14 (1.21.0), with tests. Done when: on two real nodes, a
      branch's next job goes back to the node that ran it, and with no such node to the one with
      more room. Done 2026-11-14 (1.22.2), the Mac and the Linux node both `normal`: a new
      branch's job went to the Linux node with 2 slots free against the Mac's 1; a branch last run
      on the Linux node went back there with 1 slot free against the Mac's 2.
- [x] M25.3 GitHub runs on one node: a runner label of its own in `runs-on:`, written down in
      docs/install.md. 2026-11-14 (1.21.0), docs only: it is how GitHub picks runners already.
- [x] M25.4 `mulebox project reset` and `clean` reach a project's folders on every node, not only
      the coordinator's. Found on the first Mac node, 2026-11-13. Built 2026-11-14 (1.22.0): an
      order per online node on its claim or heartbeat reply (schema 24), each node's answer
      printed under its name, `reset --yes` held on every node until all answered, the old path
      for an older coordinator; tests with the real coordinator, worker and client code.
      Done 2026-11-14 (1.22.0): on the real node, a dry-run `clean` and `reset` answered under the
      node's name through orders, and `reset --yes` of a throwaway project removed its folder in
      2 s. Only one node was online, so a second node's answer is covered by tests.
- [x] M25.5 `cache-cocoapods` keeps CocoaPods' spec index too, not only its downloads: a job's
      `pod install` wrote into the node user's `~/.cocoapods` (seen 2026-11-14). Built 2026-11-14
      (1.22.1): `CP_HOME_DIR` on the same folder as `CP_CACHE_DIR`, with a test. Done when: a
      CocoaPods job on a Mac node leaves the node user's `~/.cocoapods` untouched.
      Done 2026-11-14 (1.22.2): `pod install` of Alamofire on the Mac node wrote the index to
      `repos/` in the project's cache; `~/.cocoapods` kept its 779 files, none changed.
- [x] M25.6 A job goes to a node of another system or architecture than its project was set up
      for, and fails there. Found 2026-11-14: with the Mac node at `normal`, then `fallback` with
      the Linux node full, it took a real project's Linux jobs; one failed in its container, as
      `node_modules` from the Linux node held x86-64 native packages and the Mac's Docker is
      arm64. `fallback` does not keep a node to some projects only. Built 2026-11-14 (1.23.0):
      each worker offers `linux` or `macos`, the coordinator adds the project's system to every
      job's needs (`os:` in `.mulebox.yml`, `any` for none), older workers and clients keep
      working (design.md, Which node runs a job), with tests. Done when: with a Mac node online
      and the Linux node full, a Linux project's job waits for the Linux node.
      Done 2026-11-14 (1.23.1): the Mac node out of dev mode at `normal` with 2 slots free and the
      Linux node full, two jobs of a throwaway Linux project waited ("the machines are busy") and
      ran on the Linux node; an `os: any` job sent beside them ran on the Mac (Darwin arm64). A
      Linux project's job sent `--on` the Mac was refused at once, naming the system.
- [x] M25.7 Dev mode (the user's ask, 2026-11-14, after M25.6's failed job): a node being set up
      or tried out takes only jobs sent to it with `--on`. `dev = true` in node.toml,
      `mulebox setup --dev`, `mulebox machine config --dev on|off` and the settings window; never
      the coordinator's own node. Built 2026-11-14 (1.23.0), with tests; seen in Edge on the
      dashboard's stand-in at 1440 and 544 px in both themes (the Dev state, slots "takes only
      jobs sent with --on", the Dev mode panel and a change pending, then applied). Done when: a
      Mac node set up with `--dev` takes no project's job while the Linux node is full, and runs
      one sent `--on` it.
      Done 2026-11-14 (1.23.1): `mulebox setup <mac> --worker-of <node> --dev` put the Mac in the
      line as `dev`, offering `macos`; a job sent `--on` it ran there (Darwin arm64); with the
      Linux node full and the Mac's 2 slots free, a job with no `--on` waited 22 s and more, then
      ran on the Linux node. Asked from afar, dev mode showed at once. The node was removed after.
- [x] M25.8 Disk use and cleanup on its own (the user's ask, 2026-11-14: the node's disk grew by
      20 GB, 63 GB of it in 144 branch folders). Each node removes branch folders unused for
      `unused_days` (7), keeps each project's latest one, leaves `keep_free` (10%) of its disk free,
      and suggests cleaning a project idle for `idle_days` (14); all node settings, set from afar.
      `mulebox storage`, `mulebox project keep`, `/api/storage`. Docker shown, not cleaned. Built
      2026-11-14 (1.24.0), with tests (design.md, Disk use and cleanup on its own). Done when: on the
      real node the first sweep removes old branch folders, keeps the latest and kept ones and any
      in use, and `mulebox storage` shows what it holds. The Storage view on the dashboard follows,
      from the mockups the user picks.
      Run 2026-11-14 (1.24.1) on the real node: the first sweep, a minute after the upgrade, removed
      the 13 folders a 7-day `project clean` dry run had listed (4.3 GB, free 55 to 60 GB), each
      project's latest stayed, and `mulebox storage` showed every project, the shared folders and
      Docker's totals (these were refused at first: fixed 1.24.1). Open: a keep mark and a folder in
      use seen held back on the node (tests only), and the Storage view.
      1.26.0 (the user's asks after the Storage view, 2026-11-14): most of the 130 folders left were
      of branches already merged and deleted, so a folder now goes as soon as no dev machine has its
      branch; Docker's unused build cache and the images mulebox's jobs no longer use go on their own;
      `max_size`, `warn_size` (agents told), `auto_clean`, a history of every cleanup, and Run now.
      Built with tests. Open: on the real node, gone branches' folders removed by the first sweep
      after jobs carry the lists, Docker freed with base images used that week kept, and the history
      read back.
      The Storage view built 2026-11-14 (1.25.0), the user's picks of the mockups
      (design-system/storage/): a Storage page by project after Machines in the header, a line to it
      in the Disk panel, a Storage tab in the node's settings window, the low-space warning in the
      strip with a review window, the idle-project suggestion on the project's row; with component
      tests, and seen in Edge on the stand-in data at 544 px and wide in both themes. Open: the page
      on the deployed dashboard with the node's real report, a keep and a clean from it reaching
      the node.
      Run 2026-11-14 (1.27.0) on the real node: the first cleanup after the upgrade ran in 41 s with
      no error and is in `mulebox storage --history`; 0 folders (no dev machine has sent its branch
      list yet, and none was 7 days unused) and 674 KB of build cache: of Docker's 6 GB reclaimable
      cache nearly all was used in the last 7 days. 84 untagged images (an Ubuntu base with an
      apt-get layer, no container, 63 of them 11 days old) stayed: `image prune --filter until=168h`
      reclaimed nothing on this containerd image store (a throwaway rebuild left no untagged image
      to try it on: the store dropped the old one at once).
      Tagged images pulled before 1.26 are not in the ledger, so they stay until a job uses them
      again. Why the prune left those images, 2026-11-15 (1.32.4): a project's CI step runs
      `docker build` with no tag, so each run leaves an untagged image whose provenance names its
      commit; `until` counts from when the node stored an image (the oldest on 2026-11-08), not
      from `Created`, which cached steps keep. They go once a week old; the 88 share their layers,
      131 MB in all. Seen on the dev machine's Docker: three such images pruned by `until`.
      Run 2026-11-14 (1.27.2): two branches deleted on the dev machine, their folders removed by the
      node's next cleanup with "its branch is on no dev machine"; agents told of 56 GB over 50 GB.
      Run 2026-11-25 (1.39.1) on the real node with a throwaway project: of three branches deleted on
      the dev machine, a cleanup run from `mulebox storage clean` removed the gone one, held the one
      marked with `mulebox project keep` ("kept by you") and, in a second round, the one a job ran
      in ("a job runs in it"); the new branch stayed as the latest. Docker had been freed by earlier
      cleanups: two images no job used any more (1.3 GB) and 916 MB of build cache. The project was
      reset after.
      Done 2026-11-25 (1.40.1): on the Storage page of the deployed dashboard, in headless Chrome
      (the user's exception for that day, as Edge's extension could not navigate), Keep on a
      throwaway project reached the node ("kept by you"); with two of its branches deleted on the
      dev machine, Run now held both; Stop keeping and Run now again removed both ("its branch is
      on no dev machine") and left the latest. The project was reset after.
- [x] M25.9 Projects down to 10 to 15 GB on a node (the user's ask, 2026-11-14): after 1.27, mulebox
      still holds 56 GB on the node, most of it 131 branch folders of a few projects, about 280 MB each.
      The user wants the projects' share, Docker apart, at 10 to 15 GB. To work out: why so many
      folders count as live (dev machines keep old local branches; lists arrive only from 1.26
      clients), a shorter or size-led rule, and agents asked to check and delete their merged
      branches (the skill). Done when: the node's projects hold 15 GB or less in normal use.
      Found 2026-11-15: the dev machine has 2 or 3 branches per project, so its agents delete them
      already; the folders stayed as lists only came from 1.26 clients (shop had none yet) and the
      node was off overnight. 1.28.0: the page's figure follows a new list at once, `warn_size` 20 GB.
      The first cleanup on 1.28.0 removed 64 folders of gone branches, 17.0 GB, as predicted.
      1.29.0: idle branch folders slimmed after `slim_hours` (12): what git ignores goes, the
      checkout stays, the next job installs again.
      Done 2026-11-25 (1.40.0): the node's projects held 1.9 GB of branch folders and 1.2 GB of
      caches, with real jobs of three projects that day; its free space stayed between 116 and
      121 GB on every day it ran since 2026-11-16, and gone branches' folders left within the hour.
- [x] M25.10 Agents ask for more space (the user's ask, 2026-11-15): from 80% of `max_size` an agent
      asks its user, and with their yes runs `mulebox storage ask`; the owner answers on the
      dashboard's strip (option A of design-system/approvals/, the user's pick) or with `mulebox
      storage approve|decline`, or lets agents' requests apply at once and be recorded (the Agents
      window, `mulebox agents allow`). Every setting change goes into a settings history with who
      asked, why and who confirmed, with Undo (design.md, Agents asking for more space). Built
      2026-11-15 (1.32.0), with tests on the real coordinator code. Done when: on the real node an
      agent's request shows in the strip in Edge, an approval at another value reaches node.toml,
      the agent's next command tells the answer, and the history shows it with Undo.
      Done 2026-11-15 (1.32.1): on the real node, a request from `mulebox storage ask` showed in the
      strip in Edge within seconds; in Review, another value of 22 GB moved the bar and sentence, and
      Approve put `max_size = "22GB"` in node.toml, in force 1 s later, recorded as confirmed on the
      dashboard from its address. A second request declined with a note from the CLI was told once
      in the agent's next command. Undo from the history put node.toml back at 20 GB. Found there and
      fixed 1.32.1: after Approve, Undo appeared under the pointer, so a double-click took the yes
      back; Undo now waits 1.5 s, and the stepper takes the place of "Another value". The same
      deploy showed an open page reloading itself on the upgrade (1.31.0).

## M26: Agents read everything (the user's ask, 2026-11-26)
From a review of how well an agent can find and use each feature from the command line, after
contract schema 22 (1.51.0) closed the contract's and skill's gaps.
- [x] M26.1 What an agent can parse, built 2026-11-26 (1.52.0), with tests: `mulebox history`
      (the dashboard's History filters, coordinator/history_api.py), `--json` with one end object
      on `check`, `run`, `wait`, `cancel`, `ok`, `fetch`, `hold` and `logs` (client/json_end.py),
      notices in it with their kind, `tests`, `keep` and `files` in the `finished` event, "for
      the owner:" before every fix that undoes an owner's choice, `machine list --json`, and
      `doctor` naming a node that drains, is in dev mode or rests. Contract schema 23. Done when:
      through the real CLI on the real node, `check --json` of a passing and of a failing job
      gives the result with its tests and summary on stdout and the log on stderr, `history
      --result failed --json` lists that failure, and an agent's next command after a detached
      job gives its result as a notice in `--json`.
      Done 2026-11-26 (1.52.2) on the real node with a throwaway project: `check --json` of a
      passing job gave outcome, exit 0 and its 3 tests on stdout, its log on stderr; of a failing
      one exit 3 with its summary lines and kept files; `history --result failed --json` listed
      that failure; a detached job's result came back as a `finished_away` notice in the next
      `check --json`. Found there and fixed 1.52.1: a notice's kind was overwritten by the job's.

- [x] M26.2 Agent trials of the new features (the user's ask, 2026-12-01: can an agent use them
      from the skill alone?). A Claude agent and Codex, each in a throwaway project with five
      requests in a user's words (fix a bug, split the suite, bring a report back, JSON, run in
      the background), and a review of the day's code by Sol. Fixed 1.55.0: seven shard bugs
      from Sol's review, `toolchain:` refusing what no job installs, the YAML for `shards:` and
      `keep:` in the skill. Fixed 1.55.1: kept files only from this job, `fetch` lists them.
      Done 2026-12-01 (1.55.1): a second Claude agent did all five from the skill and contract
      alone, with no docs or `--help`; on the real node a job that wrote no report no longer
      brought back an earlier run's. Codex could not follow its jobs: its sandbox blocks the
      ssh control socket of the user's ssh config.
      Fixed 2026-12-03 (1.59.3): mulebox's ssh uses a connection of its own where that socket
      cannot be made. In Codex's sandbox, with no shared connection open, 1.59.2 exited 3
      (`cannot bind to path ... Operation not permitted`) and 1.59.3 ran and followed a job to
      its pass.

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
- [x] M27.1 Design note in design.md, Remote access through a relay, with the decisions here: the
      threat model (a VPS or CDN owner, a stolen dev machine or device key, a hostile remote
      worker), the messages allowed remotely, the numbers. The relay and the coordinator's gateway
      in Rust, with rustls (the user's decision, 2026-12-06; M28).
      Written 2026-12-06 (1.60.4). Done 2026-12-06 (1.60.5): the user took all seven points as
      proposed (an egress proxy keeps remote jobs off the home network, the gateway's own system
      user, a device's projects those it ran at home, one 2FA secret per owner, no dashboard from
      away in M27, Apple jobs from away refused, a Linux coordinator first).
- [x] M27.3 Inner TLS 1.3 with mutual certificates (the user's pick, after Sol): mulebox's own
      private trust root on the coordinator, a certificate per device and per node, keys pinned,
      fresh session keys on every connection and every hour, no early data or session tickets.
      Post-quantum (the user's decision, 2026-12-06; design.md, Post-quantum): the hybrid
      `X25519MLKEM768` key exchange required, the algorithm named in every certificate, a trust
      root that can be rotated, and `doctor` warning on a classical SSH key exchange.
      Built 2026-12-06 (1.63.0): crates/mulebox-tls (rustls with aws-lc-rs, rcgen): the root,
      certificates per role by extended key usage (a device's cannot serve, the gateway's cannot
      log in), fingerprints of the whole public key, the gateway pinned, `check_session` and
      `peer_fingerprint` after the handshake; 20 tests run real handshakes in memory, each refusal
      asserted by its reason. `doctor` reads the agreed SSH key exchange (client/ssh_kex.py) and
      found the dev machine's on a classical one, as macOS lists it first. Reviewed by Sol: three
      fixes (a jump host's exchange read as the node's, a suggested line older OpenSSH refuses, a
      certificate 5 minutes past 90 days). Done when: CI's rust job and a binaries run build it
      on all four machines. Done 2026-12-06 (1.63.1): CI on the branch passed, the rust job on
      Linux and macOS for x86 and ARM, and the binaries workflow built the static Linux binaries
      with the crypto library in the workspace. The coordinator's keys under a user of their own
      moved to the gateway (M27.6).
      The coordinator's keys in a service user of their own, out of reach of jobs.
- [x] M27.4 Pairing on the LAN only, over the SSH the dev machine already trusts: the device makes
      its key itself, the coordinator signs it, fingerprints shown on both sides. 2FA by an
      authenticator app (TOTP), set up on the node and checked by the coordinator, never the relay.
      Asked once: a device stays trusted while it is used, until 30 days unused or 90 days in all
      (then a pairing at home again); a code is asked again only for what raises exposure. A
      revoked device is refused at once and its live sessions closed.
      Built 2026-12-06 (1.66.0), with tests (design.md, Pairing as built):
      crates/mulebox-gateway (the root made at the first pairing, the devices table with its
      trust, signing, one TOTP secret per owner with a code used once and 5 wrong then 15
      minutes locked out, revocation, an audit record of each), crates/mulebox-link (the
      device key and the QR code), `mulebox remote pair|list|status|revoke` on the dev machine
      and `mulebox remote-gateway` on the node, over the user's own SSH. The Rust tests move the
      clock by hand (code window, reuse, lock-out, trust expiry); a Python test pairs end to end
      with the real binaries and a stand-in for ssh; a certificate it signs logs in to the
      gateway's TLS. Open: the one sudo step on the node (docs/install.md, Pairing a dev
      machine), the binaries on both machines (`mulebox setup` installs them since 1.68.0), and
      closing live sessions on revocation, which needs the gateway's service (M27.6).
      1.67.0 (the user's decision): the sudo step's last line, `mulebox-gateway ... init`, makes
      the root and the 2FA secret at the node's terminal, kept once a first code came back; the
      gateway's own store never makes a secret at pairing (`remote.two_factor_unset`), so no
      job can set 2FA up before the owner, also after `reset-2fa`. With tests.
      Open (the user's call, 2026-12-06, to think over later): which projects a device may use
      from away. Pairing gives every project in the node's history, from any dev machine or CI,
      drill projects included (about 90 on the real node); a narrower rule, such as projects
      this device sent jobs for lately that still have a folder, is not decided.
      Done when: on the real node with the gateway's user made, the init line shows a QR code a
      real authenticator app takes and keeps the secret with its code; `mulebox remote pair`
      from the dev machine at a terminal shows matching fingerprints, and a code pairs the
      device; a second device pairs with a code and not
      with a used one; five wrong codes lock pairing; `remote list` shows both and `remote
      revoke` refuses one; the store is unreadable to the node's user.
      Done 2026-12-06 (1.68.1) on the real node: `mulebox setup` put both programs in place from
      the 1.68.0 release, checked by SHA-256; the sudo step made the gateway's user, its 0700
      store, root's copy and the sudo rule (checked by `visudo`); the init line's QR code went
      into the owner's authenticator app and its code kept the secret. `mulebox remote pair` on
      the dev machine showed the same fingerprints on both sides and paired with a code. A second
      device, a throwaway container: five wrong codes locked codes for 15 minutes, a sixth was
      refused; after the lock it paired with a fresh code, the same code was then refused;
      `remote list` showed both, `remote revoke` made it revoked and its status said so. The
      node's user cannot list the store, and sudo allows it only the exact `request` line. The
      container and its image were removed.
- [x] M27.9 Away mode: off by default. `mulebox away on --for 12h` (at most 7 days) switches two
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
      Done 2026-12-08 (1.79.1): the owner ran `relay install` of 1.79.1 on the VPS (the rule
      passed `visudo -c`; `sudo -n -l` lists exactly its three lines), then `mulebox away on
      --for 1h --vps <vps>` with one code turned both on, the gateway reaching the relay; a job
      sent through the relay ran walled (PyPI 200 through the proxy; router, node and any direct
      connection refused); `mulebox away off` turned both off and the relay's name answered 404.
      No password for on or off.
- [x] M27.19 `relay install` on an installed relay says what fits (found 2026-12-07, upgrading
      the owner's relay from 1.69.1 to 1.77.5): its last lines still say "next: `mulebox relay
      home add <home>` gives your coordinator's token", which on a relay with a home would make a
      new token and cut the coordinator off. With homes already there it names them and says the
      relay kept them; with none, as today. relay.md gains a short "Upgrading the relay" (the
      install's options are in /etc/mulebox-relay/installed.json, the certificate under
      /etc/mulebox-relay/tls/, read by root). Done when: a second install on a relay with a home
      says nothing of `home add`, and relay.md's upgrade steps are the ones used.
      Done 2026-12-08 (1.79.4): the closing lines fit the relay's state, with a test; relay.md's
      upgrade steps are the ones the owner ran for 1.79.1.
- [x] M27.12 A key of mulebox's own on the dev machine (the user's decision, 2026-12-06, after
      Sol and Fable): `mulebox setup` makes `~/.mulebox/keys/device` and adds it to the node's
      authorized_keys as `command="... ssh-gate --device <name>",restrict`, like a worker key, so
      mulebox's daily commands no longer run on a key that gives a shell. A LAN device role in
      principal.py, wider than a remote device's (job control, holds, queue rules) but never the
      owner's; the dashboard tunnel allowed to the dashboard's port only (`permitopen`). The
      user's own SSH key and `ssh` use stay as they are; setup and upgrades keep using them.
      Done when: on the real node, `check`, `wait`, `logs` and the dashboard tunnel work through
      the new key, a shell, another port and an owner-only request through it are refused, and
      removing its line cuts that dev machine off.
      Built 2026-12-06 (1.65.0), with tests: coordinator/device_keys.py (the line, the gate's
      commands) and device_gate.py (`ssh-gate --device`, `authorize-device`), sharing
      coordinator/authorized_keys.py with worker keys; a `lan-device` role in principal.py, every
      message type decided (design.md, A key of mulebox's own); `mulebox device add|list|remove`
      and `mulebox setup` adding it (client/device_key.py); `device.toml` beside client.toml
      (common/device_config.py), ssh with only that key and a shared connection of its own
      (common/device_ssh.py); owner commands over the user's own login.
      Done 2026-12-06 (1.65.0) on the real node, deployed with `setup --queued`: `mulebox device
      add` made the key and its line; a throwaway job's `check`, `wait`, `logs` and `status` went
      through `ssh-gate --device` (seen in the node's process list), the job recorded with the
      device's name; `mulebox dashboard open` through the key answered 200. Through the key a
      shell, a terminal, another command, a forward to port 22 ("administratively prohibited"),
      `-R`, and owner requests (asks undo, machine remove, a node setting) were refused with
      `device.key_refused`. With its line taken off, the dev machine was cut off ("Permission
      denied"); the line was put back. Found there and fixed in 1.65.0: with the line off, ssh fell
      back to the `IdentityFile` of the user's config and got in with the shell key; device calls
      now read no ssh config. Not run on the node: `mulebox fetch` through the key (tests only).
Left out: hole punching (it opens a way into the home network and fails on filtered networks),
the dashboard served from the VPS (a hacked VPS could serve its own page), other people's
workers. A phone app later needs its code from somewhere other than the relay.
- [x] M27.6 The coordinator's gateway, its keys under a system user of its own (from M27.3): dials out to the relay only while away mode is on, checks
      each device against its devices table on every request, passes the device's identity to
      every handler, counts each device's uploads at once, queued jobs and watch streams, and
      writes an audit log (device, message, project, snapshot digest, outcome).
      Built 2026-12-06 (1.70.0), with tests (design.md, The gateway as built): `mulebox-gateway
      serve` as its own systemd service, away mode's lock (`mulebox remote-gateway away
      on|off|status`, `limits`), the home token by `relay set` from the terminal, a relay token
      per device at pairing, crates/mulebox-remote (the inner frames, the relay dial, the
      device's side), the coordinator's remote entry on a Unix socket, the `device` principal
      with replies filtered to its projects, `mulebox-link call`. Tests drive device, relay,
      gateway and coordinator in one process (a relay that changes or adds bytes breaks the
      inner TLS) and with the real binaries and store (a device revoked mid-stream cut off,
      what is not open refused, a device over its queued-jobs limit, away mode off).
      Not yet: `stats`, `usage` and `storage` from away (not filtered by project), staging disk
      per device. Done when: on the real node with the owner's relay, after the sudo steps in
      install.md (The gateway's service) and a pairing, with away mode on, `mulebox-link call
      rpc` of a `queue` request from a network away from home answers; the relay's log shows
      only its own lines; a revoked device is cut off mid-`watch`; and away mode off ends the
      connection, the relay answering 404 for the device.
      Found in review, 2026-12-06, fixed 2026-12-07 (1.71.0): the sudo rule of M27.4 let anything
      running as the node's user, jobs included, send `away_on` and raise limits through
      `request`. The gateway now takes both only with the owner's 2FA code (exposure.rs; `--code`
      or asked at a terminal by `mulebox remote-gateway`); away off, status, lower limits, revoke
      and `relay_forget` pass without one. With tests on the request path and end to end.
      Done 2026-12-07 (1.71.2) on the real node with the owner's relay behind Cloudflare: after the
      sudo steps (as one script the owner ran) and a pairing, with away mode on (its 2FA code
      asked), a `queue` request through `mulebox-link call rpc` answered (5 to 13 s a call, new
      session each time: the network's, M27.7 holds the session); the relay saw the dev machine at
      its public address. The relay's log held only its own lines (device, a short token hash,
      address, bytes, seconds, why it ended). Revoked mid-watch, the session was ended by the
      gateway at once (`remote.revoked`), but `mulebox-link` waited for its open stdin: fixed
      1.71.2. With the relay off, the device got 404 (`remote.away_off`). Away mode off with the
      relay on is left to the end-to-end test with the real binaries, and the hotspot run was
      waived by the owner: the requests already crossed the internet both ways.
- [x] M27.17 The gateway upgrades with no password (the user's ask, 2026-12-07; design.md,
      Upgrading the gateway with no password): a signed manifest per release, signed on the
      maintainer's machine after checking CI's attestations; `mulebox-gateway-upgrade`, a root
      program with one sudoers rule, that verifies and installs only newer genuine releases,
      switches back by itself when the service fails, and upgrades itself; setup stages a
      release and runs it; installed once with one sudo line. Done when: on the real node, after
      the one-time line, `mulebox setup` from the dev machine upgrades the gateway service to a
      new release with no password, a tampered binary or manifest is refused with nothing
      changed, and the same version again does nothing.
      Built 2026-12-07 (1.76.0), with tests: crates/mulebox-release, tools/sign_release.py,
      `mulebox-link verify-release`, setup's step (client/gateway_upgrade.py); the two keys made
      on the maintainer's machine, the spare to go offline. Run 2026-12-07 (1.76.1) on the real node: releases 1.76.0 and 1.76.1
      signed on the maintainer's machine after their attestations passed; the owner ran the
      one-time line once; `mulebox setup pc` then upgraded the gateway's service from 1.71.1 to
      1.76.1 with no password (the service active, no crash restart); the same version again said
      `already`; a swapped binary and an edited manifest were each refused (exit 4) with nothing
      changed; the upgrader with an argument needs a password. Done 2026-12-07.
- [x] M27.18 Signing a release downloads almost nothing (the user's ask, 2026-12-07, after
      signing 1.76.0 took most of an hour on a network slow to GitHub's files): binaries.yml also
      attests each plain binary and publishes its SHA-256; tools/sign_release.py fetches only the
      attestation bundles by digest (`gh attestation verify --bundle`), pinned as today, and signs
      the manifest from those digests, never downloading a binary. Done when: a release is
      signed with under 1 MB downloaded, and a digest with no attestation of this workflow, tag
      and commit is refused.
      Built 2026-12-09 (1.84.0), with tests. `gh attestation verify` needs the file, so the check
      is sigstore-python's `sigstore verify github` by digest (the user's choice). binaries.yml
      attests the plain binaries in each target's statement, and the script reads their digests
      from it. Seen on v1.83.0's real attestation: the right tag and commit accepted (12 KB), a
      wrong commit, a wrong tag and an unknown digest refused, and a statement with no plain
      binaries refused.
      Done 2026-12-09: v1.84.1, the first release built this way, signed in one minute with 48 KB
      of checksums and attestations fetched and no binary; the gateway's x86_64 Linux binary
      downloaded afterwards matched its entry in the manifest.

- [x] M27.14 Projects from away, picked by the owner (the user's decisions, 2026-12-07; design.md,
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
      Done 2026-12-20 (1.150.6) on the real node through the real relay, the owner giving the
      codes: the list set to two scratch projects with one code; one of them ran from away with
      no code (walled, 6 s); a third refused with `remote.code_needed` before any upload, then
      added by one code with its job, and its next job asked none.
- [x] M27.8 Remote jobs always run isolated in a container, whatever `.mulebox.yml` says, with no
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
      service itself could not reach the router; nothing left behind. Seen 2026-12-20 (1.150.5)
      through the real relay with the owner's permission (one code): a compose project's job
      reached its service by name and PyPI through the proxy; from the service the router and
      the node refused directly and by the proxy, each refusal in the job's log. Open: stage 3.
      Stage 3 tried on the node 2026-12-21 (design.md, Compose from away, stage 3, reviewed by
      Astra): BuildKit's rootless image on a walled network, RUN lines out only through the proxy,
      the router and the node refused; it needs an AppArmor rule on Ubuntu 24.04, which the owner
      installed with one sudo line. Built 2026-12-21 (1.162.0), with tests: walled_build.py and
      builder_options.py (mulebox's own seccomp profile, no capability but SETUID and SETGID),
      build_context.py (links never followed), build_archive.py (the image checked before
      `docker load`), builder_probe.py (`walled-build` offered once a real build passed),
      apparmor_rule.py with the line in `mulebox setup` and the script of `remote setup`, a line in
      `doctor`; walled networks keep nothing of a project's `enable_ipv6`, `ipam` or
      `driver_opts` (Astra's review).
      Seen 2026-12-21 (1.162.0) through the real relay with the owner's three codes: a
      Laravel-style project (its own Dockerfile with apt and composer, a Postgres service) passed
      from away in 3m 11s, built in its walled builder; apt and composer reached the internet
      through the proxy, the router and the node were refused from a RUN line, each refusal in the
      job's log; its service reached the database by name; no builder, image, container or volume
      left after. Done 2026-12-21 (1.162.1).

- [x] M27.24 Pushed, not asked (the owner, 2026-12-26: "always use websocket"). What still asks again and again: an open job's page
      (5 s), another machine's graphs (2 s), Settings history and the Remote access page (5 s), Statistics, Usage and Storage (about a
      minute), a node in another place asking for work (5 s, through the relay), and commands that wait (`hold`, `setup`, `machine drain`). Each
      told by a stream that is open anyway, asking only against an older node. GitHub is asked every 10 s and stays so, as it
      cannot reach a node at home. Done when: with the dashboard open on each of these pages for a minute the node gets no repeated request.
      The dashboard's pages built 2026-12-28 (1.210.0), with tests. Measured the same day on the deployed dashboard (1.210.0): Statistics,
      Usage, Storage, Remote access, Machines and a running job's page asked for nothing in 30 s each, Settings only once in 60 s, as a job
      started. Closed by the owner the same day; what is left is in the
      parking lot.
- [x] M27.23 Docs, wiki, website and pictures brought up to date (the owner, 2026-12-26), after M27.22 and M16.23's Settings
      view, and before the next release (the owner, the same day: no release until it is done): every explanation checked against
      what mulebox does now, the new features added (downloads in line, the icon and its name, History, the dashboard from
      away), every picture retaken. Done when: each page was read against the code and each picture is of the released version.
      Done 2026-12-28 (1.207.1): every change since 1.196.5 looked up in the README, the guides and the website, what was missing
      written, and all 48 dashboard pictures retaken, which showed a real bug (Settings empty in a low window, fixed). Left then: the
      icon's pictures, `bar-panel.png`, `bar-menu.png` and `bar-cancel.png`, are of 1.198.0, before History; they need the GNOME container on the node
      (221 MB to download). The four pages not read whole then were read against the code the same day (1.209.2).
      Done 2026-12-28 (1.211.1): the icon's three pictures retaken in GNOME 46 on the node, of 1.211.0, with History; nothing left there.
- [x] M27.20 Upgrading the node from away (the user's ask, 2026-12-09). Today a device from away
      may not upgrade a node (`upgrade` and setup are the owner's, over ssh at home). A paired device
      asks, with one 2FA code, for the node to upgrade to a version; the relay carries only that
      request and the answers, never a file. The node fetches the release itself (the GitHub
      release), installs only one whose manifest the owner signed and never one older than
      it runs, upgrades when idle as `setup --when-idle` does (programs and the gateway included),
      keeps the 60 s trial that puts the version before back, and reports each step and the end
      through the tracked upgrade of M32, which the device follows (`mulebox remote upgrade
      <version> --code`, `--detach`). No ssh and no shell from away. Needs a design note first
      (who may ask, what the node may fetch from where, the upgrader's rights, a node that does
      not come back). Done when: from a network away from home, through the real relay, the node
      upgrades to a signed release, the device sees each step and "upgraded", a downgrade or an
      unsigned version is refused, and a trial that fails leaves the version before running.
      Design note 2026-12-21 (1.155.2): design.md, Upgrading the node from away, with Astra's
      review folded in. Decided by the owner: GitHub only (a dev machine installed from PyPI is
      fine, the node never installs from there); every Python dependency hash-locked in the signed
      manifest, at home too; a jump across a store change goes ahead, the store copied first so a
      failed trial always comes back working (a node away cannot be reached if left broken).
      Done when, also: a failed trial across a store change comes back with its store.
      Step 1 built 2026-12-21 (1.156.0), with tests: the wheel attested and put on the GitHub
      release (release.yml's attest and github jobs); the manifest's `mulebox` entries, the wheel
      and the dependency lock (tools/sign_wheel.py); every dependency hash-locked
      (mulebox/machine/requirements.lock, tools/lock_deps.sh) and installed with
      `--require-hashes` at home too. Step 2 built 2026-12-21 (1.157.0), with tests: a jump
      past the store's floor keeps the store for the trial and a failed trial puts it back
      (services/store_copy.py), a job lost to it said so (coordinator/went_back.py). Released 2026-12-21 as v1.157.0:
      the wheel on the GitHub release, the signed manifest naming it (GitHub's digest) and the
      lock (the tag's file's digest). Step 3 built 2026-12-21 (1.158.0): `mulebox-link` on every
      node (client/setup_rust.py). Step 4 built 2026-12-21 (1.159.0), with tests: the release
      row (coordinator/upgrade_release.py), the node's waiter fetching and checking the release
      itself (worker/upgrade_fetch.py, release_fetch.py). Step 5 built 2026-12-21 (1.160.0), with
      tests: the gateway's `upgrade` request (serve/upgrade.rs: checked with the node first, then
      the code, the audit log, passed on without it), the coordinator's `release_check` and
      `follow`, a device's row its key's alone (principal.py). Step 6 built 2026-12-21 (1.161.0),
      with tests: `mulebox remote upgrade <version> --code -` (client/remote_upgrade.py), the
      skill (contract 52). Not built: `--repair`. Released 2026-12-21 as v1.161.0, the node and the gateway on it.
      Seen 2026-12-21 through the real relay, with one code from the owner: `mulebox remote
      upgrade 1.161.0` refused (`upgrade.not_newer`) before any code; `1.161.2` stopped at
      `remote.code_needed`, then with the code the node fetched and checked v1.161.2 from
      GitHub itself, waited for a running job, installed, passed its trial and upgraded the
      gateway; the device followed each step through the restart to "upgraded", and the
      gateway's audit log holds `upgrade_asked` with the device, node and version. Found there:
      `away on --code -` sent `-` as the code (fixed 1.161.1), the card did not say the upgrade
      came through the relay (1.161.3). Open: an unsigned version refused and a failed trial
      coming back, through the relay.
      Seen 2026-12-21 through the real relay, 1.161.3 to 1.161.4: the unsigned 1.161.4 refused
      with `upgrade.not_signed` before anything was installed, then, signed, installed from away
      (design.md, Seen on the real node). A failed trial through the relay is left to the
      installer's tests, as it would need a broken release published for good (the owner's
      decision, 2026-12-21). Done 2026-12-21 (1.161.5).

- [x] M27.11 The owner's own nodes elsewhere as workers through the relay: each with its own
      certificate, bound to the jobs it claimed, a list of projects it may run, and no `[job_env]`
      secrets unless allowed.
      Checked with a stand-in for the second node (the owner's idea, 2026-12-22): an Ubuntu 24.04
      container with systemd on the dev machine's Docker, new connections to private addresses
      refused by its own iptables, so the coordinator is out of reach on the LAN and only the
      internet, and so the relay, is left. Tried the same day: system and user services run, the
      node's dashboard does not answer, the internet does. Set up with `--dev`, so it takes no
      job but the drill's; removed after. It cannot show a slow or distant line.
      Design note 2026-12-22 (1.162.11): design.md, Nodes in other places, with the owner's
      choices: projects picked per node, a switch of its own apart from away mode, a job only that
      node can run goes at once and one home could run only when home cannot start it within 5
      minutes, home's secrets never sent. Six steps there. Step 1 built 2026-12-22 (1.163.0), with
      tests: the role, its certificate, its projects and the gateway's switch. Step 2 built 2026-12-22 (1.164.0), with tests: `mulebox remote
      nodes on|off`, the relay kept running and back after its VPS restarts. Drilled
      the same day on a throwaway Ubuntu with systemd and real sudo: past away mode's end and a
      restart the relay ran on, with the switch off it stopped and stayed off, and sudo refused
      every other command. Step 3, first part, built 2026-12-22 (1.165.0),
      with tests, one end to end through the real relay and gateway: the worker's link (`relay =
      true`), and its certificate renewed by itself (1.166.0). `mulebox remote add-node`
      built the same day (1.167.0), with tests, not yet run on a real machine. Step 4,
      first part, built the same day (1.168.0), with tests: the order per system and when a job
      leaves home (`mulebox nodes order`); second part (1.169.0): a node picked for one job
      with why (`--prefer`, `mulebox nodes pick`) and what agents may pick (`mulebox nodes
      agents`); last part (1.170.0): every node measured against a job (`mulebox nodes for`),
      estimates by the order, and why a job went where it did (Fable's review
      fixed 1.170.1). Step 5, first page, built 2026-12-23 (1.171.0), with tests: "Where jobs go"
      in Settings under Nodes, with the code asked in place, in place of a node's Priority; seen in
      a browser against the dev server's `where` scene at desktop and phone width. Second part
      (1.172.0): why a job went to its node on its card, waiting row and page, and an agent's waiting
      pick answered under To answer; seen the same way. Third (1.173.0): an agent's suggested order,
      answered there, on the page or in the terminal. Fourth
      (1.174.0): the lines board. Fifth (1.175.0): the skill, contract 54, and
      `--priority` gone. Step 5 is built; open: step 6.
      Picked 2026-12-22 (the owner) from design-system/m27/placement.html, all Fable's: a "Where
      jobs go" page under Nodes, A, a list per system tried from the top, in place of `priority`;
      agents pick a node with a reason by default; the 2FA code only for what sends more source
      away from home. Done when, also: an order set on the deployed dashboard is the one jobs
      follow, and each job says why it went where it did.
      Picked 2026-12-22 (the owner) from design-system/m27/route-map.html, Fable's: A, a lines
      board in place of the Remote access page's picture of the route: a row and a line into the
      relay for each machine away, under the switch that lets it in, home as a closed box, beads
      only while bytes move. Built with step 5. Done when, also: on the deployed dashboard, with
      the stand-in node on a job, its line moves and says which job, and stands still when idle.
      The rule is only the default (the owner, 2026-12-22): an agent sees every node measured
      against its job (`mulebox nodes`) and may choose one for its own jobs, with its reason kept.
      Done when, also: from the skill alone an agent picks the stand-in node for a stated reason.
      Done when: from such a node, a job of an allowed project runs through the real relay and
      its result comes back; a project not on its list is never given to it; a job it did not claim
      is refused to it; it gets no `[job_env]` value that was not allowed; and once revoked it is
      cut off.
      Step 6, the drill, run 2026-12-23 (1.175.1 to 1.175.5) with the stand-in through the real relay
      and gateway, added by `mulebox remote add-node` on its first real run: a job of the allowed
      project ran and passed; a project not on the list was refused; with the node's own certificate a
      home job's result, log and files, and a claim in the home node's name, were refused; the home
      node's `[job_env]` did not reach it; the wait set on the deployed dashboard (10 minutes) was
      followed, a gate moving to it with "no node before it could start it within 10m 00s"; the lines
      board moved while bytes did and stood still when idle; a fresh agent with the skill alone
      picked it, with why, for a machine with no Docker; revoked during a transfer, it was cut off
      within seconds and its job interrupted. Found and fixed: no claim answered once a branch had
      been deleted (1.175.3), a request over 256 KB dropped by the gateway, so no large file came
      home (1.175.4; 6 MB checked by its SHA-256 on 1.175.5). Seen, not changed: such a node fetches
      the whole snapshot for every job, also with no file changed.
- [x] M27.21 Transfer progress through the relay (the user's ask, 2026-12-09): a snapshot or delta
      sent to the node and files fetched back show their progress where the owner and the agent
      look: the CLI (bytes of the whole, speed, time left, a resumed chunk said so; `--json`
      progress events for agents), the job's card while it uploads ("sending 12 of 40 MB") and
      M27.10's Active now. Needs the gateway to report bytes per transfer (M27.10 lists it).
      Done when: from away, through the real relay, a large `check` and `fetch` each show their
      progress in the terminal and on the dashboard, and a drop mid-way shows the resume.
      Part 1, the terminal, built 2026-12-20 (1.151.0), with tests (design.md, Transfer
      progress): client/transfer_progress.py for uploads, deltas and fetches, `--json` events
      and `transfers`, the skill (contract 51). Seen the same day from the dev Mac through the
      real relay: a 1 MB snapshot said its bytes, speed and time left every 10 s, "handed to the
      link" once all of it was in the socket buffers, resumed at 917.5 KB after the link was
      killed, and ended "done in 1m 12s"; a `fetch --json` gave its events and `transfers`, its
      file matching the node's sha256. The node's count built 2026-12-20 (1.152.0), with tests:
      coordinator/transfers.py, `transfer` in `status` and the queue, the client showing the
      node's count during an upload (client/node_count.py). Seen 2026-12-20 (1.152.1) through
      the real relay: `status` said a 1 MB upload at 72% as it moved, and the client "all 1.0
      MB handed to the link; the node has 655.4 KB" (1.152.0 counted only a megabyte at a time,
      fixed). Mockups 2026-12-20 (1.152.2): design-system/m27/transfer-progress.html, options A
      to C, Fable's pick A (a sending line with a meter under the waiting row's name). Picked
      2026-12-20 (the owner): A's line on the waiting row, C's route on the job's page (it
      tells a relayed job apart at a glance), A's meter in it, relay mark 1; a fetch the same
      route reversed. Built 2026-12-20 (1.153.0), with tests (design.md, Transfer progress,
      part 3): the node's dropped state, quiet time and own speed, `via_relay` kept per job,
      the line, the route and the mark; seen in Edge against the dev server's `relay` scene at
      1432 and 390, dark and light. Open: Active now (M27.10) and the done-when.
      Done 2026-12-20 (1.153.4): from the dev Mac through the real relay, on the deployed
      dashboard in Edge. A 4 MB delta showed its sending line moving on its own (1.153.1: the
      queue's redraw mark had no transfer), the link cut at 459 KB said "dropped" and "resuming
      the upload at 589.8 KB" in the terminal and "resumed after a drop" on the row (1.153.1: a
      resume refused while the node still read the old stream had sent the whole snapshot). A
      1.5 MB fetch drew the route node to device with its bytes, speed and time left, cut at
      262 KB and resumed, "Resumed after a drop, with nothing sent twice" (1.153.2: the node
      counted a fetch by what it wrote into the buffers, now by what the device says arrived;
      1.153.3: the speed between the relay's bursts; 1.153.4: no speed said during a stall);
      every fetched file matched the job's sha256. Active now is M27.10's.

## M28: mulebox in Rust, piece by piece, to 2.0 (the user's decision, 2026-12-06)
Rust from the relay and gateway (M27) on, then the rest of mulebox moved over one part at a time,
slowly; 2.0.0 when no Python is left at running time, declared by the user. Why: memory-safe TLS
on what faces the internet, a CLI that starts in milliseconds (Python takes about 0.2 s a command,
measured 2026-12-06), less memory on nodes, one binary to install, more caught before it runs.
Every step ships on its own: old and new parts speak the same versioned messages
(common/protocol.py), and a part moves only once it gives the same output, `--json` and exit codes
as the one it replaces. AGENTS.md's rules (file size, one job per module, tests) hold for Rust too.
- [x] M28.1 Rust in the repository: a cargo workspace, CI on Linux and macOS for x86 and ARM,
      clippy and the line-count check, release builds and attestations. Not cargo-dist: it takes
      the version from Cargo.toml, and the version lives in VERSION only; a workflow of our own
      builds and attests instead. Built 2026-12-06 (1.62.0): Cargo.toml and rust-toolchain.toml
      (Rust 1.93.0), crates/mulebox-common (the version from VERSION) and crates/mulebox-relay
      (`--version` only until M27.5), `unsafe` forbidden and clippy pedantic as errors; CI's
      `rust` job on ubuntu-24.04, ubuntu-24.04-arm, macos-15 and macos-15-intel; `.rs` in the
      line-count check; .github/workflows/binaries.yml builds static musl binaries for Linux and
      macOS ones on x86 and ARM, with build provenance, on a tag or by hand. Done when: CI's rust
      job passes on all four machines, and a run of binaries.yml by hand gives four binaries that
      print 1.62.0 and pass `gh attestation verify`.
      Done 2026-12-06 (1.62.1): CI on 1.62.0 passed, its rust job on all four machines; a run of
      binaries.yml by hand built the four, each checked against its SHA-256 and passing `gh
      attestation verify` (this repository, binaries.yml on main, commit 217810d); the macOS ARM
      one ran here and the static Linux one on the node, both printing 1.62.0. One verify, just
      after the upload, failed and passed on asking again.
      1.62.2 (the user's decisions): one version for everything, protocol versions apart from it
      (design.md, Remote access, Versions); `cargo deny` in CI (deny.toml) and Dependabot; Rust
      1.100.1.

- [x] M28.2 Installs with no Apple signing: Homebrew through a tap of mulebox's own, an APT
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
      Done 2026-12-09 (1.91.2): after the 1.91.0 release, `mulebox setup pc` from the PyPI
      mulebox put `mulebox-link` 1.91.0 in this dev machine's `~/.mulebox/bin/` and
      `mulebox-gateway` 1.91.0 in the node's, each byte for byte the file in the release's signed
      manifest; the gateway's service runs `/usr/local/bin/mulebox-gateway`, the same bytes,
      installed by the upgrader (M27.17) in place of the sudo step. The packages its text names
      (an APT repository, wheels holding the binary, a shell installer) were never in its
      done-when: they are in the parking lot.

- [x] M28.8 macOS binaries built on Linux (the owner's ask, 2026-12-19: releases waited on
      GitHub's Macs). Built 2026-12-19 (1.147.0), with tests:
      cargo-zigbuild on ubuntu-24.04 by hashed pins, tools/macho_check.py reading each binary's
      headers, ci.yml's rust-mac job, the Intel Mac dropped from CI, and tools/sign_release.py
      running every Mac binary before signing. binaries.yml dispatched on the branch: all four
      targets built and checked in about 2 minutes. Run 2026-12-19 on the dev Mac: the four arm64
      binaries natively and the four Intel ones through Rosetta, their sha256 matching, each
      ad-hoc signed by the linker and answering `--version` 1.147.0; the arm64 relay served on
      the loopback (404 for a plain request and a wrong token, a state folder not mode 700
      refused). Released 2026-12-19 as 1.147.1: sign_release.py ran every Mac binary of the
      release here before signing; `setup pc` upgraded the node's gateway and mulebox-slices and
      put the cross-built mulebox-link 1.147.1 on the dev Mac. Open: that link connecting through
      the relay (away mode, the owner's code). Done when: a release built this way is signed on
      the Mac and its gateway and link upgrade and connect.
      Done 2026-12-20 (1.150.6): the cross-built, signed mulebox-link 1.150.5 on the dev Mac
      carried check, run, logs, wait, cancel and fetch through the real relay to the node's
      gateway 1.150.5.

## M29: The LAN on mulebox's own protocol (the user's decision, 2026-12-06)
After M27 works away from home, beside M28.4 (the Rust coordinator). Asked of Sol and Fable; all
three agreed: partly. Daily mulebox traffic on the LAN (dev machines and workers) moves from SSH
to the remote path's own protocol: TLS 1.3 straight over TCP (no WebSocket, which exists only to
pass web servers and CDNs), with the same certificates, `X25519MLKEM768`, messages, allow lists,
audit and revocation. The gain is narrower authority, not encryption: OpenSSH already negotiates
a post-quantum hybrid on the LAN. SSH stays for good for setup, install, upgrades, pairing, root
rotation, recovery and the owner's own use; at home it remains the root of trust.

## M30: A private network instead of a relay (open, the user's ask, 2026-12-06)
Not built. Tailscale, or Headscale run by the owner, as a second way to reach home from away:
the dev machine and the coordinator's node on one private WireGuard network, with mulebox's
gateway, certificates, 2FA and allow lists of M27 kept as they are (only the way the bytes travel
changes, so the gateway still checks every device). Gains: no VPS or domain, direct paths through
NAT where the network allows, no CDN in the path. Costs: an agent of the network on both machines,
a coordination server that knows the machines and their addresses (Tailscale's, or the owner's
own Headscale), a route into the home network that the relay never opens (so ACLs limited to the
gateway's port are a must), and a fallback through relays (DERP) the owner does not run.

## M32: An upgrade you can watch (the user's ask, 2026-12-09)
Open tasks in [phases.md](phases.md).
- [x] M32.1 Design note and mockups to pick from: the row waiting (first in line, the jobs it
      waits for by name, Cancel), installing (its steps, elapsed against the usual), the page while
      the coordinator restarts (the last card kept, "restarting, this page reconnects by itself",
      time still counting, nothing invented), and after ("Upgraded to X" in Recent; undone and lost
      contact told apart); how holding the node changes (row leases in place of the drain, the
      drain kept for an older coordinator). Done when: the user picked one. Picked 2026-12-09:
      option A of design-system/upgrade-row-mockup.html (the steps as a waterfall on the card,
      Fable's pick); the design note is still to write.
      Written 2026-12-10 (1.96.10): design.md, An upgrade you can watch: one row for both
      ways, the dev machine's row renewed like a hold in place of the drain, the Rust programs
      fetched before the node is held, steps kept on the node and sent again after a restart,
      three endings, the usual time per node, and the drain kept for an older coordinator.
      Revised the same day (1.96.11) after Sol's review: the installer always runs on the node
      under its waiter, `--when-idle` only follows the row; endings retried until acknowledged;
      steps only from the row's own node; the gateway a step after the trial.
- [x] M32.2 One tracked upgrade for `--when-idle` and `--queued`, each keeping what it installs
      (a full setup also the Rust programs and the gateway). Done when: on the real node, `setup pc
      --when-idle` with a job running shows the row first in line and one strip line, and Cancel
      lets the node go. Built 2026-12-10 (1.97.0), with tests: `--when-idle` sends the bundle into
      the line and follows the row (client/setup_follow.py); the waiter finds offers under the row
      and reports until acknowledged.
      Done 2026-12-10 (1.97.3) on the real node: `setup pc --when-idle` with a job running put
      "mulebox upgrade to 1.97.0" first in line in `mulebox queue` and on the dashboard in Edge,
      with one strip line (who and why); the node's waiter installed it and the dev machine
      followed it through the restart to a first job that passed. Cancel on the dashboard first
      said "not a job that can be cancelled here" (fixed 1.97.1); on 1.97.2, with a job
      running, Cancel took the waiting upgrade out of line, the job behind it started at once,
      the strip line went, and setup ended saying it was cancelled. Sol's review of the code
      fixed in 1.97.2.
- [x] M32.3 Steps reported as they happen (prepare, send, install, restart, the 60 s trial, the
      programs), kept on the node across its own restart. Done when: during a real upgrade the
      row shows the step under way, and its result is right after the restart.
      Done 2026-12-10 (1.98.0, 1.98.1): on the real node, an upgrade queued behind two running
      jobs showed prepare and send from the dev machine, then install passed and Restart services
      under way on its card in Edge, growing through the restart; after it, every step with its
      result (install 3 s, restart 22 s, trial 61 s, programs), and the terminal named each step.
      Found there and fixed 1.98.1: the wait for the turn squeezed the node's steps on the scale.
- [x] M32.4 The usual time of an upgrade, per node, from past ones (waiting apart from
      installing), said with how many it comes from; none known, said so. Done when: the second
      upgrade shows "usually about N min".
      Done 2026-12-10 (1.99.0): on the real node the second upgrade on 1.99.0 said "usually about
      1m 22s here, from 3 upgrades" in the terminal, and its card in Edge the same, with a tick
      where each step usually ends; the first, answered by the coordinator before it, said there
      was none yet.
- [x] M32.7 A stopped setup takes its first job back (the user's ask, 2026-12-10). Seen on the real
      node: a `setup --when-idle` ended by a `timeout` while its first job waited behind six jobs
      left that job in line for 20 minutes with nothing waiting for it, as the kill reached setup
      and not the `mulebox check` it ran. Now a kill of setup (SIGTERM, SIGHUP) ends as Ctrl-C
      does (common/interrupts.py, shared with `fetch`), and the first job (client/setup_prove.py)
      tells its check to cancel. Done 2026-12-10 (1.99.3), with tests. Drilled on the real
      node with the line busy: a setup started in the background and killed while its first job
      waited still left the job, as the check inherited an ignored SIGINT; fixed 1.99.4, drilled
      again, the job ended cancelled and setup said so.

- [x] M32.6 The gateway inside the row (from Sol's review of M32.2, 2026-12-10): its upgrade is a
      step after the trial, so the row holds the node until all of mulebox is on the new version;
      today the dev machine upgrades it after the row has ended. And a result the waiter could not
      report (it died, or the coordinator did not come back within 10 minutes) kept on the node and
      said at the waiter's next start. Done when: on the real node an upgrade's row shows the
      gateway step, and a waiter killed after its install ends its row at its next start.
      Done 2026-12-10 (1.100.0 released, 1.101.3): on the real node, upgraded twice with the
      release from PyPI, the second row showed prepare, send, install, restart, trial, gateway
      and programs, and passed; a third upgrade's waiter killed during its trial was reported
      by the worker ("its waiter stopped; reporting what it left") and its row ended failed, the
      setup on the dev machine saying so, the services active on 1.100.0, the bundle removed.
## M33: A tidier dashboard
- [x] M33.7 A waterfall's time axis says each time once (the user's ask, 2026-12-10): seen on an
      upgrade's card, "0, 45s, 2m, 2m, 3m", as the axis cut any scale in quarters and rounded each
      label to whole minutes; the job page's Stages panel has the same. Done when: on the deployed
      dashboard in Edge, a job's Stages panel and an upgrade's card each show five different
      labels at even steps.
- [x] M33.1 Usual time on a waiting row: beside "waiting 8m 51s", how long the job usually runs
      (the same `usual` as its card, from past passed runs; none known said so), so the owner can
      order the line by hand knowing what each costs. Done when: on the deployed dashboard every
      waiting row with history shows its usual time, and one without says so.
      Built 2026-12-11, with tests (option A of design-system/m33/usual-time.html, the user's
      pick; design-system.md, More than one machine): "usually 3m 10s" or "no usual yet" on every
      waiting row, in columns of their own under "Usually runs" and "Waited" where the list has
      760px, under the name in half a lane and on a phone; the lane's note sums the line. Seen
      in Edge against the dev server's scenes at 1440 and 390 wide. Open: the done-when.
      Picked 2026-12-11 from design-system/m33/usual-time.html: A, Fable's pick (the waiting jobs
      in a lane of their own, the usual time as a column).
      Done 2026-12-12 (1.109.3): on the deployed dashboard in Edge, the waiting rows of a full line
      showed "3s" for a job with history and "none yet" for one without, under "Usually runs" (M33.8
      had dropped the repeated word).
- [x] M33.2 The Order window, redesigned (with M16.11's order modes, whose UI it holds): today one
      long window of every setting and every
      project and branch, examples and drills included. Tabs (such as rules, projects, branches),
      a search for a project or job, and what is set apart from what is not. Fable's opinion and
      mockups first. Done when: the user picked one, and on the deployed dashboard a project is
      found by search and given a level in a few clicks.
      Picked 2026-12-11 from design-system/m33/order.html: B, a window with two sides (the order
      choice across the top, a sentence each; the switches always in sight on the left, levels on
      the right), with the queue side as mocked (a quick-lane row, a long row passed once, the
      quick place on the machine).
      Built 2026-12-11, with tests (option B of design-system/m33/order.html, the user's pick;
      design-system.md, Queue order; design.md, Order modes, On the dashboard): a window with the
      order choice across the top, the switches on the left and the levels on the right with one
      search over projects, branches and workflows, "Set" or "All"; the queue side as mocked
      (quick-lane and passed-once reasons, the job in the quick place, the place on its machine).
      New from the dashboard's server: `quick_now` in `/api/queue/rules`, `place` on a running
      row, `quick_place` on a machine. Seen in Edge against the dev server's scenes at 1440 and
      390 wide. Open: the done-when.
      Done 2026-12-12 (1.109.3): on the deployed dashboard in Edge, a drill project found by typing
      its name, set High with one click and saved; `mulebox queue rules` then listed it at +1. Put
      back to Normal after.
- [x] M33.3 The Storage page sorted into parts rather than redrawn: today one long page of the
      disk, cleanup, projects, caches, toolchains, runners, Docker, 50 cleanups and every setting
      change. Tabs or folds (such as overview, projects, caches and toolchains, Docker, history),
      the bar and the cleanup line kept on top. Fable's opinion and mockups first. Done when: the
      user picked one, and on the deployed dashboard each part is one click from the top.
      Picked 2026-12-11 from design-system/m33/storage.html: A, tabs opening on the Overview, with
      a small legend from C (the legend as the index: each part's size, leading to its tab).
      Built 2026-12-11, with tests (interfaces-m2.md, Storage page): the ruler, its legend as
      links to the tabs, and the cleanup line on top; tabs with their own addresses (`#/storage`
      the Overview, `/projects`, `/caches`, `/docker`, `/history`); the Overview with Storage's
      questions first (`StorageQuestion`, shared with M33.6's center, one copy of the answer),
      the next folders to go and a line per part. Seen in Edge against the dev server at 1432
      wide and at 390. Sol's review fixed 2026-12-11, with tests: a clean that an offline node
      never got is not said done (the question stays and names the node; the Projects action
      too), the tabs stand with no report from the node in view, a keep shows in Going next at
      once, an answer on its way lives in the store across tabs, a cleaned project keeps its
      caches in the lists, the focus follows links, Cancel and the dialog, shared caches said,
      long names wrap. Sol's second review fixed the same day, with tests: an offline node with
      no report or an older one "may still hold it", a partly cleaned project keeps its card,
      the review window keeps a skipped branch to retry, answers in a Map, keeps out of every
      forecast at once, the focus on the list's heading when its opener left. Open: the
      done-when on the deployed dashboard.
      Done 2026-12-12 (1.109.3): on the deployed dashboard in Edge, each tab (Overview, Projects,
      Caches and tools, Docker, History) opened in one click with its own address, and each part of
      the legend led to its tab.
- [x] M33.4 Retired projects: a project the owner no longer watches (examples, drills, finished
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
      Done 2026-12-16 (1.137.1) on the real node, the owner's yes: 99 example and drill projects
      retired (robin, secret-client-portal and mulebox-setup-check kept), about 31 MB freed, their
      node cleanup done for all 99; in Edge gone from Usage and its filter, Storage's Projects and
      the Order window's Projects, 99 under Retired; a job of drill-line brought it back cold and
      it was retired again. Found there and fixed 1.137.1: Storage's Going next and its Run now
      line still listed a retired project's folders from a measurement taken before it.
- [x] M33.8 Two layout bugs from the first look at 1.109.0 (the user, 2026-12-11). In the Order
      window's levels, the GitHub row ("Every GitHub run against jobs from dev machines") is
      squeezed by its High, Normal, Low marks so the name breaks inside a word ("ru" / "n"); the
      name gets the room and wraps at words, the marks go under it when narrow. On a waiting row
      the "Usually runs" and "Waited" columns do not line up with their headings, and the figure
      repeats the heading ("usually under 1s" under "Usually runs"); the figures under their
      headings, aligned, without the repeated word. Done when: on the deployed dashboard in Edge
      at 1440 and phone width, both read cleanly.
      Fixed 2026-12-12 (1.109.3): a level's name keeps 150px and breaks only between words, its
      marks going under it, its fact to the next line before the name breaks; under the
      headings a waiting row's figure stands alone ("3m 10s", "none yet"). Seen in Edge on the
      deployed dashboard at desktop width (the waiting list 878px wide, the Order window), and at
      1440 and 390 against the dev server. Seen at 390 on the deployed dashboard in a popup
      window: no sideways scroll, every level's marks under its name; there, and at desktop
      width, long repository names still broke inside the word, fixed 1.109.6 (the name kept
      whole, an ellipsis past the row's width). Open: 1.109.6 seen on the deployed dashboard.
      Done 2026-12-12 (1.109.8 deployed) in Edge on the deployed dashboard: all 108 level names
      on one line, none cut, no sideways scroll, at 1452 and in a 390-wide window; waiting rows at
      390 fold to "usually 8m 52s" and "waiting 22m 27s" with nothing overflowing.

- [x] M33.11 One place for settings (the owner, 2026-12-13): settings are scattered (the order
      rules in the Order window, storage choices on Storage, node settings in a window of their
      own, smart CI only in the CLI), hard to find even for the owner. One settings icon in the
      header opens one settings window laid out like the Order window (categories down the left,
      one open on the right, one search, Save with "Unsaved changes"): Order, Nodes, Storage,
      Smart CI, Retiring, and what else is set today, each moved there from where it is now; the
      pages keep only shortcuts into it. Fable's opinion and mockups to pick from first. Done
      when: on the deployed dashboard every setting of today is reached from the one icon, and
      none is left only where it was.
      Mockups 2026-12-16 (1.132.2): design-system/m33/settings.html, an inventory and options A
      to C, Fable's pick B. Picked 2026-12-16 (the owner): B (a list that unfolds: Order's parts
      and one line per node under its category), the gear in place of the Agents and Logo icons,
      and a token for a wider window. Built 2026-12-16 (1.133.0), with tests: the
      window, the gear, the shortcuts, one Save, the search, Astra's review fixed; seen in Edge
      against the dev server. Open: the done-when on the deployed dashboard.
      Seen 2026-12-16 (1.133.0) on the deployed dashboard in Edge: the gear opens every
      category, Storage on the node with its real values. Done.
- [x] M33.12 Related or full, on the card (the owner, 2026-12-13): a job's card, its row and its
      page say with an icon and a word whether it ran only the related tests (`scope: related`,
      M34.2) or is a full gate (a full `check`, the one that counts as a pass), so a related run
      is never read as the gate; the tip says what each means. Fable's opinion and mockups first.
      Done when: on the deployed dashboard a related run and a full check side by side are told
      apart at a glance, in the Jobs box and on their pages.
      Mockups 2026-12-16 (1.131.2): design-system/m33/related-full.html, options A to C, Fable's
      pick C (a mark while it runs or waits, then a result of its own for a related run).
      Picked 2026-12-16 (the user): C. Built 2026-12-16 (1.132.0), with tests: gate_mark.py, the
      mark, the related ends and the page's sentence; seen in Edge against the dev server. Open:
      the done-when on the deployed dashboard.
      Seen 2026-12-16 (1.132.0) on the deployed dashboard in Edge: a real related run of mulebox
      read "Related passed" in ink in the Jobs box's Recent tab and History, beside full checks
      marked "Full gate" with the green "Passed"; its page wrote out that it is not a pass of the
      gate. A project whose CI has never asked the node, and which has no related job, gets no
      mark (by design: the node has not seen its gate). Done 2026-12-16.
- [x] M33.5 Drag to reorder the waiting list (the user's ask, 2026-12-09): a waiting row is dragged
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
      scene, by pointer and by keyboard.
      Run 2026-12-22 (1.162.4) on the real dashboard in Edge: a job dragged from fifth to first
      twice; `mulebox queue` listed it first, "moved on the dashboard", and it started before the
      others. Seen: the drop is sent as single moves, so the row stood third for about 4 s first.
- [x] M33.9 A running card that looks dead (the user, 2026-12-12). A example-app `guards`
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
      light.
      Checked 2026-12-22 on the real dashboard: the row froze at an old line for a job using little
      CPU, and showed vitest's colour codes; both fixed 1.162.4.
      Run again 2026-12-22 (1.162.4) in Edge: jobs using no CPU showed "Running" and their newest
      line, 1 to 5 s old as they printed, vitest's without colour codes ("case 9 501ms").
- [x] M33.10 No progress for a `mulebox run` command (the user, 2026-12-12). A shop `run` job (a
      vitest command through `mulebox run --`) ran 5 minutes with no Progress row on its card and
      no `progress` in `status`, while the shop `test` job beside it said "about 5% (vitest: 466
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
      of the same runner may run other tests).
      Run 2026-12-22 (1.162.4) on the real dashboard in Edge: a new vitest `run` went from 30 to 40
      "tests so far by vitest, nothing earlier to measure against", with no percentage; the same
      command after a pass said "about 83%, 100 tests so far of the 120 its last pass ran".
- [x] M33.20 What each Docker mirror gave, in Statistics (the owner, 2026-12-28). With more than one source for images, how much was
      downloaded from each (Docker Hub and every mirror), and what else helps to judge them, such as images served, speed, and
      how often one failed and the next was tried. Nothing keeps this today: only a job's log names the source, with no size.
      After M16.25, which counts the bytes. Fable's opinion and mockups first. Done when: the owner picked one, and on the deployed
      dashboard Statistics shows real downloads from at least two sources.
      Picked 2026-12-28 (the owner): A, Fable's (a table in the order of the list), in a tab of its own. Built the same day (1.211.0),
      with tests; seen in Edge against the dev server at 1416, 900 and 390 wide, dark and light. Seen the same day on
      the deployed dashboard: a scratch project's two images, one from Docker Hub (2.1 MB, 114 KB/s) and one from a mirror (2.1 MB,
      186 KB/s), each in its row; the project's files, images and list removed after.
- [x] M33.19 The dashboard opens fast on a slow line (the owner, 2026-12-27; next). Its script, about 1 MB, is sent uncompressed: measured
      that day from a dev machine, 18 s, with the page blank until it came. Send the page's files compressed, and show something before the
      script is there. Done when: on the deployed dashboard the script arrives compressed, its size and time measured
      before and after on the same line, and the page is never blank while it loads.
      Built 2026-12-28 (1.205.0), with tests, and deployed the same day (1.207.0): on the real dashboard the script comes with gzip, 299,864 bytes in
      0.10 to 0.18 s; before, 999,755 bytes in 4.8, 27 and 78 s on a bad line, and 0.32 s in the same minute as the after. The empty boxes
      show at once: 0.4 s at 55 KB/s, measured against a slowed copy.
- [x] M33.13 A quiet job that is working says so (the owner, 2026-12-16). Some stages use no cores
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
      Edge against the dev server's `quiet` scene.
      Run 2026-12-22 (1.162.4) on the real dashboard in Edge: real jobs said "Quiet, still working"
      with "using 1.4 cores", "its browser service is moving data" and "reading and writing 18.2
      KB/s", while a job that only slept said "Looks stuck, quiet 2m 20s" beside one of them.
- [x] M33.15 A card shows how its job ended before it leaves (the owner, 2026-12-16): when a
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
      Run 2026-12-22 on the real dashboard in Edge: cards held with the passed mark ("Passed in 1m
      07s") and the failed one ("Failed in 17s") after their jobs ended, then left.

## M31: mulebox in the desktop's bar (the user's idea, 2026-12-09)
Not built; after M27, beside M28.3 (the Rust client). Asked of Fable and Sol; both agreed: a small,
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
      Done 2026-12-10 (1.98.3): in Edge on the deployed dashboard, an upgrade's card read 0, 30s,
      1m, 1m 30s, 2m and a job's Stages panel 0, 1m, 2m, 3m, 4m.

## M34: One full gate per change set (the owner's decision, 2026-12-12)
Design: design.md, One full gate per change set.
- [x] M34.1 A pass that can be trusted: bound to the files that ran (git blob ids beside the
      snapshot's hashes, compared with the commit's tree; `commit` and `tree` on the job) and to
      its recipe; a `--fewer-tests` pass no longer reused by an ordinary submit; a failure for the
      same files answers no. Done when: tests for each case, and on the real node a commit made
      while a check uploads gets no status.
      Done 2026-12-13 (1.112.0): client/git_tree.py (blob ids while the archive is written, the
      comparison with the commit read before), `commit`, `tree`, `left_out` on the job (schema
      41), reuse bound to install and the test policy, no `--fewer-tests` or `--from-stage` pass
      given back, a later failure hiding a pass; tests for each case. On the real node with the
      drill repository: a clean pushed commit got its status; a commit made between the status
      question and the snapshot (git slowed on purpose) got none, the check saying why.
- [x] M34.2 Testing only what changed: the `related` job form (`narrows`, `{files}`,
      `full_when`), the changed files from the dev machine, the full job when in doubt, `scope:
      related` kept apart from passes, the feature announced; the skill. Done when: on the real
      node a project's related run picks its tests, a config change runs the full job, and the
      run posts no status and is never reused.
      Built 2026-12-13 (1.114.0), with tests (design.md, Testing only what changed): the job
      form, the change worked out on the dev machine, `scope: related` kept on the node, the
      skill (contract 41). Open: the done-when on the real node.
      Done 2026-12-13 (1.119.2 on the node, a drill project): a change to one source file ran
      only its test in 1 s ("picked: tests/test_beta.py"); a change to `.mulebox.yml` ran the full
      `check`, saying why (a branch that changed it runs the full job throughout, as its base
      differs); the related run is `scope: related` with no GitHub status, and a full `check` on
      the same files was answered from an earlier full pass, never from the newer related one. A
      fresh agent with the skill alone, given a coding task, ran `mulebox check related` (its test
      picked), then the full `mulebox check` before reporting, and reported the related run only
      as related.
- [x] M34.4 CI asks the node: `mulebox passed <job>` (the checkout fingerprinted the git way,
      answered from the coordinator's records), the quick place from a CI question's first run,
      `mulebox gate on` proposing the workflow change, watch-only first. Done when: on a real
      project's PR, the question answers in seconds with every slot busy, and records what it
      would have skipped while CI still runs.
      Built 2026-12-13 (1.115.0), with tests: `mulebox passed`, the node's answer and its record,
      the workflow jobs in agents.md. Decided 2026-12-13 (the owner): the question job is
      `mulebox-gate` and takes the quick place from its first run in any order mode (built
      1.118.0, coordinator/gate_job.py); no watch-only phase, smart skips at once (M34.5).
      Open: the done-when on a real project's PR (records kept; skipping is now M34.5's).
      Drilled 2026-12-15 (1.122.5) with the drill repository's real pull request on the node's
      host runner: first `mulebox: command not found`, then `client.toml: file not found`
      (fixed 1.122.5: the hook puts mulebox on the job's PATH, the node's own link asks). Then
      the gate job answered in 8 s: yes after a full check of the branch (the heavy job skipped,
      the confirming job green), no once main had moved (the heavy job ran, green). Not yet on
      an isolated runner (mulebox's own CI): its container has no way to the node, next.
      Design note 2026-12-15 (design.md, Asking from an isolated runner; the owner's ask): the
      question through the round's own `io` folder, computed in the container by mulebox's own
      code from a read-only helper, the node checking and forwarding it; Astra's review taken
      in. The owner's yes 2026-12-15. Built 2026-12-16 (1.130.0), with tests: the helper in
      the place's hooks, the node's side for an admitted `mulebox-gate` job of the runner's
      named project (`runner caches --project`), its answer equal to a host checkout's.
      Seen 2026-12-16 (1.130.1 on the node) with mulebox's own pull request #17 (1.130.2, the
      gate job in ci.yml, the 3.12 run skipped on a yes, the owner's choice): after a full
      `mulebox check` of the branch, the gate job on the sealed runner got its slot 1 s after
      asking and answered "yes, these files passed the full job" 1 s into its step (65 s for
      the whole job, mostly the container and checkout); the 3.12 run was skipped, `ci done`
      and every other check green; merged. The no half seen the same day on #18 (1.130.4, no
      full check): "no, no full pass of exactly these files in the last 24 hours", the 3.12 run
      ran, green. With the slots full (#17's gate job run again, a sleep job waiting): once the
      hook asked, its slot came in 1 s and the answer was yes, but GitHub gave the job a runner
      only 4.5 minutes after it was sent, as both of the node's isolated runners ran main's CI
      jobs: the quick place cannot help a gate job that has no runner. The owner's call the
      same day: a runner kept for gate jobs (`mulebox-gate`, an isolated runner with that label
      alone; ci.yml's gate job asks for it, 1.130.6). Seen on its own pull request #19 with
      both slots held by two sleep jobs and the PR's web job waiting: the gate job got its
      runner 26 s after the PR was opened, its slot through the quick place 1 s after asking,
      and "yes, these files passed the full job" 20 s later (checkout); the 3.12 run skipped.
      Done 2026-12-16 (1.130.7).
- [x] M34.5 Skipping turned on: the equal heavy jobs skipped after a yes, a final confirming job,
      jobs the gate does not cover still run. Done when: on a real PR after a train's gate, CI's
      heavy job is skipped and the PR is green; with main moved, it runs.
      Decided 2026-12-13 (the owner): no watch-only phase; smart skips at once, a node default
      with each project's own setting winning. Built 1.118.0: the workflow jobs in agents.md
      (the heavy job's condition and a last confirming job). Seen 2026-12-16 on mulebox's own
      pull request #17: the heavy 3.12 run skipped after the branch's full check, the PR green
      (M34.4); on #18, whose files had no full check, the gate said no and the 3.12 run ran,
      green (the case of a moved main: other merged files). Done 2026-12-16 (1.130.5).
- [x] M34.7 Smart or standard: smart CI and related tests on by default, switched to standard (every
      CI job runs, nothing recorded, at once) by a default in node settings and per project on
      the dashboard or `mulebox gate on|off`, the project's setting winning; no workflow edit to
      switch. Agents too: `mulebox gate status` (`--json`, and in `contract`) says smart or
      standard and why, the skill explains it; an agent switches to standard on its own and to
      smart only on the user's yes; every switch kept with who made it. Done when: an agent
      following the skill alone reports a project's setting and switches it as allowed, and on
      the deployed dashboard a project switched to standard runs its whole CI on its next PR,
      and switched back skips again.
      Built 2026-12-13 (1.116.0) for the node and the terminal, with tests: the switch and its
      record, `mulebox gate`, related runs following it, the skill (contract 43). Open: the
      dashboard's switch (mockups first), the done-when.
      Mockups 2026-12-13 (1.117.2): design-system/m34/smart-ci.html, Fable's pick A (a GitHub
      CI window). Picked 2026-12-15 (the user): A, Fable's. Built 2026-12-15 (1.129.0), with
      tests: the window beside Order (GET and POST /api/gate, dashboard/gate_api.py, the same
      `gate` request the terminal sends, the dashboard as its maker), the node default in it.
      Seen 2026-12-16 (1.130.1 on the node): a fresh agent with the skill alone,
      asked by the user to have CI run every job, reported smart (the node's default), ran `mulebox
      gate off`, told the user, and said smart comes back only on the user's yes. The dashboard's
      GitHub CI window showed mulebox "Standard, the project's own" by Claude Code on the dev
      machine, under Recent switches. Pull request #17's gate job run again (its files passed a
      full check) answered "no, standard CI for this project" and the 3.12 run ran, green; switched
      back on the dashboard (Smart, then Default, each listed with the dashboard as its maker),
      run again it answered yes and the 3.12 run was skipped. Done 2026-12-16 (1.130.8).
- [x] M34.6 Time saved in Statistics: CI runs not run at their usual length, related runs beside
      the full runs they replaced (an estimate). Done when: the deployed dashboard shows both for a
      week of real use.
      Mockups 2026-12-16 (1.130.9): design-system/m34/time-saved.html, options A to C, Fable's
      pick A (a band of its own under the job minutes, two tiles by project). Picked 2026-12-16
      (the user): A. Built 2026-12-16 (1.131.0), with tests: coordinator/time_saved.py, the band
      and `mulebox stats`; seen in Edge against the dev server at 1432 and 390, dark and light.
      Open: the done-when (a week of real use on the deployed dashboard).
      Done 2026-12-24 (1.184.4): on the deployed dashboard, since 15 December 187 of 251 CI runs that
      asked were not run (about 13h 08m), and since 13 December 43 related runs took 1h 17m, the 27 with
      an estimate standing for about 1h 44m of full runs; `mulebox stats` agrees.
- [x] M34.3 Trains in the skill: building a train of two or three ready branches, one full gate on
      the code as it will land, finding the branch to fix (halving when unclear). Done when: an
      agent following the skill alone runs a train of two real branches to a pass.
      Written 2026-12-13 (1.114.2): the skill's "Several ready branches" and a contract rule
      (schema 42). Open: the agent trial with two real branches.
      Done 2026-12-16: a fresh agent with the skill alone built a train of two real branches
      (M23.14 and M16.14's step 1) in a worktree of its own, ran one full gate on the merge (5348
      tests passed) and landed nothing itself; landed as 1.139.0. It found the skill's update
      check naming schema 44, its footer's version stale, no example train name, no word on a
      worktree for the train or on a caller who already said to wait (fixed in the skill next).
- [x] M34.12 Tests and CI under five minutes (the owner, 2026-12-27; the job's own work, not its wait in line). The full check
      took 5 to 6 minutes on the node, mostly waiting for the disk (a forced write took 70 ms beside other jobs) and starting programs.
      No test was slow for being many: 30 of 6,862 took a quarter of the time. Built 2026-12-27 (1.204.1): 1 min 35 s on the real node, no
      test dropped but those of removed code; CI skips the front end when a push does not touch it and no longer runs Python 3.13 twice. Done
      when: a full `mulebox check` and every job of a push's CI end under 5 minutes, none cancelled for its wait.
      Done 2026-12-27 (1.204.1): the full check 98.6 s of tests, 1 min 53 s in all; the push's CI green in every job, none over
      4 minutes of its own work and none cancelled for its wait.

## M35: The dashboard's password, from the dashboard (the owner's ask, 2026-12-22)
- [x] M35.1 Set, change and remove it in Settings, applied with no restart, with "Sign out
      everywhere" and a word that plain HTTP can be read on the network. Setting it takes the
      owner's 2FA code, so a passer-by on an open dashboard cannot lock the owner out; with no
      2FA set up, only the node's command line sets it. Changing or removing it takes the
      current password or the code. An agent may open the step for the user, who types the
      password on the page; it never passes through the agent. Forgotten: `mulebox dashboard
      password` on the node, as today. Mockups first. Done when: on a deployed dashboard with no
      password, a wrong code sets none, the right one does and the next visit asks for it, an
      agent opens the step from the skill alone, and removing it opens the page again.
      Mockups 2026-12-24 (1.181.4): design-system/m35/password.html, options A to C. Picked the same day
      (the owner): A, Fable's (a Password category, each act done in its pane with its own button), and
      "Sign out everywhere" keeps the browser it was pressed in signed in.
      Built 2026-12-24 (1.182.0), with tests (design.md, The dashboard's password, from the
      dashboard); Astra's five findings fixed; seen in Edge against the dev server, dark, light and at
      390 px. Open: the done-when on the deployed dashboard, with the owner's code.
      Done 2026-12-28: the owner set and removed the password on the deployed dashboard.
- [x] M35.3 2FA without a relay, seen in Settings (the owner, 2026-12-24: 2FA could only be set up on
      the way to a relay, and nothing showed whether it is on). Two ways, the owner's pick, both with
      one sudo step, as jobs run as the node's user and must not read the secret: `mulebox 2fa setup`
      from the dev machine, with the QR code in the terminal; or a 2FA category in Settings, where a
      one-time key from that step lets the page show the QR code. Settings says on or off, and what
      to do with a lost phone; the Password page leads there while 2FA is off. Design: design.md, 2FA
      without a relay. Mockups first. Done when: in a throwaway Linux node with no relay, each way
      ends with 2FA on and a first dashboard password set with its code; a wrong or used key shows
      no secret; setting up a relay later keeps the same entry in the app.
      Mockups 2026-12-24 (1.182.4): design-system/m35/two-factor.html, options A to C. Picked the same
      day (the owner): A, Fable's (the two ways side by side).
      Built 2026-12-24 (1.183.0), with tests: `mulebox 2fa setup [--on-page]` and `2fa status`
      (client/two_factor_setup.py), the gateway's one-time key (enroll.rs), the 2FA category
      (dashboard/two_factor_api.py, web/src/features/twofactor/); seen in Edge against the dev server,
      dark, light and at 390 px.
      Done 2026-12-24 (1.184.1). Run with the released 1.183.1 between two throwaway containers over
      ssh, a node with no relay and no 2FA: each way ended with 2FA on, a first dashboard password was
      set with its code and refused a wrong one, a wrong, empty or used key showed no secret, and an
      agent with no terminal got one sudo line and changed nothing. The step a relay's setup runs
      later kept the secret, so the app's entry stays. `mulebox setup` again kept the gateway and 2FA.
      Found and fixed 1.184.1: that setup called the gateway's version "before".
- [x] M35.2 Docs, website and pictures brought up to date (the owner's ask, 2026-12-24; after M35.1):
      the README, docs/, the website with its docs pages (what the owner calls the wiki, as far as
      known: the repository's GitHub wiki is off) and the skill say what mulebox does now, and every
      screenshot is retaken from the new dashboard, with pictures of the features that have none.
      Done when: each page was read against the released version, no picture shows an older screen,
      and the published website was opened and checked.
      Written 2026-12-24 (1.182.1): every picture retaken from the new dashboard and eight new ones
      (the password, an agent's ask, light jobs, mirrors, where jobs go, remote access, start times,
      what a machine offers), the README, the guides and the website's tour with them.
      Done 2026-12-24 (1.182.2): the site published and opened, its 40 pictures loaded.

## M31: mulebox in the desktop's bar (the user's idea, 2026-12-09)
- [x] M31.1 Design note and mockups to pick from: the icon's states, the menu, what is left out, the
      JSON's schema and versions. Done 2026-12-24 (1.184.3): design.md, mulebox in the desktop's bar;
      design-system/m31/bar.html, with the owner's added wishes (show and hide on both systems, Linux
      desktop by desktop, the glance on a click). Asked of Fable and Astra, who both said a native
      menu. Picked the same day (the owner): Fable's, icon B, menu A, Waybar A.
- [x] M31.7 The icon on the node's own desktop (the owner, 2026-12-24). A node with a desktop (Ubuntu's
      GNOME, the AppIndicator extension there) cannot show it: `mulebox status --bar` asks a node over
      ssh and the node has no client settings of its own ("client.toml: file not found"). On the
      coordinator's machine it asks the coordinator there directly; on a worker's, its coordinator, with
      only what a worker may read. Done when: on the real node, `mulebox tray install` shows the icon in
      its desktop, it follows a real job, and it is there again after a login.
      Built 2026-12-25 (1.191.0), with tests against the real coordinator code (client/node_here.py). Released 2026-12-25 (1.196.3, signed).
      Seen that day on the real node: after its owner logged out and in, the icon was there by itself,
      in mulebox's own panel (M31.8), and it had shown the running jobs and a real upgrade.
- [x] M31.9 The Mac menu opens far from its icon (the owner, 2026-12-25, 1.198.0): sometimes a click on the icon opens
      the menu well to the right of it, about 250 points, under other apps' icons, not under its own. Seen twice within a
      minute, in an idle menu; cause not known. Done when: the cause is found and shown by a test or a drill, and on the
      owner's Mac the menu opens under its icon every time, for a day of use.
      Looked into 2026-12-26 (1.199.0): not reproduced in 16 openings on two displays, cause still not known. The
      icon now writes the distance to its log when a click opens the menu elsewhere.
      Found 2026-12-26 from the owner's picture and fixed (1.200.2): the first click on the display the icon is not on
      (docs/troubleshooting.md); reproduced, then right in 14 of 14 real clicks between the two displays. The owner, 2026-12-28: it
      opens under its icon, nothing else seen; closed.
- [x] M31.8 A better menu for the icon (the owner, 2026-12-25, after trying it on the node: slow to open, mostly
      text, too much about projects). Asked of Astra and Fable; design-system/m31/tray-2.html. Picked: B, a short
      native menu, a job named without its project, cancel in two clicks, the icon in the logo picked in Settings, dark and
      light. No fill for progress in the icon, as it cannot say several jobs; a small number of the
      running jobs beside the icon in its place, off by default. The rows' small pictures, first turned down too, asked
      for again the same day (the plain menu read as text alone) and built as drawn for Linux and the Mac (1.194.0). The owner then asked for an upgrade in the icon: the logo with an
      arrow up, filling (1.195.0), and for a panel with columns and three small buttons (Astra's design, 1.196.0: a
      small GNOME extension, the same in the Mac's menu). Built 2026-12-25 (1.193.0), with tests; Astra's
      five findings fixed. In a hidden GNOME a click drew the old menu in about 21 ms and the new in 12, so what the
      owner saw as slow is not explained. Released 2026-12-25 (1.196.3): the owner
      approved the panel on the node after a login. Done when: the owner uses it on the node and on the
      Mac, with jobs running. Used on the Mac the same day, its owner found the
      colours too dim, the buttons gone, percentages beside minutes and the waiting jobs only counted: fixed
      1.198.0, with the list of waiting jobs in the menu and "Turn the icon off". Open: the owner's look at that.
      Done 2026-12-28: the owner uses it on the node and the Mac with jobs running, and likes it ("I do love the tray icon").
- [x] M31.10 Idle says idle, and a short history (the owner, 2026-12-25): with nothing running the menu shows the last job
      that passed, which the owner does not like. In its place idle alone, and a history to open with the last five results,
      passed and failed, each with when it ended and a click to its page; on the Mac, GNOME and the plain menu. Done
      when: the owner sees both on the Mac, idle and with jobs running.
      Built 2026-12-26 (1.199.0), with tests: "Idle", and History with five results; seen on a Mac with made-up
      facts, not yet on GNOME. Open: the owner's look.
      The owner, 2026-12-28: History did not open on the Mac by a click, and failed jobs filled the top. Built the same day (1.208.0),
      with tests: no failure in the menu or the icon's state, and both lists open inside the menu. Why macOS's own submenu stayed shut
      is not known: by the keyboard it opened in a drill, and a pointer cannot be tried without taking the owner's. Open: the owner's look.
      Done 2026-12-28: the owner saw both on the Mac and is happy with them.
- [x] M31.11 The Mac icon under mulebox's own name (the owner, 2026-12-26): after `mulebox tray on` macOS says that
      `osascript` can run in the background, and Login Items has no mulebox. Checked the same day: it is
      registered and allowed, but macOS names it after the program its LaunchAgent starts, `/usr/bin/osascript`. To
      check: whether a small app of mulebox's own, made on the Mac with no Apple Developer ID, gets the name
      and logo there with no Gatekeeper refusal (it could also be what M31.5 lacks for the Mac's notifications). Done when:
      on the owner's Mac both the message and Login Items say mulebox, and its switch there turns the icon off.
      Done 2026-12-26 (1.201.0), with tests: no app was needed, only a file of mulebox's own for the LaunchAgent to start, with the
      logo as its picture (design.md, mulebox in the desktop's bar, Its name). On the owner's Mac Login Items lists "mulebox"
      with the logo in the Mac's icon style; its switch there ended the icon and `status`, `on` and `doctor` said so; `off` and
      `uninstall` left no file, and the entry was gone within a minute; an icon of the version before was brought along by its own feed.
      macOS's message was seen naming test files of the same kind after themselves. It is not what the Mac's notifications lack (M31.5): the program macOS runs is still osascript.
