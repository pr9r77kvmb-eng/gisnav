"""Agency layers (USFS EDW, NPS, BLM, PAD-US) via server-side ArcGIS REST bbox queries, normalised to the land schema.

Each query: where + envelope geometry (region bbox or the tiny test bbox) + only the out_fields in config/land.yaml,
paged by object id (POST, chunks of maxRecordCount). Raw responses are cached as GeoJSON under
data/raw/<source-id>/<region tag>/<layer>.geojson and every request's bytes are logged (method rest-query).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from .. import fetch, paths
from .common import cfg, norm_name, to_int

UA = fetch.UA


def _post(url: str, params: dict, source: str, region: str | None, tries: int = 4) -> tuple[dict, int]:
    body = urllib.parse.urlencode(params).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": UA,
                                                                  "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(req, timeout=300) as r:
                raw = r.read()
            fetch.log_download(source, url, len(raw), "rest-query", region)
            d = json.loads(raw)
            if "error" in d:
                raise RuntimeError(f"{url}: {d['error']}")
            return d, len(raw)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))
    raise AssertionError


def _layer_info(url: str) -> dict:
    req = urllib.request.Request(url + "?f=json", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def region_tag(region_id: str, bbox: list[float], full_bbox: list[float]) -> str:
    if list(bbox) == list(full_bbox):
        return region_id
    return f"{region_id}-bbox-{hashlib.sha1(json.dumps(bbox).encode()).hexdigest()[:8]}"


def query_layer(source: str, name: str, spec: dict, bbox: list[float], tag: str, region: str) -> Path:
    """Fetch one layer within bbox into a cached GeoJSON. Returns its path (with a .meta.json beside it)."""
    out = paths.raw(source) / tag / f"{name}.geojson"
    meta_p = out.with_suffix(".meta.json")
    if out.exists() and meta_p.exists():
        if not missing_fields(out, meta_p, spec["out_fields"]):
            return out
        for f in (out, meta_p):   # the config asks for more fields than the cached copy holds: fetch again, keep it
            f.replace(f.with_name(f.name + ".prev"))
    out.parent.mkdir(parents=True, exist_ok=True)
    url = spec["url"]
    info = _layer_info(url)
    oid_field = next((f["name"] for f in info.get("fields", []) if f["type"] == "esriFieldTypeOID"), "OBJECTID")
    geo = {"geometry": ",".join(str(x) for x in bbox), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
           "spatialRel": "esriSpatialRelIntersects"}
    where = spec.get("where", "1=1")
    if spec.get("no_geometry_for"):   # records the service holds without a shape: found by key, not by place
        oids, nbytes = _ids_by_key(url, spec["no_geometry_for"], out.parent, source, region)
    else:
        ids, nbytes = _post(url + "/query", {"where": where, **geo, "returnIdsOnly": "true", "f": "json"}, source,
                            region)
        oids = sorted(ids.get("objectIds") or [])
    chunk = min(int(info.get("maxRecordCount") or 1000), 500)
    feats = []
    fields = ",".join(dict.fromkeys([oid_field, *spec["out_fields"]]))
    for i in range(0, len(oids), chunk):
        part = oids[i:i + chunk]
        d, n = _post(url + "/query", {"objectIds": ",".join(map(str, part)), "outFields": fields, "outSR": 4326,
                                      "geometryPrecision": 6, "returnGeometry": "true", "f": "geojson"},
                     source, region)
        nbytes += n
        feats.extend(d.get("features", []))
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    edit = (info.get("editingInfo") or {}).get("dataLastEditDate") or (info.get("editingInfo") or {}).get(
        "lastEditDate")
    meta = {"url": url, "where": where, "bbox": bbox, "count": len(feats), "bytes": nbytes,
            "out_fields": list(spec["out_fields"]),
            "retrieved": dt.date.today().isoformat(),
            "data_last_edit": dt.datetime.fromtimestamp(edit / 1000, dt.timezone.utc).date().isoformat()
            if edit else None,
            "copyright": info.get("copyrightText")}
    meta_p.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return out


def missing_fields(out: Path, meta_p: Path, wanted: list[str]) -> list[str]:
    """Wanted fields that neither the cached query (meta out_fields) nor its records have. An empty layer has none."""
    asked = json.loads(meta_p.read_text(encoding="utf-8")).get("out_fields")
    if asked is not None:
        return [f for f in wanted if f not in asked]
    feats = json.loads(out.read_text(encoding="utf-8"))["features"]
    if not feats:
        return []
    have = {k.lower() for f in feats[:50] for k in f["properties"]}
    return [f for f in wanted if f.lower() not in have]


def _ids_by_key(url: str, spec: dict, folder: Path, source: str, region: str) -> tuple[list[int], int]:
    """Object ids of the records whose `field` is one of the `from_field` values of the cached layer `layer`."""
    rows = json.loads((folder / f"{spec['layer']}.geojson").read_text(encoding="utf-8"))["features"]
    keys = sorted({str(r["properties"][spec["from_field"]]) for r in rows if r["properties"].get(spec["from_field"])})
    oids, nbytes = [], 0
    for i in range(0, len(keys), 200):
        part = ",".join("'" + k.replace("'", "") + "'" for k in keys[i:i + 200])
        d, n = _post(url + "/query", {"where": f"{spec['field']} IN ({part})", "returnIdsOnly": "true", "f": "json"},
                     source, region)
        nbytes += n
        oids += d.get("objectIds") or []
    return sorted(set(oids)), nbytes


def fetch_all(region_id: str, bbox: list[float], full_bbox: list[float]) -> dict[str, dict]:
    """Fetch every configured agency layer for the region. Returns {source/layer: meta}."""
    tag = region_tag(region_id, bbox, full_bbox)
    metas = {}
    for source, s in cfg()["agency"].items():
        for name, spec in s["layers"].items():
            if spec.get("regions") and region_id not in spec["regions"]:
                continue
            p = query_layer(source, name, spec, bbox, tag, region_id)
            metas[f"{source}/{name}"] = json.loads(p.with_suffix(".meta.json").read_text(encoding="utf-8"))
            metas[f"{source}/{name}"]["path"] = str(p)
    if cfg().get("ridb"):
        metas["recreation-gov-ridb/facilities"] = ridb_facilities(bbox, tag, region_id)
    return metas


def ridb_facilities(bbox: list[float], tag: str, region: str) -> dict:
    """Recreation.gov RIDB keyless bulk export (national zip, downloaded once): facilities inside bbox."""
    import csv
    import io
    import zipfile
    r = cfg()["ridb"]
    z = fetch.fetch(r["url"], r["source_id"], timeout=3600)
    out = paths.raw(r["source_id"]) / tag / "facilities.geojson"
    meta_p = out.with_suffix(".meta.json")
    if out.exists() and meta_p.exists():
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        m["path"] = str(out)
        return m
    out.parent.mkdir(parents=True, exist_ok=True)
    feats = []
    with zipfile.ZipFile(z) as zf:
        name = next(n for n in zf.namelist() if n.lower() == "facilities_api_v1.csv")
        with zf.open(name) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                try:
                    lon, lat = float(row["FacilityLongitude"]), float(row["FacilityLatitude"])
                except (TypeError, ValueError):
                    continue
                if not (bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]):
                    continue
                if row.get("Enabled", "").lower() == "false" or row["FacilityTypeDescription"] not in r["types"]:
                    continue
                props = {k: row.get(k) for k in r["fields"]}
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                              "properties": props})
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    last = max((f["properties"].get("LastUpdatedDate") or "" for f in feats), default="")[:10] or None
    zdate = dt.datetime.fromtimestamp(z.stat().st_mtime).date().isoformat()
    meta = {"url": r["url"], "bbox": bbox, "count": len(feats), "bytes": 0, "zip_bytes": z.stat().st_size,
            "retrieved": zdate, "data_last_edit": last, "note": "bulk zip shared by all regions; bytes logged once"}
    meta_p.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    meta["path"] = str(out)
    return meta


# ----------------------------------------------------------------------------------------------- normalisers
def _read(meta: dict) -> gpd.GeoDataFrame:
    p = Path(meta["path"])
    g = gpd.read_file(p) if meta["count"] else gpd.GeoDataFrame(geometry=[], crs=4326)
    if g.crs is None:
        g = g.set_crs(4326)
    return g[g.geometry.notna() & ~g.geometry.is_empty].copy()


def _date(meta: dict) -> str:
    return meta.get("data_last_edit") or meta["retrieved"]


def _frame(g: gpd.GeoDataFrame, src: str, src_date: str, ids, cls, sub, name, mz, **extra) -> gpd.GeoDataFrame:
    df = pd.DataFrame({"id": ids, "src": src, "src_date": src_date, "class": cls, "subclass": sub,
                       "name": name, "mz": mz, **extra}, index=g.index)
    return gpd.GeoDataFrame(df, geometry=g.geometry.values, crs=4326)


BLANK = {"", "n/a", "na", "null", "none", "nan", "<na>", "unknown", "no data"}


def is_blank(v) -> bool:
    """A source value that says nothing: empty, "N/A", "Unknown", "Null". It never reads as yes or no (#1174)."""
    return v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)) or str(v).strip().lower() in BLANK


def _s(series):
    return series.astype(object).map(lambda v: None if is_blank(v) else v)


def usfs_use(row, use: str):
    """Forest trail record -> 1 / 0 / None for one use. The EDW `<use>_managed`, `_accpt`, `_disc` and `_accpt_disc`
    fields hold the season a use is managed, accepted or discouraged (all three are allowed); `_restricted` holds the
    season it is prohibited. "N/A" and empty say nothing."""
    if any(not is_blank(row.get(f"{use}_{k}")) for k in ("managed", "accpt", "accpt_disc", "disc")):
        return 1
    return 0 if not is_blank(row.get(f"{use}_restricted")) else None


NPS_USE = {"foot": r"hik|pedestrian|\bfoot\b|walk", "horse": r"saddle|\bhorse|\bstock\b|equest",
           "bicycle": r"bicycl|\bbik(e|ing)", "motor": r"(?<!non-)(?<!non )motori[sz]ed(?! watercraft)|\bvehicle"}


def nps_uses(trluse) -> dict:
    """NPS TRLUSE list -> {foot, horse, bicycle, motor}: 1 named, 0 not named, None when the list says nothing about
    land uses ("Unknown", "Public", watercraft). Not named reads as no because in a park horses, bicycles and motor
    vehicles may go only where the park has designated them (36 CFR 2.16, 4.30, 4.10). Foot is never read as no."""
    t = "" if is_blank(trluse) else str(trluse).lower()
    named = {k: bool(re.search(rx, t)) for k, rx in NPS_USE.items()}
    if not any(named.values()):
        return {k: None for k in named}
    return {k: 1 if v else (None if k == "foot" else 0) for k, v in named.items()}


STATE_TRUST = {"SLB", "SDOL"}   # PAD-US managers: state land board, state department of land (trust land)


def padus_access(manager, mang_type, access):
    """PAD-US Pub_Access with two values of our own: ST state trust land, TR tribal land. PAD-US calls both "open",
    but trust land has the state's own limits (Wyoming: day use, no camp, no fire) and tribal land the tribe's."""
    if manager == "TRIB" or mang_type == "TRIB":
        return "TR"
    if manager in STATE_TRUST and access == "OA":
        return "ST"
    return access


def _use_col(values, index) -> pd.Series:
    return pd.Series(list(values), index=index, dtype="Int64")


USFS_POI = {"TRAILHEAD": ("trailhead", 11), "DAY USE AREA": ("picnic", 13), "PICNIC SITE": ("picnic", 13),
            "GROUP PICNIC SITE": ("picnic", 13), "INTERPRETIVE SITE": ("information", 13),
            "INTERPRETIVE VISITOR CENTER (MINOR)": ("information", 12), "INFO SITE/FEE STATION": ("information", 13),
            "OBSERVATION SITE": ("viewpoint", 12), "WILDLIFE VIEWING SITE": ("viewpoint", 12),
            "LOOKOUT/CABIN": ("hut", 11), "HOTEL, LODGE, RESORT": ("lodging", 12), "SKI AREA ALPINE": ("ski", 10),
            "SKI AREA NORDIC": ("ski", 11), "SNOWPARK": ("ski", 12), "OHV STAGING AREA": ("trailhead", 12),
            "HORSE CAMP": ("trailhead", 12)}
USFS_CAMP = {"CAMPGROUND": ("campground", 10), "GROUP CAMPGROUND": ("group", 11), "CAMPING AREA": ("dispersed", 11),
             "HORSE CAMP": ("campground", 11), "CABIN": ("cabin", 12), "RV CAMPGROUND": ("rv", 11)}
# Not land (inland workstream owns them) or not public: BOATING SITE, FISHING SITE, SWIMMING SITE,
# RECREATION RESIDENCE, ORGANIZATION SITE, TARGET RANGE, DOCUMENTARY SITE.

NPS_POI = {"Trailhead": ("trailhead", 11), "Peak": ("peak", 10), "Overlook": ("viewpoint", 12),
           "Viewpoint": ("viewpoint", 12), "Waterfall": ("waterfall", 11), "Geyser": ("geyser", 11),
           "Ranger Station": ("ranger_station", 11), "Visitor Center": ("information", 11),
           "Information": ("information", 12), "Entrance Station": ("information", 11),
           "Vault Toilet": ("toilets", 14), "Flush Toilet": ("toilets", 14), "Restroom": ("toilets", 14),
           "Picnic Area": ("picnic", 13), "Parking Lot": ("parking", 14), "Mountain Pass": ("pass", 11),
           "Potable Water": ("water", 13), "Lodging": ("lodging", 12), "Lodge": ("lodging", 12),
           "Cabin": ("hut", 12), "Gas Station": ("fuel", 12), "Store": ("store", 13),
           "First Aid Station": ("first_aid", 13), "Showers": ("showers", 14), "Dump Station": ("dump_station", 14)}
BLM_POI = {"Trail Head": ("trailhead", 11), "Toilet": ("toilets", 14), "Restroom": ("toilets", 14),
           "Potable Water": ("water", 13), "Picnic Area": ("picnic", 13), "Scenic Overlook": ("viewpoint", 12),
           "Parking Area": ("parking", 14), "Visitor Center": ("information", 11),
           "BLM Ranger Station/Field Office/Contact Station": ("ranger_station", 11),
           "Interpretive Site": ("information", 13), "Warming Hut": ("hut", 12), "Staging Area": ("trailhead", 12),
           "Horse Corral": ("trailhead", 13), "RV Dump Station": ("dump_station", 14)}


def _nps_id(g) -> pd.Series:
    """GEOMETRYID (GUID) when present, else FEATUREID, else the service OBJECTID."""
    out = pd.Series(None, index=g.index, dtype=object)
    for c in ("GEOMETRYID", "FEATUREID", "OBJECTID"):
        if c in g:
            v = g[c].map(lambda x: None if x is None or (isinstance(x, float) and pd.isna(x)) or str(x).strip() in
                         ("", "None") else str(x).strip("{} ").lower())
            out = out.fillna(v)
    return out


def _bmp(g) -> pd.Series:
    return g["bmp"].map(lambda v: f"{float(v):.3f}" if pd.notna(v) else "x")


def _pitch_or_backcountry(name: str | None) -> str:
    n = (name or "").lower()
    return "pitch" if any(k in n for k in ("campground", "rv park", "tent village", "group site")) else "backcountry"


def normalise(metas: dict[str, dict]) -> dict[str, list[gpd.GeoDataFrame]]:
    """Agency rows per source-layer (same columns as the OSM rows)."""
    out: dict[str, list] = {k: [] for k in ["transportation", "trails", "poi", "campsites", "protected", "boundaries"]}

    def m(key):
        return metas.get(key)

    if (k := m("usfs-edw/trails")) and k["count"]:
        g, d = _read(k), _date(k)
        recs = g.drop(columns="geometry").to_dict("records")

        def use(u):
            return _use_col((usfs_use(r, u) for r in recs), g.index)
        motor = pd.concat([use("motorcycle"), use("atv")], axis=1).max(axis=1).astype("Int64")
        out["trails"].append(_frame(
            g, "usfs-edw", d, "usfs-edw-trl-" + g["trail_cn"].astype(str) + "-" + _bmp(g), "trail",
            "path", _s(g["trail_name"]), 10, ref=_s(g["trail_no"]), surface=_s(g["trail_surface"]),
            trail_class=_s(g["trail_class"]), foot=use("hiker_pedestrian"), horse=use("pack_saddle"),
            bicycle=use("bicycle"), motor=motor, national_trail=_s(g["national_trail_designation"]),
            agency_id="usfs-edw-trl-" + g["trail_cn"].astype(str)))
    if (k := m("usfs-edw/roads")) and k["count"]:
        g, d = _read(k), _date(k)
        ml = g["oper_maint_level"].astype(str).str.extract(r"^(\d)")[0].astype(float).astype("Int64")
        cls = ml.map(lambda v: "minor" if pd.notna(v) and v >= 3 else "track")
        mvum = {}
        if (km := m("usfs-edw/mvum_roads")) and km["count"]:
            gm = _read(km)
            mvum = gm.groupby("rte_cn")["mvum_symbol_name"].agg(lambda s: s.mode().iat[0] if len(s.mode()) else None)
            seas = gm.groupby("rte_cn")["seasonal"].agg(lambda s: s.mode().iat[0] if len(s.mode()) else None)
        out["transportation"].append(_frame(
            g, "usfs-edw", d, "usfs-edw-rd-" + g["rte_cn"].astype(str) + "-" + _bmp(g), cls,
            "nfs_road", _s(g["name"]), ml.map(lambda v: 11 if pd.notna(v) and v >= 3 else 12),
            ref="FS " + g["id"].astype(str), surface=_s(g["surface_type"]), maint_level=ml,
            access=ml.map(lambda v: "closed" if v == 1 else None),
            mvum=g["rte_cn"].map(mvum) if len(mvum) else None,
            seasonal=g["rte_cn"].map(seas) if len(mvum) else None,
            agency_id="usfs-edw-rd-" + g["rte_cn"].astype(str)))
    if (k := m("usfs-edw/recsites")) and k["count"]:
        g, d = _read(k), _date(k)
        st = g["site_type"].fillna("")
        name = _s(g["public_site_name"]).fillna(_s(g["site_name"])) if "public_site_name" in g else _s(g["site_name"])
        url = _s(g["usda_portal_url"])
        camp = st.isin(USFS_CAMP.keys())
        if camp.any():
            c = g[camp]
            out["campsites"].append(_frame(
                c, "usfs-edw", d, "usfs-edw-rec-" + c["site_cn"].astype(str), "campsite",
                st[camp].map(lambda v: USFS_CAMP[v][0]), name[camp], st[camp].map(lambda v: USFS_CAMP[v][1]),
                fee=_s(c["fee_charged"]), recgov_id=_s(c["nrrs_id"]),
                reservable=c["nrrs_id"].notna().map({True: "recreation.gov", False: None}),
                capacity=c["total_capacity"].map(to_int), season=_s(c["open_season"]),
                drinking_water=_s(c["water_availability"]), toilets=_s(c["restroom_availability"]),
                url=url[camp], operator="USFS", agency_id="usfs-edw-rec-" + c["site_cn"].astype(str)))
        poi = st.isin(USFS_POI.keys()) & ~camp
        if poi.any():
            c = g[poi]
            out["poi"].append(_frame(
                c, "usfs-edw", d, "usfs-edw-rec-" + c["site_cn"].astype(str), st[poi].map(lambda v: USFS_POI[v][0]),
                st[poi].str.lower(), name[poi], st[poi].map(lambda v: USFS_POI[v][1]), fee=_s(c["fee_charged"]),
                operator="USFS", url=url[poi], agency_id="usfs-edw-rec-" + c["site_cn"].astype(str)))
    if (k := m("usfs-edw/wilderness")) and k["count"]:
        g, d = _read(k), _date(k)
        out["boundaries"].append(_frame(g, "usfs-edw", d, "usfs-edw-wild-" + g["wildernessid"].astype(str),
                                        "wilderness", "wilderness", _s(g["wildernessname"]), 6, agency="USFS",
                                        unit_code=None, admin_level=None))
    if (k := m("nps-arcgis/trails")) and k["count"]:
        g, d = _read(k), _date(k)
        out["trails"].append(_frame(
            g, "nps-arcgis", d, "nps-arcgis-trl-" + _nps_id(g), "trail",
            "path", _s(g["MAPLABEL"]).fillna(_s(g["TRLNAME"])), 10, surface=_s(g["TRLSURFACE"]).str.lower(),
            trail_class=_s(g["TRLCLASS"]), uses=_s(g["TRLUSE"]), seasonal=_s(g["SEASONAL"]),
            **{u: _use_col((nps_uses(v)[u] for v in g["TRLUSE"]), g.index) for u in NPS_USE},
            unit_code=_s(g["UNITCODE"]), agency_id="nps-arcgis-trl-" + _nps_id(g)))
    if (k := m("nps-arcgis/pois")) and k["count"]:
        g, d = _read(k), _date(k)
        pt = g["POITYPE"].fillna("")
        name = _s(g["POINAME"]).fillna(_s(g["MAPLABEL"]))
        ids = "nps-arcgis-poi-" + _nps_id(g)
        camp = pt.isin(["Campsite", "Campground"])
        if camp.any():
            c = g[camp]
            sub = pt[camp].where(pt[camp] == "Campground", name[camp].map(_pitch_or_backcountry))
            sub = sub.replace({"Campground": "campground"})
            out["campsites"].append(_frame(
                c, "nps-arcgis", d, ids[camp], "campsite", sub, name[camp],
                sub.map({"campground": 10, "backcountry": 11, "pitch": 14}), site_code=_s(c["MAPLABEL"]),
                operator="NPS", unit_code=_s(c["UNITCODE"]), agency_id=ids[camp]))
        poi = pt.isin(NPS_POI.keys())
        if poi.any():
            c = g[poi]
            out["poi"].append(_frame(c, "nps-arcgis", d, ids[poi], pt[poi].map(lambda v: NPS_POI[v][0]),
                                     pt[poi].str.lower().str.replace(" ", "_"), name[poi],
                                     pt[poi].map(lambda v: NPS_POI[v][1]), operator="NPS",
                                     unit_code=_s(c["UNITCODE"]), agency_id=ids[poi]))
    if (k := m("nps-arcgis/yell_backcountry")) and k["count"]:
        g, d = _read(k), _date(k)
        ids = "nps-arcgis-yellbc-" + _nps_id(g)
        name = _s(g["SITENAME"]).fillna(_s(g["POINAME"]))
        out["campsites"].append(_frame(
            g, "nps-arcgis", d, ids, "campsite", "backcountry", name, 11, site_code=_s(g["SITEABBR"]),
            travel=_s(g["SITETYPE"]).str.lower(), max_people=g["MAXPEOPLE"].map(to_int),
            max_stock=g["MAXSTOCK"].map(to_int), fires=_s(g["FIRESOK"]), recgov_id=_s(g["RECGOVID"]),
            reservable="recreation.gov (backcountry permit)", operator="NPS", unit_code="YELL", agency_id=ids))
    if (k := m("nps-arcgis/boundary")) and k["count"]:
        g, d = _read(k), _date(k)
        out["boundaries"].append(_frame(g, "nps-arcgis", d, "nps-arcgis-bnd-" + g["UNIT_CODE"].astype(str), "park",
                                        _s(g["UNIT_TYPE"]).str.lower().str.replace(" ", "_"), _s(g["UNIT_NAME"]), 5,
                                        agency="NPS", unit_code=_s(g["UNIT_CODE"]), admin_level=None))
    if (k := m("nps-arcgis/wilderness")) and k["count"]:
        g, d = _read(k), _date(k)
        out["boundaries"].append(_frame(g, "nps-arcgis", d, "nps-arcgis-wild-" + g["GEOMETRYID"].astype(str),
                                        "wilderness", "wilderness", _s(g["Name"]), 6, agency="NPS",
                                        unit_code=_s(g["UNITCODE"]), admin_level=None))
    if (k := m("blm-recreation/recsites")) and k["count"]:
        g, d = _read(k), _date(k)
        sub = g["FET_SUBTYPE"].fillna("")
        name = _s(g["FET_NAME"])
        ids = "blm-recreation-rec-" + g["OBJECTID"].astype(str)
        camp = sub.str.startswith("Campsite") | (sub == "Campground")
        if camp.any():
            c = g[camp]
            s2 = sub[camp].map(lambda v: "campground" if v == "Campground" else
                               "basic" if "Primitive" in v else "campground")
            out["campsites"].append(_frame(
                c, "blm-recreation", d, ids[camp], "campsite", s2, name[camp], 11,
                fee=sub[camp].map(lambda v: "no" if "No Fee" in v else "yes" if "Fee" in v else None),
                reservable=sub[camp].map(lambda v: "yes" if "- Reservable" in v else "no" if "Non Reservable" in v
                                         else None), operator="BLM", url=_s(c["WEB_LINK"]), agency_id=ids[camp]))
        poi = sub.isin(BLM_POI.keys())
        if poi.any():
            c = g[poi]
            out["poi"].append(_frame(c, "blm-recreation", d, ids[poi], sub[poi].map(lambda v: BLM_POI[v][0]),
                                     sub[poi].str.lower().str.replace(" ", "_"), name[poi],
                                     sub[poi].map(lambda v: BLM_POI[v][1]), operator="BLM", url=_s(c["WEB_LINK"]),
                                     agency_id=ids[poi]))
    for key, cls in (("blm-recreation/wsa", "wsa"), ("blm-recreation/wilderness", "wilderness")):
        if (k := m(key)) and k["count"]:
            g, d = _read(k), _date(k)
            out["boundaries"].append(_frame(g, "blm-recreation", d, f"blm-recreation-{cls}-" + g["NLCS_ID"].astype(str), cls, cls,
                                            _s(g["NLCS_NAME"]), 6, agency="BLM", unit_code=None, admin_level=None))
    if (k := m("bia-lar/reservations")) and k["count"]:
        g, d = _read(k), _date(k)
        ids, name = "bia-lar-" + g["LARID"].astype(str), _s(g["LARNAME"]).map(lambda v: f"{v} Reservation" if v else v)
        out["boundaries"].append(_frame(g, "bia-lar", d, ids, "reservation", "reservation", name, 5, agency="BIA",
                                        unit_code=_s(g["LARID"]), admin_level=None))
        out["protected"].append(_frame(g, "bia-lar", d, ids, "trib", "reservation", name, -1, manager="TRIB",
                                       mang_type="TRIB", access="TR", feat_class="reservation"))
    if (k := m("usgs-padus/areas")) and k["count"]:
        g, d = _read(k), _date(k)
        sd = pd.to_datetime(g["Src_Date"], errors="coerce", unit="ms" if g["Src_Date"].dtype.kind in "if" else None)
        out["protected"].append(_frame(
            g, "usgs-padus", sd.dt.strftime("%Y-%m-%d").fillna(d).where(sd.notna(), d),
            "usgs-padus-" + g["OBJECTID"].astype(str), _s(g["Mang_Type"]).str.lower(), _s(g["Des_Tp"]).str.lower(),
            _s(g["Unit_Nm"]), -1, owner=_s(g["Own_Name"]), own_type=_s(g["Own_Type"]), manager=_s(g["Mang_Name"]),
            mang_type=_s(g["Mang_Type"]), designation=_s(g["Des_Tp"]), access=[padus_access(*v) for v in zip(g["Mang_Name"], g["Mang_Type"],
                                                                              g["Pub_Access"])],
            state=_s(g["State_Nm"]) if "State_Nm" in g else None,
            gap_status=_s(g["GAP_Sts"]), feat_class=_s(g["FeatClass"]).str.lower(), padus_src_id=_s(g["Source_PAID"])))
    if (k := m("recreation-gov-ridb/facilities")) and k["count"]:
        g, d = _read(k), _date(k)
        t = g["FacilityTypeDescription"].fillna("")
        sub = t.map({"Campground": "campground", "Cabin": "cabin", "Lookout": "cabin"})
        res = g["Reservable"].astype(str).str.lower().map({"true": "recreation.gov", "false": "no"})
        url = "https://www.recreation.gov/camping/campgrounds/" + g["FacilityID"].astype(str)
        out["campsites"].append(_frame(
            g, "recreation-gov-ridb", d, "recreation-gov-ridb-fac-" + g["FacilityID"].astype(str), "campsite", sub,
            _s(g["FacilityName"]).str.title(), sub.map({"campground": 10, "cabin": 12}), recgov_id=g["FacilityID"].astype(str),
            reservable=res, url=url.where(res == "recreation.gov", None), agency_id=None,
            recgov_legacy_id=_s(g["LegacyFacilityID"])))
    _ = norm_name
    return out
