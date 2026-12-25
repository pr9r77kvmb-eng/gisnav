"""ICESat-2 ATL24 bathymetry photons over the region's shallow mask, reduced to along-track bins (decision 0032).

Source: NASA ATL24 (ATLAS/ICESat-2 L3A Along Track Coastal and Nearshore Bathymetry), read through the NSIDC / NASA
OpenAltimetry public API, which needs no account (tested 2026-12-01):
  GET /api/icesat2/getTracks?minx..maxy                 reference ground tracks crossing a box
  GET /api/v2/icesat2/collections/atl24/tracks/<t>/dates  dates with data for a track
  GET /api/icesat2/atl24?date=&trackId=&minx..maxy&outputFormat=zip   photons (CSV in a zip), box at most 5 x 5 deg
Photon columns used: lon_ph, lat_ph, ortho_h (refraction-corrected orthometric height, EGM2008), surface_h (modelled
sea surface), class_ph (40 bathymetry, 41 sea surface), confidence, delta_time, sigma_tvu.

The photons are a calibration and validation set only; nothing of them ships in a pack. Raw zips are not kept. Kept:
bins of BIN_M metres along track per beam (median position and heights of the bathymetry photons with confidence at
least MIN_CONF), in data/raw/icesat2-atl24/bins/<cell>/<track>-<date>.csv.gz, one file per pass and cell (an empty
file marks a pass with no bathymetry, so reruns do not ask again; only a real zip answer is cached: any other reply
leaves the cell open for the next run, files are written under a temporary name and renamed, and a file cut short
is removed and fetched again).

Work units are CELL-degree cells that touch the shallow mask; each request is cut to the mask's bounds inside the
cell. Per cell and track up to N_DATES passes with data (dates tried from the newest and oldest inwards, at most
MAX_TRIES requests), so every cell gets several independent passes without downloading the whole mission.
"""
from __future__ import annotations

import concurrent.futures as cf
import io
import json
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

from .. import fetch, paths
from . import region, settings

API = "https://openaltimetry.earthdatacloud.nasa.gov/data/api"
SOURCE_ID = "icesat2-atl24"
UA = {"User-Agent": "offline-pipeline/0.1"}   # generic: requests never name the project (owner, 2026-12-25)
CELL = 0.5
BIN_M = 20.0
MIN_CONF = 0.6
MIN_N = 4
N_DATES = 2                 # 3 would pass the 20 GB guard (4 Exuma cells: 0.88 GB at 3)
MAX_TRIES = 5
COLS = ["beam", "k", "lon", "lat", "ortho_h", "surface_h", "sd", "n", "t", "tvu"]


def root() -> Path:
    """data/raw/icesat2-atl24 (bahamas), or its rules.sdb.atl24_dir sub-folder: a 0.5 degree cell is fetched once
    per region (done.json), so regions whose masks share a cell keep separate bins."""
    sub = settings().atl24_dir
    p = paths.raw(SOURCE_ID) / sub if sub else paths.raw(SOURCE_ID)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get(url: str, timeout: int = 600) -> bytes:
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == 4:
                raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("unreachable")


def reduce(df):
    """Photon table -> bins (one row per beam and BIN_M metres of latitude). None when no bathymetry photons."""
    b = df[(df.class_ph == 40) & (df.confidence >= MIN_CONF)]
    if b.empty:
        return None
    k = np.floor(b.lat_ph.values * 111194.9 / BIN_M).astype(np.int64)
    a = b.assign(k=k).groupby(["beam", "k"]).agg(
        lon=("lon_ph", "median"), lat=("lat_ph", "median"), ortho_h=("ortho_h", "median"),
        surface_h=("surface_h", "median"), sd=("ortho_h", "std"), n=("ortho_h", "size"),
        t=("delta_time", "median"), tvu=("sigma_tvu", "median")).reset_index()
    a = a[a.n >= MIN_N]
    return a if len(a) else None


def cells(mask4326) -> list[tuple[str, tuple[float, float, float, float]]]:
    """(id, request box) for every CELL-degree cell touching the mask; the box is the mask's bounds in the cell."""
    import shapely
    x0, y0, x1, y1 = mask4326.bounds
    out = []
    for iy in range(int(np.floor(y0 / CELL)), int(np.ceil(y1 / CELL))):
        for ix in range(int(np.floor(x0 / CELL)), int(np.ceil(x1 / CELL))):
            part = mask4326.intersection(shapely.box(ix * CELL, iy * CELL, (ix + 1) * CELL, (iy + 1) * CELL))
            if part.is_empty or part.area < 1e-5:           # under about 0.1 km2
                continue
            b = part.bounds
            out.append((f"{ix * CELL:+07.2f}_{iy * CELL:+06.2f}",
                        (round(b[0] - 0.002, 4), round(b[1] - 0.002, 4), round(b[2] + 0.002, 4), round(b[3] + 0.002, 4))))
    return out


_DATES_LOCK = threading.Lock()


def track_dates(track: int) -> list[str]:
    f = root() / "track-dates.json"
    with _DATES_LOCK:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if str(track) in d:
            return d[str(track)]
    dates = json.loads(_get(f"{API}/v2/icesat2/collections/atl24/tracks/{track}/dates"))["dates"]
    with _DATES_LOCK:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        d[str(track)] = dates
        f.write_text(json.dumps(d), encoding="utf-8", newline="\n")
    return dates


def order(dates: list[str]) -> list[str]:
    """Newest, oldest, then alternating inwards: passes far apart in time first."""
    d, out = sorted(dates), []
    while d:
        out.append(d.pop())
        if d:
            out.append(d.pop(0))
    return out


def _rows(f: Path) -> int | None:
    """Bins in a stored pass file, or None when it cannot be read whole (cut short by a killed run)."""
    import gzip
    try:
        if f.stat().st_size == 0:
            return None
        with gzip.open(f, "rt") as g:
            return max(0, sum(1 for _ in g) - 1)
    except (OSError, EOFError, UnicodeDecodeError):
        return None


def _parse(raw: bytes):
    """A photon reply -> bins (DataFrame, None when the pass has no bathymetry) and the granule name. Only a real zip
    is an answer; anything else (an HTML error page) raises zipfile.BadZipFile, a retryable fault."""
    import pandas as pd
    z = zipfile.ZipFile(io.BytesIO(raw))
    parts = [pd.read_csv(z.open(n)) for n in z.namelist() if n.endswith(".csv")]
    df = pd.concat(parts) if parts else None
    if df is None or not len(df):
        return None, ""
    return reduce(df), str(df.file_name.iloc[0]).split(".h5")[0]


def _write(out, f: Path) -> None:
    """Write the pass file under a temporary name and rename, so a killed run never leaves half a file."""
    tmp = f.with_name(f.name + ".tmp")
    out.to_csv(tmp, index=False, compression="gzip")
    tmp.replace(f)


def fetch_cell(cid: str, box, log=print) -> dict:
    import pandas as pd
    cdir = root() / "bins" / cid
    done = cdir / "done.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf-8"))
    cdir.mkdir(parents=True, exist_ok=True)
    q = f"minx={box[0]}&miny={box[1]}&maxx={box[2]}&maxy={box[3]}"
    tracks = json.loads(_get(f"{API}/icesat2/getTracks?{q}&outputFormat=json"))["output"]["track"]
    res = {"cell": cid, "box": list(box), "tracks": {}, "bytes": 0, "bins": 0, "errors": []}
    for t in tracks:
        got, tried = 0, 0
        for d in order(track_dates(t)):
            if got >= N_DATES or tried >= MAX_TRIES:
                break
            f = cdir / f"{t}-{d}.csv.gz"
            n = _rows(f) if f.exists() else None
            if f.exists() and n is None:
                log(f"  {cid}: {f.name} is cut short; removed, asking again")
                f.unlink()
            if n is None:
                tried += 1
                raw = _get(f"{API}/icesat2/atl24?date={d}&{q}&trackId={t}&outputFormat=zip")
                res["bytes"] += len(raw)
                try:
                    a, gran = _parse(raw)
                except zipfile.BadZipFile:                  # not an answer: no file, the cell stays open for a rerun
                    log(f"  {cid}: track {t} {d}: reply is not a zip ({len(raw)} bytes, starts "
                        f"{raw[:40]!r}); will ask again on the next run")
                    res["errors"].append([t, d])
                    continue
                out = (a if a is not None else pd.DataFrame(columns=COLS)).assign(granule=gran)
                _write(out, f)                              # an empty file = a real empty answer: no bathymetry
                n = len(out)
                fetch.log_download(SOURCE_ID, f"{API}/icesat2/atl24?date={d}&trackId={t}&{q}", len(raw), "rest-query",
                                   region(), f"ATL24 photons cell {cid}: {n} bins kept")
            if n:
                got += 1
                res["bins"] += n
            res["tracks"].setdefault(str(t), []).append([d, n])
    if res["errors"]:
        log(f"  {cid}: {len(res['errors'])} replies were not answers; cell left open (no done.json)")
    else:
        del res["errors"]
        done.write_text(json.dumps(res), encoding="utf-8", newline="\n")
    log(f"  {cid}: {len(tracks)} tracks, {res['bins']:,} bins, {res['bytes'] / 1e6:.0f} MB")
    return res


def mask():
    """Where depths are wanted: layer `shallow` of the region's mask (bahamas: the imagery water to the 18 m GEBCO cap
    of decision 0021; south-florida: water charted shallower than 18 m, sdb.mask)."""
    from . import mask as M
    return M.load()


def build(only: list[str] | None = None, workers: int = 3, log=print) -> dict:
    cs = cells(mask())
    if only:
        cs = [c for c in cs if c[0] in only]
    log(f"ATL24: {len(cs)} cells of {CELL} deg")
    tot = {"cells": 0, "bins": 0, "bytes": 0}
    open_ = 0
    with cf.ThreadPoolExecutor(min(workers, 3)) as ex:          # a public API: at most 3 requests at a time
        for r in ex.map(lambda c: fetch_cell(c[0], c[1], log), cs):
            tot["cells"] += 1
            tot["bins"] += r["bins"]
            tot["bytes"] += r["bytes"]
            open_ += bool(r.get("errors"))
    log(f"ATL24: {tot['cells']} cells, {tot['bins']:,} bins, {tot['bytes'] / 1e9:.2f} GB transferred this run")
    if open_:                                       # review #153 finding 6: a fault is not "no bathymetry"
        raise SystemExit(f"ATL24 incomplete: {open_} cells had replies that were not answers; rerun atl24")
    return tot


def load(bbox=None, log=print, extra: bool = False):
    """All bins as one DataFrame (columns COLS + track, date, cell), optionally inside a lon/lat box. Files that
    cannot be read are skipped and counted (rerun atl24 to fetch them again). extra: also the dates added later for
    tiles with too few passes (bins-extra, sdb.passes), marked in a column `extra`."""
    import pandas as pd
    rows, bad = [], []
    files = sorted((root() / "bins").glob("*/*.csv.gz"))
    more = sorted((root() / "bins-extra").glob("*/*.csv.gz")) if extra else []
    for f in files + more:
        try:
            a = pd.read_csv(f)
        except Exception:
            bad.append(f"{f.parent.name}/{f.name}")
            continue
        if not len(a):
            continue
        t, d = f.name[:-7].split("-", 1)
        a["track"], a["date"], a["cell"] = int(t), d, f.parent.name
        if extra:
            a["extra"] = f.parent.parent.name == "bins-extra"
        if bbox is not None:
            a = a[(a.lon >= bbox[0]) & (a.lon <= bbox[2]) & (a.lat >= bbox[1]) & (a.lat <= bbox[3])]
        rows.append(a)
    if bad:
        log(f"ATL24: {len(bad)} bin files unreadable, skipped (rerun atl24): {' '.join(bad[:10])}")
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=COLS + ["track", "date", "cell"])
