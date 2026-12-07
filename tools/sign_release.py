"""Signs a release's manifest on the maintainer's machine (docs/releasing.md, Signed manifests;
docs/design.md, Upgrading the gateway with no password). Never in CI: the key never enters GitHub.

    python3 tools/sign_release.py v1.76.0 [--key ~/.config/mulebox-release/main.key]

1. The tag's signature is checked (`git tag -v`), and its commit taken.
2. The release's binaries (`<program>-<version>-<target>.tar.gz`) are downloaded, each checked
   with `gh attestation verify` pinned to this repository, binaries.yml, the tag and its commit,
   on GitHub's own machines.
3. Each archive's one plain file is taken out and hashed: the manifest names the plain binaries,
   as the node's upgrader never unpacks anything.
4. The manifest is written (`mulebox-<version>-manifest.json`), signed with
   `mulebox-release sign`, checked with `mulebox-release verify` (the keys compiled in), and both
   files are put on the release. A release that has a manifest already is never changed.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = "typerhack/mulebox"
WORKFLOW = f"{REPO}/.github/workflows/binaries.yml"
ROOT = Path(__file__).resolve().parent.parent
KEY = Path.home() / ".config" / "mulebox-release" / "main.key"
_ASSET = re.compile(r"(?P<program>mulebox-[a-z-]+?)-(?P<version>\d+\.\d+\.\d+)-"
                    r"(?P<target>[a-z0-9_]+-[a-z0-9_-]+)\.tar\.gz")
BINARY_MOST = 64 * 1024 * 1024
# What binaries.yml builds: a manifest names all of it or is not signed, as a signed manifest is
# never changed and a missing program or target could never be upgraded through it.
PROGRAMS = ("mulebox-gateway", "mulebox-gateway-upgrade", "mulebox-link", "mulebox-relay")
TARGETS = ("aarch64-apple-darwin", "aarch64-unknown-linux-musl", "x86_64-apple-darwin",
           "x86_64-unknown-linux-musl")


def missing(found: set[tuple[str, str]]) -> list[str]:
    """The (program, target) binaries.yml builds that `found` lacks, as asset-like names."""
    return [f"{p} for {t}" for p in PROGRAMS for t in TARGETS if (p, t) not in found]


def asset(name: str, version: str) -> tuple[str, str] | None:
    """(program, target) of a release asset of `version`, or None for any other file."""
    found = _ASSET.fullmatch(name)
    if found is None or found["version"] != version:
        return None
    return found["program"], found["target"]


def plain_binary(archive: bytes, program: str) -> bytes:
    """The one plain file named `program` in a release archive."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        members = tar.getmembers()
        if len(members) != 1 or members[0].name != program or not members[0].isfile():
            raise ValueError(f"the archive of {program} holds {[m.name for m in members]}")
        if members[0].size > BINARY_MOST:
            raise ValueError(f"{program} is larger than {BINARY_MOST} bytes")
        data = tar.extractfile(members[0])
        assert data is not None
        return data.read()


def manifest(version: str, commit: str, files: list[tuple[str, str, bytes]]) -> bytes:
    """The manifest's exact bytes, for (program, target, plain binary) of each file."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError(f"{commit!r} is not a commit")
    entries = sorted(
        ({"program": p, "target": t, "sha256": hashlib.sha256(b).hexdigest()}
         for p, t, b in files), key=lambda e: (e["program"], e["target"]))
    body = {"format": 1, "version": version, "tag": f"v{version}", "commit": commit,
            "files": entries}
    return (json.dumps(body, indent=1) + "\n").encode()


def _run(*argv: str | Path, cwd: Path | None = None) -> str:
    done = subprocess.run([str(a) for a in argv], capture_output=True, text=True, cwd=cwd)
    if done.returncode != 0:
        raise SystemExit(f"{argv[0]} {argv[1]}: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="sign a release's manifest")
    parser.add_argument("tag")
    parser.add_argument("--key", type=Path, default=KEY)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"v\d+\.\d+\.\d+", args.tag):
        parser.error("the tag is vMAJOR.MINOR.PATCH")
    version = args.tag[1:]
    _run("git", "tag", "-v", args.tag, cwd=ROOT)
    commit = _run("git", "rev-list", "-n", "1", args.tag, cwd=ROOT)
    name = f"mulebox-{version}-manifest.json"
    names = json.loads(_run("gh", "release", "view", args.tag, "--repo", REPO, "--json",
                            "assets"))["assets"]
    if any(a["name"] == name for a in names):
        raise SystemExit(f"{args.tag} has a manifest already; a release is never changed")
    _run("cargo", "build", "-q", "--release", "--locked", "-p", "mulebox-release", "--bin",
         "mulebox-release", cwd=ROOT)
    tool = ROOT / "target" / "release" / "mulebox-release"
    with tempfile.TemporaryDirectory(prefix="mulebox-sign-") as folder:
        work = Path(folder)
        _run("gh", "release", "download", args.tag, "--repo", REPO, "--pattern", "*.tar.gz",
             "--dir", work)
        files = []
        for archive in sorted(work.glob("*.tar.gz")):
            found = asset(archive.name, version)
            if found is None:
                continue
            _run("gh", "attestation", "verify", archive, "--repo", REPO,
                 "--signer-workflow", WORKFLOW, "--source-ref", f"refs/tags/{args.tag}",
                 "--source-digest", commit, "--deny-self-hosted-runners")
            files.append((*found, plain_binary(archive.read_bytes(), found[0])))
            print(f"checked {archive.name}", file=sys.stderr)
        lacking = missing({(p, t) for p, t, _ in files})
        if lacking:
            raise SystemExit(f"{args.tag} lacks {', '.join(lacking)}: wait for binaries.yml")
        out = work / name
        out.write_bytes(manifest(version, commit, files))
        _run(tool, "sign", "--key", args.key, out)
        sig = out.with_name(out.name + ".sig")
        print(_run(tool, "verify", out, sig), file=sys.stderr)
        _run("gh", "release", "upload", args.tag, out, sig, "--repo", REPO)
    print(f"{args.tag}: {name} and its signature are on the release ({len(files)} binaries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
