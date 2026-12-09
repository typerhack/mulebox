"""Go, as a job's pinned toolchain (`toolchain: {go: "1.22.5"}`; toolchains.py installs it).

The official build for the node's system and CPU, `go<version>.<system>-<cpu>.tar.gz` from
dl.google.com, checked against the SHA-256 published beside it before it is unpacked, as node's
is against its SHASUMS256.txt. A job pinning Go runs with `GOTOOLCHAIN=local`, so the pinned Go
is the one that runs, never one it downloads for a newer `go` line in go.mod: that fails with
Go's own message, naming both versions.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path

from mulebox.common import download
from mulebox.common.archive import extract_tar
from mulebox.common.safepath import ensure_dir
from mulebox.worker.paths import NodePaths

DIST = "https://dl.google.com/go"
_CPU = {"x64": "amd64", "arm64": "arm64"}  # download.cpu_arch's names, as Go names them
ENV = {"GOTOOLCHAIN": "local"}

Fetch = Callable[[str, Path], None]


def build(machine: str | None = None, system: str | None = None) -> str:
    """`linux-amd64`, `darwin-arm64`, ...: Go's name for this machine's build."""
    return f"{download.system_name(system)}-{_CPU[download.cpu_arch(machine)]}"


def env_for(toolchain: Mapping[str, str]) -> dict[str, str]:
    return dict(ENV) if "go" in toolchain else {}


def install(paths: NodePaths, version: str, tmp: Path, fetch: Fetch, machine_build: str,
            error: Callable[[str], Exception]) -> Path:
    """Download, check and unpack Go `version` under `tmp`; the tree with its `bin/`."""
    name = f"go{version}.{machine_build}.tar.gz"
    downloads = ensure_dir(tmp / "download", paths.roots)
    sums, tarball = downloads / f"{name}.sha256", downloads / name
    fetch(f"{DIST}/{name}.sha256", sums)
    expected = sums.read_text(encoding="utf-8", errors="replace").split()
    if not expected or not re.fullmatch(r"[0-9a-f]{64}", expected[0]):
        raise error(f"{name}.sha256 holds no SHA-256")
    fetch(f"{DIST}/{name}", tarball)
    actual = download.sha256_file(tarball)
    if actual != expected[0]:
        raise error(f"{name}: sha256 {actual} does not match its .sha256 file")
    return extract_tar(tarball, tmp / "tree", paths.roots, strip_prefix="go")
