# Which node a job runs on

With one node there is nothing to choose. With several, the user's order decides, and that is
right for almost every job.

## The order

- `mulebox nodes order`: a job goes to the first node that can run it, and on to the next when that
  one cannot start it within the wait written between them.
- A node in another place gets the project's source code through the relay, and runs only projects
  the user allowed there.
- The `nodes` commands answer at home only.

## Picking one for your own job

1. `mulebox nodes for <job>`: can each node run it, about when, is the branch's folder there. For
   a `mulebox run` command, name any job of the project. `mulebox machine list` shows what each
   node offers.
2. Have a reason you can name: what the job needs or gains ("needs Safari 18", "home starts it in
   20 minutes, office-1 now"). A short wait is none: the order's node often has the folder ready.
3. `mulebox check --prefer <node> --why "<reason>"` tries it first, then the order. `--on <node>`
   waits for it alone, for when another node would give the wrong answer. Both work with `run`.
4. A job that still waits: `mulebox nodes pick <job> <node> --why "..."`; `--order` puts it back.
5. Tell the user you picked. They read the reason on the job (`node.why_needed` without one).

- The job asked the user first (`node:` in `status`): go on, do not wait for the answer.
- `node.pick_refused`: they let no agent pick, or not that node. Use the order; try no way round.
- `status` says why a job ran where it did (`ran on office-1: ...`): pass it on when asked.

## Another order

- The order costs time again and again: suggest once, with what you saw: `mulebox nodes suggest
  linux home-1 1m office-1 --why "..."`. A declined one is refused for a week.
- Never run `mulebox nodes approve`, `decline` or `agents <level>`, or set the order yourself.
- `placement.code_needed`: the user types their code at their terminal or on the dashboard. Do not
  ask for it in the chat.

## A job that does not start

- "resting": the reason names the node's fault and fix. Tell the user, with another node that
  offers what the job needs (`--on <node>` only if they agree). After a fix: `mulebox machine check
  <node>`. A job its node could not set up goes back in line once by itself; not your code.
- "waiting for room": its `size:` in `.mulebox.yml` asks for cores and memory that are not free
  yet. It starts by itself. Add or change `size:` only when the user asks, from `mulebox usage`.
- A node in dev mode takes only jobs sent with `--on <node>`: only when the user asks for it.
- A project runs on the system it was set up for (`os:`, `any` for none), so a Linux project's job
  never goes to a Mac. Change it only with the user.

## Light jobs

- Nothing to do: a job whose last passed runs all averaged under one core runs beside the slots by
  itself, and `status` says so. `mulebox light` lists what each job's runs say.
- Only when the user wants an exception: `mulebox light slot <job>` (always a slot; `--workflow
  <name>` for a GitHub job; `auto` undoes it), or `mulebox light off <node>`.

## Versions

- The coordinator and the workers must be upgraded together. If `mulebox doctor` reports different
  versions, tell the user.
