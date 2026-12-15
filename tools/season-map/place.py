"""Place cached OCR labels (det<zone>.json) on the tile lattice and vote per tile.
Per frame the offset is searched over the fine grid AND ±1 lattice step (100 units), scored by
building type, manual readings (truth/) and agreement with a reference owner map, so a frame can
no longer land one column off. usage: python3 -I place.py <zone> <ref.json> → ocr/<zone>.txt"""
import os, sys, json
from collections import Counter, defaultdict
import numpy as np
here = os.path.dirname(os.path.abspath(__file__))
Z, REFFILE = sys.argv[1], sys.argv[2]
src = open(os.path.join(here, 'recheck.py')).read()
sys.argv = ['recheck.py', Z]
exec(src[:src.index('votes = defaultdict(Counter)')])   # parse, btype, cam, to_world, centres, ...

C0S = {'1196': (-80, 20), '1200': (-90, 0), '1212': (-20, 0), '1271': (-90, -20), '1276': (-70, -30),
       '1281': (0, -20), '1297': (-10, 20), '1314': (-20, 10), '8153': (-60, 0)}
C0 = np.array(C0S[Z], float)
STEP = 50 if Z == '8153' else 100
ref = json.load(open(REFFILE)); ral = ref['alliances']
REFO = {j: ('-' if o == -1 else None if o < 0 else f"{ral[o]['server']}:{ral[o]['tag']}") for j, o in enumerate(ref['owners'][Z])}
TRUTH = {}
tp = os.path.join(here, 'truth', f'{Z}.txt')
if os.path.exists(tp):
    for line in open(tp):
        k_, x_, y_, t_ = line.split()
        for i_, a_ in enumerate(A):
            if (k_ == 'C' and a_['city'] and a_['x'] + a_['w'] / 2 == float(x_) and a_['y'] + a_['h'] / 2 == float(y_)) or \
               (k_ == 'F' and not a_['city'] and a_['x'] == float(x_) and a_['y'] == float(y_)):
                TRUTH[i_] = t_

def match(q, kind):
    dist = np.abs(centres - q).max(1)
    j = int(np.argmin(np.where((shieldok if kind == 'city' else ~iscity), dist, 1e9)))
    return j, dist[j]

dets = json.load(open(f'det{Z}.json'))
votes = defaultdict(Counter)
used = skipped = 0
for fk, lst in dets.items():
    fr = int(fk)
    c = cam(min(fr, len(TRK) - 1))
    if c is None or len(lst) < 3: skipped += 1; continue
    pts = []
    for x, y, w, kind, rib, text in lst:
        i = text.find(']')
        dd = {'text': text, 'rib': rib, 'name': text[i + 1:] if i >= 0 else text}
        pts.append((to_world(c, x + (w + 18) / 2, y + 38), kind, btype(dd), parse(dd)))
    best = []
    for sx in (-STEP, 0, STEP):
        for sy in (-STEP, 0, STEP):
            for dx in range(-30, 31, 10):
                for dy in range(-30, 31, 10):
                    off = C0 + np.array([sx + dx, sy + dy])
                    sc = 0.0
                    for (wpt, kind, bt, own) in pts:
                        q = wpt + off
                        j, dist = match(q, kind)
                        if dist > 24: continue
                        sc += 1 + 2 * (bt is not None and bt == types[j])
                        if own is None or own.split(':')[-1].startswith('?'): continue
                        if j in TRUTH: sc += 4 if own == TRUTH[j] else -3
                        elif REFO.get(j) is not None and not os.environ.get('NOREF'): sc += 1.5 if own == REFO[j] else -0.5
                    best.append((sc, sx, sy, dx, dy))
    best.sort(reverse=True)
    sc, sx, sy, dx, dy = best[0]
    other = max((b[0] for b in best if (b[1], b[2]) != (sx, sy)), default=-1e9)
    if sc < len(pts) or sc - other < 2: skipped += 1; continue
    used += 1
    off = C0 + np.array([sx + dx, sy + dy])
    for (wpt, kind, bt, own) in pts:
        q = wpt + off
        if not (-5 <= q[0] <= 1005 and -5 <= q[1] <= 1005) or own is None: continue
        j, dist = match(q, kind)
        if dist > 22 or (bt is not None and bt != types[j]): continue
        votes[j][own] += 1

lines, decided = [], {}
for j, v in votes.items():
    dec = Counter({k: n for k, n in v.items() if not k.split(':')[-1].startswith('?')})
    if not dec: continue
    w, n = dec.most_common(1)[0]
    if n < 2 or n / sum(dec.values()) < 0.6: continue
    decided[j] = w
    a = A[j]
    lines.append((f"C {a['x'] + a['w'] / 2:g} {a['y'] + a['h'] / 2:g}" if a['city'] else f"F {a['x']:g} {a['y']:g}") + f' {w}')
os.makedirs(os.path.join(here, 'ocr'), exist_ok=True)
if not os.environ.get('NOREF'): open(os.path.join(here, 'ocr', f'{Z}.txt'), 'w').write('\n'.join(sorted(lines)) + '\n')
tr = [(decided[j] == t) for j, t in TRUTH.items() if j in decided]
rf = [(decided[j] == REFO[j]) for j in decided if REFO.get(j) is not None]
json.dump({j: dict(v) for j, v in votes.items()}, open(f'pv{Z}{"_noref" if os.environ.get("NOREF") else ""}.json', 'w'))
print(Z, 'frames used', used, 'skipped', skipped, 'decided', len(decided), '/', len(A),
      'truth agree', f'{sum(tr)}/{len(tr)}', 'ref agree', f'{sum(rf)}/{len(rf)}')
