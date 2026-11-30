"""End-to-end: the full pipeline on a tiny bbox inside biscayne-bay finishes in a few minutes."""
import os
import subprocess
import sys
import time

import pytest

from gisnav import paths

TINY = "-80.25,25.70,-80.20,25.75"   # Coconut Grove shore: land + bay, inside biscayne-bay


@pytest.mark.slow
def test_tiny_bbox_end_to_end_under_five_minutes():
    t0 = time.time()
    env = {**os.environ, "PYTHONPATH": str(paths.REPO / "src")}
    r = subprocess.run([sys.executable, "-m", "gisnav", "build", "--region", "south-florida", "--layers", "all",
                        f"--bbox={TINY}", "--force"], capture_output=True, text=True, env=env, timeout=600)
    dt = time.time() - t0
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    ran = [line for line in r.stdout.splitlines() if line.startswith("done ")]
    groups = {line.split()[1].split(".")[0] for line in ran}
    assert {"mask", "marine", "terrain", "land", "inland"} <= groups, r.stdout[-2000:]
    assert dt < 300, f"tiny run took {dt:.0f} s"


WATER = "-80.22,25.58,-80.20,25.60"   # central Biscayne Bay: no land_clip, wholly inside the 0-20 ft shallow mask


@pytest.mark.slow
def test_all_water_bbox_skips_terrain():
    """R1: a bbox with no land skips the 3DEP products instead of failing, and the terrain manifest part omits them."""
    import json

    from gisnav.regions import get
    from gisnav.terrain import build as TB
    from gisnav.pipeline import Ctx

    env = {**os.environ, "PYTHONPATH": str(paths.REPO / "src")}
    r = subprocess.run([sys.executable, "-m", "gisnav", "build", "--region", "south-florida", "--layers", "all",
                        f"--bbox={WATER}", "--force"], capture_output=True, text=True, env=env, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    out = r.stdout
    for step in ("terrain.dem", "terrain.hillshade", "terrain.contours", "terrain.terrain_rgb", "terrain.manifest"):
        assert f"done  {step}" in out, out[-2000:]
    assert "no land in the bbox" in out
    ctx = Ctx(region=get("south-florida"), tiny_bbox=[float(v) for v in WATER.split(",")])
    w = TB.wd(ctx)
    assert (w / TB.NO_LAND).exists()
    part = json.loads((w / "manifest-part.json").read_text())
    ids = {layer["id"] for layer in part["layers"]}
    assert not ids & TB.DEM_LAYERS, ids
    assert not list(w.glob("dem_z*.tif"))
