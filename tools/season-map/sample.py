"""Sample the fill colour of every area of one zone from all ortho tiles.
usage: python3 -I sample.py <zone> [dx dy]   (run in work/; dx,dy = origin override in cells)
writes s<zone>.json: {origin, areas:[{t,lv,x,y,w,h, samples:[[L,a,b],...]}]}
"""
import os, sys, json, glob
import numpy as np, cv2

Z = sys.argv[1]
ovr = np.array([float(sys.argv[2]), float(sys.argv[3])]) if len(sys.argv) > 3 else np.zeros(2)
d = json.load(open(f'o{Z}.json'))
PPU = d['ppu']; TW, TH = d['TW'], d['TH']; M = np.array(d['M'])
files = sorted(glob.glob(f'f{Z}/*.jpg'))
CELL = 50 if Z == '8153' else 100

# ── layout ──
ROT = {'1297': 270, '1314': 180, '1196': 0, '1212': 90, '1200': 270, '1281': 180, '1276': 0, '1271': 90}
def rot(a, deg):
    x, y, w, h = a['x'], a['y'], a['w'], a['h']
    if deg == 90:  x, y, w, h = 1000 - (y + h), x, h, w
    if deg == 180: x, y = 1000 - (x + w), 1000 - (y + h)
    if deg == 270: x, y, w, h = y, 1000 - (x + w), h, w
    b = dict(a); b.update(x=x, y=y, w=w, h=h); return b
if Z == '8153':
    areas = []
    for r in range(20):
        for c in range(20):
            if 9 <= r <= 10 and 9 <= c <= 10:
                continue
            ring = min(r, c, 19 - r, 19 - c)
            inner_corner = (r in (3, 16) and c in (3, 16))
            if ring <= 2 or inner_corner:
                areas.append({'t': 'FG', 'lv': 5 + min(ring, 2), 'x': c * 50, 'y': r * 50, 'w': 50, 'h': 50})
            else:
                areas.append({'t': 'ALT', 'lv': 0, 'x': c * 50, 'y': r * 50, 'w': 50, 'h': 50})
    areas.append({'t': 'CAP', 'lv': 0, 'x': 450, 'y': 450, 'w': 100, 'h': 100})
else:
    base = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../src/data/territory-1196.json')))['areas']
    areas = [rot(a, ROT[Z]) for a in base]
for a in areas:
    a['city'] = a['t'] not in ('FG', 'WS', 'ALT', 'CAP')

# ── origin (mosaic px of the zone's top-left corner) ──
PER = CELL * PPU
phi = np.array(d['phi'])
basep = (phi - PER / 2) % PER
guess = np.array([645., 445.])
origin = basep + np.round((guess - basep) / PER) * PER + ovr * PER

# ── sample points per area (zone units) ──
cities = [a for a in areas if a['city']]
def pts(a):
    cx, cy = a['x'] + a['w'] / 2, a['y'] + a['h'] / 2
    out = []
    for fx in np.linspace(0.08, 0.92, 9):
        for fy in np.linspace(0.08, 0.92, 9):
            x, y = a['x'] + fx * a['w'], a['y'] + fy * a['h']
            dx, dy = x - cx, y - cy
            if a['t'] in ('CAP',):
                pass
            elif abs(dx) < 15 and -24 < dy < 13:      # label + building sprite
                continue
            if not a['city'] and a['t'] == 'FG' and Z != '8153':
                # skip the corners that belong to city squares
                if any(c['x'] - 2 <= x <= c['x'] + c['w'] + 2 and c['y'] - 2 <= y <= c['y'] + c['h'] + 2 for c in cities):
                    continue
            if a['city'] or Z == '8153':
                if min(x - a['x'], a['x'] + a['w'] - x, y - a['y'], a['y'] + a['h'] - y) < 4:
                    continue
            out.append((x, y))
    return out
P = [pts(a) for a in areas]

valid = np.zeros((540, 960), np.uint8); valid[68:472, 30:930] = 255
valid[:80, 870:] = 0; valid[460:, :110] = 0; valid[455:, 860:] = 0; valid[:40, 280:690] = 0
tmask = cv2.warpPerspective(valid, M, (TW, TH), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_NEAREST)
tmask = cv2.erode(tmask, np.ones((15, 15), np.uint8))
TL = np.array([TW / 2, TH / 2])
samples = [[] for _ in areas]
for it in d['items']:
    t = cv2.warpPerspective(cv2.imread(files[it['frame']]), M, (TW, TH), flags=cv2.WARP_INVERSE_MAP)
    lab = cv2.cvtColor(cv2.medianBlur(t, 5), cv2.COLOR_BGR2LAB).astype(np.float32)
    off = np.array(it['mosaic']) - TL - origin   # tile px = zone_units*PPU - off
    for ai, ps in enumerate(P):
        if not ps: continue
        uv = np.array(ps) * PPU - off
        u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int)
        ok = (u >= 0) & (u < TW) & (v >= 0) & (v < TH)
        ok[ok] &= tmask[v[ok], u[ok]] > 0
        if ok.sum() < max(4, len(ps) * 0.4): continue
        u, v = u[ok], v[ok]
        samples[ai].append(np.median(lab[v, u], 0).round(1).tolist())
for a, s in zip(areas, samples):
    a['samples'] = s
json.dump({'zone': Z, 'origin': origin.tolist(), 'areas': areas}, open(f's{Z}.json', 'w'))
cov = np.array([len(s) for s in samples])
print(Z, 'origin', origin.round(1), 'areas', len(areas), 'no-sample', int((cov == 0).sum()), 'median samples', int(np.median(cov)))
