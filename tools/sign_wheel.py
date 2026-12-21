"""The `mulebox` entries of a signed manifest (tools/sign_release.py; design.md, Upgrading the node
from away, M27.20): the wheel, and the hash-locked list of its dependencies a node installs from.

    {"program": "mulebox", "target": "py3-none-any", "sha256": <the wheel's>}
    {"program": "mulebox", "target": "requirements", "sha256": <mulebox/machine/requirements.lock's>}

Nothing is downloaded but a few kilobytes:
1. PyPI's JSON gives the wheel's SHA-256; the release on GitHub must hold the same bytes (GitHub's
   own digest of the asset).
2. GitHub's attestation of that digest is checked with sigstore, pinned to this repository,
   release.yml, the tag and its commit; its statement must name the wheel by its file name, built
   on GitHub's own machines from that commit.
3. The lock is read from the signed tag (`git show`), as the wheel was built from it; every hash in
   it must be one PyPI gives for that file's version, and every pin must be in the wheel's lock.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from collections.abc import Callable

WORKFLOW = "release.yml"
LOCK = "mulebox/machine/requirements.lock"
_HEX = re.compile(r"[0-9a-f]{64}")
_PIN = re.compile(r"([A-Za-z0-9_.-]+)==([^\s;\\]+)")


def wheel_name(version: str) -> str:
    return f"mulebox-{version}-py3-none-any.whl"


def pypi_json(path: str) -> dict:
    """PyPI's JSON API (`<name>/<version>`), over https."""
    with urllib.request.urlopen(f"https://pypi.org/pypi/{path}/json", timeout=30) as answer:
        return json.load(answer)


def pypi_wheel_digest(version: str, get: Callable[[str], dict] = pypi_json) -> str:
    """The SHA-256 PyPI gives for this version's wheel; refused unless it has exactly one."""
    name = wheel_name(version)
    found = [u["digests"]["sha256"] for u in get(f"mulebox/{version}")["urls"]
             if u["filename"] == name]
    if len(found) != 1 or not _HEX.fullmatch(found[0]):
        raise ValueError(f"PyPI has {len(found)} files named {name}")
    return found[0]


def asset_digest(assets: list[dict], name: str) -> str:
    """GitHub's SHA-256 of the release's asset `name` (`gh api .../releases/tags/<tag>`)."""
    found = [a.get("digest") or "" for a in assets if a["name"] == name]
    if len(found) != 1:
        raise ValueError(f"the release has {len(found)} files named {name}")
    algorithm, _, digest = found[0].partition(":")
    if algorithm != "sha256" or not _HEX.fullmatch(digest):
        raise ValueError(f"GitHub gives no SHA-256 for {name}")
    return digest


def attested_wheel(signed: dict, name: str, digest: str, commit: str) -> None:
    """Refused unless a checked statement names `name` with `digest`, built on GitHub's own
    machines from `commit`."""
    build = signed["predicate"]["buildDefinition"]
    runner = build["internalParameters"]["github"].get("runner_environment")
    if runner != "github-hosted":
        raise ValueError(f"{name} was built on {runner!r}, not GitHub's own machines")
    if not any(s.get("digest", {}).get("gitCommit") == commit
               for s in build["resolvedDependencies"]):
        raise ValueError(f"the statement of {name} does not name commit {commit}")
    if [s["digest"].get("sha256") for s in signed["subject"] if s["name"] == name] != [digest]:
        raise ValueError(f"the attestation does not name {name} with {digest}")


def lock_pins(text: str) -> dict[tuple[str, str], set[str]]:
    """{(name, version): hashes} of a lock, its continuation lines joined; refused when a pin
    has no hash or a line is not a pin."""
    pins: dict[tuple[str, str], set[str]] = {}
    for line in text.replace("\\\n", " ").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = _PIN.match(line)
        hashes = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
        if not match or not hashes:
            raise ValueError(f"the lock's line {line[:60]!r} is not a pin with hashes")
        pins[(match[1].lower().replace("_", "-"), match[2])] = hashes
    if not pins:
        raise ValueError("the lock pins nothing")
    return pins


def lock_matches_pypi(text: str, get: Callable[[str], dict] = pypi_json) -> int:
    """How many files the lock names, each checked to be one PyPI gives for its pin."""
    count = 0
    for (name, version), hashes in lock_pins(text).items():
        known = {u["digests"]["sha256"] for u in get(f"{name}/{version}")["urls"]}
        if foreign := hashes - known:
            raise ValueError(f"the lock names files of {name} {version} PyPI does not have: "
                             f"{sorted(foreign)[0]}")
        count += len(hashes)
    return count


def entries(tag: str, commit: str, assets: list[dict], lock: bytes,
            check: Callable[[str, str, str], dict],
            get: Callable[[str], dict] = pypi_json) -> list[tuple[str, str, str]]:
    """The manifest's `mulebox` entries, every check above passed. `check(tag, commit, digest)`
    is sign_release's sigstore check, pinned to release.yml; `lock` the tag's lock, as bytes."""
    version = tag[1:]
    name = wheel_name(version)
    digest = pypi_wheel_digest(version, get)
    if asset_digest(assets, name) != digest:
        raise ValueError(f"{name} on GitHub is not the bytes PyPI has")
    attested_wheel(check(tag, commit, digest), name, digest, commit)
    lock_matches_pypi(lock.decode(), get)
    return [("mulebox", "py3-none-any", digest),
            ("mulebox", "requirements", hashlib.sha256(lock).hexdigest())]
