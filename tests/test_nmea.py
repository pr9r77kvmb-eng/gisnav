"""NMEA/AIS codecs, simulator and WebSocket bridge. pynmea2 and pyais are used as oracles
when installed (pip install pynmea2 pyais); those tests skip otherwise."""
from __future__ import annotations

import socket
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from gisnav.nmea import ais, bridge, sentences, sim

FIX = Path(__file__).parent / "fixtures" / "nmea"
RMC = "$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A"
GGA = "$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47"
GLL = "$GPGLL,4916.45,N,12311.12,W,225444,A,*1D"
VTG = "$GPVTG,054.7,T,034.4,M,005.5,N,010.2,K*48"
HDT = "$GPHDT,274.07,T*03"
T0 = datetime(2026, 11, 28, 12, 0, 0, tzinfo=timezone.utc)


# ---- sentences -----------------------------------------------------------

def test_checksum_roundtrip():
    s = sentences.wrap("GPXYZ,1,2,3")
    assert s.startswith("$GPXYZ,1,2,3*")
    assert sentences.split(s) == ("GPXYZ", ["1", "2", "3"])
    with pytest.raises(ValueError):
        sentences.split(s[:-2] + "00" if not s.endswith("00") else s[:-2] + "01")
    with pytest.raises(ValueError):
        sentences.split("$GPXYZ,1,2,3")           # strict: checksum required
    assert sentences.split("$GPXYZ,1,2,3", strict=False)[0] == "GPXYZ"


def test_known_sentences():
    r = sentences.parse(RMC)
    assert r["valid"] and r["lat"] == pytest.approx(48.1173) and r["lon"] == pytest.approx(11.516667, abs=1e-6)
    assert r["sog_kn"] == 22.4 and r["cog_deg"] == 84.4 and r["time"].year == 1994
    g = sentences.parse(GGA)
    assert g["quality"] == 1 and g["nsat"] == 8 and g["alt_m"] == 545.4
    ll = sentences.parse(GLL)
    assert ll["lat"] == pytest.approx(49.274167, abs=1e-6) and ll["lon"] == pytest.approx(-123.185333, abs=1e-6)
    v = sentences.parse(VTG)
    assert v["cog_deg"] == 54.7 and v["sog_kn"] == 5.5 and v["sog_kmh"] == 10.2
    assert sentences.parse(HDT)["hdg_deg"] == 274.07


def test_encode_decode_roundtrip():
    lat, lon = 25.72345, -80.23456
    r = sentences.parse(sentences.rmc(T0, lat, lon, 6.4, 123.4))
    assert r["lat"] == pytest.approx(lat, abs=2e-6) and r["lon"] == pytest.approx(lon, abs=2e-6)
    assert (r["sog_kn"], r["cog_deg"], r["valid"], r["time"]) == (6.4, 123.4, True, T0)
    assert not sentences.parse(sentences.rmc(T0, lat, lon, 0, 0, valid=False))["valid"]
    assert sentences.parse(sentences.gga(T0, lat, lon, quality=0))["quality"] == 0
    assert sentences.parse(sentences.vtg(10, 3.0))["sog_kmh"] == pytest.approx(5.6)
    assert sentences.parse(sentences.hdt(359.5))["hdg_deg"] == 359.5
    h = sentences.parse(sentences.hdg(100.0, 1.0, -7.0))
    assert h["hdg_deg"] == pytest.approx(94.0)
    assert sentences.parse(sentences.gll(T0, lat, lon))["lon"] == pytest.approx(lon, abs=2e-6)


def test_pynmea2_oracle():
    pynmea2 = pytest.importorskip("pynmea2")
    for s in (sentences.rmc(T0, 25.72345, -80.23456, 6.4, 123.4), sentences.gga(T0, 25.72345, -80.23456),
              sentences.gll(T0, 25.72345, -80.23456), sentences.vtg(10, 3.0), sentences.hdt(12.5),
              RMC, GGA, GLL, VTG, HDT):
        o = pynmea2.parse(s)           # validates our checksums too
        mine = sentences.parse(s)
        if mine["type"] in ("RMC", "GGA", "GLL"):
            assert o.latitude == pytest.approx(mine["lat"], abs=1e-9)
            assert o.longitude == pytest.approx(mine["lon"], abs=1e-9)
        if mine["type"] == "RMC":
            assert float(o.spd_over_grnd) == mine["sog_kn"]


# ---- AIS -----------------------------------------------------------------

def _rt(msg, **kw):
    dec = ais.AisDecoder()
    out = None
    lines = ais.encode(msg, **kw)
    for l in lines:
        out = dec.feed(l) or out
    return lines, out


def test_ais_type1_roundtrip():
    m = {"type": 1, "mmsi": 366053209, "lat": 25.7234, "lon": -80.2345, "sog_kn": 5.1, "cog_deg": 91.5,
         "hdg_deg": 90, "nav_status": 0, "second": 12}
    lines, d = _rt(m)
    assert len(lines) == 1 and lines[0].startswith("!AIVDM,1,1,,A,")
    assert d["mmsi"] == 366053209 and d["class"] == "A" and d["own"] is False
    assert d["lat"] == pytest.approx(25.7234, abs=1e-6) and d["lon"] == pytest.approx(-80.2345, abs=1e-6)
    assert (d["sog_kn"], d["cog_deg"], d["hdg_deg"], d["second"]) == (5.1, 91.5, 90.0, 12)
    assert ais.AisDecoder().feed(ais.encode(m, kind="VDO")[0])["own"] is True


def test_ais_unavailable_values():
    _, d = _rt({"type": 1, "mmsi": 1, "lat": None, "lon": None, "sog_kn": None, "cog_deg": None, "hdg_deg": None})
    assert d["lat"] is None and d["lon"] is None and d["sog_kn"] is None and d["cog_deg"] is None and d["hdg_deg"] is None


def test_ais_type5_multifragment():
    m = {"type": 5, "mmsi": 366999001, "name": "BAY CARGO", "callsign": "WDA1234", "ship_type": 70, "imo": 9123456,
         "to_bow": 60, "to_stern": 20, "to_port": 8, "to_starboard": 8, "draught_m": 4.5, "destination": "MIAMI",
         "eta_month": 12, "eta_day": 24, "eta_hour": 8, "eta_minute": 30}
    lines, d = _rt(m, seq_id=3)
    assert len(lines) == 2 and ",2,1,3,A," in lines[0] and ",2,2,3,A," in lines[1]
    for k in ("name", "callsign", "ship_type", "imo", "to_bow", "destination", "draught_m", "eta_day"):
        assert d[k] == m[k], k
    # a lone first fragment yields nothing; interleaved sequences are kept apart by seq id
    dec = ais.AisDecoder()
    other = ais.encode({**m, "mmsi": 366999002, "name": "OTHER"}, seq_id=4)
    assert dec.feed(lines[0]) is None and dec.feed(other[0]) is None
    assert dec.feed(lines[1])["name"] == "BAY CARGO"
    assert dec.feed(other[1])["name"] == "OTHER"


def test_ais_class_b():
    _, d = _rt({"type": 18, "mmsi": 338999003, "lat": -33.85, "lon": 151.21, "sog_kn": 0.3, "cog_deg": 359.9,
                "hdg_deg": None})
    assert d["class"] == "B" and d["lat"] == pytest.approx(-33.85, abs=1e-6) and d["hdg_deg"] is None
    _, d = _rt({"type": 19, "mmsi": 338999003, "lat": 25.7, "lon": -80.2, "name": "EXT B", "ship_type": 37})
    assert d["name"] == "EXT B" and d["ship_type"] == 37
    _, a = _rt({"type": 24, "mmsi": 338999003, "part": 0, "name": "SAILING FUN"})
    assert a["part"] == 0 and a["name"] == "SAILING FUN"
    _, b = _rt({"type": 24, "mmsi": 338999003, "part": 1, "ship_type": 37, "callsign": "WDC9012", "to_bow": 8})
    assert b["part"] == 1 and b["ship_type"] == 37 and b["callsign"] == "WDC9012" and b["to_bow"] == 8


def test_ais_pyais_oracle():
    pyais = pytest.importorskip("pyais")
    # published pyais/gpsd-style vector
    s = "!AIVDM,1,1,,B,15M67FC000G?ufbE`FepT@3n00Sa,0*5C"
    mine = ais.AisDecoder().feed(s)
    theirs = pyais.decode(s).asdict()
    assert mine["mmsi"] == theirs["mmsi"] == 366053209
    assert mine["lat"] == pytest.approx(theirs["lat"], abs=1e-6) and mine["lon"] == pytest.approx(theirs["lon"], abs=1e-6)
    assert mine["cog_deg"] == theirs["course"]
    # our encoder -> their decoder, for each supported type incl. fragments
    for m in ({"type": 3, "mmsi": 366999002, "lat": 25.69, "lon": -80.19, "sog_kn": 12.0, "cog_deg": 330.0, "hdg_deg": 331},
              {"type": 5, "mmsi": 366999001, "name": "BAY CARGO", "callsign": "WDA1234", "ship_type": 70,
               "destination": "MIAMI", "draught_m": 4.5},
              {"type": 18, "mmsi": 338999004, "lat": 25.7, "lon": -80.215, "sog_kn": 7.0, "cog_deg": 45.0, "hdg_deg": 45},
              {"type": 24, "mmsi": 338999003, "part": 0, "name": "SAILING FUN"},
              {"type": 24, "mmsi": 338999003, "part": 1, "ship_type": 37, "callsign": "WDC9012"}):
        t = pyais.decode(*ais.encode(m, seq_id=1)).asdict()
        assert t["mmsi"] == m["mmsi"]
        if "lat" in m:
            assert t["lat"] == pytest.approx(m["lat"], abs=1e-6) and t["lon"] == pytest.approx(m["lon"], abs=1e-6)
        if "name" in m:
            assert t["shipname" if m["type"] == 5 else "shipname"] == m["name"]
        if m["type"] == 5:
            assert t["callsign"] == "WDA1234" and t["destination"] == "MIAMI" and t["draught"] == 4.5
    # their encoder -> our decoder
    from pyais.encode import encode_dict
    lines = encode_dict({"type": 5, "mmsi": 123456789, "shipname": "THEIRS", "ship_type": 37, "destination": "KEY WEST"},
                        sentence_type="VDM")
    d = None
    dec = ais.AisDecoder()
    for l in lines:
        d = dec.feed(l) or d
    assert d["name"] == "THEIRS" and d["destination"] == "KEY WEST" and d["ship_type"] == 37


# ---- simulator ---------------------------------------------------------

def _sim(**kw):
    return sim.Simulator(sim.load_track(FIX / "biscayne-track.csv"), sim.load_targets(FIX / "ais-targets.json"),
                         start_time=T0, **kw)


def test_fixture_track_shape():
    tr = sim.load_track(FIX / "biscayne-track.csv")
    assert 590 <= len(tr) <= 620
    assert all(25.65 < p.lat < 25.75 and -80.26 < p.lon < -80.17 for p in tr)   # Biscayne Bay box


def test_sim_tick_content_and_ais_schedule():
    s = _sim(extra=("GLL", "HDG"))
    kinds0 = [l[3:6] for l in s.tick(0) if l.startswith("$")]
    assert kinds0 == ["RMC", "GGA", "VTG", "HDT", "GLL", "HDG"]
    all_lines = [l for i in range(1, 361) for l in s.tick(i)]
    all_lines = s.tick(0) + all_lines
    dec = ais.AisDecoder()
    msgs = [m for l in all_lines if l.startswith("!") for m in [dec.feed(l)] if m]
    by_type = {}
    for m in msgs:
        by_type.setdefault((m["mmsi"], m["type"]), []).append(m)
    assert len(by_type[(366999002, 3)]) >= 30          # 12 kn class A: every 10 s -> ~36
    assert (366999001, 5) in by_type and (338999003, 24) in by_type
    assert len(by_type[(366999001, 5)]) >= 1
    assert all(m["lat"] is not None for k, v in by_type.items() if k[1] in (3, 18) for m in v)


def test_sim_dropouts():
    s = _sim(dropouts=[sim.parse_dropout("10:5"), sim.parse_dropout("30:5:void")])
    assert not [l for l in s.tick(12) if l.startswith("$")]            # silent
    v = [sentences.parse(l) for l in s.tick(31) if l.startswith("$")]
    assert not v[0]["valid"] and v[1]["quality"] == 0                  # void
    assert sentences.parse(s.tick(40)[0])["valid"]


def test_lan_only_guard():
    for ok in ("127.0.0.1", "192.168.1.255", "10.1.2.3", "172.16.0.9", "255.255.255.255", "169.254.1.1", "localhost"):
        sim.check_lan(ok)
    for bad in ("8.8.8.8", "1.1.1.1", "example.com", "0.0.0.0", "224.0.0.1", "::1"):
        with pytest.raises(ValueError):
            sim.check_lan(bad)
    assert sim.parse_hostport("192.168.1.20:2000") == ("192.168.1.20", 2000)


def test_sim_udp_loopback():
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", 0))
    rx.settimeout(0.5)
    port = rx.getsockname()[1]
    sender = sim.Sender(udp=("127.0.0.1", port))
    try:
        n = sim.run(_sim(), sender, rate=1000, count=5)
        assert n == 5
        got = []
        try:
            while True:
                got.append(rx.recvfrom(2048)[0].decode())
        except socket.timeout:
            pass
    finally:
        sender.close()
        rx.close()
    lines = [l.strip() for l in got]
    assert sum(1 for l in lines if l[3:6] == "RMC") == 5
    for l in lines:
        sentences.split(l)               # every line has a valid checksum
    assert any(l.startswith("!AIVDM") for l in lines)


def test_sim_tcp_server():
    sender = sim.Sender(tcp=("127.0.0.1", 0))
    try:
        c = socket.create_connection(sender.tcp_addr, timeout=3)
        for _ in range(50):                       # wait until the accept thread registered us
            if sender._clients:
                break
            threading.Event().wait(0.02)
        sim.run(_sim(), sender, rate=1000, count=2)
        c.settimeout(3)
        buf = b""
        while buf.count(b"$GPRMC") < 2:
            buf += c.recv(4096)
        c.close()
    finally:
        sender.close()
    assert buf.count(b"\r\n") >= 8


# ---- bridge ------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def _client(hub):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    bridge.router.routes  # noqa: B018 - import check
    app.include_router(bridge.router)
    bridge.hub = hub
    return TestClient(app)


def test_bridge_import_safe_and_status():
    hub = bridge.NmeaHub(udp_port=None)
    c = _client(hub)
    st = c.get("/nmea/status").json()
    assert st["listening"] == {"udp": False, "tcp": False} and st["stale"] is True and st["ais_targets"] == 0


def test_bridge_ws_fix_ais_and_stale():
    clk = Clock()
    hub = bridge.NmeaHub(udp_port=None, stale_after_s=5.0, clock=clk, wall=lambda: T0)
    c = _client(hub)
    s = _sim()
    with c.websocket_connect("/nmea/ws") as ws:
        assert ws.receive_json()["type"] == "status"
        for l in s.tick(0):
            hub.feed_line(l, "nmea-udp")
        msgs = []
        # 1 fix (from RMC) + AIS position reports of the 4 targets
        for _ in range(5):
            msgs.append(ws.receive_json())
        fix = next(m for m in msgs if m["type"] == "fix")
        assert fix["stale"] is False and fix["fix_quality"] == 1 and fix["source"] == "nmea-udp"
        assert fix["lat"] == pytest.approx(25.7262, abs=1e-4) and fix["lon"] == pytest.approx(-80.23, abs=1e-4)
        assert fix["hdg_deg"] is None or isinstance(fix["hdg_deg"], float)
        a = [m for m in msgs if m["type"] == "ais"]
        assert len(a) == 4 and {m["class"] for m in a} == {"A", "B"}
        # second tick: heading arrives (HDT precedes next RMC), name from type 5 merged in
        clk.t += 1
        for l in s.tick(1):
            hub.feed_line(l)
        m2 = [ws.receive_json()]
        assert m2[0]["type"] == "fix" and m2[0]["hdg_deg"] == pytest.approx(158.1)
        # dropout: nothing arrives; after > 5 s the ticker marks the fix stale
        clk.t += 6
        hub.tick()
        st = ws.receive_json()
        assert st["type"] == "fix" and st["stale"] is True
        hub.tick()                                 # only one stale notice
        # fix recovers
        clk.t += 1
        for l in s.tick(9):
            hub.feed_line(l)
        assert ws.receive_json()["stale"] is False
    names = {r["name"] for r in hub._ais.values()}
    assert names == set() or "BAY CARGO" in names  # static data merges if type 5 arrived


def test_bridge_void_and_quality0_are_stale():
    clk = Clock()
    hub = bridge.NmeaHub(udp_port=None, clock=clk, wall=lambda: T0)
    hub.feed_line(sentences.rmc(T0, 25.7, -80.2, 1, 0, valid=False))
    assert hub.snapshot()[0]["stale"] is True
    hub.feed_line(sentences.rmc(T0, 25.7, -80.2, 1, 0))
    assert hub.snapshot()[0]["stale"] is False
    hub.feed_line(sentences.gga(T0, 25.7, -80.2, quality=0))
    hub.feed_line(sentences.rmc(T0, 25.7, -80.2, 1, 0))
    assert hub.snapshot()[0]["stale"] is True and hub.snapshot()[0]["fix_quality"] == 0
    hub.feed_line("$GPRMC,garbage*00")
    assert hub.n_bad == 1


def test_bridge_ais_name_merge():
    hub = bridge.NmeaHub(udp_port=None, wall=lambda: T0)
    for l in ais.encode({"type": 5, "mmsi": 7, "name": "BAY CARGO", "ship_type": 70}, seq_id=1):
        hub.feed_line(l)
    for l in ais.encode({"type": 3, "mmsi": 7, "lat": 25.7, "lon": -80.2, "sog_kn": 1, "cog_deg": 2, "hdg_deg": 3}):
        hub.feed_line(l)
    a = [m for m in hub.snapshot() if m["type"] == "ais"][0]
    assert a["name"] == "BAY CARGO" and a["ship_type"] == 70 and a["class"] == "A" and a["lat"] == pytest.approx(25.7, abs=1e-6)


def test_bridge_udp_end_to_end():
    """simulator -> real UDP socket on loopback -> hub listener -> subscriber queue."""
    import asyncio

    async def go():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        hub = bridge.NmeaHub(udp_port=port, udp_bind="127.0.0.1", wall=lambda: T0)
        await hub.ensure_started()
        q = hub.subscribe()
        sender = sim.Sender(udp=("127.0.0.1", port))
        sim.run(_sim(), sender, rate=1000, count=2)
        sender.close()
        m = await asyncio.wait_for(q.get(), 3)
        await hub.stop()
        return m
    m = asyncio.run(go())
    assert m["type"] in ("fix", "ais")
