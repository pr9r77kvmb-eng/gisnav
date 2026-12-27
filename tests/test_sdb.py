"""Satellite-derived depths (decision 0032): numerics of the model inputs, the ATL24 reduction, the layer builder and
the routing codes. No network; the validation of the depths themselves is model.fit against ICESat-2 (fit-report)."""
import json

import numpy as np
import pandas as pd
import pytest

from gisnav import style, waterroute
from gisnav.sdb import atl24, grid, layers, model, refl
from gisnav.sdb import style as sdb_style


def test_water_test_keeps_dark_deep_water_and_drops_land():
    #            deep sea, bright sand 1 m, mangrove, surf / dry sand, no data
    G = np.array([150, 2700, 600, 3000, 0], np.float32)
    N = np.array([90, 150, 2500, 2800, 0], np.float32)
    assert model.water(G, N).tolist() == [True, True, False, False, False]


def test_features_floor_and_nir_subtraction():
    f = model.features([1000, 100], [800, 100], [300, 100], [100, 100])
    assert f.shape == (2, 3)
    assert np.allclose(f[0], np.log([900, 700, 200]))
    assert np.allclose(f[1], np.log(model.FLOOR))            # band equal to the NIR: floored, not -inf


def test_verdict_uses_the_criteria_set_before_the_run():
    ok = {"1-10": {"mae": 0.3, "p90": 1.0, "bias": 0.1, "n": 500}, "danger": 0.005}
    assert model.verdict(ok) == "pass"
    assert model.verdict({**ok, "1-10": {**ok["1-10"], "mae": 0.55}}) == "near"
    assert model.verdict({**ok, "1-10": {**ok["1-10"], "p90": 1.9}}) == "fail"
    assert model.verdict({**ok, "1-10": {**ok["1-10"], "bias": -0.35}}) == "near"
    assert model.verdict({**ok, "danger": 0.03}) == "fail"   # shoal water called deep: no near-miss allowance
    assert model.verdict({"1-10": None, "danger": None}) == "no-data"
    assert model.verdict({**ok, "1-10": {**ok["1-10"], "n": model.MIN_EVAL - 1}}) == "no-data"   # too few samples
    assert model.verdict(ok, tracks=1) == "no-data"          # one track cannot be checked against another
    assert model.PASS == {"mae": 0.50, "p90": 1.50, "bias": 0.30, "danger": 0.02}


def test_metrics_danger_rate():
    y = np.array([1.0] * 50 + [6.0] * 50)
    pred = y.copy()
    pred[:5] = 7.0                                           # 5 of 50 shoal samples predicted deeper than 5 m
    m = model.metrics(pred, y)
    assert m["danger"] == pytest.approx(0.1) and m["n_shoal"] == 50
    assert m["1-10"]["n"] == 100 and m["1-10"]["mae"] == 0.0


def test_atl24_reduce_bins_bathymetry_photons_only():
    lat0 = 24.5
    n = 40
    df = pd.DataFrame({
        "delta_time": np.arange(n, dtype=float), "lon_ph": -76.7, "lat_ph": lat0 + np.arange(n) * 1e-6,   # 0.11 m apart
        "ortho_h": [-5.0] * 20 + [0.3] * 10 + [-9.0] * 10, "ellipse_h": 0.0, "surface_h": 0.4,
        "sigma_thu": 7.0, "sigma_tvu": 0.2, "class_ph": [40] * 20 + [41] * 10 + [40] * 10,
        "confidence": [0.9] * 20 + [0.9] * 10 + [0.2] * 10, "track_id": 1, "beam": "gt1l", "file_name": "x.h5"})
    a = atl24.reduce(df)
    assert len(a) == 1 and a.n.iloc[0] == 20                  # sea surface and low-confidence photons are out
    assert a.ortho_h.iloc[0] == -5.0 and a.surface_h.iloc[0] == 0.4
    assert atl24.reduce(df[df.class_ph == 41]) is None


def test_atl24_date_order_spreads_passes():
    assert atl24.order(["2019", "2020", "2021", "2022", "2023"]) == ["2023", "2019", "2022", "2020", "2021"]


def test_reflectance_median_clear_scenes_then_fallback():
    st = np.full((3, 4, 1, 3), np.nan, np.float32)
    st[:, :, 0, 0] = [[100] * 4, [200] * 4, [900] * 4]        # third scene cloudy
    st[:, :, 0, 1] = [[100] * 4, [300] * 4, [500] * 4]        # every scene flagged: median of all
    scl = np.array([[[6, 9, 0]], [[6, 9, 0]], [[9, 8, 0]]], np.uint8)
    out, n = refl.median(st, scl)
    assert out[:, 0, 0].tolist() == [150] * 4 and n[0, 0] == 2
    assert out[:, 0, 1].tolist() == [300] * 4 and n[0, 1] == 3
    assert out[:, 0, 2].tolist() == [0] * 4 and n[0, 2] == 0    # no data


def test_route_values_are_the_estimate_less_the_open_margin():
    """Decision 0050: routing value = dm of (estimate - SAT_OPEN_MARGIN_FT) rounded down; a cell opens at slider D only
    if estimate - 1.0 ft >= D, and opens once the estimate clears that by 1 dm (the safe-side rounding)."""
    assert layers.SAT_OPEN_MARGIN_FT == 1.0 and layers.SAT_FLAG_MARGIN_FT == 1.5
    d = np.array([grid.NODATA, 0, 10, 31, 100, 1500], np.int16)   # cm
    v = layers.route_values(d)
    assert v[0] == 255 and v[1] == 0                         # no data, not water (blocked)
    assert v[2] == 1 and v[3] == 1                           # under the margin: water that never passes
    assert v[4] == 6                                         # 100 cm = 3.28 ft, less 1 ft = 2.28 ft = 6.95 dm -> 6
    assert v[5] == waterroute.enc_ft(float(layers.ROUTE_CAP_FT))
    est = np.arange(1, grid.CAP_CM + 1, dtype=np.int16)
    rv = layers.route_values(est).astype(int)
    for ft in range(1, 17):                                  # every slider value
        op = rv >= waterroute.need(ft)
        assert (est[op] / 30.48 - layers.SAT_OPEN_MARGIN_FT >= ft - 1e-9).all()          # never opens too deep
        assert op[est >= (ft + layers.SAT_OPEN_MARGIN_FT) * 30.48 + 10].all()             # opens 1 dm past it
    # no whole-feet rounding: one more cm can open a cell the old coding held a whole foot down
    assert layers.route_values(np.array([int((4 + 1) * 30.48) + 10], np.int16))[0] >= waterroute.need(4)


def test_routing_reads_the_estimate_where_band_3_is_routable():
    """Decision 0050: the estimate (band 1) is routed only where band 3 (the 10th-percentile model) has a value:
    outside the training range, one scene and failed-gate tiles stay unrouted."""
    est = np.array([300, 300, 0, grid.NODATA], np.int16)
    q = np.array([200, grid.NODATA, 0, grid.NODATA], np.int16)
    assert layers.routable(est, q).tolist() == [300, grid.NODATA, 0, grid.NODATA]


def test_spots_take_the_shoalest_pixel_and_coarse_lattices_win():
    d = np.full((layers.N, layers.N), 900, np.int16)
    d[10, 10] = 120                                          # one shoal in the first coarse cell
    d[:, 2048:] = grid.NODATA                                # right half: no data
    b = layers.block_bounds(146, 219)
    sp = layers.spots(d, b)
    by_mz = {}
    for x, y, cm, mz in sp:
        by_mz.setdefault(mz, []).append(cm)
    assert sorted(by_mz) == [mz for _, mz in layers.SPOT_LATTICE]
    assert len(by_mz[10]) == (layers.N // 256) * (layers.N // 512)       # half the block has water
    assert by_mz[10].count(120) == 1 and all(120 not in v for k, v in by_mz.items() if k != 10)
    res = (b[2] - b[0]) / layers.N
    x, y = next((x, y) for x, y, cm, mz in sp if cm == 120)
    assert x == pytest.approx(b[0] + 10.5 * res) and y == pytest.approx(b[3] - 10.5 * res)


def test_block_vectors_bands_and_contours_on_a_ramp():
    # depth grows eastwards from 0 to 40 ft; a not-water strip on the west edge; no data in the south half
    cols = np.linspace(0, 40 * 30.48, layers.N)
    d = np.tile(cols, (layers.N, 1)).astype(np.int16)
    d[:, :40] = 0
    d[layers.N // 2:, :] = grid.NODATA
    v = layers.block_vectors(d, layers.block_bounds(146, 219))
    a = v["sdb_area"]
    assert sorted(set(zip(a.drval1_ft, a.drval2_ft))) == [(-1.0, 0.0), (0.0, 3.0), (3.0, 6.0), (6.0, 12.0),
                                                           (12.0, 30.0), (30.0, 999.0)]
    assert a.is_valid.all() and (a.geom_type == "Polygon").all()
    b = a.total_bounds
    assert -77.4 < b[0] < b[2] < -76.6 and 24.5 < b[1] < b[3] < 25.2      # lon/lat, north half of the block only
    # bands lie west to east in depth order
    cx = a.assign(cx=a.geometry.centroid.x).groupby("drval1_ft").cx.mean()
    assert list(cx.sort_values().index) == sorted(cx.index)
    c = v["sdb_contour"]
    assert sorted(c.depth_ft.unique()) == layers.CONTOURS_FT
    assert (c.depth_m == (c.depth_ft * 0.3048).round(1)).all()
    s = v["sdb_spot"]
    assert (s.depth_ft >= 0).all() and s.depth_ft.max() <= 40 and set(s.mz) <= {mz for _, mz in layers.SPOT_LATTICE}


def test_z0_interpolates_between_stations():
    st = [(-77.0, 25.0, 0.40), (-76.0, 25.0, 0.50), (-70.0, 20.0, 0.90)]
    assert grid.z0_at(-77.0, 25.0, st) == pytest.approx(0.40, abs=1e-3)
    assert 0.44 < grid.z0_at(-76.5, 25.0, st) < 0.46
    assert grid.z0_at(-76.5, 25.0, []) == grid.Z0_DEFAULT_M


def test_style_fragment_is_generated_and_composes():
    assert json.loads(sdb_style.FRAGMENT.read_text(encoding="utf-8")) == sdb_style.fragment()
    st = style.compose("t", "day", {"depth-sdb": {"vector_layers": ["sdb_area", "sdb_contour", "sdb_spot"]},
                                    "coast": {}, "marine": {}})
    ids = [l["id"] for l in st["layers"]]
    assert {"sdb-area", "sdb-contour", "sdb-contour-label", "sdb-spot"} <= set(ids)
    # fills: above the coast tint and the chart's depth areas, under chart land and dredged areas
    assert ids.index("coast-water") < ids.index("marine-depare") < ids.index("sdb-area") < ids.index("marine-drgare")
    assert ids.index("sdb-area") < ids.index("coast-land")
    boating = next(p for p in st["metadata"]["gisnav:presets"] if p["id"] == "boating")
    assert "Satellite depths" in boating["groups"]
    # a pack without the layer composes without it
    assert not any(i.startswith("sdb-") for i in [l["id"] for l in style.compose("t", "day", {"coast": {}})["layers"]])


def test_pipeline_step_runs_for_the_sdb_regions_only():
    from gisnav import pipeline
    from gisnav.regions import get
    steps = [s for s in pipeline.load_steps(pipeline.ALL) if s.name == "sdb.layers"]
    assert len(steps) == 1
    assert steps[0].applies(get("bahamas")) and steps[0].applies(get("south-florida"))     # 0052: both packs
    assert not steps[0].applies(get("salish-cascades"))
    assert not steps[0].applies(get("sierra-tahoe"))         # enable_groups does not switch an exact step on
    names = [s.name for s in pipeline.load_steps(pipeline.ALL)]
    assert names.index("marine.depth") < names.index("sdb.layers") < names.index("assemble.pack")


def test_metrics_report_one_sided_shoal_errors():
    y = np.array([1.0] * 100 + [6.0] * 100)
    pred = y.copy()
    pred[:10] += 0.7                                         # 10 % of the shoal samples shown 0.7 m too deep
    pred[10:14] += 1.2
    m = model.metrics(pred, y)
    assert m["shoal_over_0.5"] == pytest.approx(0.14) and m["shoal_over_1.0"] == pytest.approx(0.04)
    assert m["1-10"]["mae"] == 0.0 and m["1-10"]["mean_abs"] > 0     # the median hides what the mean shows


def test_route_gate_counts_false_opens_per_threshold():
    rng = np.random.default_rng(1)
    y = rng.uniform(0.5, 6, 6000)
    track = np.repeat([1, 2, 3], 2000)
    q = y - 0.2                                              # always a little under the truth: nothing opens falsely
    g = model.route_gate(q, y, track)
    assert g["ok"] and all(v == 0 for v in g["false_open"].values()) and g["under_share"] == 1.0
    bad = q.copy()
    k = (y > 1.0) & (y < 1.6)
    bad[k] = 2.6                                             # water 1-1.6 m deep coded 2.6 m
    g = model.route_gate(bad, y, track)
    assert not g["ok"] and g["false_open"]["2.5"] > model.ROUTE_FALSE_OPEN
    assert not model.route_gate(q, y, np.ones_like(track))["ok"]          # shoal samples from one track only
    assert not model.route_gate(q[:200], y[:200], track[:200])["ok"]      # too few shoal samples


def test_quantile_model_sits_under_the_median_and_range_flags_unseen_pixels():
    rng = np.random.default_rng(0)
    n = 6000
    depth = rng.uniform(0.5, 12, n)
    G = 3000 * np.exp(-0.25 * depth) + 100
    g = pd.DataFrame({"B": 2500 * np.exp(-0.12 * depth) + 100, "G": G, "R": 2500 * np.exp(-0.7 * depth) + 100,
                      "N": 100.0, "y": depth + rng.normal(0, 0.5, n)})
    med, low = model.train(g), model.train(g, model.Q_ROUTE)
    pm, pq = model.predict(med, g), model.predict(low, g)
    assert np.median(np.abs(pm - depth)) < 0.3
    assert 0.80 < np.mean(pq <= g.y.values) < 0.97           # about 9 in 10 true depths are at least the routing depth
    assert np.mean(pq < pm) > 0.9
    f = model.features(g.B.values, g.G.values, g.R.values, g.N.values)
    rng_ = model.feature_range(g)
    assert model.in_range(f, rng_).mean() > 0.97
    dark = model.features([105.0], [104.0], [103.0], [100.0])           # darker than anything in the training set
    assert not model.in_range(dark, rng_)[0]
    up = f.copy()
    up[:, 1] += 0.05                                         # brighter green must never read deeper
    assert (med.predict(up) <= med.predict(f) + 1e-6).all() and (low.predict(up) <= low.predict(f) + 1e-6).all()


def test_bands_are_shoal_biased_and_small_shoals_survive():
    d = np.full((layers.N, layers.N), 20 * 30.48, np.int16).astype(np.int16)    # 20 ft everywhere
    d[1000:1002, 1000:1002] = 60                             # a 2 x 2 px shoal, 2 ft
    d[3000:3002, 3000:3002] = 1400                           # a 2 x 2 px hole, 46 ft
    a = layers.block_vectors(d, layers.block_bounds(146, 219))["sdb_area"]
    assert (a.drval1_ft < 3).any(), "the small shoal must keep its own band polygon"
    assert not (a.drval1_ft >= 30).any(), "a small deep patch is smoothed away or dropped"


# ---- 10 m product (owner request of 2026-12-01)

def test_10m_run_files_and_paths_sit_beside_the_20m_ones():
    assert model.run_file("fit-report.json").name == "fit-report.json"
    assert model.run_file("fit-report.json", 10).name == "fit-report-10m.json"
    assert model.run_file("heldout.csv.gz", 10).name == "heldout-10m.csv.gz"
    assert refl.tile_path("17RQH").parent.name == "refl" and refl.tile_path("17RQH", 10).parent.name == "refl10"
    assert grid.tile_path("17RQH").parent.name == "depth" and grid.tile_path("17RQH", 10).parent.name == "depth10"
    assert len(set(refl.P10M)) == 14                       # Bimini at 20 m only since 0059 (owner 2026-12-25)


def test_scl_is_repeated_onto_the_10m_grid():
    a = np.array([[4, 6], [9, 8]], np.uint8)
    out = refl.scl_to_10m(a, 3, 4)                           # a 3 x 4 window at the tile edge
    assert out.tolist() == [[4, 4, 6, 6], [4, 4, 6, 6], [9, 9, 8, 8]]


def test_10m_raster_replaces_the_20m_one_only_when_no_worse():
    assert grid.use_hd("pass", "pass") and grid.use_hd("pass", "near") and grid.use_hd("pass", "fail")
    assert grid.use_hd("near", "near") and grid.use_hd("near", "fail") and grid.use_hd("pass", None)
    assert not grid.use_hd("near", "pass")                   # the 20 m raster passed: it stays
    assert not grid.use_hd("fail", "fail") and not grid.use_hd("no-data", "pass") and not grid.use_hd("fail", None)


def test_shoalest_and_base_cut_under_hd():
    nd = grid.NODATA
    cur = np.array([nd, 500, 300, 0, nd], np.int16)
    layers.shoalest(cur, np.array([400, 200, 900, 700, nd], np.int16))
    assert cur.tolist() == [400, 200, 300, 0, nd]            # not water (0) is the shoalest of all
    d = np.full((40, 40), 600, np.int16)
    cover = np.zeros((40, 40), bool)
    cover[10:30, :] = True                                   # HD covers a band that runs off both sides of the block
    out = layers.cut_base(d, cover)
    assert (out[:10] == 600).all() and (out[30:] == 600).all()
    assert (out[10:10 + layers.RIM_PX] == 600).all() and (out[30 - layers.RIM_PX:30] == 600).all()   # the rim stays
    assert (out[10 + layers.RIM_PX:30 - layers.RIM_PX] == nd).all()                                  # block edge: no rim


def test_hd_product_has_a_contour_every_foot_and_a_z14_lattice():
    hd = layers.HD
    assert hd.n == layers.N and hd.z_res == 14 and hd.tile_cfg["maxzoom"] == 14 and layers.BASE.tile_cfg["maxzoom"] == 13
    assert all(hd.n % cell == 0 for cell, _ in hd.lattice) and [mz for _, mz in hd.lattice] == [10, 11, 12, 13, 14]
    # same ground size per zoom as the base lattice (HD pixels are half as wide)
    assert [c for c, _ in hd.lattice[:4]] == [2 * c for c, _ in layers.SPOT_LATTICE]
    cols = np.linspace(0, 14 * 30.48, hd.n)                  # depth grows eastwards from 0 to 14 ft
    d = np.tile(cols, (hd.n, 1)).astype(np.int16)
    d[hd.n // 2:, :] = grid.NODATA
    v = layers.block_vectors(d, layers.block_bounds(292, 438, hd.z_block), hd)
    c = v["sdb_contour"]
    assert sorted(c.depth_ft.unique()) == list(range(1, 13))
    assert set(c.mz[c.depth_ft.isin(layers.CONTOURS_FT)]) == {11} and set(c.mz[~c.depth_ft.isin(layers.CONTOURS_FT)]) == {14}
    assert set(v["sdb_spot"].mz) == {10, 11, 12, 13, 14}
    assert "mz" not in layers.block_vectors(d, layers.block_bounds(146, 219))["sdb_contour"].columns   # base: unchanged


def test_style_draws_hd_above_base_with_lighter_foot_contours():
    st = style.compose("t", "day", {"depth-sdb": {}, "depth-sdb-hd": {}, "coast": {}, "marine": {}})
    ids = [l["id"] for l in st["layers"]]
    assert ids.index("sdb-area") < ids.index("sdb-hd-area") < ids.index("coast-land")
    hd = next(l for l in st["layers"] if l["id"] == "sdb-hd-contour")
    assert hd["source"] == "depth-sdb-hd" and hd["paint"]["line-opacity"][0] == "case"
    only_base = [l["id"] for l in style.compose("t", "day", {"depth-sdb": {}, "coast": {}})["layers"]]
    assert "sdb-area" in only_base and not any(i.startswith("sdb-hd-") for i in only_base)


def test_unique_features_give_the_same_numbers_as_every_pixel():
    rng = np.random.default_rng(3)
    n = 20000
    B, G, R = (rng.integers(1, 4000, n).astype(np.uint16) for _ in range(3))
    N = rng.integers(1, 600, n).astype(np.uint16)
    B[:50], G[:50], R[:50], N[:50] = 133, 24, 1, 1          # dark deep water: every band at the floor or near it
    f, inv = grid.unique_features(B, G, R, N)
    assert len(f) < n and np.array_equal(f[inv], model.features(B, G, R, N))


# ---------------------------------------------------------------- overview figures under z10 (owner, 2026-12-27)

def test_overview_figures_are_the_shoalest_pixel_of_their_cell_and_stay_on_zooming_in():
    from gisnav.sdb import overview as O
    d = np.full((1024, 1024), 900, np.int16)
    d[700, 300] = 120
    d[:, 512:] = grid.NODATA                                   # half the block without data, a drying strip on the west edge
    d[:, :4] = 0
    cells = [(i, j, v, float(c), -float(r), w) for i, j, v, r, c, w in O.shoalest_cells(d, O.SUB)]
    assert sum(w for *_, w in cells) == int((d > 0).sum())
    out = O.thin(cells, [(1024, 7, 0.25), (512, 8, 0.25), (256, 9, 0.5)])
    assert [(x, y, v) for x, y, v, mz in out if mz == 7] == [(300.0, -700.0, 120)]
    at = {z: [(x, y, v) for x, y, v, mz in out if mz <= z] for z in (7, 8, 9)}
    assert len(at[8]) == 2 and len(at[9]) == 8 and set(at[7]) < set(at[8]) < set(at[9])
    for cell, z in ((512, 8), (256, 9)):                       # never deeper than any pixel of the cell it stands for
        for x, y, v in at[z]:
            i, j = int(-y) // cell * cell, int(x) // cell * cell
            q = d[i:i + cell, j:j + cell]
            assert v == q[q > 0].min() == d[int(-y), int(x)]
    one = lambda w: [mz for *_, mz in O.thin([(0, 0, 50, 1.0, -1.0, w)])]                   # noqa: E731
    assert one(256 * 256 / 2) == [8] and one(256 * 256 / 2 - 1) == [] and one(512 * 512 / 4) == [7]


def test_overview_figures_draw_from_z6_to_z10_under_the_same_switch_as_the_others():
    from gisnav import staged
    from gisnav.sdb import overview as O
    assert sdb_style.SRC_FAR == O.LAYER and O.LAYER in staged.LAYERS and O.ZOOMS == (6, 9)
    st = style.compose("t", "day", {"depth-sdb": {}, "depth-sdb-hd": {}, O.LAYER: {}, "marine": {}})
    by = {l["id"]: l for l in st["layers"]}
    far, near = by["sdb-overview-spot"], by["sdb-spot"]
    assert far["maxzoom"] == 10 and "minzoom" not in far and far["source"] == O.LAYER and far["source-layer"] == "sdb_spot"
    assert far["paint"] == near["paint"] and far["metadata"]["gisnav:inferred"] is True
    assert {k: v for k, v in far["layout"].items() if k != "text-padding"} == {k: v for k, v in near["layout"].items() if k != "text-padding"}
    ids = list(by)
    assert ids.index("sdb-overview-spot") < ids.index("marine-soundg")      # the chart's figures are placed first
    old = style.compose("t", "day", {"depth-sdb": {}, "depth-sdb-hd": {}})  # a pack without the file
    assert not any(l["source"] == O.LAYER for l in old["layers"] if "source" in l)
