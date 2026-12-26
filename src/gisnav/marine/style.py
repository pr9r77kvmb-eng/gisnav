"""Generate src/gisnav/style/fragments/marine.json (S-52-inspired, simplified; owner marine style rules, Nov 2026).

Run: python -m gisnav.marine.style   (output is committed). Depth band edges and colours come from
src/gisnav/config/depth_bands.yaml; never edit them in the JSON.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import coralheads, deepcontours, maprocks
from . import bands, lightlist, osm

FRAGMENT = Path(__file__).resolve().parents[1] / "style" / "fragments" / "marine.json"
SRC = "marine"
OSM_SRC = "marine-osm"      # OSM wrecks, rocks and reefs (decision 0038; gisnav.marine.osm), own file and attribution
LIGHTS_SRC = lightlist.LAYER   # lights, beacons and buoys off the charts (decision 0057; gisnav.marine.lightlist)
DEEP_SRC, ROCKS_SRC = deepcontours.LAYER, maprocks.LAYER      # decision 0057
HEADS_SRC = coralheads.LAYER                                  # decision 0064
F_REG, F_SEMI, F_IT = ["Open Sans Regular"], ["Open Sans Semibold"], ["Open Sans Italic"]

DAY = {"land": "#efe4c4", "coast": "#4a4a3a", "contour": "#2f5680", "unsurveyed": "#d9d9d9", "dredged": "#cfe2f3",
       "magenta": "#c2188f", "text": "#1b2a3a", "halo": "#ffffff", "cable": "#c2188f", "slcons": "#3d3d3d",
       "bridge": "#5a5a5a", "sector_leg": "#333333", "route": "#555555"}
NIGHT = {"land": "#2b2a22", "coast": "#8f8a6a", "contour": "#6f93bd", "unsurveyed": "#303030", "dredged": "#20354e",
         "magenta": "#9c3f86", "text": "#a9b4bf", "halo": "#0c1014", "cable": "#9c3f86", "slcons": "#7a7a6a",
         "bridge": "#8a8a8a", "sector_leg": "#9a9a9a", "route": "#8a8a8a"}
# Published depths read better (decision 0049, owner direction 2026-12-03): darker, thicker contours with labels from
# z10 and closer together, larger soundings, day and night. Nothing published is hidden or changed. The Data quality
# (CATZOC) group is retired (owner question D default: the orange inferred figures replace it).
CONTOUR_WIDTH = ["interpolate", ["linear"], ["zoom"], 8, 0.7, 12, 1.1, 14, 1.5, 17, 2.0]
CONTOUR_LABEL_MINZOOM, CONTOUR_LABEL_SPACING = 10, 220
CONTOUR_LABEL_SIZE = ["interpolate", ["linear"], ["zoom"], 10, 11, 14, 12.5, 17, 14]
SOUNDING_SIZE = ["interpolate", ["linear"], ["zoom"], 9, 10.5, 12, 12, 14, 13.5, 17, 15]


def depth_fill(palette: str) -> list:
    d = bands.depth_config()
    edges, cols = d["edges_ft"], d[palette]
    assert len(cols) == len(edges), "depth_bands.yaml: one colour per band (edges define band starts)"
    step = ["step", ["coalesce", ["get", "drval1_ft"], 0], cols[0]]
    for e, c in zip(edges[1:], cols[1:]):
        step += [e, c]
    return ["case", ["<", ["coalesce", ["get", "drval1_ft"], 0], edges[0]], d["drying"][palette], step]


def meta(order: int, group: str, display: str) -> dict:
    return {"gisnav:order": order, "gisnav:group": group, "gisnav:display": display}


def lyr(id_, type_, src_layer, order, group, display, paint=None, layout=None, filter_=None, minzoom=None,
        source=SRC, maxzoom=None):
    out = {"id": f"marine-{id_}", "type": type_, "source": source, "source-layer": src_layer,
           "metadata": meta(order, group, display)}
    if minzoom is not None:
        out["minzoom"] = minzoom
    if maxzoom is not None:
        out["maxzoom"] = maxzoom
    if filter_ is not None:
        out["filter"] = filter_
    if layout:
        out["layout"] = layout
    out["paint"] = paint or {}
    return out


POLY = ["match", ["geometry-type"], ["Polygon", "MultiPolygon"], True, False]
LINE = ["match", ["geometry-type"], ["LineString", "MultiLineString"], True, False]
PT = ["match", ["geometry-type"], ["Point", "MultiPoint"], True, False]

ICON_SIZE = ["interpolate", ["linear"], ["zoom"], 6, 0.45, 10, 0.7, 14, 1.0, 17, 1.2]
# hazards are drawn at every zoom (owner rule), so they are small at overview zooms to keep the chart readable
HAZARD_SIZE = ["interpolate", ["linear"], ["zoom"], 6, 0.3, 9, 0.42, 11, 0.7, 14, 1.0, 17, 1.2]
# Aids and lights: smaller up to z11 so a marked channel reads as separate marks, not one band (owner, 2026-11-29,
# Phase 1 issue D3: Black Point Channel daybeacons merged at z11). From z12 the same sizes as ICON_SIZE.
AID_SIZE = ["interpolate", ["linear"], ["zoom"], 6, 0.35, 10, 0.5, 11, 0.55, 12, 0.775, 14, 1.0, 17, 1.2]


def icon_layout(extra=None, overlap=True):
    lay = {"icon-image": ["get", "icon"], "icon-size": ICON_SIZE, "icon-allow-overlap": overlap,
           "icon-ignore-placement": overlap}
    lay.update(extra or {})
    return lay


def overscale_opacity(maxz: int = 22) -> list:
    expr = ["step", ["zoom"], ["case", ["<=", ["coalesce", ["get", "ovz"], 99], 0], 0.4, 0]]
    for z in range(1, maxz + 1):
        expr += [z, ["case", ["<=", ["coalesce", ["get", "ovz"], 99], z], 0.4, 0]]
    return expr


def layers(p: dict, palette: str) -> list[dict]:
    text_paint = {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 1.2}
    L = [
        # 100 base fills
        lyr("depare", "fill", "depare", 100, "Depths", "base", {"fill-color": depth_fill(palette)}, filter_=POLY),
        lyr("drgare", "fill", "drgare", 101, "Depths", "base",
            {"fill-color": depth_fill(palette), "fill-outline-color": p["contour"]}, filter_=POLY),
        lyr("unsare", "fill", "unsare", 102, "Depths", "base", {"fill-color": p["unsurveyed"]}, filter_=POLY),
        lyr("lndare", "fill", "lndare", 103, "Chart land", "base", {"fill-color": p["land"]}, filter_=POLY),
        # 800 marine lines
        lyr("depcnt", "line", "depcnt", 800, "Depths", "base",
            {"line-color": p["contour"], "line-width": CONTOUR_WIDTH}),
        lyr("depcnt-label", "symbol", "depcnt", 1000, "Depths", "base",
            {"text-color": p["contour"] if palette == "night" else p["text"], "text-halo-color": p["halo"],
             "text-halo-width": 1.6},
            {"symbol-placement": "line", "text-field": ["to-string", ["get", "depth_ft"]], "text-font": F_SEMI,
             "text-size": CONTOUR_LABEL_SIZE, "symbol-spacing": CONTOUR_LABEL_SPACING},
            minzoom=CONTOUR_LABEL_MINZOOM),
        lyr("coalne", "line", "coalne", 801, "Chart land", "base", {"line-color": p["coast"], "line-width": 0.8}),
        lyr("lndare-line", "line", "lndare", 801, "Chart land", "base", {"line-color": p["coast"], "line-width": 0.8},
            filter_=LINE),
        lyr("slcons", "line", "slcons", 802, "Chart land", "standard",
            {"line-color": p["slcons"], "line-width": 1.2}, minzoom=11),
        lyr("resare", "line", "resare", 810, "Regulated areas", "standard",
            {"line-color": p["magenta"], "line-width": 1.1, "line-dasharray": [4, 2]}),
        lyr("ctnare", "line", "ctnare", 811, "Regulated areas", "full",
            {"line-color": p["magenta"], "line-width": 0.8, "line-dasharray": [1, 2]}),
        lyr("achare", "line", "achare", 812, "Regulated areas", "standard",
            {"line-color": p["magenta"], "line-width": 1.0, "line-dasharray": [3, 3]}),
        lyr("fairwy", "line", "fairwy", 815, "Routes", "standard",
            {"line-color": p["route"], "line-width": 0.8, "line-dasharray": [6, 3]}),
        lyr("dwrtcl", "line", "dwrtcl", 816, "Routes", "standard",
            {"line-color": p["route"], "line-width": 1.0, "line-dasharray": [8, 4]}),
        lyr("navlne", "line", "navlne", 817, "Routes", "standard", {"line-color": p["route"], "line-width": 0.9}),
        lyr("rectrc", "line", "rectrc", 818, "Routes", "standard",
            {"line-color": p["route"], "line-width": 1.0, "line-dasharray": [10, 3]}),
        lyr("cblsub", "line", "cblsub", 820, "Cables and pipelines", "standard",
            {"line-color": p["cable"], "line-width": 1.0, "line-dasharray": [2, 1, 0.5, 1]}),
        lyr("cblohd", "line", "cblohd", 821, "Cables and pipelines", "standard",
            {"line-color": p["cable"], "line-width": 1.0, "line-dasharray": [6, 2]}),
        lyr("pipsol", "line", "pipsol", 822, "Cables and pipelines", "standard",
            {"line-color": p["cable"], "line-width": 1.2, "line-dasharray": [5, 1, 1, 1]}),
        lyr("bridge", "line", "bridge", 825, "Bridges", "standard",
            {"line-color": p["bridge"], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1, 15, 3]},
            filter_=["!", PT]),
        lyr("wrecks-area", "line", "wrecks", 830, "Hazards", "base",
            {"line-color": p["coast"], "line-width": 1, "line-dasharray": [1, 1.5]}, filter_=["!", PT]),
        lyr("obstrn-area", "line", "obstrn", 830, "Hazards", "base",
            {"line-color": p["coast"], "line-width": 1, "line-dasharray": [1, 1.5]}, filter_=["!", PT]),
        lyr("lights-sector-arc", "line", "lights_sectors", 840, "Lights", "standard",
            {"line-color": ["match", ["get", "colour"], "3", "#d4282b", "4", "#1f9a3c", "#f2c500"],
             "line-width": 3.5, "line-opacity": 0.85},
            filter_=["==", ["get", "kind"], "arc"], minzoom=12),
        lyr("lights-sector-leg", "line", "lights_sectors", 841, "Lights", "standard",
            {"line-color": p["sector_leg"], "line-width": 0.7, "line-dasharray": [4, 3]},
            filter_=["==", ["get", "kind"], "leg"], minzoom=12),
        # 900 points
        # soundings: shoaler first in placement (symbol-sort-key), drying heights in italics
        lyr("soundg", "symbol", "soundg", 900, "Depths", "base",
            {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 1.2},
            {"text-field": ["to-string", ["get", "depth_ft"]], "text-font": F_REG,
             "text-size": SOUNDING_SIZE,
             "symbol-sort-key": ["get", "depth_m"], "text-padding": 1, "text-allow-overlap": False},
            filter_=[">=", ["coalesce", ["get", "depth_ft"], 0], 0]),
        # drying heights sort ABOVE ordinary soundings: MapLibre places the top symbol layer first, so they win
        lyr("soundg-drying", "symbol", "soundg", 901, "Depths", "base",
            {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 1.2},
            {"text-field": ["to-string", ["abs", ["get", "depth_ft"]]], "text-font": F_IT,
             "text-size": SOUNDING_SIZE,
             "symbol-sort-key": ["get", "depth_m"], "text-padding": 1, "text-allow-overlap": False},
            filter_=["<", ["coalesce", ["get", "depth_ft"], 0], 0]),
        lyr("pilpnt", "symbol", "pilpnt", 905, "Hazards", "standard", {},
            {"icon-image": "marine-piling", "icon-size": ICON_SIZE, "icon-allow-overlap": True}, minzoom=12),
    ]
    for h in ("uwtroc", "obstrn", "wrecks"):
        # isolated dangers: every zoom, never hidden by placement (no maxzoom)
        L.append(lyr(h, "symbol", h, 910, "Hazards", "base", {}, icon_layout({"icon-size": HAZARD_SIZE}),
                     filter_=PT))
        L.append(lyr(f"{h}-label", "symbol", h, 1001, "Hazards", "base", text_paint,
                     {"text-field": ["coalesce", ["get", "label"], ""], "text-font": F_IT, "text-size": 10,
                      "text-offset": [0, 1.3], "text-optional": True}, filter_=PT, minzoom=12))
    L += osm_layers(p, text_paint) + list_layers(text_paint) + rock_layers(p, palette) + head_layers(p, palette) + deep_layers(p, palette)
    for b in ("bcnlat", "bcnspp", "bcncar", "bcnisd", "boylat", "boyspp", "boysaw", "boycar", "boyisd"):
        L.append(lyr(b, "symbol", b, 920, "Aids to navigation", "base", {},
                     icon_layout({"icon-anchor": "bottom", "icon-offset": [0, 3], "icon-size": AID_SIZE}), filter_=PT))
        L.append(lyr(f"{b}-label", "symbol", b, 1002, "Aids to navigation", "base", text_paint,
                     {"text-field": ["coalesce", ["get", "label"], ""], "text-font": F_REG, "text-size": 10,
                      "text-anchor": "left", "text-offset": [0.9, -0.6], "text-optional": True}, minzoom=13))
    L += [
        lyr("lights", "symbol", "lights", 930, "Lights", "base", {},
            icon_layout({"icon-anchor": "bottom-left", "icon-offset": [-2, 2], "icon-size": AID_SIZE}), filter_=PT),
        lyr("lights-label", "symbol", "lights", 1003, "Lights", "base", text_paint,
            {"text-field": ["get", "label"], "text-font": F_REG, "text-size": 10, "text-anchor": "left",
             "text-offset": [1.2, 0.4], "text-optional": True}, minzoom=11),
        # 1000 labels
        lyr("bridge-label", "symbol", "bridge", 1004, "Bridges", "standard", text_paint,
            {"text-field": ["coalesce", ["get", "label"], ""], "text-font": F_SEMI, "text-size": 10,
             "symbol-placement": "line-center"}, filter_=["all", LINE, ["has", "label"]], minzoom=12),
        lyr("seaare-label", "symbol", "seaare", 1005, "Chart labels", "full",
            {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 1, "text-opacity": 0.8},
            {"text-field": ["coalesce", ["get", "objnam"], ""], "text-font": F_IT, "text-size": 11}),
        lyr("resare-label", "symbol", "resare", 1006, "Regulated areas", "full", text_paint,
            {"text-field": ["coalesce", ["get", "objnam"], ""], "text-font": F_IT, "text-size": 9}, minzoom=12),
        # 1100 overlays
        lyr("overscale", "fill", "m_covr", 1100, "Overscale", "base",
            {"fill-pattern": "marine-overscale" if palette == "day" else "marine-overscale-night",
             "fill-opacity": overscale_opacity()}),
    ]
    return L


def osm_layers(p: dict, text_paint: dict) -> list[dict]:
    """OSM wrecks, rocks and reefs (source-layer osm_hazards): wrecks and rocks drawn like the ENC hazards (same
    icons, every zoom, never hidden); reefs as a dotted danger line, a dot below z11 and an italic name from z12."""
    osm = {"source": OSM_SRC}
    kind = lambda *k: ["match", ["get", "kind"], list(k), True, False]       # noqa: E731
    rep = ["==", ["coalesce", ["get", "rep"], 0], 1]
    return [
        lyr("osm-reef", "line", "osm_hazards", 831, "Hazards", "base",
            {"line-color": p["coast"], "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.6, 14, 1.2],
             "line-dasharray": [1, 1.5]}, filter_=["all", kind("reef"), ["!", PT]], **osm),
        lyr("osm-reef-dot", "circle", "osm_hazards", 831, "Hazards", "base",
            {"circle-color": p["coast"], "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, 0.8, 10, 1.6]},
            filter_=["all", kind("reef"), rep], maxzoom=11, **osm),
        lyr("osm-reef-point", "circle", "osm_hazards", 831, "Hazards", "base",
            {"circle-color": p["coast"], "circle-radius": 1.6},
            filter_=["all", kind("reef"), PT, ["!", rep]], **osm),
        lyr("osm-area", "line", "osm_hazards", 830, "Hazards", "base",
            {"line-color": p["coast"], "line-width": 1, "line-dasharray": [1, 1.5]},
            filter_=["all", kind("wreck", "rock"), ["!", PT]], **osm),
        # isolated dangers: every zoom, never hidden by placement (no maxzoom), as the ENC hazards
        lyr("osm-hazards", "symbol", "osm_hazards", 910, "Hazards", "base", {},
            icon_layout({"icon-size": HAZARD_SIZE}), filter_=["all", kind("wreck", "rock"), PT], **osm),
        lyr("osm-hazards-label", "symbol", "osm_hazards", 1001, "Hazards", "base", text_paint,
            {"text-field": ["coalesce", ["get", "label"], ""], "text-font": F_IT, "text-size": 10,
             "text-offset": [0, 1.3], "text-optional": True},
            filter_=["all", kind("wreck", "rock"), PT], minzoom=12, **osm),
        lyr("osm-reef-label", "symbol", "osm_hazards", 1001, "Hazards", "base", text_paint,
            {"text-field": ["coalesce", ["get", "name"], ""], "text-font": F_IT, "text-size": 10,
             "symbol-placement": "point", "text-optional": True},
            filter_=["all", kind("reef"), ["has", "name"], ["any", rep, PT]], minzoom=12, **osm),
    ]


def list_layers(text_paint: dict) -> list[dict]:
    """Lights, beacons and buoys the charts lack (source-layer lights_list), drawn like the ENC's. A light at the light
    list's own position, printed to 0.1 minute, carries the chart's "PA" (position approximate)."""
    src = {"source": LIGHTS_SRC}
    aid = lambda *k: ["match", ["get", "aid"], list(k), True, False]         # noqa: E731
    label = ["case", ["==", ["coalesce", ["get", "pa"], 0], 1], ["concat", ["coalesce", ["get", "label"], ""], " PA"],
             ["coalesce", ["get", "label"], ""]]
    sl = lightlist.SOURCE_LAYER
    return [
        lyr("list-aids", "symbol", sl, 920, "Aids to navigation", "base", {},
            icon_layout({"icon-anchor": "bottom", "icon-offset": [0, 3], "icon-size": AID_SIZE}),
            filter_=aid("beacon", "buoy"), **src),
        lyr("list-aids-label", "symbol", sl, 1002, "Aids to navigation", "base", text_paint,
            {"text-field": label, "text-font": F_REG, "text-size": 10, "text-anchor": "left", "text-offset": [0.9, -0.6],
             "text-optional": True}, filter_=aid("beacon", "buoy"), minzoom=13, **src),
        lyr("list-lights", "symbol", sl, 930, "Lights", "base", {},
            icon_layout({"icon-anchor": "bottom-left", "icon-offset": [-2, 2], "icon-size": AID_SIZE}),
            filter_=aid("light"), **src),
        lyr("list-lights-label", "symbol", sl, 1003, "Lights", "base", text_paint,
            {"text-field": label, "text-font": F_REG, "text-size": 10, "text-anchor": "left", "text-offset": [1.2, 0.4],
             "text-optional": True}, filter_=aid("light"), minzoom=11, **src),
    ]


INFERRED_INK = {"day": "#9a3d00", "night": "#ffad5c"}        # = gisnav.sdb.style.INK (tests/test_deepcontours.py)
PREDICTED_NOTE = "Dashed orange lines offshore: depth predicted from satellite gravity (GEBCO), not sounded"


def rock_layers(p: dict, palette: str) -> list[dict]:
    """Rocks of a military map that our depths do not show (gisnav.maprocks): always drawn, but in the inferred features'
    orange and labelled with a question mark and the year of the image, so none reads as a surveyed rock."""
    src = {"source": ROCKS_SRC}
    return [
        lyr("map-rocks", "symbol", maprocks.SOURCE_LAYER, 909, "Hazards", "base", {},
            {"icon-image": "marine-rock-unverified", "icon-size": HAZARD_SIZE, "icon-allow-overlap": True,
             "icon-ignore-placement": True}, **src),
        lyr("map-rocks-label", "symbol", maprocks.SOURCE_LAYER, 1000, "Hazards", "base",
            {"text-color": INFERRED_INK[palette], "text-halo-color": p["halo"], "text-halo-width": 1.2},
            {"text-field": ["concat", "rock? ", ["to-string", ["get", "year"]]], "text-font": F_IT, "text-size": 10,
             "text-offset": [0, 1.3], "text-optional": True}, minzoom=13, **src),
    ]


HEADS_NOTE = f"Orange rings on the banks: {coralheads.LEGEND[0].lower()}{coralheads.LEGEND[1:]}"


def head_layers(p: dict, palette: str) -> list[dict]:
    """Single coral heads seen in Sentinel-2 pictures (gisnav.coralheads, 0064): an inference, so in the inferred features' orange and
    under their switch. The ring grows with the head; a filled dot far out, where a ring would be a speck."""
    src = {"source": HEADS_SRC}
    # ground metres to screen pixels at 24.5 N: 2 ** zoom / 71,300 (tiles of 512 px); at least 3-5 px so that a small head still shows
    def r(z, least):
        return ["max", least, ["*", ["get", "radius_m"], 2 ** z / 71300]]
    out = [lyr("coral-heads", "circle", coralheads.SOURCE_LAYER, 878, "Hazards", "base",
               {"circle-radius": ["interpolate", ["exponential", 2], ["zoom"], 10, r(10, 1.2), 12, r(12, 2.5), 14, r(14, 4.5), 18, r(18, 7)],
                "circle-color": INFERRED_INK[palette], "circle-opacity": ["interpolate", ["linear"], ["zoom"], 11, 0.8, 13, 0.25],
                "circle-stroke-color": INFERRED_INK[palette], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 11, 0, 13, 1.4]},
               minzoom=10, **src),
           lyr("coral-heads-label", "symbol", coralheads.SOURCE_LAYER, 999, "Hazards", "base",
               {"text-color": INFERRED_INK[palette], "text-halo-color": p["halo"], "text-halo-width": 1.2},
               {"text-field": "head?", "text-font": F_IT, "text-size": 10, "text-offset": [0, 1.3], "text-optional": True}, minzoom=15, **src)]
    for x in out:
        x["metadata"].update({"gisnav:inferred": True, "gisnav:inferred-note": HEADS_NOTE})
    return out


def deep_layers(p: dict, palette: str) -> list[dict]:
    """Deep contours (gisnav.deepcontours), z4-10. Sounded: the chart contours' blue, thinner. Predicted: dashed, in the
    inferred features' orange, and only with the inferred switch on (0049)."""
    out = []
    for name, val, ink in (("deep", 0, p["contour"]), ("deep-predicted", 1, INFERRED_INK[palette])):
        flt = ["==", ["coalesce", ["get", "predicted"], 1], val]
        line = {"line-color": ink, "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 10, 0.9], "line-opacity": 0.75}
        if val:
            line["line-dasharray"] = [4, 3]
        two = [lyr(name, "line", deepcontours.SOURCE_LAYER, 795, "Depths", "base", line, filter_=flt, maxzoom=11, source=DEEP_SRC),
               lyr(f"{name}-label", "symbol", deepcontours.LABEL_LAYER, 998, "Depths", "base",
                   {"text-color": ink, "text-halo-color": p["halo"], "text-halo-width": 1.4},
                   {"text-field": ["concat", ["to-string", ["get", "depth_ft"]], " ft"], "text-font": F_REG, "text-size": 10,
                    "text-padding": 4}, filter_=flt, minzoom=7, maxzoom=11, source=DEEP_SRC)]
        if val:
            for x in two:
                x["metadata"].update({"gisnav:inferred": True, "gisnav:inferred-note": PREDICTED_NOTE})
        out += two
    return out


def fragment() -> dict:
    day = layers(DAY, "day")
    night_layers = {x["id"]: x for x in layers(NIGHT, "night")}
    night = {}
    for x in day:
        n = night_layers[x["id"]]["paint"]
        diff = {k: v for k, v in n.items() if x["paint"].get(k) != v}
        if x["type"] == "symbol" and "icon-image" in x.get("layout", {}):
            diff["icon-opacity"] = 0.7
        if diff:
            night[x["id"]] = diff
    return {
        "group": "marine",
        "description": "NOAA ENC S-57 chart, simplified S-52-inspired style.",
        "sources": {SRC: {"type": "vector", "url": "pmtiles://{PACK}/tiles/marine.pmtiles",
                          "attribution": "NOAA ENC (public domain)."},
                    OSM_SRC: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{OSM_SRC}.pmtiles",
                              "attribution": osm.ATTRIBUTION},
                    LIGHTS_SRC: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{LIGHTS_SRC}.pmtiles",
                                 "attribution": lightlist.ATTRIBUTION},
                    DEEP_SRC: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{DEEP_SRC}.pmtiles",
                               "attribution": deepcontours.ATTRIBUTION},
                    ROCKS_SRC: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{ROCKS_SRC}.pmtiles",
                                "attribution": maprocks.ATTRIBUTION},
                    HEADS_SRC: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{HEADS_SRC}.pmtiles",
                                "attribution": coralheads.ATTRIBUTION}},
        "layers": day,
        "night": night,
        "depth_bands_ft": bands.depth_config()["edges_ft"],
        "display_levels": {"base": "depths, hazards, aids, lights, chart land, overscale",
                           "standard": "+ regulated areas, routes, cables/pipelines, bridges, light sectors",
                           "full": "+ caution areas, sea-area names"},
    }


def write(path: Path = FRAGMENT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fragment(), indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write())
