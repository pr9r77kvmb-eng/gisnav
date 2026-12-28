"""Compose MapLibre styles from per-group fragments (docs/pack-format.md section 3)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

FRAGMENTS = Path(__file__).parent / "fragments"
# Retired groups, never drawn: Bottom type (owner, 2026-12-03: too busy, blocks the imagery; its data stays in the pack,
# bottom-hard ships for routing) and Data quality (CATZOC) (decision 0049 question D default: the orange inferred
# figures replace it; packs built before carry its layers and the viewer drops them).
RETIRED_GROUPS = {"Bottom type", "Data quality (CATZOC)"}
UNDRAWN_GROUPS = RETIRED_GROUPS
# A layer whose metadata has gisnav:inferred true is an inference, not a published figure (decision 0049): the viewer
# draws it only while "Inferred features" is on. compose() ships it hidden (visibility none) so a reader that
# knows nothing of the switch shows published data only.
INFERRED = "gisnav:inferred"
# Overlays that are not published map content go under the same switch (owner, 2026-12-07, Salish pack 0.1.8:
# "inferred features are not toggle able"; 0049: "this may apply to inferences we make on land packs too"): the slope
# shading is computed from the elevation model, the purple hatch marks a chart shown past its compilation scale, the
# grey hatch marks salt water with no chart in the pack. The data and the plain fills under them stay. Each carries
# gisnav:inferred-note, its line in the switch's callout (the viewer's SWITCHED_LAYERS applies the same to older packs;
# tests/test_salish_switches.py keeps the two equal).
INFERRED_NOTE = "gisnav:inferred-note"
SWITCHED_LAYERS = {
    "slope": "Slope shading (27 deg and steeper): computed from the elevation model",
    "marine-overscale": "Purple hatching: the chart is drawn larger than its scale",
    "coast-nochart-hatch": "Grey hatching: water with no chart in this pack",
}
# Open and closed roads (decision 0065): drawn only with the pack's land-use table; the viewer sets the filters by the day.
LANDUSE_GROUP = "land use"
# Whose land it is and what is closed for wildlife (decision 0066): drawn only with the pack's land-rules table.
LANDRULES_GROUP = "land rules"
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
            for lyr in frag.get("layers", []):
                if lyr["id"] in SWITCHED_LAYERS:
                    lyr.setdefault("metadata", {}).update({INFERRED: True, INFERRED_NOTE: SWITCHED_LAYERS[lyr["id"]]})
            out.append(frag)
    return out


def _part_no(pid: str, base: str) -> int | None:
    """imagery-lakes -> 0, imagery-lakes-2 -> 2 for base imagery-lakes; None if pid is not a part of base."""
    if pid == base:
        return 0
    rest = pid[len(base) + 1:] if pid.startswith(base + "-") else ""
    return int(rest) if rest.isdigit() else None


def _expand_parts(frag: dict, available) -> dict:
    """A fragment's `parts` sources may ship split into `<id>-1`, `<id>-2`, ... (layers over 1.9 GiB, decision 0017).
    Return the fragment with one source and one style layer per part present, zoom range and bounds from the manifest
    layer when `available` maps ids to manifest layers. Higher parts (higher zooms) draw on top."""
    bases = [b for b in frag.get("parts", []) if b in frag.get("sources", {})]
    if not bases:
        return frag
    frag = copy.deepcopy(frag)
    meta = available if isinstance(available, dict) else {}
    for base in bases:
        found = sorted((n, pid) for pid in available if (n := _part_no(pid, base)) is not None)
        tmpl = frag["sources"].pop(base)
        for n, pid in found:
            src = copy.deepcopy(tmpl)
            src["url"] = src["url"].replace(f"/{base}.pmtiles", f"/{pid}.pmtiles")
            m = meta.get(pid, {})
            for k in ("minzoom", "maxzoom", "bounds"):
                if k in m:
                    src[k] = m[k]
            frag["sources"][pid] = src
        layers = []
        for lyr in frag.get("layers", []):
            if lyr.get("source") != base:
                layers.append(lyr)
                continue
            for n, pid in found:
                ly = copy.deepcopy(lyr)
                ly["id"], ly["source"] = lyr["id"].replace(base, pid, 1), pid
                if len(found) > 1:
                    md = ly.setdefault("metadata", {})
                    md["gisnav:title"] = f"{md.get('gisnav:title', base)}, part {n} of {len(found)}"
                if lyr["id"] in frag.get("night", {}):
                    frag["night"][ly["id"]] = frag["night"][lyr["id"]]
                layers.append(ly)
        frag["layers"] = layers
    return frag


def _missing_source_layer(lyr: dict, available_sources) -> bool:
    """True when the manifest lists the source's vector_layers and this style layer's source-layer is not among
    them. Unknown (no vector_layers, or a dict-less call): False."""
    if not isinstance(available_sources, dict) or "source-layer" not in lyr:
        return False
    vl = (available_sources.get(lyr.get("source")) or {}).get("vector_layers")
    return vl is not None and lyr["source-layer"] not in vl


def _has_source_layer(lyr: dict, available_sources) -> bool:
    """True only when the manifest lists the source's vector_layers and this layer's source-layer is among them."""
    if not isinstance(available_sources, dict):
        return False
    vl = (available_sources.get(lyr.get("source")) or {}).get("vector_layers")
    return vl is not None and lyr.get("source-layer") in vl


def compose(name: str, palette: str, available_sources, groups: list[str] | None = None,
            center: list[float] | None = None, zoom: float = 8, landuse: dict | None = None,
            landrules: dict | None = None) -> dict:
    """Merge fragments; keep only layers whose source is in available_sources; apply night overrides.
    available_sources: the pack's layer ids, or a dict {id: manifest layer} (then split parts take their zoom range
    and bounds from the manifest). landuse: the pack's table of land.landuse (decision 0065); without it the "land use"
    layers are left out. landrules: the same for land.landrules (0066) and the "land rules" layers."""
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
    layers, overrides = [], []
    for frag in load_fragments(groups):
        if frag["group"] in UNDRAWN_GROUPS or frag["layers"] and all(
                l.get("metadata", {}).get("gisnav:group") in UNDRAWN_GROUPS for l in frag["layers"]):
            continue
        frag = _expand_parts(frag, available_sources)
        for sid, src in frag.get("sources", {}).items():
            if sid in available_sources:
                style["sources"][sid] = copy.deepcopy(src)
        if frag.get("overrides"):
            overrides.append((set(frag.get("sources", {})), frag["overrides"]))
        night = frag.get("night", {})
        for lyr in frag.get("layers", []):
            if lyr.get("source") and lyr["source"] not in style["sources"]:
                continue
            # A layer marked gisnav:only-with-source-layer draws only where the tiles carry its source-layer (coast
            # `nochart`, decision 0040): packs without it compose exactly as before.
            if lyr.get("metadata", {}).get("gisnav:only-with-source-layer") and not _has_source_layer(
                    lyr, available_sources):
                continue
            lyr = copy.deepcopy(lyr)
            if palette == "night" and lyr["id"] in night:
                lyr.setdefault("paint", {}).update(night[lyr["id"]])
            if lyr.get("metadata", {}).get(INFERRED):
                lyr.setdefault("layout", {})["visibility"] = "none"
            layers.append((lyr.get("metadata", {}).get("gisnav:order", 500), len(layers), lyr))
    _apply_overrides(layers, overrides, style["sources"])
    # A group none of whose layers can draw (its source-layers are all absent from the tiles) is left out, with
    # its presets: Bahamas land is OSM-only, so no ownership or boundaries. Groups with at least one drawable layer
    # keep every layer, so existing packs compose unchanged.
    grp = lambda lyr: lyr.get("metadata", {}).get("gisnav:group", "other")
    if landuse:
        style["metadata"]["gisnav:landuse"] = landuse
    else:
        layers = [t for t in layers if grp(t[2]) != LANDUSE_GROUP]
    if landrules:
        style["metadata"]["gisnav:landrules"] = landrules
    else:
        layers = [t for t in layers if grp(t[2]) != LANDRULES_GROUP]
    live = {grp(lyr) for _, _, lyr in layers if not _missing_source_layer(lyr, available_sources)}
    layers = [t for t in layers if grp(t[2]) in live]
    style["layers"] += [lyr for _, _, lyr in sorted(layers, key=lambda t: (t[0], t[1]))]
    style["metadata"]["gisnav:presets"] = presets({l["metadata"].get("gisnav:group", "other") for l in style["layers"]})
    return style


def _apply_overrides(layers: list, overrides: list, present: dict) -> None:
    """A fragment's `overrides` change other fragments' layers when one of its own sources is in the style:
    {layer id: null} removes the layer; {layer id: {key: value}} sets top-level keys (a `filter` is combined with
    the layer's own filter by "all"; `paint` and `layout` are merged). Used by the vegetation group to retire OSM
    forest, scrub and wetland fills where the pack has the vegetation layer (decision 0030)."""
    for srcs, ov in overrides:
        if not srcs & set(present):
            continue
        for i in range(len(layers) - 1, -1, -1):
            lyr = layers[i][2]
            if lyr["id"] not in ov:
                continue
            change = ov[lyr["id"]]
            if change is None:
                del layers[i]
                continue
            for k, v in change.items():
                if k == "filter" and "filter" in lyr:
                    lyr["filter"] = ["all", lyr["filter"], v]
                elif k in ("paint", "layout"):
                    lyr.setdefault(k, {}).update(v)
                else:
                    lyr[k] = v


def write(style: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(style, indent=1), encoding="utf-8")
