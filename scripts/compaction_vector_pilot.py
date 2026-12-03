"""Bahamas compaction, vector pilot: rebuild a vector layer from its work GeoPackage with a coarser simplification
below the max zoom (the max zoom keeps simplification_maxzoom), then compare with the shipped layer.

    python scripts/compaction_vector_pilot.py build <layer> <simplification>     # -> out/compaction/vec/
    python scripts/compaction_vector_pilot.py compare <layer> <simplification>   # -> out/compaction/vec/*.json

The max-zoom check: every max-zoom tile of the pilot must be byte-identical to the shipped one (same features,
same vertices). Lower zooms: bytes and feature counts per zoom.
"""
from __future__ import annotations

import gzip
import json
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compaction_measure import entries  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "out" / "compaction" / "vec"


def layer_inputs(layer: str):
    """(gpkg, conf dict, tile_cfg, description) as the production build passes them to gdal_pmtiles."""
    from gisnav import bottom, paths
    from gisnav.sdb import layers as S
    if layer == "bottom-hard":
        return (bottom.workdir() / "bottom-hard.gpkg",
                {bottom.SOURCE_LAYER: {"target_name": bottom.SOURCE_LAYER, "minzoom": bottom.ZMIN,
                                       "maxzoom": bottom.ZMAX}}, dict(bottom.TILE_CFG), bottom.ATTRIBUTION)
    prod = {p.layer: p for p in S.PRODUCTS}[layer]
    w = paths.DATA / "work" / "bahamas" / "sdb"
    conf = json.loads((w / f"{layer}.conf.json").read_text(encoding="utf-8"))
    return w / f"{layer}.gpkg", conf, prod.tile_cfg, f"pilot {layer}"


def build(layer: str, simp: float) -> Path:
    gp, conf, t, desc = layer_inputs(layer)
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{layer}-s{simp:g}.pmtiles"
    conf_p = OUT / f"{layer}-s{simp:g}.conf.json"
    conf_p.write_text(json.dumps(conf), encoding="utf-8")
    out.unlink(missing_ok=True)
    cmd = ["ogr2ogr", "-f", "PMTiles", str(out), str(gp), "-t_srs", "EPSG:3857",
           "-dsco", f"MINZOOM={t['minzoom']}", "-dsco", f"MAXZOOM={t['maxzoom']}",
           "-dsco", f"CONF={conf_p}", "-dsco", f"EXTENT={t['extent']}",
           "-dsco", f"SIMPLIFICATION={simp:g}",
           "-dsco", f"SIMPLIFICATION_MAX_ZOOM={t['simplification_maxzoom']}",
           "-dsco", f"MAX_SIZE={t['max_size']}", "-dsco", "MAX_FEATURES=200000",
           "-dsco", f"NAME={layer}", "-dsco", f"DESCRIPTION={desc}", "-dsco", "TYPE=overlay"]
    if "buffer" in t:
        cmd += ["-dsco", f"BUFFER={t['buffer']}"]
    t0 = time.time()
    subprocess.run(cmd, check=True)
    print(f"{out.name}: {out.stat().st_size / 1e6:.2f} MB in {time.time() - t0:.0f} s")
    return out


def _tiles(path: Path) -> dict:
    from pmtiles.reader import MmapSource, deserialize_header
    res = {}
    with open(path, "rb") as f:
        get = MmapSource(f)
        h = deserialize_header(get(0, 127))
        for z, x, y, off, ln, run in entries(path):
            res[(z, x, y)] = get(h["tile_data_offset"] + off, ln)
    return res


def _unz(b: bytes) -> bytes:
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


def compare(layer: str, simp: float, ship: Path | None = None) -> dict:
    import mapbox_vector_tile as mvt
    from gisnav import paths
    ship = ship or paths.PACKS / "bahamas" / "tiles" / f"{layer}.pmtiles"
    pilot = OUT / f"{layer}-s{simp:g}.pmtiles"
    a, b = _tiles(ship), _tiles(pilot)
    zmax = max(z for z, _, _ in a)
    rep = {"layer": layer, "simplification": simp, "ship_bytes": ship.stat().st_size,
           "pilot_bytes": pilot.stat().st_size, "zmax": zmax, "zooms": {}}
    per = defaultdict(lambda: {"tiles_ship": 0, "tiles_pilot": 0, "bytes_ship": 0, "bytes_pilot": 0,
                               "features_ship": 0, "features_pilot": 0, "identical": 0})
    for k in set(a) | set(b):
        z = k[0]
        p = per[z]
        if k in a:
            p["tiles_ship"] += 1
            p["bytes_ship"] += len(a[k])
        if k in b:
            p["tiles_pilot"] += 1
            p["bytes_pilot"] += len(b[k])
        if k in a and k in b and _unz(a[k]) == _unz(b[k]):
            p["identical"] += 1
        # feature counts on every 10th tile (decode is slow); all tiles at the max zoom are checked by bytes
        if hash(k) % 10 == 0:
            for src, key in ((a, "features_ship"), (b, "features_pilot")):
                if k in src:
                    p[key] += sum(len(v["features"]) for v in mvt.decode(_unz(src[k])).values())
    rep["zooms"] = {str(z): per[z] for z in sorted(per)}
    top = per[zmax]
    rep["zmax_same"] = top["identical"] == top["tiles_ship"] == top["tiles_pilot"]
    (OUT / f"{layer}-s{simp:g}.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))
    return rep


if __name__ == "__main__":
    cmd, lyr, s = sys.argv[1], sys.argv[2], float(sys.argv[3])
    (build if cmd == "build" else compare)(lyr, s)
