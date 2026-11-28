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
