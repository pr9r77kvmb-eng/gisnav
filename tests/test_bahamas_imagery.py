"""Bahamas imagery layers (decisions 0021, 0022, 0024): imagery-s2 z8-14 and imagery-noaa z15-19, packaged from
finished stores with their own source and attribution."""
import json
import sqlite3

import numpy as np
import pytest
import shapely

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
