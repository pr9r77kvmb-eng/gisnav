"""The test sample of build 1b, drawn before the printed dates go into the build (#1184): at least 20 numbered roads or trails per
district (all, if fewer), each as one marked place on the printed map, with no number given to the reader.

Run from the repo root after landuse_b1b_drawing.py: PYTHONPATH=src python scripts/oneoff/landuse_b1b_sample.py WORK_DIR
With "--more LAND_FULL_GPKG": the next numbers of the same random order, only places where our map has a road or trail within 25 m (geometry
only, no answers read), into print/check2; drawn after the first sample had shown faults, for a fresh reader.
Writes WORK_DIR/print/check/sample.geojson (tag, sheet, district; "label" is for the later comparison only) and m*.png for the reader.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import shapely.ops
from PIL import Image, ImageDraw

from gisnav import paths
from gisnav.land import agency, landuse, printed

B = Path(sys.argv[1])
MORE = sys.argv[sys.argv.index("--more") + 1] if "--more" in sys.argv else None
S, OUT = B / "print" / "sheets", B / "print" / ("check2" if MORE else "check")
NAME = {"011103": "Gardiner", "011104": "Livingston", "011106": "Bozeman", "011107": "Hebgen"}
N, SEED, DPI = 20, 20261227, 600


class Sheet:
    def __init__(self, code):
        self.pdf = S / f"cg_{code}25.pdf"
        info = json.loads((S / f"{code}.info.json").read_text())
        gt, (w, h) = info["geoTransform"], info["size"]
        pw, ph = map(float, re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", subprocess.run(["pdfinfo", self.pdf], capture_output=True, text=True).stdout).groups())
        self.gt, self.f = gt, (pw / 72 * DPI / w, ph / 72 * DPI / h)
        self.inv = np.linalg.inv([[gt[1], gt[2]], [gt[4], gt[5]]])

    def px(self, x, y):
        a, b = self.inv @ (x - self.gt[0], y - self.gt[3])
        return a * self.f[0], b * self.f[1]

    def cut(self, p, out, half=1300):
        x, y = self.px(p.x, p.y)
        r = int(self.px(p.x + half, p.y)[0] - x)
        subprocess.run(["pdftoppm", "-r", str(DPI), "-x", str(int(x) - r), "-y", str(int(y) - r), "-W", str(2 * r), "-H", str(2 * r), "-png", "-singlefile", self.pdf, out],
                       check=True, capture_output=True)
        return Image.open(f"{out}.png").convert("RGB"), r


def main():
    OUT.mkdir(exist_ok=True)
    L, T = (gpd.read_file(B / "drawn.gpkg", layer=x).to_crs(26912) for x in ("lines", "labels"))
    m = json.loads((paths.DATA / "work/greater-yellowstone/land/agency-metas.json").read_text())
    D = agency._read(m["usfs-edw/districts"]).to_crs(26912)
    box = gpd.GeoSeries([shapely.segmentize(shapely.box(-111.30, 42.70, -109.20, 45.20), 0.05)], crs=4326).to_crs(26912).iloc[0]
    rows = printed.read(landuse.RULES_PATH.parent / "mvum_printed" / "custer-gallatin-2025.tsv")
    table = {(r["sheet"], printed.number(r["number"])) for r in rows}
    T = T[np.array([k in table and not re.fullmatch(r"[12]?\d|3[0-6]", k[1]) for k in zip(T.sheet, T.n)]) & T.within(box).values]       # 1 to 36 are section numbers
    sheets = {c: Sheet(c) for c in ("GMF", "GMB", "ABW", "ABE")}
    drawn = {c: L[(L.sheet == c) & (L.kind == "drawn")].geometry for c in sheets}
    dots = {c: L[(L.sheet == c) & (L.kind == "season")].geometry for c in sheets}          # motor trails are drawn in dots; their season band shows where
    ours = pd.concat([gpd.read_file(MORE, layer=y, columns=["class"], bbox=(-111.35, 44.4, -109.2, 45.25)) for y in ("transportation", "trails")]).to_crs(26912).geometry if MORE else None
    pick, rng = [], np.random.default_rng(SEED)
    for code, name in NAME.items():
        area = shapely.union_all(D[D.districtorgcode.astype(str) == code].geometry.make_valid().values)
        q = T[T.within(area)].drop_duplicates("n")
        q = q.iloc[rng.permutation(len(q))]
        n = 0
        for r in q.itertuples():
            if n == (2 * N if MORE else N):
                break
            near = None
            for g in (drawn, dots):
                c = g[r.sheet][g[r.sheet].dwithin(r.geometry, 700)]
                for ln in c.iloc[np.argsort(c.distance(r.geometry).values)]:
                    p = shapely.line_interpolate_point(shapely.line_merge(ln), shapely.line_locate_point(shapely.line_merge(ln), r.geometry)) if ln.geom_type == "LineString" else shapely.ops.nearest_points(ln, r.geometry)[0]
                    im, k = sheets[r.sheet].cut(p, OUT / "_c")
                    if np.asarray(im.convert("L"))[k - 14:k + 15, k - 14:k + 15].min() < 60:
                        near = p
                        break
                if near is not None:
                    break
            if near is None:
                print("no black line by the label", name, r.sheet, r.n)
                continue
            n += 1
            if MORE and (n <= N or not ours.dwithin(near, 25).any()):
                print("" if n <= N else f"no line of ours: {name} {r.n}", end="" if n <= N else "\n")
                continue
            pick.append({"sheet": r.sheet, "district": name, "label": r.n, "geometry": near})
        print(name, "numbers of the tables labelled in the pack's box:", len(q), "drawn for the test:", n)
    g = gpd.GeoDataFrame(pick, crs=26912).sample(frac=1, random_state=SEED).reset_index(drop=True)
    g.insert(0, "tag", [f"{'U' if MORE else 'T'}{i:02d}" for i in range(len(g))])
    g.to_crs(4326).to_file(OUT / "sample.geojson", driver="GeoJSON")
    ims = []
    for r in g.itertuples():
        im, k = sheets[r.sheet].cut(r.geometry, OUT / "_c")
        ImageDraw.Draw(im).ellipse((k - 34, k - 34, k + 34, k + 34), outline=(230, 0, 0), width=7)
        ims.append((f"{r.tag}   sheet {r.sheet}", im.resize((740, 740), Image.LANCZOS)))
    (OUT / "_c.png").unlink()
    for i in range(0, len(ims), 4):
        m = Image.new("RGB", (1500, 1550), "white")
        for j, (t, im) in enumerate(ims[i:i + 4]):
            at = (j % 2 * 755, j // 2 * 775)
            m.paste(im, (at[0], at[1] + 26))
            ImageDraw.Draw(m).text((at[0] + 4, at[1] + 2), t, fill=(0, 0, 255), font_size=20)
        m.save(OUT / f"m{i // 4:02d}.png")


if __name__ == "__main__":
    main()
