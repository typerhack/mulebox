# Setting a project up, and changing .mulebox.yml

## A new project, when the user asked

1. `mulebox init` writes a first `.mulebox.yml` from the project's files. Read what it prints, and
   correct that new file.
2. Follow section 2 of mulebox's docs/agents.md, which has every field and the rule for the
   project's AGENTS.md: https://github.com/typerhack/mulebox/blob/main/docs/agents.md
3. `mulebox doctor`: uploads nothing, and finds what a job would fail on.
4. `mulebox check`, on a clean main branch.
5. On the user's dev machine, offer the icon in the bar once, in a sentence (`mulebox guide owner`).

## A file that is there

- Change it only with the user. One exception: `mulebox contract` fails with `[config.invalid]`.
  The message names the key and what is allowed: fix that key alone, run the contract again, and
  tell the user what you changed.

## Jobs

- A job can be a mapping: `run`, its own `setup` (or `setup: false`), `compose: false` for a quick
  job that needs no containers, `keep:`, `size:`, `shards:`.
- `ports: [vite]` gives it a free port in `MULEBOX_PORT_VITE` for a process of its own, such as a
  dev server. Never a fixed number.
- `narrows: check` with `{files}` in its command makes a related job; `base: <branch>` when pull
  requests target another branch than the default.
- Checks that read git history (commitlint, a diff against main) stay local: a job has none.
- A database shared with anything else has `${MULEBOX_JOB_SLUG}` in its name. Never use an existing
  one. A database in the job's own compose service is that job's alone.

## Install and toolchain

- `install:` holds the dependency install. It is skipped until a lockfile, the compose files or the
  toolchain change. If it fails, the job counts as never started, as no code ran.
- `toolchain:` pins node, pnpm, go, uv, python (needs uv pinned too) or bun, and on a Mac xcode and
  simulator. The first six install themselves on first use. php and the rest come from the node or
  a compose service's image.

## Tests

- mulebox reads the summary of pytest, vitest, jest, Pest, PHPUnit, cargo, mocha, Playwright,
  XCTest, Swift Testing and `go test -v`.
- A job that runs no tests (a build, lint) needs nothing.
- `tests: false` on a job that is meant to run none but prints a summary: ask the user first.
- `tests: required` also fails a pass with no summary at all.

## Old generated files

- A branch keeps its folder on the node, with what git ignores. A job that fails on code that no
  longer exists (Next.js's `.next/types` for a removed route) meets an earlier job's files.
- The fix is `fresh:` (`fresh: [.next/types, .next/dev/types]`, paths only, no patterns): every job
  starts without them. Ask the user before you edit the file.
- Until then the branch's folder can be cleared once: `mulebox guide storage`.

## Isolation

- `isolation: container` runs jobs in a confined container: no ssh keys, no node config, a
  read-only root. Change it only with the user.
