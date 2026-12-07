"""check.py bench.jsonl [out.json] [--png DIR]: the owner's slider checks (box chat 2026-12-06 ~21:17 ET) on every
dumped route.
A (blocking, a router bug): a cell of a piece drawn un-red that the router's own surface (the pack's routing raster
  as shipped, fine cells) puts under the slider, or no data; and of those, the cells holding a published depth (code
  1-6: published depths win).
B (reported, not blocking): cells of un-red pieces where the raw satellite estimate (sdb band 1, the 17 m work grid of
  gisnav.channelnet) reads shallower than the slider. Classified: charted (the surface holds a published depth there),
  owner line (code 8), no raw estimate, and over satellite-only water: isolated (1-2 work cells in a row along the
  route, deeper either side) or runs (3+ work cells or > 100 m)."""
import json, math, sys
from pathlib import Path
import numpy as np
C = Path('/data/gisnav/data/work/bahamas/channelnet/cache')
g = json.loads((C / 'grid.json').read_text())
tx0, ty0 = g['tiles'][0], g['tiles'][1]
dep14 = np.load(C / 'dep14.npy', mmap_mode='r'); code14 = np.load(C / 'code14.npy', mmap_mode='r')
est = np.load(C / 'est.npy', mmap_mode='r')
H14, W14 = dep14.shape
FINE_M = 40075016.686 * math.cos(math.radians(25.2)) / (256 * 2 ** 14)
need = lambda ft: math.ceil(round(ft * 3.048, 6))
rows = [json.loads(l) for l in open(sys.argv[1])]
res = []
for row in rows:
    nd = need(row['dft'])
    A = {'cells': 0, 'below': 0, 'published_below': 0, 'nodata': 0, 'unchecked': 0, 'where': []}
    B = {'charted': 0, 'owner': 0, 'no_raw': 0, 'isolated': 0, 'isolated_at': [], 'runs': 0, 'run_m': 0.0, 'runs_at': []}
    for part in row['parts']:
        d = json.loads(Path(part['dump']).read_text()) if Path(part['dump']).exists() else {'pieces': []}
        for p in d.get('pieces', []):
            if p['shallow']:
                continue
            run = []                                       # consecutive satellite-only disagreements (work cells)
            def close():
                if not run:
                    return
                wc = len({(x >> 1, y >> 1) for x, y in run}); m = len(run) * FINE_M
                lon = (run[0][0] + .5) / (256 * 2 ** 14) * 360 - 180
                n = math.pi - 2 * math.pi * (run[0][1] + .5) / (256 * 2 ** 14); lat = math.degrees(math.atan(math.sinh(n)))
                if wc >= 3 or m > 100:
                    B['runs'] += 1; B['run_m'] += m; B['runs_at'].append([round(lon, 5), round(lat, 5), wc, round(m)])
                else:
                    B['isolated'] += 1; B['isolated_at'].append([round(lon, 5), round(lat, 5), wc])
                run.clear()
            for x, y in p['cells']:
                r, c = y - ty0 * 256, x - tx0 * 256
                if not (0 <= r < H14 and 0 <= c < W14):
                    A['unchecked'] += 1; close(); continue
                A['cells'] += 1
                v, code = int(dep14[r, c]), int(code14[r, c])
                if v == 255:
                    A['nodata'] += 1; A['where'].append([x, y, v, code])
                elif v < nd:
                    A['below'] += 1; A['where'].append([x, y, v, code])
                    if 1 <= code <= 6:
                        A['published_below'] += 1
                e = int(est[r >> 1, c >> 1])
                if e == -32768:
                    if 7 <= code <= 9 or code == 0:
                        pass
                    close(); continue
                if e >= nd * 10:                           # the raw estimate (cm) agrees: deep enough
                    close(); continue
                if 1 <= code <= 6:
                    B['charted'] += 1; close()
                elif code == 8:
                    B['owner'] += 1; close()
                else:
                    run.append((x, y))
            close()
    B['run_m'] = round(B['run_m'])
    A['where'] = A['where'][:20]
    res.append({'leg': row['leg'], 'dft': row['dft'], 'variant': row['variant'], 'km': row['km'], 'red_km': row['red_km'],
                'A': A, 'B': {k: (v[:40] if isinstance(v, list) else v) for k, v in B.items()}})
    print(row['leg'], row['dft'], row['variant'], 'A below', A['below'], 'nodata', A['nodata'], 'pub', A['published_below'],
          'unchecked', A['unchecked'], '| B charted', B['charted'], 'owner', B['owner'], 'isolated', B['isolated'], 'runs', B['runs'], B['run_m'], 'm')
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1))
