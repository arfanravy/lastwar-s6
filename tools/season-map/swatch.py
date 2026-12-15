"""Cut a fill swatch for every alliance from the ortho mosaics (sharpest tile whose
owner is confirmed) and build a labelled montage to classify the fill pattern by eye.
usage: python3 -I swatch.py <season-map.json> → swatches.png, swatches.json"""
import os, sys, json
import numpy as np, cv2

d = json.load(open(sys.argv[1]))
al = d['alliances']
ZONES = [z for row in d['grid'] for z in row]
from collections import Counter
cand = {i: [] for i in range(len(al))}
KEY = {f"{a['server']}:{a['tag']}": i for i, a in enumerate(al)}
here = os.path.dirname(os.path.abspath(__file__))
for Z in ZONES:
    s = json.load(open(f's{Z}.json')); A = s['areas']; org = np.array(s['origin'])
    m = cv2.imread(f'o{Z}.png')
    conf = {}
    if os.path.exists(f'rc{Z}.json'):
        for j, v in json.load(open(f'rc{Z}.json'))['result'].items():
            dec = Counter({k: n for k, n in v['all'].items() if not k.split(':')[-1].startswith('?')})
            if dec and dec.most_common(1)[0][1] >= 2: conf[int(j)] = dec.most_common(1)[0][0]
    tp = os.path.join(here, 'truth', f'{Z}.txt')
    if os.path.exists(tp):
        for line in open(tp):
            k_, x_, y_, t_ = line.split()
            for i_, a_ in enumerate(A):
                if (k_ == 'C' and a_['city'] and a_['x'] + a_['w'] / 2 == float(x_) and a_['y'] + a_['h'] / 2 == float(y_)) or \
                   (k_ == 'F' and not a_['city'] and a_['x'] == float(x_) and a_['y'] == float(y_)):
                    conf[i_] = t_
    for i, ok in conf.items():
        o = KEY.get(ok, -1)
        if o < 0: continue
        a = A[i]
        if a['city']:
            x0, y0, x1, y1 = a['x'] + 7, a['y'] + 28, a['x'] + 43, a['y'] + 45
        elif Z == '8153':
            x0, y0, x1, y1 = a['x'] + 5, a['y'] + 30, a['x'] + 45, a['y'] + 47
        else:
            x0, y0, x1, y1 = a['x'] + a['w'] * 0.28, a['y'] + a['h'] * 0.52, a['x'] + a['w'] * 0.72, a['y'] + a['h'] * 0.8
        px0, py0 = (org + 2 * np.array([x0, y0])).astype(int)
        px1, py1 = (org + 2 * np.array([x1, y1])).astype(int)
        p = m[py0:py1, px0:px1]
        if p.size == 0 or p.shape[0] < 20 or p.shape[1] < 20 or (p.max(2) < 10).mean() > 0.05: continue
        g = cv2.cvtColor(p, cv2.COLOR_BGR2GRAY).astype(np.float32)
        sharp = cv2.Laplacian(g, cv2.CV_32F).var()
        cand[o].append((sharp + (300 if not a['city'] else 0), p))
out, meta = [], {}
for i, a in enumerate(al):
    if not cand[i]: continue
    sharp, p = max(cand[i], key=lambda c: c[0])
    p = cv2.resize(p, (96, 96), interpolation=cv2.INTER_NEAREST if p.shape[0] < 60 else cv2.INTER_AREA)
    # two dominant colours (light / dark stripe)
    km = p.reshape(-1, 3).astype(np.float32)
    _, lab, cen = cv2.kmeans(km, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 3, cv2.KMEANS_PP_CENTERS)
    cen = cen[np.argsort(cen.sum(1))]  # dark, light
    frac = (lab.ravel() == np.argmin(cen.sum(1))).mean()
    hexc = ['#%02x%02x%02x' % (int(c[2]), int(c[1]), int(c[0])) for c in cen]
    meta[f"{a['server']}:{a['tag']}"] = {'dark': hexc[0], 'light': hexc[1], 'mean': '#%02x%02x%02x' % tuple(int(v) for v in p.reshape(-1, 3).mean(0)[::-1])}
    t = np.zeros((122, 100, 3), np.uint8)
    t[2:98, 2:98] = p
    cv2.putText(t, f"{len(out)}", (3, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1)
    cv2.putText(t, a['tag'][:6], (26, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
    meta[f"{a['server']}:{a['tag']}"]['n'] = len(out)
    out.append(t)
COLS = 12
rows = []
for r in range(0, len(out), COLS):
    row = out[r:r + COLS]
    while len(row) < COLS: row.append(np.zeros_like(out[0]))
    rows.append(np.hstack(row))
cv2.imwrite('swatches.png', np.vstack(rows))
json.dump(meta, open('swatches.json', 'w'), indent=0)
print('swatches', len(out))
