"""The relay's program, `/usr/local/bin/mulebox-relay`, of this mulebox's exact version: from
the GitHub release, checked against its SHA-256 before it is written (common/rust_release.py),
or a file the owner gives (`--binary`, such as one built from a checkout)."""

from __future__ import annotations

import platform
from pathlib import Path

from mulebox.common import rust_release
from mulebox.common.rust_release import Asset, NoRelease, ReleaseError
from mulebox.relay import paths
from mulebox.relay.errors import RelayError
from mulebox.relay.system import System

NAME = "mulebox-relay"


def line(version: str) -> str:
    return f"{NAME} {version}"


def obtain(version: str, given: str | None, get=None) -> bytes:
    if given:
        try:
            return Path(given).read_bytes()
        except OSError as exc:
            raise RelayError(f"{given} could not be read: {exc}") from None
    target = rust_release.target_of(platform.system(), platform.machine())
    if target is None:
        raise RelayError(f"mulebox builds no {NAME} for {platform.system()} on "
                         f"{platform.machine()}", error_code="relay.unsupported")
    try:
        return rust_release.fetch(Asset(NAME, version, target), get or rust_release.download)
    except NoRelease:
        raise RelayError(f"mulebox {version} has no release with {NAME} on GitHub",
                         error_code="relay.failed",
                         fix="install a released mulebox (`uv tool install mulebox`), or "
                         f"build it (`cargo build --release --locked -p {NAME}`) and give it "
                         "with `--binary <file>`") from None
    except ReleaseError as exc:
        raise RelayError(f"{NAME} was not installed: {exc}", error_code="relay.failed",
                         fix="run it again; if it repeats, `mulebox feedback guide`") from None


def found(system: System) -> str | None:
    """What the program at its place says it is: None for none there, "" for something that
    is not the relay's program."""
    if not system.layout.at(paths.BINARY).exists():
        return None
    done = system.run([paths.BINARY, "--version"], changes=False)
    said = done.out.strip()
    return said if done.code == 0 and said.startswith(f"{NAME} ") else ""
