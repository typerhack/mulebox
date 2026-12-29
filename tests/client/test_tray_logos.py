"""The bar's drawings of the five logos (tools/tray_icons.py) against their one source, the dashboard's
web/src/lib/logos.ts: a logo changed there and not drawn again here is found."""

import json
import re
from pathlib import Path

import pytest

from tools.tray_icons import favicons, hash_of

ROOT = Path(__file__).resolve().parents[2]
RELAYED = ("idle", "running", "needs-you", "paused", "off", *(f"upgrade-{part}" for part in range(8)))  # not the struck one
STATES = ("idle", "running", "needs-you", "unreachable", "paused", "off", *(f"upgrade-{part}" for part in range(8)),
          *(f"{state}-relay" for state in RELAYED))
DRAWINGS = favicons((ROOT / "web/src/lib/logos.ts").read_text(encoding="utf-8"))
MAC = (ROOT / "mulebox/client/tray_mac/logos.js").read_text(encoding="utf-8")


def paths(svg):
    return [[float(opacity or 1), d] for opacity, d in
            re.findall(r'<path [^>]*?(?:opacity="([\d.]+)" )?d="([^"]+)"/>', svg)]


def test_every_logo_of_the_page_is_there():
    keys = re.findall(r'key: "([a-z])"', (ROOT / "web/src/lib/logos.ts").read_text())
    assert sorted(DRAWINGS) == sorted(keys) == list("abcde")
    assert len(list((ROOT / "assets/tray").glob("*.svg"))) == len(STATES) * len(keys)


@pytest.mark.parametrize("logo", sorted(DRAWINGS))
def test_each_state_is_drawn_from_the_logo_of_now_and_alike_on_both_systems(logo):
    made = hash_of(DRAWINGS[logo])
    assert f"{logo} {made}" in MAC, "run tools/tray_icons.py"
    mac = MAC.split(f"  {logo}: {{\n")[1].split("  },\n")[0]
    seen = []
    for state in STATES:
        svg = (ROOT / f"assets/tray/mulebox-{logo}-{state}-symbolic.svg").read_text()
        assert made in svg, "run tools/tray_icons.py"
        line = next(li for li in mac.splitlines() if li.strip().startswith(f"{state.replace('-', '_')}:"))
        assert json.loads(line.split(": ", 1)[1].rstrip(",")) == paths(svg)
        seen.append(paths(svg))
    seen, relayed = seen[:14], seen[14:]
    assert len({drawn[-1][1] for drawn in relayed}) == 1 and all(drawn[-1][0] == 1 for drawn in relayed)  # one mark
    plain = [drawn for state, drawn in zip(STATES, seen) if state in RELAYED]
    assert [[o for o, _ in drawn[:-1]] for drawn in relayed] == [[o for o, _ in drawn] for drawn in plain]
    idle, running, needs, gone, paused, off, *steps = seen
    assert [[o for o, _ in step] for step in steps] == [[idle[0][0], 1], *[[idle[0][0], 1, 1]] * 7]
    assert len({step[-1][1] for step in steps}) == 1  # one arrow
    assert [idle[0][1]] == [d for _, d in running] and idle[0][0] < 1 == running[0][0]
    assert [o for o, _ in paused] == [1, 1] and [o for o, _ in off] == [idle[0][0], 1]
    assert all(opacity == 1 for opacity, _ in needs) and [o for o, _ in gone] == [idle[0][0], 1]
