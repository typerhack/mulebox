"""The gateway step of an upgrade in line, run by the node's waiter after the trial (M32.6).

The dev machine put the release's gateway, upgrader, manifest and signature in the bundle's
`rust/` folder, each checked against the signed manifest (client/upgrade_rust.py). Here the
gateway goes into `~/.mulebox/bin/` whole (a new file renamed over the old), the rest into
`~/.mulebox/upgrade/` as setup stages them, and the root upgrader runs with `sudo -n`; it checks
every byte against the manifest again before it installs, so nothing here is trusted on its own.

mulebox-slices (M16.14), where it is installed, goes the same way beside the gateway.
None (no step) when the bundle carries neither, or when the upgrader is not installed yet:
then setup, after the row, says the owner's one-time line, as before. Its output goes to the
upgrade's log.
"""

from __future__ import annotations

import os
import tempfile
import subprocess
from pathlib import Path
from typing import BinaryIO

from mulebox.common.gateway_paths import RUN_TIMEOUT_S, STAGING, SYSTEM_UPGRADER, UPGRADER_CONF

FOLDER = "rust"
GATEWAY = "mulebox-gateway"
PROGRAMS = (GATEWAY, "mulebox-slices")  # what the upgrader keeps (M16.14); the bundle has those installed
STAGED = ("manifest.json", "manifest.sig", "mulebox-gateway-upgrade")


def _real_folder(folder: Path, home: Path) -> None:
    """`folder` made under `home`, refused if it or a folder between is a link: a link planted
    there would send these writes elsewhere."""
    here = home
    for part in folder.relative_to(home).parts:
        here = here / part
        if here.is_symlink():
            raise OSError(f"{here} is a link; the gateway is not staged through it")
        here.mkdir(mode=0o700, exist_ok=True)


def _put(source: Path, folder: Path, mode: int, home: Path) -> None:
    """`source` into `folder` under its own name, whole: a reader sees the old file or the new.
    The new file has a name no one could guess beforehand and is made, never opened (mkstemp),
    so no link is followed; the rename replaces a link at the name rather than its target."""
    if source.is_symlink():
        raise OSError(f"{source} is a link")
    _real_folder(folder, home)
    fd, temp = tempfile.mkstemp(dir=folder, prefix=f".{source.name}.")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(source.read_bytes())
            os.fchmod(out.fileno(), mode)
        os.replace(temp, folder / source.name)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _ready() -> bool:
    return os.access(SYSTEM_UPGRADER, os.X_OK) and os.access(UPGRADER_CONF, os.R_OK)


def _programs(rust: Path) -> list[str]:
    return [name for name in PROGRAMS if (rust / name).is_file()]


def wanted(bundle: Path) -> bool:
    """Whether this upgrade has a gateway step (the gateway, mulebox-slices or both)."""
    return bool(_programs(bundle / FOLDER)) and _ready()


def run(bundle: Path, out: BinaryIO, home: Path | None = None) -> bool:
    """The gateway upgraded from the bundle; whether the upgrader said it is done."""
    home = home or Path.home()
    rust = bundle / FOLDER
    try:
        programs = _programs(rust)
        for name in programs:
            _put(rust / name, home / ".mulebox" / "bin", 0o755, home)
        for name in (*STAGED, *programs):
            _put(rust / name, home / STAGING, 0o600, home)
        done = subprocess.run(["sudo", "-n", SYSTEM_UPGRADER], stdout=out,
                              stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                              timeout=RUN_TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        out.write(f"mulebox: the gateway's upgrade stopped: {exc}\n".encode())
        return False
    return done.returncode == 0
