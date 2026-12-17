"""The gateway's files for an upgrade in line (M32.6; design.md, An upgrade you can watch).

Fetched and checked here, before the row exists, so the node's waiter upgrades the gateway as a
step of the row, after the trial, while the row still holds the node: the node fetches nothing
and checks nothing it could be fooled by. Only from a release whose manifest is signed (checked
by this dev machine's `mulebox-link verify-release`, client/gateway_upgrade.py), each program
checked against the manifest's SHA-256. The upgrader on the node checks every byte again.

Each program the node's upgrader keeps goes: the gateway, mulebox-slices (M16.14), or both.
A version with no signed release, a node with neither, or anything that fails here
sends nothing: the row then has no gateway step, and setup upgrades the gateway after the row
has ended, as before.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from typing import Any

from mulebox.client import gateway_upgrade, setup_rust
from mulebox.common import rust_release
from mulebox.common.errors import MuleboxError
from mulebox.common.rust_release import Asset, NoRelease, ReleaseError

FOLDER = "rust"  # in the bundle
GATEWAY = "mulebox-gateway"


def _checked(name: str, built: str, version: str, manifest: dict[str, Any],
             get: rust_release.Download) -> bytes:
    body = rust_release.fetch(Asset(name, version, built), get)
    if hashlib.sha256(body).hexdigest() != gateway_upgrade.sha_of(manifest, name, built):
        raise ReleaseError(f"{name} for {built} is not the one release {version} names")
    return body


def gather(target: str, version: str, say: setup_rust.Say, link: Path,
           get: rust_release.Download | None = None) -> dict[str, bytes]:
    """The files for the bundle's `rust/` folder; empty, said why, when the gateway is left to
    setup after the row."""
    get = get or rust_release.download
    try:
        programs = gateway_upgrade.installed(gateway_upgrade.node_state(target))
        if not programs:
            return {}
        built = setup_rust.node_target(target)
        if built is None:
            return {}
        manifest_bytes = get(gateway_upgrade.manifest_url(version))
        sig = get(gateway_upgrade.manifest_url(version, ".sig"))
        manifest = gateway_upgrade.verified(manifest_bytes, sig, link)
        files = {name: _checked(name, built, version, manifest, get)
                 for name in (*programs, gateway_upgrade.UPGRADER)}
    except NoRelease:
        say(f"the gateway is upgraded after the row: mulebox {version} has no signed release yet")
        return {}
    except (MuleboxError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        say(f"the gateway is upgraded after the row: {exc}")
        return {}
    say(f"the gateway {version} goes with the upgrade, checked against the signed release")
    return {"manifest.json": manifest_bytes, "manifest.sig": sig, **files}
