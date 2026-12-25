# Moving, pausing and boosting jobs

The queue and the nodes belong to the user. Every steering is kept with who did it.

## Yours

- Your own jobs, sent from this dev machine: `mulebox cancel`, `pause`, `resume`, `down`, `last`,
  and `normal` (ends its boost), each with the job id.
- Another's job, a GitHub run included, is the user's: the node refuses it with `job.not_yours`.
  Tell the user which job and what you would change.

## Ahead of others: ask first

1. Ask the user, naming the job and what it would change: "boost job-12 of example-app: it goes
   first and gets the node to itself; job-9 waits".
2. Run `mulebox boost`, `first` or `up` only when they confirm that question. Silence, a yes to
   something else or your own judgment is no yes.
3. The third in a row of one project is refused with `boost.code_needed`, until a job of the
   project ran to its end with none. Tell the user which job and what it would change, and ask them
   to run `mulebox boost <job>` at their own terminal, which asks their code unshown. Or offer the
   higher project level the fix names, which they set. Never ask for the code in the chat.

## After a boost

- One job is boosted per node, or as many as its owner set. If it took another job's boost, tell
  the user which lost it (the command says so; `boost_taken_from` in `--json`).
- A boosted job that seems slow is read, not boosted again: `mulebox status` says "Boosted, using
  what it asks" when it is not short of CPU.
- `boost_reach` in `--json`: `full`; `partial` (`boost_outside` containers out of its reach);
  `best-effort` (a node without job slices, or a Mac). Pass the last two on when the user asks why
  a boost did little. Turning slices on is theirs (docs/install.md, Job slices).

## The order of the line

- The mode is the user's: `arrival` (first come), `quick` (jobs that always take little go ahead)
  or `custom` (their own rules).
- You may read `mulebox queue rules` and `mulebox project priority`. Propose a change; the user
  makes it on the dashboard or at their terminal, which asks their code (`order.code_needed`).

## Pausing and holding, when the user asks

- `mulebox pause <job-id>`, `mulebox project pause`, `mulebox machine drain`, each with
  `--reason "<what for, how long>"`: required for an agent, and everyone sees it beside your name.
- `mulebox hold <node> --reason "<why>" -- <cmd>`: no job starts on the node until the command
  ends. With no command: until Ctrl-C or `mulebox release <job-id>`, at most `--for` (2 hours).
- `mulebox check` and `mulebox run` need no hold.

## Never through the dashboard

- It is the user's, open or not: never steer jobs or change the order rules through it, by browser
  or by its API.
