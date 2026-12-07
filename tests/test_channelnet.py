"""Imagery-led channel network pilot (gisnav.channelnet, decision 0055 PROPOSED): synthetic banks only, no pack data.

What must hold: a centre-line follows the trough the surface shows; the strict level is what the raster's cells join
(never more), found by picking a way inside the corridor; the feature reading ignores one odd sample but not a bar;
a published (charted) cell is never read open by the feature; the router plane is a 4-connected chain in the
connectors format.
"""
import numpy as np
import pytest

from gisnav import channelnet as cn


def _bank(h=120, w=200, bank_cm=60, trough_cm=320, half=2.0):
    """A flat bank with a sinuous trough; returns (estimate cm int16, centre row per column)."""
    cols = np.arange(w)
    centre = h / 2 + 18 * np.sin(cols / 30.0)
    rr = np.arange(h)[:, None]
    d = np.abs(rr - centre[None, :])
    est = np.where(d <= half, trough_cm, bank_cm + (trough_cm - bank_cm) * np.exp(-((d - half) / 1.5) ** 2))
    return np.where(d <= half, trough_cm, est).astype(np.int16), centre


def test_centreline_follows_the_trough():
    est, centre = _bank()
    d = cn.surface(est)
    mask, resp = cn.centrelines(d, block=96)                    # blocks smaller than the array: seams must not show
    ch = cn.chains(cn.thin(mask))
    assert ch, "no centre-line traced"
    px = np.concatenate(ch)
    inner = px[(px[:, 1] > 12) & (px[:, 1] < est.shape[1] - 12)]
    assert len(np.unique(inner[:, 1])) > 0.9 * (est.shape[1] - 24), "the trough is not followed along its length"
    assert np.abs(inner[:, 0] - centre[inner[:, 1]]).max() <= 2.0, "the line leaves the trough"
    assert resp[inner[:, 0], inner[:, 1]].min() >= cn.WEAK


def test_flat_bank_and_noise_trace_nothing():
    rng = np.random.default_rng(3)
    est = (200 + rng.integers(-4, 5, size=(150, 150))).astype(np.int16)
    mask, _ = cn.centrelines(cn.surface(est))
    assert not cn.chains(cn.thin(mask))


def test_thin_gives_one_pixel_lines():
    m = np.zeros((30, 60), bool)
    m[13:16, 5:55] = True
    t = cn.thin(m)
    assert t.sum() < 60 and t.sum() > 40
    assert (t.sum(axis=0) <= 1).all()


def test_chains_cut_into_pieces_and_drop_short_lines():
    m = np.zeros((40, 400), bool)
    m[20, 10:390] = True                                        # 380 px: cut into pieces of at most PIECE_PX
    m[5, 10:20] = True                                          # 10 px: under MIN_PX, dropped
    ch = cn.chains(m)
    assert all(len(c) <= cn.PIECE_PX + 1 for c in ch)
    assert sum(len(c) - 1 for c in ch) == 379
    assert all((c[:, 0] == 20).all() for c in ch)
    assert ch[0][-1].tolist() == ch[1][0].tolist() or ch[1][-1].tolist() == ch[0][0].tolist()


def _channel(h=41, w=120, level=25, bank=5):
    dep = np.full((h, w), bank, np.uint8)
    dep[18:23, :] = level
    rc = np.array([[20, c] for c in range(5, w - 5)])
    return dep, rc


def test_strict_level_is_what_the_cells_join():
    dep, rc = _channel()
    assert cn.strict_level(dep, rc, 8) == 25
    dep[18:23, 60] = 12                                         # a bar across the whole channel
    assert cn.strict_level(dep, rc, 8) == 10
    dep[18:23, 60] = 0
    assert cn.strict_level(dep, rc, 8) == 0
    dep[18:23, 60] = cn.NODATA
    assert cn.strict_level(dep, rc, 8) == 0


def test_strict_level_picks_a_way_round_a_patch_on_the_line():
    dep, rc = _channel()
    dep[19:22, 58:62] = 3                                       # a shoal patch on the line; water either side of it
    assert cn.strict_level(dep, rc, 8) == 25
    v = dep[rc[:, 0], rc[:, 1]]
    assert v.min() == 3                                         # the line as drawn crosses it


def test_strict_level_needs_an_edge_not_a_corner():
    dep = np.full((30, 30), 2, np.uint8)
    for i in range(4, 26):
        dep[i, i] = 30                                          # cells that touch only at corners
    rc = np.array([[i, i] for i in range(4, 26)])
    assert cn.strict_level(dep, rc, 4) == 0
    for i in range(4, 25):
        dep[i, i + 1] = 30                                      # the side cell opens each step
    assert cn.strict_level(dep, rc, 4) == 25                    # 30 dm joins at the 25 dm level


def test_strict_level_stays_inside_the_corridor():
    dep, rc = _channel()
    dep[18:23, 60] = 2
    dep[2:4, :] = 40                                            # deep water 16 cells away, outside the corridor
    dep[2:23, 50] = 40
    dep[2:23, 70] = 40
    assert cn.strict_level(dep, rc, 8) == 0
    assert cn.strict_level(dep, rc, 20) == 25


def test_feature_reading_one_odd_sample_no_bar():
    t = np.full(40, 250.0)
    assert cn.feature_dm(t, 30.48) == 21
    t[17] = 40                                                  # one odd sample
    assert cn.feature_dm(t, 30.48) == 21
    t[17:20] = 40                                               # a bar three samples long
    assert cn.feature_dm(t, 30.48) == 0
    assert cn.feature_dm(np.full(40, 250.0), 60.96) == 18       # loose estimates: 2 ft off


def test_levels_and_classes():
    assert cn.need(3) == 10 and cn.need(4) == 13 and cn.need(15) == 46
    assert cn.to_level(9) == 0 and cn.to_level(13) == 13 and cn.to_level(24) == 19 and cn.to_level(99) == 46
    ev = cn.Evidence()
    assert cn.classify(13, 13, ev) == "B"
    assert cn.classify(13, 13, cn.Evidence(owner=True)) == "A"
    assert cn.classify(0, 16, ev) == "C"
    assert cn.classify(0, 0, cn.Evidence(owner=True)) is None   # evidence never opens a piece
    assert cn.Evidence(laser_n=5, laser_d=-0.2).backed() == ["laser"]
    assert cn.Evidence(laser_n=5, laser_d=-0.9).backed() == []  # the laser reads shoaler than the estimate
    assert cn.Evidence(laser_n=2, laser_d=0.5).backed() == []


def _world(dep14, code14, est_cm):
    """Inputs of `tag` for a fine raster and its work-grid estimate."""
    from scipy.ndimage import maximum_filter
    h, w = dep14.shape[0] // 2, dep14.shape[1] // 2
    blk = lambda a: a.reshape(h, 2, w, 2)
    d = np.where(dep14 == cn.NODATA, 0, dep14)
    return {"dep14": dep14, "code14": code14, "dep": blk(d).min(axis=(1, 3)), "code": blk(code14).max(axis=(1, 3)),
            "hard": np.full((h, w), 7, np.uint8), "chan": np.zeros((h, w), bool), "est": est_cm,
            "thal": maximum_filter(est_cm, size=2 * cn.FEAT_REACH + 1), "resp": np.full((h, w), 40, np.uint8),
            "seen": np.full((h, w), 9, np.uint8), "work_m": 17.4, "fine_m": 8.7}


def test_tag_visible_channel_closed_by_one_cell_and_published_figures_win():
    h, w = 60, 160                                              # work grid; fine grid is twice that
    est = np.full((h, w), 40, np.int16)
    est[28:32, :] = 260                                         # a channel the estimate shows at 2.6 m
    dep14 = np.full((2 * h, 2 * w), 1, np.uint8)
    dep14[56:64, :] = 22
    code14 = np.full((2 * h, 2 * w), 7, np.uint8)
    rc = np.array([[30, c] for c in range(20, 140)], np.int32)
    p = cn.tag(rc, _world(dep14, code14, est))
    assert (p.strict_dm, p.cls) == (19, "B") and p.feat_dm >= 19
    dep14[56:64, 160] = 4                                       # one column of satellite cells closes it
    p = cn.tag(rc, _world(dep14, code14, est))
    assert p.strict_dm == 0 and p.feat_dm == 19 and p.cls == "C"
    dep14[:, 160] = 4
    code14[:, 160] = 5                                          # a charted figure right across the corridor
    p = cn.tag(rc, _world(dep14, code14, est))
    assert p.strict_dm == 0 and p.feat_dm == 0 and p.cls is None


def test_plane_is_a_chain_and_merges_connectors(tmp_path):
    rc = np.array([[10 + i, 20 + i] for i in range(200)], np.int32)        # a diagonal line on the work grid
    p = cn.Piece(rc=rc, strict_dm=13, feat_dm=16, cls="A")
    c = cn.Piece(rc=rc + (40, 0), strict_dm=0, feat_dm=10, cls="C")
    dropped = cn.Piece(rc=rc + (80, 0), strict_dm=0, feat_dm=0, cls=None)
    x0, y0 = 586496, 892160
    tiles = cn.plane([p, c, dropped], x0, y0)
    full = {}
    for (tx, ty), t in tiles.items():
        for yy, xx in zip(*np.nonzero(t[0])):
            full[(ty * 256 + int(yy), tx * 256 + int(xx))] = int(t[0, yy, xx])
    assert set(full.values()) == {13}
    cells = sorted(full)
    assert len(cells) >= 2 * (200 // 4) - 2
    for a in cells:                                             # every cell has an edge neighbour: a 4-connected chain
        assert any((a[0] + dr, a[1] + dc) in full for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    feat = sum(int((t[1] > 0).sum()) for t in tiles.values())
    assert feat > len(cells)                                    # the C piece shows in plane 1 only
    assert {int(v) for t in tiles.values() for v in np.unique(t[2])} == {0, 1, 3}
    k = next(iter(tiles))
    base = {k: np.full((256, 256), 10, np.uint8)}
    merged = cn.plane([p, c], x0, y0, base)
    assert merged[k][0].min() == 10 and merged[k][0].max() == 13
    f = tmp_path / "net.pmtiles"
    assert cn.write_pmtiles(merged, f, (-79.3, 24.6, -77.7, 25.9)) > 0
    back = cn.read_plane(f)
    assert set(back) == set(merged) and (back[k] == merged[k][0]).all()


def test_simplify_and_features():
    rc = np.array([[5, c] for c in range(50)] + [[5 + i, 49] for i in range(1, 30)], np.int32)
    s = cn.simplify(rc)
    assert len(s) == 3 and s[1].tolist() == [5, 49]
    f = cn.features([cn.Piece(rc=rc, strict_dm=13, feat_dm=13, cls="B", km=1.3)], 586496, 892160)
    assert f[0]["properties"]["cls"] == "B" and len(f[0]["geometry"]["coordinates"]) == 3
    lon, lat = f[0]["geometry"]["coordinates"][0]
    assert -80 < lon < -77 and 24 < lat < 27


def test_gpu_gives_the_cpu_lines(monkeypatch):
    from gisnav import gpu
    try:
        import cupy as cp
        if cp.cuda.runtime.getDeviceCount() < 1:
            raise RuntimeError
    except Exception:
        pytest.skip("needs CuPy and a CUDA device")
    est, _ = _bank(h=200, w=300)
    d = cn.surface(est)
    monkeypatch.setattr(gpu, "_state", {})
    a, _ = cn.centrelines(d, gpu.ndimage())
    monkeypatch.setenv(gpu.ENV, "1")
    nd = gpu.ndimage()
    assert nd.gpu
    b, _ = cn.centrelines(d, nd)
    assert (a != b).mean() < 1e-3
