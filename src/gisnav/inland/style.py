"""Generator for src/gisnav/style/fragments/inland.json (docs/pack-format.md section 3).

The fragment is committed; `python -m gisnav.inland.style` rewrites it and tests/test_inland.py checks that the
committed file equals fragment(), so the depth-band edges and colours always come from config/depth_bands.yaml.

Rules: charted water is not filled here (the ENC depth areas own it); surveyed water gets the depth bands where a
feature has depth_ft and a plain water fill otherwise (lake-bathy draws its depth areas over it); uncharted water
gets a "no depth data" hatch so blank never reads as deep. Hazards ignore placement and have no maxzoom.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config

FRAGMENT = Path(__file__).resolve().parents[1] / "style" / "fragments" / "inland.json"
SRC = "inland-water"
FONT = ["Open Sans Regular"]
FONT_I = ["Open Sans Italic"]
FONT_B = ["Open Sans Semibold"]

# Water colours from the USGS US Topo hydrography specification (stream line 137,172,224; area fill 174,203,248;
# label 101,137,191, halo 240,240,240). Depth-shaded lakes keep the depth bands.
DAY = {"water": "#aecbf8", "shore": "#89ace0", "river": "#89ace0", "stream": "#89ace0", "canal": "#89ace0",
       "route": "#7a4fa3", "label_water": "#4f76b0", "halo": "#f0f0f0", "text": "#20303f",
       "manatee": "#e08a1e", "closed": "#c62828", "park": "#7a4fa3", "restricted": "#d4a017",
       "bridge_text": "#5a1f00", "hazard": "#c62828"}
NIGHT = {"water": "#14222f", "shore": "#3a5670", "river": "#2c4a66", "stream": "#28425b", "canal": "#2f5575",
         "route": "#6b4a8a", "label_water": "#7f9fbf", "halo": "#0b1117", "text": "#9fb0bf",
         "manatee": "#8a5a1a", "closed": "#8a2020", "park": "#5a3f73", "restricted": "#7f6a1a",
         "bridge_text": "#c9a080", "hazard": "#b03030"}

ACCESS_ICONS = ["match", ["get", "class"], "boat_ramp", "inland-ramp", "marina", "inland-marina", "fuel",
                "inland-fuel", "put_in", "inland-putin", "take_out", "inland-takeout", "portage", "inland-portage",
                "dock", "inland-dock", "mooring", "inland-dock", "boat_access", "inland-ramp", "inland-access"]
STRUCT_ICONS = ["match", ["get", "class"], "lowhead_dam", "inland-lowhead", "dam", "inland-dam", "lock",
                "inland-lock", "gate", "inland-gate", "spillway", "inland-dam", "pump", "inland-pump",
                "culvert", "inland-culvert", "inland-structure"]
HAZARD_ICONS = ["match", ["get", "class"], "rapids", "inland-rapids", "waterfall", "inland-waterfall",
                "diversion", "inland-diversion", "inland-hazard"]


def meta(order: int, group: str, display: str) -> dict:
    return {"gisnav:order": order, "gisnav:group": group, "gisnav:display": display}


def depth_fill(pal: str, fallback: str) -> list:
    b = config.depth_bands()
    edges, cols = b["edges_ft"], b[pal]
    expr: list = ["step", ["to-number", ["get", "depth_ft"]], cols[0]]
    for e, c in zip(edges[1:], cols[1:]):
        expr += [e, c]
    return ["case", ["has", "depth_ft"], expr, fallback]


def fragment() -> dict:
    c = DAY
    layers = [
        # 100: base water fill under everything; surveyed lakes are overdrawn by lake-bathy depth areas.
        {"id": "inland-water-base", "type": "fill", "source": SRC, "source-layer": "water",
         "filter": ["!=", ["get", "water_class"], "charted"],
         "paint": {"fill-color": depth_fill("day", c["water"]), "fill-antialias": True},
         "metadata": meta(100, "inland", "base")},
        # 500: inland water band
        {"id": "inland-water-nodata", "type": "fill", "source": SRC, "source-layer": "water",
         "filter": ["==", ["get", "water_class"], "uncharted"],
         "paint": {"fill-pattern": "inland-hatch", "fill-opacity": 0.55},
         "metadata": {**meta(500, "inland", "base"),
                      "gisnav:legend": "No depth data (shape only). Blank is not deep."}},
        {"id": "inland-water-outline", "type": "line", "source": SRC, "source-layer": "water", "minzoom": 9,
         "filter": ["!=", ["get", "water_class"], "charted"],
         "paint": {"line-color": c["shore"], "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.3, 14, 1]},
         "metadata": meta(500, "inland", "base")},
        {"id": "inland-zones-fill", "type": "fill", "source": SRC, "source-layer": "zones",
         "paint": {"fill-color": ["match", ["get", "class"], "manatee", c["manatee"], "closed", c["closed"],
                                  "park_zone", ["match", ["get", "subclass"], "closed", c["closed"], c["park"]],
                                  c["restricted"]],
                   "fill-opacity": 0.12},
         "metadata": meta(500, "inland-zones", "standard")},
        {"id": "inland-zones-line", "type": "line", "source": SRC, "source-layer": "zones",
         "paint": {"line-color": ["match", ["get", "class"], "manatee", c["manatee"], "closed", c["closed"],
                                  "park_zone", ["match", ["get", "subclass"], "closed", c["closed"], c["park"]],
                                  c["restricted"]],
                   "line-width": 1.2, "line-dasharray": [3, 2]},
         "metadata": meta(500, "inland-zones", "standard")},
        {"id": "inland-waterway-minor", "type": "line", "source": SRC, "source-layer": "waterway",
         "filter": ["all", ["match", ["get", "class"], ["stream", "drain", "ditch", "artificial_path"], True, False],
                    ["match", ["get", "flow"], ["intermittent", "ephemeral"], False, True]],
         "paint": {"line-color": c["stream"],
                   "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.4, 14, 1.2]},
         "metadata": meta(500, "inland", "full")},
        {"id": "inland-waterway-intermittent", "type": "line", "source": SRC, "source-layer": "waterway",
         "filter": ["all", ["==", ["get", "class"], "stream"],
                    ["match", ["get", "flow"], ["intermittent", "ephemeral"], True, False]],
         "paint": {"line-color": c["stream"], "line-dasharray": [3, 2],
                   "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.4, 14, 1]},
         "metadata": meta(500, "inland", "full")},
        {"id": "inland-waterway-major", "type": "line", "source": SRC, "source-layer": "waterway",
         "filter": ["match", ["get", "class"], ["river", "canal", "tidal_channel", "fairway"], True, False],
         "layout": {"line-cap": "round", "line-join": "round"},
         "paint": {"line-color": ["match", ["get", "class"], "canal", c["canal"], c["river"]],
                   "line-width": ["interpolate", ["linear"], ["zoom"], 7, 0.6, 10, 1.2, 14, 2.5]},
         "metadata": meta(500, "inland", "base")},
        {"id": "inland-paddle-route", "type": "line", "source": SRC, "source-layer": "waterway",
         "filter": ["==", ["get", "class"], "paddle_route"],
         "paint": {"line-color": c["route"], "line-width": 1.6, "line-dasharray": [2, 2], "line-opacity": 0.8},
         "metadata": meta(500, "inland-access", "standard")},
        # 900: hazards (never hidden by zoom or collisions)
        {"id": "inland-hazards-line", "type": "line", "source": SRC, "source-layer": "hazards",
         "filter": ["==", ["geometry-type"], "LineString"],
         "paint": {"line-color": c["hazard"], "line-width": 3, "line-opacity": 0.8},
         "metadata": meta(900, "inland-hazards", "base")},
        {"id": "inland-hazards", "type": "symbol", "source": SRC, "source-layer": "hazards",
         "layout": {"icon-image": HAZARD_ICONS, "icon-size": ["interpolate", ["linear"], ["zoom"], 6, 0.6, 12, 1],
                    "icon-allow-overlap": True, "icon-ignore-placement": True,
                    "text-field": ["step", ["zoom"], "", 12, ["coalesce", ["get", "name"], ["get", "class"]]],
                    "text-font": FONT_I, "text-size": 11, "text-offset": [0, 1.3], "text-anchor": "top",
                    "text-optional": True},
         "paint": {"text-color": c["hazard"], "text-halo-color": c["halo"], "text-halo-width": 1.2},
         "metadata": meta(900, "inland-hazards", "base")},
        {"id": "inland-structures-hazard", "type": "symbol", "source": SRC, "source-layer": "structures",
         "filter": ["==", ["to-number", ["get", "hazard"]], 1],
         "layout": {"icon-image": STRUCT_ICONS, "icon-size": ["interpolate", ["linear"], ["zoom"], 6, 0.6, 12, 1],
                    "icon-allow-overlap": True, "icon-ignore-placement": True,
                    "text-field": ["step", ["zoom"], "", 12, ["coalesce", ["get", "name"], ""]],
                    "text-font": FONT_I, "text-size": 11, "text-offset": [0, 1.3], "text-anchor": "top",
                    "text-optional": True},
         "paint": {"text-color": c["hazard"], "text-halo-color": c["halo"], "text-halo-width": 1.2},
         "metadata": meta(900, "inland-hazards", "base")},
        # 1000: labels and POIs
        {"id": "inland-water-label", "type": "symbol", "source": SRC, "source-layer": "water", "minzoom": 9,
         "filter": ["all", ["has", "name"], ["!=", ["get", "water_class"], "charted"]],
         "layout": {"text-field": ["get", "name"], "text-font": FONT_I, "text-size": 12,
                    "symbol-placement": "point", "text-max-width": 8},
         "paint": {"text-color": c["label_water"], "text-halo-color": c["halo"], "text-halo-width": 1.2},
         "metadata": meta(1000, "inland", "standard")},
        {"id": "inland-waterway-label", "type": "symbol", "source": SRC, "source-layer": "waterway", "minzoom": 10,
         "filter": ["all", ["has", "name"], ["!=", ["get", "class"], "paddle_route"]],
         "layout": {"text-field": ["get", "name"], "text-font": FONT_I, "text-size": 11,
                    "symbol-placement": "line", "symbol-spacing": 400},
         "paint": {"text-color": c["label_water"], "text-halo-color": c["halo"], "text-halo-width": 1.2},
         "metadata": meta(1000, "inland", "standard")},
        # ENC bridges are drawn and labelled by the marine layer; here only non-ENC bridges (no double drawing).
        {"id": "inland-bridges", "type": "symbol", "source": SRC, "source-layer": "bridges",
         "filter": ["!=", ["get", "src"], "noaa-enc"],
         "layout": {"icon-image": "inland-bridge", "icon-size": 0.8, "icon-allow-overlap": True,
                    # "zoom" may only appear in a top-level step/interpolate, so the step wraps the case.
                    "text-field": ["step", ["zoom"],
                                   ["case", ["has", "clearance_ft"],
                                    ["concat", ["to-string", ["get", "clearance_ft"]], " ft"], ""],
                                   14,
                                   ["case", ["has", "clearance_ft"],
                                    ["concat", ["to-string", ["get", "clearance_ft"]], " ft"], "clr ?"]],
                    "text-font": FONT_B, "text-size": 11, "text-offset": [0, 1.1], "text-anchor": "top",
                    "text-allow-overlap": False, "text-optional": True},
         "paint": {"text-color": c["bridge_text"], "text-halo-color": c["halo"], "text-halo-width": 1.4},
         "metadata": {**meta(1000, "inland-bridges", "base"),
                      "gisnav:legend": "Vertical clearance in feet (ENC VERCLR/VERCCL or OSM seamark tags)"}},
        {"id": "inland-structures", "type": "symbol", "source": SRC, "source-layer": "structures",
         "filter": ["!=", ["to-number", ["get", "hazard"]], 1],
         "layout": {"icon-image": STRUCT_ICONS, "icon-size": 0.8,
                    "text-field": ["step", ["zoom"], "", 13, ["coalesce", ["get", "name"], ""]],
                    "text-font": FONT, "text-size": 10, "text-offset": [0, 1.2], "text-anchor": "top",
                    "text-optional": True},
         "paint": {"text-color": c["text"], "text-halo-color": c["halo"], "text-halo-width": 1},
         "metadata": meta(1000, "inland-structures", "standard")},
        {"id": "inland-access", "type": "symbol", "source": SRC, "source-layer": "access",
         "layout": {"icon-image": ACCESS_ICONS, "icon-size": 0.9,
                    "text-field": ["step", ["zoom"], "", 13, ["coalesce", ["get", "name"], ""]],
                    "text-font": FONT, "text-size": 10, "text-offset": [0, 1.2], "text-anchor": "top",
                    "text-optional": True},
         "paint": {"text-color": c["text"], "text-halo-color": c["halo"], "text-halo-width": 1},
         "metadata": meta(1000, "inland-access", "standard")},
        {"id": "inland-gauges", "type": "symbol", "source": SRC, "source-layer": "gauges",
         "layout": {"icon-image": "inland-gauge", "icon-size": 0.8,
                    "text-field": ["step", ["zoom"], "", 13, ["get", "site_no"]],
                    "text-font": FONT, "text-size": 9, "text-offset": [0, 1.1], "text-anchor": "top",
                    "text-optional": True},
         "paint": {"text-color": c["text"], "text-halo-color": c["halo"], "text-halo-width": 1},
         "metadata": meta(1000, "inland-gauges", "full")},
    ]
    n = NIGHT
    night = {
        "inland-water-base": {"fill-color": depth_fill("night", n["water"])},
        "inland-water-nodata": {"fill-pattern": "inland-hatch-night", "fill-opacity": 0.6},
        "inland-water-outline": {"line-color": n["shore"]},
        "inland-zones-fill": {"fill-opacity": 0.1},
        "inland-zones-line": {"line-color": ["match", ["get", "class"], "manatee", n["manatee"], "closed",
                                             n["closed"], "park_zone", ["match", ["get", "subclass"], "closed",
                                                                        n["closed"], n["park"]], n["restricted"]]},
        "inland-waterway-minor": {"line-color": n["stream"]},
        "inland-waterway-intermittent": {"line-color": n["stream"]},
        "inland-waterway-major": {"line-color": ["match", ["get", "class"], "canal", n["canal"], n["river"]]},
        "inland-paddle-route": {"line-color": n["route"]},
        "inland-hazards-line": {"line-color": n["hazard"]},
        "inland-hazards": {"text-color": n["hazard"], "text-halo-color": n["halo"]},
        "inland-structures-hazard": {"text-color": n["hazard"], "text-halo-color": n["halo"]},
        "inland-water-label": {"text-color": n["label_water"], "text-halo-color": n["halo"]},
        "inland-waterway-label": {"text-color": n["label_water"], "text-halo-color": n["halo"]},
        "inland-bridges": {"text-color": n["bridge_text"], "text-halo-color": n["halo"]},
        "inland-structures": {"text-color": n["text"], "text-halo-color": n["halo"]},
        "inland-access": {"text-color": n["text"], "text-halo-color": n["halo"]},
        "inland-gauges": {"text-color": n["text"], "text-halo-color": n["halo"]},
    }
    # zones fill colour in night: same hues dimmed through opacity; icon colours come from the night sprite set
    return {"group": "inland",
            "sources": {SRC: {"type": "vector", "url": "pmtiles://{PACK}/tiles/inland-water.pmtiles",
                              "attribution": "USGS NHD, USGS NWIS, NOAA ENC, SFWMD, FWC, NPS, USFS, WGFD, IDFG, "
                                             "USACE, (c) OpenStreetMap contributors."}},
            "layers": layers, "night": night}


# Short credit per source doc id, in the order the credit line lists them. The fragment's line names every source of
# every region; assemble replaces it with attribution(region) so a pack credits only the sources configured for it.
CREDIT = {"usgs-nhd": "USGS NHD", "usgs-nwis": "USGS NWIS", "noaa-enc": "NOAA ENC", "sfwmd-gis": "SFWMD",
          "fwc-boating": "FWC", "nps-arcgis": "NPS", "usfs-edw": "USFS", "wgfd-access": "WGFD", "idfg-access": "IDFG",
          "usace-ehydro": "USACE", "geofabrik-osm": "(c) OpenStreetMap contributors"}


def attribution(region_id: str) -> str:
    """Credit line for one region: the inland.yaml sources whose regions list names it (by id, as the build selects
    them). Config sources rather than the manifest's feature sources, because some sources only classify the water
    (SF: USACE eHydro surveys) and never appear as a feature's src."""
    docs = {s.get("doc", k) for k, s in config.sources().items() if region_id in s.get("regions", [])}
    names = [CREDIT[d] for d in CREDIT if d in docs] + sorted(d for d in docs if d not in CREDIT)
    return ", ".join(names) + "."


def write() -> Path:
    FRAGMENT.parent.mkdir(parents=True, exist_ok=True)
    FRAGMENT.write_text(json.dumps(fragment(), indent=1) + "\n", encoding="utf-8")
    return FRAGMENT


if __name__ == "__main__":
    print(write())
