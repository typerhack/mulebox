"""bun, as a job's pinned toolchain (`toolchain: {bun: "1.4.5"}`; toolchains.py installs it).

The official build from bun's GitHub release, `bun-<build>.zip`, checked against the release's
SHASUMS256.txt before it is unpacked (archive.extract_zip). The build is the machine's: on
Linux the musl one where the C library is musl, and on an x64 CPU without AVX2 the `baseline`
one, as bun's own installer picks. `bunx` is a link to `bun`, as that installer makes it.
"""

from __future__ import annotations

import glob
import sys
from collections.abc import Callable
from pathlib import Path

from mulebox.common import download
from mulebox.common.archive import extract_zip
from mulebox.common.safepath import ensure_dir
from mulebox.worker.paths import NodePaths

RELEASES = "https://github.com/oven-sh/bun/releases/download"
_CPU = {"x64": "x64", "arm64": "aarch64"}

Fetch = Callable[[str, Path], None]
Error = Callable[[str], Exception]


def _has_avx2(cpuinfo: Path = Path("/proc/cpuinfo")) -> bool:
    try:
        return " avx2" in cpuinfo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True  # cannot tell: the usual build, as bun's installer does


def _musl() -> bool:
    return bool(glob.glob("/lib/ld-musl-*.so.1"))


def build(machine: str | None = None, system: str | None = None,
          avx2: Callable[[], bool] = _has_avx2, musl: Callable[[], bool] = _musl) -> str:
    """bun's name for this machine's build: `linux-x64`, `linux-x64-musl-baseline`,
    `darwin-aarch64`, ..."""
    name = download.system_name(system or sys.platform)
    cpu = _CPU[download.cpu_arch(machine)]
    out = f"{name}-{cpu}"
    if name == "linux" and musl():
        out += "-musl"
    if name == "linux" and cpu == "x64" and not avx2():
        out += "-baseline"
    return out


def install(paths: NodePaths, version: str, tmp: Path, fetch: Fetch, machine_build: str,
            error: Error) -> Path:
    """Download, check and unpack bun `version` under `tmp`; the tree with `bin/bun`."""
    stem = f"bun-{machine_build}"
    base = f"{RELEASES}/bun-v{version}"
    downloads = ensure_dir(tmp / "download", paths.roots)
    sums, zipped = downloads / "SHASUMS256.txt", downloads / f"{stem}.zip"
    fetch(f"{base}/SHASUMS256.txt", sums)
    expected = download.sha256_listed(sums.read_text(encoding="utf-8", errors="replace"),
                                      zipped.name)
    if expected is None:
        raise error(f"{zipped.name} is not listed in bun {version}'s SHASUMS256.txt")
    fetch(f"{base}/{zipped.name}", zipped)
    actual = download.sha256_file(zipped)
    if actual != expected:
        raise error(f"{zipped.name}: sha256 {actual} does not match SHASUMS256.txt")
    tree = ensure_dir(tmp / "tree", paths.roots)
    extract_zip(zipped, tree / "bin", paths.roots, strip_prefix=stem)
    if not (tree / "bin" / "bun").is_file():
        raise error(f"{zipped.name} holds no bun")
    (tree / "bin" / "bunx").symlink_to("bun")
    return tree
