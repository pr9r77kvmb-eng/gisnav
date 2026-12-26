"""Depth warnings (decision 0061): where they are, that they change no depth, and the router's caution."""
import json

import numpy as np
import pytest
import shapely

from gisnav import depthwarn as D
from gisnav import paths, style


def test_runs_and_route_tiles():
    assert D.runs(np.array([[0, 1, 1], [1, 0, 1]])) == [1, 3, 5, 1]
    m = np.zeros((D.N, D.N), bool)
    m[513, 1027] = True                                    # z13 pixel -> z12 cell (513, 256) of tile (+2, +1)
    assert D.route_tiles({(144, 219): m}) == {f"{144 * 8 + 2}/{219 * 8 + 1}": [0 * 256 + 1, 1]}


def test_sieve_drops_specks():
    m = np.zeros((50, 50), bool)
    m[2:4, 2:4] = m[20:24, 20:24] = True
    assert D.sieve(m).sum() == 16


def test_the_curated_list():
    f = D.listed("bahamas")
    assert {x["properties"]["kind"] for x in f} == {"heads", "shoals"} and set(D.LABELS) == set(D.KINDS)
    for x in f:
        assert x["properties"]["src"] in {"ho-26b", "noaa-enc"} and x["properties"]["why"]
        assert shapely.geometry.shape(x["geometry"]).is_valid
    heads = shapely.geometry.shape(next(x for x in f if x["properties"]["kind"] == "heads")["geometry"])
    assert heads.within(shapely.box(-77.15, 24.25, -76.5, 25.05))        # the North Exuma bank only


def test_the_second_opinion_is_off():
    from gisnav import sdb
    sdb.use("bahamas")
    assert sdb.settings().second_opinion is False          # failed its test: a change needs a new one (0061)


def test_no_warning_on_the_owners_own_lines():
    own = D.own_lines("bahamas")
    ids = [x["id"] for x in json.loads((paths.REPO / "curated/bahamas-channels-owner.geojson").read_text(encoding="utf-8"))["features"]]
    assert own is not None and any(i.startswith("own-") for i in ids)
    x0, y0, x1, y1 = own.bounds
    c = (x0, y0, x0 + (x1 - x0), y0 + (x1 - x0))
    assert D.burn([own], c, 400).any()


def test_style_says_that_no_tint_is_not_checked():
    st = style.compose("x", "day", {D.LAYER: {"vector_layers": [D.SOURCE_LAYER]}})
    ly = [x for x in st["layers"] if x.get("source") == D.LAYER]
    assert {x["id"] for x in ly} == {"sdb-warning", "sdb-warning-imagery", "sdb-warning-edge", "sdb-warning-label"}
    for x in ly:
        assert x["metadata"]["gisnav:inferred"] is True and "without the tint is not checked" in x["metadata"]["gisnav:inferred-note"]
    assert [x["id"] for x in ly if x["metadata"].get("gisnav:over-imagery")] == ["sdb-warning-imagery"]


def test_ship(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    pack = tmp_path / "pack"
    assert D.ship("r", pack) is None
    (paths.work("r", D.LAYER) / D.ROUTE_FILE).write_text(json.dumps({"format": D.FORMAT, "z": 12, "kinds": [{"id": "heads", "note": "n", "tiles": {}}]}))
    e = D.ship("r", pack)
    assert e["kinds"] == ["heads"] and (pack / e["file"]).exists()
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    import jsonschema
    jsonschema.validate(e, schema["properties"]["routing"]["properties"]["warnings"])
    (paths.work("r", D.LAYER) / D.ROUTE_FILE).unlink()
    assert D.ship("r", pack) is None and not (pack / "routing" / D.ROUTE_FILE).exists()


# ---------------------------------------------------------------- the router

pytest.importorskip("playwright.sync_api")
from test_waterrouting_js import EAST, WEST, _ll, _tiles, page  # noqa: E402,F401

RUN = """async ([tiles, a, b, d, box, opt, code]) => {
  const dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)), WR = window.WR, T = 256;
  const depth = new WR.Depth(async (z, x, y) => {
    const t = tiles[`${z}/${x}/${y}`] ? dec(tiles[`${z}/${x}/${y}`]) : null;
    if (!t || z !== WR.ZF || !code) return t;
    const u = new Uint8Array(Math.max(t.length, 2 * T * T)); u.set(t); u.fill(code, T * T, 2 * T * T); return u; });
  let f = null;
  if (box) {                                       // [w, s, e, n] as z12 cells
    const [x0, y0] = WR.globalCell(box[0], box[3], 12), [x1, y1] = WR.globalCell(box[2], box[1], 12), by = {};
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) (by[`${x >> 8}/${y >> 8}`] ??= []).push((y & 255) * T + (x & 255), 1);
    f = { z: 12, kinds: [{ id: 'shoals', note: 'none here', tiles: {} }, { id: 'heads', note: 'Coral heads', tiles: by }] };
  }
  if (box === 'fail') depth.warnings(Promise.reject(new Error('no file'))); else if (box !== undefined) depth.warnings(f);
  const r = await WR.routeLeg(depth, a, b, d, opt || {});
  return { coords: r.coords, warn: r.warn, thin: r.thin, km: r.coords ? WR.lineKm(r.coords) : 0, shallow: r.shallow_km };
}"""


def _go(page, a, b, box, opt=None, code=7):  # noqa: F811
    pg, errors = page
    r = pg.evaluate(RUN, [_tiles(), a, b, 4, box, opt, code])
    assert errors == []
    return r


A, B = _ll(130, 25), _ll(130, 95)


def _box(p, q, pad=.0002):
    return [min(p[0], q[0]) - pad, min(p[1], q[1]) - pad, max(p[0], q[0]) + pad, max(p[1], q[1]) + pad]


def test_warned_water_is_dashed_and_counted_by_kind(page):  # noqa: F811
    r = _go(page, WEST, EAST, _box(WEST, EAST, .01))
    assert [w["id"] for w in r["warn"]] == ["heads"] and r["warn"][0]["note"] == "Coral heads"
    assert r["warn"][0]["km"] == pytest.approx(r["km"], rel=.05) and r["thin"]


def test_a_warning_never_closes_a_way(page):  # noqa: F811
    a, b = _go(page, WEST, EAST, None), _go(page, WEST, EAST, _box(WEST, EAST, .01))
    assert b["coords"] and b["shallow"] == a["shallow"] == 0 and b["km"] < 1.02 * a["km"]


@pytest.mark.parametrize("box,opt,code", [(None, None, 7), (True, {"warnings": False}, 7), (True, None, 4)])
def test_without_warnings_or_on_a_charted_depth_nothing_changes(page, box, opt, code):  # noqa: F811
    r = _go(page, A, B, _box(A, B, .01) if box else None, opt, code)
    o = _go(page, A, B, None, None, code)
    assert r["coords"] == o["coords"] and r["warn"] == [] and r["thin"] == o["thin"]


def test_route_panel_names_the_reason(page):  # noqa: F811
    pg, _ = page
    t = pg.evaluate("""async () => { const P = await import('./plan.js');
      const leg = { water: true, dist_m: 3704, warn: [{ id: 'heads', note: 'Coral heads, not all shown, go by eye', km: 1.852 }] };
      return P.waterText(P.totals([leg, leg]), 3, 4).notes; }""")
    assert t == ["Coral heads, not all shown, go by eye (yellow): 2.00 nm (3.70 km)"]
