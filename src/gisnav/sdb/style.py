"""Generate src/gisnav/style/fragments/sdb.json: the satellite-derived depth layer (decision 0032).

Run: python -m gisnav.sdb.style   (output is committed). Band edges are the chart's (config/depth_bands.yaml); the band
fills are an orange ramp (AREA_FILL), never the chart's blue (critique 2026-12-05 finding 6: at a glance blue bands read
as charted ones). The viewer applies the same day ramp to packs built before (depthinfo.js INFERRED_AREA_FILL).
Draw order: band fills above the chart's depth areas and under dredged areas, land and imagery; contours and spot
depths just under the chart's own.

Inferred features (decision 0049, owner direction 2026-12-03): every layer here carries metadata gisnav:inferred true,
so the viewer draws it only while "Inferred features" is on; its contours, contour labels and spot depths are
orange (a dark orange with a white halo by day, for sun; a lighter orange at night), so a figure in orange is always an
inference and a figure in the chart's ink is always published.

Two sources with the same source-layers: depth-sdb (20 m rasters, z10-13) and depth-sdb-hd (10 m rasters of the
priority tiles, z10-14; layer ids sdb-hd-*). HD draws above the base, which is cut away under it (sdb.layers). HD
carries a contour every foot to 12 ft from z14; the ones between the base contours are drawn lighter.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..marine import style as M

FRAGMENT = Path(__file__).resolve().parents[1] / "style" / "fragments" / "sdb.json"
SRC, GROUP = "depth-sdb", "Satellite depths"
SRC_HD = SRC + "-hd"
BASE_CONTOURS_FT = [3, 6, 9, 12, 18, 24, 30]
INK = {"day": "#9a3d00", "night": "#ffad5c"}        # inferred-feature orange (0049); halo white by day
# Contrast (WCAG ratio, tests/test_presets.py): day ink on the shallowest day fills 2.1-3.0 and 5.1 on sand imagery,
# 6.5 on its white halo; night ink 5.2-10 on every night fill.
HALO = {"day": "#ffffff", "night": "#101418"}
# Satellite depth-area fills, one per chart band (shallower = darker), and drying; the day values are the viewer's
# depthinfo.js INFERRED_AREA_FILL (tests/test_viewer_nav.py). Day ink contrast on them 3.8-6.5 (2.1-4.2 on the blue).
AREA_FILL = {"day": ["#f2b27a", "#f6c79e", "#f9dbbf", "#fcebdc", "#fef7f0"],
             "night": ["#4a2e14", "#4f3319", "#54381e", "#593d22", "#5e4226"]}
AREA_DRYING = {"day": "#d9c3a5", "night": "#3b3226"}
INFERRED = "gisnav:inferred"
LEGEND = [{"label": "Orange figures and lines: inferred depth (satellite, Sentinel-2), shown only where the chart has "
                    "no sounding or contour within 250 m", "color": INK["day"]}]
ATTRIBUTION = ("Satellite depths: estimated from Copernicus Sentinel-2, calibrated with NASA ICESat-2 ATL24; "
               "MLLW from NOAA tide predictions.")


def area_fill(palette: str) -> list:
    """The satellite depth-area fill expression: the chart's band edges (marine.style.depth_fill) in AREA_FILL."""
    edges = M.bands.depth_config()["edges_ft"]
    cols = AREA_FILL[palette]
    assert len(cols) == len(edges)
    step = ["step", ["coalesce", ["get", "drval1_ft"], 0], cols[0]]
    for e, c in zip(edges[1:], cols[1:]):
        step += [e, c]
    return ["case", ["<", ["coalesce", ["get", "drval1_ft"], 0], edges[0]], AREA_DRYING[palette], step]


def layers(palette: str) -> list[dict]:
    ink = INK[palette]

    def lyr(id_, type_, sl, order, paint, layout=None, minzoom=None, filter_=None):
        md = {**M.meta(order, GROUP, "base"), INFERRED: True}
        if id_ == "contour" and not pre:
            md["gisnav:legend"] = LEGEND
        o = {"id": f"sdb-{pre}{id_}", "type": type_, "source": src, "source-layer": sl, "metadata": md,
             "paint": paint}
        if layout:
            o["layout"] = layout
        if minzoom is not None:
            o["minzoom"] = minzoom
        if filter_ is not None:
            o["filter"] = filter_
        return o

    out = []
    for src, pre in ((SRC, ""), (SRC_HD, "hd-")):
        main = ["in", ["get", "depth_ft"], ["literal", BASE_CONTOURS_FT]]
        out += [
            lyr("area", "fill", "sdb_area", 100, {"fill-color": area_fill(palette), "fill-antialias": False}),
            # a halo under each inferred contour so the dark orange reads on the darkest shallow fill and on imagery
            lyr("contour-halo", "line", "sdb_contour", 798,
                {"line-color": HALO[palette], "line-opacity": 0.75 if not pre else ["case", main, 0.75, 0.4],
                 "line-width": ["interpolate", ["linear"], ["zoom"], 11, 2.0, 14, 3.3, 17, 4.2]},
                filter_=["any", [">=", ["zoom"], 12], ["in", ["get", "depth_ft"], ["literal", [6, 12, 30]]]]),
            lyr("contour", "line", "sdb_contour", 799,
                {"line-color": ink, "line-opacity": 0.9 if not pre else ["case", main, 0.9, 0.5],
                 "line-width": ["interpolate", ["linear"], ["zoom"], 11, 0.6, 14, 1.3, 17, 1.8]},
                filter_=["any", [">=", ["zoom"], 12], ["in", ["get", "depth_ft"], ["literal", [6, 12, 30]]]]),
            lyr("contour-label", "symbol", "sdb_contour", 999,
                {"text-color": ink, "text-halo-color": HALO[palette], "text-halo-width": 1.6},
                {"symbol-placement": "line", "text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_SEMI,
                 "text-size": M.CONTOUR_LABEL_SIZE, "symbol-spacing": M.CONTOUR_LABEL_SPACING}, minzoom=12),
            lyr("spot", "symbol", "sdb_spot", 879,   # under the trail band 880-899 (decision 0015) and the chart soundings
                {"text-color": ink, "text-halo-color": HALO[palette], "text-halo-width": 1.4},
                {"text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_SEMI,
                 "text-size": M.SOUNDING_SIZE,
                 "symbol-sort-key": ["get", "depth_m"], "text-padding": 2, "text-allow-overlap": False}),
        ]
    return out


def fragment() -> dict:
    day = layers("day")
    nl = {x["id"]: x for x in layers("night")}
    night = {x["id"]: d for x in day if (d := {k: v for k, v in nl[x["id"]]["paint"].items() if x["paint"].get(k) != v})}
    return {"group": "sdb", "description": "Satellite-derived depths (Sentinel-2 + ICESat-2), decision 0032.",
            "sources": {s: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{s}.pmtiles",
                            "attribution": ATTRIBUTION} for s in (SRC, SRC_HD)},
            "layers": day, "night": night}


def write(path: Path = FRAGMENT) -> Path:
    path.write_text(json.dumps(fragment(), indent=1), encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    print(write())
