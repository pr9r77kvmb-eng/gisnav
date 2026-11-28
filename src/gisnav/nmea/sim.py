"""NMEA 0183 + AIS simulator: replays a 1 Hz track and moving AIS targets over UDP and TCP.

LAN only: every destination/bind address must be loopback, link-local, RFC1918 private or the
limited broadcast 255.255.255.255. Public addresses are refused.

Track file: CSV with header  t,lat,lon,sog_kn,cog_deg,hdg_deg  (one row per second).
AIS file:   JSON list of targets: {mmsi,name,class:"A"|"B",ship_type,callsign,lat,lon,sog_kn,
            cog_deg,[nav_status],[to_bow,to_stern,to_port,to_starboard],[destination]}.
            Targets move by dead reckoning from their start position and restart each loop.
"""
from __future__ import annotations

import csv
import ipaddress
import json
import math
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable

from . import ais, sentences

M_PER_DEG_LAT = 111320.0
MS_PER_KN = 0.514444


# ---- LAN-only address guard ---------------------------------------------

def check_lan(host: str) -> str:
    """Return the IP string if host is a LAN-safe address, else raise ValueError."""
    if host in ("localhost", ""):
        host = "127.0.0.1"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as e:
        raise ValueError(f"{host!r}: give a numeric IP address (private range)") from e
    if ip.version != 4:
        raise ValueError(f"{host}: only IPv4 supported")
    if ip == ipaddress.ip_address("255.255.255.255") or ip.is_loopback or ip.is_link_local or ip.is_private:
        if ip.is_unspecified or ip.is_multicast:
            raise ValueError(f"{host}: not a LAN host address")
        return str(ip)
    raise ValueError(f"{host}: public address refused (LAN only)")


def parse_hostport(s: str, default_port: int = 10110) -> tuple[str, int]:
    host, _, port = s.rpartition(":")
    if not host:
        host, port = s, str(default_port)
    return check_lan(host), int(port)


# ---- track / targets ----------------------------------------------------

@dataclass
class TrackPoint:
    lat: float
    lon: float
    sog_kn: float
    cog_deg: float
    hdg_deg: float


def load_track(path: str | Path) -> list[TrackPoint]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [TrackPoint(float(r["lat"]), float(r["lon"]), float(r["sog_kn"]),
                           float(r["cog_deg"]), float(r.get("hdg_deg") or r["cog_deg"]))
                for r in csv.DictReader(fh)]


def load_targets(path: str | Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _bearing(lat1, lon1, lat2, lon2) -> float:
    dy = (lat2 - lat1) * M_PER_DEG_LAT
    dx = (lon2 - lon1) * M_PER_DEG_LAT * math.cos(math.radians((lat1 + lat2) / 2))
    return math.degrees(math.atan2(dx, dy)) % 360


def make_track(waypoints: list[tuple[float, float]], duration_s: int = 600, closed: bool = True,
               ramp_s: int = 45) -> list[TrackPoint]:
    """Synthetic 1 Hz track through waypoints (lat, lon) at constant speed, covering the whole
    path in duration_s seconds, with a slow start (ramp). Heading = course (no leeway)."""
    pts = list(waypoints) + ([waypoints[0]] if closed else [])
    seg = []
    for a, b in zip(pts, pts[1:]):
        dy = (b[0] - a[0]) * M_PER_DEG_LAT
        dx = (b[1] - a[1]) * M_PER_DEG_LAT * math.cos(math.radians(a[0]))
        seg.append((math.hypot(dx, dy), _bearing(*a, *b)))
    total = sum(s[0] for s in seg)
    def factor(t: int) -> float:
        return min(1.0, 0.25 + 0.75 * t / ramp_s)
    v = total / sum(factor(t) for t in range(duration_s))  # m/s cruising; ramp included
    out: list[TrackPoint] = []
    s_cum = 0.0
    for t in range(duration_s + 1):
        speed = v * factor(t)
        d = s_cum
        # locate segment
        i, acc = 0, 0.0
        while i < len(seg) - 1 and d > acc + seg[i][0]:
            acc += seg[i][0]
            i += 1
        f = min(1.0, (d - acc) / seg[i][0]) if seg[i][0] else 0.0
        a, b = pts[i], pts[i + 1]
        out.append(TrackPoint(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f,
                              speed / MS_PER_KN, seg[i][1], seg[i][1]))
        s_cum += speed
    return out


def write_track(track: list[TrackPoint], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "lat", "lon", "sog_kn", "cog_deg", "hdg_deg"])
        for t, p in enumerate(track):
            w.writerow([t, f"{p.lat:.6f}", f"{p.lon:.6f}", f"{p.sog_kn:.1f}", f"{p.cog_deg:.1f}", f"{p.hdg_deg:.1f}"])


def ais_interval_s(msg_class: str, sog_kn: float) -> float:
    """Reporting interval. Class A follows ITU-R M.1371 for underway speeds (2 s above 14 kn,
    10 s below; 3 min at anchor, shortened here to 30 s so test sessions are not dull).
    Class B 'CS': 30 s above 2 kn, otherwise 60 s (spec: 3 min)."""
    if msg_class == "A":
        return 30.0 if sog_kn < 0.5 else (10.0 if sog_kn <= 14 else 2.0)
    return 30.0 if sog_kn > 2 else 60.0


STATIC_INTERVAL_S = 360.0


# ---- the simulator core (pure; no sockets) -----------------------------

@dataclass
class Dropout:
    start_s: float
    duration_s: float
    mode: str = "silent"   # "silent": no own-ship output;  "void": RMC status V + GGA quality 0

    def covers(self, t: float) -> bool:
        return self.start_s <= t < self.start_s + self.duration_s


def parse_dropout(s: str) -> Dropout:
    """'START:DURATION[:silent|void]' in seconds of simulated time."""
    p = s.split(":")
    return Dropout(float(p[0]), float(p[1]), p[2] if len(p) > 2 else "silent")


@dataclass
class Simulator:
    track: list[TrackPoint]
    targets: list[dict] = field(default_factory=list)
    start_time: datetime | None = None
    loop: bool = False
    dropouts: list[Dropout] = field(default_factory=list)
    extra: tuple[str, ...] = ()          # any of "GLL", "HDG"
    mag_var_deg: float = -7.0            # Miami area, for HDG output

    def __post_init__(self) -> None:
        self.start_time = self.start_time or datetime.now(timezone.utc)
        self._due: dict[tuple[int, str], float] = {}
        self._seq = 0

    def target_state(self, tgt: dict, t: float) -> dict:
        n = len(self.track)
        tl = t % n if self.loop else t
        d = tgt.get("sog_kn", 0.0) * MS_PER_KN * tl
        cog = math.radians(tgt.get("cog_deg", 0.0))
        lat = tgt["lat"] + d * math.cos(cog) / M_PER_DEG_LAT
        lon = tgt["lon"] + d * math.sin(cog) / (M_PER_DEG_LAT * math.cos(math.radians(tgt["lat"])))
        return {"lat": lat, "lon": lon}

    def tick(self, i: int) -> list[str] | None:
        """Sentences for simulated second i, or None when the track has ended (no loop)."""
        n = len(self.track)
        if i >= n and not self.loop:
            return None
        p = self.track[i % n]
        now = self.start_time + timedelta(seconds=i)
        out: list[str] = []
        drop = next((d for d in self.dropouts if d.covers(i)), None)
        if drop is None or drop.mode == "void":
            valid = drop is None
            out.append(sentences.rmc(now, p.lat, p.lon, p.sog_kn, p.cog_deg, valid=valid))
            out.append(sentences.gga(now, p.lat, p.lon, quality=1 if valid else 0, nsat=9 if valid else 0))
            out.append(sentences.vtg(p.cog_deg, p.sog_kn))
            out.append(sentences.hdt(p.hdg_deg))
            if "GLL" in self.extra:
                out.append(sentences.gll(now, p.lat, p.lon, valid=valid))
            if "HDG" in self.extra:
                out.append(sentences.hdg(p.hdg_deg - self.mag_var_deg, 0.0, self.mag_var_deg))
        out.extend(self._ais(i))
        return out

    def _ais(self, i: int) -> list[str]:
        out: list[str] = []
        for tgt in self.targets:
            cls = tgt.get("class", "A")
            st = self.target_state(tgt, i)
            sog = tgt.get("sog_kn", 0.0)
            base = {"mmsi": tgt["mmsi"], "lat": st["lat"], "lon": st["lon"], "sog_kn": sog,
                    "cog_deg": tgt.get("cog_deg", 0.0), "hdg_deg": tgt.get("hdg_deg", tgt.get("cog_deg", 0.0)),
                    "second": i % 60}
            dims = {k: tgt.get(k, 0) for k in ("to_bow", "to_stern", "to_port", "to_starboard")}
            key_pos, key_st = (tgt["mmsi"], "pos"), (tgt["mmsi"], "static")
            if i >= self._due.get(key_pos, 0):
                self._due[key_pos] = i + ais_interval_s(cls, sog)
                m = {"type": 3 if cls == "A" else 18, **base}
                if cls == "A":
                    m["nav_status"] = tgt.get("nav_status", 0)
                out += ais.encode(m)
            if i >= self._due.get(key_st, 0):
                self._due[key_st] = i + STATIC_INTERVAL_S
                if cls == "A":
                    self._seq = self._seq % 9 + 1
                    out += ais.encode({"type": 5, "mmsi": tgt["mmsi"], "name": tgt.get("name", ""),
                                       "callsign": tgt.get("callsign", ""), "ship_type": tgt.get("ship_type", 0),
                                       "destination": tgt.get("destination", ""),
                                       "draught_m": tgt.get("draught_m", 0), **dims}, seq_id=self._seq)
                else:
                    out += ais.encode({"type": 24, "mmsi": tgt["mmsi"], "part": 0, "name": tgt.get("name", "")})
                    out += ais.encode({"type": 24, "mmsi": tgt["mmsi"], "part": 1,
                                       "ship_type": tgt.get("ship_type", 0),
                                       "callsign": tgt.get("callsign", ""), **dims})
        return out


# ---- transports ---------------------------------------------------------

class Sender:
    """UDP (unicast or broadcast) and/or TCP-server fan-out for NMEA lines."""

    def __init__(self, udp: tuple[str, int] | None = None, tcp: tuple[str, int] | None = None) -> None:
        self.udp = udp
        self._usock: socket.socket | None = None
        self._clients: list[socket.socket] = []
        self._lock = threading.Lock()
        self._srv: socket.socket | None = None
        self.tcp_addr: tuple[str, int] | None = None
        if udp:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            if udp[0].endswith(".255") or udp[0] == "255.255.255.255":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._usock = s
        if tcp:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(tcp)
            srv.listen(5)
            self._srv = srv
            self.tcp_addr = srv.getsockname()
            threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while self._srv:
            try:
                c, _ = self._srv.accept()
            except OSError:
                return
            with self._lock:
                self._clients.append(c)

    def send(self, lines: Iterable[str]) -> None:
        lines = list(lines)
        if not lines:
            return
        data = "".join(l + "\r\n" for l in lines).encode("ascii")
        if self._usock and self.udp:
            # one datagram per line: many gateways do this and it keeps datagrams small
            for l in lines:
                self._usock.sendto((l + "\r\n").encode("ascii"), self.udp)
        with self._lock:
            for c in list(self._clients):
                try:
                    c.sendall(data)
                except OSError:
                    self._clients.remove(c)
                    c.close()

    def close(self) -> None:
        if self._usock:
            self._usock.close()
        srv, self._srv = self._srv, None
        if srv:
            srv.close()
        with self._lock:
            for c in self._clients:
                c.close()
            self._clients.clear()


def run(sim: Simulator, sender: Sender, rate: float = 1.0, count: int | None = None,
        stop: threading.Event | None = None, on_tick: Callable[[int, list[str]], None] | None = None) -> int:
    """Send sim ticks at `rate` ticks per second (1 = real time). Returns ticks sent.
    count limits the number of ticks (None = whole track, or forever with loop)."""
    stop = stop or threading.Event()
    i = 0
    nxt = time.monotonic()
    while not stop.is_set() and (count is None or i < count):
        lines = sim.tick(i)
        if lines is None:
            break
        sender.send(lines)
        if on_tick:
            on_tick(i, lines)
        i += 1
        nxt += 1.0 / rate
        delay = nxt - time.monotonic()
        if delay > 0:
            stop.wait(delay)
    return i
