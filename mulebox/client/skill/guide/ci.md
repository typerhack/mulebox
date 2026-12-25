# GitHub runs and CI

## Smart or standard

- `mulebox gate status`: whether the project's CI is smart or standard, and why.
- Smart: CI's first job asks the node whether exactly its files already passed the full job
  (`mulebox passed`), and the jobs equal to that pass are skipped. Only a full check or a train's
  counts, never a related run.
- Standard: every CI job runs.
- `mulebox gate off` (standard: more is checked, never less) you may run yourself; tell the user.
- `mulebox gate on`, or adding the question step to a workflow: only on the user's yes.
- The question job's id is `mulebox-gate`, which starts at once beside full slots. The jobs to
  propose are in mulebox's docs/agents.md, CI asks the node.
- Never edit a workflow unasked.

## A run cancelled for its time limit

- On a mulebox runner, a run waits for its slot after GitHub's clock started: `status` says
  `github: GitHub's time limit counts this wait` (`github_clock` in `--json`, `timeout_min` its
  limit or null).
- When a run was cancelled for its limit, or `doctor` or `init` warns of a job's
  `timeout-minutes`, propose to the user, and change nothing yourself:
  - the runner in `jit` mode (they are the repository's admin) or `once` (they are not), so the run
    waits in GitHub's queue, where the limit does not count: `mulebox runner mode <runner>
    jit|once` on the node. It is the node's setting: never set it yourself.
  - limits on the long steps (a step's `timeout-minutes` starts when it runs), the job's left at
    GitHub's 360 minutes or raised to cover the wait.
- Guide for the user: https://typerhack.github.io/mulebox/github-runners.html

## Runs in GitHub's queue

- `mulebox queue` lists runs of a `jit` or `once` runner under `Waiting in GitHub's queue`
  (`github_waiting` in `--json`). Each also has a row in the line, steered by the user only.
- GitHub cancels a run queued for 24 hours. From 20 hours the row says when: tell the user.

## A check's result on GitHub

- With `github_status: true`, an attached `mulebox check` on a pushed commit posts its result to
  that commit, which others see. A detached one, a rerun from a stage and a related run post none.
- Turn it on or off only with the user.
