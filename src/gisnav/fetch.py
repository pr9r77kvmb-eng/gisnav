"""Cached downloads with a byte log. Every network read the pipeline makes goes through here or log_download()."""
from __future__ import annotations

import datetime as dt
import json
import shutil
import urllib.request
from pathlib import Path

from . import paths

LOG = "download-log.jsonl"
UA = "gisnav-offline-pipeline/0.1"


def _log_path() -> Path:
    p = paths.DATA / "work"
    p.mkdir(parents=True, exist_ok=True)
    return p / LOG


def log_download(source: str, url: str, nbytes: int, method: str = "http", region: str | None = None,
                 note: str = "") -> None:
    """method: http | vsicurl-window | rest-query | cached. nbytes = bytes actually transferred."""
    rec = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "source": source, "url": url,
           "bytes": int(nbytes), "method": method, "region": region, "note": note}
    with _log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def fetch(url: str, source: str, filename: str | None = None, region: str | None = None,
          timeout: int = 600) -> Path:
    """Download url once into data/raw/<source>/<filename>; later calls return the cached file."""
    dest = paths.raw(source) / (filename or url.rstrip("/").split("/")[-1].split("?")[0])
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, length=1 << 20)
    tmp.replace(dest)
    log_download(source, url, dest.stat().st_size, "http", region)
    return dest


def read_log() -> list[dict]:
    p = _log_path()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
