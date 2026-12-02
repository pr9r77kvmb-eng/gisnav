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


def test_route_values_match_the_chart_coding():
    d = np.array([grid.NODATA, 0, 10, 30, 31, 100, 305, 1500], np.int16)   # cm
    v = layers.route_values(d)
    assert v[0] == 255 and v[1] == 0                         # no data, not water (blocked)
    assert v[2] == 1 and v[3] == 1                           # under 1 ft: water that never passes, as charted 0 ft
    assert v[4] == waterroute.enc_ft(1.0)                    # 31 cm = 1.02 ft -> 1 ft
    assert v[5] == waterroute.enc_ft(3.0)                    # 100 cm = 3.28 ft -> 3 ft (rounded down)
    assert v[6] == waterroute.enc_ft(10.0)
    assert v[7] == waterroute.enc_ft(float(layers.ROUTE_CAP_FT))
    for ft in range(1, layers.ROUTE_CAP_FT + 1):             # a slider value opens exactly the cells that deep
        assert layers.route_values(np.array([int(ft * 30.48) + 1], np.int16))[0] >= waterroute.need(ft)
        assert layers.route_values(np.array([int(ft * 30.48) - 1], np.int16))[0] < waterroute.need(ft)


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


def test_pipeline_step_is_bahamas_only():
    from gisnav import pipeline
    from gisnav.regions import get
    steps = [s for s in pipeline.load_steps(pipeline.ALL) if s.name == "sdb.layers"]
    assert len(steps) == 1
    assert steps[0].applies(get("bahamas")) and not steps[0].applies(get("south-florida"))
    assert not steps[0].applies(get("sierra-tahoe"))         # enable_groups does not switch an exact step on
    names = [s.name for s in pipeline.load_steps(pipeline.ALL)]
    assert names.index("marine.depth") < names.index("sdb.layers") < names.index("assemble.pack")
