"""`data:` of `.mulebox.yml`: what a project keeps fresh on the node (design.md, Data a project
keeps fresh; M16.23).

    data:
      trivy:
        fetch: trivy image --download-db-only --cache-dir "$MULEBOX_DATA_DIR"
        every: 6h
        max_age: 3d
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mulebox.common.config_reader import NAME_RE, Reader

_SPAN = re.compile(r"(\d{1,4})\s*([hd])")
_UNIT = {"h": 3600, "d": 86400}
LEAST_S, MOST_S = 3600, 30 * 86400
MAX_NAME = 40


@dataclass(frozen=True)
class DataSource:
    name: str
    fetch: str      # one bash command that writes into $MULEBOX_DATA_DIR
    every_s: int    # fetched again once this old
    max_age_s: int  # never handed out older


def _span(reader: Reader, key: str, default: int | None = None) -> int:
    text = reader.text(key, None) if default is not None else reader.text(key)
    if text is None:
        return default or 0
    found = _SPAN.fullmatch(text.strip())
    value = int(found.group(1)) * _UNIT[found.group(2)] if found else 0
    if not LEAST_S <= value <= MOST_S:
        reader.fail(key, f"must be a time between 1h and 30d, such as 6h or 3d, got {text!r}")
    return value


def from_config(reader: Reader) -> tuple[DataSource, ...]:
    if reader.get("data", None) is None:
        return ()
    table = reader.table("data")
    found = []
    for name in table.data:
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or len(name) > MAX_NAME:
            table.fail(str(name), "a name may only contain letters, digits, '.', '_' and '-'")
        one = table.table(name, required=True)
        every = _span(one, "every")
        most = _span(one, "max_age", min(MOST_S, 4 * every))
        if most < every:
            one.fail("max_age", "must not be shorter than every")
        found.append(DataSource(name, one.text("fetch"), every, most))
        one.finish()
    table.finish()
    return tuple(found)
