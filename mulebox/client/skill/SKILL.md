---
name: mulebox
description: Run a project's builds, type checks, lint and tests on a node through mulebox instead of on this dev machine. Use when asked to set a project up for mulebox, when working in a repository that has a .mulebox.yml, or about to run a build or test command there, and you do not know mulebox yet. Not needed when the project's own rules already say to run `mulebox contract`; run that instead, as it gives the same rules.
---

# mulebox

- On the node, through mulebox: builds, type checks, lint, tests.
- Here: git, search, reading and editing files, diffs, checks that read git history.

## How to use mulebox

1. Run `mulebox contract` first, in every session and subagent, and again if a compaction lost it.
2. Follow what it prints over anything you remember or have read elsewhere, a skill included.
3. A command says the rules changed: run `mulebox contract --new` before you go on.
4. A command says this mulebox is older than the node's: tell the user, with the command it names.
5. Run related tests while coding and one full `mulebox check` at the end, in the background; never poll.
6. Node unreachable (exit 3): stop and ask the user; never build or test on this machine instead.
7. For anything more, `mulebox guide` lists the topics: read `mulebox guide <topic>` when one comes up.

## This page

- With it loaded, `mulebox contract --project` is enough for step 1: it leaves out the rules below.
- This skill was written for contract schema 67. If the contract says the skill is out of date, or
  gives a higher schema: run `mulebox skill update`, read the SKILL.md it names again, and tell the
  user.
- This mulebox does not know `--project` or `guide`: it is older than this skill. Use `mulebox
  contract`, which then has everything, and tell the user to upgrade.
- No `.mulebox.yml`: set the project up only if the user asks (`mulebox guide setup`).

## Never

- Never run builds, type checks, lint or tests on this machine instead, whatever fails.
- Never ssh into the node to repair, install, change or delete anything.
- Never cancel, move, pause or boost a job that is not yours. A GitHub run is the user's.
- Never steer jobs or change settings through the dashboard or its API.
- Never change the order rules, a project's level or a runner's mode: `mulebox queue rules`, `mulebox
  project priority` and `mulebox runner` you may read. Propose the change; the user makes it.
- Never answer a request made to the owner: `mulebox storage approve|decline|undo`, `mulebox nodes
  approve|decline|agents`, `mulebox agents`.
- Never put secrets, real hosts or personal paths in `.mulebox.yml` or a workflow.

## Only with the user's word

Ask first, naming what would change. Silence, or a yes to something else, is no yes.

- `mulebox boost`, `first`, `up`: a job put ahead of others.
- Codes: ask for a 2FA code only when the user wants that one action, and use it for that alone.
  Codes for boosts, order rules, node order and retiring they type themselves, never in the chat.
- Storage: `mulebox storage ask`, and what deletes: `mulebox project reset`, `mulebox project
  retire`, `mulebox storage clean`.
- Settings: `.mulebox.yml`, workflows, `mulebox mirrors`, `mulebox gate on`, `mulebox hold`.
- `mulebox feedback post`: once they approved the final file.
- The owner's commands, only when they ask for that very thing: `mulebox machine
  drain|resume|config`, `mulebox project pause|resume`, `mulebox off|on` (all of mulebox on a machine).
- A reason or fix that says "for the owner:" is theirs: pass it on, do not run it.

## Which command

- `mulebox check related`: while coding, after a change. For a project with a job that runs "only
  the tests a change touches"; use that job's name.
- `mulebox check`: the full check, once, when the work is done.
- `mulebox check <job>`: another job of the project.
- `mulebox run -- <cmd>`: one command, such as a single test file.
- `mulebox doctor`: before a project's first job, after changing its toolchain, `needs` or compose
  files, and before the first job away from home: it says what is refused there and what to ask
  your user.

## Running a check

1. Send it as it is, attached: no `mulebox queue` before it, no `--detach`.
2. Run it in the background if your tool wakes you when a command ends, and do other work. If it
   cannot, run it in the foreground with the longest time limit your tool has.
3. Leave it alone until it ends: no `status`, no `queue`, no `logs`, no sleep loop, and never the
   same job a second time. Waiting in line is normal, and a job that works always finishes.
4. Read the end of its output: the last `mulebox:` lines say what happened, where it failed and
   what to do next.
5. If your tool cut it off, the job goes on: `mulebox wait <job-id>`, once, run the same way, gives
   its output and exit code.

## What a result means

- Passed: say so only for a full `mulebox check` whose end line shows its tests ran (a job without
  tests, such as a lint, shows none).
- A related run that passed: report "the related tests passed", never more. If its end line says no
  test reaches the changed files, nothing was tested: say that.
- Failed: fix the code, run the related job until it passes, then the full check once. Never the
  full check after each fix.
- No test ran, or fewer than before: a real failure. Find the lost tests, do not work around it.
- "already tested": the earlier result of these same files. It counts, do not run it again.
- "stale": files changed while it ran. Run it again.
- "could not start", "interrupted", "stopped: stuck": not a failed check. Do not look for a bug in
  the code; do what the last lines say.
- `mulebox: error [code]` and its `fix:` line: do the fix. When it is the user's, give them its
  words: what is off, where they turn it on, and what you do after.
- Node unreachable (exit 3 with a `mulebox: error` line), or `mulebox` not found: stop and tell the
  user. Only `remote.` and `relay.` errors, away from home, may be worth another try (`mulebox
  guide away`).

## Topics

`mulebox guide <topic>`, only when it comes up:

- `run`: an option: a compose service, a file back, a rerun from a stage, shards, `--json`.
- `waiting`: a job looks stuck, asks if all is well, waits long, or the user asks how far it is.
- `steering`: the user wants a job sooner, paused or cancelled, or a node held.
- `nodes`: there are several nodes, or a job waits for one or for room.
- `trains`: two or three of your branches are ready at once.
- `ci`: GitHub runs, smart CI, a run cancelled for its time limit.
- `setup`: writing or changing `.mulebox.yml`.
- `containers`: compose files, package caches, Docker images and mirrors.
- `downloads`: a job downloads the same packages in every run, or the log says what apt took.
- `data`: a scan or a test fetches the same list or model from the internet in every run.
- `apple`: Xcode, simulators, Swift packages.
- `away`: the user is away from home, "going through the relay", "your user must allow this first", or
  a `remote.` or `relay.` error.
- `remote-setup`: the user wants remote access, a relay, or the node upgraded from away.
- `storage`: disk space, a branch's folder, a project the user is done with.
- `owner`: the dashboard's password, 2FA, mulebox off and on, the icon in the desktop's bar.
- `errors`: a failure the last lines do not explain, or mulebox itself at fault.
