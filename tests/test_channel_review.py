"""Decision 0048: the Bahamas channel review. The importer of the owner's exported file (gisnav.channel_review), the
owner kinds in the Channels layer and the router's channel geometry (gisnav.channels), the committed candidates file,
and the review page's export format end to end (viewer/review.js in headless Chromium -> the importer)."""
import json
import math
import threading
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Point, box

from gisnav import channel_review as CR
from gisnav import channels as CH
from gisnav import serve

FIXTURE = Path(__file__).parent / "fixtures" / "pack-root"
LINE = [[-77.85, 26.63], [-77.80, 26.58], [-77.70, 26.45]]


def export(features, **meta):
    m = {"format": CR.FORMAT_EXPORT, "region": "bahamas", "candidates_build": "abc", "exported": "2026-12-04T10:00:00Z"}
    m.update(meta)
    return {"type": "FeatureCollection", "gisnav_review": m, "features": features}


def item(rid, status, kind="channel", coords=LINE, origin="candidate", updated="2026-12-04T09:00:00Z", **p):
    geom = None
    if coords is not None:
        geom = {"type": "Point", "coordinates": coords} if kind == "waypoint" else {"type": "LineString",
                                                                                   "coordinates": coords}
    props = {"review_id": rid, "origin": origin, "status": status, "kind": kind, "updated": updated,
             "candidate_source": "router" if origin == "candidate" else None}
    props.update(p)
    return {"type": "Feature", "geometry": geom, "properties": props}


# ---------------------------------------------------------------- export validation

def test_parse_export_rejects_bad_files():
    with pytest.raises(CR.ExportError, match="format"):
        CR.parse_export({"type": "FeatureCollection", "features": []})
    with pytest.raises(CR.ExportError, match="region"):
        CR.parse_export(export([], region="south-florida"))
    with pytest.raises(CR.ExportError, match="review_id"):
        CR.parse_export(export([item("Bad Id!", "accepted")]))
    with pytest.raises(CR.ExportError, match="outside the Bahamas"):
        CR.parse_export(export([item("rt-x", "accepted", coords=[[-60.0, 26.0], [-60.1, 26.1]])]))
    with pytest.raises(CR.ExportError, match="at least 2"):
        CR.parse_export(export([item("rt-x", "accepted", coords=[[-77.8, 26.6]])]))
    with pytest.raises(CR.ExportError, match="must be a Point"):
        CR.parse_export(export([item("wp-x", "accepted", kind="waypoint", coords=None) | {
            "geometry": {"type": "LineString", "coordinates": LINE}}]))
    with pytest.raises(CR.ExportError, match="status"):
        CR.parse_export(export([item("rt-x", "maybe")]))
    with pytest.raises(CR.ExportError, match="depth_ft"):
        CR.parse_export(export([item("rt-x", "accepted", depth_ft=-3)]))
    with pytest.raises(CR.ExportError, match="not allowed"):
        CR.parse_export(export([item("rt-x", "accepted") | {
            "geometry": {"type": "Polygon", "coordinates": [LINE + [LINE[0]]]}}]))
    # rejected and pending items need no geometry; positions are rounded to 6 decimals
    its = CR.parse_export(export([item("rt-a", "rejected", coords=None),
                                  item("rt-b", "accepted", coords=[[-77.1234567, 26.1], [-77.2, 26.2]])]))
    assert its[0]["geometry"] is None and its[1]["geometry"]["coordinates"][0] == [-77.123457, 26.1]


# ---------------------------------------------------------------- merge semantics

def test_merge_accept_edit_reject_draw_note_and_confirm():
    items = CR.parse_export(export([
        item("rt-sweetings-moores", "accepted", note="Deep sand all the way", depth_ft=7, edited=True),
        item("ais-bimini", "rejected", coords=None, note="Ferry track, too far out"),
        item("wp-galliot-cut", "accepted", kind="waypoint", coords=[-76.335, 24.0], candidate_source="research"),
        item("osm-0123456789", "accepted", candidate_source="osm-seamarks"),
        item("osm-aaaaaaaaaa", "accepted", kind="area", coords=None, candidate_source="osm-seamarks"),
        item("cut-dotham-cut", "pending", coords=None, note="Strong current here"),
        item("cut-rudder-cut", "pending", coords=None),
        item("own-abc-1", "drawn", kind="caution", origin="owner", note="High tide only", name="North shore cut"),
    ]))
    owner, n = CR.merge(CR.empty_owner(), items, {"exported": "x"}, "f.geojson", "2026-12-04")
    assert n == {"accepted": 4, "rejected": 1, "drawn": 1, "deleted": 0, "notes": 1, "withdrawn": 0,
                 "older_skipped": 0, "stale_skipped": 0}
    feats = {f["id"]: f for f in owner["features"]}
    assert set(feats) == {"rt-sweetings-moores", "wp-galliot-cut", "own-abc-1"}
    rt = feats["rt-sweetings-moores"]["properties"]
    assert rt["kind"] == "owner-channel" and rt["source"] == "owner" and rt["confidence"] == "owner"
    assert rt["from_candidate"] == "rt-sweetings-moores" and rt["candidate_source"] == "router" and rt["edited"]
    assert rt["depth_ft"] == 7 and rt["depth_m"] == 2.13 and rt["note"] == "Deep sand all the way"
    assert feats["wp-galliot-cut"]["geometry"] == {"type": "Point", "coordinates": [-76.335, 24.0]}
    assert feats["wp-galliot-cut"]["properties"]["kind"] == "owner-waypoint"
    own = feats["own-abc-1"]["properties"]
    assert own["kind"] == "owner-caution" and own["from_candidate"] is None and own["name"] == "North shore cut"
    # an unedited OSM line or polygon is confirmed, not copied (it stays OSM data in the layer)
    assert {c["candidate_id"] for c in owner["confirmed_candidates"]} == {"osm-0123456789", "osm-aaaaaaaaaa"}
    assert [c["candidate_id"] for c in owner["rejected_candidates"]] == ["ais-bimini"]
    assert owner["notes"] == [{"review_id": "cut-dotham-cut", "note": "Strong current here",
                               "updated": "2026-12-04T09:00:00Z"}]
    assert CR.reviewed_ids(owner) == {"rt-sweetings-moores": "accepted", "wp-galliot-cut": "accepted",
                                      "osm-0123456789": "accepted", "osm-aaaaaaaaaa": "accepted",
                                      "ais-bimini": "rejected"}


def test_merge_later_file_wins_and_older_items_are_skipped():
    first = CR.parse_export(export([item("rt-a", "accepted", updated="2026-12-04T09:00:00Z"),
                                    item("own-x", "drawn", origin="owner", updated="2026-12-04T09:00:00Z")]))
    owner, _ = CR.merge(CR.empty_owner(), first, {}, "1.geojson", "2026-12-04")
    # the owner changes their mind on the phone: reject rt-a, delete the drawn line
    second = CR.parse_export(export([item("rt-a", "rejected", coords=None, updated="2026-12-05T09:00:00Z"),
                                     item("own-x", "deleted", origin="owner", coords=None,
                                          updated="2026-12-05T09:00:00Z")]))
    owner, n = CR.merge(owner, second, {}, "2.geojson", "2026-12-05")
    assert owner["features"] == [] and [c["candidate_id"] for c in owner["rejected_candidates"]] == ["rt-a"]
    assert n["rejected"] == 1 and n["deleted"] == 1
    # an older export sent again does not undo the later verdict
    owner, n = CR.merge(owner, first, {}, "1.geojson", "2026-12-06")
    assert n["older_skipped"] == 2 and owner["features"] == []
    assert len(owner["imports"]) == 3


def test_merge_undecide_withdraws_and_raw_accept_keeps_moved_points():
    moved = [[-77.85, 26.63], [-77.81, 26.59], [-77.70, 26.45]]
    owner, _ = CR.merge(CR.empty_owner(), CR.parse_export(export([
        item("rt-a", "accepted", coords=moved, edited=True), item("rt-b", "accepted"),
        item("rt-c", "rejected", coords=None)])), {}, "1", "2026-12-04")
    # a later file from a phone that lost its review: a plain accept of the raw candidate with a depth
    owner, _ = CR.merge(owner, CR.parse_export(export([
        item("rt-a", "accepted", depth_ft=6, updated="2026-12-05T00:00:00Z")])), {}, "2", "2026-12-05")
    a = next(f for f in owner["features"] if f["id"] == "rt-a")
    assert a["geometry"]["coordinates"] == moved and a["properties"]["edited"] and a["properties"]["depth_ft"] == 6
    # Undecide on the phone (pending, no note) withdraws an accept and a reject
    owner, n = CR.merge(owner, CR.parse_export(export([
        item("rt-b", "pending", coords=None, updated="2026-12-06T00:00:00Z"),
        item("rt-c", "pending", coords=None, updated="2026-12-06T00:00:00Z")])), {}, "3", "2026-12-06")
    assert n["withdrawn"] == 2 and [f["id"] for f in owner["features"]] == ["rt-a"] and not owner["rejected_candidates"]
    # a verdict on a candidate no longer built, with no geometry, is skipped, not an error
    its = CR.parse_export(export([item("rt-gone", "accepted", coords=None, stale=True)]))
    owner, n = CR.merge(owner, its, {}, "4", "2026-12-07")
    assert n["stale_skipped"] == 1


def test_osm_line_turned_caution_is_copied_and_superseded():
    line = LineString(LINE)
    oid = CR.geom_key("osm", line)
    owner, n = CR.merge(CR.empty_owner(), CR.parse_export(export([
        item(oid, "accepted", kind="caution", candidate_source="osm-seamarks")])), {}, "1", "2026-12-04")
    assert n["accepted"] == 1 and not owner["confirmed_candidates"]
    assert owner["features"][0]["properties"]["kind"] == "owner-caution"
    rows = [CH._row("osm-track", "T", None, "osm-seamarks", "community", line)]
    o, _ = CH.owner_rows((-80, 20, -72, 28), owner)
    CH.mark_owner_review(rows + o, owner)
    assert rows[0]["owner_review"] == "superseded"
    assert CH.routed_geoms(gpd.GeoDataFrame(rows + o, geometry="geometry", crs=4326)) == []   # neither is routed


def test_accepting_the_raw_candidate_keeps_moved_points_and_their_caution():
    """A line extended to deep water (owner item 90) says so in its caution; a later plain "yes" keeps both."""
    owner, _ = CR.merge(CR.empty_owner(), CR.parse_export(export([item("cut-a", "accepted", edited=True)])), {}, "a", "2026-12-04")
    owner["features"][0]["properties"]["caution"] = "outer end bridged, inferred"
    again, _ = CR.merge(owner, CR.parse_export(export([item("cut-a", "accepted", coords=[[-77.8, 26.6], [-77.7, 26.7]])])), {}, "b", "2026-12-05")
    f = again["features"][0]
    assert f["geometry"] == owner["features"][0]["geometry"] and f["properties"]["caution"] == "outer end bridged, inferred"


def test_import_file_writes_a_stable_owner_file(tmp_path):
    src = tmp_path / "bahamas-channel-review-2026-12-04-1000.geojson"
    src.write_text(json.dumps(export([item("rt-b", "accepted"), item("rt-a", "accepted")])), encoding="utf-8")
    out = tmp_path / "curated" / "bahamas-channels-owner.geojson"
    CR.import_file(src, out, today="2026-12-04", log=lambda *a: None)
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["format"] == CR.FORMAT_OWNER and [f["id"] for f in d["features"]] == ["rt-a", "rt-b"]
    before = [f for f in d["features"]]
    CR.import_file(src, out, today="2026-12-04", log=lambda *a: None)     # same file again: same features
    d2 = json.loads(out.read_text(encoding="utf-8"))
    assert d2["features"] == before and len(d2["imports"]) == 2
    bad = tmp_path / "bad.geojson"
    bad.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
    assert CR.main(["import", str(bad), "--out", str(out)]) == 2


# ---------------------------------------------------------------- Channels layer and router

def owner_doc():
    return {"type": "FeatureCollection", "format": CR.FORMAT_OWNER, "imports": [{"imported": "2026-12-04"}],
            "confirmed_candidates": [], "rejected_candidates": [], "notes": [], "features": [
                {"type": "Feature", "id": "rt-a", "geometry": {"type": "LineString", "coordinates": LINE},
                 "properties": {"id": "rt-a", "kind": "owner-channel", "name": "Bank route", "depth_m": 2.13,
                                "note": "n"}},
                {"type": "Feature", "id": "own-c", "geometry": {"type": "LineString", "coordinates": LINE},
                 "properties": {"id": "own-c", "kind": "owner-caution", "name": None, "depth_m": None}},
                {"type": "Feature", "id": "wp-w", "geometry": {"type": "Point", "coordinates": [-77.8, 26.6]},
                 "properties": {"id": "wp-w", "kind": "owner-waypoint", "name": "W", "depth_m": None}}]}


def test_owner_rows_and_routing_geometry():
    rows, date = CH.owner_rows((-80, 20, -72, 28), owner_doc())
    assert date == "2026-12-04"
    assert [r["kind"] for r in rows] == ["owner-channel", "owner-caution", "owner-waypoint"]
    assert all(r["source"] == "owner" and r["confidence"] == "owner" for r in rows)
    assert rows[0]["depth_ft"] == 7.0 and rows[0]["note"] == "n"
    assert CH.owner_rows((0, 0, 1, 1), owner_doc())[0] == []                     # outside the box
    g = gpd.GeoDataFrame(rows, geometry="geometry", crs=4326)
    geoms = CH.routed_geoms(g)
    assert len(geoms) == 1                                   # the owner channel only: caution and waypoint not routed
    # buffered TRACK_M on the ground, like a recommended track
    lat = 26.6
    width_m = geoms[0].area / gpd.GeoSeries([LineString(LINE)], crs=4326).to_crs(3857).length.iloc[0]
    assert 2 * CH.TRACK_M / math.cos(math.radians(lat)) * 0.8 < width_m < 2 * CH.TRACK_M / math.cos(math.radians(lat)) * 1.2


def test_owner_verdicts_on_osm_and_enc_features():
    osm = CH._row("osm-fairway", "F", None, "osm-seamarks", "community", box(-77.81, 26.6, -77.8, 26.61))
    osm2 = CH._row("osm-track", "T", None, "osm-seamarks", "community", LineString(LINE))
    enc = CH._row("fairway", None, None, "noaa-enc", "official", box(-79.3, 25.7, -79.29, 25.71))
    doc = owner_doc()
    doc["confirmed_candidates"] = [{"candidate_id": CR.geom_key("osm", osm["geometry"])}]
    doc["rejected_candidates"] = [{"candidate_id": CR.geom_key("osm", osm2["geometry"])},
                                  {"candidate_id": CR.geom_key("enc", enc["geometry"])}]
    rows = [osm, osm2, enc]
    assert CH.mark_owner_review(rows, doc) == 3
    assert [r.get("owner_review") for r in rows] == ["confirmed", "rejected", "rejected"]
    geoms = CH.routed_geoms(gpd.GeoDataFrame(rows, geometry="geometry", crs=4326))
    assert len(geoms) == 2                     # the rejected OSM track is not routed; the ENC fairway still is
    # the key survives a float round trip through GeoJSON (6 decimals)
    back = shapely.geometry.shape(json.loads(shapely.to_geojson(shapely.set_precision(osm2["geometry"], 1e-6))))
    assert CR.geom_key("osm", back) == CR.geom_key("osm", osm2["geometry"])


def test_owner_kinds_are_styled_and_have_a_source_entry():
    frag = json.loads((Path(CH.__file__).parent / "style" / "fragments" / "channels.json").read_text(encoding="utf-8"))
    kinds = json.dumps([l["filter"] for l in frag["layers"]])
    for k in CH.OWNER_KINDS:
        assert k in kinds
    e = CH.source_entries({"by_source": {"owner": 3}, "owner_edition": "2026-12-04"}, None)[0]
    assert e["id"] == "owner" and e["edition_date"] == e["retrieved"] == "2026-12-04"


# ---------------------------------------------------------------- helpers and the committed candidates

def test_grid_path_goes_around_land_and_simplify_keeps_ends():
    cost = np.ones((20, 20))
    cost[0:15, 10] = np.inf                       # a wall with a gap at the bottom
    p = CR.grid_path(cost, (0, 0), (0, 19))
    assert p[0] == (0, 0) and p[-1] == (0, 19) and max(r for r, _ in p) >= 15
    assert all(np.isfinite(cost[q]) for q in p)
    cost[:, 10] = np.inf
    assert CR.grid_path(cost, (0, 0), (0, 19)) is None
    s = CR.simplify_ll([[-77.0, 26.0], [-76.99999, 26.00001], [-76.9, 26.0]], 10)
    assert s[0] == [-77.0, 26.0] and s[-1] == [-76.9, 26.0] and len(s) == 2


def test_committed_candidates_file():
    d = json.loads(CR.VIEWER_FILE.read_text(encoding="utf-8"))
    meta = d["gisnav_review"]
    assert meta["format"] == CR.FORMAT_CANDIDATES and meta["region"] == "bahamas" and len(meta["build"]) == 12
    assert meta["attribution"] and "OpenStreetMap" in meta["attribution"]
    areas = {a["id"] for a in meta["areas"]}
    assert {"sweetings-moores", "bimini-cat-cay", "andros-nicholls", "calabash-cay", "exumas", "berry-islands",
            "abaco", "eleuthera"} <= areas
    ids = [f["id"] for f in d["features"]]
    assert len(ids) == len(set(ids)) and all(CR.ID_RE.match(i) for i in ids)
    for f in d["features"]:
        p = f["properties"]
        assert p["source"] and p["confidence"] and p["reason"] and p["kind"] in ("channel", "cut", "waypoint", "area",
                                                                                   "caution")
        assert f["geometry"]["type"] in ("LineString", "Point", "Polygon", "MultiPolygon")
    srcs = {f["properties"]["source"] for f in d["features"]}
    assert {"router", "depth-cut", "research", "nga-pub147"} <= srcs
    # every test area has at least one candidate line
    for a in ("sweetings-moores", "bimini-cat-cay", "andros-nicholls", "calabash-cay"):
        assert any(f["properties"]["area"] == a and f["geometry"]["type"] == "LineString" for f in d["features"]), a
    assert CR.VIEWER_FILE.stat().st_size < 400_000


# ---------------------------------------------------------------- the review page, end to end

class _Server:
    def __init__(self, app):
        import uvicorn
        self.sock = serve._bind("127.0.0.1", 0)
        self.port = self.sock.getsockname()[1]
        self.server = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True)

    def __enter__(self):
        self.thread.start()
        t0 = time.time()
        while not self.server.started:
            if time.time() - t0 > 10:
                raise RuntimeError("server did not start")
            time.sleep(0.05)
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, *a):
        self.server.should_exit = True
        self.thread.join(10)


def test_review_page_export_round_trip(tmp_path):
    """Phone viewport: open the review mode, accept / move / reject / draw / annotate through the page's own API and
    buttons, reload (the review stays on the phone), export through the download path, import the file."""
    import shutil
    pw_api = pytest.importorskip("playwright.sync_api")
    packs = tmp_path / "packs"
    shutil.copytree(FIXTURE, packs)
    with _Server(serve.create_app(packs_dir=packs)) as url, pw_api.sync_playwright() as pw:
        try:
            br = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"chromium not installed for playwright: {e}")
        ctx = br.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                             device_scale_factor=2, accept_downloads=True)
        # A fresh review: the committed candidates file carries the owner's verdicts (property reviewed, from the
        # 2026-12-04 import), which would make every candidate start accepted or rejected. Serve a copy without them.
        fresh = json.loads(CR.VIEWER_FILE.read_text(encoding="utf-8"))
        for f in fresh["features"]:
            f["properties"].pop("reviewed", None)
        ctx.route("**/review/bahamas-channels.json",
                  lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(fresh)))
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/?sw=0&review=channels")
        page.wait_for_function("window.gisnav && window.gisnav.review && window.gisnav.review.active()", timeout=60000)
        assert page.locator("#review").is_visible()
        cand = fresh["features"]
        line = next(f for f in cand if f["properties"]["source"] == "router")
        other = next(f for f in cand if f["properties"]["source"] in ("depth-cut", "water-path", "ais-2023"))
        wp = next(f for f in cand if f["geometry"]["type"] == "Point")
        x0, y0 = line["geometry"]["coordinates"][1]
        page.evaluate("id => window.gisnav.review.select(id, true)", line["id"])
        assert page.locator("#rv-card h3").inner_text().startswith(line["properties"]["name"])
        page.click("#rv-accept")                                     # the button, not only the API
        assert page.get_attribute("#rv-accept", "aria-pressed") == "true"
        page.fill("#rv-note", "Deep sand all the way")      # saved as typed (input), no change event needed
        page.fill("#rv-depth", "7")
        page.click("#rv-edit")
        assert page.locator("#rv-editbar").is_visible()
        page.evaluate("([x, y]) => window.gisnav.review.moveVertex(1, x + 0.001, y)", [x0, y0])
        page.click("#rv-done")
        page.evaluate("id => { window.gisnav.review.select(id); window.gisnav.review.reject(); }", other["id"])
        page.evaluate("""([id, x, y]) => { const r = window.gisnav.review; r.select(id); r.moveVertex(0, x, y); r.accept(); }""",
                      [wp["id"], wp["geometry"]["coordinates"][0] + 0.002, wp["geometry"]["coordinates"][1]])
        moved_only = next(f for f in cand if f["geometry"]["type"] == "LineString" and f["id"] not in
                          (line["id"], other["id"]))
        page.evaluate("""([id, x, y]) => { const r = window.gisnav.review; r.select(id); r.moveVertex(0, x, y); }""",
                      [moved_only["id"], *moved_only["geometry"]["coordinates"][0]])
        page.click("#rv-draw-ca")
        page.evaluate("""() => { const r = window.gisnav.review; r.addDrawPoint(-79.27, 25.705); r.addDrawPoint(-79.26, 25.707); }""")
        page.click("#rv-dsave")
        page.evaluate("() => window.gisnav.review.setNote('High tide only', '')")
        counts = page.evaluate("window.gisnav.review.counts()")
        assert counts["accepted"] >= 2 and counts["rejected"] >= 1 and counts["drawn"] == 1
        # the review stays on the phone across a reload
        page.reload()
        page.wait_for_function("window.gisnav && window.gisnav.review && window.gisnav.review.active()", timeout=60000)
        assert page.evaluate("window.gisnav.review.counts()") == counts
        with page.expect_download() as dl:
            page.click("#rv-export")
        path = tmp_path / dl.value.suggested_filename
        dl.value.save_as(path)
        assert path.name.startswith("bahamas-channel-review-") and path.suffix == ".geojson"
        assert not errors, errors
        br.close()
    fc = json.loads(path.read_text(encoding="utf-8"))
    assert fc["gisnav_review"]["format"] == CR.FORMAT_EXPORT
    pend = [f["properties"] for f in fc["features"] if f["properties"]["review_id"] == moved_only["id"]]
    assert pend and pend[0]["status"] == "pending" and pend[0]["edited"]          # moved but not judged: exported
    assert fc["gisnav_review"]["candidates_build"] == json.loads(CR.VIEWER_FILE.read_text(encoding="utf-8"))[
        "gisnav_review"]["build"]
    out = tmp_path / "bahamas-channels-owner.geojson"
    n = CR.import_file(path, out, today="2026-12-04", log=lambda *a: None)
    assert n["accepted"] == 2 and n["rejected"] == 1 and n["drawn"] == 1
    d = json.loads(out.read_text(encoding="utf-8"))
    feats = {f["id"]: f for f in d["features"]}
    p = feats[line["id"]]["properties"]
    assert p["kind"] == "owner-channel" and p["edited"] and p["depth_ft"] == 7 and p["note"] == "Deep sand all the way"
    assert feats[line["id"]]["geometry"]["coordinates"][1] == [round(x0 + 0.001, 6), y0]
    assert feats[wp["id"]]["properties"]["kind"] == "owner-waypoint" and feats[wp["id"]]["properties"]["edited"]
    drawn = [f for f in d["features"] if f["properties"]["from_candidate"] is None]
    assert len(drawn) == 1 and drawn[0]["properties"]["kind"] == "owner-caution"
    assert drawn[0]["properties"]["note"] == "High tide only"
    assert drawn[0]["geometry"]["coordinates"] == [[-79.27, 25.705], [-79.26, 25.707]]
    assert [c["candidate_id"] for c in d["rejected_candidates"]] == [other["id"]]
    rows, _ = CH.owner_rows((-80, 20, -72, 28), d)
    assert sorted(r["kind"] for r in rows) == ["owner-caution", "owner-channel", "owner-waypoint"]
