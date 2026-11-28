"""NMEA/AIS -> WebSocket bridge for the web viewer (browsers cannot open raw TCP/UDP).

    from gisnav.nmea.bridge import router
    app.include_router(router)          # GET /nmea/status, WebSocket /nmea/ws

Import-safe: nothing is opened at import time. Listeners start on the first WebSocket client
(or when the app calls `await hub.ensure_started()` from a startup handler).

Config (env, read at import; also settable per connection with ws query params):
  GISNAV_NMEA_UDP_PORT   UDP port to listen on (default 10110; 0 = off)
  GISNAV_NMEA_TCP        host:port of a gateway's TCP server to connect to (default none)
  GISNAV_NMEA_STALE_S    seconds without a valid fix before stale=true (default 5)
Query params on /nmea/ws: ?udp=<port>&tcp=<host:port>&stale=<seconds>

JSON messages to the client:
  {"type":"fix","lat","lon","sog_kn","cog_deg","hdg_deg","fix_quality","ts","source","stale"}
  {"type":"ais","mmsi","lat","lon","sog_kn","cog_deg","hdg_deg","name","ship_type","class","ts","own"}
  {"type":"status", ...}   (on connect)
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from . import ais, sentences
from .sim import parse_hostport

router = APIRouter()


class NmeaHub:
    def __init__(self, udp_port: int | None = 10110, tcp: tuple[str, int] | None = None,
                 stale_after_s: float = 5.0, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime] | None = None, udp_bind: str = "0.0.0.0") -> None:
        self.udp_port = udp_port or None
        self.tcp = tcp
        self.udp_bind = udp_bind
        self.stale_after_s = stale_after_s
        self.clock = clock
        self.wall = wall or (lambda: datetime.now(timezone.utc))
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._decoder = ais.AisDecoder(strict=False)
        self._ais: dict[int, dict[str, Any]] = {}
        self.reset_state()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: list[asyncio.Task] = []
        self._transport: asyncio.DatagramTransport | None = None
        self.listening: dict[str, Any] = {"udp": False, "tcp": False}

    @classmethod
    def from_env(cls) -> "NmeaHub":
        tcp = os.environ.get("GISNAV_NMEA_TCP")
        return cls(udp_port=int(os.environ.get("GISNAV_NMEA_UDP_PORT", "10110")),
                   tcp=parse_hostport(tcp) if tcp else None,
                   stale_after_s=float(os.environ.get("GISNAV_NMEA_STALE_S", "5")))

    def reset_state(self) -> None:
        self.pos: dict[str, Any] = {"lat": None, "lon": None, "sog_kn": None, "cog_deg": None,
                                    "hdg_deg": None}
        self.rmc_valid: bool | None = None
        self.gga_quality: int | None = None
        self.t_rx: float | None = None
        self.t_valid: float | None = None
        self.t_rmc = self.t_gga = self.t_hdt = -1e9
        self.source = ""
        self.n_ok = self.n_bad = 0
        self._stale_sent = False
        self.last_valid = False
        self._ts = None
        self._ais.clear()

    # ---- subscribers -------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=2000)
        self._subs.append((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs = [s for s in self._subs if s[1] is not q]

    @staticmethod
    def _put(q: asyncio.Queue, msg: dict) -> None:
        try:
            q.put_nowait(msg)
        except asyncio.QueueFull:
            pass

    def _publish(self, msg: dict) -> None:
        for loop, q in list(self._subs):
            try:
                loop.call_soon_threadsafe(self._put, q, msg)
            except RuntimeError:       # loop closed
                self.unsubscribe(q)

    # ---- sentence handling ---------------------------------------------
    def feed_line(self, line: str, source: str = "nmea-udp") -> None:
        """Parse one NMEA line (thread-safe for subscribers). Bad lines are counted, not raised."""
        line = line.strip()
        if not line:
            return
        now = self.clock()
        try:
            if line.startswith("!"):
                msg = self._decoder.feed(line)
                self.n_ok += 1
                self.t_rx = now
                if msg is not None:
                    self._on_ais(msg)
                return
            s = sentences.parse(line, strict=False)
        except (ValueError, IndexError):
            self.n_bad += 1
            return
        self.n_ok += 1
        self.t_rx = now
        if s is None:
            return
        self.source = source
        k = s["type"]
        emit = False
        if k == "RMC":
            self.t_rmc = now
            self.rmc_valid = s["valid"]
            if s["lat"] is not None and s["lon"] is not None:
                self.pos.update(lat=s["lat"], lon=s["lon"])
            if s["sog_kn"] is not None:
                self.pos["sog_kn"] = s["sog_kn"]
            if s["cog_deg"] is not None:
                self.pos["cog_deg"] = s["cog_deg"]
            self._ts = s.get("time")
            emit = True
        elif k == "GGA":
            self.t_gga = now
            self.gga_quality = s["quality"]
            if s["quality"] > 0 and s["lat"] is not None and s["lon"] is not None:
                self.pos.update(lat=s["lat"], lon=s["lon"])
            if now - self.t_rmc > 2.0:           # no RMC: GGA drives fixes
                self._ts = s.get("time")
                self.rmc_valid = None
                emit = True
        elif k == "GLL":
            if now - self.t_rmc > 2.0 and now - self.t_gga > 2.0:
                if s["lat"] is not None and s["lon"] is not None:
                    self.pos.update(lat=s["lat"], lon=s["lon"])
                self.rmc_valid = s["valid"]
                self.gga_quality = None
                self._ts = s.get("time")
                emit = True
        elif k == "VTG":
            if now - self.t_rmc > 2.0:
                if s["sog_kn"] is not None:
                    self.pos["sog_kn"] = s["sog_kn"]
                if s["cog_deg"] is not None:
                    self.pos["cog_deg"] = s["cog_deg"]
        elif k == "HDT":
            self.t_hdt = now
            if s["hdg_deg"] is not None:
                self.pos["hdg_deg"] = s["hdg_deg"]
        elif k == "HDG":
            if now - self.t_hdt > 3.0 and s["hdg_deg"] is not None:
                self.pos["hdg_deg"] = s["hdg_deg"]
        if emit:
            self._publish(self._fix_msg(now))

    def _valid(self, now: float) -> bool:
        ok = self.rmc_valid is not False
        if self.rmc_valid is None and self.gga_quality is None:
            ok = False
        if self.gga_quality is not None and now - self.t_gga <= 3.0 and self.gga_quality == 0:
            ok = False
        return ok and self.pos["lat"] is not None

    def _fix_msg(self, now: float) -> dict:
        valid = self.last_valid = self._valid(now)
        if valid:
            self.t_valid = now
        stale = self.is_stale(now)
        self._stale_sent = stale
        q = self.gga_quality if (self.gga_quality is not None and now - self.t_gga <= 3.0) else (1 if valid else 0)
        ts = self._ts or self.wall()
        return {"type": "fix", **self.pos, "fix_quality": q, "ts": ts.isoformat(),
                "source": self.source, "stale": stale}

    def is_stale(self, now: float | None = None) -> bool:
        now = self.clock() if now is None else now
        if self.t_valid is None or not self.last_valid:
            return True
        return now - self.t_valid > self.stale_after_s

    def tick(self) -> None:
        """Call about once a second: emit a stale=true fix when the fix goes stale (a dropout
        sends nothing, so staleness cannot be noticed from incoming sentences alone)."""
        if self.t_valid is None or self.pos["lat"] is None:
            return
        now = self.clock()
        stale = self.is_stale(now)
        if stale and not self._stale_sent:
            self._stale_sent = True
            q = 0
            ts = self.wall()
            self._publish({"type": "fix", **self.pos, "fix_quality": q, "ts": ts.isoformat(),
                           "source": self.source, "stale": True})

    def _on_ais(self, m: dict) -> None:
        mmsi = m["mmsi"]
        rec = self._ais.setdefault(mmsi, {"mmsi": mmsi, "name": None, "ship_type": None,
                                          "class": m["class"]})
        if len(self._ais) > 2000:
            self._ais.pop(next(iter(self._ais)))
        rec["class"] = m["class"]
        for k in ("name", "ship_type"):
            if m.get(k) not in (None, "") and (k != "ship_type" or m.get(k) != 0 or rec[k] is None):
                rec[k] = m[k]
        if m["type"] in (1, 2, 3, 18, 19) and m.get("lat") is not None and m.get("lon") is not None:
            rec.update(lat=m["lat"], lon=m["lon"], sog_kn=m.get("sog_kn"), cog_deg=m.get("cog_deg"),
                       hdg_deg=m.get("hdg_deg"), own=m.get("own", False))
            self._publish(self._ais_msg(rec))

    def _ais_msg(self, rec: dict) -> dict:
        return {"type": "ais", "mmsi": rec["mmsi"], "lat": rec.get("lat"), "lon": rec.get("lon"),
                "sog_kn": rec.get("sog_kn"), "cog_deg": rec.get("cog_deg"), "hdg_deg": rec.get("hdg_deg"),
                "name": rec.get("name"), "ship_type": rec.get("ship_type"), "class": rec["class"],
                "ts": self.wall().isoformat(), "own": rec.get("own", False)}

    # ---- status / snapshot -------------------------------------------
    def status(self) -> dict:
        now = self.clock()
        return {"udp_port": self.udp_port, "tcp": f"{self.tcp[0]}:{self.tcp[1]}" if self.tcp else None,
                "listening": dict(self.listening), "stale_after_s": self.stale_after_s,
                "stale": self.is_stale(now), "source": self.source or None,
                "last_sentence_age_s": None if self.t_rx is None else round(now - self.t_rx, 2),
                "sentences_ok": self.n_ok, "sentences_bad": self.n_bad, "ais_targets": len(self._ais),
                "subscribers": len(self._subs)}

    def snapshot(self) -> list[dict]:
        out: list[dict] = []
        if self.pos["lat"] is not None:
            out.append(self._fix_msg(self.clock()))
        out += [self._ais_msg(r) for r in self._ais.values() if r.get("lat") is not None]
        return out

    # ---- listeners (opened lazily) -------------------------------------
    def configure(self, udp: int | None = ..., tcp: str | None = ..., stale: float | None = None) -> None:  # type: ignore[assignment]
        if udp is not ...:
            self.udp_port = udp or None
        if tcp is not ...:
            self.tcp = parse_hostport(tcp) if tcp else None
        if stale:
            self.stale_after_s = stale

    async def ensure_started(self) -> None:
        loop = asyncio.get_running_loop()
        if self._loop is loop and self._tasks:
            return
        await self.stop()
        self._loop = loop
        self._tasks = [loop.create_task(self._ticker())]
        if self.udp_port:
            try:
                self._transport, _ = await loop.create_datagram_endpoint(
                    lambda: _Udp(self), local_addr=(self.udp_bind, self.udp_port))
                self.listening["udp"] = True
            except OSError:
                self.listening["udp"] = False
        if self.tcp:
            self._tasks.append(loop.create_task(self._tcp_client(*self.tcp)))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        self._tasks = []
        if self._transport:
            try:
                self._transport.close()
            except RuntimeError:
                pass
            self._transport = None
        self.listening = {"udp": False, "tcp": False}
        self._loop = None

    async def _ticker(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            self.tick()

    async def _tcp_client(self, host: str, port: int) -> None:
        while True:
            try:
                r, w = await asyncio.open_connection(host, port)
                self.listening["tcp"] = True
                while line := await r.readline():
                    self.feed_line(line.decode("ascii", "replace"), "nmea-tcp")
                w.close()
            except (OSError, asyncio.IncompleteReadError):
                pass
            self.listening["tcp"] = False
            await asyncio.sleep(3.0)


class _Udp(asyncio.DatagramProtocol):
    def __init__(self, hub: NmeaHub) -> None:
        self.hub = hub

    def datagram_received(self, data: bytes, addr) -> None:
        for line in data.decode("ascii", "replace").splitlines():
            self.hub.feed_line(line, "nmea-udp")


hub = NmeaHub.from_env()


@router.get("/nmea/status")
async def nmea_status() -> dict:
    return hub.status()


@router.websocket("/nmea/ws")
async def nmea_ws(ws: WebSocket) -> None:
    await ws.accept()
    qp = ws.query_params
    try:
        hub.configure(udp=int(qp["udp"]) if "udp" in qp else ...,  # type: ignore[arg-type]
                      tcp=qp["tcp"] if "tcp" in qp else ...,  # type: ignore[arg-type]
                      stale=float(qp["stale"]) if "stale" in qp else None)
    except ValueError as e:
        await ws.send_json({"type": "error", "error": str(e)})
        await ws.close(code=1008)
        return
    await hub.ensure_started()
    q = hub.subscribe()
    try:
        await ws.send_json({"type": "status", **hub.status()})
        for m in hub.snapshot():
            await ws.send_json(m)
        recv = asyncio.ensure_future(ws.receive())
        while True:
            get = asyncio.ensure_future(q.get())
            done, _ = await asyncio.wait({get, recv}, return_when=asyncio.FIRST_COMPLETED)
            if recv in done:
                get.cancel()
                if recv.result().get("type") == "websocket.disconnect":
                    break
                recv = asyncio.ensure_future(ws.receive())
            if get in done:
                await ws.send_json(get.result())
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(q)
