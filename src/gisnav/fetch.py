"""Cached downloads with a byte log. Every network read the pipeline makes goes through here or log_download()."""
from __future__ import annotations

import datetime as dt
import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import paths

LOG = "download-log.jsonl"
UA = "gisnav-offline-pipeline/0.1"
MAX_RESUMES = 20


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
    if tmp.exists():
        tmp.unlink()
    total, got, tries = None, 0, 0
    while True:
        # A dropped connection can end the body early without an error (2026-11-30: two Geofabrik extracts cut
        # at the same second). Check the length against Content-Length and resume with a Range request.
        hdr = {"User-Agent": UA, **({"Range": f"bytes={got}-"} if got else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=timeout) as r:
                if got and r.status != 206:          # server ignored the Range: start over
                    got = 0
                if total is None or not got:
                    n = r.headers.get("Content-Length")
                    total = (int(n) + got) if n is not None else None
                with tmp.open("ab" if got else "wb") as f:
                    shutil.copyfileobj(r, f, length=1 << 20)
        except (OSError, urllib.error.URLError) as e:
            if tries >= MAX_RESUMES:
                raise
            tries += 1
            time.sleep(min(60, 5 * tries))
            got = tmp.stat().st_size if tmp.exists() else 0
            continue
        got = tmp.stat().st_size
        if total is None or got == total:
            break
        if got > total or tries >= MAX_RESUMES:
            raise OSError(f"{url}: got {got} of {total} bytes after {tries} resumes")
        tries += 1
        time.sleep(min(60, 5 * tries))
    tmp.replace(dest)
    log_download(source, url, dest.stat().st_size, "http", region, note=f"resumes {tries}" if tries else "")
    return dest


def read_log() -> list[dict]:
    p = _log_path()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
