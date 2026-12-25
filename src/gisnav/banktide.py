"""Tide on the inner bank (decision 0057): the lag and range west of Andros, and where an ocean-side tide may be wrong.

    python -m gisnav.banktide build --region bahamas     # data/work/<region>/tides/bank.json, shipped by tides.ship()
    python -m gisnav.banktide check --region bahamas     # against the five gauges (needs NOAA's 2018 predictions)

Every NOAA station in the Bahamas stands on an ocean-side shore. North-west of Andros the tide runs hours later and
with half the range (five gauges, June 2018). Geyman and Maloof (2020, PANGAEA 911256, CC BY 4.0) map both, relative to
Fresh Creek. The table's optional key "bank" (routing/tides.json) carries:

  {"station": id of the shifted station, "mean_mm": its mean level above MLLW (mean of its highs and lows),
   "grid": {"w", "n", "dx", "dy", "nx", "ny", "lag": [minutes], "range": [per cent], "weight": [per cent]},
   "inner": {"w", "n", "d", "nx", "ny", "rows": [[start, length, start, length, ...], ...], "from_deep_km"},
   "source", "attribution"}

Grid arrays are row-major from the north-west; values sit at cell centres and are read bilinearly.

Tide at a place with weight w > 0:   h = (1 - w) x ocean(t) + w x (mean + range x (station(t - lag) - mean))
  ocean(t): the nearest station, as everywhere else; station: always Fresh Creek (the maps are relative to it), not
  the nearest one. The range is scaled about the mean level, so the height stays above the same zero as the pack's
  depths (sdb.grid moves mean sea level to MLLW with these same stations).
Weight: 1 where the map's lag is LAG_MIN_H or more, ramping to 0 over the last kilometres at the 3 h line (RAMP_OUT_KM
outside it to RAMP_IN_KM inside), so the shown tide does not jump there. Nothing is applied beyond the ramp.

inner: water whose shortest way over water to the deep ocean is over INNER_KM, away from every NOAA station. There the
app says that the figure is the ocean-side tide. INNER_KM = 8: on the one bank with a map, the lag passes 2 h (median)
at 8-10 km from the deep edge, and is under 1 h at 4-6 km.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from . import paths

SOURCE = "geyman-maloof-andros"
FILES = {"phase.tif": "a94d363a5cc00ec6fab9380cae1eebd048eaac7c2f84832559a9026442970d0c",
         "amplitude.tif": "33a571ed0b30ceda8bb325cb780ee1f4e1b463d6cac7c36d523ddefeae0ba7b8"}
BASE_URL = "https://store.pangaea.de/Publications/GaymanE-MaloofA_2020/"        # spelled so by PANGAEA
ATTRIBUTION = "Bank tide: Geyman and Maloof (2020), PANGAEA, CC BY 4.0"
REGIONS = {"bahamas": {"station": "TEC4613", "utm": 32617}}       # Fresh Creek, Andros Island
REF_AMP_M = 0.93            # the paper's mean tidal amplitude (high to low) at Fresh Creek, its section 2.4
LAG_MIN_H = 3.0
RAMP_OUT_KM, RAMP_IN_KM = 0.5, 1.5
GRID_DEG = 0.005
INNER_KM = 8.0
INNER_DEG = 0.02
STATION_CLEAR_KM = 5.0      # near its own station the station is right
MIN_DEEP_CELLS = 2000       # deep water that counts as ocean (at 0.005 deg): drops holes and basins inside a bank


def staged_file(region_id: str) -> Path:
    return paths.DATA / "work" / region_id / "tides" / "bank.json"


def staged(region_id: str) -> dict | None:
    p = staged_file(region_id)
    return json.loads(p.read_text(encoding="utf-8")) if region_id in REGIONS and p.exists() else None


def source_entry() -> dict:
    return {"id": SOURCE, "name": "Geyman and Maloof (2020): tidal phase and amplitude, NW Andros Island (PANGAEA 911256)",
            "url": "https://doi.org/10.1594/PANGAEA.911256", "licence": "CC BY 4.0",
            "edition": "2020 (gauges June 2018)", "edition_date": "2020", "retrieved": "2026-12-25"}


# ---------------------------------------------------------------- build

def _raw(name: str) -> Path:
    import hashlib

    from . import fetch
    p = fetch.fetch(BASE_URL + name, SOURCE, name)
    got = hashlib.sha256(p.read_bytes()).hexdigest()
    if got != FILES[name]:
        raise RuntimeError(f"{p}: sha256 {got}, expected {FILES[name]}")
    return p


def weight(lag_h: np.ndarray, water: np.ndarray, cell_km: float) -> np.ndarray:
    """0-1 per map cell from the lag map: the ramp across the 3 h line (module docstring). Distances run to the nearest
    water cell on the other side of the line, so a shore or an islet makes no ramp. Only the largest area counts."""
    from scipy import ndimage as nd
    core = np.isfinite(lag_h) & (lag_h >= LAG_MIN_H)
    lab, n = nd.label(core)
    if not n:
        return np.zeros(lag_h.shape)
    core = lab == 1 + int(np.argmax(nd.sum(core, lab, range(1, n + 1))))
    core = nd.binary_fill_holes(core)
    inside = nd.distance_transform_edt(~(water & ~core)) * cell_km        # km from the water outside
    outside = nd.distance_transform_edt(~core) * cell_km
    signed = np.where(core, inside, -outside)
    return np.clip((signed + RAMP_OUT_KM) / (RAMP_OUT_KM + RAMP_IN_KM), 0, 1)


def _fill(a: np.ndarray) -> np.ndarray:
    from scipy import ndimage as nd
    bad = ~np.isfinite(a)
    i = nd.distance_transform_edt(bad, return_distances=False, return_indices=True)
    return a[tuple(i)]


def shift_grid(region_id: str) -> dict:
    """Lag (minutes), range (%) and weight (%) on a GRID_DEG lattice over the maps' weighted area."""
    import geopandas as gpd
    import pyproj
    import rasterio
    from rasterio.features import rasterize
    from scipy import ndimage as nd
    cfg = REGIONS[region_id]
    with rasterio.open(_raw("phase.tif")) as p, rasterio.open(_raw("amplitude.tif")) as a:
        lag, amp, tr, b = p.read(1), a.read(1), p.transform, p.bounds
        if (a.transform, a.shape) != (p.transform, p.shape) or p.crs.to_epsg() != cfg["utm"]:
            raise RuntimeError("phase.tif and amplitude.tif are not on the expected grid")
    # the lattice reaches past the map by the ramp, so pad the maps by 10 cells (1 km)
    k = 10
    lag, amp = (np.pad(x, k, constant_values=np.nan) for x in (lag, amp))
    x0, y0, cell = b.left - k * tr.a, b.top + k * tr.a, tr.a
    to_ll = pyproj.Transformer.from_crs(cfg["utm"], 4326, always_xy=True)
    to_xy = pyproj.Transformer.from_crs(4326, cfg["utm"], always_xy=True)
    marine = gpd.read_file(paths.mask_gpkg(region_id), layer="marine",
                           bbox=(*to_ll.transform(x0, b.bottom - 1000), *to_ll.transform(b.right + 1000, y0)))
    water = rasterize(((g, 1) for g in marine.to_crs(cfg["utm"]).geometry), out_shape=lag.shape,
                      transform=rasterio.transform.from_origin(x0, y0, cell, cell), fill=0, dtype="uint8") > 0
    water |= np.isfinite(lag)                           # the maps' own cells are water
    w = weight(lag, water, cell / 1000)
    lagf, ampf = _fill(lag), _fill(amp)
    r, c = np.nonzero(w > 0)
    lon, lat = to_ll.transform(x0 + (c + 0.5) * cell, y0 - (r + 0.5) * cell)
    d = GRID_DEG
    W, N = math.floor(lon.min() / d) * d - d, math.ceil(lat.max() / d) * d + d
    nx, ny = int(round((lon.max() - W) / d)) + 2, int(round((N - lat.min()) / d)) + 2
    gx, gy = np.meshgrid(W + (np.arange(nx) + 0.5) * d, N - (np.arange(ny) + 0.5) * d)
    X, Y = to_xy.transform(gx, gy)
    at = [(y0 - Y) / cell - 0.5, (X - x0) / cell - 0.5]
    take = lambda q: nd.map_coordinates(nd.uniform_filter(q, 3), at, order=1, mode="nearest")   # noqa: E731
    out = {"w": round(W, 6), "n": round(N, 6), "dx": d, "dy": d, "nx": nx, "ny": ny,
           "lag": np.rint(take(lagf) * 60).astype(int).ravel().tolist(),
           "range": np.rint(take(ampf) / REF_AMP_M * 100).astype(int).ravel().tolist(),
           "weight": np.rint(nd.map_coordinates(w, at, order=1, mode="constant") * 100).astype(int).ravel().tolist()}
    return out


def water_distance_km(water: np.ndarray, ocean: np.ndarray, ky: float, kx: float) -> np.ndarray:
    """Shortest way over water (8 neighbours) from each cell to the ocean, km; NaN on land and in closed water."""
    from scipy import ndimage as nd
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    wet = water | ocean
    ny, nx = wet.shape
    idx = -np.ones(wet.shape, int)
    idx[wet] = np.arange(wet.sum())
    I, J, V = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = idx[:ny - dy, max(0, -dx):nx - max(0, dx)]
        b = idx[dy:, max(0, dx):nx + min(0, dx)]
        ok = (a >= 0) & (b >= 0)
        I.append(a[ok]); J.append(b[ok]); V.append(np.full(int(ok.sum()), math.hypot(dy * ky, dx * kx)))   # noqa: E702
    g = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(int(wet.sum()),) * 2).tocsr()
    edge = idx[ocean & nd.binary_dilation(water & ~ocean, np.ones((3, 3)))]
    out = np.full(wet.shape, np.nan)
    out[wet] = dijkstra(g, directed=False, indices=edge, min_only=True)
    out[ocean] = 0
    out[~np.isfinite(out)] = np.nan
    return out


def inner_area(region_id: str, bbox, stations: list[dict]) -> dict:
    import geopandas as gpd
    from rasterio.features import rasterize
    from rasterio.transform import from_origin
    from scipy import ndimage as nd
    w, s, e, n = bbox
    d = 0.005
    nx, ny = int(round((e - w) / d)), int(round((n - s) / d))
    tr = from_origin(w, n, d, d)
    ras = lambda lyr: rasterize(((g, 1) for g in gpd.read_file(paths.mask_gpkg(region_id), layer=lyr).geometry),  # noqa: E731
                                out_shape=(ny, nx), transform=tr, fill=0, dtype="uint8") > 0
    marine, shallow = ras("marine"), ras("shallow")
    deep = marine & ~shallow
    lab, k = nd.label(deep, np.ones((3, 3)))
    ocean = np.isin(lab, 1 + np.flatnonzero(nd.sum(deep, lab, range(1, k + 1)) > MIN_DEEP_CELLS))
    ky, kx = d * 110.7, d * 111.3 * math.cos(math.radians((s + n) / 2))
    dist = water_distance_km(marine | shallow, ocean, ky, kx)
    # a cell the mask calls land (drying flats, small cays) takes its nearest water's value
    far = _fill(dist) > INNER_KM
    # over real land far from water the answer does not matter; keep the area to within 5 km of water
    far &= nd.distance_transform_edt(~np.isfinite(dist)) * ky < 5
    for q in stations:
        yy, xx = np.ogrid[:ny, :nx]
        far &= np.hypot((xx - (q["lon"] - w) / d) * kx, (yy - (n - q["lat"]) / d) * ky) > STATION_CLEAR_KM
    f = int(round(INNER_DEG / d))
    ny2, nx2 = -(-ny // f), -(-nx // f)
    pad = np.pad(far, ((0, ny2 * f - ny), (0, nx2 * f - nx)))
    m = pad.reshape(ny2, f, nx2, f).mean(axis=(1, 3)) >= 0.5
    rows = []
    for r in m:
        e_ = np.flatnonzero(np.diff(np.concatenate(([0], r.astype(int), [0]))))
        rows.append([int(v) for a, b in zip(e_[::2], e_[1::2]) for v in (a, b - a)])
    return {"w": w, "n": n, "d": INNER_DEG, "nx": nx2, "ny": ny2, "from_deep_km": INNER_KM, "rows": rows}


def build(region_id: str, bbox, log=print) -> dict:
    from . import tides
    table = json.loads(tides.work_file(region_id).read_text(encoding="utf-8"))
    st = next(s for s in table["stations"] if s["id"] == REGIONS[region_id]["station"])
    bank = {"station": st["id"], "mean_mm": round(sum(st["h"]) / len(st["h"])), "grid": shift_grid(region_id),
            "inner": inner_area(region_id, bbox, table["stations"]), "source": SOURCE, "attribution": ATTRIBUTION}
    out = staged_file(region_id)
    out.write_text(json.dumps(bank, separators=(",", ":")), encoding="utf-8")
    g, i = bank["grid"], bank["inner"]
    log(f"bank tide: {g['nx']} x {g['ny']} cells, {sum(v > 0 for v in g['weight'])} with weight; inner bank "
        f"{sum(sum(r[1::2]) for r in i['rows'])} cells; {out.stat().st_size / 1e3:.0f} kB")
    return bank


# ---------------------------------------------------------------- reading (the same rules as viewer/tides.js)

def shift_at(bank: dict, lon: float, lat: float) -> dict | None:
    """{"lag_min", "range", "w"} at a place, bilinear between cell centres; None where the weight is 0."""
    g = bank["grid"]
    x, y = (lon - g["w"]) / g["dx"] - 0.5, (g["n"] - lat) / g["dy"] - 0.5
    i, j = math.floor(x), math.floor(y)
    if i < 0 or j < 0 or i + 1 >= g["nx"] or j + 1 >= g["ny"]:
        return None
    u, v = x - i, y - j
    k = j * g["nx"] + i

    def b(a):
        return (a[k] * (1 - u) + a[k + 1] * u) * (1 - v) + (a[k + g["nx"]] * (1 - u) + a[k + g["nx"] + 1] * u) * v
    w = b(g["weight"]) / 100
    return {"lag_min": b(g["lag"]), "range": b(g["range"]) / 100, "w": w} if w > 0 else None


def is_inner(bank: dict, lon: float, lat: float) -> bool:
    a = bank["inner"]
    c, r = math.floor((lon - a["w"]) / a["d"]), math.floor((a["n"] - lat) / a["d"])
    if not (0 <= c < a["nx"] and 0 <= r < a["ny"]):
        return False
    q = a["rows"][r]
    return any(q[k] <= c < q[k] + q[k + 1] for k in range(0, len(q), 2))


def height(bank: dict, lon: float, lat: float, ocean, station, m: float) -> float:
    """Height (mm) at minute m; ocean(m) the nearest station's height, station(m) the shifted station's."""
    s = shift_at(bank, lon, lat)
    if s is None:
        return ocean(m)
    b = bank["mean_mm"] + s["range"] * (station(m - s["lag_min"]) - bank["mean_mm"])
    return (1 - s["w"]) * ocean(m) + s["w"] * b


# ---------------------------------------------------------------- check against the gauges

GAUGES = {911249: "Joulters", 911250: "N Joulters", 911251: "NW Andros", 911252: "South of Triple Goose Creek",
          911253: "Triple Goose Creek"}
INNER_GAUGES = (911251, 911252, 911253)
GAUGE_UTC_H = 4             # the gauge files read as local summer time (docs/research/2026-12-25-bahamas-sources-review.md)


def read_gauge(path: Path) -> tuple[float, float, np.ndarray, np.ndarray]:
    """(lat, lon, minutes since 1970 UTC, metres), 5-minute means."""
    import io
    import re

    import pandas as pd
    s = path.read_text(encoding="utf-8")
    la, lo = map(float, re.search(r"LATITUDE: ([\d.-]+) \* LONGITUDE: ([\d.-]+)", s).groups())
    g = pd.read_csv(io.StringIO(s.split("*/\n")[1]), sep="\t")
    g.columns = ["t", "h"]
    g = g.set_index(pd.to_datetime(g["t"]))["h"].resample("5min").mean().dropna()
    t = (g.index - pd.Timestamp("1970-01-01")).total_seconds().to_numpy() / 60 + GAUGE_UTC_H * 60
    return la, lo, t, g.to_numpy()


def cosine_series(hilo: list[tuple[int, int]]):
    T, H = (np.array(v, float) for v in zip(*hilo))

    def f(m):
        i = np.clip(np.searchsorted(T, m) - 1, 0, len(T) - 2)
        u = (m - T[i]) / (T[i + 1] - T[i])
        return H[i] + (H[i + 1] - H[i]) * (1 - np.cos(np.pi * u)) / 2
    return f


def check(region_id: str, gauge_dir: Path, log=print) -> dict:
    """rms and worst error (m, means removed: the gauges have no known zero) at the five gauges: as shown before, and
    with the bank tide. Fresh Creek is the nearest station to all five."""
    import datetime as dt

    from . import tides
    bank = staged(region_id)
    out = {}
    for i, name in GAUGES.items():
        la, lo, t, g = read_gauge(gauge_dir / f"{i}.tab")
        a, b = (dt.date(1970, 1, 1) + dt.timedelta(days=int(t[k] // 1440) + d) for k, d in ((0, -2), (-1, 2)))
        preds = tides.fetch_chunk(bank["station"], a, b, sub="check")
        fc = cosine_series([(tides.minutes(r["t"]), round(float(r["v"]) * 1000)) for r in preds])
        s = shift_at(bank, lo, la)
        rec = {"name": name, "shift": s, "inner": is_inner(bank, lo, la)}
        for k, h in (("before", fc(t)), ("after", height(bank, lo, la, fc, fc, t))):
            e = h / 1000 - g
            e = e - e.mean()
            rec[k] = {"rms": round(float(np.sqrt((e ** 2).mean())), 3), "worst": round(float(np.abs(e).max()), 2)}
        out[i] = rec
        log(f"  {name:28s} rms {rec['before']['rms']:.3f} -> {rec['after']['rms']:.3f} m, worst "
            f"{rec['before']['worst']:.2f} -> {rec['after']['worst']:.2f} m, {s}, inner {rec['inner']}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.banktide")
    ap.add_argument("cmd", choices=["build", "check"])
    ap.add_argument("--region", default="bahamas", choices=sorted(REGIONS))
    a = ap.parse_args(argv)
    if a.cmd == "build":
        from . import regions
        build(a.region, regions.get(a.region).box.bbox)
    rep = check(a.region, paths.raw(SOURCE))
    (staged_file(a.region).with_name("bank-check.json")).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
