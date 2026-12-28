"""Two short channel lines, off Andros Town and off Chub Cay, approved by the owner on 2026-12-28 (owner item 92), so that
Nassau - Andros Town and Nassau - Chub Cay work directly.

    python scripts/oneoff/andros_town_chub_cay_lines_2026_12_28.py

Adds two owner lines to curated/bahamas-channels-owner.geojson, each straight across the strip without a depth between the
satellite depths outside the reef and the GEBCO deep water, with about 60 m in the water on either side. No depth is stated;
the next Bahamas build opens the gaps (gisnav.deepwater.bridge, plane-1 code 11 "bridged, inferred"). Both passed the checks
of the 14 lines (#1220) before they went in. Why exactly there: docs/research/2026-12-28-next-bahamas-build-routing.md.
Running it again changes nothing.
"""
from __future__ import annotations

import json

from gisnav import paths

CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
DAY = "2026-12-28"
FILE = "owner chat 2026-12-28 (owner item 92: two lines off Andros Town and Chub Cay)"
OWNER = ("Owner, 2026-12-28: \"Yes\", to: \"May I add the two lines, marked \"bridged, inferred\", off Andros Town and Chub Cay to the next "
         "Bahamas build if they pass those checks\" (owner item 92). ")
LINES = {
    "own-andros-town-east": (
        "Off Andros Town", [[-77.7436, 24.7393], [-77.7370, 24.7393]],
        "About 560 m of it has no depth of ours, \"bridged, inferred\" where the build opens it: 31 ft on our satellite depths on the "
        "bank side (dark water, no bottom seen), GEBCO 11 m at the bank edge, then 58 m, then 205 m (predicted from satellite gravity, "
        "nobody sounded there)."),
    "own-chub-cay-southwest": (
        "Off Chub Cay", [[-77.9388, 25.4068], [-77.9464, 25.4040]],
        "About 700 m of it has no depth of ours, \"bridged, inferred\" where the build opens it: 41 ft or deeper on our satellite depths on "
        "the bank side, 16 m by laser within 250 m, GEBCO 13 m at the bank edge, then 449 m."),
}


def main() -> None:
    owner = json.loads(CUR.read_text(encoding="utf-8"))
    new = [{"type": "Feature", "id": i, "geometry": {"type": "LineString", "coordinates": line},
            "properties": {"id": i, "kind": "owner-channel", "name": name, "note": OWNER + note, "depth_ft": None, "depth_m": None,
                           "source": "owner", "confidence": "owner", "from_candidate": None, "candidate_source": None,
                           "edited": False, "updated": DAY, "imported": DAY, "caution": "bridged, inferred"}}
           for i, (name, line, note) in LINES.items()]
    owner["features"] = sorted([x for x in owner["features"] if x["id"] not in LINES] + new, key=lambda x: x["id"])
    imp = {"file": FILE, "exported": None, "candidates_build": None, "imported": DAY, "accepted": 0, "rejected": 0, "drawn": len(new),
           "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0}
    owner["imports"] = [i for i in owner["imports"] if i.get("file") != FILE] + [imp]
    CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{', '.join(LINES)} written to {CUR}")


if __name__ == "__main__":
    main()
