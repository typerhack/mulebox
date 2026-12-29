# mulebox

Run builds and tests on your own Linux machines and Macs. You and your coding agents
can keep editing locally while mulebox queues the work and returns the output and exit code.

<!-- job-flow -->

## Run your first check

Start with a trusted Linux node that has systemd, Git and Python 3.12 or newer.
Jobs run as the node user, so review the [security model](install.md#security-model) first.
For a Mac, follow [Mac node setup](install.md#a-mac-as-a-node).

### Connect a node

On your dev machine, replace `build-1` with the node's SSH name. Check that SSH works
without a prompt, then install mulebox with [uv](https://docs.astral.sh/uv/) and run setup.

```sh
ssh build-1 true
uv tool install mulebox
mulebox setup build-1
```

Need an SSH key or help installing prerequisites? Follow [Getting started](getting-started.md).

### Check a project

In a Git repository with at least one commit, generate and review the project configuration
before running the checks.

```sh
mulebox init
```

Check the command in `.mulebox.yml`, then verify the setup and run it.

```sh
mulebox doctor
mulebox check
```

If mulebox cannot find your test
command, use `mulebox init --check "your test command"`.

## From an edit to GitHub Actions

With [related tests](features.md#related-tests) configured, run `mulebox check related`
as you edit. Run `mulebox check` for the full gate before you push. Only a full pass can
let GitHub Actions skip the same work. Use `mulebox gate status` to check whether your
workflow calls `mulebox passed` for [smart CI](features.md#smart-ci).

## Follow the queue

Run `mulebox dashboard open` to see which machine picked up your job, read its live log
and check how long other jobs are likely to wait.

[![The dashboard shows machine load above the shared job queue](images/queue-dark.png)](dashboard.md)

## Work with agents

An agent can run `mulebox check --detach`, keep working, then use `mulebox wait <id>`
to collect the result. Two agents checking the same files can share a running job.

- [Set up a coding agent](how-it-works.md#for-coding-agents)
- [Configure jobs in .mulebox.yml](agents.md#2-setting-up-a-project-muleboxyml)
- [Add GitHub Actions runners](install.md#github-runners)
- [Use your nodes away from home](away.md)
