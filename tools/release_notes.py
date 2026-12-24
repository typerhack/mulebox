"""The notes of a GitHub release, for a person (roadmap M6.8; docs/releasing.md).

    python3 tools/release_notes.py 1.86.0 > notes.md

binaries.yml runs it in a job of its own and puts the text on the release of the tag. It says
that most people need none of the files (`uv tool install mulebox`, then `mulebox setup` fetches
the rest), which file is for which machine in plain words, how to check a file, and what changed:
every PROJECT_LOG.md entry since the release before, as some versions are never released.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "typerhack/mulebox"
# The end of each file's name, and the machine it is for. The Linux files are static (musl).
MACHINES = (
    ("aarch64-apple-darwin", "A Mac with Apple silicon (M1 and later)"),
    ("x86_64-apple-darwin", "A Mac with an Intel chip"),
    ("x86_64-unknown-linux-musl", "Linux on Intel or AMD (64-bit), any distribution"),
    ("aarch64-unknown-linux-musl",
     "Linux on 64-bit ARM, any distribution (an ARM server, a Raspberry Pi with a 64-bit system)"),
)
PROGRAMS = (
    ("mulebox-link", "the dev machine", "reaches the node through the relay when you are away"),
    ("mulebox-gateway", "the node", "lets paired dev machines in from away, through the relay"),
    ("mulebox-gateway-upgrade", "the node", "upgrades the gateway to a signed release, with no "
                                            "password"),
    ("mulebox-relay", "your VPS", "the relay between a dev machine away and the node at home"),
    ("mulebox-slices", "a Linux node", "keeps each job in a slice of its own, so a boost reaches "
                                       "all of it (opt-in, Linux only)"),
    ("mulebox-tray", "a Linux dev machine", "shows the queue's state in the desktop's bar (opt-in, "
                                            "`mulebox tray install`)"),
)
_VERSION = re.compile(r"\d+\.\d+\.\d+")


def as_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def previous(version: str, tags: list[str]) -> str | None:
    """The newest released version older than `version`, from tags like `v1.2.3`."""
    older = [t[1:] for t in tags if t.startswith("v") and _VERSION.fullmatch(t[1:])
             and as_tuple(t[1:]) < as_tuple(version)]
    return max(older, key=as_tuple) if older else None


def changes(log: str, version: str, since: str | None) -> str:
    """PROJECT_LOG.md's entries from `version` down to, not including, `since`."""
    out, taking = [], False
    for block in re.split(r"(?m)^(?=## \d+\.\d+\.\d+ )", log):
        found = _VERSION.match(block[3:]) if block.startswith("## ") else None
        if found is None:
            continue
        number = found.group(0)
        if number == version:
            taking = True
        if since is not None and as_tuple(number) <= as_tuple(since):
            break
        if taking:
            out.append("###" + block[2:].rstrip() + "\n")
    if not out:
        raise ValueError(f"PROJECT_LOG.md has no entry for {version}")
    return "\n".join(out)


def render(version: str, log: str, since: str | None) -> str:
    tag = f"v{version}"
    machines = "\n".join(f"| {name} | `-{target}.tar.gz` |" for target, name in MACHINES)
    programs = "\n".join(f"| `{p}` | {where} | {what} |" for p, where, what in PROGRAMS)
    example = f"mulebox-link-{version}-{MACHINES[0][0]}.tar.gz"
    return f"""## Install

Most people need none of the files below. Install mulebox from PyPI and let it fetch the rest:

    uv tool install mulebox=={version}
    mulebox setup <node>

`mulebox setup` puts each program this release has on the machine that needs it, for that
machine's system and chip, and checks it against its SHA-256 first.
[install.md](https://github.com/{REPO}/blob/{tag}/docs/install.md) has the whole path.

## Which file is for your machine

Each file holds one program. Pick the program, then the file whose name ends with your machine:

| Your machine | File name ends with |
| --- | --- |
{machines}

| Program | Runs on | What it does |
| --- | --- | --- |
{programs}

For example, `{example}` is `mulebox-link` for a Mac with Apple
silicon. The Linux files are static, so one runs on every distribution, old ones included. To build any of them from source
instead: [building.md](https://github.com/{REPO}/blob/{tag}/docs/building.md).

## Checking a file

- **Its SHA-256**: each file has a `.sha256` beside it. `shasum -a 256 -c <file>.sha256`
  (Linux: `sha256sum -c`) must say `OK`.
- **Where it was built**: GitHub signed a record of the workflow, commit and machine that built
  it. `gh attestation verify <file> --repo {REPO}` checks it.
- **The maintainer's signature**: `mulebox-{version}-manifest.json` lists the SHA-256 of every
  program, and `.sig` is its signature, added by the maintainer after the build. A node upgrades
  its gateway only from such a release. `mulebox-link verify-release <manifest> <sig>` checks it
  with the keys built into mulebox.

## What changed

{changes(log, version, since)}"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="a release's notes")
    parser.add_argument("version")
    args = parser.parse_args(argv)
    if not _VERSION.fullmatch(args.version):
        parser.error("the version is MAJOR.MINOR.PATCH")
    tags = subprocess.run(["git", "tag", "-l", "v*"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.split()
    log = (ROOT / "PROJECT_LOG.md").read_text(encoding="utf-8")
    sys.stdout.write(render(args.version, log, previous(args.version, tags)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
