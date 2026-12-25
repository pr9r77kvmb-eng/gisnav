"""Generate the marine SVG icons in src/gisnav/style/icons/ (marine-*.svg). Simplified S-52 / US Chart No. 1 forms.

Run: python -m gisnav.marine.icons   (output is committed; sprites are built from that folder with spreet)
US lateral system (IALA B): red right returning. Red starboard aids are nuns / triangles, green port aids are cans /
squares. Cardinal marks carry the IALA black-yellow pattern and double-cone topmarks.
"""
from __future__ import annotations

from pathlib import Path

ICON_DIR = Path(__file__).resolve().parents[1] / "style" / "icons"
RED, GREEN, YEL, BLK, WHT, MAG, INK = "#d4282b", "#1f9a3c", "#f2c500", "#1b1b1b", "#ffffff", "#c2188f", "#1b1b1b"


def svg(body: str, w: int = 24, h: int = 24) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'{body}</svg>\n')


def _pos(cx=12, cy=21):
    return f'<circle cx="{cx}" cy="{cy}" r="1.8" fill="none" stroke="{INK}" stroke-width="1"/>'


def _bands(shape_path: str, colours: list[str], clip_id: str, top=3, bottom=19) -> str:
    """Fill a shape with horizontal bands of colours (top to bottom)."""
    n = len(colours)
    hgt = (bottom - top) / n
    rects = "".join(f'<rect x="0" y="{top + i * hgt:.2f}" width="24" height="{hgt + 0.05:.2f}" fill="{c}"/>'
                    for i, c in enumerate(colours))
    return (f'<defs><clipPath id="{clip_id}"><path d="{shape_path}"/></clipPath></defs>'
            f'<g clip-path="url(#{clip_id})">{rects}</g>'
            f'<path d="{shape_path}" fill="none" stroke="{INK}" stroke-width="1"/>')


SHAPES = {   # buoy bodies, base at y=19, position circle at y=21
    "nun": "M12 4 L18 19 L6 19 Z",
    "can": "M7 7 L17 7 L17 19 L7 19 Z",
    "pillar": "M10 4 L14 4 L16.5 19 L7.5 19 Z",
    "spar": "M11 3 L13 3 L13.5 19 L10.5 19 Z",
}
LAT_COLOURS = {"red": [RED], "green": [GREEN], "rg": [RED, GREEN, RED], "gr": [GREEN, RED, GREEN]}


def topmark(kind: str, y: float = 0.5) -> str:
    """Cardinal / special topmarks above y (small, 2 cones or X or balls)."""
    up = lambda yy: f'<path d="M12 {yy} L14.5 {yy + 3} L9.5 {yy + 3} Z" fill="{BLK}"/>'  # noqa: E731
    dn = lambda yy: f'<path d="M9.5 {yy} L14.5 {yy} L12 {yy + 3} Z" fill="{BLK}"/>'  # noqa: E731
    if kind == "n":
        return up(y) + up(y + 3.2)
    if kind == "s":
        return dn(y) + dn(y + 3.2)
    if kind == "e":
        return up(y) + dn(y + 3.2)
    if kind == "w":
        return dn(y) + up(y + 3.2)
    if kind == "x":
        return (f'<path d="M9.5 {y} L14.5 {y + 4} M14.5 {y} L9.5 {y + 4}" stroke="{YEL}" stroke-width="1.6"/>'
                f'<path d="M9.5 {y} L14.5 {y + 4} M14.5 {y} L9.5 {y + 4}" stroke="{INK}" stroke-width="0.4"/>')
    if kind == "balls":
        return f'<circle cx="12" cy="{y + 1.3}" r="1.3" fill="{BLK}"/><circle cx="12" cy="{y + 4.3}" r="1.3" fill="{BLK}"/>'
    if kind == "redball":
        return f'<circle cx="12" cy="{y + 2}" r="1.8" fill="{RED}" stroke="{INK}" stroke-width="0.5"/>'
    return ""


CARD = {"n": [BLK, YEL], "s": [YEL, BLK], "e": [BLK, YEL, BLK], "w": [YEL, BLK, YEL]}
PILLAR_LOW = "M10 9 L14 9 L16.5 19 L7.5 19 Z"
POLE = '<path d="M12 9 L12 21" stroke="#1b1b1b" stroke-width="1.4"/>'


UNVERIFIED = "#9a3d00"     # = gisnav.sdb.style.INK day: the inferred features' orange


def icons() -> dict[str, str]:
    out = {}
    for shp, d in SHAPES.items():
        for col, cols in LAT_COLOURS.items():
            out[f"marine-boy-{shp}-{col}"] = svg(_bands(d, cols, f"c{shp}{col}") + _pos())
    for q, cols in CARD.items():
        out[f"marine-boy-car-{q}"] = svg(topmark(q) + _bands(PILLAR_LOW, cols, f"bc{q}", 9, 19) + _pos())
        board = "M9 10 L15 10 L15 17 L9 17 Z"
        out[f"marine-bcn-car-{q}"] = svg(POLE + topmark(q) + _bands(board, cols, f"nc{q}", 10, 17) + _pos())
    stripes = "".join(f'<rect x="{7.5 + i * 2.25:.2f}" y="9" width="2.25" height="10" fill="{c}"/>'
                      for i, c in enumerate([RED, WHT, RED, WHT]))
    out["marine-boy-saw"] = svg(topmark("redball", 3.5) + f'<defs><clipPath id="saw"><path d="{PILLAR_LOW}"/>'
                                f'</clipPath></defs><g clip-path="url(#saw)">{stripes}</g>'
                                f'<path d="{PILLAR_LOW}" fill="none" stroke="{INK}" stroke-width="1"/>' + _pos())
    out["marine-boy-isd"] = svg(topmark("balls", 1.5) + _bands(PILLAR_LOW, [BLK, RED, BLK], "isd", 9, 19) + _pos())
    out["marine-bcn-isd"] = svg(POLE + topmark("balls", 2) + _bands("M9 10 L15 10 L15 17 L9 17 Z",
                                                                     [BLK, RED, BLK], "bisd", 10, 17) + _pos())
    out["marine-boy-spp"] = svg(topmark("x", 3.5) + _bands(PILLAR_LOW, [YEL], "spp", 9, 19) + _pos())
    out["marine-bcn-spp"] = svg(POLE + f'<path d="M12 6 L16.5 11 L12 16 L7.5 11 Z" fill="{WHT}" stroke="{INK}" '
                                f'stroke-width="1"/><path d="M12 8 L14.5 11 L12 14 L9.5 11 Z" fill="#f08a00"/>'
                                + _pos())
    out["marine-boy-other"] = svg(_bands(SHAPES["pillar"], ["#9a9a9a"], "oth") + _pos())
    # US daybeacons: red triangle (starboard), green square (port), junction boards banded
    tri = "M12 4 L18.5 15 L5.5 15 Z"
    sq = "M6.5 5 L17.5 5 L17.5 15 L6.5 15 Z"
    out["marine-bcn-red"] = svg(POLE + _bands(tri, [RED], "br", 4, 15) + _pos())
    out["marine-bcn-green"] = svg(POLE + _bands(sq, [GREEN], "bg", 5, 15) + _pos())
    out["marine-bcn-rg"] = svg(POLE + _bands(tri, [RED, GREEN, RED], "brg", 4, 15) + _pos())
    out["marine-bcn-gr"] = svg(POLE + _bands(sq, [GREEN, RED, GREEN], "bgr", 5, 15) + _pos())
    out["marine-bcn-other"] = svg(POLE + f'<rect x="8" y="6" width="8" height="8" fill="#9a9a9a" stroke="{INK}"/>'
                                  + _pos())
    # light flares (S-52 LIGHTS: teardrop from the position, 45 degrees), anchor at bottom-left
    for name, col in (("red", RED), ("green", GREEN), ("white", YEL), ("magenta", MAG)):
        out[f"marine-light-{name}"] = svg(
            f'<path d="M3 21 C 6 14, 12 8, 17 5 C 20 4, 21 7, 19 9 C 15 13, 9 17, 3 21 Z" fill="{col}" '
            f'stroke="{INK}" stroke-width="0.8"/>')
    # hazards (dotted circle = isolated danger)
    dotted = f'<circle cx="12" cy="12" r="9.5" fill="#ffffff" fill-opacity="0.35" stroke="{INK}" ' \
             f'stroke-width="1.2" stroke-dasharray="1.6 1.6"/>'
    plus = f'<path d="M12 6 L12 18 M6 12 L18 12" stroke="{INK}" stroke-width="1.6"/>'
    out["marine-rock-submerged"] = svg(dotted + plus)
    # a rock of another map, not surveyed (0057): the same sign in the inferred features' orange (sdb.style INK)
    out["marine-rock-unverified"] = svg((dotted + plus).replace(INK, UNVERIFIED))
    out["marine-rock-awash"] = svg(dotted + plus + "".join(
        f'<circle cx="{x}" cy="{y}" r="1.1" fill="{INK}"/>' for x, y in ((8, 8), (16, 8), (8, 16), (16, 16))))
    out["marine-rock-covers"] = svg(dotted + f'<path d="M12 6 L12 18 M6.8 9 L17.2 15 M6.8 15 L17.2 9" '
                                             f'stroke="{INK}" stroke-width="1.5"/>')
    wreck = f'<path d="M4 12 L20 12 M9 8.5 L9 15.5 M12 7.5 L12 16.5 M15 8.5 L15 15.5" stroke="{INK}" ' \
            f'stroke-width="1.5"/>'
    out["marine-wreck-dangerous"] = svg(f'<ellipse cx="12" cy="12" rx="10.5" ry="7.5" fill="#ffffff" '
                                        f'fill-opacity="0.35" stroke="{INK}" stroke-width="1.2" '
                                        f'stroke-dasharray="1.6 1.6"/>' + wreck)
    out["marine-wreck-nondangerous"] = svg(wreck)
    out["marine-wreck-showing"] = svg(f'<path d="M3 13 L21 13 L18 17 L6 17 Z" fill="{INK}"/>'
                                      f'<path d="M10 13 L10 7 M14 13 L15 9" stroke="{INK}" stroke-width="1.4"/>')
    out["marine-obstruction"] = svg(dotted + f'<circle cx="12" cy="12" r="2" fill="{INK}"/>')
    out["marine-obstruction-snag"] = svg(dotted + f'<path d="M12 17 L12 10 M12 12 L8.5 7.5 M12 11 L15.5 7" '
                                                  f'stroke="{INK}" stroke-width="1.5"/>')
    out["marine-piling"] = svg(f'<circle cx="6" cy="6" r="2.6" fill="none" stroke="{INK}" stroke-width="1.4"/>',
                               12, 12)
    # overscale hatch pattern (16 px tile)
    out["marine-overscale"] = svg('<path d="M-4 4 L4 -4 M0 16 L16 0 M12 20 L20 12" stroke="#7a5c8f" '
                                  'stroke-width="1"/>', 16, 16)
    out["marine-overscale-night"] = svg('<path d="M-4 4 L4 -4 M0 16 L16 0 M12 20 L20 12" stroke="#6b5a78" '
                                        'stroke-width="1"/>', 16, 16)
    return out


def write_icons(d: Path = ICON_DIR) -> list[Path]:
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for name, body in icons().items():
        p = d / f"{name}.svg"
        p.write_text(body, encoding="utf-8")
        out.append(p)
    return out


if __name__ == "__main__":
    print(len(write_icons()), "icons in", ICON_DIR)
