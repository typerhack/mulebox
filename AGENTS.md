# mulebox: rules for agents

mulebox is meant to become open-source software used by other people. Treat every change as
product work, not a personal script.

## Hard rules

1. **No emojis.** Not in code, docs, commits, comments, or chat replies.
2. **Versioning.** The version lives in [VERSION](VERSION) only (other places read it).
   Format `MAJOR.MINOR.PATCH`, starting at 0.1.0:
   - `PATCH` (0.1.0 -> 0.1.1): small fixes, docs, refactors without behaviour change.
   - `MINOR` (0.1.1 -> 0.2.0): new features or significant changes; resets PATCH.
   - `MAJOR` (0.x -> 1.0.0): **only on a release the user declares.** Never bump it on your own.
   Every change bumps the version exactly once, in the same commit. One version for everything:
   the Python package and every Rust binary carry the number in VERSION (lockstep), never one
   of their own. Parts of different versions work together through the versions of what they
   say to each other (Rust, below), not through this number. An outside contributor's pull request
   leaves VERSION and PROJECT_LOG.md alone; whoever merges it adds both
   ([contributing](.github/CONTRIBUTING.md)).
3. **Project log.** Every change gets an entry in [PROJECT_LOG.md](PROJECT_LOG.md) (newest
   first, format at the top of that file) in the same commit as the change and the bump.
   No change without a log entry.
4. **Modular and reusable, strictly.** Small modules with one job each, imported where
   needed. Before writing code, find the existing module that does it and reuse or extend
   it; never duplicate logic. Shared pieces (SSH, config, protocol, logging, path safety,
   redaction) live in one module each under `mulebox/common/`.
5. **File size.** Aim for at most ~300 lines per code file; 500 lines is never accepted.
   Past 300, split by responsibility first. Applies to code and scripts, not docs.
6. **No personal data, ever.** This repo will be public and git history is forever. Never
   commit real IP addresses, hostnames, usernames, home paths, repository names of the
   author's projects, tokens, passwords, or keys. Use examples (`192.168.1.50`, `alice`,
   `build-1`, `/home/alice`, `example-app`). Machine-specific notes belong in the user's
   private ops repo, not here. Two exceptions: mulebox's own address,
   `github.com/typerhack/mulebox`, where docs say how to install it or file an issue (the
   user's decision, 2026-11-11), and its Homebrew tap, `github.com/typerhack/homebrew-tap`
   (`brew install typerhack/tap/mulebox`), where docs say how to install it (2026-12-06).
7. **Safety on nodes.** mulebox only writes and deletes inside its own configured
   roots, through the path-safety module. No disk tools, no system-path changes from jobs.
   Never test a destructive filter against a real machine.
8. **Track work in [docs/phases.md](docs/phases.md).** When asked "what is open?", answer
   from it and continue the next open task. Mark a task done only after its "done when"
   check passed, then move its full text to [docs/phases-done.md](docs/phases-done.md) and
   leave one line in phases.md, which agents load every session and must stay small.
9. **Docs follow code.** A behaviour change updates the relevant doc in the same commit. A bug
   found in real use adds or updates its entry in [docs/troubleshooting.md](docs/troubleshooting.md)
   (what you see, why, how to confirm, the fix, who does it) in the same commit as its fix. A new
   error code regenerates [docs/errors.md](docs/errors.md): `python -m mulebox.common.error_docs
   > docs/errors.md` (a test fails otherwise).
10. **One design system.** Every screen follows [docs/design-system.md](docs/design-system.md):
    colors, type, space, corners and motion come only from its
    [tokens.css](docs/design-system/tokens.css), never typed into a component. A change to the
    system is made there first, with the user's agreement.
11. **Load the frontend-design skill before any UI step.** Whatever model you are, before you
    design, build, fix, port, review or check anything on a screen (the dashboard, a page, a
    mockup, a design option), load Anthropic's frontend-design skill
    (`frontend-design:frontend-design`) first, then follow the design system (rule 10). This holds
    for the lead agent too, also when it only merges or checks UI work in a browser. Every
    subagent prompt that touches UI tells it to load the skill as its first step. No exceptions
    (the user's rule, 2026-11-13).

## Rust

mulebox moves to Rust piece by piece (roadmap M28); the rules above hold there too. The crates
are in `crates/`, one Cargo workspace. `unsafe` is forbidden in every crate, and CI fails on any
`cargo clippy` warning (pedantic included) or unformatted code. The version is read from
VERSION when a crate is built (`mulebox-common`), never written in a Cargo.toml. Before a commit
that changes a crate: `cargo fmt --all`, `cargo clippy --workspace --all-targets --locked --
-D warnings`, `cargo test --workspace --locked`. `mulebox check` runs only the Python suite.

What parts say to each other is versioned on its own, as machines are upgraded at different times
(docs/design.md, Remote access through a relay, Versions): a change an older part cannot read
gets a new protocol version, and both are spoken for a while; a new feature is announced by the
part that has it, never assumed. A new Rust dependency must pass `cargo deny check` (deny.toml):
no known advisory, a license that keeps mulebox MIT, crates.io only.

## Tests

- Only code needs tests. A change to docs alone (README, AGENTS.md, PROJECT_LOG.md, `docs/*.md`,
  mockups, VERSION) runs no tests: CI skips it (`paths-ignore` in
  [ci.yml](.github/workflows/ci.yml)) and `mulebox check` gives back the last passed result
  (`ignore_changes:` in [.mulebox.yml](.mulebox.yml)). Do not run the suite for it.
- While coding, `mulebox check related` runs only the tests a change reaches (tools/related_tests.py
  picks them); the full `mulebox check` stays the gate before a code commit.
- **Always under 5 minutes** (the owner's rule, 2026-12-27): the full `mulebox check` and every CI job do
  their work in under 5 minutes, waiting in line not counted; `ci.yml` holds its long steps to it. Read
  the time of each full run. Over 4 minutes, find the cause before you add more: `pytest -n auto
  --durations=30` on the node names the slowest.
- Keep it so: extend or parametrize the test that is there, never add a near copy; call the function
  rather than start the `mulebox` command; no real waiting; the test of removed code goes with it. Forced
  disk writes are off in the suite and new stores are copied (tests/unsynced.py, tests/ready_store.py).
  That a test has never failed is no reason to remove it: those of deletes, access and secrets must not.
- `docs/design-system/tokens.css` and `mulebox/client/skill/` (SKILL.md and its guide topics) are
  code: the dashboard imports the one, the package ships the other.

## Commits

- One logical change per commit; the subject starts with the new version, e.g.
  `0.1.1: fix queue position after cancel`.
- Never commit `.secret/`, `.env*`, keys, or local config with real hosts.
