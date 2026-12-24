"""Place OCR'd labels of the warzone screenshots on the tiles and vote per tile.
usage: python3 -I shots_place.py <detdir> <workdir> <out.json> <zone>...
  detdir : <zone>-b<row>-k<col>.json from shots_ocr.py
  workdir: s<zone>.json (tile layout per zone, from sample.py)
All screenshots share zoom and tilt, so one homography H0 (lattice units of 100 map units → screen px,
up to a translation) is fitted from the city labels; each screenshot then only needs a translation:
its fractional phase comes from the labels, its integer offset from matching building types against
the layout, with the file name (b = row band 1-5, k = column 1-3) as a weak prior."""
import os, re, sys, json, difflib
from collections import Counter, defaultdict
import numpy as np, cv2

DET, WORK, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
ZONES = sys.argv[4:]
here = os.path.dirname(os.path.abspath(__file__))
cur = json.load(open(os.path.join(here, '../../src/data/season-map.json')))
KNOWN = defaultdict(set)
for a in cur['alliances']:
    KNOWN[a['server']].add(a['tag'])
# tags confirmed on the Dec 2026 screenshots: new alliances / corrected spellings
KNOWN[1271].add('MGLV'); KNOWN[1276].discard('VNV'); KNOWN[1276].add('YNV')
for sv, t in json.load(open(os.path.join(here, 'newtags.json'))) if os.path.exists(os.path.join(here, 'newtags.json')) else []:
    KNOWN[sv].add(t)
# spelling corrections confirmed on zoomed labels (tagfix.json: "server:WRONG" -> "RIGHT")
for k_, v_ in json.load(open(os.path.join(here, 'tagfix.json'))).items():
    sv_, t_ = k_.split(':'); KNOWN[int(sv_)].discard(t_); KNOWN[int(sv_)].add(v_)
SERVERS = [1196, 1200, 1212, 1271, 1276, 1281, 1297, 1314]
TYPEKEYS = (('fish', 'FG'), ('groun', 'FG'), ('vill', 'WV'), ('barr', 'WB'), ('assem', 'WA'), ('trade', 'TP'),
            ('post', 'TP'), ('consol', 'CON'), ('sanct', 'WS'), ('outpo', 'WO'), ('altar', 'ALT'), ('cobra', 'ALT'), ('echo', 'ALT'))

def btype(text):
    t = text.lower().replace(' ', '')
    i = t.find(']')
    if i >= 0: t = t[i + 1:]
    for k, v in TYPEKEYS:
        if k in t: return v
    return None

CONF = str.maketrans({'0': 'O', 'D': 'O', 'Q': 'O', '1': 'I', 'L': 'I', '|': 'I', 'J': 'I', '5': 'S', '8': 'B', '6': 'G', '2': 'Z', '4': 'A'})
def nkey(t): return re.sub(r'[^A-Z0-9]', '', t.upper()).translate(CONF)

def owner(text, rib, zone):
    if rib == 'grey': return '-'
    m = re.search(r'(\d{3,4})\D{0,3}\[\s*([^\]\)\}]{1,9})', text) or re.search(r'(\d{3,4})\D{0,2}[\(\{|]\s*([^\]\)\}]{1,9})', text)
    if not m: return None
    raw = m.group(1)[-4:].rjust(4, '1')
    sv = min(SERVERS, key=lambda s: sum(a != b for a, b in zip(str(s), raw)))
    if sum(a != b for a, b in zip(str(sv), raw)) > 2: return None
    tag = m.group(2).strip()
    rk = nkey(tag)
    best = (0, None)
    for c in KNOWN.get(sv, []):
        ck = nkey(c)
        for L in (len(ck) - 1, len(ck), len(ck) + 1):
            if L < 2: continue
            r = difflib.SequenceMatcher(None, rk[:L], ck).ratio() + (0.25 if rk[:len(ck)] == ck else 0)
            if r > best[0]: best = (r, c)
    if best[0] >= 0.75: return f'{sv}:{best[1]}'
    t2 = re.split(r'(Fish|Fis|Wet|Deep|Trad|Tra|Cons|Sanc|Out|Alt)', tag)[0][:6]
    return f'{sv}:?{t2}'

def load(Z):
    out = []
    for fn in sorted(os.listdir(DET)):
        m = re.match(rf'{Z}-b(\d)-k(\d)\.json$', fn)
        if not m: continue
        dets = json.load(open(os.path.join(DET, fn)))
        pts = []
        for x, y, w, kind, rib, text, *lv in dets:
            if 'warzone' in text.lower() and 'utpo' not in text.lower(): continue   # screen title, not 'Warzone Outpost'
            pts.append({'p': np.array([x + 17 + w / 2, y], float), 'kind': kind, 'type': btype(text),
                        'own': owner(text, rib, Z), 'text': text, 'lv': lv[0] if lv else None})
        out.append((fn[:-5], int(m.group(1)), int(m.group(2)), pts))
    return out

# ── 1) H0 from the city labels of the outer warzones (BFS lattice + homography per shot, then median) ──
def lattice_fit(pts):
    P = np.array([q['p'] for q in pts if q['kind'] == 'city' and q['type'] in ('WV', 'WB', 'WA', 'TP', 'CON', 'WO')])
    if len(P) < 5: return None
    dx = []
    for i in range(len(P)):
        d = P - P[i]
        ok = (np.abs(d[:, 1]) < 80) & (d[:, 0] > 150)
        if ok.any(): dx.append(d[ok, 0].min())
    if len(dx) < 3: return None
    sx = np.median(dx)
    idx = {0: (0, 0)}; stack = [0]
    while stack:
        i = stack.pop()
        for j in range(len(P)):
            if j in idx: continue
            d = P[j] - P[i]
            u = round(d[0] / sx); v = round(d[1] / (sx * 0.78))
            if abs(u) <= 1 and abs(v) <= 1 and (u, v) != (0, 0) and abs(d[0] - u * sx) < 0.3 * sx:
                idx[j] = (idx[i][0] + u, idx[i][1] + v); stack.append(j)
    if len(idx) < 5: return None
    src = np.array([idx[j] for j in idx], np.float32); dst = np.array([P[j] for j in idx], np.float32)
    if len(set(src[:, 0])) < 2 or len(set(src[:, 1])) < 2: return None
    H, inl = cv2.findHomography(src, dst, cv2.RANSAC, 25)
    if H is None or inl.sum() < 5: return None
    # normalise: express H relative to the lattice point that lands nearest the screen centre
    c = np.linalg.inv(H) @ np.array([1280, 720, 1.0]); c = c[:2] / c[2]
    T = np.array([[1, 0, c[0]], [0, 1, c[1]], [0, 0, 1]])
    Hn = H @ T
    return Hn / Hn[2, 2]

shots = {Z: load(Z) for Z in ZONES}
Hs = [h for Z in ZONES if Z != '8153' for (_, _, _, pts) in shots[Z] for h in [lattice_fit(pts)] if h is not None]
H0 = np.median(np.array(Hs), 0) if Hs else np.array(json.load(open(os.environ['H0FILE']))['H0'])
H0 = H0 / H0[2, 2]
H0i = np.linalg.inv(H0)
print('H0 from', len(Hs), 'screenshots')

def to_lat(p):
    q = H0i @ np.array([p[0], p[1], 1.0]); return q[:2] / q[2]

# ── 2) per zone: translation per screenshot, votes per tile ──
result = {}
for Z in ZONES:
    A = json.load(open(os.path.join(WORK, f's{Z}.json')))['areas']
    C = np.array([(a['x'] + a['w'] / 2, a['y'] + a['h'] / 2) for a in A]) / 100.0   # area centres, lattice units
    iscity = np.array([a['city'] for a in A]); T = [a['t'] for a in A]; LV = [a['lv'] for a in A]
    shield = np.array([a['city'] or a['t'] in ('WS', 'CAP') for a in A])
    votes = defaultdict(Counter); info = []
    for name, b, k, pts in shots[Z]:
        if len(pts) < 3: info.append((name, 'few labels')); continue
        L = np.array([to_lat(q['p']) for q in pts])
        prior = np.array([1000 * (k - 0.5) / 3, 1000 * (b - 0.5) / 5]) / 100.0
        best = None
        # screen centre of shot b/k sits near these lattice positions (checked on all outer warzones)
        ex = [1.6, 5.0, 8.2][k - 1]; ey = [0.9, 3.0, 5.0, 7.0, 9.0][b - 1]
        step = 0.05 if Z == '8153' else 0.1
        for ox in np.arange(ex - 0.5, ex + 0.51, step):
            for oy in np.arange(ey - 0.5, ey + 0.51, step):
                o = np.array([ox, oy]); sc = 0.0
                Q = L + o
                for q, w in zip(pts, Q):
                    m = shield if q['kind'] == 'city' else ~iscity
                    d = np.abs(C - w).max(1); d[~m] = 9
                    j = int(d.argmin())
                    if d[j] > (0.17 if Z == '8153' else 0.3): continue
                    sc += 1 + (3 if q['type'] == T[j] else -2 if q['type'] else 0)
                    if Z == '8153' and q['lv'] and q['type'] != 'ALT':   # ring level 5/6/7 pins the column/row
                        sc += 4 if (T[j] == 'FG' and q['lv'] == LV[j]) else -4
                sc -= 0.6 * np.abs(o - prior + 0).max() if False else 0.25 * np.linalg.norm((Q.mean(0) - prior))
                if best is None or sc > best[0]: best = (sc, o)
        sc, o = best
        # label → tile-centre residual of this shot (labels sit above-left of the centre)
        tol = 0.17 if Z == '8153' else 0.3
        res = []
        for q, w in zip(pts, L + o):
            m = shield if q['kind'] == 'city' else ~iscity
            d = np.abs(C - w).max(1); d[~m] = 9
            j = int(d.argmin())
            if d[j] <= tol and q['type'] == T[j]: res.append(C[j] - w)
        rv = np.median(np.array(res), 0) if len(res) >= 3 else np.zeros(2)
        info.append((name, round(float(sc), 1), ((o + rv) * 100).round(1).tolist()))
        tol2 = 0.14 if Z == '8153' else 0.22
        for q, w in zip(pts, L + o + rv):
            if not (0.0 < w[0] < 10.0 and 0.0 < w[1] < 10.0): continue   # outside this warzone
            m = shield if q['kind'] == 'city' else ~iscity
            d = np.abs(C - w).max(1); d[~m] = 9
            j = int(d.argmin())
            if d[j] > tol2 or q['own'] is None: continue
            if q['type'] and q['type'] != T[j]: continue
            if Z == '8153' and q['lv'] and T[j] == 'FG' and q['lv'] != LV[j]: continue
            votes[j][q['own']] += 1
    own, unk = {}, Counter()
    for j, v in votes.items():
        w, n = v.most_common(1)[0]
        own[j] = {'owner': w, 'n': n, 'all': dict(v)}
        if w.split(':')[-1].startswith('?'): unk[w] += 1
    result[Z] = {'owners': own, 'shots': info}
    print(Z, 'tiles read', len(own), '/', len(A), 'unknown tags', unk.most_common(8))
result['H0'] = H0.tolist()
json.dump(result, open(OUT, 'w'))
