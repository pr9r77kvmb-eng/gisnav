"""Bahamas channel review (decision 0048): candidate channel lines and waypoints for the owner to validate on the
phone, and the importer for the file the owner sends back.

    python -m gisnav.channel_review candidates [--no-routes] [--no-ais]
        data/work/bahamas/channel-review/candidates.geojson + build-report.json, and the copy the viewer's review
        mode reads: src/gisnav/viewer/review/bahamas-channels.json
    python -m gisnav.channel_review screenshots [names]   # docs/screenshots/channel-review/ (phone viewport)
    python -m gisnav.channel_review adopt-observations   # the owner's observation lines into that file (0049)
    python -m gisnav.channel_review add-imagery          # the class C channels of gisnav.channelnet (0055 pilot)
        into the existing candidates (no router run): data/work/bahamas/channelnet/channelnet.geojson
    python -m gisnav.channel_review import <export.geojson> [--out curated/bahamas-channels-owner.geojson]
        merges the owner's exported review into the committed owner file (source "owner", confidence "owner"), which
        gisnav.channels reads into the Channels layer and the router's channel plane.

No free source holds the Bahamas bank routes (docs/research/2026-12-03-nav-channels.md), so candidates are drawn from
the free data already collected and the owner judges them. Every candidate carries source, confidence and a reason:
  router            the viewer's own least-cost water route (waterrouting.js, decisions 0039 / 0044 / 0047) at DFT ft
                    between named settlements, anchorages and cuts, on the pack's routing raster (charts + satellite
                    depths); it follows deeper troughs and keeps off coral        medium (no water below DFT) / low
  water-path        where the router finds no passage (the raster has no depth there: Sea of Abaco, much of the Bight
                    of Eleuthera), the shortest way by water around the land, deeper covered water preferred   low
  ais-2023          least-cost path over the MarineCadastre AIS 2023 transit counts between the same end points, kept
                    where most of it runs on cells with traffic. Bench data until 0046 Q5 is settled: a line for the
                    owner to judge, never shipped as AIS (an accepted line becomes the owner's)        low
  depth-cut         a passage between cays through the deepest covered water near a cut named in the research
                    positions (data/work/bahamas/research/navigation.geojson, positions by judgment, km out)  low
  research          research cut and anchorage positions (OSM / judgment, 2026-11-30), as waypoints to move  low
  nga-pub147        NGA Pub. 147 named positions (routes.csv, 1 minute)                                     low
  osm-seamarks      OSM seamark fairway / dredged area / track (channels.gpkg)                              community
  noaa-enc          ENC FAIRWY / DRGARE at Bimini (channels.gpkg)                                           official
  owner-observation lines already traced from the owner's screenshots (curated/bahamas-owner-observations.geojson)
  imagery-trace     class C pieces of the imagery-led channel network (decision 0055 pilot, gisnav.channelnet): a
                    channel the satellite picture shows whose depth cells the pack closes; none routes until the
                    owner accepts it here (published and pack depths win until then)                        low
Guide waypoints (Explorer Chartbooks and similar) are not used (0046 Q6, owner answer).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np

from . import paths

REGION = "bahamas"
DFT = 4                                         # slider depth (ft) of the candidate routes (the owner's cases)
BBOX = (-80.6, 20.8, -72.6, 27.4)               # where an owner geometry may lie (region box, padded)
FORMAT_CANDIDATES = "gisnav-channel-candidates-v1"
FORMAT_EXPORT = "gisnav-channel-review-v1"
FORMAT_OWNER = "gisnav-owner-channels-v1"
CURATED = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
OBSERVATIONS = paths.REPO / "curated" / "bahamas-owner-observations.geojson"
VIEWER_FILE = paths.REPO / "src" / "gisnav" / "viewer" / "review" / "bahamas-channels.json"
RESEARCH = paths.DATA / "work" / REGION / "research"
AIS_TIF = paths.DATA / "raw" / "marinecadastre-ais-transits" / "bahamas-ais-transit-count-2023.tif"
ROUTES_CSV = paths.DATA / "raw" / "bahamas-routes" / "routes.csv"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
OWNER_KINDS = {"channel": "owner-channel", "caution": "owner-caution", "waypoint": "owner-waypoint"}
CONFIDENCE_ORDER = ("official", "owner", "community", "medium", "low")
ATTRIBUTION = ("Candidates: gisnav water router on the pack's charts and satellite depths; (c) OpenStreetMap "
               "contributors (ODbL); NOAA Office of Coast Survey ENC; NGA Sailing Directions Pub. 147; MarineCadastre.gov "
               "AIS Vessel Transit Counts 2023 (NOAA OCM, BOEM; USCG NAIS), bench only; channels traced from "
               "the satellite depths (estimated from Copernicus Sentinel-2)")

# Areas the page offers in "Go to"; the owner's test areas first (0044 / 0047 cases and the owner's list).
AREAS = [
    {"id": "sweetings-moores", "name": "Sweetings Cay - Moore's Island (test)", "bbox": [-77.95, 26.25, -77.5, 26.7]},
    {"id": "bimini-cat-cay", "name": "Cat Cay - Bimini, east side (test)", "bbox": [-79.36, 25.48, -79.15, 25.82]},
    {"id": "andros-nicholls", "name": "Andros Town - Nicholls Town (test)", "bbox": [-78.1, 24.68, -77.68, 25.2]},
    {"id": "calabash-cay", "name": "Calabash Cay, Andros (test)", "bbox": [-77.97, 24.86, -77.86, 24.95]},
    {"id": "exumas", "name": "Exumas", "bbox": [-76.95, 23.4, -75.6, 24.85]},
    {"id": "berry-islands", "name": "Berry Islands", "bbox": [-78.0, 25.35, -77.6, 25.85]},
    {"id": "abaco", "name": "Abaco", "bbox": [-77.75, 25.85, -76.85, 27.05]},
    {"id": "eleuthera", "name": "Eleuthera", "bbox": [-76.95, 24.6, -76.1, 25.65]},
    {"id": "nassau", "name": "Nassau and the Yellow Bank", "bbox": [-77.6, 24.7, -76.95, 25.2]},
    {"id": "great-bahama-bank", "name": "Great Bahama Bank crossing", "bbox": [-79.3, 25.2, -77.8, 25.9]},
    {"id": "little-bahama-bank", "name": "Little Bahama Bank", "bbox": [-79.1, 26.5, -77.6, 27.4]},
    # decision 0055 pilot: the class C channels traced from imagery (Bimini - Andros bank), one area of their own so
    # the owner can go through them together; area_of() never puts another candidate here
    {"id": "imagery-channels", "name": "Channels traced from imagery, closed by the pack (pilot)",
     "bbox": [-79.3, 24.6, -77.7, 25.9], "explicit": True},
]

# Router legs: (id, area, name, [place or (lon, lat), ...]). Places resolve through the research positions and the
# pack's name index (resolve()); every point is moved to the nearest water at DFT ft within SNAP_M (snap()).
# Test-area end points are the ones of channel_cases.py / decision 0044 (already in water). Via points only where the
# route must pass a named place (a cut, a harbour): a bare via point in open water bends the line there. The Bimini -
# Chub Cay leg had one at (-78.55, 25.5), and its line turned south to it, then ran due east along 25.5 N: the owner's
# dog leg of 2026-12-04 (docs/bimini-chub-dog-leg.md).
LEGS = [
    ("sweetings-moores", "sweetings-moores", "Sweetings Cay - Moore's Island",
     [(-77.8515, 26.6334), (-77.58102, 26.31762)]),
    ("cat-cay-bimini-east", "bimini-cat-cay", "Cat Cay - Bimini, east (bank) side",
     [(-79.2833, 25.5607), (-79.23, 25.69), (-79.235, 25.775), (-79.30061, 25.72958)]),
    ("gun-cay-bimini-east", "bimini-cat-cay", "Gun Cay Cut - Bimini, bank side", ["Gun Cay Cut", (-79.23, 25.69)]),
    ("andros-town-nicholls", "andros-nicholls", "Andros Town - Nicholls Town",
     [(-77.7825, 24.7275), (-78.00274, 25.14644)]),
    ("calabash-cay", "calabash-cay", "Calabash Cay, north-east (0044 case)", [(-77.9122, 24.9181), (-77.90174, 24.89973)]),
    ("calabash-andros-town", "calabash-cay", "Calabash Cay - Andros Town, inside the reef",
     [(-77.90174, 24.89973), (-77.7825, 24.7275)]),
    ("bimini-chub-bank", "great-bahama-bank", "Bimini - Chub Cay across the Great Bahama Bank",
     [(-79.23, 25.69), "Chub Cay cut (bank side)"]),
    ("chub-great-harbour", "berry-islands", "Chub Cay - Great Harbour Cay, bank side",
     ["Chub Cay cut (bank side)", "Great Harbour Cay entrance"]),
    ("nassau-allan-yellow-bank", "nassau", "Nassau - Allan's Cay (Yellow Bank)",
     ["Nassau Harbour east entrance", "Allan Cay"]),
    ("nassau-highborne", "nassau", "Nassau - Highborne Cay", ["Nassau Harbour east entrance", "Highborne Cay"]),
    ("allan-highborne", "exumas", "Allan's Cay - Highborne Cay, bank side", ["Allan Cay", "Highborne Cay"]),
    ("highborne-warderick", "exumas", "Highborne Cay - Warderick Wells, bank side", ["Highborne Cay", "Warderick Wells cut"]),
    ("warderick-staniel", "exumas", "Warderick Wells - Staniel Cay, bank side", ["Warderick Wells cut", "Staniel Cay"]),
    ("staniel-black-point", "exumas", "Staniel Cay - Black Point", ["Staniel Cay", "Black Point"]),
    ("black-point-farmers", "exumas", "Black Point - Little Farmer's Cay", ["Black Point", "Little Farmer's Cay"]),
    ("farmers-rudder", "exumas", "Little Farmer's Cay - Rudder Cut, bank side", ["Little Farmer's Cay", "Rudder Cut"]),
    ("green-turtle-marsh", "abaco", "Green Turtle Cay - Marsh Harbour (Sea of Abaco)",
     ["Green Turtle Cay", "Whale Cay Passage", "Marsh Harbour"]),
    ("marsh-hope-town", "abaco", "Marsh Harbour - Hope Town", ["Marsh Harbour", "Hope Town"]),
    ("hope-town-little-harbour", "abaco", "Hope Town - Little Harbour (Sea of Abaco)", ["Hope Town", "Little Harbour"]),
    ("sweetings-cherokee", "abaco", "Moore's Island - Cherokee (Bight of Abaco)", [(-77.58102, 26.31762), "Cherokee"]),
    ("spanish-wells-current", "eleuthera", "Spanish Wells - Current Cut", ["Spanish Wells", "Current Cut"]),
    ("current-hatchet", "eleuthera", "Current Cut - Hatchet Bay (Bight of Eleuthera)", ["Current Cut", "Hatchet Bay"]),
    ("hatchet-governors", "eleuthera", "Hatchet Bay - Governor's Harbour", ["Hatchet Bay", "Governor's Harbour"]),
    ("governors-rock-sound", "eleuthera", "Governor's Harbour - Rock Sound", ["Governor's Harbour", "Rock Sound"]),
    ("west-end-great-sale", "little-bahama-bank", "West End - Great Sale Cay (Little Bahama Bank)",
     ["West End", "Great Sale Cay"]),
    ("great-sale-green-turtle", "little-bahama-bank", "Great Sale Cay - Green Turtle Cay",
     ["Great Sale Cay", "Allans - Pensacola Cay", "Spanish Cay", "Green Turtle Cay"]),
    ("morgans-bluff-nicholls", "andros-nicholls", "Morgan's Bluff - Andros Town, inside the reef",
     ["Morgan's Bluff", (-77.7825, 24.7275)]),
]
SNAP_M = 3000.0
CUT_RING_M = (1800.0, 2800.0)                  # depth-cut: end points this far from the research cut position
CUT_STEP = 2                                   # depth-cut grid: every 2nd z14 cell (about 17 m)
AIS_MIN_SHARE = 0.6                            # an AIS path is kept when this share of its length has traffic
AIS_MARGIN_M = 5000.0


def workdir() -> Path:
    return paths.work(REGION, "channel-review")


# ---------------------------------------------------------------- small helpers

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "x"


def geom_key(prefix: str, geom) -> str:
    """Stable id of a third-party feature from its geometry (6 decimals): the same OSM / ENC feature keeps its id
    between builds, so the owner's verdict on it can be found again (channels.owner_review)."""
    import shapely
    g = shapely.set_precision(geom, 1e-6)
    return f"{prefix}-{hashlib.sha1(shapely.to_wkb(g, hex=True).encode()).hexdigest()[:10]}"


def area_of(lon: float, lat: float) -> str:
    for a in AREAS:
        if a.get("explicit"):
            continue
        w, s, e, n = a["bbox"]
        if w <= lon <= e and s <= lat <= n:
            return a["id"]
    return "other"


def ground_km(coords) -> float:
    s = 0.0
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        k = math.cos(math.radians((y0 + y1) / 2))
        s += math.hypot((x1 - x0) * k, y1 - y0) * 111.32
    return s


def simplify_ll(coords, tol_m: float) -> list[list[float]]:
    """Douglas-Peucker in metres on the ground (local equirectangular), coordinates rounded to 6 decimals."""
    import shapely
    if len(coords) < 3:
        return [[round(x, 6), round(y, 6)] for x, y in coords]
    lat0 = sum(c[1] for c in coords) / len(coords)
    k = math.cos(math.radians(lat0)) * 111320.0
    ln = shapely.LineString([(x * k, y * 111320.0) for x, y in coords]).simplify(tol_m, preserve_topology=False)
    return [[round(x / k, 6), round(y / 111320.0, 6)] for x, y in ln.coords]


def feature(cid, geom: dict, area, name, kind, source, confidence, reason, **extra) -> dict:
    p = {"id": cid, "area": area, "name": name, "kind": kind, "source": source, "confidence": confidence,
         "reason": reason}
    p.update({k: v for k, v in extra.items() if v is not None})
    return {"type": "Feature", "id": cid, "geometry": geom, "properties": p}


# ---------------------------------------------------------------- places and snapping

def research_points() -> list[dict]:
    f = RESEARCH / "navigation.geojson"
    if not f.exists():
        return []
    return json.loads(f.read_text(encoding="utf-8"))["features"]


def place_index() -> dict[str, tuple[float, float]]:
    """name -> (lon, lat): research positions first, then the pack's name index (places and islands)."""
    out: dict[str, tuple[float, float]] = {}
    for f in research_points():
        if f.get("geometry") and f["geometry"]["type"] == "Point":
            out.setdefault(f["properties"]["name"], tuple(f["geometry"]["coordinates"][:2]))
    names = paths.PACKS / REGION / "search" / "names.json"
    if names.exists():
        for n in json.loads(names.read_text(encoding="utf-8"))["names"]:
            if len(n) >= 4 and n[1] in (0, 4, 12):
                out.setdefault(n[0], (float(n[2]), float(n[3])))
    return out


def resolve(pt, index) -> tuple[float, float]:
    if isinstance(pt, str):
        if pt not in index:
            raise KeyError(f"place not found: {pt}")
        return index[pt]
    return float(pt[0]), float(pt[1])


def local_grid(raster, bbox_ll, step: int):
    """Depth plane of the z14 grid over bbox_ll, every step-th cell: (a, gx0, gy0, land). land = OSM land polygons
    or depth 0 (land, drying, blocking hazard)."""
    from . import waterroute as W
    a, gx0, gy0 = W.grid(raster, bbox_ll, W.Z_FINE)
    a = np.ascontiguousarray(a[::step, ::step])
    cell = W.WORLD / (W.TILE * 2 ** W.Z_FINE)
    b = (-W.WORLD / 2 + gx0 * cell, W.WORLD / 2 - (gy0 + a.shape[0] * step) * cell,
         -W.WORLD / 2 + (gx0 + a.shape[1] * step) * cell, W.WORLD / 2 - gy0 * cell)
    return a, gx0, gy0, land_mask(b, a.shape) | (a == W.LAND)


def _cell_ll(gx0, gy0, step, r, c):
    from . import waterroute as W
    x, y = W.cell_lonlat(gx0 + (c + 0.5) * step, gy0 + (r + 0.5) * step, W.Z_FINE)
    return round(x, 6), round(y, 6)


def snap(raster, lon: float, lat: float, max_m: float = SNAP_M):
    """A named place (often on land) moved to the nearest water within max_m: covered water first (any depth the
    router can price), else water the raster does not cover. None when there is no water."""
    from . import waterroute as W
    from scipy.ndimage import distance_transform_edt
    d = max_m / 111320.0
    k = math.cos(math.radians(lat))
    a, gx0, gy0, land = local_grid(raster, (lon - d / k, lat - d, lon + d / k, lat + d), 1)
    gx, gy = W.global_cell(lon, lat, W.Z_FINE)
    r, c = gy - gy0, gx - gx0
    cell_m = W.WORLD / (W.TILE * 2 ** W.Z_FINE) * k
    from scipy.ndimage import label
    lab, _ = label(~land)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    sea = np.isin(lab, list(edge))                       # water that reaches the window's edge: not a pond
    for ok in ((a >= 2) & (a != W.NODATA) & sea, sea):
        if not ok.any():
            continue
        if ok[r, c]:
            return round(lon, 6), round(lat, 6)
        _, (ir, ic) = distance_transform_edt(~ok, return_indices=True)
        rr, cc = int(ir[r, c]), int(ic[r, c])
        if math.hypot(rr - r, cc - c) * cell_m <= max_m:
            return _cell_ll(gx0, gy0, 1, rr, cc)
    return None


def depth_cost(a: np.ndarray, land: np.ndarray) -> np.ndarray:
    """Cost per cell for water paths outside the router: covered water dearer the shallower it is (1 at 3 m and
    deeper, 5 at 0 m), water without depth 1.5, land blocked."""
    from . import waterroute as W
    dm = a.astype(np.float64)
    covered = (a != W.NODATA) & (a < W.DEEP)
    cost = np.where(covered, 1.0 + 4.0 * np.clip((30.0 - dm) / 30.0, 0, 1), 1.5)
    cost[land] = np.inf
    return cost


def water_path(raster, pts: list[tuple[float, float]], cell_m: float = 45.0, margin_m: float = 4000.0):
    """Least-cost way by water through pts (depth_cost) on a coarse z14 grid: [(lon, lat), ...] or None."""
    from . import waterroute as W
    lat0 = sum(p[1] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))
    step = max(1, round(cell_m / (W.WORLD / (W.TILE * 2 ** W.Z_FINE) * k)))
    d = margin_m / 111320.0
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    a, gx0, gy0, land = local_grid(raster, (min(xs) - d / k, min(ys) - d, max(xs) + d / k, max(ys) + d), step)
    from scipy.ndimage import label
    cost = depth_cost(a, land)
    lab, n = label(np.isfinite(cost), structure=np.ones((3, 3)))
    if not n:
        return None
    big = int(np.argmax(np.bincount(lab.ravel())[1:])) + 1
    free = np.argwhere(lab == big)                     # the main water body: an end in a pond moves out to it
    cells = []
    for lon, lat in pts:
        gx, gy = W.global_cell(lon, lat, W.Z_FINE)
        rc = (min(a.shape[0] - 1, (gy - gy0) // step), min(a.shape[1] - 1, (gx - gx0) // step))
        if lab[rc] != big:
            rc = tuple(int(v) for v in free[np.argmin(np.hypot(free[:, 0] - rc[0], free[:, 1] - rc[1]))])
        cells.append(rc)
    path = []
    for s_, t_ in zip(cells, cells[1:]):
        seg = grid_path(cost, s_, t_)
        if seg is None:
            return None
        path.extend(seg if not path else seg[1:])
    covered = [(a[q] != W.NODATA) for q in path]
    return [_cell_ll(gx0, gy0, step, r, c) for r, c in path], float(np.mean(covered))


# ---------------------------------------------------------------- grid least-cost paths

def grid_path(cost: np.ndarray, start: tuple[int, int], goal: tuple[int, int]):
    """8-connected least-cost path on a cost grid (inf = blocked); edge cost = mean of the two cells x step length.
    Returns [(row, col), ...] or None."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    h, w = cost.shape
    ok = np.isfinite(cost)
    if not ok[start] or not ok[goal]:
        return None
    idx = np.arange(h * w).reshape(h, w)
    rows, cols, wts = [], [], []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        r0, r1 = 0, h - dr
        c0, c1 = max(0, -dc), w - max(0, dc)
        a = (slice(r0, r1), slice(c0, c1))
        b = (slice(r0 + dr, r1 + dr), slice(c0 + dc, c1 + dc))
        m = ok[a] & ok[b]
        rows.append(idx[a][m])
        cols.append(idx[b][m])
        wts.append(((cost[a][m] + cost[b][m]) / 2) * math.hypot(dr, dc))
    g = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(h * w, h * w)).tocsr()
    s, t = int(idx[start]), int(idx[goal])
    dist, pred = dijkstra(g, directed=False, indices=s, return_predecessors=True)
    if not np.isfinite(dist[t]):
        return None
    out, n = [], t
    while n != s and n >= 0:
        out.append(divmod(int(n), w))
        n = pred[n]
    out.append(divmod(s, w))
    return out[::-1]


def land_mask(bounds_3857, shape) -> np.ndarray:
    """Land (mask.gpkg layer land, OSM land polygons) on a grid over EPSG:3857 bounds (x0, y0, x1, y1)."""
    import geopandas as gpd
    import pyogrio
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    from pyproj import Transformer
    tr = Transformer.from_crs(3857, 4326, always_xy=True)
    lo0, la0 = tr.transform(bounds_3857[0], bounds_3857[1])
    lo1, la1 = tr.transform(bounds_3857[2], bounds_3857[3])
    g = pyogrio.read_dataframe(paths.DATA / "work" / REGION / "mask" / "mask.gpkg", layer="land",
                               bbox=(lo0, la0, lo1, la1))
    if not len(g):
        return np.zeros(shape, bool)
    g = gpd.GeoDataFrame(g, crs=4326).to_crs(3857)
    return rasterize([(q, 1) for q in g.geometry.values if q is not None and not q.is_empty], out_shape=shape,
                     transform=from_bounds(*bounds_3857, shape[1], shape[0]), fill=0, all_touched=False,
                     dtype="uint8").astype(bool)


# ---------------------------------------------------------------- sources

def router_candidates(raster_path: Path, index, log=print) -> tuple[list[dict], list[dict], dict]:
    """(candidates, leg records for the AIS step, report) from the viewer's router on the pack's routing raster."""
    from . import routebench as RB
    from . import waterroute as W
    r = W.Raster(raster_path)
    plan, skipped = [], {}
    try:
        for lid, area, name, pts in LEGS:
            ll, miss = [], None
            for p in pts:
                try:
                    lon, lat = resolve(p, index)
                except KeyError as e:
                    miss = str(e)
                    break
                s_ = snap(r, lon, lat) if isinstance(p, str) else (lon, lat)   # coordinates are in water already
                if s_ is None:
                    miss = f"no water within {SNAP_M / 1000:g} km of {p}"
                    break
                ll.append(s_)
            if miss:
                skipped[lid] = miss
                continue
            plan.append((lid, area, name, ll))
    finally:
        r.close()
    legs = [(a, b) for _, _, _, ll in plan for a, b in zip(ll, ll[1:])]
    log(f"  router: {len(plan)} candidate routes, {len(legs)} legs at {DFT} ft on {raster_path.name}"
        f" ({len(skipped)} skipped)")
    t0 = time.time()
    res = RB.run_legs(legs, DFT, raster_path, {}) if legs else []
    log(f"  router: {time.time() - t0:.0f} s")
    out, recs, i = [], [], 0
    r = W.Raster(raster_path)
    for lid, area, name, ll in plan:
        parts = res[i:i + len(ll) - 1]
        i += len(ll) - 1
        if not all(p["found"] for p in parts):
            why = "; ".join(sorted({str(p["reason"]) for p in parts if not p["found"]}))
            wp = water_path(r, ll)
            if wp is None:
                skipped[lid] = "no passage: " + why
                continue
            line = simplify_ll(wp[0], 40.0)
            km = ground_km(line)
            reason = (f"The router finds no passage here ({why}): the pack has depths for only {wp[1]:.0%} of this "
                      "way. Shortest way by water around the land instead, deeper water preferred where there is a "
                      "depth. Depth unknown: move its points onto the channel you use.")
            out.append(feature(f"rt-{lid}", {"type": "LineString", "coordinates": line}, area, name, "channel",
                               "water-path", "low", reason, km=round(km, 2), covered=round(wp[1], 2)))
            recs.append({"id": lid, "area": area, "name": name, "points": ll, "coords": line})
            skipped[lid] = "router: no passage; water-path instead"
            continue
        coords = []
        for p in parts:
            c = p["coords"]
            coords.extend(c if not coords else c[1:])
        km = sum(p["km"] for p in parts)
        red = sum(p["shallow_km"] or 0 for p in parts)
        hard = sum(p["hard_km"] or 0 for p in parts)
        line = simplify_ll(coords, 30.0)
        conf = "medium" if red < 0.05 and hard < 0.1 else "low"
        reason = (f"Router's least-cost water route at {DFT} ft (keeps to deeper water and off coral, prefers known "
                  f"channels): {km:.1f} km, {red:.2f} km shallower than {DFT} ft, {hard:.2f} km over coral or rock. "
                  "Depths: the pack's charts and satellite depths, not a survey.")
        out.append(feature(f"rt-{lid}", {"type": "LineString", "coordinates": line}, area, name, "channel",
                           "router", conf, reason, km=round(km, 2), shallow_km=round(red, 2), hard_km=round(hard, 2),
                           dft=DFT))
        recs.append({"id": lid, "area": area, "name": name, "points": ll, "coords": line})
    r.close()
    return out, recs, {"routes": len(out), "legs": len(legs), "skipped": skipped}


def ais_candidates(recs: list[dict], log=print) -> tuple[list[dict], dict]:
    """Least-cost paths over the AIS 2023 transit counts between the router legs' end points (decision 0046 Q5:
    bench data; drawn for the owner to judge only)."""
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import Window
    if not AIS_TIF.exists():
        return [], {"ais": "no raster"}
    tr = Transformer.from_crs(4326, 3857, always_xy=True)
    out, rep = [], {}
    with rasterio.open(AIS_TIF) as src:
        for rec in recs:
            pts = [tr.transform(x, y) for x, y in rec["points"]]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            m = AIS_MARGIN_M / math.cos(math.radians(rec["points"][0][1]))
            x0, x1, y0, y1 = min(xs) - m, max(xs) + m, min(ys) - m, max(ys) + m
            c0, r0 = ~src.transform * (x0, y1)
            c1, r1 = ~src.transform * (x1, y0)
            c0, r0 = max(0, int(c0)), max(0, int(r0))
            c1, r1 = min(src.width, int(math.ceil(c1))), min(src.height, int(math.ceil(r1)))
            if c1 - c0 < 3 or r1 - r0 < 3:
                continue
            win = Window(c0, r0, c1 - c0, r1 - r0)
            a = src.read(1, window=win).astype(np.float64)
            if (a > 0).mean() < 0.002:
                rep[rec["id"]] = "no AIS traffic in the window"
                continue
            wt = src.window_transform(win)
            b = (wt.c, wt.f + wt.e * a.shape[0], wt.c + wt.a * a.shape[1], wt.f)
            land = land_mask(b, a.shape)
            cost = 1.0 + 9.0 * np.exp(-a / 3.0)
            cost[land] = np.inf
            cells = []
            for x, y in pts:
                cc, rr = ~wt * (x, y)
                cells.append((min(a.shape[0] - 1, max(0, int(rr))), min(a.shape[1] - 1, max(0, int(cc)))))
            path = []
            for s, t in zip(cells, cells[1:]):
                seg = grid_path(cost, s, t)
                if seg is None:
                    path = None
                    break
                path.extend(seg if not path else seg[1:])
            if not path:
                rep[rec["id"]] = "no AIS path"
                continue
            share = float(np.mean([a[p] > 0 for p in path]))
            med = float(np.median([a[p] for p in path]))
            if share < AIS_MIN_SHARE:
                rep[rec["id"]] = f"traffic on {share:.0%} of the path only"
                continue
            back = Transformer.from_crs(3857, 4326, always_xy=True)
            ll = [back.transform(*(wt * (c + 0.5, r + 0.5))) for r, c in path]
            line = simplify_ll(ll, 60.0)
            km = ground_km(line)
            reason = (f"Busiest way between the same end points in the AIS 2023 transit counts (100 m cells): "
                      f"{share:.0%} of it on cells with traffic, median {med:g} transits a year. Bench data until "
                      "the owner settles 0046 Q5; AIS mixes all vessel types and does not know depth.")
            out.append(feature(f"ais-{rec['id']}", {"type": "LineString", "coordinates": line}, rec["area"],
                               rec["name"] + " (AIS 2023)", "channel", "ais-2023", "low", reason, km=round(km, 2),
                               ais_share=round(share, 2), ais_median=med))
            rep[rec["id"]] = f"kept, {share:.0%} on traffic"
    log(f"  ais: {len(out)} paths kept")
    return out, rep


def cut_candidates(raster_path: Path, log=print) -> tuple[list[dict], dict]:
    """A passage through each research cut position: least-cost path from the bank side to the sound side through
    the deepest covered water, land blocked (decision 0048, 'depth-cut')."""
    from . import waterroute as W
    r = W.Raster(raster_path)
    out, rep = [], {}
    cell = W.WORLD / (W.TILE * 2 ** W.Z_FINE)
    try:
        for f in research_points():
            p = f["properties"]
            if p.get("kind") != "cut" or "label point" in p["name"]:
                continue
            lon, lat = f["geometry"]["coordinates"][:2]
            k = math.cos(math.radians(lat))
            d = (CUT_RING_M[1] + 400) / 111320.0
            a, gx0, gy0, land = local_grid(r, (lon - d / k, lat - d, lon + d / k, lat + d), CUT_STEP)
            c = cell * CUT_STEP
            covered = (a != W.NODATA) & ~land
            bank = covered & (a < W.DEEP)
            ocean = ~land & ((a == W.NODATA) | (a == W.DEEP))
            gx, gy = W.global_cell(lon, lat, W.Z_FINE)
            pr, pc = (gy - gy0) / CUT_STEP, (gx - gx0) / CUT_STEP
            rr, cc = np.mgrid[0:a.shape[0], 0:a.shape[1]]
            dist = np.hypot(rr - pr, cc - pc) * c * k
            ring = (dist >= CUT_RING_M[0]) & (dist <= CUT_RING_M[1])
            if not (ring & bank).any() or not (ring & ocean).any() or not land[dist < CUT_RING_M[1]].any():
                rep[p["name"]] = "no bank / sound pair around it"
                continue

            def pick(m):
                vr, vc = (rr[m] - pr), (cc[m] - pc)
                ang = np.arctan2(vr, vc)
                mean = math.atan2(np.sin(ang).mean(), np.cos(ang).mean())
                i = int(np.argmin(np.abs(np.angle(np.exp(1j * (ang - mean))))))
                return (int(rr[m][i]), int(cc[m][i])), mean
            sb, ab = pick(ring & bank)
            so, ao = pick(ring & ocean)
            if abs(math.degrees(np.angle(np.exp(1j * (ab - ao))))) < 90:
                rep[p["name"]] = "bank and sound on the same side"
                continue
            path = grid_path(depth_cost(a, land), sb, so)
            if path is None:
                rep[p["name"]] = "no water passage"
                continue
            path = trim_cut(path, land, c * k)
            ll = [_cell_ll(gx0, gy0, CUT_STEP, rr_, cc_) for rr_, cc_ in path]
            near = min(math.hypot((x - lon) * k, y - lat) * 111320.0 for x, y in ll)
            vals = [int(a[q]) for q in path if covered[q] and a[q] < W.DEEP]
            least = min(vals) if vals else None
            line = simplify_ll(ll, 20.0)
            least_txt = (f"least depth along it {least / 3.048:.0f} ft where the pack has a depth" if least is not None
                         else "no depth in the pack along it")
            reason = (f"Passage between the cays from the bank side to the sound side through the deepest water the "
                      f"pack shows, near the research position of {p['name']} ({near:.0f} m from it; that position "
                      f"was placed by judgment and may be km out); {least_txt}. Check it on the imagery.")
            out.append(feature(f"cut-{slug(p['name'])}", {"type": "LineString", "coordinates": line},
                               area_of(lon, lat), p["name"], "cut", "depth-cut", "low", reason,
                               km=round(ground_km(line), 2), least_ft=None if least is None else round(least / 3.048, 1)))
            rep[p["name"]] = "kept"
    finally:
        r.close()
    log(f"  cuts: {len(out)} of {len(rep)} research cuts")
    return out, rep


CUT_KEEP_M = 1200.0                            # a cut line keeps this much either side of its narrowest point


def trim_cut(path, land: np.ndarray, cell_m: float, keep_m: float = CUT_KEEP_M):
    """The part of a bank-to-sound path within keep_m (along it) of its narrowest point between the land."""
    from scipy.ndimage import distance_transform_edt
    if len(path) < 3:
        return path
    dl = distance_transform_edt(~land)
    d = np.array([dl[q] for q in path])
    n = len(path)
    lo, hi = n // 10, n - n // 10                  # the narrowest point, away from the two open-water ends
    i0 = lo + int(np.argmin(d[lo:hi])) if hi > lo else n // 2
    steps = [0.0] + [math.hypot(path[j][0] - path[j - 1][0], path[j][1] - path[j - 1][1]) * cell_m for j in range(1, n)]
    cum = np.cumsum(steps)
    keep = np.abs(cum - cum[i0]) <= keep_m
    return [q for q, k_ in zip(path, keep) if k_]


def waypoint_candidates() -> list[dict]:
    """Research cut and anchorage positions, and the Pub. 147 positions: waypoints for the owner to move or drop."""
    import csv
    out = []
    for f in research_points():
        p = f["properties"]
        if p.get("kind") not in ("cut", "anchorage") or "label point" in p["name"] or not f.get("geometry"):
            continue
        lon, lat = f["geometry"]["coordinates"][:2]
        src = (p.get("sources") or [{}])[0]
        conf = "low" if p.get("confidence") == "low" else "community"
        reason = (f"Research position of a {p['kind']} (2026-11-30, {p.get('coord_method') or 'by judgment'}; "
                  f"{src.get('publisher') or 'no source'}): where to look, may be km out. Move it onto the spot or reject.")
        out.append(feature(f"wp-{slug(p['name'])}", {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                           area_of(lon, lat), p["name"], "waypoint", "research", conf, reason))
    if ROUTES_CSV.exists():
        with ROUTES_CSV.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                lon, lat = float(r["lon"]), float(r["lat"])
                out.append(feature(f"pub147-{slug(r['name'])}", {"type": "Point", "coordinates": [lon, lat]},
                                   area_of(lon, lat), r["name"], "waypoint", "nga-pub147", "low",
                                   f"NGA Sailing Directions Pub. 147 ({r['source_ref']}): named {r['kind']} position "
                                   "to 1 minute (about 1.8 km). Move it onto the spot or reject."))
    return out


def layer_candidates() -> list[dict]:
    """The Channels layer's existing Bahamas features (OSM seamarks, ENC at Bimini) for the owner to confirm."""
    import pyogrio
    import shapely
    gp = paths.DATA / "work" / REGION / "channels" / "channels.gpkg"
    if not gp.exists():
        return []
    g = pyogrio.read_dataframe(gp)
    out = []
    for _, r in g.iterrows():
        if r["kind"] in ("position",) or str(r["kind"]).startswith("owner-") or r.geometry is None:
            continue
        geom = shapely.set_precision(r.geometry, 1e-6)
        prefix = "osm" if r["source"] == "osm-seamarks" else "enc"
        c = geom.representative_point()
        dft = r["depth_ft"]
        depth = f", {dft:g} ft" if isinstance(dft, (int, float)) and dft == dft else ""
        nm = r["name"] if isinstance(r["name"], str) and r["name"] else str(r["kind"])
        reason = (f"Already in the Channels layer: {r['kind']}{depth} from "
                  f"{'OpenStreetMap seamarks' if prefix == 'osm' else 'the NOAA ENC'}. Confirm it or reject it.")
        kind = "area" if geom.geom_type in ("Polygon", "MultiPolygon") else "channel"
        out.append(feature(geom_key(prefix, geom), json.loads(shapely.to_geojson(geom)), area_of(c.x, c.y),
                           nm, kind, r["source"], r["confidence"], reason, layer_kind=r["kind"]))
    return out


def observation_candidates() -> list[dict]:
    if not OBSERVATIONS.exists():
        return []
    out = []
    for f in json.loads(OBSERVATIONS.read_text(encoding="utf-8"))["features"]:
        p, g = f["properties"], f.get("geometry")
        if not g or g["type"] != "LineString":
            continue
        kind = "caution" if p.get("kind") == "caution-channel" else "channel"
        sketch = "SKETCH" in (p.get("geometry_from") or "")
        reason = (f"Traced from your screenshot ({p.get('date')}): {p.get('note')}"
                  + (" Sketch only: move its points onto the real track." if sketch else ""))
        c = g["coordinates"][len(g["coordinates"]) // 2]
        out.append(feature(f"obs-{p['id']}", {"type": "LineString", "coordinates": simplify_ll(g["coordinates"], 12.0)},
                           area_of(*c), p["id"].replace("-", " ").capitalize(), kind, "owner-observation",
                           "owner" if p.get("confidence") == "owner" else "medium", reason))
    return out


# ---------------------------------------------------------------- imagery-traced channels (0055 pilot)

IMAGERY_GEOJSON = paths.DATA / "work" / REGION / "channelnet" / "channelnet.geojson"
IMAGERY_PREFIX = "ic"
IMAGERY_MIN_KM = 0.3


def imagery_candidates(src: Path = IMAGERY_GEOJSON) -> list[dict]:
    """Class C pieces of gisnav.channelnet: visible channels the pack's cells close, to confirm or reject (0055 owner
    question 2 default; conductor 2026-12-06: "none routes unconfirmed"). Pieces more than half inside a drying bank
    (curated/<region>-drying-banks.geojson; owner 2026-12-07, 0055 amendment) are no candidates."""
    if not Path(src).exists():
        return []
    import shapely
    from .channelnet import LEVEL_FT
    from .reef import bank_polygons
    banks = bank_polygons(REGION)
    out = []
    for f in json.loads(Path(src).read_text(encoding="utf-8"))["features"]:
        p = f["properties"]
        if p.get("cls") != "C" or p.get("km", 0) < IMAGERY_MIN_KM:
            continue
        ln = shapely.LineString(f["geometry"]["coordinates"])
        if any(ln.intersection(g).length > 0.5 * ln.length for g in banks):
            continue
        cs = simplify_ll(f["geometry"]["coordinates"], 5.0)
        if len(cs) < 2:
            continue
        ft = LEVEL_FT.get(p.get("feat_dm"), math.floor(p.get("feat_dm", 0) / 3.048))
        cid = geom_key(IMAGERY_PREFIX, shapely.LineString(cs))
        seen = round(100 * p.get("seen", 0))
        bits = [f"Channel traced from the satellite picture (decision 0055 pilot): the depth surface shows a trough "
                f"here that reads about {ft} ft after the margin, but the pack's depth cells do not join along it, "
                f"so the router does not use it."]
        if p.get("laser_n"):
            bits.append(f"{p['laser_n']} ICESat-2 laser depths nearby"
                        + (f", {p['laser_d']:+.1f} m against the estimate" if p.get("laser_d") is not None else "") + ".")
        if seen:
            bits.append(f"Shows in the photo on {seen} % of its length.")
        bits.append("Accept only where you know it is open: it then routes as your line.")
        mid = cs[len(cs) // 2]
        near = next((a["name"].replace(" (test)", "") for a in AREAS if a["id"] == area_of(*mid)), None)
        where = f", {near}" if near else f", {abs(mid[1]):.2f} N {abs(mid[0]):.2f} W"
        out.append(feature(cid, {"type": "LineString", "coordinates": cs}, "imagery-channels",
                           f"Traced channel, reads {ft} ft ({p['km']:.1f} km){where}", "channel", "imagery-trace", "low",
                           " ".join(bits), km=round(p["km"], 2), feat_ft=ft, cls="C"))
    return out


def add_imagery(log=print) -> dict:
    """Merge imagery_candidates() into the existing candidates file without re-running the router candidates
    (replacing earlier imagery-trace ones)."""
    fc = json.loads(VIEWER_FILE.read_text(encoding="utf-8"))           # the copy the viewer ships
    keep = [f for f in fc["features"] if f["properties"].get("source") != "imagery-trace"]
    new = imagery_candidates()
    done = reviewed_ids()
    for f in new:
        if f["id"] in done:
            f["properties"]["reviewed"] = done[f["id"]]
    return _write(keep + new, {"imagery": {"candidates": len(new), "km": round(sum(f["properties"]["km"] for f in new), 1)}},
                  time.time(), log)


# ---------------------------------------------------------------- build

def reviewed_ids(owner: dict | None = None) -> dict[str, str]:
    """candidate id -> 'accepted' | 'rejected' from the committed owner file."""
    owner = owner if owner is not None else load_owner()
    out = {}
    for f in owner["features"]:
        cid = f["properties"].get("from_candidate")
        if cid:
            out[cid] = "accepted"
    for c in owner.get("confirmed_candidates", []):
        out[c["candidate_id"]] = "accepted"
    for c in owner.get("rejected_candidates", []):
        out[c["candidate_id"]] = "rejected"
    return out


def build_candidates(routes: bool = True, ais: bool = True, log=print) -> dict:
    from . import channels as CH
    t0 = time.time()
    raster = paths.work(REGION, "waterroute") / CH.ROUTING_RASTER
    if not raster.exists():
        raster = CH.routing_source(REGION)
    index = place_index()
    feats, rep = [], {"raster": raster.name, "dft": DFT}
    if routes:
        rc, recs, rrep = router_candidates(raster, index, log)
        feats += rc
        rep["router"] = rrep
        if ais:
            ac, arep = ais_candidates(recs, log)
            feats += ac
            rep["ais"] = arep
    cc, crep = cut_candidates(raster, log)
    feats += cc
    rep["cuts"] = crep
    feats += waypoint_candidates() + layer_candidates() + observation_candidates() + imagery_candidates()
    return _write(feats, rep, t0, log)


def _write(feats: list[dict], rep: dict, t0: float, log=print) -> dict:
    seen = set()
    uniq = []
    for f in feats:
        if f["id"] in seen:
            continue
        seen.add(f["id"])
        uniq.append(f)
    done = reviewed_ids()
    for f in uniq:
        if f["id"] in done:
            f["properties"]["reviewed"] = done[f["id"]]
    order = {a["id"]: i for i, a in enumerate(AREAS)}
    uniq.sort(key=lambda f: (order.get(f["properties"]["area"], 99), f["properties"]["kind"] == "waypoint", f["id"]))
    body = json.dumps(uniq, sort_keys=True, separators=(",", ":"), allow_nan=False)
    fc = {"type": "FeatureCollection",
          "gisnav_review": {"format": FORMAT_CANDIDATES, "region": REGION,
                            "build": hashlib.sha256(body.encode()).hexdigest()[:12],
                            "built": time.strftime("%Y-%m-%d"), "dft": DFT, "areas": AREAS,
                            "attribution": ATTRIBUTION},
          "features": uniq}
    wd = workdir()
    (wd / "candidates.geojson").write_text(json.dumps(fc, indent=1), encoding="utf-8", newline="\n")
    VIEWER_FILE.parent.mkdir(parents=True, exist_ok=True)
    VIEWER_FILE.write_text(json.dumps(fc, separators=(",", ":")), encoding="utf-8", newline="\n")
    counts: dict = {}
    for f in uniq:
        k = f["properties"]["source"]
        counts[k] = counts.get(k, 0) + 1
    rep.update({"features": len(uniq), "by_source": counts, "build": fc["gisnav_review"]["build"],
                "bytes_viewer": VIEWER_FILE.stat().st_size, "seconds": round(time.time() - t0, 1)})
    (wd / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  candidates: {len(uniq)} ({counts}); {VIEWER_FILE.stat().st_size:,} B")
    return rep


# ---------------------------------------------------------------- importer

def empty_owner() -> dict:
    return {"type": "FeatureCollection", "name": "bahamas-channels-owner", "format": FORMAT_OWNER,
            "description": "The owner's own channel lines, cautions and waypoints in the Bahamas, validated or drawn on "
                           "the review page (decision 0048). The owner's own work, not third-party data: source "
                           "'owner', confidence 'owner'. Written by python -m gisnav.channel_review import.",
            "imports": [], "confirmed_candidates": [], "rejected_candidates": [], "notes": [], "deleted": [],
            "features": []}


def load_owner(path: Path = CURATED) -> dict:
    if not path.exists():
        return empty_owner()
    d = json.loads(path.read_text(encoding="utf-8"))
    base = empty_owner()
    for k, v in base.items():
        d.setdefault(k, v)
    return d


class ExportError(ValueError):
    pass


def _check_coords(geom: dict) -> list:
    t = geom.get("type")
    c = geom.get("coordinates")
    pts = [c] if t == "Point" else c if t == "LineString" else None
    if pts is None:
        raise ExportError(f"geometry type {t} not allowed (Point or LineString)")
    if t == "LineString" and len(pts) < 2:
        raise ExportError("a line needs at least 2 points")
    out = []
    for p in pts:
        if not isinstance(p, (list, tuple)) or len(p) < 2:
            raise ExportError(f"bad position {p!r}")
        x, y = float(p[0]), float(p[1])
        if not (math.isfinite(x) and math.isfinite(y)) or not (BBOX[0] <= x <= BBOX[2] and BBOX[1] <= y <= BBOX[3]):
            raise ExportError(f"position {x}, {y} outside the Bahamas")
        out.append([round(x, 6), round(y, 6)])
    return out[0] if t == "Point" else out


def parse_export(d: dict) -> list[dict]:
    """Validated review items of an exported file (format FORMAT_EXPORT, written by viewer/review.js)."""
    meta = d.get("gisnav_review") or {}
    if d.get("type") != "FeatureCollection" or meta.get("format") != FORMAT_EXPORT:
        raise ExportError(f"not a review export (format {meta.get('format')!r}, want {FORMAT_EXPORT})")
    if meta.get("region") != REGION:
        raise ExportError(f"region {meta.get('region')!r}, want {REGION}")
    items = []
    for f in d.get("features", []):
        p = f.get("properties") or {}
        rid = str(p.get("review_id") or "")
        if not ID_RE.match(rid):
            raise ExportError(f"bad review_id {rid!r}")
        status = p.get("status")
        if status not in ("accepted", "rejected", "pending", "drawn", "deleted"):
            raise ExportError(f"{rid}: bad status {status!r}")
        kind = p.get("kind")
        if status in ("accepted", "drawn") and kind not in (*OWNER_KINDS, "area"):
            raise ExportError(f"{rid}: bad kind {kind!r}")
        geom = f.get("geometry")
        coords = None
        if status == "accepted" and kind != "area" and not geom and p.get("stale"):
            status = "stale"                           # judged on a candidate no longer built, points never moved
        if status in ("accepted", "drawn") and kind != "area":
            if not geom:
                raise ExportError(f"{rid}: no geometry")
            coords = _check_coords(geom)
            want = "Point" if kind == "waypoint" else "LineString"
            if geom["type"] != want:
                raise ExportError(f"{rid}: a {kind} must be a {want}")
        depth = p.get("depth_ft")
        if depth is not None:
            depth = float(depth)
            if not (0 <= depth <= 200):
                raise ExportError(f"{rid}: depth_ft {depth} out of range")
        items.append({"review_id": rid, "status": status, "kind": kind, "origin": p.get("origin"),
                      "geometry": None if coords is None else {"type": geom["type"], "coordinates": coords},
                      "name": (str(p["name"])[:120] if p.get("name") else None),
                      "note": (str(p["note"])[:2000] if p.get("note") else None), "depth_ft": depth,
                      "edited": bool(p.get("edited")), "candidate_source": p.get("candidate_source"),
                      "updated": str(p.get("updated") or meta.get("exported") or "")})
    return items


def merge(owner: dict, items: list[dict], meta: dict, file_name: str, today: str) -> tuple[dict, dict]:
    """The owner file with the review items applied (a later 'updated' wins; ties go to the new file)."""
    feats = {f["id"]: f for f in owner["features"]}
    conf = {c["candidate_id"]: c for c in owner["confirmed_candidates"]}
    rej = {c["candidate_id"]: c for c in owner["rejected_candidates"]}
    notes = {n["review_id"]: n for n in owner["notes"]}
    gone = {g["review_id"]: g for g in owner["deleted"]}     # lines the owner deleted: an older file cannot revive them

    n = {"accepted": 0, "rejected": 0, "drawn": 0, "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0,
         "stale_skipped": 0}
    for it in items:
        rid = it["review_id"]
        fid = rid                                        # candidate ids (rt-, cut-, ...) or the page's own- ids
        prev = feats.get(fid) or conf.get(rid) or rej.get(rid) or gone.get(rid)
        if prev is not None:
            pu = prev["properties"].get("updated") if "properties" in prev else prev.get("updated")
            if str(it["updated"]) < str(pu or ""):
                n["older_skipped"] += 1
                continue
        st = it["status"]
        if st == "stale":
            n["stale_skipped"] += 1
            continue
        if st == "pending":                              # undecided on the phone: withdraws an earlier verdict
            if feats.pop(fid, None) is not None or conf.pop(rid, None) is not None or rej.pop(rid, None) is not None:
                n["withdrawn"] += 1
            if it["note"]:
                notes[rid] = {"review_id": rid, "note": it["note"], "updated": it["updated"]}
                n["notes"] += 1
            else:
                notes.pop(rid, None)
            continue
        if st == "deleted":
            feats.pop(fid, None)
            gone[rid] = {"review_id": rid, "updated": it["updated"]}
            n["deleted"] += 1
            continue
        gone.pop(rid, None)
        if st == "rejected":
            feats.pop(fid, None)
            conf.pop(rid, None)
            rej[rid] = {"candidate_id": rid, "candidate_source": it["candidate_source"], "note": it["note"],
                        "updated": it["updated"]}
            n["rejected"] += 1
            continue
        rej.pop(rid, None)
        if it["kind"] == "area":                         # an existing layer polygon: confirmed, not copied
            conf[rid] = {"candidate_id": rid, "candidate_source": it["candidate_source"], "note": it["note"],
                         "updated": it["updated"]}
            n["accepted"] += 1
            continue
        if (it["origin"] != "owner" and it["candidate_source"] in ("osm-seamarks", "noaa-enc") and not it["edited"]
                and it["kind"] == "channel" and it["depth_ft"] is None):    # plain "yes": confirm, do not copy
            conf[rid] = {"candidate_id": rid, "candidate_source": it["candidate_source"], "note": it["note"],
                         "updated": it["updated"]}
            feats.pop(fid, None)
            n["accepted"] += 1
            continue
        dm = None if it["depth_ft"] is None else round(it["depth_ft"] * 0.3048, 2)
        props = {"id": fid, "kind": OWNER_KINDS[it["kind"]], "name": it["name"], "note": it["note"],
                 "depth_ft": it["depth_ft"], "depth_m": dm, "source": "owner", "confidence": "owner",
                 "from_candidate": None if it["origin"] == "owner" else rid,
                 "candidate_source": None if it["origin"] == "owner" else it["candidate_source"],
                 "edited": it["edited"] if it["origin"] != "owner" else True, "updated": it["updated"],
                 "imported": today}
        geom = it["geometry"]
        old = feats.get(fid)
        if old is not None and old["properties"].get("edited") and not it["edited"] and it["origin"] != "owner":
            geom = old["geometry"]                       # an accept on the raw candidate never undoes moved points
            props["edited"] = True
            if old["properties"].get("caution"):         # it belongs to the moved points (item 90: extended to deep water)
                props["caution"] = old["properties"]["caution"]
        feats[fid] = {"type": "Feature", "id": fid, "geometry": geom, "properties": props}
        n["drawn" if it["origin"] == "owner" else "accepted"] += 1
    out = dict(owner)
    out["features"] = [feats[k] for k in sorted(feats)]
    out["confirmed_candidates"] = [conf[k] for k in sorted(conf)]
    out["rejected_candidates"] = [rej[k] for k in sorted(rej)]
    out["notes"] = [notes[k] for k in sorted(notes)]
    out["deleted"] = [gone[k] for k in sorted(gone)]
    out["imports"] = list(owner["imports"]) + [{"file": file_name, "exported": meta.get("exported"),
                                                 "candidates_build": meta.get("candidates_build"),
                                                 "imported": today, **n}]
    return out, n


def import_file(src: Path, out: Path = CURATED, today: str | None = None, log=print) -> dict:
    d = json.loads(Path(src).read_text(encoding="utf-8-sig"))
    items = parse_export(d)
    owner, n = merge(load_owner(out), items, d.get("gisnav_review") or {}, Path(src).name,
                     today or time.strftime("%Y-%m-%d"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    log(f"  imported {Path(src).name} -> {out}: {json.dumps(n)}; {len(owner['features'])} owner features")
    return n


def observation_items(today: str) -> list[dict]:
    """The owner's observation lines (curated/bahamas-owner-observations.geojson) as accepted review items: channels
    become owner-channel lines with their minimum depth, caution channels owner-caution lines (decision 0049). The
    review id is the candidate's (obs-<id>), so the review page shows them as already accepted."""
    if not OBSERVATIONS.exists():
        return []
    items = []
    for f in json.loads(OBSERVATIONS.read_text(encoding="utf-8"))["features"]:
        p, g = f["properties"], f.get("geometry")
        if not g or g["type"] != "LineString" or p.get("kind") not in ("channel", "caution-channel"):
            continue
        caution = p["kind"] == "caution-channel"
        sketch = "SKETCH" in (p.get("geometry_from") or "")
        note = p.get("note") or ""
        if p.get("advice"):
            note += f" Advice: {p['advice']}."
        if sketch:
            note += " Sketch geometry (about 30 m): redraw it on the review page."
        d = None if caution else p.get("depth_ft_min")
        name = p["id"].replace("-", " ").capitalize() + (f" ({d:g} ft, owner)" if d is not None else " (owner caution)")
        items.append({"review_id": f"obs-{p['id']}", "status": "accepted", "kind": "caution" if caution else "channel",
                      "origin": "candidate", "geometry": {"type": "LineString", "coordinates": _check_coords(g)},
                      "name": name, "note": note.strip()[:2000], "depth_ft": None if d is None else float(d),
                      "edited": False, "candidate_source": "owner-observation", "updated": p.get("date") or today})
    return items


def adopt_observations(out: Path = CURATED, today: str | None = None, log=print) -> dict:
    """Merge the owner's observation lines into the owner Channels file (same merge as an import)."""
    today = today or time.strftime("%Y-%m-%d")
    items = observation_items(today)
    owner, n = merge(load_owner(out), items, {"exported": today}, OBSERVATIONS.name, today)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    log(f"  adopted {len(items)} observation lines -> {out}: {json.dumps(n)}")
    return n


# ---------------------------------------------------------------- screenshots

SHOTS = paths.REPO / "docs" / "screenshots" / "channel-review"
# (file, steps): each step is JavaScript run against window.gisnav.review (r) after the previous one settled.
SCENES = [
    ("01-menu-button", ["__menu__"]),
    ("02-sweetings-moores-area", ["r.setArea('sweetings-moores')"]),
    ("03-sweetings-moores-route-card", ["r.setArea('sweetings-moores')", "r.select('rt-sweetings-moores', true)"]),
    ("04-bimini-cat-cay-router-and-ais", ["r.setArea('bimini-cat-cay')"]),
    ("05-south-bimini-sketch-move-points", ["r.setArea('bimini-cat-cay')",
                                            "r.select('obs-south-bimini-north-cut', true)", "r.startEdit()"]),
    ("06-andros-town-nicholls-town", ["r.setArea('andros-nicholls')"]),
    ("07-calabash-cay", ["r.setArea('calabash-cay')"]),
    ("08-exumas-cut-card", ["r.setArea('exumas')", "r.select('cut-dotham-cut', true)"]),
    ("09-exumas-area", ["r.setArea('exumas')"]),
    ("10-abaco-area", ["r.setArea('abaco')"]),
    ("11-draw-caution", ["r.setArea('bimini-cat-cay')", "r.startDraw('caution')",
                         "r.addDrawPoint(-79.2722, 25.7062); r.addDrawPoint(-79.2650, 25.7071); "
                         "r.addDrawPoint(-79.2570, 25.7085)"]),
    ("12-accepted-and-rejected", ["r.setArea('bimini-cat-cay')", "r.select('rt-cat-cay-bimini-east'); r.accept()",
                                  "r.select('ais-gun-cay-bimini-east'); r.reject(); r.select(null)"]),
]


def screenshots(names=None, out: Path = SHOTS, log=print) -> list[Path]:
    """Phone-viewport screenshots of the review page (iPhone 14 size, 390 x 844 CSS px, 2x) on the built Bahamas
    pack, served from this checkout on 127.0.0.1 (nothing leaves the machine)."""
    import socket
    import threading
    import uvicorn
    from playwright.sync_api import sync_playwright
    from .serve import create_app
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    out.mkdir(parents=True, exist_ok=True)
    done = []
    settle = "window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()"
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name, steps in SCENES:
            if names and name not in names:
                continue
            ctx = br.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                 has_touch=True)
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
            review = steps != ["__menu__"]
            page.goto(f"http://127.0.0.1:{port}/?sw=0&pack={REGION}{'&review=channels' if review else ''}"
                      "#map=9/25.6/-78.4")
            page.wait_for_selector("body[data-ready='1']", timeout=120_000)
            if review:
                page.wait_for_function("window.gisnav.review.active()", timeout=60_000)
                for st in steps:
                    page.evaluate(f"() => {{ const r = window.gisnav.review; {st}; }}")
                    page.wait_for_function(settle, timeout=120_000)
            else:
                page.click("#panel-toggle")
            page.wait_for_function(settle, timeout=120_000)
            time.sleep(1.5)
            f = out / f"{name}.png"
            page.screenshot(path=str(f))
            if errs:
                raise RuntimeError(f"{name}: {errs}")
            done.append(f)
            log(f"  {f.name}")
            ctx.close()
        br.close()
    server.should_exit = True
    return done


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m gisnav.channel_review")
    sub = ap.add_subparsers(dest="step", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--no-routes", action="store_true", help="skip the router and AIS candidates (no browser)")
    c.add_argument("--no-ais", action="store_true", help="leave out the AIS 2023 candidates")
    sh = sub.add_parser("screenshots")
    sh.add_argument("names", nargs="*")
    i = sub.add_parser("import")
    i.add_argument("file", type=Path)
    i.add_argument("--out", type=Path, default=CURATED)
    sub.add_parser("add-imagery", help="the class C channels traced from imagery (0055 pilot) into the candidates")
    ob = sub.add_parser("adopt-observations", help="the owner's observation lines into the owner Channels file (0049)")
    ob.add_argument("--out", type=Path, default=CURATED)
    a = ap.parse_args(argv)
    log = lambda *x: print(*x, flush=True)   # noqa: E731
    if a.step == "candidates":
        build_candidates(routes=not a.no_routes, ais=not a.no_ais, log=log)
    elif a.step == "screenshots":
        screenshots(a.names or None, log=log)
    elif a.step == "add-imagery":
        add_imagery(log=log)
    elif a.step == "adopt-observations":
        adopt_observations(a.out, log=log)
    else:
        try:
            import_file(a.file, a.out, log=log)
        except ExportError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
