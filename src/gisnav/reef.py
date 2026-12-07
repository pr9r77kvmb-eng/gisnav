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
    the atlas maps behind the reef front (lagoons, reef flats, reef crest, back reef slope, plateau), closed and
    filled. Its seaward edge is the reef line. The fore-reef classes (`FRONT`: Reef Slope, Sheltered Reef Slope) lie
    outside it where they touch the water beyond the whole system (a reef slope inside a lagoon stays in).
  - Outside the reef: water (routing raster coarse value 1-251) not in the reef system, within BAND_M of it, and
    within DEEP_REACH_M of water deeper than 25 m (coarse value 251) or FORE_REACH_M of the fore reef at the edge: the
    fore-reef terrace and the drop-off, not the water shoreward of the reef (creek mouths, the bank behind the island).
    The fore-reef test is pg-run #332 (verify #331 finding 1): off north-east Andros the water past the reef reads 6 m
    and the 25 m line lies beyond a strip with no depth, so the deep-water test alone left the reef edge inside.
  - The reef front: cells of the reef system within FRONT_M (250 m) of the outside zone: the reef top along the edge.
    The router's inside search (waterrouting.js INSIDE) closes the front and the outside but near a leg's ends.
  - Areas (`areas`): the whole region in AREA_STEP-degree boxes (pg-run #332, owner: "the rest of the Bahamas bank").
Drying banks: curated polygons (`BANKS`: owner, 2026-12-07, photo 4: the bank north and west of the Joulter Cays, "not
worth ever considering for channels or routing", made from the routing raster with `bank` and checked against the
picture) and, by the same rule over the whole region, `rule_banks` (BANK_* constants). The router keeps off them where
it can and no traced channel is kept in them.

The router (viewer/waterrouting.js) multiplies the cost of a cell in a zone (ZONE.out, ZONE.front, ZONE.bank there)
and searches again inside the reef (INSIDE); what may be routed (the slider) does not change, and where no way inside
the reef is open at the slider the route still goes outside.

Pruning (`prune`): a traced piece is kept when each of its ends joins something: another kept piece (within JOIN_M), a
known channel or owner line, a POI (settlement, marina, anchorage) within POI_M, or open water at the piece's own level
(`_Fine.role`: the water at least strict_dm deep round the end, the piece's corridor left out, covers AREA_M2 or runs
out of a PAD_M window). Pieces with a loose end are dropped, again and again, until none is left (short dead-end spurs
go, whole chains between two such places stay). Dropped first: pieces in a drying bank, pieces at least NAV_DM deep all
along their line and straight tile-seam lines; and, each round, redundant pieces (their two ends join at their level
through the water round them) find no anchor in open water, so they stay only as links of a network (verify #331
finding 2; owner item 41).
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
FRONT_M = 250.0                             # the reef front: the reef system's cells this near the outside zone
FORE_REACH_M = 1000.0                       # outside also: this near the atlas fore reef at the system's seaward edge
CLOSE_CELLS = 2                             # closing of the reef system (coarse cells, about 140 m): cuts stay inside
FRONT = ("Reef Slope", "Sheltered Reef Slope")
GEOMORPHIC_ZIP = "Northern-Caribbean--Florida---Bahamas-20230310014129.zip"
GEOMORPHIC_MEMBER = "Geomorphic-Map/geomorphic.gpkg"
# Where the reef rule applies: the whole region (owner, 2026-12-07: "Also upgrade the router for the rest of the
# Bahamas bank"; pg-run #332), in AREA_STEP-degree boxes read AREA_PAD wider (the distances of the rule reach 2.5 km
# past a box's edge; each box writes its own cells only). Zones only arise where the atlas maps a reef system.
from .pipelines import params as _params, regions_with as _regions_with
_ZONES = {rid: _params(rid, "reef_zones") for rid in sorted(_regions_with("reef_zones"))}   # decision 0056
AREAS = {rid: p["areas"] for rid, p in _ZONES.items()}
AREA_STEP, AREA_PAD = 2.0, 0.1
BANKS = {rid: p["banks"] for rid, p in _ZONES.items() if p.get("banks")}   # in curated/ (the Bahamas: bahamas-drying-banks.geojson)
# Drying banks by rule (`rule_banks`), the rule the owner's photo-4 bank was made with (`derive_bank`): coarse cells
# where at least half the fine cells are water no deeper than BANK_DM or dry amid it, opened once, closed over
# BANK_CLOSE cells, holes filled; every piece of at least BANK_MIN_KM2. Staged in data/work/<region>/reef/banks.geojson
# for the raster they were made from.
BANK_DM, BANK_CLOSE, BANK_MIN_KM2, BANK_STEP = 6, 3, 5.0, 1.0
# pruning
JOIN_M = 150.0                              # an end within this of another kept piece joins it
CHANNEL_CELLS = 17                          # fine cells (about 150 m) to a known channel / owner line (plane 4)
POI_M = 1000.0
NAV_DM = 46                                 # need(15 ft): a piece this deep all along lies in the navigable water itself
# A piece's role at its own level s (strict_dm, verify #331 finding 2: the 15 ft anchor of the pilot stripped
# troughs whose ends lie in 6-10 ft water, and kept lines through open water just under 15 ft): in a window of the
# fine cells round it (PAD_M), water at least s deep without the piece's own corridor (CORRIDOR_M either side of its
# line but its last END_M at each end, whose cells are that end's):
#   redundant   its two ends join through that water: the piece is not the way through at its level. Counted, not
#               dropped (DROP_REDUNDANT), but open water is no anchor for its ends: it stays only as a link between
#               kept pieces, POIs or known channels ("short stretches that don't connect" go): on the pilot box 2,830 of 3,218 pieces are, the owner's photo-2 channels on
#               the north Andros reef among them ("relatively well connected and useful for a router"), and a kept
#               piece also marks its water as high confidence on the route (owner item 41 asks)
#   open end    the end's water at level s covers AREA_M2 or runs out of the window: it leads somewhere
PAD_M, CORRIDOR_M, END_M, AREA_M2 = 1000.0, 100.0, 60.0, 250_000.0
DROP_REDUNDANT = False
SEAM_DEG = 0.0002                           # a piece straighter than this in lat or lon over SEAM_KM: a tile seam
SEAM_KM = 0.5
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


class CachedReader:
    """pmtiles Reader whose get() keeps the header and the directories it has read (the library parses the root and a
    leaf directory again for every tile: 10 ms a tile, 30 s for a one-degree box of z14 tiles)."""

    def __init__(self, get_bytes):
        from pmtiles.reader import Reader
        self._rd = Reader(get_bytes)
        self.get_bytes = get_bytes
        self.h = self._rd.header()
        self._dirs: dict = {}

    def _dir(self, off: int, n: int):
        from pmtiles.tile import deserialize_directory
        k = (off, n)
        if k not in self._dirs:
            if len(self._dirs) > 256:
                self._dirs.clear()
            self._dirs[k] = deserialize_directory(self.get_bytes(off, n))
        return self._dirs[k]

    def get(self, z: int, x: int, y: int):
        from pmtiles.tile import find_tile, zxy_to_tileid
        tid, h = zxy_to_tileid(z, x, y), self.h
        off, n = h["root_offset"], h["root_length"]
        for _ in range(4):
            r = find_tile(self._dir(off, n), tid)
            if not r:
                return None
            if r.run_length == 0:
                off, n = h["leaf_directory_offset"] + r.offset, r.length
            else:
                return self.get_bytes(h["tile_data_offset"] + r.offset, r.length)
        return None


def mosaic(path: Path, bbox, z: int, plane: int = 0, fill: int = 255) -> tuple[np.ndarray, int, int]:
    """Plane `plane` of the routing raster's zoom-z tiles over bbox (tile-aligned): (array, x0, y0 global pixels)."""
    from pmtiles.reader import MmapSource
    (xa, xb), (ya, yb) = px([bbox[0], bbox[2]], [bbox[3], bbox[1]], z)
    tx0, tx1, ty0, ty1 = int(xa) >> 8, int(xb) >> 8, int(ya) >> 8, int(yb) >> 8
    a = np.full(((ty1 - ty0 + 1) * TILE, (tx1 - tx0 + 1) * TILE), fill, np.uint8)
    with Path(path).open("rb") as fh:
        rd = CachedReader(MmapSource(fh))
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


def outside(depth: np.ndarray, inside: np.ndarray, lat: float, box: np.ndarray | None = None,
            fore: np.ndarray | None = None) -> np.ndarray:
    """Coarse cells outside the reef line: water (1-251) not in the reef system `inside`, within BAND_M of it and
    within DEEP_REACH_M of water deeper than 25 m or FORE_REACH_M of `fore` (the fore reef at the system's seaward
    edge: off north-east Andros the water past it reads 6 m and the 25 m line lies beyond a strip with no depth, so
    the deep-water test alone left the reef edge inside, verify #331 finding 1); only where `box` (the area) is set."""
    from scipy import ndimage as ndi
    cm = cell_m(lat, ZC)
    water = (depth >= 1) & (depth <= DEEP_DM)
    d_in = ndi.distance_transform_edt(~inside) * cm
    deep = depth == DEEP_DM
    near = ndi.distance_transform_edt(~deep) * cm <= DEEP_REACH_M if deep.any() else np.zeros(depth.shape, bool)
    if fore is not None and fore.any():
        near |= ndi.distance_transform_edt(~fore) * cm <= FORE_REACH_M
    out = water & ~inside & (d_in <= BAND_M) & near
    return out & box if box is not None else out


def _close(m: np.ndarray) -> np.ndarray:
    from scipy import ndimage as ndi
    if not CLOSE_CELLS:
        return m
    return ndi.binary_closing(np.pad(m, CLOSE_CELLS), iterations=CLOSE_CELLS)[CLOSE_CELLS:-CLOSE_CELLS,
                                                                            CLOSE_CELLS:-CLOSE_CELLS]


def reef_system(classes_geoms, shape, x0: int, y0: int, with_fore: bool = False):
    """The reef system on the coarse grid: every atlas class but the fore-reef ones, closed over CLOSE_CELLS (a cut
    through the reef stays inside), holes filled, less the fore reef at its seaward edge. with_fore: (system, fore
    reef at the edge): the FRONT-class pieces that touch the water beyond the whole system (fore reef included, closed
    and filled); a reef slope inside a lagoon touches none and stays in the system."""
    from scipy import ndimage as ndi
    m = rasterize([g for c, g in classes_geoms if c not in FRONT], shape, x0, y0, ZC, all_touched=True)
    fore = rasterize([g for c, g in classes_geoms if c in FRONT], shape, x0, y0, ZC)
    edge = np.zeros(shape, bool)
    if fore.any():
        ext = ~ndi.binary_fill_holes(_close(m | fore))
        lab, _ = ndi.label(fore)
        ids = np.unique(lab[ndi.binary_dilation(ext) & fore])
        edge = np.isin(lab, ids[ids > 0])
    inside = ndi.binary_fill_holes(_close(m)) & ~edge
    return (inside, edge) if with_fore else inside


def areas(region: str) -> list[dict]:
    """The boxes the reef rule runs in: AREAS[region] as a list, or "region": the region's box in AREA_STEP boxes."""
    a = AREAS.get(region, [])
    if a != "region":
        return a
    from . import regions
    rb = regions.get(region).box.bbox
    out, y = [], math.floor(rb[1] / AREA_STEP) * AREA_STEP
    while y < rb[3]:
        x = math.floor(rb[0] / AREA_STEP) * AREA_STEP
        while x < rb[2]:
            b = (max(x, rb[0]), max(y, rb[1]), min(x + AREA_STEP, rb[2]), min(y + AREA_STEP, rb[3]))
            out.append({"name": f"{b[0]:.0f}_{b[1]:.0f}", "bbox": b})
            x += AREA_STEP
        y += AREA_STEP
    return out


def area_zones(raster: Path, gpkg: Path, area: dict, log=print) -> tuple[dict, dict]:
    """Zone tiles (ZONE_OUT, ZONE_FRONT) and a report for one area: the rule run AREA_PAD wider, the cells of the area
    kept."""
    core = area["bbox"]
    bb = (core[0] - AREA_PAD, core[1] - AREA_PAD, core[2] + AREA_PAD, core[3] + AREA_PAD)
    depth, x0, y0 = mosaic(raster, bb, ZC)
    (bx0, bx1), (by0, by1) = px([core[0], core[2]], [core[3], core[1]], ZC)
    box = np.zeros(depth.shape, bool)
    box[max(0, int(by0) - y0):int(by1) - y0, max(0, int(bx0) - x0):int(bx1) - x0] = True
    cg = read_geomorphic(gpkg, bb)
    if not cg:
        return {}, {"name": area["name"], "bbox": list(core), "atlas_polygons": 0}
    inside, fore = reef_system(cg, depth.shape, x0, y0, with_fore=True)
    lat = (bb[1] + bb[3]) / 2
    out = outside(depth, inside, lat, box, fore)
    from scipy import ndimage as ndi
    water = (depth >= 1) & (depth <= DEEP_DM)
    front = inside & water & box & (ndi.distance_transform_edt(~out) * cell_m(lat, ZC) <= FRONT_M) if out.any() \
        else np.zeros(depth.shape, bool)
    km2 = cell_m(lat, ZC) ** 2 / 1e6
    rep = {"name": area["name"], "bbox": list(core), "atlas_polygons": len(cg), "reef_system_km2": round(inside[box].sum() * km2, 1),
           "outside_km2": round(out.sum() * km2, 1), "front_km2": round(front.sum() * km2, 1)}
    log(f"  reef {area['name']}: {json.dumps(rep)}")
    return merge_tiles(to_tiles(out, x0, y0, ZONE_OUT), to_tiles(front, x0, y0, ZONE_FRONT)), rep


def bank_polygons(region: str, raster: Path | None = None, log=print) -> list:
    """Drying-bank polygons (shapely) of the region: the curated ones, and with `raster` those of the rule
    (`rule_banks`, staged for that raster); [] when it has none."""
    import shapely
    from . import paths
    name = BANKS.get(region)
    f = paths.REPO / "curated" / name if name else None
    out = []
    if f is not None and f.exists():
        out = [shapely.geometry.shape(ft["geometry"]) for ft in json.loads(f.read_text(encoding="utf-8"))["features"]]
    if raster is not None and name:
        out += [shapely.geometry.shape(ft["geometry"]) for ft in rule_banks(region, raster, log=log)["features"]]
    return out


def rule_banks(region: str, raster: Path, log=print) -> dict:
    """The drying banks of the rule (BANK_* constants) over the region's estimate boxes, staged in
    data/work/<region>/reef/banks.geojson for this raster (made again for another)."""
    from . import paths
    from .channelnet import bank_boxes, sha256
    f = paths.work(region, "reef") / "banks.geojson"
    sha = sha256(raster)
    if f.exists():
        gj = json.loads(f.read_text(encoding="utf-8"))
        if gj.get("raster_sha256") == sha:
            return gj
    t0 = time.time()
    feats = []
    for b in bank_boxes(region, BANK_STEP):
        feats += derive_banks(raster, b)
    gj = {"type": "FeatureCollection", "raster_sha256": sha, "rule": {"max_dm": BANK_DM, "close_cells": BANK_CLOSE,
          "min_km2": BANK_MIN_KM2}, "seconds": round(time.time() - t0, 1), "features": feats}
    f.write_text(json.dumps(gj), encoding="utf-8")
    log(f"  drying banks by rule: {len(feats)}, {sum(ft['properties']['km2'] for ft in feats):.0f} km2, "
        f"{gj['seconds']} s")
    return gj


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
    ars = areas(region)
    tiles, reps = {}, []
    if ars:
        gpkg = geomorphic_gpkg(region)
        for a in ars:
            t, r = area_zones(raster, gpkg, a, log)
            tiles = merge_tiles(tiles, t)
            reps.append(r)
    polys = bank_polygons(region, raster, log=log)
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
def derive_banks(raster: Path, core, max_dm: int = BANK_DM, close_cells: int = BANK_CLOSE,
                 min_km2: float = BANK_MIN_KM2) -> list[dict]:
    """Every drying bank of the rule whose cells lie mostly in `core` (read BANK_PAD wider; a bank across the edge is
    the box's that holds its representative point): GeoJSON Features."""
    import shapely
    from rasterio.features import shapes
    from scipy import ndimage as ndi
    pad = 0.05
    bb = (core[0] - pad, core[1] - pad, core[2] + pad, core[3] + pad)
    fine, fx0, fy0 = mosaic(raster, bb, ZF)
    h, w = fine.shape[0] // 8, fine.shape[1] // 8
    m = (fine[:h * 8, :w * 8] <= max_dm).reshape(h, 8, w, 8).mean(axis=(1, 3)) >= 0.5
    del fine
    m = ndi.binary_opening(m, iterations=1)
    m = ndi.binary_closing(np.pad(m, close_cells), iterations=close_cells)[close_cells:-close_cells, close_cells:-close_cells]
    m = ndi.binary_fill_holes(m)
    lab, n = ndi.label(m)
    if not n:
        return []
    x0, y0 = fx0 // 8, fy0 // 8
    lat = (core[1] + core[3]) / 2
    km2c = cell_m(lat, ZC) ** 2 / 1e6
    sizes = ndi.sum(m, lab, range(1, n + 1))
    out = []
    for i in np.flatnonzero(sizes * km2c >= min_km2):
        k = lab == i + 1
        g = shapely.unary_union([shapely.geometry.shape(gg) for gg, v in shapes(k.astype(np.uint8), mask=k)])
        g = shapely.transform(g, lambda c: np.column_stack(lonlat(c[:, 0] + x0, c[:, 1] + y0, ZC))).simplify(0.001)
        p = g.representative_point()
        if not (core[0] <= p.x < core[2] and core[1] <= p.y < core[3]):
            continue
        out.append({"type": "Feature", "geometry": shapely.geometry.mapping(g),
                    "properties": {"km2": round(float(sizes[i]) * km2c, 1), "max_dm": max_dm, "rule": True}})
    return out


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
        from pmtiles.reader import MmapSource
        self._fh = Path(raster).open("rb")
        self._rd = CachedReader(MmapSource(self._fh))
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
        return None

    def window(self, x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
        """Plane 0 over fine cells [x0, x1) x [y0, y1), NODATA where no tile."""
        out = np.full((y1 - y0, x1 - x0), 255, np.uint8)
        for ty in range(y0 >> 8, ((y1 - 1) >> 8) + 1):
            for tx in range(x0 >> 8, ((x1 - 1) >> 8) + 1):
                t = self._tile(tx << 8, ty << 8)
                if t is None:
                    continue
                a = t[:TILE * TILE].reshape(TILE, TILE)
                ra, rb = max(y0, ty << 8), min(y1, (ty + 1) << 8)
                ca, cb = max(x0, tx << 8), min(x1, (tx + 1) << 8)
                out[ra - y0:rb - y0, ca - x0:cb - x0] = a[ra - (ty << 8):rb - (ty << 8), ca - (tx << 8):cb - (tx << 8)]
        if len(self._c) > 400:                                  # pieces come in space order: keep the recent tiles
            for k in list(self._c)[:200]:
                del self._c[k]
        return out

    def role(self, coords, s: int) -> tuple[bool, list[bool]]:
        """(redundant, [open end 0, open end 1]) of a piece at its level s (module constants PAD_M ...)."""
        from scipy import ndimage as ndi
        c = np.asarray(coords, float)
        x, y = px(c[:, 0], c[:, 1], ZF)
        m = cell_m(float(c[:, 1].mean()), ZF)
        pad = int(PAD_M / m) + 2
        x0, y0 = int(x.min()) - pad, int(y.min()) - pad
        x1, y1 = int(x.max()) + pad + 1, int(y.max()) + pad + 1
        w = self.window(x0, y0, x1, y1)
        op = (w >= s) & (w != 255)
        line = np.zeros(w.shape, bool)
        xs, ys = x - x0, y - y0
        for i in range(len(xs) - 1):
            n = int(max(abs(xs[i + 1] - xs[i]), abs(ys[i + 1] - ys[i]), 1)) * 2 + 1
            line[np.round(np.linspace(ys[i], ys[i + 1], n)).astype(int), np.round(np.linspace(xs[i], xs[i + 1], n)).astype(int)] = True
        dist, (ir, ic) = ndi.distance_transform_edt(~line, return_indices=True)
        corr = dist <= CORRIDOR_M / m
        er = END_M / m
        ends = []
        for k in (0, -1):                       # the corridor's cells whose nearest line point is within END_M of end k
            rr, cc = np.ogrid[:w.shape[0], :w.shape[1]]
            near = line & (((rr - ys[k]) ** 2 + (cc - xs[k]) ** 2) <= er * er)
            ends.append(corr & near[ir, ic])
        open2 = op & ~(corr & ~(ends[0] | ends[1]))
        lab, n = ndi.label(open2)
        if not n:
            return False, [False, False]
        la, lb = (np.unique(lab[e & open2]) for e in ends)
        la, lb = la[la > 0], lb[lb > 0]
        redundant = bool(np.intersect1d(la, lb).size)
        size = np.bincount(lab.ravel())
        border = np.zeros(n + 1, bool)
        border[np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))] = True
        amin = AREA_M2 / (m * m)
        oe = [bool(any(size[i] >= amin or border[i] for i in ids)) for ids in (la, lb)]
        return redundant, oe

    def close(self):
        self._fh.close()


_R: dict = {}


def _role_init(feats: list[dict], raster: Path) -> None:
    _R.update(feats=feats, raster=raster)


def _role_job(idx: list[int]) -> list[tuple]:
    fine = _Fine(_R["raster"])
    out = []
    for i in idx:
        f = _R["feats"][i]
        out.append(fine.role(f["geometry"]["coordinates"], int(f["properties"]["strict_dm"])))
    fine.close()
    return out


def roles(feats: list[dict], raster: Path, jobs: int = 0) -> list[tuple]:
    """Fine.role of every feature (in space order, chunks over forked workers)."""
    import os
    order = sorted(range(len(feats)), key=lambda i: tuple(np.round(feats[i]["geometry"]["coordinates"][0], 1)))
    jobs = jobs or min(8, os.cpu_count() or 1)
    if jobs == 1 or len(feats) < 400:
        fine = _Fine(raster)
        res = {i: fine.role(feats[i]["geometry"]["coordinates"], int(feats[i]["properties"]["strict_dm"])) for i in order}
        fine.close()
        return [res[i] for i in range(len(feats))]
    import multiprocessing as mp
    chunks = [order[k:k + 200] for k in range(0, len(order), 200)]
    _R.update(feats=feats, raster=raster)
    try:
        if "fork" in mp.get_all_start_methods():     # the workers share _R
            pool = mp.get_context("fork").Pool(jobs)
        else:                                         # Windows: each worker gets the features once
            pool = mp.get_context("spawn").Pool(jobs, initializer=_role_init, initargs=(feats, raster))
        with pool:
            parts = pool.map(_role_job, chunks)
    finally:
        _R.clear()
    res = {i: r for ch, part in zip(chunks, parts) for i, r in zip(ch, part)}
    return [res[i] for i in range(len(feats))]


def seam(coords) -> bool:
    """A straight line along a row or column longer than SEAM_KM: a tile seam of the estimate, not a trough."""
    c = np.asarray(coords, float)
    lon, lat = np.ptp(c[:, 0]), np.ptp(c[:, 1])
    km = max(lon * 101.0, lat * 110.6)
    return km >= SEAM_KM and min(lon, lat) <= SEAM_DEG


def prune(feats: list[dict], raster: Path, pack_dir: Path | None, banks: list, log=print,
          jobs: int = 0) -> tuple[list[dict], dict]:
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
    sm = np.array([seam(f["geometry"]["coordinates"]) for f in ab]) & alive
    alive &= ~sm
    t0 = time.time()
    live = np.flatnonzero(alive)
    rl = roles([ab[i] for i in live], raster, jobs)
    red = np.zeros(len(ab), bool)
    open_end = [[False, False] for _ in ab]
    for i, (r, oe) in zip(live, rl):
        red[i] = r
        open_end[i] = oe
    if DROP_REDUNDANT:
        alive &= ~red
    t_roles = round(time.time() - t0, 1)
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
            if not alive[i]:
                continue
            if ptree is not None and len(ptree.query(shapely.Point(*to_m(lon, lat)), predicate="dwithin",
                                                      distance=POI_M)):
                a = "poi"
            if a is None:
                a = fine.end_anchor(lon, lat)
            if a is None and open_end[i][e] and not red[i]:     # a redundant piece lies in open water: no anchor
                a = "open water"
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
    rounds, before = 0, alive.copy()
    while True:
        rounds += 1
        drop = [i for i in np.flatnonzero(alive)
                if any(anchor[i][e] is None and not any(alive[j] for j in joins[i][e]) for e in (0, 1))]
        if not drop:
            break
        alive[drop] = False
    lonely = before & ~alive & red
    kept = [f for f, k in zip(ab, alive) if k]
    rep["after"] = {"pieces": len(kept), "km": km(kept),
                    "by_class": {c: {"pieces": sum(1 for f in kept if f["properties"]["cls"] == c),
                                     "km": km([f for f in kept if f["properties"]["cls"] == c])} for c in "AB"}}
    rep["dropped"] = {"class_c": len(feats) - len(ab), "drying_bank": int(in_bank.sum()), "deep": int(deep.sum()),
                      "seam": int(sm.sum()), "redundant": int(red.sum()) if DROP_REDUNDANT else 0,
                      "redundant_alone": int(lonely.sum()),
                      "loose_end": int((~alive & ~in_bank & ~deep & ~sm & ~lonely & ~(red if DROP_REDUNDANT else 0)).sum()),
                      "rounds": rounds}
    rep["redundant_kept"] = 0 if DROP_REDUNDANT else int((red & alive).sum())
    rep["roles_s"] = t_roles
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
        ars = areas(a.region)
        bb = [min(ar["bbox"][0] for ar in ars), min(ar["bbox"][1] for ar in ars),
              max(ar["bbox"][2] for ar in ars), max(ar["bbox"][3] for ar in ars)]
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
