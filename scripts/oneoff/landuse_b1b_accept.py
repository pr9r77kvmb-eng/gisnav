"""Shapes from the printed drawing that count (#1184): what two readers read off the cut-outs of landuse_b1b_left.py, against the tables.

A piece takes the dates of a table line only if both readers read the same number, line style and season band, a line of that number
fits style and band, and the road does not become longer than the table says. Two fitting lines: the shorter season. Every other piece
the map draws is kept as "shown": drawn, but without dates here ("public": in grey, as another public road). Stretches of the data's roads that the map does not draw: "not drawn".

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_b1b_accept.py WORK_DIR  (writes config/mvum_printed/...-shapes.geojson)
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from gisnav.land import landuse, printed

B, CONF = Path(sys.argv[1]), landuse.RULES_PATH.parent / "mvum_printed"
MI = printed.MILE_M
STYLE = {"HL": "double", "ALL": "dash", "T50": "dots", "MC": "dots"}
WRONG = [("625", (-111.172, 44.780)), ("6950", (-110.51, 45.283)), ("6955", (-111.175, 44.779))]     # parts of a data road that lie elsewhere (seen on the map)

g = gpd.read_file(B / "left" / "pieces.geojson").set_index("tag")
a, b = (pd.read_csv(B / "left" / x / "read.tsv", sep="\t", dtype=str, quoting=3).fillna("").set_index("tag") for x in "ab")
rec = gpd.read_file(B / "drawn.gpkg", layer="records").to_crs(5070)
rec = rec[~rec.geometry.to_wkb().duplicated()]
have = rec.assign(mi=rec.length / MI).groupby("name").mi.sum()
rows = {}
for r in printed.read(CONF / "custer-gallatin-2025.tsv"):
    rows.setdefault((r["sheet"], printed.number(r["number"])), []).append(r)
days = lambda r: int((landuse.parse(printed.season(r["dates"])) == landuse.YES).sum())

out, why = [], {}
g["n"] = [printed.number(a.number[t]) if t in a.index and all(a.loc[t, c] == b.loc[t, c] for c in ("style", "band")) and
          printed.number(a.number[t]) == printed.number(b.number[t]) else "?" for t in g.index]
for (sheet, n), h in g[g.num.isna()].groupby(["sheet", "n"]):
    for t, p in h.iterrows():
        kind, num, name, bmp = "shown" if t in a.index else "public", "", "", 0.0        # drawn in grey: another public road, not read
        fits = [r for r in rows.get((sheet, n), []) if n != "?" and STYLE[r["section"].removesuffix("S")] == a["style"][t]
                and {"yes": True, "no": False}.get(a.band[t]) == r["section"].endswith("S")]
        if fits:
            r = min(fits, key=days)
            long = sum(float(x["to"]) - float(x["from"]) for x in {(x["from"], x["to"]): x for x in rows[(sheet, n)]}.values())
            had = float(have.get(r["name"], 0))
            top = long * 1.03 + 0.05 if had else long * 1.1 + 0.05
            if had + h.mi.sum() <= top and p.mi <= (float(r["to"]) - float(r["from"])) * 1.1 + 0.05:
                kind, num, name, bmp = printed.family(r), r["number"], r["name"], float(r["from"])
            else:
                why[t] = f"{n}: longer than the table ({had:.2f} + {h.mi.sum():.2f} of {long:.2f})"
        elif n != "?":
            why[t] = f"{n}: {a['style'][t]}, band {a.band[t]}: no such line in the table"
        out.append({"kind": kind, "num": num, "name": name, "bmp": bmp, "tag": t, "mi": p.mi, "geometry": p.geometry})
off = gpd.read_file(B / "drawn.gpkg", layer="off").to_crs(5070)
out += [{"kind": "not drawn", "num": q.num, "name": q.name, "bmp": 0.0, "tag": "", "mi": q.geometry.length / MI, "geometry": q.geometry} for q in off.itertuples(index=False)]
for num, at in WRONG:
    c = gpd.GeoSeries.from_xy([at[0]], [at[1]], crs=4326).to_crs(5070).iloc[0]
    parts = [q for x in rec[rec.num == num].geometry for q in shapely.get_parts(x) if q.distance(c) < 400]
    assert parts, num
    out += [{"kind": "not drawn", "num": num, "name": "part elsewhere", "bmp": 0.0, "tag": "", "mi": q.length / MI, "geometry": q} for q in parts]
    out += [{"kind": "shown", "num": "", "name": "", "bmp": 0.0, "tag": "", "mi": q.length / MI, "geometry": q} for q in parts if num != "6950"]      # a road is drawn there
o = gpd.GeoDataFrame(out, crs=5070)
print(o.groupby("kind").mi.agg(["count", "sum"]).round(2).to_string())
print("roads taken:", ", ".join(sorted(set(o.num[o.kind == "road"]))), "| trails:", sorted(set(o.num[o.kind == "trail"])))
for t, w in why.items():
    print(t, w)
o["geometry"] = o.geometry.simplify(1.5)
f = json.loads(o.drop(columns=["tag", "mi"]).to_crs(4326).to_json())
for x in f["features"]:
    x.pop("id", None)
    x["geometry"] = json.loads(shapely.to_geojson(shapely.set_precision(shapely.geometry.shape(x["geometry"]), 1e-6)))
head = {"type": "FeatureCollection", "source": "drawing of the printed vehicle maps 2025, Custer Gallatin National Forest (US Forest Service, public domain); #1184"}
(CONF / "custer-gallatin-2025-shapes.geojson").write_text(json.dumps(head)[:-1] + ', "features": [\n' + ",\n".join(json.dumps(x) for x in f["features"]) + "\n]}\n", encoding="utf-8")
