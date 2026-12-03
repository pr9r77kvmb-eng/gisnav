"""Per-region pack compaction settings (decision 0041, PROPOSED; docs/bahamas-compaction-bench.md).

A region opts in under `rules.compaction` in regions/regions.yaml. A region without that block, or a layer it does
not name, keeps every default, so no other region's output changes.

    compaction:
      simplification: {depth-sdb: 8}       # GDAL MVT SIMPLIFICATION (tile units, extent 4096) below the max zoom;
                                           # the max zoom keeps simplification_maxzoom (its tiles stay identical).
                                           # On 512 px vector tiles, 8 units is 1 CSS px. Bahamas: not set
      hidden_under:                        # raster layer: the layers drawn above it in the same style group
        imagery-composite: [imagery-orbview3, imagery-noaa]
      webp_quality: {imagery-noaa-detail: 88}   # re-encode the shipped WebP tiles at this quality

Vector layers read `simplification` through tile_cfg() when they write their PMTiles (sdb.layers, bottom).
The raster settings are applied to the pack's PMTiles by compact_rasters(), run on purpose through the CLI below
(it rewrites the pack in place, keeping the build's originals in data/work/<region>/compaction/original/);
assemble only runs verify(). It is idempotent: each file records what was done in its PMTiles metadata (key MARK) and is skipped when that
matches the settings. A tile is dropped as hidden only when a layer drawn above it has an opaque tile at the same
z/x/y and at every higher zoom up to theirs (covered(); the viewer switches the whole group at once and draws it in
pack order, so that tile can never show); every later assemble checks that each dropped tile is still covered by
layers that ship, and stops if not. Re-encoding happens once, from the
tiles the build wrote: a file already re-encoded at another quality must be rebuilt first (no second generation).

    python -m gisnav.imagery.compaction bahamas [--workers N] [--dry-run]   # compact the pack in place
    python -m gisnav.imagery.compaction bahamas --restore                  # put the build's originals back
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
from pathlib import Path

MARK = "gisnav_compaction"
# The composite build reads these layers' z15 tiles from the pack (composite.read_pack_z15): never drop them.
COMPOSITE_INPUTS = {"imagery-noaa": 15, "imagery-orbview3": 15}


def settings(region_id: str, rules: dict | None = None) -> dict:
    """rules.compaction of the region (`rules` given: read from it instead of regions.yaml)."""
    if rules is None:
        from ..regions import get
        rules = get(region_id).rules
    return dict(rules.get("compaction") or {})


def tile_cfg(region_id: str, layer: str, base: dict, rules: dict | None = None) -> dict:
    """`base` (a GDAL MVT tile config) with the region's compaction overrides for `layer`. The max zoom's own
    simplification (simplification_maxzoom) is never changed: the most detailed tiles stay byte-identical."""
    out = dict(base)
    s = settings(region_id, rules).get("simplification", {}).get(layer)
    if s is not None:
        s = float(s)
        if s < base["simplification"]:
            raise ValueError(f"compaction: {layer} simplification {s:g} is finer than the default "
                             f"{base['simplification']:g}; compaction only coarsens")
        out["simplification"] = int(s) if s.is_integer() else s
    return out


# ---------------------------------------------------------------- raster

def webp_opaque(head: bytes) -> bool:
    """True when a WebP blob has no alpha (from its first 30 bytes). water.encode drops alpha from fully opaque
    tiles, so for this pipeline 'no alpha' means 'every pixel opaque'."""
    if len(head) < 30 or head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        return False
    c = head[12:16]
    if c == b"VP8 ":
        return True
    if c == b"VP8X":
        return not head[20] & 0x10
    if c == b"VP8L":
        return not (head[24] >> 4) & 1
    return False


class Archive:
    """A PMTiles file read through its directories: {tile_id: (offset, length)} plus header and metadata."""

    def __init__(self, path: Path):
        import mmap
        from pmtiles.reader import Reader, deserialize_directory, deserialize_header
        self.path = path
        self.fh = open(path, "rb")
        # our own mmap, closed in close(): Windows will not replace a file while a mapping of it is alive
        self.mm = mmap.mmap(self.fh.fileno(), 0, access=mmap.ACCESS_READ)
        self.get = lambda off, ln: self.mm[off:off + ln]
        self.header = deserialize_header(self.get(0, 127))
        self.metadata = Reader(self.get).metadata()
        h, self.ids = self.header, {}

        def walk(off, ln):
            for e in deserialize_directory(self.get(off, ln)):
                if e.run_length > 0:
                    for i in range(e.run_length):
                        self.ids[e.tile_id + i] = (e.offset, e.length)
                else:
                    walk(h["leaf_directory_offset"] + e.offset, e.length)

        walk(h["root_offset"], h["root_length"])

    def blob(self, tid: int, n: int | None = None) -> bytes:
        off, ln = self.ids[tid]
        return self.get(self.header["tile_data_offset"] + off, ln if n is None else min(n, ln))

    def opaque(self, tid: int) -> bool:
        return tid in self.ids and webp_opaque(self.blob(tid, 32))

    def close(self):
        self.mm.close()
        self.fh.close()


def reencode(blob: bytes, quality: int) -> bytes:
    """Decode a WebP tile and encode it again at `quality` (method 6; alpha kept lossless, dropped when opaque)."""
    import numpy as np
    from PIL import Image
    t = np.asarray(Image.open(io.BytesIO(blob)).convert("RGBA"))
    img = Image.fromarray(t[..., :3] if bool((t[..., 3] == 255).all()) else t)
    b = io.BytesIO()
    img.save(b, "WEBP", quality=quality, method=6)
    return b.getvalue()


def _reencode_job(arg):
    blob, q = arg
    return reencode(blob, q)


def _write(src: Archive, blobs: dict[int, bytes], mark: dict, out: Path) -> int:
    from pmtiles.writer import Writer
    tmp = out.with_name(f"{out.name}.compaction-{os.getpid()}.tmp")
    with tmp.open("wb") as f:
        w = Writer(f)
        for tid in sorted(blobs):
            w.write_tile(tid, blobs[tid])
        hdr = {k: v for k, v in src.header.items()
               if k in ("tile_type", "tile_compression", "min_zoom", "max_zoom", "min_lon_e7", "min_lat_e7",
                        "max_lon_e7", "max_lat_e7", "center_zoom", "center_lon_e7", "center_lat_e7")}
        w.finalize(hdr, {**src.metadata, MARK: mark})
    src.close()
    os.replace(tmp, out)
    return out.stat().st_size


def covered(ups: list[Archive], z: int, x: int, y: int) -> bool:
    """True when the layers above draw opaque pixels over all of tile (z, x, y) at every zoom from z up to their max
    zoom (above it they overzoom their own opaque tiles): some upper has an opaque tile here, and so on for each
    child. A lower layer that overzooms (the composite, z15 only) is then hidden at every zoom too."""
    from pmtiles.tile import zxy_to_tileid
    if not ups or not any(a.opaque(zxy_to_tileid(z, x, y)) for a in ups):
        return False
    if z >= max(a.header["max_zoom"] for a in ups):
        return True
    return all(covered(ups, z + 1, 2 * x + i, 2 * y + j) for j in (0, 1) for i in (0, 1))


def _open_uppers(names, tiles: Path) -> list[Archive]:
    missing = [u for u in names if not (tiles / f"{u}.pmtiles").exists()]
    if missing:
        raise RuntimeError(f"compaction: hidden_under names {missing}, not in {tiles}")
    return [Archive(tiles / f"{u}.pmtiles") for u in names]


def _check_hidden(name: str, done: dict, tiles: Path) -> None:
    """Every tile dropped as hidden must still be covered by the layers above (covered())."""
    if not done.get("dropped"):
        return
    ups = _open_uppers(done.get("hidden_under", []), tiles)
    try:
        bare = [k for k in done["dropped"] if not covered(ups, *k)]
    finally:
        for a in ups:
            a.close()
    if bare:
        raise RuntimeError(f"compaction: {len(bare)} tiles of {name} were dropped as hidden but the layers above "
                           f"no longer cover them (first {bare[0]}). Restore or rebuild {name}, then assemble again.")


def verify(pack: Path, shipped: set[str]) -> None:
    """For assemble: every shipped raster layer that left tiles out must ship the layers that hide them, and they
    must still cover those tiles. Reads only; a pack without compaction records passes at once."""
    tiles = pack / "tiles"
    for name in sorted(shipped):
        path = tiles / f"{name}.pmtiles"
        done = read_mark(path) if path.exists() else None
        if not done or not done.get("dropped"):
            continue
        absent = [u for u in done.get("hidden_under", []) if u not in shipped]
        if absent:
            raise RuntimeError(f"compaction: {name} ships without {absent}, which hide {len(done['dropped'])} of its "
                               "left-out tiles: ship them too (GISNAV_OPTIONAL_LAYERS) or restore "
                               f"(python -m gisnav.imagery.compaction <region> --restore)")
        _check_hidden(name, done, tiles)


def backup_dir(region_id: str) -> Path:
    from .. import paths
    return paths.work(region_id, "compaction") / "original"


def restore(region_id: str, pack: Path, log=print, backups: Path | None = None) -> list[str]:
    """Put the kept originals (the builds' q90 files) back in the pack."""
    import shutil
    b = backups or backup_dir(region_id)
    done = []
    for f in sorted(b.glob("*.pmtiles")):
        shutil.copy2(f, pack / "tiles" / f.name)
        done.append(f.stem)
        log(f"  compaction restore: {f.name}")
    return done


def compact_rasters(region_id: str, pack: Path, log=print, workers: int | None = None, dry_run: bool = False,
                    rules: dict | None = None, backups: Path | None = None) -> dict:
    """Apply the region's raster compaction settings to pack/tiles/*.pmtiles in place. Returns a report per layer.
    Before a file is first rewritten, the build's original is copied to `backups` (default
    data/work/<region>/compaction/original/; restore() puts it back). A region without settings returns {} and
    touches nothing. Run only on purpose (the CLI): assemble merely verifies."""
    from pmtiles.tile import tileid_to_zxy
    s = settings(region_id, rules)
    quality, hidden = dict(s.get("webp_quality") or {}), dict(s.get("hidden_under") or {})
    tiles = pack / "tiles"
    rep = {}
    for name in sorted(set(quality) | set(hidden)):
        path = tiles / f"{name}.pmtiles"
        if not path.exists():
            continue
        want = {"webp_quality": quality.get(name), "hidden_under": list(hidden.get(name, []))}
        src = Archive(path)
        done = src.metadata.get(MARK)
        if done and {k: done.get(k) for k in want} == want:
            src.close()
            _check_hidden(name, done, tiles)
            rep[name] = {"skipped": "already compacted with these settings"}
            continue
        if done and done.get("webp_quality") and done.get("webp_quality") != want["webp_quality"]:
            src.close()
            raise RuntimeError(f"compaction: {name} was re-encoded at q{done['webp_quality']}; rebuild it from its "
                               "source before applying another quality (no second generation)")
        t0 = time.time()
        before = path.stat().st_size
        keep = dict(src.ids)
        dropped = []
        ups = _open_uppers(want["hidden_under"], tiles)
        for tid in list(keep):
            z, x, y = tileid_to_zxy(tid)
            if COMPOSITE_INPUTS.get(name) == z:
                continue
            if covered(ups, z, x, y):
                del keep[tid]
                dropped.append([z, x, y])
        for a in ups:
            a.close()
        uniq = {}                                    # one decode/encode per stored blob (the writer dedups again)
        for tid, (off, _ln) in keep.items():
            uniq.setdefault(off, tid)
        q = want["webp_quality"]
        if done and done.get("webp_quality") == q:   # already at this quality: only the hidden set changed
            q = None
        if dry_run:
            rep[name] = {"tiles": len(src.ids), "drop": len(dropped), "reencode_blobs": len(uniq) if q else 0}
            src.close()
            continue
        if q:
            import concurrent.futures as cf
            offs = list(uniq)
            with cf.ProcessPoolExecutor(workers or max(1, (os.cpu_count() or 2) - 2)) as ex:
                new = dict(zip(offs, ex.map(_reencode_job, ((src.blob(uniq[o]), q) for o in offs), chunksize=16)))
            blobs = {tid: new[off] for tid, (off, _ln) in keep.items()}
        else:
            blobs = {tid: src.blob(tid) for tid in keep}
        if not done:                                 # the build's own file: keep it before the first rewrite
            import shutil
            b = backups or backup_dir(region_id)
            b.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, b / path.name)
        prev_dropped = (done or {}).get("dropped", [])
        mark = {**want, "webp_quality": want["webp_quality"], "dropped": sorted(prev_dropped + dropped),
                "date": time.strftime("%Y-%m-%d")}
        size = _write(src, blobs, mark, path)
        rep[name] = {"bytes_before": before, "bytes": size, "dropped": len(dropped), "quality": want["webp_quality"],
                     "seconds": round(time.time() - t0, 1)}
        log(f"  compaction {name}: {before / 1e6:.1f} -> {size / 1e6:.1f} MB, {len(dropped)} hidden tiles dropped, "
            f"quality {want['webp_quality'] or 'unchanged'}, {time.time() - t0:.0f} s")
    return rep


def read_mark(path: Path) -> dict | None:
    """The compaction record in a PMTiles file's metadata (header and metadata only, no directory walk)."""
    from pmtiles.reader import Reader
    with open(path, "rb") as fh:
        try:
            return Reader(lambda off, ln: (fh.seek(off), fh.read(ln))[1]).metadata().get(MARK)
        except Exception:      # not a PMTiles v3 file (test fixtures): nothing recorded
            return None


def describe(layer: dict, pack: Path) -> dict:
    """The manifest entry of a compacted raster layer, its description and notes saying what compaction did."""
    path = pack / layer["file"]
    if layer.get("kind") != "raster" or not path.exists():
        return layer
    done = read_mark(path)
    if not done:
        return layer
    out = dict(layer)
    q = done.get("webp_quality")
    if q:
        out["description"] = out.get("description", "").replace("WebP q90", f"WebP q90 re-encoded at q{q}")
    extra = []
    if q:
        extra.append(f"tiles re-encoded from the q90 build at WebP q{q}")
    if done.get("dropped"):
        extra.append(f"{len(done['dropped']):,} tiles hidden under opaque tiles of "
                     f"{', '.join(done.get('hidden_under', []))} left out")
    if extra:
        out["notes"] = (out.get("notes", "") + ("; " if out.get("notes") else "") + "; ".join(extra)
                        + " (compaction, decision 0041)")
    return out


def main(argv=None) -> int:
    import argparse
    from .. import paths
    ap = argparse.ArgumentParser(prog="python -m gisnav.imagery.compaction")
    ap.add_argument("region")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true", help="copy the kept originals back into the pack")
    a = ap.parse_args(argv)
    if a.restore:
        print(restore(a.region, paths.pack(a.region), lambda *m: print(*m, flush=True)))
        return 0
    rep = compact_rasters(a.region, paths.pack(a.region), lambda *m: print(*m, flush=True), a.workers, a.dry_run)
    print(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
