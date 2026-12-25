"""Whether a package manifest changed only in its version (M34.2, design.md, Testing only what
changed). Most releases bump `version` in package.json and its lockfile on every pull request;
that reaches no test, so a related run neither falls back to the full job for it nor hands the
file to the test runner. Anything else changed in the file, or a file that cannot be read as
JSON on either side, counts as a real change.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from mulebox.client import gitinfo

MANIFEST = "package.json"
LOCKS = ("package-lock.json", "npm-shrinkwrap.json")


def _without_version(name: str, data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    out = {key: value for key, value in data.items() if key != "version"}
    if name in LOCKS:  # the project's own entry in a lockfile of version 2 or 3
        packages = out.get("packages")
        if isinstance(packages, dict) and isinstance(packages.get(""), dict):
            own = {key: value for key, value in packages[""].items() if key != "version"}
            out["packages"] = {**packages, "": own}
    return out


def only_version(root: Path, base: str, path: str) -> bool:
    """True when `path` is a package manifest or npm lockfile that differs from `base` in its
    version alone."""
    return may_be(path) and _same_but_version(root, path, gitinfo.file_at(root, base, path))


def only_version_of(root: Path, oid: str, path: str) -> bool:
    """The same against an earlier content of the file, by its git object id."""
    return may_be(path) and _same_but_version(root, path, gitinfo.blob(root, oid))


def may_be(path: str) -> bool:
    name = PurePosixPath(path).name
    return name == MANIFEST or name in LOCKS


def _same_but_version(root: Path, path: str, before: bytes | None) -> bool:
    name = PurePosixPath(path).name
    try:
        now = (root / path).read_bytes()
        old, new = json.loads(before) if before is not None else None, json.loads(now)
    except (OSError, ValueError):
        return False
    if old is None:
        return False
    return old != new and _without_version(name, old) == _without_version(name, new)
