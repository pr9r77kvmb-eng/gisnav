"""Pack bundles: a built pack as a few plain .tar volumes for import into the web viewer (Files app) and for release
assets (docs/decisions/0011, 0014).

    python -m gisnav bundle --region <id> [--max-gib 1.9] [--out DIR]

Each volume is an uncompressed tar whose entries use pack-relative paths (manifest.json first in every volume, then
whole files; a file is never split across volumes). Volumes stay under --max-gib (GitHub release assets must be
under 2 GiB); a single file larger than that is an error: split the layer in the pipeline instead.
Output: packs/_dist/<id>-<version>/<id>-<version>-<k>of<n>.tar plus bundle.json (volumes, sizes, sha256, files, and
each member's byte offset inside its volume).
"""
from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

from . import paths

GIB = 1 << 30
DEFAULT_MAX = int(1.9 * GIB)
BLOCK = 512


def _tar_size(size: int) -> int:
    return BLOCK + -(-size // BLOCK) * BLOCK


def plan_volumes(files: list[dict], manifest_size: int, max_bytes: int) -> list[list[dict]]:
    """First-fit decreasing over the pack files; every volume also carries manifest.json and the tar end blocks."""
    overhead = _tar_size(manifest_size) + 2 * BLOCK + 10240   # end-of-archive blocks plus record padding
    vols: list[tuple[int, list[dict]]] = []
    for f in sorted(files, key=lambda f: (-f["size_bytes"], f["path"])):
        need = _tar_size(f["size_bytes"])
        if need + overhead > max_bytes:
            raise ValueError(f"{f['path']} ({f['size_bytes']} bytes) does not fit in one {max_bytes}-byte volume; "
                             "split the layer by zoom band or sub-area in the pipeline")
        for i, (used, items) in enumerate(vols):
            if used + need <= max_bytes:
                vols[i] = (used + need, items + [f])
                break
        else:
            vols.append((overhead + need, [f]))
    # Small files (styles, glyphs, sprites) first inside a volume; volumes in a stable order.
    return [sorted(items, key=lambda f: (f["path"].startswith("tiles/"), f["path"])) for _, items in vols]


def _info(name: str, size: int) -> tarfile.TarInfo:
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = size, 0, 0o644, 0, 0, "", ""
    return ti


def entries(tar_path: Path) -> list[dict]:
    """Where each member's bytes start inside the volume: [{"path", "offset", "size"}]. The web viewer downloads a
    pack file as that byte range of the release asset (decision 0031)."""
    with tarfile.open(tar_path, "r:") as tf:
        return [{"path": ti.name, "offset": ti.offset_data, "size": ti.size} for ti in tf if ti.isfile()]


def bundle(pack_dir: Path, out_root: Path | None = None, max_bytes: int = DEFAULT_MAX) -> Path:
    pack_dir = Path(pack_dir)
    mbytes = (pack_dir / "manifest.json").read_bytes()
    m = json.loads(mbytes)
    stem = f"{m['pack_id']}-{m['pack_version']}"
    out = Path(out_root or paths.PACKS / "_dist") / stem
    out.mkdir(parents=True, exist_ok=True)
    vols = plan_volumes(m["files"], len(mbytes), max_bytes)
    index = {"pack_id": m["pack_id"], "pack_version": m["pack_version"],
             "manifest_sha256": hashlib.sha256(mbytes).hexdigest(), "max_bytes": max_bytes, "volumes": []}
    for k, items in enumerate(vols, 1):
        name = f"{stem}-{k}of{len(vols)}.tar"
        path = out / name
        with tarfile.open(path, "w", format=tarfile.PAX_FORMAT) as tf:
            tf.addfile(_info("manifest.json", len(mbytes)), io.BytesIO(mbytes))
            for f in items:
                src = pack_dir / f["path"]
                if src.stat().st_size != f["size_bytes"]:
                    raise ValueError(f"{src}: size differs from the manifest (pack being rebuilt?)")
                with src.open("rb") as fh:
                    tf.addfile(_info(f["path"], f["size_bytes"]), fh)
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        size = path.stat().st_size
        if size > max_bytes:
            raise AssertionError(f"{name}: {size} bytes > {max_bytes}")
        index["volumes"].append({"name": name, "size_bytes": size, "sha256": h.hexdigest(),
                                 "files": [f["path"] for f in items], "entries": entries(path)})
    (out / "bundle.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    return out
