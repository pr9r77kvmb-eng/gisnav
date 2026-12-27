"""Single coral heads found in the Sentinel-2 median picture: a map class of their own and hard bottom for the router (decision 0064).

    python -m gisnav.coralheads build --region bahamas   # data/work/<region>/coral-heads/, copied in at assemble

  coral-heads   z10-14   source-layer coral_heads: points with radius_m (the dark core), big (a head over 105 m) and area

Input: data/work/<region>/coral-heads/marks.csv (lon, lat, radius_m, score, kind, area), written by the detector of task #1140
from Sentinel-2 alone, and only of the areas that passed their test (docs/research/2026-12-26-bahamas-coral-heads-2.md), and
curated/<region>-coral-heads-confirmed.csv: single big heads outside those areas that were confirmed one by one (same columns).
The depth of a head is not known, so no depth changes. For the router a head is Coral/Algae of decision 0044: gisnav.bottom
burns heads() into the hard-bottom plane, same costs, but it needs 1 ft more water before it stops counting. Not every head is found: the legend says so.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from . import paths

LAYER = "coral-heads"
SOURCE_LAYER = "coral_heads"
SOURCE_ID = "s2-coral-heads"
ZOOMS = (10, 14)
COLUMNS = ("lon", "lat", "radius_m", "score", "kind", "area")
MIN_R, MAX_R = 5.0, 200.0
ATTRIBUTION = "Coral heads: found in Copernicus Sentinel-2 pictures (contains modified Copernicus Sentinel data)"
LEGEND = "Coral head, seen in a picture, depth not known. Not every head is found"


def workdir(region_id: str) -> Path:
    return paths.DATA / "work" / region_id / LAYER


def confirmed_file(region_id: str) -> Path:
    return paths.REPO / "curated" / f"{region_id}-coral-heads-confirmed.csv"


def marks(region_id: str):
    """The marks table with the heads confirmed one by one, or None without a table. A malformed one raises: a head must not be lost silently."""
    import pandas as pd
    f = workdir(region_id) / "marks.csv"
    if not f.exists():
        return None
    d, c = _read(f), confirmed_file(region_id)
    return pd.concat([d, _read(c)], ignore_index=True) if c.exists() else d


def _read(f: Path):
    import pandas as pd
    d = pd.read_csv(f, comment="#")
    if list(d.columns) != list(COLUMNS):
        raise ValueError(f"{f}: columns {list(d.columns)}, expected {list(COLUMNS)}")
    if d.isna().any().any() or not d["radius_m"].between(MIN_R, MAX_R).all() or not d["kind"].isin(["spot", "big"]).all():
        raise ValueError(f"{f}: empty fields, a kind other than spot / big, or a radius outside {MIN_R:g}-{MAX_R:g} m")
    return d


def heads(region_id: str):
    """The dark cores as discs (GeoDataFrame, EPSG:4326, column bottom = Coral/Algae), or None: what gisnav.bottom burns for the router."""
    import geopandas as gpd
    import shapely
    d = marks(region_id)
    if d is None or not len(d):
        return None
    a = np.linspace(0, 2 * np.pi, 17)[:-1]
    lat = d["radius_m"].to_numpy()[:, None] / 110_800 * np.sin(a) + d["lat"].to_numpy()[:, None]
    lon = d["radius_m"].to_numpy()[:, None] / (111_320 * np.cos(np.radians(d["lat"].to_numpy())))[:, None] * np.cos(a) + d["lon"].to_numpy()[:, None]
    return gpd.GeoDataFrame({"bottom": ["Coral/Algae"] * len(d)}, geometry=shapely.polygons(np.stack([lon, lat], -1)), crs=4326)


def source_entry() -> dict:
    return {"id": SOURCE_ID, "name": "Coral heads found in the Sentinel-2 median picture of this project (task #1140)",
            "url": "https://dataspace.copernicus.eu/", "licence": "free, full and open (Copernicus); " + ATTRIBUTION,
            "edition": "detector of 2026-12-26 on the 10 m median of many dates; trained on heads drawn by Franceschini et al. 2023 "
                       "(BCO-DMO 932211, CC BY 4.0)", "edition_date": "2026-12-26", "retrieved": "2026-12-26"}


def build(region_id: str, log=print) -> dict:
    import geopandas as gpd
    import pyogrio

    from .marine import tiles
    d = marks(region_id)
    if d is None or not len(d):
        raise RuntimeError(f"{workdir(region_id) / 'marks.csv'} missing or empty: the detector writes it")
    w = workdir(region_id)
    g = gpd.GeoDataFrame({"radius_m": d["radius_m"].round().astype(int), "big": (d["kind"] == "big").astype(int), "area": d["area"], "src": SOURCE_ID},
                         geometry=gpd.points_from_xy(d["lon"], d["lat"]), crs=4326)
    t = w / "tiling.gpkg"
    t.unlink(missing_ok=True)
    pyogrio.write_dataframe(g, t, layer="h")
    pm = w / f"{LAYER}.pmtiles"
    tiles.write_pmtiles(t, {"h": {"target_name": SOURCE_LAYER, "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1]}}, pm, name=LAYER, description=ATTRIBUTION,
                        zooms=ZOOMS)                    # the header must say what the manifest says
    sha = hashlib.sha256((w / "marks.csv").read_bytes()).hexdigest()
    c = confirmed_file(region_id)
    single = len(_read(c)) if c.exists() else 0
    rep = {"heads": len(g), "big": int(g["big"].sum()), "by_area": {str(k): int(v) for k, v in d["area"].value_counts().items()},
           "confirmed_singly": single, "bytes": pm.stat().st_size, "marks_sha256": sha}
    part = {"layers": [{"id": LAYER, "file": f"tiles/{LAYER}.pmtiles", "kind": "vector", "encoding": "mvt", "minzoom": ZOOMS[0], "maxzoom": ZOOMS[1],
                        "bounds": [round(float(v), 6) for v in g.total_bounds], "sources": [SOURCE_ID], "vector_layers": [SOURCE_LAYER],
                        "description": LEGEND + " (decision 0064).",
                        "notes": f"{len(g):,} heads, {rep['big']} of them over 105 m across, in {d['area'].iloc[:len(d) - single].nunique()} areas that passed their test"
                                 + (f" and {single} big ones outside them, confirmed one by one" if single else "")
                                 + f"; at most a quarter of the marks may be wrong; marks.csv sha256 {sha[:12]}"}],
            "sources": [source_entry()]}
    (w / "manifest-part.json").write_text(json.dumps(part, indent=1), encoding="utf-8")
    (w / "build-report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    log(f"  {LAYER}: " + json.dumps(rep))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.coralheads")
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--region", default="bahamas")
    build(ap.parse_args(argv).region)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
