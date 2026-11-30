"""Water imagery build (decision 0017): block rendering with the water mask as alpha, PMTiles part splitting."""
import json
import sqlite3

import numpy as np
import shapely

from gisnav.imagery import tiles as T
from gisnav.imagery import water as W


def test_render_masks_cuts_and_reduces():
    x, y, zmax = 9070, 13970, 17                     # a z15 block in Biscayne Bay; 4x4 z17 tiles
    b = T.tile_bounds_3857(W.BLOCK_Z, x, y)
    west_half = shapely.box(b[0], b[1], (b[0] + b[2]) / 2, b[3])
    arr = np.full((1024, 1024, 4), 200, np.uint8)
    arr[..., 3] = 255
    lv = W.render(arr, x, y, zmax, W.Pieces(west_half))
    assert set(lv) == {15, 16, 17}
    assert len(lv[17]) == 8                          # only the western 2 columns of 4 carry water
    assert all(tx < (x << 2) + 2 for tx, _ in lv[17])
    t15 = lv[15][(x, y)]
    assert t15[:, :120, 3].min() == 255 and t15[:, 136:, 3].max() == 0
    km2 = W.covered_km2(lv[17], 17)
    assert abs(km2 - T.tile_area_km2(15, y) / 2) / km2 < 0.01


def test_partition_by_zoom_band_then_columns():
    sizes = {10: 1, 11: 2, 12: 5, 13: 9}
    cols = {13: {0: 3, 1: 3, 2: 3}}
    parts = W.partition(sizes, cols, limit=8)
    assert parts == [{"zooms": [10, 11, 12], "bytes": 8},
                     {"zooms": [13], "x_range": [0, 1], "bytes": 6}, {"zooms": [13], "x_range": [2, 2], "bytes": 3}]


def test_write_parts_from_store(tmp_path):
    db = sqlite3.connect(tmp_path / "s.sqlite")
    db.execute("CREATE TABLE tiles (z INT, x INT, y INT, data BLOB, PRIMARY KEY (z, x, y))")
    t = np.zeros((256, 256, 4), np.uint8)
    t[..., 2] = 180
    t[..., 3] = 255
    blob = W.encode(t, 90)
    rows = [(15, 9070, 13970, blob), (16, 18140, 27940, blob), (16, 18141, 27940, blob + b"\0")]
    db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)", rows)
    db.commit()
    out = W.write_parts(tmp_path / "s.sqlite", "imagery-water", tmp_path, [-80.3, 25.5, -80.2, 25.6],
                        {"attribution": "test"}, limit=len(blob) * 2 + 10, log=lambda m: None)
    assert [p["id"] for p in out] == ["imagery-water-1", "imagery-water-2"]
    assert out[0]["maxzoom"] == 15 and out[1]["minzoom"] == 16 and out[1]["tiles"] == 2
    from pmtiles.reader import MmapSource, Reader
    with open(tmp_path / "imagery-water-2.pmtiles", "rb") as f:
        r = Reader(MmapSource(f))
        assert r.get(16, 18141, 27940) == blob + b"\0"
        assert json.loads(json.dumps(r.metadata()))["name"] == "imagery-water-2"
