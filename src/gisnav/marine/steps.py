"""Shared marine inputs: cell download and the all-band per-class GeoPackage (used by mask and marine)."""
from __future__ import annotations

import json
from pathlib import Path

from .. import paths
from . import catalog, s57


def cells_json(ctx) -> Path:
    tag = "-tiny" if ctx.tiny_bbox else ""
    return ctx.work("marine") / f"cells{tag}.json"


def ensure_cells(ctx) -> list[dict]:
    from ..pipeline import cache_ok, stamp_bbox
    p = cells_json(ctx)
    if cache_ok(p, ctx.tiny_bbox) and not ctx.force:
        return json.loads(p.read_text(encoding="utf-8"))
    recs = catalog.fetch_cells(ctx.bbox, ctx.region.id, ctx.log, names=ctx.region.rules.get("marine_cells"),
                               tiny=bool(ctx.tiny_bbox))
    p.write_text(json.dumps(recs, indent=1), encoding="utf-8")     # newer than s57_all: the merge is redone
    if ctx.tiny_bbox:
        stamp_bbox(p, ctx.tiny_bbox)
    return recs


def ensure_s57_all(ctx) -> Path:
    tag = "-tiny" if ctx.tiny_bbox else ""
    out = ctx.work("marine") / f"s57_all{tag}.gpkg"
    recs = ensure_cells(ctx)
    if out.exists() and not ctx.force and out.stat().st_mtime >= cells_json(ctx).stat().st_mtime:
        return out
    cdir = paths.work(ctx.region.id, "marine") / "cells"
    cdir.mkdir(parents=True, exist_ok=True)
    g = {}
    for r in recs:
        g[r["name"]] = s57.cell_to_gpkg(catalog.base_path(r), cdir / f"{r['name']}.gpkg")
    ctx.log(f"marine: merging {len(g)} cells into {out.name}")
    s57.merge(g, {r["name"]: r["cscale"] for r in recs}, out, log=ctx.log)
    return out
