"""The 14 channel lines the owner approved on 2026-12-28 (owner item 90), extended out to deep water exactly as proposed.

    python scripts/oneoff/channel_line_extensions_2026_12_28.py

Reads docs/research/2026-12-28-channel-line-extensions-proposal.geojson and adds the end point of each approved number to
its line in curated/bahamas-channels-owner.geojson (at the start for a line drawn from the sea inwards: Warderick Wells).
Not extended: 4 Nassau east, 16 Egg Island, 17 Harbour Island. No depth is stated; the next Bahamas build opens the gap
(gisnav.deepwater.bridge, plane-1 code 11 "bridged, inferred"). Running it again changes nothing.
"""
from __future__ import annotations

import json

from gisnav import paths

CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
PROPOSAL = paths.REPO / "docs" / "research" / "2026-12-28-channel-line-extensions-proposal.geojson"
APPROVED = (1, 2, 3, *range(5, 16))
CORAL = (1, 6)
DAY = "2026-12-28"
FILE = "owner chat 2026-12-28 (owner item 90: 14 lines out to deep water)"


def main() -> None:
    owner = json.loads(CUR.read_text(encoding="utf-8"))
    have = {f["id"]: f for f in owner["features"]}
    ids = []
    for x in json.loads(PROPOSAL.read_text(encoding="utf-8"))["features"]:
        q = x["properties"]
        if q["no"] not in APPROVED:
            continue
        assert q["verdict"] == "proposed", q["name"]
        f, (old, new) = have[q["extends"]], x["geometry"]["coordinates"]
        cs, p = f["geometry"]["coordinates"], f["properties"]
        ids.append(f["id"])
        if new not in (cs[0], cs[-1]):
            assert old in (cs[0], cs[-1]), q["name"]
            f["geometry"]["coordinates"] = [new, *cs] if cs[0] == old else [*cs, new]
        coral = " Coral heads, go by eye." if q["no"] in CORAL else ""
        p["note"] = (f"Owner, 2026-12-28: \"Agreed on recs\", to: extend the 14 lines that passed (owner item 90, this is line "
                     f"{q['no']}). Straight extension of {q['length_to_deep_m'] / 1000:.1f} km to the deep water, {q['way']}; "
                     f"{q['no_depth_of_ours_m']} m of it without a depth of ours, \"bridged, inferred\" where the build opens it.{coral}")
        p["caution"] = "outer end bridged, inferred" + ("; coral heads, go by eye" if coral else "")
        p["edited"], p["updated"], p["imported"] = True, DAY, DAY
    assert len(ids) == len(APPROVED)
    imp = {"file": FILE, "exported": None, "candidates_build": None, "imported": DAY, "accepted": 0, "rejected": 0, "drawn": 0,
           "deleted": 0, "notes": 0, "withdrawn": 0, "older_skipped": 0, "stale_skipped": 0, "edited": sorted(ids)}
    owner["imports"] = [i for i in owner["imports"] if i.get("file") != FILE] + [imp]
    CUR.write_text(json.dumps(owner, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(ids)} lines extended in {CUR}")


if __name__ == "__main__":
    main()
