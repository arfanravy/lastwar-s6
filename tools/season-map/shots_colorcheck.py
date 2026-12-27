"""Independent check of the OCR result: sample the fill colour of every tile on the screenshots and compare it
with the typical colour of the alliance it was given (and bare ground for unclaimed tiles).
usage: python3 -I shots_colorcheck.py <imgdir> <rdir> <work> <out.json> <zone>...
Reads shots/ + shotsfix/ (+ tagfix.json). out.json: flagged tiles [{zone,pos,type,owner,dist,nearest}] and medians."""
import os, sys, json
import numpy as np, cv2
from collections import defaultdict
here = os.path.dirname(os.path.abspath(__file__))
img, rdir, work, out = sys.argv[1:5]; ZONES = sys.argv[5:]
FIX = {k: k.split(':')[0] + ':' + v for k, v in json.load(open(os.path.join(here, 'tagfix.json'))).items()}
cache = {}
def load(n):
    if n not in cache:
        if len(cache) > 20: cache.clear()
        cache[n] = cv2.cvtColor(cv2.imread(os.path.join(img, n + '.jpg')), cv2.COLOR_BGR2LAB).astype(np.float32)
    return cache[n]
def conv(m): return np.array([m[0] * 100 / 255, m[1] - 128, m[2] - 128])
T = []
for Z in ZONES:
    own = {}
    for sub in ('shots', 'shotsfix'):
        p = os.path.join(here, sub, f'{Z}.txt')
        if os.path.exists(p):
            for l in open(p):
                q = l.split()
                if len(q) == 4: own[(q[0], float(q[1]), float(q[2]))] = FIX.get(q[3], q[3])
    r = json.load(open(os.path.join(rdir, f'r{Z}.json'))); H0 = np.array(r['H0'])
    A = json.load(open(os.path.join(work, f's{Z}.json')))['areas']
    per = defaultdict(list)
    for s in r[Z]['shots']:
        if len(s) < 3: continue
        L = load(s[0]); o = np.array(s[2]) / 100
        for i, a in enumerate(A):
            w = np.array([a['x'] + a['w'] / 2, a['y'] + a['h'] / 2]) / 100 - o
            p = H0 @ np.array([w[0], w[1], 1.0]); px, py = p[:2] / p[2]
            # size of 10 map units on screen here (perspective)
            q = H0 @ np.array([w[0] + 0.1, w[1], 1.0]); u = (q[0] / q[2] - px) / 64.0
            small = a['city'] or Z == '8153'
            y0, y1 = (62, 112) if small else (45, 105)
            vals = []
            for x0, x1 in ((-132, -84), (84, 132)):
                bx = [int(px + x0 * u), int(px + x1 * u), int(py + y0 * u), int(py + y1 * u)]
                if bx[0] < 5 or bx[1] > 2555 or bx[2] < 95 or bx[3] > 1435: continue
                if bx[1] > 2240 and (bx[2] < 290 or bx[3] > 1290): continue       # minimap / Base button
                if bx[0] < 400 and bx[3] > 1290: continue                           # Faction View switch
                if 1040 < bx[1] and bx[0] < 1440 and bx[2] < 135: continue          # screen title
                vals.append(L[bx[2]:bx[3], bx[0]:bx[1]].reshape(-1, 3).mean(0))
            per[i] += [conv(v) for v in vals]
    for i, a in enumerate(A):
        key = ('C', a['x'] + a['w'] / 2, a['y'] + a['h'] / 2) if a['city'] else ('F', float(a['x']), float(a['y']))
        if per[i]: T.append(dict(zone=Z, pos=f'{key[0]} {key[1]:g} {key[2]:g}', type=f"{a['t']}{a['lv'] or ''}", owner=own.get(key), S=np.array(per[i])))
        else: T.append(dict(zone=Z, pos=f'{key[0]} {key[1]:g} {key[2]:g}', type=f"{a['t']}{a['lv'] or ''}", owner=own.get(key), S=None))
by = defaultdict(list)
for t in T:
    if t['S'] is not None and t['owner']:
        by[t['owner'] if t['owner'] != '-' else '-' + t['zone']].append(np.median(t['S'], 0))
med = {k: np.median(np.array(v), 0) for k, v in by.items()}; cnt = {k: len(v) for k, v in by.items()}
def hue(v): return np.degrees(np.arctan2(v[..., 2], v[..., 1]))
def dh(a, b): return np.abs((a - b + 180) % 360 - 180)
# hue only: cities taken by the enemy faction are drawn darker in game, so lightness/chroma are not comparable
def best(S, m): return float(dh(hue(S), hue(m)).min())     # a covered sample (pin, popup) must not count
def bare(S): return bool((np.hypot(S[:, 1], S[:, 2]) < 48).any() and ((hue(S) > 95) & (hue(S) < 165)).any())
flag, nos = [], []
for t in T:
    if t['S'] is None: nos.append((t['zone'], t['pos'], t['owner'])); continue
    o = t['owner']
    why = None
    if not o: why = 'no owner'
    elif o == '-':
        if not bare(t['S']): why = 'unclaimed but coloured'
    else:
        d = best(t['S'], med[o])
        if cnt[o] < 3: why = 'rare owner'
        elif d > 9: why = f'hue off {d:.0f}'
        elif bare(t['S']) and np.hypot(med[o][1], med[o][2]) > 50 and 95 < hue(med[o]) < 165 and all(np.hypot(x[1], x[2]) < 36 for x in t['S']): why = 'looks bare'
    if why:
        c = sorted(((best(t['S'], m), k) for k, m in med.items() if not k.startswith('-') and cnt[k] >= 3))[:3]
        flag.append(dict(zone=t['zone'], pos=t['pos'], type=t['type'], owner=o, why=why, nearest=[(k, round(d, 1)) for d, k in c],
                         col=np.median(t['S'], 0).round(0).tolist()))
json.dump(dict(flag=flag, med={k: [round(float(x), 1) for x in v] for k, v in med.items()}, cnt=cnt), open(out, 'w'))
print('tiles', len(T), 'no colour sample', len(nos), nos[:12], '| flagged', sum(1 for f in flag if f['owner']), '| without owner', sum(1 for f in flag if not f['owner']))
for f in flag:
    if f['owner']: print(' ', f['zone'], f['pos'], f['type'], f['owner'], '|', f['why'], '| nearest', f['nearest'], f['col'])
