"""Runs a release's macOS binaries on the maintainer's Mac before its manifest is signed
(tools/sign_release.py). They are cross-built on Linux (binaries.yml), where they cannot run, and
nodes and dev machines install only from a signed manifest, so this is where a Mac binary that
does not start is stopped. About 8 MB: the Mac archives only.

Each archive is downloaded from the release, its program taken out, its SHA-256 matched against
the digest the build's signed statement gave, and run with `--version`: natively on an Apple chip,
through Rosetta for Intel.
"""

from __future__ import annotations

import hashlib
import platform
import subprocess
import tarfile
from collections.abc import Callable
from pathlib import Path

ARCH = {"aarch64-apple-darwin": [], "x86_64-apple-darwin": ["arch", "-x86_64"]}
NO_ROSETTA = "Rosetta is needed to run the Intel binaries: softwareupdate --install-rosetta"


def is_mac(target: str) -> bool:
    return target in ARCH


def can_run_here() -> str | None:
    """Why this machine cannot run the Mac binaries, or None when it can."""
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return "the macOS binaries are run before signing, which needs a Mac with an Apple chip"
    done = subprocess.run(["arch", "-x86_64", "/usr/bin/true"], capture_output=True)
    return None if done.returncode == 0 else NO_ROSETTA


def program_bytes(archive: Path, program: str) -> bytes:
    """The one file named `program` in a release archive."""
    with tarfile.open(archive, "r:gz") as tar:
        member = tar.getmember(program)
        if not member.isfile():
            raise SystemExit(f"{archive.name}: {program} is not a plain file")
        handle = tar.extractfile(member)
        assert handle is not None
        return handle.read()


def try_binaries(tag: str, target: str, digests: dict[str, str], work: Path,
                 download: Callable[[str, Path], None]) -> int:
    """Run each of `target`'s programs; the bytes downloaded. `download(name, folder)` fetches one
    file of the release. Exits on a binary that differs from its digest or does not answer."""
    version = tag[1:]
    fetched = 0
    for program, digest in sorted(digests.items()):
        name = f"{program}-{version}-{target}"
        download(f"{name}.tar.gz", work)
        archive = work / f"{name}.tar.gz"
        fetched += archive.stat().st_size
        data = program_bytes(archive, program)
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{name}: not the binary the build's signed statement names")
        binary = work / name
        binary.write_bytes(data)
        binary.chmod(0o755)
        done = subprocess.run([*ARCH[target], str(binary), "--version"], capture_output=True,
                              text=True, timeout=30)
        said = done.stdout.strip()
        if done.returncode != 0 or said != f"{program} {version}":
            why = (done.stderr or said).strip()[-300:] or f"exit {done.returncode}"
            raise SystemExit(f"{name} does not run on this Mac: {why}")
    return fetched
