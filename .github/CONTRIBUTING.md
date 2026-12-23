# Contributing to mulebox

Bug reports, ideas, documentation fixes and code are all welcome. You need no node of your own
to work on most of it.

## Report a problem or suggest an idea

[Open an issue](https://github.com/typerhack/mulebox/issues/new/choose). Issues are public: take
out real addresses, host names, user names, tokens and private project names first.
`mulebox feedback draft` writes a report from a job and scrubs it for you; read it before you post.

Found a security problem? Do not open an issue. Follow the [security policy](SECURITY.md).

## Change something

1. For anything larger than a small fix, open an issue first, so we agree on the approach before
   you spend time on it.
2. Fork the repository and make a branch.
3. Set up the project as in [Development](../docs/development.md).
4. Keep the pull request to one change. Add tests for code, and update the docs it affects.
5. Run the checks for what you touched:

   | You changed | Run |
   |---|---|
   | Python | `.venv/bin/python -m pytest -n auto` |
   | The dashboard (`web/`) | `npm run lint`, `npm run typecheck` and `npx vitest run` in `web/` |
   | Rust (`crates/`) | `cargo fmt --all --check`, `cargo clippy --workspace --all-targets --locked -- -D warnings` and `cargo test --workspace --locked` |
   | Docs only | nothing |

6. Open the pull request.

**Leave `VERSION` and `PROJECT_LOG.md` alone.** Every change on `main` gets its own version and
log entry; the maintainer adds both when merging, so pull requests do not conflict over them.

The rules for the code are in [AGENTS.md](../AGENTS.md): small modules, at most about 300 lines a
file, no emojis, no personal data. Changes to a screen follow the
[design system](../docs/design-system.md).

## Using a coding agent

Fine, and mulebox is built that way too. Have it read [AGENTS.md](../AGENTS.md) first. Read
and understand the result before you open the pull request, as you answer for it in review.

## What happens next

A maintainer approves the CI run of an outside contributor, then reviews. Your CI runs on
GitHub's machines, never on a maintainer's node. A merged pull request is squashed into one
commit that keeps you as its author.

Your contribution is under the project's [MIT license](../LICENSE).
