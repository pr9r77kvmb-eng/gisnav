"""What each round patch of the Bahamas pictures shows, and what lies under the cover (#1292). Read only.

python patches.py [--data /data/gisnav/data] [--pack /data/gisnav/packs/bahamas] --out DIR
A patch = one polygon of the 18 m line (GEBCO) under 3 km2 more than 800 m from any larger one's edge is "lone".
Writes patches.csv, hidden.csv (listed features under the cover) and prints the counts.
"""
import argparse, csv, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from gisnav.imagery import edge  # noqa: E402


def main():
    import geopandas as gpd
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from scipy import ndimage as ndi
    a = argparse.ArgumentParser(); a.add_argument("--data", default="/data/gisnav/data"); a.add_argument("--pack", default="/data/gisnav/packs/bahamas"); a.add_argument("--out", required=True)
    a = a.parse_args(); W = Path(a.data) / "work" / "bahamas"; out = Path(a.out)
    if not (out / "grid.npz").exists():                          # the slow part, kept beside the results
        cells, x0, y0 = edge.read_picture(Path(a.pack) / "tiles" / "imagery-s2.pmtiles", 4)
        np.savez(out / "grid.npz", cells=cells, x0=x0, y0=y0, f=edge.fade(cells, edge.read_marine(W / "mask" / "mask.gpkg", x0, y0, cells.shape[1:]),
                 edge.read_listed(W, x0, y0, cells.shape[1:]), workers=4))
    d = np.load(out / "grid.npz"); cells, f, x0, y0 = d["cells"], d["f"], int(d["x0"]), int(d["y0"])
    half = np.pi * 6378137; m = 2 * half / 2 ** 11 / 256; tr = from_origin(x0 * 256 * m - half, half - y0 * 256 * m, m, m); H, Wd = f.shape
    pic = cells[0] > 127; seen = pic & ((cells[2] >= edge.SEEN) | (cells[3] >= edge.WHITE))
    at = lambda g: (((half - y0 * 256 * m - g.y.values) / m).astype(int).clip(0, H - 1), ((g.x.values - (x0 * 256 * m - half)) / m).astype(int).clip(0, Wd - 1))
    # listed features under the cover
    L = []
    M = W / "marine" / "marine-full.gpkg"
    src = [("charted rock", M, "uwtroc", None), ("charted obstruction", M, "obstrn", None), ("charted wreck", M, "wrecks", None),
           ("charted sounding under 60 ft", M, "soundg", 60), ("coral head", W / "coral-heads" / "heads.gpkg", 0, None),
           ("unverified rock", W / "map-rocks" / "rocks.gpkg", 0, None), ("OSM reef, rock or wreck", W / "marine" / "osm" / "osm-hazards.gpkg", 0, None)]
    feats = []
    for name, p, lay, lim in src:
        import pyogrio
        lay = pyogrio.list_layers(p)[lay][0] if isinstance(lay, int) else lay
        g = gpd.read_file(p, layer=lay).to_crs(3857); g = g[g.geometry.notna()]
        if lim: g = g[g.depth_ft < lim]
        c = gpd.GeoSeries(g.geometry.representative_point()); r, q = at(c); ll = c.to_crs(4326)
        n = f[r, q]; p_ = pic[r, q]
        for i in range(len(c)): feats.append((name, r[i], q[i]))
        print(f"{name}: {len(c)}, on the picture {int(p_.sum())}, under the cover (over half) {int((p_ & (n > .5)).sum())}")
        dep = g.depth_ft.values if "depth_ft" in g else [None] * len(g)
        L += [(name, round(ll.iloc[i].x, 5), round(ll.iloc[i].y, 5), dep[i], round(float(n[i]), 2), int(cells[2][r[i], q[i]])) for i in range(len(c)) if p_[i] and n[i] > .5]
    with open(out / "hidden.csv", "w", newline="") as h: w = csv.writer(h); w.writerow("kind lon lat depth_ft cover green_minus_red".split()); w.writerows(L)
    # patches of the 18 m line
    g = gpd.read_file(W / "mask" / "mask.gpkg", layer="shallow").to_crs("EPSG:32618").explode(index_parts=False).reset_index(drop=True)
    g["km2"] = g.area / 1e6; small = g[g.km2 < 3]; b = small.buffer(800)
    lab = rasterize([(s, i + 1) for i, s in enumerate(b.to_crs(3857))], out_shape=f.shape, transform=tr, dtype="int32")
    big = rasterize([(s, 1) for s in g[g.km2 >= 3].buffer(800).to_crs(3857)], out_shape=f.shape, transform=tr, dtype="uint8").astype(bool)
    idx = np.arange(1, len(small) + 1); lab_ = np.where(pic, lab, 0)
    n = ndi.sum_labels(np.ones_like(f), lab_, idx); lone = ndi.sum_labels(big, lab_, idx) / np.maximum(n, 1)
    peak = ndi.maximum(cells[2], lab_, idx); wh = ndi.maximum(cells[3], lab_, idx); hid = ndi.mean(f, lab_, idx)
    ns = ndi.sum_labels(seen, lab_, idx); lost = ndi.maximum(np.where(seen, f, 0), lab_, idx); ll = small.representative_point().to_crs(4326)
    fe = {}
    for name, r, q in feats:
        if lab_[r, q]: fe.setdefault(lab_[r, q], []).append(name)
    rows = []
    for i in range(len(small)):
        if not n[i]: continue
        kind = "nothing" if ns[i] == 0 else "seabed" if peak[i] >= edge.SEEN else "white"
        rows.append((round(ll.iloc[i].x, 4), round(ll.iloc[i].y, 4), round(small.km2.iloc[i], 3), "joined" if lone[i] > .05 else "lone", kind, int(peak[i]), int(wh[i]), int(ns[i]), round(float(hid[i]), 2), ";".join(sorted(set(fe.get(i + 1, []))))))
    with open(out / "patches.csv", "w", newline="") as h: w = csv.writer(h); w.writerow("lon lat km2 place shows peak_green_minus_red peak_white cells_seen cover listed".split()); w.writerows(rows)
    import collections
    print(len(g), "polygons,", len(rows), "under 3 km2"); c = collections.Counter((r[3], r[4], "covered" if r[8] > .9 else "kept in part" if r[8] > .1 else "kept", bool(r[9])) for r in rows)
    for k, v in sorted(c.items()): print(*k, v)
    print("cells the picture shows something in, sea edge zone, covered over half:", int((seen & (f > .5)).sum()), "of", int(seen.sum()))
    s = seen & (f > .5); lab, k = ndi.label(s, np.ones((3, 3))); pk = ndi.maximum(cells[2], lab, np.arange(1, k + 1)); print("  groups", k, "sizes", np.bincount(np.bincount(lab.ravel())[1:])[:8], "peak >45:", int((pk > 45).sum()))
    np.save(out / "seen_hidden.npy", np.argwhere(s))


if __name__ == "__main__":
    main()
