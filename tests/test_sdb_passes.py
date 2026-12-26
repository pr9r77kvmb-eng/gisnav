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


def test_recorded_passes_are_the_storm_and_the_owners_one_calm_pass():
    assert settings("bahamas").dropped_passes == ("17RQK:370:2024-10-10", "17RQL:370:2024-10-10",
                                                  "17QPG:1376:2018-12-27", "17RPH:1376:2018-12-27")
    d = passes.dropped("bahamas")
    assert set(d) == {"17RQK", "17RQL", "17QPG", "17RPH"} and d["17RQL"] == [(370, "2024-10-10")]
    assert not any("2024-03-17" in s or s.startswith("17RPJ") for s in settings("bahamas").dropped_passes)    # Bimini shoal stays


def test_a_held_tile_is_reported_as_fail_and_nothing_draws_it():
    from gisnav.sdb import grid, model
    assert settings("bahamas").hold_tiles == ("17QPG",) and settings("south-florida").hold_tiles == ()
    t = {"17QPG": {"verdict": "pass", "routing": True}, "17QQG": {"verdict": "pass", "routing": True}}
    assert model.hold(t) == ["17QPG"]
    assert t["17QPG"] == {"verdict": "fail", "held_verdict": "pass", "routing": False} and t["17QQG"]["verdict"] == "pass"
    assert t["17QPG"]["verdict"] not in grid.ZOC and not grid.routes("17QPG", t["17QPG"])
    assert model.hold(t) == [] == model.hold({"17QPG": {"verdict": "no-data"}})


def test_the_rest_of_the_recorded_lists():
    assert settings("south-florida").dropped_passes == () == settings("south-florida").added_dates
    assert settings("bahamas").added_dates == ("18RVN",)


def test_shared_sample_is_the_same_with_and_without_the_changes(tmp_path, monkeypatch):
    """A dropped pass or an added date changes its own tile's fit only: what the other tiles are guarded by stays."""
    from types import SimpleNamespace
    for c in ("A", "X", "Z"):
        (tmp_path / f"{c}.tif").touch()
    seen = {}

    def samples(c, bins, res, drop=()):
        n = 300 + (50 if "extra" in bins and bins.extra.any() else 0) - (60 if drop else 0)
        r = np.random.default_rng(ord(c))
        lon = {"A": 0.0, "X": 5.0, "Z": 9.0}[c] + r.uniform(0, 1, n)
        return pd.DataFrame({"y": r.uniform(1, 9, n), "B": 9.0, "G": 9.0, "R": 9.0, "N": 1.0, "track": 1, "lon": lon,
                             "lat": 0.0}), {}

    class Stop(Exception):
        pass

    def key(g, others):
        seen[len(seen)] = (len(g), others.reset_index(drop=True))
        raise Stop
    monkeypatch.setattr(model, "POOL_PER_TILE", 100)
    monkeypatch.setattr(model, "samples", samples)
    monkeypatch.setattr(model, "_part_key", key)
    monkeypatch.setattr(model, "workdir", lambda: tmp_path)
    monkeypatch.setattr(model.refl, "workdir", lambda res=20: tmp_path)
    monkeypatch.setattr(model.atl24, "load", lambda extra=False: pd.DataFrame(
        {"y": [1, 2], **({"extra": [False, True]} if extra else {})}))
    for added, drop in (((), {}), (("Z",), {"X": [(1, "d")]})):
        monkeypatch.setattr(model, "settings", lambda added=added: SimpleNamespace(added_dates=added))
        monkeypatch.setattr(passes, "dropped", lambda drop=drop: drop)
        with pytest.raises(Stop):
            model.fit(log=lambda *_: None)
    assert len(seen[0][1]) == 200 and seen[0][1].equals(seen[1][1])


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
