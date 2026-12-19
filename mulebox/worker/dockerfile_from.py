"""The images a compose project's builds start from (`FROM`), so they can be pulled down the
job's list of sources before the build (image_pull.py; M16.17).

Read from each service's `build:` in the merged model: its Dockerfile inside the job's checkout
(never a file outside it, and never a remote context), or its `dockerfile_inline`. `ARG`s before
the first `FROM` are filled in from their defaults and the service's `build.args`; a name still
unknown leaves that image out, as does `scratch` and a stage of the same file. With a `target`,
stages after it are not read. What this misses the build pulls itself, as before.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

MAX_BYTES = 256 * 1024
_VAR = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)(?::?-([^}]*))?\}|([A-Za-z_][A-Za-z0-9_]*))")


def _logical(text: str) -> list[str]:
    found, held = [], ""
    for raw in text.splitlines():
        line = raw.strip()
        if not held and (not line or line.startswith("#")):
            continue
        if line.endswith("\\"):
            held += line[:-1] + " "
            continue
        found.append(held + line)
        held = ""
    if held:
        found.append(held)
    return found


def _fill(value: str, known: Mapping[str, str]) -> str | None:
    missing = False

    def one(match: re.Match[str]) -> str:
        nonlocal missing
        name = match.group(1) or match.group(3)
        if name in known:
            return known[name]
        if match.group(2) is not None:
            return match.group(2)
        missing = True
        return ""

    filled = _VAR.sub(one, value)
    return None if missing or not filled else filled


def from_images(text: str, args: Mapping[str, str] | None = None,
                target: str | None = None) -> list[str]:
    """The images a Dockerfile's stages start from, in order, once each."""
    given = dict(args or {})
    known: dict[str, str] = {}
    stages: set[str] = set()
    found: list[str] = []
    seen_from = False
    for line in _logical(text):
        word, _, rest = line.partition(" ")
        word = word.upper()
        if word == "ARG" and not seen_from:
            for item in rest.split():
                name, eq, default = item.partition("=")
                if name in given:
                    known[name] = str(given[name])
                elif eq:
                    known[name] = default.strip("\"'")
        elif word == "FROM":
            seen_from = True
            parts = [p for p in rest.split() if not p.startswith("--")]
            if not parts:
                continue
            image = _fill(parts[0], known)
            alias = parts[2].lower() if len(parts) >= 3 and parts[1].upper() == "AS" else None
            if image and image.lower() != "scratch" and image.lower() not in stages:
                found.append(image)
            if alias:
                stages.add(alias)
                if target and alias == target.lower():
                    break
    return list(dict.fromkeys(found))


def _dockerfile(build: Mapping[str, Any], inside: Path) -> str | None:
    inline = build.get("dockerfile_inline")
    if isinstance(inline, str):
        return inline[:MAX_BYTES]
    context = build.get("context")
    if not isinstance(context, str) or "://" in context or context.startswith("git@"):
        return None
    name = build.get("dockerfile") if isinstance(build.get("dockerfile"), str) else "Dockerfile"
    path = Path(os.path.realpath(Path(context) / name))
    root = Path(os.path.realpath(inside))
    if path != root and root not in path.parents:
        return None
    try:
        with path.open("rb") as fh:
            return fh.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None


def build_images(model: Mapping[str, Any], inside: Path) -> list[str]:
    """The `FROM` images of every service's build in a compose model, read inside `inside`."""
    found: list[str] = []
    for spec in (model.get("services") or {}).values():
        build = spec.get("build") if isinstance(spec, dict) else None
        if not isinstance(build, dict):
            continue
        text = _dockerfile(build, inside)
        if text is None:
            continue
        args = build.get("args") if isinstance(build.get("args"), dict) else {}
        target = build.get("target") if isinstance(build.get("target"), str) else None
        found += from_images(text, {k: str(v) for k, v in args.items() if v is not None},
                             target)
    return list(dict.fromkeys(found))
