"""What a node says of the data projects keep fresh on it (design.md, Data a project keeps fresh;
M16.23): `fresh_data` in a claim or heartbeat, one row per project and name. Read here strictly, as it
ends on the dashboard: a bad row is left out and never refuses a request. A worker before 1.204 says
nothing, which reads as not known (None), apart from nothing kept (an empty list)."""

from __future__ import annotations

from typing import Any

from mulebox.common.config_reader import NAME_RE
from mulebox.common.redact import Redactor

MOST = 100
TEXT = 300
_NUMBERS = ("every_s", "max_age_s", "copy_at", "size", "took_s", "due_at", "used_at")


def valid_name(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= 200 and NAME_RE.fullmatch(value) is not None


def _number(value: Any) -> float | None:
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e15
    return value if good else None


def _failed(said: Any) -> dict[str, Any] | None:
    if not isinstance(said, dict) or _number(said.get("at")) is None:
        return None
    return {"at": said["at"], "tries": int(_number(said.get("tries")) or 1),
            "why": str(said.get("why") or "")[:TEXT]}


def report(rows: list[dict[str, Any]], secrets: list[str]) -> list[dict[str, Any]]:
    """What a node sends: redacted before it is cut, and never longer than what is read."""
    redact = Redactor(secrets).redact
    return checked([{**row, "fetch": redact(row["fetch"]), "failed": row["failed"] and {
        **row["failed"], "why": redact(row["failed"]["why"])}} for row in rows]) or []


def checked(said: Any) -> list[dict[str, Any]] | None:
    if not isinstance(said, list):
        return None
    out = []
    for row in said[:MOST]:
        if not (isinstance(row, dict) and valid_name(row.get("project")) and valid_name(row.get("name"))
                and _number(row.get("every_s")) and _number(row.get("max_age_s"))):
            continue
        out.append({"project": row["project"], "name": row["name"],
                    "fetch": str(row.get("fetch") or "")[:TEXT],
                    **{key: _number(row.get(key)) for key in _NUMBERS},
                    "failed": _failed(row.get("failed")),
                    "fetching_since": _number(row.get("fetching_since")),
                    "asked": row.get("asked") is True})
    return out
