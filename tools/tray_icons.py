"""Draws assets/tray/: the four icons of the desktop's bar and the small ones beside its menu's
rows (docs/design.md, mulebox in the desktop's bar). Run by hand when a drawing changes:

    uv run --with fonttools --with skia-pathops tools/tray_icons.py \
        --lucide web/node_modules/lucide-react

Each file is one filled path, with no stroke and no mask: GTK colours a `-symbolic` icon by setting
every shape's fill, which would leave a stroke as it is and turn a mask inside out. KDE colours
what has the class `ColorScheme-Text`. The grey is for a desktop that does neither: it is readable
on a light and on a dark panel. mulebox-tray draws its pixmaps from the same files
(crates/mulebox-tray/src/raster.rs), so its paths hold only M, L, Q and Z, all absolute.

The head is mark E of web/src/lib/logos.ts, drawn as option B of docs/design-system/m31/bar.js.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets" / "tray"
GREY = "#8a8a8a"

HEAD = ("M2 31 Q2 22 8 17 L3 18 Q5 13 10 12 Q5 8 5 1 Q12 2 14 11 Q15 3 22 0 Q22 7 19 11 "
        "Q23 12 24 16 L30 22 C34 27 28 33 23 30 L15 26 L12 31 Z")
SLASH = "M4 3 L29 30"
FIT = (0.9, 0, 0, 0.9, 1.6, 1.6)  # room for the outline's stroke at the edges
STROKE = 2.5
ROWS = ("ban", "bot", "circle-check", "circle-pause", "circle-slash", "circle-x", "clock", "ellipsis",
        "external-link", "eye-off", "hourglass", "house", "laptop", "layout-dashboard", "log-in",
        "pause", "play", "radio", "rotate-cw", "server", "triangle-alert", "unplug", "wifi-off")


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


def heads() -> dict:
    """Idle an outline, running filled, needs you filled with a dot, unreachable struck through."""
    head = path_of(HEAD)
    empty = joined(stroked(head, STROKE), circle(19, 17.5, 2)).transform(*FIT)
    full = joined(head, cut=joined(circle(19, 17, 2), circle(26.5, 24.5, 1.5))).transform(*FIT)
    slash = path_of(SLASH)
    return {
        "idle": empty,
        "running": full,
        "needs-you": joined(joined(full, cut=circle(26.5, 6.5, 8.5)), circle(26, 6.5, 5.5)),
        "unreachable": joined(joined(empty, cut=stroked(slash, 8)), stroked(slash, 3)),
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


def svg(path, grid: int, note: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 {grid} {grid}">\n'
            f"<!-- {note} Made by tools/tray_icons.py. -->\n"
            '<style id="current-color-scheme" type="text/css">'
            f".ColorScheme-Text{{color:{GREY}}}</style>\n"
            f'<path class="ColorScheme-Text" fill="currentColor" fill-rule="evenodd" d="{d_of(flat(path))}"/>\n'
            "</svg>\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="draw assets/tray/")
    parser.add_argument("--lucide", type=Path, required=True, help="the lucide-react package")
    args = parser.parse_args()
    (OUT / "rows").mkdir(parents=True, exist_ok=True)
    for state, path in heads().items():
        (OUT / f"mulebox-{state}-symbolic.svg").write_text(svg(path, 32, "mulebox's mule head."))
    for name in ROWS:
        (OUT / "rows" / f"{name}.svg").write_text(
            svg(lucide(args.lucide, name), 24, f"Lucide's {name}, ISC licence, lucide.dev."))
    print(f"{4 + len(ROWS)} icons in {OUT}")


if __name__ == "__main__":
    main()
