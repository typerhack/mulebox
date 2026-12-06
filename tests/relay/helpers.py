"""Shared steps of the relay's install tests."""

from __future__ import annotations

from pathlib import Path

from mulebox.relay import install
from mulebox.relay.install import Options

from .conftest import CDN_RANGES


def program(vps) -> str:
    return str(vps.layout.root / "built-relay")


def options(vps, **given) -> Options:
    given.setdefault("binary", program(vps))
    return Options(**given)


def plan(vps, **given):
    return install.make_plan(options(vps, **given), vps, vps.version,
                             fetch_ips=lambda url: CDN_RANGES)[0]


def run(vps, expect=None, **given):
    return install.install(options(vps, **given), vps, vps.version, lambda line: None,
                           expect=expect, fetch_ips=lambda url: CDN_RANGES)


def tree(vps) -> dict[str, str]:
    """Every file and link under the VPS's root, with its text or target."""
    found = {}
    for path in sorted(Path(vps.layout.root).rglob("*")):
        rel = "/" + str(path.relative_to(vps.layout.root))
        if path.is_symlink():
            found[rel] = "-> " + str(path.readlink())
        elif path.is_file():
            found[rel] = path.read_bytes().decode(errors="replace")
        else:
            found[rel] = "<folder>"
    return found
