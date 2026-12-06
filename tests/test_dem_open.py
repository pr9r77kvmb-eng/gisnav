"""3DEP tile open: only a confirmed 404/410 is cached as a missing tile; a network error retries, then fails loudly
(review pg-run #79, finding 2). The opener and the HEAD request are mocked; no network."""
from __future__ import annotations

import pytest

from gisnav.terrain import dem


@pytest.fixture
def raw(tmp_path, monkeypatch):
    d = tmp_path / "usgs-3dep"
    d.mkdir()
    monkeypatch.setattr(dem.paths, "raw", lambda source: d)
    monkeypatch.setattr(dem, "gdal_http_defaults", lambda: None)
    monkeypatch.setattr(dem, "OPEN_DELAY", 0.0)
    return d


def _fail_open(path):
    raise RuntimeError("HTTP error code: 0 / Could not resolve host")


def test_absent_tile_404_is_cached_as_missing(raw, monkeypatch):
    monkeypatch.setattr(dem, "_gdal_open", _fail_open)
    monkeypatch.setattr(dem, "_head_status", lambda url: 404)
    out = dem.fetch_usgs13([-124.9, 49.1, -124.1, 49.9], 0.0, "t", log=lambda *a: None)
    assert out == []
    assert (raw / "USGS_13_n50w125.missing").exists()


def test_network_error_retries_then_raises_and_caches_nothing(raw, monkeypatch):
    calls = {"open": 0, "head": 0}

    def fail_open(path):
        calls["open"] += 1
        _fail_open(path)

    def head(url):
        calls["head"] += 1
        raise OSError("timed out")

    monkeypatch.setattr(dem, "_gdal_open", fail_open)
    monkeypatch.setattr(dem, "_head_status", head)
    with pytest.raises(RuntimeError, match="not confirmed absent"):
        dem.fetch_usgs13([-122.9, 47.1, -122.1, 47.9], 0.0, "t", log=lambda *a: None)
    assert calls["open"] == dem.OPEN_TRIES and calls["head"] == dem.OPEN_TRIES
    assert not list(raw.glob("*.missing"))


@pytest.mark.parametrize("code", [500, 503, 200, 403])
def test_server_error_or_existing_tile_is_not_marked_missing(code, monkeypatch):
    monkeypatch.setattr(dem, "_gdal_open", _fail_open)
    monkeypatch.setattr(dem, "_head_status", lambda url: code)
    waits = []
    with pytest.raises(RuntimeError, match=f"HTTP {code}"):
        dem._tile_absent("https://x/USGS_13_n48w123.tif", log=lambda *a: None, tries=3, delay=1.0, sleep=waits.append)
    assert waits == [1.0, 2.0]                          # backoff between tries, none after the last


def test_transient_error_then_success_reads_the_tile(monkeypatch):
    state = {"n": 0}

    def flaky(path):
        state["n"] += 1
        if state["n"] < 3:
            _fail_open(path)
        return object()

    monkeypatch.setattr(dem, "_gdal_open", flaky)
    monkeypatch.setattr(dem, "_head_status", lambda url: 503)
    assert dem._tile_absent("https://x/t.tif", log=lambda *a: None, sleep=lambda s: None) is False
    assert state["n"] == 3


def test_cached_missing_marker_still_skips(raw, monkeypatch):
    (raw / "USGS_13_n50w125.missing").write_text("x")

    def no_open(path):
        raise AssertionError("must not open a tile already marked missing")

    monkeypatch.setattr(dem, "_gdal_open", no_open)
    assert dem.fetch_usgs13([-124.9, 49.1, -124.1, 49.9], 0.0, "t", log=lambda *a: None) == []
