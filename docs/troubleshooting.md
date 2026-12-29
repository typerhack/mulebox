# Troubleshooting

Problems and their fixes, sorted by what you were doing, written first for agents. Each entry
starts with what you see, in the words mulebox or the system prints, so search this page for a
line of the output. Then: **Why** it happens, a command that **confirms** it, the **fix**, and
**who** does it: you (the agent, or whoever runs the command), or the user, who owns the
machines and their settings.

## When something fails

1. **The output has a code**, `mulebox: error [<code>]: ...` and `mulebox: fix: ...`: do the fix
   it prints. [errors.md](errors.md) lists every code, by area, with whose fix it is.
2. **No code**: search this page for the words you see. A job that failed is a normal result:
   read the summary at the end of its output first (`mulebox logs <job-id> --summary` shows it
   again).
3. **Nothing here fits**: run `mulebox doctor` in the project's folder. It changes nothing, and
   says whether the project's file, the node and the connection are fine.
4. **Still nothing**: do not work around it (run the command on the dev machine instead, edit a
   node's files, install a tool). Tell the user what you ran, what it printed and every job id,
   and if they want it reported, `mulebox feedback guide` ([Feedback](#feedback)).

Exit codes are in [agents.md, section 1](agents.md#1-everyday-use-project-already-set-up). Every
bug found in real use adds or updates an entry here, in the same commit as its fix.

## Setting up the dev machine and connecting

### `client.toml: file not found`
- **Why**: this dev machine was never set up, so mulebox does not know which node to use.
- **Confirm**: `ls ~/.config/mulebox/client.toml`
- **Fix**: `mulebox setup <node>` writes it ([install.md, section 2](install.md#2-install-on-the-dev-machine)).
- **Who**: the user, who knows the node's name.

### `node unreachable: cannot connect to build-1 over ssh` (exit 3)
- **Why**: mulebox's ssh never prompts: a host key not yet accepted, a key with a passphrase not in
  the ssh agent, or the template's example name `build-1` left in `client.toml`.
- **Confirm**: `ssh build-1 true` must succeed and ask nothing; `grep coordinator ~/.config/mulebox/client.toml`.
- **Fix**: log in once by hand to accept the host key, load the key into the ssh agent, or put the
  node's real name in `client.toml`.
- **Who**: the user.

### Exit 3, or a node offline after a reboot or a network drop, when it worked before
- **Why**: the node's address probably changed.
- **Confirm**: `ssh <node> true` fails; the router lists the node under a new address.
- **Fix**: give the node a fixed address and update the configs:
  [Give every machine a fixed address](setup.md#give-every-machine-a-fixed-address).
- **Who**: the user.

### An agent in a sandbox (such as Codex) gets exit 3 or `cannot bind`, while `ssh build-1 true` works in a terminal
- **Why**: the ssh config shares one connection per host (`ControlMaster` with a `ControlPath`),
  and the sandbox cannot make that socket.
- **Confirm**: `ssh -G build-1 | grep -i controlmaster`
- **Fix**: since 1.59.3 mulebox uses a connection of its own for the agent: upgrade the dev
  machine (`uv tool upgrade mulebox`). Nothing in the ssh config needs to change.
- **Who**: the user.

### `mulebox setup`: `this dev machine does not know a machine called ...`
- **Why**: the name is not one ssh can find.
- **Confirm**: `ssh -G <name> | grep '^hostname'` prints the name itself back.
- **Fix**: give what you would type after `ssh`: a `Host` alias from `~/.ssh/config` (with
  `HostName <address>` under it), an address such as `192.168.1.50`, or `alice@192.168.1.50`.
- **Who**: you, with the name from the user.

### `mulebox setup`: `cannot reach ...`
- **Why**: the name is known but the machine does not answer.
- **Confirm**: `ping -c 1 <address>`; `ssh <node> true`.
- **Fix**: check that it is on, on this network (or VPN), and runs an ssh server.
- **Who**: the user.

### `mulebox setup`: `cannot log in to ... without a prompt`
- **Why**: the machine answers but refuses the login.
- **Confirm**: `ssh -o BatchMode=yes <node> true`
- **Fix**: `ssh-copy-id <node>`, then `ssh <node> true` once.
- **Who**: the user.

### A `mulebox-setup-check` job waits in line after `mulebox setup` was stopped
- **Why**: before 1.99.3, a `setup` killed (a `timeout`, a closed terminal) while its first job
  waited left that job in line, as the kill reached `setup` and not the check it ran; nothing
  waited for its result. Ctrl-C always took it back.
- **Confirm**: `mulebox queue` lists `mulebox-setup-check` queued while no `setup` runs.
- **Fix**: `mulebox cancel <job-id>`; from 1.99.4 a killed `setup` takes it back itself and says
  "stopped while its first job waited: ... cancelled". (1.99.3 tried, but a `setup` started in
  the background, as agents run it, passed on an ignored SIGINT to the check it ran, which then
  never heard it.)
- **Who**: the user, or the agent that ran `setup`.

### `[dev.off] on this machine mulebox is off since ...` (exit 5)

- **Why**: `mulebox off` was typed on this dev machine, which sends no work until `mulebox on`.
- **Confirm**: `mulebox status` says since when, by whom and why.
- **Fix**: `mulebox on`. An agent asks its user first, or runs the project's own checks directly, as in a
  project without mulebox.
- **Who**: you.

### `mulebox doctor` warns that the dev machine and the node differ
- **Why**: one side was upgraded and the other not.
- **Confirm**: `mulebox doctor` names both versions.
- **Fix**: upgrade the older side: [install.md, Upgrade](install.md#upgrade).
- **Who**: you for the dev machine if allowed; the node with `mulebox setup <node>`, which the
  user approves.

### `node.toml: file not found` from `mulebox toolchain` on the dev machine
- **Why**: that command belongs to the node.
- **Fix**: run it on the node: [install.md, Toolchains](install.md#toolchains).
- **Who**: the user.

## Setting up a project

### `no .mulebox.yml here or in any parent directory` (exit 2)
- **Why**: the command ran outside the project, or the project has no file yet.
- **Confirm**: `git rev-parse --show-toplevel` and `ls .mulebox.yml` there.
- **Fix**: run it from the project, or `mulebox init` writes a first file
  ([getting-started.md](getting-started.md#3-set-up-the-project)).
- **Who**: you.

### `is not inside a git worktree` or `has no commits yet` (exit 2)
- **Why**: mulebox uploads the files git knows about, and records the commit a job came from.
- **Confirm**: `git status`
- **Fix**: `git init`, or commit once, then run it again.
- **Who**: you, if the user is fine with a commit.

### `no node offers docker`, or another need (exit 4)
- **Why**: the job's `needs` names something no node lists in `capabilities`.
- **Confirm**: `mulebox doctor` shows what each node offers.
- **Fix**: add it to `capabilities` in the node's `node.toml` ([install.md, Node config](install.md#node-config)),
  or change the job's `needs` if it asks for too much.
- **Who**: the user for the node; you for `.mulebox.yml`.

### `toolchain node ... is not installed on this worker` (exit 5)
- **Why**: the project pins a version the node lacks and cannot install by itself.
- **Confirm**: the error lists the versions the node has.
- **Fix**: pin one it lists if it matches the project; otherwise the version is installed on the
  node ([install.md, Toolchains](install.md#toolchains)).
- **Who**: you for the pin; the user for the node.

### `snapshot is ... over the 1.1 GB upload limit`
- **Why**: build output or data is tracked by git.
- **Confirm**: `git ls-files | xargs du -ch 2>/dev/null | tail -1`
- **Fix**: add generated folders to `.gitignore`, or to `exclude` in `.mulebox.yml`.
- **Who**: you.

## Jobs

### `go: command not found` (or `cargo`, `uv`, `bun`; exit 127) on the node, or doctor's `tools` warning
- **Why**: a job finds what the owner finds in an interactive login shell on the node, plus the
  usual tool folders and `job_path` (from 1.88.0; [install.md, Node config](install.md#node-config)).
  So the node lacks the tool, or has it where no shell there finds it. A node on an older
  mulebox finds only the service's own `PATH` and `job_path`.
- **Confirm**: `mulebox doctor` names the tool and the nodes without it. On the node,
  `ssh <node> 'bash -lic "command -v go"'` prints nothing when no shell finds it.
- **Fix**: install the tool on the node; jobs find it within 5 minutes, with no restart. If it is
  installed where no shell finds it, add its folder to the list in `job_path` in
  `~/.config/mulebox/node.toml`, above the first `[table]`, keeping what is there, such as
  `job_path = ["~/.cargo/bin", "/opt/tools/bin"]`; that applies from the next job. Then
  `mulebox check --again`. Do not install the tool or add a work-around to the project.
- **Who**: the user.

### The job fails on the node and passes on the dev machine
- **Why**, usually: a file git ignores or a `.env` file, which are not uploaded; a tool only in
  your login shell's `PATH` (exit 127, see [getting-started.md, section 2](getting-started.md#2-decide-where-the-projects-tools-come-from));
  or macOS against Linux, such as the case of a file name.
- **Confirm**: `mulebox logs <job-id> --summary`; `git check-ignore -v <file>` for a missing file.
- **Fix**: commit what the job needs, or make the code work on Linux.
- **Who**: you.

### `queued, position 1; waiting: no node for this job is online`
- **Why**: the worker that offers what the job needs is off or stopped.
- **Confirm**: `mulebox machine list`
- **Fix**: nothing starts until it is back: see [The node](#the-node).
- **Who**: the user.

### A job waits with no such line
- **Why**: normal: there is one line for everyone, other projects and CI share it.
- **Confirm**: `mulebox queue` shows the line and why each job waits.
- **Fix**: none; run `mulebox check` in the background and go on working.
- **Who**: nobody.

### A running job shows no progress: no bar on its card, no `progress` in `mulebox status <job-id> --json`'s `activity`
- **Why**: nothing tells how far it is yet. Progress needs the test runner's own count (pytest's
  `[ 45%]`, Playwright's `[120/340]`), a last passing run of the same job and command to count its
  tests against, or 3 passed runs for the stages' usual lengths.
- **Fix**: none; it comes once the job has that history. Do not work one out from `usual`
  ([agents.md, 1a](agents.md#1a-time-limits)).
- **Who**: nobody.

### A run fails with `error [data.fetch]`

`mulebox data path` found no copy young enough and could not fetch one there. The message ends with the command's last line. The
node had failed before that too: on it, `mulebox data list` shows how often and why, and `last.log` beside the copies has the
whole output. A slow or broken line heals by itself, as the node tries again; a wrong `fetch:` is the agent's to correct
(`mulebox guide data`). Raise `max_age` only if the user accepts older data.

When it ends with `context deadline exceeded` after 5 minutes, the scanner gave up by itself, not mulebox: Trivy needs
`--timeout 1h` in `fetch:` on a slow line.

### `usage: not measured (its node was older than this mulebox)` on an up-to-date node
- **Why**: before 1.150.7 every run with no usage was said to come from an older node; a run that
  ends before the node's first reading (every 10 s; a short isolated job, whose container is
  listed a moment after it starts) has none either.
- **Confirm**: `mulebox status <job-id>` shows a run of a few seconds; a longer run of the same job
  has its peaks.
- **Fix**: nothing to fix: the run was too short to measure. Upgrade the dev machine for the
  plainer words.
- **Who**: you.

### `the log of job ... has expired` right after the job was sent
- **Why**: before 1.150.6, `mulebox logs <job-id>` read the log, found nothing yet, then asked the
  job's status; if the job wrote its first lines in between, the size it named read as a log the
  node had removed. Seen through the relay, where the two requests are further apart.
- **Confirm**: `mulebox status <job-id>` says the job is queued or running, and a moment later
  `mulebox logs <job-id>` prints its lines.
- **Fix**: upgrade the dev machine (`uv tool upgrade mulebox`); until then, `mulebox logs -f
  <job-id>` or ask again. Only a finished job's log can have expired.
- **Who**: you.

### `run_job() got an unexpected keyword argument 'on'` from `mulebox check related`
- **Why**: a bug in the client from 1.169.0 to 1.175.11, whenever a file had changed. No job was sent.
- **Confirm**: `mulebox --version` on the dev machine is in that range.
- **Fix**: upgrade mulebox on the dev machine to 1.175.12 or newer; the node needs no change.
  Until then, `mulebox check` runs the full job.
- **Who**: whoever runs mulebox on the dev machine.

### `mulebox check related` always runs the full job, saying a lockfile or `package.json` changed
- **Why**: the change is counted from the merge base with the default branch. When pull
  requests target another branch (such as `develop`), the branch differs from the default one in
  every file merged since, lockfiles included, and those can reach every test. Before 1.120.0 a
  version bump in `package.json` and its lockfile did the same.
- **Confirm**: `git diff --name-only $(git merge-base HEAD origin/HEAD)` lists far more files than
  your change.
- **Fix**: name the branch on the related job, `base: develop`, and upgrade the dev machine to
  1.120.0 or later, where a manifest changed only in its `version` is left out.
- **Who**: the project's agent, in `.mulebox.yml`.

### A vitest job `passed` with no test count, its log ending `No affected test files found`
- **Why**: before 1.120.1, mulebox did not read vitest's `No affected test files found` or `No
  test files found` as a summary, so the run passed with no count and the "none ran" rule never
  applied.
- **Confirm**: the job's end line gives no `tests ran`; `mulebox logs <job-id>` ends with vitest's
  line.
- **Fix**: upgrade the node to 1.120.1 or later. An ordinary job then fails with exit 8 (none
  ran); a related run (`mulebox check related`) ends passed, saying no test reaches the changed
  files and that nothing was tested.
- **Who**: the owner, `mulebox setup <node> --when-idle`.

### `mulebox passed` in a workflow: `mulebox: command not found` (exit 127) or `client.toml: file not found`
- **Why**: before 1.122.5, a job on the node's runner had the runner's own PATH, the one it was
  configured with, often without `~/.mulebox/bin`; and `mulebox passed` asked through a dev
  machine's client config, which a node does not have. With the gate job failed, a workflow whose
  heavy job's condition lacks `!cancelled()` skips it and the confirming job fails.
- **Confirm**: the `mulebox-gate` job's log shows either line; `mulebox doctor` names the
  node's version.
- **Fix**: upgrade the node to 1.122.5 or later; its started hook adds `~/.mulebox/bin` to the
  job's PATH and `mulebox passed` asks through the node's own link. Give the heavy job
  `if: ${{ !cancelled() && needs.mulebox-gate.outputs.passed != 'true' }}`, as in
  [agents.md](agents.md#1g-ci-asks-the-node), so a failed gate job runs it in full.
- **Who**: the owner (`mulebox setup <node> --when-idle`); the project's workflow, on the user's
  yes.

### `mulebox passed` on an isolated runner: `no, the runner names no project`
- **Why**: a sealed runner's `mulebox-gate` job is answered only for the project the owner named
  for that runner (1.130.0); its metadata holds the repository, not the project's name.
- **Confirm**: the `mulebox-gate` job's log; on the node, `mulebox runner list` shows the runner
  `isolated`.
- **Fix**: `mulebox runner caches <runner> --project <project>` on the node, with the name in
  the project's `.mulebox.yml`. On an isolated runner it names the project only.
- **Who**: the owner.

### After an upgrade, CI's gate job says `no mulebox on this machine: every job runs`, on the node's own isolated runner
- **What you see**: the files passed `mulebox check`, yet the run's `mulebox-gate` job prints that
  line and the whole suite runs again. The job waited while the node was upgraded, or came to a
  runner whose container was started before the upgrade.
- **Why**: before 1.184.4 the new worker let such a job in but never told it that it may ask, as
  it could not tell a waiting job's request from one a running job had rewritten. Since then the
  stopping worker leaves word of a job it has not answered.
- **Confirm**: on the node, `journalctl --user -u mulebox-worker | grep "taking over"` names the
  container (`mulebox-place-<runner>-<8 letters or digits>`); the last part is also the end of the
  runner's name in the GitHub job's log ("Set up job").
- **Fix**: upgrade the node to 1.184.4 or later. The upgrade to it can still meet the fault once,
  as the older worker leaves no such word; so can the first upgrade after a rollback. The run itself needs nothing:
  its suite ran in full. A line starting `mulebox: passed check: no, ...` is a real answer, not this.
- **Who**: the owner (`mulebox setup <node> --when-idle`).

### A GitHub job in a slot shows no progress
- **Why**: it needs 3 passed runs of the same repository and job to time its steps by, or the
  list of steps the runner writes to its diary first, and a node and coordinator on 1.82 or later.
- **Confirm**: `mulebox doctor` names their versions.
- **Fix**: none; it comes after 3 passed runs.
- **Who**: nobody.

### A GitHub run fails at checkout with `EACCES: permission denied`, after a run was cancelled
- **What you see**: on a self-hosted runner, `actions/checkout` fails with `EACCES: permission
  denied, unlink '.../_work/<repo>/<repo>/...'` (or `rmdir`), and every later run of that runner
  fails the same way. An earlier run was cancelled on GitHub (its log: "Job cancellation request
  received"; `mulebox status <job-id>` says "cancelled on GitHub").
- **Why**: the workflow's Compose containers wrote files as root into the checkout. Its own last
  step would have removed them, but a cancelled run never gets to it, and its containers may
  still be writing as it ends. The runner's user cannot remove files root owns. Often the cancel
  was the workflow's own `timeout-minutes`: GitHub starts that clock when the runner accepts the
  job, so the time it waited in mulebox's line for a build slot counts against it (`mulebox
  status` says how much: "cancelled on GitHub after 30m 00s, 21m 00s of it waiting here").
- **Confirm**: on the node, `find <runners root>/<runner>/_work ! -user "$(id -un)" | head`
  lists the files (the runners root is in `node.toml`, `[roots]`).
- **Fix**: a node on 1.103 or later does it by itself: after every run, whatever its result, and
  again before the next run's checkout, the runner's job hooks remove the containers that run
  started from that runner's `_work` and give its files back through a throwaway container, no
  sudo; the run's log says "gave N files back to the runner's user". On an older node, upgrade it
  (`mulebox setup <node> --when-idle`); the next run's start then repairs it. If the log says
  "left alone N containers started from this runner's workspace outside a run", those are not a
  run's (yours, or from before the upgrade): remove them yourself if they should go. If it says
  "not given back, as a container of the run that wrote them is still there" or "Docker does not
  answer", the next run's hooks try again. If it names a container "started from this runner's
  workspace after a run of it that never ended cleanly" (the runner or the node crashed in a
  run), mulebox cannot tell whether that run or you started it, so it neither removes it nor
  gives files back while it is there: remove it (`docker rm --force --volumes <name>`) if it is
  not yours. Do not start a stack of your own from a runner's checkout (`_work`): one started
  while a run of that runner goes on cannot be told from the run's and is removed with its
  anonymous volumes. If a run fails at "Set up job" with "WARNING: the helper container ... is
  still there" and "the runner's workspace is not ready for the checkout", a helper an earlier
  hook started to give files back is not proven gone (the node's Docker did not answer): the
  job failed on purpose rather than check out beside it, and its slot was released; check
  Docker on the node (`docker ps --filter label=mulebox.runner`) and rerun. A line "WARNING:
  Docker does not answer ... the run goes on" with no failure means no helper was running: the
  run went on, and its files are given back once Docker answers again. Files with
  more than one name (hard links) keep their
  owner, as another name can be outside the workspace; the checkout can still remove them. Set
  `timeout-minutes` with the queue in mind: the job's own longest time plus how long it may wait
  for a slot on a busy node, or leave it out and let mulebox's hook give up after its own wait
  (`MULEBOX_HOOK_TIMEOUT_MIN`, 120 minutes by default); the next entry has the details.
- **Who**: the user (upgrades the node, owns the workflow's `timeout-minutes`). If the run's log
  says "there is no Docker here to give them back" or "giving them back failed", the user removes
  the files on the node.

### Every isolated runner is offline on GitHub after a new runner release
- **What you see**: on GitHub every isolated runner of the node shows offline and CI waits as
  queued; the worker's journal repeats `` `docker build --pull` failed`` with `lookup ghcr.io`, or
  a build stopped after 30 minutes, once for each runner.
- **Why**: a new runner release needs a new image, with a new base layer of a few hundred MB.
  Before 1.144.0 each runner built it at once, each pulling the base within the build's
  30-minute limit, and `--pull` asked the registry even when the base was on the node: on a slow
  line (37 KB/s seen 2026-12-17) no build could finish, and with DNS down none could start.
- **Confirm**: `mulebox machine list` shows the node older than 1.144.0; on the node `ps -eo
  args | grep "docker build"` shows one build per runner; `docker images` lacks
  `mulebox-runner:<version>-...` for the new release.
- **Fix**: upgrade the node (`mulebox setup <node> --when-idle`): one build, which every runner
  waits for, the base pulled with hours to finish. To skip the wait on a slow line, load the
  base from a faster machine: `docker save --platform linux/amd64
  ghcr.io/actions/actions-runner:<version> | ssh <node> docker load`; the next round builds from
  it in a minute, even with the registry out of reach.
- **Who**: the owner.

### An isolated runner's checkout is slow, or its hook says the node's copy `is not used for this job`
- **What you see**: on an isolated runner, `actions/checkout` downloads the whole repository
  again (minutes on a slow line), and the job's hook printed `mulebox: the node has no copy of
  <repo> yet` or `mulebox: the node's copy of <repo> is not used for this job (...)`.
- **Why**: the node keeps one copy of the repository for its checkouts (github-runners.md, A
  checkout that fetches only what changed). There is none yet: the worker makes it in the
  background after the runner is added, one full download that can take a while on a slow line,
  and tries again after 10 minutes, an hour, then every 6 hours when it fails. Or the node's
  fetch of the job's commit failed, or had not ended 45 s after the job got its slot and was
  stopped (a large push on a slow line), or a private repository's token could not be had from
  the node's `gh`, or the copy held the commit without all of it (then it is made again). The
  line names why. The job's checkout fetches what the copy lacks (all of it when the copy was
  broken and turned off); it never fails for it.
- **Confirm**: `mulebox runner mirror list` on the node shows the copy as `ready`, or not;
  `mulebox service logs worker` says why a copy was not made (`copy of <repo> not made`). For a
  private repository, `gh auth status` on the node.
- **Fix**: none for the first job of a new runner. A copy that keeps failing (a broken one, or
  history rewritten by a force push): `mulebox runner mirror reset <runner>`, and the worker makes
  it again. For a private repository, `gh auth login` on the node as the repository's admin.
- **Who**: the owner of the node.

### "Pause all machines" on the dashboard seems to do nothing

- **Why**: before 1.204.4 the menu showed nothing while the node was asked, which takes seconds on a slow line or a busy node.
- **Confirm**: `mulebox machine list` says `draining` and who paused it.
- **Fix**: none needed, the pause holds; `mulebox setup <host>` for the version that says so on the page.
- **Who**: the user, or an agent on the user's word.

### A check failed at stage `images` with "none of its sources had it", while the network was down

- **Why**: before 1.204.2 a pull through a list of Docker mirrors that failed on the network ended as
  a failed check (exit 1), and the same files gave that failure back without a new run. Now it ends as
  a job that could not start (exit 5, `images.unreachable`), and says that a source was out of reach.
- **Confirm**: `mulebox logs <id>`: the lines above it name the network (`no such host`, `no route to
  host`), not `manifest unknown`.
- **Fix**: `mulebox check --again` once the network is back; `mulebox setup <host>` for the new version.
- **Who**: the agent; the upgrade, the user or an agent on the user's word.

### `error: unable to normalize alternate object path: /mulebox-mirror/objects` in a job's git
- **What you see**: every git command of a job on an isolated runner prints that line.
- **Why**: the job's container was given `GIT_ALTERNATE_OBJECT_DIRECTORIES` with no copy mounted
  at `/mulebox-mirror`. mulebox sets the variable only together with the copy, so a workflow that
  sets it itself, or a step that unmounts or hides the folder, brings this; git still works, it
  only warns.
- **Confirm**: the job's environment (`env` in a step) and whether `/mulebox-mirror/objects`
  exists in the container.
- **Fix**: do not set `GIT_ALTERNATE_OBJECT_DIRECTORIES` in the workflow; if it comes from
  mulebox, file an issue with the job's log.
- **Who**: the workflow's author, or mulebox's maintainers.

### A GitHub run is cancelled while it waited for a build slot, or `GitHub's time limit counts this wait`
- **What you see**: on GitHub, "The job running on runner ... has exceeded the maximum execution
  time of 30 minutes" on a run whose log shows `mulebox: waiting for a build slot (position N)`;
  `mulebox status` or `mulebox queue` saying `github: GitHub's time limit counts this wait`;
  `mulebox doctor` or `mulebox init` warning that a workflow job "runs on mulebox runners ... with
  timeout-minutes N".
- **Why**: GitHub's job-level `timeout-minutes` counts from when a runner takes the job. A mulebox
  runner takes it and then waits for a slot in its job-started hook, so the wait counts too, and a
  busy node can use up a tight limit before the first step. A step's own `timeout-minutes` starts
  when that step runs, so the wait never counts there.
- **Confirm**: the run's log on GitHub has the `waiting for a build slot` lines before its first
  step; `grep -n timeout-minutes .github/workflows/*.yml` shows the limit on the job, beside
  `runs-on` naming `self-hosted` or `mulebox`.
- **Fix**: on a host runner, set it to `jit` (you are the repository's admin) or `once` (you are
  not), so the run waits in GitHub's queue, where the limit does not count
  ([How GitHub runners work](github-runners.md)). Or put the limit on the long steps
  (`timeout-minutes:` under each such step) and leave the job's at GitHub's 360-minute default, or set the job's to cover the wait (as long as the
  runner's `MULEBOX_HOOK_TIMEOUT_MIN`, 120 minutes unless the node sets it) plus the run. Then rerun the cancelled run.
- **Who**: the user, as the workflow is theirs; an agent proposes the change and makes it only
  when asked.
- **Isolated runners** (`runner add --isolated`): the run's log on GitHub says `waiting for the
  node's answer; GitHub's time limit counts this wait`, in general words, as do `mulebox status`
  and `mulebox queue`: the node never reads an isolated run's files, so it cannot name the limit.

### A runner in `jit` or `once` mode takes no job: the run stays `Queued` on GitHub
- **What you see**: on GitHub the run says "Waiting for a runner to pick up this job"; `mulebox
  queue` lists it under `Waiting in GitHub's queue`, and its row in the line stays waiting, or no
  such heading shows at all.
- **Why**: in these modes the runner's own service is stopped on purpose, and the node starts a
  runner only once the line grants the run a slot. So: the line is full or held (the row's
  `waiting:` line says why); or the node cannot read the repository's queue (`gh` signed out, or
  near its rate limit: the worker pauses its polls and says so); or the runner could not be made
  (`jit` without admin rights), which rests that runner 5 minutes; or the node runs a mulebox older
  than the mode (1.124.0 for `jit`, 1.125.0 for `once`), which starts nothing on a grant. Right
  after a reboot `gh` may answer without its token until the desktop login unlocks the keyring it
  keeps the token in (seen 2026-12-19): before 1.146.2 the worker then read the signed-out limit
  (60 an hour) and stopped polling until that hour reset, up to an hour of `polls wait for
  GitHub's limit`; since 1.146.2 it says `answered without its token` and asks again each minute.
- **Confirm**: `mulebox queue` for the row's `waiting:` line; on the node, `mulebox service logs
  worker | grep -E "gh_watch|jit_host|once_host"` for `not read`, `no runner for slot` or `listens
  again`; `mulebox runner list` for the runner's mode; `mulebox --version` on the node.
- **Fix**: wait for room, or move or boost the row like any job; sign the node's `gh` in again
  (`gh auth login` on the node; on an older mulebox stuck after a reboot, `mulebox service restart
  worker` once `gh auth status` passes); for `jit`, the node's `gh` must be an admin of the repository,
  else use `once`; before going back to an older mulebox, `mulebox runner mode <runner> listen`.
- **Who**: the user for `gh` and the mode; an agent may read the queue and logs and propose.

### A `jit` runner's folder `<runner>-<8 letters>` stays after its run, with its slot open
- **What you see**: on the node, `ls ~/.mulebox/runners` lists folders such as
  `build-1-app-hh9elz5e` long after their runs ended; `systemctl list-units 'mulebox-01*'` shows
  their slots' slices still active, empty.
- **Why**: before 1.147.3 the wrapper that starts a just-in-time runner wrote the file saying it
  had ended (`.mulebox-jit-done`) only when its service started again. A runner's user unit
  restarts by itself, but with slices on a `jit` round runs as a unit in a slot that is not
  restarted, and nothing at all restarts after a reboot, so the file never came and the worker
  kept the folder, the slot and the line's grant (seen 2026-12-19).
- **Confirm**: in such a folder there is `.mulebox-jit.json` with `"ran": true` and no
  `.mulebox-jit-done`, and its `.mulebox-unit.log` ends with `Exiting runner...`.
- **Fix**: upgrade the node to 1.147.3 or later (`mulebox setup <node> --when-idle`); its worker
  counts a round whose service is gone, with no job process, as ended, and removes the folder and
  closes the slot about 90 s later. Nothing to remove by hand.
- **Who**: the user upgrades; an agent may read the folders and propose it.

### A runner in `once` mode is back in `listen` by itself
- **What you see**: `mulebox runner list` shows the runner `running` (listening) where you set
  `once`; the worker's log says `listens again (mode listen)` with why.
- **Why**: a `--once` round failed before any job: GitHub dropped `--once`, removed the runner, or
  refused its version; or the runner is newer than any mulebox tried `--once` with. mulebox puts it
  back in `listen` so CI keeps running; only its time limit counts the wait again.
- **Confirm**: `mulebox service logs worker | grep "listens again"` on the node.
- **Fix**: a newer mulebox may know the runner's version; `mulebox runner mode <runner> once` tries
  again. If GitHub dropped `--once`, ask the repository's admin for a way to make just-in-time
  runners ([How GitHub runners work](github-runners.md#which-one-to-pick)), or keep `listen`.
- **Who**: the user.

### A free slot stays free while a job waits for its own branch, and GitHub runs wait behind it
- **What you see**: the Jobs box shows one job running and a free slot; the first waiting row
  says `<job> is running on this branch`; GitHub runs and agent jobs behind it keep waiting.
- **Why**: a GitHub run starts only when no row ahead of it could start on the node; a job
  waiting for its own branch's folder was counted as one that could, though it cannot until the
  job on its branch ends. Agent jobs behind the runs then waited for the runs. Fixed in 1.125.5.
- **Confirm**: `mulebox queue`: the first waiting row's `waiting:` line names the job on its
  branch, and the node has a free slot (`mulebox machine list`).
- **Fix**: upgrade the node (`mulebox setup <node> --when-idle`). Before that, moving the GitHub
  run up past that row lets it start.
- **Who**: the user, who upgrades the node.

### A boosted job seems to get no more CPU than before
- **What you see**: a job or GitHub run boosted from the dashboard or `mulebox boost` keeps a low
  Cores figure on its card while another job beside it uses most of the node.
- **Why**: one of two. The job may not be short of CPU at all: a step that waits on the network
  or the disk asks for little, and a boost gives only what is asked; the card then says "Boosted,
  using what it asks". Or the boost does not reach the part that works: a weight counts only
  against its siblings in the cgroup tree, and without job slices a job's containers sit in
  Docker's `system.slice` while its own processes sit in the owner's `user.slice`, so the boost
  never crosses between them (drilled on a real node 2026-12-16: a boosted run got 2.3 of 8
  cores against an unboosted container). A host runner's workflow containers are out of reach
  even with slices, as the runner makes them itself.
- **Confirm**: `mulebox status <job> --json`: `activity.cpu_waiting_pct` under 10 means it is not
  short of CPU; `activity.boost_reach` says `full`, `partial` (with `boost_outside`, the
  containers out of reach) or `best-effort`. On the node, `systemd-cgls /mulebox.slice` shows
  each job's slice with its unit and containers when slices are on.
- **Fix**: nothing for a job using what it asks. For `best-effort` on a Linux node, install job
  slices once and turn them on (install.md, Job slices); since 1.145.0 the node's other jobs
  yield while one is boosted, and since 1.146.0 they are also held to one core each while the
  boosted one waits for a core (a job that starts a short process on every turn needs it); an
  older service does less, and `mulebox machine slices status <node>` names its version, says
  whether slices are in use and, if not, why. The gateway's upgrader brings the service up with
  the node.
- **Who**: the owner (one sudo line, once); an agent reads the fields and tells the user.

### A job in a slice lacks something it had before slices
- **What you see**: on a node with job slices on, a job that passed before fails because a tool
  asks for a login session: a credential helper that uses the session bus, `systemctl --user`,
  or a program that wants `XDG_RUNTIME_DIR`.
- **Why**: with slices a job's host unit is a system unit run as the owner (`User=`), started by
  mulebox-slices, not a unit of the owner's user manager. It has no login session of its own:
  the worker passes `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` in its environment only
  while the owner's user manager runs (`/run/user/<uid>` exists), and `systemctl --user` from a
  system unit does not reach that manager.
- **Confirm**: `mulebox machine slices status <node>` says `on`; the job's log shows the tool's
  error about a missing session, bus or runtime folder; the same job passes with slices off.
- **Fix**: keep the owner's user manager running (lingering: `sudo loginctl enable-linger
  <user>`, which mulebox's own services need anyway), or turn slices off for that node (`mulebox
  machine slices off <node>`) and file the tool with `mulebox feedback` so mulebox can pass what
  it needs.
- **Who**: the owner.

### Two boosted jobs run at once on one node
- **What you see**: `mulebox queue` shows two jobs `running, boosted` on the same node, at least
  one a GitHub run, though the node's `boosts` setting is 1
  (`mulebox machine config <node>` shows it). With 2 or more this is what you asked for.
- **Why**: a waiting GitHub run's slot was granted without asking whether a boosted job ran on the
  node; only an agent job's claim and the quick place asked. Two boosts then share the node, so
  neither gets more. Fixed in 1.109.8.
- **Confirm**: `mulebox machine list` shows the node older than 1.109.8.
- **Fix**: upgrade the node (`mulebox setup <node> --when-idle`). Until then, give one of the two
  its boost back (its three dots, Normal); boosting a running job also takes the boost from the
  others there.
- **Who**: the owner.

### A GitHub run first in line holds back jobs behind it on a free node, after it was cancelled on GitHub
- **What you see**: `mulebox queue` with nothing running and a GitHub run first in line, waiting
  minutes, while the jobs behind it, of any project, do not start; on GitHub that run already
  shows as cancelled.
- **Why**: GitHub's runner never tells a job-started hook that the job was cancelled: it kills
  the job process five minutes later, and until then the hook kept the run's place. When the same
  runner took the repository's next run at once, supervision took that run's process for the
  old one, and the dead row held the line until the runner was idle for a minute. Fixed in
  1.109.5: the waiting hook reads GitHub's cancel in the runner's diary and leaves the line within
  seconds, and a runner's next job ends any reservation the last one left. In 1.109.5 the hook's
  script still killed the cancelled job's process, so GitHub only finished the run, and gave the
  runner its next job, five minutes later; since 1.109.7 the job ends at once.
- **Confirm**: `grep -n "Cancellation/Shutdown" <runners>/<runner>/_diag/Worker_*.log` on the node
  shows the cancel; `mulebox machine list` shows the node older than 1.109.5 (older than 1.109.7
  when the row leaves but the runner takes its next run only five minutes later).
- **Fix**: upgrade the node (`mulebox setup <node> --when-idle`); since 1.109.7 the worker's start
  also rewrites its runners' hook scripts. Until then the owner cancels the
  row from the dashboard (its three dots, "Cancel on GitHub"); an agent's key may not cancel a
  GitHub run.
- **Who**: the owner.

### Progress says "about" and seems to stand still
- **Why**: an estimate (`source` `tests` or `stages`), not the runner's own count. A stage past its
  usual length holds there, and an estimate never says 100% while the job runs.
- **Fix**: none; the job is judged by its check-ins, not its progress.
- **Who**: nobody.

### `stale` warning at the end
- **Why**: files were edited while the job ran; the result belongs to the upload.
- **Fix**: run it again.
- **Who**: you.

### Exit 75, `interrupted`
- **Why**: the node restarted, or its worker did (a plain `mulebox service restart worker`
  interrupts running jobs; [install.md, Restarting the services](install.md#restarting-the-services)).
- **Fix**: run it again once.
- **Who**: you.

### `interrupted in 2h 02m` for a job that ran seconds, after a power cut
- **Why**: before 1.130.4, a job whose node lost power was ended when the coordinator noticed,
  hours later when the power came back, so its time counted the whole outage.
- **Confirm**: `mulebox status <job-id>`; `uptime` on the node shows the boot after the cut.
- **Fix**: none needed from 1.130.4: such a job ends when its worker was last heard. Older
  records keep their long times.
- **Who**: nobody; the owner upgrades the node (`mulebox setup <node> --when-idle`).

### Exit 76, `stopped: stuck`
- **Why**: the job did nothing and nobody answered its question. It says nothing about the code.
- **Confirm**: `mulebox logs <job-id>` shows the last lines.
- **Fix**: find what hangs (a prompt, a server that never exits), then run it again.
- **Who**: you.

### `warning: files changed since the snapshot was taken; this result is stale`
- **Why**: the project's files changed after the job's snapshot was taken, so the result is for
  the files as they were. Before 1.90.1, `mulebox wait` also said it when run from another
  checkout of the same project, such as the main one for a job sent from a worktree, as it
  compared that folder's files with the job's.
- **Confirm**: from the folder the job was sent from, `mulebox check` gives back the same job
  ("ran on exactly these files") when nothing changed.
- **Fix**: if files really changed, `mulebox check` again. Run `mulebox wait` from the folder
  the job was sent from.
- **Who**: you.

### A job's log has expired
- **Why**: logs are kept for 30 days by default.
- **Fix**: `log_days` under `[retention]` in the node's `node.toml` keeps them longer ([install.md, Node config](install.md#node-config)).
- **Who**: the user.

### Containers refused, ports or caches behave oddly
- **Why** and **fix**: [agents.md, 2a](agents.md#2a-projects-that-need-containers-compose) lists
  what is refused and why, and how ports and caches work.

## The node

### `git is required`, `Python cannot create virtual environments here`, or `Python 3.12 or newer is required` from `mulebox setup`
- **Why**: the node lacks what the installer needs.
- **Fix**: `sudo apt-get install git`, or `python3-venv` (or `python3.12-venv`), or a newer Python
  with `MULEBOX_PYTHON=python3.12`; then the same `mulebox setup` again.
- **Who**: the user (sudo).

### `'systemctl --user' does not work`
- **Why**: a `su` or `sudo -u` session has no user manager.
- **Fix**: log in as the node's user over ssh or a desktop session.
- **Who**: the user.

### Services stop after logout or do not start at boot
- **Why**: systemd's linger is off for the node's user.
- **Confirm**: `loginctl show-user alice -p Linger` says `Linger=no`.
- **Fix**: `sudo loginctl enable-linger alice`.
- **Who**: the user (sudo).

### A Mac node runs nothing after a restart
- **Why**: its services start when its user logs in.
- **Fix**: turn on automatic login for that user, or log in once.
- **Who**: the user.

### Cancel on a waiting upgrade says `this is not a job that can be cancelled here`
- **What you see**: on the dashboard, Cancel upgrade on a row "mulebox upgrade to X" that waits
  in line answers "Not changed" with that sentence, and the upgrade stays first.
- **Why**: before 1.97.1 the dashboard passed only jobs to the coordinator, which does cancel a
  waiting upgrade; found on the real node on 2026-12-10.
- **Confirm**: `mulebox status <id>` says the row is `queued`.
- **Fix**: `mulebox cancel <id>` from the dev machine; upgrade the node to 1.97.1 or later. Once
  an upgrade installs it cannot be cancelled, and the dashboard says so.
- **Who**: the user, or an agent with the id.

### A generated or edited `node.toml` does not validate
- **Why**: a field has a wrong value; the error names the file and the field.
- **Fix**: correct that field, then run the installer again.
- **Who**: the user.

### `[node.off] on the node with the queue mulebox is off since ...` (exit 4)

- **Why**: `mulebox off` was typed on the node with the queue. A new job would wait there for ever, so it is
  refused; jobs already in line wait, and the queue, logs and results can still be read. `mulebox setup`,
  `mulebox service install` or `restart` and adding a runner give the same code on a node that is
  off, as each would turn it on.
- **Confirm**: `mulebox status` on the dev machine or on the node says since when, by whom and why; away
  from home only since when.
- **Fix**: `mulebox on build-1` on a dev machine at home, or `mulebox on` on the node; then send it again.
- **Who**: the owner. An agent passes this on and does not turn it on by itself.

### `[power.failed]` from `mulebox off` or `mulebox on` (exit 1)

- **Why**: one part did not stop or start; the line above the error names it and says why. `the pause of
  build-1: failed` means that the queue's machine did not answer, so the node may still get no job. `is at
  work on this machine` means that another `off` or `on`, or a change of the services, has not ended. `could
  not be read` means that what still runs is not known; `mulebox off --now` does not wait for it.
  `its container ... is still there`, or a Docker error after a runner's name, means that an isolated runner's container
  was not seen gone: `docker ps` on the node shows it, and Docker must answer first.
  Before 1.220.7 a job's slice that had just ended by itself (`NoSuchUnit`) and an icon that could not start
  counted as such a part too, and the node took no job until the command was typed again.
- **Confirm**: `mulebox status` shows each service and what still runs.
- **Fix**: type the same command again: it does only what is left. For a service that does not stay up,
  `mulebox service logs <name>`.
- **Who**: you.

### A service is not running, or jobs and the worker log errors
- **Confirm**: `mulebox service status` on the node; `mulebox service logs worker coordinator`
  (journalctl on Linux, `~/Library/Logs/mulebox/` on a Mac; `-f` follows).
- **Fix**: `mulebox service restart <name>`. With jobs running, `--when-idle` waits for them
  ([install.md, Restarting the services](install.md#restarting-the-services)).
- **Who**: the user.

### A node shows `resting` or `no docker` in `mulebox machine list`
- **Why**: one of its own checks failed: free space under `min_free`, a folder it cannot write,
  `git` missing, systemd's user manager not answering (linger off), Docker or Xcode not answering,
  or three jobs of different projects in a row that could not start (a rest of 10 minutes).
- **Confirm**: `mulebox machine list` shows what is wrong and the fix under the table.
- **Fix**: the user fixes it; then `mulebox machine check <name>` checks again at once.
  Meanwhile `--on` another node that offers what the job needs.
- **Who**: the user, then you for the check.

### A warning that a node is low on disk
- **Why**: under 10% of the disk, or 10 GB on a small disk, holding its folders. Under its
  `min_free` (5 GB unless set) it takes no job until there is room.
- **Confirm**: `mulebox doctor`; `docker system df` on the node for Docker's share.
- **Fix**: the node cleans up by its own rules (install.md, Disk use and cleanup on its own).
  Beyond them, `mulebox project clean` lists branch folders no job used for 14 days and `--yes`
  removes them; `mulebox project reset <project> --caches` clears a project's package caches.
  Docker's images are not mulebox's to remove.
- **Who**: you may list; removing is the user's call.

### A retired project's node says `unsupported`, `pending` or `running`, and its space is not freed
- **Why**: each node removes a retired project's files itself, with its next contact.
  `pending`: the node is offline, or a job of the project was on it; it cleans up when it is
  back. `unsupported`: the node runs a mulebox older than retired projects, which does not know
  the order; its files stay, and are not counted as freed. `running`: the node is removing them;
  a job of the project (or of a name that differs only in case) waits on that node until it
  answers, however long; a node whose worker restarted gets the order again. An order the node
  never got stays `pending` and goes out again within a minute. A line "not removed on the
  coordinator" names a file the coordinator could not remove, with why; it is tried again
  within the hour and is not counted as freed.
- **Confirm**: `mulebox projects --retired` (each node's state); `mulebox machine list` for the
  node's version and whether it is online.
- **Fix**: bring an offline node back; upgrade an old one (`mulebox setup <node>`): while the
  project is still retired, the node gets its order with its first claim after the upgrade. A
  `running` node that never answers: restart its worker's service, and the order goes out again.
- **Who**: the user; an agent may say what it found.

### `pip` inside the node's venv fails
- **Why**: an upgrade copies the venv in use to a new folder, so its `bin/pip` script may point at
  the old path.
- **Fix**: `~/.mulebox/venv/bin/python -m pip ...`
- **Who**: the user.

### Old venvs and copied wheels pile up on the node
- **Fix**: everything in `~/.mulebox/tmp/` is safe to delete by hand while no upgrade waits or installs.
- **Who**: the user.

### `compose:` services cannot reach each other (`Host is unreachable`), or a published port resets, while `docker0` containers work
- **Why**: NetworkManager manages Docker's `br-*` bridges and detaches their ports.
- **Confirm**: `journalctl -u NetworkManager | grep detached`; `docker network create` with no
  mulebox shows the same.
- **Fix**, as root: `[keyfile]` and `unmanaged-devices=interface-name:br-*;interface-name:veth*`
  in a file in `/etc/NetworkManager/conf.d/`, then reload NetworkManager. New bridges then work.
- **Who**: the user (root).

### Downloads, image pulls and clones fail in every project at once (timed out, name not found)
- **Why**: the node does not reach the internet, or not all of it (since 1.150.0 it checks Docker
  Hub, PyPI, npm, GitHub and its first Docker mirror every 30 s). Not the projects' code.
- **Confirm**: the dashboard's header shows a red "No internet" or an amber "Partly" mark, whose
  panel names each host and how it answered; `mulebox doctor` warns `internet`, and `mulebox
  status <job-id>` has an `internet:` line. Check now in the panel asks the node at once.
- **Fix**: bring the node's network back, then send the jobs again. When only Docker Hub is out of
  reach, add a mirror: `mulebox mirrors add <mirror> --project` or Settings, Docker mirrors.
- **Who**: the user (the network); a mirror, the user or an agent on the user's word.

### npm, pnpm or `node` fail with `ETIMEDOUT` (`connect ETIMEDOUT`, often in `install:`) while `curl` reaches the same address
- **Why**: connections take longer than Node's limit per address (250 ms), as over a VPN or a slow
  network; npm gives up after a few seconds. A node's setting, so it is under The node though the
  job fails.
- **Confirm**: `mulebox run -- curl -sI https://registry.npmjs.org` answers.
- **Fix**: `NODE_OPTIONS = "--network-family-autoselection-attempt-timeout=5000"` under
  `[job_env]` in `node.toml`, then restart the worker.
- **Who**: the user.

## Remote access (from away)

### `remote.code_wrong` right after `--code -`, with a code that was good
- **Why**: before 1.161.1, only some commands read `--code -` from stdin; `mulebox away on`,
  `remote pair`, `remote setup`, `remote projects` and `check --code` sent `-` itself as the code,
  which the gateway counts as a wrong one (five lock codes for 15 minutes), and the good code
  expired while it was retried.
- **Confirm**: `mulebox --version` is below 1.161.1; the error came at once, before any prompt.
- **Fix**: upgrade the dev machine (`uv tool install mulebox@latest --force`); since 1.161.1 every
  `--code -` reads the first line of stdin (client/code_arg.py). Meanwhile give the code itself
  (`--code 123456`), a fresh one.
- **Who**: the agent upgrades; the user gives a fresh code.

### stderr says `going through the relay` while you are at home
- **Why**: the node did not answer on its ssh port within 2 s.
- **Confirm**: `ssh <node> true`
- **Fix**: check the node is on and on this network; `MULEBOX_ROUTE=ssh` forces ssh.
- **Who**: you to check; the user if the node is off.

### `[remote.away_off]` (exit 3)
- **What you see**: nothing reaches the node from away; the error says away mode is off, or that the node is not
  connected to the relay.
- **Why**: away mode is off on the node or its time ended, or the relay is stopped. At home, only a node that was slow
  to answer.
- **Confirm**: the message; on the VPS, `mulebox relay status` says whether the relay runs and which homes are connected.
- **Fix**: where only the relay is stopped, the user starts it from anywhere: `mulebox dashboard open --relay` on this dev
  machine, or `sudo mulebox relay on` on the VPS. The node's side is turned on at home only: `mulebox away on`, with a code from
  their authenticator app. A node that is always connected ([away.md](away.md#always-connected-and-the-relays-switch)) does not
  need it before each trip. Jobs already sent go on.
- **Who**: the user.

### `[relay.plan_changed]` on a second `relay install --expect`
- **What you see**: on a relay already installed, `mulebox relay plan` then `sudo ... relay install
  --expect <digest>` with the plan's own digest refuses: the VPS changed since the plan was made.
- **Why**: the plan, made without root, counted in its digest what only root can see is there already: before
  1.95.5 the check of the sudo rule, and up to 1.221.2 a certificate from Let's Encrypt, whose folder only root opens,
  so the plan fetched it again. Or the VPS did change.
- **Confirm**: `mulebox --version` on the VPS is one of these, and the install with no `--expect` says "nothing to change" or
  fetches no certificate.
- **Fix**: upgrade mulebox on the VPS (`uv tool install --force mulebox==<version>`) and plan again, or run the
  install without `--expect`, as the upgrade steps in docs/relay.md do.
- **Who**: the owner, on the VPS.

### The dashboard opened away from home says "No answer"
- **What you see**: a page that had the queue keeps it, marked as old. One with nothing to show says the cause in full, with the error code
  and the one command that helps: the relay is off, away mode is off, the node cannot be reached, or another.
- **Why**: the page is this machine's own; the node's facts do not come through the relay. "cannot be reached" with two reasons means that the
  relay's answer fits both and the VPS did not say which (`mulebox away on --vps <host>`, once, keeps its name). Point at the mark in the
  page's header: it says why. "too old" means that the node's mulebox, or its gateway, is from before 1.202.0; else away mode is off, or this
  network does not reach the relay.
- **Confirm**: `mulebox remote status`; the page server's own log is `~/.mulebox/away-page/server.log`.
- **Fix**: the relay is off: **Start the relay** on that page. Away mode is off: `mulebox away on`, at home. Too old: `mulebox remote
  upgrade <version> --code -`. The page goes on by itself once the node answers.
- **Who**: the owner.

### The dashboard opened away from home says "This page has closed"
- **Why**: its address is good once, and its server ends 15 minutes after the last page closed or when a newer mulebox replaced it.
- **Fix**: `mulebox dashboard open` again, or the icon's "Open the dashboard".
- **Who**: anyone at that dev machine.

### `[relay.unreachable]` or `[relay.refused]` (exit 3)
- **What you see**: a command from away ends before anything is sent.
- **Why**: this network does not reach the relay, the relay is off (its time ended, or
  somebody stopped it), or the node lost its connection to it for a moment.
- **Confirm**: this machine is online; on the VPS, which is reached from anywhere, `mulebox relay status` says whether the relay runs and which
  homes are connected.
- **Fix**: wait a minute and run it again, once or twice. If it stays, the user looks at the relay: `mulebox dashboard open --relay`
  on this dev machine shows and starts it, as `sudo mulebox relay on` does on the VPS. The node connects by itself while its lock is open.
- **Who**: you, then the user.

### `[remote.session]` or `[remote.session_ended]` (exit 3)
- **What you see**: a command from away breaks off, or ends after a day.
- **Why**: the connection was cut or something on the way changed its bytes; or the session reached its 24 hours.
- **Confirm**: the job went on: `mulebox status <job-id>`.
- **Fix**: run the command again. An upload or `mulebox fetch` goes on where it stopped.
- **Who**: you.

### `[remote.entry_down]` (exit 1)
- **What you see**: the relay and the gateway answer, but every request from away ends with this code.
- **Why**: the gateway cannot reach the coordinator: its service stopped, or mulebox is off on the node
  (`mulebox off`).
- **Confirm**: on the node, `mulebox status`.
- **Fix**: on the node, `mulebox on` if it is off, else `mulebox service restart coordinator`
  ([install.md, The gateway's service](install.md#the-gateways-service-remote-access-from-away)); then send the job again.
- **Who**: the user.

### A node in another place ends each job `interrupted` after a few seconds

What you see: the node is online in `mulebox nodes`, its log (`mulebox service logs worker` there)
repeats `coordinator refused claim: internal error: TypeError`, and a job given to it is
`interrupted`. Why: before 1.175.3 the coordinator failed while it answered such a node, once any
branch of any project had been deleted on a dev machine: the job was given out, the node never
heard of it. Fix (anyone): upgrade the coordinator's node, `mulebox setup <host> --when-idle`; the
other node needs nothing.

### `not taken back: ...` for a file made on a node in another place

What you see: the job passed and its log says `taken back: <file>`, but `mulebox run --take` ends
with `not taken back`; the node's log repeats `coordinator refused taken: no request line on stdin`.
Why: the gateway before 1.175.4 dropped a request over 256 KB, so a file over about 190 KB never came
home. Fix (the owner): release 1.175.4 or later on the coordinator's node, gateway included
(`mulebox setup <host>`). `not taken back: <file> is over 16.8 MB` in the job's log is a limit, not
this fault: use `--keep` and `mulebox fetch`.

### `[remote.not_allowed]`
- **What you see**: `... is for the LAN only`, `... is not open from away`, or `device <name> may not ...`.
- **Why**: from away only job commands of this dev machine's projects are open; steering the line,
  `hold`, project and queue settings, `stats`, `usage`, `storage` and the owner's commands work at
  home only. No setting changes that.
- **Confirm**: stderr said `going through the relay`.
- **Fix**: run it at home.
- **Who**: you, at home; tell the user what waits for it.

### An owner's command from away ends with `[node.unreachable]`, "this command goes over ssh, never through the relay"
- **What you see**: `mulebox remote list`, `remote projects`, `away on`, `away status` and the like, away from home.
- **Why**: they use the owner's own ssh login, which only the home network reaches.
- **Confirm**: `mulebox remote status` works from the same place: the relay is fine.
- **Fix**: run it at home. At home, the node is off or off this network: `mulebox doctor`.
- **Who**: the user.

### `[remote.limit]`
- **What you see**: `<device> has 2 uploads at once already`, `... live views`, or `may not have more than 20 jobs waiting`.
- **Why**: a device has limits from away, so that a stolen one cannot fill the node.
- **Confirm**: `mulebox queue` shows this machine's waiting jobs.
- **Fix**: wait for one to end, or cancel one of your own that is not needed. To raise a limit, at home with a code: the dashboard's
  page Remote access, Settings, or `mulebox remote-gateway limits` on the node.
- **Who**: you; the user raises a limit.

### `[remote.not_paired]`
- **What you see**: every command from away is refused, or `MULEBOX_ROUTE=relay` is.
- **Why**: this dev machine's key is not in the gateway's table: it was never paired with this node, or was forgotten.
- **Confirm**: `mulebox remote status` here; at home, `mulebox remote list`.
- **Fix**: at home, `mulebox remote pair` at a terminal, with the authenticator app. Nothing from away can pair it.
- **Who**: the user.

### `[remote.code_locked]`
- **What you see**: `--code` is refused, also with a good code.
- **Why**: five wrong codes lock codes for 15 minutes. From away they are counted for the device that sent them, and each lock-out in a row
  lasts twice as long, up to a day, until a right code. Another device and home are never locked by it.
- **Confirm**: the message gives the time left.
- **Fix**: wait it out, then give one new code, once; or do it at home, where codes still work. What needs no code works meanwhile. If you
  typed no wrong code, someone else has this dev machine or its key: revoke it.
- **Who**: you wait; the user gives the code.

### `[remote.gateway_old]` on the Remote access page away from home
- **What you see**: the page opened from away says that the gateway on the node is too old to show or change remote access.
- **Why**: the gateway answers this page itself, and this one was installed before it could. Everything else works as before.
- **Confirm**: the queue on the same page still comes, so the node is reached and only this is missing.
- **Fix**: upgrade the node: `mulebox remote upgrade <version> --code -` from away, or `mulebox setup <node>` at home.
- **Who**: the owner.

### `[remote.nodes_off]` in the log of a node in another place
- **What you see**: the node is offline in `mulebox nodes`, and its worker's log repeats this code.
- **Why**: nodes in other places are switched off on the coordinator's node.
- **Confirm**: at home, `mulebox remote nodes`.
- **Fix**: at home, `mulebox remote nodes on`, with one code from the owner's app; the node connects by itself.
- **Who**: the user.

### `mulebox remote upgrade` from away ends with an `[upgrade.*]` code
- **What you see**: the node stays on its version, or the answer does not come.
- **Why**: `not_newer`: it goes forward only; `not_signed`: the release is not signed yet; `fetch_failed`: the node did not reach
  GitHub; `check_failed`: a signature or digest did not match; `unsupported`: the node or its gateway is too old for it;
  `no_answer`: the node is still restarting.
- **Confirm**: `mulebox guide <code>`, and the message.
- **Fix**: `no_answer`: `mulebox remote upgrade --follow <job>`, never a second upgrade. `not_signed` and `fetch_failed`: ask again later, once.
  `unsupported`: at home, `mulebox setup <node>`, once. `check_failed`: do not try again.
- **Who**: you for `no_answer`, `not_signed` and `fetch_failed`; the user for the others.

### `mulebox check` from away ends with `[remote.code_needed]` or `[remote.project_not_allowed]`
- **What you see**: `"example-app" is not on the projects alice-laptop may use from away`; nothing was uploaded.
- **Why**: the owner picks which projects each device may use from away (`mulebox remote
  projects`); this one is not on the list.
- **Confirm**: `mulebox remote status`, also from away, lists the device's projects; `mulebox doctor` in the project warns.
- **Fix**: the refusal has a question and `mulebox dashboard open --ask <id>`: the user opens it, on this dev machine or
  at home, and answers with one code. A command that waits then starts the job by itself. With an older node there is no
  question: the same command with `--code <code>`. Once on the list it never asks again. At home, `mulebox remote
  projects --add <project>` does the same.
- **Who**: the user; an agent gives them the question and the command, and never asks for the code.

### A job command from away stands still after `your user must allow this first`
- **What you see**: a question, `mulebox dashboard open --ask <id>`, and `waiting for the answer, 10 minutes at most`.
- **Why**: the owner has yet to allow this from away. Nothing was uploaded, and the job starts by itself once they do.
- **Confirm**: the question stands under To answer in the dashboard's notices, at home and on the page of
  `mulebox dashboard open` away from home.
- **Fix**: answer it, with a code from the authenticator app. After 10 minutes the command ends with the refusal and the
  question stays for 7 days: allow it, then send the job again.
- **Who**: the user.

### `[remote.ask_declined]`
- **What you see**: `your user said not now to: Let alice-laptop run compose jobs of example-app from away?`
- **Why**: the owner pressed Not now, and the same is refused for 7 days without asking them again.
- **Confirm**: `mulebox remote ask` in the project says the same.
- **Fix**: none for an agent: go on without that job, or run it at home. The owner allows it sooner on the page Remote access.
- **Who**: the user.

### `mulebox remote ask` says `the node keeps no more questions of this dev machine`
- **What you see**: the refusal of a job from away has its old fix and no question.
- **Why**: a dev machine has 5 questions at most, those declined in the last 7 days counted, so a stolen one cannot flood
  the owner.
- **Confirm**: the notices of `mulebox dashboard open`, under To answer.
- **Fix**: answer those that wait, or allow what is needed on the page Remote access.
- **Who**: the user.

### After a drop from away, the upload starts again with `sending the whole snapshot: "through the relay: another stream is sending this job's upload now"`
- **Why**: before 1.153.1, when the link dropped mid-upload, the node could still be reading the
  stream that dropped (through the relay it ends only when the gateway notices, which can take
  longer than the 15 s the node waits), so it refused the resume, and the client sent the whole
  snapshot again: many minutes on a slow line.
- **Confirm**: the line above in the command's output after "the upload's connection dropped".
- **Fix**: upgrade the dev machine to 1.153.1 or later: the client counts that refusal as a
  drop, says "the node still reads the stream that dropped; asking again in N s", and goes on
  where the node stands.
- **Who**: the person who installs mulebox on the dev machine.

### A job's card or `mulebox usage` shows far fewer cores or less memory than the node is using

Why: before 1.162.8 mulebox counted only the containers it made for a job, not those the job's own
command started (`docker compose up` or `docker run` in a script). Since then those started from
the project's folder, or that mount something of it, count too. Still not counted: a `docker
build`, which runs in Docker's own service, and a `docker run` that mounts nothing of the folder.
Runs from before the upgrade keep the low figures they were recorded with.

Confirm: `docker stats --no-stream` on the node while the job runs, against the job's CPU in
`mulebox status <job-id>`; `mulebox machine list` says each node's version.

Fix (the owner): upgrade the node (`mulebox setup <host>`). For a job still short of its real use,
run its containers from the project's folder, or as `compose:` services in `.mulebox.yml`.

### `mulebox worker serve` keeps most of a core busy, and commands are slow to answer

Why: from 1.137.0 to 1.162.9 each claim, twice a second, read the whole job history once for every
project ever retired. With thousands of jobs and many retired projects a claim took seconds, and
other requests waited for the store meanwhile.

Confirm, on the node: `systemctl --user status mulebox-worker` shows CPU time near the time it has
run; `mulebox machine list` says the node's version.

Fix (the owner): upgrade the node (`mulebox setup <host>`).

### A running card's Output line stands still, or shows codes such as `[33m[2m`
- **Why**: before 1.162.4 the dashboard redrew a card only when its stage, CPU, download or
  progress moved, so a job using little CPU kept an old line ("29s ago") while it went on
  printing; and the worker kept the colour codes in the line.
- **Confirm**: `mulebox status <job>` gives a newer last line than the card, and `mulebox machine
  list` shows a node older than 1.162.4.
- **Fix**: upgrade the node to 1.162.4 or later.
- **Who**: the owner (`mulebox setup <node>`).

### The dashboard shows an upload from away stuck at one figure while `mulebox status` moves
- **Why**: before 1.153.1 the dashboard redrew its queue only when a job changed, and a
  transfer's bytes were not counted as a change, so the sending line kept its first figure.
- **Confirm**: `mulebox status <job>` gives a `transfer:` line with more bytes than the page.
- **Fix**: upgrade the node to 1.153.1 or later; the page then redraws every 2% of the whole and
  counts a quiet transfer's time on.
- **Who**: the owner (`mulebox setup <node>`).

### A fetch from away shows no progress on the dashboard, or says it ended while `mulebox fetch` still runs
- **Why**: before 1.153.2 the node counted a fetch by what it wrote, which the gateway and the
  relay take into their buffers at once, so it said done in seconds while the dev machine had a
  few percent, and the job's page showed nothing.
- **Confirm**: `mulebox fetch` still counts while `mulebox status <job>` has no `transfer:` line.
- **Fix**: upgrade both the dev machine and the node to 1.153.2 or later: the client tells the
  node what has arrived, and the page follows that.
- **Who**: the owner (`mulebox setup <node>`) and whoever installs mulebox on the dev machine.

### A job sent from away fails to download or clone, and its log ends with `the proxy refused:`
- **Why**: a job from away reaches public addresses only, through mulebox's proxy. A mirror or
  registry on the LAN, git over ssh, or a tool that ignores `HTTPS_PROXY` cannot work there.
- **Fix**: use a public source, or run it at home.
- **Who**: you.

### `mulebox away on` fails with `[remote.relay_switch]`, "a password is required"
- **Why**: the relay's VPS has no sudo rule for `mulebox away` (a relay installed before 1.79.0).
- **Fix**: on the VPS, `relay install` again adds it, with the options of the first time
  ([relay.md](relay.md#upgrading-the-relay-the-user)); the gateway's lock was turned off again.
- **Who**: the user.

### `mulebox away off` fails with `[remote.relay_switch]`
- **What you see**: "the node's lock was not shut", and the relays that may still let paired machines in; or "the relay
  is stopped now but may start again when the VPS restarts".
- **Why**: away from home the node's lock is out of reach, so every relay must be stopped, and one was not: its VPS was not
  named on this machine, or did not answer. The second: the VPS's sudo rule is too old to keep the relay from starting with it.
- **Confirm**: `mulebox relay status` on that VPS.
- **Fix**: the command in the error, with the VPS's ssh name, or `sudo mulebox relay off` on that VPS; at home `mulebox away
  off` shuts the node's lock for all relays. For the second, `relay install` again there
  ([relay.md](relay.md#upgrading-the-relay-the-user)).
- **Who**: you, where this machine reaches the VPS; else the user.

### The dashboard's Remote access says "The node cannot write its lock" at a relay
- **Why**: the gateway could not write in that relay's folder, so what was last said of its lock is not in force. It is
  shut until then; the other relays go on.
- **Confirm**: the message names the fault: no space left, or no permission.
- **Fix**: free space on the node's disk, or give the gateway's user its folder back. It is tried again every 5 s. Removing
  the relay and adding it again does not help, as that writes there too.
- **Who**: the user, on the node.

### A start for a time fails: "its end could not be checked", or "did not say how the relay is"
- **Why**: nodes in other places keep a relay on past its time, and the relay, or its VPS, did not say in 8 s whether there are
  any. The relay was put back as it was, or nothing was changed; the message says which. A relay from before 1.218 that was kept on by such nodes
  can only be told so.
- **Confirm**: `mulebox relay status` on the VPS.
- **Fix**: try again, or start it until it is turned off.
- **Who**: the user.

### A start for a time is refused with `[remote.relay_held]`
- **Why**: nodes in other places are let in, and while they are no time stops the relay.
- **Fix**: start it until it is turned off, which that page then offers. For a relay that ends by itself, `mulebox remote nodes off`
  first, at home, which cuts those nodes off.
- **Who**: the user.

### `mulebox remote nodes on` fails with `[remote.relay_switch]`
- **Why**: the relay on the VPS, or its sudo rule, is from before 1.164.0: neither knows nodes in
  other places.
- **Confirm**: on the VPS, `mulebox relay status` names the relay's version.
- **Fix**: on the VPS, upgrade mulebox and install the relay again
  ([relay.md](relay.md#upgrading-the-relay-the-user)). The gateway's switch was turned off again.
- **Who**: the user.

### `mulebox relay plan --docker` or `install --docker` fails with `[relay.docker]`
- **Why**: Docker is not installed on the VPS, is installed but not running, or this mulebox
  version's release names no relay image (a version from a checkout, or one before 1.96.0).
- **Confirm**: on the VPS, `sudo docker version` (both Client and Server answer), and `mulebox
  --version`.
- **Fix**: for the owner: install and start Docker (`sudo systemctl enable --now docker`), or
  install a released mulebox (`uv tool install mulebox`); with an image built on the VPS from
  crates/mulebox-relay/Dockerfile, `--image <name>`; or leave out `--docker` for the relay as a
  program (relay.md, In Docker).
- **Who**: the user.

### The dashboard says "Somebody used the decoy token from ...'s VPS"

**Why.** `relay install` puts a token on the VPS that no machine of yours has, in a file only root reads. Somebody showed it to the relay, so they most likely
were root on that VPS, or hold a copy or backup of its disk; or the relay itself was changed and makes it up. It let nobody in, and mulebox stopped nothing.

**Confirm.** Did you try the token yourself, or restore or scan that VPS's disk? Else take the VPS as broken into. Remote access, Audit log
has a line for it (at most one a minute, fewer when it goes on); `journalctl -u mulebox-gateway` on the node has the same.

**Fix (the owner).** Turn that relay off, set the VPS up anew, then remove the relay and add it with its new line: [relay.md, A
decoy](relay.md#a-decoy). **Seen** puts the notice away until the token is used again; the relay's row keeps the number.

### A relay "is no longer watched for a break-in"

**Why.** It had a decoy, and the node has its hash no more: `relay set` was given a home token without the part after the second `_`, or an older
mulebox, put back for a while, wrote the relay's settings.

**Confirm.** Remote access, Audit log: the relay set again after the hash was taken; or an upgrade of the gateway that was put back.

**Fix (the owner).** Run `relay install` again on the VPS, which names the hash, and give it: the relay's three dots, Watch for a break-in.

### A relay "does not take the alarm for a break-in", or Watch for a break-in says "Set, but not in use"

**Why.** The node is not connected to that relay, or the relay closed the line when it heard the decoy: another home on the same relay gave the same
hash, or the node lists over 256 tokens. The node then goes on without the decoy, so remote access works.

**Confirm.** `journalctl -u mulebox-gateway` on the node says `the relay may not have taken the decoy`.

**Fix (the owner).** Run `relay install` again on the VPS and give this home's own hash (install names each home); another hash is tried at once. The same one is tried again
when the gateway starts: `sudo systemctl restart mulebox-gateway`.

### `[remote.apple_refused]` or `[remote.registry_private]`
- **What you see**: an Apple job from away is refused before any upload; an image's registry only once the job started.
- **Why**: an Apple job and an image from a registry on the LAN cannot be walled off from the home
  network. An Apple job runs on the Mac itself, with the node user's files, keychain and network
  in reach, as there are no macOS containers (install.md, Why Apple jobs are refused from away).
- **Confirm**: `os:` or an Xcode pin in `.mulebox.yml`; `image:` in the compose files. `mulebox doctor`, from away, warns
  of an Apple project and of a registry named by a private address. One named by a LAN host name only the node can look up.
- **Fix**: run it at home; for a compose service, an image from a public registry. No setting turns either on.
- **Who**: you, at home.

### `[compose.refused] sent from away, walled: ...`
- **What you see**: a compose job that passes at home ends with exit 5 from away; the message names the service or network and
  its setting.
- **Why**: a job from away is walled off from the home network. Refused: the host's network, pid or ipc namespace or one of a
  container outside the job, `host-gateway`, an external network, a driver other than bridge, files of the node outside the
  project, and in a `build:` other contexts, secrets, `cache_from`, `extra_hosts`, an inline Dockerfile, its own limits or
  another platform.
- **Confirm**: `mulebox doctor` in the project, away from home, lists what it can read from the files. It does not see what a variable,
  `include` or `extends` brings.
- **Fix**: run it at home, or change that setting in a compose file of its own for mulebox. No setting turns the walls off.
- **Who**: you.

### `[remote.compose_build]`: a compose job from away that builds is refused
- **Why**: the node that claimed it cannot build walled (install.md, Builds from away): on Ubuntu
  23.10 or later the AppArmor rule is missing, or the worker's probe of the builder failed. Seen
  without the rule, in the builder's log: `[rootlesskit:parent] error: failed to start the child:
  fork/exec /proc/self/exe: operation not permitted`.
- **Confirm**: `mulebox doctor` says "cannot build images walled yet" for the node; on the node,
  `journalctl --user -u mulebox-worker | grep "walled builds"` gives the probe's reason, and `cat
  /proc/sys/kernel/apparmor_restrict_unprivileged_userns` says 1 where the rule is needed.
- **Fix**: `mulebox setup <node>` prints the one line that installs the rule; the owner runs it on
  the node, and the worker proves it at its next probe (restart it, `mulebox service restart
  worker`, not to wait 6 hours). Or run the job at home.
- **Who**: the owner, once per node.

### `[remote.compose_refused]`
- **What you see**: `compose jobs of example-app from away are off for this device (alice-laptop); nothing was uploaded`.
- **Why**: the owner allows compose jobs from away per device and project; this one is not.
- **Confirm**: `mulebox remote status`, also from away, names the projects whose compose jobs it may send; `mulebox
  doctor` in the project warns.
- **Fix**: the refusal has a question and `mulebox dashboard open --ask <id>`: the user opens it and answers with one code; a
  command that waits then starts the job by itself. With no question, one of these, each with one code, then send the job again:
  - from away, `mulebox dashboard open`, Remote access, the project's switch under Compose from away (a page without Remote access
    is an older mulebox: upgrade this dev machine);
  - at the node's own screen, `http://127.0.0.1:8090/#/remote` (the error gives the node's own port), Devices, this device, the same switch;
  - at home, that page through `mulebox dashboard open`, or `mulebox remote projects --compose-on <project>`.
- **Who**: the user.

### No node takes a job from away: `... takes a Linux node with Docker on mulebox 1.78.0 or later`
- **What you see**: the job is refused at once, before any upload.
- **Why**: only such a node can wall a job off from the home network.
- **Confirm**: `mulebox machine list` says each node's version and what it offers.
- **Fix**: upgrade a Linux node with Docker (`mulebox setup <node>`, at home), or run the job at home.
- **Who**: the user.

### `[remote.revoked]` or `[remote.trust_expired]`
- **What you see**: every command from away is refused; at home all works.
- **Why**: the owner revoked this device, or its trust ran out (30 days unused, or 90 in all).
- **Confirm**: at home, `mulebox remote list`, or the dashboard's page Remote access, Device history.
- **Fix**: pair again at home: `mulebox remote pair`, at a terminal, with the authenticator app. Nothing from away can.
- **Who**: the user.

## Feedback

Reporting what mulebox could not handle: `mulebox feedback guide` prints the whole procedure, and
[agents.md, section 4](agents.md#4-reporting-what-mulebox-could-not-handle) explains it. A draft
sends nothing; posting needs the user's approval of the final file.

### `client.toml has no feedback_repo` (exit 2; before 1.86, `set feedback_repo = "owner/name" in client.toml first`)
- **Why**: `feedback post` does not know where to open the issue.
- **Confirm**: `grep feedback_repo ~/.config/mulebox/client.toml`
- **Fix**: `feedback_repo = "typerhack/mulebox"` in `client.toml`, above the first `[table]`.
- **Who**: the user (their dev machine's settings).

### `[feedback.failed] the draft holds something private (line N: <kind>); nothing was sent`
- **Why**: the draft still holds what the scrub removes: this project's name, folder or branch,
  the user's names, a name the node knows, a private link or address, or a secret. A draft edited
  by hand often brings one back.
- **Confirm**: the message names each line and the kind of thing on it.
- **Fix**: replace each with a placeholder or a plain description, or make a new draft with
  `mulebox feedback draft`, which scrubs for you; then show the user the final file again.
- **Who**: you.

### `[github.failed] gh could not open the issue: ...`
- **Why**: `gh` is not logged in on this dev machine, or its account cannot open issues there.
- **Confirm**: `gh auth status`
- **Fix**: the user runs `gh auth login`.
- **Who**: the user.

### `the draft must start with a # title line`
- **Why**: the file is not a draft as `feedback draft` writes it.
- **Fix**: keep the `# title` line at the top, or draft again with `--title`.
- **Who**: you.

### `feedback post` was refused in a client's project before 1.74
- **Why**: `feedback_off` in `client.toml` turned feedback off per project. Since then every
  project may post, and the setting is read and ignored; what keeps a client's details out is the
  scrub above.
- **Fix**: upgrade the dev machine (`uv tool upgrade mulebox`).
- **Who**: the user.

## Escape clears the docs search but leaves it open

**Why** Some browsers clear a search field before the dialog handles Escape.
**Confirm** Open docs search with `/`, type a word and press Escape once.
**Fix** Readers can click the close button on older pages. Site maintainers can rebuild
and publish the updated site, which closes the dialog on the first Escape.

## The desktop icon's menu lists its rows in the wrong order on GNOME

**Why** Before 1.194.0 the icon's program kept a row's number when jobs started or ended. GNOME's
AppIndicator extension moves the rows it knows at once and adds new ones a moment later, so they ended
up out of order, such as "Nothing is running" under a finished job.
**Confirm** `~/.mulebox/bin/mulebox-tray --version` says a version before 1.194.0, and the order is right again
after `systemctl --user restart mulebox-tray.service`.
**Fix** Upgrade mulebox on that machine; for a node, `mulebox setup <host> --when-idle` from the dev machine.

## The Mac menu opens under other icons

**What you see** On a Mac with two displays, a click on mulebox's icon sometimes opens the menu hundreds of
points away, under other apps' icons. A second click opens it in the right place.

**Why** macOS keeps the icon on one display and shows a copy on the other, at another place where a notch pushes
icons aside. The first click on the copy moves the icon there, but macOS placed the menu by where the icon was
before: with a 1920 point display beside a built-in one, 260 points off, every time (reproduced 2026-12-26).

**Confirm** `mulebox --version` is below 1.200.2, and it happens on the first click after using the other display.

**Fix** Upgrade mulebox on the Mac. From 1.200.2 the icon places the menu itself, under the icon that was clicked.

## A click in the icon's menu opens nothing, and the menu says "Did not work"

**What you see** At home, a click on a job or on "Open the dashboard" opens no page, and the menu's top line says
`Did not work: <the row>`. With 1.202.0 or 1.203.0 a page opens instead, and says "No answer".

**Why** On a dev machine paired for remote access, the node did not answer within 2 seconds, so the click took this
machine to be away from home. Most requests try home again when the relay refuses; the click did not. Before 1.202.0 it
ended with `remote.not_allowed`; then it opened the page for away from home, which never tries home.

**Confirm** On a Mac `~/Library/Logs/mulebox/tray.log` says `does not answer at home; going through the relay`,
while `mulebox away status` says that away mode is off.

**Fix** Upgrade mulebox on that machine to 1.203.1 or later (`uv tool upgrade mulebox`, then `mulebox tray on`).
Until then click again: it works when the node answers in time. With the fix, "No answer" at home means that the node
did not answer a second try either.
**Who** You.

## The Mac icon runs and is not in the menu bar

- **What you see**: `mulebox tray status` says it is running, `mulebox tray on` changes nothing, and there is no icon.
- **Why**: macOS remembers for a program that its icon is hidden. The icon runs in macOS's own `osascript`, so another
  script that hid an icon of its own there hides this one too. Before 1.208.1 it did not ask to be shown.
- **How to confirm**: `defaults read com.apple.osascript` has a line `"NSStatusItem VisibleCC Item-0" = 0`.
- **The fix**: from 1.208.1, `mulebox tray on`. Before: `mulebox tray off`, then
  `defaults delete com.apple.osascript "NSStatusItem VisibleCC Item-0"`, then `mulebox tray on`.
- **Who does it**: anyone with a terminal on that Mac, an agent too.

## A click on "History" in the Mac menu opens nothing

- **What you see**: History, or the row of waiting jobs, has an arrow, and a click on it does nothing.
- **Why**: before 1.208.0 their lists were submenus of macOS's own, which did not open by a click. Why is not known.
- **How to confirm**: `mulebox version` on that Mac says less than 1.208.0.
- **The fix**: upgrade mulebox there, then `mulebox tray install`. A click then opens the list right under its row.
- **Who does it**: anyone with a terminal on that Mac, an agent too.

## The Mac menu shows an empty strip where its three buttons were

**Why** From 1.196.0 to 1.197.0, when the rows above the buttons became fewer while the menu was closed (a failure
you had seen left it), two items of the menu held the buttons for a moment, and macOS kept them out of both.
**Confirm** `mulebox --version` says one of these versions, and the buttons are back after `mulebox tray off` and
`mulebox tray on`.
**Fix** Upgrade mulebox on that Mac (`uv tool upgrade mulebox`, then `mulebox tray on`). Until then, a menu opened
from the keyboard has them as plain rows.
**Who** You.
