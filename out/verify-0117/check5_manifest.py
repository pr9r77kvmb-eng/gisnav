"""verify-bahamas-0117 check 5: manifest, attribution and sizes of packs/bahamas (0.1.17).

Schema validation (schemas/manifest.schema.json), every listed file present with its size and sha256, files on disk
not in the manifest, total_bytes, a licence / attribution on every source a layer names, the routing entry, the
0.1.17 version, the pack size against 0.1.15 (last released; src/gisnav/viewer/packs.json; 0.1.16 was never
released) and the 2 GB budget. Writes out/verify-0117/check5.json.
"""
from __future__ import annotations

import hashlib
import json
import sys

from gisnav import paths

RELEASED_0115_BYTES = 1421242701      # src/gisnav/viewer/packs.json, bahamas 0.1.15 total_bytes
BUDGET = 2 * 1024 ** 3


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    root = paths.PACKS / "bahamas"
    m = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    rep = {"pack_version": m["pack_version"], "format_version": m["format_version"], "created": m["created"],
           "generator": m["generator"]}
    try:
        import jsonschema
        jsonschema.validate(m, json.loads(paths.SCHEMA.read_text(encoding="utf-8")))
        rep["schema"] = "valid"
    except Exception as e:  # noqa: BLE001
        rep["schema"] = f"INVALID: {str(e)[:400]}"
    files = m.get("files")
    entries = {}
    if isinstance(files, list):
        for f in files:
            entries[f.get("path") or f.get("file")] = f
    elif isinstance(files, dict):
        entries = files
    rep["files_listed"] = len(entries)
    bad = []
    total = 0
    for path, e in entries.items():
        p = root / path
        if not p.exists():
            bad.append({"path": path, "problem": "missing"})
            continue
        size = p.stat().st_size
        total += size
        want_size = e.get("size_bytes") if isinstance(e, dict) else None
        want_sha = e.get("sha256") if isinstance(e, dict) else None
        if want_size is not None and want_size != size:
            bad.append({"path": path, "problem": f"size {size} != {want_size}"})
        if want_sha and size > 0 and sha(p) != want_sha:
            bad.append({"path": path, "problem": "sha256 mismatch"})
    on_disk = {str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*") if p.is_file()}
    rep["files_not_in_manifest"] = sorted(on_disk - set(entries) - {"manifest.json"})[:50]
    rep["file_problems"] = bad
    rep["sum_listed_bytes"] = total
    rep["total_bytes"] = m.get("total_bytes")
    disk_total = sum((root / p).stat().st_size for p in on_disk)
    rep["disk_bytes"] = disk_total
    # layers: files exist, sizes match
    lay = []
    for L in m["layers"]:
        p = root / L["file"]
        ok = p.exists() and p.stat().st_size == L.get("size_bytes")
        lay.append({"id": L["id"], "mb": round(L.get("size_bytes", 0) / 1e6, 1), "ok": ok,
                    "sources": L.get("sources")})
    rep["layers"] = lay
    src_ids = {s["id"]: s for s in m["sources"]}
    named = {s for L in m["layers"] for s in (L.get("sources") or [])}
    rep["sources_named_but_missing"] = sorted(named - set(src_ids))
    rep["sources_without_licence"] = sorted(s["id"] for s in m["sources"] if not (s.get("licence") or "").strip())
    rep["source_ids"] = sorted(src_ids)
    r = m.get("routing", {})
    d = r.get("depth", {})
    rd = root / d.get("file", "routing/depth.pmtiles")
    rep["routing_depth"] = {"file": d.get("file"), "format": d.get("format"),
                            "size_ok": rd.exists() and d.get("size_bytes") in (None, rd.stat().st_size),
                            "sha_ok": (sha(rd) == d["sha256"]) if d.get("sha256") else None,
                            "keys": sorted(d)}
    rep["routing_keys"] = sorted(r)
    rep["vs_0115_released"] = {"bytes_0115": RELEASED_0115_BYTES, "bytes_0117": m.get("total_bytes"),
                               "delta_mb": round((m.get("total_bytes", 0) - RELEASED_0115_BYTES) / 1e6, 1)}
    rep["budget_2gb_ok"] = (m.get("total_bytes") or disk_total) < BUDGET
    (paths.REPO / "out" / "verify-0117" / "check5.json").write_text(json.dumps(rep, indent=1), encoding="utf-8",
                                                                    newline="\n")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("layers",)}, indent=1)[:5000])
    for x in lay:
        print(x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
