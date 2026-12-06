"""The node's ~/.ssh/authorized_keys, as mulebox writes it: one line per key of its own.

Worker keys (worker_keys.py) and device keys (device_keys.py) each get one line ending in a
marker, `mulebox-worker:<name>` or `mulebox-device:<name>`. mulebox only ever replaces or removes
a line that carries its own marker; every other line is kept as it is, in its place. The file is
written whole to a temporary file beside it and renamed over it, 0600, so a crash never leaves
half a file.

This is setup, not a job: it is the one file mulebox writes outside its roots.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import tempfile
from pathlib import Path

from mulebox.common.device_config import NAME  # noqa: F401 - the names on its lines

KEY_TYPES = ("ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
             "ecdsa-sha2-nistp521", "ssh-rsa")
_BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")


def public_key(text: str) -> tuple[str, str] | None:
    """(type, base64) of one ssh public key line, None if it is not one."""
    text = text.strip()
    parts = text.split()
    if len(parts) < 2 or parts[0] not in KEY_TYPES or not _BASE64.fullmatch(parts[1]) \
            or "\n" in text:
        return None
    return parts[0], parts[1]


def fingerprint(key_base64: str) -> str:
    """`SHA256:...` as `ssh-keygen -l` prints it."""
    digest = hashlib.sha256(base64.b64decode(key_base64)).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


def path_in(home: Path) -> Path:
    return home / ".ssh" / "authorized_keys"


def lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def write(path: Path, new_lines: list[str]) -> None:
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".authorized_keys.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write("".join(f"{line}\n" for line in new_lines))
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def put(home: Path, ending: str, line: str) -> Path:
    """Add `line`, replacing the line that ends in ` <ending>` (its marker) if there is one."""
    folder = home / ".ssh"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = path_in(home)
    kept = [old for old in lines(path) if not old.endswith(f" {ending}")]
    write(path, [*kept, line])
    return path


def take_off(home: Path, ending: str) -> bool:
    """Remove the line that ends in ` <ending>`; False if there was none."""
    path = path_in(home)
    old = lines(path)
    kept = [line for line in old if not line.endswith(f" {ending}")]
    if len(kept) == len(old):
        return False
    write(path, kept)
    return True
