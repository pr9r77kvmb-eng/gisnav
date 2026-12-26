"""Outside depth grids as extra inputs of the satellite depth model (decision 0059): levels, blend, and the raster step on a
small made-up tile. No network."""
import numpy as np
import pandas as pd
import pytest

from gisnav.sdb import extra, grid, model, settings


def _made(n=6000, seed=0):
    rng = np.random.default_rng(seed)
    y = rng.uniform(0.3, 12, n)
    band = {k: np.round(100 + 2500 * np.exp(-c * y) * rng.normal(1, 0.25, n).clip(0.4)) for k, c in (("B", 0.05), ("G", 0.15), ("R", 0.6))}
    return pd.DataFrame({"y": y, **band, "N": 100.0, "tcarta": np.round(y + rng.normal(0, 0.1, n), 1),
                         "thomas": np.round(y + rng.normal(0, 0.1, n), 1)})


def test_levels_run_from_the_richest_to_todays_model():
    assert extra.levels(("tcarta", "thomas")) == [("tcarta", "thomas"), ("tcarta",), ()]
    assert extra.levels(()) == [()]


def test_blend_keeps_todays_depth_in_the_shallows():
    base, new = np.array([1.0, 2.0, 3.0, 4.0, 6.0]), np.array([2.0, 3.0, 4.0, 5.0, 5.0])
    assert extra.blend(base, new, base, (2.0, 4.0)).tolist() == [1.0, 2.0, 3.5, 5.0, 5.0]
    assert extra.blend(base, new, base, ()) is new


def test_usable_wants_every_input_inside_its_trained_range():
    rng = [[0, 9]] * 3 + [[1, 5]]
    x = np.array([[1, 1, 1, 3], [1, 1, 1, np.nan], [1, 1, 1, 6]], float)
    assert extra.usable(x, rng).tolist() == [True, False, False]
    assert extra.usable(x[:, :3], rng[:3]).all()


def test_folds_hold_every_tile_out_once():
    codes = [f"t{i}" for i in range(10)]
    gr = extra.folds(codes, {c: (i, 0, i + 1, 1) for i, c in enumerate(codes)})
    assert sorted(sum(gr, [])) == codes and max(len(g) for g in gr) <= extra.FOLD_TILES
    assert all(abs(int(a[1:]) - int(b[1:])) > 1 for g in gr for a in g for b in g if a != b)     # never neighbours


def _bundle(g, ramp=()):
    out = []
    for n in extra.levels(("tcarta", "thomas"))[:-1]:
        m = {"median": extra.train(g, n), "route": extra.train(g, n, 0.1), "range": extra.input_range(g, n)}
        out.append({"inputs": n, "tile": m, "pooled": m})
    return {"inputs": ("tcarta", "thomas"), "levels": out, "ramp": ramp}


def test_predict_extra_equals_the_models_pixel_by_pixel_and_falls_back():
    g = _made()
    base = {"median": model.train(g), "route": model.train(g, 0.1), "range": model.feature_range(g)}
    t = _made(500, 1)
    px = tuple(t[c].to_numpy() for c in "BGRN")
    d, q, _ = grid._predict(*px, base, None)
    xs = t[["tcarta", "thomas"]].to_numpy(np.float32).copy()
    xs[:100, 1] = np.nan                                     # no Thomas here
    xs[:50, 0] = np.nan                                      # and no TCarta: today's model
    b = _bundle(g)
    dn, qn, lev = grid._predict_extra(*px, xs, d, q, b)
    assert (lev[:50] == 0).all() and np.array_equal(dn[:50], d[:50]) and np.array_equal(qn[:50], q[:50])
    f = model.features(*px)
    one = lev == 1
    two = lev == 2
    assert one[50:100].mean() > 0.9 and two[100:].mean() > 0.9
    assert np.allclose(dn[one], b["levels"][1]["tile"]["median"].predict(np.column_stack([f, xs[:, :1]])[one]), atol=1e-4)
    assert np.allclose(dn[two], b["levels"][0]["tile"]["median"].predict(np.column_stack([f, xs])[two]), atol=1e-4)
    e0, e1 = np.abs(d[two] - t.y.values[two]), np.abs(dn[two] - t.y.values[two])
    assert np.median(e1) < 0.7 * np.median(e0)               # a good second opinion lowers the error
    dr, _, lr = grid._predict_extra(*px, xs, d, q, _bundle(g, (2.0, 4.0)))
    assert np.allclose(dr[d <= 2], d[d <= 2]) and (lr[d <= 2] == 0).all() and np.allclose(dr[d >= 4], dn[d >= 4])


def test_raster_steps_and_gaps(tmp_path, monkeypatch):
    import rasterio
    from rasterio.transform import from_origin
    a = np.full((20, 20), 3.04, np.float32)
    a[:, 10:] = -9999
    with rasterio.open(tmp_path / "x.tif", "w", driver="GTiff", height=20, width=20, count=1, dtype="float32", crs=4326,
                       transform=from_origin(-77.0, 25.0, 0.001, 0.001), nodata=-9999) as o:
        o.write(a, 1)
    monkeypatch.setitem(extra.SOURCES, "x", (str(tmp_path / "x.tif"), None, (-5.0, 40.0)))
    r = extra.raster("x", from_origin(-77.0, 25.0, 0.0002, 0.0002), 4326, (100, 100))
    assert r[50, 20] == pytest.approx(3.0) and np.isnan(r[50, 90])


def test_the_regions_settings_name_known_grids():
    for r in ("bahamas", "south-florida"):
        assert set(settings(r).extra_inputs) <= set(extra.SOURCES)
    assert settings("south-florida").extra_inputs == ()


def test_combine_takes_the_richest_level_there_is():
    h = pd.DataFrame({"m_base": [5.0, 5.0, 1.0], "m_tcarta": [6.0, np.nan, 6.0], "m_tcarta+thomas": [np.nan, np.nan, 7.0],
                      "local_m_base": [5.5, 5.5, 1.5], "local_m_tcarta": [6.5, np.nan, 6.5], "local_m_tcarta+thomas": [np.nan] * 3})
    i = ("tcarta", "thomas")
    assert extra.combine(h, i).tolist() == [6.0, 5.0, 7.0]
    assert extra.combine(h, i, (2.0, 4.0)).tolist() == [6.0, 5.0, 1.0]        # shallow water keeps today's depth
    assert extra.combine(h, i, alone=True).tolist() == [6.5, 5.5, 6.5]
    assert extra.combine(h, ()).tolist() == [5.0, 5.0, 1.0]


def test_expected_error_by_source_and_band():
    import pandas as pd
    n = 1200
    y = np.linspace(0.2, 9.8, n)
    off = np.where(y < 5, 0.2, 0.6)
    h = pd.DataFrame({"tile": "A", "track": np.arange(n) % 4, "y": y, "m_base": y + off, "m_a": np.where(y > 6, y + 0.1, np.nan)})
    t = extra.error_table(h, ("a",), (2.0, 4.0))
    assert t["A"][0][2] is None or abs(t["A"][0][2] - 0.2) < 0.02      # 2-3 m: our model alone, 0.2 m off
    assert abs(t["all"][1][5] - 0.1) < 0.02                              # 8-12 m: with the outside grid, 0.1 m off
    est, lev = np.array([9.0, 9.0, 0.5]), np.array([1, 0, 1])
    e = extra.error_of(est, lev, t, "A")
    assert e[0] == 1 or e[0] == 2
    assert e[2] == extra.ERR_NONE                                        # never seen: no value, not a good one
    t["all"][0][5] = 0.3
    t["A"][0] = [None, None, 0.9, None, None, None, None]
    assert extra.error_of(est[1:2], lev[1:2], t, "A")[0] == 9             # too few points in the band: the tile's worst counts


def test_no_outside_depth_on_steep_ground():
    a = np.full((7, 7), 2.0, np.float32)
    a[:, 5:] = 9.0
    a[0, 0] = np.nan
    r = extra.relief_of(a)
    assert np.isnan(r[0, 0]) and r[3, 2] == 0 and r[3, 4] == 7 and r[1, 1] == 0      # a gap beside a cell is not relief
    import pandas as pd
    h = pd.DataFrame({"y": [6.0, 6.0], "m_base": [7.0, 7.0], "m_a": [6.0, 6.0], "q_a": 0.0, "local_m_a": 0.0, "local_q_a": 0.0,
                      "relief": [1.0, 5.0]})
    g = extra.limited(h, 20, ("a",), 3.0)
    assert list(extra.combine(g, ("a",), (2.0, 4.0))) == [6.0, 7.0]                  # flat: the new depth; steep: today's
    assert np.isfinite(h.m_a).all()                                                  # the table itself is not touched


APPROVED = ("TCarta satellite-derived bathymetry was used for the verification and enhancement of our own depth models. "
            "\u00a9 TCarta, all rights reserved.")


def test_manifest_and_map_footer_carry_the_approved_tcarta_sentence(monkeypatch, tmp_path):
    """The owner approved the wording (2026-12-26): exactly this sentence in the source entry, the layer description and the
    map footer when TCarta is a model input, and nowhere when it is not. Thomas keeps its own credit."""
    import dataclasses
    import json

    from gisnav import sdb
    from gisnav.assemble import apply_attribution, input_attribution
    from gisnav.imagery import s2
    from gisnav.land import tiles as LT
    from gisnav.regions import get
    from gisnav.sdb import layers, refl
    row = {"verdict": next(iter(grid.ZOC)), "model": "local", "local_loto": {"1-10": {"mae": 0.2, "p90": 0.6, "n": 10}}}
    monkeypatch.setattr(layers, "_summary", lambda *a: {"rep": {"tiles": {"T": row}}, "shipped": {"T": row}, "mae": [0.2], "p90": [0.6],
                                                         "n": 10, "near": [], "routed": ["T"], "left": []})
    monkeypatch.setattr(layers, "workdir", lambda: tmp_path)
    monkeypatch.setattr(LT, "bounds", lambda f: [0, 0, 1, 1])
    monkeypatch.setattr(LT, "vector_layer_names", lambda f: ["sdb_area"])
    monkeypatch.setattr(refl, "job", lambda: None)
    monkeypatch.setattr(s2, "plan", lambda **k: None)
    monkeypatch.setattr(s2, "source_entry", lambda p: {"id": "s2"})
    on = sdb.settings("bahamas")
    assert "tcarta" in on.extra_inputs
    for inputs in (("tcarta", "thomas"), ("thomas",)):
        monkeypatch.setitem(sdb._SETTINGS, "bahamas", dataclasses.replace(on, extra_inputs=inputs))
        with sdb.using("bahamas"):
            part = layers.manifest_part({layers.BASE: tmp_path / "x.pmtiles"})
        assert json.loads((tmp_path / "manifest-part.json").read_text(encoding="utf-8")) == part
        src, lyr = {s["id"]: s for s in part["sources"]}, part["layers"][0]
        st = {"sources": {lyr["id"]: {"attribution": "x"}, "land": {"attribution": "y"}}}
        apply_attribution(st, get("bahamas").rules["attribution"])
        for _ in range(2):                                               # a second pass adds nothing
            input_attribution(st, {lyr["id"]: lyr, "land": {"id": "land", "sources": ["osm"]}})
        foot, n = st["sources"][lyr["id"]]["attribution"], int("tcarta" in inputs)
        assert src["thomas-gbb-sdb"]["licence"].startswith("Apache License 2.0") and "Apache License 2.0" in foot
        assert "the model also reads the depths of Thomas and others (decision 0059); " in lyr["description"]
        assert lyr["description"].count(APPROVED) == foot.count(APPROVED) == n
        assert lyr["description"].count("TCarta") == foot.count("TCarta") == 2 * n
        assert ("tcarta-100m" in src) == bool(n) and (not n or src["tcarta-100m"]["licence"] == APPROVED)
        assert "TCarta" not in st["sources"]["land"]["attribution"]
