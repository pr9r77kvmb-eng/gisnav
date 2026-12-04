"""Symbol glossary for the web viewer: one page, the same for every pack (owner, 2026-12-04).

Run: python -m gisnav.glossary   (writes src/gisnav/viewer/glossary.json; the output is committed and cached by the
viewer's service worker). The labels are in src/gisnav/config/glossary.yaml; colours, dashes and widths come from the
day layers of src/gisnav/style/fragments/*.json, the depth bands from config/depth_bands.yaml and the icons from
src/gisnav/style/icons/*.svg, so the page draws each symbol as the map does. tests/test_glossary.py keeps the output
current and checks that every icon and every gisnav:legend appears.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SPEC = HERE / "config" / "glossary.yaml"
BANDS = HERE / "config" / "depth_bands.yaml"
FRAGMENTS = HERE / "style" / "fragments"
ICONS = HERE / "style" / "icons"
OUT = HERE / "viewer" / "glossary.json"


def fragment_layers() -> dict[str, dict]:
    out = {}
    for f in sorted(FRAGMENTS.glob("*.json")):
        for lyr in json.loads(f.read_text(encoding="utf-8"))["layers"]:
            out[lyr["id"]] = lyr
    return out


def icon_names() -> list[str]:
    """Day icons (the -night variants are the same symbols in night colours)."""
    return sorted(p.stem for p in ICONS.glob("*.svg") if not p.stem.endswith("-night"))


def _svg(name: str) -> str:
    p = ICONS / f"{name}.svg"
    if not p.exists():
        raise ValueError(f"glossary: no icon {name} in {ICONS}")
    return re.sub(r"<\?xml[^>]*>\s*", "", p.read_text(encoding="utf-8")).strip()


def _contains(expr, want) -> bool:
    """`want` (a colour, case-insensitive, or a dash list) appears anywhere in the paint expression."""
    if isinstance(want, str) and isinstance(expr, str):
        return expr.lower() == want.lower()
    if isinstance(want, list) and expr == want:
        return True
    if isinstance(expr, list):
        return any(_contains(x, want) for x in expr)
    if isinstance(expr, dict):
        return any(_contains(x, want) for x in expr.values())
    return False


def _number(v, at_zoom=14.0, default=None):
    """A literal number, or the value of an interpolate expression at the stop nearest `at_zoom`."""
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, list) and v and v[0] == "interpolate":
        stops = [(v[i], v[i + 1]) for i in range(3, len(v) - 1, 2)]
        nums = [(z, o) for z, o in stops if isinstance(o, (int, float))]
        if nums:
            return float(min(nums, key=lambda s: abs(s[0] - at_zoom))[1])
    return default


def _pick(lyr: dict, key: str, given, what: str):
    """The layer's literal paint value, or `given`, which must appear in that paint (so the page cannot drift)."""
    paint = lyr.get("paint", {})
    if given is not None:
        if key not in paint or not _contains(paint[key], given):
            raise ValueError(f"glossary: {what} {given!r} is not in {lyr['id']} {key}")
        return given
    v = paint.get(key)
    if isinstance(v, (str, list)) and (isinstance(v, str) or all(isinstance(x, (int, float)) for x in v)):
        return v
    if v is None:
        return None
    raise ValueError(f"glossary: {lyr['id']} {key} is an expression; give it in glossary.yaml")


def _layer(layers, lid):
    if lid not in layers:
        raise ValueError(f"glossary: no layer {lid} in the style fragments")
    return layers[lid]


def _entry(e: dict, layers: dict, icons: dict) -> list[dict]:
    def use(name):
        icons[name] = _svg(name)
        return name

    if e.get("depth_bands"):
        d = yaml.safe_load(BANDS.read_text(encoding="utf-8"))
        edges, cols = d["edges_ft"], d["day"]
        out = [{"label": "Dries at low water", "kind": "fill", "color": d["drying"]["day"]}]
        for i, (lo, c) in enumerate(zip(edges, cols)):
            hi = edges[i + 1] if i + 1 < len(edges) else None
            out.append({"label": f"Depth {lo}-{hi} ft" if hi is not None else f"Depth {lo} ft and deeper",
                        "kind": "fill", "color": c})
        return out
    if "legend" in e:
        leg = _layer(layers, e["legend"]).get("metadata", {}).get("gisnav:legend")
        if isinstance(leg, str) and leg.startswith("["):
            leg = json.loads(leg)
        items = [{"label": leg}] if isinstance(leg, str) else [x for x in (leg or []) if x.get("label")]
        if not items:
            raise ValueError(f"glossary: {e['legend']} has no gisnav:legend")
        out = []
        for it in items:
            o = {"label": it["label"], "kind": "fill", "color": it.get("color")}
            if e.get("pattern"):
                o["pattern"] = use(e["pattern"])
            if e.get("icon"):
                o = {"label": it["label"], "kind": "icon", "icons": [use(e["icon"])]}
            out.append(o)
        return out
    label = e["label"]
    if e.get("compass"):                                  # drawn by the viewer (compass.js roseSvg), as on the map
        return [{"label": label, "kind": "compass"}]
    if "icon" in e or "icons" in e:
        return [{"label": label, "kind": "icon", "icons": [use(n) for n in e.get("icons", [e.get("icon")])]}]
    if "pattern" in e:
        return [{"label": label, "kind": "fill", "color": "#ffffff", "pattern": use(e["pattern"])}]
    if "fill" in e:
        f = e["fill"] if isinstance(e["fill"], dict) else {"color": e["fill"]}
        o = {"label": label, "kind": "fill"}
        if "layer" in f:
            lyr = _layer(layers, f["layer"])
            o["color"] = _pick(lyr, "fill-color", f.get("color"), "colour")
            op = _number(lyr.get("paint", {}).get("fill-opacity"), at_zoom=20)
            if op is not None and op < 1:
                o["opacity"] = round(max(op, 0.3), 2)
        else:
            o["color"] = f["color"]
        if f.get("pattern"):
            o["pattern"] = use(f["pattern"])
        return [o]
    if "line" in e:
        ln = e["line"]
        o = {"label": label, "kind": "line"}
        if "layer" in ln:
            lyr = _layer(layers, ln["layer"])
            paint = lyr.get("paint", {})
            o["color"] = _pick(lyr, "line-color", ln.get("color"), "colour")
            dash = _pick(lyr, "line-dasharray", ln.get("dash"), "dash")
            width = _number(paint.get("line-width"), default=1.5)
            op = _number(paint.get("line-opacity"), at_zoom=20)
            if op is not None and op < 1:
                o["opacity"] = round(max(op, 0.35), 2)
        else:
            o["color"], dash, width = ln["color"], ln.get("dash"), ln.get("width", 2)
        o["width"] = round(min(max(ln.get("width", width), 1.0), 5.0), 2)
        if dash:
            o["dash"] = dash
        if ln.get("casing"):
            o["casing"] = ln["casing"]
        return [o]
    if "text" in e:
        t = e["text"]
        if "layer" not in t:                              # drawn by the viewer itself (the speed readout)
            o = {"label": label, "kind": "text", "sample": str(t["sample"]), "color": t["color"]}
            if t.get("halo"):
                o["halo"] = t["halo"]
            return [o]
        lyr = _layer(layers, t["layer"])
        o = {"label": label, "kind": "text", "sample": str(t["sample"]),
             "color": _pick(lyr, "text-color", t.get("color"), "colour")}
        halo = lyr.get("paint", {}).get("text-halo-color")
        if isinstance(halo, str):
            o["halo"] = halo
        return [o]
    raise ValueError(f"glossary: entry {e!r} has no sample")


def build() -> dict:
    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    layers, icons = fragment_layers(), {}
    for s in spec["sections"]:
        for e in s["entries"]:
            for lid in e.get("covers", []):
                _layer(layers, lid)
    sections = [{"title": s["title"], "entries": [o for e in s["entries"] for o in _entry(e, layers, icons)]}
                for s in spec["sections"]]
    return {"version": 1, "sections": sections, "icons": dict(sorted(icons.items()))}


def dumps(g: dict) -> str:
    return json.dumps(g, ensure_ascii=False, separators=(",", ":")) + "\n"


def main() -> None:
    g = build()
    OUT.write_text(dumps(g), encoding="utf-8", newline="\n")
    n = sum(len(s["entries"]) for s in g["sections"])
    print(f"{OUT}: {len(g['sections'])} sections, {n} entries, {len(g['icons'])} icons, "
          f"{OUT.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    main()
