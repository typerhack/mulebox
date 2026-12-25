"""Draws the desktop's bar (docs/design.md, mulebox in the desktop's bar): the four states of each
logo, for Linux in assets/tray/ and for macOS in mulebox/client/tray_mac/logos.js, and the small ones
beside the Linux menu's rows. Run by hand when a drawing changes:

    uv run --with fonttools --with skia-pathops tools/tray_icons.py \
        --lucide web/node_modules/lucide-react

The logos have one source, web/src/lib/logos.ts: this reads the browser tab's drawing of each, the one
made for 16 px, and joins it into one shape, as a bar's icon has one colour. Each file names the
drawing it was made from by its hash, so a test finds one that was not drawn again
(tests/client/test_tray_logos.py). A logo's states are made one way for all: faint when idle, solid
while anything runs, solid with a dot when something needs the owner, faint and struck through when
the node is out of reach.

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
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "tray"
MAC = ROOT / "mulebox" / "client" / "tray_mac" / "logos.js"
LOGOS = ROOT / "web" / "src" / "lib" / "logos.ts"
GREY = "#8a8a8a"
FAINT = 0.5  # at 16 px still 3:1 against a light bar; 0.4 is not

SLASH = "M4 3 L29 30"
DOT = (26, 6.5, 5.5)
ROWS = ("bot", "circle-x", "pause")  # what needs the owner; no other row has a picture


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


def states(logo) -> dict:
    """{state: [(opacity, shape)]}."""
    slash, (x, y, r) = path_of(SLASH), DOT
    return {
        "idle": [(FAINT, logo)],
        "running": [(1, logo)],
        "needs-you": [(1, joined(logo, cut=circle(x, y, r + 3))), (1, circle(x, y, r))],
        "unreachable": [(FAINT, joined(logo, cut=stroked(slash, 8))), (1, stroked(slash, 3))],
    }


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
    drawn = {key: {state: [(opacity, d_of(flat(path))) for opacity, path in layers]
                   for state, layers in states(shape(drawing)).items()}
             for key, drawing in drawings.items()}
    for key, of in drawn.items():
        for state, layers in of.items():
            (OUT / f"mulebox-{key}-{state}-symbolic.svg").write_text(
                svg(layers, 32, f"mulebox's logo {key}, {hashes[key]} of web/src/lib/logos.ts."))
    MAC.write_text(javascript(drawn, hashes))
    for name in ROWS:
        (OUT / "rows" / f"{name}.svg").write_text(svg([(1, d_of(flat(lucide(args.lucide, name))))], 24,
                                                      f"Lucide's {name}, ISC licence, lucide.dev."))
    print(f"{4 * len(drawn)} drawings of {len(drawn)} logos and {len(ROWS)} row icons in {OUT}")


if __name__ == "__main__":
    main()
