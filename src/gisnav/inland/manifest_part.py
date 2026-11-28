"""data/work/<region>/inland/manifest-part.json: the inland-water layer entry and its source entries
(schemas/manifest.schema.json; size_bytes/sha256 are filled by the integration)."""
from __future__ import annotations

import datetime as dt

from . import config, enc

LAYER = "inland-water"


def _max_date(layers: dict, doc: str) -> str | None:
    vals = []
    for g in layers.values():
        if len(g) and "src" in g:
            s = g.loc[g["src"] == doc, "src_date"].dropna().astype(str)
            vals += [v[:10] for v in s if len(v) >= 10]
    return max(vals) if vals else None


def make(ctx, layers: dict, info: dict, counts: dict) -> dict:
    rid = ctx.region.id
    today = dt.date.today().isoformat()
    used = sorted({s for g in layers.values() if len(g) and "src" in g for s in g["src"].dropna().unique()})
    by_doc: dict[str, list[str]] = {}
    for key, s in config.sources().items():
        if rid in s.get("regions", []):
            by_doc.setdefault(s.get("doc", key), []).append(key)
    sources = []
    for doc in used:
        keys = by_doc.get(doc, [doc])
        cfgs = [config.source(k) for k in keys if k in config.sources()]
        name = "; ".join(c["name"] for c in cfgs) or doc
        url = cfgs[0]["url"] if cfgs else ""
        licence = cfgs[0].get("licence", "") if cfgs else ""
        if doc == "geofabrik-osm":
            ed = _max_date(layers, doc)
            edition, edition_date = f"Geofabrik extract {ed}", ed
        elif doc == "noaa-enc":
            e = enc.edition_summary()
            edition, edition_date = f"{e['cells']} cells (bands 3-6), latest issue {e['latest_issue']}", \
                e["latest_issue"]
        elif doc == "usgs-nhd":
            edition, edition_date = "NHD high resolution (frozen); latest feature FDATE", _max_date(layers, doc)
        else:
            edition, edition_date = "live service query", None
        sources.append({"id": doc, "name": name, "url": url, "licence": licence, "edition": edition,
                        "edition_date": edition_date, "retrieved": today})
    vl = [k for k in ("water", "waterway", "structures", "bridges", "access", "zones", "gauges", "hazards")
          if counts.get(k)]
    wc = layers["water"].water_class.value_counts().to_dict() if len(layers["water"]) else {}
    layer = {"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt",
             "minzoom": int(info["minzoom"]), "maxzoom": int(info["maxzoom"]),
             "bounds": [round(v, 6) for v in info["bounds"]], "sources": used,
             "description": "Inland water: water bodies classified charted/surveyed/uncharted, waterways, "
                            "structures, bridges (clearance m and ft), access, zones, USGS gauges, hazards. "
                            "Not for navigation.",
             "vector_layers": vl,
             "notes": "water_class counts " + ", ".join(f"{k} {v}" for k, v in sorted(wc.items())) +
                      ". Full attributes: features/inland-water.gpkg."}
    return {"layers": [layer], "sources": sources}
