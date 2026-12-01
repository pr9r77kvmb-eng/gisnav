"""Bahamas imagery layers (decisions 0021, 0022, 0024): imagery-s2 z8-14 and imagery-noaa z15-19, packaged from
finished stores with their own source and attribution."""
import json
import sqlite3

import numpy as np
import pytest
import shapely
import shapely.affinity

from gisnav.imagery import bahamas as B
from gisnav.imagery import water as W


def _store(path, tiles, done):
    db = W._store(path)
    t = np.zeros((256, 256, 4), np.uint8)
    t[..., 2], t[..., 3] = 180, 255
    blob = W.encode(t, 90)
    db.executemany("INSERT INTO tiles VALUES (?, ?, ?, ?)", [(z, x, y, blob) for z, x, y in tiles])
    db.executemany("INSERT INTO done VALUES (?, ?, 0, 0, 1.0)", done)
    db.commit()
    db.close()


def _setup(tmp_path, monkeypatch, s2_tiles=((8, 72, 108), (14, 4648, 6924)), noaa_done=((9300, 13850),)):
    blk = shapely.box(*W.T.tile_lonlat_bbox(15, 9300, 13850)).buffer(-1e-4)
    s2blk = shapely.box(*W.T.tile_lonlat_bbox(12, 1162, 1731)).buffer(-1e-4)
    m = {"s2": s2blk, "noaa": blk, "noaa_hi": blk}
    monkeypatch.setattr(B, "masks", lambda *a, **k: m)
    monkeypatch.setattr(B.W, "workdir", lambda r: tmp_path)
    monkeypatch.setattr(B.paths, "pack", lambda r: tmp_path / "pack")
    monkeypatch.setattr(B.paths, "work", lambda r, g: tmp_path)
    plan = {"years": ["2024", "2026"], "made": "2026-11-30T00:00:00", "tiles": {"17RUN": {"scenes": [
        {"date": "2024-03-01"}, {"date": "2026-01-02"}]}}}
    monkeypatch.setattr(B.s2, "plan", lambda *a, **k: plan)
    _store(B.s2_store(), s2_tiles, [(1162, 1731)])
    _store(B.noaa_store(), [(15, 9300, 13850), (19, 9300 * 16, 13850 * 16)], list(noaa_done))
    return m


def test_package_writes_both_layers_with_own_sources(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    res = B.package(log=lambda *_: None)
    lay = {l["id"]: l for l in res["s2"] + res["noaa"] + res["noaa_detail"]}
    assert (lay["imagery-s2"]["minzoom"], lay["imagery-s2"]["maxzoom"]) == (8, 14)
    assert (lay["imagery-noaa"]["minzoom"], lay["imagery-noaa"]["maxzoom"]) == (15, 15)        # store holds z15, z19
    assert (lay["imagery-noaa-detail"]["minzoom"], lay["imagery-noaa-detail"]["maxzoom"]) == (19, 19)
    assert lay["imagery-noaa-detail"]["sources"] == ["noaa-ngs-dorian-2019", "gebco", "geofabrik-osm"]
    assert lay["imagery-s2"]["sources"] == ["sentinel-2", "gebco", "geofabrik-osm"]
    assert lay["imagery-noaa"]["sources"] == ["noaa-ngs-dorian-2019", "gebco", "geofabrik-osm"]
    assert all(l["optional"] for l in lay.values())
    part = json.loads((tmp_path / "manifest-part.json").read_text(encoding="utf-8"))
    assert sorted(s["id"] for s in part["sources"]) == ["noaa-ngs-dorian-2019", "sentinel-2"]
    noaa = next(s for s in part["sources"] if s["id"] == "noaa-ngs-dorian-2019")
    assert "public domain" in noaa["licence"].lower() and noaa["edition_date"] == "2019-09-20"
    from pmtiles.reader import MmapSource, Reader
    for lid, att in (("imagery-s2", "Contains modified Copernicus Sentinel data 2024-2026"),
                     ("imagery-noaa", B.NOAA_ATTRIBUTION), ("imagery-noaa-detail", B.NOAA_ATTRIBUTION)):
        with open(tmp_path / "pack" / "tiles" / f"{lid}.pmtiles", "rb") as f:
            assert Reader(MmapSource(f)).metadata()["attribution"] == att
    assert B.package(log=lambda *_: None) == {"s2": None, "noaa": None, "noaa_detail": None}   # parts are current


def test_package_refuses_incomplete_stores(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, noaa_done=())
    with pytest.raises(RuntimeError, match="not rendered"):
        B.package(log=lambda *_: None)


def test_package_refuses_s2_without_z8_pyramid(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, s2_tiles=((10, 290, 432), (14, 4648, 6924)))
    with pytest.raises(RuntimeError, match="no z8 pyramid"):
        B.package(log=lambda *_: None)


def test_style_fragment_has_both_layers_s2_below():
    from gisnav.style import compose
    st = compose("bahamas", "day", {"imagery-s2", "imagery-noaa", "imagery-noaa-detail"}, groups=["imagery"])
    ids = [l["id"] for l in st["layers"] if l["id"].startswith("imagery")]
    assert ids == ["imagery-s2", "imagery-noaa", "imagery-noaa-detail"]
    assert st["sources"]["imagery-noaa-detail"]["attribution"] == B.NOAA_ATTRIBUTION
    # z15-17 overzooms in P3 above z17 (rather than showing Sentinel-2); the detail source draws z18-19 in P1-P2
    src = st["sources"]
    assert (src["imagery-s2"]["minzoom"], src["imagery-s2"]["maxzoom"]) == (8, 14)
    assert (src["imagery-noaa"]["minzoom"], src["imagery-noaa"]["maxzoom"]) == (15, 17)
    assert (src["imagery-noaa-detail"]["minzoom"], src["imagery-noaa-detail"]["maxzoom"]) == (18, 19)


# ---------------------------------------------------------------- remask: drop only the blocks whose mask changed

def _blk(z, x, y, shrink=1e-5):
    return shapely.box(*W.T.tile_lonlat_bbox(z, x, y)).buffer(-shrink)


def _tiled_store(path, blocks, bz, zs, pyr=()):
    """A store whose blocks (zoom bz) hold every tile of zooms zs inside them, plus pyramid tiles pyr."""
    tiles = list(pyr)
    for x, y in blocks:
        for z in zs:
            k = z - bz
            tiles += [(z, (x << k) + i, (y << k) + j) for i in range(1 << k) for j in range(1 << k)]
    _store(path, tiles, blocks)
    db = sqlite3.connect(path)
    bz_base = max(zs) if pyr else bz
    k = bz_base - bz
    db.executemany("INSERT INTO base VALUES (?, ?, x'00')",
                   [((x << k) + i, (y << k) + j) for x, y in blocks for i in range(1 << k) for j in range(1 << k)])
    db.commit()
    db.close()


def _rows(path, sql):
    db = sqlite3.connect(path)
    r = db.execute(sql).fetchall()
    db.close()
    return r


def test_stale_blocks_only_where_the_mask_changed():
    a, b = _blk(15, 9300, 13850), _blk(15, 9301, 13850)
    old = {"noaa": shapely.union_all([a, b]), "noaa_hi": a}
    new = {"noaa": shapely.union_all([a, b.buffer(-1e-4)]), "noaa_hi": a}
    assert B.stale_blocks(old, new, ("noaa", "noaa_hi"), 15) == {(9301, 13850)}
    # a change of the narrow z18-19 mask alone also stales the block (it is read at another zoom)
    new2 = {"noaa": old["noaa"], "noaa_hi": shapely.union_all([a, b])}
    assert B.stale_blocks(old, new2, ("noaa", "noaa_hi"), 15) == {(9301, 13850)}
    assert B.stale_blocks(old, dict(old), ("noaa", "noaa_hi"), 15) == set()


def test_stale_blocks_ignore_float_noise():
    a = _blk(15, 9300, 13850)
    nudged = shapely.affinity.translate(a, 1e-10, 0)
    assert B.stale_blocks({"s2": a}, {"s2": nudged}, ("s2",), 15) == set()


def test_invalidate_noaa_drops_block_tiles_keeps_others(tmp_path):
    p = tmp_path / "n.sqlite"
    _tiled_store(p, [(9300, 13850), (9301, 13850)], 15, (15, 16, 17))
    n = B.invalidate(p, {(9301, 13850)}, 15, pyramid_below=None, log=lambda *_: None)
    assert n["blocks"] == 1 and n["tiles"] == 1 + 4 + 16
    assert _rows(p, "SELECT x, y FROM done") == [(9300, 13850)]
    assert {r[0] for r in _rows(p, "SELECT x >> (z - 15) FROM tiles")} == {9300}
    assert _rows(p, "SELECT x, y FROM base") == [(9300, 13850)]
    assert B.invalidate(p, {(9301, 13850)}, 15, pyramid_below=None, log=lambda *_: None)["tiles"] == 0   # idempotent


def test_invalidate_s2_drops_whole_pyramid_so_render_rebuilds_it(tmp_path):
    p = tmp_path / "s.sqlite"
    pyr = [(8, 72, 108), (12, 1162, 1731), (12, 1163, 1731), (13, 2324, 3462)]
    _tiled_store(p, [(1162, 1731), (1163, 1731)], 12, (14,), pyr=pyr)
    n = B.invalidate(p, {(1163, 1731)}, 12, pyramid_below=14, log=lambda *_: None)
    assert n["blocks"] == 1 and n["tiles"] == 16 + len(pyr)
    assert _rows(p, "SELECT MIN(z), COUNT(*) FROM tiles") == [(14, 16)]
    assert len(_rows(p, "SELECT * FROM base")) == 16
    missing, ok = W.store_state(p, {(1162, 1731), (1163, 1731)}, 8)
    assert missing == {(1163, 1731)} and not ok
    # nothing stale: the pyramid stays
    q = tmp_path / "s2.sqlite"
    _tiled_store(q, [(1162, 1731)], 12, (14,), pyr=pyr[:1])
    assert B.invalidate(q, set(), 12, pyramid_below=14, log=lambda *_: None) == {"blocks": 0, "tiles": 0}
    assert W.store_state(q, {(1162, 1731)}, 8) == (set(), True)


def test_remask_compares_with_backup_and_invalidates_both_stores(tmp_path, monkeypatch):
    a, b = _blk(15, 9300, 13850), _blk(15, 9301, 13850)
    s = _blk(12, 1162, 1731)
    old = {"s2": s, "noaa": shapely.union_all([a, b]), "noaa_hi": a}
    new = {"s2": s, "noaa": a, "noaa_hi": a}
    monkeypatch.setattr(B.W, "workdir", lambda r: tmp_path)
    B.write_masks(old, B.masks_path())
    monkeypatch.setattr(B, "compute_masks", lambda: new)
    _tiled_store(B.noaa_store(), [(9300, 13850), (9301, 13850)], 15, (15, 16))
    _tiled_store(B.s2_store(), [(1162, 1731)], 12, (14,), pyr=[(8, 72, 108)])
    res = B.remask(dry_run=True, log=lambda *_: None)
    assert res["noaa"] == [(9301, 13850)] and res["s2"] == []
    assert len(_rows(B.noaa_store(), "SELECT * FROM done")) == 2                  # dry run changed nothing
    res = B.remask(log=lambda *_: None)
    assert _rows(B.noaa_store(), "SELECT x, y FROM done") == [(9300, 13850)]
    assert W.store_state(B.s2_store(), {(1162, 1731)}, 8) == (set(), True)       # S2 untouched
    assert B.masks(cache_only=True)["noaa"].equals(new["noaa"].buffer(0)) or \
        abs(B.masks(cache_only=True)["noaa"].area - a.area) < 1e-12
    assert not (tmp_path / "masks-before-remask.gpkg").exists()
    assert len(list(tmp_path.glob("masks-old-*.gpkg"))) == 1
    assert B.remask(log=lambda *_: None)["noaa"] == []                             # second run: nothing changed
