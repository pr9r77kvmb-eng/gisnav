"""One short channel line north of Great Isaac, approved by the owner on 2026-12-28, so that Nassau - Bimini works.

    python scripts/oneoff/great_isaac_line_2026_12_28.py

Adds one owner line to curated/bahamas-channels-owner.geojson: due east at 26.0947 N across the 500 m without a depth between
the charted deep water (west) and the GEBCO deep water (east), with about 55 m in the water on either side. No depth is
stated; the next Bahamas build opens the gap (gisnav.deepwater.bridge, plane-1 code 11 "bridged, inferred"). Running it
again changes nothing.
"""
from __future__ import annotations

import json

from gisnav import paths

CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
DAY = "2026-12-28"
FILE = "owner chat 2026-12-28 (one line north of Great Isaac)"
ID = "own-great-isaac-north"
LINE = [[-78.9005, 26.0947], [-78.8943, 26.0947]]
NOTE = ("Owner, 2026-12-28: \"Yes to all\", to: \"Bahamas: add a line of about 500 m north of Great Isaac, marked 'inferred', so "
        "Nassau to Bimini works in the next map\". Position from the trial of task #1228. About 500 m of it has no depth of ours, "
        "\"bridged, inferred\" where the build opens it: charted deeper than 82 ft on the west side, 205 m or deeper in the gap by GEBCO.")


def main() -> None:
    owner = json.loads(CUR.read_text(encoding="utf-8"))
    f = {"type": "Feature", "id": ID, "geometry": {"type": "LineString", "coordinates": LINE},
         "properties": {"id": ID, "kind": "owner-channel", "name": "North of Great Isaac", "note": NOTE, "depth_ft": None,
                        "depth_m": None, "source": "owner", "confidence": "owner", "from_candidate": None,
                        "candidate_source": None, "edited": False, "updated": DAY, "imported": DAY,
                        "caution": "bridged, inferred"}}
    owner["features"] = sorted([x for x in owner["features"] if x["id"] != ID] + [f], key=lambda x: x["id"])
    imp = {"file": FILE, "exported": None, "candidates_build": None, "imported": DAY, "accepted": 0, "rejected": 0, "drawn": 1,
           "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0}
    owner["imports"] = [i for i in owner["imports"] if i.get("file") != FILE] + [imp]
    CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{ID} written to {CUR}")


if __name__ == "__main__":
    main()
