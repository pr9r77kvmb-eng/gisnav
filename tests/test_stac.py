"""NAIP catalogue query (imagery/stac.py) and the one-crawl footprint cache (imagery/water.py), with the network mocked
(pg-run #79 finding 5)."""
import io
import json
import urllib.error

import pytest
import shapely

from gisnav.imagery import stac
from gisnav.imagery import water as W


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _page():
    return _Resp(json.dumps({"features": [{"id": "q1"}], "links": []}).encode())


def _http(code):
    return urllib.error.HTTPError(stac.STAC, code, "x", {}, None)


@pytest.fixture
def sleeps(monkeypatch):
    out = []
    monkeypatch.setattr(stac.time, "sleep", out.append)
    return out


@pytest.mark.parametrize("err", [urllib.error.URLError("reset"), TimeoutError(), _http(503), _http(429)])
def test_post_retries_transient_errors(monkeypatch, sleeps, err):
    calls = []

    def urlopen(req, timeout):
        calls.append(req)
        if len(calls) < 3:
            raise err
        return _page()

    monkeypatch.setattr(stac.urllib.request, "urlopen", urlopen)
    assert stac._post({"bbox": [0, 0, 1, 1]})["features"] == [{"id": "q1"}]
    assert len(calls) == 3 and sleeps == [stac.PAUSE_S, 2 * stac.PAUSE_S]


def test_post_gives_up_after_three_tries(monkeypatch, sleeps):
    calls = []

    def urlopen(req, timeout):
        calls.append(req)
        raise urllib.error.URLError("down")

    monkeypatch.setattr(stac.urllib.request, "urlopen", urlopen)
    with pytest.raises(urllib.error.URLError):
        stac._post({})
    assert len(calls) == 3 and len(sleeps) == 2


def test_post_does_not_retry_a_client_error(monkeypatch, sleeps):
    calls = []

    def urlopen(req, timeout):
        calls.append(req)
        raise _http(400)

    monkeypatch.setattr(stac.urllib.request, "urlopen", urlopen)
    with pytest.raises(urllib.error.HTTPError):
        stac._post({})
    assert len(calls) == 1 and not sleeps


def test_footprints_and_block_items_share_one_crawl(tmp_path, monkeypatch):
    """naip_footprint builds its cache from the NAIP item cache, so BlockSource does not crawl the catalogue again,
    and the footprint features keep id, year and gsd for the manifest source entry."""
    bbox = [-123.0, 47.0, -122.0, 48.0]
    monkeypatch.setattr(W, "workdir", lambda r: tmp_path / r)
    monkeypatch.setattr(W, "paths_region_bbox", lambda r: bbox)
    crawls = []

    def latest_items(b):
        crawls.append(b)
        return [{"id": "wa_m_4712201_ne_10_060_20230710", "href": "https://h/q1.tif", "year": 2023, "gsd": 0.6,
                 "state": "wa", "datetime": "2023-07-10", "bbox": [-122.6, 47.5, -122.5, 47.6],
                 "geometry": shapely.geometry.mapping(shapely.box(-122.6, 47.5, -122.5, 47.6))}]

    monkeypatch.setattr(stac, "latest_items", latest_items)
    foot = W.naip_footprint("r", [-122.55, 47.0, -122.0, 48.0])
    assert foot.area == pytest.approx(0.05 * 0.1)
    items = W.cached_items("r", bbox)                     # what BlockSource reads for the store
    assert len(crawls) == 1 and items[0]["href"] == "https://h/q1.tif" and "state" not in items[0]
    fc = json.loads((tmp_path / "r" / "naip-footprints-r.geojson").read_text(encoding="utf-8"))
    assert fc["features"][0]["properties"] == {"id": "wa_m_4712201_ne_10_060_20230710", "year": 2023, "gsd": 0.6}
    # an item cache written before year/gsd were kept is queried again once, not used without them
    (tmp_path / "r" / "naip-footprints-r.geojson").unlink()
    (tmp_path / "r" / "naip-items-r.json").write_text(json.dumps({"bbox": bbox, "items": [
        {"id": "old", "href": "h", "geometry": shapely.geometry.mapping(shapely.box(*bbox))}]}))
    W.naip_footprint("r", bbox)
    assert len(crawls) == 2
