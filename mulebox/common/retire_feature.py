"""What a worker announces when it can clean up a retired project (design.md, Retired projects).

A worker lists `CAPABILITY` among its capabilities (common/compose.py), so the coordinator hands
a retirement's cleanup only to a worker that knows the order (`action: retire`); an older worker
is shown "not supported" and its files are never counted as freed. No job needs it.
"""

CAPABILITY = "project-retire"
ACTION = "retire"


def brought_back_line(body: dict) -> str | None:
    """What the client says when its job brought a retired project back (a submit's
    `brought_back`), or None."""
    said = body.get("brought_back")
    if not isinstance(said, dict) or not said.get("project"):
        return None
    return (f"{said['project']} was retired; this job brings it back, and it starts cold: its "
            "folders and caches are made again, so it takes longer than usual")
