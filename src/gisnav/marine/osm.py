"""OSM hazards in the marine group (decision 0038, decision 3): wrecks, rocks and reefs from the Geofabrik extract.

  marine-osm   z3-14 (overzoomed above)   source-layer osm_hazards; ODbL 1.0, (c) OpenStreetMap contributors

Read from the region's Geofabrik extract (rules.osm_extract, already on disk; no network):
  seamark:type=wreck   nodes, ways, multipolygons   kind wreck
  seamark:type=rock    nodes, ways, multipolygons   kind rock (always-dry rocks are left out: see DRY)
  natural=reef         nodes, ways, multipolygons   kind reef
OpenSeaMap tags are mapped onto the S-57 codes the ENC hazards use (WATLEV, CATWRK, VALSOU), so the icons follow the
same rules (symbols.hazard_icon) and the labels the same feet.

ENC first where both exist: an OSM wreck or rock (or reef node) within DEDUPE_M of an ENC hazard of a matching class
(MATCH) is dropped; the ENC feature is drawn instead. The distance is from the OSM geometry to the ENC geometry,
in metres on the ground. ENC hazards come from marine-full.gpkg (the finest band per location, marine.prepare).
Reef lines and areas are not deduped: the ENC has no reef object (it charts the rocks and obstructions on a reef,
not its outline), so an ENC rock on an OSM reef is two different objects, not one drawn twice.

Display only, like every OSM layer: routing does not read it (waterroute reads the ENC and the depth sources).

    python -m gisnav build --region bahamas --layers marine     # step marine.osm
"""
from __future__ import annotations

import datetime as dt
import json
import math
import subprocess
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from . import symbols
from .symbols import ft, num

from ..pipelines import regions_with

REGIONS = regions_with("osm_hazards")     # regions.yaml pipelines (decision 0056); was {"bahamas"}
LAYER = "marine-osm"
SOURCE_LAYER = "osm_hazards"
SOURCE_ID = "osm-seamarks"
ATTRIBUTION = "Wrecks, rocks and reefs outside the charts: (c) OpenStreetMap contributors (ODbL)"
TAG_FILTER = ["nwr/seamark:type=wreck,rock", "nwr/natural=reef"]

# ENC first: an OSM feature within DEDUPE_M of an ENC hazard of a matching class is the same hazard. 100 m: the
# radius of the 0035 ENC check; the Bahamas ENC rests largely on surveys before 1940 and lead-line work
# (regions.yaml marine_source survey_note), so positions differ by tens of metres from imagery traces in OSM.
DEDUPE_M = 100.0
MATCH = {"wreck": ("WRECKS", "OBSTRN"), "rock": ("UWTROC", "OBSTRN"), "reef": ("UWTROC", "OBSTRN")}
ENC_LAYERS = ("wrecks", "uwtroc", "obstrn")

# OpenSeaMap water_level / category values -> S-57 WATLEV / CATWRK codes (S-57 Appendix A).
WATLEV = {"partly_submerged": 1, "partly-submerged": 1, "dry": 2, "always_dry": 2, "submerged": 3, "covers": 4,
          "awash": 5, "flood_prone": 6, "floating": 7}
CATWRK = {"non-dangerous": 1, "non_dangerous": 1, "dangerous": 2, "distributed_remains": 3, "mast_showing": 4,
          "hull_showing": 5}
DRY = {1, 2}            # rocks above high water are land (OSM coastline draws them), as on the ENC; not hazards
S57 = {"wreck": "WRECKS", "rock": "UWTROC"}


def _yes(v) -> bool | None:
    if v is None:
        return None
    return str(v).strip().lower() in ("yes", "true", "1")


def wreck_watlev(tags: dict) -> int | None:
    """WATLEV of a wreck: seamark:wreck:water_level, else the wreck:visible* tags of historic=wreck mapping."""
    w = WATLEV.get(str(tags.get("seamark:wreck:water_level", "")).strip().lower())
    if w:
        return w
    lo, hi = _yes(tags.get("wreck:visible_at_low_tide")), _yes(tags.get("wreck:visible_at_high_tide"))
    if hi or _yes(tags.get("wreck:visible")):
        return 1                      # partly submerged at high water: showing
    if lo and hi is False:
        return 4                      # covers and uncovers
    if lo is False and hi is False:
        return 3                      # always under water
    return None


def classify(tags: dict) -> dict | None:
    """One OSM object's tags -> hazard record (kind, S-57 style codes, depth, name), or None when not a hazard."""
    st = tags.get("seamark:type")
    if st == "wreck":
        kind = "wreck"
        watlev = wreck_watlev(tags)
        catwrk = CATWRK.get(str(tags.get("seamark:wreck:category", "")).strip().lower())
        valsou = num(tags.get("seamark:wreck:value_of_sounding"))
    elif st == "rock":
        kind = "rock"
        watlev = WATLEV.get(str(tags.get("seamark:rock:water_level", "")).strip().lower())
        if tags.get("natural") == "coastline":
            watlev = 2
        if watlev in DRY:
            return None
        catwrk = None
        valsou = num(tags.get("seamark:rock:value_of_sounding"))
    elif tags.get("natural") == "reef":
        kind, watlev, catwrk, valsou = "reef", None, None, None
    else:
        return None
    rec = {"kind": kind, "watlev": watlev, "catwrk": catwrk, "valsou_m": valsou, "valsou_ft": ft(valsou),
           "name": tags.get("name"), "reef": tags.get("reef") if kind == "reef" else None}
    rec["icon"] = symbols.hazard_icon(S57[kind], {"WATLEV": watlev, "CATWRK": catwrk}) if kind in S57 else None
    rec["label"] = None if rec["valsou_ft"] is None else str(int(rec["valsou_ft"]))
    return rec


def extract(pbf: Path, out: Path) -> Path:
    """osmium tags-filter of the extract to the hazard tags (referenced nodes and ways kept for geometry)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_mtime >= pbf.stat().st_mtime:
        return out
    subprocess.run(["osmium", "tags-filter", "--overwrite", "-o", str(out), str(pbf), *TAG_FILTER], check=True)
    return out


def parse(pbf: Path, src_date: str | None = None) -> gpd.GeoDataFrame:
    """Hazard rows from a (filtered) .osm.pbf: nodes as points, open ways as lines, closed ways and multipolygon
    relations as areas (pyosmium area assembly)."""
    import osmium
    wkb = osmium.geom.WKBFactory()
    rows, geoms = [], []
    fp = (osmium.FileProcessor(str(pbf)).with_locations().with_areas()
          .with_filter(osmium.filter.EmptyTagFilter()))
    for o in fp:
        tags = {t.k: t.v for t in o.tags}
        rec = classify(tags)
        if rec is None:
            continue
        try:
            if o.is_node():
                oid, g = f"osm-n{o.id}", shapely.Point(o.location.lon, o.location.lat)
            elif o.is_way():
                if o.is_closed():
                    continue          # comes back as an area
                oid, g = f"osm-w{o.id}", shapely.from_wkb(wkb.create_linestring(o))
            elif o.is_area():
                oid = f"osm-{'w' if o.from_way() else 'r'}{o.orig_id()}"
                g = shapely.from_wkb(wkb.create_multipolygon(o))
                if not g.is_valid:
                    g = shapely.make_valid(g)
            else:
                continue
        except RuntimeError:           # broken geometry (missing nodes at the extract edge): skip the object
            continue
        rows.append({"osm_id": oid, **rec})
        geoms.append(g)
    g = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:4326") if rows else empty()
    g["src"] = SOURCE_ID
    g["src_date"] = src_date
    return g


COLUMNS = ["osm_id", "kind", "watlev", "catwrk", "valsou_m", "valsou_ft", "name", "reef", "icon", "label"]


def empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({c: [] for c in COLUMNS}, geometry=[], crs="EPSG:4326")


def _metric(g: gpd.GeoSeries) -> np.ndarray:
    """Web Mercator geometries; distances there are divided by 1/cos(lat) to get ground metres."""
    return np.asarray(g.to_crs(3857).geometry.values, dtype=object)


def enc_hazards(full_gpkg: Path) -> gpd.GeoDataFrame:
    """ENC hazards (WRECKS, UWTROC, OBSTRN) of marine-full.gpkg with their S-57 class in column `cls`."""
    import pyogrio
    if not full_gpkg.exists():
        raise FileNotFoundError(f"{full_gpkg} missing: run marine.prepare first")
    have = {n for n, _ in pyogrio.list_layers(full_gpkg)}
    parts = []
    for lyr in ENC_LAYERS:
        if lyr in have:
            d = pyogrio.read_dataframe(full_gpkg, layer=lyr, columns=["lnam", "cell"])
            d["cls"] = lyr.upper()
            parts.append(d)
    if not parts:
        return gpd.GeoDataFrame({"cls": [], "lnam": [], "cell": []}, geometry=[], crs="EPSG:4326")
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs="EPSG:4326")


def dedupe(osm: gpd.GeoDataFrame, enc: gpd.GeoDataFrame, dist_m: float = DEDUPE_M
           ) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """(kept, dropped). An OSM wreck, rock or reef node within dist_m (ground metres, geometry to geometry) of an ENC
    hazard of a class in MATCH[kind] is dropped; `dropped` carries the ENC match (enc_cls, enc_lnam, enc_cell,
    enc_dist_m). Reef lines and areas are always kept (module docstring). Every row of osm also gets the distance
    to its nearest matching ENC hazard in nearest_enc_m (None when the ENC has none of the classes)."""
    osm = osm.copy()
    osm["nearest_enc_m"] = None
    for c in ("enc_cls", "enc_lnam", "enc_cell", "enc_dist_m"):
        osm[c] = None
    if osm.empty:
        return osm, osm.iloc[0:0]
    drop = np.zeros(len(osm), dtype=bool)
    om = _metric(osm.geometry)
    lat = osm.geometry.representative_point().y.to_numpy()
    scale = 1.0 / np.cos(np.radians(lat))                 # Mercator metres per ground metre at each feature
    is_pt = osm.geometry.geom_type.isin(["Point", "MultiPoint"]).to_numpy()
    kinds = osm["kind"].to_numpy()
    for kind, classes in MATCH.items():
        sel = enc[enc["cls"].isin(classes)] if len(enc) else enc
        rows = np.flatnonzero(kinds == kind)
        if not len(sel) or not len(rows):
            continue
        em = _metric(sel.geometry)
        tree = shapely.STRtree(em)
        for i in rows:
            j = tree.nearest(om[i])
            d = float(shapely.distance(om[i], em[j])) / scale[i]
            osm.iat[i, osm.columns.get_loc("nearest_enc_m")] = round(d, 1)
            if d > dist_m or (kind == "reef" and not is_pt[i]):
                continue
            drop[i] = True
            r = sel.iloc[j]
            for c, v in (("enc_cls", r["cls"]), ("enc_lnam", r.get("lnam")), ("enc_cell", r.get("cell")),
                         ("enc_dist_m", round(d, 1))):
                osm.iat[i, osm.columns.get_loc(c)] = v
    return osm[~drop].copy(), osm[drop].copy()


def tile_rows(kept: gpd.GeoDataFrame) -> dict[str, gpd.GeoDataFrame]:
    """Tiling layers: every kept feature (`__all`), plus a symbol point for each line or area (`__rep`, rep=1) so
    small ones survive at overview zooms, where the MVT writer drops geometries under a tile unit (as for the ENC
    hazards in build.prepare)."""
    cols = ["osm_id", "kind", "icon", "label", "name", "reef", "watlev", "catwrk", "valsou_m", "valsou_ft", "src",
            "src_date"]
    a = kept[[c for c in cols if c in kept.columns] + ["geometry"]].copy()
    a["watlev"] = a["watlev"].map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v))
                                  else str(int(v)))
    a["catwrk"] = a["catwrk"].map(lambda v: None if v is None or (isinstance(v, float) and math.isnan(v))
                                  else str(int(v)))
    ext = a[~a.geometry.geom_type.isin(["Point", "MultiPoint"])].copy()
    ext["geometry"] = ext.geometry.representative_point()
    ext["rep"] = 1
    return {f"{SOURCE_LAYER}__all": a, f"{SOURCE_LAYER}__rep": ext}


def source_entry(extract_name: str, edition_date: str | None) -> dict:
    ed = extract_name.rsplit("-", 1)[-1].split(".")[0]
    region = extract_name.rsplit("-", 1)[0]
    return {"id": SOURCE_ID, "name": f"OpenStreetMap wrecks, rocks and reefs (seamark:type=wreck, rock; "
                                     f"natural=reef) via Geofabrik ({region})",
            "url": "https://download.geofabrik.de/", "licence": "ODbL 1.0, (c) OpenStreetMap contributors",
            "edition": f"Geofabrik extract {ed}", "edition_date": edition_date,
            "retrieved": edition_date or dt.date.today().isoformat()}


def layer_entry(rep: dict, bounds: list[float], minzoom: int, maxzoom: int) -> dict:
    k = rep["kept_by_kind"]
    return {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt",
            "minzoom": minzoom, "maxzoom": maxzoom, "bounds": bounds, "sources": [SOURCE_ID],
            "vector_layers": [SOURCE_LAYER],
            "description": "OpenStreetMap wrecks, rocks and reefs (decision 0038): the hazards the NOAA ENC does not "
                           f"chart; an OSM wreck or rock within {DEDUPE_M:g} m of an ENC hazard is left to the ENC. "
                           "Display only.",
            "notes": f"{k.get('wreck', 0)} wrecks, {k.get('rock', 0)} rocks, {k.get('reef', 0)} reefs kept; "
                     f"{rep['dropped']} dropped as ENC duplicates, {rep['dry_rocks_skipped']} always-dry rocks "
                     f"left to the coastline; built {dt.date.today().isoformat()}"}


def bounds_of(g: gpd.GeoDataFrame, fallback: list[float]) -> list[float]:
    if g.empty:
        return list(fallback)
    b = g.total_bounds
    return [round(float(x), 6) for x in b]


def count_dry(pbf: Path) -> int:
    """Rocks the classify step leaves out as always dry (reported, not drawn)."""
    import osmium
    n = 0
    for o in osmium.FileProcessor(str(pbf)).with_filter(osmium.filter.EmptyTagFilter()):
        tags = {t.k: t.v for t in o.tags}
        if tags.get("seamark:type") == "rock" and classify(tags) is None:
            n += 1
    return n


def _counts(d: gpd.GeoDataFrame) -> dict[str, int]:
    return {str(k): int(v) for k, v in d["kind"].value_counts().items()} if len(d) else {}


def build(pbf: Path, full_gpkg: Path, workdir: Path, out_pmtiles: Path, bbox: list[float],
          edition_date: str | None = None, log=print) -> dict:
    """Filter, parse, clip to bbox, dedupe against the ENC, write workdir/osm-hazards.gpkg (layers kept, dropped),
    the PMTiles at out_pmtiles, workdir/build-report.json and workdir/part.json (layer + source entry)."""
    import pyogrio
    from . import bands, tiles
    t0 = time.time()
    workdir.mkdir(parents=True, exist_ok=True)
    filt = extract(pbf, workdir / "osm-hazards.osm.pbf")
    osm = parse(filt, edition_date)
    box = shapely.box(*bbox)
    osm = osm[osm.geometry.intersects(box)].reset_index(drop=True)
    enc = enc_hazards(full_gpkg)
    kept, dropped = dedupe(osm, enc)
    gp = workdir / "osm-hazards.gpkg"
    gp.unlink(missing_ok=True)
    for name, d in (("kept", kept), ("dropped", dropped)):
        if len(d):
            pyogrio.write_dataframe(d, gp, layer=name, geometry_type="Unknown", promote_to_multi=False)
    tiling = workdir / "tiling.gpkg"
    tiling.unlink(missing_ok=True)
    cfg = bands.config()
    conf = {}
    for name, d in tile_rows(kept).items():
        if len(d):
            pyogrio.write_dataframe(d, tiling, layer=name, geometry_type="Unknown", promote_to_multi=False)
            conf[name] = {"target_name": SOURCE_LAYER, "minzoom": cfg["tile_minzoom"],
                          "maxzoom": cfg["tile_maxzoom"]}
    rep = {"osm_features": int(len(osm)), "by_kind": _counts(osm), "kept": int(len(kept)),
           "kept_by_kind": _counts(kept), "dropped": int(len(dropped)), "dropped_by_kind": _counts(dropped),
           "dry_rocks_skipped": count_dry(filt), "dedupe_m": DEDUPE_M, "enc_hazards": int(len(enc)),
           "extract": pbf.name}
    near = [v for d in (kept, dropped) if "nearest_enc_m" in d for v in d["nearest_enc_m"].tolist()
            if v is not None]
    rep["nearest_enc_m"] = {"n": len(near), "within_100": int(sum(v <= 100 for v in near)),
                            "within_250": int(sum(v <= 250 for v in near)),
                            "within_1000": int(sum(v <= 1000 for v in near))}
    if conf:
        tiles.write_pmtiles(tiling, conf, out_pmtiles, name=LAYER, description=ATTRIBUTION)
        rep["bytes"] = out_pmtiles.stat().st_size
    rep["seconds"] = round(time.time() - t0, 1)
    part = {"layers": [layer_entry(rep, bounds_of(kept, bbox), cfg["tile_minzoom"], cfg["tile_maxzoom"])]
            if conf else [], "sources": [source_entry(pbf.name, edition_date)] if conf else []}
    (workdir / "part.json").write_text(json.dumps(part, indent=1), encoding="utf-8", newline="\n")
    (workdir / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    log(f"  {LAYER}: {json.dumps(rep)}")
    return rep


def merge_part(part: dict, osm_part: dict) -> dict:
    """The marine manifest part with the OSM layer and source added (an earlier copy of either replaced)."""
    out = dict(part)
    ids = {x["id"] for x in osm_part.get("layers", [])}
    sids = {x["id"] for x in osm_part.get("sources", [])}
    out["layers"] = [x for x in part.get("layers", []) if x["id"] not in ids and x["id"] != LAYER] + \
        list(osm_part.get("layers", []))
    out["sources"] = [x for x in part.get("sources", []) if x["id"] not in sids and x["id"] != SOURCE_ID] + \
        list(osm_part.get("sources", []))
    return out
