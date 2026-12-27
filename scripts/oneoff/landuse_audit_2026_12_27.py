"""Audit of land-use attributes per pack (pg-run #1174, discovery only; reads, writes one JSON).

Usage: nice -n 10 python -I scripts/oneoff/landuse_audit_2026_12_27.py PACKS_DIR WORK_DIR OUT.json region [region ...]
Counts features and filled values of every attribute in features/land.gpkg of the released pack (same attributes as
the tiles), split by source, with line length in km for roads and trails. Work dir: land-full.gpkg (what was dropped).
"""
import json
import sys
from pathlib import Path

import pyogrio

packs, work, out, regions = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:]
CRS = 5070
res = {}


def filled(s):
    return s.notna() & (s.astype(str).str.strip() != "")


for r in regions:
    p = packs / r / "features" / "land.gpkg"
    full = work / r / "land" / "land-full.gpkg"
    if not p.exists():
        p = full
    d = res[r] = {"file": str(p)}
    for lyr in [x[0] for x in pyogrio.list_layers(p)]:
        if lyr in ("landcover", "places", "protected_label"):
            continue
        line = lyr in ("transportation", "trails")
        g = pyogrio.read_dataframe(p, layer=lyr, read_geometry=line)
        e = d[lyr] = {"n": len(g)}
        if line:
            g["km"] = g.geometry.to_crs(CRS).length / 1000
            e["km"] = round(float(g.km.sum()), 1)
        cols = [c for c in g.columns if c not in ("geometry", "km")]
        e["filled"] = {c: int(filled(g[c]).sum()) for c in cols}
        e["by_src"] = {k: int(v) for k, v in g["src"].value_counts().items()}
        e["class"] = {str(k): int(v) for k, v in g["class"].value_counts(dropna=False).items()}
        for c in ("access", "mvum", "seasonal", "maint_level", "foot", "horse", "bicycle", "motor", "trail_class", "fee",
                  "season", "fires", "manager", "designation", "feat_class", "own_type", "owner", "subclass", "reservable"):
            if c in g:
                vc = g[c].fillna("(empty)").astype(str).value_counts().head(25)
                e.setdefault("values", {})[c] = {k: int(v) for k, v in vc.items()}
                if line and c in ("mvum", "seasonal", "access", "horse", "bicycle", "motor", "foot"):
                    e.setdefault("km_by", {})[c] = {str(k): round(float(v), 1) for k, v in
                                                   g.groupby(g[c].fillna("(empty)").astype(str)).km.sum().items()}
        if line:
            e["use_by_src"] = {s: {c: {str(k): int(v) for k, v in x[c].value_counts(dropna=False).items()}
                                   for c in ("foot", "horse", "bicycle", "motor") if c in x}
                               for s, x in g.groupby("src")}
    if full.exists():
        d["full_only_attrs"] = {}
        for lyr in [x[0] for x in pyogrio.list_layers(full)]:
            fi = pyogrio.read_info(full, layer=lyr)["fields"].tolist()
            sh = set(pyogrio.read_info(p, layer=lyr)["fields"].tolist()) if p != full else set(fi)
            d["full_only_attrs"][lyr] = sorted(set(fi) - sh)
out.write_text(json.dumps(res, indent=1, default=str))
