# Options of check and run

## One command

- `mulebox run --in <service> -- <cmd>`: inside a compose service.
- `mulebox run --bare -- <cmd>`: without the project's setup and containers.
- `mulebox run --take <path> -- <cmd>`: copies a file the command changed back here, over the
  local one, once it passed (such as a lockfile). Repeat it for more files.
- To pick tests, prefer the related job to naming files yourself: you may miss one your change
  reaches. Name files only to look closer at a failing one.

## Running only what changed

- The related job picks the tests your changed files reach, or runs the full job when that is
  safer and says why.
- It counts your change from the branch's last full check sent from this machine, passed or
  failed. After a failed one it runs what your fix reaches, not every test that failed.
- If it always runs the full job because pull requests target another branch than the default:
  with the user, set `base: <that branch>` on the related job.

## Running again

- `mulebox check` gives back the result of the last 24 hours for the same files and settings, or
  joins the same job if it is running.
- `mulebox check --again` forces a run: after a change on the node (a setting, a tool installed),
  or to see whether a failure is still there. A result given back says nothing about the node now.
- `mulebox check --from-stage <install|setup|command>`: after a fix to a compose job that failed
  there. Its summary gives the command and how long its containers are kept. It skips images and
  services.
  - A change to the compose files, a Dockerfile, a lockfile, `setup` or `install` runs it from the
    start, and it says so.
  - Code a service copies into its image at build time is the old code in such a rerun.
  - It is a quick check: finish with a plain `mulebox check` before you say a change passes.
- `mulebox check --fewer-tests "<why>"`: only when tests were removed on purpose. The user reads
  the reason.
- `mulebox warm [job]`: runs a job up to its command, ahead of time.

## Files a job makes

- Name them in `keep:` in `.mulebox.yml`, or with `--keep <path>`: a coverage report, Playwright's
  report and screenshots, a build. They are kept on every outcome.
- `mulebox fetch <job-id>` puts them in `.mulebox/files/<job-id>/` (git-ignored) and lists them.
- Read a failed browser test's screenshots there. Do not print files into the log.
- Only files the job wrote or changed are kept. They stay 7 days, up to 200 MB a job; past that
  the smallest go first and the rest are named.

## Shards: a slow suite split

- In `.mulebox.yml`, in place of `run:`; 2 to 16 names of lowercase letters, digits and `-`:

      jobs:
        check:
          shards:
            unit: pytest tests/unit
            integration: pytest tests/integration

- `mulebox check` runs them side by side and gives one result: the first failing shard's exit
  code, a line per shard, each failed shard's summary. Every shard runs to its end.
- It always runs: it is never answered from an earlier result.
- `mulebox check <job> --shard <name>`: one failing shard alone; also takes `--from-stage`.
- A group id (`grp-...`) works like a job id in `wait`, `status`, `logs`, `cancel` and `fetch`.
  `fetch` puts files in `.mulebox/files/<group>/<shard>/`.
- `keep:` applies to every shard; one that makes none of it says so, and that is fine.

## For a program

- `--json` on `check`, `run`, `wait`, `cancel`, `ok`, `fetch`, `hold` and `logs`: their output, the
  log too, goes to stderr, and stdout ends with one JSON object: `exit`, `notices` (`kind`, `text`,
  `data`) and the result (`outcome`, `exit_code`, `tests`, `files`, `summary`).
- A sharded job's object has `exit`, `group`, `outcome`, `tests_ran` and `shards`.
- An error is the error object alone.
- `mulebox queue --json`: every running and waiting job. `mulebox status <job-id> --json`: one job.
- `mulebox history --json`: finished jobs of this project (`--all`, `--result failed`,
  `--job <name>`, `--search <branch>`).

## Only when nothing can wait for the end

- `mulebox check --detach` prints the job id and leaves. Then `mulebox wait <job-id>`, once, gives
  the log and the exit code; your next `mulebox` command in the project tells the result too.
- A detached job, and one from a stage, posts no GitHub status (`github_status: true`): when the
  commit's status matters, run it attached.
- Cancel a detached job you no longer want.
