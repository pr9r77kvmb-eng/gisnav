"""Tiny-bbox caches are reused only for the bbox they were made for (salish-cascades pilot, decision 0040: the
three sub-boxes share the tiny- file names)."""
from __future__ import annotations

import json

from gisnav import pipeline
from gisnav.pipeline import Ctx, cache_ok, same_bbox, stamp_bbox
from gisnav.regions import get

A = [-123.45, 48.40, -122.75, 48.80]
B = [-124.10, 47.75, -123.75, 48.00]


def test_stamp_rule(tmp_path):
    p = tmp_path / "x.json"
    assert not cache_ok(p, A) and not cache_ok(p, None)
    p.write_text("[]")
    assert cache_ok(p, None)                 # full runs: an existing file counts
    assert not cache_ok(p, A)                # tiny runs: only with a stamp
    stamp_bbox(p, A)
    assert same_bbox(p, A) and cache_ok(p, A)
    assert not cache_ok(p, B)
    stamp_bbox(p, [v + 1e-9 for v in A])     # rounding: the same box written twice
    assert cache_ok(p, A)


def test_marine_cells_refetched_for_another_bbox(tmp_path, monkeypatch):
    from gisnav import paths
    from gisnav.marine import catalog, steps
    monkeypatch.setattr(paths, "DATA", tmp_path)
    calls = []

    def fake(bbox, region, log=None, names=None, tiny=False):
        calls.append(list(bbox))
        return [{"name": f"cell-{len(calls)}", "bbox": list(bbox)}]

    monkeypatch.setattr(catalog, "fetch_cells", fake)
    r = get("salish-cascades")
    a = steps.ensure_cells(Ctx(region=r, tiny_bbox=A))
    assert steps.ensure_cells(Ctx(region=r, tiny_bbox=A)) == a and len(calls) == 1
    b = steps.ensure_cells(Ctx(region=r, tiny_bbox=B))
    assert len(calls) == 2 and b[0]["bbox"] == B
    assert json.loads(steps.cells_json(Ctx(region=r, tiny_bbox=B)).read_text())[0]["bbox"] == B


def test_land_extract_redone_for_another_bbox(tmp_path, monkeypatch):
    from gisnav.land import osm
    raw = tmp_path / "wa.osm.pbf"
    raw.write_bytes(b"x")
    monkeypatch.setattr(osm, "state_files", lambda region: [raw])
    runs = []

    def fake_run(cmd):
        runs.append(cmd[1])
        out = cmd[cmd.index("-o") + 1]
        from pathlib import Path
        Path(out).write_bytes(b"pbf")

    monkeypatch.setattr(osm, "_run", fake_run)
    osm.extract("salish-cascades", A, tmp_path, tiny=True)
    n = len(runs)
    osm.extract("salish-cascades", A, tmp_path, tiny=True)
    assert len(runs) == n                      # same bbox: cached
    osm.extract("salish-cascades", B, tmp_path, tiny=True)
    assert len(runs) == 2 * n                  # another bbox: clipped again
    assert json.loads((tmp_path / "osm-clip.json").read_text())["bbox"] == B


def test_inland_osm_redone_for_another_bbox(tmp_path, monkeypatch):
    from gisnav.inland import osm
    monkeypatch.setattr(osm, "state_files", lambda region: [tmp_path / "wa.osm.pbf"])
    ex = []

    def fake_extract(ctx, work):
        ex.append(list(ctx.tiny_bbox))
        p = work / "tiny-osm-inland.osm.pbf"
        p.write_bytes(b"x")
        return p

    monkeypatch.setattr(osm, "extract", fake_extract)
    import geopandas as gpd
    from shapely.geometry import Point
    monkeypatch.setattr(osm, "parse", lambda pbf: {"water": gpd.GeoDataFrame({"a": [1]}, geometry=[Point(0, 0)],
                                                                             crs=4326)})
    monkeypatch.setattr(osm, "edition", lambda files: "261127")
    r = get("salish-cascades")
    for bb in (A, A, B):
        out = osm.build(Ctx(region=r, tiny_bbox=bb), tmp_path)
    assert ex == [A, B]
    assert same_bbox(out, B)


def test_full_runs_need_no_stamp(tmp_path):
    p = tmp_path / "osm-land.osm.pbf"
    p.write_bytes(b"x")
    assert pipeline.cache_ok(p, None)


def test_marine_steps_skip_a_box_without_charts(tmp_path, monkeypatch):
    """hoh-pilot (0040 pilot): marine_clip is empty there, marine.prepare writes no tiling.gpkg; the later steps
    write nothing and remove stale outputs instead of failing."""
    from gisnav import marine, paths
    monkeypatch.setattr(paths, "DATA", tmp_path)
    ctx = Ctx(region=get("salish-cascades"), tiny_bbox=B, log=lambda m: None)
    o = marine._out(ctx)
    o["part"].write_text("{}")
    o["pmtiles"].write_bytes(b"old")
    marine.run_tiles(ctx)
    marine.run_manifest(ctx)
    marine.run_depth(ctx)
    assert not o["part"].exists() and not o["pmtiles"].exists()


def test_marine_full_build_without_charts_raises(tmp_path, monkeypatch):
    """Only a tiny box may have no charts; in a full build a missing tiling file is an error (red team, pilot)."""
    import pytest
    from gisnav import marine, paths
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "PACKS", tmp_path / "packs")
    ctx = Ctx(region=get("salish-cascades"), log=lambda m: None)
    with pytest.raises(RuntimeError):
        marine.run_tiles(ctx)


def test_enc_base_path_falls_back_to_local_cell_dir(tmp_path, monkeypatch):
    """cells.json written on another machine (Windows paths) still finds the cells in this machine's data copy."""
    from gisnav import paths
    from gisnav.marine import catalog
    monkeypatch.setattr(paths, "DATA", tmp_path)
    base = catalog.cell_dir() / "US5WA22M" / "ENC_ROOT" / "US5WA22M" / "US5WA22M.000"
    base.parent.mkdir(parents=True)
    base.write_bytes(b"")
    rec = {"name": "US5WA22M", "path": r"C:\Users\x\data\raw\noaa-enc\cells\US5WA22M\ENC_ROOT\US5WA22M\US5WA22M.000"}
    assert catalog.base_path(rec) == base
    assert catalog.base_path({**rec, "path": str(base)}) == base
    assert str(catalog.base_path({"name": "US5XX00M", "path": "/nowhere/US5XX00M.000"})) == "/nowhere/US5XX00M.000"


def test_terrain_workers_env(monkeypatch):
    from gisnav.terrain import tiling
    monkeypatch.setenv("GISNAV_WORKERS", "6")
    assert tiling.default_workers() == 6
    monkeypatch.setenv("GISNAV_WORKERS", "0")
    assert tiling.default_workers() == 1
    monkeypatch.delenv("GISNAV_WORKERS")
    assert tiling.default_workers() >= 1


def test_osmium_exe_runs_on_this_machine():
    """inland.osm calls osmium_exe(); on Linux it must not append .exe (the box build)."""
    import shutil
    import subprocess
    from gisnav.inland import osm
    exe = osm.osmium_exe()
    if shutil.which("osmium") is None and exe == "osmium":
        return                                  # no osmium here (CI without the conda env)
    assert subprocess.run([exe, "--version"], capture_output=True).returncode == 0
