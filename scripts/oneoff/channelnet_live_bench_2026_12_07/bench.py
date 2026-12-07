"""bench.py out.jsonl variants reps : one node process per run. variants: none, c54 (connectors plane 0 only: pilot off),
c55 (pilot on: plane 0 + the imagery-traced plane 1). Connectors file: CONN env (the merged v2 file)."""
import json, os, re, subprocess, sys
out, variants, reps = sys.argv[1], sys.argv[2].split(','), int(sys.argv[3])
only = sys.argv[4] if len(sys.argv) > 4 else ''
CONN = os.environ.get('CONN', '/data/runner/tasks/310/scratch/connectors-v2.pmtiles')
HERE = os.path.dirname(os.path.abspath(__file__))
def gpx(f):
    return [(float(m[1]), float(m[0])) for m in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', open(f).read())]
mb = gpx('/data/runner/worktrees/310/tests/fixtures/owner-route-morgans-bluff-bimini-20261206.gpx')
cross = gpx('/data/runner/briefs/owner-route-bimini-andros-crossing-20261207.gpx')
BIM, AT = (-79.300, 25.722), (-77.7816, 24.7268)
P = {"Bimini entrance": (-79.2954, 25.7585), "Gun Cay cut": (-79.3031, 25.5713), "Mackie Shoal": (-78.6461, 25.6981),
     "Chub Cay": (-77.9021, 25.4054), "Great Harbour Cay": (-77.8455, 25.7544)}
LEGS = [("Bimini -> Morgan's Bluff", [mb[-1], mb[0]], 4), ("Morgan's Bluff -> Bimini", [mb[0], mb[-1]], 4),
        ("Bimini -> Andros Town channel entrance", [BIM, AT], 3), ("Bimini -> Andros Town channel entrance", [BIM, AT], 4),
        ("Owner crossing, ends", [cross[0], cross[-1]], 3), ("Owner crossing, ends", [cross[0], cross[-1]], 4),
        ("Owner crossing, as drawn (11 taps)", cross, 3), ("Owner crossing, as drawn (11 taps)", cross, 4),
        ("Andros Town -> Nicholls Town", [(-77.781615, 24.726758), (-78.002715, 25.146411)], 4),
        ("Bimini -> Joulter Cays anchorage", [BIM, (-78.105, 25.305)], 4),
        ("Bimini - Chub Cay (owner case)", [(-79.230008, 25.689994), (-77.925038, 25.41502)], 4),
        ("Bimini entrance -> Gun Cay cut", [P["Bimini entrance"], P["Gun Cay cut"]], 4),
        ("Gun Cay cut -> Mackie Shoal", [P["Gun Cay cut"], P["Mackie Shoal"]], 4),
        ("Great Harbour Cay -> Chub Cay", [P["Great Harbour Cay"], P["Chub Cay"]], 4),
        ("Mackie Shoal -> Chub Cay", [P["Mackie Shoal"], P["Chub Cay"]], 6)]
OPT = {'none': {}, 'c54': {'connectors': CONN, 'pilot': False}, 'c55': {'connectors': CONN, 'pilot': True}}
n = 0
with open(out, 'a') as f:
    for rep in range(reps):
        for li, (name, pts, d) in enumerate(LEGS):
            if only and only not in name:
                continue
            for v in variants:
                legs = []
                for k, (s, t) in enumerate(zip(pts, pts[1:])):
                    dump = f'{HERE}/dumps/{v}_L{li}_{d}ft_r{rep}_s{k}.json'
                    r = subprocess.run(['node', '--expose-gc', 'route.mjs', str(d), f'{s[0]},{s[1]}', f'{t[0]},{t[1]}',
                                        json.dumps(OPT[v])], cwd=HERE, capture_output=True, text=True,
                                       env=dict(os.environ, DUMP=dump))
                    try:
                        j = json.loads(r.stdout.strip().splitlines()[-1])
                    except Exception:
                        j = {'err': r.stderr[-800:]}
                    j['dump'] = dump
                    legs.append(j)
                row = {'leg': name, 'li': li, 'dft': d, 'variant': v, 'rep': rep, 'parts': legs,
                       'found': all(x.get('found') for x in legs), 'km': round(sum(x.get('km', 0) for x in legs), 2),
                       'red_km': round(sum(x.get('red_km', 0) for x in legs), 3), 'ms': sum(x.get('ms', 0) for x in legs),
                       'held_mb': max((x.get('held_mb') or 0) for x in legs), 'rss_mb': max((x.get('rss_mb') or 0) for x in legs),
                       'conn': [x.get('conn') for x in legs], 'sig': '+'.join(str(x.get('sig')) for x in legs)}
                f.write(json.dumps(row) + '\n'); f.flush()
                print(name, d, v, {k: row[k] for k in ('found', 'km', 'red_km', 'ms', 'held_mb', 'conn')}, flush=True)
