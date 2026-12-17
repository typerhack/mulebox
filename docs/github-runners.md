# How GitHub runners work

A node can run your GitHub Actions jobs, beside your agents' jobs, in the same line. This page
explains what happens to a CI run from the moment GitHub queues it, the three ways a runner can
take jobs, and how to pick one. Setting a runner up is in
[Node configuration](install.md#github-runners).

## The problem: GitHub's clock

A job's `timeout-minutes` counts from when a runner accepts it, not from when it starts working.
A runner that accepts a job and then waits for room on a busy node uses the job's time limit up
while it waits. On a full node, a job with a 30-minute limit can be cancelled by GitHub after
21 minutes of waiting and 9 of work.

A job that waits in **GitHub's own queue**, before any runner accepted it, uses none of its limit.
GitHub keeps a queued job for up to 24 hours. So the best place to wait is GitHub's queue, and a
runner should accept a job only once the node has room for it.

## Three modes

Each runner has a mode, set on the node:

```sh
~/.mulebox/bin/mulebox runner mode build-1-example-app listen   # the default
~/.mulebox/bin/mulebox runner mode build-1-example-app jit      # you are the repository's admin
~/.mulebox/bin/mulebox runner mode build-1-example-app once     # you are not
```

| | `listen` | `jit` | `once` |
|---|---|---|---|
| Who it is for | everyone, the default | the repository's admin | a developer who is not admin |
| When the runner accepts a job | at once | when the line has room | when the line has room |
| Where the run waits | in mulebox's line, its limit counting | in GitHub's queue, its limit not counting | in GitHub's queue, its limit not counting |
| The runner | listens all the time | a new one per job, made by mulebox | the registered one, for one job each time |
| Needs | nothing more | the node's `gh` signed in as an admin | a Linux node; runner 2.339.0 or older |
| GitHub's support | supported | GitHub's recommended way | warned as going away; falls back to `listen` |

Isolated runners (`--isolated`, for public repositories) already make a new runner per job in a
container of their own, and keep their own way. Their `mulebox-gate` job asks the node whether
its files passed (agents.md, CI asks the node) once the owner names the runner's project:
`mulebox runner caches <runner> --project <project>`. On an isolated runner that names the
project only; its containers never get a cache folder of the node. Keep one isolated runner
for that job alone (`mulebox runner register --isolated --name <repo>-gate --labels
mulebox-gate`, and `runs-on` with that label in the gate job), so the question never waits for
a runner behind the push's heavy jobs.

### `listen`

The runner is a service that listens to GitHub all the time. GitHub hands it a job, its
job-started hook asks mulebox for a slot, and the job waits there until the line gives it one. The
run's log says so: `GitHub's time limit counts this wait`. `mulebox queue` and `status` say it
too, with the run's own limit when mulebox can read it.

Simple, and it works on any repository you can attach a runner to. Use it when the node is
rarely full, or when your jobs' limits are generous.

### `jit`

The runner's own service is stopped, so it never accepts a job early. Instead:

1. Every 10 seconds the node reads the repository's queued jobs from GitHub (an unchanged list
   costs nothing against GitHub's rate limit).
2. Each queued job that fits the runner's labels takes a place in mulebox's line, where GitHub
   put it (by when GitHub queued it), beside agent jobs and other runs.
3. When the line has room for one, mulebox asks GitHub for a just-in-time runner: a runner that
   takes exactly one job and is removed by GitHub after it. It runs in a folder beside the
   registered runner, with the same hooks and checks.
4. GitHub hands it a job of the repository, it runs, and the folder is removed 90 seconds after.
   A runner given no job within 90 seconds is deleted on GitHub first, so it never gets one, and
   its place goes back to the line.

Making a just-in-time runner needs an admin of the repository: `runner mode ... jit` checks the
node's `gh` first and refuses otherwise.

### `once`

For a repository where you are a developer, not an admin, such as a client's: the client's admin
registered the runner for you, and you cannot make new ones. The runner's service is stopped
here too, and the same line decides; when there is room, mulebox starts the registered runner for
one job (`run.sh --once`). A round given no job in 90 seconds is stopped; a runner stopped while
it listens loses nothing.

GitHub prints that `--once` "is going to be deprecated in the future" and gives no date. So
mulebox keeps `once` to runners it was tried with (2.339.0 and older), and when a round fails
before any job (GitHub dropped it, removed the runner or refused its version) it puts the runner
back in `listen` and says why in the worker's log (`mulebox service logs worker`). Your CI keeps
working; only its time limit counts the wait again.

## What you see

`mulebox queue` lists the runs waiting in GitHub's queue under their own heading:

```text
Waiting in GitHub's queue (1): its time limit does not count this wait
  example-org/example-app  ci / test  main, waiting 1m 12s
```

From 20 hours, a waiting run also says when GitHub will cancel it, at 24 hours queued. With `jit`
and `once` the run also has its place in the line above, like any job, and can be moved, paused or
boosted as one. `mulebox runner list` shows a runner's mode: `jit (a runner per slot)` or
`once (a round per slot)`.

A runner takes one job at a time in `jit` and `once` (a new runner per job in `jit`, but one is
made only once the last one has its job).

## Which one to pick

- You are the repository's admin (your own projects): `jit`.
- You are not (a client's repository): `once`, on a Linux node. If GitHub ever drops `--once`,
  the runner listens again by itself; the lasting way then is a token from the client's admin
  (in an organization, "Self-hosted runners: write" on a runner group limited to the repository)
  so the node can make just-in-time runners.
- The node is seldom full, or you want nothing new: `listen`.

Before you install a mulebox older than 1.124.0 (`jit`) or 1.125.0 (`once`) again, set the runner
back to `listen`: an older mulebox does not start the runner on a grant, so a stopped runner would
take no job.

## A checkout that fetches only what changed (isolated runners)

An isolated runner (`mulebox runner add --isolated`) starts every job in a fresh container, so
`actions/checkout` would download the repository each time: on a slow line, minutes per job.
The node keeps one copy of each such repository instead and each job's checkout fetches only
what the copy lacks. Nothing in the workflow changes.

- The copy is `<runners>/_mirrors/<owner>/<repo>.git`, a bare repository with the whole
  history. The worker makes it in the background, within seconds of the runner being added
  (also for a runner added before mulebox 1.138.0): one full download, on the node's time. Until
  it is whole, jobs check out as before.
- A container starts with the copy mounted read-only at `/mulebox-mirror` and
  `GIT_ALTERNATE_OBJECT_DIRECTORIES=/mulebox-mirror/objects` set, only when the copy exists.
  A job can read the copy's history, as its token can read the repository; it can never write
  it, and it never sees another repository's.
- Once the node lets a job in, it fetches the job's commit into the copy, beside the wait for a
  slot, and checks the copy holds all of it. Once the slot is granted the job waits for that
  fetch at most 45 s more; then the node stops it, so the two downloads never share the line.
  The hook prints one line on how it went:

  ```text
  mulebox: the node fetched this commit into its copy of example-org/example-app in 4 s; checkout downloads nothing more
  mulebox: build slot granted (job-01kexample)
  ```

  Anything else (no copy yet, a fetch too slow or failed) is said in that line, and checkout
  fetches what the copy lacks. A copy missing part of the commit is turned off for that job,
  whose checkout downloads as before, and made again. A copy never fails a job.
- A private repository is fetched with the node's `gh` token, the same login that makes its
  one-job runners. The token never enters a container and is never written in the copy.
- Host runners keep their checkout folder between runs already, so they get no copy.

```text
mulebox runner mirror list             # each copy with its size
mulebox runner mirror reset <runner>   # after a history rewrite (a force push), or a broken copy
```

A reset takes the copy out of use: a job running now keeps the one it started with, which is
removed once no container uses it, and the worker makes a fresh copy at once. The copy goes
with the repository's last isolated runner (`mulebox runner remove`). Its size is in the
dashboard's Storage, under Caches and tools, as "Checkout copies".

## A boost that reaches the run (Linux nodes with slices)

On a Linux node set up with job slices (`mulebox setup <host> --slices`, `slices = true` in
node.toml), a run's boost reaches past the runner's own service: each run is in a slice of its
own under `mulebox.slice`, and a boost raises that slice. A `jit` runner or a `once` round runs as
`mulebox-run-<id>.service` in the slice of the slot it serves; a listening runner as
`mulebox-listen-<name>.service` in its own slice, `mulebox-runner\x2d<name>.slice`, in place of
its user unit (the worker moves it there only while it has no job, and back when slices are turned
off); an isolated runner's container in a slice of its round. Containers a workflow starts on a
host runner (`services:`, `container:`, Compose in a step) stay where Docker puts them and get the
boost's CPU shares as before; the run's card says how many are out of the boost's reach. In this
layout a host runner's output is in `.mulebox-unit.log` in its folder, not the journal. Without
the slices service, and on a Mac, runners run as before.

## Also on this page's subject

- [Node configuration, GitHub runners](install.md#github-runners): registering a runner, labels,
  caches, sizes, isolated runners and which accounts' runs it takes.
- [Coding agents](agents.md#3-moving-github-actions-to-mulebox-runners): moving a workflow to
  mulebox runners, and skipping CI's heavy job when the same files already passed.
- [Troubleshooting](troubleshooting.md): what to do when a run never starts.
