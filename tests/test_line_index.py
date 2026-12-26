"""Roads, tracks and trails in the search index (decision 0062): the keys that say which pieces are one line
(gisnav.linenames), the rows with the tiles each line runs through (gisnav.lineindex), and the files that give the packs
already out the same rows (viewer/lines/)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from gisnav import lineindex, linenames, paths, search

ROOT = Path(__file__).resolve().parents[1]
KEYS = json.loads((ROOT / "tests" / "fixtures" / "line-keys.json").read_text(encoding="utf-8"))
LON, LAT = -80.25, 25.55          # the fixture pack's centre
M_LON, M_LAT = 1 / (111320 * 0.9022), 1 / 110574


def at(x, y):
    """A point x metres east and y metres north of the centre."""
    return (round(LON + x * M_LON, 7), round(LAT + y * M_LAT, 7))


def line(*pts):
    return {"type": "LineString", "coordinates": [at(*p) for p in pts]}


# One small country: (layer, class, subclass, name, ref, line)
ROADS = [
    # US 1, west to east through three z13 tiles: two named pieces, 700 m that carry no name or number, a third piece
    # of another class, 2 km of it a divided road, and a ramp and a frontage road that carry its number or half its name
    ("transportation", "primary", "primary", "Dixie Highway", "US 1", line((-4500, 0), (-3000, 40), (-1500, 0))),
    ("transportation", "primary", "primary", "Dixie Highway", "US 1", line((-1500, 0), (-800, 0))),
    ("transportation", "primary", "primary", None, None, line((-800, 0), (-100, 0))),
    ("transportation", "trunk", "trunk", None, "US 1;SR 5", line((-100, 0), (1500, 0))),
    ("transportation", "trunk", "trunk", None, "US 1;SR 5", line((-100, 30), (1500, 30))),
    ("transportation", "trunk", "trunk_link", None, "US 1", line((1500, 0), (1700, 300))),
    ("transportation", "motorway", "motorway", None, "US 1 Express", line((-100, 200), (1500, 200))),
    ("transportation", "minor", "residential", "Dixie Highway Frontage Road", None, line((-3000, 100), (-1500, 100))),
    # one name in two towns, 4 km apart; the northern one has a 1 km gap
    ("transportation", "minor", "residential", "Main St", None, line((-3000, -4000), (-2000, -4000))),
    ("transportation", "minor", "residential", "Main Street", None, line((-3000, 1000), (-2500, 1000))),
    ("transportation", "tertiary", "tertiary", "Main Street", None, line((-1500, 1000), (-500, 1000))),
    # a forest road that goes on as a trail of the same name
    ("transportation", "track", "track", "Pine Island Loop", "FR 082", line((1000, 2000), (3000, 2000))),
    ("transportation", "track", "nfs_road", "PINE ISLAND LOOP", "82", line((3000, 2000), (3000, 3500))),
    ("trails", "trail", "path", "Pine Island Loop", None, line((3000, 3500), (2000, 4500))),
    # a trail in a zigzag (its legs run side by side), and one known by its letters on part of it
    ("trails", "trail", "path", "Shore Trail", None, line((0, -1000), (800, -1000), (0, -1040), (800, -1080))),
    ("trails", "trail", "path", "Pacific Crest Trail", "2000", line((-4000, -2000), (-3000, -2000))),
    ("trails", "trail", "path", "Lake Path", "PCT", line((-3000, -2000), (-2000, -2000))),
    ("transportation", "rail", "rail", "Main Street", None, line((-3000, -3990), (-2000, -3990))),
]
TOWNS = [("Northtown", "town", at(-2000, 1200)), ("Southtown", "village", at(-2500, -4100)),
         ("Trailer Park", "suburb", at(-2500, -4000))]
BBOX = [-80.30, 25.50, -80.20, 25.60]


def write_land(work: Path) -> Path:
    """The features as the land workstream leaves them (land-full.gpkg)."""
    import geopandas as gpd
    from shapely.geometry import Point, shape
    p = work / "land" / "land-full.gpkg"
    p.parent.mkdir(parents=True, exist_ok=True)
    for layer in ("transportation", "trails"):
        rows = [r for r in ROADS if r[0] == layer]
        gpd.GeoDataFrame({"id": [f"{layer}-{i}" for i in range(len(rows))], "class": [r[1] for r in rows],
                          "subclass": [r[2] for r in rows], "name": [r[3] for r in rows], "ref": [r[4] for r in rows]},
                         geometry=[shape(r[5]) for r in rows], crs=4326).to_file(p, layer=layer, driver="GPKG")
    gpd.GeoDataFrame({"name": [t[0] for t in TOWNS], "class": "place", "subclass": [t[1] for t in TOWNS]},
                     geometry=[Point(t[2]) for t in TOWNS], crs=4326).to_file(p, layer="places", driver="GPKG")
    return p


@pytest.fixture()
def region(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    write_land(tmp_path / "work" / "r")
    return tmp_path


@pytest.mark.parametrize("case", KEYS["pieces"], ids=lambda c: f"{c[3]}|{c[4]}")
def test_keys_of_a_piece(case):
    assert linenames.line_keys(*case[:5]) == case[5]


def test_route_numbers_however_they_are_written():
    for text, key in KEYS["numbers"]:
        assert linenames.ref_key(text) == key, text


def test_rows_one_per_line_with_its_tiles(region):
    d = lineindex.build("r", BBOX)
    by = {}
    for r in d["rows"]:
        by.setdefault(r[0], []).append(r)
    assert "US 1" in by and "US 1 Express" in by and "SR 5" in by                 # a number is a line, its express lanes another
    us1 = by["US 1"][0]
    assert us1[1] == "highway" and len(by["US 1"]) == 1
    assert us1[4] == pytest.approx(at(-4500, 0)[0], abs=1e-4) and us1[6] == pytest.approx(at(1500, 0)[0], abs=1e-4)
    main = sorted(by["Main Street"] + by.get("Main St", []), key=lambda r: r[3])
    assert len(main) == 2                                                          # two towns; the 1 km gap is one road
    assert [d["towns"][r[9]] for r in main] == ["Southtown", "Northtown"]          # not the trailer park
    assert main[1][6] - main[1][4] == pytest.approx(2500 * M_LON, abs=2e-4)
    pine = by["Pine Island Loop"]
    assert len(pine) == 1 and pine[0][1] == "track" and pine[0][7] > at(0, 4400)[1]  # road and trail of one name
    assert by["FR 082"][0][1] == "track"                                            # as the map labels it
    assert len(by["Pacific Crest Trail"]) == 1                                      # the piece tagged PCT belongs to it
    assert by["Pacific Crest Trail"][0][6] == pytest.approx(at(-2000, 0)[0], abs=1e-4)
    assert "Lake Path" in by
    assert not any(r[1] == "rail" for r in d["rows"])
    # every tile a line runs through is listed, and only those
    n = 2 ** lineindex.ZOOM
    for r, pts in ((us1, [(-4500, 0), (-3000, 40), (-1500, 0), (1500, 0)]), (main[0], [(-3000, -4000), (-2000, -4000)])):
        pos = [sum(r[8][:i + 1]) for i in range(len(r[8]))]
        tiles = {tuple(d["tiles"][p]) for p in pos}
        x, y = lineindex._tile_xy(*(__import__("numpy").array(c) for c in zip(*[at(*p) for p in pts])))
        assert set(zip(x.tolist(), y.tolist())) <= tiles
        assert all(min(x) <= a <= max(x) and min(y) - 1 <= b <= max(y) + 1 for a, b in tiles) and n == 8192


def test_the_name_shown_leads_back_to_the_line(region):
    """The viewer finds the pieces from the row's name alone: every row's name gives the key it was built from."""
    for r in lineindex.build("r", BBOX)["rows"]:
        assert linenames.row_key(r[0], r[1]), r


def test_long_trail_bridges_a_longer_gap():
    import numpy as np
    import shapely
    a, b = shapely.linestrings([[0, 0], [40000, 0]]), shapely.linestrings([[48000, 0], [90000, 0]])
    short = shapely.linestrings([[98000, 0], [99000, 0]])                             # a namesake 8 km on
    lab = lineindex._clusters(np.array([a, b, short]), np.array([True] * 3), "= long")
    assert lab[0] == lab[1] != lab[2]
    lab = lineindex._clusters(np.array([a, b, short]), np.array([True] * 3), "tr 12")  # numbers: per forest, no bridging
    assert len(set(lab)) == 3
    assert set(lineindex._clusters(np.array([a, b, short]), np.array([False] * 3), "us 89")) == {0}
    keys = "= florida keys overseas heritage"                                    # signed on and off for 100 miles
    bits = np.array([shapely.linestrings([[x, 0], [x + 1000, 0]]) for x in (0, 15000, 38000, 70000)])
    assert list(lineindex._clusters(bits, np.array([True] * 4), keys)) == [0, 0, 0, 1]
    assert len(set(lineindex._clusters(bits, np.array([True] * 4), "= bear creek"))) == 4
    assert len(set(lineindex._clusters(bits, np.array([True] * 4), "= heritage"))) == 4   # one in every town


def test_names_json_carries_the_lines_and_old_readers_still_read_it(region):
    p, n = search.write("r", region / "pack", BBOX)
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["version"] == 1 and len(d["tiles"]) % 2 == 0 and n == len(d["names"])
    kinds = [k for k, _ in d["kinds"]]
    assert {"highway", "road", "track", "trail"} <= set(kinds)
    for r in d["names"]:
        if kinds[r[1]] in ("highway", "road", "track", "trail"):
            w, s, e, n_ = r[4:8]                                                       # where viewers before 0062 look
            assert w <= r[2] <= e and s <= r[3] <= n_ and isinstance(r[8], list) and isinstance(r[9], int)


def test_viewer_lines_file_is_named_after_the_land_archive(region):
    pack = region / "pack"
    pack.mkdir()
    (pack / "manifest.json").write_text(json.dumps({"region": {"bbox": BBOX}, "files": [
        {"path": "tiles/land.pmtiles", "sha256": "ab" * 32}]}), encoding="utf-8")
    p, n = search.viewer_lines("r", pack, region / "lines")
    assert p.name == "r-abababababab.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    assert n == len(d["names"]) and all(len(r) == 6 and isinstance(r[4], list) for r in d["names"])


RELEASED = [p["id"] for p in json.loads((ROOT / "src/gisnav/viewer/packs.json").read_text(encoding="utf-8"))["packs"]]


@pytest.mark.parametrize("pack", RELEASED)
def test_every_released_pack_has_its_lines(pack):
    """A pack in the viewer's packs.json was built before 0062 or carries the rows itself: with neither, its roads would
    be missing from Find. After a land rebuild without them: python -m gisnav.search --lines <region>."""
    mp = paths.PACKS / pack / "manifest.json"
    files = list((ROOT / "src/gisnav/viewer/lines").glob(f"{pack}-*.json"))
    assert len(files) == 1, files
    if not mp.exists():
        pytest.skip(f"packs/{pack} is not on this machine")
    names = paths.PACKS / pack / "search" / "names.json"
    if names.exists() and "tiles" in json.loads(names.read_text(encoding="utf-8")):
        return
    sha = next(f["sha256"] for f in json.loads(mp.read_text(encoding="utf-8"))["files"] if f["path"] == "tiles/land.pmtiles")
    assert files[0].name == f"{pack}-{sha[:12]}.json"
    assert files[0].stat().st_size < 8e6


def test_search_module_runs_as_a_command():
    r = subprocess.run([sys.executable, "-m", "gisnav.search", "--help"], capture_output=True, text=True,
                       env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")})
    assert r.returncode == 0 and "--lines" in r.stdout
