"""A command's output as a page for tools/screenshots.py: what mulebox itself prints, in the design system's
colors. `help` is the real `mulebox --help`; `status` the real words of `mulebox status` over made-up
facts, so this machine's own never reach a picture."""

from __future__ import annotations

import html as escape
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FONT = ROOT / "web/node_modules/@fontsource-variable/geist-mono/files/geist-mono-latin-wght-normal.woff2"
MB = 2**20
PAGE = """<!doctype html><html lang="en" data-theme="{theme}"><meta charset="utf-8"><title>{command}</title>
<link rel="stylesheet" href="{tokens}"><style>
@font-face {{ font-family: "Geist Mono"; src: url("{font}") format("woff2"); font-weight: 100 900; }}
html, body {{ margin: 0; background: var(--surface-0); color: var(--text-1); }}
body {{ padding: var(--space-5) var(--space-6); width: fit-content; }}
pre {{ margin: 0; font: 400 var(--text-base)/1.55 var(--font-mono); }}
b {{ font-weight: 600; }} i {{ font-style: normal; color: var(--text-3); }}
</style><body><pre><i>$</i> <b>{command}</b>

{text}</pre></body></html>"""


def _status() -> str:
    from mulebox.common import icon_state
    from mulebox.power import status

    clock = time.mktime((2026, 12, 29, 21, 30, 0, 0, 0, -1))
    parts = [("the bar icon", 41), ("the dashboard from away", 38), ("the session through the relay", 9)]
    nodes = [{"name": name, "online": True, "paused": False, "busy": busy, "slots": 2}
             for name, busy in (("build-1", 2), ("build-2", 1))]
    from mulebox.version import get_version

    return "\n".join(status.lines({
        "machine": {"name": "alice-mac", "version": get_version(), "roles": ["dev"], "state": status.ON},
        "services": {}, "runners": {}, "icon": {"state": icon_state.ON},
        "processes": [{"what": what, "memory": size * MB, "system": False} for what, size in parts],
        "memory": sum(size for _, size in parts) * MB, "unreachable": None,
        "queue": {"reached": "relay", "node": "build-1", "running": 3, "waiting": 4, "nodes": nodes, "off": None},
        "remote": {"away": True, "until": clock, "relay": "on"}}))


def _help() -> str:
    return subprocess.run([sys.executable, "-m", "mulebox", "--help"], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.rstrip()


COMMANDS = {"help": ("mulebox --help", _help), "status": ("mulebox status", _status)}


def html(which: str, theme: str) -> str:
    command, text = COMMANDS[which]
    return PAGE.format(theme=theme, command=command, text=escape.escape(text()), font=FONT.as_uri(),
                       tokens=(ROOT / "docs/design-system/tokens.css").as_uri())
