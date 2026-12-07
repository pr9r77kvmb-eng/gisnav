"""draw.py out.png W,S,E,N [--route label=dump1,dump2:color ...] [--mark lon,lat ...] [--title T]: Sentinel-2 picture
(the channelnet cache, 17 m), the traced pieces by class (A green, B blue, C orange dashed), routes (red where drawn
red), marks (cells flagged by check.py), lat/lon grid."""
import argparse, json, math
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--bbox', required=True)
ap.add_argument('--route', action='append', default=[]); ap.add_argument('--mark', action='append', default=[])
ap.add_argument('--title', default=''); a = ap.parse_args()
W, S, E, N = map(float, a.bbox.split(','))
C = '/data/gisnav/data/work/bahamas/channelnet/cache/'
g = json.load(open(C + 'grid.json')); x0, y0 = g['tiles'][0] * 128, g['tiles'][1] * 128
n13 = 256 * 2 ** 13
def px(lon, lat):
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * n13 - x0, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n13 - y0
c0, r1 = px(W, S); c1, r0 = px(E, N); r0, r1, c0, c1 = max(0, int(r0)), int(r1) + 1, max(0, int(c0)), int(c1) + 1
rgb = np.dstack([np.load(C + f'{b}.npy', mmap_mode='r')[r0:r1, c0:c1].astype(np.float32) for b in ('b4', 'b3', 'b2')])
rgb = np.clip((rgb / 10000) ** 0.5 / 0.45, 0, 1)
fig, ax = plt.subplots(figsize=(12, 12 * (r1 - r0) / (c1 - c0)), dpi=110)
ax.imshow(rgb, extent=(c0, c1, r1, r0))
fc = json.load(open('/data/gisnav/data/work/bahamas/channelnet/channelnet-overlay.json'))
col = {'A': '#2e7d32', 'B': '#1e88e5', 'C': '#ff6d00'}
for f in fc['features']:
    xs, ys = zip(*[px(*p) for p in f['geometry']['coordinates']])
    if max(xs) < c0 or min(xs) > c1 or max(ys) < r0 or min(ys) > r1: continue
    c = f['properties']['c']
    ax.plot(xs, ys, color=col[c], lw=1.2, ls='--' if c == 'C' else '-', alpha=0.9)
for spec in a.route:
    label, rest = spec.split('=', 1); files, _, color = rest.partition(':')
    for fn in files.split(','):
        d = json.load(open(fn))
        for p in d.get('pieces', []):
            xs, ys = zip(*[px(*q[:2]) for q in p['coords']])
            ax.plot(xs, ys, color='#d50000' if p['shallow'] else (color or '#6a1b9a'), lw=2.2 if p['shallow'] else 1.6, label=None)
    ax.plot([], [], color=color or '#6a1b9a', label=label)
for m in a.mark:
    lon, lat = map(float, m.split(',')[:2]); x, y = px(lon, lat)
    ax.plot(x, y, 'o', mfc='none', mec='yellow', ms=14, mew=2)
ax.set_xlim(c0, c1); ax.set_ylim(r1, r0)
lons = np.arange(math.ceil(W * 20) / 20, E, 0.05); lats = np.arange(math.ceil(S * 20) / 20, N, 0.05)
if len(lons) > 12: lons = lons[::int(len(lons) / 8)]
if len(lats) > 12: lats = lats[::int(len(lats) / 8)]
ax.set_xticks([px(v, S)[0] for v in lons]); ax.set_xticklabels([f'{abs(v):.2f}W' for v in lons], fontsize=7)
ax.set_yticks([px(W, v)[1] for v in lats]); ax.set_yticklabels([f'{v:.2f}N' for v in lats], fontsize=7)
ax.grid(color='white', alpha=0.25, lw=0.5)
for k, v in col.items(): ax.plot([], [], color=v, ls='--' if k == 'C' else '-', label=f'traced class {k}')
ax.legend(loc='lower left', fontsize=8); ax.set_title(a.title, fontsize=10)
fig.tight_layout(); fig.savefig(a.out); print(a.out)
