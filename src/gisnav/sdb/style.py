"""Generate src/gisnav/style/fragments/sdb.json: the satellite-derived depth layer (decision 0032).

Run: python -m gisnav.sdb.style   (output is committed). Band colours are the chart's (config/depth_bands.yaml).
Draw order: band fills above the chart's depth areas and under dredged areas, land and imagery; contours and spot
depths just under the chart's own, in a teal ink so an estimated depth is never mistaken for a charted one.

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
INK = {"day": "#1f6f78", "night": "#5fa8b0"}
ATTRIBUTION = ("Satellite depths: estimated from Copernicus Sentinel-2, calibrated with NASA ICESat-2 ATL24; "
               "MLLW from NOAA tide predictions.")


def layers(palette: str) -> list[dict]:
    p = M.DAY if palette == "day" else M.NIGHT
    ink = INK[palette]

    def lyr(id_, type_, sl, order, paint, layout=None, minzoom=None, filter_=None):
        o = {"id": f"sdb-{pre}{id_}", "type": type_, "source": src, "source-layer": sl,
             "metadata": M.meta(order, GROUP, "base"), "paint": paint}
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
            lyr("area", "fill", "sdb_area", 100, {"fill-color": M.depth_fill(palette), "fill-antialias": False}),
            lyr("contour", "line", "sdb_contour", 799,
                {"line-color": ink, "line-opacity": 0.75 if not pre else ["case", main, 0.75, 0.4],
                 "line-width": ["interpolate", ["linear"], ["zoom"], 11, 0.3, 14, 0.8, 17, 1.2]},
                filter_=["any", [">=", ["zoom"], 12], ["in", ["get", "depth_ft"], ["literal", [6, 12, 30]]]]),
            lyr("contour-label", "symbol", "sdb_contour", 999,
                {"text-color": ink, "text-halo-color": p["halo"], "text-halo-width": 1.2},
                {"symbol-placement": "line", "text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_REG,
                 "text-size": 10, "symbol-spacing": 400}, minzoom=13),
            lyr("spot", "symbol", "sdb_spot", 879,   # under the trail band 880-899 (decision 0015) and the chart soundings
                {"text-color": ink, "text-halo-color": p["halo"], "text-halo-width": 0.8},
                {"text-field": ["to-string", ["get", "depth_ft"]], "text-font": M.F_IT,
                 "text-size": ["interpolate", ["linear"], ["zoom"], 10, 9, 14, 11],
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
