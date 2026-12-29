"""Draws the desktop's bar (docs/design.md, mulebox in the desktop's bar): the six states of each
logo and its eight steps of an upgrade, both also with the relay's mark, for Linux in assets/tray/ and for macOS in mulebox/client/tray_mac/logos.js, and the small ones
at the end of a menu's rows, for both. Run by hand when a drawing changes:

    uv run --with fonttools --with skia-pathops tools/tray_icons.py \
        --lucide web/node_modules/lucide-react

The logos have one source, web/src/lib/logos.ts: this reads the browser tab's drawing of each, the one
made for 16 px, and joins it into one shape, as a bar's icon has one colour. Each file names the
drawing it was made from by its hash, so a test finds one that was not drawn again
(tests/client/test_tray_logos.py). A logo's states are made one way for all: faint when idle, solid
while anything runs, solid with a dot when something needs the owner or with two bars when all nodes
are paused, faint with the sign of a power switch when mulebox is off there, faint and struck through when
the node is out of reach. The mark, a chevron at the lower left, says that the node answers through
the relay; the struck one has none, as nothing answers.

A file is one or two filled paths, with no stroke and no mask: GTK colours a `-symbolic` icon by
setting every shape's fill, which would leave a stroke as it is and turn a mask inside out; it leaves
the opacity. KDE colours what has the class `ColorScheme-Text`. The grey is for a desktop that does
neither: it is as readable on a light panel as on a dark one. mulebox-tray draws its pixmaps from the
same files (crates/mulebox-tray/src/raster.rs), so its paths hold only M, L, Q and Z, all absolute.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "tray"
MAC = ROOT / "mulebox" / "client" / "tray_mac" / "logos.js"
MAC_ROWS = MAC.with_name("icons.js")
LOGOS = ROOT / "web" / "src" / "lib" / "logos.ts"
GREY = "#8a8a8a"
TRACK = 0.35  # what is left of a ring
FAINT = 0.5  # at 16 px still 3:1 against a light bar; 0.4 is not

SLASH = "M4 3 L29 30"
DOT = (26, 6.5, 5.5)
BARS = "M20 0 L24 0 L24 12 L20 12 Z M28 0 L32 0 L32 12 L28 12 Z"  # paused, where the dot is; whole pixels at 16
POWER = (25.5, 8, 6.5)  # off, there too
ARROW = "M25 0.5 L31.5 8 L27.5 8 L27.5 14 L22.5 14 L22.5 8 L18.5 8 Z"  # an upgrade, where the dot is
RELAY = "M3 20 L9 25 L3 30"  # lower left, clear of the dot and the arrow
LUCIDE = ("bot", "circle-check", "circle-dashed", "circle-slash", "circle-stop", "circle-x", "clock",
          "ellipsis", "eye-off", "history", "layout-dashboard", "pause", "play", "power", "rotate-cw", "route", "terminal")
PARTS = 8  # a ring or a pie goes in eighths; which one a row has: mulebox/client/bar/pictures.py


ROWS_JS = '''/* The pictures of the menu's rows, on a 24 unit grid: made by tools/tray_icons.py, the same drawings
   as assets/tray/rows. Not edited by hand. Those not a ring or a pie are Lucide's, ISC licensed,
   Copyright (c) Lucide Icons and Contributors (lucide.dev). */
"use strict";

'''


def path_of(d: str):
    from fontTools.svgLib.path import parse_path
    import pathops
    path = pathops.Path()
    parse_path(d, path.getPen())
    return path


def circle(x: float, y: float, r: float):
    return path_of(f"M{x - r} {y} a{r} {r} 0 1 0 {2 * r} 0 a{r} {r} 0 1 0 {-2 * r} 0 Z")


def stroked(path, width: float):
    from pathops import LineCap, LineJoin, Path
    out = Path(path)
    out.stroke(width, LineCap.ROUND_CAP, LineJoin.ROUND_JOIN, 4)
    out.convertConicsToQuads(0.01)
    out.simplify()
    return out


def joined(*paths, cut=None):
    from pathops import PathOp, op
    whole = paths[0]
    for path in paths[1:]:
        whole = op(whole, path, PathOp.UNION)
    return op(whole, cut, PathOp.DIFFERENCE) if cut is not None else whole


def favicons(text: str) -> dict[str, str]:
    """Each logo's letter and its drawing for the browser tab, as logos.ts has it."""
    return {key: json.loads(drawing) for key, drawing in
            re.findall(r'key: "([a-z])".*?favicon: ("(?:[^"\\]|\\.)*")', text, re.DOTALL)}


def hash_of(drawing: str) -> str:
    return hashlib.sha256(drawing.encode()).hexdigest()[:16]


def shape(drawing: str):
    """One logo as one filled shape. What is the load's colour over a hole (A's busy slot) is left
    out: in one colour it would close the hole."""
    from pathops import FillType, LineCap, LineJoin, Path as Outline
    from fontTools.svgLib import SVGPath
    parts, holes = [], False
    for tag, attrs in re.findall(r"<(\w+)\s([^>]*?)/>", drawing):
        said = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        if tag not in ("path", "rect"):
            raise SystemExit(f"a <{tag}> in a logo's drawing: teach tools/tray_icons.py to draw it")
        if holes and said["class"] == "acc":
            continue
        kept = " ".join(f'{k}="{v}"' for k, v in said.items() if k not in ("class", "pathLength"))
        path = Outline()
        SVGPath.fromstring(f'<svg xmlns="http://www.w3.org/2000/svg"><{tag} {kept}/></svg>').draw(
            path.getPen())
        if said["class"].endswith("-s"):
            round_ = said.get("stroke-linecap") == "round"
            path.stroke(float(said["stroke-width"]),
                        LineCap.ROUND_CAP if round_ else LineCap.BUTT_CAP,
                        LineJoin.ROUND_JOIN if said.get("stroke-linejoin") else LineJoin.MITER_JOIN, 4)
        elif said.get("fill-rule") == "evenodd":
            path.fillType, holes = FillType.EVEN_ODD, True
        path.convertConicsToQuads(0.01)
        path.simplify()
        parts.append(path)
    return joined(*parts)


def power():
    """The sign of a power switch: a ring open at the top, and a stroke in the opening."""
    x, y, r = POWER
    gap = path_of(f"M{x - 3.6} 0 L{x + 3.6} 0 L{x + 3.6} {y - 1} L{x - 3.6} {y - 1} Z")
    stem = path_of(f"M{x - 1.4} 0 L{x + 1.4} 0 L{x + 1.4} {y} L{x - 1.4} {y} Z")
    return joined(joined(circle(x, y, r), cut=joined(circle(x, y, r - 2.6), gap)), stem)


def states(logo) -> dict:
    """{state: [(opacity, shape)]}."""
    slash, (x, y, r) = path_of(SLASH), DOT
    bars, off = path_of(BARS), joined(circle(POWER[0], POWER[1], POWER[2] + 2.5), path_of("M20 0 L32 0 L32 8 L20 8 Z"))
    return {
        "idle": [(FAINT, logo)],
        "running": [(1, logo)],
        "needs-you": [(1, joined(logo, cut=circle(x, y, r + 3))), (1, circle(x, y, r))],
        "paused": [(1, joined(logo, cut=joined(path_of("M20 0 L32 0 L32 12 L20 12 Z"), stroked(bars, 5)))), (1, bars)],
        "off": [(FAINT, joined(logo, cut=off)), (1, power())],
        "unreachable": [(FAINT, joined(logo, cut=stroked(slash, 8))), (1, stroked(slash, 3))],
    }


def upgrades(logo) -> dict:
    """{state: [(opacity, shape)]}: the logo fills from below in eighths of its own height, never whole,
    with an arrow up. Only an upgrade fills it: it runs alone on its node, so one amount says it all."""
    arrow = path_of(ARROW)
    logo = joined(logo, cut=joined(arrow, stroked(arrow, 5)))
    left, top, right, bottom = logo.bounds
    out = {}
    for part in range(PARTS):
        level = bottom - (bottom - top) * part / PARTS
        done = path_of(f"M{left - 1} {level} L{right + 1} {level} L{right + 1} {bottom + 1} L{left - 1} {bottom + 1} Z")
        from pathops import PathOp, op
        layers = [(FAINT, joined(logo, cut=done)), (1, op(logo, done, PathOp.INTERSECTION)), (1, arrow)]
        out[f"upgrade-{part}"] = layers if part else [(FAINT, logo), (1, arrow)]
    return out


def relayed(drawn: dict) -> dict:
    """The same states where the node answers through the relay: the mark, whole also on a faint logo."""
    path = path_of(RELAY)
    mark, room = stroked(path, 3.5), stroked(path, 8)
    return {f"{state}-relay": [*((opacity, joined(part, cut=room)) for opacity, part in layers), (1, mark)]
            for state, layers in drawn.items() if state != "unreachable"}


def lucide(package: Path, name: str):
    """A Lucide icon's strokes, 2 wide with round ends, as one filled shape."""
    from fontTools.svgLib import SVGPath
    text = (package / "dist/esm/icons" / f"{name}.mjs").read_text(encoding="utf-8")
    if renamed := re.search(r"export \{ default \} from '\./([\w-]+)\.mjs'", text):
        return lucide(package, renamed.group(1))
    nodes = re.findall(r'\[\s*"(\w+)",\s*\{([^}]*)\}\s*\]', text)
    if not nodes:
        raise SystemExit(f"{name}: no shapes found; has lucide-react changed its files?")
    shapes = "".join(
        f"<{tag} {' '.join(f'{k}=\"{v}\"' for k, v in re.findall(r'(\w+): "([^"]*)"', attrs) if k != 'key')}/>"
        for tag, attrs in nodes)
    import pathops
    path = pathops.Path()
    SVGPath.fromstring(f'<svg xmlns="http://www.w3.org/2000/svg">{shapes}</svg>').draw(
        path.getPen())
    return stroked(path, 2)


def sector(part: int, r: float):
    """`part` eighths of a disc round the middle of the 24 unit grid, clockwise from the top."""
    if part == PARTS:
        return circle(12, 12, r)
    turn = 2 * math.pi * part / PARTS
    x, y = 12 + r * math.sin(turn), 12 - r * math.cos(turn)
    return path_of(f"M12 12 L12 {12 - r} A{r} {r} 0 {int(part > PARTS / 2)} 1 {x:.4f} {y:.4f} Z")


def meters() -> dict:
    """{name: [(opacity, shape)]}: an open ring for an estimate, never whole, and a pie for a count."""
    band, rim = joined(circle(12, 12, 10.5), cut=circle(12, 12, 7.5)), joined(circle(12, 12, 10.5), cut=circle(12, 12, 8.5))
    out = {"ring-0": [(TRACK, band)], "pie-0": [(1, rim)]}
    for part in range(1, PARTS):
        off = sector(part, 12)
        out[f"ring-{part}"] = [(TRACK, joined(band, cut=off)), (1, joined(band, cut=joined(circle(12, 12, 12), cut=off)))]
    for part in range(1, PARTS + 1):
        out[f"pie-{part}"] = [(1, joined(rim, sector(part, 6.5)))]
    return out


def number(value: float) -> str:
    return f"{round(value, 2) + 0:.2f}".rstrip("0").rstrip(".")


def d_of(path) -> str:
    """The path in M, L, Q and Z, two decimals."""
    from pathops import PathVerb
    letter = {PathVerb.MOVE: "M", PathVerb.LINE: "L", PathVerb.QUAD: "Q", PathVerb.CLOSE: "Z"}
    path.convertConicsToQuads(0.01)
    path.simplify()
    return "".join(letter[verb] + " ".join(f"{number(x)} {number(y)}" for x, y in points)
                   for verb, points in path)


def flat(path):
    """Cubics as quadratics (the head has one), within a hundredth of a unit."""
    import pathops
    from fontTools.pens.cu2quPen import Cu2QuPen
    out = pathops.Path()
    path.draw(Cu2QuPen(out.getPen(), 0.01))
    return out


def svg(layers, grid: int, note: str) -> str:
    """`layers` as (opacity, the path's text)."""
    drawn = "".join(
        f'<path class="ColorScheme-Text" fill="currentColor" fill-rule="evenodd"'
        f'{f' opacity="{opacity}"' if opacity != 1 else ""} d="{d}"/>\n' for opacity, d in layers)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 {grid} {grid}">\n'
            f"<!-- {note} Made by tools/tray_icons.py. -->\n"
            '<style id="current-color-scheme" type="text/css">'
            f".ColorScheme-Text{{color:{GREY}}}</style>\n{drawn}</svg>\n")


def javascript(drawn: dict, hashes: dict[str, str]) -> str:
    """The same drawings for macOS, each {state: [[opacity, path], ...]}, a line a state."""
    lines = [f"  {key}: {{\n" + "".join(
        f"    {state.replace('-', '_')}: {json.dumps(layers)},\n" for state, layers in of.items()) + "  },\n"
        for key, of in drawn.items()]
    made = ", ".join(f"{key} {value}" for key, value in hashes.items())
    return ("/* The logos in the menu bar, on their 32 unit grid: made by tools/tray_icons.py from\n"
            f"   web/src/lib/logos.ts ({made}). Not edited by hand. */\n"
            f'"use strict";\n\nconst LOGOS = {{\n{"".join(lines)}}};\n')


def main() -> None:
    parser = argparse.ArgumentParser(description="draw the desktop bar's icons")
    parser.add_argument("--lucide", type=Path, required=True, help="the lucide-react package")
    args = parser.parse_args()
    (OUT / "rows").mkdir(parents=True, exist_ok=True)
    drawings = favicons(LOGOS.read_text(encoding="utf-8"))
    hashes = {key: hash_of(drawing) for key, drawing in drawings.items()}
    drawn = {}
    for key, drawing in drawings.items():
        plain = {**states(shape(drawing)), **upgrades(shape(drawing))}
        drawn[key] = {state: [(opacity, d_of(flat(path))) for opacity, path in layers]
                      for state, layers in {**plain, **relayed(plain)}.items()}
    for key, of in drawn.items():
        for state, layers in of.items():
            (OUT / f"mulebox-{key}-{state}-symbolic.svg").write_text(
                svg(layers, 32, f"mulebox's logo {key}, {hashes[key]} of web/src/lib/logos.ts."))
    MAC.write_text(javascript(drawn, hashes))
    rows = {name: ([(1, lucide(args.lucide, name))], f"Lucide's {name}, ISC licence, lucide.dev.")
            for name in LUCIDE}
    rows |= {name: (layers, "mulebox's own.") for name, layers in meters().items()}
    lines = []
    for name, (layers, note) in rows.items():
        paths = [(opacity, d_of(flat(path))) for opacity, path in layers]
        (OUT / "rows" / f"{name}.svg").write_text(svg(paths, 24, note))
        lines.append(f"  {json.dumps(name)}: {json.dumps(paths)},\n")
    MAC_ROWS.write_text(ROWS_JS + f"const PICTURES = {{\n{''.join(lines)}}};\n")
    print(f"{sum(map(len, drawn.values()))} drawings of {len(drawn)} logos and {len(rows)} row pictures in {OUT}")


if __name__ == "__main__":
    main()
