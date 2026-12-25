"""Laser passes checked against each other (decision 0058): only a rough pass can fall, and only where another date
contradicts it; the fit reads the recorded list and does not reshuffle the other tiles."""
import numpy as np
import pandas as pd
import pytest

from gisnav.sdb import atl24, model, passes, settings


def _pts(n=60, y=1.1, lat0=27.10):
    return pd.DataFrame({"lon": np.full(n, -78.40), "lat": lat0 + np.arange(n) * 0.0005, "y": np.full(n, float(y))})


def _other(pts, y, track=370, date="2021-10-16", shift=0.0003):
    return pts.assign(lon=pts.lon + shift, y=float(y), track=track, date=date)


def test_limit_uses_the_spread_of_all_passes():
    r = np.r_[np.random.default_rng(0).normal(0.20, 0.03, 160), 0.42]
    assert 0.27 < passes.limit(r) < 0.33
    assert passes.limit(np.r_[r, np.nan]) == pytest.approx(passes.limit(r))


def test_a_false_bottom_falls_and_a_confirmed_shoal_stays():
    p = _pts()
    assert passes.judge(p, _other(p, 5.2), 370, "2024-10-10")["falls"]
    j = passes.judge(p, _other(p, 1.4), 370, "2024-10-10")
    assert not j["falls"] and j["agree"] == 60
    # one date of several confirms the shoal: it stays
    both = pd.concat([_other(p, 5.2), _other(p, 1.3, date="2022-10-14")])
    assert not passes.judge(p, both, 370, "2024-10-10")["falls"]


def test_too_few_or_too_far_witnesses_never_drop_a_pass():
    p = _pts()
    assert not passes.judge(p, _other(p.iloc[:15], 5.2), 370, "2024-10-10")["falls"]
    far = passes.judge(p, _other(p, 5.2, shift=0.002), 370, "2024-10-10")          # about 200 m off
    assert far["compared"] == 0 and not far["falls"]


def test_the_same_overflight_under_two_dates_is_no_witness():
    p = _pts()
    assert passes.judge(p, _other(p, 5.2, date="2024-10-11"), 370, "2024-10-10")["compared"] == 0
    assert passes.same_pass((545, "2024-10-21"), (545, "2024-10-22"))
    assert not passes.same_pass((545, "2024-10-21"), (546, "2024-10-21"))


def test_surface_scatter_takes_each_beams_offset_out():
    rng = np.random.default_rng(1)
    d = pd.DataFrame({"class_ph": 41, "beam": np.repeat(["a", "b"], 5000), "surface_h": 0.0})
    d["ortho_h"] = np.where(d.beam == "a", 0.5, -0.5) + rng.normal(0, 0.2, len(d))
    n, sd = passes.surface_scatter(d)
    assert n == 10000 and sd == pytest.approx(0.2, abs=0.01)
    assert passes.surface_scatter(d.iloc[:0]) == (0, None)


def test_recorded_passes_are_the_two_of_the_storm_and_bimini_stays():
    assert settings("bahamas").dropped_passes == ("17RQK:370:2024-10-10", "17RQL:370:2024-10-10")
    d = passes.dropped("bahamas")
    assert set(d) == {"17RQK", "17RQL"} and d["17RQL"] == [(370, "2024-10-10")]
    assert not any("1376" in s for s in settings("bahamas").dropped_passes)        # the confirmed Bimini shoal, 2024-03-17
    assert settings("south-florida").dropped_passes == () == settings("south-florida").added_dates
    assert settings("bahamas").added_dates == ("18RVN",)


def _g(n, dropped=0, extra=0, seed=0):
    r = np.random.default_rng(seed)
    g = pd.DataFrame({"y": r.uniform(1, 9, n + extra), "B": 1.0, "held": True, "keep": True, "extra": False})
    g.loc[:dropped - 1, "keep"] = False
    g["held"], g["extra"] = np.arange(len(g)) < n, np.arange(len(g)) >= n
    return g


def test_pool_draw_of_later_tiles_does_not_move(monkeypatch):
    monkeypatch.setattr(model, "POOL_PER_TILE", 100)
    def draw(first):
        a = np.random.default_rng(0)
        return model.pool_part(first, a), model.pool_part(_g(400, seed=5), a)
    p0, q0 = draw(_g(300))
    p1, q1 = draw(_g(300, dropped=60, extra=30))
    assert q0.equals(q1)                                          # the next tile's draw is the same
    assert p1.keep.all() and len(p0) == 100
    assert set(p1.index) < set(p0.index) and not p1.extra.any()   # added dates never enter the shared sample


def test_extra_bins_are_apart_and_only_loaded_on_request(data_atl24):
    base, more = atl24.load(), atl24.load(extra=True)
    assert len(base) == 1 and "extra" not in base
    assert len(more) == 2 and more.extra.tolist() == [False, True]


@pytest.fixture
def data_atl24(tmp_path, monkeypatch):
    monkeypatch.setattr(atl24, "root", lambda: tmp_path)
    row = {c: 1 for c in atl24.COLS}
    for d, date in (("bins", "2019-01-01"), ("bins-extra", "2020-01-01")):
        (tmp_path / d / "c").mkdir(parents=True)
        pd.DataFrame([row]).to_csv(tmp_path / d / "c" / f"5-{date}.csv.gz", index=False)
    return tmp_path


def test_requests_carry_no_project_name():
    assert "gisnav" not in str(atl24.UA).lower()
