"""What `mulebox doctor` says away from home, before a job is sent and refused: what the owner lets
this dev machine do from there (`away` in the node's reply, there only through the relay), and
what of the project the walls of such a job do not take (compose_check.away_findings).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mulebox.client import compose_check
from mulebox.client.doctor import OK, WARN, Facts, Finding
from mulebox.common import away_allow, isolation, systems
from mulebox.common.config import ProjectConfig
from mulebox.common.error_codes import fix_for

TOPIC = "away"
HERE = ("through the relay: this dev machine's own jobs, and reading the queue; steering, settings "
        "and the owner's commands work at home only, and what only home may ask is not checked")


def _allowed(name: str, compose: bool, away: dict[str, Any]) -> list[Finding]:
    """What the owner has yet to allow, with the words for the user (away_allow.py)."""
    device, screen = str(away.get("device") or "<device>"), away.get("at_node")
    screen = screen if isinstance(screen, str) else None
    found, asks = [], away.get("asks") is True
    if name not in (away.get("projects") or []):
        fix, _ = away_allow.use(name, device, screen)
        found.append(Finding(WARN, TOPIC, away_allow.before("project", name, fix, asks)))
    if compose and name not in (away.get("compose") or []):
        fix, _ = away_allow.compose(name, device, screen, away.get("remote_page") is True)
        found.append(Finding(WARN, TOPIC, away_allow.before("compose", name, fix, asks)))
    return found


def _can_build(facts: Facts) -> bool:
    """Whether a node that is online builds a walled job's images."""
    return any(w.get("online") and isolation.WALLED_BUILD in (w.get("capabilities") or ())
               for w in facts.get("workers") or [])


def findings(project: ProjectConfig | None, facts: Facts, root: Path | None) -> list[Finding]:
    """Nothing at home; `root`: the project's folder, for its compose files."""
    away = facts.get("away")
    if not isinstance(away, dict):
        return []
    found = [Finding(OK, TOPIC, HERE)]
    if project is None:
        return found
    if systems.need(project.system, project.all_needs) == systems.MACOS:
        return [*found, Finding(WARN, TOPIC, "a job on macOS is refused from away: "
                                f"{fix_for('remote.apple_refused')}")]
    found += _allowed(project.project, bool(project.compose), away)
    if project.compose and root is not None:
        found += compose_check.away_findings(project.compose, root, _can_build(facts))
    return found
