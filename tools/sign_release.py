"""Signs a release's manifest on the maintainer's machine (docs/releasing.md, Signed manifests;
docs/design.md, Upgrading the gateway with no password). Never in CI: the key never enters GitHub.

    python3 tools/sign_release.py v1.76.0 [--key ~/.config/mulebox-release/main.key]

Only the macOS binaries are downloaded (M27.18; about 8 MB): a few kilobytes of checksums and
attestations are enough for the rest. The Mac ones are cross-built on Linux, so they are run here
first (tools/mac_try.py), and signing needs a Mac with an Apple chip and Rosetta.

1. The tag's signature is checked (`git tag -v`), and its commit taken.
2. For each target, the release's small `.sha256` file of one archive gives a digest, and GitHub's
   attestations of that digest are fetched (`gh api`, about 12 KB each). Each build job of
   binaries.yml signs one statement naming every file it made, plain binaries included.
3. The attestation is checked with sigstore-python (`sigstore verify github`), pinned to this
   repository, binaries.yml, the tag, its commit and a push; the signed statement must say
   GitHub's own machines built it. The plain binaries' SHA-256 are read from that statement: the
   manifest names the plain binaries, as the node's upgrader never unpacks anything.
   Each macOS binary is downloaded, matched against that digest, and run with `--version`.
4. The wheel and the lock of its dependencies get entries of program `mulebox`
   (tools/sign_wheel.py), from PyPI's and GitHub's digests and release.yml's attestation.
5. The manifest is written (`mulebox-<version>-manifest.json`), signed with
   `mulebox-release sign`, checked with `mulebox-release verify` (the keys compiled in), and both
   files are put on the release. A release that has a manifest already is never changed.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import mac_try
import sign_wheel

REPO = "typerhack/mulebox"
WORKFLOW = "binaries.yml"
ROOT = Path(__file__).resolve().parent.parent
KEY = Path.home() / ".config" / "mulebox-release" / "main.key"
_HEX = re.compile(r"[0-9a-f]{64}")
SIGSTORE_KEYS = "https://tuf-repo-cdn.sigstore.dev/timestamp.json"
_DROPPED = re.compile(r"\bEOF\b|timed? ?out|connection (reset|refused)|TLS handshake|"
                      r"broken pipe|HTTP 5\d\d", re.IGNORECASE)
# What binaries.yml builds: a manifest names all of it or is not signed, as a signed manifest is
# never changed and a missing program or target could never be upgraded through it.
PROGRAMS = ("mulebox-gateway", "mulebox-gateway-upgrade", "mulebox-link", "mulebox-relay",
            "mulebox-slices", "mulebox-tray")
# Programs built for Linux targets only: the slices service needs cgroup v2 and systemd (M16.14),
# and macOS has a menu bar in place of a tray (M31.3).
LINUX_ONLY = ("mulebox-slices", "mulebox-tray")
TARGETS = ("aarch64-apple-darwin", "aarch64-unknown-linux-musl", "x86_64-apple-darwin",
           "x86_64-unknown-linux-musl")
# The archive whose `.sha256` file leads to each target's attestation.
LEAD = PROGRAMS[0]


def programs(target: str) -> tuple[str, ...]:
    """What binaries.yml builds for `target`: every program, the Linux-only ones on Linux."""
    linux = "-linux-" in target
    return tuple(p for p in PROGRAMS if linux or p not in LINUX_ONLY)


def plain_name(program: str, version: str, target: str) -> str:
    """The name binaries.yml attests a plain binary under."""
    return f"{program}-{version}-{target}"


def archive_digest(text: str, file: str) -> str:
    """The SHA-256 a `shasum -a 256` line gives for `file`."""
    lines = text.strip().splitlines()
    if len(lines) != 1:
        raise ValueError(f"{file}.sha256 holds {len(lines)} lines, not one")
    digest, _, name = lines[0].partition("  ")
    if name != file or not _HEX.fullmatch(digest):
        raise ValueError(f"{file}.sha256 does not give {file}'s SHA-256")
    return digest


def statement(bundle: dict) -> dict:
    """The in-toto statement a bundle signs. Read only after sigstore has checked the bundle."""
    envelope = bundle["dsseEnvelope"]
    if envelope.get("payloadType") != "application/vnd.in-toto+json":
        raise ValueError(f"the bundle signs {envelope.get('payloadType')!r}, not a statement")
    return json.loads(base64.b64decode(envelope["payload"]))


def plain_digests(signed: dict, version: str, target: str, commit: str) -> dict[str, str]:
    """{program: SHA-256} of `target`'s plain binaries, from a checked statement. Refused unless
    GitHub's own machines built them from `commit`, and each is named exactly once."""
    build = signed["predicate"]["buildDefinition"]
    runner = build["internalParameters"]["github"].get("runner_environment")
    if runner != "github-hosted":
        raise ValueError(f"{target} was built on {runner!r}, not GitHub's own machines")
    if not any(s.get("digest", {}).get("gitCommit") == commit
               for s in build["resolvedDependencies"]):
        raise ValueError(f"{target}'s statement does not name commit {commit}")
    digests = {}
    for program in programs(target):
        name = plain_name(program, version, target)
        found = [s["digest"].get("sha256", "") for s in signed["subject"] if s["name"] == name]
        if len(found) != 1 or not _HEX.fullmatch(found[0]):
            raise ValueError(f"the attestation of {target} names {name} {len(found)} times")
        digests[program] = found[0]
    return digests


def manifest(version: str, commit: str, files: list[tuple[str, str, str]]) -> bytes:
    """The manifest's exact bytes, for (program, target, SHA-256 of the plain binary) of each."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError(f"{commit!r} is not a commit")
    if any(not _HEX.fullmatch(d) for _, _, d in files):
        raise ValueError("a file's SHA-256 is not 64 hex digits")
    entries = sorted(({"program": p, "target": t, "sha256": d} for p, t, d in files),
                     key=lambda e: (e["program"], e["target"]))
    body = {"format": 1, "version": version, "tag": f"v{version}", "commit": commit,
            "files": entries}
    return (json.dumps(body, indent=1) + "\n").encode()


def _run(*argv: str | Path, cwd: Path | None = None) -> str:
    done = subprocess.run([str(a) for a in argv], capture_output=True, text=True, cwd=cwd)
    if done.returncode != 0:
        raise SystemExit(f"{argv[0]} {argv[1]}: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout.strip()


def fetch(*argv: str | Path, tries: int = 4, wait: float = 5.0) -> str:
    """`_run` for a command that only reads: run again when the connection dropped, never when
    GitHub answered no."""
    for left in range(tries - 1, -1, -1):
        try:
            return _run(*argv)
        except SystemExit as error:
            if not left or not _DROPPED.search(str(error)):
                raise
            print(f"{argv[0]}: the connection dropped, trying again", file=sys.stderr)
            time.sleep(wait)
    raise AssertionError("not reached")


def _download(tag: str, file: str, into: Path) -> None:
    fetch("gh", "release", "download", tag, "--repo", REPO, "--pattern", file, "--dir", into,
          "--clobber")


def upload(tag: str, manifest_file: Path, sig: Path, there: set[str], work: Path) -> None:
    """The signature first, so a drop between the two never leaves a manifest without one. One left
    by such a drop (`there`: the release's files) stays if it is this very signature; nothing on a
    release is ever written over."""
    if sig.name in there:
        left = work / "left"
        left.mkdir()
        _download(tag, sig.name, left)
        if (left / sig.name).read_bytes() != sig.read_bytes():
            raise SystemExit(f"{tag} has a {sig.name} that is not this manifest's; a release is "
                             "never changed, so find out who put it there")
    else:
        _run("gh", "release", "upload", tag, sig, "--repo", REPO)
    _run("gh", "release", "upload", tag, manifest_file, "--repo", REPO)


def sigstore_refuses(url: str = SIGSTORE_KEYS) -> str | None:
    """Why no attestation can be checked from here, or None. Without Sigstore's keys every check
    fails, which reads as a release nobody attested."""
    try:
        with urllib.request.urlopen(url, timeout=20):
            return None
    except urllib.error.HTTPError as error:
        why = f"answered HTTP {error.code}"
    except OSError as error:
        why = f"cannot be reached ({error})"
    return (f"{url} {why}, so no attestation can be checked from here; the release is not at fault. "
            "Its host refuses some addresses, such as a VPN's: try another network or VPN server")


def verify_args(bundle: Path, tag: str, commit: str, digest: str,
                workflow: str = WORKFLOW) -> list[str]:
    """`sigstore verify github`, pinned to this repository, `workflow`, the tag and commit."""
    return ["sigstore", "verify", "github", "--bundle", str(bundle), "--repository", REPO,
            "--ref", f"refs/tags/{tag}", "--sha", commit, "--trigger", "push",
            "--cert-identity",
            f"https://github.com/{REPO}/.github/workflows/{workflow}@refs/tags/{tag}",
            f"sha256:{digest}"]


def checked(tag: str, commit: str, digest: str, work: Path,
            workflow: str = WORKFLOW) -> tuple[dict, int]:
    """The statement of an attestation of `digest` by `workflow` that sigstore accepts for this
    tag and commit, and the bytes fetched. A tag pushed again can have several; any other is
    refused."""
    try:
        raw = fetch("gh", "api", f"repos/{REPO}/attestations/sha256:{digest}")
    except SystemExit as error:
        if "(HTTP 404)" not in str(error):
            raise
        raw = '{"attestations": []}'
    refused = []
    for i, entry in enumerate(json.loads(raw)["attestations"]):
        path = work / f"{digest}-{i}.json"
        path.write_text(json.dumps(entry["bundle"]))
        done = subprocess.run(verify_args(path, tag, commit, digest, workflow),
                              capture_output=True, text=True)
        if done.returncode == 0:
            return statement(entry["bundle"]), len(raw)
        refused += done.stderr.strip().splitlines()[-2:]
    raise SystemExit(f"no attestation of {digest} by {workflow} at {tag} ({commit}): "
                     f"{' '.join(refused) or 'none on GitHub'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="sign a release's manifest")
    parser.add_argument("tag")
    parser.add_argument("--key", type=Path, default=KEY)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"v\d+\.\d+\.\d+", args.tag):
        parser.error("the tag is vMAJOR.MINOR.PATCH")
    if shutil.which("sigstore") is None:
        raise SystemExit("sigstore-python is missing: uv tool install sigstore")
    if (why := mac_try.can_run_here()) is not None:
        raise SystemExit(why)
    if (why := sigstore_refuses()) is not None:
        raise SystemExit(why)
    version = args.tag[1:]
    _run("git", "tag", "-v", args.tag, cwd=ROOT)
    commit = _run("git", "rev-list", "-n", "1", args.tag, cwd=ROOT)
    name = f"mulebox-{version}-manifest.json"
    assets = json.loads(fetch("gh", "api", f"repos/{REPO}/releases/tags/{args.tag}"))["assets"]
    if any(a["name"] == name for a in assets):
        raise SystemExit(f"{args.tag} has a manifest already; a release is never changed")
    _run("cargo", "build", "-q", "--release", "--locked", "-p", "mulebox-release", "--bin",
         "mulebox-release", cwd=ROOT)
    tool = ROOT / "target" / "release" / "mulebox-release"
    fetched = 0
    with tempfile.TemporaryDirectory(prefix="mulebox-sign-") as folder:
        work = Path(folder)
        files = []
        for target in TARGETS:
            archive = f"{plain_name(LEAD, version, target)}.tar.gz"
            _download(args.tag, f"{archive}.sha256", work)
            text = (work / f"{archive}.sha256").read_text()
            signed, size = checked(args.tag, commit, archive_digest(text, archive), work)
            fetched += len(text) + size
            try:
                digests = plain_digests(signed, version, target, commit)
            except ValueError as error:
                raise SystemExit(f"{args.tag}: {error}") from None
            files += [(program, target, digest) for program, digest in digests.items()]
            if mac_try.is_mac(target):
                fetched += mac_try.try_binaries(args.tag, target, digests, work,
                                                lambda file, into: _download(args.tag, file, into))
                print(f"checked {target}, and ran each of its binaries here", file=sys.stderr)
            else:
                print(f"checked {target}", file=sys.stderr)
        lock = subprocess.run(["git", "show", f"{args.tag}:{sign_wheel.LOCK}"], cwd=ROOT,
                              capture_output=True, check=True).stdout
        try:
            files += sign_wheel.entries(
                args.tag, commit, assets, lock,
                lambda tag, sha, digest: checked(tag, sha, digest, work, sign_wheel.WORKFLOW)[0])
        except ValueError as error:
            raise SystemExit(f"{args.tag}: {error}") from None
        print("checked the wheel and the lock of its dependencies", file=sys.stderr)
        out = work / name
        out.write_bytes(manifest(version, commit, files))
        _run(tool, "sign", "--key", args.key, out)
        sig = out.with_name(out.name + ".sig")
        print(_run(tool, "verify", out, sig), file=sys.stderr)
        upload(args.tag, out, sig, {a["name"] for a in assets}, work)
    print(f"{args.tag}: {name} and its signature are on the release ({len(files)} files, "
          f"{fetched // 1024} KB fetched: checksums, attestations and the Mac binaries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
