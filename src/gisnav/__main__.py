"""CLI: python -m gisnav build --region <id> --layers all ; python -m gisnav serve"""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gisnav", description="Offline region packs.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build a region pack")
    b.add_argument("--region", required=True)
    b.add_argument("--layers", default="all", help="all, or comma list of groups: marine,terrain,land,inland,imagery")
    b.add_argument("--force", action="store_true", help="re-run finished steps")
    b.add_argument("--bbox", help="tiny test bbox W,S,E,N inside the region")
    s = sub.add_parser("serve", help="LAN pack server + web viewer (HTTPS)")
    s.add_argument("--host", default=None, help="bind address (default: the laptop's LAN IPv4)")
    s.add_argument("--port", type=int, default=8443)
    s.add_argument("--no-tls", action="store_true", help="plain HTTP (desktop testing only)")
    sub.add_parser("regions", help="list regions")
    bu = sub.add_parser("bundle", help="pack -> .tar volumes for web-viewer import / release assets")
    bu.add_argument("--region", required=True)
    bu.add_argument("--max-gib", type=float, default=1.9, help="volume size limit (GitHub assets: < 2 GiB)")
    bu.add_argument("--out", help="output root (default packs/_dist)")
    ri = sub.add_parser("release-index", help="packs.json for a GitHub data release (0014, 0031)")
    ri.add_argument("--tag", required=True, help="release tag, data-YYYY.MM")
    ri.add_argument("--proxy", default=None, help="CORS proxy base URL (tools/pack-proxy); omit for links only")
    ri.add_argument("--packs", default=None, help="comma list of pack ids (default: every pack in packs/_dist)")
    a = ap.parse_args(argv)

    if a.cmd == "build":
        from .pipeline import build
        bbox = [float(x) for x in a.bbox.split(",")] if a.bbox else None
        build(a.region, a.layers, a.force, bbox)
    elif a.cmd == "serve":
        from .serve import main as serve_main
        return serve_main(host=a.host, port=a.port, tls=not a.no_tls)
    elif a.cmd == "bundle":
        from pathlib import Path

        from . import paths
        from .bundle import bundle
        out = bundle(paths.PACKS / a.region, Path(a.out) if a.out else None, int(a.max_gib * (1 << 30)))
        print(out)
    elif a.cmd == "release-index":
        from .release import build_index, write
        idx = build_index(a.tag, a.proxy, only=a.packs.split(",") if a.packs else None)
        for p in write(idx):
            print(p)
        for pk in idx["packs"]:
            print(f"  {pk['id']} {pk['version']}: {len(pk['volumes'])} volume(s), {pk['total_bytes'] / 1e6:,.1f} MB")
    elif a.cmd == "regions":
        from .regions import load
        for r in load().values():
            print(r.id, r.box.bbox, "sub_boxes:", list(r.sub_boxes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
