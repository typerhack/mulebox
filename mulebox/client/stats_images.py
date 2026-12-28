"""The Docker images part of `mulebox stats`: what each source gave (coordinator/image_tries.py)."""

from __future__ import annotations

from typing import Any

from mulebox.client.report import format_duration
from mulebox.common import units
from mulebox.common.image_sources import HUB

_WHY = {"absent": "did not have it", "lost": "out of reach", "refused": "refused", "failed": "failed"}


def _passed(row: dict[str, Any]) -> str:
    why = [f"{row['passed_on'][how]} {words}" for how, words in _WHY.items() if row["passed_on"].get(how)]
    if not why:
        return ""
    waited = f", {format_duration(row['waited_s'])} lost" if row["waited_s"] >= 1 else ""
    return f"  passed on {row['asked'] - row['served']}: {', '.join(why)}{waited}"


def lines(images: dict[str, Any] | None) -> list[str]:
    """None with Docker Hub alone, before the first download, and from an older coordinator."""
    if not images or not any(row["asked"] for row in images["sources"]):
        return []
    names = [("Docker Hub" if row["source"] == HUB else row["source"]) for row in images["sources"]]
    width = max(map(len, names)) + 2
    found = ["", "Docker images, by the source they came from, in the order asked"]
    for name, row in zip(names, images["sources"]):
        if not row["asked"]:
            found.append(f"  {name:<{width}}never asked")
            continue
        size = "size not known" if row["served"] and row["served"] == row["unsized"] else units.size(row["bytes"])
        speed = f"  {units.size(row['speed'])}/s" if row["speed"] else ""
        found.append(f"  {name:<{width}}{size:>9}  {row['served']} of {row['asked']} images{speed}{_passed(row)}")
    if images["unserved"]:
        found.append(f"  {images['unserved']} no source served")
    return found
