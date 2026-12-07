"""Band-edge walls on the built Bahamas pack (pg-run #308; owner 2026-12-06: "Fix the 40m, there's a way around").

Pack 0.1.23 had a 1-cell column at 0.1 m along the east edge of ENC US3FL1CH's 0-18 ft depth area (lon -78.1667,
25.37-25.63 N) and a 1-cell row at 0.1 m where that area meets the 18 ft area (25.6347 N), with 4-6 ft of water either
side: the wide-band fill (gisnav.depthconf) burnt the band by cell centre and skipped cells another depth area touches,
so the band's edge cells kept its charted 0 ft floor. Fixed in depthconf.tile_inputs (synthetic cases in
tests/test_depthconf.py); these checks need a pack built after the fix (the first one after 0.1.23)."""
import json

import numpy as np
import pytest

from gisnav import paths
from gisnav import waterroute as W

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
MANIFEST = paths.PACKS / "bahamas" / "manifest.json"
built = pytest.mark.skipif(not (RASTER.exists() and MANIFEST.exists()), reason="Bahamas pack not built")
FIXED_AFTER = (0, 1, 23)          # the last pack built before the fix
NEED4 = W.need(4)
BOX = (-78.30, 25.15, -78.05, 25.75)
COL_LON = -78.16665               # the column's cells (lon -78.166695 to -78.166609)


def _fixed_pack():
    v = json.loads(MANIFEST.read_text(encoding="utf-8"))["pack_version"]
    if tuple(int(x) for x in v.split(".")) <= FIXED_AFTER:
        pytest.skip(f"pack {v} was built before the band-edge fix (pg-run #308): rebuild the Bahamas pack")


def wall_cells(g: np.ndarray, zoc: np.ndarray, need: int) -> np.ndarray:
    """Cells under need (1..need-1) with a chart code (CATZOC 1-6) whose two neighbours across (west / east or north /
    south) are both water of at least need: a 1-cell wall."""
    ok = (g >= need) & (g != W.NODATA)
    c = g[1:-1, 1:-1]
    wall = (c >= 1) & (c < need) & (zoc[1:-1, 1:-1] >= 1) & (zoc[1:-1, 1:-1] <= 6)
    ew = ok[1:-1, :-2] & ok[1:-1, 2:]
    ns = ok[:-2, 1:-1] & ok[2:, 1:-1]
    out = np.zeros(g.shape, bool)
    out[1:-1, 1:-1] = wall & (ew | ns)
    return out


def test_wall_cells_finds_a_column():
    g = np.full((5, 7), 40, np.uint8)
    z = np.full((5, 7), 7, np.uint8)
    g[:, 3], z[:, 3] = 1, 5
    w = wall_cells(g, z, NEED4)
    assert w[1:4, 3].all() and w.sum() == 3
    z[:, 3] = 7                                   # a satellite-estimated shallow is not a chart wall
    assert not wall_cells(g, z, NEED4).any()


def _grids(r, bbox):
    g, gx0, gy0 = W.grid(r, bbox)
    zoc = np.zeros_like(g)
    for ty in range(gy0 // W.TILE, (gy0 + g.shape[0] - 1) // W.TILE + 1):
        for tx in range(gx0 // W.TILE, (gx0 + g.shape[1] - 1) // W.TILE + 1):
            t = r.tile(W.Z_FINE, tx, ty)
            if t is None:
                continue
            y0, x0 = ty * W.TILE - gy0, tx * W.TILE - gx0
            ys, xs = slice(max(y0, 0), min(y0 + W.TILE, g.shape[0])), slice(max(x0, 0), min(x0 + W.TILE, g.shape[1]))
            zoc[ys, xs] = t[1][ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    return g, zoc, gx0, gy0


@pytest.mark.pack
@built
def test_no_band_edge_wall_round_the_us3fl1ch_column():
    _fixed_pack()
    r = W.Raster(RASTER)
    try:
        g, zoc, gx0, gy0 = _grids(r, BOX)
    finally:
        r.close()
    from scipy import ndimage
    lab, n = ndimage.label(wall_cells(g, zoc, NEED4), structure=np.ones((3, 3)))
    sizes = np.bincount(lab.ravel())[1:] if n else np.zeros(0, int)
    assert sizes.max(initial=0) < 10, f"{n} walls, largest {sizes.max(initial=0)} cells"
    # the owner's crossing point (25.40905 N): the column cell reads its neighbours' water
    gx, gy = W.global_cell(COL_LON, 25.40905, W.Z_FINE)
    assert g[gy - gy0, gx - gx0] >= NEED4


@pytest.mark.pack
@built
def test_bimini_andros_town_4ft_no_red_on_the_column():
    pytest.importorskip("playwright.sync_api")
    _fixed_pack()
    from gisnav import routebench as RB
    r = RB.run_legs([((-79.300, 25.722), (-77.782, 24.727))], 4, RASTER, {})[0]
    assert r["found"], r["reason"]
    for p in r["pieces"]:
        if p["shallow"]:
            assert all(abs(lon - COL_LON) > 0.001 for lon, _ in p["coords"]), p["coords"][:3]
