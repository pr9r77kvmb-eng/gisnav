"""Generate src/gisnav/style/fragments/marine.json (S-52-inspired, simplified; owner marine style rules, Nov 2026).

Run: python -m gisnav.marine.style   (output is committed). Depth band edges and colours come from
src/gisnav/config/depth_bands.yaml; never edit them in the JSON.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import bands, osm

FRAGMENT = Path(__file__).resolve().parents[1] / "style" / "fragments" / "marine.json"
SRC = "marine"
OSM_SRC = "marine-osm"      # OSM wrecks, rocks and reefs (decision 0038; gisnav.marine.osm), own file and attribution
F_REG, F_SEMI, F_IT = ["Open Sans Regular"], ["Open Sans Semibold"], ["Open Sans Italic"]

DAY = {"land": "#efe4c4", "coast": "#4a4a3a", "contour": "#6f8fae", "unsurveyed": "#d9d9d9", "dredged": "#cfe2f3",
       "magenta": "#c2188f", "text": "#1b2a3a", "halo": "#ffffff", "cable": "#c2188f", "slcons": "#3d3d3d",
       "bridge": "#5a5a5a", "sector_leg": "#333333", "route": "#555555"}
NIGHT = {"land": "#2b2a22", "coast": "#8f8a6a", "contour": "#3e5878", "unsurveyed": "#303030", "dredged": "#20354e",
         "magenta": "#9c3f86", "text": "#a9b4bf", "halo": "#0c1014", "cable": "#9c3f86", "slcons": "#7a7a6a",
         "bridge": "#8a8a8a", "sector_leg": "#9a9a9a", "route": "#8a8a8a"}
# Depth confidence (decision 0049): Okabe-Ito blue / sky blue / orange, readable with every common colour-vision
# deficiency and in sun, and never red (red marks the shallow parts of a planned route). High = surveyed A1 / A2,
# medium = B, low = C, D, U and the wide chart bands (depth somewhere between DRVAL1 and DRVAL2).
CONF_HIGH, CONF_MED, CONF_LOW = "#0072B2", "#56B4E9", "#E69F00"
CATZOC = {1: CONF_HIGH, 2: CONF_HIGH, 3: CONF_MED, 4: CONF_LOW, 5: CONF_LOW, 6: CONF_LOW}   # A1 A2 B C D U
CATZOC_LABEL = {1: "A1 high", 2: "A2 high", 3: "B medium", 4: "C low", 5: "D low", 6: "U low"}
WIDE_BAND_M, WIDE_TOP_M = 3.0, 3.0      # same rule as gisnav.depthconf: DRVAL2 - DRVAL1 >= 3 m, 0 <= DRVAL1 < 3 m
WIDE = ["all", [">=", ["coalesce", ["get", "drval1_m"], -1], 0], ["<", ["get", "drval1_m"], WIDE_TOP_M],
        [">=", ["-", ["coalesce", ["get", "drval2_m"], 0], ["get", "drval1_m"]], WIDE_BAND_M]]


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
            {"line-color": p["contour"], "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.4, 14, 0.9]}),
        lyr("depcnt-label", "symbol", "depcnt", 1000, "Depths", "base", text_paint,
            {"symbol-placement": "line", "text-field": ["to-string", ["get", "depth_ft"]], "text-font": F_REG,
             "text-size": 10, "symbol-spacing": 350}, minzoom=12),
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
            {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 0.8},
            {"text-field": ["to-string", ["get", "depth_ft"]], "text-font": F_REG,
             "text-size": ["interpolate", ["linear"], ["zoom"], 9, 9, 14, 11],
             "symbol-sort-key": ["get", "depth_m"], "text-padding": 1, "text-allow-overlap": False},
            filter_=[">=", ["coalesce", ["get", "depth_ft"], 0], 0]),
        # drying heights sort ABOVE ordinary soundings: MapLibre places the top symbol layer first, so they win
        lyr("soundg-drying", "symbol", "soundg", 901, "Depths", "base",
            {"text-color": p["text"], "text-halo-color": p["halo"], "text-halo-width": 0.8},
            {"text-field": ["to-string", ["abs", ["get", "depth_ft"]]], "text-font": F_IT,
             "text-size": ["interpolate", ["linear"], ["zoom"], 9, 9, 14, 11],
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
    L += osm_layers(p, text_paint)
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
    catzoc = ["match", ["get", "catzoc"]]
    for k, c in CATZOC.items():
        catzoc += [k, c]
    catzoc.append("#888888")
    L += [
        lyr("m-qual", "fill", "m_qual", 1101, "Data quality (CATZOC)", "full",
            {"fill-color": catzoc, "fill-opacity": 0.35 if palette == "day" else 0.25},
            {"visibility": "none"}),
        lyr("m-qual-label", "symbol", "m_qual", 1102, "Data quality (CATZOC)", "full", text_paint,
            {"visibility": "none", "text-field": ["concat", "Survey ", ["match", ["get", "catzoc"],
                                                                         *[x for k, v in CATZOC_LABEL.items()
                                                                           for x in (k, v)], "?"]],
             "text-font": F_SEMI, "text-size": 11}),
        # wide chart bands: the depth is only known to lie in the band (the router reads its shoal limit)
        lyr("depare-wide", "line", "depare", 1103, "Data quality (CATZOC)", "full",
            {"line-color": CONF_LOW, "line-width": 2, "line-dasharray": [3, 2], "line-opacity": 0.9},
            {"visibility": "none"}, filter_=WIDE, minzoom=9),
        lyr("depare-wide-label", "symbol", "depare", 1104, "Data quality (CATZOC)", "full", text_paint,
            {"visibility": "none", "text-field": ["concat", "Chart band ", ["to-string", ["round", ["get", "drval1_ft"]]], "-",
                                                  ["to-string", ["round", ["get", "drval2_ft"]]],
                                                  " ft: depth inside not known"],
             "text-font": F_SEMI, "text-size": 11, "symbol-placement": "point", "text-max-width": 9},
            filter_=WIDE, minzoom=10),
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
                              "attribution": osm.ATTRIBUTION}},
        "layers": day,
        "night": night,
        "depth_bands_ft": bands.depth_config()["edges_ft"],
        "display_levels": {"base": "depths, hazards, aids, lights, chart land, overscale",
                           "standard": "+ regulated areas, routes, cables/pipelines, bridges, light sectors",
                           "full": "+ caution areas, sea-area names, CATZOC overlay (toggle, off by default)"},
    }


def write(path: Path = FRAGMENT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fragment(), indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write())
