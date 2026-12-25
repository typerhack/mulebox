# A job that waits, is quiet or looks stuck

An attached `check` or `wait` prints each of these as it happens, so there is nothing to go and
look for. `mulebox status <job-id>` is one look, for a question that came up.

## No time limit

- A job that works always finishes, whether you are there or not.
- Every `timeout_min` a running job asks if all is well, with its stage, last line and CPU. When
  you see the question, look at the activity, then answer: `mulebox ok <job-id>`, or `mulebox
  cancel <job-id>` for your own job.
- Only a stuck job stops: its question unanswered for one more `timeout_min`, and no activity for
  that long, or 15 minutes if that is shorter. It ends as `stopped: stuck`, which says nothing
  about the code.

## Quiet or stuck

- `quiet_working` and `quiet_usual` ("Quiet, still working", "Quiet, as usual"): it is fine. Never
  cancel a job for its quiet.
- After 2 minutes of nothing (`stuck_after_min`) a job looks stuck, with its evidence:
  - `slow`, `waiting`: they go on by themselves.
  - `asking` (it wants input it will never get), `stuck`: read `mulebox logs <job-id>`, then cancel
    it or keep waiting. Never send the same job again while it runs.
  - `moving`: it works again.
- Image pull progress is summarised, so a quiet log during a pull is normal.

## How far it is

- Give the user the progress text of `mulebox status <job-id>` as it is. Never make a percentage of
  your own.
- In `--json`, `activity.progress` has `source`: `counter` is the test runner's own count; `tests`,
  `stages` and `steps` are estimates; `count` has no percentage, so say the count. `whole` is the
  whole job's share, an estimate.
- No progress means nothing tells. That is no problem.
- `steps` and `usual` are what each stage took and what passed runs usually take: a length from
  the past, never a percentage.

## In line

- Waiting is normal: other projects and CI share the line. Cancel nothing to go faster.
- `estimate:` in `mulebox status <job-id>` says about when it starts and ends. It is no promise.
  "Not known" means a job ahead has no usual length yet.
- The start is 15 minutes or more away, or not known, and nobody told you to wait: tell the user,
  with the `faster:` lines of a fresh `status`, as the line moves. Never pick one yourself:
  - boosted, it would start sooner (`mulebox guide steering`);
  - another node is free now: `--prefer <node> --why "..."`, if they agree;
  - for a GitHub run, GitHub's own runners, by the workflow's `runs-on`.
- `likely_cancelled` on a GitHub run: GitHub's time limit ends before the run would. Say so, and
  propose the fix in `mulebox guide ci`.
- `place:` says why a job stands where it does: pass it on when the user asks.
- A waiting reason that names who paused what, and why: pass it on.
- A node that is resting names its fault and fix: `mulebox guide nodes`.
- The user asks what the node is doing: `mulebox queue`.

## Its events, for a program

- `mulebox events --job <job-id> --json`: one line per state change, no log, ends with the job's
  exit code. Use it in place of `wait`, only when something must react to a stage or a check-in,
  such as with Claude Code's Monitor tool.
- `mulebox contract --json` describes every event and key.

## Later

- Logs expire after 30 days by default; the job and its stages remain (`mulebox status <job-id>`).
