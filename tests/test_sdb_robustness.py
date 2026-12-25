"""Pre-flight review #153 findings 4-7 (robustness, no owner decision): the reflectance guard counts only the work
left, a reflectance run with missing tiles fails, ATL24 caches "no bathymetry" only on a real answer and writes its
bin files atomically, and `sdb estimate-gate` writes one file per region. Synthetic fixtures, no network."""
import gzip
import io
import json
import zipfile

import numpy as np
import pandas as pd
import pytest

from gisnav import paths, sdb
from gisnav.sdb import atl24, model, refl


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "PACKS", tmp_path / "packs")
    yield tmp_path
    sdb.use(sdb.REGION)


def _row(i):
    return {"scenes": [{"id": f"S{i}", "tci": f"https://x/S{i}/TCI.tif"}], "blocks": [[0, 0], [1, 0]]}


def _plan(sizes):
    return {"tiles": {c: {**_row(i), "bytes": int(b)} for i, (c, b) in enumerate(sizes.items())}}


def _put(code, row, res):
    """A finished tile on disk, made from this plan row."""
    refl.tile_path(code, res).write_bytes(b"tif")
    refl.tile_path(code, res).with_suffix(".json").write_text(json.dumps(
        {"code": code, "bytes": 1, "scenes": [s["id"] for s in row["scenes"]], "blocks": row["blocks"]}))


# --- finding 4 --------------------------------------------------------------------------------------------------

def test_guard_passes_the_bahamas_default_10m_run(data):
    """15 tiles of 6.22 GB plan bytes (the real Bahamas 10 m plan, 2026-12-03) read 16.98 GB when built: the old
    4 x estimate (24.9 GB) stopped the run, the measured factor passes it even with nothing on disk."""
    p = _plan({f"T{i:02d}": 6.22e9 / 15 for i in range(15)})
    b = refl.guard(p, list(p["tiles"]), 10)
    assert 16.98e9 < b < 20e9


def test_guard_counts_only_tiles_still_to_make(data):
    p = _plan({"A": 4e9, "B": 4e9, "C": 4e9})                     # 36 GB at 10 m with nothing on disk
    with pytest.raises(SystemExit, match=r"3 of 3 tiles to read, about 36\.0 GB"):
        refl.guard(p, ["A", "B", "C"], 10)
    _put("A", p["tiles"]["A"], 10)
    _put("B", p["tiles"]["B"], 10)
    assert refl.guard(p, ["A", "B", "C"], 10) == int(12e9)          # only C is read
    _put("C", p["tiles"]["C"], 10)
    assert refl.guard(p, ["A", "B", "C"], 10) == 0                  # every tile on disk: nothing to read


def test_guard_counts_a_stale_tile(data):
    """A tile made from an older plan (the block list grew) is rebuilt, so it counts."""
    p = _plan({"A": 8e9})
    old = {**p["tiles"]["A"], "blocks": [[0, 0]]}
    _put("A", old, 10)
    assert not refl.current("A", p["tiles"]["A"], 10)
    with pytest.raises(SystemExit, match="24.0 GB"):
        refl.guard(p, ["A"], 10)
    _put("A", p["tiles"]["A"], 20)                                  # a 20 m tile does not count for 10 m
    with pytest.raises(SystemExit):
        refl.guard(p, ["A"], 10)


# --- finding 5 --------------------------------------------------------------------------------------------------

def test_refl_run_with_a_failed_tile_exits_non_zero_and_names_it(data, monkeypatch):
    p = _plan({"17RQH": 1e9, "17RRH": 1e9})
    monkeypatch.setattr(refl, "plan", lambda log=print: p)
    monkeypatch.setattr(refl.time, "sleep", lambda s: None)

    def tile(code, row, workers, log, res):
        if code == "17RRH":
            raise ConnectionError("dropped")
        return {"code": code, "bytes": 5}

    monkeypatch.setattr(refl, "composite_tile", tile)
    with pytest.raises(SystemExit, match="17RRH") as e:
        refl.build(["17RQH", "17RRH"], log=lambda *a: None)
    assert e.value.code not in (0, None)
    from gisnav.sdb.__main__ import main
    with pytest.raises(SystemExit) as e:
        main(["refl", "--tiles", "17RQH", "17RRH"])
    assert "17RRH" in str(e.value.code)
    assert refl.build(["17RQH"], log=lambda *a: None) == {"17RQH": {"code": "17RQH", "bytes": 5}}


# --- finding 6 --------------------------------------------------------------------------------------------------

def _zip(df=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        if df is not None:
            z.writestr("p.csv", df.to_csv(index=False))
    return b.getvalue()


def _photons():
    n = 20
    return pd.DataFrame({"delta_time": np.arange(n, dtype=float), "lon_ph": -76.7,
                         "lat_ph": 24.5 + np.arange(n) * 1e-6, "ortho_h": -5.0, "surface_h": 0.4, "sigma_tvu": 0.2,
                         "class_ph": 40, "confidence": 0.9, "beam": "gt1l", "file_name": "ATL24_x.h5"})


@pytest.fixture
def api(data, monkeypatch):
    """A fake OpenAltimetry: one track with one date; `replies` is the queue of photon replies."""
    replies = []

    def get(url, timeout=600):
        if "getTracks" in url:
            return json.dumps({"output": {"track": [101]}}).encode()
        return replies.pop(0)

    monkeypatch.setattr(atl24, "_get", get)
    monkeypatch.setattr(atl24, "track_dates", lambda t: ["2024-01-01"])
    monkeypatch.setattr(atl24.fetch, "log_download", lambda *a, **k: None)
    return replies


BOX = (-77.0, 24.0, -76.5, 24.5)


def test_atl24_non_zip_reply_is_retried_not_cached(api):
    api.append(b"<html>503 Service Unavailable</html>")
    r = atl24.fetch_cell("c1", BOX, log=lambda *a: None)
    cdir = atl24.root() / "bins" / "c1"
    assert r["errors"] == [[101, "2024-01-01"]]
    assert not (cdir / "done.json").exists() and not (cdir / "101-2024-01-01.csv.gz").exists()
    api.append(_zip(_photons()))                                    # the next run asks again and gets the bins
    r = atl24.fetch_cell("c1", BOX, log=lambda *a: None)
    assert r["bins"] == 1 and (cdir / "done.json").exists()


def test_atl24_build_fails_while_a_cell_is_open(api, monkeypatch):
    import shapely
    monkeypatch.setattr(atl24, "mask", lambda: shapely.box(-76.9, 24.1, -76.6, 24.4))
    api.append(b"not a zip")
    with pytest.raises(SystemExit, match="1 cells"):
        atl24.build(log=lambda *a: None)


def test_atl24_real_empty_answer_closes_the_cell(api):
    api.append(_zip())                                              # a zip without photons: no bathymetry
    r = atl24.fetch_cell("c2", BOX, log=lambda *a: None)
    cdir = atl24.root() / "bins" / "c2"
    assert "errors" not in r and (cdir / "done.json").exists()
    assert atl24._rows(cdir / "101-2024-01-01.csv.gz") == 0


def test_atl24_truncated_bin_file_is_refetched(api):
    cdir = atl24.root() / "bins" / "c3"
    cdir.mkdir(parents=True)
    f = cdir / "101-2024-01-01.csv.gz"
    full = gzip.compress(("x," * 5000 + "\n").encode() * 50)
    f.write_bytes(full[: len(full) // 2])                          # a run killed while writing (old code)
    api.append(_zip(_photons()))
    r = atl24.fetch_cell("c3", BOX, log=lambda *a: None)
    assert r["bins"] == 1 and atl24._rows(f) == 1
    f.write_bytes(b"")
    assert atl24._rows(f) is None


def test_atl24_bin_file_is_written_atomically(api, monkeypatch):
    def broken(self, path, **k):
        open(path, "wb").write(b"\x1f\x8b half")
        raise KeyboardInterrupt

    api.append(_zip(_photons()))
    monkeypatch.setattr(pd.DataFrame, "to_csv", broken)
    with pytest.raises(KeyboardInterrupt):
        atl24.fetch_cell("c4", BOX, log=lambda *a: None)
    assert not (atl24.root() / "bins" / "c4" / "101-2024-01-01.csv.gz").exists()


def test_atl24_load_reports_unreadable_files(data):
    cdir = atl24.root() / "bins" / "c5"
    cdir.mkdir(parents=True)
    (cdir / "101-2024-01-01.csv.gz").write_bytes(b"\x1f\x8b broken")
    said = []
    out = atl24.load(log=lambda *a: said.append(" ".join(map(str, a))))
    assert out.empty and said and "c5/101-2024-01-01.csv.gz" in said[0]


# --- finding 7 --------------------------------------------------------------------------------------------------

def test_estimate_gate_report_is_per_region(data):
    o = paths.REPO / "out" / "sdb"
    assert model.estimate_gate_path(20) == o / "estimate-false-open-20m.json"     # cited by decision 0050
    assert model.estimate_gate_path(10) == o / "estimate-false-open-10m.json"
    with sdb.using("south-florida"):
        assert model.estimate_gate_path(20) == o / "estimate-false-open-south-florida-20m.json"
        assert model.estimate_gate_path(10) == o / "estimate-false-open-south-florida-10m.json"


# ---------------------------------------------------------------- boat soundings (sources review 2026-12-25, step 6)

def _boat_fig(median=-0.44, mad=0.16, over=0.001, band_over=0.045, band_mad=0.42):
    st = {"n": 100, "median": median, "mad": mad, "over_1m": over, "under_1m": 0.0}
    return {"andros 20 m": {"step": -0.425, "all": st},
            "glass-window 20 m": {"step": 0.0, "all": st, "3-6 m": {**st, "over_1m": band_over, "mad": band_mad}}}


def test_boat_verdict_catches_each_way_of_getting_worse():
    from gisnav.sdb import check
    base = _boat_fig()
    assert check.boat_verdict(base, base) == []
    assert check.boat_verdict(_boat_fig(median=-0.52), base) == []                # 0.08 m: inside the 0.10 m limit
    assert "median" in check.boat_verdict(_boat_fig(median=-0.30), base)[0]       # a uniform shift must not pass
    assert "spread" in check.boat_verdict(_boat_fig(mad=0.18), base)[0]
    assert "too deep" in check.boat_verdict(_boat_fig(over=0.006), base)[0]
    assert "3-6 m" in check.boat_verdict(_boat_fig(band_over=0.06), base)[0]
    assert "3-6 m" in check.boat_verdict(_boat_fig(band_mad=0.50), base)[0]
    assert len(check.boat_verdict({}, base)) == 2                                 # depths gone is not a pass


def test_boat_step_is_fixed_so_a_uniform_shift_shows():
    import numpy as np
    from gisnav.sdb import check
    d = np.random.default_rng(0).normal(-0.425, 0.1, 5000)
    assert check.boat_stats(d, -0.425)["over_1m"] == 0
    assert check.boat_stats(d + 1.2, -0.425)["over_1m"] > 0.95


def test_tide_curve_hits_the_extremes_and_the_middle():
    import numpy as np
    from gisnav.sdb import check
    t, h = np.array([0.0, 6.0, 12.0]), np.array([0.8, 0.0, 0.9])
    assert np.allclose(check.tide_curve(t, h, np.array([0.0, 3.0, 6.0, 12.0])), [0.8, 0.4, 0.0, 0.9])


def test_boat_baseline_is_recorded_with_its_fixed_step():
    import json
    from gisnav.sdb import check
    b = json.loads(check.BOAT_BASELINE.read_text(encoding="utf-8"))
    assert b["steps"]["andros"]["20"] == -0.425
    assert set(b["figures"]) == {"andros 20 m", "andros 10 m", "glass-window 20 m"}
    assert b["figures"]["andros 20 m"]["all"]["over_1m"] <= check.BOAT_LIMITS["over_1m"]
