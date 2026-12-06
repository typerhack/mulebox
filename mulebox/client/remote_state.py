"""This dev machine's pairing for remote access, in `~/.mulebox/remote/` (mode 0700):

- `device.key`: the device's private key, made there by `mulebox-link` and never sent anywhere;
- `device.crt`: its certificate, signed by the node's trust root at pairing;
- `root.crt`: that trust root, the only issuer the dev machine accepts;
- `pairing.json`: the device's name, the node, the fingerprints (the gateway's key is pinned),
  its projects and when its trust ends;
- `relay.json`: the relay's address and this device's relay token (from 1.70.0), given once at
  pairing; the node keeps only its hash. It lets the device through the relay to its home, and
  nothing more: what it may do there the inner TLS and the gateway decide.

Each file is written whole and readable by its owner alone. A new pairing is made beside the
old one (`device.key.new`) and takes its place only once the node signed it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DIR = "~/.mulebox/remote"
KEY, NEW_KEY, CERT, ROOT, PAIRING = ("device.key", "device.key.new", "device.crt", "root.crt",
                                     "pairing.json")
RELAY = "relay.json"


def folder() -> Path:
    path = Path(os.path.expanduser(DIR))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def write(path: Path, text: str) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    temp.unlink(missing_ok=True)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def read() -> dict[str, Any] | None:
    """The pairing this dev machine holds, or None."""
    path = Path(os.path.expanduser(DIR)) / PAIRING
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def keep(done: dict[str, Any], node: str) -> dict[str, Any]:
    """Takes a finished pairing in: the new key in place of the old, its certificate and root,
    and what to remember of it."""
    here = folder()
    write(here / CERT, done["certificate"])
    write(here / ROOT, done["root_certificate"])
    os.replace(here / NEW_KEY, here / KEY)
    kept = {
        "device": done["device"], "node": node, "fingerprint": done["fingerprint"],
        "gateway_pin": done["gateway_pin"], "root": done["root"],
        "projects": done.get("projects", []), "paired_at": done["paired_at"],
        "trust_ends": done["trust_ends"], "unused_days": done.get("unused_days"),
        "total_days": done.get("total_days"), "relay": done.get("relay"),
    }
    if done.get("relay_token"):
        write(here / RELAY, json.dumps({"url": done.get("relay"),
                                        "token": done["relay_token"]}) + "\n")
    else:  # a node before 1.70.0
        (here / RELAY).unlink(missing_ok=True)
    write(here / PAIRING, json.dumps(kept, indent=2) + "\n")
    return kept


def forget() -> bool:
    """Removes this dev machine's pairing (after it was revoked); whether there was one."""
    here = Path(os.path.expanduser(DIR))
    had = (here / PAIRING).exists()
    for name in (PAIRING, RELAY, CERT, ROOT, KEY, NEW_KEY):
        (here / name).unlink(missing_ok=True)
    return had
