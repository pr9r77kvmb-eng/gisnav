"""AIS (ITU-R M.1371) !AIVDM / !AIVDO encode and decode.

Message types: 1/2/3 (class A position), 5 (class A static/voyage), 18 (class B position),
19 (class B extended), 24 (class B static, parts A and B). Multi-fragment sentences are
reassembled by AisDecoder. Thin own code; pyais is used as a test oracle only.

Decoded/encodable dict keys: type, repeat, mmsi, class ('A'|'B'), and per type:
  position: nav_status, sog_kn, cog_deg, hdg_deg, lat, lon, second, accuracy
  type 5:   imo, callsign, name, ship_type, to_bow, to_stern, to_port, to_starboard, epfd,
            eta_month, eta_day, eta_hour, eta_minute, draught_m, destination
  type 19:  position keys + name, ship_type, dimensions
  type 24:  part (0 = name, 1 = type/callsign/dimensions), name | ship_type, vendor_id, callsign, dims
Unavailable values decode to None.
"""
from __future__ import annotations

from typing import Any

from .sentences import split, wrap

CLASS_A = (1, 2, 3, 5)
CLASS_B = (18, 19, 24)
_MAX_PAYLOAD = 60  # armoured chars per fragment (keeps a sentence under the 82-char limit)


# ---- bit helpers ---------------------------------------------------------

class _W:
    def __init__(self) -> None:
        self.b: list[str] = []

    def u(self, v: int, n: int) -> None:
        v = int(v)
        self.b.append(format(v & ((1 << n) - 1), f"0{n}b"))

    def s(self, v: int, n: int) -> None:
        self.u(v, n)  # two's complement via masking

    def t(self, text: str, chars: int) -> None:
        text = (text or "").upper()[:chars].ljust(chars, "@")
        for ch in text:
            o = ord(ch)
            v = o - 64 if 64 <= o <= 95 else (o if 32 <= o <= 63 else 32)
            self.u(v, 6)

    def bits(self) -> str:
        return "".join(self.b)


class _R:
    def __init__(self, bits: str) -> None:
        self.bits = bits
        self.p = 0

    def _take(self, n: int) -> str:
        seg = self.bits[self.p:self.p + n]
        self.p += n
        return seg.ljust(n, "0")  # short payloads read as zeros (spare / truncated tail)

    def u(self, n: int) -> int:
        return int(self._take(n), 2)

    def s(self, n: int) -> int:
        v = self.u(n)
        return v - (1 << n) if v >= 1 << (n - 1) else v

    def t(self, chars: int) -> str:
        out = []
        for _ in range(chars):
            v = self.u(6)
            out.append(chr(v + 64) if v < 32 else chr(v))
        return "".join(out).rstrip("@ ").strip()


def armour(bits: str) -> tuple[str, int]:
    fill = (-len(bits)) % 6
    bits += "0" * fill
    out = []
    for i in range(0, len(bits), 6):
        v = int(bits[i:i + 6], 2)
        out.append(chr(v + 48 if v < 40 else v + 56))
    return "".join(out), fill


def dearmour(payload: str, fill: int = 0) -> str:
    bits = []
    for ch in payload:
        v = ord(ch) - 48
        if v > 40:
            v -= 8
        if not 0 <= v < 64:
            raise ValueError(f"bad AIS payload char {ch!r}")
        bits.append(format(v, "06b"))
    s = "".join(bits)
    return s[:len(s) - fill] if fill else s


# ---- encode --------------------------------------------------------------

def _enc_pos(w: _W, m: dict, b: bool) -> None:
    sog = m.get("sog_kn")
    cog = m.get("cog_deg")
    hdg = m.get("hdg_deg")
    lat, lon = m.get("lat"), m.get("lon")
    w.u(1023 if sog is None else min(1022, round(sog * 10)), 10)
    w.u(int(bool(m.get("accuracy"))), 1)
    w.s(round(181 * 600000) if lon is None else round(lon * 600000), 28)
    w.s(round(91 * 600000) if lat is None else round(lat * 600000), 27)
    w.u(3600 if cog is None else round(cog * 10) % 3600, 12)
    w.u(511 if hdg is None else round(hdg) % 360, 9)
    w.u(m.get("second", 60), 6)


def _bits(m: dict) -> str:
    t = m["type"]
    w = _W()
    w.u(t, 6)
    w.u(m.get("repeat", 0), 2)
    w.u(m["mmsi"], 30)
    if t in (1, 2, 3):
        w.u(m.get("nav_status", 15), 4)
        w.s(-128, 8)                      # rate of turn: not available
        _enc_pos(w, m, False)             # sog .. second  (note order: sog first)
        w.u(0, 2)
        w.u(0, 3)
        w.u(0, 1)
        w.u(0, 19)
    elif t == 5:
        w.u(0, 2)
        w.u(m.get("imo", 0), 30)
        w.t(m.get("callsign", ""), 7)
        w.t(m.get("name", ""), 20)
        w.u(m.get("ship_type", 0), 8)
        for k, n in (("to_bow", 9), ("to_stern", 9), ("to_port", 6), ("to_starboard", 6)):
            w.u(m.get(k, 0), n)
        w.u(m.get("epfd", 1), 4)
        w.u(m.get("eta_month", 0), 4)
        w.u(m.get("eta_day", 0), 5)
        w.u(m.get("eta_hour", 24), 5)
        w.u(m.get("eta_minute", 60), 6)
        w.u(round((m.get("draught_m") or 0) * 10), 8)
        w.t(m.get("destination", ""), 20)
        w.u(0, 1)
        w.u(0, 1)
    elif t == 18:
        w.u(0, 8)
        _enc_pos(w, m, True)
        w.u(0, 2)
        w.u(1, 1)   # CS unit
        w.u(0, 5)   # display, dsc, band, msg22, assigned
        w.u(0, 1)   # raim
        w.u(0, 20)  # radio
    elif t == 19:
        w.u(0, 8)
        _enc_pos(w, m, True)
        w.u(0, 4)
        w.t(m.get("name", ""), 20)
        w.u(m.get("ship_type", 0), 8)
        for k, n in (("to_bow", 9), ("to_stern", 9), ("to_port", 6), ("to_starboard", 6)):
            w.u(m.get(k, 0), n)
        w.u(m.get("epfd", 1), 4)
        w.u(0, 1)
        w.u(0, 1)
        w.u(0, 1)
        w.u(0, 4)
    elif t == 24:
        part = m.get("part", 0)
        w.u(part, 2)
        if part == 0:
            w.t(m.get("name", ""), 20)
            w.u(0, 8)  # spare to 168 bits
        else:
            w.u(m.get("ship_type", 0), 8)
            w.t(m.get("vendor_id", ""), 3)
            w.u(0, 4)
            w.u(0, 20)
            w.t(m.get("callsign", ""), 7)
            for k, n in (("to_bow", 9), ("to_stern", 9), ("to_port", 6), ("to_starboard", 6)):
                w.u(m.get(k, 0), n)
            w.u(0, 6)
    else:
        raise ValueError(f"unsupported AIS message type {t}")
    return w.bits()


def encode(msg: dict[str, Any], kind: str = "VDM", talker: str = "AI", channel: str = "A",
           seq_id: int | None = None) -> list[str]:
    """Encode one AIS message dict into one or more !AIVDM/!AIVDO sentences.
    kind 'VDM' = heard from other vessel, 'VDO' = own ship. seq_id is needed (and defaulted
    to 1) only for multi-fragment messages."""
    payload, fill = armour(_bits(msg))
    chunks = [payload[i:i + _MAX_PAYLOAD] for i in range(0, len(payload), _MAX_PAYLOAD)] or [""]
    n = len(chunks)
    seq = "" if n == 1 else str(seq_id if seq_id is not None else 1)
    out = []
    for i, ch in enumerate(chunks, 1):
        f = fill if i == n else 0
        out.append(wrap(f"{talker}{kind},{n},{i},{seq},{channel},{ch},{f}", "!"))
    return out


# ---- decode --------------------------------------------------------------

def _dec_pos(r: _R) -> dict:
    sog = r.u(10)
    acc = r.u(1)
    lon = r.s(28)
    lat = r.s(27)
    cog = r.u(12)
    hdg = r.u(9)
    sec = r.u(6)
    return {
        "sog_kn": None if sog == 1023 else sog / 10.0,
        "accuracy": bool(acc),
        "lon": None if lon == 181 * 600000 or abs(lon) > 180 * 600000 else lon / 600000.0,
        "lat": None if lat == 91 * 600000 or abs(lat) > 90 * 600000 else lat / 600000.0,
        "cog_deg": None if cog >= 3600 else cog / 10.0,
        "hdg_deg": None if hdg == 511 else float(hdg),
        "second": sec,
    }


def decode_bits(bits: str) -> dict[str, Any] | None:
    """Decode a de-armoured payload; None for unsupported message types."""
    r = _R(bits)
    t = r.u(6)
    m: dict[str, Any] = {"type": t, "repeat": r.u(2), "mmsi": r.u(30)}
    if t in (1, 2, 3):
        m["class"] = "A"
        m["nav_status"] = r.u(4)
        r.s(8)
        m.update(_dec_pos(r))
    elif t == 5:
        m["class"] = "A"
        r.u(2)
        m["imo"] = r.u(30)
        m["callsign"] = r.t(7)
        m["name"] = r.t(20)
        m["ship_type"] = r.u(8)
        m["to_bow"], m["to_stern"], m["to_port"], m["to_starboard"] = r.u(9), r.u(9), r.u(6), r.u(6)
        m["epfd"] = r.u(4)
        m["eta_month"], m["eta_day"], m["eta_hour"], m["eta_minute"] = r.u(4), r.u(5), r.u(5), r.u(6)
        m["draught_m"] = r.u(8) / 10.0
        m["destination"] = r.t(20)
    elif t == 18:
        m["class"] = "B"
        r.u(8)
        m.update(_dec_pos(r))
    elif t == 19:
        m["class"] = "B"
        r.u(8)
        m.update(_dec_pos(r))
        r.u(4)
        m["name"] = r.t(20)
        m["ship_type"] = r.u(8)
        m["to_bow"], m["to_stern"], m["to_port"], m["to_starboard"] = r.u(9), r.u(9), r.u(6), r.u(6)
        m["epfd"] = r.u(4)
    elif t == 24:
        m["class"] = "B"
        part = r.u(2)
        m["part"] = part
        if part == 0:
            m["name"] = r.t(20)
        else:
            m["ship_type"] = r.u(8)
            m["vendor_id"] = r.t(3)
            r.u(4)
            r.u(20)
            m["callsign"] = r.t(7)
            m["to_bow"], m["to_stern"], m["to_port"], m["to_starboard"] = r.u(9), r.u(9), r.u(6), r.u(6)
    else:
        return None
    return m


class AisDecoder:
    """Stateful decoder: feed sentences one by one; returns a message dict when one completes.

    Result has extra key 'own' (True for !AIVDO). Non-AIS or unsupported types return None;
    malformed sentences raise ValueError."""

    def __init__(self, strict: bool = True) -> None:
        self.strict = strict
        self._frags: dict[tuple, dict[int, str]] = {}

    def feed(self, line: str) -> dict[str, Any] | None:
        s = line.strip()
        if not s.startswith("!"):
            return None
        addr, f = split(s, self.strict)
        if not addr.endswith(("VDM", "VDO")):
            return None
        total, num, seq, chan, payload, fill = int(f[0]), int(f[1]), f[2], f[3], f[4], int(f[5] or 0)
        own = addr.endswith("VDO")
        if total == 1:
            full, last_fill = payload, fill
        else:
            key = (addr, seq, chan, total)
            frags = self._frags.setdefault(key, {})
            if num == 1:
                frags.clear()
            frags[num] = payload
            if len(self._frags) > 64:
                self._frags.pop(next(iter(self._frags)))
            if len(frags) < total or num != total:
                return None
            if any(i not in frags for i in range(1, total + 1)):
                return None
            full = "".join(frags[i] for i in range(1, total + 1))
            last_fill = fill
            del self._frags[key]
        msg = decode_bits(dearmour(full, last_fill))
        if msg is not None:
            msg["own"] = own
        return msg
