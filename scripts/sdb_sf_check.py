"""The South Florida satellite-depth check (docs/research/2026-12-28-sf-satellite-depths-check.md; pg-run #1221).

    python scripts/sdb_sf_check.py diag       # every tile's estimate before the chart gate, failed tiles too: sdb/diag/ (never shipped)
    python scripts/sdb_sf_check.py tables     # check C, charts, gain and router figures: sdb/sf-check.json
    python scripts/sdb_sf_check.py squares    # curated/south-florida-sdb-squares.geojson: where Florida Bay is drawn (0052)

Run after `gisnav.sdb refl|atl24|fit|grid --region south-florida` and scripts/sdb_sf_truth.py. The pass lines are those
written in the report before the first result.
"""
from __future__ import annotations

import json
import sys

import numpy as np

import sdb_sf_areas as A
import sdb_sf_truth as TR
from gisnav import inferred, paths, sdb
from gisnav.sdb import grid, model, refl

BANDS = [(0, 1), (1, 2), (2, 3), (3, 5), (5, 8), (8, 12)]
LINES = {"pass": dict(mae=0.50, p90=1.50, bias=0.30, danger=0.02, over1=0.05),
         "near": dict(mae=0.60, p90=1.80, bias=0.40, danger=0.02, over1=0.08)}
MIN_CELLS, MIN_SQUARES = 2500, 3
KM2 = TR.RES ** 2 / 1e6


def diag_path(code):
    p = model.workdir() / "diag"
    p.mkdir(exist_ok=True)
    return p / f"{code}.tif"


def diag(log=print):
    import joblib
    rep = json.loads(model.run_file("fit-report.json").read_text())["tiles"]
    models, st = joblib.load(model.run_file("models.joblib")), grid.station_z0()
    for code, row in sorted(rep.items()):
        loc = row["model"] == "local"
        r = grid.predict_tile(code, models[code] if loc else models["pooled"], 5, grid.tile_z0(code, 20, st), False,
                              models["pooled"] if loc else None, out_path=diag_path(code))
        log(code, row["verdict"], row["model"], r["water_km2"], "km2, depth pct", r["depth_pct_m"])


def window(ds):
    """(row, col) of a 17N tile raster's corner on the common grid."""
    return int(round((TR.Y1 - ds.transform.f) / TR.RES)), int(round((ds.transform.c - TR.X0) / TR.RES))


def on_grid(path, band=1):
    """(r0, c0, array) of a tile raster cut to the common grid; the one zone-16 tile is resampled (nearest)."""
    import rasterio
    from rasterio.warp import reproject, transform_bounds
    with rasterio.open(path) as ds:
        if ds.crs.to_epsg() == 32617:
            a, (r, c) = ds.read(band), window(ds)
        else:
            b = transform_bounds(ds.crs, 32617, *ds.bounds)
            c, r = int((b[0] - TR.X0) // 20), int((TR.Y1 - b[3]) // 20)
            a = np.full((int((b[3] - b[1]) // 20) + 1, int((b[2] - b[0]) // 20) + 1), grid.NODATA, np.int16)
            from rasterio.transform import Affine
            reproject(ds.read(band), a, src_transform=ds.transform, src_crs=ds.crs, dst_crs="EPSG:32617", src_nodata=grid.NODATA,
                      dst_transform=Affine(20, 0, TR.X0 + c * 20, 0, -20, TR.Y1 - r * 20), dst_nodata=grid.NODATA)
    r1, c1 = max(r, 0), max(c, 0)
    a = a[r1 - r:max(0, TR.NR - r), c1 - c:max(0, TR.NC - c)]
    return r1, c1, a


def wanted():
    """Cells of the water that is to get depths (sdb.mask: charted shallower than 18 m), as sdb.layers cuts it."""
    import geopandas as gpd
    import pyogrio
    from rasterio.features import rasterize
    g = pyogrio.read_dataframe(paths.mask_gpkg("south-florida"), layer="shallow", columns=[]).to_crs(32617)
    return rasterize(((q, 1) for q in g.geometry.values), out_shape=(TR.NR, TR.NC), transform=TR.transform(), fill=0, dtype="uint8") > 0


def mosaic(paths_, band=1):
    """Shallower of the tiles where they overlap, as the product does; cm int16, NODATA none, 0 not water."""
    m = np.full((TR.NR, TR.NC), grid.NODATA, np.int16)
    for p in paths_:
        r, c, a = on_grid(p, band)
        s = m[r:r + a.shape[0], c:c + a.shape[1]]
        k = (a != grid.NODATA) & ((s == grid.NODATA) | (a < s))
        s[k] = a[k]
    return m


def metrics(e, y, sq=None) -> dict:
    """e estimate, y truth (m under MLLW). Errors are e - y: plus is deeper than the truth, the dangerous side."""
    d = e - y
    k = (y >= 1) & (y < 10)
    out = {"n": int(k.sum()), "km2": round(float(k.sum()) * KM2, 1)}
    if sq is not None:
        out["squares"] = int(len(np.unique(sq[k])))
    if k.sum() >= 30:
        x = d[k]
        out.update(mae=round(float(np.median(np.abs(x))), 2), p90=round(float(np.percentile(np.abs(x), 90)), 2),
                   bias=round(float(np.median(x)), 2))
    s = y < 3
    out["danger"] = round(float(np.mean(e[s] > 5)), 4) if s.sum() >= 30 else None
    s = (y >= 0.5) & (y < 3)
    out["over1"] = round(float(np.mean(d[s] > 1)), 4) if s.sum() >= 30 else None
    row = lambda q: {"km2": round(float(q.sum()) * KM2, 1), "bias": round(float(np.median(d[q])), 2),
                     "mae": round(float(np.median(np.abs(d[q]))), 2), "p90": round(float(np.percentile(np.abs(d[q]), 90)), 2),
                     "deeper_1m": round(float(np.mean(d[q] > 1)), 4), "deeper_05m": round(float(np.mean(d[q] > 0.5)), 4),
                     "n": int(q.sum())}
    out["by_true"] = {f"{lo}-{hi}": row(q) for lo, hi in BANDS if (q := (y >= lo) & (y < hi)).sum() >= 100}
    out["by_shown"] = {f"{lo}-{hi}": row(q) for lo, hi in BANDS if (q := (e >= lo) & (e < hi)).sum() >= 100}
    return out


def verdict(m: dict) -> str:
    if m["n"] < MIN_CELLS or m.get("squares", 99) < MIN_SQUARES:
        return "not tested"
    for name, li in LINES.items():
        if (m["mae"] <= li["mae"] and m["p90"] <= li["p90"] and abs(m["bias"]) <= li["bias"]
                and (m["danger"] or 0) <= li["danger"] and (m["over1"] or 0) <= li["over1"]):
            return name
    return "fail"


def squares():
    i, j = np.indices((TR.NR // 250 + 1, TR.NC // 250 + 1))
    q = (i * 1000 + j).astype(np.int32)
    return np.repeat(np.repeat(q, 250, 0), 250, 1)[:TR.NR, :TR.NC]


def per_area(est, truth, area, sq, codes=None):
    """metrics per water area (and all together) where the estimate shows water and the truth has a depth."""
    k = (est > 0) & (truth > 0)
    e, y, a, s = est[k] / 100.0, truth[k], area[k], sq[k]
    out = {}
    for i, name in enumerate(A.NAMES):
        q = a == i + 1
        if q.sum() >= 100:
            out[name] = metrics(e[q], y[q], s[q])
            out[name]["verdict"] = verdict(out[name])
    if len(y) >= 100:
        out["all"] = metrics(e, y, s)
        out["all"]["verdict"] = verdict(out["all"])
    return out


def chart_rows(est, sg, area):
    """Estimate minus charted sounding per area and band; sg: (row, col, depth m)."""
    r, c, dep = sg
    v = est[r, c]
    k = (v > 0) & (dep >= 0) & (dep < grid.CHART_MAX_M)
    d, dep, a = v[k] / 100.0 - dep[k], dep[k], area[r[k], c[k]]
    st = lambda q: {"n": int(q.sum()), "bias": round(float(np.median(d[q])), 2), "mae": round(float(np.median(np.abs(d[q]))), 2),
                    "p90": round(float(np.percentile(np.abs(d[q]), 90)), 2), "deeper_1m": round(float(np.mean(d[q] > 1)), 3)}
    out = {}
    for i, name in enumerate([*A.NAMES, "all"]):
        q = (a == i + 1) if name != "all" else np.ones(len(d), bool)
        if q.sum() >= 10:
            out[name] = {**st(q), "bands": {f"{lo}-{hi}": st(b) for lo, hi in BANDS if (b := q & (dep >= lo) & (dep < hi)).sum() >= 10}}
    return out


def tables(log=print):
    import geopandas as gpd
    from pyproj import Transformer
    from rasterio.features import rasterize
    from scipy.ndimage import distance_transform_edt
    from gisnav.depthconf import WIDE_M, WIDE_TOP_M
    T, shape = TR.transform(), (TR.NR, TR.NC)
    z = np.load(TR.out_dir() / "truth.npz")
    laser, src, sonar = z["laser"], z["src"], z["sonar"]
    area, sq, want = A.codes(T, "EPSG:32617", shape), squares(), wanted()
    laser, sonar = np.where(want, laser, np.nan), np.where(want, sonar, np.nan)
    rep = json.loads(model.run_file("fit-report.json").read_text())["tiles"]
    s = grid.chart_soundings()
    x, y = Transformer.from_crs(4326, 32617, always_xy=True).transform(s[:, 0], s[:, 1])
    r, c = np.floor((TR.Y1 - y) / 20).astype(int), np.floor((x - TR.X0) / 20).astype(int)
    k = (r >= 0) & (r < TR.NR) & (c >= 0) & (c < TR.NC)
    sg = (r[k], c[k], s[k, 2])
    out = {"tiles": {}, "areas": {}}
    for code in sorted(rep):
        row = {}
        for tag, p in (("before_gate", diag_path(code)), ("final", grid.tile_path(code))):
            if not p.exists():
                continue
            r0, c0, a = on_grid(p)
            w = (slice(r0, r0 + a.shape[0]), slice(c0, c0 + a.shape[1]))
            a = np.where(want[w], a, grid.NODATA)
            t = (a > 0) & (laser[w] > 0)
            row[tag] = {"water_km2": round(float((a > 0).sum()) * KM2, 1),
                        "area_km2": {n: round(float(((a > 0) & (area[w] == i + 1)).sum()) * KM2, 1) for i, n in enumerate(A.NAMES)},
                        "laser_share": round(float(t.sum() / max(1, (a > 0).sum())), 3),
                        "laser": per_area(a, laser[w], area[w], sq[w]), "sonar": per_area(a, sonar[w], area[w], sq[w])}
            q = (sg[0] >= r0) & (sg[0] < r0 + a.shape[0]) & (sg[1] >= c0) & (sg[1] < c0 + a.shape[1])
            row[tag]["chart"] = chart_rows(a, (sg[0][q] - r0, sg[1][q] - c0, sg[2][q]), area[w])
        out["tiles"][code] = row
        log(code, {t: {n: (m["verdict"], m.get("mae"), m.get("p90"), m.get("bias"), m["danger"], m["over1"], m["km2"])
                       for n, m in v["laser"].items()} for t, v in row.items()})
    # what the pack could show: no reading within 250 m, inside a charted depth area, held within its limits (0049)
    full = paths.work("south-florida", "marine") / "marine-full.gpkg"
    bbox = (-83.15, 24.35, -79.95, 26.35)
    pad = tuple(np.add(bbox, (-0.02, -0.02, 0.02, 0.02)))
    g = inferred.load_readings(full, pad).to_crs(32617)
    miss = distance_transform_edt(rasterize(((q, 1) for q in g.values), out_shape=shape, transform=T, fill=0, all_touched=True,
                                            dtype="uint8") == 0).astype(np.float32) * 20 > inferred.MISSING_M
    bands = inferred.depth_bands(full, pad).to_crs(32617).reset_index(drop=True)
    bounds = (TR.X0, TR.Y1 - TR.NR * 20, TR.X0 + TR.NC * 20, TR.Y1)
    lo, hi = inferred.band_limits(bands, bounds, TR.NC, TR.NR)
    wide = (lo >= 0) & (lo < WIDE_TOP_M * 100) & (hi - lo >= WIDE_M * 100)
    shallow = want
    pre = mosaic([diag_path(c) for c in rep])
    fin = mosaic([p for c in rep if (p := grid.tile_path(c)).exists()])
    rt = mosaic([p for c in rep if (p := grid.tile_path(c)).exists()], 3)
    for m in (pre, fin, rt):
        m[~want] = grid.NODATA
    np.savez_compressed(model.workdir() / "sf-mosaics.npz", pre=pre, fin=fin, rt=rt, lo=lo, hi=hi,
                        miss=miss, area=area)
    km = lambda m: {**{n: round(float((m & (area == i + 1)).sum()) * KM2, 1) for i, n in enumerate(A.NAMES)},
                    "all": round(float(m.sum()) * KM2, 1)}
    draw = (fin > 0) & miss & (lo >= 0)
    shown = np.where(draw, np.clip(fin, lo, np.maximum(hi, lo)), 0).astype(np.int32)
    mid = np.where(draw, (lo + np.minimum(hi, 1500 + 0 * hi)) // 2, 0).clip(0)
    out["gain_km2"] = {"charted_under_18m": km(shallow), "no_reading_within_250m": km(shallow & miss), "estimate_all_tiles": km(pre > 0),
                       "estimate_after_gates": km(fin > 0), "would_be_drawn": km(draw), "would_be_drawn_all_tiles": km((pre > 0) & miss & (lo >= 0)),
                       "drawn_estimate_outside_its_charted_band": km(draw & ((fin < lo) | (fin > hi)))}
    out["router_km2"] = {"wide_bands": km(wide), "wide_no_reading": km(wide & miss), "wide_from_0_ft": km(wide & (lo == 0)),
                         "wide_with_estimate": km(wide & (miss | (lo == 0)) & (fin > 0)),
                         "wide_with_routing_estimate": km(wide & (miss | (lo == 0)) & (rt > 0)),
                         "of_it_estimate_less_1ft_over_shoal_limit": km(wide & (miss | (lo == 0)) & (rt > 0) & (fin - 30 > lo))}
    log(json.dumps(out["gain_km2"], indent=1))
    log(json.dumps(out["router_km2"], indent=1))
    out["areas"] = {"before_gate": per_area(pre, laser, area, sq), "final": per_area(fin, laser, area, sq),
                    "final_sonar": per_area(fin, sonar, area, sq), "before_gate_sonar": per_area(pre, sonar, area, sq),
                    "drawn_as_shown": per_area(shown, laser, area, sq),
                    "drawn_raw": per_area(np.where(draw, fin, 0), laser, area, sq),
                    "same_cells_chart_band_middle": per_area(mid, laser, area, sq),
                    "same_cells_chart_shoal_limit": per_area(np.where(draw, np.maximum(lo, 1), 0), laser, area, sq),
                    "chart_before_gate": chart_rows(pre, sg, area), "chart_final": chart_rows(fin, sg, area)}
    wet = pre > 0
    out["truth"] = {"laser_km2_by_area": km(laser > 0), "sonar_km2_by_area": km(sonar > 0), "water_with_laser": km(wet & (laser > 0)),
                    "water": km(wet), "by_source_km2": {n: round(float(((src == i + 1) & (laser > 0)).sum()) * KM2, 1) for i, n in
                                                        enumerate([*(q[0] for q in TR.SURVEYS), "cudem-laser"])}}
    (model.workdir() / "sf-check.json").write_text(json.dumps(out, indent=1))


MIN_FLOWN = 625                     # laser cells (0.25 km2) that make a 5 km square "flown"


def squares_file(log=print):
    """The 5 km squares of Florida Bay that may be drawn (owner, 2026-12-28): flown by an airborne laser survey (MIN_FLOWN) and in
    agreement with it, i.e. not worse than the near-miss lines of check C on the finished grid. A square with fewer than 30 laser cells
    1-10 m deep (all bank) is judged on all its depths. Each is cut to the Florida Bay outline of sdb_sf_areas."""
    import geopandas as gpd
    import shapely
    z = np.load(model.workdir() / "sf-mosaics.npz")
    fin, area = z["fin"], z["area"]
    y, sq = np.load(TR.out_dir() / "truth.npz")["laser"], squares()
    bay = (fin > 0) & (area == A.NAMES.index("Florida Bay") + 1)
    draw = bay & z["miss"] & (z["lo"] >= 0)
    k = bay & (y > 0)
    e, t, s = fin[k] / 100.0, y[k], sq[k]
    ids, n = np.unique(s, return_counts=True)
    out = gpd.GeoSeries([shapely.Polygon(A.AREAS["Florida Bay"])], crs=4326).segmentize(0.02).to_crs(32617).iloc[0]
    li, rows = LINES["near"], []
    for q in ids[n >= MIN_FLOWN]:
        m = s == q
        r = metrics(e[m], t[m])
        if r["n"] >= 30:
            d, over = (e[m] - t[m])[(t[m] >= 1) & (t[m] < 10)], r["over1"] or 0
        else:
            d = e[m] - t[m]
            over = float(np.mean(d > 1))
        v = dict(mae=float(np.median(np.abs(d))), p90=float(np.percentile(np.abs(d), 90)), bias=float(np.median(d)), over1=over)
        ok = all(abs(v[c]) <= li[c] for c in v) and (r["danger"] or 0) <= li["danger"]
        i, j = divmod(int(q), 1000)
        box = shapely.box(TR.X0 + j * 5000, TR.Y1 - (i + 1) * 5000, TR.X0 + (j + 1) * 5000, TR.Y1 - i * 5000)
        km = round(float((draw & (sq == q)).sum()) * KM2, 1)
        log(int(q), "ok  " if ok else "FAIL", {c: round(x, 3) for c, x in v.items()}, "laser km2", round(int(m.sum()) * KM2, 1), "drawn km2", km)
        if ok:
            rows.append({"square": int(q), "laser_km2": round(int(m.sum()) * KM2, 1), "median_error_m": round(v["mae"], 2),
                         "p90_error_m": round(v["p90"], 2), "bias_m": round(v["bias"], 2), "drawn_km2": km,
                         "geometry": box.intersection(out)})
    g = gpd.GeoDataFrame(rows, crs=32617)
    f = paths.REPO / "curated" / "south-florida-sdb-squares.geojson"
    g = g.to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-7)
    feats = json.loads(g.to_json(drop_id=True))["features"]
    f.write_text('{"type": "FeatureCollection", "features": [\n' + ",\n".join(json.dumps(q) for q in feats) + "\n]}\n", encoding="utf-8",
                 newline="\n")
    log(len(g), "squares of", int((n >= MIN_FLOWN).sum()), "flown; drawn", round(sum(g.drawn_km2), 1), "km2;", f)


if __name__ == "__main__":
    sdb.use("south-florida")
    for step in sys.argv[1:]:
        {"diag": diag, "tables": tables, "squares": squares_file}[step]()
