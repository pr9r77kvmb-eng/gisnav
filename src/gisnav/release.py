"""Release index for packs hosted on GitHub Releases (decisions 0014, 0031).

    python -m gisnav release-index --tag data-2026.12 [--proxy https://<worker>.workers.dev] [--packs id,id]

Reads packs/_dist/<id>-<version>/bundle.json (the newest version of each pack, or the --packs list) and writes
packs.json twice: packs/_dist/packs.json (a release asset) and src/gisnav/viewer/packs.json (served with the web
viewer on GitHub Pages, same origin, so the viewer can read it).

packs.json (format gisnav-release-v1):
  {"format", "repo", "tag", "proxy": URL or null, "generated",
   "packs": [{"id", "name", "version", "total_bytes", "manifest_sha256",
              "manifest": [volume index, byte offset, size],
              "volumes": [{"name", "size_bytes", "sha256", "url"}],
              "files": {pack path: [volume index, byte offset]}}]}
url is the GitHub release download URL. With a proxy, the viewer fetches byte ranges of a volume through
<proxy>/<tag>/<volume name> (the Cloudflare Worker in tools/pack-proxy adds the CORS headers GitHub does not send):
one range per pack file, checked against the manifest's sha256 as it lands (packworker.js). Without a proxy the
viewer lists the volume links (open in Safari, save to Files, then Storage > Import from Files).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import tarfile
from pathlib import Path

from . import paths

FORMAT = "gisnav-release-v1"
REPO = "pr9r77kvmb-eng/gisnav"
TAG_RE = re.compile(r"^data-\d{4}\.\d{2}(\.\d+)?$")
VIEWER_COPY = paths.REPO / "src" / "gisnav" / "viewer" / "packs.json"


def _version_key(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else x for x in re.split(r"[.-]", v))


def newest_bundles(dist: Path, only: list[str] | None = None) -> list[Path]:
    """bundle.json of the newest version of each pack under dist (or of the packs in `only`)."""
    best: dict[str, tuple[tuple, Path]] = {}
    for b in sorted(dist.glob("*/bundle.json")):
        d = json.loads(b.read_text(encoding="utf-8"))
        if only and d["pack_id"] not in only:
            continue
        k = _version_key(d["pack_version"])
        if d["pack_id"] not in best or k > best[d["pack_id"]][0]:
            best[d["pack_id"]] = (k, b)
    missing = set(only or []) - set(best)
    if missing:
        raise FileNotFoundError(f"no bundle for {sorted(missing)} under {dist}: python -m gisnav bundle --region <id>")
    return [best[k][1] for k in sorted(best)]


def pack_entry(bundle_json: Path, tag: str) -> dict:
    b = json.loads(bundle_json.read_text(encoding="utf-8"))
    vols = b["volumes"]
    if not all("entries" in v for v in vols):
        raise ValueError(f"{bundle_json}: no byte offsets (bundled before 2026-12-01): re-run python -m gisnav bundle")
    first = bundle_json.parent / vols[0]["name"]
    with tarfile.open(first, "r:") as tf:                 # manifest.json is the first member of every volume
        m = json.loads(tf.extractfile("manifest.json").read())
    if m["pack_version"] != b["pack_version"]:
        raise ValueError(f"{first}: manifest {m['pack_version']} != bundle {b['pack_version']}")
    files, man = {}, None
    for i, v in enumerate(vols):
        for e in v["entries"]:
            if e["path"] == "manifest.json":
                man = man or [i, e["offset"], e["size"]]
            else:
                files.setdefault(e["path"], [i, e["offset"]])
    want = {f["path"] for f in m["files"]}
    if want - set(files):
        raise ValueError(f"{bundle_json}: volumes lack {sorted(want - set(files))[:5]}")
    return {"id": m["pack_id"], "name": (m.get("region") or {}).get("name") or m["pack_id"],
            "version": m["pack_version"], "total_bytes": m["total_bytes"], "manifest_sha256": b["manifest_sha256"],
            "manifest": man,
            "volumes": [{"name": v["name"], "size_bytes": v["size_bytes"], "sha256": v["sha256"],
                         "url": f"https://github.com/{REPO}/releases/download/{tag}/{v['name']}"} for v in vols],
            "files": {p: files[p] for p in sorted(want)}}


def build_index(tag: str, proxy: str | None, dist: Path | None = None, only: list[str] | None = None) -> dict:
    if not TAG_RE.match(tag):
        raise ValueError(f"tag {tag!r}: use data-YYYY.MM (0014)")
    if proxy and not re.match(r"^(https://[A-Za-z0-9.-]+|http://(127\.0\.0\.1|localhost)(:\d+)?)(/[A-Za-z0-9._-]*)*$",
                              proxy):
        raise ValueError(f"proxy {proxy!r}: an https URL with no query (http only for localhost tests)")
    dist = dist or paths.PACKS / "_dist"
    return {"format": FORMAT, "repo": REPO, "tag": tag, "proxy": proxy.rstrip("/") if proxy else None,
            "generated": dt.date.today().isoformat(),
            "packs": [pack_entry(b, tag) for b in newest_bundles(dist, only)]}


def write(index: dict, dist: Path | None = None, viewer_copy: Path = VIEWER_COPY) -> list[Path]:
    dist = dist or paths.PACKS / "_dist"
    text = json.dumps(index, separators=(",", ":")) + "\n"
    out = []
    for p in (dist / "packs.json", viewer_copy):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")   # LF on Windows too: asset and committed copy identical
        out.append(p)
    return out
