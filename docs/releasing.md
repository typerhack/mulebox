# CI and releasing

For people who maintain mulebox. Versions, commits and the project log follow
[AGENTS.md](../AGENTS.md).

## CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs on every push to `main` and every
pull request that changes code: the file-size check and the test suite, on the minimum supported Python and on a
newer one, and a `web` job for the dashboard's front end (`npm ci`, lint with the check for
values typed in beside the design tokens, types, unit tests, build). `tests/test_ci_workflow.py` checks the rules below, and that the first Python in the
workflow is `requires-python` from `pyproject.toml`. Change the two together.

A change to docs alone runs nothing: `paths-ignore` lists the root docs, LICENSE, VERSION and
`docs/**/*.md` and `.html`, the same files `.mulebox.yml` lists in `ignore_changes:`, and the
test keeps the two equal. `docs/design-system/tokens.css` is not in it, as `web/` imports it.

To check the workflow without pushing, lint it and run the same commands:

```sh
uvx --from actionlint-py actionlint .github/workflows/ci.yml
mulebox check
```

`mulebox check` runs the Python suite only. For a change under `web/`, run CI's own steps there
too: `npm run lint` (eslint and the class check; plain `eslint` misses values typed into a class
name), `npm run typecheck` and `npx vitest run`.

The `rust` job checks mulebox's Rust parts (`crates/`, roadmap M28) on GitHub's machines: Linux
on x86 and ARM and one Mac with an Apple chip (`ubuntu-24.04`, `ubuntu-24.04-arm`, `macos-15`):
`cargo fmt --check`, `cargo clippy` with every warning an error, and `cargo test`, all `--locked`.
There is no Intel Mac: the code is the same there. `rust-mac` builds both macOS binaries on Linux
as the release does (below) and reads their headers, so a change that breaks that build shows
before a tag. `rust-toolchain.toml` names the Rust release,
which rustup installs by itself. To run the same before pushing:

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
```

The `rust dependencies` job runs `cargo deny` against `deny.toml`: a dependency with a RustSec
advisory or a yanked version, a license that would not keep mulebox MIT, or a source other than
crates.io fails CI. Locally: `cargo install cargo-deny --locked`, then `cargo deny check`.
Dependabot (`.github/dependabot.yml`) opens a pull request a week for Cargo and for the pinned
Actions, grouped; its runs go to GitHub's machines, and a person merges them.

The `macos` job runs on GitHub's own `macos-15` machines, never on a node: this repository is
public, and a Mac node has no sealed container to keep a stranger's code from the owner's files.
GitHub sometimes gives it, or `rust` on `macos-15`, no machine ("not acquired by Runner of type
hosted"), and the job is cancelled with no step run. That is not a failure of the code, and the
`ci rerun` workflow (`ci-rerun.yml`) reruns the run's failed jobs by itself, at most twice: only
when every job that did not pass was never started, only for this repository's own runs, and
never a run a newer push replaced. Past that, re-run it by hand (`gh run rerun <id> --failed`).

## The dashboard's front end

`web/` builds into `mulebox/dashboard/app/`, which is not in git: every way a package is made
builds it first.

- `mulebox setup` builds it on the dev machine before it makes the wheel it sends, when the build is
  missing or older than a file under `web/` (`mulebox/client/webbuild.py`). Without `npm` it
  stops and names Node.js and npm; a build that is already fresh needs neither.
- The release workflow builds it before the wheel it publishes to PyPI.
- A wheel made by hand needs it built first: `(cd web && npm ci && npm run build)`.

Packages are pinned to exact versions in `web/package.json`, with `package-lock.json`
committed; a test holds that. To update one, change both with `npm install --save-exact`.

## Keeping CI safe in a public repository

- **Only an isolated runner, and only for the owner's runs.** A workflow file alone protects
  nothing: a pull request runs the workflow from its own branch, so a fork can change `runs-on`
  to name a self-hosted runner. So the repository has one runner only, an isolated one
  (`mulebox runner register --isolated --repo typerhack/mulebox --labels mulebox-ci --count 2`): its hook
  refuses a fork's pull request and any run an account other than the owner started, before
  any step, and every job runs in a fresh container with no folder of the node, no Docker
  socket and no privileges (docs/install.md, GitHub runners). `ci.yml` sends only the owner's
  own runs there and the rest to GitHub's machines, so a contributor's CI still runs. The
  release always runs on GitHub's machines. Never register a plain runner here; list them with
  `gh api repos/typerhack/mulebox/actions/runners --jq '.runners[].name'`.
- **What runs.** The node is asked first; on its yes the Python 3.12 suite is skipped. The Mac runs the
  suite on the newest Python. The front end and the Rust run only when a push touches them, compared with
  the last commit that passed. No job works longer than 5 minutes (AGENTS.md, Tests): on the node the
  limit is on its long steps, as GitHub's limit on a job counts the wait for a slot too. Upgrade the node
  after a push's CI has ended, not beside it: the runs wait for the upgrade.
- **Back to GitHub's machines** with no code change: set the repository variable `CI_RUNS_ON` to
  `["ubuntu-24.04"]` (`gh variable set CI_RUNS_ON -R typerhack/mulebox --body '["ubuntu-24.04"]'`),
  and remove the runner with `mulebox runner unregister --repo typerhack/mulebox --name mulebox-ci`.
- **Ask before running a stranger's workflow.** In the repository's settings, under Actions,
  require approval for all external contributors.
- **`pull_request`, never `pull_request_target`.** The first gives a fork's code no secrets and
  a read-only token. The second runs with both.
- **Actions are pinned to a full commit**, with the version in a comment. A tag can move. To
  update one, look up the commit of the new release and change both.

## Versions and tags

`MAJOR.MINOR.PATCH`, in [VERSION](../VERSION) only. Every change bumps it in its own commit, with
an entry in [PROJECT_LOG.md](../PROJECT_LOG.md), so a commit's subject already names its version.

**A release is made when the user says so**, at whatever version `main` is on; no agent or
contributor releases on their own. Only the user declares a MAJOR version. The versions between
releases need no release step: they are on `main`, and a clone installs them.

## Making a release

Only after the user has said to release.

1. Everything for the release is merged, and `main` is green in CI.
2. `VERSION` is the version to release, with its log entry, committed with the subject starting
   with that version. For a new MAJOR, the user has declared it. Let CI pass on that commit.
3. Tag that commit and push the tag:

   ```sh
   TZ=UTC git tag -s v1.1.0 -m "mulebox 1.1.0"
   git tag -v v1.1.0
   git push origin v1.1.0
   ```

   The tag is signed (Signed tags, below); `git tag -v` checks it before it goes out. `TZ=UTC`
   keeps the tagger's time zone out of a public tag: check that its date ends in `+0000`.

4. The tag starts [.github/workflows/release.yml](../.github/workflows/release.yml). It checks
   that the tag is `VERSION`, builds the dashboard's front end and the wheel, with the README's
   links pointed at the tag on GitHub (`tools/pypi_readme.py`, as PyPI has none of the files),
   installs the wheel and runs it, then publishes it to
   [PyPI](https://pypi.org/project/mulebox/). There is no token: PyPI trusts the workflow
   through trusted publishing, set on PyPI for `typerhack/mulebox`, `release.yml` and the
   repository environment `pypi`, and only the publish job may ask for that identity.
   Its attest job has GitHub sign a record of how the wheel was built, and its github job puts
   the same wheel on the GitHub release of the tag (making the release if binaries.yml has not
   yet): a node upgraded from away fetches it only from there (design.md, Upgrading the node
   from away). Neither checks out or runs anything of the repository.
   The same tag starts [.github/workflows/binaries.yml](../.github/workflows/binaries.yml),
   which builds the Rust binaries for Linux (static, musl) and macOS on x86 and ARM, all on Linux
   machines, so a release never waits for GitHub's Macs (the owner's decision, 2026-12-19): the
   macOS ones cross-built with cargo-zigbuild and zig, both installed from PyPI by the hashes in
   `.github/mac-cross-requirements.txt`, for macOS 11 (Apple chip) and 10.12 (Intel), Rust's own
   minimums. It checks that each Linux binary prints the tag's version and is static; a macOS
   binary cannot run there, so `tools/macho_check.py` reads its headers instead (the chip, a code
   signature an Apple-chip binary needs to start (Intel ones have none, as from Apple's own linker), the macOS version, only system
   libraries) and the version is found in it; it is run before the release is signed (Signed
   manifests). It packs each with its SHA-256, and has GitHub sign a record of
   how each was built (build provenance). Its publish job, which checks out nothing and has the
   right to write the release alone, checks every file against its SHA-256 and puts all twenty
   (`<binary>-<version>-<target>.tar.gz`) with their `.sha256` files on the GitHub release of the
   tag, making the release if there is none; a file already there is never replaced. `mulebox
   setup` downloads its own version's from there (install.md, Pairing a dev machine), so a
   version that is to have remote access is released before it is set up. Check one with `gh
   attestation verify <file> --repo typerhack/mulebox`. Its image job makes the relay's image
   (crates/mulebox-relay/Dockerfile: no base image, the binary and an empty folder, nothing
   compiled or run) from the two Linux archives the build jobs attested, checked against their
   SHA-256, one image per chip and their index, pushed to `ghcr.io/typerhack/mulebox-relay:<version>`
   with an attestation of the index's digest stored beside it in the registry, and writes
   `mulebox-relay-<version>-image.txt` (`ghcr.io/typerhack/mulebox-relay@sha256:<digest>`) with
   its `.sha256`, which the publish job puts on the release; `mulebox relay install --docker`
   pulls exactly that digest (relay.md, In Docker). A tag pushed again keeps the image already
   there. Check it with `gh attestation verify
   oci://ghcr.io/typerhack/mulebox-relay@sha256:<digest> --repo typerhack/mulebox`. The package
   is public as the repository is: a VPS pulls it with no login (seen 2026-12-10 for 1.96.2).
   Its notes job writes the release's text
   (tools/release_notes.py: which file is for which machine, how to check one, and every
   PROJECT_LOG.md entry since the release before), which the publish job puts on the release;
   building every program from source is [building.md](building.md). The workflow can also be
   run by hand (`gh workflow run binaries.yml`) to try a build with no tag: then nothing is
   published.
5. Sign its manifest, once binaries.yml has put the binaries on the release (Signed manifests,
   below): `python3 tools/sign_release.py v1.1.0`. Nodes upgrade the gateway's service only
   from a signed release.
6. Install it from PyPI on a dev machine, `uv tool install mulebox` or `uv tool upgrade mulebox`,
   run `mulebox setup` from it and a real project through it: [install.md,
   Upgrade](install.md#upgrade).

A version on PyPI cannot be uploaded twice, and a tag is never moved or deleted once pushed. If
a release is wrong, fix it in a new version. 1.0.0 was tagged before mulebox was on PyPI; 1.1.1
(2026-11-11) is the first release there.

One exception, the owner's decision on 2026-12-23: a node's real name in two docs was taken out of the
history, so `main` from 1.85.1 on has new commits and the tags v1.85.1 to v1.162.7 were moved to them
and signed again, with their dates. The files differ in that name alone. GitHub's build records
(attestations) of those releases name the commits from before. A clone from before that day is made
again, or moved with `git fetch --tags --force` and `git reset --keep origin/main`.

A second time, the owner's decision on 2026-12-24: names of private projects were taken out of tests,
stand-in data and the roadmap, so `main` from 1.24.0 on has new commits and the 104 tags on them were
moved and signed again, with their dates. The same holds for a clone from before that day.

### Rewriting history again

Build it in a bare clone (`git filter-repo --replace-text`), compare its tip with `main`, and pack it
with `git repack -adfb --window=200` before pushing: 0.6 MB went up in place of 33.

A ruleset on GitHub, "main: no force push, no deletion", refuses both on `main` for everyone, the
owner and their agents included (2026-12-23). Tags are not covered. A rewrite is only ever the owner's
decision; for one, pause the ruleset, push, and turn it on again at once:

```sh
id=$(gh api repos/typerhack/mulebox/rulesets --jq '.[] | select(.name | startswith("main:")) | .id')
gh api -X PUT repos/typerhack/mulebox/rulesets/$id -f enforcement=disabled --jq .enforcement
git push --force-with-lease origin main
gh api -X PUT repos/typerhack/mulebox/rulesets/$id -f enforcement=active --jq .enforcement
gh api repos/typerhack/mulebox/rules/branches/main --jq '.[].type'   # deletion, non_fast_forward
```

## Signed tags

Release tags are signed with an SSH key kept only for that (M6.6, from the first release after
1.54), so a tag on GitHub shows "Verified" and anyone can check who made a release. PyPI's attestations prove which
workflow built a package; the signature proves who asked for the release.

Once, on the machine that tags:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/mulebox_signing -C "mulebox release signing"   # with a passphrase
git config gpg.format ssh
git config user.signingkey ~/.ssh/mulebox_signing.pub
git config tag.gpgSign true
git config gpg.ssh.allowedSignersFile .github/allowed_signers
gh auth refresh -h github.com -s admin:ssh_signing_key
gh ssh-key add ~/.ssh/mulebox_signing.pub --type signing --title "mulebox release signing"
```

These settings are this repository's own (no `--global`). `.github/allowed_signers` holds the
public key beside the GitHub noreply address the tags are made with, so `git tag -v v1.53.0`
checks a tag with no access to GitHub. A new or revoked key changes that file in a commit.

## Signed manifests

The gateway's upgrader (install.md, The gateway upgrades itself) installs only a release whose
manifest the maintainer signed. The key is kept on the maintainer's machine and never enters
GitHub, so a workflow, a token or an Action taken over cannot make a release that nodes install
(design.md, Upgrading the gateway with no password).

`tools/sign_release.py <tag>` checks the tag's signature (`git tag -v`) and downloads, besides
the macOS binaries, only a few kilobytes: for each target, one archive's `.sha256` file and
GitHub's attestation of that digest. A dropped connection is tried again; when Sigstore's keys cannot be
fetched it says so and stops, as its host refuses some addresses (seen 2026-12-25 with one VPN server). The macOS binaries (about 8 MB) are cross-built on Linux,
where they cannot run, so each is downloaded, matched against the digest the signed statement
gives, and run with `--version` (`tools/mac_try.py`): natively, and through Rosetta for Intel
(`softwareupdate --install-rosetta` once). Signing so needs a Mac with an Apple chip, and a Mac
binary that does not start is never signed, so no node or dev machine installs it. binaries.yml attests every archive and every plain binary of a target in one signed
statement, the plain ones under `<program>-<version>-<target>`. sigstore-python checks it
(`sigstore verify github`, installed once with `uv tool install sigstore`), pinned to this
repository, binaries.yml, the tag, its commit and a push, and the statement must say GitHub's own
machines built it. It writes `mulebox-<version>-manifest.json` with the SHA-256 of each plain
binary, read from that statement, signs it with `mulebox-release sign` (Ed25519), checks the
signature with the keys compiled into the programs, and puts the manifest and its `.sig` on the
release. A release that has a manifest is never changed.

The manifest also names mulebox itself, as program `mulebox` (`tools/sign_wheel.py`): target
`py3-none-any`, the wheel, and target `requirements`, `mulebox/machine/requirements.lock` at the
tag. The wheel's SHA-256 comes from PyPI, must be GitHub's own digest of the wheel on the release,
and must be named in release.yml's attestation, checked by sigstore pinned to this repository,
release.yml, the tag and its commit. Every file the lock names must be one PyPI gives for that
pin. Nothing is downloaded for it but PyPI's JSON. So the release must have the wheel on it before
it is signed: release.yml's github job puts it there.

The lock pins every Python dependency of mulebox with the SHA-256 of each of its files, for every
system a node may have; a node's installer takes no other file (`pip --require-hashes`, venv.sh).
After any change to pyproject.toml's dependencies, run `tools/lock_deps.sh` (it needs `uv`);
tests/install/test_requirements_lock.py fails until the lock pins what pyproject.toml does.

Two keys are compiled in (`crates/mulebox-release/src/keys.rs`), made with `mulebox-release
keygen --out <file>`: `main`, in `~/.config/mulebox-release/main.key` on the signing machine,
and `spare`, kept offline by the owner (on paper or a USB stick, not on a machine that is online).
If the main key is lost or taken, sign the next release with the spare and, in that release,
replace the lost key in keys.rs with a new spare: nodes trust the new key once they installed it.

