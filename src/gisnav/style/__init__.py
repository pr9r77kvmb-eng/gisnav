"""Compose MapLibre styles from per-group fragments (docs/pack-format.md section 3)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

FRAGMENTS = Path(__file__).parent / "fragments"
PRESETS = Path(__file__).resolve().parents[1] / "config" / "presets.yaml"


def presets(groups_present: set[str]) -> list[dict]:
    """Layer presets for a style with these groups (config/presets.yaml): [{id, name, groups}], groups in the
    pack only, presets whose `requires` groups are all absent left out."""
    import yaml
    out = []
    for p in yaml.safe_load(PRESETS.read_text(encoding="utf-8"))["presets"]:
        if any(g in groups_present for g in p["requires"]):
            out.append({"id": p["id"], "name": p["name"], "groups": [g for g in p["groups"] if g in groups_present]})
    return out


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
    bg = {"day": "#fbfaf6", "night": "#101418"}[palette]
    style = {
        "version": 8, "name": f"{name} ({palette})",
        "metadata": {"gisnav:palette": palette},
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
    style["metadata"]["gisnav:presets"] = presets({l["metadata"].get("gisnav:group", "other") for l in style["layers"]})
    return style


def write(style: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(style, indent=1), encoding="utf-8")
