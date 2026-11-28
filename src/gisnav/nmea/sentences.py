"""NMEA 0183 sentence encode/decode (RMC, GGA, GLL, VTG, HDG, HDT) with checksums.

Thin, dependency-free code. pynmea2 is used only as a test oracle (see tests/test_nmea.py).
Units: decoded values use knots, degrees (true unless named otherwise) and metres.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

KMH_PER_KN = 1.852


def checksum(body: str) -> str:
    """XOR of all characters between '$' (or '!') and '*', as two upper-case hex digits."""
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"{c:02X}"


def wrap(body: str, start: str = "$") -> str:
    """Body (without start char and checksum) -> full sentence without line ending."""
    return f"{start}{body}*{checksum(body)}"


def split(line: str, strict: bool = True) -> tuple[str, list[str]]:
    """Validate checksum and split into (address, fields). Raises ValueError.

    address is e.g. "GPRMC" or "AIVDM". With strict=False a missing checksum is accepted
    (some cheap gateways omit it); a present but wrong checksum is always an error.
    """
    s = line.strip()
    if len(s) < 6 or s[0] not in "$!":
        raise ValueError("not an NMEA sentence")
    star = s.rfind("*")
    if star == -1:
        if strict:
            raise ValueError("missing checksum")
        body = s[1:]
    else:
        body, given = s[1:star], s[star + 1:star + 3]
        if checksum(body).lower() != given.lower():
            raise ValueError(f"bad checksum (got {given}, want {checksum(body)})")
    parts = body.split(",")
    return parts[0], parts[1:]


# ---- field helpers -------------------------------------------------------

def _fmt_lat(lat: float) -> tuple[str, str]:
    h = "N" if lat >= 0 else "S"
    a = abs(lat)
    d = int(a)
    m = round((a - d) * 60, 4)
    if m >= 60:
        d, m = d + 1, 0.0
    return f"{d:02d}{m:07.4f}", h


def _fmt_lon(lon: float) -> tuple[str, str]:
    h = "E" if lon >= 0 else "W"
    a = abs(lon)
    d = int(a)
    m = round((a - d) * 60, 4)
    if m >= 60:
        d, m = d + 1, 0.0
    return f"{d:03d}{m:07.4f}", h


def _pos(v: str, h: str, deg_digits: int) -> float | None:
    if not v or not h:
        return None
    d = int(v[:deg_digits])
    m = float(v[deg_digits:])
    r = d + m / 60.0
    return -r if h in ("S", "W") else r


def _f(v: str) -> float | None:
    return float(v) if v not in ("", None) else None


def _i(v: str) -> int | None:
    return int(v) if v not in ("", None) else None


def _hms(t: datetime) -> str:
    return t.strftime("%H%M%S") + f".{t.microsecond // 10000:02d}"


def _utc(t: datetime | None) -> datetime:
    t = t or datetime.now(timezone.utc)
    return t.astimezone(timezone.utc) if t.tzinfo else t.replace(tzinfo=timezone.utc)


# ---- encoders ------------------------------------------------------------

def rmc(t: datetime | None, lat: float, lon: float, sog_kn: float, cog_deg: float,
        valid: bool = True, talker: str = "GP") -> str:
    t = _utc(t)
    la, lh = _fmt_lat(lat)
    lo, oh = _fmt_lon(lon)
    body = (f"{talker}RMC,{_hms(t)},{'A' if valid else 'V'},{la},{lh},{lo},{oh},"
            f"{sog_kn:.1f},{cog_deg % 360:.1f},{t.strftime('%d%m%y')},,,{'A' if valid else 'N'}")
    return wrap(body)


def gga(t: datetime | None, lat: float, lon: float, quality: int = 1, nsat: int = 9,
        hdop: float = 0.9, alt_m: float = 1.0, talker: str = "GP") -> str:
    t = _utc(t)
    la, lh = _fmt_lat(lat)
    lo, oh = _fmt_lon(lon)
    body = (f"{talker}GGA,{_hms(t)},{la},{lh},{lo},{oh},{quality},{nsat:02d},{hdop:.1f},"
            f"{alt_m:.1f},M,-27.0,M,,")
    return wrap(body)


def gll(t: datetime | None, lat: float, lon: float, valid: bool = True, talker: str = "GP") -> str:
    t = _utc(t)
    la, lh = _fmt_lat(lat)
    lo, oh = _fmt_lon(lon)
    return wrap(f"{talker}GLL,{la},{lh},{lo},{oh},{_hms(t)},{'A' if valid else 'V'},{'A' if valid else 'N'}")


def vtg(cog_deg: float, sog_kn: float, talker: str = "GP") -> str:
    return wrap(f"{talker}VTG,{cog_deg % 360:.1f},T,,M,{sog_kn:.1f},N,{sog_kn * KMH_PER_KN:.1f},K,A")


def hdt(hdg_deg: float, talker: str = "HE") -> str:
    return wrap(f"{talker}HDT,{hdg_deg % 360:.1f},T")


def hdg(hdg_mag_deg: float, dev_deg: float | None = None, var_deg: float | None = None,
        talker: str = "HE") -> str:
    """Magnetic heading with optional deviation / variation (positive = East)."""
    def ew(v: float | None) -> str:
        return "" if v is None else f"{abs(v):.1f},{'E' if v >= 0 else 'W'}"
    d = ew(dev_deg) or ","
    v = ew(var_deg) or ","
    return wrap(f"{talker}HDG,{hdg_mag_deg % 360:.1f},{d},{v}")


# ---- decoder -------------------------------------------------------------

def parse(line: str, strict: bool = True) -> dict[str, Any] | None:
    """Decode one sentence. Returns a dict with 'type' (RMC, GGA, ...) and 'talker', or
    None for a valid sentence of a type we do not decode (including AIS, see ais.py).
    Raises ValueError for a malformed sentence or bad checksum."""
    addr, f = split(line, strict)
    if len(addr) < 5:
        return None
    talker, kind = addr[:-3], addr[-3:]
    out: dict[str, Any] = {"type": kind, "talker": talker}
    try:
        if kind == "RMC":
            out.update(valid=f[1] == "A", lat=_pos(f[2], f[3], 2), lon=_pos(f[4], f[5], 3),
                       sog_kn=_f(f[6]), cog_deg=_f(f[7]), time=_dt(f[0], f[8]))
            if len(f) > 11 and f[11] == "N":      # NMEA 2.3 mode indicator: data not valid
                out["valid"] = False
        elif kind == "GGA":
            out.update(lat=_pos(f[1], f[2], 2), lon=_pos(f[3], f[4], 3), quality=_i(f[5]) or 0,
                       nsat=_i(f[6]), hdop=_f(f[7]), alt_m=_f(f[8]), time=_dt(f[0], ""))
        elif kind == "GLL":
            out.update(lat=_pos(f[0], f[1], 2), lon=_pos(f[2], f[3], 3), valid=f[5] == "A",
                       time=_dt(f[4], ""))
            if len(f) > 6 and f[6] == "N":
                out["valid"] = False
        elif kind == "VTG":
            out.update(cog_deg=_f(f[0]), cog_mag_deg=_f(f[2]), sog_kn=_f(f[4]), sog_kmh=_f(f[6]))
        elif kind == "HDT":
            out.update(hdg_deg=_f(f[0]))
        elif kind == "HDG":
            mag = _f(f[0])
            dev = _signed(f[1], f[2])
            var = _signed(f[3], f[4])
            out.update(hdg_mag_deg=mag, dev_deg=dev, var_deg=var)
            out["hdg_deg"] = None if mag is None else (mag + (dev or 0) + (var or 0)) % 360
        else:
            return None
    except (IndexError, ValueError) as e:
        raise ValueError(f"malformed {kind}: {e}") from e
    return out


def _signed(v: str, h: str) -> float | None:
    x = _f(v)
    if x is None:
        return None
    return -x if h == "W" else x


def _dt(hms: str, ddmmyy: str) -> datetime | None:
    """UTC datetime from hhmmss(.ss) and ddmmyy; date part falls back to today (UTC)."""
    if not hms or len(hms) < 6:
        return None
    h, m, s = int(hms[0:2]), int(hms[2:4]), float(hms[4:])
    if ddmmyy and len(ddmmyy) == 6:
        yy = int(ddmmyy[4:6])
        d, mo, y = int(ddmmyy[0:2]), int(ddmmyy[2:4]), (1900 if yy >= 80 else 2000) + yy
    else:
        n = datetime.now(timezone.utc)
        d, mo, y = n.day, n.month, n.year
    return datetime(y, mo, d, h, m, int(s), int((s % 1) * 1e6), tzinfo=timezone.utc)
