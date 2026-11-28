"""Compose MapLibre styles from per-group fragments (docs/pack-format.md section 3)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

FRAGMENTS = Path(__file__).parent / "fragments"
NFN = "Not for navigation"


def load_fragments(groups: list[str] | None = None) -> list[dict]:
    out = []
    for f in sorted(FRAGMENTS.glob("*.json")):
        frag = json.loads(f.read_text(encoding="utf-8"))
        if groups is None or frag["group"] in groups:
            out.append(frag)
    return out


def compose(name: str, palette: str, available_sources: set[str], groups: list[str] | None = None,
            center: list[float] | None = None, zoom: float = 8) -> dict:
    """Merge fragments; keep only layers whose source is in available_sources; apply night overrides."""
    bg = {"day": "#f2efe6", "night": "#101418"}[palette]
    style = {
        "version": 8, "name": f"{name} ({palette}) - {NFN}",
        "metadata": {"gisnav:palette": palette, "gisnav:not_for_navigation": True},
        "glyphs": "{PACK}/assets/glyphs/{fontstack}/{range}.pbf",
        "sprite": "{PACK}/assets/sprites/sprite",
        "sources": {},
        "layers": [{"id": "background", "type": "background", "paint": {"background-color": bg},
                    "metadata": {"gisnav:order": 0, "gisnav:group": "base", "gisnav:display": "base"}}],
    }
    if center:
        style["center"], style["zoom"] = center, zoom
    layers = []
    for frag in load_fragments(groups):
        for sid, src in frag.get("sources", {}).items():
            if sid in available_sources:
                style["sources"][sid] = copy.deepcopy(src)
        night = frag.get("night", {})
        for lyr in frag.get("layers", []):
            if lyr.get("source") and lyr["source"] not in style["sources"]:
                continue
            lyr = copy.deepcopy(lyr)
            if palette == "night" and lyr["id"] in night:
                lyr.setdefault("paint", {}).update(night[lyr["id"]])
            layers.append((lyr.get("metadata", {}).get("gisnav:order", 500), len(layers), lyr))
    style["layers"] += [lyr for _, _, lyr in sorted(layers, key=lambda t: (t[0], t[1]))]
    return style


def write(style: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(style, indent=1), encoding="utf-8")
