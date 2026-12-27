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
carries a contour every foot to 12 ft from z14; they are drawn from z15, lighter (LEVEL_MINZOOM).

depth-sdb-overview (gisnav.sdb.overview, z6-9): the spot depths of both under z10, so that the inferred figures come in with the chart's
(owner, 2026-12-27); layer sdb-overview-spot stops at z10, where the two depth layers carry their own. No contours, areas or coral heads there: the depth
layers have none of the contours at z10, so lines from z9 would come and go.

depth-warnings (gisnav.depthwarn, decision 0061): water where another source contradicts these depths, a yellow tint with a
dashed edge and its reason, under the same switch. Its callout line says that water without the tint is not checked.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import depthwarn
from ..marine import style as M

FRAGMENT = Path(__file__).resolve().parents[1] / "style" / "fragments" / "sdb.json"
SRC, GROUP = "depth-sdb", "Satellite depths"
SRC_HD = SRC + "-hd"
SRC_FAR = SRC + "-overview"                         # = gisnav.sdb.overview.LAYER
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
# Fewer inferred lines and figures at mid zoom (owner, 2026-12-07: "at intermediate/higher zoom levels the inferred
# coral and other features are way too busy"; scripts/oneoff/declutter_measure_2026_12_07.py): contours by zoom (6 and
# 12 ft below z13, 3 ft from z13, 9 ft from z14, all from z15), a halo only under 3 and 6 ft, thinner lines, figures
# and labels further apart, and the 0-3 ft band as a light fill over the imagery. The viewer's depthinfo.js
# declutterInferred writes the same into older packs (tests/test_viewer_nav.py keeps the two equal).
LEVEL_MINZOOM = [[6, 0], [12, 0], [3, 13], [9, 14]]   # [contour ft, drawn from zoom]; every other level from ALL_ZOOM
ALL_ZOOM = 15
HALO_FT = [3, 6]
MAIN_FT = [3, 6, 9, 12]
D_FT = ["get", "depth_ft"]
CONTOUR_FILTER = [">=", ["zoom"], ["match", D_FT, *[x for lv in LEVEL_MINZOOM for x in lv], ALL_ZOOM]]
HALO_FILTER = ["all", CONTOUR_FILTER, ["in", D_FT, ["literal", HALO_FT]]]
LINE_OPACITY = ["case", ["in", D_FT, ["literal", MAIN_FT]], 0.85, 0.45]
LINE_WIDTH = ["interpolate", ["linear"], ["zoom"], 11, 0.5, 14, 1.0, 17, 1.6]
HALO_WIDTH = ["interpolate", ["linear"], ["zoom"], 11, 1.6, 14, 2.4, 17, 3.4]
HALO_OPACITY = 0.5
LABEL_SPACING = 350
SPOT_PADDING = ["step", ["zoom"], 28, 13, 18, 14, 10, ALL_ZOOM, 4]
FAR_MAXZOOM = 10
FAR_PADDING = ["step", ["zoom"], 6, 9, 10]          # px round an overview figure: about the chart figures' spacing
SHOAL_FILTER = ["all", [">=", ["coalesce", ["get", "drval1_ft"], -1], 0], ["<", ["coalesce", ["get", "drval1_ft"], -1], 3]]
SHOAL_OPACITY = ["interpolate", ["linear"], ["zoom"], 10, 0.22, 15, 0.15, 17, 0.1]
OVER_IMAGERY = "gisnav:over-imagery"     # a fill the viewer draws above the imagery, only while Imagery is on
ATTRIBUTION = ("Satellite depths: estimated from Copernicus Sentinel-2, calibrated with NASA ICESat-2 ATL24; "
               "MLLW from NOAA tide predictions.")


WARN_FILL = {"day": "#ffd600", "night": "#ffe14d"}    # the router's thin-margin yellow (viewer plan.js gisnav-plan-thin)
WARN_NOTE = "Yellow tint: another source contradicts our depths there. Water without the tint is not checked"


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
        shoal = lyr("shoal", "fill", "sdb_area", 100,
                    {"fill-color": ink, "fill-opacity": SHOAL_OPACITY, "fill-antialias": False}, filter_=SHOAL_FILTER)
        shoal["metadata"][OVER_IMAGERY] = True
        out += [
            lyr("area", "fill", "sdb_area", 100, {"fill-color": area_fill(palette), "fill-antialias": False}),
            # the 0-3 ft band as a light tint over the imagery: a coral head reads as a patch, not a ring
            shoal,
            # a halo under the 3 and 6 ft contours so the dark orange reads on the darkest shallow fill and on imagery
            lyr("contour-halo", "line", "sdb_contour", 798,
                {"line-color": HALO[palette], "line-opacity": HALO_OPACITY, "line-width": HALO_WIDTH},
                filter_=HALO_FILTER),
            lyr("contour", "line", "sdb_contour", 799,
                {"line-color": ink, "line-opacity": LINE_OPACITY, "line-width": LINE_WIDTH}, filter_=CONTOUR_FILTER),
            lyr("contour-label", "symbol", "sdb_contour", 999,
                {"text-color": ink, "text-halo-color": HALO[palette], "text-halo-width": 1.6},
                {"symbol-placement": "line", "text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_SEMI,
                 "text-size": M.CONTOUR_LABEL_SIZE, "symbol-spacing": LABEL_SPACING}, minzoom=12,
                filter_=CONTOUR_FILTER),
            lyr("spot", "symbol", "sdb_spot", 879,   # under the trail band 880-899 (decision 0015) and the chart soundings
                {"text-color": ink, "text-halo-color": HALO[palette], "text-halo-width": 1.4},
                {"text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_SEMI,
                 "text-size": M.SOUNDING_SIZE,
                 "symbol-sort-key": ["get", "depth_m"], "text-padding": SPOT_PADDING, "text-allow-overlap": False}),
        ]
    far = next(x for x in out if x["id"] == "sdb-spot")
    out.append({**far, "id": "sdb-overview-spot", "source": SRC_FAR, "metadata": dict(far["metadata"]), "maxzoom": FAR_MAXZOOM,
                "layout": {**far["layout"], "text-padding": FAR_PADDING}})
    return out


def warning_layers(palette: str) -> list[dict]:
    """The tint of gisnav.depthwarn: one fill among the depth areas and one above the imagery (only while Imagery is on)."""
    def lyr(id_, type_, order, paint, layout=None, **kw):
        return {"id": f"sdb-warning{id_}", "type": type_, "source": depthwarn.LAYER, "source-layer": depthwarn.SOURCE_LAYER,
                "metadata": {**M.meta(order, GROUP, "base"), INFERRED: True, "gisnav:inferred-note": WARN_NOTE}, "paint": paint,
                **({"layout": layout} if layout else {}), **kw}
    fill = {"fill-color": WARN_FILL[palette], "fill-antialias": False}
    over = lyr("-imagery", "fill", 101, {**fill, "fill-opacity": 0.22})
    over["metadata"][OVER_IMAGERY] = True
    return [
        lyr("", "fill", 101, {**fill, "fill-opacity": 0.35}), over,
        lyr("-edge", "line", 797, {"line-color": INK[palette], "line-opacity": 0.8, "line-dasharray": [3, 2],
                                   "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.6, 15, 1.4]}),
        lyr("-label", "symbol", 878, {"text-color": INK[palette], "text-halo-color": HALO[palette], "text-halo-width": 1.6},
            {"text-field": ["match", ["get", "kind"], *[x for kv in depthwarn.LABELS.items() for x in kv], ""], "text-font": M.F_IT, "text-size": 11,
             "symbol-spacing": 500, "text-max-width": 9, "text-padding": 15}, minzoom=11),
    ]


def fragment() -> dict:
    day = layers("day") + warning_layers("day")
    nl = {x["id"]: x for x in layers("night") + warning_layers("night")}
    night = {x["id"]: d for x in day if (d := {k: v for k, v in nl[x["id"]]["paint"].items() if x["paint"].get(k) != v})}
    return {"group": "sdb", "description": "Satellite-derived depths (Sentinel-2 + ICESat-2), decision 0032.",
            "sources": {s: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{s}.pmtiles",
                            "attribution": ATTRIBUTION} for s in (SRC, SRC_HD, SRC_FAR)}
            | {depthwarn.LAYER: {"type": "vector", "url": f"pmtiles://{{PACK}}/tiles/{depthwarn.LAYER}.pmtiles",
                                 "attribution": depthwarn.ATTRIBUTION}},
            "layers": day, "night": night}


def write(path: Path = FRAGMENT) -> Path:
    path.write_text(json.dumps(fragment(), indent=1), encoding="utf-8", newline="\n")
    return path


if __name__ == "__main__":
    print(write())
