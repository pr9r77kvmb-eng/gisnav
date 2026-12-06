"""Owner, 2026-12-06, chat: "add this route to the Bahamas router for Bimini to Morgan's bluff", with the GPX the owner
drew in the web viewer (tests/fixtures/owner-route-morgans-bluff-bimini-20261206.gpx, 14 points, drawn from Morgan's
Bluff, north Andros, to Bimini).

Adds the line to curated/bahamas-channels-owner.geojson as an owner-drawn owner-channel line (as an import of a line
the owner drew on the review page: id own-..., origin owner, edited true, no candidate). Positions as drawn, rounded
to 6 decimals (channel_review._check_coords). No depth: the owner stated none, and none of the owner's route lines
carries one (depth_ft null); a stated depth would also lift satellite-only water along it (depthconf.owner_lines),
which is not the owner's figure. So the line enters the router as a channel line (channel plane 4, routed like a
track) and as a GEBCO bridge line at DEEP (deepwater.bridge); on the 0.1.22 raster it crosses no no-data cell.

Usage: python scripts/oneoff/owner_route_morgans_bluff_2026_12_06.py [--write]
"""
import json
import re
import sys

from gisnav import paths

WRITE = "--write" in sys.argv
GPX = paths.REPO / "tests" / "fixtures" / "owner-route-morgans-bluff-bimini-20261206.gpx"
CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
FID = "own-bimini-morgans-bluff"

gpx = GPX.read_text(encoding="utf-8")
pts = [[round(float(lo), 6), round(float(la), 6)]
       for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]
drawn = re.search(r"<metadata>.*?<time>([^<]+)</time>", gpx).group(1)
assert len(pts) == 14, len(pts)

feat = {"type": "Feature", "id": FID, "geometry": {"type": "LineString", "coordinates": pts},
        "properties": {"id": FID, "kind": "owner-channel", "name": "Bimini - Morgan's Bluff across the Great Bahama Bank",
                       "note": ("Owner, 2026-12-06: \"add this route to the Bahamas router for Bimini to Morgan's "
                                "bluff\". Drawn by the owner in the web viewer (GPX \"Route 2026-12-06 1244\", 14 "
                                "points, Morgan's Bluff to Bimini; tests/fixtures/owner-route-morgans-bluff-bimini-"
                                "20261206.gpx), positions as drawn. No depth stated. On the 0.1.22 routing raster: "
                                "no land, hazard or no-data cell on the line; 0.5 km under 4 ft in short spots."),
                       "depth_ft": None, "depth_m": None, "source": "owner", "confidence": "owner",
                       "from_candidate": None, "candidate_source": None, "edited": True, "updated": drawn,
                       "imported": "2026-12-06"}}

owner = json.loads(CUR.read_text(encoding="utf-8"))
feats = {f["id"]: f for f in owner["features"]}
print(("replaces" if FID in feats else "adds"), FID, len(pts), "points, drawn", drawn)
feats[FID] = feat
owner["features"] = [feats[k] for k in sorted(feats)]
imp = {"file": "owner GPX 2026-12-06 (Bimini - Morgan's Bluff, drawn in the web viewer)", "exported": drawn,
       "candidates_build": None, "imported": "2026-12-06", "accepted": 0, "rejected": 0, "drawn": 1, "deleted": 0,
       "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0}
owner["imports"] = [i for i in owner["imports"] if i.get("file") != imp["file"]] + [imp]
if WRITE:
    CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print("wrote", CUR)
