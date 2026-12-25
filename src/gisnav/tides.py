"""Tide table for tracks (decision 0027 item 4): NOAA CO-OPS high/low predictions -> routing/tides.json.

    python -m gisnav build --region south-florida --layers marine     # step marine.tides
    python -m gisnav.tides check 9710441                               # table vs a fresh API call, one month

Source: NOAA's own predictions (product=predictions, interval=hilo, datum=MLLW, metric, GMT), one station at a time.
The API answers a 1-2 year hilo request in 1-3 s but its gateway cuts requests at 10 s, so a 5-year request fails with
504 (2026-12-01): each station is requested one calendar year at a time, and a failing chunk is split in halves down
to one month. Requests overlap by a day (fetch_range). Raw answers are cached in
data/raw/noaa-coops/predictions/<station>/<begin>-<end>.json.

Stations: NOAA's tide-prediction station list (harmonic "R" and subordinate "S") inside the region box and within
2 km (EPSG:3857 metres) of the region's marine_clip mask; that drops the Florida and Cuba stations in the Bahamas
box. The request window runs a day either side of WINDOW so the first and last instants have extremes on both sides.

routing/tides.json (format gisnav-tides-v1):
  {"format", "datum": "MLLW", "time": "minutes since 1970-01-01 UTC", "height": "mm", "window": [start, end],
   "source", "retrieved",
   "stations": [{"id", "name", "lon", "lat", "kind": "R"|"S", "ref": reference id or null,
                 "t0": first extreme (minutes), "dt": [minutes from the previous extreme, ...],
                 "h": [height mm, one per extreme], "first": "H"|"L"}]}
Extremes alternate high and low at every station (checked at build); a station where they do not carries
"types": "HLHL..." instead of "first".
Harmonic stations ("R") also carry NOAA's hourly predictions (owner ruling 2026-12-01, 0027):
  "hourly": {"t0": minutes of the first value, "step": 60, "h0": first height mm, "dh": [mm change per step, ...]}
covering the padded window. Between extremes the viewer (viewer/tides.js) interpolates the hourly values with a
cubic (Catmull-Rom; within 3.4 mm of NOAA's 6-minute values at all 35 south-florida harmonic stations, against up to
0.21 m for the cosine), and uses the cosine between extremes where a station has no hourly series (subordinates:
NOAA gives them high/low only). The key is optional and additive: a viewer that does not know it uses the cosine.

The optional key "bank" (decision 0057, Bahamas) holds the tide on the inner bank: gisnav.banktide builds it from the
published lag and range maps and ship() adds it to the table on its way into the pack. A table without it reads as
before, and so does a viewer that does not know it.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import fetch, paths

SOURCE = "noaa-coops"
STATIONS_URL = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=tidepredictions"
API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
WINDOW = (dt.date(2026, 12, 1), dt.date(2031, 12, 31))   # 0027 item 4
PAD = dt.timedelta(days=1)
NEAR_MARINE_M = 2000
FORMAT = "gisnav-tides-v1"
PACK_PATH = "routing/tides.json"
from .pipelines import regions_with as _regions_with
REGIONS = _regions_with("tides")     # regions.yaml pipelines (decision 0056); salish-cascades: as SF (0040 D4)
EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)


# ---------------------------------------------------------------- stations

def station_list() -> list[dict]:
    return json.loads(fetch.fetch(STATIONS_URL, SOURCE, "stations-tidepredictions.json").read_text(
        encoding="utf-8"))["stations"]


def select_stations(all_stations: list[dict], bbox, marine_clip_gpkg: Path | None) -> list[dict]:
    """Stations inside bbox and within NEAR_MARINE_M of the marine_clip mask (no mask: the whole box)."""
    w, s, e, n = bbox
    inb = [x for x in all_stations if w <= x["lng"] <= e and s <= x["lat"] <= n]
    if marine_clip_gpkg is None or not inb:
        return sorted(inb, key=lambda x: x["id"])
    import geopandas as gpd
    import shapely
    m = gpd.read_file(marine_clip_gpkg, layer="marine_clip", bbox=tuple(bbox)).to_crs(3857).union_all()
    pts = gpd.GeoSeries(gpd.points_from_xy([x["lng"] for x in inb], [x["lat"] for x in inb]), crs=4326).to_crs(3857)
    near = shapely.dwithin(m, pts.values, NEAR_MARINE_M)
    return sorted((x for x, ok in zip(inb, near) if ok), key=lambda x: x["id"])


# ---------------------------------------------------------------- download

class ChunkError(Exception):
    pass


def url(station: str, begin: dt.date, end: dt.date, interval: str | None = "hilo") -> str:
    q = {"product": "predictions", "application": "offline-pipeline", "datum": "MLLW", "time_zone": "gmt",
         "units": "metric", "format": "json", "station": station,
         "begin_date": begin.strftime("%Y%m%d"), "end_date": end.strftime("%Y%m%d")}
    if interval:
        q["interval"] = interval
    return API + "?" + urllib.parse.urlencode(q)


def _get(u: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(u, headers={"User-Agent": fetch.UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ChunkError(f"{type(e).__name__}: {e}") from e


def _parse(body: bytes) -> list[dict]:
    try:
        d = json.loads(body)
    except ValueError as e:
        raise ChunkError(body[:80].decode("latin-1").strip()) from e
    if "error" in d:
        raise ChunkError(d["error"].get("message", "error").strip())
    return d["predictions"]


def fetch_chunk(station: str, begin: dt.date, end: dt.date, get=_get, retries: int = 3,
                interval: str | None = "hilo", sub: str = "predictions") -> list[dict]:
    """One cached request. Retries transient failures; raises ChunkError when NOAA keeps refusing."""
    tag = "" if interval == "hilo" else f"-{interval or '6min'}"
    dest = paths.raw(SOURCE) / sub / station / f"{begin:%Y%m%d}-{end:%Y%m%d}{tag}.json"
    if dest.exists():
        return _parse(dest.read_bytes())
    u = url(station, begin, end, interval)
    err = None
    for attempt in range(retries + 1):
        try:
            body = get(u)
            preds = _parse(body)
        except ChunkError as e:
            err = e
            if "not valid" in str(e):           # a bad date range: asking again cannot help
                raise
            # anything else is retried, "No Predictions data" included: NOAA sent it transiently for 8723044
            # (2031 chunk) on 2026-12-01 and served the same request minutes later. 403 is NOAA throttling a burst
            # (5 SF stations' hourly requests, 2026-12-01): wait longer before asking again.
            time.sleep(20 * (attempt + 1) if "403" in str(e) else 1 + 2 * attempt)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        fetch.log_download(SOURCE, u, len(body), "rest-query", note=f"tides {station}")
        return preds
    raise ChunkError(f"{station} {begin}..{end}: {err}")


def chunks(begin: dt.date, end: dt.date) -> list[tuple[dt.date, dt.date]]:
    """Calendar-year pieces of [begin, end]."""
    out, a = [], begin
    while a <= end:
        b = min(dt.date(a.year, 12, 31), end)
        out.append((a, b))
        a = b + dt.timedelta(days=1)
    return out


def fetch_range(station: str, begin: dt.date, end: dt.date, get=_get,
                min_days: int = 31) -> list[tuple[dt.date, dt.date, list[dict]]]:
    """Predictions for [begin, end] as (core begin, core end, predictions) pieces. Each request runs PAD beyond its
    core on both sides: a subordinate station's extreme is its reference station's extreme shifted by an offset, and
    NOAA drops it from a request whose window holds only one of the two (TEC4629, 2029-01-01 00:xx, with plain
    calendar-year requests). A refused piece is split in halves down to min_days."""
    try:
        return [(begin, end, fetch_chunk(station, begin - PAD, end + PAD, get))]
    except ChunkError as e:
        if (end - begin).days < 2 * min_days or "not valid" in str(e):
            raise
        mid = begin + (end - begin) // 2
        return fetch_range(station, begin, mid, get, min_days) + fetch_range(station, mid + dt.timedelta(days=1),
                                                                             end, get, min_days)


def half_years(begin: dt.date, end: dt.date) -> list[tuple[dt.date, dt.date]]:
    """Half-year pieces of [begin, end] (NOAA serves hourly predictions up to a year per request)."""
    out, a = [], begin
    while a <= end:
        b = min(dt.date(a.year, 6, 30) if a.month <= 6 else dt.date(a.year, 12, 31), end)
        out.append((a, b))
        a = b + dt.timedelta(days=1)
    return out


def hourly(station: str, get=_get, window=WINDOW) -> tuple[int, list[int]]:
    """NOAA's hourly predictions (MLLW, mm) over the padded window: (first minute, heights every 60 min). Hourly
    values do not depend on the request window, so pieces do not overlap. Raises ChunkError on a gap."""
    vals: dict[int, int] = {}
    for a, b in half_years(window[0] - PAD, window[1] + PAD):
        for r in fetch_chunk(station, a, b, get, interval="h", sub="hourly"):
            vals[minutes(r["t"])] = round(float(r["v"]) * 1000)
    ts = sorted(vals)
    if len(ts) < 4:
        raise ChunkError(f"{station}: no hourly predictions")
    gaps = [(a, b) for a, b in zip(ts, ts[1:]) if b - a != 60]
    if gaps:
        raise ChunkError(f"{station}: hourly series not every 60 min ({len(gaps)} gaps, first at minute {gaps[0][0]})")
    return ts[0], [vals[t] for t in ts]


def encode_hourly(t0: int, hs: list[int]) -> dict:
    return {"t0": t0, "step": 60, "h0": hs[0], "dh": [b - a for a, b in zip(hs, hs[1:])]}


def decode_hourly(rec: dict) -> tuple[int, int, list[int]]:
    hs = [rec["h0"]]
    for d in rec["dh"]:
        hs.append(hs[-1] + d)
    return rec["t0"], rec["step"], hs


def catmull(p0: float, p1: float, p2: float, p3: float, u: float) -> float:
    """Cubic Hermite with centred slopes (Catmull-Rom) between p1 (u = 0) and p2 (u = 1); same as viewer/tides.js."""
    m1, m2, u2 = (p2 - p0) / 2, (p3 - p1) / 2, u * u
    u3 = u2 * u
    return (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * m2


def hourly_at(t0: int, step: int, hs: list[int], m: float) -> float | None:
    """Height (mm) at minute m from the hourly series, or None where a neighbour value is missing."""
    x = (m - t0) / step
    k = math.floor(x)
    if k < 1 or k + 2 >= len(hs):
        return None
    return catmull(hs[k - 1], hs[k], hs[k + 1], hs[k + 2], x - k)


def minutes(t: str) -> int:
    """'2026-12-01 06:13' (GMT) -> minutes since 1970."""
    d = dt.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
    return int((d - EPOCH).total_seconds() // 60)


MARGIN_MATCH_MIN = 120


def extremes(station: str, get=_get, window=WINDOW) -> list[tuple[int, int, str]]:
    """Sorted (minute, mm, 'H'|'L') for the padded window. NOAA's hilo times depend on the request window by up to
    3 min (heights by 1 mm; the curve is flat there; 9710441, July 2029, year vs month request), so overlapping
    requests disagree slightly: each piece's core is kept, and an extreme from a piece's overlap margin is added only
    when no extreme of the same type lies within MARGIN_MATCH_MIN of it."""
    pieces = [p for a, b in chunks(window[0] - PAD, window[1] + PAD) for p in fetch_range(station, a, b, get)]
    core: dict[int, tuple[int, str]] = {}
    margin: list[tuple[int, int, str]] = []
    for a, b, preds in pieces:
        lo, hi = minutes(f"{a:%Y-%m-%d} 00:00"), minutes(f"{b:%Y-%m-%d} 23:59")
        for r in preds:
            t, h, ty = minutes(r["t"]), round(float(r["v"]) * 1000), r["type"][-1]
            if lo <= t <= hi:
                core[t] = (h, ty)
            else:
                margin.append((t, h, ty))
    for t, h, ty in sorted(margin):
        if not any(abs(t - t2) <= MARGIN_MATCH_MIN and ty2 == ty for t2, (_, ty2) in core.items()):
            core[t] = (h, ty)
    lo, hi = minutes(f"{window[0] - PAD:%Y-%m-%d} 00:00"), minutes(f"{window[1] + PAD:%Y-%m-%d} 23:59")
    return [(t, h, ty) for t, (h, ty) in sorted(core.items()) if lo <= t <= hi]


# ---------------------------------------------------------------- table

def encode_station(meta: dict, ex: list[tuple[int, int, str]]) -> dict:
    ts = [t for t, _, _ in ex]
    types = "".join(ty for _, _, ty in ex)
    rec = {"id": meta["id"], "name": meta["name"], "lon": round(meta["lng"], 5), "lat": round(meta["lat"], 5),
           "kind": meta.get("type") or "R", "ref": meta.get("reference_id") or None,
           "t0": ts[0], "dt": [b - a for a, b in zip(ts, ts[1:])], "h": [h for _, h, _ in ex]}
    if all(a != b for a, b in zip(types, types[1:])):
        rec["first"] = types[0]
    else:
        rec["types"] = types
    return rec


def decode_station(rec: dict) -> list[tuple[int, int, str]]:
    ts = [rec["t0"]]
    for d in rec["dt"]:
        ts.append(ts[-1] + d)
    if "types" in rec:
        types = rec["types"]
    else:
        other = {"H": "L", "L": "H"}
        types, c = [], rec["first"]
        for _ in ts:
            types.append(c)
            c = other[c]
    return list(zip(ts, rec["h"], types))


def build(region_id: str, bbox, marine_clip: Path | None, out: Path, log=print, get=_get,
          window=WINDOW) -> dict:
    sel = select_stations(station_list(), bbox, marine_clip)
    log(f"tides: {len(sel)} stations ({sum(s.get('type') == 'R' for s in sel)} harmonic)")
    recs, failed, gaps, irregular, no_hourly = [], {}, [], [], {}
    t_start = time.time()
    for i, s in enumerate(sel):
        try:
            ex = extremes(s["id"], get, window)
        except ChunkError as e:
            failed[s["id"]] = str(e)
            log(f"  {s['id']} {s['name']}: no table ({e})")
            continue
        if len(ex) < 2:
            failed[s["id"]] = "fewer than 2 extremes"
            continue
        rec = encode_station(s, ex)
        if rec["kind"] == "R":
            try:
                rec["hourly"] = encode_hourly(*hourly(s["id"], get, window))
            except ChunkError as e:                      # extremes still work (cosine); report it
                no_hourly[s["id"]] = str(e)
                log(f"  {s['id']} {s['name']}: no hourly series ({e})")
        recs.append(rec)
        gaps.append((max(rec["dt"]), s["id"]))
        if "types" in rec:
            irregular.append(s["id"])
        if (i + 1) % 20 == 0:
            log(f"  {i + 1}/{len(sel)} stations, {time.time() - t_start:.0f} s")
    lo, hi = minutes(f"{window[0]:%Y-%m-%d} 00:00"), minutes(f"{window[1]:%Y-%m-%d} 23:59")
    uncovered = [r["id"] for r in recs if not (r["t0"] <= lo and r["t0"] + sum(r["dt"]) >= hi)]
    table = {"format": FORMAT, "datum": "MLLW", "time": "minutes since 1970-01-01 UTC", "height": "mm",
             "window": [window[0].isoformat(), window[1].isoformat()],
             "source": "NOAA CO-OPS tide predictions (high/low; hourly at harmonic stations; MLLW, GMT), "
                       "api.tidesandcurrents.noaa.gov",
             "retrieved": dt.date.today().isoformat(), "stations": recs}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table, separators=(",", ":")), encoding="utf-8")
    rep = {"stations_selected": len(sel), "stations": len(recs), "failed": failed,
           "harmonic": sum(r["kind"] == "R" for r in recs), "extremes": sum(len(r["h"]) for r in recs),
           "hourly": sum("hourly" in r for r in recs),
           "hourly_values": sum(len(r["hourly"]["dh"]) + 1 for r in recs if "hourly" in r),
           "no_hourly": no_hourly,
           "bytes": out.stat().st_size, "max_gap_min": max(gaps) if gaps else None,
           "not_alternating": irregular, "window_not_covered": uncovered}
    out.with_name("tides-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"tides: {len(recs)} stations, {rep['extremes']:,} extremes, {rep['hourly']} hourly series, "
        f"{rep['bytes'] / 1e6:.1f} MB; "
        f"failed {len(failed)}, not alternating {len(irregular)}, window not covered {len(uncovered)}")
    return rep


def work_file(region_id: str, tiny: bool = False) -> Path:
    return paths.work(region_id, "tides") / ("tides-tiny.json" if tiny else "tides.json")


def run_step(ctx) -> None:
    """marine.tides: the region's tide table (tiny runs: stations in the tiny box, 2027-01 only)."""
    tiny = bool(ctx.tiny_bbox)
    mask = paths.work(ctx.region.id, "mask") / ("mask-tiny.gpkg" if tiny else "mask.gpkg")
    window = (dt.date(2027, 1, 1), dt.date(2027, 1, 31)) if tiny else WINDOW
    build(ctx.region.id, ctx.bbox, mask if mask.exists() else None, work_file(ctx.region.id, tiny), ctx.log,
          window=window)


def ship(region_id: str, pack_dir: Path) -> dict | None:
    """Copy the table into the pack (routing/tides.json), with the staged bank tide (gisnav.banktide) added as "bank"
    where the region has one, and return its manifest entry; remove a stale copy."""
    from . import banktide
    src, dst = work_file(region_id), pack_dir / PACK_PATH
    if not src.exists():
        dst.unlink(missing_ok=True)
        return None
    t = json.loads(src.read_text(encoding="utf-8"))
    bank = banktide.staged(region_id)
    if bank and any(s["id"] == bank["station"] for s in t["stations"]):
        t["bank"] = bank
        body = json.dumps(t, separators=(",", ":")).encode()
    else:
        bank, body = None, src.read_bytes()
    if not dst.exists() or dst.read_bytes() != body:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(body)
    return {"file": PACK_PATH, "format": FORMAT, "datum": t["datum"], "window": t["window"],
            "stations": len(t["stations"]), "retrieved": t["retrieved"], **({"bank": bank["source"]} if bank else {})}


# ---------------------------------------------------------------- checks

def check(station: str, region_id: str, begin: dt.date, end: dt.date) -> dict:
    """Compare the shipped table with a fresh (uncached) API call for [begin, end]."""
    fresh = _parse(_get(url(station, begin, end)))
    got = {(minutes(r["t"]), round(float(r["v"]) * 1000)) for r in fresh}
    t = json.loads(work_file(region_id).read_text(encoding="utf-8"))
    rec = next(r for r in t["stations"] if r["id"] == station)
    lo, hi = minutes(f"{begin:%Y-%m-%d} 00:00"), minutes(f"{end:%Y-%m-%d} 23:59")
    have = {(tm, h) for tm, h, _ in decode_station(rec) if lo <= tm <= hi}
    return {"station": station, "fresh": len(got), "table": len(have), "equal": got == have,
            "only_fresh": sorted(got - have)[:5], "only_table": sorted(have - got)[:5]}


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "check":
        rid = sys.argv[3] if len(sys.argv) > 3 else "south-florida"
        print(json.dumps(check(sys.argv[2], rid, dt.date(2029, 7, 1), dt.date(2029, 7, 31)), indent=1))
