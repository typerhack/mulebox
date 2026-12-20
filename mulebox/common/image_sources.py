"""Where Docker images are pulled from, in the owner's order (M16.17; design.md, Docker mirrors).

A list of sources: `docker.io` is Docker Hub itself, anything else a mirror of Docker Hub given
by its address (`mirror.example.com`, `mirror.example.com:5000`, `mirror.example.com/hub`), with
no scheme, as Docker pulls over https. The coordinator keeps one list for every node and,
optionally, one per project (coordinator/image_sources.py); a project's list goes first, then
the node's entries it does not name, so a project that wants Docker Hub before its own mirror
names `docker.io` first.

Mirrors serve Docker Hub's images only (what a mirror of Docker Hub is): an image of another
registry (`ghcr.io/...`), or one pinned by digest, which a mirror's copy could not be named as,
comes from where its name says.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

HUB = "docker.io"
DEFAULT = (HUB,)
MAX_SOURCES = 10
MAX_LENGTH = 200
_HUB_NAMES = frozenset({HUB, "hub", "dockerhub", "docker-hub", "docker hub", "index.docker.io",
                        "registry-1.docker.io", "registry.hub.docker.com"})
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_PATH = re.compile(r"[a-z0-9]+([._-][a-z0-9]+)*(/[a-z0-9]+([._-][a-z0-9]+)*)*")


class SourceError(ValueError):
    """A source that cannot be one, with why."""


def normalize(entry: str) -> str:
    """The source as stored: `docker.io`, or a mirror's `host[:port][/path]`, lower case."""
    text = entry.strip()
    if not text:
        raise SourceError("a source is empty")
    if len(text) > MAX_LENGTH:
        raise SourceError(f"a source is at most {MAX_LENGTH} characters")
    lowered = text.lower()
    if lowered.startswith("http://"):
        raise SourceError(f"{text}: Docker pulls over https only; give the mirror without "
                          "http://")
    lowered = lowered.removeprefix("https://").rstrip("/")
    if lowered in _HUB_NAMES:
        return HUB
    host, sep, path = lowered.partition("/")
    name, colon, port = host.partition(":")
    if not _is_host(name) or (colon and not (port.isascii() and port.isdigit() and 0 < int(port) < 65536)):
        raise SourceError(f"{text}: not a registry address such as mirror.example.com or "
                          "mirror.example.com:5000")
    if sep and not _PATH.fullmatch(path):
        raise SourceError(f"{text}: the part after the host must be a path such as /hub")
    return lowered


def _is_host(name: str) -> bool:
    labels = name.split(".")
    return len(name) <= 253 and (len(labels) > 1 or name == "localhost") and all(
        _LABEL.fullmatch(label) for label in labels)


def clean(entries: Iterable[str]) -> list[str]:
    """A list as stored: each normalized, once, at most MAX_SOURCES, never empty."""
    found: list[str] = []
    for entry in entries:
        if not isinstance(entry, str):
            raise SourceError("each source is text")
        source = normalize(entry)
        if source not in found:
            found.append(source)
    if not found:
        raise SourceError("a list needs at least one source (docker.io is Docker Hub)")
    if len(found) > MAX_SOURCES:
        raise SourceError(f"at most {MAX_SOURCES} sources")
    return found


def resolve(project: Sequence[str] | None, node: Sequence[str] | None) -> list[str]:
    """A job's order: its project's list, then the node's entries it does not name."""
    base = list(node or DEFAULT)
    first = list(project or ())
    return first + [s for s in base if s not in first]


def hub_path(image: str) -> str | None:
    """A Docker Hub image's path with its tag (`library/postgres:16`); None for an image of
    another registry or one pinned by digest."""
    if not image or "@" in image or any(c.isspace() for c in image):
        return None
    first, sep, rest = image.partition("/")
    if sep and ("." in first or ":" in first or first == "localhost"):
        if first not in _HUB_NAMES:
            return None
        image = rest
    name, colon, tag = image.rpartition(":") if ":" in image.split("/")[-1] else (image, "", "")
    if not name:
        return None
    if "/" not in name:
        name = f"library/{name}"
    return f"{name}:{tag}" if colon else f"{name}:latest"


def candidates(image: str, sources: Sequence[str]) -> list[str]:
    """The names to pull `image` by, in order; `[image]` when the sources change nothing."""
    path = hub_path(image)
    if path is None:
        return [image]
    found = [image if s == HUB else f"{s}/{path}" for s in sources]
    return list(dict.fromkeys(found)) or [image]
