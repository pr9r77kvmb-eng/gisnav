"""NOAA ENC product catalog: parse, select cells by coverage, download per-cell zips, read DSID editions.

Source: https://charts.noaa.gov/ENCs/ENCProdCat.xml (one <cell> per ENC with name, cscale, edtn, updn, uadt, isdt,
zipfile_location and coverage panels of vertices). Per-cell zips: https://charts.noaa.gov/ENCs/<CELL>.zip.
"""
from __future__ import annotations

import datetime as dt
import json
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from .. import fetch, paths

SOURCE = "noaa-enc"
CATALOG_URL = "https://charts.noaa.gov/ENCs/ENCProdCat.xml"
ENC_PAGE = "https://charts.noaa.gov/ENCs/ENCs.shtml"


@dataclass
class Cell:
    name: str
    lname: str
    cscale: int | None
    status: str
    edition: str
    update: str
    update_date: str | None      # uadt
    issue_date: str | None       # isdt
    zip_url: str
    zip_size: int
    coverage: list = field(default_factory=list, repr=False)   # list of [(lon, lat), ...] rings (type E panels)

    @property
    def band(self) -> int:
        return int(self.name[2])

    def polygon(self):
        polys = [Polygon(r).buffer(0) for r in self.coverage if len(r) >= 3]
        return unary_union(polys) if polys else None


def catalog_path() -> Path:
    return fetch.fetch(CATALOG_URL, SOURCE)


def parse_catalog(path: Path | None = None) -> list[Cell]:
    path = path or catalog_path()
    cells = []
    for _, el in ET.iterparse(str(path), events=("end",)):
        if el.tag != "cell":
            continue
        t = lambda k: (el.findtext(k) or "").strip()  # noqa: E731
        rings = []
        for panel in el.iter("panel"):
            if (panel.findtext("type") or "E").strip() != "E":
                continue
            ring = [(float(v.findtext("long")), float(v.findtext("lat"))) for v in panel.iter("vertex")]
            rings.append(ring)
        cs = t("cscale")
        cells.append(Cell(name=t("name"), lname=t("lname"), cscale=int(cs) if cs else None, status=t("status"),
                          edition=t("edtn"), update=t("updn"), update_date=t("uadt") or None,
                          issue_date=t("isdt") or None, zip_url=t("zipfile_location"),
                          zip_size=int(t("zipfile_size") or 0), coverage=rings))
        el.clear()
    return cells


def select(cells: list[Cell], bbox: list[float]) -> list[Cell]:
    """Active cells whose coverage intersects the bbox (W,S,E,N)."""
    b = box(*bbox)
    out = []
    for c in cells:
        if c.status != "Active" or not c.coverage:
            continue
        poly = c.polygon()
        if poly is not None and poly.intersects(b) and poly.intersection(b).area > 0:
            out.append(c)
    return sorted(out, key=lambda c: c.name)


def select_names(cells: list[Cell], names: list[str], bbox: list[float] | None = None) -> list[Cell]:
    """The named cells (a region's fixed list, decision 0026). Raises if a name is missing from the catalog or not
    Active, so a NOAA cancellation fails the build instead of silently changing coverage. bbox (a tiny test box):
    keep only the named cells that intersect it."""
    by = {c.name: c for c in cells}
    bad = [f"{n} ({by[n].status})" if n in by else f"{n} (not in catalog)" for n in names
           if n not in by or by[n].status != "Active"]
    if bad:
        raise RuntimeError(f"noaa-enc: listed cells not Active: {', '.join(bad)}; edit the region's marine_cells")
    out = [by[n] for n in names]
    if bbox is not None:
        out = select(out, bbox)
    return sorted(out, key=lambda c: c.name)


def cell_dir() -> Path:
    return paths.raw(SOURCE) / "cells"


def base_path(rec: dict) -> Path:
    """The .000 file of a cells.json record. The stored path is absolute and machine-bound (a cells.json written on
    the laptop holds C:\\... paths, and the box shares the data copy); when it does not exist here, the same cell under
    this machine's cell_dir() is used."""
    p = Path(rec["path"])
    if p.exists():
        return p
    name = rec["name"]
    local = cell_dir() / name / "ENC_ROOT" / name / f"{name}.000"
    return local if local.exists() else p


def download(cell: Cell, region: str | None = None) -> Path:
    """Download and extract one cell; return the path of its .000 base file. Updates (.001...) sit beside it."""
    (paths.raw(SOURCE) / "zips").mkdir(parents=True, exist_ok=True)
    zp = fetch.fetch(cell.zip_url.replace("://www.", "://"), SOURCE, f"zips/{cell.name}.zip", region=region)
    out = cell_dir() / cell.name
    base = out / "ENC_ROOT" / cell.name / f"{cell.name}.000"
    stamp = out / "zip.json"
    stamp_val = {"zip_size": zp.stat().st_size, "edition": cell.edition, "update": cell.update}
    if base.exists() and stamp.exists() and json.loads(stamp.read_text()) == stamp_val:
        return base
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp) as z:
        for m in z.infolist():
            target = (out / m.filename).resolve()
            if not str(target).startswith(str(out.resolve())):
                raise RuntimeError(f"unsafe path in {zp}: {m.filename}")
            z.extract(m, out)
    stamp.write_text(json.dumps(stamp_val))
    if not base.exists():
        found = list(out.rglob(f"{cell.name}.000"))
        if not found:
            raise FileNotFoundError(f"{cell.name}.000 not in {zp}")
        base = found[0]
    return base


def dsid(base: Path) -> dict:
    """Edition / update / issue date from the DSID record (GDAL S57 reader, base cell plus updates applied)."""
    from osgeo import gdal, ogr
    gdal.UseExceptions()
    ds = gdal.OpenEx(str(base), gdal.OF_VECTOR, open_options=["UPDATES=APPLY"])
    lyr = ds.GetLayerByName("DSID")
    rec = {}
    if lyr is not None:
        f = lyr.GetNextFeature()
        if f is not None:
            for k in ("DSID_EDTN", "DSID_UPDN", "DSID_UADT", "DSID_ISDT", "DSPM_CSCL", "DSID_INTU"):
                i = f.GetFieldIndex(k)
                if i >= 0:
                    rec[k] = f.GetField(i)
    del ds
    _ = ogr
    return rec


def _iso(d: str | None) -> str | None:
    if not d:
        return None
    d = str(d).strip()
    if len(d) == 8 and d.isdigit():
        return f"{d[:4]}-{d[4:6]}-{d[6:]}"
    return d


def fetch_cells(bbox: list[float], region: str | None = None, log=print, names: list[str] | None = None,
                tiny: bool = False) -> list[dict]:
    """Select, download and describe every active cell intersecting bbox, or the named cells (a fixed list;
    tiny: only those intersecting bbox)."""
    cat = parse_catalog()
    cells = select(cat, bbox) if names is None else select_names(cat, names, bbox if tiny else None)
    recs = []
    for c in cells:
        base = download(c, region)
        d = dsid(base)
        rec = asdict(c)
        rec.pop("coverage")
        rec.update(band=c.band, path=str(base), dsid={k: (str(v) if v is not None else None) for k, v in d.items()},
                   dsid_edition=str(d.get("DSID_EDTN", "")), dsid_update=str(d.get("DSID_UPDN", "")),
                   dsid_issue_date=_iso(d.get("DSID_ISDT")), dsid_update_date=_iso(d.get("DSID_UADT")),
                   dsid_cscale=d.get("DSPM_CSCL"))
        recs.append(rec)
    log(f"noaa-enc: {len(recs)} cells")
    return recs


def manifest_cells(recs: list[dict]) -> list[dict]:
    """manifest sources[].cells entries. Catalog values win; DSID values are cross-checked by tests."""
    out = []
    for r in recs:
        out.append({"name": r["name"], "band": r["band"], "cscale": r["cscale"] or r.get("dsid_cscale"),
                    "edition": r["edition"], "update": r["update"], "issue_date": r["issue_date"],
                    "update_date": r["update_date"]})
    return out


def source_entry(recs: list[dict], extra: dict | None = None) -> dict:
    """Manifest source entry; extra (a region's marine_source: attribution, licence, survey_note) overrides."""
    dates = [r["issue_date"] for r in recs if r.get("issue_date")]
    return {"id": SOURCE, "name": "NOAA Electronic Navigational Charts (S-57)", "url": ENC_PAGE,
            "licence": "US Government work, public domain (NOAA Office of Coast Survey)",
            "edition": f"{len(recs)} cells, catalog {dt.date.today().isoformat()}",
            "edition_date": max(dates) if dates else None, "retrieved": dt.date.today().isoformat(),
            "cells": manifest_cells(recs), **(extra or {})}
