"""Where satellite depths are wanted: layer `shallow` of the region's mask.gpkg.

    python -m gisnav.sdb mask --region south-florida

bahamas (rules.sdb.mask = gebco): written by gisnav.depthmask from GEBCO 2026 (decision 0021, 18 m); not built here.
south-florida (rules.sdb.mask = enc, decision 0052 question d default): the charts cover the whole region, so the
mask is the water whose charted depth area starts shallower than rules.sdb.depth_cap_m (ENC DEPARE and DRGARE with
DRVAL1 < 18 m, best usage band per place, minus land, inside marine_clip): the rule of the SF imagery mask
(imagery.shallow, 20 ft) at the 0021 / 0032 cap. A band such as 10-20 m is in whole: the model caps its depths at
grid.CAP_CM (15 m) anyway. No GEBCO grid for Florida is on disk and none is needed.
The layer carries kind `enc_drval1_lt_<cap>m`. mask.build rewrites mask.gpkg; run this again after it.
"""
from __future__ import annotations

import json

from .. import paths
from . import region, settings


def load():
    """The shallow mask of the current region, one EPSG:4326 geometry."""
    import pyogrio
    import shapely
    g = pyogrio.read_dataframe(paths.mask_gpkg(region()), layer="shallow")
    return shapely.union_all(g.geometry.values)


def build(log=print) -> dict:
    import geopandas as gpd
    import pyogrio
    import shapely
    from ..imagery import shallow as SH
    from ..regions import get
    s = settings()
    if s.mask != "enc":
        raise SystemExit(f"{s.region}: layer shallow comes from {s.mask} (gisnav.depthmask), not from the charts")
    r = get(s.region)
    g = SH.build_mask(s.region, r.box.bbox, log=log, depth_m=s.depth_cap_m)
    geom = shapely.make_valid(g.geometry.iloc[0])
    parts = [p for p in shapely.get_parts(geom) if p.geom_type == "Polygon" and not p.is_empty]
    kind = f"enc_drval1_lt_{s.depth_cap_m:g}m"
    out = gpd.GeoDataFrame({"kind": [kind] * len(parts)}, geometry=parts, crs=4326)
    mg = paths.mask_gpkg(s.region)
    pyogrio.write_dataframe(out, mg, layer="shallow", geometry_type="MultiPolygon", promote_to_multi=True)
    st = {"region": s.region, "kind": kind, "rule": g["rule"].iloc[0], "polygons": len(parts),
          "shallow_km2": round(SH.area_km2(out), 1)}
    (mg.parent / "shallow-stats.json").write_text(json.dumps(st, indent=1), encoding="utf-8", newline="\n")
    log(json.dumps(st))
    return st
