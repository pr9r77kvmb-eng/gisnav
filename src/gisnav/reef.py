"""Reef side, drying banks and channel pruning for the water router (decision 0055 amendment 2026-12-07, owner's word).

    python -m gisnav.reef zones [--region bahamas] [--raster routing/depth.pmtiles]
        -> data/work/<region>/reef/zones.pmtiles (z11, one plane: ZONE_OUT | ZONE_BANK bits), zones.geojson, report.json
    python -m gisnav.reef bank --bbox W,S,E,N [--max-dm 6] [--raster ...] -> a drying-bank polygon from the routing
        raster (to check against the owner's picture, then copy into curated/<region>-drying-banks.geojson)
    assemble: channelnet.ship() prunes the traced pieces (`prune`) and adds the zones as plane 2 of
        routing/connectors.pmtiles

Owner, 2026-12-07: "sailers know to stay outside of reef lines when travelling. However, motorboaters have good reason
to stay inside the reef and the depth constraint is actually more applicable to them. So the router being built around
motorboaters should stay inside the reef of Andros [...] delete the channel data not useful for routing (short
stretches that don't connect and go nowhere particular in terms of POI or feature)."

Reef line (`outside`): from data already on hand, no new source.
  - The reef system is the Allen Coral Atlas geomorphic map (v2 2023 package, data/raw/allen-coral-atlas): every class
    the atlas maps behind the reef front (lagoons, reef flats, reef crest, back reef slope, plateau). Its seaward edge
    is the reef line. The fore-reef classes (`FRONT`: Reef Slope, Sheltered Reef Slope) lie outside it. On east Andros
    the atlas maps the lagoon and reef flats out to the reef front, where the water drops past its mapping depth.
  - Outside the reef: water (routing raster coarse value 1-251) not in the reef system, within BAND_M of it, and
    within DEEP_REACH_M of water deeper than 25 m (coarse value 251): the fore-reef terrace and the drop-off, not the
    water shoreward of the reef (creek mouths, the bank behind the island), which is far from deep water.
  - The reef front: cells of the reef system within FRONT_M of the outside zone. The atlas maps the reef crest a
    median 465 m (p75 838 m) inside the system's seaward edge on east Andros (measured 2026-12-07 on the coarse
    grid, 1,157 edge cells), so a route along the very edge is still outside the crest. The front costs less than
    the outside (ZONE.front against ZONE.out in the router), so where the lagoon is narrower than the strip the route
    still keeps to the lagoon.
  - Areas (`AREAS`): the rule applies only inside these boxes (this task: Andros; the rest of the Great Bahama Bank is
    the follow-up task, which adds boxes here and nothing else).
Drying banks (`BANKS`): curated polygons the router keeps off where it can and no traced channel is kept in (owner,
2026-12-07, photo 4: the bank north and west of the Joulter Cays, "not worth ever considering for channels or
routing"). Each polygon was made from the routing raster (`bank`), checked against the owner's picture.

The router (viewer/waterrouting.js) multiplies the cost of a cell in a zone (ZONE.out, ZONE.bank there); what may be
routed (the slider) does not change, nothing opens or closes, and where no way inside the reef is open at the slider
the route still goes outside.

Pruning (`prune`): a traced piece is kept when each of its ends joins something: another kept piece (within JOIN_M), a
known channel or owner line, a POI (settlement, marina, anchorage) within POI_M, or open water at least NAV_DM deep
(a navigable area). Pieces with a loose end are dropped, again and again, until none is left (short dead-end spurs go,
whole chains between two such places stay). Dropped first: pieces in a drying bank, and pieces at least NAV_DM deep
all along their line (no slider level needs them: they lie in the navigable water itself).
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ZC, ZF, TILE = 11, 14, 256
ZONE_OUT, ZONE_BANK, ZONE_FRONT = 1, 2, 4    # bits of the zone plane
DEEP_DM = 251                               # routing raster: deeper than 25 m
BAND_M = 2500.0                             # seaward of the reef line
DEEP_REACH_M = 2500.0                       # ... and this near water deeper than 25 m
FRONT_M = 600.0                             # the reef front: the reef system's cells this near the outside zone
CLOSE_CELLS = 2                             # closing of the reef system (coarse cells, about 140 m): cuts stay inside
FRONT = ("Reef Slope", "Sheltered Reef Slope")
GEOMORPHIC_ZIP = "Northern-Caribbean--Florida---Bahamas-20230310014129.zip"
GEOMORPHIC_MEMBER = "Geomorphic-Map/geomorphic.gpkg"
# Where the reef rule applies (W, S, E, N). Andros: the barrier reef from Morgan's Bluff to the south end of the island.
AREAS = {"bahamas": [{"name": "andros", "bbox": (-78.40, 23.55, -77.40, 25.32)}]}
BANKS = {"bahamas": "bahamas-drying-banks.geojson"}           # in curated/
# pruning
JOIN_M = 150.0                              # an end within this of another kept piece joins it
CHANNEL_CELLS = 17                          # fine cells (about 150 m) to a known channel / owner line (plane 4)
POI_M = 1000.0
NAV_DM = 46                                 # need(15 ft): water this deep at a piece's end is a navigable area
NAV_CELLS = 8                               # fine cells round the end searched for it (about 70 m)
POI_KINDS = ("place", "access", "poi")      # search/names.json kinds: settlements, ramps / marinas, points of interest
NOTE = ("zone plane (decision 0055 amendment 2026-12-07): bit 1 outside the reef line (Allen Coral Atlas geomorphic "
        "reef system, seaward side near water deeper than 25 m), bit 4 the reef front (the system's cells within 600 m "
        "of it), bit 2 drying bank (curated); the router costs these cells more, nothing opens or closes")


# ------------------------------------------------------------------------------------------------ grid
def px(lon, lat, z: int):
    """Global pixel coordinates (float) of lon/lat at zoom z (256-pixel tiles)."""
    n = TILE * 2 ** z
    lat = np.clip(np.asarray(lat, float), -85.0511, 85.0511)
    s = np.sin(np.radians(lat))
    return (np.asarray(lon, float) + 180) / 360 * n, (0.5 - np.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def lonlat(x, y, z: int):
    n = TILE * 2 ** z
    return np.asarray(x, float) / n * 360 - 180, np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * np.asarray(y, float) / n))))


def cell_m(lat: float, z: int) -> float:
    return 40075016.686 * math.cos(math.radians(lat)) / (TILE * 2 ** z)


def mosaic(path: Path, bbox, z: int, plane: int = 0, fill: int = 255) -> tuple[np.ndarray, int, int]:
    """Plane `plane` of the routing raster's zoom-z tiles over bbox (tile-aligned): (array, x0, y0 global pixels)."""
    from pmtiles.reader import MmapSource, Reader
    (xa, xb), (ya, yb) = px([bbox[0], bbox[2]], [bbox[3], bbox[1]], z)
    tx0, tx1, ty0, ty1 = int(xa) >> 8, int(xb) >> 8, int(ya) >> 8, int(yb) >> 8
    a = np.full(((ty1 - ty0 + 1) * TILE, (tx1 - tx0 + 1) * TILE), fill, np.uint8)
    with Path(path).open("rb") as fh:
        rd = Reader(MmapSource(fh))
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                d = rd.get(z, tx, ty)
                if d is None:
                    continue
                t = np.frombuffer(gzip.decompress(d), np.uint8)
                if t.size < (plane + 1) * TILE * TILE:
                    continue
                a[(ty - ty0) * TILE:(ty - ty0 + 1) * TILE, (tx - tx0) * TILE:(tx - tx0 + 1) * TILE] = \
                    t[plane * TILE * TILE:(plane + 1) * TILE * TILE].reshape(TILE, TILE)
    return a, tx0 * TILE, ty0 * TILE


def rasterize(geoms, shape, x0: int, y0: int, z: int, all_touched: bool = False) -> np.ndarray:
    """Burn lon/lat polygons into a grid of zoom-z global pixels starting at (x0, y0)."""
    import shapely
    from rasterio.features import rasterize as rz

    def to_px(c):
        x, y = px(c[:, 0], c[:, 1], z)
        return np.column_stack([x - x0, y - y0])
    gs = [shapely.transform(g, to_px) for g in geoms if g is not None and not g.is_empty]
    if not gs:
        return np.zeros(shape, bool)
    return rz(((g, 1) for g in gs), out_shape=shape, fill=0, all_touched=all_touched, dtype="uint8").astype(bool)


def to_tiles(mask: np.ndarray, x0: int, y0: int, value: int) -> dict:
    out = {}
    for r in range(0, mask.shape[0], TILE):
        for c in range(0, mask.shape[1], TILE):
            m = mask[r:r + TILE, c:c + TILE]
            if m.any():
                out[((x0 + c) // TILE, (y0 + r) // TILE)] = np.where(m, value, 0).astype(np.uint8)
    return out


def merge_tiles(*ts: dict) -> dict:
    out: dict = {}
    for t in ts:
        for k, v in t.items():
            out[k] = out[k] | v if k in out else v.copy()
    return out


# ------------------------------------------------------------------------------------------------ reef line
def geomorphic_gpkg(region: str) -> Path:
    """The atlas geomorphic map, unpacked once into data/work/<region>/reef (3 GB; reading it inside the zip with a
    bounding box takes minutes, unpacked under a second)."""
    import zipfile

    from . import paths
    out = paths.work(region, "reef") / "geomorphic.gpkg"
    if not out.exists():
        src = paths.DATA / "raw" / "allen-coral-atlas" / "package" / GEOMORPHIC_ZIP
        with zipfile.ZipFile(src) as z, z.open(GEOMORPHIC_MEMBER) as f, (out.with_suffix(".tmp")).open("wb") as o:
            while chunk := f.read(1 << 24):
                o.write(chunk)
        out.with_suffix(".tmp").replace(out)
    return out


def read_geomorphic(gpkg: Path, bbox) -> list:
    """[(class, shapely geometry)] of the atlas polygons that touch bbox."""
    import pyogrio
    df = pyogrio.read_dataframe(gpkg, bbox=tuple(bbox), columns=["class"])
    return list(zip(df["class"], df.geometry))


def outside(depth: np.ndarray, inside: np.ndarray, lat: float, box: np.ndarray | None = None) -> np.ndarray:
    """Coarse cells outside the reef line: water (1-251) not in the reef system `inside`, within BAND_M of it and within
    DEEP_REACH_M of water deeper than 25 m; only where `box` (the area) is set."""
    from scipy import ndimage as ndi
    cm = cell_m(lat, ZC)
    water = (depth >= 1) & (depth <= DEEP_DM)
    d_in = ndi.distance_transform_edt(~inside) * cm
    deep = depth == DEEP_DM
    d_deep = ndi.distance_transform_edt(~deep) * cm if deep.any() else np.full(depth.shape, np.inf)
    out = water & ~inside & (d_in <= BAND_M) & (d_deep <= DEEP_REACH_M)
    return out & box if box is not None else out


def reef_system(classes_geoms, shape, x0: int, y0: int) -> np.ndarray:
    """The reef system on the coarse grid: every atlas class but the fore-reef ones, closed over CLOSE_CELLS (a cut
    through the reef stays inside), holes filled."""
    from scipy import ndimage as ndi
    geoms = [g for c, g in classes_geoms if c not in FRONT]
    m = rasterize(geoms, shape, x0, y0, ZC, all_touched=True)
    if CLOSE_CELLS:
        m = ndi.binary_closing(np.pad(m, CLOSE_CELLS), iterations=CLOSE_CELLS)[CLOSE_CELLS:-CLOSE_CELLS,
                                                                                CLOSE_CELLS:-CLOSE_CELLS]
    return ndi.binary_fill_holes(m)


def area_zones(raster: Path, gpkg: Path, area: dict, log=print) -> tuple[dict, dict]:
    """Zone tiles (ZONE_OUT) and a report for one area."""
    bb = area["bbox"]
    depth, x0, y0 = mosaic(raster, bb, ZC)
    (bx0, bx1), (by0, by1) = px([bb[0], bb[2]], [bb[3], bb[1]], ZC)
    box = np.zeros(depth.shape, bool)
    box[max(0, int(by0) - y0):int(by1) - y0 + 1, max(0, int(bx0) - x0):int(bx1) - x0 + 1] = True
    cg = read_geomorphic(gpkg, (bb[0] - 0.05, bb[1] - 0.05, bb[2] + 0.05, bb[3] + 0.05))
    inside = reef_system(cg, depth.shape, x0, y0)
    lat = (bb[1] + bb[3]) / 2
    out = outside(depth, inside, lat, box)
    from scipy import ndimage as ndi
    water = (depth >= 1) & (depth <= DEEP_DM)
    front = inside & water & box & (ndi.distance_transform_edt(~out) * cell_m(lat, ZC) <= FRONT_M) if out.any() \
        else np.zeros(depth.shape, bool)
    km2 = cell_m(lat, ZC) ** 2 / 1e6
    rep = {"name": area["name"], "bbox": list(bb), "atlas_polygons": len(cg), "reef_system_km2": round(inside[box].sum() * km2, 1),
           "outside_km2": round(out.sum() * km2, 1), "front_km2": round(front.sum() * km2, 1)}
    log(f"  reef {area['name']}: {json.dumps(rep)}")
    return merge_tiles(to_tiles(out, x0, y0, ZONE_OUT), to_tiles(front, x0, y0, ZONE_FRONT)), rep


def bank_polygons(region: str) -> list:
    """Curated drying-bank polygons (shapely) of the region; [] when it has none."""
    import shapely
    from . import paths
    name = BANKS.get(region)
    f = paths.REPO / "curated" / name if name else None
    if f is None or not f.exists():
        return []
    gj = json.loads(f.read_text(encoding="utf-8"))
    return [shapely.geometry.shape(ft["geometry"]) for ft in gj["features"]]


def bank_tiles(raster: Path, polys: list) -> dict:
    out: dict = {}
    for g in polys:
        b = g.bounds
        depth, x0, y0 = mosaic(raster, b, ZC)
        m = rasterize([g], depth.shape, x0, y0, ZC) & (depth >= 1) & (depth <= DEEP_DM)
        out = merge_tiles(out, to_tiles(m, x0, y0, ZONE_BANK))
    return out


def zones(region: str, raster: Path, log=print) -> tuple[dict, dict]:
    """{(tx, ty): (256, 256) uint8} zone tiles of the region (bits ZONE_OUT, ZONE_BANK) and a report."""
    t0 = time.time()
    areas = AREAS.get(region, [])
    tiles, reps = {}, []
    if areas:
        gpkg = geomorphic_gpkg(region)
        for a in areas:
            t, r = area_zones(raster, gpkg, a, log)
            tiles = merge_tiles(tiles, t)
            reps.append(r)
    polys = bank_polygons(region)
    bt = bank_tiles(raster, polys)
    tiles = merge_tiles(tiles, bt)
    rep = {"region": region, "areas": reps, "banks": len(polys),
           "bank_cells": int(sum(int((t & ZONE_BANK).astype(bool).sum()) for t in bt.values())),
           "tiles": len(tiles), "seconds": round(time.time() - t0, 1)}
    return tiles, rep


def zones_geojson(tiles: dict) -> dict:
    """The zone cells as polygons (for pictures and checks; not shipped)."""
    import shapely
    from rasterio.features import shapes
    feats = []
    for (tx, ty), t in tiles.items():
        for bit, name in ((ZONE_OUT, "outside the reef"), (ZONE_FRONT, "reef front"), (ZONE_BANK, "drying bank")):
            m = (t & bit).astype(np.uint8)
            if not m.any():
                continue
            for geom, v in shapes(m, mask=m.astype(bool)):
                g = shapely.geometry.shape(geom)
                g = shapely.transform(g, lambda c: np.column_stack(lonlat(c[:, 0] + tx * TILE, c[:, 1] + ty * TILE, ZC)))
                feats.append({"type": "Feature", "properties": {"zone": name},
                              "geometry": shapely.geometry.mapping(g)})
    return {"type": "FeatureCollection", "features": feats}


def add_zone_plane(conn: dict, zt: dict) -> dict:
    """Connector tiles {(tx, ty): (n, 256, 256)} with the zone tiles as plane 2: a tile with zones gets three planes
    (planes 0 and 1 as they were, zeros where absent); every other tile keeps its planes byte for byte."""
    out = {k: (t if t.ndim == 3 else t[None]) for k, t in conn.items()}
    for k, z in zt.items():
        if not z.any():
            continue
        t = out.get(k)
        p = [t[i] if t is not None and t.shape[0] > i else np.zeros((TILE, TILE), np.uint8) for i in range(2)]
        out[k] = np.stack(p + [z.astype(np.uint8)])
    return out


def read_zones(f: Path) -> dict:
    """{(tx, ty): (256, 256)} zone tiles of zones.pmtiles (`write_zones`)."""
    from .channelnet import read_plane
    return read_plane(f)


def write_zones(tiles: dict, out: Path, bbox) -> int:
    from .channelnet import write_connectors_v2
    return write_connectors_v2({k: v[None] for k, v in tiles.items()}, out, bbox, [], NOTE)


# ------------------------------------------------------------------------------------------------ drying bank
def derive_bank(raster: Path, bbox, max_dm: int = 6, close_cells: int = 3, min_km2: float = 5.0) -> dict:
    """A drying-bank polygon from the routing raster: the coarse cells in bbox where at least half the fine cells are
    water no deeper than max_dm (6 dm: 2 ft routed, the estimate at most 3 ft) or dry (0) amid it, closed and filled,
    the largest piece, simplified to about 100 m. GeoJSON Feature with how it was made."""
    import shapely
    from rasterio.features import shapes
    from scipy import ndimage as ndi
    fine, fx0, fy0 = mosaic(raster, bbox, ZF)
    shoal = fine <= max_dm                                          # 0 dries (charted 0, or closed), 1..max_dm very shallow
    h, w = fine.shape[0] // 8, fine.shape[1] // 8
    frac = shoal[:h * 8, :w * 8].reshape(h, 8, w, 8).mean(axis=(1, 3))
    m = frac >= 0.5
    coarse, cx0, cy0 = mosaic(raster, bbox, ZC)
    (bx0, bx1), (by0, by1) = px([bbox[0], bbox[2]], [bbox[3], bbox[1]], ZC)
    ox, oy = fx0 // 8 - cx0, fy0 // 8 - cy0
    box = np.zeros(m.shape, bool)
    box[max(0, int(by0) - cy0 - oy):int(by1) - cy0 - oy + 1, max(0, int(bx0) - cx0 - ox):int(bx1) - cx0 - ox + 1] = True
    m = m & box
    m = ndi.binary_opening(m, iterations=1)
    m = ndi.binary_closing(np.pad(m, close_cells), iterations=close_cells)[close_cells:-close_cells, close_cells:-close_cells]
    m = ndi.binary_fill_holes(m)
    lab, n = ndi.label(m)
    if not n:
        raise ValueError("no drying bank in the box")
    sizes = ndi.sum(m, lab, range(1, n + 1))
    keep = lab == (1 + int(np.argmax(sizes)))
    polys = [shapely.geometry.shape(g) for g, v in shapes(keep.astype(np.uint8), mask=keep)]
    g = shapely.unary_union(polys)
    x0, y0 = fx0 // 8, fy0 // 8
    g = shapely.transform(g, lambda c: np.column_stack(lonlat(c[:, 0] + x0, c[:, 1] + y0, ZC)))
    g = g.simplify(0.001)
    lat = (bbox[1] + bbox[3]) / 2
    km2 = float(keep.sum()) * cell_m(lat, ZC) ** 2 / 1e6
    if km2 < min_km2:
        raise ValueError(f"largest drying piece {km2:.1f} km2 < {min_km2}")
    return {"type": "Feature", "geometry": shapely.geometry.mapping(g),
            "properties": {"km2": round(km2, 1), "max_dm": max_dm, "bbox": list(bbox), "raster": str(raster)}}


# ------------------------------------------------------------------------------------------------ pruning
def _metric(lat0: float):
    k = math.cos(math.radians(lat0))
    return lambda lon, lat: (np.asarray(lon) * 111320.0 * k, np.asarray(lat) * 110574.0)


def pois(pack_dir: Path) -> list[tuple[float, float]]:
    """POIs of a pack (lon, lat): search/names.json places, marinas and ramps, points of interest; anchorage areas of
    features/marine.gpkg (achare, a point inside each)."""
    out = []
    f = pack_dir / "search" / "names.json"
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        kinds = [k[0] for k in d.get("kinds", [])]
        for n in d.get("names", []):
            if 0 <= n[1] < len(kinds) and kinds[n[1]] in POI_KINDS:
                out.append((float(n[2]), float(n[3])))
    m = pack_dir / "features" / "marine.gpkg"
    if m.exists():
        try:
            import pyogrio
            df = pyogrio.read_dataframe(m, layer="achare")
            for g in df.geometry:
                if g is not None and not g.is_empty:
                    p = g.representative_point()
                    out.append((p.x, p.y))
        except Exception:                                       # noqa: BLE001  (no layer: no anchorages)
            pass
    return out


class _Fine:
    """Fine cells of a routing raster by lon/lat: plane 0 depth (NODATA where no tile), plane 4 cells to the nearest
    known channel cell (CH_FAR where the tile has no plane 4)."""
    CH_FAR = 255

    def __init__(self, raster: Path):
        from pmtiles.reader import MmapSource, Reader
        self._fh = Path(raster).open("rb")
        self._rd = Reader(MmapSource(self._fh))
        self._c: dict = {}

    def _tile(self, x: int, y: int):
        k = (x >> 8, y >> 8)
        if k not in self._c:
            d = self._rd.get(ZF, *k)
            self._c[k] = None if d is None else np.frombuffer(gzip.decompress(d), np.uint8)
        return self._c[k]

    def val(self, x: int, y: int, plane: int = 0) -> int:
        t = self._tile(x, y)
        if t is None or t.size < (plane + 1) * TILE * TILE:
            return 255 if plane == 0 else (self.CH_FAR if plane == 4 else 0)
        return int(t[plane * TILE * TILE + (y & 255) * TILE + (x & 255)])

    def end_anchor(self, lon: float, lat: float) -> str | None:
        x, y = (int(t) for t in px(lon, lat, ZF))
        if self.val(x, y, 4) <= CHANNEL_CELLS:
            return "channel"
        for dy in range(-NAV_CELLS, NAV_CELLS + 1):
            for dx in range(-NAV_CELLS, NAV_CELLS + 1):
                if dx * dx + dy * dy <= NAV_CELLS * NAV_CELLS and NAV_DM <= self.val(x + dx, y + dy) <= DEEP_DM:
                    return "open water"
        return None

    def close(self):
        self._fh.close()


def prune(feats: list[dict], raster: Path, pack_dir: Path | None, banks: list, log=print) -> tuple[list[dict], dict]:
    """Keep the traced pieces whose ends join something (module docstring). feats: GeoJSON LineString features with
    properties cls (A / B / C) and strict_dm (channelnet.features); class C is never kept (it does not route; the
    channel review keeps it as a candidate). Returns (kept features, report with counts and km before / after)."""
    import shapely
    from shapely.strtree import STRtree
    ab = [f for f in feats if f["properties"].get("cls") in ("A", "B")]
    km = lambda fs: round(sum(f["properties"].get("km", 0) for f in fs), 1)
    rep = {"before": {"pieces": len(feats), "km": km(feats), "ab_pieces": len(ab), "ab_km": km(ab)}}
    if not ab:
        return [], {**rep, "after": {"pieces": 0, "km": 0}}
    lat0 = float(np.mean([c[1] for f in ab for c in f["geometry"]["coordinates"][:1]]))
    to_m = _metric(lat0)
    lines = []
    for f in ab:
        c = np.asarray(f["geometry"]["coordinates"], float)
        x, y = to_m(c[:, 0], c[:, 1])
        lines.append(shapely.LineString(np.column_stack([x, y])))
    bank_m = [shapely.transform(b, lambda c: np.column_stack(to_m(c[:, 0], c[:, 1]))) for b in banks]
    alive = np.ones(len(ab), bool)
    in_bank = np.zeros(len(ab), bool)
    for b in bank_m:
        for i, ln in enumerate(lines):
            if alive[i] and ln.intersection(b).length > 0.5 * ln.length:
                in_bank[i] = True
    alive &= ~in_bank
    deep = np.array([f["properties"].get("line_dm", 0) >= NAV_DM for f in ab]) & ~in_bank
    alive &= ~deep
    # anchors at each end
    P = pois(pack_dir) if pack_dir is not None else []
    ptree = STRtree([shapely.Point(*to_m(a, b)) for a, b in P]) if P else None
    fine = _Fine(raster)
    anchor = [[None, None] for _ in ab]
    why: dict = {}
    for i, f in enumerate(ab):
        c = f["geometry"]["coordinates"]
        for e, (lon, lat) in enumerate((c[0], c[-1])):
            a = None
            if ptree is not None and len(ptree.query(shapely.Point(*to_m(lon, lat)), predicate="dwithin",
                                                      distance=POI_M)):
                a = "poi"
            if a is None:
                a = fine.end_anchor(lon, lat)
            anchor[i][e] = a
            if a:
                why[a] = why.get(a, 0) + 1
    fine.close()
    ends = [(shapely.Point(ln.coords[0]), shapely.Point(ln.coords[-1])) for ln in lines]
    tree = STRtree(lines)
    joins = [[set(), set()] for _ in ab]
    for i, (a, b) in enumerate(ends):
        for e, p in enumerate((a, b)):
            for j in tree.query(p, predicate="dwithin", distance=JOIN_M):
                if j != i:
                    joins[i][e].add(int(j))
    rounds = 0
    while True:
        rounds += 1
        drop = [i for i in np.flatnonzero(alive)
                if any(anchor[i][e] is None and not any(alive[j] for j in joins[i][e]) for e in (0, 1))]
        if not drop:
            break
        alive[drop] = False
    kept = [f for f, k in zip(ab, alive) if k]
    rep["after"] = {"pieces": len(kept), "km": km(kept),
                    "by_class": {c: {"pieces": sum(1 for f in kept if f["properties"]["cls"] == c),
                                     "km": km([f for f in kept if f["properties"]["cls"] == c])} for c in "AB"}}
    rep["dropped"] = {"class_c": len(feats) - len(ab), "drying_bank": int(in_bank.sum()), "deep": int(deep.sum()),
                      "loose_end": int((~alive & ~in_bank & ~deep).sum()), "rounds": rounds}
    rep["end_anchors"] = why
    rep["pois"] = len(P)
    log(f"  channel pruning: {json.dumps(rep)}")
    return kept, rep


def plane_of(feats: list[dict]) -> dict:
    """{(tx, ty): (256, 256) uint8} z11 tiles: each kept piece's strict level on the coarse cells of its line as a
    4-connected chain (the format of channelnet.plane), the largest where pieces meet."""
    from .channelnet import _four
    tiles: dict = {}
    for f in feats:
        s = int(f["properties"]["strict_dm"])
        c = np.asarray(f["geometry"]["coordinates"], float)
        pts = [c[0]]
        for a, b in zip(c[:-1], c[1:]):                         # samples every ~10 m along the line
            n = max(1, int(math.hypot((b[0] - a[0]) * 101000, (b[1] - a[1]) * 110574) // 10))
            pts += [a + (b - a) * k / n for k in range(1, n + 1)]
        p = np.asarray(pts)
        x, y = px(p[:, 0], p[:, 1], ZC)
        rc = np.column_stack([np.floor(y), np.floor(x)]).astype(np.int64)
        keep = np.ones(len(rc), bool)
        keep[1:] = (np.diff(rc, axis=0) != 0).any(axis=1)
        for gy, gx in _four(rc[keep]):
            k = (int(gx) // TILE, int(gy) // TILE)
            t = tiles.setdefault(k, np.zeros((TILE, TILE), np.uint8))
            t[gy % TILE, gx % TILE] = max(t[gy % TILE, gx % TILE], s)
    return tiles


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    from . import paths
    ap = argparse.ArgumentParser(prog="python -m gisnav.reef")
    sub = ap.add_subparsers(dest="cmd", required=True)
    z = sub.add_parser("zones")
    z.add_argument("--region", default="bahamas")
    z.add_argument("--raster", type=Path)
    b = sub.add_parser("bank")
    b.add_argument("--bbox", required=True)
    b.add_argument("--max-dm", type=int, default=6)
    b.add_argument("--raster", type=Path)
    b.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "zones":
        raster = a.raster or paths.PACKS / a.region / "routing" / "depth.pmtiles"
        tiles, rep = zones(a.region, raster)
        wd = paths.work(a.region, "reef")
        bb = [min(ar["bbox"][0] for ar in AREAS[a.region]), min(ar["bbox"][1] for ar in AREAS[a.region]),
              max(ar["bbox"][2] for ar in AREAS[a.region]), max(ar["bbox"][3] for ar in AREAS[a.region])]
        rep["bytes"] = write_zones(tiles, wd / "zones.pmtiles", bb)
        (wd / "zones.geojson").write_text(json.dumps(zones_geojson(tiles)), encoding="utf-8")
        (wd / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
        print(json.dumps(rep))
    else:
        raster = a.raster or paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
        f = derive_bank(raster, tuple(float(v) for v in a.bbox.split(",")), a.max_dm)
        a.out.write_text(json.dumps({"type": "FeatureCollection", "features": [f]}), encoding="utf-8")
        print(json.dumps(f["properties"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
