"""Channels layer and the router's channel plane (decision 0047, from 0046's research).

    python -m gisnav.channels build   --region south-florida|bahamas   # data/work/<region>/channels/
    python -m gisnav.channels routing --region south-florida|bahamas   # data/work/<region>/waterroute/depth-channels.pmtiles

Layer (vector, source-layer "channels", one toggle "Channels" in the Boating preset). Every feature carries kind,
name, depth_m / depth_ft (charted or project depth; null where none), source and confidence:
  US (south-florida):
    ncf      USACE National Channel Framework channel quarter (project depth `depthmaintained`, feet)   official
    fairway  ENC FAIRWY                                                                                   official
    dredged  ENC DRGARE (DRVAL1)                                                                          official
    track    ENC RECTRC (recommended track; the ICW advisory line)                                        official
    navline  ENC NAVLNE                                                                                   official
    gate     segment between a port and a starboard lateral mark (ENC BOYLAT / BCNLAT, CATLAM 1 / 2) less than
             GATE_M apart whose segment touches one of the above                                         derived
  Bahamas: the ENC kinds above where the Bimini / Cay Sal cells have them (official); OSM seamark:type fairway,
    dredged_area, recommended_track, navigation_line (kinds osm-fairway, osm-dredged, osm-track, osm-navline;
    community, ODbL); data/raw/bahamas-routes/routes.csv positions as labelled points (kind position, low
    confidence; drawn only, never routed); the owner's own lines and waypoints from the review page
    (curated/bahamas-channels-owner.geojson, decision 0048): owner-channel (routed like a track), owner-caution
    (drawn dashed, never routed), owner-waypoint (drawn); source owner, confidence owner. OSM and ENC features the
    owner judged there carry owner_review = confirmed / rejected / superseded; a rejected or superseded OSM feature is not routed
    (an ENC feature is: published charts win).

  Both regions: offshore passages (curated/passages.geojson; owner, 2026-12-04), kind passage: thick rhumb lines
    between sea-side waypoints, labelled with the magnetic course each way (properties label, course_east_true /
    _mag, course_west_true / _mag, distance_nm, variation_deg); routed like a track; source owner.

Routing plane (decision 0047): the routing raster (gisnav-depth-v1, waterroute.py) gains plane 4 in tiles near a
channel, on the same z14 / z11 grid. Channel cells for routing = every polygon kind, plus TRACK_M either side of
track, navline, osm-track, osm-navline, plus gates (all-touched). Positions are not routed.
  z14 plane 4: cells to the nearest channel cell (Euclidean, whole cells), 0 = in one, NEAR_F = NEAR_F or more
  z11 plane 4: coarse cells to the nearest 8 x 8 block holding a channel cell (min fine distance // 8), 0 = holds one,
               NEAR_C = NEAR_C or more
Tiles without the plane keep 2 (or the 0044 bottom's 3 / 4) planes; a tile that gains plane 4 is padded: z14 plane 2
= 7 (no hard bottom), plane 3 = 0; z11 planes 2, 3 = 0. The router (viewer/waterrouting.js) reads plane 4 only to price
cells already open at the slider depth: it never opens or closes a cell.
"""
from __future__ import annotations

import csv
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

from . import paths

from .pipelines import params as _params, regions_with as _regions_with

REGIONS = _regions_with("channels")     # regions.yaml pipelines (decision 0056); was south-florida, bahamas
LAYER = "channels"
SOURCE_LAYER = "channels"
ZMIN, ZMAX = 8, 14
TRACK_M = 50.0             # 0046: a recommended track or navigation line counts as channel 50 m either side
GATE_M = 300.0             # port and starboard marks at most this far apart can form a gate
MIN_BAND = 3               # same as the depth raster (0027): coarser bands are too generalised
NEAR_F, NEAR_C = 64, 8     # plane-4 caps: 64 fine cells (about 560 m at lat 25), 8 coarse cells
PLANE = 4
ROUTING_RASTER = "depth-channels.pmtiles"
ROUTES_CSV = paths.DATA / "raw" / "bahamas-routes" / "routes.csv"
NCF = paths.DATA / "raw" / "usace-ncf"
POLY_KINDS = ("ncf", "fairway", "dredged", "osm-fairway", "osm-dredged")
LINE_KINDS = ("track", "navline", "osm-track", "osm-navline", "owner-channel", "passage")
PASSAGES = paths.REPO / "curated" / "passages.geojson"
PASSAGE_PROPS = ("label", "course_east_true", "course_east_mag", "course_west_true", "course_west_mag", "distance_nm",
                 "variation_deg")
OWNER_KINDS = ("owner-channel", "owner-caution", "owner-waypoint")
OSM_KIND = {"fairway": "osm-fairway", "dredged_area": "osm-dredged", "recommended_track": "osm-track",
            "navigation_line": "osm-navline"}
SOURCES = {
    "usace-ncf": {"id": "usace-ncf", "name": "U.S. Army Corps of Engineers National Channel Framework (channel quarters)",
                  "url": "https://geospatial-usace.opendata.arcgis.com/", "licence": "US Government work, public domain",
                  "edition": "Channel quarters as served on 2026-12-03", "edition_date": None, "retrieved": "2026-12-03"},
    "noaa-enc": {"id": "noaa-enc", "name": "NOAA Office of Coast Survey Electronic Navigational Charts",
                 "url": "https://charts.noaa.gov/ENCs/ENCs.shtml", "licence": "NOAA ENC user agreement, free"},
    "osm-seamarks": {"id": "osm-seamarks", "name": "OpenStreetMap seamarks (Geofabrik extract)",
                     "url": "https://download.geofabrik.de/", "licence": "ODbL 1.0, (c) OpenStreetMap contributors"},
    "nga-pub147": {"id": "nga-pub147", "name": "NGA Sailing Directions (Enroute) Pub. 147, 15th ed. 2015",
                   "url": "https://msi.nga.mil/Publications/SDEnroute",
                   "licence": "US Government work, no copyright claimed under Title 17 U.S.C.",
                   "edition": "15th ed. 2015", "edition_date": "2015", "retrieved": "2026-12-03"},
    "owner-passages": {"id": "owner-passages", "name": "Offshore passages drawn for the owner (rhumb lines; magnetic "
                       "variation WMM2025)", "url": "curated/passages.geojson", "licence": "the owner's own work; "
                       "WMM2025: NOAA NCEI / BGS, public domain", "edition": "2026-12-04", "edition_date": "2026-12-04",
                       "retrieved": "2026-12-04"},
    "owner": {"id": "owner", "name": "The owner's own channel lines and waypoints (review page, decision 0048)",
              "url": "curated/bahamas-channels-owner.geojson", "licence": "the owner's own work",
              "edition": "owner review imports", "edition_date": None, "retrieved": None},
}
# step channels, parameter attribution (config/pipelines.yaml default: NCF + ENC; the Bahamas: OSM, ENC, NGA Pub. 147)
ATTRIBUTION = {rid: _params(rid, "channels")["attribution"] for rid in sorted(REGIONS)}


def workdir(region_id: str) -> Path:
    d = paths.work(region_id, "channels")
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- collecting the sources

def _ft(m) -> float | None:
    try:
        m = float(m)
    except (TypeError, ValueError):
        return None
    return None if m != m else round(m / 0.3048, 1)


def _row(kind, name, depth_m, source, confidence, geom) -> dict:
    return {"kind": kind, "name": name or None, "depth_m": None if depth_m is None else round(float(depth_m), 2),
            "depth_ft": _ft(depth_m), "source": source, "confidence": confidence, "geometry": geom}


def enc_rows(full_gpkg: Path, bbox) -> list[dict]:
    """FAIRWY, DRGARE, RECTRC, NAVLNE (band >= MIN_BAND) from marine-full.gpkg."""
    import pyogrio
    rows = []
    if not full_gpkg.exists():
        return rows
    have = set(pyogrio.list_layers(full_gpkg)[:, 0])
    for layer, kind, dcol in (("fairwy", "fairway", "drval1"), ("drgare", "dredged", "drval1_m"),
                              ("rectrc", "track", None), ("navlne", "navline", None)):
        if layer not in have:
            continue
        g = pyogrio.read_dataframe(full_gpkg, layer=layer, bbox=tuple(bbox))
        g = g[g.geometry.notna() & ~g.geometry.is_empty & (g["band"].fillna(0) >= MIN_BAND)]
        for _, r in g.iterrows():
            d = r.get(dcol) if dcol else None
            rows.append(_row(kind, r.get("objnam"), d if d is not None and d == d else None, "noaa-enc", "official",
                             r.geometry))
    return rows


def ncf_rows(region_id: str, bbox) -> list[dict]:
    import geopandas as gpd
    f = NCF / f"{region_id}-quarter.geojson"
    if not f.exists():
        return []
    g = gpd.read_file(f, bbox=tuple(bbox))
    rows = []
    for _, r in g.iterrows():
        ft = r.get("depthmaintained")
        dm = float(ft) * 0.3048 if ft is not None and ft == ft and float(ft) > 0 else None
        name = r.get("sdsfeaturename")
        rows.append(_row("ncf", name.title() if isinstance(name, str) else None, dm, "usace-ncf", "official",
                         r.geometry))
    return rows


def gate_rows(full_gpkg: Path, bbox, channel_geoms) -> list[dict]:
    """Port-starboard pairs (nearest starboard mark of each port mark, mutual, within GATE_M) whose segment touches a
    channel geometry (polygons, or tracks buffered TRACK_M), in metres on EPSG:3857 scaled to the ground."""
    import geopandas as gpd
    import pandas as pd
    import pyogrio
    import shapely
    have = set(pyogrio.list_layers(full_gpkg)[:, 0]) if full_gpkg.exists() else set()
    marks = [pyogrio.read_dataframe(full_gpkg, layer=l, bbox=tuple(bbox), columns=["catlam", "band"])
             for l in ("boylat", "bcnlat") if l in have]
    if not marks or not len(channel_geoms):
        return []
    m = gpd.GeoDataFrame(pd.concat(marks, ignore_index=True), crs=4326)
    m = m[m.geometry.geom_type == "Point"]
    cat = m["catlam"].astype(str).str.strip()
    port, stbd = m[cat == "1"].to_crs(3857), m[cat == "2"].to_crs(3857)
    if not len(port) or not len(stbd):
        return []
    scale = 1 / np.cos(np.radians((bbox[1] + bbox[3]) / 2))
    tree = shapely.STRtree(stbd.geometry.values)
    pi, si = tree.query_nearest(port.geometry.values, max_distance=GATE_M * scale, return_distance=False)
    ptree = shapely.STRtree(port.geometry.values)
    s_best = dict(zip(*ptree.query_nearest(stbd.geometry.values, return_distance=False)))   # stbd -> nearest port
    chan = gpd.GeoSeries(channel_geoms, crs=4326).to_crs(3857)
    ctree = shapely.STRtree(chan.values)
    rows = []
    for p, s in zip(pi, si):
        if s_best.get(s) != p:
            continue                                     # mutual nearest only (staggered ICW marks pair badly)
        seg = shapely.LineString([port.geometry.values[p], stbd.geometry.values[s]])
        if not len(ctree.query(seg, predicate="intersects")):
            continue
        rows.append(_row("gate", None, None, "noaa-enc", "derived",
                         gpd.GeoSeries([seg], crs=3857).to_crs(4326).iloc[0]))
    return rows


def osm_rows(region_id: str, bbox) -> tuple[list[dict], str | None]:
    """OSM seamark fairway / dredged_area / recommended_track / navigation_line from the region's Geofabrik extract."""
    import subprocess

    import osmium
    import shapely
    from .land.osm import edition_date, region_extract
    pbf = region_extract(region_id)
    if pbf is None:
        return [], None
    filt = workdir(region_id) / "osm-channels.osm.pbf"
    if not filt.exists() or filt.stat().st_mtime < pbf.stat().st_mtime:
        subprocess.run(["osmium", "tags-filter", "--overwrite", "-o", str(filt), str(pbf),
                        "nwr/seamark:type=" + ",".join(OSM_KIND)], check=True)
    wkb = osmium.geom.WKBFactory()
    rows = []
    box = shapely.box(*bbox)
    for o in (osmium.FileProcessor(str(filt)).with_locations().with_areas()
              .with_filter(osmium.filter.EmptyTagFilter())):
        tags = {t.k: t.v for t in o.tags}
        kind = OSM_KIND.get(tags.get("seamark:type", ""))
        if kind is None:
            continue
        try:
            if o.is_way():
                if o.is_closed() and kind in ("osm-fairway", "osm-dredged"):
                    continue                             # comes back as an area
                g = shapely.from_wkb(wkb.create_linestring(o))
            elif o.is_area():
                g = shapely.make_valid(shapely.from_wkb(wkb.create_multipolygon(o)))
            else:
                continue
        except RuntimeError:
            continue
        if not g.intersects(box):
            continue
        d = tags.get("seamark:dredged_area:minimum_depth") or tags.get("depth")
        try:
            d = float(d) if d else None
        except ValueError:
            d = None
        rows.append(_row(kind, tags.get("seamark:name") or tags.get("name"), d, "osm-seamarks", "community", g))
    try:
        ed = edition_date(region_id)
    except Exception:                                    # noqa: BLE001 - edition is informative only
        ed = None
    return rows, ed


def position_rows(bbox) -> list[dict]:
    import shapely
    if not ROUTES_CSV.exists():
        return []
    rows = []
    with ROUTES_CSV.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            lon, lat = float(r["lon"]), float(r["lat"])
            if bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]:
                rows.append(_row("position", r["name"], None, "nga-pub147", "low",
                                 shapely.Point(lon, lat)))
    return rows


def owner_rows(bbox, owner: dict | None = None) -> tuple[list[dict], str | None]:
    """The owner's lines and waypoints (curated/bahamas-channels-owner.geojson), and the date of the last import."""
    import shapely
    from . import channel_review as CR
    owner = owner if owner is not None else CR.load_owner()
    box = shapely.box(*bbox)
    rows = []
    for f in owner["features"]:
        p = f["properties"]
        if p.get("kind") not in OWNER_KINDS or not f.get("geometry"):
            continue
        g = shapely.geometry.shape(f["geometry"])
        if not g.intersects(box):
            continue
        r = _row(p["kind"], p.get("name"), p.get("depth_m"), "owner", "owner", g)
        r["note"] = p.get("note")
        r["caution"] = p.get("caution")                  # a few words for the tap card (owner item 90, 2026-12-28)
        r["owner_id"] = p["id"]
        rows.append(r)
    dates = [i.get("imported") for i in owner.get("imports", []) if i.get("imported")]
    return rows, (max(dates) if dates else None)


def prefer_entry(region_id: str, path: Path | None = None, owner: dict | None = None) -> dict | None:
    """Manifest entry routing.prefer (decision 0069): the owner's preferred lines, from curated/<region>-route-
    preferences.json ({"preferences": [{"line", "over", "owner"}]}, ids of the owner's lines): between the ends of
    `line` a route takes it and not `over`; a trip between the ends of `over` keeps `over`. None without the file."""
    from . import channel_review as CR
    path = path or paths.REPO / "curated" / f"{region_id}-route-preferences.json"
    if not path.exists():
        return None
    owner = owner if owner is not None else CR.load_owner()
    line = {f["id"]: [[round(x, 6), round(y, 6)] for x, y, *_ in f["geometry"]["coordinates"]] for f in owner["features"]
            if f.get("geometry") and f["geometry"]["type"] == "LineString"}
    out = []
    for p in json.loads(path.read_text(encoding="utf-8"))["preferences"]:
        if p["line"] not in line or p["over"] not in line:
            raise ValueError(f"{path.name}: {p['line']} or {p['over']} is not among the owner's lines")
        over = line[p["over"]]
        out.append({"id": p["line"], "coords": line[p["line"]], "unless": [over[0], over[-1]]})
    return {"lines": out} if out else None


def passage_rows(bbox, path: Path = PASSAGES) -> list[dict]:
    """The offshore passages (curated/passages.geojson) that touch bbox, whole (both packs draw the full crossing)."""
    import shapely
    if not Path(path).exists():
        return []
    box = shapely.box(*bbox)
    rows = []
    for f in json.loads(Path(path).read_text(encoding="utf-8"))["features"]:
        p = f["properties"]
        g = shapely.geometry.shape(f["geometry"])
        if p.get("kind") != "passage" or not g.intersects(box):
            continue
        r = _row("passage", p.get("name"), None, "owner-passages", "owner", g)
        r.update({k: p.get(k) for k in PASSAGE_PROPS})
        r["note"] = p.get("note")
        rows.append(r)
    return rows


def mark_owner_review(rows: list[dict], owner: dict | None = None) -> int:
    """owner_review = confirmed / rejected / superseded on the OSM and ENC rows the owner judged on the review page (ids from
    channel_review.geom_key). Returns how many rows were marked."""
    from . import channel_review as CR
    owner = owner if owner is not None else CR.load_owner()
    verdict = {c["candidate_id"]: "confirmed" for c in owner.get("confirmed_candidates", [])}
    verdict.update({c["candidate_id"]: "rejected" for c in owner.get("rejected_candidates", [])})
    # an OSM / ENC line the owner redrew or turned into a caution line: the owner's copy replaces it
    verdict.update({f["properties"]["from_candidate"]: "superseded" for f in owner.get("features", [])
                    if str(f["properties"].get("from_candidate") or "").startswith(("osm-", "enc-"))})
    n = 0
    for r in rows:
        if r["source"] not in ("osm-seamarks", "noaa-enc") or r["kind"] == "gate":
            continue
        k = CR.geom_key("osm" if r["source"] == "osm-seamarks" else "enc", r["geometry"])
        if k in verdict:
            r["owner_review"] = verdict[k]
            n += 1
    return n


def collect(region_id: str, bbox) -> tuple["object", dict]:
    """(GeoDataFrame EPSG:4326, report) of every channel feature in bbox."""
    import geopandas as gpd
    full = paths.work(region_id, "marine") / "marine-full.gpkg"
    rows = enc_rows(full, bbox) + ncf_rows(region_id, bbox)
    osm_ed = None
    if region_id == "bahamas":
        o, osm_ed = osm_rows(region_id, bbox)
        rows += o
    owner_date = None
    if region_id == "bahamas":
        o, owner_date = owner_rows(bbox)
        rows += o
        mark_owner_review(rows)
    # gates are ENC marks across charted or OSM channels only, not across the owner's lines or what the owner rejected
    routed = [r["geometry"] for r in rows if r["kind"] in POLY_KINDS + LINE_KINDS and r["source"] != "owner"
              and r.get("owner_review") not in ("rejected", "superseded")]
    rows += gate_rows(full, bbox, routed)
    rows += passage_rows(bbox)
    if region_id == "bahamas":
        rows += position_rows(bbox)
    g = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326) if rows else gpd.GeoDataFrame(
        {k: [] for k in ("kind", "name", "depth_m", "depth_ft", "source", "confidence")}, geometry=[], crs=4326)
    rep = {"features": int(len(g)), "by_kind": {k: int(v) for k, v in g["kind"].value_counts().items()},
           "by_source": {k: int(v) for k, v in g["source"].value_counts().items()}, "osm_edition": osm_ed,
           "owner_edition": owner_date}
    if "owner_review" in g:
        rep["owner_review"] = {k: int(v) for k, v in g["owner_review"].value_counts().items()}
    return g, rep


def layer_entry(region_id: str, rep: dict, bounds) -> dict:
    srcs = sorted(rep["by_source"])
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZMIN,
            "maxzoom": ZMAX, "bounds": [round(float(b), 5) for b in bounds], "sources": srcs,
            "vector_layers": [SOURCE_LAYER],
            "description": "Known navigation channels (decision 0047): channel polygons, recommended tracks, "
                           "navigation lines and lateral-mark gates, each with its source and confidence; the water "
                           "router prefers them.",
            "notes": ", ".join(f"{k} {v}" for k, v in sorted(rep["by_kind"].items()))}


def source_entries(rep: dict, osm_ed: str | None) -> list[dict]:
    out = []
    for s in sorted(rep["by_source"]):
        e = dict(SOURCES[s])
        if s == "osm-seamarks" and osm_ed:
            e["edition_date"] = osm_ed
        if s == "owner":
            e["edition_date"] = e["retrieved"] = rep.get("owner_edition") or time.strftime("%Y-%m-%d")
        out.append(e)
    return out


def clip_to_box(g, bbox):
    """Features cut to the region box (sources are read by bbox and may run past it: Salish NCF / ENC south of 46.7 N);
    the offshore passages stay whole (they leave South Florida's box on purpose)."""
    import shapely
    if not len(g):
        return g
    box = shapely.box(*bbox)
    keep = g["kind"] == "passage"
    inside = g.geometry.within(box)
    out = g.copy()
    cut = ~keep & ~inside
    if cut.any():
        out.loc[cut, "geometry"] = out.loc[cut, "geometry"].intersection(box)
        out = out[~out.geometry.is_empty]
    return out


def build(region_id: str, log=print) -> dict:
    """data/work/<region>/channels/: channels.gpkg, channels.pmtiles, manifest-part.json, build-report.json.
    assemble ships channels.pmtiles as tiles/channels.pmtiles (ship())."""
    import pyogrio
    from .land import tiles as LT
    from .regions import get
    if region_id not in REGIONS:
        raise ValueError(f"channels: {region_id} not in {sorted(REGIONS)}")
    t0 = time.time()
    bbox = get(region_id).box.bbox
    g, rep = collect(region_id, bbox)
    g = clip_to_box(g, bbox)
    wd = workdir(region_id)
    gp = wd / "channels.gpkg"
    gp.unlink(missing_ok=True)
    pyogrio.write_dataframe(g, gp, layer=SOURCE_LAYER)
    out = wd / "channels.pmtiles"
    cfg = {"minzoom": ZMIN, "maxzoom": ZMAX, "extent": 4096, "simplification": 2, "simplification_maxzoom": 2,
           "max_size": 500_000}
    LT.gdal_pmtiles(gp, out, {SOURCE_LAYER: {"target_name": SOURCE_LAYER, "minzoom": ZMIN, "maxzoom": ZMAX}},
                    ATTRIBUTION[region_id], log=log, name=LAYER, tile_cfg=cfg)
    bounds = list(g.total_bounds) if len(g) else list(bbox)
    rep.update({"bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1)})
    part = {"layers": [layer_entry(region_id, rep, bounds)], "sources": source_entries(rep, rep.get("osm_edition"))}
    (wd / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (wd / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  {LAYER} {region_id}: {json.dumps(rep)}")
    return rep


def ship(region_id: str, pack_dir: Path) -> bool:
    """Copy the built layer into the pack (tiles/channels.pmtiles); remove a stale copy when there is none."""
    import shutil
    src = paths.work(region_id, "channels") / "channels.pmtiles"
    dst = pack_dir / "tiles" / f"{LAYER}.pmtiles"
    if not src.exists():
        dst.unlink(missing_ok=True)
        return False
    if not dst.exists() or dst.read_bytes() != src.read_bytes():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return True


# ---------------------------------------------------------------- routing plane

def routed_geoms(g) -> list:
    """Channel geometries the router uses, EPSG:3857: polygons as they are, tracks and navigation lines buffered
    TRACK_M on the ground, gates as lines (burnt all-touched)."""
    if not len(g):
        return []
    m = g.to_crs(3857)
    lat = g.geometry.representative_point().y.to_numpy()
    k = (TRACK_M / np.cos(np.radians(lat)))
    out = []
    review = m["owner_review"] if "owner_review" in m else [None] * len(m)
    src = m["source"] if "source" in m else [None] * len(m)
    for kind, geom, kk, rv, so in zip(m["kind"], m.geometry.values, k, review, src):
        if rv in ("rejected", "superseded") and so == "osm-seamarks":
            continue                                     # the owner rejected or redrew it on the review page (0048)
        if kind in POLY_KINDS:
            out.append(geom)
        elif kind in LINE_KINDS:
            out.append(geom.buffer(kk))
        elif kind == "gate":
            out.append(geom)
    return [q for q in out if q is not None and not q.is_empty]


def fine_plane(mask: np.ndarray, pad: int) -> np.ndarray:
    """Plane-4 values of the inner cells from a boolean channel mask padded by `pad` (>= NEAR_F) cells."""
    from scipy.ndimage import distance_transform_edt
    if mask.any():
        d = np.minimum(np.floor(distance_transform_edt(~mask) + 1e-9), NEAR_F).astype(np.uint8)
    else:
        d = np.full(mask.shape, NEAR_F, np.uint8)
    s = slice(pad, mask.shape[0] - pad)
    return d[s, s]


def coarse_plane(fine: dict[tuple[int, int], np.ndarray], cx: int, cy: int) -> np.ndarray | None:
    """z11 plane 4 for tile (cx, cy) from the z14 plane-4 arrays: min fine distance of each 8 x 8 block // 8."""
    f = 8
    big = np.full((256 * f, 256 * f), NEAR_F, np.uint8)
    hit = False
    for dx in range(f):
        for dy in range(f):
            t = fine.get((cx * f + dx, cy * f + dy))
            if t is not None:
                big[dy * 256:(dy + 1) * 256, dx * 256:(dx + 1) * 256] = t
                hit = True
    if not hit:
        return None
    m = big.reshape(256, f, 256, f).min(axis=(1, 3))
    c = np.minimum(m // f, NEAR_C).astype(np.uint8)
    return c if (c < NEAR_C).any() else None


def _chunk(geoms_wkb: list[bytes], cx: int, cy: int, tiles: list[tuple[int, int]]) -> dict:
    """Plane 4 of the z14 tiles of one z11 tile: one rasterisation and one distance transform for the whole chunk."""
    import shapely
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    from .waterroute import tile_bounds_m
    if not geoms_wkb:
        return {}
    geoms = [shapely.from_wkb(b) for b in geoms_wkb]
    x0, y0, x1, y1 = tile_bounds_m(11, cx, cy)
    c = (x1 - x0) / 2048
    pad = NEAR_F + 1
    n = 2048 + 2 * pad
    b = (x0 - pad * c, y0 - pad * c, x1 + pad * c, y1 + pad * c)
    mask = rasterize([(q, 1) for q in geoms], out_shape=(n, n), transform=from_bounds(*b, n, n), fill=0,
                     all_touched=True, dtype="uint8").astype(bool)
    full = fine_plane(mask, pad)
    out = {}
    for x, y in tiles:
        ox, oy = (x - cx * 8) * 256, (y - cy * 8) * 256
        t = full[oy:oy + 256, ox:ox + 256]
        if (t < NEAR_F).any():
            out[(x, y)] = np.ascontiguousarray(t)
    return out


def _pad_planes(raw: bytes, z: int) -> bytes:
    """Depth tile bytes padded to 4 planes (2, 3 default: no hard bottom), so plane 4 follows."""
    n = 65536
    planes = len(raw) // n
    if planes >= 4:
        return raw[:4 * n]
    out = bytearray(raw)
    if planes < 3:
        out += bytes([7 if z == 14 else 0]) * n
    out += bytes(n)
    return bytes(out)


def routing_source(region_id: str) -> Path:
    """The raster that ships without channels (waterroute.ship's choice: ENC / SDB merge, with the 0044 planes)."""
    from .waterroute import depth_source
    src, _ = depth_source(region_id)
    wb = src.with_name("depth-bottom.pmtiles")
    return wb if wb.exists() and wb.stat().st_mtime >= src.stat().st_mtime else src


def routing_build(region_id: str, log=print, jobs: int = -1) -> dict:
    """data/work/<region>/waterroute/depth-channels.pmtiles: routing_source() + plane 4 (decision 0047)."""
    import shapely
    from joblib import Parallel, delayed
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    from .waterroute import CHANNEL_NOTE, tile_bounds_m
    t0 = time.time()
    gp = paths.work(region_id, "channels") / "channels.gpkg"
    src = routing_source(region_id)
    if not gp.exists() or not src.exists():
        raise RuntimeError(f"needs {gp} (python -m gisnav.channels build) and {src}")
    import pyogrio
    geoms = routed_geoms(pyogrio.read_dataframe(gp))
    with src.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: v for k, v in all_tiles(MmapSource(fh))}
    fine_keys = [(x, y) for (z, x, y) in tiles if z == 14]
    chunks: dict = {}
    for x, y in fine_keys:
        chunks.setdefault((x >> 3, y >> 3), []).append((x, y))
    tree = shapely.STRtree(geoms)
    work = []
    for (cx, cy), ts in chunks.items():
        x0, y0, x1, y1 = tile_bounds_m(11, cx, cy)
        p = (x1 - x0) / 2048 * (NEAR_F + 1)
        idx = tree.query(shapely.box(x0 - p, y0 - p, x1 + p, y1 + p), predicate="intersects")
        if len(idx):
            work.append(((cx, cy), ts, [shapely.to_wkb(geoms[i]) for i in idx]))
    log(f"  channel plane: {len(fine_keys):,} z14 tiles, {len(work)} of {len(chunks)} z11 chunks near a channel "
        f"({len(geoms):,} channel geometries) from {src.name}")
    res = Parallel(n_jobs=jobs, batch_size=1)(delayed(_chunk)(w, cx, cy, ts) for (cx, cy), ts, w in work)
    planes = {k: v for r in res for k, v in r.items()}
    blobs, n_c = {}, 0
    for (z, x, y), data in tiles.items():
        extra = planes.get((x, y)) if z == 14 else (coarse_plane(planes, x, y) if z == 11 else None)
        if extra is None:
            blobs[(z, x, y)] = data
        else:
            n_c += z == 11
            blobs[(z, x, y)] = gzip.compress(_pad_planes(gzip.decompress(data), z) + extra.tobytes(),
                                             compresslevel=9, mtime=0)
    out = src.with_name(ROUTING_RASTER)
    tmp = out.with_suffix(".tmp")
    meta = dict(meta)
    meta["planes"] = list(meta.get("planes", ["depth", "catzoc"]))[:3] + ["(unused)", "channels (decision 0047)"]
    meta["channels"] = CHANNEL_NOTE + " " + ATTRIBUTION[region_id]
    with tmp.open("wb") as fh:
        w = Writer(fh)
        for k, data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(*k), data)
        hd = {k: header[k] for k in ("tile_type", "tile_compression", "min_zoom", "max_zoom", "min_lon_e7",
                                     "min_lat_e7", "max_lon_e7", "max_lat_e7", "center_zoom", "center_lon_e7",
                                     "center_lat_e7")}
        w.finalize(hd, meta)
    tmp.replace(out)
    rep = {"source": src.name, "bottom": src.name == "depth-bottom.pmtiles", "fine_tiles": len(fine_keys),
           "fine_tiles_with_channels": len(planes), "coarse_tiles_with_channels": n_c,
           "channel_cells": int(sum(int((p == 0).sum()) for p in planes.values())),
           "bytes_before": src.stat().st_size, "bytes": out.stat().st_size, "seconds": round(time.time() - t0, 1)}
    (out.parent / "depth-channels-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  channel plane: {json.dumps(rep)}")
    return rep


def routing_without(raster: Path, gpkg: Path, owner_ids: set[str], out: Path) -> dict:
    """A copy of a routing raster (with plane 4) whose channel plane is rebuilt without the channels.gpkg rows whose
    owner_id is in owner_ids: only the z11 chunks within reach of those rows change. For tests and what-ifs (the router
    with an owner line removed), never shipped."""
    import pyogrio
    import shapely
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    from .waterroute import tile_bounds_m
    g = pyogrio.read_dataframe(gpkg)
    drop = g["owner_id"].isin(owner_ids) if "owner_id" in g else np.zeros(len(g), bool)
    gone, keep = routed_geoms(g[drop]), routed_geoms(g[~drop])
    if not gone:
        raise ValueError(f"no routed channel with owner_id in {sorted(owner_ids)}")
    with raster.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: v for k, v in all_tiles(MmapSource(fh))}
    tg, tk = shapely.STRtree(gone), shapely.STRtree(keep) if keep else None
    n = 65536
    blobs, changed = dict(tiles), 0
    chunks = sorted({(x >> 3, y >> 3) for (z, x, y) in tiles if z == 14})
    for cx, cy in chunks:
        x0, y0, x1, y1 = tile_bounds_m(11, cx, cy)
        p = (x1 - x0) / 2048 * (NEAR_F + 1)
        box = shapely.box(x0 - p, y0 - p, x1 + p, y1 + p)
        if not len(tg.query(box, predicate="intersects")):
            continue
        ts = [(x, y) for x in range(cx * 8, cx * 8 + 8) for y in range(cy * 8, cy * 8 + 8) if (14, x, y) in tiles]
        idx = tk.query(box, predicate="intersects") if tk is not None else []
        fine = _chunk([shapely.to_wkb(keep[i]) for i in idx], cx, cy, ts)
        for z, x, y, plane, far in ([(14, x, y, fine.get((x, y)), NEAR_F) for x, y in ts]
                                    + [(11, cx, cy, coarse_plane(fine, cx, cy), NEAR_C)]):
            if (z, x, y) not in tiles:
                continue
            raw = gzip.decompress(tiles[(z, x, y)])
            if plane is None and len(raw) < 5 * n:
                continue                                 # had no plane 4 and gets none
            base = _pad_planes(raw, z)
            plane = plane if plane is not None else np.full((256, 256), far, np.uint8)
            blobs[(z, x, y)] = gzip.compress(base + plane.tobytes(), compresslevel=9, mtime=0)
            changed += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        w = Writer(fh)
        for k, data in sorted(blobs.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(*k), data)
        hd = {k: header[k] for k in ("tile_type", "tile_compression", "min_zoom", "max_zoom", "min_lon_e7",
                                     "min_lat_e7", "max_lon_e7", "max_lat_e7", "center_zoom", "center_lon_e7",
                                     "center_lat_e7")}
        w.finalize(hd, dict(meta))
    return {"tiles_changed": changed, "dropped": int(drop.sum())}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m gisnav.channels")
    ap.add_argument("step", choices=["build", "routing"])
    ap.add_argument("--region", required=True, choices=sorted(REGIONS))
    a = ap.parse_args(argv)
    log = lambda *x: print(*x, flush=True)   # noqa: E731
    if a.step == "build":
        build(a.region, log)
    else:
        routing_build(a.region, log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
