"""Laser passes checked against each other (decision 0058, which changes the 2026-12-02 ruling of 0032 "all passes stay").

A pass is judged first by something that is not depth: how rough the sea was when it flew. Only a rough pass can fall, and
only in a tile where another date contradicts it. The order is fixed:

1. roughness: per pass, up to three windows of 0.02 deg of latitude at the 1/6, 1/2 and 5/6 points of its kept bins; the
   standard deviation of the photons classed as sea surface (class 41) about the modelled surface, about each beam's own
   mean. The pass's value is the median of its windows.
2. limit(): median + 3 x 1.4826 x MAD of the values of all passes held. No depth, error or score enters it.
3. witnesses: every date of the track in small boxes round the pass's questioned samples (raw/icesat2-atl24/witness, apart from
   bins/: a small box must not pose as a full pass, and witnesses are never fitted or scored).
4. judge(): in one tile, against every other date within NEAR_M: a sample is contradicted when all other dates there differ
   by over DIFF_M, and agrees when one is within SAME_M. The rough pass falls as a whole within the tile when at least MIN_CONTRA
   samples are contradicted and at most MAX_AGREE of the deciding samples agree. A calm pass never falls.

The result is written by hand into regions.yaml (rules.sdb.dropped_passes, "tile:track:date"): a fit reads that list and nothing
else, so no run drops a pass on its own.

    python -m gisnav.sdb passes      # sdb/passes-report.json: roughness of every pass, the limit, every rough pass judged

added passes (raw/icesat2-atl24/bins-extra, same layout as bins/): whole-track dates fetched later for tiles with too few
passes (17RPL, 18RVN). They face the same limit and the same judging. A tile named in rules.sdb.added_dates uses them in its
own fit and score; they never enter the shared (pooled) sample, so no other tile changes.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import io
import json
import time
import zipfile
from pathlib import Path

import numpy as np

from .. import fetch, paths
from . import atl24, region, settings

WINDOW_DEG = 0.02
MIN_SURFACE = 200                   # surface photons a window needs to count
SIGMAS = 3.0
NEAR_M, DIFF_M, SAME_M = 100.0, 2.0, 1.0
MIN_CONTRA, MAX_AGREE = 20, 0.10
BOX_DEG = 0.12


def rough_dir() -> Path:
    p = atl24.root() / "roughness"
    p.mkdir(parents=True, exist_ok=True)
    return p


def witness_dir() -> Path:
    p = atl24.root() / "witness"
    p.mkdir(parents=True, exist_ok=True)
    return p


def photons(track: int, date: str, box, what: str):
    """Every photon of one track and date in a box (DataFrame, empty when there is none). Three tries."""
    import pandas as pd
    q = f"minx={box[0]:.4f}&miny={box[1]:.4f}&maxx={box[2]:.4f}&maxy={box[3]:.4f}"
    url = f"{atl24.API}/icesat2/atl24?date={date}&{q}&trackId={track}&outputFormat=zip"
    for i in range(3):
        raw = atl24._get(url)
        try:
            z = zipfile.ZipFile(io.BytesIO(raw))
            break
        except zipfile.BadZipFile:
            if i == 2:
                raise
            time.sleep(20 * (i + 1))
    fetch.log_download(atl24.SOURCE_ID, url, len(raw), "rest-query", region(), what)
    parts = [pd.read_csv(z.open(n)) for n in z.namelist() if n.endswith(".csv")]
    df = pd.concat(parts) if parts else pd.DataFrame()
    df.attrs["bytes"] = len(raw)
    return df


def surface_scatter(df) -> tuple[int, float | None]:
    """(surface photons, their standard deviation about the modelled surface, each beam's own mean taken out)."""
    s = df[df.class_ph == 41] if len(df) else df
    if not len(s):
        return 0, None
    e = s.ortho_h - s.surface_h
    e = e - e.groupby(s.beam).transform("mean")
    return int(len(s)), float(np.sqrt(np.mean(e.to_numpy() ** 2)))


def windows(g) -> list[tuple[float, tuple[float, float, float, float]]]:
    """The up to three windows of one pass (its kept bins: lon, lat)."""
    la = np.sort(g.lat.to_numpy())
    out = []
    for q in (1 / 6, 1 / 2, 5 / 6):
        c = la[int(q * (len(la) - 1))]
        k = g[(g.lat - c).abs() < WINDOW_DEG / 2]
        out.append((round(q, 2), (float(k.lon.min()) - 0.004, c - WINDOW_DEG / 2, float(k.lon.max()) + 0.004,
                                  c + WINDOW_DEG / 2)))
    return out


def roughness(bins, log=print, workers: int = 3):
    """One row per pass held: track, date, windows, rough (m). Windows are cached one file each."""
    import pandas as pd
    b = bins.sort_values("extra", kind="stable")
    b = b[(b.n >= 5) & (bins.sd < 0.6)]
    jobs = [(int(t), d, q, bb) for (t, d), g in b.groupby(["track", "date"]) for q, bb in windows(g)]

    def one(j):
        t, d, q, bb = j
        f = rough_dir() / f"{t}-{d}-{q}.json"
        if not f.exists():
            what = f"ATL24 surface photons, roughness window {t} {d}"
            df = photons(t, d, bb, what)
            for k in (-1, 1):                       # a pass near midnight UTC is filed under either day
                if not len(df):
                    df = photons(t, str(dt.date.fromisoformat(d) + dt.timedelta(k)), bb, what)
            n, sd = surface_scatter(df)
            f.write_text(json.dumps({"track": t, "date": d, "q": q, "box": list(bb), "n41": n, "sd": sd}),
                         encoding="utf-8", newline="\n")
        return json.loads(f.read_text(encoding="utf-8"))
    with cf.ThreadPoolExecutor(min(workers, 3)) as ex:
        w = pd.DataFrame(list(ex.map(one, jobs)))
    ok = w[(w.n41 >= MIN_SURFACE) & w.sd.notna()]
    g = ok.groupby(["track", "date"]).sd.agg(["size", "median", "min", "max"]).reset_index()
    g.columns = ["track", "date", "windows", "rough", "lo", "hi"]
    return w.drop_duplicates(["track", "date"])[["track", "date"]].merge(g, how="left", on=["track", "date"])


def limit(rough: np.ndarray) -> float:
    r = np.asarray(rough, float)
    r = r[np.isfinite(r)]
    m = float(np.median(r))
    return m + SIGMAS * 1.4826 * float(np.median(np.abs(r - m)))


def witnesses(track: int, date: str, tile: str, pts, log=print, workers: int = 3) -> int:
    """Fetch every other date of the track in boxes of at most BOX_DEG of latitude round pts into witness_dir(); a file per box
    and date, so a rerun asks only for what is missing. Returns the bytes transferred."""
    import pandas as pd
    la = pts.lat.to_numpy()
    edges = la.min() + BOX_DEG * np.arange(int((la.max() - la.min()) / BOX_DEG) + 1)
    jobs = []
    for i, a in enumerate(edges):
        p = pts[(la >= a) & (la < a + BOX_DEG)]
        if len(p):
            box = (p.lon.min() - 0.004, p.lat.min() - 0.002, p.lon.max() + 0.004, p.lat.max() + 0.002)
            jobs += [(i, box, d) for d in atl24.track_dates(track) if not same_pass((track, d), (track, date))]

    def one(j):
        i, box, d = j
        f = witness_dir() / f"{tile}-{track}-{date}-box{i}-{d}.csv.gz"
        if f.exists():
            return 0
        a = photons(track, d, box, f"ATL24 witness of {track} {date} in {tile}")
        n41, sd = surface_scatter(a)
        r = atl24.reduce(a) if len(a) else None
        r = r if r is not None else pd.DataFrame(columns=atl24.COLS)
        atl24._write(r.assign(rough=sd, n41=n41), f)
        return a.attrs["bytes"]
    with cf.ThreadPoolExecutor(min(workers, 3)) as ex:
        n = sum(ex.map(one, jobs))
    log(f"  witnesses of {track} {date} in {tile}: {len(jobs)} box-dates, {n / 1e6:.0f} MB")
    return n


def load_witnesses():
    """All witness bins: track, date, lon, lat, y (depth under the pass's own surface), rough."""
    import pandas as pd
    rows = []
    for f in sorted(witness_dir().glob("*.csv.gz")):
        a = pd.read_csv(f)
        if len(a):
            _, t, rest = f.name[:-7].split("-", 2)
            rows.append(a.assign(track=int(t), date=rest[-10:]))
    if not rows:
        return pd.DataFrame(columns=["track", "date", "lon", "lat", "y", "rough"])
    a = pd.concat(rows, ignore_index=True)
    a = a[(a.n >= 5) & (a.sd < 0.6)]
    return a.assign(y=a.surface_h - a.ortho_h).drop_duplicates(["track", "date", "beam", "k"])


def same_pass(a: tuple[int, str], b: tuple[int, str]) -> bool:
    """One track on dates a day apart is one overflight filed twice (545, 2024-10-21 and -22: the same bins)."""
    return a[0] == b[0] and abs((dt.date.fromisoformat(a[1]) - dt.date.fromisoformat(b[1])).days) <= 1


def judge(pts, others, track: int, date: str) -> dict:
    """pts: the pass's samples in one tile (lon, lat, y); others: bins of any pass (track, date, lon, lat, y)."""
    from scipy.spatial import cKDTree
    kx = 111320.0 * np.cos(np.radians(float(np.mean(pts.lat))))
    best = np.full(len(pts), np.inf)
    hit = np.zeros(len(pts), int)
    dates = {}
    for (t, d), g in others.groupby(["track", "date"]):
        if same_pass((int(t), str(d)), (track, date)):
            continue
        near = cKDTree(np.c_[g.lon * kx, g.lat * 110800.0]).query_ball_point(np.c_[pts.lon * kx, pts.lat * 110800.0], NEAR_M)
        y = g.y.to_numpy()
        dif = np.array([np.median(y[i]) - v if i else np.nan for i, v in zip(near, pts.y.to_numpy())])
        ok = np.isfinite(dif)
        if ok.any():
            hit += ok
            best[ok] = np.minimum(best[ok], np.abs(dif[ok]))
            dates[f"{t} {d}"] = [int(ok.sum()), round(float(np.median(dif[ok])), 2)]
    contra, agree = int((hit > 0)[best > DIFF_M].sum()), int((best <= SAME_M).sum())
    return {"samples": int(len(pts)), "compared": int((hit > 0).sum()), "contradicted": contra, "agree": agree,
            "falls": bool(contra >= MIN_CONTRA and agree <= MAX_AGREE * (contra + agree)), "dates": dates}


def dropped(region_id: str | None = None) -> dict[str, list[tuple[int, str]]]:
    """{tile: [(track, date), ...]} of rules.sdb.dropped_passes."""
    out: dict[str, list[tuple[int, str]]] = {}
    for s in settings(region_id).dropped_passes:
        tile, t, d = s.split(":")
        out.setdefault(tile, []).append((int(t), d))
    return out


def run(log=print, fetch_witnesses: bool = True) -> dict:
    """Roughness of every pass held, the limit, and every pass over it judged tile by tile: sdb/passes-report.json."""
    import pandas as pd
    from scipy.spatial import cKDTree
    from . import model, refl
    bins = atl24.load(extra=True)
    held = bins[~bins.extra]
    r = roughness(held, log)
    lim = limit(r.rough)                            # from the passes held first; added passes face the same limit
    if bins.extra.any():
        e = bins[bins.extra].groupby(["track", "date"]).rough.first().reset_index()
        r = pd.concat([r, e], ignore_index=True)
    rough = r[r.rough > lim].sort_values("rough", ascending=False)
    log(f"passes: {len(r)}, roughness median {r.rough.median():.3f} m, limit {lim:.4f} m; over it: "
        + ", ".join(f"{t}:{d} {v:.3f}" for t, d, v in zip(rough.track, rough.date, rough.rough)))
    b = bins.sort_values("extra", kind="stable")
    b = b[(b.n >= 5) & (b.sd < 0.6)].drop_duplicates(["track", "date", "beam", "k"])
    b = b.assign(y=b.surface_h - b.ortho_h)
    keys = list(zip(rough.track, rough.date))
    out = {"limit": round(lim, 4), "passes": len(r),
           "rough": {f"{t}:{d}": round(v, 4) for t, d, v in zip(rough.track, rough.date, rough.rough)}, "judged": {}}
    cases = []
    for p in sorted(refl.workdir(20).glob("*.tif")):
        if p.stem.endswith(".tmp"):
            continue
        g, _ = model.samples(p.stem, bins)
        cases += [(p.stem, int(t), d, g[(g.track == t) & (g.date == d)][["lon", "lat"]]) for t, d in keys
                  if ((g.track == t) & (g.date == d)).any()]
    if fetch_witnesses:                            # only where the passes held cannot decide
        for tile, t, d, pts in cases:
            if not any(witness_dir().glob(f"{tile}-{t}-{d}-box*")) and len(pts) >= MIN_CONTRA:
                own = _own(pts, b, t, d, cKDTree)
                j = judge(own, _box(b, own), t, d)
                if j["contradicted"] + j["agree"] < MIN_CONTRA:
                    witnesses(t, d, tile, pts, log)
    w = load_witnesses()
    every = pd.concat([b[["track", "date", "lon", "lat", "y"]], w[["track", "date", "lon", "lat", "y"]]], ignore_index=True)
    every = every.drop_duplicates()
    for tile, t, d, pts in cases:
        own = _own(pts, b, t, d, cKDTree)
        j = judge(own, _box(every, own), t, d)
        out["judged"][f"{tile}:{t}:{d}"] = j
        log(f"  {tile} {t} {d}: {j['samples']} samples, {j['compared']} with another date, {j['contradicted']} contradicted, "
            f"{j['agree']} agree -> {'FALLS' if j['falls'] else 'stays'}")
    out["falls"] = sorted(k for k, j in out["judged"].items() if j["falls"])
    f = paths.work(region(), "sdb") / "passes-report.json"
    f.write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
    return out


def _box(b, pts, m: float = 0.003):
    return b[b.lon.between(pts.lon.min() - m, pts.lon.max() + m) & b.lat.between(pts.lat.min() - m, pts.lat.max() + m)]


def _own(pts, b, track: int, date: str, tree):
    """The samples with their depth under the pass's own surface (its nearest bin), not under the tile's mean surface."""
    o = b[(b.track == track) & (b.date == date)]
    k = np.cos(np.radians(float(pts.lat.mean())))
    _, i = tree(np.c_[o.lon * k, o.lat]).query(np.c_[pts.lon * k, pts.lat])
    return pts.assign(y=o.y.to_numpy()[i])
