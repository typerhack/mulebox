"""A claimed job's list of image sources, as the worker uses it (M16.17; image_pull.py).

The coordinator sends `image_sources` only when the job's order is not Docker Hub alone
(coordinator/image_sources.py); a list that does not read as one is ignored with a warning, so
the job pulls as it always did. A job sent from away (walled) pulls only from mirrors whose
every address is public, as for the registries its images name (compose_walled.py); a mirror
left out for it is said in its log.
"""

from __future__ import annotations

from typing import Any

from mulebox.common import image_sources
from mulebox.common.log import get_logger
from mulebox.worker.compose_walled import registry_problem

LOG = get_logger("worker.pull_sources")


def for_job(claim: dict[str, Any], walled: bool) -> tuple[list[str] | None, tuple[str, ...]]:
    """(the job's sources, or None for Docker Hub alone; notes for its log)."""
    given = claim.get("image_sources")
    if not given:
        return None, ()
    try:
        found = image_sources.clean(given if isinstance(given, list) else [])
    except image_sources.SourceError as exc:
        LOG.warning("job %s: its image sources are not used: %s", claim.get("job_id"), exc)
        return None, ()
    if not walled:
        return found, ()
    kept, notes = [], []
    for source in found:
        host = source.split("/", 1)[0].rsplit(":", 1)[0]
        problem = None if source == image_sources.HUB else registry_problem([host])
        if problem:
            notes.append(f"sent from away: images not pulled from {source}: {problem}")
        else:
            kept.append(source)
    return (kept or None), tuple(notes)
