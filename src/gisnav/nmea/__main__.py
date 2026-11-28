"""python -m gisnav.nmea sim|listen|mktrack  (LAN only; see docs/nmea-input.md)"""
from __future__ import annotations

import argparse
import socket
import sys
import threading

from . import ais, sentences, sim

# Dinner Key (Coconut Grove) -> south-east loop in Biscayne Bay. Approximate coordinates,
# NOT checked against a coastline dataset: for software testing only, never for navigation.
BISCAYNE_LOOP = [(25.7262, -80.2300), (25.7150, -80.2250), (25.7040, -80.2150),
                 (25.7010, -80.2260), (25.7150, -80.2300)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gisnav.nmea",
                                 description="NMEA 0183 / AIS test tools. LAN only. Not for navigation.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sim", help="replay a track + AIS targets over UDP and/or a TCP server")
    s.add_argument("--track", required=True, help="CSV t,lat,lon,sog_kn,cog_deg,hdg_deg (1 Hz)")
    s.add_argument("--ais", help="JSON list of AIS targets")
    s.add_argument("--udp", help="host:port, e.g. 192.168.1.255:10110 (broadcast) or 192.168.1.50:10110")
    s.add_argument("--tcp-server", help="ip:port to listen on, e.g. 192.168.1.20:10110")
    s.add_argument("--rate", type=float, default=1.0, help="ticks per second (1 = real time)")
    s.add_argument("--loop", action="store_true")
    s.add_argument("--count", type=int, help="stop after N ticks")
    s.add_argument("--dropout", action="append", default=[], metavar="START:DUR[:silent|void]",
                   help="simulated seconds; silent = no output, void = RMC V + GGA quality 0 (repeatable)")
    s.add_argument("--sentences", default="", help="extra optional sentences: GLL,HDG")
    k = sub.add_parser("listen", help="print what arrives on a UDP port (debug)")
    k.add_argument("--port", type=int, default=10110)
    m = sub.add_parser("mktrack", help="write the synthetic Biscayne Bay loop as CSV")
    m.add_argument("out")
    m.add_argument("--duration", type=int, default=600)
    a = ap.parse_args(argv)

    if a.cmd == "mktrack":
        sim.write_track(sim.make_track(BISCAYNE_LOOP, a.duration), a.out)
        return 0
    if a.cmd == "listen":
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", a.port))
        dec = ais.AisDecoder(strict=False)
        print(f"listening on UDP {a.port}", file=sys.stderr)
        while True:
            data, addr = sock.recvfrom(4096)
            for line in data.decode("ascii", "replace").splitlines():
                try:
                    r = dec.feed(line) if line.startswith("!") else sentences.parse(line, strict=False)
                except ValueError as e:
                    r = f"BAD: {e}"
                print(addr[0], line, "->", r)
    # sim
    if not (a.udp or a.tcp_server):
        ap.error("give --udp and/or --tcp-server")
    try:
        udp = sim.parse_hostport(a.udp) if a.udp else None
        tcp = sim.parse_hostport(a.tcp_server) if a.tcp_server else None
    except ValueError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    simulator = sim.Simulator(sim.load_track(a.track), sim.load_targets(a.ais) if a.ais else [],
                              loop=a.loop, dropouts=[sim.parse_dropout(d) for d in a.dropout],
                              extra=tuple(x.strip().upper() for x in a.sentences.split(",") if x.strip()))
    sender = sim.Sender(udp, tcp)
    print(f"sim: udp={udp} tcp={sender.tcp_addr} rate={a.rate} (Ctrl+C to stop)", file=sys.stderr)
    stop = threading.Event()
    try:
        n = sim.run(simulator, sender, a.rate, a.count, stop)
    except KeyboardInterrupt:
        stop.set()
        n = 0
    finally:
        sender.close()
    print(f"sim: done, {n} ticks", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
