"""Assemble the inland-water source-layers (docs/pack-format.md section 2) from the cached inputs.

Output (full attributes): data/work/<region>/inland/inland-full.gpkg, one layer per source-layer:
water, waterway, structures, bridges, access, zones, gauges, hazards.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

from .. import paths
from . import agency, config, enc, gauges, osm

LAYERS = ["water", "waterway", "structures", "bridges", "access", "zones", "gauges", "hazards"]
M = "EPSG:5070"  # CONUS Albers (metres) for distances and areas
FT = 3.28084


# ------------------------------------------------------------------ helpers
def empty() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({"id": [], "class": [], "name": [], "src": [], "src_date": []}, geometry=[],
                            crs="EPSG:4326")


def ms_date(v) -> str | None:
    """ArcGIS epoch-ms -> ISO date."""
    try:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        return dt.datetime.fromtimestamp(int(v) / 1000, dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def frame(gdf: gpd.GeoDataFrame | None, **cols) -> gpd.GeoDataFrame:
    """New GeoDataFrame with geometry from gdf and the given columns (scalars or Series/arrays)."""
    if gdf is None or not len(gdf):
        return empty()
    data = {}
    for k, v in cols.items():
        data[k] = v.values if isinstance(v, pd.Series) else v
    out = gpd.GeoDataFrame(data, geometry=gdf.geometry.values, crs="EPSG:4326")
    return out


def tag(tags_json: str, key: str):
    return json.loads(tags_json).get(key) if tags_json else None


def concat(parts: list[gpd.GeoDataFrame]) -> gpd.GeoDataFrame:
    parts = [p for p in parts if p is not None and len(p)]
    if not parts:
        return empty()
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs="EPSG:4326")


def drop_near(cand: gpd.GeoDataFrame, ref: gpd.GeoDataFrame, dist_m: float,
              same_class: bool = False) -> gpd.GeoDataFrame:
    """Drop candidates within dist_m of any reference feature (optionally only of the same class)."""
    if not len(cand) or not len(ref):
        return cand
    c = cand.to_crs(M)
    r = ref.to_crs(M)
    j = gpd.sjoin_nearest(c[["class", "geometry"]], r[["class", "geometry"]], max_distance=dist_m,
                          how="left", lsuffix="c", rsuffix="r")
    hit = j["index_r"].notna()
    if same_class:
        hit &= j["class_c"] == j["class_r"]
    bad = set(j.index[hit])
    return cand[~cand.index.isin(bad)]


def to_point(g: gpd.GeoSeries) -> gpd.GeoSeries:
    """Lines -> midpoint, polygons -> point on surface, points unchanged."""
    out = []
    for geom in g.values:
        if geom is None or geom.is_empty:
            out.append(geom)
        elif geom.geom_type in ("Point",):
            out.append(geom)
        elif geom.geom_type in ("LineString", "MultiLineString"):
            line = shapely.line_merge(geom) if geom.geom_type == "MultiLineString" else geom
            if line.geom_type == "MultiLineString":
                line = max(line.geoms, key=lambda x: x.length)
            out.append(line.interpolate(0.5, normalized=True))
        else:
            out.append(geom.representative_point())
    return gpd.GeoSeries(out, crs=g.crs, index=g.index)


def clip_bbox(gdf: gpd.GeoDataFrame, bbox: list[float]) -> gpd.GeoDataFrame:
    if not len(gdf):
        return gdf
    box = shapely.box(*bbox)
    inside = gdf.geometry.within(box)
    out = gdf.copy()
    if (~inside).any():
        clipped = shapely.intersection(out.geometry.values[~inside.values], box)
        out.loc[~inside, "geometry"] = clipped
    out = out[out.geometry.notna() & ~out.geometry.is_empty]
    # Keep only the dimension of the original geometry (intersection may yield collections)
    out["geometry"] = [_keep_dim(g) for g in out.geometry.values]
    return out[out.geometry.notna() & ~out.geometry.is_empty]


def _keep_dim(g):
    if g.geom_type != "GeometryCollection":
        return g
    parts = [p for p in g.geoms if not p.is_empty]
    if not parts:
        return None
    dim = max(shapely.get_dimensions(p) for p in parts)
    parts = [p for p in parts if shapely.get_dimensions(p) == dim]
    return shapely.union_all(parts)


# ------------------------------------------------------------------ inputs
class Inputs:
    def __init__(self, ctx):
        self.ctx = ctx
        self.work = paths.work(ctx.region.id, "inland")
        t = "tiny-" if ctx.tiny_bbox else ""
        self.agency = self.work / f"{t}agency.gpkg"
        self.osm = self.work / f"{t}osm.gpkg"
        self.osm_edition = json.loads((self.work / f"{t}osm-edition.json").read_text(encoding="utf-8"))["edition"]
        self.today = dt.date.today().isoformat()

    def a(self, src, name):
        g = agency.read(self.agency, src, name)
        if g is None or not len(g):
            return None
        # Columns that were all-null in this bbox were dropped at fetch time: restore them as nulls.
        out = config.source(src)["layers"][name].get("out", "*")
        for c in ([] if out == "*" else out.split(",")):
            if c.strip() not in g.columns:
                g[c.strip()] = None
        return g

    def o(self, layer):
        if not self.osm.exists() or layer not in {l[0] for l in pyogrio.list_layers(self.osm)}:
            return None
        g = gpd.read_file(self.osm, layer=layer, engine="pyogrio")
        return g if len(g) else None

    def retrieved(self, src):
        st = paths.raw(src) / self.ctx.region.id
        dates = [json.loads(p.read_text(encoding="utf-8")).get("retrieved") for p in st.glob("*/complete.json")]
        return max([d for d in dates if d], default=self.today)


def osm_frame(inp: Inputs, g, cls=None, **extra):
    if g is None or not len(g):
        return empty()
    return frame(g, id="osm:" + g.osm_id, **{"class": cls if cls is not None else g["class"]},
                 name=g["name"], src="osm-geofabrik", src_date=inp.osm_edition, **extra)


# ------------------------------------------------------------------ greater-yellowstone (NHD-first)
NHD_WB = {390: "lake", 436: "reservoir"}
NHD_FLOW = {46003: "intermittent", 46006: "perennial", 46007: "ephemeral"}


def gy_water(inp: Inputs) -> gpd.GeoDataFrame:
    wb, ar = inp.a("usgs-nhd", "waterbody"), inp.a("usgs-nhd", "area")
    parts = []
    if wb is not None:
        cls = wb.FTYPE.map(NHD_WB)
        cls = np.where((cls == "lake") & (wb.AREASQKM < 0.01), "pond", cls)
        parts.append(frame(wb, id="usgs-nhd:" + wb.PERMANENT_IDENTIFIER, **{"class": cls}, name=wb.GNIS_NAME,
                           gnis_id=wb.GNIS_ID, fcode=wb.FCODE, elev_m=wb.ELEVATION,
                           src="usgs-nhd", src_date=wb.FDATE.map(ms_date)))
    if ar is not None:
        a = ar[ar.FTYPE.isin([460, 336])]
        parts.append(frame(a, id="usgs-nhd:" + a.PERMANENT_IDENTIFIER,
                           **{"class": a.FTYPE.map({460: "river", 336: "canal"})}, name=a.GNIS_NAME,
                           gnis_id=a.GNIS_ID, fcode=a.FCODE, src="usgs-nhd", src_date=a.FDATE.map(ms_date)))
    return concat(parts)


def lake_coverage(region_id: str = "greater-yellowstone") -> list[dict]:
    """Workstream C's surveyed-lake list. Accepts a list of names, a list of dicts or {"lakes": [...]}."""
    p = paths.DATA / "work" / region_id / "terrain" / "lake-coverage.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(d, dict):
        d = d.get("lakes") or d.get("surveyed") or [dict(v, name=k) if isinstance(v, dict) else {"name": k}
                                                     for k, v in d.items()]
    out = []
    for x in d:
        out.append({"name": x} if isinstance(x, str) else x)
    return out


def classify_gy(water: gpd.GeoDataFrame, region_id: str = "greater-yellowstone") -> tuple[gpd.GeoDataFrame, dict]:
    cov = lake_coverage(region_id)
    water = water.copy()
    water["water_class"] = "uncharted"
    water["survey"] = None
    matched = {}
    for lake in cov:
        name = lake.get("name") or lake.get("lake")
        status = str(lake.get("status", "surveyed")).lower()
        m = pd.Series(False, index=water.index)
        for key in ("permanent_identifier", "nhd_id", "id"):
            if lake.get(key):
                m |= water["id"].str.endswith(str(lake[key]))
        if lake.get("gnis_id"):
            m |= water.gnis_id.astype(str) == str(lake["gnis_id"])
        if not m.any() and name:
            m |= water["name"].fillna("").str.lower() == str(name).lower()
        matched[name] = {"status": status, "polygons": int(m.sum())}
        # Only depth data that is actually in the pack (lake-bathy) makes a lake "surveyed"; a survey that
        # exists but was not fetched, or paper-only maps, stay shape-only so the hatch keeps warning.
        if status == "surveyed" and lake.get("surveyed") is not False:
            water.loc[m, "water_class"] = "surveyed"
            water.loc[m, "survey"] = lake.get("source") or lake.get("src") or "lake-bathy"
        elif status not in ("none", "no", "not_surveyed", "not-checked"):
            water.loc[m, "survey"] = f"{status} (depths not in pack)" + (
                f": {lake['source']}" if lake.get("source") else "")
    return water, {"lake_coverage_entries": len(cov), "matched": matched}


def gy_waterway(inp: Inputs) -> gpd.GeoDataFrame:
    fl = inp.a("usgs-nhd", "flowline")
    parts = []
    if fl is not None:
        name = fl.gnis_name.fillna("")
        # NHD has no river/stream split: "River" in the GNIS name, or "Fork" without Creek/Run/Brook.
        is_river = name.str.contains(r"\bRiver\b", regex=True) | (
            name.str.contains(r"\bFork\b", regex=True) & ~name.str.contains(r"\b(?:Creek|Run|Brook)\b", regex=True))
        # Named rivers through lakes and wide channels are NHD artificial paths (558): they are the river line.
        cls = np.select([fl.ftype == 336, is_river, fl.ftype == 558],
                        ["canal", "river", "artificial_path"], "stream")
        parts.append(frame(fl, id="usgs-nhd:" + fl.permanent_identifier, **{"class": cls},
                           name=fl.gnis_name, flow=fl.fcode.map(NHD_FLOW), fcode=fl.fcode,
                           lengthkm=fl.lengthkm, src="usgs-nhd", src_date=fl.fdate.map(ms_date)))
    r = inp.o("routes")
    if r is not None:
        r = r[r["class"] == "canoe"]
        parts.append(osm_frame(inp, r, cls="paddle_route"))
    return concat(parts)


def gy_diversions(inp: Inputs) -> gpd.GeoDataFrame:
    """NHD canal/ditch flowlines whose upstream end sits on a stream or river: irrigation diversions."""
    fl = inp.a("usgs-nhd", "flowline")
    if fl is None:
        return empty()
    canals = fl[fl.ftype == 336]
    rivers = fl[fl.ftype.isin([460, 558]) & fl.gnis_name.notna()]
    if not len(canals) or not len(rivers):
        return empty()
    starts = gpd.GeoDataFrame({"pid": canals.permanent_identifier.values, "name": canals.gnis_name.values,
                               "fdate": canals.fdate.values},
                              geometry=[shapely.get_point(shapely.line_merge(g) if g.geom_type != "LineString"
                                                          else g, 0) if g.geom_type == "LineString" else
                                        shapely.Point(list(g.geoms)[0].coords[0]) for g in canals.geometry],
                              crs="EPSG:4326")
    j = gpd.sjoin_nearest(starts.to_crs(M), rivers[["gnis_name", "geometry"]].to_crs(M), max_distance=10,
                          how="inner")
    j = j[~j.index.duplicated()]
    s = starts.loc[j.index]
    return frame(s, id="usgs-nhd:div-" + s.pid, **{"class": "diversion"},
                 name=s["name"].fillna("Diversion from " + j.gnis_name.astype(str)),
                 river=j.gnis_name.values, src="usgs-nhd", src_date=s.fdate.map(ms_date))


def gy_structures(inp: Inputs) -> gpd.GeoDataFrame:
    ln = inp.a("usgs-nhd", "line")
    parts = []
    nhd = empty()
    if ln is not None:
        d = ln[ln.FTYPE.isin([343, 362])]
        nhd = frame(d, id="usgs-nhd:" + d.PERMANENT_IDENTIFIER,
                    **{"class": d.FTYPE.map({343: "dam", 362: "flume"})}, name=d.GNIS_NAME,
                    src="usgs-nhd", src_date=d.FDATE.map(ms_date))
        parts.append(nhd)
    np_ = inp.a("nps-grte-poi", "poi")
    if np_ is not None:
        d = np_[np_.POITYPE == "Dam"]
        nps = frame(d, id="nps-grte-poi:" + d.POINAME.fillna("dam"), **{"class": "dam"}, name=d.POINAME,
                    src="nps-grte-poi", src_date=inp.retrieved("nps-grte-poi"))
        parts.append(drop_near(nps, nhd, 300))
    o = osm_frame(inp, inp.o("structures"))
    if len(o):
        ref = concat(parts)
        dams = o[o["class"] == "dam"]
        rest = o[o["class"] != "dam"]
        parts += [drop_near(dams, ref, 150), drop_near(rest, ref[ref["class"] == "dam"], 60)]
    out = concat(parts)
    out["hazard"] = out["class"].isin(["lowhead_dam", "dam"]).astype(int)
    return out


def gy_hazards(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    for name in ("point", "line"):
        g = inp.a("usgs-nhd", name)
        if g is not None:
            g = g[g.FTYPE.isin([431, 487])]
            parts.append(frame(g, id="usgs-nhd:" + g.PERMANENT_IDENTIFIER,
                               **{"class": g.FTYPE.map({431: "rapids", 487: "waterfall"})}, name=g.GNIS_NAME,
                               src="usgs-nhd", src_date=g.FDATE.map(ms_date)))
    ar = inp.a("usgs-nhd", "area")
    if ar is not None:
        g = ar[ar.FTYPE == 431]
        parts.append(frame(g, id="usgs-nhd:" + g.PERMANENT_IDENTIFIER, **{"class": "rapids"}, name=g.GNIS_NAME,
                           src="usgs-nhd", src_date=g.FDATE.map(ms_date)))
    nhd = concat(parts)
    o = inp.o("hazards")
    if o is not None:
        of = osm_frame(inp, o, grade=o.tags.map(lambda t: tag(t, "whitewater:rapid_grade")))
        parts.append(drop_near(of, nhd, 100, same_class=True))
    parts.append(gy_diversions(inp))
    return concat(parts)


def gy_access(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    w = inp.a("wgfd-river-access", "access")
    if w is not None:
        cls = np.select([(w.IsLaunch == 1) & (w.IsEgress == 1), w.IsLaunch == 1], ["put_in", "put_in"], "take_out")
        parts.append(frame(w, id="wgfd-river-access:" + w.GlobalID.astype(str), **{"class": cls},
                           name=w.LaunchLocation, river=w.StreamName,
                           launch=w.IsLaunch.astype(int), egress=w.IsEgress.astype(int),
                           notes=w.get("Notes_Explanation"), src="wgfd-river-access",
                           src_date=inp.retrieved("wgfd-river-access")))
    p = inp.a("wgfd-paa-facilities", "facilities")
    if p is not None:
        p = p[p.FacilityType == "Boat Ramp"]
        parts.append(frame(p, id="wgfd-paa-facilities:" + p.index.astype(str), **{"class": "boat_ramp"},
                           name=p.FacilityName.fillna(p.PAA_Name), ramp_type=p.get("BoatRampType"), notes=p.get("Notes"),
                           src="wgfd-paa-facilities", src_date=inp.retrieved("wgfd-paa-facilities")))
    u = inp.a("usfs-edw-recreation", "recopps")
    if u is not None:
        parts.append(frame(u, id="usfs-edw-recreation:" + u.recareaid.astype(str), **{"class": "boat_access"},
                           name=u.recareaname, activity=u.markeractivity, operator=u.forestname,
                           url=u.get("recareaurl"), src="usfs-edw-recreation",
                           src_date=inp.retrieved("usfs-edw-recreation")))
    i = inp.a("idfg-access", "access")
    if i is not None:
        cls = np.where(i.ramp.astype(str).str.lower() == "yes", "boat_ramp", "put_in")
        parts.append(frame(i, id="idfg-access:" + i.site_name.astype(str), **{"class": cls}, name=i.site_name,
                           operator=i.get("landowner"), notes=i.get("public_info_notes"), src="idfg-access",
                           src_date=inp.retrieved("idfg-access")))
    n = inp.a("nps-grte-poi", "poi")
    if n is not None:
        n = n[n.POITYPE != "Dam"]
        cls = n.POITYPE.map({"Boat Launch": "boat_ramp", "Boat Dock": "dock", "Marina": "marina",
                             "Canoe / Kayak Access": "put_in", "Water Access": "put_in"})
        parts.append(frame(n, id="nps-grte-poi:" + n.POINAME.astype(str), **{"class": cls}, name=n.POINAME,
                           notes=n.get("SEASDESC"), src="nps-grte-poi", src_date=inp.retrieved("nps-grte-poi")))
    agency_pts = concat(parts)
    o = inp.o("access")
    if o is not None:
        parts.append(drop_near(osm_frame(inp, o), agency_pts, 75, same_class=True))
    return concat(parts)


def gy_zones(inp: Inputs) -> gpd.GeoDataFrame:
    """No agency GIS for NPS lake boating zones; OSM water polygons tagged boat/motorboat=no are used."""
    o = inp.o("water")
    if o is None:
        return empty()
    t = o.tags.map(json.loads)
    mb = t.map(lambda d: d.get("motorboat"))
    bt = t.map(lambda d: d.get("boat"))
    m = mb.isin(["no", "private"]) | bt.isin(["no"])
    z = o[m]
    cls = np.where(bt[m] == "no", "closed", "non_motorized")
    return frame(z, id="osm:" + z.osm_id, **{"class": cls}, name=z["name"],
                 rule=np.where(bt[m] == "no", "boats not allowed (OSM boat=no)", "no motorboats (OSM motorboat=no)"),
                 src="osm-geofabrik", src_date=inp.osm_edition)


# ------------------------------------------------------------------ south-florida (ENC-first)
def sf_water(inp: Inputs) -> gpd.GeoDataFrame:
    o = inp.o("water")
    if o is None:
        return empty()
    return osm_frame(inp, o, water=o.tags.map(lambda t: tag(t, "water")))


def classify_sf(water: gpd.GeoDataFrame, enc_gpkg: Path, surveys: gpd.GeoDataFrame | None) -> tuple[
        gpd.GeoDataFrame, dict]:
    """Split each OSM water polygon into the part the ENC covers with depth areas (charted), the part inside
    a USACE eHydro survey outline (surveyed) and the rest (uncharted)."""
    cover = enc.depth_cover(enc_gpkg)
    cg = shapely.make_valid(cover.geometry.values)
    tree = shapely.STRtree(cg)
    sv = shapely.make_valid(surveys.geometry.values) if surveys is not None and len(surveys) else np.array([])
    stree = shapely.STRtree(sv) if len(sv) else None
    rows = []
    stats = {"polygons_in": len(water), "split": 0}
    for base, geom in zip(water.drop(columns="geometry").to_dict("records"), water.geometry.values):
        g = _poly(shapely.make_valid(geom)) or geom.buffer(0)
        hits = tree.query(g, predicate="intersects")
        charted = shapely.intersection(g, shapely.union_all(cg[hits])) if len(hits) else None
        charted = _poly(charted)
        rest = _poly(shapely.difference(g, charted)) if charted is not None else g
        surveyed, survey_name = None, None
        if rest is not None and stree is not None:
            sh = stree.query(rest, predicate="intersects")
            if len(sh):
                surveyed = _poly(shapely.intersection(rest, shapely.union_all(sv[sh])))
                if surveyed is not None:
                    rest = _poly(shapely.difference(rest, surveyed))
                    survey_name = "; ".join(sorted({str(n) for n in surveys.iloc[sh].sdsfeaturename if n}))[:200]
        pieces = [(charted, "charted", None), (surveyed, "surveyed", survey_name), (rest, "uncharted", None)]
        pieces = [p for p in pieces if p[0] is not None and _area_ok(p[0], g)]
        if not pieces:   # all pieces are slivers: keep the whole polygon under the dominant class
            pieces = [(g, "charted" if charted is not None and charted.area > 0.5 * g.area else "uncharted", None)]
        if len(pieces) > 1:
            stats["split"] += 1
        for k, (geom, wc, sname) in enumerate(pieces):
            r = dict(base)
            r["geometry"], r["water_class"], r["survey"] = geom, wc, sname
            if len(pieces) > 1:
                r["id"] = f"{base['id']}#{wc}"
            rows.append(r)
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    return out, stats


def _poly(g):
    if g is None or g.is_empty:
        return None
    g = _keep_dim(g) if g.geom_type == "GeometryCollection" else g
    if g is None or g.geom_type not in ("Polygon", "MultiPolygon") or g.is_empty:
        return None
    return g


def _area_ok(piece, whole) -> bool:
    """Drop slivers: < 1 % of the polygon and < ~100 m2 (in degrees^2 at 25N, 1 m2 ~ 9e-11)."""
    return piece.area >= 0.01 * whole.area or piece.area > 1e-8


def sf_waterway(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    o = inp.o("waterway")
    if o is not None:
        parts.append(osm_frame(inp, o))
    c = inp.a("sfwmd-ahed", "canals")
    if c is not None:
        parts.append(frame(c, id="sfwmd-ahed:canal-" + c.index.astype(str), **{"class": "canal"},
                           name=c.NAME.fillna(c.ALIAS), managed=c.HYDRO_ORDER.astype(str).str.lower(),
                           operator=c.OWNER, maint=c.OPER_MAINT, src="sfwmd-ahed",
                           src_date=inp.retrieved("sfwmd-ahed")))
    r = inp.o("routes")
    if r is not None:
        r = r[r["class"] == "canoe"]
        parts.append(osm_frame(inp, r, cls="paddle_route"))
    return concat(parts)


SFWMD_TYPE = {"CULVERT": "culvert", "SPILLWAY": "spillway", "WEIR": "lowhead_dam", "PUMP": "pump",
              "CULVERT WITH GATE": "gate", "CULVERT WITH RISER": "culvert", "LOCK": "lock", "FLUME": "flume"}


def sf_structures(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    for name in ("structures", "other_structures"):
        s = inp.a("sfwmd-ahed", name)
        if s is not None:
            parts.append(frame(s, id=f"sfwmd-ahed:{name}-" + s.NAME.fillna("").astype(str) + "-" +
                               s.index.astype(str), **{"class": s.STRUCTURETYPE.map(SFWMD_TYPE).fillna("structure")},
                               name=s.NAME, canal=s.CANAL, operator=s.get("OWNER"), maint=s.OPER_MAINT,
                               src="sfwmd-ahed", src_date=inp.retrieved("sfwmd-ahed")))
    ref = concat(parts)
    o = osm_frame(inp, inp.o("structures"))
    parts.append(drop_near(o, ref, 100))
    out = concat(parts)
    out["hazard"] = out["class"].isin(["lowhead_dam", "dam", "spillway"]).astype(int)
    return out


def sf_hazards(inp: Inputs) -> gpd.GeoDataFrame:
    o = inp.o("hazards")
    if o is None:
        return empty()
    return osm_frame(inp, o, grade=o.tags.map(lambda t: tag(t, "whitewater:rapid_grade")))


MARINA_KEEP = ("Marina", "Dock - Public", "Managed Mooring Field - Public")


def sf_access(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    r = inp.a("fwc-boat-ramps", "ramps")
    if r is not None:
        r = r[~r.Status.isin(["Permanently Closed", "Destroyed"])]
        cls = np.where(r.RampType.str.contains("Hand Launch", na=False), "put_in", "boat_ramp")
        parts.append(frame(r, id="fwc-boat-ramps:" + r.RampID.astype(str), **{"class": cls}, name=r.RampName,
                           ramp_type=r.RampType, status=r.Status, fee=r.isFeeRequired, lanes=r.TotalLanes,
                           waterbody=r.WaterBodyName, operator=r.PrimaryAdminEntity, src="fwc-boat-ramps",
                           src_date=inp.retrieved("fwc-boat-ramps")))
    m = inp.a("fwc-marinas", "marinas")
    if m is not None:
        fuel = np.where(m.Gas.eq("G") & m.Diesel.eq("D"), "gas;diesel",
                        np.where(m.Gas.eq("G"), "gas", np.where(m.Diesel.eq("D"), "diesel", None)))
        keep = m.Usage.fillna("").str.startswith(MARINA_KEEP) | pd.notna(fuel)
        keep &= m.Status.fillna("").str.startswith("Operational")
        mm, fuel = m[keep], fuel[keep.values]
        u = mm.Usage.fillna("")
        cls = np.select([u.str.startswith("Marina"), u.str.contains("Fuel"), u.str.startswith("Managed Mooring")],
                        ["marina", "fuel", "mooring"], "dock")
        parts.append(frame(mm, id="fwc-marinas:" + mm.index.astype(str), **{"class": cls}, name=mm.Name,
                           usage=mm.Usage, fuel=fuel, wet_slips=mm.Wet_Slips, transient=mm.Tran_Slips,
                           pumpout=mm.Pumpout_Access, waterbody=mm.Wat_Name, src="fwc-marinas",
                           src_date=inp.retrieved("fwc-marinas")))
    ag = concat(parts)
    o = inp.o("access")
    if o is not None:
        parts.append(drop_near(osm_frame(inp, o), ag, 75, same_class=True))
    return concat(parts)


MANATEE = {"SS": ("slow_speed", "Slow speed"), "IS": ("idle_speed", "Idle speed, no wake"),
           "NE": ("no_entry", "No entry"), "MP": ("motorboat_prohibited", "Motorboats prohibited")}


def sf_zones(inp: Inputs) -> gpd.GeoDataFrame:
    parts = []
    z = inp.a("fwc-manatee-zones", "zones")
    if z is not None:
        code = z.MASTER_CL.astype(str)
        sub = code.map(lambda c: MANATEE.get(c, ("speed_limit", f"{c} mph speed limit"))[0])
        rule = code.map(lambda c: MANATEE.get(c, ("", f"{c} mph speed limit"))[1])
        parts.append(frame(z, id="fwc-manatee-zones:" + z.index.astype(str), **{"class": "manatee"},
                           name=z.SECT_68C, subclass=sub, rule=rule + "; " + z.TEXT_68C.fillna("").str[:180],
                           fac="68C-22", src="fwc-manatee-zones", src_date=inp.retrieved("fwc-manatee-zones")))
    b = inp.a("fwc-boating-zones", "zones")
    if b is not None:
        r = b.RESTRICTION.fillna("")
        cls = np.select([r.str.contains("Idle"), r.str.contains("Slow")], ["idle_speed", "slow_speed"], "restricted")
        parts.append(frame(b, id="fwc-boating-zones:" + b.index.astype(str), **{"class": "boating_restricted"},
                           name=b.AREA_NAME, subclass=cls, rule=r, fac=b.RULE_NUM, src="fwc-boating-zones",
                           src_date=inp.retrieved("fwc-boating-zones")))
    e = inp.a("nps-ever-zones", "zones")
    if e is not None:
        zn = e.Zone.fillna("")
        sub = np.select([zn.str.contains("Closed|Special Protection"), zn.str.contains("No Motors"),
                         zn.str.contains("Pole/Troll"), zn.str.contains("Idle")],
                        ["closed", "non_motorized", "pole_troll", "idle_speed"], "park_zone")
        parts.append(frame(e, id="nps-ever-zones:" + e.index.astype(str), **{"class": "park_zone"}, name=e.Name,
                           subclass=sub, rule=zn + ": " + e.Management.fillna("").str[:200],
                           src="nps-ever-zones", src_date=inp.retrieved("nps-ever-zones")))
    return concat(parts)


def sf_bridges(inp: Inputs, enc_gpkg: Path, water: gpd.GeoDataFrame, waterway: gpd.GeoDataFrame):
    b = enc.bridges(enc_gpkg)
    parts = []
    if len(b):
        b = b.sort_values("band", ascending=False)
        clr = b.VERCLR.where(b.VERCLR.notna(), b.VERCCL)
        kind = np.where(b.VERCLR.notna(), "fixed", np.where(b.VERCCL.notna(), "closed", None))
        cat = b.CATBRG.astype(str).str.extract(r"(\d+)")[0].map(
            {"1": "fixed", "2": "opening", "3": "swing", "4": "lifting", "5": "bascule", "6": "pontoon",
             "7": "drawbridge", "8": "transporter", "9": "footbridge", "10": "viaduct", "11": "aqueduct",
             "12": "suspension"})
        eb = frame(b, id="noaa-enc:" + b.cell + "-" + b.index.astype(str), **{"class": cat.fillna("bridge")},
                   name=b.OBJNAM, clearance_m=clr, clearance_open_m=b.VERCOP, clearance_kind=kind,
                   horclr_m=b.HORCLR, cell=b.cell, band=b.band, src="noaa-enc", src_date=b.issue_date)
        # Same bridge in several bands: keep the highest band (sorted first), drop lower-band copies within 60 m
        eb["geometry"] = to_point(eb.geometry)
        keep = []
        for band in sorted(eb.band.unique(), reverse=True):
            cand = eb[eb.band == band]
            if keep:
                cand = drop_near(cand, concat(keep), 60)
            keep.append(cand)
        eb = concat(keep)
        # Bridges without any clearance attribute next to one with it are spans of the same bridge
        has = eb[eb.clearance_m.notna()]
        eb = pd.concat([has, drop_near(eb[eb.clearance_m.isna()], has, 80)])
        parts.append(gpd.GeoDataFrame(eb, geometry="geometry", crs="EPSG:4326"))
    ob = osm_bridges(inp, water, waterway)
    if len(ob):
        parts.append(drop_near(ob, concat(parts), 60) if parts else ob)
    return finish_bridges(concat(parts))


def osm_bridges(inp: Inputs, water: gpd.GeoDataFrame, waterway: gpd.GeoDataFrame,
                ww_classes=("river", "canal", "tidal_channel", "artificial_path", "stream")) -> gpd.GeoDataFrame:
    """OSM bridge ways that cross a waterway line or water polygon; point at the crossing."""
    o = inp.o("bridges")
    if o is None:
        return empty()
    o = o[o.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    ww = waterway[waterway["class"].isin(ww_classes)]
    if "flow" in ww:
        ww = ww[(ww["class"] != "stream") | ww.flow.eq("perennial") & ww["name"].notna()]
    targets = concat([ww[["geometry"]].assign(kind="line"),
                      water[["geometry"]].assign(kind="area") if len(water) else None])
    if not len(targets):
        return empty()
    j = gpd.sjoin(o[["osm_id", "geometry"]], targets, predicate="intersects", how="inner")
    o = o.loc[sorted(set(j.index))]
    if not len(o):
        return empty()
    # crossing point: intersection with the waterway line when there is one, else bridge midpoint
    pts = []
    lines = ww.geometry.values
    tree = shapely.STRtree(lines) if len(lines) else None
    for g in o.geometry.values:
        p = None
        if tree is not None:
            h = tree.query(g, predicate="intersects")
            if len(h):
                x = shapely.intersection(g, lines[h[0]])
                if not x.is_empty:
                    p = x if x.geom_type == "Point" else x.centroid
        pts.append(p if p is not None else g.interpolate(0.5, normalized=True))
    t = o.tags.map(json.loads)
    cm = t.map(lambda d: osm.bridge_clearance(d)[0])
    ck = t.map(lambda d: osm.bridge_clearance(d)[1])
    out = frame(o, id="osm:" + o.osm_id, **{"class": t.map(lambda d: d.get("bridge:movable") and "opening" or
                                                         "bridge")}, name=o["name"].fillna(t.map(
        lambda d: d.get("bridge:name"))), clearance_m=cm.astype(float),
        clearance_kind=np.where(ck.str.contains("open", na=False), "open",
                                np.where(ck.str.contains("closed", na=False), "closed",
                                         np.where(ck.notna(), "fixed", None))),
        clearance_tag=ck, osm_height=t.map(lambda d: d.get("height")), osm_maxheight=t.map(
            lambda d: d.get("maxheight")), src="osm-geofabrik", src_date=inp.osm_edition)
    out["geometry"] = pts
    # one point per bridge structure: ways of a dual carriageway within 25 m collapse to one
    return out.drop_duplicates(subset=["name", "clearance_m"]).pipe(_dedupe_close, 15) if len(out) else out


def _dedupe_close(g: gpd.GeoDataFrame, dist: float) -> gpd.GeoDataFrame:
    if len(g) < 2:
        return g
    m = g.to_crs(M)
    keep, taken = [], set()
    tree = shapely.STRtree(m.geometry.values)
    for i, geom in enumerate(m.geometry.values):
        if i in taken:
            continue
        keep.append(i)
        for k in tree.query(geom.buffer(dist)):
            taken.add(int(k))
    return g.iloc[keep]


def finish_bridges(b: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if not len(b):
        b = empty()
        b["clearance_m"] = []
        b["clearance_ft"] = []
        return b
    b = b.copy()
    b["clearance_m"] = pd.to_numeric(b.get("clearance_m"), errors="coerce").round(2)
    b["clearance_ft"] = [int(round(v * FT)) if pd.notna(v) else None for v in b.clearance_m]
    b["clearance_ft"] = b["clearance_ft"].astype("Int64")
    return b


# ------------------------------------------------------------------ driver
def build(ctx) -> dict:
    inp = Inputs(ctx)
    rid = ctx.region.id
    stats = {}
    if ctx.region.is_like("greater-yellowstone"):
        water = gy_water(inp)
        water, stats["classify"] = classify_gy(water, rid)
        waterway = gy_waterway(inp)
        layers = {"water": water, "waterway": waterway, "structures": gy_structures(inp),
                  "hazards": gy_hazards(inp), "access": gy_access(inp), "zones": gy_zones(inp)}
        layers["bridges"] = finish_bridges(osm_bridges(inp, water, waterway))
    elif rid == "south-florida":
        enc_gpkg = enc.build(inp.work, ctx.region.box.bbox)
        water = sf_water(inp)
        water, stats["classify"] = classify_sf(water, enc_gpkg, inp.a("usace-ehydro", "surveys"))
        waterway = sf_waterway(inp)
        layers = {"water": water, "waterway": waterway, "structures": sf_structures(inp),
                  "hazards": sf_hazards(inp), "access": sf_access(inp), "zones": sf_zones(inp)}
        layers["bridges"] = sf_bridges(inp, enc_gpkg, water, waterway)
    else:
        raise ValueError(f"no inland recipe for region {rid}")
    g, how = gauges.get(ctx)
    layers["gauges"] = frame(g, id="usgs-nwis:" + g.site_no, **{"class": g["class"]}, name=g["name"],
                             site_no=g.site_no, site_type=g.site_type, url=g.url, src="usgs-nwis",
                             src_date=inp.retrieved("usgs-nwis")) if len(g) else empty().assign(site_no=[])
    stats["gauges_via"] = how
    for k in LAYERS:
        layers[k] = clip_bbox(layers[k], ctx.bbox).reset_index(drop=True)
        if len(layers[k]):
            layers[k]["src"] = layers[k]["src"].map(config.doc_id)   # docs/sources/<id>.md names
    stats["counts"] = {k: int(len(v)) for k, v in layers.items()}
    stats["water_class"] = layers["water"].water_class.value_counts().to_dict() if len(layers["water"]) else {}
    return {"layers": layers, "stats": stats, "osm_edition": inp.osm_edition}


def write_full(layers: dict, path: Path) -> None:
    tmp = path.with_suffix(".part.gpkg")
    tmp.unlink(missing_ok=True)
    for k in LAYERS:
        g = layers[k]
        g = g if len(g) else empty()
        for c in g.columns:
            if c != "geometry" and g[c].dtype == object:
                g[c] = g[c].where(g[c].isna(), g[c].astype(str))
        g.to_file(tmp, layer=k, driver="GPKG", engine="pyogrio")
    path.unlink(missing_ok=True)
    tmp.replace(path)
