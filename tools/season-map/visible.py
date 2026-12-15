"""Print the current owner of every tile visible in a frame, row by row (left→right),
to compare with the frame by eye. usage: python3 -I visible.py <zone> <frame> [x0 x1 y0 y1]"""
import sys, json, numpy as np
Z, FR = sys.argv[1], int(sys.argv[2])
box = [int(v) for v in sys.argv[3:7]] if len(sys.argv) > 6 else [0, 1920, 60, 1000]
o = json.load(open(f'o{Z}.json')); s = json.load(open(f's{Z}.json'))
d = json.load(open('/home/user/lastwar-s6/src/data/season-map.json'))
A = s['areas']; al = d['alliances']; own = d['owners'][Z]
PPU = o['ppu']; TW, TH = o['TW'], o['TH']; M = np.array(o['M'])
origin = np.array(s['origin']); TL = np.array([TW / 2, TH / 2])
it = next(i for i in o['items'] if i['frame'] == FR)
off = np.array(it['mosaic']) - TL - origin
rows = {}
for i, a in enumerate(A):
    uv = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) * PPU - off
    p = M @ np.array([uv[0], uv[1], 1.0]); x, y = p[:2] / p[2] * 2
    if box[0] <= x < box[1] and box[2] <= y < box[3]:
        ow = '-' if own[i] == -1 else '?' if own[i] == -2 else al[own[i]]['tag']
        rows.setdefault(round(a['y'] + a['h'] / 2), []).append((x, f"{i}:{a['t']}{a['lv']}={ow}"))
for k in sorted(rows):
    print(k, ' | '.join(t for _, t in sorted(rows[k])))
