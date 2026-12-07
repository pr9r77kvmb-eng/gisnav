"""NAIP discovery through the Microsoft Planetary Computer STAC API (no account; anonymous SAS token)."""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/naip"
UA = "gisnav-offline-pipeline/0.1"
TRIES = 3            # a catalogue crawl is about 30 pages; one HTTP error used to fail the whole plan (pg-run #79)
PAUSE_S = 15         # pause before the 2nd try; doubled before the 3rd


def _post(body: dict, tries: int = TRIES, pause_s: float = PAUSE_S) -> dict:
    """One STAC search page. Network errors, timeouts and HTTP 429/5xx are retried; other HTTP errors raise."""
    for k in range(tries):
        req = urllib.request.Request(STAC, json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or k == tries - 1:
                raise
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError,
                json.JSONDecodeError):
            if k == tries - 1:
                raise
        time.sleep(pause_s * 2 ** k)
    raise AssertionError("unreachable")


def sas_token() -> str:
    req = urllib.request.Request(TOKEN_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["token"]


def _items(bbox: list[float], extra: dict | None = None) -> list[dict]:
    body = {"collections": ["naip"], "bbox": bbox, "limit": 500, **(extra or {})}
    out = []
    while True:
        d = _post(body)
        out += d["features"]
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        if not nxt or not d["features"]:
            return out
        body = nxt[0].get("body") or body


def latest_items(bbox: list[float]) -> list[dict]:
    """Newest NAIP year per state that intersects bbox. Returns slim dicts (href without SAS token)."""
    probe = _items(bbox, {"sortby": [{"field": "datetime", "direction": "desc"}]})
    newest: dict[str, int] = {}
    for f in probe:
        st, yr = f["properties"]["naip:state"], int(f["properties"]["naip:year"])
        newest[st] = max(newest.get(st, 0), yr)
    out = []
    for f in probe:
        p = f["properties"]
        if int(p["naip:year"]) == newest[p["naip:state"]]:
            out.append({"id": f["id"], "href": f["assets"]["image"]["href"], "year": int(p["naip:year"]),
                        "state": p["naip:state"], "gsd": p["gsd"], "datetime": p["datetime"], "bbox": f["bbox"],
                        "geometry": f["geometry"]})
    return sorted({o["id"]: o for o in out}.values(), key=lambda o: o["id"])


def vsi(href: str, token: str) -> str:
    return f"/vsicurl/{href}?{token}"


def items_year(bbox: list[float], year: int, state: str | None = None) -> list[dict]:
    """NAIP quads of one year (and state) that intersect bbox, as latest_items returns them (gap-fill, decision 0019)."""
    q = {"naip:year": {"eq": str(year)}}
    if state:
        q["naip:state"] = {"eq": state}
    out = []
    for f in _items(bbox, {"query": q}):
        p = f["properties"]
        out.append({"id": f["id"], "href": f["assets"]["image"]["href"], "year": int(p["naip:year"]),
                    "state": p["naip:state"], "gsd": p["gsd"], "datetime": p["datetime"], "bbox": f["bbox"],
                    "geometry": f["geometry"]})
    return sorted({o["id"]: o for o in out}.values(), key=lambda o: o["id"])
