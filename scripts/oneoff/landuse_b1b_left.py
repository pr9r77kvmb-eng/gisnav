"""Pieces the printed map draws as designated roads and that no table record covers yet: cut-outs for two readers (#1184).

Run from the repo root after landuse_b1b_drawing.py: PYTHONPATH=src python scripts/oneoff/landuse_b1b_left.py WORK_DIR
Writes WORK_DIR/left/pieces.geojson and cut-outs Pnn.png with the piece in red; the number is not given to the readers.
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from PIL import Image, ImageChops, ImageDraw

B = Path(sys.argv[1])
S = B / "print" / "sheets"


def cut_out(sheet, geom, out, pad, dpi=600, maxpx=760, black=True):
    info = json.loads((S / f"{sheet}.info.json").read_text())
    gt, (w, h) = info["geoTransform"], info["size"]
    pdf = S / f"cg_{sheet}25.pdf"
    pw, ph = map(float, re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).groups())
    inv = np.linalg.inv([[gt[1], gt[2]], [gt[4], gt[5]]])

    def px(x, y):
        a, b = inv @ (x - gt[0], y - gt[3])
        return a / w * pw / 72 * dpi, b / h * ph / 72 * dpi
    b = shapely.box(*geom.bounds).buffer(pad).bounds
    (x0, y0), (x1, y1) = px(b[0], b[3]), px(b[2], b[1])
    x0, y0 = int(x0), int(y0)
    subprocess.run(["pdftoppm", "-r", str(dpi), "-x", str(x0), "-y", str(y0), "-W", str(int(x1) - x0), "-H", str(int(y1) - y0), "-png", "-singlefile", pdf, out],
                   check=True, capture_output=True)
    im = Image.open(f"{out}.png").convert("RGB")
    dark = np.asarray(im.convert("L"))
    if black:
        n = max(20, int(geom.length / 5))             # share of the line with black ink within 12 pixels: a grey line is another public road
        hit = []
        for t in np.linspace(0.05, 0.95, n):
            q = geom.interpolate(t, normalized=True)
            x, y = px(q.x, q.y)
            x, y = int(x - x0), int(y - y0)
            hit.append(dark[max(0, y - 12):y + 13, max(0, x - 12):x + 13].min() < 60)
        ratio = float(np.mean(hit))
    ink = Image.new("RGB", im.size, "white")          # multiplied over the map, so that the line's pattern stays readable under the red
    d = ImageDraw.Draw(ink)
    for q in shapely.get_parts(geom):
        p = [(px(*c[:2])[0] - x0, px(*c[:2])[1] - y0) for c in q.coords]
        d.line(p, fill=(255, 120, 120), width=30)
        for x, y in (p[0], p[-1]):
            d.ellipse((x - 30, y - 30, x + 30, y + 30), outline=(0, 0, 255), width=5)
    im = ImageChops.multiply(im, ink)
    s = min(2.2, maxpx / max(im.size))
    im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS).save(f"{out}.png")
    return ratio


def main():
    L, R = (gpd.read_file(B / "drawn.gpkg", layer=x) for x in ("lines", "records"))
    box = gpd.GeoSeries([shapely.segmentize(shapely.box(-111.30, 42.70, -109.20, 45.20), 0.05)], crs=4326).to_crs(5070).iloc[0]
    known = shapely.union_all(R[R.code == "pr"].geometry.buffer(25).values)
    trails = shapely.union_all(R[R.code == "pt"].geometry.buffer(25).values)
    out = []
    for sheet in ("GMB", "GMF", "ABW", "ABE"):
        for g in L[(L.sheet == sheet) & (L.kind == "drawn") & L.intersects(box)].geometry:
            for q in shapely.get_parts(g.intersection(box).difference(known)):
                q = shapely.line_merge(q) if q.geom_type != "LineString" else q
                if q.geom_type != "LineString" or q.length < 90 or q.intersection(trails).length > 0.5 * q.length:
                    continue
                if any(q.intersection(p.buffer(20)).length > 0.8 * q.length for _, p in out):
                    continue
                out.append((sheet, q))
    d = B / "left"
    d.mkdir(exist_ok=True)
    g = gpd.GeoDataFrame({"tag": [f"P{i:02d}" for i in range(len(out))], "sheet": [s for s, _ in out], "mi": [round(q.length / 1609.344, 3) for _, q in out]},
                         geometry=[q for _, q in out], crs=5070)
    print(len(g), "pieces", round(g.length.sum() / 1000, 1), "km", g.groupby("sheet").mi.agg(["count", "sum"]).to_dict())
    # roads whose number is known, mixed in, to see how well the readers do
    k = R[(R.code == "pr") & R.within(box) & (R.length > 300) & (R.length < 4000)].drop_duplicates("num").sample(16, random_state=1184)
    k = gpd.GeoDataFrame({"tag": "", "sheet": [L[(L.kind == "drawn") & L.intersects(q.buffer(5))].sheet.mode()[0] for q in k.geometry], "mi": k.length / 1609.344, "num": k.num}, geometry=k.geometry.values, crs=5070)
    g = pd.concat([g.assign(num=None), k], ignore_index=True).sample(frac=1, random_state=1184).reset_index(drop=True)
    g["tag"] = [f"P{i:03d}" for i in range(len(g))]
    g.to_file(d / "pieces.geojson", driver="GeoJSON")
    u = g.to_crs(26912)
    if "--no-pictures" not in sys.argv:
        with ThreadPoolExecutor(4) as ex:
            g["black"] = list(ex.map(lambda a: cut_out(a[1], a[2], d / a[0], max(1300, 0.12 * a[2].length)), zip(u.tag, u.sheet, u.geometry)))

        g.to_file(d / "pieces.geojson", driver="GeoJSON")
        print("drawn in grey (other public roads):", int((g.black < 0.5).sum()), "pieces; to read:", int((g.black >= 0.5).sum()), sorted(g.black.round(1).value_counts().to_dict().items()))
        for f in (d / "m").glob("*.png"):
            f.unlink()
        tags = list(g.tag[g.black >= 0.5])
        (d / "m").mkdir(exist_ok=True)
        for i in range(0, len(tags), 4):
            m = Image.new("RGB", (1540, 1590), "white")
            for j, t in enumerate(tags[i:i + 4]):
                im = Image.open(d / f"{t}.png")
                at = (j % 2 * 780, j // 2 * 800)
                m.paste(im, (at[0], at[1] + 24))
                ImageDraw.Draw(m).text((at[0] + 4, at[1] + 2), t, fill=(0, 0, 255), font_size=20)
            m.save(d / "m" / f"m{i // 4:02d}.png")


if __name__ == "__main__":
    main()
