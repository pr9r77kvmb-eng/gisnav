"""Listed corrections of the satellite depths: places where a laser track contradicts the model (decision 0059).

The list is a tracked file, curated/<rules.sdb.depth_corrections> (GeoJSON, EPSG:4326), read by every `grid` run after the model
and before a tile is written, so a rebuild keeps it. Three kinds of feature:

cap    a polygon with `max_cm` (below MLLW): no pixel it touches is deeper, in any tile and at any resolution. It only makes
       water shallower, never opens a pixel and never touches one without a depth.
ramp   a line with `raise_cm`, `width_m`, `side` (west | east), `tiles` and `from_cm`: a step along a tile edge of an outside grid. Pixels of
       the named tiles on that side get up to `raise_cm` deeper, full at the line, none `width_m` away or past the line's ends,
       and only where the map already reads `from_cm` or more. Where tiles overlap the shoalest still counts (sdb.layers).
blank  a polygon in which no satellite depth is drawn or routed, in any tile: water round charted shoals the model does not see
       (decision 0063). A pixel its outline touches is blank. The chart's own figures are not affected.

Laser that the owner has ruled out for this search is named in rules.sdb.check_dropped_passes ("track:date:south:north");
check_laser() leaves it out. It stays in the fit and the score, and the places already listed stay closed (decision 0063 item 9).

search() finds the caps: water that is open to a 3, 4, 5 or 6 ft boat on the new rasters, was not on the older ones, and that a laser
track calls too shallow for that boat. It proposes features; the file is reviewed and committed like code.

    python -m gisnav.sdb.corrections search --new <sdb dir> --old <sdb dir> [--old <sdb dir>] --laser <dir> --out <geojson>
    python -m gisnav.sdb.corrections apply --src <sdb dir> --dst <sdb dir>      # rasters already built, without the models
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from .. import paths
from . import region, settings, use

NODATA = -32768                     # grid.NODATA (not imported: grid imports this module)
FT_CM = 30.48
DRAFTS = (3, 4, 5, 6)
NEAR_M = 60.0                       # a laser reading speaks for cells this near (one track, readings 10-20 m apart)
MIN_POINTS = 5                      # fewer readings do not contradict the map
SPOT_M = 100.0                      # in a patch the laser mostly supports only this much round the shallow readings is closed
SUPPORT_Q = 25                      # the depth given: three of four laser readings reach it
MIN_KM2 = 0.0004                    # one 20 m pixel: smaller specks of the 10 m rasters are counted, not listed


def path(name: str | None = None) -> Path | None:
    name = settings().depth_corrections if name is None else name
    return paths.REPO / "curated" / name if name else None


def load(name: str | None = None) -> list[dict]:
    """The features of the region's list; [] without one. A list that is named but missing raises: it must not be lost silently."""
    f = path(name)
    return json.loads(f.read_text(encoding="utf-8"))["features"] if f else []


def _burn(geom, crs, tr, shape) -> tuple[tuple, np.ndarray] | None:
    """(window slices, touched pixels in it) of a geometry on a tile's grid; None outside it."""
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    t = Transformer.from_crs(4326, crs, always_xy=True)
    g = shapely.transform(shapely.geometry.shape(geom), lambda c: np.column_stack(t.transform(c[:, 0], c[:, 1])))
    # the patches are outlines of pixels: 0.5 m in, so that on their own grid they touch exactly those pixels
    g = g.buffer(-0.5, join_style="mitre")
    if g.is_empty:
        return None
    x0, y0, x1, y1 = g.bounds
    c0, c1 = max(0, int((x0 - tr.c) // tr.a)), min(shape[1], int((x1 - tr.c) // tr.a) + 1)
    r0, r1 = max(0, int((y1 - tr.f) // tr.e)), min(shape[0], int((y0 - tr.f) // tr.e) + 1)
    if c1 <= c0 or r1 <= r0:
        return None
    m = rasterize([(g, 1)], out_shape=(r1 - r0, c1 - c0), transform=tr * Affine.translation(c0, r0), all_touched=True,
                  dtype="uint8").astype(bool)
    return ((slice(r0, r1), slice(c0, c1)), m) if m.any() else None


def _ramp(f: dict, d: np.ndarray, tr, crs) -> int:
    from pyproj import Transformer
    p = f["properties"]
    (x0, y0), (x1, y1) = f["geometry"]["coordinates"][0][:2], f["geometry"]["coordinates"][-1][:2]
    t = Transformer.from_crs(4326, crs, always_xy=True)
    (ax, bx), (ay, by) = t.transform([x0, x1], [y0, y1])
    L, w = float(np.hypot(bx - ax, by - ay)), float(p["width_m"])
    lo, hi = (min(ax, bx) - w, min(ay, by) - w), (max(ax, bx) + w, max(ay, by) + w)
    c0, c1 = max(0, int((lo[0] - tr.c) // tr.a)), min(d.shape[1], int((hi[0] - tr.c) // tr.a) + 1)
    r0, r1 = max(0, int((hi[1] - tr.f) // tr.e)), min(d.shape[0], int((lo[1] - tr.f) // tr.e) + 1)
    if c1 <= c0 or r1 <= r0:
        return 0
    cc, rr = np.meshgrid(np.arange(c0, c1) + 0.5, np.arange(r0, r1) + 0.5)
    x, y = tr.c + cc * tr.a - ax, tr.f + rr * tr.e - ay
    ux, uy = (bx - ax) / L, (by - ay) / L
    s, off = x * ux + y * uy, x * uy - y * ux            # along the line; across it, positive to the right (east of a line going north)
    if uy < 0:
        off = -off
    off = off if p["side"] == "east" else -off
    past = np.maximum(np.maximum(-s, s - L), 0)
    k = np.where(off >= 0, np.clip(1 - np.hypot(off, past) / w, 0, 1), 0)
    v = d[r0:r1, c0:c1]
    m = (k > 0) & (v >= p["from_cm"])
    v[m] = np.minimum(v[m] + np.rint(p["raise_cm"] * k[m]), 1500).astype(np.int16)       # 1500 = grid.CAP_CM
    return int(m.sum())


def apply(code: str, depth: np.ndarray, route: np.ndarray, tr, crs, feats: list[dict] | None = None) -> int:
    """The list on one tile's estimate (band 1) and routing band (band 3), cm, in place; the number of pixels changed."""
    n = 0
    feats = load() if feats is None else feats
    order = {"ramp": 0, "cap": 1, "blank": 2}                                         # caps win over ramps, blanks over both
    for f in sorted(feats, key=lambda q: order.get(q["properties"]["kind"], 3)):
        p = f["properties"]
        if p["kind"] == "ramp":
            n += _ramp(f, depth, tr, crs) if code in p["tiles"] else 0
        elif p["kind"] == "cap":
            b = _burn(f["geometry"], crs, tr, depth.shape)
            if b is None:
                continue
            w, m = b
            for i, a in enumerate((depth, route)):
                v = a[w]
                k = m & (v > p["max_cm"])
                v[k] = p["max_cm"]
                n += int(k.sum()) if i == 0 else 0
        elif p["kind"] == "blank":
            b = _burn(f["geometry"], crs, tr, depth.shape)
            if b is None:
                continue
            w, m = b
            n += int((m & (depth[w] != NODATA)).sum())
            depth[w][m] = route[w][m] = NODATA
        else:
            raise ValueError(f"depth corrections: unknown kind {p['kind']!r}")
    return n


# ---------------------------------------------------------------- the search

def is_open(est: np.ndarray, route: np.ndarray, ft: float, rule: str = "map") -> np.ndarray:
    """Open to a boat of ft (decisions 0050, 0051): the estimate less 1 ft, or less 2 ft where the routing band is empty.
    map: read off the drawn depth. router: as the raster stores it, whole dm rounded to the safe side (layers.route_values), so a 5 ft boat
    needs 6.25 ft and not 6.0. The two do not cross their limits at the same places, so search() asks both."""
    if rule == "router":
        a = math.ceil(math.ceil(round(ft * FT_CM / 10, 6)) * 10 + FT_CM)
        b = math.ceil(a + FT_CM)
    else:
        a, b = round((ft + 1) * FT_CM), round((ft + 2) * FT_CM)
    return ((route > 0) & (est >= a)) | ((route == NODATA) & (est >= b))


def opened(est, route, old, xy, laser_cm, tr, res: int, drafts=DRAFTS, rule: str = "map") -> list[dict]:
    """Places of one tile open on (est, route), not on old = (est, route), that the laser calls too shallow.
    xy (n, 2), laser_cm: laser positions in the tile's CRS and depths under MLLW. Two ways to be contradicted, both on at least MIN_POINTS
    readings within NEAR_M whose median is under the draft:
      patch  all readings near the whole opened patch: the whole patch is given back. Only where the older layer had a depth: a
             patch of newly drawn water can be a whole bank, and a few readings at its shore say nothing about the rest;
      spot   the readings near one reading that itself lies on opened water: the patch within SPOT_M of it."""
    from scipy import ndimage as ndi
    from scipy.spatial import cKDTree
    out = []
    if not len(xy):
        return out
    T = cKDTree(xy)
    r = ((xy[:, 1] - tr.f) // tr.e).astype(int)
    c = ((xy[:, 0] - tr.c) // tr.a).astype(int)
    pad = int(np.ceil(NEAR_M / res)) + 1
    for ft in drafts:
        lim = ft * FT_CM
        op = is_open(est, route, ft, rule) & ~is_open(*old, ft, rule)
        low = np.flatnonzero(laser_cm < lim)
        near = [i for i in low if op[max(0, r[i] - pad):r[i] + pad + 1, max(0, c[i] - pad):c[i] + pad + 1].any()]
        if not near:
            continue
        lab, _ = ndi.label(op, np.ones((3, 3)))
        ids = set()
        for i in near:
            ids |= set(np.unique(lab[max(0, r[i] - pad):r[i] + pad + 1, max(0, c[i] - pad):c[i] + pad + 1]).tolist())
        box = ndi.find_objects(lab)
        for k in sorted(ids - {0}):
            w = box[k - 1]
            m = lab[w] == k
            rr, cc = np.nonzero(m)
            cx, cy = tr.c + (cc + w[1].start + 0.5) * tr.a, tr.f + (rr + w[0].start + 0.5) * tr.e
            C = cKDTree(np.column_stack([cx, cy]))
            q = np.flatnonzero((xy[:, 0] > cx.min() - NEAR_M) & (xy[:, 0] < cx.max() + NEAR_M)
                               & (xy[:, 1] > cy.min() - NEAR_M) & (xy[:, 1] < cy.max() + NEAR_M))
            q = q[np.isfinite(C.query(xy[q], distance_upper_bound=NEAR_M)[0])]
            had = np.mean(old[0][w][m] > 0) > 0.5
            if had and len(q) >= MIN_POINTS and np.median(laser_cm[q]) < lim:
                out.append({"ft": ft, "how": "patch", "rows": rr + w[0].start, "cols": cc + w[1].start, "laser": q})
                continue
            on = q[lab[r[q].clip(0, op.shape[0] - 1), c[q].clip(0, op.shape[1] - 1)] == k]
            bad = [i for i in on if laser_cm[i] < lim for nb in [T.query_ball_point(xy[i], NEAR_M)]
                   if len(nb) >= MIN_POINTS and np.median(laser_cm[nb]) < lim]
            if not bad:
                continue
            hit = np.isfinite(cKDTree(xy[bad]).query(np.column_stack([cx, cy]), distance_upper_bound=SPOT_M)[0])
            sub = np.zeros((m.shape[0] + 2, m.shape[1] + 2), bool)
            sub[rr[hit] + 1, cc[hit] + 1] = True
            sl, ns = ndi.label(sub, np.ones((3, 3)))
            for j in range(1, ns + 1):                     # spots apart from each other get a depth of their own
                a, b = np.nonzero(sl == j)
                a, b = a - 1 + w[0].start, b - 1 + w[1].start
                d = cKDTree(np.column_stack([tr.c + (b + 0.5) * tr.a, tr.f + (a + 0.5) * tr.e]))
                own = [i for i in bad if d.query(xy[i])[0] <= SPOT_M]
                if own:
                    nb = np.unique(np.concatenate([T.query_ball_point(xy[i], NEAR_M) for i in own])).astype(int)
                    out.append({"ft": ft, "how": "spot", "rows": a, "cols": b, "laser": nb})
    return out


def support_cm(laser_cm: np.ndarray) -> int:
    """The depth the readings support: three of four reach it; at least 1 cm (0 would mean land)."""
    return max(1, int(np.floor(np.percentile(laser_cm, SUPPORT_Q))))


def _polygon(rows, cols, tr, crs) -> dict:
    """The outline of the pixels, lon / lat."""
    import shapely
    from pyproj import Transformer
    from rasterio.features import shapes
    from rasterio.transform import Affine
    r0, c0 = rows.min(), cols.min()
    m = np.zeros((rows.max() - r0 + 1, cols.max() - c0 + 1), np.uint8)
    m[rows - r0, cols - c0] = 1
    # 4-connected shapes touching at corners become parts of one MultiPolygon
    g = shapely.MultiPolygon([shapely.geometry.shape(s) for s, v in shapes(m, mask=m.astype(bool), transform=tr * Affine.translation(c0, r0))])
    t = Transformer.from_crs(crs, 4326, always_xy=True)
    g = shapely.transform(g, lambda c: np.round(np.column_stack(t.transform(c[:, 0], c[:, 1])), 7))
    return json.loads(shapely.to_geojson(g))


def check_laser(p, region_id: str | None = None):
    """The laser table (track, date, lat, ...) without the stretches of rules.sdb.check_dropped_passes."""
    keep = np.ones(len(p), bool)
    for s in settings(region_id).check_dropped_passes:
        track, date, south, north = s.split(":")
        keep &= ~((p.track.astype(str) == track) & (p.date.astype(str).str[:10] == date)
                  & p.lat.between(float(south), float(north))).to_numpy()
    return p[keep]


def _tile_job(a) -> list[dict]:
    """The proposals of one raster of the new layer against every older one."""
    import pandas as pd
    import rasterio
    from pyproj import Transformer
    from . import grid
    rid, new, olds, laser, code, sub, st = a
    use(rid)
    res = 10 if sub.endswith("10") else 20
    f = Path(laser) / f"{code}.pkl"
    if not f.exists():
        return []
    with rasterio.open(Path(new) / sub / f"{code}.tif") as ds:
        est, route, tr, crs = ds.read(1), ds.read(3), ds.transform, ds.crs
    p = check_laser(pd.read_pickle(f))
    fwd = Transformer.from_crs(4326, crs, always_xy=True)
    xy = np.column_stack(fwd.transform(p.lon.values, p.lat.values))
    b = rasterio.transform.array_bounds(*est.shape, tr)
    k = (xy[:, 0] > b[0]) & (xy[:, 0] < b[2]) & (xy[:, 1] > b[1]) & (xy[:, 1] < b[3])
    p, xy = p[k], xy[k]
    laser_cm = (p.y.values - grid.tile_z0(code, 20, st)) * 100.0
    out = []
    for name, root in olds:
        fo = next((q for q in (Path(root) / sub / f"{code}.tif", Path(root) / "depth-route" / f"{code}.tif")
                   if q.exists() and (res == 20 or q.parent.name == sub)), None)
        if fo is None:                                  # the older layer drew nothing here at this resolution: all of it is new
            old = (np.full(est.shape, NODATA, np.int16),) * 2
        else:
            with rasterio.open(fo) as ds:
                old = ds.read(1), ds.read(3)
        for h in [q for rule in ("map", "router") for q in opened(est, route, old, xy, laser_cm, tr, res, rule=rule)]:
            q, r, c = h["laser"], h["rows"], h["cols"]
            i = int(np.argmin((r - r.mean()) ** 2 + (c - c.mean()) ** 2))
            lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(tr.c + (c[i] + 0.5) * tr.a, tr.f + (r[i] + 0.5) * tr.e)
            was = old[0][r, c]
            was = was[was > 0]
            z = p.iloc[q]
            out.append({"type": "Feature", "geometry": _polygon(r, c, tr, crs), "properties": {
                "kind": "cap", "max_cm": support_cm(laser_cm[q]), "boat_ft": h["ft"], "against": name, "how": h["how"], "tile": code,
                "res_m": res, "lon": round(lon, 5), "lat": round(lat, 5), "km2": round(len(r) * res * res / 1e6, 4),
                "was_ft": round(float(np.median(was)) / FT_CM, 1) if len(was) else None,
                "map_ft": round(float(np.median(est[r, c])) / FT_CM, 1), "laser_n": int(len(q)),
                "laser_ft": round(float(np.median(laser_cm[q])) / FT_CM, 1),
                "passes": sorted({f"{t}:{d}" for t, d in zip(z.track, z.date)})}})
    return out


def merge(props: list[dict]) -> list[dict]:
    """Proposals that overlap (another draft, resolution, tile or older layer) become one feature with the least depth."""
    import shapely
    left = [(shapely.geometry.shape(f["geometry"]).buffer(0), dict(f["properties"])) for f in props]
    out = []
    while left:
        g, p = left.pop(0)
        grown = True
        while grown:
            grown = False
            for i, (h, q) in enumerate(left):
                if g.intersects(h):
                    g = g.union(h)
                    big = p if p["km2"] >= q["km2"] else q
                    p = {**big, "max_cm": min(p["max_cm"], q["max_cm"]), "laser_ft": min(p["laser_ft"], q["laser_ft"]),
                         "laser_n": max(p["laser_n"], q["laser_n"]), "boat_ft": sorted({*np.atleast_1d(p["boat_ft"]).tolist(), *np.atleast_1d(q["boat_ft"]).tolist()}),
                         "against": sorted({*np.atleast_1d(p["against"]).tolist(), *np.atleast_1d(q["against"]).tolist()}),
                         "passes": sorted({*p["passes"], *q["passes"]})}
                    left.pop(i)
                    grown = True
                    break
        p["boat_ft"], p["against"] = np.atleast_1d(p["boat_ft"]).tolist(), np.atleast_1d(p["against"]).tolist()
        g = shapely.set_precision(g, 1e-7)
        p["km2"] = round(shapely.area(shapely.transform(g, lambda c: np.column_stack(
            [c[:, 0] * 111.32 * np.cos(np.radians(p["lat"])), c[:, 1] * 110.8]))), 4)
        out.append({"type": "Feature", "properties": p, "geometry": json.loads(shapely.to_geojson(g))})
    return out


def search(new: Path, olds: list[tuple[str, Path]], laser: Path, workers: int = 2, log=print) -> list[dict]:
    """Every contradicted place of the layer `new` (sdb folder with depth/, depth10/) against each older layer (name, folder);
    laser: one <tile>.pkl per tile with lon, lat, y (m under mean sea level), track, date."""
    import concurrent.futures as cf
    from . import grid
    st = grid.station_z0()
    jobs = [(region(), str(new), [(n, str(p)) for n, p in olds], str(laser), f.stem, sub, st) for sub in ("depth", "depth10")
            for f in sorted((Path(new) / sub).glob("*.tif")) if not f.stem.endswith(".tmp")]
    out = []
    with cf.ProcessPoolExecutor(workers) as ex:
        for j, r in zip(jobs, ex.map(_tile_job, jobs)):
            if r:
                log(f"  {j[4]} {j[5]}: {len(r)}")
            out += r
    return out


def apply_all(src: Path, dst: Path, log=print) -> dict:
    """Rasters already built, with the list applied: what a new `grid` run writes. Tiles the list does not touch are linked."""
    import os
    import shutil
    import rasterio
    feats, rep = load(), {}
    for sub in ("depth", "depth10"):
        (dst / sub).mkdir(parents=True, exist_ok=True)
        for f in sorted((src / sub).glob("*.tif")):
            with rasterio.open(f) as ds:
                a, prof, tr, crs = ds.read(), ds.profile, ds.transform, ds.crs
            n = apply(f.stem, a[0], a[2], tr, crs, feats)
            a[1][a[0] == NODATA] = 0
            o = dst / sub / f.name
            o.unlink(missing_ok=True)
            if not n:
                os.symlink(f.resolve(), o)
                continue
            tmp = o.with_suffix(".tmp.tif")
            with rasterio.open(tmp, "w", **prof) as ds:
                ds.write(a)
            tmp.replace(o)
            rep[f"{sub}/{f.stem}"] = n
            log(f"  {sub}/{f.stem}: {n} pixels")
        if (src / sub / "grid-report.json").exists():
            shutil.copyfile(src / sub / "grid-report.json", dst / sub / "grid-report.json")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.sdb.corrections")
    ap.add_argument("--region", default="bahamas")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--new", type=Path, required=True)
    s.add_argument("--old", action="append", required=True, help="name=folder of an older layer; repeat for more")
    s.add_argument("--laser", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--workers", type=int, default=2)
    p = sub.add_parser("apply")
    p.add_argument("--src", type=Path, required=True)
    p.add_argument("--dst", type=Path, required=True)
    a = ap.parse_args(argv)
    use(a.region)
    if a.cmd == "apply":
        print(json.dumps(apply_all(a.src, a.dst)))
        return 0
    olds = [(q.split("=", 1)[0], Path(q.split("=", 1)[1])) for q in a.old]
    f = merge(search(a.new, olds, a.laser, a.workers, lambda *x: print(*x, flush=True)))
    small = [q for q in f if q["properties"]["km2"] < MIN_KM2 * 0.99]
    f = [q for q in f if q["properties"]["km2"] >= MIN_KM2 * 0.99]
    print(f"left out: {len(small)} specks under {MIN_KM2 * 1e6:g} m2, {sum(q['properties']['km2'] for q in small):.4f} km2 in all")
    a.out.write_text(json.dumps({"type": "FeatureCollection", "features": f}, indent=1), encoding="utf-8")
    print(f"{len(f)} places, {sum(q['properties']['km2'] for q in f):.3f} km2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
