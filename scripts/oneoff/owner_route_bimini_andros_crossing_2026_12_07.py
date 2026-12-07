"""Owner, 2026-12-06 evening (owner item 30 follow-up): the conductor sent the owner a zoom of the one red spot on the
4 ft Bimini -> Andros Town route (a one-cell column charted 0.1 m, CATZOC D, on the edge of ENC cell US3FL1CH at
78.1667 W) and offered "send a GPX or coordinates of the crossing you use, and I'll check that line against the pack".
The owner answered with a GPX drawn in the web viewer and no text
(tests/fixtures/owner-route-bimini-andros-crossing-20261207.gpx, "Route 2026-12-07 2055", 11 points, from 25.4745 N
78.4259 W east-south-east to 25.3638 N 78.1163 W; no <time> in its metadata).

Adds the line to curated/bahamas-channels-owner.geojson as an owner-drawn owner-channel line, the model of
owner_route_morgans_bluff_2026_12_06.py: id own-..., origin owner, edited true, no candidate; positions as drawn
through channel_review._check_coords (Bahamas box, 6 decimals). No depth: the owner stated none, and item 30's 4 ft is
a lower bound for the taps, not a depth for this line (a depth would also lift satellite-only water along it,
depthconf owner lift). updated = imported = 2026-12-07, the date in the GPX name, since the GPX carries no time.

Usage: python scripts/oneoff/owner_route_bimini_andros_crossing_2026_12_07.py [--write]
"""
import json
import re
import sys

from gisnav import paths
from gisnav.channel_review import _check_coords

WRITE = "--write" in sys.argv
GPX = paths.REPO / "tests" / "fixtures" / "owner-route-bimini-andros-crossing-20261207.gpx"
CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
FID = "own-bimini-andros-crossing"
DAY = "2026-12-07"

gpx = GPX.read_text(encoding="utf-8")
name = re.search(r"<metadata><name>([^<]+)</name>", gpx).group(1)
assert name == "Route 2026-12-07 2055", name
assert not re.search(r"<metadata>.*?<time>", gpx, re.S), "the GPX now carries a time: use it for updated"
pts = _check_coords({"type": "LineString", "coordinates": [
    [float(lo), float(la)] for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]})
assert len(pts) == 11, len(pts)

feat = {"type": "Feature", "id": FID, "geometry": {"type": "LineString", "coordinates": pts},
        "properties": {"id": FID, "kind": "owner-channel", "name": "Bimini - Andros crossing (Great Bahama Bank)",
                       "note": ("Owner, 2026-12-06 evening, owner item 30 follow-up: offered \"send a GPX or "
                                "coordinates of the crossing you use, and I'll check that line against the pack\" "
                                "after the one red spot on the 4 ft Bimini -> Andros Town route (the 0.1 m chart-edge "
                                "column at 78.1667 W), the owner answered with a GPX drawn in the web viewer and no "
                                "text (\"Route 2026-12-07 2055\", 11 points, 25.4745 N 78.4259 W east-south-east to "
                                "25.3638 N 78.1163 W; tests/fixtures/owner-route-bimini-andros-crossing-20261207.gpx), "
                                "positions as drawn. No depth stated. The GPX has no time: updated and imported are "
                                "the date in its name. The line crosses the 78.1667 W column; the owner's answer on "
                                "that column is task #308, not this line."),
                       "depth_ft": None, "depth_m": None, "source": "owner", "confidence": "owner",
                       "from_candidate": None, "candidate_source": None, "edited": True, "updated": DAY,
                       "imported": DAY}}

owner = json.loads(CUR.read_text(encoding="utf-8"))
feats = {f["id"]: f for f in owner["features"]}
print(("replaces" if FID in feats else "adds"), FID, len(pts), "points,", name)
feats[FID] = feat
owner["features"] = [feats[k] for k in sorted(feats)]
imp = {"file": "owner GPX 2026-12-07 (Bimini - Andros crossing, drawn in the web viewer)", "exported": None,
       "candidates_build": None, "imported": DAY, "accepted": 0, "rejected": 0, "drawn": 1, "deleted": 0,
       "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0}
owner["imports"] = [i for i in owner["imports"] if i.get("file") != imp["file"]] + [imp]
if WRITE:
    CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("wrote", CUR)
