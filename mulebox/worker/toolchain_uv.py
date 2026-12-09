"""uv and Python, as a job's pinned toolchains (`toolchain: {uv: "0.13.13", python: "3.12.8"}`).

- uv: the official build for the node's system and CPU, `uv-<target>.tar.gz` from uv's GitHub
  release, checked against the `.sha256` published beside it before it is unpacked; on Linux the
  static (musl) build, which runs on every distribution.
- python: installed by the newest uv toolchain on the node, which checks each download against
  the SHA-256 built into it (`uv python install`). A project pinning python pins uv too
  (config.py), so its uv is there first (toolchains.missing). The Python goes to one store,
  `<cache>/toolchains/python/.store`, and never moves, as pip's scripts name their own folder;
  `<cache>/toolchains/python/<version>` is a link to its folder there.

A job pinning python runs with `UV_PYTHON` naming it and `UV_PYTHON_DOWNLOADS=never`, so `uv
run` and `uv sync` use the pinned Python or say why not, never one fetched behind the pin.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

from mulebox.common import download
from mulebox.common.archive import extract_tar
from mulebox.common.network_errors import REGISTRY
from mulebox.common.safepath import ensure_dir
from mulebox.worker.paths import NodePaths

RELEASES = "https://github.com/astral-sh/uv/releases/download"
_TARGET = {("linux", "x64"): "x86_64-unknown-linux-musl",
           ("linux", "arm64"): "aarch64-unknown-linux-musl",
           ("darwin", "x64"): "x86_64-apple-darwin",
           ("darwin", "arm64"): "aarch64-apple-darwin"}
STORE = ".store"  # not a version, so toolchains.installed passes over it
# How uv words a lost network, besides what network_errors.py knows.
_UV_NETWORK = re.compile(r"error sending request|operation timed out|client error \(Connect\)|"
                         r"dns error|connection (reset|refused|closed)", re.IGNORECASE)

Fetch = Callable[[str, Path], None]
Run = Callable[[list[str], Mapping[str, str]], subprocess.CompletedProcess]
Error = Callable[[str], Exception]


def target(machine: str | None = None, system: str | None = None) -> str:
    """uv's name for this machine's build, such as `x86_64-unknown-linux-musl`."""
    return _TARGET[(download.system_name(system), download.cpu_arch(machine))]


def install_uv(paths: NodePaths, version: str, tmp: Path, fetch: Fetch, machine_target: str,
               error: Error) -> Path:
    """Download, check and unpack uv `version` under `tmp`; the tree with `bin/uv`."""
    stem = f"uv-{machine_target}"
    downloads = ensure_dir(tmp / "download", paths.roots)
    sums, tarball = downloads / f"{stem}.tar.gz.sha256", downloads / f"{stem}.tar.gz"
    fetch(f"{RELEASES}/{version}/{sums.name}", sums)
    expected = sums.read_text(encoding="utf-8", errors="replace").split()
    if not expected or not re.fullmatch(r"[0-9a-f]{64}", expected[0]):
        raise error(f"{sums.name} holds no SHA-256")
    fetch(f"{RELEASES}/{version}/{tarball.name}", tarball)
    actual = download.sha256_file(tarball)
    if actual != expected[0]:
        raise error(f"{tarball.name}: sha256 {actual} does not match its .sha256 file")
    tree = ensure_dir(tmp / "tree", paths.roots)
    extract_tar(tarball, tree / "bin", paths.roots, strip_prefix=stem)
    if not (tree / "bin" / "uv").is_file():
        raise error(f"{tarball.name} holds no uv")
    return tree


def install_python(paths: NodePaths, version: str, tmp: Path, run: Run, uv: Path | None,
                   machine_env: Mapping[str, str], error: Error,
                   network: Error) -> Path:
    """Install Python `version` with `uv` into the store; a link to it, to rename into place."""
    if uv is None:
        raise error("python is installed by uv: pin uv in `toolchain:` too, or run "
                    "`mulebox toolchain install uv <version>` first")
    store = ensure_dir(paths.toolchains_dir() / "python" / STORE, paths.roots)
    env = {**os.environ, **machine_env, "UV_PYTHON_INSTALL_DIR": str(store)}
    proc = run([str(uv), "python", "install", version, "--install-dir", str(store), "--no-bin",
                "--no-config"], env)
    if proc.returncode != 0:
        said = (proc.stderr or proc.stdout or "").strip().splitlines()
        reason = "; ".join(line.strip() for line in said[-6:])  # uv ends with the causes
        lost = REGISTRY.search(reason) or _UV_NETWORK.search(reason)
        raise (network if lost else error)(f"uv python install {version} failed: {reason}")
    home = next((d for d in sorted(store.glob(f"cpython-{version}-*"))
                 if not d.is_symlink() and (d / "bin" / "python3").exists()), None)
    if home is None:
        raise error(f"uv python install {version} left no cpython-{version} in {store}")
    # The version's folder is a link to the whole install: a venv finds the standard library
    # beside the `bin` it was made from, so `bin` alone would leave it with none.
    tree = tmp / "tree"
    tree.symlink_to(home, target_is_directory=True)
    return tree


def env_for(paths: NodePaths, toolchain: Mapping[str, str]) -> dict[str, str]:
    """What a job pinning python runs with: that Python for uv, and no download of another."""
    version = toolchain.get("python")
    if not version:
        return {}
    python = paths.toolchains_dir() / "python" / version / "bin" / "python3"
    return {"UV_PYTHON": str(python), "UV_PYTHON_DOWNLOADS": "never"}
