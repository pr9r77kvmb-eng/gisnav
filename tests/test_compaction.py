"""Pack compaction (decision 0041): region settings, vector tile configs, hidden-tile pruning and WebP re-encode."""
from __future__ import annotations

import io

import numpy as np
import pytest
import yaml
from PIL import Image

from gisnav import bottom, paths
from gisnav.imagery import compaction as C
from gisnav.imagery import tiles as T
from gisnav.imagery import water as W
from gisnav.sdb import layers as S


def _regions() -> dict:
    return yaml.safe_load(paths.REGIONS_YAML.read_text(encoding="utf-8"))["regions"]


def test_only_bahamas_opts_in_so_no_other_region_changes():
    regs = _regions()
    assert "compaction" in regs["bahamas"]["rules"]
    others = [rid for rid, r in regs.items() if rid != "bahamas" and (r.get("rules") or {}).get("compaction")]
    assert others == []
    base = dict(S.TILE_CFG)
    for rid in regs:
        if rid != "bahamas":
            for layer in ("depth-sdb", "depth-sdb-hd", "bottom-hard", "land"):
                assert C.tile_cfg(rid, layer, base) == base
            assert C.settings(rid) == {}


def test_vector_tile_configs_take_the_region_setting_below_max_zoom_only():
    # Bahamas sets no simplification (0041: 8 units is 1 CSS px on 512 px tiles): the products keep the defaults
    assert S.BASE.tile_cfg == {**S.TILE_CFG, "maxzoom": 13} and S.HD.tile_cfg == {**S.TILE_CFG, "maxzoom": 14}
    assert bottom.tile_cfg() == bottom.TILE_CFG
    rules = {"compaction": {"simplification": {"depth-sdb-hd": 8}}}
    cfg = C.tile_cfg("bahamas", "depth-sdb-hd", {**S.TILE_CFG, "maxzoom": 14}, rules=rules)
    assert cfg == {**S.TILE_CFG, "maxzoom": 14, "simplification": 8}
    assert cfg["simplification_maxzoom"] == S.TILE_CFG["simplification_maxzoom"]


def test_tile_cfg_refuses_a_finer_simplification():
    base = dict(S.TILE_CFG)
    with pytest.raises(ValueError, match="only coarsens"):
        C.tile_cfg("x", "depth-sdb", base, rules={"compaction": {"simplification": {"depth-sdb": 2}}})
    assert C.tile_cfg("x", "depth-sdb", base, rules={"compaction": {"simplification": {"depth-sdb": 12.5}}}) ==         {**base, "simplification": 12.5}


def _tile(rgb=(10, 120, 200), alpha_edge=False, noise=0) -> np.ndarray:
    rng = np.random.default_rng(0)
    t = np.zeros((256, 256, 4), np.uint8)
    t[..., :3] = rgb
    if noise:
        t[..., :3] = np.clip(t[..., :3].astype(int) + rng.integers(-noise, noise, (256, 256, 3)), 0, 255)
    t[..., 3] = 255
    if alpha_edge:
        t[:, :40, 3] = 0
    return t


def test_webp_opaque_reads_the_header():
    assert C.webp_opaque(W.encode(_tile(), 90)[:32])
    assert not C.webp_opaque(W.encode(_tile(alpha_edge=True), 90)[:32])
    assert not C.webp_opaque(b"not a webp" * 4)


def _pack(tmp_path, layers: dict) -> "paths.Path":
    for name, tiles in layers.items():
        T.write_pmtiles(tmp_path / "tiles" / f"{name}.pmtiles", tiles, "WEBP", [-78, 25, -77, 26], {"name": name})
    return tmp_path


def _keys(path) -> set:
    from pmtiles.tile import tileid_to_zxy
    a = C.Archive(path)
    k = {tileid_to_zxy(t) for t in a.ids}
    a.close()
    return k


def test_hidden_tiles_are_dropped_once_and_rechecked(tmp_path):
    op, edge, other = W.encode(_tile(noise=20), 90), W.encode(_tile(alpha_edge=True), 90), W.encode(_tile((1, 2, 3)), 90)
    lower = {(15, 0, 0): other, (15, 1, 0): other, (15, 2, 0): W.encode(_tile((9, 9, 9), noise=5), 90),
             (16, 0, 0): other}
    pack = _pack(tmp_path, {"lower": lower, "upper": {(15, 0, 0): op, (15, 1, 0): edge}})
    rules = {"compaction": {"hidden_under": {"lower": ["upper"]}}}
    bk = tmp_path / "bk"
    original = (pack / "tiles" / "lower.pmtiles").read_bytes()
    rep = C.compact_rasters("t", pack, log=lambda *a: None, rules=rules, backups=bk)
    f = pack / "tiles" / "lower.pmtiles"
    assert rep["lower"]["dropped"] == 1
    assert _keys(f) == {(15, 1, 0), (15, 2, 0), (16, 0, 0)}       # only the tile under an opaque one goes
    mark = C.read_mark(f)
    assert mark["dropped"] == [[15, 0, 0]] and mark["hidden_under"] == ["upper"] and mark["webp_quality"] is None
    data = f.read_bytes()
    assert (bk / "lower.pmtiles").read_bytes() == original           # the build's file is kept
    assert C.compact_rasters("t", pack, log=lambda *a: None, rules=rules, backups=bk)["lower"].get("skipped")
    assert f.read_bytes() == data                                     # idempotent
    assert (bk / "lower.pmtiles").read_bytes() == original           # the backup is never the compacted file
    C.verify(pack, {"lower", "upper"})
    with pytest.raises(RuntimeError, match="ships without"):        # the layer that hides them must ship too
        C.verify(pack, {"lower"})
    # untouched tiles keep their bytes (no re-encode without webp_quality)
    a = C.Archive(f)
    from pmtiles.tile import zxy_to_tileid
    assert a.blob(zxy_to_tileid(15, 2, 0)) == lower[(15, 2, 0)]
    a.close()
    # the layer above loses its cover: the next assemble must stop instead of showing a hole
    T.write_pmtiles(pack / "tiles" / "upper.pmtiles", {(15, 1, 0): edge}, "WEBP", [-78, 25, -77, 26], {})
    with pytest.raises(RuntimeError, match="no longer cover"):
        C.verify(pack, {"lower", "upper"})
    assert C.restore("t", pack, log=lambda *a: None, backups=bk) == ["lower"]
    assert f.read_bytes() == original
    C.verify(pack, {"lower", "upper"})


def test_hidden_needs_cover_at_every_higher_zoom(tmp_path):
    """An upper layer reaching z16 must be opaque over all four children too: the lower tile (or its overzoom)
    would show through a missing or transparent child."""
    op, edge = W.encode(_tile(noise=20), 90), W.encode(_tile(alpha_edge=True), 90)
    kids = {(16, 2 * 0 + i, j): op for i in (0, 1) for j in (0, 1)}
    up = {(15, 0, 0): op, **kids, (15, 1, 0): op, (16, 2, 0): op, (16, 3, 0): op, (16, 2, 1): op, (16, 3, 1): edge}
    pack = _pack(tmp_path, {"lower": {(15, 0, 0): op, (15, 1, 0): op}, "upper": up})
    C.compact_rasters("t", pack, log=lambda *a: None, backups=tmp_path / "bk",
                      rules={"compaction": {"hidden_under": {"lower": ["upper"]}}})
    assert _keys(pack / "tiles" / "lower.pmtiles") == {(15, 1, 0)}   # (15,1,0) has a transparent child above it


def test_composite_inputs_keep_their_z15_tiles(tmp_path):
    op = W.encode(_tile(noise=20), 90)
    pack = _pack(tmp_path, {"imagery-orbview3": {(15, 0, 0): op, (16, 0, 0): op},
                            "imagery-noaa": {(15, 0, 0): op, (16, 0, 0): op}})
    rules = {"compaction": {"hidden_under": {"imagery-orbview3": ["imagery-noaa"]}}}
    C.compact_rasters("t", pack, log=lambda *a: None, rules=rules, backups=tmp_path / "bk")
    assert _keys(pack / "tiles" / "imagery-orbview3.pmtiles") == {(15, 0, 0)}   # z16 hidden goes, z15 stays


def test_reencode_happens_once(tmp_path):
    src = {(15, 0, 0): W.encode(_tile(noise=30), 90), (15, 1, 0): W.encode(_tile(alpha_edge=True, noise=30), 90)}
    pack = _pack(tmp_path, {"lay": src})
    rules = {"compaction": {"webp_quality": {"lay": 80}}}
    rep = C.compact_rasters("t", pack, log=lambda *a: None, workers=1, rules=rules, backups=tmp_path / "bk")
    f = pack / "tiles" / "lay.pmtiles"
    assert rep["lay"]["bytes"] < rep["lay"]["bytes_before"] and C.read_mark(f)["webp_quality"] == 80
    a = C.Archive(f)
    from pmtiles.tile import zxy_to_tileid
    edge = np.asarray(Image.open(io.BytesIO(a.blob(zxy_to_tileid(15, 1, 0)))).convert("RGBA"))
    assert C.webp_opaque(a.blob(zxy_to_tileid(15, 0, 0), 32)) and (edge[:, :40, 3] == 0).all()   # alpha kept
    a.close()
    data = f.read_bytes()
    C.compact_rasters("t", pack, log=lambda *a: None, workers=1, rules=rules, backups=tmp_path / "bk")
    assert f.read_bytes() == data
    with pytest.raises(RuntimeError, match="second generation"):
        C.compact_rasters("t", pack, log=lambda *a: None, workers=1, backups=tmp_path / "bk",
                          rules={"compaction": {"webp_quality": {"lay": 70}}})


def test_no_settings_touch_nothing(tmp_path):
    pack = _pack(tmp_path, {"lay": {(15, 0, 0): W.encode(_tile(), 90)}})
    f = pack / "tiles" / "lay.pmtiles"
    data, mtime = f.read_bytes(), f.stat().st_mtime_ns
    assert C.compact_rasters("t", pack, log=lambda *a: None, rules={}, backups=tmp_path / "bk") == {}
    assert not (tmp_path / "bk").exists()
    C.verify(pack, {"lay"})                                           # nothing recorded: passes
    assert f.read_bytes() == data and f.stat().st_mtime_ns == mtime
    lyr = {"id": "lay", "file": "tiles/lay.pmtiles", "kind": "raster", "description": "WebP q90, z15."}
    assert C.describe(lyr, pack) == lyr


def test_describe_reports_what_was_done(tmp_path):
    op = W.encode(_tile(noise=20), 90)
    pack = _pack(tmp_path, {"lower": {(15, 0, 0): op, (15, 1, 0): op}, "upper": {(15, 0, 0): op}})
    C.compact_rasters("t", pack, log=lambda *a: None, workers=1, backups=tmp_path / "bk",
                      rules={"compaction": {"hidden_under": {"lower": ["upper"]}, "webp_quality": {"lower": 88}}})
    d = C.describe({"id": "lower", "file": "tiles/lower.pmtiles", "kind": "raster",
                    "description": "Imagery, WebP q90 with alpha.", "notes": "n"}, pack)
    assert "WebP q90 re-encoded at q88" in d["description"]
    assert "1 tiles hidden under opaque tiles of upper left out" in d["notes"] and "0041" in d["notes"]


def test_hidden_under_matches_the_style_draw_order():
    """The pruning is exact only if every 'upper' layer draws above its 'lower' layer, in the same group and display
    level, fully opaque: check the Bahamas setting against the composed style."""
    from gisnav import style
    hid = C.settings("bahamas")["hidden_under"]
    ids = {i: {"id": i} for i in set(hid) | {u for v in hid.values() for u in v}}
    st = style.compose("Bahamas", "day", ids, center=[-77.0, 25.0], zoom=8)
    order = [lyr["id"] for lyr in st["layers"]]
    by = {lyr["id"]: lyr for lyr in st["layers"]}
    for lower, ups in hid.items():
        for up in ups:
            assert order.index(up) > order.index(lower)
            for k in ("gisnav:group", "gisnav:display", "gisnav:order"):
                assert by[up]["metadata"][k] == by[lower]["metadata"][k]
            assert by[up]["paint"].get("raster-opacity", 1) == 1
