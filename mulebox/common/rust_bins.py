"""Where mulebox's Rust binaries are (docs/phases.md, M28): `mulebox-link` on the dev machine,
`mulebox-gateway` on the coordinator's node.

Looked for in this order: `MULEBOX_LINK_BIN` or `MULEBOX_GATEWAY_BIN` (the name's word after
`mulebox-`), then `~/.mulebox/bin/<name>`, then the PATH. Nothing installs them yet (M28.2): until
then they come from a release's binaries or `cargo build --release` (docs/install.md, Pairing).
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

from mulebox.common.errors import MuleboxError


class MissingBinary(MuleboxError):
    error_code = "remote.not_installed"


def env_name(name: str) -> str:
    """`mulebox-link` -> `MULEBOX_LINK_BIN`."""
    return f"MULEBOX_{name.removeprefix('mulebox-').upper().replace('-', '_')}_BIN"


def find(name: str, env: Mapping[str, str] | None = None, home: Path | None = None) -> str:
    """The path of the binary `name`, or MissingBinary naming where it was looked for."""
    env = os.environ if env is None else env
    given = env.get(env_name(name))
    if given:
        if os.access(given, os.X_OK):
            return given
        raise MissingBinary(f"{env_name(name)} names {given}, which is not a program")
    own = (home or Path.home()) / ".mulebox" / "bin" / name
    if os.access(own, os.X_OK):
        return str(own)
    found = shutil.which(name)
    if found:
        return found
    raise MissingBinary(f"{name} is not installed here (looked in {own} and the PATH)")
