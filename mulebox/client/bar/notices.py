"""Notifications from a tray (M31.5; design.md, mulebox in the desktop's bar): off until `mulebox
tray notify on`, for failures of this dev machine's jobs and for what an agent asks, once each.

The feed puts `notices` beside `menu`: what is to be told now, `[]` while they are off. A tray shows
each and runs its `told_run`, which keeps the ids in `~/.mulebox/bar/told.json`, so a tray that starts
again tells nothing twice. A failure already seen in the menu is not told. More than MANY at once, as
after a night's sleep, are one notice."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from mulebox.client.bar.keep import Keep
from mulebox.client.bar.text import NOTE, clean
from mulebox.common import private_file

MANY = 3
OPEN = ["dashboard", "open", "--direct"]
Notice = dict[str, Any]


def switch_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".mulebox" / "tray" / "notify.json"


def wanted(home: Path | None = None) -> bool:
    try:
        said = json.loads(switch_file(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(said, dict) and said.get("on") is True


def switch(on: bool, home: Path | None = None) -> None:
    path = switch_file(home)
    if on:
        path.parent.mkdir(parents=True, exist_ok=True)
        private_file.write(path, json.dumps({"on": True}) + "\n")
    else:
        path.unlink(missing_ok=True)


def id_of(need: dict[str, Any]) -> str | None:
    """What makes a failure or an ask one and the same; None for what is not told."""
    if need["kind"] == "failed":
        return need.get("job_id") or None
    if need["kind"] != "ask":
        return None
    names = json.dumps([need.get(k) for k in ("what", "node", "project", "value", "at")])
    return "ask-" + hashlib.sha256(names.encode()).hexdigest()[:24]


def _notice(ids: list[str], failed: list[str], title: str, text: str,
            run: list[str] | None) -> Notice:
    seen = ["status", "--bar", "--seen", ",".join(failed)] if failed and run else None
    return {"ids": ids, "title": clean(title, NOTE), "text": clean(text, NOTE), "run": run,
            "seen_run": seen, "told_run": ["status", "--bar", "--told", ",".join(ids)]}


def of(needs: list[dict[str, Any]], texts: list[str], keep: Keep, *, home: bool) -> list[Notice]:
    """What is to be told of `needs` (status.needs_of), each worded by its `texts`. A click opens
    the job's page, and that failure is seen; away from home it opens nothing (`home`)."""
    told = keep.told()
    new = [(i, need, text) for need, text in zip(needs, texts)
           if (i := id_of(need)) and i not in told]
    if len(new) > MANY:
        failed = [i for i, need, _ in new if need["kind"] == "failed"]
        asks = len(new) - len(failed)
        parts = [f"{n} {word}{'' if n == 1 else 's'}"
                 for n, word in ((len(failed), "failure"), (asks, "ask")) if n]
        return [_notice([i for i, _, _ in new], [], f"mulebox needs you: {' and '.join(parts)}",
                        f"The newest: {new[0][2]}", OPEN if home else None)]
    return [_notice([i], [i], text, " on ".join(filter(None, ("mulebox", need.get("branch")))),
                    ["dashboard", "open", "--job", i] if home else None)
            if need["kind"] == "failed" else
            _notice([i], [], text, "Click to answer it" if home else "Answer it at home",
                    OPEN if home else None) for i, need, text in new]


def mark_now(keep: Keep) -> None:
    """What waits already when they are turned on is not news."""
    facts = keep.last()[0]
    needs = [{**job, "kind": "failed"} for job in keep.pending(facts)] + (facts.needs if facts else [])
    keep.mark_told([i for need in needs if (i := id_of(need))])
