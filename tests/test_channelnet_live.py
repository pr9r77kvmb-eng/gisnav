"""Decision 0055 (pilot live 2026-12-07; amendment 2026-12-07, the owner's word: a routing plane, no overlay): the
imagery-traced channel network shipped with the pack. gisnav.channelnet.ship (connectors plane 1, the pruned pieces;
plane 2, the zones of gisnav.reef; no routing/channelnet.json), the manifest schema entries, and the class C pieces as
channel-review candidates (gisnav.channel_review, decision 0048)."""
import json

import jsonschema
import numpy as np
import pytest

pytest.importorskip("pmtiles")

from gisnav import channel_review as CR  # noqa: E402
from gisnav import channelnet as CN  # noqa: E402
from gisnav import paths  # noqa: E402

T = CN.TILE


def _plane(v, cells):
    t = np.zeros((T, T), np.uint8)
    for r, c in cells:
        t[r, c] = v
    return t


def _feat(cls, strict, feat, coords, **ev):
    p = {"cls": cls, "strict_dm": strict, "feat_dm": feat, "line_dm": 0, "km": 1.234, "trough_cm": 40,
         "backed": ev.pop("backed", []), "laser_n": 0, "laser_d": None, "ais": 0, "seen": 0.5}
    p.update(ev)
    return {"type": "Feature", "properties": p, "geometry": {"type": "LineString", "coordinates": coords}}


def test_merge_keeps_plane_0_and_adds_plane_1_only_where_pieces_run():
    base = {(10, 20): _plane(13, [(1, 1), (2, 2)]), (11, 20): _plane(19, [(5, 5)])}
    own = {(10, 20): _plane(31, [(2, 2), (3, 3)]), (12, 20): _plane(16, [(7, 7)]), (13, 20): _plane(0, [])}
    m = CN.merge_connectors(base, own)
    assert set(m) == {(10, 20), (11, 20), (12, 20)}                  # an empty traced tile adds nothing
    assert m[(11, 20)].shape == (1, T, T) and (m[(11, 20)][0] == base[(11, 20)]).all()
    assert m[(10, 20)].shape == (2, T, T)
    assert (m[(10, 20)][0] == base[(10, 20)]).all() and (m[(10, 20)][1] == own[(10, 20)]).all()
    assert m[(12, 20)].shape == (2, T, T) and not m[(12, 20)][0].any() and m[(12, 20)][1, 7, 7] == 16


def test_connectors_v2_roundtrip_plane_0_reads_as_before(tmp_path):
    base = {(10, 20): _plane(13, [(1, 1)]), (11, 20): _plane(19, [(5, 5)])}
    own = {(10, 20): _plane(31, [(3, 3)])}
    f = tmp_path / "connectors.pmtiles"
    CN.write_connectors_v2(CN.merge_connectors(base, own), f, (-79, 24, -78, 25), CN.LEVELS, "test")
    back = CN.read_tiles(f)
    assert back[(10, 20)].shape == (2, T, T) and back[(11, 20)].shape == (1, T, T)
    p0 = CN.read_plane(f)                                            # what every plane-0 reader sees
    assert (p0[(10, 20)] == base[(10, 20)]).all() and (p0[(11, 20)] == base[(11, 20)]).all()
    from pmtiles.reader import MmapSource, Reader
    with f.open("rb") as fh:
        meta = Reader(MmapSource(fh)).metadata()
    assert meta["format"] == CN.FORMAT_CONNECTORS_V2 and len(meta["planes"]) == 2


def test_overlay_is_slim_and_keeps_class_levels_and_backing():
    feats = [_feat("A", 31, 31, [[-78.1234567, 25.1234567], [-78.12346, 25.12346], [-78.2, 25.2]], backed=["laser", "owner"],
                   laser_n=5, ais=7),
             _feat("C", 0, 16, [[-78.0, 25.0], [-78.01, 25.01]]),
             _feat("B", 13, 13, [[-78.0, 25.0], [-78.000001, 25.000001]])]   # one point after rounding: dropped
    ov = CN.overlay(feats, (-79.3, 24.6, -77.7, 25.9))
    assert ov["gisnav_channelnet"]["format"] == CN.FORMAT_OVERLAY and ov["gisnav_channelnet"]["pilot"] is True
    assert [f["properties"]["c"] for f in ov["features"]] == ["A", "C"]
    a = ov["features"][0]
    assert a["geometry"]["coordinates"] == [[-78.12346, 25.12346], [-78.2, 25.2]]
    assert a["properties"] == {"c": "A", "s": 31, "f": 31, "l": 0, "km": 1.23, "b": "laser,owner", "n": 5, "a": 7}


def _stage(tmp_path, monkeypatch, sha=None):
    """A pack with a routing raster and 0054 connectors, a staged trace in the work area, and gisnav.reef's pruning,
    plane and zones stubbed (they read the real raster and the coral atlas; tests/test_reef.py covers them)."""
    from gisnav import reef
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    monkeypatch.delenv("GISNAV_CHANNELNET", raising=False)
    pack = tmp_path / "pack"
    (pack / "routing").mkdir(parents=True)
    (pack / "routing" / "depth.pmtiles").write_bytes(b"raster bytes")
    (pack / CN.OVERLAY_PATH).write_text("{}")                          # an old pilot overlay: removed by ship
    base = {(10, 20): _plane(13, [(1, 1)])}
    CN.write_connectors_v2({k: v[None] for k, v in base.items()}, pack / "routing" / "connectors.pmtiles",
                           (-79, 24, -78, 25), CN.LEVELS, "0054")
    wd = tmp_path / "data" / "work" / "bahamas" / "channelnet"
    wd.mkdir(parents=True)
    feats = [_feat("A", 31, 31, [[-78, 25], [-78.01, 25.01]]), _feat("B", 16, 16, [[-78.2, 25.2], [-78.21, 25.2]]),
             _feat("C", 0, 16, [[-78, 25], [-78.01, 25.01]])]
    (wd / "channelnet.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    rep = {"bbox": list(CN.PILOT_BBOX), "raster_sha256": sha or CN.sha256(pack / "routing" / "depth.pmtiles"),
           "network": {"classes": {"A": {"pieces": 1, "km": 1.0}, "C": {"pieces": 1, "km": 1.2}}}}
    (wd / "report.json").write_text(json.dumps(rep))
    seen = {}

    def prune(fs, raster, pack_dir, banks, log=print):
        seen["prune"] = [f["properties"]["cls"] for f in fs]
        kept = [f for f in fs if f["properties"]["cls"] == "A"]
        return kept, {"before": {"pieces": len(fs)}, "after": {"pieces": len(kept)}}
    monkeypatch.setattr(reef, "prune", prune)
    monkeypatch.setattr(reef, "bank_polygons", lambda region: [])
    monkeypatch.setattr(reef, "plane_of", lambda kept: {(10, 20): _plane(31, [(3, 3)]), (12, 20): _plane(31, [(7, 7)])})
    monkeypatch.setattr(reef, "zones", lambda region, raster, log=print: (
        {(10, 20): _plane(reef.ZONE_OUT, [(4, 4)]), (13, 20): _plane(reef.ZONE_BANK, [(9, 9)])}, {"areas": []}))
    conn = {"file": "routing/connectors.pmtiles", "format": "gisnav-connectors-v1", "zoom": 11,
            "levels_dm": list(CN.LEVELS), "bbox": [-79, 24, -78, 25], "note": "0054"}
    return pack, conn, seen


def _routing_schema():
    full = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    return {**full["properties"]["routing"], "$defs": full["$defs"]}


def test_ship_writes_planes_1_and_2_and_no_overlay(tmp_path, monkeypatch):
    pack, conn, seen = _stage(tmp_path, monkeypatch)
    r = CN.ship("bahamas", pack, conn, log=lambda *_: None)
    assert seen["prune"] == ["A", "B", "C"]                             # every traced piece goes to the pruning
    assert not (pack / CN.OVERLAY_PATH).exists() and r["overlay"] is None
    t = CN.read_tiles(pack / "routing" / "connectors.pmtiles")
    assert t[(10, 20)].shape == (3, T, T) and t[(10, 20)][0, 1, 1] == 13 and t[(10, 20)][1, 3, 3] == 31
    assert t[(10, 20)][2, 4, 4] == 1                                    # zone plane
    assert t[(12, 20)].shape == (2, T, T) and t[(12, 20)][1, 7, 7] == 31   # pieces, no zone: two planes
    assert t[(13, 20)].shape == (3, T, T) and not t[(13, 20)][:2].any() and t[(13, 20)][2, 9, 9] == 2
    c = r["connectors"]
    assert c["format"] == CN.FORMAT_CONNECTORS_V3 and c["channel_plane"] == 1 and c["zone_plane"] == 2
    assert "pilot_plane" not in c and c["network"]["after"]["pieces"] == 1
    jsonschema.validate({"connectors": c}, _routing_schema())
    from pmtiles.reader import MmapSource, Reader
    with (pack / "routing" / "connectors.pmtiles").open("rb") as fh:
        meta = Reader(MmapSource(fh)).metadata()
    assert meta["format"] == CN.FORMAT_CONNECTORS_V3 and len(meta["planes"]) == 3


def test_ship_without_connectors_ships_nothing_and_removes_the_overlay(tmp_path, monkeypatch):
    pack, _, _ = _stage(tmp_path, monkeypatch)
    before = (pack / "routing" / "connectors.pmtiles").read_bytes()
    assert CN.ship("bahamas", pack, None, log=lambda *_: None) is None
    assert not (pack / CN.OVERLAY_PATH).exists()
    assert (pack / "routing" / "connectors.pmtiles").read_bytes() == before


def test_ship_off_and_other_regions_ship_nothing(tmp_path, monkeypatch):
    pack, conn, _ = _stage(tmp_path, monkeypatch)
    staged = (pack / "routing" / "connectors.pmtiles").read_bytes()
    monkeypatch.setenv("GISNAV_CHANNELNET", "off")
    assert CN.ship("bahamas", pack, conn, log=lambda *_: None) is None
    assert not (pack / CN.OVERLAY_PATH).exists()
    assert (pack / "routing" / "connectors.pmtiles").read_bytes() == staged
    monkeypatch.delenv("GISNAV_CHANNELNET")
    assert CN.ship("salish-cascades", pack, conn, log=lambda *_: None) is None


def test_ship_of_another_raster_fails_loudly_without_retrace(tmp_path, monkeypatch):
    pack, conn, _ = _stage(tmp_path, monkeypatch, sha="0" * 64)
    with pytest.raises(CN.ChannelnetError, match="traced from raster 000000000000"):
        CN.ship("bahamas", pack, conn, log=lambda *_: None, retrace=False)
    assert not (pack / CN.OVERLAY_PATH).exists()


def test_ship_retraces_on_the_packs_raster(tmp_path, monkeypatch):
    pack, conn, _ = _stage(tmp_path, monkeypatch, sha="0" * 64)
    seen = {}

    def fake_pilot(region, bbox, out_dir, log=print, raster=None):
        seen.update(region=region, bbox=bbox, raster=raster)
        rep = json.loads((out_dir / "report.json").read_text())
        rep["raster_sha256"] = CN.sha256(raster)
        return rep
    monkeypatch.setattr(CN, "pilot", fake_pilot)
    r = CN.ship("bahamas", pack, conn, log=lambda *_: None)
    assert seen["raster"] == pack / "routing" / "depth.pmtiles" and seen["bbox"] == CN.PILOT_BBOX
    assert r["connectors"]["format"] == CN.FORMAT_CONNECTORS_V3


def test_schema_accepts_v1_connectors_alone():
    jsonschema.validate({"connectors": {"file": "routing/connectors.pmtiles", "format": "gisnav-connectors-v1", "zoom": 11,
                                        "levels_dm": [10], "bbox": [-79, 24, -78, 25], "note": "x"}}, _routing_schema())
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"channelnet": {"file": "routing/other.json", "format": CN.FORMAT_OVERLAY, "pilot": True}},
                            _routing_schema())


def test_imagery_candidates_are_the_class_c_pieces(tmp_path):
    src = tmp_path / "channelnet.geojson"
    src.write_text(json.dumps({"type": "FeatureCollection", "features": [
        _feat("C", 0, 16, [[-77.79, 24.73], [-77.80, 24.74], [-77.81, 24.74]], laser_n=4, laser_d=0.7),
        _feat("B", 13, 13, [[-78.0, 25.0], [-78.01, 25.01]]),
        _feat("C", 0, 10, [[-78.0, 25.0], [-78.001, 25.001]], km=0.1)]}))    # under IMAGERY_MIN_KM
    out = CR.imagery_candidates(src)
    assert len(out) == 1
    p = out[0]["properties"]
    assert out[0]["id"].startswith("ic-") and p["source"] == "imagery-trace" and p["confidence"] == "low"
    assert p["area"] == "imagery-channels" and p["kind"] == "channel" and p["feat_ft"] == 5
    assert "does not use it" in p["reason"] and "4 ICESat-2" in p["reason"]
    assert CR.imagery_candidates(src)[0]["id"] == out[0]["id"]                       # stable between builds
    assert CR.area_of(-77.79, 24.73) == "andros-nicholls"                           # never the explicit area
    assert CR.area_of(-79.0, 24.65) == "other"


def test_viewer_candidates_hold_the_imagery_channels():
    """The committed copy the review page reads carries the class C pieces (0055 owner question 2 default)."""
    fc = json.loads(CR.VIEWER_FILE.read_text(encoding="utf-8"))
    ic = [f for f in fc["features"] if f["properties"]["source"] == "imagery-trace"]
    assert ic and all(f["properties"]["area"] == "imagery-channels" for f in ic)
    assert "imagery-channels" in {a["id"] for a in fc["gisnav_review"]["areas"]}
    assert {f["properties"]["source"] for f in fc["features"]} >= {"router", "research", "imagery-trace"}


def test_viewer_has_no_channel_switch():
    """Owner, 2026-12-07: "remove the option to display channels"."""
    v = paths.REPO / "src" / "gisnav" / "viewer"
    html = (v / "index.html").read_text(encoding="utf-8")
    assert 'id="channelnet"' not in html and "Channels traced from imagery" not in html
    assert "channelnet.js" not in (v / "sw.js").read_text(encoding="utf-8") and not (v / "channelnet.js").exists()
    assert "channelnet" not in (v / "app.js").read_text(encoding="utf-8")
