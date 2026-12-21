"""The image a walled builder gives back, checked before the node's engine loads it (design.md,
Compose from away, stage 3; M27.8).

A RUN line that escaped its sandbox into the builder could hand back any archive, so nothing in
it is trusted: `docker load` tags what an archive names, and an archive naming `postgres:17` or
mulebox's own image would change what jobs from home run. Accepted is exactly what BuildKit
writes for `--output type=docker,name=<tag>`: regular files and folders only, each name once,
under `blobs/sha256/`, `index.json`, `manifest.json` and `oci-layout`; one image in each list,
named only `<tag>`; one manifest of a known type, no nested index; every blob named present,
with its digest and size. Layer contents are the engine's to unpack, as for any image pulled.

Run by the job's script: `python -m mulebox.worker.build_archive <archive> <tag>`; exit 0 when
the archive may be loaded, else 1 with the reason.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tarfile
from pathlib import Path, PurePosixPath
from typing import Any

from mulebox.common import unpack_limits

TOP = frozenset({"index.json", "manifest.json", "oci-layout"})
BLOBS = "blobs/sha256"
MANIFESTS = frozenset({"application/vnd.oci.image.manifest.v1+json",
                       "application/vnd.docker.distribution.manifest.v2+json"})
INDEX = "application/vnd.oci.image.index.v1+json"
NAME_KEY = "io.containerd.image.name"
REF_KEY = "org.opencontainers.image.ref.name"
ANNOTATIONS = frozenset({NAME_KEY, REF_KEY, "org.opencontainers.image.created"})
MAX_JSON = 4 << 20  # an index, manifest or config is a few kilobytes


class ArchiveRefused(Exception):
    """The archive may not be loaded."""


def full_tag(tag: str) -> str:
    """`name` as Docker writes it in `RepoTags`: with `:latest` when it names no tag."""
    return tag if ":" in tag.rsplit("/", 1)[-1] else f"{tag}:latest"


def _member_name(member: tarfile.TarInfo) -> str:
    path = PurePosixPath(member.name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ArchiveRefused(f"the archive has the path {member.name!r}")
    name = str(path)
    if not (member.isfile() or member.isdir()):
        raise ArchiveRefused(f"{name} is not a plain file or folder")
    allowed = (name in TOP or name in ("blobs", BLOBS) or
               (name.startswith(f"{BLOBS}/") and member.isfile() and _is_hex(name[len(BLOBS) + 1:])))
    if not allowed or (name in TOP and not member.isfile()):
        raise ArchiveRefused(f"the archive holds {name}, which an image from the builder never has")
    return name


def _is_hex(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _members(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    found: dict[str, tarfile.TarInfo] = {}
    total = 0
    for count, member in enumerate(archive, 1):
        if count > unpack_limits.MAX_MEMBERS:
            raise ArchiveRefused("the archive holds too many entries")
        name = _member_name(member)
        if name in found:
            raise ArchiveRefused(f"the archive holds {name} twice")
        total += member.size
        if total > unpack_limits.MAX_BYTES:
            raise ArchiveRefused("the archive is larger than an image may be")
        found[name] = member
    missing = TOP - found.keys()
    if missing:
        raise ArchiveRefused(f"the archive has no {', '.join(sorted(missing))}")
    return found


def _read(archive: tarfile.TarFile, member: tarfile.TarInfo, limit: int | None = None) -> bytes:
    if limit is not None and member.size > limit:
        raise ArchiveRefused(f"{member.name} is too large")
    stream = archive.extractfile(member)
    if stream is None:
        raise ArchiveRefused(f"{member.name} cannot be read")
    return stream.read()


def _json(archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], name: str) -> Any:
    try:
        return json.loads(_read(archive, members[name], MAX_JSON))
    except (KeyError, ValueError) as exc:
        raise ArchiveRefused(f"{name} cannot be read: {exc}") from None


def _blob(members: dict[str, tarfile.TarInfo], digest: object) -> str:
    if not isinstance(digest, str) or not digest.startswith("sha256:") or not _is_hex(digest[7:]):
        raise ArchiveRefused(f"a digest {digest!r} is not a sha256 one")
    name = f"{BLOBS}/{digest[7:]}"
    if name not in members:
        raise ArchiveRefused(f"the archive lacks the blob {digest}")
    return name


def _check_blob(archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], name: str,
                size: object | None = None) -> None:
    member = members[name]
    if size is not None and size != member.size:
        raise ArchiveRefused(f"{name} is {member.size} bytes, its descriptor says {size}")
    stream = archive.extractfile(member)
    if stream is None:
        raise ArchiveRefused(f"{name} cannot be read")
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        digest.update(chunk)
    if digest.hexdigest() != name.rsplit("/", 1)[1]:
        raise ArchiveRefused(f"{name} does not match its digest")


def _check_index(index: Any, tag: str) -> dict[str, Any]:
    if not isinstance(index, dict) or index.get("schemaVersion") != 2 or \
            index.get("mediaType", INDEX) != INDEX:
        raise ArchiveRefused("index.json is not an image index")
    entries = index.get("manifests")
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        raise ArchiveRefused("index.json does not name exactly one image")
    if set(index) - {"schemaVersion", "mediaType", "manifests"}:
        raise ArchiveRefused("index.json holds more than an image list")
    entry = entries[0]
    if entry.get("mediaType") not in MANIFESTS:
        raise ArchiveRefused("index.json names something other than one image manifest")
    notes = entry.get("annotations") or {}
    name, ref = full_tag(tag), full_tag(tag).rsplit(":", 1)[1]
    if not isinstance(notes, dict) or set(notes) - ANNOTATIONS or \
            notes.get(NAME_KEY) not in (None, name, f"docker.io/library/{name}") or \
            notes.get(REF_KEY) not in (None, ref):
        raise ArchiveRefused(f"index.json names the image other than {name}")
    return entry


def check(path: Path, tag: str) -> None:
    """ArchiveRefused unless the archive at `path` holds exactly one image, named only `tag`."""
    with tarfile.open(path, "r:") as archive:
        members = _members(archive)
        entry = _check_index(_json(archive, members, "index.json"), tag)
        listed = _json(archive, members, "manifest.json")
        if not isinstance(listed, list) or len(listed) != 1 or not isinstance(listed[0], dict):
            raise ArchiveRefused("manifest.json does not name exactly one image")
        if listed[0].get("RepoTags") != [full_tag(tag)] or set(listed[0]) - {"Config", "RepoTags",
                                                                            "Layers"}:
            raise ArchiveRefused(f"manifest.json names the image other than {full_tag(tag)}")
        manifest_name = _blob(members, entry.get("digest"))
        _check_blob(archive, members, manifest_name, entry.get("size"))
        manifest = json.loads(_read(archive, members[manifest_name], MAX_JSON))
        if not isinstance(manifest, dict) or manifest.get("mediaType", entry["mediaType"]) \
                not in MANIFESTS or not isinstance(manifest.get("layers"), list):
            raise ArchiveRefused("the image's manifest is not one of a single image")
        config = manifest.get("config") or {}
        descriptors = [config, *manifest["layers"]]
        named = [_blob(members, d.get("digest") if isinstance(d, dict) else None)
                 for d in descriptors]
        for name, descriptor in zip(named, descriptors, strict=True):
            _check_blob(archive, members, name, descriptor.get("size"))
        if listed[0].get("Config") != named[0] or listed[0].get("Layers") != named[1:]:
            raise ArchiveRefused("manifest.json and the image's manifest disagree")
        unused = {n for n in members if n.startswith(f"{BLOBS}/")} - {manifest_name, *named}
        if unused:
            raise ArchiveRefused(f"the archive holds {len(unused)} blob(s) its image does not use")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m mulebox.worker.build_archive <archive> <tag>", file=sys.stderr)
        return 2
    try:
        check(Path(argv[0]), argv[1])
    except (ArchiveRefused, tarfile.TarError, OSError) as exc:
        print(f"mulebox: the image the builder gave back is refused, not loaded: {exc}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
