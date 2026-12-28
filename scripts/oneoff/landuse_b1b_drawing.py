"""The printed Custer Gallatin maps as drawn: the layer of designated roads and trails inside the PDF, with its number labels,
against the records made from the tables (#1184).

Run from the repo root: PYTHONPATH=src GISNAV_DATA=<work data> python scripts/oneoff/landuse_b1b_drawing.py SHEETS_DIR OUT_DIR
SHEETS_DIR holds cg_GMF25.pdf, GMF.gpkg (ogr2ogr -skipfailures) and GMF.info.json (gdalinfo -json) ... Writes drawn.gpkg (lines, labels, records) and prints per record how much of it lies on the
drawn network and how far its label is.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from gisnav import paths
from gisnav.land import agency, landuse, printed

S, OUT = Path(sys.argv[1]), Path(sys.argv[2])
LAYERS = {"GMF": ["Layers_Main1_MVUm_GalMad_N83", "Layers_Main1_NewRoutes2010"], "GMB": ["Layers_Main_MVUm_GalMad_N83", "hebgen_rd_1780C"],
          "ABW": ["MVUM_AB_N83", "MVUMAdditions2015", "2009_MVUM_Additions", "Yankee_railroad_Rd6915"],
          "ABE": ["MVUM_AB_N83", "MVUMAdditions2015", "main_boulder_station_rd"]}
SEASON = {"GMF": "MVUM_GalMad_Seasonal", "GMB": "MVUM_GalMad_Seasonal", "ABW": "MVUM_AB_W_Seasonal", "ABE": "MVUM_AB_N83_Seasonal"}
UTM = "EPSG:26912"
BOX = shapely.box(-111.30, 42.70, -109.20, 45.20)


def lines(sheet):
    out = []
    for n in pyogrio.list_layers(S / f"{sheet}.gpkg")[:, 0]:
        kind = "drawn" if any(n.endswith(x) for x in LAYERS[sheet]) else "season" if n.endswith(SEASON[sheet]) else None
        if kind:
            g = gpd.read_file(S / f"{sheet}.gpkg", layer=n)
            g = g[g.geometry.notna()]
            out += [{"sheet": sheet, "layer": n, "kind": kind, "style": q.get("OGR_STYLE"), "geometry": q.geometry} for _, q in g.iterrows()]
    return gpd.GeoDataFrame(out, crs=UTM)


def labels(sheet):
    f = S / f"cg_{sheet}25.pdf"
    info = json.loads((S / f"{sheet}.info.json").read_text())
    gt, (w, h) = info["geoTransform"], info["size"]
    txt = subprocess.run(["pdftotext", "-bbox", str(f), "-"], capture_output=True, text=True, check=True).stdout
    pw, ph = map(float, re.search(r'<page width="([\d.]+)" height="([\d.]+)"', txt).groups())
    out = []
    for a, b, c, d, t in re.findall(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">([^<]*)</word>', txt):
        x, y = (float(a) + float(c)) / 2 * w / pw, (float(b) + float(d)) / 2 * h / ph
        out.append({"sheet": sheet, "text": t, "geometry": shapely.Point(gt[0] + x * gt[1] + y * gt[2], gt[3] + x * gt[4] + y * gt[5])})
    return gpd.GeoDataFrame(out, crs=UTM)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ln = pd.concat([lines(s) for s in LAYERS], ignore_index=True).to_crs(5070)
    lb = pd.concat([labels(s) for s in LAYERS], ignore_index=True).to_crs(5070)
    lb["n"] = lb["text"].map(printed.number)
    m = json.loads((paths.DATA / "work/greater-yellowstone/land/agency-metas.json").read_text())
    layer = lambda k: agency._read(m[k])
    rec, _ = printed.load([{**t, "shapes": None} for t in landuse.rules()["printed"]], landuse.RULES_PATH.parent, layer, layer("usfs-edw/districts"))
    print(ln.groupby(["sheet", "kind", "style"]).agg(n=("geometry", "size"), km=("geometry", lambda g: g.length.sum() / 1000)).round(0).to_string())
    print(ln.geom_type.value_counts().to_dict())
    drawn = ln[ln.kind == "drawn"].geometry
    net = shapely.union_all(drawn.buffer(60).values)
    rec["on"] = [g.intersection(net).length / g.length for g in rec.geometry]
    rec["label_m"] = [min([q.distance(g) for q in lb.geometry[lb.n == printed.number(n)]], default=np.nan) for g, n in zip(rec.geometry, rec.num)]
    rec["mi"] = rec.length / 1609.344
    bad = rec[(rec.on < 0.8) | ~(rec.label_m < 400)]
    print("records", len(rec), "on the drawn network by 80 % or more and labelled within 400 m:", len(rec) - len(bad))
    print(bad[["code", "num", "name", "drawn", "from", "to", "mi", "on", "label_m"]].round(2).to_string())
    box = shapely.segmentize(BOX, 0.05)
    box = gpd.GeoSeries([box], crs=4326).to_crs(5070).iloc[0]
    q = ln[(ln.kind == "drawn") & ln.intersects(box)]
    covered = shapely.union_all(rec.geometry.buffer(60).values)
    left = q.geometry.intersection(box).difference(covered)
    print("drawn inside the pack's box, km", round(q.geometry.intersection(box).length.sum() / 1000), "without a record", round(left.length.sum() / 1000))
    # a table line without season must lie outside the grey season band, one with season inside it
    band = shapely.union_all(ln[ln.kind == "season"].geometry.buffer(15).values)
    pr = rec[(rec.code == "pr") & (rec.length > 100)]
    share = pr.geometry.intersection(band).length / pr.length
    yr = np.array([a["car"] == "y" for a in pr.ans])
    print("season band against table: year-round lines", yr.sum(), "on the band", list(pr.num[yr & (share > 0.3)]), "| seasonal lines", (~yr).sum(), "off the band", list(pr.num[~yr & (share < 0.7)]))
    off = rec[rec.code == "pr"].geometry.difference(net)
    off = gpd.GeoDataFrame({"num": rec.num[off.index], "name": rec["name"][off.index]}, geometry=off, crs=5070).explode()
    off = off[off.length > 60].drop_duplicates("geometry")
    print("in the tables but not drawn, km:", off.assign(km=off.length / 1000).groupby("num").km.sum().round(2).to_dict())
    p = OUT / "drawn.gpkg"
    p.unlink(missing_ok=True)
    ln.to_file(p, layer="lines"), lb.to_file(p, layer="labels")
    rec.assign(ans=rec.ans.map(json.dumps)).to_file(p, layer="records")
    off.to_file(p, layer="off")
    gpd.GeoDataFrame(geometry=left[left.length > 100], crs=5070).to_file(p, layer="left")


if __name__ == "__main__":
    main()
